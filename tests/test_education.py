"""Compile, lower and inspect the same educational deck shipped to authors."""

import hashlib
import json
import shutil
from pathlib import Path
from xml.etree import ElementTree

import pytest

from explainer_dsl.checker import check
from explainer_dsl.cli import main
from explainer_dsl.craft_checks import BANNED_CYAN, contrast_ratio
from explainer_dsl.dataviz import (
    CHROME_CANDIDATES,
    PAGE_SEEK_JS,
    _card_html,
    _ChromeCDP,
    _page_css,
    render_dataviz_svg,
)
from explainer_dsl.diagnostics import BeatError
from explainer_dsl.educational_svg import (
    BLUE,
    GRAY,
    GREEN,
    INK,
    PAPER,
    RED,
    WHITE,
    YELLOW,
)
from explainer_dsl.effects import run
from explainer_dsl.geometry import ASPECT_DIMS, safe_box
from explainer_dsl.ir import EDUCATION_KINDS
from explainer_dsl.pages import Essay
from explainer_dsl.video import Landscape, Reel, Square

SOURCE = Path(__file__).parents[1] / "examples/templates_20_showcase.beat"


@pytest.fixture(scope="module")
def deck():
    compiled, warnings = check(SOURCE.read_text(), SOURCE.parent)
    assert not warnings
    return compiled


def test_showcase_cli_and_provenance(deck, tmp_path):
    assert main(["check", str(SOURCE)]) == 0
    assert len(EDUCATION_KINDS) >= 20
    assert {b.kind for b in deck.beats[1:]} == set(EDUCATION_KINDS)
    evidence = SOURCE.parent / "evidence/font_benchmarks.json"
    digest = hashlib.sha256(evidence.read_bytes()).hexdigest()
    receipt = next(b for b in deck.beats if b.kind == "citation_strip")
    assert receipt.grounded and receipt.card["digests"] == [digest]
    essay = tmp_path / "essay.html"
    assert run(deck, Essay(essay)).ok
    html = essay.read_text()
    assert digest[:12] in html
    assert all(b.card["title"] in html for b in deck.beats[1:])


@pytest.mark.parametrize("kind", EDUCATION_KINDS)
@pytest.mark.parametrize("aspect", ASPECT_DIMS)
def test_print_and_motion_svg(deck, kind, aspect):
    card = next(b.card for b in deck.beats if b.kind == kind)
    _, _, w, h = safe_box(aspect)
    for animate in (False, True):
        svg = render_dataviz_svg(card, w, h, animate=animate)
        root = ElementTree.fromstring(svg)
        assert (int(root.get("width")), int(root.get("height"))) == (w, h)
        assert card["title"] in "".join(root.itertext())
        assert ("animation:" in svg) == animate
        assert chr(0x2014) not in svg and BANNED_CYAN not in svg.lower()


@pytest.mark.parametrize(
    "original,bad,code",
    [
        ("active 2", "active 0", "E0105"),
        ("active 2", "active 1.5", "E0105"),
        ('row "Sensor"', 'row "Sensor" 2', "E0105"),
        ('row "Decode"\n    row "Shape"', "", "E0206"),
        ("chosen yes", "chosen maybe", "E0105"),
        ('row "Client" 2', 'row "Client" 1', "E0105"),
        ('row "Alpha" no yes yes', 'row "Alpha" no yes', "E0105"),
        ("stat m.fps_trend.s4", "stat 50", "E0308"),
        ("goal m.bounds.fps_max", "goal m.bridge.raw_kb", "E0305"),
        ("goal m.bounds.fps_max", "goal m.fps_trend.s0", "E0105"),
        ("bearing route.bearing", "bearing m.bridge.raw_kb", "E0105"),
        ('row "Ship" m.bridge.shipped_kb', 'row "Ship" m.bridge.raw_kb', "E0105"),
        (
            'row "Student" m.pareto.student_acc',
            'row "Student" m.bridge.raw_kb',
            "E0105",
        ),
        ('source "font_benchmarks.json"', "", "E0105"),
        ('verdict "Testable"', 'verdict ""', "E0201"),
    ],
)
def test_reject_invalid_arguments(original, bad, code):
    with pytest.raises(BeatError) as error:
        check(SOURCE.read_text().replace(original, bad, 1), SOURCE.parent)
    assert code in error.value.codes


def test_text_contrast():
    for ink in (INK, BLUE, GREEN, GRAY, RED):
        for background in (PAPER, WHITE):
            assert contrast_ratio(ink, background) >= 4.5
    for ink in (INK, BLUE, RED, GREEN):
        assert contrast_ratio(ink, YELLOW) >= 4.5


@pytest.mark.render
@pytest.mark.parametrize(
    "handler,aspect", [(Square, "1:1"), (Reel, "9:16"), (Landscape, "16:9")]
)
def test_seek_real_video_frames_inside_safe_box(deck, tmp_path, handler, aspect):
    chrome = next((c for c in CHROME_CANDIDATES if shutil.which(c)), None)
    if not chrome:
        pytest.skip("Chrome or Chromium required")
    out = tmp_path / "video.mp4"
    run(deck, handler(out, render=False))
    lowered = json.loads(out.with_suffix(".deck.json").read_text())
    assert lowered["aspect"] == aspect
    cards = lowered["cards"][1:]
    w, h = ASPECT_DIMS[aspect]
    x, y, sw, sh = safe_box(aspect)
    browser = _ChromeCDP(chrome, w, h)
    try:
        for i, card in enumerate(cards):
            body, _ = _card_html(card, aspect, "v11", i, len(cards), card["seconds"])
            path = tmp_path / f"card{i}.html"
            path.write_text(
                f'<!doctype html><meta charset="utf-8"><style>{_page_css(w, h)}</style><body>{body}<script>{PAGE_SEEK_JS}</script>'
            )
            browser.open(path)
            for t in (0.08, 0.48, 1.4):
                browser.evaluate(f"window.seek({t})")
                outside = browser.evaluate(f"""[...document.querySelectorAll('.stage > svg :is(text,rect,line,circle,ellipse,polygon,path)')]
                    .filter(el=>{{
                        let r=el.getBoundingClientRect();
                        return r.left<{x} || r.top<{y} || r.right>{x + sw} || r.bottom>{y + sh}
                    }}).map(el=>el.outerHTML)""")
                assert not outside, (card["type"], t, outside)
            assert (
                browser.evaluate("document.querySelector('svg text').textContent")
                == card["title"]
            )
    finally:
        browser.close()
