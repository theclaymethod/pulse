"""Style selection, color contrast and browser-rendered Beat frames."""
import json
import shutil
import subprocess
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
from explainer_dsl.motion import build_xfade_filter
from explainer_dsl.motifs import MOTIFS, PLAIN, motif_for
from explainer_dsl.styles import STYLES
from explainer_dsl.video import Portrait, Square

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
ILLUSTRATED = ("xkcd", "3b1b", "welch", "kurzgesagt", "mustard", "branch", "codingtrain", "fireship")
EDITORIAL = ("vox", "wendover")
NAMES = ("real_engineering", "swiss", "obsidian", "hinoki", "braun", "glass", "riso", *ILLUSTRATED, *EDITORIAL)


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
    # Only documentary defaults can change the voice and timing of an unstyled deck.
    expected = compile_file(path, style=name)[0] if name == "real_engineering" else deck
    assert manifest["deck"] == expected.hash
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
                    # Comic lettering sets the same words in capitals.
                    assert all(value.strip().casefold() in text.casefold() for value in values[kind])
        assert len(seen) == len(NAMES)
    finally:
        browser.close()


@pytest.mark.parametrize("name", [*ILLUSTRATED, *EDITORIAL])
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


def _cyan_pixels(shot: Path) -> int:
    rgb = subprocess.run(["ffmpeg", "-v", "error", "-i", str(shot), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    found, at = 0, rgb.find(b"\0\xff\xff")
    while at >= 0:
        found += at % 3 == 0
        at = rgb.find(b"\0\xff\xff", at + 1)
    return found


@pytest.mark.render
@pytest.mark.parametrize("name", [*ILLUSTRATED, *EDITORIAL])
def test_styled_frames_seek_exactly(name, tmp_path):
    chrome = next((c for c in CHROME_CANDIDATES if shutil.which(c)), None)
    if not chrome:
        pytest.skip("Chrome required for frame comparisons")
    deck, _ = compile_file(EXAMPLES / "style_switch.beat")
    edu, _ = compile_file(EXAMPLES / "templates_20_showcase.beat")
    maps, _ = compile_file(EXAMPLES / "pacific.beat")
    charts, _ = compile_file(EXAMPLES / "font_computers_v11.beat")
    minimal, _ = compile_file(EXAMPLES / "minimal.beat")
    beats = (*deck.beats, *(next(b for b in source.beats if b.kind == kind) for source, kind in (
        (edu, "equation_morph"), (charts, "bar_compare"), (minimal, "callout"))), *maps.beats[1:3])
    browser = _ChromeCDP(chrome, 1080, 1440)
    try:
        for beat in beats:
            body, _ = _card_html(beat.card, "3:4", "v11", beat.index, len(deck.beats), beat.seconds, style=name)
            html = (f"<!doctype html><meta charset=utf-8><script>{WEBGL_AUDIT}</script>"
                    f"<style>{_page_css(1080, 1440, name)}</style><body>{body}<script>{PAGE_SEEK_JS}</script>")
            assert BANNED_CYAN not in html.lower() and "\u2014" not in html
            path = tmp_path / f"{beat.kind}.html"
            path.write_text(html)
            shot = path.with_suffix(".png")
            direct = {}
            geography = beat.kind in ("map", "route_map")
            keyframes = (15, 23, 41, 48, 102) if geography else (23, 41)
            for at in keyframes:
                browser.open(path)
                browser.evaluate(f"window.seek({at}/60)")
                browser.shot(shot)
                direct[at] = shot.read_bytes()
            assert _cyan_pixels(shot) == 0, (name, beat.kind)
            browser.open(path)
            # Paint between seeks, as an export does, so stale rasters would show up.
            reverse = (48, 102, 1, 48, 15, 102) if geography else ()
            for at in (*range(1, 42), *reverse):
                browser.evaluate(f"window.seek({at}/60)")
                if at in direct or at % 8 == 0:
                    browser.shot(shot)
                if at in direct:
                    assert shot.read_bytes() == direct[at], (name, beat.kind, at)
            assert browser.evaluate("window.beatWebGLAttempts") == 0
            if name == "welch" and beat.kind == "hook":
                turned = {browser.evaluate(f"window.seek({at}) && document.querySelector('[data-orbit] path').getAttribute('d')") for at in (.2, .6, .2)}
                assert len(turned) == 2
    finally:
        browser.close()


def test_every_illustrated_scene_has_its_own_drawing():
    deck, _ = compile_file(EXAMPLES / "style_switch.beat")
    for beat in deck.beats:
        assert len({_scene(beat.card, name) for name in ILLUSTRATED}) == len(ILLUSTRATED), beat.kind


def test_motifs_cover_every_semantic_role():
    assert set(MOTIFS) == {*ILLUSTRATED, *EDITORIAL, "real_engineering"}
    assert "flow" in MOTIFS["real_engineering"].casts
    for name in ILLUSTRATED:
        motif = MOTIFS[name]
        assert set(motif.casts) == {"hook", "callout", "flag", "delta", "stamp", "flow"}
        assert set(motif.annotations) == {"spark_trend", "bar_compare"}
    assert all(motif_for(name) is PLAIN for name in (None, *set(NAMES) - set(MOTIFS)))


def test_illustrated_type_is_embedded_and_licensed():
    faces = Path(__file__).resolve().parents[1] / "explainer_dsl" / "faces"
    bundled = {name for name in NAMES if STYLES[name].faces}
    assert bundled == {"xkcd", "3b1b", "welch", "fireship"}
    for name in NAMES:
        sheet = STYLES[name].stylesheet()
        assert sheet.count("@font-face") == len(STYLES[name].faces) and "url(http" not in sheet
        assert ("url(data:font/woff2;base64," in sheet) == (name in bundled)
    for family in ("serif", "sans", "display", "code"):
        assert "SIL OPEN FONT LICENSE" in (faces / f"{family}.LICENSE").read_text().upper()


def _scene(card, style):
    return _card_html(card, "3:4", "v11", 0, 1, 2.0, style=style, structured=True)[0]


def test_motif_overrides_stay_optional_and_checked():
    source = (EXAMPLES / "style_switch.beat").read_text()
    hook = 'hook "Can TypeMan run *smoother?*" { for 1.4s'
    plain, _ = check(source, EXAMPLES)
    assert all("motif" not in beat.card for beat in plain.beats)
    posed, _ = check(source.replace(hook, hook + '; motif pose="think" figure="ponytail"'), EXAMPLES)
    assert posed.beats[0].card["motif"] == {"pose": "think", "figure": "ponytail"}
    drawings = {who: _scene({**plain.beats[0].card, "motif": {"figure": who, "pose": "sit"}}, "xkcd")
                for who in ("cueball", "megan", "ponytail", "blackhat")}
    assert len(set(drawings.values())) == 4
    assert _scene(posed.beats[0].card, "xkcd") != _scene(plain.beats[0].card, "xkcd")
    for style in (*(name for name in ILLUSTRATED if name != "xkcd"), "swiss"):
        assert _scene(posed.beats[0].card, style) == _scene(plain.beats[0].card, style)

    quiet, _ = check(source.replace("music none", "music none\n  motif off"), EXAMPLES)
    for style in ILLUSTRATED:
        for before, after in zip(plain.beats, quiet.beats):
            if before.kind != "spark_trend":
                assert f"motif-{style}" in _scene(before.card, style)
            assert f"motif-{style}" not in _scene(after.card, style)
    noted, _ = check(source.replace("*may differ.*\" { for 1.5s", "*may differ.*\" { for 1.5s; motif note=\"batteries not included\""), EXAMPLES)
    assert "BATTERIES NOT INCLUDED" in _scene(noted.beats[4].card, "xkcd")

    birds, _ = check(source.replace(hook, hook + '; motif bird="pink" mood="cheer" craft="delta"'), EXAMPLES)
    for style in ("kurzgesagt", "mustard"):
        assert _scene(birds.beats[0].card, style) != _scene(plain.beats[0].card, style)
    assert _scene(birds.beats[0].card, "xkcd") == _scene(plain.beats[0].card, "xkcd")

    for bad, code in (('motif pose="moonwalk"', "E0105"), ('motif hat="red"', "E0103"), ("motif", "E0105"),
                      ('motif pose="think" pose="shrug"', "E0105")):
        with pytest.raises(BeatError) as exc:
            check(source.replace(hook, f"{hook}; {bad}"), EXAMPLES)
        assert code in exc.value.codes


# Sample every drawn limb and compare it with the glyph boxes and the data line.
COLLISIONS = """(() => {
  const points = path => {
    const at = path.getScreenCTM(), length = path.getTotalLength();
    return Array.from({length: Math.ceil(length / 5) + 1}, (_, i) => path.getPointAtLength(i * 5).matrixTransform(at));
  };
  const words = [], walk = document.createTreeWalker(document.querySelector('.stage'), NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) {
    if (!walk.currentNode.data.trim() || walk.currentNode.parentElement.closest('style')) continue;
    const range = document.createRange();
    range.selectNodeContents(walk.currentNode);
    for (const box of range.getClientRects()) words.push([box, walk.currentNode.data]);
  }
  const limbs = [...document.querySelectorAll('.figure path')].flatMap(points);
  const data = [...document.querySelectorAll('.stage path[pathLength]')].filter(p => !p.closest('.motif-xkcd, .notes')).slice(0, 1).flatMap(points);
  const clipped = words.filter(([b]) => b.left < 0 || b.top < 0 || b.right > innerWidth || b.bottom > innerHeight).map(w => w[1]);
  const struck = words.filter(([b]) => limbs.some(p => p.x > b.left && p.x < b.right && p.y > b.top + b.height * .2 && p.y < b.bottom - b.height * .2)).map(w => w[1]);
  const crossed = limbs.some(p => data.some(q => Math.hypot(p.x - q.x, p.y - q.y) < 6));
  return {limbs: limbs.length, clipped, struck, crossed};
})()"""


@pytest.mark.render
def test_figures_never_touch_words_or_data(tmp_path):
    chrome = next((c for c in CHROME_CANDIDATES if shutil.which(c)), None)
    if not chrome:
        pytest.skip("Chrome required to measure drawn figures")
    deck, _ = compile_file(EXAMPLES / "style_switch.beat")
    trend = deck.beats[1].card
    shapes = {"falling": (58, 44, 41, 33, 31), "peaked": (34, 58, 36, 41, 35), "dipped": (55, 34, 32, 45, 57)}
    cards = [beat.card for beat in deck.beats] + [
        {**trend, "points": [{**point, "value": value} for point, value in zip(trend["points"], values)]} for values in shapes.values()]
    for aspect, size in (("3:4", (1080, 1440)), ("4:5", (1080, 1350)), ("1:1", (1080, 1080))):
        browser = _ChromeCDP(chrome, *size)
        try:
            css = _page_css(*size, "xkcd")
            for i, card in enumerate(cards):
                body, _ = _card_html(card, aspect, "v11", i, len(cards), 2.0, style="xkcd", structured=True)
                frame = tmp_path / f"{size[1]}-{i}.html"
                frame.write_text(f"<!doctype html><meta charset=utf-8><style>{css}</style><body>{body}<script>{PAGE_SEEK_JS}</script>")
                browser.open(frame)
                browser.evaluate("window.seek(1.5)")
                found = browser.evaluate(COLLISIONS)
                assert found["limbs"], (aspect, i, card["type"], "no figure")
                assert not found["clipped"] and not found["struck"] and not found["crossed"], (aspect, i, card["type"], found)
        finally:
            browser.close()
# Text the viewer reads must stay on the page and off other text.
LETTERING = """(() => {
  const words = [], walk = document.createTreeWalker(document.querySelector('.stage'), NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) {
    const node = walk.currentNode;
    if (!node.data.trim() || node.parentElement.closest('style,[aria-hidden="true"]:not(svg)')) continue;
    const range = document.createRange();
    range.selectNodeContents(node);
    for (const b of range.getClientRects()) words.push([b.left, b.top + b.height * .24, b.right, b.bottom - b.height * .24, node.data, node.parentElement.closest('text,.hero,.bigstat,h1')]);
  }
  const clipped = words.filter(([l, t, r, b]) => l < 0 || t < 0 || r > innerWidth || b > innerHeight).map(w => w[4]);
  const struck = words.flatMap((a, i) => words.slice(i + 1)
    .filter(b => a[5] !== b[5] && Math.min(a[2], b[2]) - Math.max(a[0], b[0]) > 2 && Math.min(a[3], b[3]) - Math.max(a[1], b[1]) > 2)
    .map(b => [a[4], b[4]]));
  return {count: words.length, clipped, struck};
})()"""


@pytest.mark.render
@pytest.mark.parametrize("name", ["kurzgesagt", "mustard", "branch", "codingtrain", "fireship"])
def test_lettering_stays_clear_in_every_aspect(name, tmp_path):
    chrome = next((c for c in CHROME_CANDIDATES if shutil.which(c)), None)
    if not chrome:
        pytest.skip("Chrome required to measure lettering")
    deck, _ = compile_file(EXAMPLES / "style_switch.beat")
    charts, _ = compile_file(EXAMPLES / "font_computers_v11.beat")
    trend = deck.beats[1].card
    shapes = ((58, 44, 41, 33, 31), (34, 58, 36, 41, 35), (55, 34, 32, 45, 57))
    cards = [beat.card for beat in deck.beats] + [beat.card for beat in charts.beats if beat.kind in ("bar_compare", "spark_trend")] + [
        {**trend, "points": [{**point, "value": value} for point, value in zip(trend["points"], values)]} for values in shapes]
    for aspect, size in (("3:4", (1080, 1440)), ("4:5", (1080, 1350)), ("1:1", (1080, 1080)), ("9:16", (1080, 1920)), ("16:9", (1920, 1080))):
        browser = _ChromeCDP(chrome, *size)
        try:
            css = _page_css(*size, name)
            for i, card in enumerate(cards):
                body, _ = _card_html(card, aspect, "v11", i, len(cards), 2.0, style=name, structured=True)
                frame = tmp_path / f"{size[1]}-{i}.html"
                frame.write_text(f"<!doctype html><meta charset=utf-8><style>{css}</style><body>{body}<script>{PAGE_SEEK_JS}</script>")
                browser.open(frame)
                browser.evaluate("window.seek(1.5)")
                found = browser.evaluate(LETTERING)
                assert found["count"] and not found["clipped"] and not found["struck"], (aspect, i, card["type"], found)
        finally:
            browser.close()


def test_scenes_without_a_named_transition_cut_when_defaults_are_off():
    scenes = [({"type": "hook"}, 114), ({"type": "spark_trend"}, 120), ({"type": "delta", "transition": "slideup"}, 96)]
    timeline, start = [], 0
    for card, frames in scenes:
        timeline.append({"card": card, "start": start, "frames": frames})
        start += frames
    _, plan = build_xfade_filter(timeline, default_enabled=False)
    assert [entry["transition"] for entry in plan] == ["cut", "cut", "slideup"]
    _, plan = build_xfade_filter(timeline)
    assert [entry["transition"] for entry in plan] == ["cut", "smoothleft", "slideup"]


def test_documentary_shorthand_in_both_front_ends(tmp_path):
    from explainer_dsl.json_checker import load_checked_json

    source = tmp_path / "ready.beat"
    assert main(["new", "--template", "real_engineering", str(source)]) == 0
    assert main(["new", "--template", "real_engineering", str(source)]) == 1
    deck, warnings = compile_file(source)
    assert not warnings and deck.style == "real_engineering"
    assert (deck.voice, deck.tempo) == ("studio-narrator", 1)
    assert deck.beats[1].kind == "flow" and deck.beats[-1].kind == "stamp"
    sheet = deck.beats[-1]
    assert not sheet.say and sheet.seconds >= 3
    path = tmp_path / "short.json"
    data = {"cards": [
        {"type": "exploded_layers", "layers": ["Source", "Checks", "Frames"], "say": "Look inside."},
        {**sheet.card, "type": "spec_sheet"},
    ]}
    del data["cards"][1]["seconds"]
    path.write_text(json.dumps(data))
    checked, errors = load_checked_json(path, style=deck.style)
    assert not errors
    assert checked["voice"] == {"name": deck.voice, "tempo": deck.tempo}
    assert checked["cards"][0]["nodes"] == deck.beats[1].card["nodes"]
    assert checked["cards"][-1] == sheet.card
    assert main(["check-json", str(path), "--style", deck.style]) == 0
    data["voice"] = {"name": "v3"}
    path.write_text(json.dumps(data))
    assert any(e.path == "voice.name" for e in load_checked_json(path, style=deck.style)[1])


@pytest.mark.render
@pytest.mark.parametrize("aspect,height", [("1:1", 1080), ("4:5", 1350), ("3:4", 1440)])
def test_documentary_screenshot_and_labels_fit(tmp_path, aspect, height):
    chrome = next((c for c in CHROME_CANDIDATES if shutil.which(c)), None)
    if not chrome:
        pytest.skip("Chrome required for layout checks")
    deck, _ = compile_file(EXAMPLES / "real_engineering.beat")
    browser = _ChromeCDP(chrome, 1080, height)
    try:
        shot = deck.beats[2].card
        legacy = {k: v for k, v in shot.items() if k != "plate"}
        for i, card in enumerate([legacy, shot, deck.beats[1].card, deck.beats[-1].card]):
            body, _ = _card_html(card, aspect, "v11", i, 4, 3, style=deck.style)
            page = tmp_path / f"frame{i}.html"
            page.write_text(f"<!doctype html><meta charset=utf-8><script>{WEBGL_AUDIT}</script>"
                            f"<style>{_page_css(1080, height, deck.style)}</style>{body}<script>{PAGE_SEEK_JS}</script>")
            browser.open(page)
            browser.evaluate("window.seek(2.5)")
            assert browser.evaluate("window.beatWebGLAttempts") == 0
            assert not browser.evaluate(COLLISIONS)["clipped"]
            if card["type"] == "proof":
                width, gap, bottom = browser.evaluate("""(() => {
                    const r = document.querySelector('.plate, .media img').getBoundingClientRect();
                    return [r.width, r.top - document.querySelector('h1,.mid').getBoundingClientRect().bottom,
                            innerHeight - r.bottom];
                })()""")
                assert .92 <= width / 1080 <= .96 and gap > 0 and bottom >= 40
    finally:
        browser.close()
