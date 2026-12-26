"""Exercise checked optics and deterministic, native-browser rendering."""
import json
import shutil
from pathlib import Path

import pytest

from explainer_dsl.checker import check
from explainer_dsl.cli import main
from explainer_dsl.dataviz import CHROME_CANDIDATES, PAGE_SEEK_JS, _ChromeCDP
from explainer_dsl.diagnostics import BeatError
from explainer_dsl.welch3d import stage_html


EVIDENCE = Path(__file__).resolve().parents[1] / 'examples/evidence'

SOURCE = '''
deck "Optics" : Explainer<3:4, 3s..12s> {
  theme "welch3d"
  use m = metrics("clarity_steering.json")
  welch_stage {
    camera_orbit(yaw=32, pitch=5)
    sim_clock(geometry=0.12x, particles=2.5x)
    cinema_post(
      motion_blur(amount=0.7),
      dof(focus=rack_focus(from=19, to=25, start=0.1, end=0.85), aperture=0.55, anamorphic=1.4),
      bloom(threshold=0.45, intensity=0.8), halation, grain(0.02),
    )
    particle_field(count=150000, mode=data_flow, seed=104, size=0.016)
  }
  pipeline_flow "Signals in motion" {
    subtitle "An independent data clock"
    stage "Input" "Read" color=cobalt subframe=matrix_mul(size=4, rate=2.5)
    stage "Compute" "Transform" color=amber face=wave
    stage "Output" "Write" color=emerald face=route
    dust_clock(3x)
    for 4s
  }
  tensor_cube "Raw stage" {
    cube "Training" m.forecast.train cobalt
    cube "Held-out test" m.forecast.test emerald
    takeaway "The base stage is available."
    cinema_post(off)
    particle_field(off)
    sim_clock(1x, 1x)
    for 4s
  }
  emit portrait
}
'''


def test_stage_defaults_and_shot_overrides():
    deck, warnings = check(SOURCE, EVIDENCE)
    assert not warnings
    studio, raw = (beat.card["studio"] for beat in deck.beats)
    assert studio["geometry_clock"] == .12
    assert studio["particle_clock"] == 3
    assert studio["particles"]["count"] == 150000
    assert studio["particles"]["mode"] == "data_flow"
    assert studio["cinema"]["dof"]["focus"]["rack"] == {"from": 19, "to": 25, "start": .1, "end": .85}
    assert raw["cinema"] is raw["particles"] is None
    assert raw["geometry_clock"] == raw["particle_clock"] == 1


@pytest.mark.parametrize(("old", "new", "code"), [
    ("grain(0.02)", "flare(1)", "E0905"),
    ("grain(0.02)", "grain(0.02), grain(0.04)", "E0102"),
    ("count=150000", "count=150001", "E0905"),
    ("count=150000", "count=120.5", "E0905"),
    ("mode=data_flow", "mode=unknown", "E0105"),
    ("aperture=0.55", "aperture=3", "E0905"),
    ("start=0.1", "start=0.9", "E0905"),
    ("geometry=0.12x", "geometry=0.12s", "E0905"),
    ("dust_clock(3x)", "dust_clock()", "E0905"),
    ("threshold=0.45", "threshold=0.45, cutoff=2", "E0905"),
    ("seed=104", 'seed="#00' + 'ffff"', "E0001"),
])
def test_invalid_cinema_declarations(old, new, code):
    with pytest.raises(BeatError) as error:
        check(SOURCE.replace(old, new, 1), EVIDENCE)
    assert code in error.value.codes


def test_shutter_cli_rejects_invalid_samples(tmp_path, capsys):
    path = tmp_path / "scene.beat"
    path.write_text(SOURCE)
    assert main(["render", str(path), "--shutter-samples", "0"]) == 1
    assert "must be in 1..32" in capsys.readouterr().err
    assert main(["render", str(path), "--shutter-samples", "2", "--backend", "fframes"]) == 1
    assert "single welch3d browser video" in capsys.readouterr().err


@pytest.mark.parametrize(("samples", "mode"), [
    (1, "data_flow"), (3, "data_flow"), (1, "dust_drift"), (1, "chalk_wake"),
])
def test_native_webgpu_cinema_seek_matches_fresh_and_sequential(tmp_path, samples, mode):
    chrome = next((p for p in CHROME_CANDIDATES if Path(p).exists() or shutil.which(p)), None)
    if not chrome:
        pytest.skip("Chrome or Chromium required")
    deck, _ = check(SOURCE.replace("mode=data_flow", f"mode={mode}"), EVIDENCE)
    beat = deck.beats[0]
    body = stage_html(beat.card, 432, 576, beat.seconds, shutter_samples=samples)
    path = tmp_path / "cinema.html"
    browser = _ChromeCDP(chrome, 432, 576, webgpu=True)
    draw = "document.querySelector('[data-welch]').toDataURL()"
    audit = """
        window.contextCounts = { webgl: 0, webgl2: 0, webgpu: 0 };
        for (const canvas of [HTMLCanvasElement, OffscreenCanvas]) {
            const getContext = canvas.prototype.getContext;
            canvas.prototype.getContext = function(type, ...args) {
                if (type in window.contextCounts) window.contextCounts[type]++;
                return getContext.call(this, type, ...args);
            };
        }
    """
    html = f"<!doctype html><meta charset=utf-8><script>{audit}</script>{body}<script>{PAGE_SEEK_JS}</script>"
    path.write_text(html)
    sequential = path.with_name("sequential.html")
    sequential.write_text(html)
    try:
        browser.open(path)
        assert browser.evaluate("window.contextCounts") == {"webgl": 0, "webgl2": 0, "webgpu": 1}
        assert browser.evaluate("navigator.gpu && window.welchAdapter.isFallbackAdapter === false")
        first = browser.evaluate(draw)
        f = 11
        fresh = browser.evaluate(f"(window.seek({f}/60), {draw})")
        assert fresh != first
        assert browser.evaluate("""(() => {
            const canvas = document.querySelector('[data-welch]');
            const { data } = canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height);
            for (let i = 0; i < data.length; i += 4) {
                if (data[i] === 0 && data[i+1] === 255 && data[i+2] === 255) return false;
            }
            return true;
        })()""")
        browser.open(sequential)
        browser.evaluate(f"(() => {{ for(let i=1;i<={f};i++) window.seek(i/60); }})()")
        assert browser.evaluate(draw) == fresh
        assert browser.evaluate(f"(window.seek(2.5), window.seek({f}/60), {draw})") == fresh
        assert browser.evaluate(f"(window.seek(0), {draw})") == first
        assert browser.evaluate("window.studioError === undefined")
        assert browser.evaluate("window.contextCounts") == {"webgl": 0, "webgl2": 0, "webgpu": 1}
    finally:
        browser.close()


def test_render_shutter_samples_on_silent_portrait(tmp_path):
    if not shutil.which("ffmpeg") or not any(Path(p).exists() or shutil.which(p) for p in CHROME_CANDIDATES):
        pytest.skip("FFmpeg and Chrome required")
    shutil.copy2(EVIDENCE / "clarity_steering.json", tmp_path)
    deck = tmp_path / "cinema.beat"
    deck.write_text(SOURCE.replace('theme "welch3d"', 'theme "welch3d"\n  music none')
                    .replace("for 4s", "for 1.5s"))
    output = tmp_path / "cinema.mp4"
    assert main(["render", str(deck), "--shutter-samples", "3", "-o", str(output)]) == 0
    assert output.stat().st_size > 0
    receipt = json.loads(output.with_suffix(".manifest.json").read_text())["receipt"]
    assert receipt["video"] == "1080x1440@60"
    assert receipt["shutter_samples"] == "3"
    assert receipt["poster"]["ok"]
