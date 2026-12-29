"""Educational card grammar. Row fields are positional, other fields are named."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Template:
    fields: str = ""
    rows: tuple[int, int] = (0, 0)
    columns: str = "text"


TEMPLATES = {
    "active_evidence": Template("source active", (2, 5)),
    "doc_redaction": Template("source active", (3, 5)),
    "equation_morph": Template("active", (2, 4), "symbol meaning"),
    "split_before_after": Template("before after"),
    "timeline_scrubber": Template("active", (3, 5), "date event"),
    "mechanism_explode": Template("active", (3, 5)),
    "step_pipeline": Template("active", (3, 5)),
    "myth_vs_reality": Template("myth reality"),
    "quote_evidence": Template("quote speaker date source"),
    "stat_odometer": Template("baseline stat goal"),
    "code_spotlight": Template("active note", (2, 6)),
    "decision_tree": Template("yes no chosen"),
    "funnel_flow": Template("", (3, 5), "label value"),
    "spectrum_gauge": Template("left right", (1, 3), "label position"),
    "layer_stack": Template("active", (3, 5)),
    "node_network": Template("active", (4, 6), "label target"),
    "versus_matrix": Template("cols", (3, 3), "label marks"),
    "map_callout": Template("origin destination distance bearing"),
    "takeaway_stamp": Template("verdict", (3, 3)),
    "citation_strip": Template("source", (2, 4), "label value"),
}


def lower_education(checker, node, card, props):
    kind = node.kind
    spec = TEMPLATES[kind]
    rows = props.get("row", [])
    low, high = spec.rows
    if not low <= len(rows) <= high:
        checker.err("E0206", f"{kind} needs {low} to {high} rows", node.span)

    def read(field, expr):
        if field in ("active", "target"):
            number = checker.number(expr)
            if (
                number
                and not number.unit
                and 1 <= number.value <= len(rows)
                and number.value % 1 == 0
            ):
                return int(number.value) - 1
            checker.err(
                "E0105", f"{field} needs a row index from 1 to {len(rows)}", expr.span
            )
            return 0
        if field in (
            "value",
            "baseline",
            "stat",
            "goal",
            "distance",
            "bearing",
            "position",
        ):
            number = checker.ground_dataviz(expr, checker.number(expr), field)
            if not number:
                return 0
            v = number.value
            if (
                field == "position"
                and (not 0 <= v <= 100 or number.unit not in ("", "%"))
                or field == "bearing"
                and (not 0 <= v < 360 or number.unit)
                or field == "distance"
                and v <= 0
            ):
                checker.err("E0105", f"invalid {field} {number.shown}", expr.span)
            if field == "value" and kind == "citation_strip":
                return f"{number.value:.15g}{number.unit}"
            if (
                field not in ("position", "bearing")
                and card.setdefault("unit", number.unit) != number.unit
            ):
                checker.err("E0305", "expected matching units", expr.span)
            return v
        if field in ("chosen", "mark"):
            return checker.word(expr, ("yes", "no"), field)
        literal = field in ("date", "source", "symbol") or (
            kind == "code_spotlight" and field == "text"
        )
        value = checker.text(expr, None, field, check_numerals=not literal)
        limit = {
            "quote": 96,
            "source": 64,
            "symbol": 6,
            "event": 21,
            "meaning": 15,
            "date": 15,
            "cols": 10,
            "verdict": 12,
        }.get(field, 34)
        if field in ("text", "label") and kind in (
            "node_network",
            "step_pipeline",
            "spectrum_gauge",
            "versus_matrix",
        ):
            limit = 12
        if field == "symbol" and value.strip() in ("=", "×", "+", "−", "÷", "/"):
            checker.err("E0105", "an operator needs a term", expr.span)
        if not value.strip() or len(value) > limit:
            checker.err("E0201", f"{field} needs 1 to {limit} characters", expr.span)
        return value

    for field in spec.fields.split():
        prop = props.get(field, [None])[0]
        if field == "cols":
            if not prop or len(prop.items) not in (2, 3):
                checker.err("E0105", "cols needs two or three names", node.span)
                continue
            card[field] = [read(field, item) for item in prop.items]
        elif not prop or len(prop.items) != 1:
            checker.err("E0105", f"{kind} requires one {field}", node.span)
        else:
            card[field] = read(field, prop.items[0])

    card["rows"] = []
    columns = spec.columns.split()
    if kind == "versus_matrix":
        columns = ["label"] + ["mark"] * len(card.get("cols", []))
    for i, row in enumerate(rows):
        if len(row.items) != len(columns):
            checker.err("E0105", f"expected row {' '.join(columns)}", row.span)
            continue
        values = [read(name, item) for name, item in zip(columns, row.items)]
        if kind == "node_network" and values[1] == i:
            checker.err("E0105", "target must be a different node", row.span)
        if kind == "funnel_flow" and (
            values[1] < 0
            or (not i and not values[1])
            or card["rows"]
            and values[1] > card["rows"][-1][1]
        ):
            checker.err(
                "E0105", "funnel values must decrease from a positive start", row.span
            )
        card["rows"].append(values)
    if (
        kind == "stat_odometer"
        and all(k in card for k in spec.fields.split())
        and not (
            0 <= card["baseline"]
            and 0 <= card["stat"] <= card["goal"]
            and card["goal"] > 0
        )
    ):
        checker.err(
            "E0105",
            "expected nonnegative values and a positive goal at least as large as stat",
            node.span,
        )
    if kind == "citation_strip" and checker.pulse.claims:
        card["unverified"] = True
    if kind == "citation_strip" and checker.pulse.evidence:
        card["digests"] = [
            checker.env[key].evidence.sha256
            for key in sorted(set(checker.pulse.evidence))
        ]
