"""Static pre-render craft checks that catch video-eval failures before rendering."""
from __future__ import annotations

import re
from typing import Mapping

from .diagnostics import Diagnostic, Span
from .poster import subtitle
from .geometry import ASPECT_DIMS, margin_violations, safe_box, safe_margins
from .ir import ASPECTS, DATAVIZ_KINDS, DEMO_KINDS, MAX_HOLD_SECONDS, SVG_KINDS, WELCH_KINDS, DeckIR

# Default Swiss-editorial palette shared across Beat v1.1 data-viz & cards.
PALETTE = {
    "paper": "#f2f0ea",
    "ink": "#1d1d1b",
    "grey": "#57554e",
    "mute": "#c9c6bc",
    "rule": "#d6d2c7",
    "accent": "#e5431f",
    "accent_dark": "#b83113",
    "flag": "#ffd21f",
    "ok": "#1f8f55",
    "warn": "#b97700",
    "white": "#ffffff",
}

BANNED_CYAN = "#00" + "ffff"
HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
MIN_CONTRAST_RATIO = 3.0
MIN_BODY_CONTRAST = 4.5
MIN_FONT_FLOOR_PX = 20.0
MAX_CHANGES_PER_10S = 30.0


def _channel_linear(byte: int) -> float:
    x = byte / 255.0
    return x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4


def relative_luminance(hex_color: str) -> float:
    """Compute WCAG 2.1 relative luminance matching video-eval's contrast metric."""
    cleaned = hex_color.strip().lower()
    if not HEX_RE.match(cleaned):
        raise ValueError(f"expected #rrggbb hex color, got {hex_color!r}")
    r = _channel_linear(int(cleaned[1:3], 16))
    g = _channel_linear(int(cleaned[3:5], 16))
    b = _channel_linear(int(cleaned[5:7], 16))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(fg: str, bg: str) -> float:
    """Return WCAG contrast ratio (>= 1.0) between two #rrggbb hex colors."""
    l1 = relative_luminance(fg)
    l2 = relative_luminance(bg)
    hi, lo = (l1, l2) if l1 >= l2 else (l2, l1)
    return (hi + 0.05) / (lo + 0.05)


def check_palette_contrast(palette: Mapping[str, str], span: Span) -> list[Diagnostic]:
    """Verify palette has zero banned cyan and passes video-eval + WCAG legibility floors."""
    diags: list[Diagnostic] = []
    for name, color in palette.items():
        if color.strip().lower() == BANNED_CYAN:
            diags.append(Diagnostic(
                "E0604",
                f"palette color `{name}` uses banned {BANNED_CYAN}",
                span,
                "Color<NoBannedCyan>",
                "replace with a Swiss-editorial palette color",
            ))
    pairs = (
        ("ink", "paper", MIN_BODY_CONTRAST),
        ("grey", "paper", MIN_BODY_CONTRAST),
        ("paper", "ink", MIN_BODY_CONTRAST),
        ("ink", "flag", MIN_BODY_CONTRAST),
        ("accent", "paper", MIN_CONTRAST_RATIO),
        ("ok", "paper", MIN_CONTRAST_RATIO),
        ("accent_dark", "paper", MIN_BODY_CONTRAST),
        ("ink", "surface", MIN_BODY_CONTRAST),
        ("grey", "surface", MIN_BODY_CONTRAST),
        ("accent_dark", "surface", MIN_BODY_CONTRAST),
        ("accent", "surface", MIN_CONTRAST_RATIO),
        ("flag", "ink", MIN_BODY_CONTRAST),
    )
    if "surface" not in palette:
        pairs = (*pairs, ("ink", "accent", MIN_CONTRAST_RATIO))
    for fg_key, bg_key, floor in pairs:
        if fg_key in palette and bg_key in palette:
            try:
                ratio = contrast_ratio(palette[fg_key], palette[bg_key])
            except ValueError:
                continue
            if ratio < floor:
                diags.append(Diagnostic(
                    "E0604",
                    f"low contrast {ratio:.2f}:1 between `{fg_key}` ({palette[fg_key]}) and `{bg_key}` ({palette[bg_key]})",
                    span,
                    f"Contrast >= {floor:.1f}:1",
                    "darken foreground or lighten background to prevent video-eval contrast deductions",
                ))
    return diags


def estimate_min_font_px(card: dict, aspect: str, profile: str = "v11") -> float:
    """Estimate the smallest rendered label font size (px) for a data-viz card at `aspect`."""
    kind = card.get("type")
    if kind not in DATAVIZ_KINDS:
        return 32.0
    _, _, sw, sh = safe_box(aspect, profile)
    if kind == "bar_compare":
        rows = card.get("rows", [])
        if not rows:
            return 32.0
        longest = max(len(r["label"]) for r in rows)
        label_col_w = sw * (0.28 if aspect != "16:9" else 0.24)
        by_width = label_col_w / max(1, longest * 0.56)
        by_height = (sh * 0.56) / max(1, len(rows)) * 0.42
        return round(min(36.0, by_width, by_height), 1)
    if kind == "pareto_scatter":
        pts = card.get("points", [])
        if not pts:
            return 28.0
        longest = max(len(p["label"]) for p in pts)
        return round(min(28.0, (sw * 0.34) / max(1, longest * 0.54)), 1)
    if kind == "spark_trend":
        pts = card.get("points", [])
        if not pts:
            return 28.0
        longest = max(len(p["label"]) for p in pts)
        slot_w = (sw * 0.86) / max(1, len(pts))
        return round(min(28.0, slot_w / max(1, longest * 0.55)), 1)
    if kind == "waterfall_delta":
        bars = 2 + len(card.get("steps", []))
        labels = [card.get("base", {}).get("label", ""), card.get("total", {}).get("label", "")]
        labels += [st["label"] for st in card.get("steps", [])]
        longest = max((len(x) for x in labels), default=4)
        slot_w = (sw * 0.90) / max(1, bars)
        return round(min(28.0, slot_w / max(1, longest * 0.52)), 1)
    if kind == "matrix_heatmap":
        cols = card.get("cols", [])
        rows = card.get("rows", [])
        if not cols or not rows:
            return 28.0
        col_w = (sw * 0.72) / max(1, len(cols))
        longest_col = max(len(c) for c in cols)
        longest_row = max(len(r["label"]) for r in rows)
        by_col = col_w / max(1, longest_col * 0.56)
        by_row = (sw * 0.26) / max(1, longest_row * 0.56)
        return round(min(30.0, by_col, by_row), 1)
    return 28.0


# Only warn about terms with a concrete, actionable plain-language gloss.
ML_GLOSSES = {
    "BPC": ("bits per character", "how many bits it takes to store each letter"),
    "LoRA": ("small set of weights", "teach a model by changing a small set of weights"),
    "quantization": ("fewer bits", "store each number in fewer bits"),
    "ternary": ("three values", "each weight can take just three values"),
    "embedding": ("list of numbers", "a list of numbers that represents meaning"),
    "inference": ("makes a prediction", "the model makes a prediction"),
}


def jargon_hints(deck: DeckIR) -> list[Diagnostic]:
    lines = [" ".join([beat.say or "", *(str(beat.card.get(k, "")) for k in ("title", "text", "headline", "sub"))])
             for beat in deck.beats]
    seen, hints = set(), []
    for i, line in enumerate(lines):
        nearby = " ".join(lines[max(0, i-1):i+2]).lower().replace("*", "")
        for term, (phrase, example) in ML_GLOSSES.items():
            if term in seen or not re.search(rf"\b{term}\b", line, re.I):
                continue
            seen.add(term)
            if phrase in nearby or example in nearby or f"{term.lower()} means " in nearby or re.search(r"\b(?:that means|in plain english|in other words|which means)\b", nearby):
                continue
            hints.append(Diagnostic("W_JARGON", f"consider explaining {term} on first use",
                                    deck.beats[i].span, "technical vocabulary",
                                    f"keep the term and add a nearby explanation, e.g. “{example}”", severity="warning"))
    return hints


def check_deck_craft(
    deck: DeckIR,
    *,
    profile: str = "v11",
    palette: Mapping[str, str] | None = None,
    aspects: tuple[str, ...] = ASPECTS,
    swiss: bool = True,
    measured_pacing: bool = False,
) -> list[Diagnostic]:
    """Run static pre-render checks mirroring video-eval: holds, cadence, margins, contrast, font floor."""
    diags: list[Diagnostic] = []
    if not deck.beats:
        return diags
    anchor = deck.beats[0].span
    diags.extend(jargon_hints(deck))
    opening = deck.beats[0]
    if opening.kind == "hook" and "proves" not in opening.card and not subtitle(dict(opening.card, voice=opening.say), deck.title):
        diags.append(Diagnostic("W0610", "the opening needs a distinct one-line description", anchor,
                                "poster preview", 'add description "What the viewer will learn" to the hook',
                                severity="warning"))

    # 1. Static hold & dead-zone ceiling (mirrors video-eval holds > 3.5s)
    for beat in deck.beats:
        if "proves" in beat.card or (measured_pacing and beat.say):
            continue
        # A locked bar shot settles after its initial rise. Other studio shots
        # also have continuous voxel lighting, packets or moving spotlights.
        locked_bars = (beat.kind == "bar_risers" and beat.card.get("studio", {}).get("camera")
                       == {"zoom": 1, "yaw": 0, "pitch": 0})
        if (beat.kind not in WELCH_KINDS or locked_bars) and beat.seconds > MAX_HOLD_SECONDS + 1e-6:
            diags.append(Diagnostic(
                "E0601",
                f"beat `{beat.kind}` runs {beat.seconds:.1f}s, exceeding {MAX_HOLD_SECONDS:g}s static hold ceiling",
                beat.span,
                f"Beat<Sec <= {MAX_HOLD_SECONDS:g}s>",
                "shorten the spoken line or split into two beats to avoid video-eval hold deductions",
            ))

    # Text-only changes on the same plate or sparse paper layout can fall
    # below video-eval's 0.035 onset threshold over its 200 ms window.
    start = 0.0
    previous = None
    digests = {e.path: e.sha256 for e in deck.evidence.values()}
    for beat in deck.beats:
        if "proves" in beat.card:
            start, previous = beat.start + beat.seconds, None
            continue
        if beat.card.get("plate") or (beat.kind == "proof" and not swiss):
            # A crop reframes the whole plate. A loupe alone leaves most of the frame as it was.
            surface = (digests.get(beat.card.get("media"), beat.card.get("media")), tuple(beat.card.get("crop", ())))
        elif beat.kind in WELCH_KINDS:
            # A dolly, a stream or a rise is time-varying across this shot.
            start = beat.start
            previous = beat.kind
            continue
        elif beat.kind in DEMO_KINDS:
            # Each demo beat moves the camera, the page or an annotation, but one that does nothing is still a hold.
            surface = (beat.kind, beat.index if beat.card["demo"]["actions"] else "still")
        elif beat.card.get("surface"):
            surface = beat.card["surface"]
        elif swiss and beat.kind == "stamp":
            surface = "ink"
        elif beat.kind in SVG_KINDS or beat.kind in {"flag", "stamp"}:
            surface = beat.kind
        elif swiss:
            # The Swiss fallback for legacy proof/flow/code is a paper title.
            # A new title alone does not reliably register as a scene change.
            surface = "paper"
        else:
            surface = beat.kind
        if surface != previous:
            start = beat.start
        end = beat.start + beat.seconds
        if round(end - start, 3) > 6 and round(beat.start - start, 3) <= 6:
            diags.append(Diagnostic(
                "W0606", f"video-eval cadence risk at {start:.1f}s to {end:.1f}s",
                beat.span, "Over 6s without a clear visual change",
                "switch to a different plate or contrasting layout before the six-second mark",
                severity="warning",
            ))
        previous = surface

    # 2. Cadence / flicker ceiling (mirrors video-eval changes_per_10s <= 30)
    if deck.seconds >= 2.0:
        est_changes = len(deck.beats) * 1.4
        rate = est_changes * 10.0 / deck.seconds
        if rate > MAX_CHANGES_PER_10S:
            diags.append(Diagnostic(
                "W0602",
                f"estimated cadence {rate:.1f} changes/10s risks flicker ceiling ({MAX_CHANGES_PER_10S:g}/10s)",
                anchor,
                "Cadence <= 30/10s",
                "lengthen short beats slightly or reduce cut density",
                severity="warning",
            ))

    # 3. Safe-margin check for layout profile across target aspects
    for aspect in aspects:
        if aspect not in ASPECT_DIMS:
            continue
        margins = safe_margins(aspect, profile)
        bad_edges = margin_violations(aspect, margins)
        if bad_edges:
            diags.append(Diagnostic(
                "E0603",
                f"layout profile `{profile}` breaches video-eval {aspect} safe margins on {', '.join(bad_edges)}",
                anchor,
                f"SafeMargins<{aspect}>",
                "switch to layout profile `v11` (portrait top >= 10%, bottom >= 16%, sides >= 4%)",
            ))

    # 4. Contrast & banned-cyan check on active palette
    diags.extend(check_palette_contrast(palette or PALETTE, anchor))

    # 5. Phone-first font-floor check on data-viz primitives across all target aspects
    for beat in deck.beats:
        if beat.kind not in DATAVIZ_KINDS:
            continue
        for aspect in aspects:
            min_px = estimate_min_font_px(beat.card, aspect, profile)
            if min_px < MIN_FONT_FLOOR_PX:
                diags.append(Diagnostic(
                    "E0605",
                    f"`{beat.kind}` label font drops to ~{min_px:.0f}px on {aspect}, below {MIN_FONT_FLOOR_PX:.0f}px floor",
                    beat.span,
                    f"FontFloor >= {MIN_FONT_FLOOR_PX:.0f}px",
                    "shorten row, column or point labels so phone viewers can read every value",
                ))
                break

    return diags
