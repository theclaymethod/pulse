import pytest
from conftest import BASE, edit

from explainer_dsl.lexer import BANNED_CYAN, EM_DASH


def test_accepts_the_base_deck(accepts):
    deck = accepts(BASE)
    assert [beat.kind for beat in deck.beats] == ["hook", "proof", "callout", "stamp"]


def test_rejects_headline_over_word_cap(rejects):
    found = rejects(edit('"Real compiler *output*"', '"This is far too many words"'), "E0201", 5)
    assert "6 words, cap is 5" in found.message and found.label == "Text<Words <= 5>"


def test_rejects_hook_over_six_words(rejects):
    rejects(edit('"Typed explainers *work*"', '"One two three four five six seven"'), "E0201", 4)


def test_rejects_code_line_over_thirty_characters(rejects):
    beat = '  code { line "short"; line "this line is much longer than thirty chars"; say "Run this one command." }\n  stamp'
    assert rejects(edit("  stamp", beat), "E0201", 7).label == "Text<Chars <= 30>"


def test_rejects_voice_line_past_the_beat_budget(rejects):
    long = "This hook line keeps talking for far too long to fit"
    found = rejects(edit("This deck passed the typechecker.", long), "E0202", 4)
    assert found.label == "Beat<Sec in 1.2..1.6>" and "words or fewer" in found.help


def test_rejects_held_beat_outside_range(rejects):
    rejects(edit('{ say "This deck passed the typechecker." }', "{ for 4.0s }"), "E0202", 4)


def test_accepts_held_beat_inside_range(accepts):
    deck = accepts(edit('{ say "This deck passed the typechecker." }', "{ for 1.4s }"))
    assert deck.beats[0].seconds == 1.4 and deck.beats[0].card["seconds"] == 1.4


def test_rejects_beat_with_no_length(rejects):
    rejects(edit(' { say "This deck passed the typechecker." }', ""), "E0104", 4)


def test_rejects_tempo_outside_wpm_range(rejects):
    found = rejects(edit("  use shot", "  voice af_heart @ 2.4x\n  use shot"), "E0203", 2)
    assert found.label == "WPM<220..310>"


def test_accepts_tempo_inside_wpm_range(accepts):
    assert 220 <= accepts(edit("  use shot", "  voice af_heart @ 1.65x\n  use shot")).wpm <= 310


def test_rejects_unknown_aspect(rejects):
    assert rejects(edit('deck "Fixture" {', 'deck "Fixture" : Explainer<4:3> {'), "E0205", 1).label == "Aspect<1:1 | 9:16 | 16:9>"


def test_rejects_deck_outside_its_time_budget(rejects):
    rejects(edit('deck "Fixture" {', 'deck "Fixture" : Explainer<1:1, 20s..30s> {'), "E0204", 1)


def test_rejects_em_dash(rejects):
    found = rejects(edit("Typed explainers *work*", f"Typed {EM_DASH} *work*"), "E0001", 4)
    assert "em dash" in found.message


def test_rejects_em_dash_in_a_comment(rejects):
    rejects(BASE + f"// trailing {EM_DASH} note\n", "E0001", 9)


def test_rejects_banned_cyan(rejects):
    rejects(edit("Typed explainers *work*", f"Typed {BANNED_CYAN.upper()}"), "E0001", 4)


def test_rejects_rank_with_two_bars(rejects):
    beat = '  rank "Sizes" { bar "A" m.tests.passed; bar "B" m.tests.total; say "Two bars is not a race." }\n  stamp'
    assert rejects(edit("  stamp", beat), "E0206", 7).label == "List<3..4>"


def test_rejects_unknown_property_and_lists_the_allowed_ones(rejects):
    found = rejects(edit('{ say "This capture', '{ zoom 3; say "This capture'), "E0103", 5)
    assert "loupe" in found.help


def test_rejects_unknown_beat_kind_with_a_suggestion(rejects):
    assert "hook" in rejects(edit("  hook ", "  hok "), "E0101", 4).help


def test_interpolated_values_count_toward_the_word_cap(rejects, accepts):
    accepts(edit('"Tests *passing*"', '"{m.tests.passed} tests *passing*"'))
    rejects(edit('"Real compiler *output*"', '"{m.tests.passed} real captures of compiler *output*"'), "E0201", 5)


def test_two_bars_are_pointed_to_a_delta(rejects):
    bars = '  rank "CSS size" { bar "Before" m.css.before; bar "After" m.css.after; say "The stylesheet got smaller." }\n  stamp'
    assert "delta m.css.before -> m.css.after" in rejects(edit("  stamp", bars), "E0206", 7).help


def flag(text):
    return edit("  stamp", f"  flag {text}\n  stamp")


def test_a_flag_shows_its_label_and_its_text(accepts):
    beat = accepts(flag('"Limit": "One laptop only.": "Honest caveat, one laptop was tested."')).beats[3]
    assert (beat.card["label"], beat.card["text"], beat.say) == ("Limit", "One laptop only.", "Honest caveat, one laptop was tested.")


def test_a_flag_whose_text_is_only_a_label_shows_the_spoken_caveat(accepts):
    card = accepts(flag('"Limit": "Only one laptop was tested."')).beats[3].card
    assert (card["label"], card["text"]) == ("Limit", "Only one laptop was tested.")


def test_a_short_flag_keeps_its_text(accepts):
    card = accepts(flag('"One laptop": "Only one laptop was tested."')).beats[3].card
    assert "label" not in card and card["text"] == "One laptop"


@pytest.mark.parametrize("phrases, shown", [
    ('"Local test": "Only this setup"', "Local test: Only this setup"),
    ('"Local test": "These results come from one local test."', "Local test: These results come from one local test."),
    ('"Scope limit": "This plan covers no checkout."', "Scope limit: This plan covers no checkout."),
    ('"Local test.": "Only *this* setup"', "Local test: Only *this* setup"),
    ('"All {m.tests.total} tests": "Only {m.tests.passed} counted"', "All *12* tests: Only 12 counted"),
])
def test_a_flag_keeps_both_of_its_phrases_on_screen(accepts, phrases, shown):
    beat = accepts(flag(f'{phrases}: "Honest caveat, one laptop was tested."')).beats[3]
    assert "label" not in beat.card and beat.card["text"] == shown
    assert beat.say == "Honest caveat, one laptop was tested."


def test_both_flag_phrases_share_one_word_cap(rejects):
    found = rejects(flag('"Local test only": "One laptop, one browser, one run, one morning": "Only one laptop."'), "E0201", 7)
    assert "text has 11 words, cap is 10" in found.message


def test_a_two_phrase_flag_can_end_in_a_hold(accepts):
    beat = accepts(flag('"Scope limit": "No checkout": 1.8s')).beats[3]
    assert (beat.card["text"], beat.say, beat.seconds) == ("Scope limit: No checkout", None, 1.8)


def test_a_one_word_flag_with_its_own_label_has_no_duplicate(accepts, rejects):
    card = accepts(flag('"Limits" { label "Note"; say "Only one laptop was tested." }')).beats[3].card
    assert (card["label"], card["text"]) == ("Note", "Limits")
    rejects(flag('"Limit": "One laptop": "Only one laptop was tested.", label "Note"'), "E0102", 7)


SAY = edit('deck "Fixture" {', 'deck "Fixture" : Explainer<1:1, {low}s..30s> {\n  voice say @ 1.75x')


def test_a_declared_budget_is_held_to_the_expected_runtime(accepts, rejects):
    shortest, longest = accepts(SAY.replace("{low}", "4")).runtime
    accepts(SAY.replace("{low}", f"{shortest - 0.1:.1f}"))
    found = rejects(SAY.replace("{low}", f"{longest:.1f}"), "E0204", 1)
    assert "add a beat or lengthen lines by about" in found.help


def test_a_narrow_budget_warns_at_its_edges_and_rejects_past_its_middle(rejects, base):
    from explainer_dsl.checker import check
    shortest, longest = check(SAY.replace("{low}", "4"), base)[0].runtime
    middle = (shortest + longest) / 2
    narrow = lambda low, high: edit("{low}s..30s", f"{low:.2f}s..{high:.2f}s", SAY)
    for low, high in ((middle - 0.05, 30), (4, middle + 0.05), (middle - 0.05, middle + 0.05)):
        assert "W0204" in [d.code for d in check(narrow(low, high), base)[1]]
    assert "W0204" not in [d.code for d in check(narrow(shortest - 0.05, longest + 0.05), base)[1]]
    rejects(narrow(middle + 0.05, 30), "E0204", 1)
    rejects(narrow(4, middle - 0.05), "E0204", 1)


def test_a_voice_without_a_measured_rate_keeps_the_planning_clock(accepts):
    deck = accepts(BASE)
    assert deck.runtime is None
    accepts(edit('deck "Fixture" {', f'deck "Fixture" : Explainer<1:1, {deck.seconds - 0.1:.1f}s..{deck.seconds + 0.1:.1f}s> {{'))
