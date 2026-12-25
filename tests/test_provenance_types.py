import hashlib

from conftest import BASE, edit, png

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
    import pytest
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

