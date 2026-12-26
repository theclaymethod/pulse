"""Exercise real checked Beat programs through the seekable Chromium renderer."""
import json
import math
import shutil
from pathlib import Path

import pytest
from conftest import BASE, edit

from explainer_dsl import syntax as s
from explainer_dsl.checker import check
from explainer_dsl.dataviz import CHROME_CANDIDATES, FPS, PAGE_SEEK_JS, _card_html, _ChromeCDP, _page_css
from explainer_dsl.effects import run
from explainer_dsl.ir import Spring, Stagger
from explainer_dsl.kinetic import PRIMITIVES, bind_motion
from explainer_dsl.parser import parse
from explainer_dsl.video import Portrait, Square

EXAMPLES = Path(__file__).parents[1] / "examples"


def hook(motion: str) -> str:
    return edit('{ say "This deck', '{ motion: ' + motion + '; say "This deck')


def test_parser_preserves_named_options_and_source_locations():
    program = parse(hook('word_slam on=word("deck") stagger(60ms, from=center)'))
    prop = program.deck.stmts[2].props[0]
    primitive, cue, stagger = prop.items
    assert primitive.path == ("word_slam",)
    assert isinstance(cue, s.Named) and cue.name == "on" and cue.value.args[0].value == "deck"
    assert cue.span.line == 4
    assert stagger.args[0].unit == "ms"
    assert stagger.args[1].name == "from" and stagger.args[1].value.path == ("center",)


def test_motion_ir_is_part_of_identity_and_render_show(accepts, tmp_path):
    source = hook("mask_rise at=150ms stagger(60, from=end) ease=spring(225, 24, 1.5)")
    deck = accepts(source)
    first = deck.beats[0]
    motion, = first.motion
    assert motion.kind == "mask_rise" and motion.at == 0.15
    assert motion.stagger == Stagger(60, "end") and motion.spring == Spring(225, 24, 1.5)
    other = accepts(source.replace("225", "226"))
    assert deck.hash != other.hash and first.id != other.beats[0].id
    assert deck.beats[1].id == other.beats[1].id
    built = run(deck, Square(tmp_path / "video.mp4", render=False))
    cards = json.loads(built.files["deck"].read_text())["cards"]
    assert cards[0]["motion"][0]["spring"] == {"stiffness": 225, "damping": 24, "mass": 1.5}
    assert "motion" not in cards[1]


def test_showcase_is_grounded_and_covers_all_primitives(tmp_path):
    deck, warnings = check((EXAMPLES / "kinetic_type_showcase.beat").read_text(), EXAMPLES)
    assert not warnings and deck.evidence_share >= 1 / 3
    assert (deck.voice, deck.tempo) == ("kinetic-creator", 1)
    assert {m.kind for beat in deck.beats for m in beat.motion} == set(PRIMITIVES)
    assert {m.cue for beat in deck.beats for m in beat.motion} == {"at", "enter", "word", "exit"}
    result = run(deck, Portrait(tmp_path / "showcase.mp4", render=False))
    data = json.loads(result.files["deck"].read_text())
    assert data["aspect"] == "3:4"
    interval, gaps, span, frames = [b.card["stat"] for b in deck.beats if "stat" in b.card]
    assert interval == "20ms" and gaps == "5" and span == "100ms" and frames == "54"
    cascade = deck.beats[3]
    assert cascade.motion[0].stagger.step_ms * (len(cascade.card["text"]) - 1) == 100
    assert int(frames) == FPS * 0.9


def test_word_cues_use_first_aligned_match_then_measured_proportion(accepts):
    deck = accepts(hook('word_slam on=word("DECK")'))
    card = dict(deck.beats[0].card, _voice_seconds=1.2)
    assert bind_motion(card, 1.6)[0]["at"] == pytest.approx(1.2 / 5)
    card["_word_timings"] = [{"word": " Deck,", "start": 0.17}, {"word": "deck", "start": 0.5}]
    assert bind_motion(card, 1.6)[0]["at"] == 0.17
    assert card["motion"][0]["at"] == 0


@pytest.mark.parametrize("decl,problem", [
    ("boing", "unknown motion primitive"),
    ("word_slam(5)", "no positional arguments"),
    ("word_slam ease=elastic", "easing"),
    ("word_slam ease=linear(4)", "easing"),
    ("word_slam ease=spring", "spring"),
    ("word_slam spring(10, 1)", "spring"),
    ("word_slam spring(0, 10, 1)", "stiffness"),
    ("word_slam spring(10, -1, 1)", "damping"),
    ("word_slam spring(10, 1, 0)", "mass"),
    ("word_slam spring(10s, 1, 1)", "unitless"),
    ("mask_rise stagger(60ms, from=outside)", "origin"),
    ("mask_rise stagger(-1)", "0..1000ms"),
    ("mask_rise stagger(1001ms)", "0..1000ms"),
    ("mask_rise stagger(0.1s)", "milliseconds"),
    ("char_cascade stagger(200ms)", "outside this beat"),
    ("split_reveal stagger(1)", "no words or letters"),
    ("word_slam enter exit", "duplicate"),
    ("word_slam at=0s enter", "one motion cue"),
    ("word_slam at=-0.1s", "inside"),
    ("word_slam at=99s", "inside"),
    ("mask_rise at=1", "s or ms"),
    ('word_slam on="deck"', 'word('),
    ('word_slam on=word("lost")', "match one word"),
    ("mask_rise duration=0ms", "duration"),
    ("camera_dolly(0, 2, -4)", "scale"),
    ("camera_dolly(1, 99999, 12)", "pan"),
    ("camera_dolly(1)", "pan_y"),
    ("path_draw(5)", "s or ms"),
    ("path_draw(-1s)", "duration"),
    ('path_draw(0.5s, "M0 0 L1")', "absolute"),
    ("morph_num", "stat"),
    ("word_slam delay=5ms", "unknown motion option"),
    ("word_slam; motion: split_reveal", "duplicate motion"),
])
def test_invalid_declarations_report_at_the_beat(rejects, decl, problem):
    assert problem in rejects(hook(decl), "E0701", 4).message


def test_word_cue_requires_narration(rejects):
    source = hook('mask_rise on=word("deck")').replace('say "This deck passed the typechecker."', "for 1.4s")
    assert "say" in rejects(source, "E0701").message


@pytest.fixture(scope="module")
def chrome():
    binary = next((c for c in CHROME_CANDIDATES if shutil.which(c)), None)
    if not binary:
        pytest.skip("Chromium is required for the renderer integration checks")
    browser = _ChromeCDP(binary, 1080, 1080)
    try:
        yield browser
    finally:
        browser.close()


def open_card(chrome, tmp_path, card, seconds=1.6):
    body, _ = _card_html(card, "1:1", "v11", 0, 1, seconds)
    page = tmp_path / "motion.html"
    page.write_text(f"<!doctype html><meta charset='utf-8'><style>{_page_css(1080, 1080)}</style>"
                    f"<body>{body}<script>{PAGE_SEEK_JS}</script>")
    chrome.open(page)


@pytest.mark.render
@pytest.mark.parametrize("damping", [12, 20, 25, 1000000])
def test_analytical_spring_regimes_in_emitted_js(accepts, chrome, tmp_path, damping):
    card = accepts(hook(f"word_slam spring(100, {damping}, 1)")).beats[0].card
    open_card(chrome, tmp_path, card)
    states = chrome.evaluate(f"""[0, .25, 1, .25].map(t =>
        oscillator(t, {{stiffness: 100, damping: {damping}, mass: 1}}))""")
    assert states[0] == [0, 0] and states[1] == states[3]
    x, v = states[1]
    if damping == 12:
        assert x == pytest.approx(1 - math.exp(-1.5) * (math.cos(2) + 0.75 * math.sin(2)))
        assert v == pytest.approx(12.5 * math.exp(-1.5) * math.sin(2))
    elif damping == 20:
        assert x == pytest.approx(1 - 3.5 * math.exp(-2.5))
        assert v == pytest.approx(25 * math.exp(-2.5))
    elif damping == 25:
        assert x == pytest.approx(1 + (math.exp(-5) - 4 * math.exp(-1.25)) / 3)
        assert v == pytest.approx(20 * (math.exp(-1.25) - math.exp(-5)) / 3)
    else:
        assert 0 < x < 0.001 and 0 < v < 0.001


@pytest.mark.render
@pytest.mark.parametrize("origin,visible", [("start", [0]), ("center", [1]), ("end", [2])])
def test_stagger_direction_in_browser(accepts, chrome, tmp_path, origin, visible):
    card = accepts(hook(f"word_slam stagger(100ms, from={origin})")).beats[0].card
    open_card(chrome, tmp_path, card)
    seen = chrome.evaluate("""window.seek(3/60);
        [...document.querySelectorAll('.hero span[style]')].flatMap((el,i) => +el.style.opacity > 0 ? [i] : [])""")
    assert seen == visible


@pytest.mark.render
@pytest.mark.parametrize("kind", ["word_slam", "mask_rise", "track_expand", "char_cascade", "split_reveal"])
def test_replay_returns_identical_pixels_after_a_backward_seek(accepts, chrome, tmp_path, kind):
    card = accepts(hook(f"{kind} at=0.1s duration=0.5s ease=linear; motion: mask_rise exit duration=0.3s")).beats[0].card
    open_card(chrome, tmp_path, card)
    shots = []
    for i, frame in enumerate([18, 52, 93, 0, 18]):
        chrome.evaluate(f"window.seek({frame}/60)")
        path = tmp_path / f"frame{i}.png"
        chrome.shot(path)
        shots.append(path.read_bytes())
    assert shots[0] == shots[-1]
    assert len(set(shots[:3])) == 3


@pytest.mark.render
def test_counter_and_path_seek_before_during_after_and_back(accepts, chrome, tmp_path):
    src = edit("stat m.tests.passed;", "stat m.tests.passed; motion: morph_num at=0.2s duration=1s ease=linear; "
               "motion: path_draw(1s) at=0.2s ease=linear;")
    open_card(chrome, tmp_path, accepts(src).beats[2].card)
    state = chrome.evaluate("""[0, .7, 1.4, .7].map(t => {
      window.seek(t);
      const stat = document.querySelector('.anim-num'), path = document.querySelector('.beat-stroke path');
      return [stat.textContent, +path.style.strokeDashoffset, getComputedStyle(stat).fontVariantNumeric];
    })""")
    assert state == [[n, offset, "tabular-nums"] for n, offset in [("0", 1), ("6", 0.5), ("12", 0), ("6", 0.5)]]


@pytest.mark.render
def test_dolly_keeps_velocity_when_retargeted(accepts, chrome, tmp_path):
    src = hook("camera_dolly(1.3, 40, -20) spring(100, 12, 1); "
               "motion: camera_dolly(1, 0, 0) at=0.1s spring(170, 20, 1)")
    open_card(chrome, tmp_path, accepts(src).beats[0].card)
    values = chrome.evaluate("""[.0999,.1,.1001,.65,.1001].map(t => {
      window.seek(t);
      return new DOMMatrix(document.querySelector('.stage').style.transform).m41;
    })""")
    a, b, c, late, replay = values
    assert 0 < a < b < c and c == replay and late < a
    assert c - b == pytest.approx(b - a, rel=0.01)


@pytest.mark.render
def test_educational_svg_headline_works_with_kinetic_type(chrome, tmp_path):
    source = (EXAMPLES / "templates_20_showcase.beat").read_text()
    start = source.index("{", source.index("active_evidence "))
    deck, _ = check(source[:start + 1] + " motion: char_cascade stagger(20ms);" + source[start + 1:], EXAMPLES)
    card = next(b.card for b in deck.beats if b.kind == "active_evidence")
    open_card(chrome, tmp_path, card, 2.5)
    counts = chrome.evaluate("""[0, .1, 1.5].map(t => {
       window.seek(t);
       return [...document.querySelectorAll('.edubox svg > g:first-child text')].filter(e => +e.style.opacity > 0).length;
    })""")
    assert counts[0] == 0 < counts[1] < counts[2]


@pytest.mark.render
def test_educational_counter_replaces_stepped_numbers(chrome, tmp_path):
    source = (EXAMPLES / "templates_20_showcase.beat").read_text()
    start = source.index("{", source.index("stat_odometer "))
    deck, _ = check(source[:start + 1] + " motion: morph_num duration=1s ease=linear;" + source[start + 1:], EXAMPLES)
    card = next(b.card for b in deck.beats if b.kind == "stat_odometer")
    open_card(chrome, tmp_path, card, 2.5)
    readings = chrome.evaluate("""[0, .5, 1, 0].map(t => {
      window.seek(t);
      return [...document.querySelectorAll('.edubox text[y="478"]')].map(el => parseFloat(el.textContent));
    })""")
    assert readings[0] == readings[-1] == [card["baseline"]]
    assert readings[2] == [card["stat"]]
    assert readings[1][0] == pytest.approx((card["baseline"] + card["stat"]) / 2, abs=.051)


@pytest.mark.render
def test_dolly_moves_decoded_clip_and_headline_together(base, chrome):
    import subprocess
    from explainer_dsl.dataviz import _dolly_plate

    clip = base / "colors.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=red:s=120x80:d=0.2:r=60",
                    "-vf", "drawbox=color=blue:t=fill:enable='gte(t,0.08)'", clip], check=True)
    source = edit('proof shot "Real compiler *output*" { say', 'proof "Real compiler *output*" { '
                  'clip: "colors.mp4"; motion: camera_dolly(1, 60, 0) duration=0.1s ease=linear; say')
    card = check(source, base)[0].beats[1].card
    plate = _dolly_plate(card, base, 0, 12, "1:1", "v11")
    body, _ = _card_html(card, "1:1", "v11", 0, 1, 2.0, plate_image=plate)
    page = base / "clip.html"
    page.write_text(f"<!doctype html><style>{_page_css(1080, 1080)}</style><body>{body}<script>{PAGE_SEEK_JS}</script>")
    chrome.open(page)
    shots = []
    for frame in (0, 9, 0):
        chrome.evaluate(f"window.seek({frame}/60)")
        positions = chrome.evaluate("""['.plate img', 'h1'].map(s => document.querySelector(s).getBoundingClientRect().x)""")
        image = base / f"captured-{frame}.png"
        chrome.shot(image)
        pixel = subprocess.check_output(["ffmpeg", "-v", "error", "-i", image, "-vf",
                                         "format=rgb24,crop=1:1:540:540", "-f", "rawvideo", "-"])
        shots.append((positions, pixel))
    assert shots[0] == shots[2]
    assert shots[0][1][0] > 240 and shots[1][1][2] > 240
    assert shots[1][0][0] - shots[0][0][0] == pytest.approx(60)
    assert shots[1][0][1] - shots[0][0][1] == pytest.approx(60)
