"""Exercise the public script, checked output, and real seekable WebGPU scene."""

import json
import shutil
from pathlib import Path

import pytest

from explainer_dsl import effects, syntax, video
from explainer_dsl.checker import check
from explainer_dsl.cli import compile_file, main
from explainer_dsl.dataviz import (
    CHROME_CANDIDATES,
    PAGE_SEEK_JS,
    _card_html,
    _ChromeCDP,
)
from explainer_dsl.diagnostics import BeatError
from explainer_dsl.ir import swiss_beat_seconds
from explainer_dsl.parser import parse

EXAMPLE = Path(__file__).resolve().parents[1] / "examples/welch3d_clarity_steering.beat"


def test_new_portable_deck(tmp_path):
    out = tmp_path / "drafts" / "A new film.beat"
    args = ["new", "--template", "welch3d", str(out)]
    assert main(args) == 0
    deck, warnings = compile_file(out)
    assert not warnings
    assert deck.theme == "welch3d" and deck.aspect == "3:4"
    assert deck.voice == "science-female" and deck.tempo == 1
    assert [b.kind for b in deck.beats] == ["tensor_cube", "exploded_stack", "pipeline_flow", "bar_risers"]
    assert all(b.card["enter"] == "cut" for b in deck.beats)
    assert [b.card["studio"]["poster"] for b in deck.beats] == [True, False, False, False]
    assert deck.beats[0].card["studio"]["ratio"] == "4×"
    source = out.read_text()
    assert main(args) != 0
    assert out.read_text() == source
    out.with_suffix(".metrics.json").unlink()
    assert main(args) != 0
    assert not out.with_suffix(".metrics.json").exists()
    assert out.read_text() == source


def test_ast_to_render_handler(tmp_path):
    nodes = parse(EXAMPLE.read_text()).deck.stmts
    assert any(isinstance(n, syntax.Theme) and n.name == "welch3d" for n in nodes)
    assert any(isinstance(n, syntax.WelchStage) for n in nodes)
    deck, warnings = compile_file(EXAMPLE)
    assert not warnings
    built = effects.run(deck, video.Portrait(tmp_path / "out.mp4", render=False))
    deck_json = json.loads(built.files["deck"].read_text())
    assert deck_json["theme"] == "welch3d"
    cards = deck_json["cards"]
    assert cards[0]["studio"]["camera"]["yaw"] == 14
    assert cards[1]["studio"]["camera"]["yaw"] == -12
    assert cards[2]["studio"]["camera"]["yaw"] == 14
    assert cards[3]["studio"]["rows"][0]["symbol"] == "sliders"
    assert cards[4]["takeaway"] == "34.4% lower error"
    assert [row["display"] for row in cards[4]["studio"]["rows"]] == ["27.29", "17.90"]
    assert [row["value"] for row in cards[-1]["studio"]["rows"]] == [7.21, 2.96]
    assert cards[-1]["studio"]["rows"][1]["scale"] == pytest.approx(2.96 / 7.21)
    assert swiss_beat_seconds("bar_risers", 4.38) >= 4.38
    assert swiss_beat_seconds("hook", 4.38) == 3.4


@pytest.mark.parametrize(
    "left,right,ratio",
    [
        ((16, "GB"), (545, "KB"), 16_000_000 / 545),
        ((1.1, "M"), (5.1, "K"), 1100 / 5.1),
        ((1.1, "M tokens"), (5.1, "K tokens"), 1100 / 5.1),
        ((512, "KiB"), (2, "MiB"), 0.25),
    ],
)
def test_cubic_volume_from_compatible_units(tmp_path, left, right, ratio):
    path = tmp_path / "input.beat"
    assert main(["new", "--template", "welch3d", str(path)]) == 0
    data_path = path.with_suffix(".metrics.json")
    metrics = json.loads(data_path.read_text())
    for key, (value, unit) in zip(("before", "after"), (left, right)):
        metrics[key] = {"value": value, "unit": unit}
    data_path.write_text(json.dumps(metrics))
    deck, _ = compile_file(path)
    a, b = deck.beats[0].card["studio"]["rows"]
    assert (a["scale"] / b["scale"]) ** 3 == pytest.approx(ratio)
    assert max(a["scale"], b["scale"]) == 1
    assert deck.beats[0].grounded


@pytest.mark.parametrize(
    "old,new,code",
    [
        ('theme "welch3d"', 'theme "other"', "E0901"),
        ("emit portrait", "emit essay", "E0501"),
        ("welch_stage { camera_dolly(1.04, 14, 2) }", "welch_stage", "E0002"),
        ("camera_dolly(1.04, 14, 2)", "camera_dolly(1, 0, 0)", "E0601"),
        ("camera_dolly(1.04, 14, 2)", "camera_dolly(zoom=1, yaw=1, pitch=1, zoom=1)", "E0102"),
        ("camera_dolly(1.04, 14, 2)", "camera_dolly(1.09, 14, 2)", "E0901"),
        ("camera_dolly(1.04, 14, 2)", "camera_dolly(1, -19, 0)", "E0901"),
        ("camera_dolly(1.04, 14, 2)", "camera_dolly(1, 12, 7)", "E0901"),
        ("camera_dolly(1.04, 14, 2)", "camera_dolly(1, 12px, 2)", "E0901"),
        ("camera_dolly(1.04, 14, 2)", "camera_dolly(1, 12)", "E0901"),
        ("camera_dolly(1.04, 14, 2)", "camera_dolly(1, 12, 2); camera_dolly(1, 0, 0)", "E0102"),
        ('subtitle "your next lab result?"', "", "E0903"),
        ('subtitle "your next lab result?"', 'subtitle "Can Clarity predict"', "E0903"),
        ("ratio off", "enter wipe", "E0903"),
        ("ratio off", "motion: mask_rise enter", "E0103"),
        ("ratio off", "ratio 0", "E0105"),
        ("m.forecast.train cobalt", "16 cobalt", "E0308"),
        ("m.forecast.train cobalt", "m.forecast.train * 0 cobalt", "E0902"),
        ("m.forecast.train cobalt", "m.forecast.train * 100000000 cobalt", "E0903"),
        ("m.forecast.train cobalt", "m.intake.target cobalt", "E0305"),
        ("m.forecast.train cobalt", "m.forecast.train cyan", "E0105"),
        ("m.forecast.train cobalt", 'm.forecast.train "#00' + 'ffff"', "E0001"),
        ('cube "Training" m.forecast.train cobalt', "", "E0902"),
        ('layer "Context" "Past events" color=emerald', 'layer "" "History" emerald', "E0902"),
        ('"Where to start" color=amber face=sliders', '"Where to start" amber unknown', "E0105"),
        ('"Sample collected" color=cobalt', '"Sample collected"', "E0902"),
        ('bar "Generic" m.intake.generic amber', 'bar "Generic" 0 amber', "E0902"),
        ('takeaway "Generic took {m.intake.speedup}× as many steps."', "", "E0403"),
    ],
)
def test_bad_studio_declaration(old, new, code):
    source = EXAMPLE.read_text()
    assert old in source
    with pytest.raises(BeatError) as error:
        check(source.replace(old, new, 1), EXAMPLE.parent)
    assert code in error.value.codes


def test_cartridge_measurements_keep_units_and_subpercent_precision():
    deck, warnings = compile_file(EXAMPLE.with_name("welch3d_cartridgeboy.beat"))
    assert not warnings
    cards = [beat.card for beat in deck.beats]
    assert [row["display"] for row in cards[0]["studio"]["rows"]] == ["1,048,576 B", "335,984 B"]
    assert cards[0]["studio"]["ratio"] == "3.12×"
    assert "67.96%" in cards[0]["detail"]
    assert "0.0015%" in cards[3]["detail"]
    assert [row["display"] for row in cards[5]["studio"]["rows"]] == ["23,040", "5,760"]
    assert "1,548 B" in cards[-2]["takeaway"]
    assert [r["display"] for r in cards[-2]["studio"]["rows"]] == ["335,984 B", "337,532 B"]
    assert cards[-1]["takeaway"] == "59.7 frames per second"
    assert {item.kind for item in deck.evidence.values()} == {"metrics"}


def test_medgemma_specialist_and_shards_have_separate_comparisons():
    deck, warnings = compile_file(EXAMPLE.with_name("welch3d_font_compute_medgemma.beat"))
    assert not warnings
    base = deck.beats[0].card
    assert base["studio"]["ratio"] == "" and "29,330×" in base["detail"]
    assert [item["display"] for item in base["studio"]["rows"]] == ["16 GB", "545 KB"]
    assert [item["display"] for item in deck.beats[2].card["studio"]["rows"]] == ["75.9", "0.938"]
    assert deck.beats[-2].card["studio"]["ratio"] == "33×"
    assert "8.86B" in deck.beats[-1].card["takeaway"]


def test_frame_zero_and_nonmonotonic_seek(tmp_path):
    """The first decoded canvas has both lettering and geometry, and every shot moves."""
    chrome = next((p for p in CHROME_CANDIDATES if Path(p).exists() or shutil.which(p)), None)
    if not chrome:
        pytest.skip("Chrome or Chromium required")
    deck, _ = compile_file(EXAMPLE)
    browser = _ChromeCDP(chrome, 1080, 1440, webgpu=True)
    try:
        for i in (0, 1, 2, 4):
            beat = deck.beats[i]
            body, _ = _card_html(beat.card, "3:4", "v11", i, len(deck.beats), beat.seconds)
            path = tmp_path / f"scene{i}.html"
            path.write_text(f"<!doctype html><meta charset=utf-8>{body}<script>{PAGE_SEEK_JS}</script>")
            browser.open(path)
            if i == 0:
                counts = browser.evaluate("""(() => {
                    const c=document.querySelector('canvas').getContext('2d');
                    const p=c.getImageData(0,0,1080,1440).data;
                    let title=0, subtitle=0, cube=0;
                    for(let k=0; k<p.length; k+=4){
                        const y=Math.floor(k/4320);
                        if(y<160 && p[k]>210) title++;
                        if(y>160 && y<280 && p[k+1]>190 && p[k]<160) subtitle++;
                        if(y>550 && y<990 && p[k+2]>115 && p[k+2]>p[k]*1.5) cube++;
                    }
                    return [title, subtitle, cube];
                })()""")
                assert all(n > 10000 for n in counts), counts
            start = browser.evaluate("document.querySelector('canvas').toDataURL()")
            later = browser.evaluate("(window.seek(1.25), document.querySelector('canvas').toDataURL())")
            assert start != later
            assert browser.evaluate("(window.seek(0), document.querySelector('canvas').toDataURL())") == start
    finally:
        browser.close()
