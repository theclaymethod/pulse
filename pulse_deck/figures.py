"""Numbers inside prose: finding them on screen and in speech, and splitting a headline from the number that leads it."""
from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass

from .syntax import Span, Str
from .timing import NUMBER_WORDS, SCALES, spelled_number

INTERPOLATION = re.compile(r"\{([A-Za-z_][\w.]*)\}")
# An interpolation with whatever is glued to it: `{m.speedup}x`, `${m.cost}`, `{m.score}%`.
QUANTITY = re.compile(r"(?P<prefix>[$€£~]?)\{(?P<path>[A-Za-z_][\w.]*)\}(?P<suffix>[%A-Za-z°µ²×]*)")
LEAD = re.compile(rf"(?P<open>\*?)(?P<quantity>{QUANTITY.pattern})(?P<close>\*?)\s+(?=\S)")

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
    # Format names aren't measurements. Keep decimals and timecodes visible.
    re.compile(r"(?<!\d[.:])\b(?:1:1|9:16|16:9|4:3|3:2|3:4|4:5)\b(?![.:]\d|[%×])"),
    re.compile(r"\b[23]D\b", re.I),
    # Identifiers that contain digits but measure nothing: HTTP status classes, part
    # names such as "15-key" or "64-bit", and operator applications such as "PLUS 2 2".
    re.compile(r"\b[1-5]xx\b"),
    re.compile(r"\b\d+-(?:key|bit|pin|note|tone|digit|way)\b"),
    re.compile(r"\b[A-Z]{2,}(?: \d{1,3}){2,}(?![\w%]|[.,]\d)"),
)
BARE_NUMERAL = re.compile(r"(?<![A-Za-z0-9_])(?:[$€£~+]|(?<!\w)-)?\d[\d,]*(?:\.\d+)?(?:[%xX]|[A-Za-z]+)?")

_WORD = "|".join(sorted([*NUMBER_WORDS, *(name for _, name in SCALES), "point"], key=len, reverse=True))
# "three times faster" is a measurement. "tap it three times" and "three times per second" are not, so `times` needs a
# comparison after it.
_COMPARED = (r"times(?=[\s-]+(?:as|more|less|fewer|the|over|speed\w*|improvement|gain|increase|reduction|"
             r"(?!(?:per|after|later|under|other|together|ever|never|whenever)\b)\w+er)\b)")
_PERCENT = r"per\s?cent(?:age\s+points?)?\b"
SCALE = re.compile(rf"\s+(?P<name>{'|'.join(name for size, name in SCALES if size > 100)})\b", re.I)
UNIT_SCALES = {"k": 1e3, "K": 1e3, "M": 1e6, "B": 1e9, "T": 1e12}
# The digit test keeps the `x` in "1920 x 1080" from reading as a multiple.
MULTIPLIER = re.compile(rf"[\s*-]*(?:(?P<x>x\b(?!\s*[\d{{])|×|fold\b|{_COMPARED})|(?P<percent>%|{_PERCENT}))", re.I)
RATIOS = {"x": "x", "×": "x", "times": "x", "%": "%", "percent": "%", "pct": "%"}
# A number stays beside the word that measures it, so "2.34 times faster" never becomes "2.34" over "times faster".
MEASURE = re.compile(
    r"\*?(?:x|×|%|times|fold|per\s?cent(?:age)?|pct|points?|hundred|thousand|million|billion|trillion|"
    r"[nµm]?s|(?:nano|micro|milli)?seconds?|secs?|min(?:ute)?s?|h(?:ou)?rs?|days?|weeks?|months?|years?|"
    r"fps|frames?|[kmg]?hz|[kmgt]i?b|(?:kilo|mega|giga|tera)?bytes?|bits?|px|pixels?|db|lufs|wpm|rpm)(?!\w)", re.I)
SPELLED = re.compile(rf"\b(?:{_WORD})(?:[\s-]+(?:and[\s-]+)?(?:{_WORD}))*(?=[\s-]*(?:x\b|fold\b|{_PERCENT}|{_COMPARED}))", re.I)


@dataclass(frozen=True)
class Figure:
    text: str
    value: float
    places: int
    unit: str
    start: int
    end: int

    def matches(self, value: float, unit: str) -> bool:
        """Whether this is `value` as a person would say it: cut short or rounded at the precision they gave.

        `-13.6%` is said "down 13.6%", and `24.6M` is said "24.6 million". A plain count may gain a label in speech, but
        a multiple or percentage must be shown as one: 300 frames is never "300x" or "300 percent".
        """
        said_unit, unit_shown = (RATIOS.get(name.casefold(), name.casefold()) for name in (self.unit, unit))
        if said_unit != unit_shown and (said_unit in RATIOS or said_unit and unit_shown):
            return False
        said, value = abs(self.value), abs(value) if self.value >= 0 else -value
        step = 10 ** -self.places
        return any(-0.5 * step - 1e-9 <= size - said < step - 1e-9 for size in (value, value * UNIT_SCALES.get(unit, 1)))


def find_bare_numerals(raw: str) -> list[tuple[str, int, int]]:
    """Find bare numeric literals inside a quoted string, ignoring interpolations and version/date tokens."""
    masked = mask_identifiers(raw)
    return [(m.group(0), m.start(), m.end()) for m in BARE_NUMERAL.finditer(masked)]


def mask_identifiers(raw: str) -> str:
    masked = raw
    for pattern in NUMERAL_OPT_OUTS:
        masked = pattern.sub(lambda m: " " * len(m.group(0)), masked)
    return masked


def stated_figures(raw: str) -> Iterator[Figure]:
    """Every digit in a line, plus spelled-out multipliers and percentages such as `thirty times faster`."""
    for token, start, end in find_bare_numerals(raw):
        end -= len(token) - len(token.rstrip(","))
        number, decimals, unit = re.fullmatch(r"[^\d-]?(-?[\d,]*\d(?:\.(\d+))?),*(.*)", token).groups()
        value, places = float(number.replace(",", "")), len(decimals or "")
        if unit in ("x", "X") and re.match(r"\s*\d", raw[end:]):
            unit = ""
        if scale := SCALE.match(raw, end):
            size = next(size for size, name in SCALES if name == scale["name"].lower())
            value, places, end = value * size, places - len(str(size)) + 1, scale.end()
        yield _figure(raw, start, end, value, places, unit)
    for match in SPELLED.finditer(raw):
        value = spelled_number(match.group(0))
        if value is not None:
            decimals = re.split(r"\bpoint\b", match.group(0), flags=re.I)[1:]
            yield _figure(raw, *match.span(), value, len(decimals[0].split()) if decimals else 0, "")


def ratio_after(raw: str, at: int) -> tuple[str, int]:
    """The multiple or percentage written after a number, as `x` or `%`, and where it ends."""
    after = MULTIPLIER.match(raw, at)
    return ("x" if after["x"] else "%", after.end()) if after else ("", at)


def _figure(raw: str, start: int, end: int, value: float, places: int, unit: str) -> Figure:
    ratio, end = ratio_after(raw, end)
    return Figure(raw[start:end], value, places, ratio or unit, start, end)


def split_lead(node: Str) -> tuple[Str, str, Str] | None:
    """Split `"{m.speedup}x faster than before"` into its leading quantity, that quantity's path, and the caption."""
    lead = LEAD.match(node.value)
    if not lead:
        return None
    reopen = bool(lead["open"] and not lead["close"])
    at = node.span.col + lead.end() - reopen
    caption = Str("*" * reopen + node.value[lead.end():], Span(node.span.line, at, node.span.end))
    quantity = Str(lead["quantity"], Span(node.span.line, node.span.col + lead.start("quantity"), node.span.end))
    return quantity, lead["path"], caption
