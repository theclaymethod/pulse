from conftest import BASE, edit

HOOK = '  hook "Typed explainers *work*" { say "This deck passed the typechecker." }\n'
STAMP = '  stamp "Done" { item "Parsed" DONE; item "Checked" DONE; item "Rendered" LIVE; say "Parsed, checked and rendered." }\n'
FILLER = '  flow "Source" -> "Check" { say "Source goes through the checker." }\n'


def test_cold_open_starts_at_zero(accepts):
    deck = accepts(BASE)
    assert (deck.beats[0].kind, deck.beats[0].start) == ("hook", 0.0)
    assert [b.start for b in deck.beats] == sorted(b.start for b in deck.beats)


def test_rejects_missing_cold_open(rejects):
    found = rejects(edit(HOOK, ""), "E0401", 4)
    assert found.label == "expected ColdOpen at t = 0.0s"


def test_rejects_empty_deck(rejects):
    rejects('deck "Nothing" {\n}\n', "E0401", 1)


def test_rejects_second_cold_open(rejects):
    rejects(edit("  proof", HOOK + "  proof"), "E0404", 5)


def test_rejects_missing_resolution(rejects):
    found = rejects(edit(STAMP, ""), "E0403", 6)
    assert "Resolution" in found.label


def test_rejects_beat_after_resolution(rejects):
    found = rejects(edit(STAMP, STAMP + FILLER), "E0404", 8)
    assert found.label == "Deck<Closed> takes no more beats"


def test_accepts_a_decided_flag_as_resolution(accepts):
    decision = '  flag "Ship the *typed* path." { choices "Ship" "Wait"; chosen "Ship"; say "Decision, we ship the typed path." }\n'
    assert accepts(edit(STAMP, decision)).beats[-1].card["chosen"] == "Ship"


def test_an_undecided_flag_does_not_resolve(rejects):
    caveat = '  flag "Only *one* machine tested." { say "Honest caveat, one machine was tested." }\n'
    rejects(edit(STAMP, caveat), "E0403", 7)


def test_rejects_deck_with_under_a_third_evidence(rejects):
    found = rejects(edit("  proof", FILLER * 3 + "  proof"), "E0402", 1)
    assert "2 of 7 beats show evidence, at least 3 must" in found.message


def test_accepts_exactly_one_third_evidence(accepts):
    deck = accepts(edit("  proof", FILLER * 2 + "  proof"))
    assert round(deck.evidence_share, 3) == 0.333


def test_a_caveated_claim_does_not_count_as_evidence(rejects):
    source = edit("  hook", "  let guess = claim(3x)\n  hook")
    source = edit("stat m.tests.passed", "stat guess", source)
    source = edit("  stamp", '  flag "A *guess*." { caveat guess; say "Honest caveat, that is a guess." }\n' + FILLER * 2 + "  stamp", source)
    rejects(source, "E0402", 1)


FLAG = '  flag "One laptop, one run." { say "Honest caveat, one laptop was tested." }\n'


def test_an_honest_caveat_never_lowers_the_evidence_share(accepts):
    source = edit("  proof", FILLER * 2 + "  proof")
    assert accepts(source).evidence_count == accepts(edit("  stamp", FLAG + "  stamp", source)).evidence_count == (2, 6)


def test_repeating_a_lone_number_adds_no_evidence(rejects):
    again = '  callout "Still *passing*" { stat m.tests.passed; say "The suite still passes." }\n'
    found = rejects(edit("  stamp", again + FILLER * 2 + "  stamp"), "E0402", 1)
    assert "2 of 7 beats show evidence, at least 3 must" in found.message
    assert "callout on line 7" in found.help and "{m.tests.total}" in found.help


def test_pulling_one_figure_out_of_a_chart_is_evidence(accepts):
    chart = '  delta m.css.before -> m.css.after "Shipped *CSS*" { say "The stylesheet got smaller." }\n'
    focus = '  callout "CSS *left*" { stat m.css.after; say "This is what ships." }\n'
    assert accepts(edit("  stamp", chart + focus + "  stamp")).evidence_count == (4, 6)


def test_a_number_bound_only_in_speech_is_not_visible_evidence(accepts):
    spoken = '  flow "Source" -> "Check" { say "It ran {m.tests.passed} tests." }\n'
    assert not accepts(edit("  proof", spoken + "  proof")).beats[1].grounded
