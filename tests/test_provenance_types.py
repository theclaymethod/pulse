import hashlib

import pytest

from conftest import BASE, edit, png

from explainer_dsl.json_checker import check_json

CLAIM = '  let speedup = claim(3x)\n  hook'
USE_CLAIM = '  callout "Feels *faster*" { stat speedup; say "It feels three times faster." }\n  stamp'
CAVEAT = '  flag "Speedup is a *guess*." { caveat speedup; say "Honest caveat, that is a guess." }\n  stamp'


def with_claim(caveat=True):
    source = edit("  hook", CLAIM)
    source = edit("  stamp", USE_CLAIM, source)
    return edit("  stamp", CAVEAT, source) if caveat else source


def test_rejects_missing_proof_file(rejects):
    found = rejects(edit('file("shot.png")', 'file("never_captured.png")'), "E0302", 2)
    assert found.label == "Evidence<Verified> must exist on disk"


def test_missing_evidence_reports_once_not_at_every_use(base):
    from explainer_dsl.checker import check
    from explainer_dsl.diagnostics import BeatError
    with pytest.raises(BeatError) as caught:
        check(edit('file("shot.png")', 'file("never_captured.png")'), base)
    assert caught.value.codes == ["E0302", "E0402"]


def test_rejects_bare_path_where_evidence_is_required(rejects):
    found = rejects(edit('proof shot "Real', 'proof "shot.png" "Real'), "E0301", 5)
    assert "Evidence<Verified>" in found.label


def test_rejects_unsupported_evidence_type(rejects):
    rejects(edit('file("shot.png")', 'file("metrics.json")'), "E0302", 2)


def test_rejects_unverified_claim_without_caveat(rejects):
    found = rejects(with_claim(caveat=False), "E0301", 8)
    assert found.label == "Claim<Unverified>, expected Number<Verified>" and "caveat speedup" in found.help


def test_accepts_unverified_claim_discharged_by_a_flag(accepts):
    deck = accepts(with_claim())
    assert deck.claims == {"speedup": {"value": "3x", "caveated_by": 4}}
    assert deck.beats[3].claims == ["speedup"] and not deck.beats[3].grounded


def test_rejects_claim_caveated_twice(rejects):
    rejects(edit("caveat speedup;", "caveat speedup speedup;", with_claim()), "E0307", 9)


def test_rejects_caveat_that_names_no_claim(rejects):
    rejects(edit("caveat speedup;", "caveat shot;", with_claim()), "E0307", 9)


def test_rejects_literal_number_as_evidence(rejects):
    beat = '  delta 29.3 -> 25.5 "CSS, gzipped" { say "The bundle dropped four kilobytes." }\n  stamp'
    found = rejects(edit("  stamp", beat), "E0301", 7)
    assert found.label == "Number<Literal>, expected Number<Verified>"


def test_accepts_delta_bound_to_measured_metrics(accepts):
    beat = '  delta m.css.before -> m.css.after "CSS, gzipped" { say "The bundle dropped four kilobytes." }\n  stamp'
    card = accepts(edit("  stamp", beat)).beats[3].card
    assert (card["before"], card["after"], card["unit"]) == ("29.3", "25.5", "KB")


def test_rejects_metric_that_is_not_in_the_file(rejects):
    found = rejects(edit("m.tests.passed", "m.tests.skipped"), "E0303", 6)
    assert "passed" in found.help


def test_rejects_metric_that_is_not_a_number(rejects):
    rejects(edit("m.tests.passed", "m.name"), "E0303", 6)


def test_provenance_survives_arithmetic_on_measured_values(accepts):
    source = edit("  hook", "  let saved = m.css.before - m.css.after\n  hook")
    deck = accepts(edit("stat m.tests.passed", "stat saved", source))
    assert deck.beats[2].card["stat"] == "3.8KB" and deck.beats[2].grounded


def test_a_claim_taints_everything_computed_from_it(rejects):
    source = edit("  hook", "  let guess = claim(2)\n  let doubled = m.tests.passed * guess\n  hook")
    rejects(edit("stat m.tests.passed", "stat doubled", source), "E0301", 8)


def test_rejects_unit_mismatch(rejects):
    found = rejects(edit("  hook", "  let odd = m.css.before - m.latency\n  hook"), "E0305", 4)
    assert "KB - ms" in found.message


def test_rejects_evidence_that_changed_since_it_was_pinned(rejects, base):
    rejects(edit('file("shot.png")', 'file("shot.png", sha "deadbeef")'), "E0304", 2)


def test_accepts_evidence_matching_its_pin(accepts, base):
    digest = hashlib.sha256((base / "shot.png").read_bytes()).hexdigest()
    deck = accepts(edit('file("shot.png")', f'file("shot.png", sha "{digest[:10]}")'))
    assert deck.evidence["shot"].sha256 == digest


def test_beat_identity_follows_evidence_bytes_not_paths(accepts, base):
    first = accepts(BASE)
    again = accepts(BASE)
    png(base / "shot.png", shade=90)
    changed = accepts(BASE)
    assert [b.id for b in first.beats] == [b.id for b in again.beats]
    assert first.beats[1].id != changed.beats[1].id
    assert first.beats[0].id == changed.beats[0].id
    assert first.hash != changed.hash


def test_unused_evidence_is_a_warning(base):
    from explainer_dsl.checker import check
    _, warnings = check(edit("  hook", '  use spare = file("shot.png")\n  hook'), base)
    assert [(w.code, w.severity) for w in warnings] == [("W0306", "warning")]


# --- Literal-string numeral provenance (E0308) ---

def test_rejects_bare_numeral_in_proof_headline(rejects):
    found = rejects(edit('"Real compiler *output*"', '"Site, *60fps shaders*"'), "E0308", 5)
    assert "60fps" in found.message and found.label == "Text<NoBareNumerals>, expected {verified} or {claim}"


def test_rejects_bare_percentage_in_callout_string(rejects):
    found = rejects(edit('"Tests *passing*"', '"Cuts latency by *42%*"'), "E0308", 6)
    assert "42%" in found.message


def test_rejects_bare_multiplier_in_hook_headline(rejects):
    found = rejects(edit('"Typed explainers *work*"', '"3x faster *explainer builds*"'), "E0308", 4)
    assert "3x" in found.message


def test_rejects_bare_currency_and_decimal_in_callout(rejects):
    found = rejects(edit('"Tests *passing*"', '"Saved $2,400 monthly"'), "E0308", 6)
    assert "$2,400" in found.message


def test_rejects_bare_numeral_in_delta_chip_and_proof_badge(rejects):
    beat = '  delta m.css.before -> m.css.after "CSS, gzipped" { chip "13% smaller"; say "The bundle dropped four kilobytes." }\n  stamp'
    assert "13%" in rejects(edit("  stamp", beat), "E0308", 7).message
    assert "60fps" in rejects(edit('{ say "This capture', '{ badge "60fps"; say "This capture'), "E0308", 5).message


def test_rejects_bare_numeral_with_exact_column_span(rejects):
    from explainer_dsl.diagnostics import render
    source = edit('"Real compiler *output*"', '"Site, *60fps shaders*"')
    found = rejects(source, "E0308", 5)
    shown = render([found], source, "deck.beat")
    caret_line = shown.splitlines()[4]
    code_line = shown.splitlines()[3]
    assert caret_line.index("^") == code_line.index("60fps")


def test_rejects_bare_numeral_even_alongside_valid_version_token(rejects):
    found = rejects(edit('"Tests *passing*"', '"Beat v4 is *3x faster*"'), "E0308", 6)
    assert "3x" in found.message


def test_allows_version_tokens_in_headlines_and_kickers(accepts):
    src = edit('"Typed explainers *work*"', '"Beat v4 *ships*"')
    src = edit('{ say "This deck', '{ kicker "Release v1.0"; say "This deck', src)
    deck = accepts(src)
    assert deck.beats[0].card["text"] == "Beat v4 *ships*"
    assert deck.beats[0].card["kicker"] == "Release v1.0"


def test_allows_date_tokens_in_strings(accepts):
    src = edit('"Done"', '"Shipped Dec 25"')
    src = edit('stat m.tests.passed;', 'stat m.tests.passed; source "2026-12-25";', src)
    src = edit('"Typed explainers *work*"', '"Q4 2026 *digest*"', src)
    deck = accepts(src)
    assert deck.beats[3].card["title"] == "Shipped Dec 25"


def test_allows_ticket_and_aspect_tokens_in_strings(accepts):
    src = edit('"Typed explainers *work*"', '"CTX-PROD-244 *ready*"')
    src = edit('"Real compiler *output*"', '"Exact *9:16* framing"', src)
    assert accepts(src).beats[1].card["headline"] == "Exact *9:16* framing"


def test_allows_verified_metric_interpolation_with_unit_suffix(accepts):
    deck = accepts(edit('"Real compiler *output*"', '"{m.tests.passed} tests *verified*"'))
    assert deck.beats[1].card["headline"] == "12 tests *verified*"


def test_allows_claim_interpolation_when_caveated_by_flag(accepts):
    src = edit("  hook", "  let fps = claim(60fps)\n  hook")
    src = edit(
        "  stamp",
        '  callout "Site, *{fps} shaders*" { say "Estimated sixty frames per second." }\n'
        '  flag "FPS is an *estimate*." { caveat fps; say "Honest caveat, sixty is an estimate." }\n  stamp',
        src,
    )
    deck = accepts(src)
    assert deck.beats[3].card["text"] == "Site, *60fps shaders*"
    assert deck.claims["fps"]["caveated_by"] == 4


def test_rejects_claim_interpolation_in_headline_without_flag(rejects):
    src = edit("  hook", "  let fps = claim(60fps)\n  hook")
    src = edit('"Real compiler *output*"', '"Site, *{fps} shaders*"', src)
    rejects(src, "E0301", 6)


def test_allows_numerals_inside_code_lines_and_flag_text(accepts):
    beat = '  code { line "port 8080 --workers 4"; line "ok 200"; say "Run on port eighty eighty." }\n'
    flag = '  flag "Only 1 laptop tested." { label "Caveat"; say "Honest caveat, one laptop tested." }\n'
    deck = accepts(edit("  stamp", beat + flag + "  stamp"))
    assert deck.beats[3].card["lines"][0] == "port 8080 --workers 4"



@pytest.mark.parametrize("figure", [
    "30x", "10×", "3.2x faster", "99.4%", "121 ms", "ten times faster", "ninety nine percent",
    "ninety-nine point four percent", "one hundred and twenty one milliseconds", "thirteen tests",
])
def test_narration_rejects_unsupported_metrics_at_the_spoken_token(rejects, figure):
    source = edit("Every test in the suite passes.", f"We measured {figure}.")
    error = rejects(source, "E0308", 6)
    assert "say" in error.message
    assert source.splitlines()[5][error.span.col - 1:error.span.end - 1] == figure.removesuffix(" faster").removesuffix(" tests")


@pytest.mark.parametrize("line", [
    "First, two ideas in three steps.", "Dec 27 marked v2.", "We passed twelve tests.",
    "Latency was 120 ms.", "It took one hundred twenty milliseconds.", "It took {m.latency}.",
])
def test_narration_allows_structural_prose_and_measurements(accepts, line):
    assert accepts(edit("Every test in the suite passes.", line)).beats[2].say


def test_narration_requires_the_claim_value_even_with_a_caveat(rejects):
    rejects(edit("three times faster", "four times faster", with_claim()), "E0308", 8)


def test_json_requires_both_matching_metrics_and_a_caveat(base):
    (base / "speed.json").write_text('{"speedup":3.2,"notes":"10x faster"}')
    card = {"type": "callout", "stat": "3.2x", "text": "Speedup", "voice": "Three point two times faster."}
    deck = {"cards": [card], "evidence": {"bench": {"path": "speed.json"}}}
    assert {(e.code, e.path) for e in check_json(deck, base)} == {
        ("E0301", "cards[0].stat"), ("E0301", "cards[0].voice")}
    deck["claims"] = {"gain": {"value": "3.2x", "evidence": "bench", "caveat": "One run"}}
    assert not check_json(deck, base)
    deck.pop("claims")
    deck["cards"].append({"type": "flag", "text": "One run only", "seconds": 1.6})
    assert not check_json(deck, base)
    card["voice"] = "We got 10x faster."
    assert [e.path for e in check_json(deck, base)] == ["cards[0].voice"]


def test_json_grounds_csv_values_and_checks_speech_independently(base):
    (base / "results.csv").write_text("name,accuracy,latency\nrun,99.4%,240ms\n")
    card = {"type": "delta", "before": "99.4", "after": "99.4", "unit": "%",
            "sub": "Accuracy", "say": "Ninety nine point four percent."}
    deck = {"cards": [card], "evidence": ["results.csv"]}
    assert not check_json(deck, base)
    for edit_line in ("99.5%", "99.4 ms", "241 ms", "Ninety nine point five percent"):
        card["say"] = edit_line
        assert [(e.code, e.path) for e in check_json(deck, base)] == [("E0308", "cards[0].say")]
    card["say"] = "Two hundred and forty milliseconds."
    assert not check_json(deck, base)


def test_json_checks_nested_copy_media_and_craft_fields(base):
    deck = {"budget": [6, 10], "cards": [
        {"type": "hook", "text": "One two three four five six seven", "seconds": 5},
        {"type": "split", "a": {"media": "shot.png", "label": "Old"},
         "b": {"media": "missing.png", "label": "New\u2014now"}, "voice": "Compare."},
        {"type": "stamp", "items": [{"text": "Done"}, {"text": "999 passed"}, {"text": "Ready"}],
         "voice": "The image is ready.", "color": "#00FFFF"},
    ]}
    assert {(e.code, e.path) for e in check_json(deck, base)} == {
        ("E0201", "cards[0].text"), ("E0202", "cards[0].seconds"), ("E0204", "budget"),
        ("E0302", "cards[1].b.media"), ("E0001", "cards[1].b.label"),
        ("E0308", "cards[2].items[1].text"), ("E0001", "cards[2].color"),
    }


def test_json_ignores_motion_and_checks_missing_or_changed_evidence(base):
    deck = {"cards": [{"type": "callout", "text": "First, two ideas in three steps", "seconds": 2,
                       "motion": [{"at": 0.4, "value": 99}], "evidence": "gone.csv"}]}
    assert [(e.code, e.path) for e in check_json(deck, base)] == [("E0302", "cards[0].evidence")]
    deck["cards"][0]["evidence"] = {"path": "metrics.json", "sha256": "deadbeef"}
    assert [e.code for e in check_json(deck, base)] == ["E0304"]


def test_json_repetition_is_not_evidence(base):
    card = {"type": "callout", "stat": "99.4%", "voice": "Accuracy reached 99.4%."}
    deck = {"cards": [card], "evidence": "shot.png"}
    assert [e.path for e in check_json(deck, base)] == ["cards[0].stat", "cards[0].voice"]


@pytest.mark.parametrize("value", ["50% faster", "fifty percent better"])
def test_json_qualified_percentage_needs_measurement_and_scope(base, value):
    (base / "gain.json").write_text('{"gain":{"value":50,"unit":"%"}}')
    card = {"type": "callout", "text": value, "voice": "Measured in this run."}
    deck = {"cards": [card]}
    assert [e.code for e in check_json(deck, base, evidence=["gain.json"])] == ["E0301"]
    card["caveat"] = "Only this run"
    assert [e.code for e in check_json(deck, base)] == ["E0301"]
    assert not check_json(deck, base, evidence=["gain.json"])


def test_json_does_not_accept_unrelated_multipliers_or_numbers_from_notes(base):
    (base / "notes.json").write_text('{"notes":"10x faster","tests":10,"verified":true}')
    card = {"type": "callout", "text": "Faster", "stat": "10×", "voice": "We ran faster.", "seconds": 2}
    deck = {"cards": [card, {"type": "flag", "text": "One laptop", "seconds": 1.5}]}
    assert [e.code for e in check_json(deck, base, evidence=["notes.json"])] == ["E0301"]
    card["stat"] = "1"
    assert [e.code for e in check_json(deck, base, evidence=["notes.json"])] == ["E0308"]


def test_json_checks_spoken_duration_even_with_short_explicit_seconds(base):
    card = {"type": "hook", "seconds": 1.4, "voice": "This will take far too long to say in a short hook."}
    assert [(e.code, e.path) for e in check_json({"cards": [card]}, base)] == [("E0202", "cards[0].voice")]


def callout(head, source=BASE):
    return edit('callout "Tests *passing*" { stat m.tests.passed;', f"callout {head} {{", source)


def test_a_leading_number_becomes_the_hero_and_leaves_the_caption(accepts):
    card = accepts(callout('"{m.css.before} of CSS shipped"')).beats[2].card
    assert (card["stat"], card["text"]) == ("29.3KB", "of CSS shipped")


def test_a_leading_number_keeps_the_unit_written_beside_it(accepts):
    card = accepts(callout('"{m.tests.passed}x *faster* builds"')).beats[2].card
    assert (card["stat"], card["text"]) == ("12x", "*faster* builds")


@pytest.mark.parametrize("unit", ["times faster", "*times* faster", "percent smaller", "ms saved", "fps on average", "frames drawn", "seconds saved", "million rows"])
def test_a_leading_number_stays_with_the_unit_word_after_it(accepts, unit):
    card = accepts(callout(f'"{{m.tests.passed}} {unit}"')).beats[2].card
    number = "12" if "*" in unit else "*12*"
    assert "stat" not in card and card["text"] == f"{number} {unit}"


def test_a_number_inside_a_sentence_is_highlighted_in_place(accepts):
    card = accepts(callout('"Builds ran {m.tests.passed}x faster"')).beats[2].card
    assert "stat" not in card and card["text"] == "Builds ran *12x* faster"


def test_an_author_highlight_is_never_overridden(accepts):
    assert accepts(callout('"Builds ran {m.tests.passed}x *faster*"')).beats[2].card["text"] == "Builds ran 12x *faster*"


def test_two_numbers_in_a_caption_stay_together(accepts):
    card = accepts(callout('"{m.tests.passed} of {m.tests.total} passed"')).beats[2].card
    assert "stat" not in card and card["text"] == "*12* of 12 passed"


def test_a_stat_repeated_at_the_start_of_its_caption_prints_once(accepts):
    card = accepts(edit('"Tests *passing*"', '"{m.tests.passed} tests passing"')).beats[2].card
    assert (card["stat"], card["text"]) == ("12", "tests passing")


def test_a_stat_repeated_later_in_its_caption_is_a_warning(base):
    from explainer_dsl.checker import check
    _, warnings = check(edit('"Tests *passing*"', '"All {m.tests.passed} *passing*"'), base)
    assert [w.code for w in warnings] == ["W0311"]


def test_a_stat_can_spell_its_unit(accepts, rejects):
    assert accepts(edit("stat m.tests.passed", 'stat "{m.tests.passed}x"')).beats[2].card["stat"] == "12x"
    assert "{m.tests.passed}x" in rejects(edit("stat m.tests.passed", 'stat "12x"'), "E0308", 6).help
    rejects(edit("stat m.tests.passed", 'stat "lots"'), "E0105", 6)


def test_a_unit_property_points_to_the_working_form(rejects):
    assert 'stat "{m.path}x"' in rejects(edit("stat m.tests.passed", 'stat m.tests.passed; unit "x"'), "E0103", 6).help


def test_a_proof_stat_leads_the_headline(accepts):
    source = edit('"Real compiler *output*" {', '"tests in one run" { stat m.tests.passed;')
    assert accepts(source).beats[1].card["headline"] == "*12* tests in one run"


def test_a_unit_the_metric_already_has_is_not_doubled(accepts):
    assert accepts(callout('"{m.css.before}KB of CSS"')).beats[2].card["stat"] == "29.3KB"


def test_a_typed_number_that_is_in_the_metrics_gets_its_exact_binding(rejects):
    found = rejects(callout('"Latency fell to 120ms"'), "E0308", 6)
    assert "`{m.latency}`" in found.help


def say(line, source=BASE):
    return edit('say "Every test in the suite passes."', f'say "{line}"', source)


@pytest.mark.parametrize("line", ["It is 30x faster.", "It is thirty times faster.", "That is a tenfold gain.",
                                  "Ninety nine percent of runs passed.", "It handled 1.2 million rows."])
def test_speech_cannot_state_a_number_the_deck_never_shows(rejects, line):
    found = rejects(say(line), "E0308", 6)
    assert "is not a number this deck shows" in found.message and "this deck shows 12" in found.help


@pytest.mark.parametrize("line", ["All 12 tests passed.", "Twelve tests passed.", "Tap it three times.",
                                  "Both used H.264 on Dec 24.", "All 12, every time."])
def test_speech_can_state_what_is_shown_or_what_measures_nothing(accepts, line):
    accepts(say(line))


CSS = 'delta m.css.before -> m.css.after "Shipped *CSS*" {'


@pytest.mark.parametrize("line, ok", [("CSS fell by 3.8 kilobytes.", True), ("CSS fell thirteen percent.", True),
                                      ("CSS was 1.1 times the size.", True), ("CSS went from 29 to 25.5.", True),
                                      ("CSS fell by 9 kilobytes.", False), ("CSS fell fifty percent.", False)])
def test_speech_can_state_the_change_between_two_numbers_on_one_card(accepts, rejects, line, ok):
    source = say(line, edit('callout "Tests *passing*" { stat m.tests.passed;', CSS))
    accepts(source) if ok else rejects(source, "E0308", 6)


COUNT = '"drawn by both" { stat m.tests.passed;'


@pytest.mark.parametrize("line", ["It is 12x faster.", "It is twelve times faster.", "That is a 12 times speedup.", "That is a twelvefold gain.",
                                  "Errors fell by 12 percent.", "Errors fell 12%.", "Errors fell twelve percentage points."])
def test_a_count_on_the_card_never_backs_a_spoken_ratio(rejects, line):
    found = rejects(say(line, edit('"Tests *passing*" { stat m.tests.passed;', COUNT)), "E0308", 6)
    assert "this deck shows 12" in found.help and "{m.tests" not in found.help


@pytest.mark.parametrize("card, line, ok", [
    ('"{m.tests.passed}x the old speed" {', "It is 12 times faster.", True),
    ('"Ran {m.tests.passed} times faster" {', "It is 12x faster.", True),
    ('"times faster than before" { stat m.tests.passed;', "It is twelve times faster.", True),
    ('"{m.tests.passed}% fewer errors" {', "Errors fell twelve percent.", True),
    ('"{m.tests.passed}x the old speed" {', "It is 12 percent faster.", False),
    ('"Ran {m.tests.passed} times per second" {', "It ran 12 times per second.", True),
    ('"Drew {m.tests.passed} x 12 tiles" {', "It is 12x faster.", False),
])
def test_a_spoken_ratio_matches_the_unit_the_card_shows(accepts, base, card, line, ok):
    from explainer_dsl.diagnostics import BeatError
    from explainer_dsl.checker import check
    source = say(line, edit('"Tests *passing*" { stat m.tests.passed;', card)).replace("x 12 tiles", "x {m.tests.total} tiles")
    if ok:
        accepts(source)
    else:
        with pytest.raises(BeatError) as caught:
            check(source, base)
        assert caught.value.codes == ["E0308"]


def test_speech_drops_the_minus_sign_and_spells_the_scale(accepts, base):
    (base / "metrics.json").write_text('{"drop": {"value": -13.6, "unit": "%"}, "params": {"value": 24.6, "unit": "M"}}')
    for path, line in (("drop", "Loss is down 13.6%."), ("params", "It has 24.6 million weights.")):
        accepts(say(line, edit("stat m.tests.passed", f"stat m.{path}")))


def test_a_flag_cannot_smuggle_a_multiplier(rejects):
    flag = '  flag "Up to 30x faster here." { say "Honest caveat, one laptop tested." }\n  stamp'
    rejects(edit("  stamp", flag), "E0308", 7)


@pytest.mark.parametrize("flag", ['"30x": "One laptop only.": "Honest caveat, one laptop tested."', '"30x": "Honest caveat, one laptop tested."',
                                  '"One laptop only" { label "30x"; say "Honest caveat, one laptop tested." }',
                                  '"Up to 30x": "One laptop only": "Honest caveat, one laptop tested."',
                                  '"Which one" { choices "30x build" "Old build"; say "Honest caveat, one laptop tested." }'])
def test_nothing_a_flag_prints_can_smuggle_a_multiplier(rejects, flag):
    assert rejects(edit("  stamp", f"  flag {flag}\n  stamp"), "E0308", 7).message.startswith("`30x` in flag ")


def test_a_claim_that_is_only_spoken_still_needs_a_caveat(accepts, rejects):
    spoken = edit("  hook", "  let speedup = claim(3x)\n  hook", say("It feels {speedup} faster."))
    rejects(spoken, "E0301", 7)
    extra = '  proof shot "Same *output*" { say "The output is the same." }\n'
    accepts(edit("  stamp", extra + CAVEAT, spoken))


@pytest.mark.parametrize("field", ["stat", "headline", "text", "sub", "caption", "voice", "say"])
def test_json_rejects_interpolation_even_with_matching_evidence(base, field):
    card = {"type": "callout", "seconds": 1.6, field: "Wait {m.latency} ms"}
    deck = {"cards": [card], "evidence": {"m": "metrics.json"}}
    error, = check_json(deck, base)
    assert (error.code, error.path) == ("E0105", f"cards[0].{field}")
    assert "literal" in error.help and "evidence" in error.help and ".beat" in error.help
    card[field] = "Wait 120 ms"
    assert not check_json(deck, base)


def test_json_checks_nested_placeholders_but_allows_literal_code(base):
    card = {"type": "code", "lines": ['{"ok":true}', "print({result})"], "seconds": 2}
    deck = {"cards": [card]}
    assert [e.path for e in check_json(deck, base)] == ["cards[0].lines[1]"]
    card["lines"][1] = "print(result)"
    assert not check_json(deck, base)


def test_json_spark_trend_requires_real_points_even_with_bounds(base):
    (base / "series.json").write_text('{"values":[1,2,3]}')
    points = [{"label": name, "value": i} for i, name in enumerate("ABC", 1)]
    card = {"type": "spark_trend", "seconds": 2, "bounds": [1, 3], "point": points}
    deck = {"cards": [card], "evidence": "series.json"}
    for fields in ({}, {"points": []}, {"points": "missing"}, {"points": None}):
        assert [(e.code, e.path) for e in check_json({**deck, "cards": [card | fields]}, base)] == [
            ("E0206", "cards[0].points")]
    card["points"] = [{}]
    assert [e.path for e in check_json(deck, base)] == ["cards[0].points[0]"]
    card["points"] = card.pop("point")
    assert not check_json(deck, base)


def test_json_editorial_style_lists_supported_swiss_name(base):
    deck = {"style": "editorial", "cards": [{"type": "hook", "text": "Hello", "seconds": 1.5}]}
    error, = check_json(deck, base)
    assert error.path == "style" and "swiss" in error.help
    deck["style"] = "swiss"
    assert not check_json(deck, base)


@pytest.mark.parametrize("field,bad,code", [
    ("region", [-180, 50, 180, 49], "E0105"),
    ("region", [-180, -91, 180, 90], "E0105"),
    ("region", [True, -80, 180, 90], "E0105"),
    ("region", "nowhere", "E0105"),
    ("hubs[1].lat", 90.01, "E0105"),
    ("hubs[1].lon", -181, "E0105"),
    ("hubs[1].id", "a", "E0105"),
    ("hubs[1].label", None, "E0105"),
    ("hubs[1].highlight", 1, "E0105"),
    ("routes[0].from", "nowhere", "E0105"),
    ("routes[0].to", "unknown", "E0105"),
    ("routes[0].style", "url(bad)", "E0105"),
    ("routes[0].value", "12", "E0105"),
    ("routes[0].value", 9876, "E0308"),
    ("routes[0].value", 1.2e-8, "E0308"),
    ("routes[0].label", "Gate A9876", "E0308"),
    ("routes[0].label", "9,876 km", "E0308"),
    ("hubs[1].label", "Gate 9876", "E0308"),
    ("focus", ["b", "a"], "E0105"),
    ("callout", "9876 km", "E0308"),
])
def test_direct_json_map_refusals(base, field, bad, code):
    card = dict(type="map", region=[-180, -90, 180, 90], seconds=2,
                hubs=[dict(id="a", label="West", lat=0, lon=-180),
                      dict(id="b", label="East", lat=90, lon=180)],
                routes=[{"from": "a", "to": "b", "value": 12}], focus=["a", "b"])
    deck = {"cards": [card], "evidence": "metrics.json"}
    assert not check_json(deck, base)
    if "." in field:
        row, key = field.split(".")
        target = card["hubs"][1] if row == "hubs[1]" else card["routes"][0]
        target[key] = bad
    else:
        card[field] = bad
    assert (code, f"cards[0].{field}") in [(e.code, e.path) for e in check_json(deck, base)]
