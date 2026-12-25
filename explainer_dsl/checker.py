from __future__ import annotations

import csv
import hashlib
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path

from . import syntax as s
from .audio import cached_qwen_seconds
from .craft_checks import check_deck_craft
from .diagnostics import BeatError, Diagnostic, Span
from .effects import HANDLERS, op
from .ir import (ALL_KINDS, ASPECTS, DATAVIZ_KINDS, DEFAULT_BUDGET, DEFAULT_TEMPO, EVIDENCE_SHARE, GRID, KINDS,
                 PACE_TEMPO, PACE_WPM, SNAP, SPEECH_WPM_PER_TEMPO, VOICE_GRACE, WPM_RANGE, BeatIR, DeckIR, Evidence, swiss_minimum)
from .parser import parse
from .styles import STYLES

# Median tempo-normalized speech rate across eleven Qwen3 pitch decks.
QWEN_WPM = 148
QWEN_NAMES = {"qwen3", "qwen", "qwen3-tts", "v3"}
STILLS = (".png", ".jpg", ".jpeg", ".webp")
CLIPS = (".mp4", ".mov", ".webm")
CELLS = ("ok", "warn", "bad", "off")
COMMON_PROPS = ("say", "for", "enter")
PROPS = {
    "hook": ("kicker",),
    "delta": ("unit", "chip"),
    "proof": ("badge", "crop", "pan", "start", "speed", "loupe", "box"),
    "split": ("winner", "layout", "crop_a", "pan_a", "crop_b", "pan_b"),
    "rank": ("bar", "winner"),
    "flow": ("title",),
    "code": ("line", "highlight", "title"),
    "timeline": ("active", "title"),
    "callout": ("stat", "source"),
    "matrix": ("cols", "row"),
    "flag": ("label", "caveat", "choices", "chosen"),
    "stamp": ("item",),
    "bar_compare": ("unit", "bounds", "row", "winner", "delta", "source"),
    "pareto_scatter": ("x_axis", "y_axis", "optimize", "point", "source"),
    "spark_trend": ("unit", "bounds", "point", "inflect", "delta", "source"),
    "waterfall_delta": ("unit", "base", "step", "total", "source"),
    "matrix_heatmap": ("unit", "bounds", "cols", "row", "threshold", "source"),
}
REPEATABLE = {"bar", "line", "row", "item", "point", "step"}
CSV_NUM_RE = re.compile(r"^([+-]?\d+(?:\.\d+)?)([%A-Za-z]*)$")
INTERPOLATION = re.compile(r"\{([A-Za-z_][\w.]*)\}")
MONTHS = (
    r"Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?"
)
NUMERAL_OPT_OUTS = (
    INTERPOLATION,
    re.compile(r"\b\d{4}[-/]\d{1,2}[-/]\d{1,2}\b"),
    re.compile(rf"\b(?:{MONTHS})\.?\s+\d{{1,2}}(?:st|nd|rd|th)?(?:,?\s+\d{{4}})?\b", re.I),
    re.compile(rf"\b\d{{1,2}}(?:st|nd|rd|th)?\s+(?:{MONTHS})\.?(?:,?\s+\d{{4}})?\b", re.I),
    re.compile(rf"\b(?:{MONTHS})\.?\s+\d{{4}}\b", re.I),
    re.compile(r"\bQ[1-4](?:\s+\d{4}|'\d{2})?\b"),
    re.compile(r"\b[vV]\d+(?:\.\d+)*(?:-[A-Za-z0-9.]+)?\b"),
    re.compile(r"\b[A-Z]{2,}(?:-[A-Z0-9]+)*-\d+\b"),
    re.compile(r"\b[EW]\d{4}\b"),
    re.compile(r"\b(?:H\.?26[45]|HTTP/\d(?:\.\d)?|MP[34]|AV1|VP9|Base64|ES\d+|WebGL\d*|CSS\d+|HTML\d+)\b", re.I),
    re.compile(r"\b(?:1:1|9:16|16:9|4:3|3:2)\b"),
)
BARE_NUMERAL = re.compile(r"(?<![A-Za-z0-9_])(?:[$€£~+]|(?<!\w)-)?\d[\d,]*(?:\.\d+)?(?:[%xX]|[A-Za-z]+)?")


def find_bare_numerals(raw: str) -> list[tuple[str, int, int]]:
    """Find bare numeric literals inside a quoted string, ignoring interpolations and version/date tokens."""
    masked = raw
    for pattern in NUMERAL_OPT_OUTS:
        masked = pattern.sub(lambda m: " " * len(m.group(0)), masked)
    return [(m.group(0), m.start(), m.end()) for m in BARE_NUMERAL.finditer(masked)]


def words(text: str) -> int:
    return len(re.findall(r"[A-Za-z0-9][\w.'²%+/-]*", str(text)))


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
        self.beat: BeatIR | None = None

    def err(self, code, message, span, label="", help=""):
        self.diags.append(Diagnostic(code, message, span, label, help))

    def warn(self, code, message, span, label="", help=""):
        self.diags.append(Diagnostic(code, message, span, label, help, "warning"))

    # values

    def evaluate(self, node: s.Expr) -> NumV | FileV | MetricsV | None:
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
            close = [known for known in self.env if known.startswith(name[:2])]
            self.err("E0101", f"unknown name `{name}`", node.span, "not declared in this deck",
                     f"did you mean `{close[0]}`?" if close else "declare it with `use` or `let` above this line")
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
                    self.err("E0303", f"metric `{'.'.join(node.path[:depth + 1])}` is not in {Path(value.evidence.path).name}",
                             node.span, "Proof<Verified> needs a measured value", f"keys here: {have}")
                    return None
                data = data[key]
            unit = ""
            if isinstance(data, dict) and isinstance(data.get("value"), (int, float)):
                data, unit = data["value"], str(data.get("unit", ""))
            if isinstance(data, bool) or not isinstance(data, (int, float)):
                self.err("E0303", f"metric `{'.'.join(node.path)}` is not a number", node.span,
                         "expected a measured number", "point at a numeric leaf of the JSON file")
                return None
            return NumV(float(data), unit, "verified", sources=frozenset({name}))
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
        return NumV(value, unit, join(a, b), a.claims | b.claims, a.sources | b.sources)

    def call(self, node: s.Call) -> NumV | None:
        if node.name == "claim" and len(node.args) == 1:
            inner = self.number(node.args[0])
            return inner and NumV(inner.value, inner.unit, "unverified", inner.claims or frozenset({"<anonymous>"}), inner.sources)
        if node.name == "round" and node.args:
            inner = self.number(node.args[0])
            places = self.number(node.args[1]) if len(node.args) > 1 else NumV(0)
            return inner and places and NumV(round(inner.value, int(places.value)), inner.unit, inner.prov, inner.claims, inner.sources)
        if node.name == "abs" and len(node.args) == 1:
            inner = self.number(node.args[0])
            return inner and NumV(abs(inner.value), inner.unit, inner.prov, inner.claims, inner.sources)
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
            return NumV(chosen.value, next(iter(units), ""), prov, claims, sources)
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
                        join(before, after), before.claims | after.claims, before.sources | after.sources)
        if node.name in ("file", "metrics", "table"):
            self.err("E0105", f"`{node.name}(...)` only binds evidence in a `use` statement", node.span)
        else:
            self.err("E0101", f"unknown function `{node.name}`", node.span, "", "functions: claim, round, abs, min, max, pct")
        return None

    def ground(self, node: s.Expr, value: NumV | None, slot: str) -> NumV | None:
        """An evidence slot takes Number<Verified>, or a claim that a flag caveats."""
        if value is None:
            return None
        if value.prov == "const":
            self.err("E0301", f"ungrounded number in {slot}", node.span, f"{value.type}, expected Number<Verified>",
                     "read it from metrics(\"file.json\"), or mark it `let x = claim(...)` and caveat it in a flag")
        elif value.prov == "unverified":
            for claim in sorted(value.claims):
                self.pending.append((claim, node.span, slot))
            self.beat.claims += sorted(value.claims)
        else:
            self.beat.evidence += sorted(value.sources)
        return value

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
        elif value.prov == "unverified":
            for claim in sorted(value.claims):
                self.pending.append((claim, node.span, slot))
            self.beat.claims += sorted(value.claims)
        else:
            self.beat.evidence += sorted(value.sources)
        return value

    def text(self, node, cap: int | None, field: str, grounded=True, check_numerals=True) -> str:
        if not isinstance(node, s.Str):
            self.err("E0105", f"{field} must be a string", node.span, "expected Text")
            return ""

        if check_numerals:
            for token, start_idx, end_idx in find_bare_numerals(node.value):
                start = node.span.col + 1 + start_idx
                span = Span(node.span.line, start, start + (end_idx - start_idx))
                self.err(
                    "E0308",
                    f"unverified numeral `{token}` in {field} string",
                    span,
                    "Text<NoBareNumerals>, expected {verified} or {claim}",
                    f'bind it from metrics(...) as {{m.field}}, or declare `let n = claim({token})` and use `{{n}}` with `flag "..." {{ caveat n }}`',
                )

        def expand(match):
            path = tuple(match.group(1).split("."))
            start = node.span.col + 1 + match.start()
            span = Span(node.span.line, start, start + len(match.group(0)))
            value = self.number(s.Ref(path, span))
            if grounded:
                value = self.ground(s.Ref(path, span), value, field)
            return value.shown if value else match.group(0)

        shown = INTERPOLATION.sub(expand, node.value)
        if cap is not None and words(shown) > cap:
            self.err("E0201", f"{field} has {words(shown)} words, cap is {cap}", node.span,
                     f"Text<Words <= {cap}>", "on-card text is a label; move the sentence into `say`")
        return shown

    # declarations

    def use(self, node: s.Use):
        if node.name in self.env:
            self.err("E0102", f"`{node.name}` is already declared", node.span, "second declaration")
            return
        self.env[node.name] = None
        source = node.source
        if not (isinstance(source, s.Call) and source.name in ("file", "metrics", "table") and source.args and isinstance(source.args[0], s.Str)):
            self.err("E0105", "`use` binds evidence", node.source.span, 'expected file("path"), metrics("path.json") or table("path.csv")')
            return
        target = source.args[0]
        path = (self.base / target.value).resolve()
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
        if source.name in ("metrics", "table"):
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
            value = NumV(value.value, value.unit, value.prov, (value.claims - {"<anonymous>"}) | {node.name}, value.sources)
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
            self.beat.evidence.append(value.evidence.name)
            return value.evidence
        if value is not None or not isinstance(node, s.Ref):
            self.err("E0301", f"{what} needs media evidence", node.span, "expected Evidence<Image | Video>",
                     'bind a real artifact: use shot = file("shots/site.png")')
        return None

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
        self.err("E0105", f"{what} must be one of {' | '.join(choices)}", node.span, f"expected {' | '.join(choices)}")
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

    def lower(self, node: s.Beat, index: int, pace: int) -> BeatIR | None:
        if node.kind not in ALL_KINDS:
            close = [kind for kind in ALL_KINDS if kind[0] == node.kind[0]]
            self.err("E0101", f"unknown beat kind `{node.kind}`", node.span, "not a card template",
                     f"did you mean `{close[0]}`?" if close else f"kinds: {' '.join(ALL_KINDS)}")
            return None
        spec = ALL_KINDS[node.kind]
        caps = spec["caps"]
        beat = self.beat = BeatIR(index, node.kind, {"type": node.kind}, None, 0.0, 0.0, node.span)
        card = beat.card
        props: dict[str, list[s.Prop]] = {}
        allowed = PROPS[node.kind] + COMMON_PROPS
        if node.kind in ("proof", "hook", "callout"):
            allowed += ("media", "clip")
        for prop in node.props:
            if prop.name not in allowed:
                self.err("E0103", f"`{node.kind}` has no property `{prop.name}`", prop.span, "unknown property",
                         f"allowed: {' '.join(allowed)}")
            elif prop.name in props and prop.name not in REPEATABLE:
                self.err("E0102", f"`{prop.name}` is set twice", prop.span, "second value")
            else:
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
        match node.kind:
            case "hook":
                if head("s", 'hook "Thesis"'):
                    card["text"] = self.text(items[0], caps["text"], "text")
                label("kicker")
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
                if plate:
                    if head("s", 'proof "Headline" { media: "path.png" }'):
                        card["headline"] = self.text(items[0], caps["headline"], "headline")
                elif head("[es]s", 'proof evidence "Headline"'):
                    found = self.media(items[0], "proof")
                    card["headline"] = self.text(items[1], caps["headline"], "headline")
                    if found:
                        card["media"] = found.path
                label("badge")
                if (prop := one("crop")) and (at := self.coords(prop.items[0], 3, "crop")):
                    card["crop"] = at
                for name in ("start", "speed"):
                    if (prop := one(name)) and (value := self.number(prop.items[0])):
                        card[name] = value.value
                if (prop := one("pan")) and (at := self.coords(prop.items[0], 2, "pan")):
                    camera.append(op("Camera", "pan", to=at, side=""))
                if prop := one("loupe", None):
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
                    self.err("E0206", f"rank needs 3 to 4 bars, found {len(bars)}", node.span, "List<3..4>")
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
                if head("s", 'callout "Insight" { stat value }'):
                    card["text"] = self.text(items[0], caps["text"], "text")
                if prop := one("stat"):
                    value = self.ground(prop.items[0], self.number(prop.items[0]), "stat")
                    if value:
                        card["stat"] = value.shown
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
                if head("s", 'flag "The caveat" { caveat claim_name }'):
                    card["text"] = self.text(items[0], caps["text"], "text", check_numerals=False)
                label("label", check_numerals=False)
                for item in (one("caveat", None) or s.Prop("", (), node.span)).items:
                    self.discharge(item)
                if prop := one("choices", None):
                    card["choices"] = [self.text(item, 3, "choice", check_numerals=False) for item in prop.items]
                if prop := one("chosen"):
                    card["chosen"] = self.text(prop.items[0], 3, "chosen", check_numerals=False)
                    if card["chosen"] not in card.get("choices", []):
                        self.err("E0105", "`chosen` must be one of `choices`", prop.items[0].span)
            case "stamp":
                if head("s?", 'stamp "Title" { item "Thing" DONE }') and items:
                    card["title"] = self.text(items[0], caps["title"], "title")
                entries = props.get("item", [])
                if not 3 <= len(entries) <= 5:
                    self.err("E0206", f"stamp needs 3 to 5 items, found {len(entries)}", node.span, "List<3..5>")
                card["items"] = []
                for entry in entries:
                    if len(entry.items) != 2:
                        self.err("E0105", 'an item is written: item "Thing" DONE', entry.span)
                        continue
                    state = self.word(entry.items[1], ("LIVE", "DONE"), "state")
                    card["items"].append({"text": self.text(entry.items[0], 3, "item"), "state": state})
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
        if (prop := one("enter")) and self.word(prop.items[0], ("wipe", "cut"), "enter") == "wipe":
            wipe = True
        low, high = spec["seconds"]
        say, held = one("say"), one("for")
        if say and held:
            self.err("E0102", "`say` already sets the length of this beat", held.span, "remove `for`")
        elif say:
            beat.say = self.text(say.items[0], None, "say", check_numerals=False)
            speech = spoken_seconds(beat.say, pace)
            limit = high + VOICE_GRACE
            if speech > limit:
                keep = math.floor(limit * pace / 60)
                self.err("E0202", f"voice line runs about {speech:.1f}s, {node.kind} allows {limit:g}s", say.items[0].span,
                         f"Beat<Sec in {low}..{high}>", f"cut it to {keep} words or fewer; it has {words(beat.say)}")
            if self.qwen:
                measured = cached_qwen_seconds(self.voice, self.tempo, beat.say)
                if measured and measured > limit and speech <= limit:
                    self.warn("W0608", f"cached qwen3 line runs {measured:.2f}s, exceeding {limit:g}s",
                              say.span, "Narration may overlap", "shorten this line or increase the tempo")
                speech = measured or speech
            beat.seconds = max(low, math.ceil((speech + SNAP) / GRID - 1e-6) * GRID)
        elif held:
            value = self.number(held.items[0])
            if value and (value.unit != "s" or not low <= value.value <= high):
                self.err("E0202", f"{value.shown} is outside the {node.kind} budget", held.items[0].span,
                         f"Beat<Sec in {low}..{high}>", "write seconds, for example `for 1.8s`")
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
        beat.grounded = bool(beat.evidence) and not beat.claims
        return beat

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

    def discharge(self, item):
        name = item.path[0] if isinstance(item, s.Ref) and len(item.path) == 1 else None
        if name not in self.claims:
            self.err("E0307", "`caveat` names a claim", item.span, "this is not a declared claim",
                     "declare one with `let x = claim(...)`")
        elif name in self.caveats:
            self.err("E0307", f"claim `{name}` is already caveated", item.span, "a claim is discharged exactly once")
        else:
            self.caveats[name] = item.span
            self.claims[name]["caveated_by"] = self.beat.index
            self.used.add(name)

    # deck

    def deck(self, node: s.Deck, engine: str | None = None, profile: str | None = None, style: str | None = None) -> DeckIR:
        aspect = node.aspect or "1:1"
        if aspect not in ASPECTS:
            self.err("E0205", f"unknown aspect {aspect}", node.aspect_span, f"Aspect<{' | '.join(ASPECTS)}>")
        budget = DEFAULT_BUDGET
        if node.budget:
            low, high = node.budget
            if low.unit != "s" or high.unit != "s" or low.value >= high.value:
                self.err("E0204", "deck budget is written in seconds, low..high", low.span.to(high.span), "for example 10s..30s")
            else:
                budget = (low.value, high.value)
        voice, tempo, music, emits, publish = "af_heart", DEFAULT_TEMPO, None, [], []
        for stmt in node.stmts:
            if isinstance(stmt, s.Voice):
                voice = stmt.name
                if stmt.tempo:
                    tempo = stmt.tempo.value
                    qwen = (engine or voice).lower() in QWEN_NAMES
                    wpm = round((QWEN_WPM if qwen else SPEECH_WPM_PER_TEMPO) * tempo)
                    # Keep slower legacy Qwen decks buildable, with a speed warning below.
                    too_slow = tempo < 1.25 if qwen else wpm < WPM_RANGE[0]
                    if stmt.tempo.unit != "x" or too_slow or wpm > WPM_RANGE[1]:
                        self.err("E0203", f"tempo {stmt.tempo.value:g}{stmt.tempo.unit} speaks at about {wpm} wpm",
                                 stmt.tempo.span, f"WPM<{WPM_RANGE[0]}..{WPM_RANGE[1]}>",
                                 "try 1.65x for qwen3" if qwen else "pick a tempo from 1.25x to 1.75x")
            elif isinstance(stmt, s.Music):
                music = stmt.name
        self.qwen = (engine or voice).lower() in QWEN_NAMES
        self.voice, self.tempo = voice, tempo
        wpm = round((QWEN_WPM if self.qwen else SPEECH_WPM_PER_TEMPO) * tempo)
        pace = max(1, wpm if self.qwen else round(PACE_WPM * tempo / PACE_TEMPO))
        if self.qwen and not WPM_RANGE[0] <= wpm <= WPM_RANGE[1]:
            self.warn("W0607", f"qwen3 estimates {wpm} wpm at {tempo:g}x", node.title.span,
                      "Target 220 to 310 wpm", "try voice qwen3 @ 1.65x")
        beats: list[BeatIR] = []
        nodes: list[s.Beat] = []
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
            elif isinstance(stmt, s.Beat):
                beat = self.lower(stmt, len(beats), pace)
                if beat:
                    beats.append(beat)
                    nodes.append(stmt)

        for claim, span, slot in self.pending:
            if claim not in self.caveats:
                named = f"`{claim}`" if claim in self.claims else "an inline claim"
                self.err("E0301", f"unverified claim {named} used as {slot} with no caveat", span,
                         "Claim<Unverified>, expected Number<Verified>",
                         f"measure it and read it from metrics(...), or add `flag \"...\" {{ caveat {claim if claim in self.claims else 'name'} }}`")
        for name, span in self.spans.items():
            if name not in self.used:
                self.warn("W0306", f"`{name}` is declared but never shown", span, "unused", "show it in a beat or delete it")

        swiss = style is not None or profile is not None or any(b.kind in DATAVIZ_KINDS or b.card.get("plate") for b in beats)
        self.narrative(node, beats)
        clock = 0.0
        for beat in beats:
            if swiss and beat.say:
                beat.seconds = max(swiss_minimum(beat.kind), beat.seconds)
            beat.start = round(clock, 3)
            clock += beat.seconds
        if beats and not budget[0] <= clock <= budget[1]:
            self.err("E0204", f"deck runs about {clock:.1f}s, budget is {budget[0]:g}s to {budget[1]:g}s", node.title.span,
                     f"Explainer<Sec in {budget[0]:g}..{budget[1]:g}>", "cut beats or shorten voice lines")

        effects = {"Render", "Camera"} | ({"Voice"} if any(b.say for b in beats) else set()) | ({"Publish"} if publish else set())
        for stmt in node.stmts:
            if isinstance(stmt, s.Emit):
                for ref in stmt.targets:
                    handler = self.handlers.get(ref.path[0])
                    missing = sorted(effects - handler.handles) if handler else []
                    if missing:
                        self.err("E0501", f"target `{ref.path[0]}` does not handle {', '.join(missing)}", ref.span,
                                 f"unhandled effect {missing[0]}", "pick another target or drop the statement that performs it")

        evidence = {name: value.evidence for name, value in self.env.items() if isinstance(value, (FileV, MetricsV))}
        deck = DeckIR(node.title.value, aspect if aspect in ASPECTS else "1:1", voice, tempo, wpm, pace, beats, evidence,
                      {name: {"value": c["value"], "caveated_by": c["caveated_by"]} for name, c in self.claims.items()},
                      publish, emits, round(clock, 2), effects, music=music)
        by_path = {e.path: f"sha256:{e.sha256}" for e in evidence.values()}
        for beat in beats:
            body = json.dumps([beat.kind, beat.say, [[c.effect, c.op, c.args] for c in beat.ops]], sort_keys=True)
            for path, digest in by_path.items():
                body = body.replace(json.dumps(path), json.dumps(digest))
            beat.id = hashlib.sha256(body.encode()).hexdigest()[:12]
        deck.hash = hashlib.sha256(json.dumps([deck.title, voice, tempo, [b.id for b in beats]]).encode()).hexdigest()[:12]
        palette = STYLES[style].colors if style else None
        self.diags.extend(check_deck_craft(deck, swiss=swiss, palette=palette))
        return deck

    def narrative(self, node: s.Deck, beats: list[BeatIR]):
        """Typestate over the deck: Open -[hook]-> Body -[stamp | decided flag]-> Closed."""
        if not beats:
            self.err("E0401", "deck has no cold open", node.title.span, "Deck<Open> never left its first state",
                     'the first beat is a hook: hook "Thesis" { say "..." }')
            return
        resolves = lambda beat: beat.kind == "stamp" or (beat.kind == "flag" and "chosen" in beat.card)
        state = "open"
        for beat in beats:
            if state == "open":
                if beat.kind != "hook":
                    self.err("E0401", f"deck opens with `{beat.kind}`, not a cold open", beat.span,
                             "expected ColdOpen at t = 0.0s", "the first beat is a hook that states the thesis")
                state = "body"
            elif state == "closed":
                self.err("E0404", f"`{beat.kind}` comes after the resolution", beat.span, "Deck<Closed> takes no more beats",
                         "the resolution is the last beat")
                break
            elif beat.kind == "hook" and beats[0].kind == "hook":
                self.err("E0404", "a second cold open", beat.span, "ColdOpen is consumed at t = 0.0s",
                         "use a callout, or `enter wipe` for a topic change")
            if resolves(beat) and beat is not beats[0]:
                state = "closed"
        if state != "closed":
            self.err("E0403", "deck never resolves", beats[-1].span, "expected Resolution, found Deck<Body>",
                     "close with `stamp` (what shipped) or a `flag` with `chosen` (the decision)")
        grounded = sum(beat.grounded for beat in beats)
        if grounded / len(beats) < EVIDENCE_SHARE - 1e-9:
            need = math.ceil(len(beats) * EVIDENCE_SHARE)
            self.err("E0402", f"{grounded} of {len(beats)} beats show evidence, at least {need} must", node.title.span,
                     "Deck<Evidence >= 33%>", "add proof, split, or metric-backed delta, rank and callout beats")


def check(source: str, base: Path | str = ".", handlers: dict | None = None, *,
          engine: str | None = None, profile: str | None = None, style: str | None = None) -> tuple[DeckIR, list[Diagnostic]]:
    program = parse(source)
    if not program.deck:
        raise BeatError([Diagnostic("E0002", "file has no deck", Span(1, 1, 2), "", 'start with: deck "Title" { ... }')])
    checker = Checker(Path(base), handlers)
    deck = checker.deck(program.deck, engine, profile, style)
    if any(d.severity == "error" for d in checker.diags):
        raise BeatError(checker.diags)
    return deck, checker.diags
