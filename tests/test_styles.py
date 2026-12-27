"""Style selection, color contrast and browser-rendered Beat frames."""
import json
import shutil
from pathlib import Path
from xml.etree import ElementTree

import pytest

from explainer_dsl.checker import check
from explainer_dsl.cli import compile_file, main
from explainer_dsl.craft_checks import BANNED_CYAN, check_palette_contrast, contrast_ratio
from explainer_dsl.dataviz import (
    CHROME_CANDIDATES, PAGE_SEEK_JS, _ChromeCDP, _card_html, _page_css, render_dataviz_svg,
)
from explainer_dsl.demo_capture import WEBGL_AUDIT
from explainer_dsl.diagnostics import BeatError, Span
from explainer_dsl.effects import run
from explainer_dsl.ir import DATAVIZ_KINDS
from explainer_dsl.styles import STYLES
from explainer_dsl.video import Portrait, Square

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
NAMES = ("swiss", "obsidian", "hinoki", "braun", "glass", "riso", "xkcd", "3b1b", "welch")


def test_style_registry_and_unknown_style():
    assert set(STYLES) == set(NAMES)
    with pytest.raises(SystemExit) as exc:
        main(["render", str(EXAMPLES / "minimal.beat"), "--style", "missing"])
    assert exc.value.code == 2


@pytest.mark.parametrize("name", NAMES)
def test_readable_styles_and_chart_colors(name):
    colors = STYLES[name].colors
    assert not check_palette_contrast(colors, Span(1, 1, 2))
    for background in ("surface", "paper"):
        for text in ("ink", "grey", "accent_dark", "ok"):
            assert contrast_ratio(colors[text], colors[background]) >= 4.5
        assert contrast_ratio(colors["accent"], colors[background]) >= 3
    deck, _ = compile_file(EXAMPLES / "font_computers_v11.beat", style=name)
    charts = [b.card for b in deck.beats if b.kind in DATAVIZ_KINDS]
    assert len(charts) == 5
    for card in charts:
        svg = ElementTree.fromstring(render_dataviz_svg(card, style=name))
        labels = list(svg.iter("{http://www.w3.org/2000/svg}text"))
        assert labels and any(t.get("fill") == colors["ink"] for t in labels)
        for group in svg.iter("{http://www.w3.org/2000/svg}g"):
            rect = next((el for el in group if el.tag.rsplit("}", 1)[-1] in ("rect", "path")), None)
            if rect is not None:
                for text in group.findall("{http://www.w3.org/2000/svg}text"):
                    assert contrast_ratio(text.get("fill"), rect.get("fill")) >= 4.5


@pytest.mark.parametrize("name", NAMES)
def test_style_selection_preserves_evidence_and_content(name, tmp_path):
    path = EXAMPLES / "minimal.beat"
    out = tmp_path / "pitch.html"
    assert main(["build", str(path), "--style", name, "--target", "essay", "-o", str(out)]) == 0
    manifest = json.loads(out.with_suffix(".manifest.json").read_text())
    deck, _ = compile_file(path)
    assert manifest["receipt"]["style"] == name
    assert manifest["deck"] == deck.hash
    assert all(manifest["evidence"][key]["sha256"] == ev.sha256 for key, ev in deck.evidence.items())
    result = run(deck, Square(tmp_path / "pitch.mp4", style=name, render=False))
    lowered = json.loads(result.files["deck"].read_text())
    assert lowered["style"] == name
    assert [c["type"] for c in lowered["cards"]] == [b.kind for b in deck.beats]


@pytest.mark.render
def test_all_styles_in_chromium(tmp_path):
    chrome = next((c for c in CHROME_CANDIDATES if shutil.which(c)), None)
    if not chrome:
        pytest.skip("Chrome required to check rendered frames")
    browser = _ChromeCDP(chrome, 1080, 1080)
    try:
        deck, _ = compile_file(EXAMPLES / "font_computers_v11.beat")
        seen = set()
        legacy, _ = compile_file(EXAMPLES / "beat_ships.beat")
        for name in NAMES:
            css = _page_css(1080, 1080, name)
            for i, beat in enumerate(deck.beats):
                body, _ = _card_html(beat.card, "1:1", "v11", i, len(deck.beats), beat.seconds, style=name)
                frame = tmp_path / f"{name}-{i}.html"
                html = f"<!doctype html><style>{css}</style><body>{body}<script>{PAGE_SEEK_JS}</script>"
                assert BANNED_CYAN not in html.lower() and "\u2014" not in html
                frame.write_text(html)
                browser.open(frame)
                browser.evaluate("window.seek(1.35)")
                paper, ink, content, width, height = browser.evaluate("""(() => {
                    const stage = document.querySelector('.stage');
                    return [getComputedStyle(document.body).backgroundColor, getComputedStyle(document.body).color,
                            stage.innerText.trim(), stage.scrollWidth, stage.scrollHeight];
                })()""")
                seen.add((paper, ink))
                for role, actual in (("ink", ink), ("paper", paper)):
                    rgb = tuple(bytes.fromhex(STYLES[name].colors[role][1:]))
                    assert actual == f"rgb{rgb}"
                assert content and (width, height) == (1080, 1080)
                if beat.kind in DATAVIZ_KINDS:
                    assert browser.evaluate("document.querySelector('svg').getBoundingClientRect().height") > 200
            handler = Square(tmp_path / "legacy.mp4", style=name, render=False)
            run(legacy, handler)
            cards = handler.lowered()["cards"]
            for i, card in enumerate(cards):
                kind = card["type"]
                if kind not in ("proof", "code", "flow", "split", "rank"):
                    continue
                body, _ = _card_html(card, "1:1", "v11", i, len(cards), 2, style=name)
                frame = tmp_path / f"{name}-legacy-{i}.html"
                frame.write_text(f"<!doctype html><style>{css}</style><body>{body}<script>{PAGE_SEEK_JS}</script>")
                browser.open(frame)
                if kind in ("proof", "split"):
                    assert browser.evaluate("[...document.images].filter(img=>img.naturalWidth>0).length") == (2 if kind == "split" else 1)
                else:
                    text = browser.evaluate("document.body.innerText")
                    values = {"code": card.get("lines"), "flow": card.get("nodes"),
                              "rank": [r["label"] for r in card.get("bars", [])]}
                    assert all(value.strip() in text for value in values[kind])
        assert len(seen) == len(NAMES)
    finally:
        browser.close()


@pytest.mark.parametrize("name", ["xkcd", "3b1b", "welch"])
def test_one_line_style_reaches_video_and_print(name, tmp_path):
    path = EXAMPLES / "style_switch.beat"
    original, _ = compile_file(path)
    source = path.read_text().replace('style "xkcd"', f'style "{name}"')
    deck, _ = check(source, EXAMPLES)
    assert deck.style == name and deck.theme is None
    assert deck.hash == original.hash
    assert deck.evidence == original.evidence
    built = run(deck, Portrait(tmp_path / "switch.mp4", render=False))
    lowered = json.loads(built.files["deck"].read_text())
    assert lowered["style"] == name
    assert lowered["aspect"] == "3:4"
    assert lowered["cards"] == [beat.card for beat in original.beats]
    assert check(source, EXAMPLES, style="swiss")[0].style == "swiss"
    essay = tmp_path / f"{name}.html"
    draft = tmp_path / "switch.beat"
    draft.write_text(source.replace("evidence/", str(EXAMPLES / "evidence") + "/"))
    assert main(["build", str(draft), "--target", "essay", "-o", str(essay)]) == 0
    assert json.loads(essay.with_suffix(".manifest.json").read_text())["receipt"]["style"] == name


def test_visual_and_studio_directives_are_independent():
    source = (EXAMPLES / "welch3d_clarity_steering.beat").read_text()
    deck, _ = check(source.replace('theme "welch3d"', 'theme "welch3d"; style "welch"'), EXAMPLES)
    assert deck.theme == "welch3d" and deck.style == "welch"
    source = (EXAMPLES / "style_switch.beat").read_text()
    assert check(source.replace('style "xkcd"', 'theme "3b1b"'), EXAMPLES)[0].style == "3b1b"
    for directive, code in [('style "other"', "E0901"), ('style "welch"; theme "xkcd"', "E0102")]:
        with pytest.raises(BeatError) as exc:
            check(source.replace('style "xkcd"', directive), EXAMPLES)
        assert code in exc.value.codes


@pytest.mark.render
def test_illustrated_frames_seek_exactly(tmp_path):
    chrome = next((c for c in CHROME_CANDIDATES if shutil.which(c)), None)
    if not chrome:
        pytest.skip("Chrome required for frame comparisons")
    browser = _ChromeCDP(chrome, 1080, 1440)
    try:
        deck, _ = compile_file(EXAMPLES / "style_switch.beat")
        edu, _ = compile_file(EXAMPLES / "templates_20_showcase.beat")
        equation = next(b for b in edu.beats if b.kind == "equation_morph")
        for beat in (deck.beats[1], deck.beats[2], equation):
            frames = set()
            for name in ("xkcd", "3b1b", "welch"):
                body, _ = _card_html(beat.card, "3:4", "v11", beat.index, len(deck.beats), beat.seconds, style=name)
                html = (f"<!doctype html><meta charset=utf-8><script>{WEBGL_AUDIT}</script>"
                        f"<style>{_page_css(1080, 1440, name)}</style><body>{body}<script>{PAGE_SEEK_JS}</script>")
                for mode in ("direct", "sequential"):
                    path = tmp_path / f"{name}-{beat.kind}-{mode}.html"
                    path.write_text(html)
                    browser.open(path)
                    first = 23 if mode == "direct" else 1
                    browser.evaluate(f"for (let i={first}; i<=23; i++) window.seek(i/60)")
                    browser.shot(path.with_suffix(".png"))
                    assert browser.evaluate("window.beatWebGLAttempts") == 0
                    if mode == "direct":
                        direct = path.with_suffix(".png").read_bytes()
                        frames.add(direct)
                    else:
                        assert path.with_suffix(".png").read_bytes() == direct, (name, beat.kind)
            assert len(frames) == 3
    finally:
        browser.close()
