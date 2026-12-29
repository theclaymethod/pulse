"""Exercise the public script, checked output, and real seekable WebGPU scene."""

import json
import shutil
from pathlib import Path

import pytest

from pulse_deck import effects, syntax, video
from pulse_deck.cli import compile_file, main
from pulse_deck.dataviz import (
    CHROME_CANDIDATES,
    PAGE_SEEK_JS,
    _card_html,
    _ChromeCDP,
)
from pulse_deck.ir import swiss_beat_seconds
from pulse_deck.parser import parse

EXAMPLE = Path(__file__).resolve().parents[1] / "examples/welch3d_clarity_steering.pulse"


def test_new_portable_deck(tmp_path):
    out = tmp_path / "drafts" / "A new film.pulse"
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
            body = _card_html(beat.card, "3:4", "v11", i, len(deck.beats), beat.seconds)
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
