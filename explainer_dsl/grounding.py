"""Find quantitative assertions in the original copy, preserving diagnostic offsets."""
from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal

from .asr_gate import parse_word_number_span
from .figures import mask_identifiers
from .tts_normalize import UNIT_MAP

# Keep units typed when the source supplies them. A unitless metric can be
# formatted by a card (e.g. an exam score with a shared "%" suffix).
_UNITS = {name.lower(): key for key, names in UNIT_MAP.items() for name in (key, *names)}
_UNITS.update({"%": "%", "percent": "%", "per cent": "%", "percentage points": "pp",
               "x": "x", "×": "x", "times": "x", "times a second": "fps",
               "µs": "us", "μs": "us", "sec": "s", "secs": "s", "s": "s",
               "second": "s", "seconds": "s", "mins": "min", "hrs": "hr"})
_SUFFIX = re.compile(r"\s*(%|×|(?:" + "|".join(map(re.escape, sorted(_UNITS, key=len, reverse=True))) + r")\b)", re.I)
_EMBEDDED = re.compile(r"[$€£~]?([+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)")
_DIGITS = re.compile(r"(?<!\w)" + _EMBEDDED.pattern)
_WORD = re.compile(r"\b[a-z]+\b|[^a-z\s-]", re.I)
_COUNTS = re.compile(
    r"\s+(?:tests?|bad programs?|requests?|tokens?|transactions?|errors?|failures?|"
    r"samples?|users?|downloads?|frames?|queries|cases?|runs?|jobs?|points?|benchmarks?|"
    r"records?|rows?|files?|dishes|nights?|banks?|results?|states?|operations?|passing tests?)\b", re.I)
_RESULT = re.compile(r"\b(?:scored|caught|passed|rejected|measured|reached|(?:score|accuracy|latency) (?:is|was))\s+$", re.I)
_STRUCTURE = re.compile(r"\s+(?:ideas?|steps?|parts?|ways?|chapters?|examples?|sections?)\b", re.I)
_COMPARISON = re.compile(r"\s*(?:faster|slower|better|higher|lower|more|less|smaller|larger|quicker|speedup|improvement)\b", re.I)


@dataclass(frozen=True)
class Metric:
    value: Decimal
    unit: str = ""

    @classmethod
    def of(cls, value, unit=""):
        unit = str(unit).strip().lower()
        return cls(Decimal(str(value)), _UNITS.get(unit, unit))


def measurements(data, key="") -> Iterator[Metric]:
    """Only numeric leaves count. In particular, don't mine prose, file names or hashes."""
    if isinstance(data, dict):
        if type(data.get("value")) in (float, int) and "unit" in data:
            yield Metric.of(data["value"], data["unit"])
        for name, child in data.items():
            if name != "value" or "unit" not in data:
                yield from measurements(child, name)
    elif isinstance(data, list):
        for child in data:
            yield from measurements(child, key)
    elif isinstance(data, str):
        # CSV cells may retain a space before the unit. Accept a complete
        # quantity, never an arbitrary sentence containing a number.
        text = data.strip()
        if match := _DIGITS.match(text):
            unit = text[match.end():].strip().lower()
            if not unit or unit in _UNITS:
                yield Metric.of(match[1].replace(",", ""), unit)
    elif type(data) in (int, float):
        suffix = key.lower().split("_")[-1]
        unit = {"pct": "%", "speedup": "x", "ratio": "x", "multiplier": "x",
                "speedupx": "x"}.get(suffix, _UNITS.get(suffix, ""))
        yield Metric.of(data, unit)


def card_metrics(card: dict) -> Iterator[Metric]:
    """Quantities implicit in already-verified Beat cards, never raw JSON."""
    if re.search(r"\bper second\b", card.get("text", ""), re.I):
        yield Metric.of(1, "s")
    if card.get("unit", "").lower() == "hz":
        for point in card.get("points", []):
            if "value" in point:
                yield Metric.of(point["value"], "hz")
                yield Metric.of(point["value"] / 1000, "khz")
    # A pair of measured endpoints supports a spoken change or ratio.

    delta = card.get("delta", card)
    if isinstance(delta, dict) and "before" in delta and "after" in delta:
        try:
            before, after = float(delta["before"]), float(delta["after"])
        except (ValueError, TypeError):
            return
        yield Metric.of(abs(before - after), delta.get("unit", ""))
        if after:
            yield Metric.of(before / after, "x")


@dataclass(frozen=True)
class Mention:
    start: int
    end: int
    metric: Metric
    comparative: bool
    spelled: bool

    approximate: bool

    def supported(self, facts: set[Metric], *, chart=False) -> bool:
        # Digits and decimals require an exact match. Whole words can summarize a
        # fractional reading, as in "past fifty nine fps" for 59.19 fps.
        for fact in facts:
            if self.metric.unit and (fact.unit or self.metric.unit == "x") and fact.unit != self.metric.unit:
                continue
            if fact.value == self.metric.value:
                return True
            if not self.spelled or not (chart or self.approximate):
                continue
            if not fact.value.is_finite() or self.metric.value.as_tuple().exponent < 0:
                continue
            if self.metric.value in (int(fact.value), round(fact.value)):
                return True
            # A broad frequency range can be narrated to one significant
            # figure ("five hundred hertz" for a plotted 523.3 Hz).
            if fact.unit == "hz" and self.metric.value == round(fact.value, -fact.value.adjusted()):
                return True
        return False


def _numbers(text: str, *, embedded=False):
    digits = _EMBEDDED if embedded else _DIGITS
    for match in digits.finditer(text):
        yield match.start(), match.end(), match[1].replace(",", ""), False
    # Preserve offsets, including across hyphens and "one hundred and five".
    text = re.sub(r"(?<=hundred) and |(?<=thousand) and |(?<=million) and ", "     ", text, flags=re.I)
    tokens = list(_WORD.finditer(text))
    # 'second' after a number is a duration, never part of that number.
    names = [m[0].lower() if m[0].lower() != "second" else "" for m in tokens]
    i = 0
    while i < len(tokens):
        if names[i] == "twice":
            yield tokens[i].start(), tokens[i].end(), "2", True
            i += 1
            continue
        num, stop = parse_word_number_span(names, i)
        if num is None:
            i += 1
            continue
        if not names[stop - 1].endswith(("th", "first", "third")):
            yield tokens[i].start(), tokens[stop - 1].end(), num, True
        i = stop


def mentions(raw: str, default_unit="", *, strict_digits=False) -> Iterator[Mention]:
    text = (raw if strict_digits else mask_identifiers(raw)).replace("*", " ")
    if not strict_digits:
        text = re.sub(r"\b[23]D\b", "  ", text, flags=re.I)
    # Asking for a unit definition ("How long is one second?") makes no
    # assertion about how long a measurement took.
    if re.fullmatch(r"How (?:long|big|far) is one [a-z]+\?", text.strip(), re.I):
        return
    for start, end, number, spelled in _numbers(text, embedded=strict_digits):
        tail = text[end:]
        unit = ""
        if text[start:end].lower() == "twice":
            if not re.match(r"\s+(?:as|the|faster|more)\b", tail, re.I):
                continue
            unit = "x"
        elif suffix := _SUFFIX.match(tail):
            unit = _UNITS[suffix[1].lower()]
            if unit == "x" and re.match(r"\s*\d", tail[suffix.end():]):
                # Dimensions like "160 × 144" assert two counts, not a speedup.
                unit = ""
            else:
                end += suffix.end()
        elif strict_digits and not spelled:
            unit = default_unit
        elif number == "1" and not _RESULT.search(text[:start]) and (
            spelled or re.match(r"\s+(?:test|machine|laptop|run|benchmark|exam)\b", tail, re.I)
        ):
            # Scope limits such as "one run only" are common flag copy.
            continue
        elif _STRUCTURE.match(tail):
            continue
        elif spelled and not (_COUNTS.match(tail) or _RESULT.search(text[:start])):
            continue
        metric = Metric.of(number, unit or default_unit)
        comparison = metric.unit == "x" or bool(_COMPARISON.match(text[end:]))
        approximate = bool(re.search(r"\b(?:about|around|nearly|over|past|roughly|more than)\s+$", text[:start], re.I))
        yield Mention(start, end, metric, comparison, spelled, approximate)
