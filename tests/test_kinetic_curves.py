"""Check the curve engine and per-primitive choreography in the emitted browser runtime."""
import json
import math
import random

import pytest
from conftest import edit
from test_kinetic_primitives import chrome, hook, open_card  # noqa: F401

from explainer_dsl.kinetic import CASCADE_MS, CURVES, DEFAULT_CURVE, EXIT_BEZIER, TIMED_EASES, TYPE_MOTIONS

SPRINGS = [name for name, curve in CURVES.items() if curve.spring]
STATE = """(() => JSON.stringify([...document.querySelectorAll('.stage, .stage *')].map(el =>
    [el.getAttribute('style'), el.dataset.above, el.dataset.below, el.children.length ? '' : el.textContent])))()"""


@pytest.fixture
def motion_of(accepts):
    return lambda decl: accepts(hook(decl)).beats[0].motion[0]


@pytest.fixture
def runtime(accepts, chrome, tmp_path):  # noqa: F811
    open_card(chrome, tmp_path, accepts(hook("word_slam")).beats[0].card)
    return chrome


def lowered(motion):
    spring = motion.spring and vars(motion.spring)
    return json.dumps({"ease": motion.ease, "duration": motion.duration, "spring": spring, "bezier": motion.bezier})


@pytest.mark.parametrize("name", SPRINGS)
def test_spring_presets_are_critical_or_overshoot_slightly(name):
    spring = CURVES[name].spring
    ratio = spring.damping / (2 * math.sqrt(spring.stiffness * spring.mass))
    if ratio < 1:
        overshoot = math.exp(-math.pi * ratio / math.sqrt(1 - ratio ** 2))
        assert 0.03 <= overshoot <= 0.05
    else:
        assert ratio == 1


def test_primitive_defaults_and_duration_fallback(motion_of):
    for kind in TYPE_MOTIONS:
        motion, curve = motion_of(kind), CURVES[DEFAULT_CURVE[kind]]
        assert (motion.ease, motion.duration, motion.spring) == (DEFAULT_CURVE[kind], curve.seconds, curve.spring)
        assert motion.bezier == (None if curve.spring else curve.bezier)
    stretched = motion_of("word_slam ease=weighty duration=0.6s")
    assert (stretched.spring, stretched.bezier, stretched.duration) == (None, CURVES["weighty"].bezier, 0.6)


@pytest.mark.parametrize("kind", TYPE_MOTIONS)
def test_exits_accelerate_and_run_a_third_faster(motion_of, kind):
    enter, leave = motion_of(kind), motion_of(f"{kind} exit")
    assert 0.6 <= leave.duration / enter.duration <= 0.7
    assert leave.bezier == EXIT_BEZIER and leave.spring is None
    assert motion_of(f"{kind} exit duration=0.2s").duration == 0.2


def test_camera_exit_keeps_an_s_curve(motion_of):
    motion = motion_of("camera_dolly(1.1, 0, 0) exit")
    assert motion.bezier == CURVES["glide"].bezier and motion.duration == CURVES["glide"].seconds


@pytest.mark.render
@pytest.mark.parametrize("decl", [
    *(f"word_slam ease={name}" for name in (*CURVES, *TIMED_EASES)),
    *(f"word_slam ease={name} duration=0.7s" for name in CURVES),
    "word_slam exit", "word_slam spring(300, 12, 1)",
])
def test_velocity_is_the_smooth_derivative_of_position(motion_of, runtime, decl):
    m, dt = lowered(motion_of(decl)), 1 / 3840
    samples = runtime.evaluate(f"Array.from({{length: 7681}}, (_, i) => sampleMotion({m}, i * {dt}))")
    x, v = zip(*samples)
    assert all(isinstance(n, (int, float)) and math.isfinite(n) for pair in samples for n in pair)
    assert x[0] == 0 and samples[-1] == [1, 0]
    settled = next(i for i, state in enumerate(samples) if state == [1, 0])
    assert abs(x[settled] - x[settled - 1]) < 0.02
    peak = max(map(abs, v))
    for i in range(2, settled - 2):
        assert (x[i + 1] - x[i - 1]) / (2 * dt) == pytest.approx(v[i], abs=0.02 * peak)


@pytest.mark.render
@pytest.mark.parametrize("name", SPRINGS)
def test_bezier_fallback_tracks_its_spring(motion_of, runtime, name):
    spring, curve = lowered(motion_of(f"word_slam ease={name}")), CURVES[name]
    timed = lowered(motion_of(f"word_slam ease={name} duration={curve.seconds}s"))
    gaps = runtime.evaluate(f"""Array.from({{length: 200}}, (_, i) => i * {curve.seconds} / 199).map(t =>
        Math.abs(sampleMotion({spring}, t)[0] - sampleMotion({timed}, t)[0]))""")
    assert max(gaps) < 0.06


@pytest.mark.render
@pytest.mark.parametrize("name", ["glide", "roll"])
def test_s_curves_start_and_stop_without_a_velocity_pop(motion_of, runtime, name):
    m, seconds = lowered(motion_of(f"word_slam ease={name}")), CURVES[name].seconds
    first, middle, last = (v for _, v in runtime.evaluate(
        f"[0, {seconds} * .35, {seconds} * (1 - 1e-6)].map(t => sampleMotion({m}, t))"))
    assert abs(first) < 1e-9 and abs(last) < 1e-3 < 1 < middle


@pytest.mark.render
def test_timed_dolly_absorbs_the_interrupted_velocity(accepts, chrome, tmp_path):  # noqa: F811
    src = hook("camera_dolly(1.3, 80, -20) duration=0.8s; motion: camera_dolly(1, 0, 0) at=0.3s duration=0.6s")
    open_card(chrome, tmp_path, accepts(src).beats[0].card)
    a, b, c, end = chrome.evaluate("""[.2999, .3, .3001, .9].map(t => {
      window.seek(t);
      return new DOMMatrix(document.querySelector('.stage').style.transform).m41;
    })""")
    assert b - a > 0.005 and c - b == pytest.approx(b - a, rel=0.02) and end == 0


@pytest.mark.render
@pytest.mark.parametrize("n", [2, 6, 11, 36])
@pytest.mark.parametrize("origin", ["start", "center", "end"])
def test_cascade_gaps_tighten_along_the_wave_with_an_exact_span(runtime, n, origin):
    delays = sorted(set(runtime.evaluate(
        f"Array.from({{length: {n}}}, (_, i) => staggerDelay({{step_ms: {CASCADE_MS}, origin: '{origin}'}}, i, {n}) * 1000)")))
    steps = (n - 1) // 2 if origin == "center" else n - 1
    assert delays[0] == 0 and delays[-1] == pytest.approx(steps * CASCADE_MS)
    gaps = [b - a for a, b in zip(delays, delays[1:])]
    assert all(18 <= gap <= 28 for gap in gaps)
    assert all(b < a for a, b in zip(gaps, gaps[1:]))


def test_default_cascade_fits_a_short_beat(motion_of):
    assert motion_of("char_cascade").stagger.step_ms == CASCADE_MS
    assert 0 < motion_of("char_cascade at=1s").stagger.step_ms < CASCADE_MS
    assert motion_of("char_cascade at=1.35s").stagger is None


@pytest.mark.render
def test_slam_is_opaque_after_thirty_percent_of_travel(accepts, chrome, tmp_path):  # noqa: F811
    open_card(chrome, tmp_path, accepts(hook("word_slam")).beats[0].card)
    rows = chrome.evaluate("""Array.from({length: 240}, (_, i) => {
      window.seek(i / 240);
      const el = document.querySelector('.hero span[style]');
      const m = new DOMMatrix(getComputedStyle(el).transform), em = parseFloat(getComputedStyle(el).fontSize);
      return [1 + m.m42 / em / .38, +el.style.opacity, m.a];
    })""")
    assert rows[0][1] == 0 and rows[-1] == [1, 0.9999, 1]
    assert all(opacity > 0.99 for travel, opacity, _ in rows if travel >= 0.3)
    assert max(travel for travel, _, _ in rows) == pytest.approx(1.035, abs=0.005)
    assert max(scale for *_, scale in rows) == pytest.approx(1.06)


@pytest.mark.render
def test_split_rule_leads_the_text(accepts, chrome, tmp_path):  # noqa: F811
    open_card(chrome, tmp_path, accepts(hook("split_reveal; motion: split_reveal exit")).beats[0].card)
    rows = chrome.evaluate("""[0, .05, .1, .9, 1.6 - 1/60].map(t => {
      window.seek(t);
      const rule = document.querySelector('[data-beat-divider]');
      return [new DOMMatrix(rule.style.transform).a, +rule.style.opacity, document.querySelector('.hero').style.clipPath];
    })""")
    closed = rows[0][2]
    assert rows[0][0] == 0 and rows[1][0] > 0.4 and rows[1][1] == 1 and rows[1][2] == closed
    assert rows[2][2] != closed
    assert rows[3] == [1, 0, "none"]
    assert rows[4][0] == pytest.approx(0, abs=1e-9)


@pytest.mark.render
@pytest.mark.parametrize("kind", ["word_slam", "mask_rise", "char_cascade", "track_expand"])
def test_exits_are_clear_on_the_last_frame(accepts, chrome, tmp_path, kind):  # noqa: F811
    open_card(chrome, tmp_path, accepts(hook(f"{kind} exit")).beats[0].card)
    left = chrome.evaluate("""window.seek(1.6 - 1/60); [...document.querySelectorAll('.hero span[style]')]
        .filter(el => el.style.clipPath || el.style.opacity)
        .map(el => el.style.clipPath.includes('100%') && el.style.clipPath !== 'none' &&
                   !el.style.clipPath.startsWith('inset(-100%') ? 0 : +el.style.opacity)""")
    assert left and max(left) < 1e-9


@pytest.mark.render
def test_counter_rolls_in_fixed_columns_and_never_overshoots(accepts, chrome, tmp_path):  # noqa: F811
    src = edit("stat m.tests.passed;", "stat m.tests.passed; motion: morph_num ease=weighty;")
    open_card(chrome, tmp_path, accepts(src).beats[2].card)
    rows = chrome.evaluate("""Array.from({length: 90}, (_, i) => {
      window.seek(i / 120);
      const el = document.querySelector('.anim-num');
      return [parseInt(el.textContent), el.getBoundingClientRect().width];
    })""")
    readings, widths = zip(*rows)
    assert readings[0] == 0 and readings[-1] == 12 and list(readings) == sorted(readings)
    assert max(widths) - min(widths) < 0.01


@pytest.mark.render
@pytest.mark.parametrize("start,end,dec,final", [
    (0, 1234, 0, "$1,234ms"), (120, 45, 0, "45"), (98.6, 101.2, 1, "101.2%"), (0, -5, 0, "-5"),
])
def test_odometer_spells_every_reading(runtime, start, end, dec, final):
    prefix = "$" if final[0] == "$" else ""
    suffix = "ms" if final.endswith("ms") else "%" if final.endswith("%") else ""
    texts = runtime.evaluate(f"""(() => {{
      const el = document.body.appendChild(document.createElement('span'));
      el.style.fontVariantNumeric = 'tabular-nums';
      Object.assign(el.dataset, {{dec: '{dec}', prefix: '{prefix}', suffix: '{suffix}', final: '{final}'}});
      const wheel = odometer(el, {start}, {end});
      return Array.from({{length: 101}}, (_, i) => {{
        wheel({start} + ({end} - {start}) * i / 100, 1);
        return el.textContent;
      }});
    }})()""")
    assert texts[-1] == final
    for i, text in enumerate(texts):
        number = float(text.removeprefix(prefix).removesuffix(suffix).replace(",", ""))
        assert number == pytest.approx(start + (end - start) * i / 100, abs=0.5001 / 10 ** dec)


@pytest.mark.render
@pytest.mark.parametrize("decl", [*(f"{kind}; motion: {kind} exit" for kind in TYPE_MOTIONS),
                                  "camera_dolly(1.1, 20, 5) ease=whip; motion: path_draw(0.6s)"])
def test_state_depends_only_on_the_requested_time(accepts, chrome, tmp_path, decl):  # noqa: F811
    card = accepts(hook(decl)).beats[0].card
    times = [i / 60 for i in range(96)]
    open_card(chrome, tmp_path, card)
    forward = chrome.evaluate(f"{times}.map(t => {{ window.seek(t); return {STATE}; }})")
    order = random.Random(366).sample(range(96), 96)
    open_card(chrome, tmp_path, card)
    shuffled = chrome.evaluate(f"{order}.map(i => {{ window.seek({times}[i]); return {STATE}; }})")
    assert [forward[i] for i in order] == shuffled
    assert "NaN" not in "".join(forward)
