from conftest import BASE

from explainer_dsl import syntax as s
from explainer_dsl.diagnostics import render
from explainer_dsl.parser import parse


def test_parses_typed_deck_header():
    deck = parse('deck "T" : Explainer<9:16, 10s..30s> {\n}\n').deck
    assert deck.aspect == "9:16"
    assert (deck.budget[0].value, deck.budget[1].value, deck.budget[1].unit) == (10, 30, "s")


def test_parses_beats_props_and_expressions():
    deck = parse(BASE).deck
    beats = [stmt for stmt in deck.stmts if isinstance(stmt, s.Beat)]
    assert [beat.kind for beat in beats] == ["hook", "proof", "callout", "stamp"]
    stat = beats[2].props[0]
    assert stat.name == "stat" and stat.items[0].path == ("m", "tests", "passed")
    assert [prop.name for prop in beats[3].props] == ["item", "item", "item", "say"]


def test_number_literals_carry_units():
    let = parse('deck "T" {\n  let a = 25.5KB - 3x\n}\n').deck.stmts[0]
    assert (let.expr.left.value, let.expr.left.unit, let.expr.right.unit) == (25.5, "KB", "x")


def test_comments_are_ignored():
    assert len(parse('// note\ndeck "T" { // trailing\n}\n').deck.stmts) == 0


def test_rejects_syntax_error_with_line_and_column(rejects):
    found = rejects('deck "T" {\n  hook "A" { say }\n  let = 3\n}\n', "E0002", 3)
    assert found.span.col == 7


def test_rejects_unterminated_string(rejects):
    rejects('deck "T" {\n  hook "A { say "x" }\n}\n', "E0002", 2)


def test_diagnostic_points_at_the_offending_text(rejects):
    source = BASE.replace('"Real compiler *output*"', '"A real piece of compiler *output*"')
    found = rejects(source, "E0201", 5)
    shown = render([found], source, "deck.beat")
    assert "deck.beat:5:14" in shown
    caret_line = shown.splitlines()[4]
    assert caret_line.index("^") == shown.splitlines()[3].index('"A real')


def test_only_the_last_string_after_a_colon_is_spoken():
    beat = parse('deck "T" {\n  flag "Limit": "One laptop": "Honest caveat, one laptop."\n}\n').deck.stmts[0]
    assert [item.value for item in beat.items] == ["Limit", "One laptop"]
    assert [(prop.name, prop.items[0].value) for prop in beat.props] == [("say", "Honest caveat, one laptop.")]


def test_an_extra_string_is_never_dropped(rejects):
    rejects(BASE.replace("  stamp", '  callout "One": "Two": "Three words spoken."\n  stamp'), "E0104", 7)
    rejects(BASE.replace("  stamp", '  flag "One": "Two": "Three": "Four."\n  stamp'), "E0104", 7)
