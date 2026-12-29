"""Static preflight for fast-explainer and Pulse's lowered .deck.json files."""
from __future__ import annotations

import csv
import hashlib
import json
import math
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from . import documentary
from .poster import MAX_COVER_SECONDS
from .audio import RETIRED_VOICES, VOICE_MIGRATION
from .checker import CLIPS, NATIVE_VOICES, STILLS, SURFACES, _load_csv_metrics, spoken_seconds
from .geometry import ASPECT_DIMS
from .grounding import Mention, Metric, measurements, mentions
from .ir import (ALL_KINDS, DATAVIZ_KINDS, DEFAULT_BUDGET, MAP_KINDS, MAX_VOICED_SECONDS, PACE_TEMPO, PACE_WPM, SNAP,
                 SPEECH_WPM_PER_TEMPO, VOICE_GRACE, WELCH_KINDS, grid_seconds)
from .lexer import BANNED_CYAN, EM_DASH
from .maps import check_map
from .styles import STYLES
from .timing import words

# Additional templates in fast-explainer v3.
TEMPLATES = {
    **ALL_KINDS,
    "trend": {"seconds": (1.8, 2.6), "caps": {"title": 3, "label": 3, "chip": 3}},
    "meter": {"seconds": (1.6, 2.4), "caps": {"title": 3, "label": 4}},
}
LIST_BOUNDS = {
    "rank": {"bars": (3, 4)}, "trend": {"points": (4, 12)}, "flow": {"nodes": (2, 3)},
    "timeline": {"steps": (3, 4)}, "code": {"lines": (2, 4)}, "stamp": {"items": (3, 5)},
    "matrix": {"cols": (2, 3), "rows": (2, 3)},
}
ITEM_CAPS = {
    "bars.label": 2, "rows.label": 3, "a.label": 2, "b.label": 2, "box.label": 3,
    "nodes": 2, "steps": 3, "items.text": 3, "cols": 2, "choices": 3, "chosen": 3,
}
# Exclude renderer coordinates, indexes, effect parameters and filenames from
# the proof surface. Nested labels and chart values are still assertions.
COPY = set("""
    callout text title subtitle headline sub kicker badge chip description source stat label
    before after unit value shown nodes steps items choices chosen cols rows cells
    takeaway detail request proves x_label y_label x_shown y_shown points bounds goal max threshold display
    voice say
""".split())
# Match reference-shaped braces, leaving literal JSON objects in code examples alone.
PLACEHOLDER = re.compile(r"\{\s*(?:[A-Za-z_][\w.]*(?:\*|\[\d+\][\w.]*)?|\.\.\.)\s*\}")
CYAN = re.compile(r"#0ff\b|rgb\(\s*0\s*,\s*255\s*,\s*255\s*\)", re.I)


@dataclass(frozen=True)
class JsonDiagnostic:
    code: str
    path: str
    message: str
    help: str


def _leaves(value, path="", field=""):
    if isinstance(value, dict):
        for key, child in value.items():
            yield from _leaves(child, f"{path}.{key}" if path else key, key)
    elif isinstance(value, list):
        for i, child in enumerate(value):
            yield from _leaves(child, f"{path}[{i}]", field)
    else:
        yield path, field, value


def _number(value):
    return type(value) is int or type(value) is float and math.isfinite(value)


def _text(value):
    return isinstance(value, str) and bool(value.strip())


class _Checker:
    def __init__(self, base: Path):
        self.base = base
        self.errors: list[JsonDiagnostic] = []
        self.facts: set[Metric] = set()
        self.caveated: set[Metric] = set()
        self.has_flag = False

    def error(self, code, path, message, help):
        self.errors.append(JsonDiagnostic(code, path, message, help))

    def attachment(self, path, value, *, media=False):
        pin = None
        if isinstance(value, dict):
            pin = value.get("sha256")
            value = value.get("path")
            path += ".path"
        if not _text(value):
            self.error("E0302", path, "expected a file path", "supply a local file relative to the deck")
            return
        file = self.base / value
        try:
            if not file.is_file():
                self.error("E0302", path, f"file not found: {value}", "fix the path or supply the missing file")
                return
            if pin is not None:
                with file.open("rb") as stream:
                    digest = hashlib.file_digest(stream, "sha256").hexdigest()
                if not _text(pin) or not digest.startswith(pin.lower()):
                    self.error("E0304", path, f"evidence pin mismatch: {value}", "review the file and update sha256")
                    return
            suffix = file.suffix.lower()
            if suffix in STILLS + CLIPS:
                return
            if media or suffix not in (".json", ".csv"):
                self.error("E0302", path, f"unsupported file: {value}", "use local media or JSON/CSV evidence")
                return
            data = _load_csv_metrics(file) if suffix == ".csv" else json.loads(file.read_text())
            self.facts.update(measurements(data))
        except OSError as exc:
            self.error("E0302", path, str(exc), "supply a readable local file")
        except (ValueError, csv.Error) as exc:
            self.error("E0303", path, f"invalid evidence: {exc}", "fix the JSON or CSV file")

    def media(self, value, path=""):
        if isinstance(value, dict):
            for name, child in value.items():
                here = f"{path}.{name}" if path else name
                if name == "media":
                    self.attachment(here, child, media=True)
                elif name not in ("evidence", "claims"):
                    self.media(child, here)
        elif isinstance(value, list):
            for i, child in enumerate(value):
                self.media(child, f"{path}[{i}]")

    def evidence(self, path, value, names=()):
        if isinstance(value, list):
            for index, item in enumerate(value):
                self.evidence(f"{path}[{index}]", item, names)
        elif isinstance(value, dict) and "path" not in value:
            for name, item in value.items():
                self.evidence(f"{path}.{name}", item, names)
        elif not isinstance(value, str) or value not in names:
            self.attachment(path, value)

    def bindings(self, deck, cards):
        evidence = deck.get("evidence", {})
        self.evidence("evidence", evidence)
        names = evidence.keys() if isinstance(evidence, dict) else ()
        for i, card in enumerate(cards):
            if isinstance(card, dict) and "evidence" in card:
                self.evidence(f"cards[{i}].evidence", card["evidence"], names)
        flags = {i for i, card in enumerate(cards)
                 if isinstance(card, dict) and card.get("type") == "flag" and _text(card.get("text"))}
        self.has_flag = any(not cards[i].get("chosen") for i in flags)
        claims = deck.get("claims", {})
        if not isinstance(claims, (dict, list)):
            self.error("E0105", "claims", "expected named claims or an array", "supply objects with a value")
            return
        for name, claim in (claims.items() if isinstance(claims, dict) else enumerate(claims)):
            path = f"claims.{name}" if isinstance(name, str) else f"claims[{name}]"
            if not isinstance(claim, dict) or "value" not in claim:
                self.error("E0105", path, "missing claim value", "supply a value and an optional caveat")
                continue
            if "evidence" in claim:
                self.evidence(path + ".evidence", claim["evidence"], names)
            index = claim.get("caveated_by")
            if index is not None and (type(index) is not int or index not in flags):
                self.error("E0307", path + ".caveated_by", "expected a flag card index", "use a zero-based index")
            for mention in mentions(str(claim["value"]), claim.get("unit", "")):
                if _text(claim.get("caveat")) or type(index) is int and index in flags:
                    self.caveated.add(mention.metric)
                self.verify(path + ".value", str(claim["value"]), mention)

    def verify(self, path, text, mention, caveat=False, *, chart=False):
        grounded = mention.supported(self.facts, chart=chart)
        qualified = self.has_flag or caveat or mention.metric in self.caveated
        token = text[mention.start:mention.end]
        # Spoken inventions are numeral errors even when phrased as comparisons.
        spoken = path.endswith((".voice", ".say"))
        if not grounded and (spoken or not mention.comparative):
            self.error("E0308", path, f"unverified numeral {token!r}",
                       "attach the matching metric with evidence or --evidence, or correct the figure")
        elif mention.comparative and not (grounded and qualified):
            self.error("E0301", path, f"unsupported comparison {token!r}",
                       "attach matching JSON/CSV evidence and add a flag or an explicit caveat")

    def card(self, index, card, pace, native):
        path = f"cards[{index}]"
        if not isinstance(card, dict):
            self.error("E0105", path, "expected a card object", "supply type and card fields")
            return 0
        kind = card.get("type")
        if not isinstance(kind, str) or kind not in TEMPLATES:
            self.error("E0101", path + ".type", f"unknown card type {kind!r}", "use a supported card template")
            return 0
        if kind in MAP_KINDS:
            check_map(card, lambda field, message: self.error(
                "E0105", f"{path}.{field}", message, "check the map region, hubs and routes"))
        if kind == "spark_trend":
            points = card.get("points")
            if not isinstance(points, list) or not points:
                self.error("E0206", path + ".points", "spark_trend requires a nonempty points array",
                           'supply "points": [{"label": "Start", "value": 1}, ...] from evidence')
            else:
                for i, point in enumerate(points):
                    if not (isinstance(point, dict) and _text(point.get("label")) and _number(point.get("value"))):
                        self.error("E0105", f"{path}.points[{i}]", "invalid spark_trend point",
                                   "supply a text label and a numeric value")
        if kind == "flow" and isinstance(card.get("nodes"), list) and not all(map(_text, card["nodes"])):
            self.error("E0105", path + ".nodes", "invalid flow label", "supply nonempty strings")
        if kind == "stamp" and isinstance(card.get("items"), list):
            for i, item in enumerate(card["items"]):
                if self.documentary and isinstance(item, dict) and "value" in item:
                    if not _text(item["value"]) or not _text(item.get("text")) or "state" in item:
                        self.error("E0105", f"{path}.items[{i}]", "invalid spec row", "supply text and value")
                elif (not isinstance(item, dict) or not _text(item.get("text"))
                      or item.get("state", "DONE") not in ("DONE", "LIVE")):
                    self.error("E0105", f"{path}.items[{i}]", "invalid stamp item", "use text and state DONE or LIVE")
        if kind == "callout" and card.get("surface", "paper") not in ("paper", *SURFACES):
            self.error("E0105", path + ".surface", "invalid surface", "choose paper, ink or accent")
        if kind == "split" and card.get("layout", "cols") not in ("rows", "cols"):
            self.error("E0105", path + ".layout", "invalid layout", "choose rows or cols")
        if any(key.startswith("_") for key in card):
            self.error("E0105", path, "private renderer fields are not allowed", "omit fields starting with _")
        if "say" in card and "voice" in card:
            self.error("E0105", path, "ambiguous narration", "supply only one of say and voice")
        if "proves" in card and not (
            index == 0 and kind == "hook" and _text(card.get("request")) and "seconds" in card
            and isinstance(card["proves"], list) and 0 < len(card["proves"]) < self.card_count
            and all(map(_text, card["proves"]))
        ):
            self.error("E0105", path + ".proves", "invalid proof cover",
                       "use an opening hook with a request, seconds and a beat for each claim")
        spec = TEMPLATES[kind]
        for field, (minimum, maximum) in LIST_BOUNDS.get(kind, {}).items():
            entries = card.get(field)
            if not isinstance(entries, list) or not minimum <= len(entries) <= maximum:
                self.error("E0206", f"{path}.{field}", "invalid entry count", f"supply {minimum} to {maximum} entries")
        caps = {**ITEM_CAPS, **spec["caps"]}
        if kind == "matrix":
            caps["rows.label"] = 2
        if kind == "proof" and "media" not in card:
            self.attachment(path + ".media", None, media=True)
        if kind == "split":
            for side in ("a", "b"):
                if not isinstance(card.get(side), dict) or "media" not in card[side]:
                    self.attachment(f"{path}.{side}.media", None, media=True)
        for field, value in card.items():
            if field in ("evidence", "claims", "motion", "demo", "loupe", "crop", "pan_to", "media"):
                continue
            for subpath, key, item in _leaves(value, field, field):
                where = f"{path}.{subpath}"
                text = str(item)
                cap = caps.get(re.sub(r"\[\d+\]", "", subpath))
                if cap and words(text) > cap:
                    self.error("E0201", where, f"{words(text)} words, cap is {cap}", "shorten the on-screen label")
                if key == "lines" and len(text) > 30:
                    self.error("E0201", where, f"{len(text)} characters, cap is 30", "shorten the code line")
                if field == "studio" and key not in ("label", "description", "display"):
                    continue
                if key not in COPY and not (field == "points" and key in ("x", "y")):
                    continue
                unit = card.get("unit", "") if key in ("before", "after", "value", "points") else ""
                if kind in MAP_KINDS and key == "value" and _number(item):
                    # A numeric JSON value is a single assertion, including exponent notation.
                    self.verify(where, text, Mention(0, len(text), Metric.of(item, unit), False, False, False))
                    continue
                strict = kind in MAP_KINDS and key in ("label", "callout", "title", "source", "unit")
                for mention in mentions(text, unit, strict_digits=strict):
                    self.verify(where, text, mention, _text(card.get("caveat")),
                                chart=(kind in DATAVIZ_KINDS or kind in MAP_KINDS) and key in ("voice", "say"))

        return self.duration(path, card, pace, native)

    def duration(self, path, card, pace, native):
        kind = card["type"]
        low, high = TEMPLATES[kind]["seconds"]
        if self.documentary and kind == "stamp":
            high = max(high, documentary.SHEET_HOLD)
        limit = high + VOICE_GRACE
        if kind in WELCH_KINDS:
            limit = high
        elif native:
            limit = MAX_VOICED_SECONDS - SNAP
        cover = kind == "hook" and "proves" in card
        if cover:
            low = high = limit = MAX_COVER_SECONDS
        duration = 0
        for field in ("voice", "say"):
            if field not in card:
                continue
            line = card[field]
            if not _text(line):
                self.error("E0105", f"{path}.{field}", "expected narration text", "omit it for a silent hold")
                continue
            speech = spoken_seconds(line, pace)
            duration = max(low, grid_seconds(speech))
            if cover:
                duration = MAX_COVER_SECONDS
                if speech > limit:
                    self.error("E0202", f"{path}.{field}", "proof narration exceeds three seconds",
                               "shorten the opening line or move it to the first demonstration")
            elif self.documentary:
                duration = max(low, documentary.narration_seconds(kind, speech, kinetic=bool(card.get("motion") or card.get("plate") == "clip")))
            elif speech > limit:
                cap = math.floor(limit * pace / 60)
                self.error("E0202", f"{path}.{field}", f"about {speech:.1f}s exceeds {limit:g}s",
                           f"cut the narration to {cap} words or fewer")
        if "seconds" in card:
            seconds = card["seconds"]
            limit = limit if duration else high
            if not _number(seconds) or not low <= seconds <= limit:
                self.error("E0202", path + ".seconds", f"outside the {kind} budget", f"use {low:g} to {limit:g} seconds")
            else:
                duration = seconds
        elif not duration:
            self.error("E0104", path + ".voice", "card has no timing", "supply narration or a silent hold in seconds")
        return duration

    def run(self, deck, evidence):
        if not isinstance(deck, dict) or not isinstance(deck.get("cards"), list) or not deck["cards"]:
            self.error("E0105", "cards", "expected a nonempty array", "supply a JSON object with cards")
            return
        if "music" in deck:
            self.error("E0105", "music", "unsupported deck property", "remove music and score the exported film externally")
        self.documentary = deck.get("style") == documentary.STYLE
        cards = deck["cards"]
        self.card_count = len(cards)
        for key, choices in (("aspect", ASPECT_DIMS), ("style", STYLES)):
            if key in deck and (not _text(deck[key]) or deck[key] not in choices):
                self.error("E0105", key, f"invalid {key}", "choose one of " + ", ".join(choices))
        if "title" in deck and not isinstance(deck["title"], str):
            self.error("E0105", "title", "expected text", "supply a title string")
        self.media(deck)
        for path, key, item in _leaves(deck):
            if not isinstance(item, str):
                continue
            if (path.startswith("cards[") or path == "title") and PLACEHOLDER.search(item):
                self.error("E0105", path, "unresolved placeholder in JSON",
                           "use literal values validated against evidence, "
                           "since {m.field} interpolation works only in .pulse files")
            if EM_DASH in item:
                self.error("E0001", path, "banned em dash", "use a comma or two sentences")
            if BANNED_CYAN in item.lower() or CYAN.search(item) or (item.lower() in ("cyan", "aqua") and key == "color"):
                self.error("E0001", path, "banned pure cyan", "use a theme palette color")
        if isinstance(evidence, (str, Path)):
            evidence = [evidence]
        for i, file in enumerate(evidence):
            self.attachment(f"--evidence[{i}]", str(file))
        self.bindings(deck, cards)
        if _text(deck.get("title")):
            for mention in mentions(deck["title"]):
                self.verify("title", deck["title"], mention)
        voice = deck.get("voice", {})
        if not isinstance(voice, dict) or ("name" in voice and not _text(voice["name"])):
            self.error("E0105", "voice", "invalid voice configuration", 'use {"name":"studio-narrator","tempo":1}')
            voice = {}
        if voice.get("name", "").strip().lower() in RETIRED_VOICES:
            self.error("E0105", "voice.name", "retired voice", VOICE_MIGRATION)
        tempo = voice.get("tempo", PACE_TEMPO)
        if not _number(tempo) or not 0 < tempo <= 10:
            self.error("E0203", "voice.tempo", "expected a tempo above 0 and at most 10", "use e.g. 1.75")
            tempo = PACE_TEMPO
        native = voice.get("name", "").lower() in NATIVE_VOICES and tempo == 1
        pace = SPEECH_WPM_PER_TEMPO if native else max(1, round(PACE_WPM * tempo / PACE_TEMPO))
        seconds = sum(self.card(i, card, pace, native) for i, card in enumerate(cards))
        budget = json_budget(deck)
        if budget is None:
            self.error("E0204", "budget", "invalid time budget", "use a maximum in seconds or [minimum, maximum]")
        elif not budget[0] <= round(seconds, 6) <= budget[1]:
            self.error("E0204", "budget", f"estimated {seconds:.1f}s outside {budget[0]:g} to {budget[1]:g}s",
                       "adjust the holds or narration length")


def json_budget(deck: dict) -> tuple[float, float] | None:
    """The same inclusive limits govern the estimate and the rendered frame count."""
    budget = deck.get("budget", DEFAULT_BUDGET[1])
    if _number(budget):
        budget = [0, budget]
    if (isinstance(budget, list) and len(budget) == 2 and all(map(_number, budget))
            and 0 <= budget[0] <= budget[1]):
        return budget[0], budget[1]
    return None


def check_json(deck: dict, base: Path = Path("."), *, evidence: Iterable[str | Path] = ()) -> list[JsonDiagnostic]:
    """Return all static errors. Resolve attachments relative to the deck directory."""
    checker = _Checker(Path(base))
    checker.run(documentary.json_defaults(deck), evidence)
    return checker.errors


def load_checked_json(path: str | Path, *, style: str | None = None, evidence: Iterable[str | Path] = ()) -> tuple[dict | None, list[JsonDiagnostic]]:
    """Read once so the renderer consumes exactly the deck that passed preflight."""
    path = Path(path)
    try:
        deck = documentary.json_defaults(json.loads(path.read_text()), style)
    except (OSError, ValueError) as exc:
        return None, [JsonDiagnostic("E0002", str(path), str(exc), "supply a readable JSON deck")]
    checker = _Checker(path.parent)
    checker.run(deck, evidence)
    return (None if checker.errors else deck), checker.errors


def check_json_file(path: str | Path, *, evidence: Iterable[str | Path] = ()) -> list[JsonDiagnostic]:
    return load_checked_json(path, evidence=evidence)[1]
