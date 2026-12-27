import json
from pathlib import Path
from statistics import mean

import pytest
from conftest import BASE

from explainer_dsl.checker import check
from explainer_dsl.cli import main
from explainer_dsl.ir import ALL_KINDS, VOICE_GRACE, swiss_beat_seconds
from explainer_dsl.timing import (AUTO_TEMPO_RANGE, STRESSED_WORD_SECONDS, SYLLABLE_SECONDS, auto_tempo, deck_wpm,
                                  is_spelled, number_words, qwen_seconds, spelled_number, spoken_words, syllables, words)

DATA = json.loads((Path(__file__).parent / "fixtures/qwen_timing.json").read_text())
LEDGER, UNSEEN = DATA["calibration"], DATA["unseen"]
PITCH_DECKS = Path.home() / "dev/exports/beat-pitch-empirical/decks"


def limits(deck):
    return [(kind, text, ALL_KINDS[kind]["seconds"][1] + VOICE_GRACE) for kind, _, text in deck["lines"]]


def predicted(deck, tempo=None):
    return sum(swiss_beat_seconds(kind, qwen_seconds(text, tempo or deck["tempo"])) for kind, _, text in deck["lines"])


def narration_drift(decks, estimate):
    return mean(abs(sum(estimate(text, deck["tempo"]) for *_, text in deck["lines"])
                    / sum(seconds for _, seconds, _ in deck["lines"]) - 1) for deck in decks)


def v12_seconds(text, tempo):
    return words(text) / (148 * tempo) * 60


def fit(decks):
    """Least squares through the origin on (syllables, stressed words)."""
    aa = ab = bb = ay = by = 0.0
    for deck in decks:
        for _, seconds, text in deck["lines"]:
            spoken = spoken_words(text)
            a, b, y = sum(n for n, _ in spoken), sum(s for _, s in spoken), seconds * deck["tempo"]
            aa, ab, bb, ay, by = aa + a * a, ab + a * b, bb + b * b, ay + a * y, by + b * y
    det = aa * bb - ab * ab
    return (ay * bb - by * ab) / det, (aa * by - ab * ay) / det


def test_shared_clock_reproduces_every_rendered_duration():
    assert len(LEDGER) == 10 and sum(len(deck["lines"]) for deck in LEDGER) == 70
    for deck in LEDGER:
        rendered = sum(swiss_beat_seconds(kind, seconds) for kind, seconds, _ in deck["lines"])
        assert rendered == pytest.approx(deck["actual_s"], abs=0.01), deck["slug"]


def test_mean_absolute_duration_drift_drops_below_five_percent():
    before = mean(abs(deck["actual_s"] / deck["v12_est_s"] - 1) for deck in LEDGER)
    after = mean(abs(deck["actual_s"] / predicted(deck) - 1) for deck in LEDGER)
    assert before == pytest.approx(0.133, abs=0.001)
    assert after < 0.05
    assert max(abs(deck["actual_s"] / predicted(deck) - 1) for deck in LEDGER) < 0.10


def test_shipped_coefficients_are_the_ledger_fit():
    assert fit(LEDGER) == pytest.approx((SYLLABLE_SECONDS, STRESSED_WORD_SECONDS), abs=0.001)


def test_drift_holds_for_each_deck_left_out_of_the_fit():
    errors = []
    for held in LEDGER:
        syllable, stressed = fit([deck for deck in LEDGER if deck is not held])
        speech = sum((syllable * sum(n for n, _ in w) + stressed * sum(s for _, s in w)) / held["tempo"]
                     for w in (spoken_words(text) for *_, text in held["lines"]))
        errors.append(abs(speech / sum(seconds for _, seconds, _ in held["lines"]) - 1))
    assert mean(errors) < 0.05


def test_drift_holds_on_unseen_decks_at_other_tempos():
    assert not {t for d in UNSEEN for *_, t in d["lines"]} & {t for d in LEDGER for *_, t in d["lines"]}
    assert {deck["tempo"] for deck in UNSEEN} - {1.8}
    assert narration_drift(UNSEEN, qwen_seconds) < 0.05 < narration_drift(UNSEEN, v12_seconds)


@pytest.mark.parametrize("word, count", [
    ("music", 2), ("deterministically", 6), ("immediately", 5), ("completely", 3), ("hundred", 2), ("previews", 2),
    ("audio", 3), ("radial", 3), ("verification", 5), ("projection", 3), ("spaced", 1), ("shaded", 2), ("lattices", 3),
    ("syllables", 3), ("lines", 1), ("hashes", 2), ("table", 2), ("the", 1), ("milliseconds", 4),
])
def test_syllable_counts(word, count):
    assert syllables(word) == count


def test_acronyms_are_spelled_and_pronounceable_caps_are_read():
    assert [t for t in ("CRC", "API", "FFT", "HTTP", "NOAA", "WOFF", "FICHED") if is_spelled(t)] == ["CRC", "API", "FFT", "HTTP"]
    assert spoken_words("CRC") == [(3, True)]
    assert spoken_words("WWW") == [(9, True)]
    assert spoken_words("PNGs")[0] == (3, True)
    assert spoken_words("WireFoley") == spoken_words("Wire Foley")


@pytest.mark.parametrize("numeral, spelled", [
    ("48", "forty eight"), ("0.05", "zero point zero five"), ("3,400", "three thousand four hundred"),
    ("80%", "eighty percent"), ("250 mm", "two hundred fifty millimeters"), ("50ms", "fifty milliseconds"),
])
def test_numerals_cost_what_their_spelled_form_costs(numeral, spelled):
    assert spoken_words(numeral) == spoken_words(spelled)


def test_number_words_cover_large_values():
    assert " ".join(number_words(1_002_019)) == "one million two thousand nineteen"
    assert qwen_seconds("9" * 40, 1.8) > 0


def test_spelled_numbers_read_back_to_their_value():
    for value in (0, 7, 20, 99, 100, 105, 999, 1_000, 45_678, 1_200_000):
        assert spelled_number(" ".join(number_words(value))) == value
    assert spelled_number("two point three four") == 2.34
    assert spelled_number("point taken") is None


def test_function_words_cost_less_than_content_words():
    assert qwen_seconds("to the of", 1) < qwen_seconds("arc lamp hum", 1)
    assert qwen_seconds("", 1.8) == 0


def test_auto_tempo_lands_every_ledger_deck_in_band():
    for deck in LEDGER:
        tempo = auto_tempo(limits(deck))
        assert AUTO_TEMPO_RANGE[0] <= tempo <= AUTO_TEMPO_RANGE[1]
        wpm = deck_wpm([(text, swiss_beat_seconds(kind, qwen_seconds(text, tempo))) for kind, _, text in deck["lines"]])
        assert 220 <= wpm <= 245, (deck["slug"], tempo, wpm)


def test_auto_tempo_clears_overruns_when_the_copy_allows_it():
    lines = [("hook", "Real sunlight moves across this page.", 2.0),
             ("flag", "Most reading apps ignore the sun outside your window.", 2.4),
             ("callout", "Its solar math matches published angles.", 2.6),
             ("proof", "Drag the clock and watch the shadows sweep over the prose.", 3.2),
             ("stamp", "Real solar math, warm light, and passing tests.", 2.4)]
    tempo = auto_tempo(lines)
    assert all(qwen_seconds(text, tempo) <= limit for _, text, limit in lines)
    assert any(qwen_seconds(text, AUTO_TEMPO_RANGE[0]) > limit for _, text, limit in lines)


def test_auto_tempo_stays_in_range_when_the_band_is_unreachable():
    assert auto_tempo([("hook", "Deterministically.", 2.0)]) in AUTO_TEMPO_RANGE


def test_checker_warns_before_audio_exists(base, monkeypatch):
    monkeypatch.setattr("explainer_dsl.checker.cached_qwen_seconds", lambda *args: None)
    source = BASE.replace("This deck passed the typechecker.", "Sunlit Page casts live solar shadows over prose.")
    deck, warnings = check(source.replace("  use shot", "  voice qwen3 @ 1.8x\n  use shot"), base, profile="v11")
    [slow] = [w for w in warnings if w.code == "W0608"]
    assert "estimated qwen3 line" in slow.message and slow.label == "Over the hook pacing budget"


def test_voice_cache_cannot_turn_a_warning_into_an_error(base, monkeypatch):
    """v1.2 rejected decks 06 and 10 once their audio was cached, though both had rendered."""
    monkeypatch.setattr("explainer_dsl.checker.cached_qwen_seconds", lambda *args: 3.95)
    deck, warnings = check(BASE.replace("  use shot", "  voice qwen3 @ 1.8x\n  use shot"), base, profile="v11")
    assert all(beat.seconds == pytest.approx(3.4) for beat in deck.beats)
    assert any(w.label == "Narration overlaps the next beat" for w in warnings if w.code == "W0608")


def test_chart_line_past_the_renderer_cut_is_reported(base, monkeypatch):
    """A chart budget reaches 3.6s, but the renderer cuts at 3.4s."""
    chart = ('  bar_compare "Tests" { bounds (m.tests.passed - m.tests.total, m.tests.total); row "A" m.tests.passed; '
             'row "B" m.tests.total; say "Every test passes." }\n  stamp')
    source = BASE.replace("  use shot", "  voice qwen3 @ 1.8x\n  use shot").replace("  stamp", chart)
    for seconds, codes in ((3.31, []), (3.45, ["Narration overlaps the next beat"])):
        monkeypatch.setattr("explainer_dsl.checker.cached_qwen_seconds",
                            lambda voice, tempo, text, value=seconds: value if text == "Every test passes." else 1.0)
        warnings = check(source, base)[1]
        assert [w.label for w in warnings if w.code == "W0608"] == codes


def test_qwen_still_rejects_a_line_the_renderer_would_cut(rejects):
    line = "This narration keeps adding technical vocabulary until absolutely nothing could possibly finish speaking before the renderer cuts"
    source = BASE.replace("  use shot", "  voice qwen3 @ 1.8x\n  use shot").replace(
        "Every test in the suite passes.", line)
    assert "words or fewer" in rejects(source, "E0202", 7).help


def test_cli_auto_tempo_overrides_the_deck_and_ignores_the_cache(base, capsys, monkeypatch):
    path = base / "auto.beat"
    path.write_text(BASE.replace("  use shot", "  voice qwen3 @ 1.3x\n  use shot"))
    outputs = []
    for cached in (None, 1.0):
        monkeypatch.setattr("explainer_dsl.checker.cached_qwen_seconds", lambda *args, value=cached: value)
        assert main(["check", str(path), "--profile", "v11", "--auto-tempo"]) == 0
        outputs.append(capsys.readouterr().out.split("tempo=")[1].split()[0])
    assert outputs[0] == outputs[1] != "1.3x"


def test_auto_tempo_leaves_other_voices_alone(base):
    deck, warnings = check(BASE, base, fit_tempo=True)
    assert deck.tempo == 1.65 and [w.code for w in warnings] == ["W0609"]


@pytest.mark.skipif(not PITCH_DECKS.is_dir(), reason="needs the CTX-PROD-322 export")
@pytest.mark.parametrize("ledger", LEDGER, ids=lambda deck: deck["slug"])
def test_real_pitch_decks_typecheck_with_low_drift(ledger, monkeypatch):
    monkeypatch.setattr("explainer_dsl.checker.cached_qwen_seconds", lambda *args: None)
    source = (PITCH_DECKS / f"{ledger['slug']}.beat").read_text()
    deck, _ = check(source, PITCH_DECKS, engine="qwen3", profile="v11")
    assert deck.seconds == pytest.approx(predicted(ledger), abs=0.01)
    assert abs(ledger["actual_s"] / deck.seconds - 1) < 0.10
