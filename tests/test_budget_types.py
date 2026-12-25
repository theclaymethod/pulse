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
