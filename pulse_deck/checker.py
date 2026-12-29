from __future__ import annotations

import csv
import hashlib
import json
import math
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from . import documentary, syntax as s
from .poster import MAX_COVER_SECONDS
from .audio import DEFAULT_VOICE, INTERNAL_TEMPO, VOICE_ROTATION, RETIRED_VOICES, VOICE_MIGRATION, is_grok_voice
from .craft_checks import check_deck_craft
from .demo import TITLE_CHARS, DemoError, check_action, check_stage, compile_shot, group_shots
from .demo_capture import MANIFEST, CaptureError, load_manifest
from .diagnostics import PulseError, Diagnostic, Span, suggest
from .dialogue import normalize_dialogue_speaker
from .education import TEMPLATES, lower_education
from .effects import HANDLERS, op
from .figures import INTERPOLATION, MEASURE, QUANTITY, Figure, find_bare_numerals, ratio_after, split_lead, stated_figures
from .grounding import Metric, card_metrics, measurements, mentions
from .ir import (ALL_KINDS, ASPECTS, DATAVIZ_KINDS, DEFAULT_BUDGET, DEFAULT_TEMPO, DEMO_KINDS, EVIDENCE_SHARE,
                 MAP_KINDS, MAX_VOICED_SECONDS, PACE_TEMPO, PACE_WPM, SNAP, SPEECH_WPM_PER_TEMPO, SVG_KINDS, VOICE_GRACE, WELCH_KINDS, WELCH_ROWS, WPM_RANGE, PulseIR,
                 DeckIR, Evidence, evidence_count, grid_seconds, swiss_beat_seconds)
from .kinetic import MotionTypo, PRIMITIVES, PRIMITIVE_ALIASES, TYPE_MOTIONS, check_motion
from .maps import lower_map
from .motion import TRANSITIONS, normalize_transition
from .parser import DEMO_ACTIONS, parse
from .motifs import tunings
from .styles import STYLES
from .timing import auto_tempo, deck_wpm, qwen_seconds, say_seconds, words
from .welch3d import STUDIO_PROPS, check_studio, lower_welch

QWEN_TEMPO_RANGE = (1.25, 2.1)
NATIVE_VOICES = {*VOICE_ROTATION, "voxcpm2", "voxcpm2-8bit"}
# Predicted Samantha decks fell within this share of the finished video on 19 of 20 held-out CTX-PROD-433 renders.
RUNTIME_MARGIN = 0.05
STILLS = (".png", ".jpg", ".jpeg", ".webp")
CLIPS = (".mp4", ".mov", ".webm")
CELLS = ("ok", "warn", "bad", "off")
SURFACES = ("ink", "accent")
PLATE_ZOOM = (1.2, 6.0)
COMMON_PROPS = ("say", "for", "enter", "transition", "host", "speaker", "motion", "motif")
PROPS = {
    **{k: ("region", "hub", "route", "focus", "callout", "unit", "source") for k in MAP_KINDS},
    **{kind: (*STUDIO_PROPS, row, "subtitle", "takeaway", "detail",
              *(("ratio", "cutaway", "slice_plane") if kind == "tensor_cube" else ()),
              *(("focus_slab",) if row in ("stage", "layer") else ())) for kind, row in WELCH_ROWS.items()},
    **{k: tuple(t.fields.split()) + (("row",) if t.rows[1] else ()) for k, t in TEMPLATES.items()},
    "hook": ("kicker", "description", "request", "proves"),
    "delta": ("unit", "chip"),
    "proof": ("stat", "badge", "crop", "pan", "start", "speed", "loupe", "box"),
    "split": ("winner", "layout", "crop_a", "pan_a", "crop_b", "pan_b"),
    "rank": ("bar", "winner"),
    "flow": ("title",),
    "code": ("line", "highlight", "title"),
    "timeline": ("active", "title"),
    "callout": ("stat", "source", "surface"),
    "matrix": ("cols", "row"),
    "flag": ("label", "caveat", "choices", "chosen"),
    "stamp": ("item",),
    "demo_stage": DEMO_ACTIONS,
    "bar_compare": ("unit", "bounds", "row", "winner", "delta", "source"),
    "pareto_scatter": ("x_axis", "y_axis", "optimize", "point", "source"),
    "spark_trend": ("unit", "bounds", "point", "inflect", "delta", "source"),
    "waterfall_delta": ("unit", "base", "step", "total", "source"),
    "matrix_heatmap": ("unit", "bounds", "cols", "row", "threshold", "source"),
}
REPEATABLE = {"hub", "route", *WELCH_ROWS.values(), "line", "row", "item", "point", "step", "motion", "proves", *DEMO_ACTIONS} - {"device_switch"}
KIND_ALIASES = {"intro": "hook", "title": "hook", "teaser": "hook", "outro": "stamp", "end": "stamp", "cta": "stamp",
                "chart": "bar_compare", "bar_chart": "bar_compare", "comparison": "split",
                "stat": "callout", "quote": "quote_evidence", "screenshot": "proof"}
PROP_ALIASES = {"voiceover": "say", "narration": "say", "duration": "for", "hold": "for",
                "animation": "motion", "image": "media", "video": "clip", "zoom": "loupe"}
CSV_NUM_RE = re.compile(r"^([+-]?\d+(?:\.\d+)?)([%A-Za-z]*)$")


def inside(node: s.Str, start: int, end: int) -> Span:
    """The span of characters `start..end` within a quoted string."""
    return Span(node.span.line, node.span.col + 1 + start, node.span.col + 1 + end)


def spoken_seconds(text: str, pace: int) -> float:
    return words(text) / pace * 60


def fmt(value: float) -> str:
    rounded = round(value, 2)
    return str(int(rounded)) if rounded == int(rounded) else f"{rounded:.2f}".rstrip("0")


@dataclass(frozen=True)
class NumV:
    value: float
    unit: str = ""
    prov: str = "const"
    claims: frozenset = frozenset()
    sources: frozenset = frozenset()
    paths: frozenset = frozenset()

    @property
    def shown(self) -> str:
        return fmt(self.value) + self.unit

    @property
    def type(self) -> str:
        return {"const": "Number<Literal>", "verified": "Number<Verified>", "unverified": "Claim<Unverified>"}[self.prov]


@dataclass(frozen=True)
class FileV:
    evidence: Evidence


@dataclass(frozen=True)
class CaptureV:
    evidence: Evidence


@dataclass(frozen=True)
class MetricsV:
    evidence: Evidence
    data: object
    path: tuple[str, ...] = ()


def _load_csv_metrics(path: Path) -> dict:
    """Parse a CSV file into a nested dict keyed by row identifier (and row_N) for dot-path lookup."""
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ValueError("empty CSV")
        key_col = reader.fieldnames[0]
        table: dict[str, dict] = {}
        for idx, raw_row in enumerate(reader):
            row_dict: dict[str, object] = {}
            for col, raw_val in raw_row.items():
                if col is None:
                    continue
                col_key = col.strip()
                val = (raw_val or "").strip()
                match = CSV_NUM_RE.match(val)
                if match:
                    num = float(match.group(1))
                    unit = match.group(2)
                    row_dict[col_key] = {"value": num, "unit": unit} if unit else num
                else:
                    row_dict[col_key] = val
            raw_id = (raw_row.get(key_col) or f"row_{idx}").strip()
            slug = re.sub(r"[^A-Za-z0-9_]+", "_", raw_id).strip("_")
            if raw_id:
                table[raw_id] = row_dict
            if slug and slug not in table:
                table[slug] = row_dict
            if slug.lower() and slug.lower() not in table:
                table[slug.lower()] = row_dict
            table[f"row_{idx}"] = row_dict
        if not table:
            raise ValueError("CSV has no data rows")
        return table


def _pareto_frontier_indices(points: list[dict], opt_x: str, opt_y: str) -> set[int]:
    """Return indices of non-dominated points under (opt_x, opt_y) in {'min', 'max'}."""
    frontier: set[int] = set()
    for i, p in enumerate(points):
        dominated = False
        for j, q in enumerate(points):
            if i == j:
                continue
            bx = (q["x"] <= p["x"]) if opt_x == "min" else (q["x"] >= p["x"])
            by = (q["y"] <= p["y"]) if opt_y == "min" else (q["y"] >= p["y"])
            sx = (q["x"] < p["x"]) if opt_x == "min" else (q["x"] > p["x"])
            sy = (q["y"] < p["y"]) if opt_y == "min" else (q["y"] > p["y"])
            if bx and by and (sx or sy):
                dominated = True
                break
        if not dominated:
            frontier.add(i)
    return frontier


def join(a: NumV, b: NumV) -> str:
    provs = {a.prov, b.prov}
    return "unverified" if "unverified" in provs else "verified" if "verified" in provs else "const"


class Checker:
    def __init__(self, base: Path, handlers: dict | None = None):
        self.base = base
        self.handlers = HANDLERS if handlers is None else handlers
        self.diags: list[Diagnostic] = []
        self.env: dict[str, object] = {}
        self.spans: dict[str, Span] = {}
        self.used: set[str] = set()
        self.claims: dict[str, dict] = {}
        self.pending: list[tuple[str, Span, str]] = []
        self.caveats: dict[str, Span] = {}
        self.pulse: PulseIR | None = None
        self.voiced: list[tuple[PulseIR, Span]] = []
        self.stated: list[NumV] = []
        self.said: list[NumV] = []
        self.onscreen: list[NumV] = []
        self.derived: list[NumV] = []
        self.seen: set[tuple[frozenset[str], float]] = set()
        self.asserted: list[tuple[s.Str, str]] = []
        self.demo_spans: dict[tuple[int, int], Span] = {}

    def err(self, code, message, span, label="", help=""):
        self.diags.append(Diagnostic(code, message, span, label, help))

    def warn(self, code, message, span, label="", help=""):
        self.diags.append(Diagnostic(code, message, span, label, help, "warning"))

    # values

    def evaluate(self, node: s.Expr) -> NumV | FileV | CaptureV | MetricsV | None:
        if isinstance(node, s.Num):
            return NumV(node.value, node.unit)
        if isinstance(node, s.Ref):
            return self.lookup(node)
        if isinstance(node, s.Bin):
            return self.arithmetic(node)
        if isinstance(node, s.Call):
            return self.call(node)
        self.err("E0105", "expected a number here", node.span, "this is not a number")
        return None

    def lookup(self, node: s.Ref):
        name = node.path[0]
        if name not in self.env:
            self.err("E0101", f"unknown name `{name}`", node.span, "not declared in this deck",
                     suggest(name, self.env) or "declare it with `use` or `let` above this line")
            return None
        self.used.add(name)
        value = self.env[name]
        if value is None:
            return None
        if isinstance(value, MetricsV):
            data = value.data
            for depth, key in enumerate(node.path[1:], 1):
                if not isinstance(data, dict) or key not in data:
                    have = ", ".join(sorted(data)[:6]) if isinstance(data, dict) else "a leaf value"
                    hint = suggest(key, data) if isinstance(data, dict) else ""
                    self.err("E0303", f"metric `{'.'.join(node.path[:depth + 1])}` is not in {Path(value.evidence.path).name}",
                             node.span, "Proof<Verified> needs a measured value", f"{hint} keys here: {have}".strip())
                    return None
                data = data[key]
            unit = ""
            if isinstance(data, dict) and isinstance(data.get("value"), (int, float)):
                data, unit = data["value"], str(data.get("unit", ""))
            if isinstance(data, bool) or not isinstance(data, (int, float)):
                self.err("E0303", f"metric `{'.'.join(node.path)}` is not a number", node.span,
                         "expected a measured number", "point at a numeric leaf of the JSON file")
                return None
            return NumV(float(data), unit, "verified", sources=frozenset({name}), paths=frozenset({".".join(node.path)}))
        if len(node.path) > 1:
            self.err("E0105", f"`{name}` has no fields", node.span, "only metrics evidence has fields")
            return None
        return value

    def number(self, node: s.Expr) -> NumV | None:
        value = self.evaluate(node)
        if value is None or isinstance(value, NumV):
            return value
        self.err("E0105", "expected a number here", node.span, "this is media evidence, not a number")
        return None

    def arithmetic(self, node: s.Bin) -> NumV | None:
        a, b = self.number(node.left), self.number(node.right)
        if a is None or b is None:
            return None
        unit = a.unit or b.unit
        if node.op in "+-":
            if a.unit and b.unit and a.unit != b.unit:
                self.err("E0305", f"unit mismatch: {a.unit} {node.op} {b.unit}", node.span,
                         f"Number<{a.unit}> {node.op} Number<{b.unit}>", "convert one side so both carry the same unit")
                return None
            value = a.value + b.value if node.op == "+" else a.value - b.value
        elif node.op == "*":
            if a.unit and b.unit:
                self.err("E0305", f"unit mismatch: {a.unit} * {b.unit}", node.span, "v0 has no compound units",
                         "multiply by a plain number")
                return None
            value = a.value * b.value
        else:
            if b.value == 0:
                self.err("E0105", "division by zero", node.right.span, "this is zero")
                return None
            if a.unit and b.unit and a.unit != b.unit:
                self.err("E0305", f"unit mismatch: {a.unit} / {b.unit}", node.span, "v0 has no compound units")
                return None
            unit = "" if a.unit == b.unit else a.unit
            value = a.value / b.value
        return NumV(value, unit, join(a, b), a.claims | b.claims, a.sources | b.sources, a.paths | b.paths)

    def call(self, node: s.Call) -> NumV | None:
        if node.name == "claim" and len(node.args) == 1:
            inner = self.number(node.args[0])
            return inner and replace(inner, prov="unverified", claims=inner.claims or frozenset({"<anonymous>"}))
        if node.name == "round" and node.args:
            inner = self.number(node.args[0])
            places = self.number(node.args[1]) if len(node.args) > 1 else NumV(0)
            return inner and places and replace(inner, value=round(inner.value, int(places.value)))
        if node.name == "abs" and len(node.args) == 1:
            inner = self.number(node.args[0])
            return inner and replace(inner, value=abs(inner.value))
        if node.name in ("min", "max") and len(node.args) >= 2:
            vals = [self.number(arg) for arg in node.args]
            if any(v is None for v in vals):
                return None
            units = {v.unit for v in vals if v.unit}
            if len(units) > 1:
                self.err("E0305", f"unit mismatch in `{node.name}`: {', '.join(sorted(units))}", node.span)
                return None
            chosen = min(vals, key=lambda v: v.value) if node.name == "min" else max(vals, key=lambda v: v.value)
            prov = "unverified" if any(v.prov == "unverified" for v in vals) else "verified" if any(v.prov == "verified" for v in vals) else "const"
            claims = frozenset().union(*(v.claims for v in vals))
            sources = frozenset().union(*(v.sources for v in vals))
            paths = frozenset().union(*(v.paths for v in vals))
            return NumV(chosen.value, next(iter(units), ""), prov, claims, sources, paths)
        if node.name == "pct" and len(node.args) == 2:
            before, after = self.number(node.args[0]), self.number(node.args[1])
            if before is None or after is None:
                return None
            if before.value == 0:
                self.err("E0105", "division by zero in `pct`", node.args[0].span, "baseline is zero")
                return None
            if before.unit and after.unit and before.unit != after.unit:
                self.err("E0305", f"unit mismatch in `pct`: {before.unit} vs {after.unit}", node.span)
                return None
            return NumV(round((after.value - before.value) / abs(before.value) * 100.0, 1), "%",
                        join(before, after), before.claims | after.claims, before.sources | after.sources,
                        before.paths | after.paths)
        if node.name in ("file", "metrics", "table", "capture"):
            self.err("E0105", f"`{node.name}(...)` only binds evidence in a `use` statement", node.span)
        else:
            self.err("E0101", f"unknown function `{node.name}`", node.span, "", "functions: claim, round, abs, min, max, pct")
        return None

    def ground(self, node: s.Expr, value: NumV | None, slot: str, ratio: str = "") -> NumV | None:
        """An evidence slot takes Number<Verified>, or a claim that a flag caveats."""
        if value is None:
            return None
        if value.prov == "const":
            self.err("E0301", f"ungrounded number in {slot}", node.span, f"{value.type}, expected Number<Verified>",
                     self.binding(value.value, value.unit)
                     or "read it from metrics(\"file.json\"), or mark it `let x = claim(...)` and caveat it in a flag")
        else:
            self.show(node, value, slot, ratio)
        return value

    def show(self, node: s.Expr, value: NumV, slot: str, ratio: str = ""):
        """Record a bound number: a claim owes a caveat, a measurement is evidence.

        `ratio` is the `x` or `%` written beside it, which is part of what the viewer reads.
        """
        if value.prov == "unverified":
            self.pending += [(claim, node.span, slot) for claim in sorted(value.claims)]
            self.pulse.claims += sorted(value.claims)
        else:
            self.pulse.evidence += sorted(value.sources)
        if slot == "say":
            self.said.append(value)
            return
        value = replace(value, unit=value.unit or ratio)
        # A card may speak the gap, ratio or percentage change between two numbers it shows side by side.
        for other in self.onscreen:
            if value.value and other.value and value.unit == other.unit:
                big, small = sorted((abs(value.value), abs(other.value)), reverse=True)
                prov, claims = join(value, other), value.claims | other.claims
                changes = ((abs(value.value - other.value), value.unit), (big / small, "x"),
                           ((big / small - 1) * 100, "%"), ((1 - small / big) * 100, "%"))
                self.derived += [NumV(change, unit, prov, claims) for change, unit in changes]
        self.onscreen.append(value)
        self.pulse.figures.add((value.paths, value.value))
        self.stated.append(value)

    def measurements(self) -> dict[str, NumV]:
        """Every number in the declared metrics files, by the path a deck would write."""
        found = {}

        def walk(name: str, path: tuple[str, ...], data):
            if not isinstance(data, dict):
                if isinstance(data, (int, float)) and not isinstance(data, bool):
                    found[".".join(path)] = NumV(float(data))
            elif isinstance(data.get("value"), (int, float)):
                found[".".join(path)] = NumV(float(data["value"]), str(data.get("unit", "")))
            else:
                for key, child in data.items():
                    if re.fullmatch(r"[A-Za-z_]\w*", key):
                        walk(name, (*path, key), child)

        for name, value in self.env.items():
            if isinstance(value, MetricsV):
                walk(name, (name,), value.data)
        return found

    def binding(self, value: float, unit: str = "", said: Figure | None = None) -> str:
        """The exact replacement for a typed or `said` number that a declared metrics file already holds."""
        def fits(path: str, held: NumV) -> bool:
            if unit in ("", held.unit) or held.unit or unit not in ("x", "%"):
                return unit in ("", held.unit)
            # A whole number with no unit is usually a count. Never offer 300 frames as the source of a 300x claim.
            units = {value.unit for value in self.stated if path in value.paths}
            return not units & ({"x", "%"} - {unit}) and not (held.value.is_integer() and (said or "" in units))

        known = [(path, held) for path, held in self.measurements().items() if fits(path, held)]
        same = [(path, held) for path, held in known if fmt(held.value) == fmt(value)] or [
            (path, held) for path, held in known if said and said.matches(held.value, held.unit or unit)]
        if not same:
            return ""
        spelled = [f"`{{{path}}}{unit if not held.unit else ''}`" for path, held in same[:3]]
        return f"that number is in your metrics, so write {' or '.join(spelled)}"

    def ground_dataviz(self, node: s.Expr, value: NumV | None, slot: str) -> NumV | None:
        """Every plotted value, axis bound, and delta in a data-viz primitive must trace to verified JSON/CSV evidence."""
        if value is None:
            return None
        if value.prov == "const":
            self.err(
                "E0308",
                f"unverified literal `{value.shown}` in {slot}",
                node.span,
                "ChartValue<Literal>, expected Number<Verified>",
                'bind it from metrics("file.json") or table("file.csv"), or declare `let x = claim(...)` and caveat it in a flag',
            )
        else:
            self.show(node, value, slot)
        return value

    def text(self, node, cap: int | None, field: str, grounded=True, check_numerals=True,
             *, formatter: Callable[[NumV], str] | None = None, emphasize: bool = False, then: str = "") -> str:
        """Expand and check a string. `emphasize` stars its first bound number unless the author starred something.

        `then` is the text the viewer reads straight after it, so "times faster" there still belongs to the number.
        """
        if not isinstance(node, s.Str):
            self.err("E0105", f"{field} must be a string", node.span, "expected Text")
            return ""

        if check_numerals and self.pulse and self.pulse.kind in MAP_KINDS:
            raw = INTERPOLATION.sub(lambda m: " " * len(m[0]), node.value)
            for n in mentions(raw, strict_digits=True):
                self.err("E0308", f"unverified numeral `{raw[n.start:n.end]}` in {field}",
                         inside(node, n.start, n.end), "bind the reading from metrics or table evidence")
        elif check_numerals:
            for token, start_idx, end_idx in find_bare_numerals(node.value):
                figure = next(stated_figures(token))
                self.err(
                    "E0308",
                    f"unverified numeral `{token}` in {field} string",
                    inside(node, start_idx, end_idx),
                    "Text<NoBareNumerals>, expected {verified} or {claim}",
                    self.binding(figure.value, figure.unit) or
                    f'bind it from metrics(...) as {{m.field}}, or declare `let n = claim({token})` and use `{{n}}` with `flag "..." {{ caveat n }}`',
                )
        star = emphasize and "*" not in node.value

        def expand(match):
            nonlocal star
            ref = s.Ref(tuple(match["path"].split(".")), inside(node, match.end("prefix"), match.start("suffix")))
            value = self.number(ref)
            if grounded:
                value = self.ground(ref, value, field, ratio_after(f"{node.value} {then}", match.start("suffix"))[0])
            if not value:
                return match.group(0)
            shown, suffix = formatter(value) if formatter else value.shown, match["suffix"]
            if value.unit and re.match(rf"\s?{re.escape(value.unit)}(?!\w)", node.value[match.start("suffix"):]):
                shown = shown.removesuffix(value.unit).rstrip()
            shown = match["prefix"] + shown + suffix
            if star:
                star, shown = False, f"*{shown}*"
            return shown

        shown = QUANTITY.sub(expand, node.value)
        if cap is not None and words(shown) > cap:
            self.err("E0201", f"{field} has {words(shown)} words, cap is {cap}", node.span,
                     f"Text<Words <= {cap}>", "on-card text is a label; move the sentence into `say`")
        return shown

    def stat(self, node: s.Expr, caption: s.Expr | None) -> str:
        """A hero number: a bound expression, or text that spells its unit, as in `"{m.speedup}x"`."""
        then = caption.value if isinstance(caption, s.Str) else ""
        if isinstance(node, s.Str):
            shown = self.text(node, 3, "stat", then=then)
            if not INTERPOLATION.search(node.value) and not find_bare_numerals(node.value):
                self.err("E0105", "a stat is a number", node.span, "expected a bound number",
                         'write stat m.path, or stat "{m.path}x" to add a unit')
            return shown
        value = self.ground(node, self.number(node), "stat", ratio_after(then, 0)[0])
        return value.shown if value else ""

    def headline(self, node, stat: s.Expr | None, cap: int, *, hero: bool) -> tuple[str, str]:
        """Give a card one dominant number and never print it twice.

        A caption that opens with its only number hands that number to the stat slot, unless the next word is its unit.
        Otherwise the number is starred in place.
        """
        lead = split_lead(node) if hero and isinstance(node, s.Str) else None
        if lead:
            quantity, path, caption = lead
            repeated = isinstance(stat, s.Ref) and ".".join(stat.path) == path or (
                isinstance(stat, s.Str) and INTERPOLATION.findall(stat.value) == [path])
            if repeated or stat is None and not INTERPOLATION.search(caption.value) and not MEASURE.match(caption.value):
                return self.text(quantity, 3, "stat", then=caption.value), self.text(caption, cap, "text")
        shown = self.stat(stat, node) if stat else ""
        if isinstance(stat, s.Ref) and isinstance(node, s.Str) and ".".join(stat.path) in INTERPOLATION.findall(node.value):
            self.warn("W0311", "the caption repeats the stat", node.span, "one number, printed twice", "caption the stat with what it means")
        return shown, self.text(node, cap, "text", emphasize=not shown)

    def check_figure(self, node: s.Str, figure: Figure, where: str):
        same = [value for value in (*self.stated, *self.said, *self.derived) if figure.matches(value.value, value.unit)]
        span = inside(node, figure.start, figure.end)
        if not same:
            self.unstated(figure, span, where)
        elif all(value.prov == "unverified" for value in same):
            owed = {claim for claim, _, _ in self.pending}
            if not same[0].claims & owed:
                self.pending.append((min(same[0].claims), span, where))

    def check_assertions(self):
        # A caveat may count things ("1 laptop") but not invent a multiple or a percentage.
        for node, where in self.asserted:
            for figure in stated_figures(node.value):
                if figure.unit in ("x", "%"):
                    self.check_figure(node, figure, where)

    def unstated(self, figure: Figure, span: Span, where: str):
        shown = ", ".join(dict.fromkeys(value.shown for value in self.stated))
        self.err("E0308", f"`{figure.text}` in {where} is not a number this deck shows", span,
                 "Speech<Figures in Evidence>",
                 self.binding(figure.value, figure.unit, figure) or
                 (f"this deck shows {shown}. " if shown else "") +
                 f'Cut the figure, or declare `let n = claim({fmt(figure.value)}{figure.unit})`, show {{n}} and caveat it in a flag')

    # declarations

    def use(self, node: s.Use):
        if node.name in self.env:
            self.err("E0102", f"`{node.name}` is already declared", node.span, "second declaration")
            return
        self.env[node.name] = None
        source = node.source
        if not (isinstance(source, s.Call) and source.name in ("file", "metrics", "table", "capture") and source.args and isinstance(source.args[0], s.Str)):
            self.err("E0105", "`use` binds evidence", node.source.span,
                     'expected file("path"), metrics("path.json"), table("path.csv") or capture("folder")')
            return
        target = source.args[0]
        path = (self.base / target.value).resolve()
        if source.name == "capture":
            path = path if path.suffix == ".json" else path / MANIFEST
            try:
                load_manifest(path)
            except CaptureError as error:
                self.err("E0802", str(error), target.span, "Capture<Verified> must exist and match its hashes",
                         "record it with: pulse demo capture <script>")
                return
        if not path.is_file():
            self.err("E0302", f"evidence file not found: {target.value}", target.span, "Evidence<Verified> must exist on disk",
                     "render or capture the real artifact first; a proof cannot point at nothing")
            return
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if len(source.args) > 1 and isinstance(source.args[1], s.Str) and not digest.startswith(source.args[1].value.lower()):
            self.err("E0304", f"evidence changed since it was pinned: {target.value}", source.args[1].span,
                     f"file is now sha256 {digest[:12]}", "review the new artifact, then update the pin")
            return
        suffix = path.suffix.lower()
        if source.name == "capture":
            self.env[node.name] = CaptureV(Evidence(node.name, "capture", str(path), digest, node.span))
        elif source.name in ("metrics", "table"):
            if suffix == ".csv":
                try:
                    data = _load_csv_metrics(path)
                except ValueError:
                    self.err("E0303", f"CSV evidence file is empty or invalid: {target.value}", target.span)
                    return
                self.env[node.name] = MetricsV(Evidence(node.name, "table", str(path), digest, node.span), data)
            else:
                try:
                    data = json.loads(path.read_text())
                except ValueError:
                    self.err("E0303", f"metrics file is not valid JSON: {target.value}", target.span)
                    return
                self.env[node.name] = MetricsV(Evidence(node.name, "metrics", str(path), digest, node.span), data)
        elif suffix in STILLS + CLIPS:
            kind = "image" if suffix in STILLS else "video"
            self.env[node.name] = FileV(Evidence(node.name, kind, str(path), digest, node.span))
        else:
            self.err("E0302", f"unsupported evidence type {suffix or 'with no extension'}", target.span,
                     "expected an image or a clip", f"use one of {' '.join(STILLS + CLIPS)}")
            return
        self.spans[node.name] = node.span

    def let(self, node: s.Let):
        if node.name in self.env:
            self.err("E0102", f"`{node.name}` is already declared", node.span, "second declaration")
            return
        self.env[node.name] = None
        value = self.number(node.expr)
        if value is None:
            return
        if "<anonymous>" in value.claims:
            value = replace(value, claims=(value.claims - {"<anonymous>"}) | {node.name})
            self.claims[node.name] = {"value": value.shown, "span": node.span, "caveated_by": None}
        self.env[node.name] = value
        self.spans[node.name] = node.span

    # beats

    def media(self, node, what: str) -> Evidence | None:
        if isinstance(node, s.Str):
            self.err("E0301", f"{what} must be declared evidence, not a path", node.span,
                     "Text, expected Evidence<Verified>", f'bind it first: use shot = file("{node.value}")')
            return None
        value = self.evaluate(node) if isinstance(node, s.Ref) else None
        if isinstance(value, FileV):
            self.pulse.evidence.append(value.evidence.name)
            return value.evidence
        if value is not None or not isinstance(node, s.Ref):
            self.err("E0301", f"{what} needs media evidence", node.span, "expected Evidence<Image | Video>",
                     'bind a real artifact: use shot = file("shots/site.png")')
        return None

    def capture(self, call: s.Call, index: int) -> Evidence | None:
        """Bind the stage's `capture=`, either a `use` name or a path."""
        node = next(arg.value for arg in call.args if isinstance(arg, s.Named) and arg.name == "capture")
        if isinstance(node, s.Str):
            name = f"@capture{index}"
            self.use(s.Use(name, s.Call("capture", (node,), node.span), node.span))
            node = s.Ref((name,), node.span)
        value = self.evaluate(node) if isinstance(node, s.Ref) else None
        if isinstance(value, CaptureV):
            self.pulse.evidence.append(value.evidence.name)
            return value.evidence
        if value is not None or not isinstance(node, s.Ref):
            self.err("E0802", "demo_stage needs a recorded capture", node.span, "expected Evidence<Capture>",
                     'use shot = capture("captures/site"), or capture="captures/site"')
        return None

    def demo_actions(self, beat: PulseIR, node: s.Pulse):
        for prop in node.props:
            if prop.name in DEMO_ACTIONS:
                try:
                    beat.card["demo"]["actions"].append(check_action(prop, beat))
                    self.demo_spans[beat.index, len(beat.card["demo"]["actions"]) - 1] = prop.span
                except ValueError as error:
                    self.demo_error(error, prop.span)

    def demo_error(self, error: ValueError, span: Span):
        self.err(getattr(error, "code", "E0801"), str(error), span, "", getattr(error, "help", ""))

    def demo_shots(self, beats: list[PulseIR], aspects: list[str]):
        """Walk every shot at every size the deck renders, so a target or label that misses fails here and not on film."""
        cards = [beat.card for beat in beats]
        if any(card["type"] in DEMO_KINDS and "capture" not in card["demo"] for card in cards):
            return
        for run in group_shots(cards):
            told = set()
            for aspect in aspects:
                where = lambda at: self.demo_spans.get((beats[run[at[0]]].index, at[1]), beats[run[at[0]]].span)
                try:
                    _, shot = compile_shot([cards[i] for i in run], [beats[i].seconds for i in run], aspect)
                except DemoError as error:
                    self.demo_error(error, where(error.at or (0, -1)))
                    break
                for at, code, message in shot.warnings:
                    if (at, code) not in told:
                        told.add((at, code))
                        self.warn(code, message, where(at), f"at {aspect}")

    def coords(self, node, count: int, what: str) -> list[float] | None:
        items = node.items if isinstance(node, s.Tup) else ()
        values = [self.number(item) for item in items]
        if len(items) != count or None in values:
            self.err("E0105", f"{what} takes ({', '.join('n' * count)})", node.span, f"expected {count} numbers")
            return None
        return [v.value for v in values]

    def word(self, node, choices: tuple[str, ...], what: str) -> str | None:
        if isinstance(node, s.Ref) and len(node.path) == 1 and node.path[0] in choices:
            return node.path[0]
        hint = suggest(node.path[0], choices) if isinstance(node, s.Ref) else ""
        self.err("E0105", f"{what} must be one of {' | '.join(choices)}", node.span, f"expected {' | '.join(choices)}", hint)
        return None

    def labels(self, items, low: int, high: int, cap: int, field: str, owner: Span, arrows: bool) -> list[str]:
        nodes = [item for item in items if not isinstance(item, s.Arrow)]
        if arrows and len(items) != max(1, 2 * len(nodes) - 1):
            self.err("E0002", f"{field} are joined with ->", owner, "", '"A" -> "B" -> "C"')
        if not low <= len(nodes) <= high:
            self.err("E0206", f"{field} needs {low} to {high} entries, found {len(nodes)}", owner, f"List<{low}..{high}>")
        return [self.text(node, cap, f"{field} entry") for node in nodes]

    def verified_pair(self, node, slot: str, same_unit: bool = True) -> tuple[NumV, NumV] | None:
        items = node.items if isinstance(node, s.Tup) else ()
        if len(items) != 2:
            self.err("E0105", f"{slot} takes (low, high)", node.span, "expected 2 verified numbers")
            return None
        lo = self.ground_dataviz(items[0], self.number(items[0]), f"{slot} first")
        hi = self.ground_dataviz(items[1], self.number(items[1]), f"{slot} second")
        if lo is None or hi is None:
            return None
        if same_unit and lo.unit and hi.unit and lo.unit != hi.unit:
            self.err("E0305", f"unit mismatch in {slot}: {lo.unit} vs {hi.unit}", node.span)
            return None
        return lo, hi

    def dataviz_delta(self, prop: s.Prop, label_cap: int) -> dict | None:
        items = prop.items
        if len(items) != 4 or not isinstance(items[1], s.Arrow):
            self.err("E0105", 'delta is written: delta before -> after "Label"', prop.span)
            return None
        before = self.ground_dataviz(items[0], self.number(items[0]), "delta before")
        after = self.ground_dataviz(items[2], self.number(items[2]), "delta after")
        text = self.text(items[3], label_cap, "delta label")
        if before is None or after is None:
            return None
        if before.unit and after.unit and before.unit != after.unit:
            self.err("E0305", f"unit mismatch: {before.unit} -> {after.unit}", items[0].span.to(items[2].span))
            return None
        diff = after.value - before.value
        pct = round(diff / abs(before.value) * 100.0, 1) if before.value != 0 else 0.0
        ratio = round(before.value / after.value, 2) if after.value != 0 else 0.0
        return {
            "before": before.value,
            "after": after.value,
            "diff": round(diff, 4),
            "pct": pct,
            "ratio": ratio,
            "unit": after.unit or before.unit,
            "label": text,
        }

    def lower(self, node: s.Pulse, index: int) -> PulseIR | None:
        if self.documentary and node.kind in documentary.ALIASES:
            node = replace(node, kind=documentary.ALIASES[node.kind])
        if node.kind not in ALL_KINDS:
            self.err("E0101", f"unknown beat kind `{node.kind}`", node.span, "not a card template",
                     suggest(node.kind, ALL_KINDS, KIND_ALIASES))
            return None
        spec = ALL_KINDS[node.kind]
        caps = spec["caps"]
        beat = self.pulse = PulseIR(index, node.kind, {"type": node.kind}, None, 0.0, 0.0, node.span)
        card = beat.card
        self.onscreen = []
        props: dict[str, list[s.Prop]] = {}
        common = ("say", "for", "transition", "enter", "host", "speaker") if node.kind in WELCH_KINDS else COMMON_PROPS
        allowed = PROPS[node.kind] + common
        if node.kind in ("proof", "hook", "callout"):
            allowed += ("media", "clip", "crop", "loupe")
        if node.kind == "proof":
            allowed += ("cutaway",)
        if self.documentary and node.kind == "flag":
            allowed += ("clip",)
        for prop in node.props:
            if prop.name not in allowed:
                shorthand = [k + "s" for k in ("line", "row") if k in allowed]
                if node.kind == "stamp":
                    shorthand.extend(("done", "live"))
                if prop.name == "unit" and "stat" in allowed:
                    self.err("E0103", f"`{node.kind}` has no property `unit`", prop.span, "unknown property",
                             'write the unit with the number: stat "{m.path}x"')
                    continue
                hint = suggest(prop.name, (*allowed, *shorthand, "from", *PRIMITIVES), PROP_ALIASES | PRIMITIVE_ALIASES)
                self.err("E0103", f"`{node.kind}` has no property `{prop.name}`", prop.span, "unknown property",
                         f"{hint} allowed: {' '.join(allowed)}")
            elif prop.name in props and prop.name not in REPEATABLE:
                self.err("E0102", f"`{prop.name}` is set twice", prop.span, "second value")
            else:
                if (prop.name not in ("motion", "motif") and prop.name not in DEMO_ACTIONS
                        and not (node.kind in WELCH_KINDS and prop.name in (WELCH_ROWS[node.kind], *STUDIO_PROPS))
                        and not (node.kind in MAP_KINDS and prop.name == "route")
                        and any(isinstance(x, s.Named) for x in prop.items)):
                    self.err("E0002", f"unexpected named option in `{prop.name}`", prop.span,
                             "", "this property takes positional values")
                    continue
                props.setdefault(prop.name, []).append(prop)

        def one(name: str, count: int | None = 1) -> s.Prop | None:
            prop = props.get(name, [None])[0]
            if prop and count is not None and len(prop.items) != count:
                self.err("E0105", f"`{name}` takes {count} value{'s' * (count != 1)}", prop.span)
                return None
            return prop

        def label(name: str, into: str | None = None, check_numerals: bool = True):
            prop = one(name)
            if prop:
                card[into or name] = self.text(prop.items[0], caps.get(into or name), into or name, check_numerals=check_numerals)

        def head(shape: str, usage: str) -> bool:
            got = "".join(">" if isinstance(i, s.Arrow) else "s" if isinstance(i, s.Str) else "e" for i in node.items)
            ok = re.fullmatch(shape, got) is not None
            if not ok:
                self.err("E0104", f"`{node.kind}` is written: {usage}", node.span, "wrong arguments")
            return ok

        if "motif" in props:
            tuned = self.tune_motif(props["motif"][0])
            if tuned:
                card["motif"] = tuned
        camera = []
        items = node.items
        plate = one("media") or one("clip")
        if "media" in props and "clip" in props:
            self.err("E0102", "choose either media or clip", node.span)
        if plate:
            target = plate.items[0]
            if not isinstance(target, s.Str):
                self.err("E0105", "plate requires a quoted file path", plate.span)
            else:
                name = f"@plate{index}"
                self.use(s.Use(name, s.Call("file", (target,), target.span), target.span))
                found = self.media(s.Ref((name,), target.span), plate.name)
                if found:
                    expected = "image" if plate.name == "media" else "video"
                    if found.kind != expected:
                        self.err("E0302", f"expected {expected} evidence for {plate.name}", target.span)
                    card.update(media=found.path, plate=plate.name)
            self.frame_plate(card, one("crop"), one("loupe"))
        elif node.kind != "proof":
            for name in {"crop", "loupe"} & props.keys():
                self.err("E0104", f"`{name}` on `{node.kind}` needs `media:` or `clip:`", props[name][0].span)
        match node.kind:
            case kind if kind in WELCH_KINDS:
                lower_welch(self, node, props, beat, self.studio)
            case "hook":
                if head("s", 'hook "Thesis"'):
                    card["text"] = self.text(items[0], caps["text"], "text", emphasize=True)
                label("kicker")
                label("description")
                label("request", check_numerals=False)
                if "request" in card or "proves" in props:
                    claims = [self.text(prop.items[0], 12, "proof claim", check_numerals=False)
                              for prop in props.get("proves", []) if len(prop.items) == 1]
                    if (not card.get("request", "").strip() or len(claims) != len(props.get("proves", []))
                        or not 3 <= len(claims) <= 5 or not all(claims)):
                        self.err("E0610", "a proof cover needs one request and three to five proves lines", node.span)
                    card["proves"] = claims
                for key in ("text", "description"):
                    if key == "text" and self.documentary and card.get("plate") == "clip" and "proves" not in card:
                        continue  # A finished shot can carry its own opening title.
                    if key in card and not card[key].replace("*", "").strip():
                        self.err("E0610", f"opening {key} cannot be empty", node.span)
                if len(card.get("description", "")) > 64:
                    self.err("E0610", "the poster description needs to fit one line", node.span,
                             "keep it under 65 characters")
            case "delta":
                if head("e>es", 'delta before -> after "what moved"'):
                    before = self.ground(items[0], self.number(items[0]), "before")
                    after = self.ground(items[2], self.number(items[2]), "after")
                    card["sub"] = self.text(items[3], caps["sub"], "sub")
                    if before and after:
                        if before.unit != after.unit and before.unit and after.unit:
                            self.err("E0305", f"unit mismatch: {before.unit} -> {after.unit}", items[0].span.to(items[2].span),
                                     "a delta compares like with like")
                        card["before"], card["after"] = fmt(before.value), fmt(after.value)
                        if before.unit or after.unit:
                            card["unit"] = after.unit or before.unit
                label("unit", check_numerals=False)
                label("chip")
            case "proof":
                if "cutaway" in props:
                    from .cutaway import lower
                    if props.keys() & {"media", "clip", "crop", "loupe", "pan", "start", "speed", "box"}:
                        self.err("E0102", "cutaway supplies its own camera and media", node.span)
                    try:
                        card["cutaway"] = lower(props["cutaway"][0].items)
                    except ValueError as error:
                        self.err("E0105", str(error), props["cutaway"][0].span)
                if plate or "cutaway" in props:
                    title = items[0] if head("s", 'proof "Headline" { media: "path.png" }') else None
                elif title := items[1] if head("[es]s", 'proof evidence "Headline"') else None:
                    found = self.media(items[0], "proof")
                    if found:
                        card["media"] = found.path
                stat = self.stat(prop.items[0], title) if (prop := one("stat")) else ""
                if title:
                    card["headline"] = self.text(title, caps["headline"] - words(stat), "headline", emphasize=not stat)
                    if stat:
                        card["headline"] = f"*{stat}* {card['headline']}"
                label("badge")
                if not plate and (prop := one("crop")) and (at := self.coords(prop.items[0], 3, "crop")):
                    card["crop"] = at
                for name in ("start", "speed"):
                    if (prop := one(name)) and (value := self.number(prop.items[0])):
                        card[name] = value.value
                if (prop := one("pan")) and (at := self.coords(prop.items[0], 2, "pan")):
                    camera.append(op("Camera", "pan", to=at, side=""))
                if not plate and (prop := one("loupe", None)):
                    lens = self.loupe(prop)
                    if lens:
                        camera.append(op("Camera", "loupe", **lens))
                if (prop := one("box", 2)) and (rect := self.coords(prop.items[0], 4, "box")):
                    camera.append(op("Camera", "box", rect=rect, label=self.text(prop.items[1], 3, "box label")))
            case "split":
                if head("[es]se[es]s", 'split left "Label" vs right "Label"'):
                    if not (isinstance(items[2], s.Ref) and items[2].path == ("vs",)):
                        self.err("E0104", "`split` joins its two sides with `vs`", items[2].span)
                    for side, at in (("a", 0), ("b", 3)):
                        found = self.media(items[at], f"split side {side}")
                        card[side] = {"label": self.text(items[at + 1], 2, f"{side} label")}
                        if found:
                            card[side]["media"] = found.path
                        if (prop := one(f"crop_{side}")) and (crop := self.coords(prop.items[0], 3, "crop")):
                            card[side]["crop"] = crop
                        if (prop := one(f"pan_{side}")) and (to := self.coords(prop.items[0], 2, "pan")):
                            camera.append(op("Camera", "pan", to=to, side=side))
                if (prop := one("winner")) and (won := self.word(prop.items[0], ("a", "b"), "winner")):
                    card["winner"] = won
                if (prop := one("layout")) and (way := self.word(prop.items[0], ("rows", "cols"), "layout")):
                    card["layout"] = way
            case "rank":
                if head("s", 'rank "Title" { bar "Label" value ... }'):
                    card["title"] = self.text(items[0], caps["title"], "title")
                bars = props.get("bar", [])
                if not 3 <= len(bars) <= 4:
                    pair = [".".join(bar.items[1].path) for bar in bars if len(bar.items) == 2 and isinstance(bar.items[1], s.Ref)]
                    self.err("E0206", f"rank needs 3 to 4 bars, found {len(bars)}", node.span, "List<3..4>",
                             f'two values are a delta: delta {pair[0]} -> {pair[1]} "What moved": "Spoken line."'
                             if len(pair) == len(bars) == 2 else "")
                card["bars"] = []
                for bar in bars:
                    if len(bar.items) != 2:
                        self.err("E0105", 'a bar is written: bar "Label" value', bar.span)
                        continue
                    value = self.ground(bar.items[1], self.number(bar.items[1]), "bar value")
                    card["bars"].append({"label": self.text(bar.items[0], 2, "bar label"), "value": (int(value.value) if value.value == int(value.value) else value.value) if value else 0})
                if (prop := one("winner")) and (won := self.word(prop.items[0], ("max", "min"), "winner")):
                    card["winner"] = won
            case "flow":
                card["nodes"] = self.labels(items, 2, 3, 2, "nodes", node.span, True)
                label("title")
            case "timeline":
                card["steps"] = self.labels(items, 3, 4, 3, "steps", node.span, True)
                label("title")
                if (prop := one("active")) and (value := self.number(prop.items[0])):
                    card["active"] = int(value.value)
                elif "active" not in props:
                    self.err("E0104", "timeline needs `active n`", node.span, "which step is lit?")
            case "code":
                head("", "code { line \"...\" }")
                lines = props.get("line", [])
                if not 2 <= len(lines) <= 4:
                    self.err("E0206", f"code needs 2 to 4 lines, found {len(lines)}", node.span, "List<2..4>")
                card["lines"] = []
                for line in lines:
                    shown = self.text(line.items[0], None, "line", check_numerals=False) if len(line.items) == 1 else ""
                    if len(shown) > 30:
                        self.err("E0201", f"line has {len(shown)} characters, cap is 30", line.items[0].span, "Text<Chars <= 30>")
                    card["lines"].append(shown)
                label("title")
                if (prop := one("highlight")) and (value := self.number(prop.items[0])):
                    card["highlight"] = int(value.value)
            case "callout":
                stat = prop.items[0] if (prop := one("stat")) else None
                if head("s", 'callout "{m.path}x what it means": "Spoken line."'):
                    shown, card["text"] = self.headline(items[0], stat, caps["text"], hero=not plate)
                    if shown:
                        card["stat"] = shown
                if (prop := one("surface")) and (surface := self.word(prop.items[0], SURFACES, "surface")):
                    if plate:
                        self.err("E0105", "`surface` colors a callout without media", prop.span, "the plate already fills this card")
                    card["surface"] = surface
                label("source")
            case "matrix":
                if head("s?", 'matrix "Title" { cols "A" "B"; row "Label" ok bad }') and items:
                    card["title"] = self.text(items[0], caps["title"], "title")
                cols = one("cols", None)
                card["cols"] = self.labels(cols.items, 2, 3, 2, "cols", cols.span, False) if cols else []
                if not cols:
                    self.err("E0104", "matrix needs `cols`", node.span)
                rows = props.get("row", [])
                if not 2 <= len(rows) <= 3:
                    self.err("E0206", f"matrix needs 2 to 3 rows, found {len(rows)}", node.span, "List<2..3>")
                card["rows"] = []
                for row in rows:
                    cells = [self.word(cell, CELLS, "cell") for cell in row.items[1:]]
                    if len(cells) != len(card["cols"]):
                        self.err("E0206", f"row has {len(cells)} cells for {len(card['cols'])} columns", row.span)
                    name = self.text(row.items[0], 2, "row label") if row.items else ""
                    card["rows"].append({"label": name, "cells": cells})
            case "flag":
                if head("ss?", 'flag "What limits the claim": "Spoken line."'):
                    self.flag_text(items, props, card, caps)
                label("label", check_numerals=False)
                for item in (one("caveat", None) or s.Prop("", (), node.span)).items:
                    self.discharge(item)
                if prop := one("choices", None):
                    card["choices"] = [self.text(item, 3, "choice", check_numerals=False) for item in prop.items]
                    self.asserted += [(item, "flag choice") for item in prop.items if isinstance(item, s.Str)]
                if prop := one("chosen"):
                    card["chosen"] = self.text(prop.items[0], 3, "chosen", check_numerals=False)
                    if card["chosen"] not in card.get("choices", []):
                        self.err("E0105", "`chosen` must be one of `choices`", prop.items[0].span)
            case kind if kind in TEMPLATES:
                if head("s", f'{kind} "Title"'):
                    card["title"] = self.text(items[0], caps["title"], "title")
                    if not card["title"].strip() or len(card["title"]) > 36:
                        self.err("E0201", "title needs 1 to 36 characters", items[0].span)
                lower_education(self, node, card, props)
            case "demo_stage":
                call, *titles = items or (None,)
                if not isinstance(call, s.Call) or len(titles) > 1:
                    self.err("E0104", '`demo_stage` is written: demo_stage(capture="folder", frame=browser) "Title" { ... }', node.span,
                             "wrong arguments")
                    card["demo"] = {"actions": []}
                else:
                    try:
                        card["demo"] = check_stage(call)
                        if found := self.capture(call, index):
                            card["demo"]["capture"] = found.path
                    except DemoError as error:
                        card["demo"] = {"actions": []}
                        self.demo_error(error, call.span)
                    if titles:
                        card["title"] = self.text(titles[0], caps["title"], "title")
                        if len(card["title"].replace("*", "")) > TITLE_CHARS:
                            self.err("E0201", f"title is over {TITLE_CHARS} characters", titles[0].span, "", "a stage title is one line")
            case "stamp":
                if head("s?", 'stamp "Title" { item "Thing" DONE }') and items:
                    card["title"] = self.text(items[0], caps["title"], "title")
                entries = props.get("item", [])
                if not 3 <= len(entries) <= 5:
                    self.err("E0206", f"stamp needs 3 to 5 items, found {len(entries)}", node.span, "List<3..5>",
                             'list them together: stamp "Title": "Spoken line.", done "First" "Second", live "Third"')
                card["items"] = []
                for entry in entries:
                    if len(entry.items) != 2:
                        self.err("E0105", 'an item is written: item "Thing" DONE', entry.span)
                        continue
                    if self.documentary and isinstance(entry.items[1], s.Str):
                        card["items"].append({"text": self.text(entry.items[0], 3, "item"),
                                              "value": self.text(entry.items[1], 4, "value")})
                        continue
                    state = self.word(entry.items[1], ("LIVE", "DONE"), "state")
                    card["items"].append({"text": self.text(entry.items[0], 3, "item"), "state": state})
            case kind if kind in MAP_KINDS:
                if head("s", f'{kind} "Title"'):
                    card["title"] = self.text(items[0], caps["title"], "map title")
                for key in ("unit", "callout", "source"):
                    label(key)
                lower_map(self, node, props, card)
                if beat.claims:
                    self.err("E0308", "map labels require verified evidence", node.span)
            case "bar_compare":
                if head("s", 'bar_compare "Title" { row "Label" value ... }'):
                    card["title"] = self.text(items[0], caps["title"], "title")
                label("unit", check_numerals=False)
                label("source")
                rows = props.get("row", [])
                if not 2 <= len(rows) <= 6:
                    self.err("E0206", f"bar_compare needs 2 to 6 rows, found {len(rows)}", node.span, "List<2..6>")
                card["rows"] = []
                inferred_unit = ""
                for row in rows:
                    if len(row.items) != 2:
                        self.err("E0105", 'bar_compare row is written: row "Label" value', row.span)
                        continue
                    val = self.ground_dataviz(row.items[1], self.number(row.items[1]), "bar_compare value")
                    if val and val.unit and not inferred_unit:
                        inferred_unit = val.unit
                    card["rows"].append({
                        "label": self.text(row.items[0], 3, "row label"),
                        "value": val.value if val else 0.0,
                        "shown": val.shown if val else "0",
                    })
                if "unit" not in card and inferred_unit:
                    card["unit"] = inferred_unit
                card["winner"] = "max"
                if (prop := one("winner")) and (won := self.word(prop.items[0], ("max", "min"), "winner")):
                    card["winner"] = won
                if prop := one("bounds"):
                    pair = self.verified_pair(prop.items[0], "bar_compare bounds")
                    if pair:
                        lo, hi = pair
                        if lo.value >= hi.value:
                            self.err("E0105", "bounds must satisfy min < max", prop.items[0].span)
                        else:
                            card["bounds"] = [lo.value, hi.value]
                if prop := one("delta", None):
                    delta_obj = self.dataviz_delta(prop, caps["delta_label"])
                    if delta_obj:
                        card["delta"] = delta_obj
            case "pareto_scatter":
                if head("s", 'pareto_scatter "Title" { x_axis ...; y_axis ...; point ... }'):
                    card["title"] = self.text(items[0], caps["title"], "title")
                label("source")
                x_prop = one("x_axis", 2)
                y_prop = one("y_axis", 2)
                if not x_prop:
                    self.err("E0104", 'pareto_scatter needs `x_axis "Label" (min, max)`', node.span)
                if not y_prop:
                    self.err("E0104", 'pareto_scatter needs `y_axis "Label" (min, max)`', node.span)
                x_bounds = y_bounds = None
                if x_prop:
                    x_label = self.text(x_prop.items[0], caps["x_label"], "x_axis label")
                    x_pair = self.verified_pair(x_prop.items[1], "x_axis bounds")
                    if x_pair:
                        if x_pair[0].value >= x_pair[1].value:
                            self.err("E0105", "x_axis bounds must satisfy min < max", x_prop.items[1].span)
                        else:
                            x_bounds = [x_pair[0].value, x_pair[1].value]
                    card["x_axis"] = {"label": x_label, "bounds": x_bounds or [0.0, 1.0], "unit": x_pair[1].unit if x_pair else ""}
                if y_prop:
                    y_label = self.text(y_prop.items[0], caps["y_label"], "y_axis label")
                    y_pair = self.verified_pair(y_prop.items[1], "y_axis bounds")
                    if y_pair:
                        if y_pair[0].value >= y_pair[1].value:
                            self.err("E0105", "y_axis bounds must satisfy min < max", y_prop.items[1].span)
                        else:
                            y_bounds = [y_pair[0].value, y_pair[1].value]
                    card["y_axis"] = {"label": y_label, "bounds": y_bounds or [0.0, 1.0], "unit": y_pair[1].unit if y_pair else ""}
                opt_x, opt_y = "min", "max"
                if prop := one("optimize"):
                    tup = prop.items[0]
                    if isinstance(tup, s.Tup) and len(tup.items) == 2:
                        ox = self.word(tup.items[0], ("min", "max"), "optimize x")
                        oy = self.word(tup.items[1], ("min", "max"), "optimize y")
                        if ox and oy:
                            opt_x, opt_y = ox, oy
                    else:
                        self.err("E0105", "optimize takes (min|max, min|max)", tup.span)
                card["optimize"] = [opt_x, opt_y]
                pts = props.get("point", [])
                if not 3 <= len(pts) <= 8:
                    self.err("E0206", f"pareto_scatter needs 3 to 8 points, found {len(pts)}", node.span, "List<3..8>")
                card["points"] = []
                winner_idx = None
                for idx_pt, pt in enumerate(pts):
                    if len(pt.items) not in (2, 3):
                        self.err("E0105", 'point is written: point "Label" (x, y) [frontier|winner]', pt.span)
                        continue
                    pt_label = self.text(pt.items[0], 3, "point label")
                    pair = self.verified_pair(pt.items[1], "point coordinates", same_unit=False)
                    role = None
                    if len(pt.items) == 3:
                        role = self.word(pt.items[2], ("frontier", "winner"), "point role")
                    if role == "winner":
                        winner_idx = len(card["points"])
                    xv = pair[0].value if pair else 0.0
                    yv = pair[1].value if pair else 0.0
                    if pair and x_bounds and not (x_bounds[0] - 1e-9 <= xv <= x_bounds[1] + 1e-9):
                        self.err("E0105", f"point `{pt_label}` x={fmt(xv)} is outside x_axis bounds [{fmt(x_bounds[0])}, {fmt(x_bounds[1])}]", pt.items[1].span)
                    if pair and y_bounds and not (y_bounds[0] - 1e-9 <= yv <= y_bounds[1] + 1e-9):
                        self.err("E0105", f"point `{pt_label}` y={fmt(yv)} is outside y_axis bounds [{fmt(y_bounds[0])}, {fmt(y_bounds[1])}]", pt.items[1].span)
                    card["points"].append({
                        "label": pt_label,
                        "x": xv,
                        "y": yv,
                        "x_shown": pair[0].shown if pair else "0",
                        "y_shown": pair[1].shown if pair else "0",
                        "role": role or "dominated",
                    })
                frontier_set = _pareto_frontier_indices(card["points"], opt_x, opt_y)
                for idx_pt, entry in enumerate(card["points"]):
                    entry["frontier"] = idx_pt in frontier_set
                    if entry["role"] == "winner" and idx_pt not in frontier_set:
                        self.warn("W0309", f"pareto_scatter winner `{entry['label']}` is dominated under optimize ({opt_x}, {opt_y})",
                                  pts[idx_pt].span, "dominated point")
                if winner_idx is not None:
                    card["winner"] = winner_idx
            case "spark_trend":
                if head("s", 'spark_trend "Title" { point "Label" value [(lo, hi)] ... }'):
                    card["title"] = self.text(items[0], caps["title"], "title")
                label("unit", check_numerals=False)
                label("source")
                pts = props.get("point", [])
                if not 3 <= len(pts) <= 8:
                    self.err("E0206", f"spark_trend needs 3 to 8 points, found {len(pts)}", node.span, "List<3..8>")
                card["points"] = []
                inferred_unit = ""
                for pt in pts:
                    if len(pt.items) not in (2, 3):
                        self.err("E0105", 'spark_trend point is written: point "Label" value [(lo, hi)]', pt.span)
                        continue
                    pt_label = self.text(pt.items[0], 2, "point label")
                    val = self.ground_dataviz(pt.items[1], self.number(pt.items[1]), "spark_trend value")
                    if val and val.unit and not inferred_unit:
                        inferred_unit = val.unit
                    entry = {"label": pt_label, "value": val.value if val else 0.0, "shown": val.shown if val else "0"}
                    if len(pt.items) == 3:
                        band = self.verified_pair(pt.items[2], "confidence band")
                        if band and val:
                            if not (band[0].value <= val.value + 1e-9 and val.value <= band[1].value + 1e-9):
                                self.err("E0105", f"confidence band ({fmt(band[0].value)}, {fmt(band[1].value)}) must bracket value {fmt(val.value)}", pt.items[2].span)
                            entry["lo"], entry["hi"] = band[0].value, band[1].value
                    card["points"].append(entry)
                if "unit" not in card and inferred_unit:
                    card["unit"] = inferred_unit
                if prop := one("bounds"):
                    pair = self.verified_pair(prop.items[0], "spark_trend bounds")
                    if pair:
                        if pair[0].value >= pair[1].value:
                            self.err("E0105", "bounds must satisfy min < max", prop.items[0].span)
                        else:
                            card["bounds"] = [pair[0].value, pair[1].value]
                if prop := one("inflect", 2):
                    idx_v = self.number(prop.items[0])
                    note = self.text(prop.items[1], caps["inflect_label"], "inflect label")
                    if idx_v:
                        idx_i = int(idx_v.value)
                        if not 1 <= idx_i <= len(card["points"]):
                            self.err("E0105", f"inflect index {idx_i} is out of range 1..{len(card['points'])}", prop.items[0].span)
                        else:
                            card["inflect"] = {"index": idx_i, "label": note}
                if prop := one("delta", None):
                    delta_obj = self.dataviz_delta(prop, caps["delta_label"])
                    if delta_obj:
                        card["delta"] = delta_obj
            case "waterfall_delta":
                if head("s", 'waterfall_delta "Title" { base ...; step ...; total ... }'):
                    card["title"] = self.text(items[0], caps["title"], "title")
                label("unit", check_numerals=False)
                label("source")
                base_prop = one("base", 2)
                total_prop = one("total", 2)
                steps = props.get("step", [])
                if not base_prop:
                    self.err("E0104", 'waterfall_delta needs `base "Label" value`', node.span)
                if not total_prop:
                    self.err("E0104", 'waterfall_delta needs `total "Label" value`', node.span)
                if not 2 <= len(steps) <= 6:
                    self.err("E0206", f"waterfall_delta needs 2 to 6 steps, found {len(steps)}", node.span, "List<2..6>")
                base_v = total_v = None
                if base_prop:
                    base_v = self.ground_dataviz(base_prop.items[1], self.number(base_prop.items[1]), "waterfall base")
                    card["base"] = {"label": self.text(base_prop.items[0], 3, "base label"), "value": base_v.value if base_v else 0.0}
                    if base_v and base_v.unit and "unit" not in card:
                        card["unit"] = base_v.unit
                card["steps"] = []
                step_vals: list[float] = []
                for st in steps:
                    if len(st.items) != 2:
                        self.err("E0105", 'waterfall step is written: step "Label" delta', st.span)
                        continue
                    sv = self.ground_dataviz(st.items[1], self.number(st.items[1]), "waterfall step")
                    val = sv.value if sv else 0.0
                    step_vals.append(val)
                    card["steps"].append({"label": self.text(st.items[0], 3, "step label"), "value": val})
                if total_prop:
                    total_v = self.ground_dataviz(total_prop.items[1], self.number(total_prop.items[1]), "waterfall total")
                    card["total"] = {"label": self.text(total_prop.items[0], 3, "total label"), "value": total_v.value if total_v else 0.0}
                if base_v and total_v and len(step_vals) == len(steps):
                    computed = base_v.value + sum(step_vals)
                    if abs(computed - total_v.value) > 0.15:
                        self.err(
                            "E0309",
                            f"waterfall does not balance: base + steps = {fmt(computed)}, total = {fmt(total_v.value)}",
                            total_prop.items[1].span,
                            "Conservation<base + sum(steps) == total>",
                            "derive total from verified steps or check the measured breakdown in your JSON/CSV",
                        )
            case "matrix_heatmap":
                if head("s", 'matrix_heatmap "Title" { cols ...; row ... }'):
                    card["title"] = self.text(items[0], caps["title"], "title")
                label("unit", check_numerals=False)
                label("source")
                cols = one("cols", None)
                card["cols"] = self.labels(cols.items, 2, 5, 2, "cols", cols.span, False) if cols else []
                if not cols:
                    self.err("E0104", "matrix_heatmap needs `cols`", node.span)
                rows = props.get("row", [])
                if not 2 <= len(rows) <= 5:
                    self.err("E0206", f"matrix_heatmap needs 2 to 5 rows, found {len(rows)}", node.span, "List<2..5>")
                card["rows"] = []
                inferred_unit = ""
                all_vals: list[float] = []
                for row in rows:
                    if not row.items:
                        self.err("E0105", 'matrix_heatmap row is written: row "Label" v1 v2 ...', row.span)
                        continue
                    r_label = self.text(row.items[0], 2, "row label")
                    cell_nodes = row.items[1:]
                    if len(cell_nodes) != len(card["cols"]):
                        self.err("E0206", f"row has {len(cell_nodes)} cells for {len(card['cols'])} columns", row.span)
                    cells = []
                    for cnode in cell_nodes:
                        cv = self.ground_dataviz(cnode, self.number(cnode), "matrix_heatmap cell")
                        if cv and cv.unit and not inferred_unit:
                            inferred_unit = cv.unit
                        num = cv.value if cv else 0.0
                        all_vals.append(num)
                        cells.append(num)
                    card["rows"].append({"label": r_label, "cells": cells})
                if "unit" not in card and inferred_unit:
                    card["unit"] = inferred_unit
                if prop := one("bounds"):
                    pair = self.verified_pair(prop.items[0], "matrix_heatmap bounds")
                    if pair:
                        if pair[0].value >= pair[1].value:
                            self.err("E0105", "bounds must satisfy min < max", prop.items[0].span)
                        else:
                            card["bounds"] = [pair[0].value, pair[1].value]
                elif all_vals:
                    lo_v, hi_v = min(all_vals), max(all_vals)
                    card["bounds"] = [lo_v, hi_v if hi_v > lo_v else lo_v + 1.0]
                if prop := one("threshold"):
                    tv = self.ground_dataviz(prop.items[0], self.number(prop.items[0]), "matrix_heatmap threshold")
                    if tv:
                        card["threshold"] = tv.value

        wipe = False
        if prop := one("enter"):
            enter_choice = self.word(prop.items[0], ("wipe", "cut"), "enter")
            if enter_choice == "wipe":
                wipe = True
            elif enter_choice == "cut":
                card["enter"] = "cut"
        if prop := one("transition"):
            raw_t = prop.items[0]
            if isinstance(raw_t, s.Ref) and len(raw_t.path) == 1:
                try:
                    tname = normalize_transition(raw_t.path[0])
                except ValueError:
                    tname = None
                    self.err("E0105", f"transition must be one of {' | '.join(TRANSITIONS)}", raw_t.span,
                             f"expected {' | '.join(TRANSITIONS)}", suggest(raw_t.path[0], TRANSITIONS))
                if tname:
                    card["transition"] = tname
                    if tname == "wipeleft":
                        wipe = True
            elif isinstance(raw_t, s.Str):
                try:
                    tname = normalize_transition(raw_t.value)
                except ValueError:
                    tname = None
                    self.err("E0105", f"transition must be one of {' | '.join(TRANSITIONS)}", raw_t.span,
                             f"expected {' | '.join(TRANSITIONS)}", suggest(raw_t.value, TRANSITIONS))
                if tname:
                    card["transition"] = tname
            else:
                self.err("E0105", f"transition must be one of {' | '.join(TRANSITIONS)}", raw_t.span,
                         f"expected {' | '.join(TRANSITIONS)}")
        host_prop = one("host") or (None if node.kind == "quote_evidence" else one("speaker"))
        if host_prop:
            raw_sp = host_prop.items[0]
            if isinstance(raw_sp, s.Str):
                raw_name = raw_sp.value
            elif isinstance(raw_sp, s.Ref) and len(raw_sp.path) == 1:
                raw_name = raw_sp.path[0]
            else:
                raw_name = None
            if raw_name is None:
                self.err("E0105", 'host/speaker must be a VoxCPM2 voice name (e.g. "british-editorial")', raw_sp.span)
            else:
                try:
                    card["host"] = normalize_dialogue_speaker(raw_name)
                except ValueError as err:
                    self.err("E0105", str(err), raw_sp.span)
        # Evidence is what a viewer can see. Numbers bound only in speech are checked but earn no credit.
        figures, visible = set(beat.figures), set(beat.evidence)
        low, high = spec["seconds"]
        if self.documentary and node.kind == "stamp":
            high = max(high, documentary.SHEET_HOLD)
        say, held = one("say"), one("for")
        if "proves" in card:
            if held:
                self.err("E0610", "proof covers automatically hold for three seconds", node.span)
            beat.seconds = card["seconds"] = MAX_COVER_SECONDS
            if say:
                beat.say = self.text(say.items[0], None, "say", check_numerals=False)
        elif self.documentary and node.kind == "stamp" and not say and not held:
            beat.seconds = card["seconds"] = documentary.SHEET_HOLD
        elif say and held:
            self.err("E0102", "`say` already sets the length of this pulse", held.span, "remove `for`")
        elif say:
            beat.say = self.text(say.items[0], None, "say", check_numerals=False)
            self.voiced.append((beat, say.items[0].span))
        elif held:
            value = self.number(held.items[0])
            if value and (value.unit != "s" or not low <= value.value <= high):
                self.err("E0202", f"{value.shown} is outside the {node.kind} budget", held.items[0].span,
                         f"Pulse<Sec in {low}..{high}>", "write seconds, for example `for 1.8s`")
            beat.seconds = value.value if value else low
            card["seconds"] = beat.seconds
        else:
            self.err("E0104", f"`{node.kind}` needs `say \"...\"` or `for 1.8s`", node.span, "a beat has a length")
            beat.seconds = low

        beat.ops = [op("Camera", "wipe" if wipe else "cut"), op("Render", "show", card=card), *camera]
        if beat.say:
            beat.ops.append(op("Voice", "speak", text=beat.say))
        beat.evidence = sorted(set(beat.evidence))
        beat.claims = sorted(set(beat.claims))
        beat.grounded = bool(visible) and not beat.claims
        beat.figures = figures
        measured = {name for paths, _ in figures for name in (path.partition(".")[0] for path in paths)}
        # A lone number shown alone twice proves nothing new. Pulling one figure out of a chart or a screenshot does.
        if visible <= measured and len(figures) == 1:
            beat.repeats = figures <= self.seen
            self.seen |= figures
        return beat

    def flag_text(self, items: tuple[s.Item, ...], props: dict[str, list[s.Prop]], card: dict, caps: dict):
        """Put the whole limit on screen. A caveat the viewer cannot read is not a caveat.

        One word before the text is its label: `flag "Limit": "Text": "Speech"`. A longer phrase opens the text, so
        `flag "Local test": "Only this setup": "Speech"` shows "Local test: Only this setup". In `flag "Limit": "Speech"`
        the only sentence is the spoken one, so it is shown too.
        """
        *opening, body = items
        labels = [prop.items[0] for prop in props.get("label", []) if isinstance(prop.items[0], s.Str)]
        say = next((prop.items[0] for prop in props.get("say", []) if isinstance(prop.items[0], s.Str)), None)
        if not opening and not labels and say and "choices" not in props and words(body.value) == 1 < words(say.value):
            opening, body = [body], say
        self.asserted += [(label, "flag label") for label in labels]
        if body is not say:
            self.asserted.append((body, "flag text"))
        lead, starred = "", any("*" in item.value for item in (*opening, body))
        if opening and words(opening[0].value) <= caps["label"]:
            if labels:
                self.err("E0102", "this flag has two labels", labels[0].span, "second label")
            card["label"] = self.text(opening[0], caps["label"], "label", check_numerals=False)
            self.asserted.append((opening[0], "flag label"))
        elif opening:
            lead = self.text(opening[0], None, "text", check_numerals=False, emphasize=not starred).rstrip(" .:") + ": "
            self.asserted.append((opening[0], "flag text"))
        card["text"] = lead + self.text(body, None if lead else caps["text"], "text", check_numerals=False,
                                        emphasize=not starred and "*" not in lead)
        if lead and words(card["text"]) > caps["text"]:
            self.err("E0201", f"text has {words(card['text'])} words, cap is {caps['text']}", opening[0].span.to(body.span),
                     f"Text<Words <= {caps['text']}>", "both phrases share the card, so shorten one or move it into the spoken line")

    def frame_plate(self, card: dict, crop: s.Prop | None, loupe: s.Prop | None):
        """Check `crop: [x, y, w, h]` and `loupe: [x, y, zoom]`, both in fractions of the source media."""
        x, y, w, h = 0.0, 0.0, 1.0, 1.0
        if crop and (rect := self.coords(crop.items[0], 4, "crop")):
            x, y, w, h = rect
            if min(x, y) < 0 or min(w, h) < 0.05 or max(x + w, y + h) > 1 + 1e-9:
                self.err("E0105", "crop is [x, y, w, h] in fractions of the media", crop.span,
                         "each edge must stay within 0 to 1", "for example crop: [0.25, 0.5, 0.5, 0.4]")
                return
            card["crop"] = rect
        if loupe and (lens := self.coords(loupe.items[0], 3, "loupe")):
            at_x, at_y, zoom = lens
            low, high = PLATE_ZOOM
            if not (x <= at_x <= x + w and y <= at_y <= y + h):
                self.err("E0105", "loupe [x, y, zoom] must point inside the visible media", loupe.span,
                         f"visible x {x:g} to {x + w:g}, y {y:g} to {y + h:g}")
            elif not low <= zoom <= high:
                self.err("E0105", f"loupe zoom {zoom:g} is outside {low:g} to {high:g}", loupe.span)
            else:
                card["loupe"] = lens

    def check_narration(self, beats: list[PulseIR], nodes: list[s.Pulse]):
        # Interpolations already passed through text() and ground(). Check the
        # remaining literal speech against actual measurements, never bare lets.
        facts = set()
        for name, value in self.env.items():
            if isinstance(value, MetricsV):
                facts.update(measurements(value.data))
            elif isinstance(value, NumV) and (value.prov == "verified" or name in self.caveats):
                facts.add(Metric.of(value.value, value.unit))
        for beat, node in zip(beats, nodes):
            if not beat.say:
                continue
            line = next(prop.items[0] for prop in node.props if prop.name == "say")
            local = set(card_metrics(beat.card))
            # A spoken restatement of a bound claim shares its pending caveat
            # obligation. The existing E0301 points at the original claim use.
            for name in beat.claims:
                value = self.env.get(name)
                if isinstance(value, NumV):
                    local.add(Metric.of(value.value, value.unit))
            # Report each span once. The Pulse parser owns ratios, scales and rounded
            # changes. Grounding adds physical units and spelled counts ("twelve tests").
            figures = list(stated_figures(line.value))
            for mention in mentions(line.value):
                match = next((f for f in figures if f.start <= mention.start < f.end), None)
                if match and (match.unit in ("x", "%") or match.end > mention.end):
                    continue
                token = line.value[mention.start:mention.end]
                if mention.metric.unit == "x" and token.lower().endswith(" times"):
                    # "Tap three times" is an action. Comparisons were parsed above.
                    continue
                if match:
                    figures.remove(match)
                if mention.supported(facts, chart=beat.kind in DATAVIZ_KINDS or beat.kind in MAP_KINDS) or mention.supported(local, chart=True):
                    continue
                metric = mention.metric
                places = max(0, -metric.value.as_tuple().exponent)
                figures.append(Figure(token, float(metric.value), places, metric.unit, mention.start, mention.end))
            for figure in sorted(figures, key=lambda f: f.start):
                self.check_figure(line, figure, "say")

    def line_limit(self, kind: str) -> float:
        """Longest narration a card should carry: its pacing budget, or the renderer's cut if that comes first."""
        limit = ALL_KINDS[kind]["seconds"][1] + VOICE_GRACE
        return min(limit, MAX_VOICED_SECONDS - SNAP) if self.qwen and self.swiss else limit

    def clock_voice(self, beat: PulseIR, span: Span, pace: int, *, measured_pacing: bool = False, kinetic: bool = False):
        """Set a voiced pulse's length from its narration and report lines that outrun the card."""
        low, high = ALL_KINDS[beat.kind]["seconds"]
        limit = self.line_limit(beat.kind)
        modeled = self.qwen and self.swiss
        speech = qwen_seconds(beat.say, self.tempo) if modeled else spoken_seconds(beat.say, pace)
        if self.documentary:
            beat.seconds = documentary.narration_seconds(beat.kind, speech, kinetic=kinetic or beat.card.get("plate") == "clip")
            return
        if measured_pacing:
            beat.seconds = max(low, grid_seconds(speech + 0.25))
            beat.card["seconds"] = beat.seconds
            return
        # A Swiss card stretches with its voice line, so only the renderer's cut is a hard stop.
        hard_limit = MAX_VOICED_SECONDS + VOICE_GRACE if modeled else limit
        if beat.kind in WELCH_KINDS:
            hard_limit = high
        elif self.native_voice:
            hard_limit = MAX_VOICED_SECONDS - SNAP
        if speech > hard_limit:
            have = words(beat.say)
            self.err("E0202", f"voice line runs about {speech:.1f}s, {beat.kind} allows {hard_limit:g}s", span,
                     f"Pulse<Sec in {low}..{high}>",
                     f"cut it to {math.floor(have * hard_limit / speech)} words or fewer; it has {have}")
        if self.qwen:
            speech = qwen_seconds(beat.say, self.tempo)
            if speech > limit:
                cut = self.swiss and speech > MAX_VOICED_SECONDS - SNAP
                self.warn("W0608", f"estimated qwen3 line runs {speech:.2f}s, exceeding {limit:g}s",
                          span, "Narration overlaps the next pulse" if cut else f"Over the {beat.kind} pacing budget",
                          "shorten this line, or raise the tempo (try --auto-tempo)")
        beat.seconds = self.voiced_length(beat.kind, speech)

    def runtime(self, beats: list[PulseIR]) -> tuple[float, float] | None:
        """The shortest and longest finished video to expect, for the one voice whose rate has been measured.

        The planning clock reads slow so that no line is cut off. Summed over a deck that bias hides a short
        video: one planned at 21.8s arrived at 19.5s. Other voices keep the planning clock until they are measured.
        """
        if self.voice.lower() != "say":
            return None
        voiced = {beat.index for beat, _ in self.voiced}
        spoken = sum(self.voiced_length(beat.kind, say_seconds(beat.say, self.tempo)) for beat in beats if beat.index in voiced)
        held = sum(beat.seconds for beat in beats if beat.index not in voiced)
        return round(held + spoken * (1 - RUNTIME_MARGIN), 2), round(held + spoken * (1 + RUNTIME_MARGIN), 2)

    def voiced_length(self, kind: str, speech: float) -> float:
        return swiss_beat_seconds(kind, speech) if self.swiss else max(ALL_KINDS[kind]["seconds"][0], grid_seconds(speech))

    def loupe(self, prop: s.Prop) -> dict | None:
        items = prop.items
        usage = "loupe (x, y) -> (x, y) zoom 2 size 0.3"
        if len(items) < 3 or not isinstance(items[1], s.Arrow):
            self.err("E0105", f"a loupe is written: {usage}", prop.span)
            return None
        lens = {"origin": self.coords(items[0], 2, "loupe"), "at": self.coords(items[2], 2, "loupe"), "zoom": 2.0, "size": 0.34}
        rest = items[3:]
        for key, value in zip(rest[::2], rest[1::2]):
            name = self.word(key, ("zoom", "size"), "loupe option")
            number = self.number(value)
            if name and number:
                lens[name] = number.value
        if lens["origin"] is None or lens["at"] is None:
            return None
        for point in (lens["origin"], lens["at"]):
            if not all(0 <= v <= 1 for v in point):
                self.err("E0105", "loupe points are fractions of the media, 0 to 1", prop.span)
                return None
        return lens

    def tune_motif(self, prop: s.Prop) -> dict:
        """Optional adjustments to how a style stages one scene. They never carry data."""
        allowed = tunings()
        usage = 'write `motif off`, or options such as `motif pose="shrug" note="..."`'
        if len(prop.items) == 1 and isinstance(prop.items[0], s.Ref) and prop.items[0].path == ("off",):
            return {"off": True}
        tuned = {}
        for item in prop.items:
            if not isinstance(item, s.Named) or item.name in tuned:
                self.err("E0105", "`motif` takes each option once, by name", item.span, "", usage)
            elif item.name == "note" and isinstance(item.value, s.Str):
                tuned["note"] = self.text(item.value, 6, "motif note")
            elif item.name not in allowed:
                self.err("E0103", f"`motif` has no option `{item.name}`", item.span, "unknown option",
                         suggest(item.name, (*allowed, "note")))
            elif not isinstance(item.value, s.Str) or item.value.value not in allowed[item.name]:
                self.err("E0105", f"unknown motif {item.name}", item.value.span, "", f"choose from {', '.join(allowed[item.name])}")
            else:
                tuned[item.name] = item.value.value
        if not prop.items:
            self.err("E0105", "`motif` needs a setting", prop.span, "", usage)
        return tuned

    def discharge(self, item):
        name = item.path[0] if isinstance(item, s.Ref) and len(item.path) == 1 else None
        if name not in self.claims:
            self.err("E0307", "`caveat` names a claim", item.span, "this is not a declared claim",
                     "declare one with `let x = claim(...)`")
        elif name in self.caveats:
            self.err("E0307", f"claim `{name}` is already caveated", item.span, "a claim is discharged exactly once")
        else:
            self.caveats[name] = item.span
            self.claims[name]["caveated_by"] = self.pulse.index
            self.used.add(name)

    # deck

    def deck(self, node: s.Deck, engine: str | None = None, profile: str | None = None, style: str | None = None,
             fit_tempo: bool = False, *, measured_pacing: bool = False, internal: bool = False,
             graphic_only: bool = False) -> DeckIR:
        declared = [stmt for stmt in node.stmts if isinstance(stmt, s.Style)]
        for i, stmt in enumerate(declared):
            if i:
                self.err("E0102", "duplicate visual style", stmt.span)
            if stmt.name not in STYLES:
                self.err("E0901", f"unknown style {stmt.name!r}", stmt.span,
                         "expected a visual style", f"choose from {', '.join(STYLES)}")
        if not style and declared and declared[0].name in STYLES:
            style = declared[0].name
        has_studio = any(isinstance(scen, s.Pulse) and scen.kind in WELCH_KINDS for scen in node.stmts)
        theme, self.studio = check_studio(self, node, has_studio)
        has_demo = any(isinstance(stmt, s.Pulse) and stmt.kind in DEMO_KINDS for stmt in node.stmts)
        aspects = (*ASPECTS, "3:4", "4:5") if style or has_studio or has_demo else ASPECTS
        aspect = node.aspect or ("3:4" if has_studio else "1:1")
        if aspect not in aspects:
            self.err("E0205", f"unknown aspect {aspect}", node.aspect_span, f"Aspect<{' | '.join(aspects)}>")
        budget = DEFAULT_BUDGET
        if node.budget:
            low, high = node.budget
            if low.unit != "s" or high.unit != "s" or low.value >= high.value:
                self.err("E0204", "deck budget is written in seconds, low..high", low.span.to(high.span), "for example 10s..30s")
            else:
                budget = (low.value, high.value)
        self.documentary = style == documentary.STYLE
        voice, tempo = (DEFAULT_VOICE, 1.0) if internal or measured_pacing or self.documentary else ("af_heart", DEFAULT_TEMPO)
        emits, publish = [], []
        for stmt in node.stmts:
            if isinstance(stmt, s.Voice):
                voice = stmt.name
                if stmt.tempo:
                    tempo = stmt.tempo.value
                    shown = f"tempo {tempo:g}{stmt.tempo.unit}"
                    if (engine or voice).lower() in RETIRED_VOICES:
                        slow, fast = QWEN_TEMPO_RANGE
                        if stmt.tempo.unit != "x" or not slow <= tempo <= fast:
                            self.err("E0203", f"{shown} is outside the qwen3 range", stmt.tempo.span,
                                     f"Tempo<{slow:g}x..{fast:g}x>", "try 1.9x, or let --auto-tempo pick")
                    elif (voice.lower() in NATIVE_VOICES or is_grok_voice(voice)) and tempo == 1 and stmt.tempo.unit == "x":
                        pass  # VoxCPM2 voice packs and grok:<voice> support native, unwarped narration.
                    else:
                        wpm = round(SPEECH_WPM_PER_TEMPO * tempo)
                        if stmt.tempo.unit != "x" or not WPM_RANGE[0] <= wpm <= WPM_RANGE[1]:
                            self.err("E0203", f"{shown} speaks at about {wpm} wpm", stmt.tempo.span,
                                     f"WPM<{WPM_RANGE[0]}..{WPM_RANGE[1]}>", "pick a tempo from 1.25x to 1.75x")
        # Keep historical, text-only timing available for archived decks. Never load their audio.
        self.qwen = (engine or voice).strip().lower() in RETIRED_VOICES
        if self.qwen or voice.strip().lower() in RETIRED_VOICES:
            self.warn("W0611", VOICE_MIGRATION, node.title.span, "Analysis only", 'use voice "studio-narrator" @ 1x')
        if internal:
            if self.qwen or voice.lower() in RETIRED_VOICES:
                self.err("E0203", VOICE_MIGRATION, node.title.span)
            voice, tempo = DEFAULT_VOICE, max(INTERNAL_TEMPO, tempo)
        elif measured_pacing and (voice.lower() not in NATIVE_VOICES or tempo != 1):
            self.err("E0203", 'ship requires native VoxCPM2, for example voice "studio-narrator" @ 1.00x', node.title.span)
        self.native_voice = not self.qwen and (voice.lower() in NATIVE_VOICES or is_grok_voice(voice)) and (internal or tempo == 1)
        self.voice = voice
        self.swiss = has_studio or self.native_voice or style is not None or profile is not None or any(
            stmt.kind in SVG_KINDS or stmt.kind in DEMO_KINDS or any(prop.name in ("media", "clip", "motion") for prop in stmt.props)
            for stmt in node.stmts if isinstance(stmt, s.Pulse))
        beats: list[PulseIR] = []
        nodes: list[s.Pulse] = []
        for stmt in node.stmts:
            if isinstance(stmt, s.Use):
                self.use(stmt)
            elif isinstance(stmt, s.Let):
                self.let(stmt)
            elif isinstance(stmt, s.Emit):
                emits += [ref.path[0] for ref in stmt.targets]
                for ref in stmt.targets:
                    if ref.path[0] not in self.handlers:
                        self.err("E0101", f"unknown target `{ref.path[0]}`", ref.span, "no such handler",
                                 f"handlers: {' '.join(sorted(self.handlers))}")
            elif isinstance(stmt, s.Publish):
                publish.append(stmt.card_id.value)
            elif isinstance(stmt, s.Pulse):
                beat = self.lower(stmt, len(beats))
                if beat:
                    beats.append(beat)
                    nodes.append(stmt)

        self.check_narration(beats, nodes)
        if fit_tempo and not self.qwen:
            self.warn("W0609", f"--auto-tempo only models qwen3, so {voice} keeps {tempo:g}x", node.title.span,
                      "Tempo unchanged", "set an explicit voice tempo")
        elif fit_tempo and self.voiced:
            tempo = auto_tempo([(beat.kind, beat.say, self.line_limit(beat.kind)) for beat, _ in self.voiced])
        self.tempo = tempo
        pace = round(SPEECH_WPM_PER_TEMPO * tempo) if self.native_voice else max(1, round(PACE_WPM * tempo / PACE_TEMPO))
        if beats and "proves" in beats[0].card and spoken_seconds(beats[0].say or "", pace) > MAX_COVER_SECONDS:
            self.err("E0202", "proof narration exceeds three seconds", nodes[0].span,
                     "shorten the opening line or move it to the first demonstration")
        animated = {id(b) for b, node in zip(beats, nodes) if any(p.name == "motion" for p in node.props)}
        for beat, span in self.voiced:
            self.clock_voice(beat, span, pace, measured_pacing=measured_pacing, kinetic=id(beat) in animated)
        for beat, node_beat in zip(beats, nodes):
            motions = []
            targets = set()
            for prop in node_beat.props:
                if prop.name != "motion":
                    continue
                try:
                    motion = check_motion(prop, beat)
                    target = "headline" if motion.kind in TYPE_MOTIONS else motion.kind
                    slot = (target, motion.cue == "exit")
                    if slot in targets and target != "camera_dolly":
                        raise ValueError(f"duplicate motion for {target}, use one entrance and one exit")
                    targets.add(slot)
                    motions.append(motion)
                except MotionTypo as error:
                    self.err("E0701", str(error), error.span, "", error.hint)
                except ValueError as error:
                    self.err("E0701", str(error), prop.items[0].span if prop.items else prop.span)
            if motions:
                beat.motion = tuple(motions)
                beat.card["motion"] = [asdict(motion) for motion in motions]
            if beat.kind in DEMO_KINDS:
                self.demo_actions(beat, node_beat)
        targets = [getattr(self.handlers.get(name), "aspect", None) for name in emits]
        self.demo_shots(beats, list(dict.fromkeys([shape for shape in targets if shape] or [aspect if aspect in aspects else "1:1"])))
        self.check_assertions()
        wpm = round(SPEECH_WPM_PER_TEMPO * tempo)
        if self.qwen and self.voiced:
            wpm = deck_wpm([(beat.say, beat.seconds) for beat, _ in self.voiced])
            if not WPM_RANGE[0] <= wpm <= WPM_RANGE[1]:
                self.warn("W0607", f"qwen3 narration runs {wpm} wpm at {tempo:g}x", node.title.span,
                          f"Target {WPM_RANGE[0]} to {WPM_RANGE[1]} wpm", "try --auto-tempo")

        for claim, span, slot in self.pending:
            if claim not in self.caveats:
                named = f"`{claim}`" if claim in self.claims else "an inline claim"
                self.err("E0301", f"unverified claim {named} used as {slot} with no caveat", span,
                         "Claim<Unverified>, expected Number<Verified>",
                         f"measure it and read it from metrics(...), or add `flag \"...\" {{ caveat {claim if claim in self.claims else 'name'} }}`")
        for name, span in self.spans.items():
            if name not in self.used:
                self.warn("W0306", f"`{name}` is declared but never shown", span, "unused", "show it in a beat or delete it")

        # Embedded graphics belong to a larger Pulse story. Keep all per-card checks.
        if not graphic_only or len(beats) != 1:
            self.narrative(node, beats)
        clock = 0.0
        for beat in beats:
            beat.start = round(clock, 3)
            clock += beat.seconds
        runtime = self.runtime(beats)
        shortest, longest = runtime if runtime and node.budget else (clock, clock)
        expected = (shortest + longest) / 2
        if beats and not (measured_pacing and any(beat.say for beat in beats)) and not budget[0] <= shortest <= longest <= budget[1]:
            span = f"{shortest:.1f}s" if shortest == longest else f"{shortest:.1f}s to {longest:.1f}s"
            message = f"deck runs about {span}, budget is {budget[0]:g}s to {budget[1]:g}s"
            fix = (f"speech sets card length, so add a beat or lengthen lines by about {budget[0] - shortest:.1f}s"
                   if shortest < budget[0] else "cut beats or shorten voice lines")
            if budget[0] <= expected <= budget[1]:
                self.warn("W0204", message, node.title.span, "likely to fit, not certain", f"the render checks the real length. To be safe, {fix}")
            else:
                self.err("E0204", message, node.title.span, f"Explainer<Sec in {budget[0]:g}..{budget[1]:g}>", fix)

        effects = {"Render", "Camera"} | ({"Voice"} if any(b.say for b in beats) else set()) | ({"Publish"} if publish else set())
        for stmt in node.stmts:
            if isinstance(stmt, s.Emit):
                for ref in stmt.targets:
                    if has_studio and ref.path[0] in ("essay", "sheet"):
                        self.err("E0501", "welch3d requires a browser video target", ref.span,
                                 "WebGPU stage", "try emit portrait")
                    handler = self.handlers.get(ref.path[0])
                    missing = sorted(effects - handler.handles) if handler else []
                    if missing:
                        self.err("E0501", f"target `{ref.path[0]}` does not handle {', '.join(missing)}", ref.span,
                                 f"unhandled effect {missing[0]}", "pick another target or drop the statement that performs it")

        evidence = {name: value.evidence for name, value in self.env.items() if isinstance(value, (FileV, CaptureV, MetricsV))}
        deck = DeckIR(node.title.value, aspect if aspect in aspects else "1:1", voice, tempo, wpm, pace, beats, evidence,
                      {name: {"value": c["value"], "caveated_by": c["caveated_by"]} for name, c in self.claims.items()},
                      publish, emits, round(clock, 2), effects, theme=theme, budget=budget, style=style,
                      budget_declared=bool(node.budget), runtime=runtime)
        by_path = {e.path: f"sha256:{e.sha256}" for e in evidence.values()}
        for beat in beats:
            body = json.dumps([beat.kind, beat.say, [[c.effect, c.op, c.args] for c in beat.ops]], sort_keys=True)
            for path, digest in by_path.items():
                body = body.replace(json.dumps(path), json.dumps(digest))
            beat.id = hashlib.sha256(body.encode()).hexdigest()[:12]
        deck.hash = hashlib.sha256(json.dumps([deck.title, voice, tempo, [b.id for b in beats]]).encode()).hexdigest()[:12]
        palette = STYLES[style].colors if style else None
        self.diags.extend(check_deck_craft(deck, swiss=self.swiss, palette=palette, aspects=aspects,
                                           measured_pacing=measured_pacing))
        return deck

    def narrative(self, node: s.Deck, beats: list[PulseIR]):
        """Typestate over the deck: Open -[hook]-> Body -[stamp | decided flag]-> Closed."""
        if not beats:
            self.err("E0401", "deck has no cold open", node.title.span, "Deck<Open> never left its first state",
                     'the first beat is a hook: hook "Thesis" { say "..." }')
            return
        if "proves" in beats[0].card and len(beats[0].card["proves"]) != len(beats) - 2:
            self.err("E0610", "each proof claim needs one beat between the opening cover and the resolution", beats[0].span)
        resolves = lambda beat: beat.kind in ("stamp", "takeaway_stamp") or (beat.kind == "flag" and "chosen" in beat.card)
        state = "open"
        for beat in beats:
            if state == "open":
                if beat.kind != "hook" and beat.kind not in WELCH_KINDS:
                    self.err("E0401", f"deck opens with `{beat.kind}`, not a cold open", beat.span,
                             "expected ColdOpen at t = 0.0s", "the first beat is a hook that states the thesis")
                state = "body"
            elif state == "closed":
                self.err("E0404", f"`{beat.kind}` comes after the resolution", beat.span, "Deck<Closed> takes no more beats",
                         "the resolution is the last pulse")
                break
            elif beat.kind == "hook" and (beats[0].kind == "hook" or beats[0].kind in WELCH_KINDS):
                self.err("E0404", "a second cold open", beat.span, "ColdOpen is consumed at t = 0.0s",
                         "use a callout, or `enter wipe` for a topic change")
            if beat is beats[-1] and beat.kind in WELCH_KINDS and beat.card.get("takeaway"):
                state = "closed"
            elif beat is beats[-1] and beat.kind == "callout" and "proves" in beats[0].card:
                state = "closed"
            elif resolves(beat) and beat is not beats[0]:
                state = "closed"
        if state != "closed":
            studio_end = beats[-1].kind in WELCH_KINDS
            self.err("E0403", "final 3D scene needs a takeaway" if studio_end else "deck never resolves",
                     beats[-1].span, "expected Resolution, found Deck<Body>",
                     'add `takeaway "What changed"`' if studio_end else
                     "close with `stamp`, `takeaway_stamp` or a `flag` with `chosen`")
        shown, total = evidence_count(beats)
        if shown / max(total, 1) < EVIDENCE_SHARE - 1e-9:
            need = math.ceil(total * EVIDENCE_SHARE)
            self.err("E0402", f"{shown} of {total} beats show evidence, at least {need} must", node.title.span,
                     "Deck<Evidence >= 33%>", self.evidence_help(beats))

    def evidence_help(self, beats: list[PulseIR]) -> str:
        """Name the beats to change and unshown numbers to use, so padding a card is never the easy fix."""
        bare = [f"{beat.kind} on line {beat.span.line}" for beat in beats[1:-1]
                if beat.kind != "flag" and (beat.repeats or not beat.grounded)]
        used = {path for beat in beats for paths, _ in beat.figures for path in paths}
        homes = {path.rpartition(".")[0] for path in used}
        fresh = sorted((path for path in self.measurements() if path not in used), key=lambda path: path.rpartition(".")[0] not in homes)
        parts = [f"cut or merge {' or '.join(bare[:3])}" if bare else "add a proof, split, delta or callout"]
        if fresh:
            parts.append(f'or lead a callout with a new number, such as "{{{fresh[0]}}} ..."')
        return ", ".join(parts) + ". Flags are not counted, and repeating a number adds nothing"


def check(source: str, base: Path | str = ".", handlers: dict | None = None, *,
          engine: str | None = None, profile: str | None = None, style: str | None = None,
          fit_tempo: bool = False, measured_pacing: bool = False, internal: bool = False) -> tuple[DeckIR, list[Diagnostic]]:
    program = parse(source)
    if not program.deck:
        raise PulseError([Diagnostic("E0002", "file has no deck", Span(1, 1, 2), "", 'start with: deck "Title" { ... }')])
    checker = Checker(Path(base), handlers)
    deck = checker.deck(program.deck, engine, profile, style, fit_tempo, measured_pacing=measured_pacing, internal=internal)
    if any(d.severity == "error" for d in checker.diags):
        raise PulseError(checker.diags)
    return deck, checker.diags
