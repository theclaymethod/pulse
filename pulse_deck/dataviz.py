"""Aspect-independent Swiss-editorial data-viz SVG builders and 60fps Pulse v1 video renderer."""
from __future__ import annotations

import base64
import hashlib
import html
import json
import math
import os
import random
import re
import shutil
import socket
import struct
import subprocess
import tempfile
import time
import wave
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from pathlib import Path

from . import documentary
from .audio import (
    SR,
    master_narration,
    loudness as _loudness,
    normalize as _normalize,
    synth_voices as _audio_synth_voices,
)
from .craft_checks import PALETTE, contrast_ratio
from .demo import HEADER, SIDE_ROOM, TITLE_PX, compile_shot, group_shots
from .demo_capture import WEBGL_AUDIT
from .dialogue import HOST_BADGE_STYLES, host_display_name
from .educational_svg import render_education
from .geometry import ASPECT_DIMS, safe_box, safe_margins
from .ir import DATAVIZ_KINDS, DEMO_KINDS, EDUCATION_KINDS, MAP_KINDS, WELCH_KINDS, check_runtime, swiss_beat_seconds, swiss_minimum
from .poster import COVER_CSS, MAX_COVER_SECONDS, PROOF_CAPTION_H, cover_html, inspect_frame
from .kinetic import CURVES, EXIT_BEZIER, bind_motion
from .motion import (
    KINETIC_EASE,
    MOTION_SEEK_JS,
    OUT_EASE,
    SPRING_BAR_EASE,
    SPRING_POP_EASE,
    anim_num_attrs,
    animated_num_span,
    build_xfade_filter,
)
from .plates import BLEED_ASPECTS, HEAD_CLEAR, MEDIA_INSET, plate_filter, plate_rect
from .motifs import Motif, motif_for
from .motifs.base import Plot, Stage, percent, signed
from .motifs.layout import Box, nice_step, place_label
from .map_svg import render_map_svg
from .styles import STYLES

FPS = 60
GRID = 6
LEAD = 0.08
CHROME_CANDIDATES = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "google-chrome",
    "chromium",
)
EXPLAINER_CARDS_HOME = Path.home() / "dev/explainer-cards"
VOICE_CACHE = Path.home() / ".cache/fast-explainer/voice"
SPRING_EASE = SPRING_POP_EASE


def esc(text) -> str:
    return html.escape(str(text))


def rich(text: str) -> str:
    return re.sub(r"\*(.+?)\*", r"<span class='hl'>\1</span>", esc(text))


def fmt_num(value: float, unit: str = "") -> str:
    rounded = round(float(value), 2)
    text = str(int(rounded)) if rounded == int(rounded) else f"{rounded:.2f}".rstrip("0")
    if unit and unit not in ("%", "x", "X"):
        return f"{text} {unit}"
    return f"{text}{unit}"


def fmt_signed(value: float, unit: str = "") -> str:
    prefix = "+" if value > 0 else ""
    return prefix + fmt_num(value, unit)


def _anim(name: str, dur: float, delay: float = 0.0, ease: str = OUT_EASE) -> str:
    return f"animation:{name} {dur:.3f}s {ease} {delay:.3f}s both;"


def _delta_pill_text(delta: dict) -> str:
    pct = delta.get("pct", 0.0)
    sign = "+" if pct > 0 else ""
    label = delta.get("label", "")
    pct_str = f"{sign}{pct:.1f}%".replace(".0%", "%")
    return f"{pct_str} · {label}" if label else pct_str


def _choose_ink(bg_hex: str, palette=PALETTE) -> str:
    """Pick dark or light ink with higher WCAG contrast on `bg_hex`."""
    ink = max((palette["ink"], palette["paper"]), key=lambda c: contrast_ratio(c, bg_hex))
    if contrast_ratio(ink, bg_hex) >= 4.5:
        return ink
    return max(("#000000", "#ffffff"), key=lambda c: contrast_ratio(c, bg_hex))


def _interp_hex(c1: str, c2: str, t: float) -> str:
    t = max(0.0, min(1.0, t))
    r1, g1, b1 = int(c1[1:3], 16), int(c1[3:5], 16), int(c1[5:7], 16)
    r2, g2, b2 = int(c2[1:3], 16), int(c2[3:5], 16), int(c2[5:7], 16)
    r = round(r1 + (r2 - r1) * t)
    g = round(g1 + (g2 - g1) * t)
    b = round(b1 + (b2 - b1) * t)
    return f"#{r:02x}{g:02x}{b:02x}"


def _chart_open(width: int, height: int, motif: Motif) -> str:
    cls = f" class='pulse-{motif.name}'" if motif.illustrated else ""
    return (f"<svg xmlns='http://www.w3.org/2000/svg'{cls} viewBox='0 0 {width} {height}' "
            f"width='100%' height='100%'>{motif.svg_css()}")


def _ticks(lo: float, hi: float, motif: Motif) -> list[float]:
    """Illustrated charts carry large labels, so they use fewer, rounder ticks."""
    if not motif.illustrated:
        return [lo + (hi - lo) * k / 4 for k in range(5)]
    step = nice_step(hi - lo)
    first = math.ceil(lo / step - 1e-9)
    return [round(k * step, 9) for k in range(first, math.floor(hi / step + 1e-9) + 1)]


# ---------------------------------------------------------------------------
# Pure Swiss-Editorial SVG Builders (shared by 1:1, 9:16, 16:9, Essay & Sheet)
# ---------------------------------------------------------------------------

def render_bar_compare_svg(card: dict, width: int, height: int, animate: bool = True, *, palette=PALETTE, style=None) -> str:
    motif = motif_for(style)
    rows = card.get("rows", [])
    unit = card.get("unit", "")
    winner_mode = card.get("winner", "max")
    vals = [float(r["value"]) for r in rows] or [1.0]
    bounds = card.get("bounds")
    lo = float(bounds[0]) if bounds else 0.0
    hi = float(bounds[1]) if bounds else max(max(vals) * 1.12, 1.0)
    span = max(hi - lo, 1e-6)
    best_val = (min if winner_mode == "min" else max)(vals)

    pad_l = round(width * (0.27 if width >= height else 0.30))
    pad_r = round(width * 0.16)
    pad_t = round(height * 0.06)
    pad_b = round(height * 0.14)
    pad_l, pad_r, pad_t, pad_b = motif.pads("bar_compare", width, height, (pad_l, pad_r, pad_t, pad_b))
    plot_w = max(120, width - pad_l - pad_r)
    plot_h = max(120, height - pad_t - pad_b)
    n = max(1, len(rows))
    row_step = plot_h / n
    bar_h = min(row_step * 0.56, 76 if width >= 1200 else 68)
    label_fs = max(24, min(36, round(min(bar_h * 0.58, pad_l * 0.135))))
    val_fs = max(24, min(36, round(label_fs * 1.02)))
    tick_fs = max(18, min(24, round(label_fs * 0.68)))

    if motif.illustrated:
        bar_h = min(row_step * 0.6, 104)
        longest = max((len(str(row["label"])) for row in rows), default=1)
        label_fs = max(24, min(44, round(min(bar_h * 0.58, (pad_l - 26) / (longest * motif.em)))))
        val_fs = max(28, min(42, round(bar_h * 0.52)))
        tick_fs = 26
        widest = max(len(fmt_num(v, unit)) for v in vals) * val_fs * motif.em + 40
        plot_w = max(120, min(plot_w, width - pad_l - widest))

    ticks = _ticks(lo, hi, motif)
    parts = [_chart_open(width, height, motif)]
    # Reference gridlines & verified bounds ticks
    for idx, tick_val in enumerate(ticks):
        gx = pad_l + (tick_val - lo) / span * plot_w
        dash = "" if idx == 0 else " stroke-dasharray='5 6'"
        stroke = palette["ink"] if idx == 0 and not motif.illustrated else palette["rule"]
        sw = 2.5 if idx == 0 else 1.5
        g_style = _anim("fadeIn", 0.28, idx * 0.04) if animate else ""
        parts.append(f"<line class='guide' x1='{gx:.1f}' y1='{pad_t}' x2='{gx:.1f}' y2='{pad_t + plot_h}' stroke='{stroke}' stroke-width='{sw}'{dash} style='{g_style}'/>")
        parts.append(
            f"<text x='{gx:.1f}' y='{pad_t + plot_h + tick_fs + (34 if motif.illustrated else 12):.1f}' text-anchor='middle' "
            f"font-family='Geist Mono,Menlo,monospace' font-size='{tick_fs}' fill='{palette['grey']}' style='{g_style}'>{esc(fmt_num(tick_val, unit if idx == len(ticks) - 1 else ''))}</text>"
        )

    parts.append(motif.axes(pad_l, pad_t, plot_w, plot_h, xticks=[pad_l + (v - lo) / span * plot_w for v in ticks]))
    tips: list[tuple[float, float]] = []
    taken: list[Box] = []
    values: list[str] = []
    halo = f"stroke='{palette['paper']}' stroke-width='12' stroke-linejoin='round' paint-order='stroke' " if motif.illustrated else ""
    for i, row in enumerate(rows):
        cy = pad_t + (i + 0.5) * row_step
        by = cy - bar_h / 2
        val = float(row["value"])
        frac = max(0.02, min(1.0, (val - lo) / span))
        bw = frac * plot_w
        won = abs(val - best_val) < 1e-9
        fill = palette["accent"] if won else palette.get("bar", "#8f8c82")
        ink = palette["ink"] if won else palette["grey"]
        fw = "700" if won else "500"
        delay = 0.07 + i * 0.07
        bar_style = f"transform-origin:{pad_l}px {cy:.1f}px;{_anim('growX', 0.46, delay, SPRING_BAR_EASE)}" if animate else ""
        val_style = _anim("slideNumIn", 0.24, delay + 0.14, KINETIC_EASE) if animate else ""
        val_text = fmt_num(val, unit)
        val_num_attrs = anim_num_attrs(val_text, start=lo, dur=0.46, delay=delay) if animate else ""
        parts.append(f"<rect class='plot' x='{pad_l}' y='{by:.1f}' width='{plot_w:.1f}' height='{bar_h:.1f}' fill='{palette.get('surface', '#e5e2d9')}'/>")
        if won and animate:
            parts.append(
                f"<circle cx='{pad_l + bw:.1f}' cy='{cy:.1f}' r='14' fill='{palette['accent']}' opacity='0.26' "
                f"data-pulse-ring='1' data-base-r='11' data-pulse-hz='1.2'/>"
            )
        parts.append(motif.bar(pad_l, by, bw, bar_h, fill, f' style="{bar_style}"', data=True))
        parts.append(
            f"<text x='{pad_l - 18}' y='{cy + label_fs * 0.34:.1f}' text-anchor='end' "
            f"font-size='{label_fs}' font-weight='{fw}' fill='{ink}'>{esc(row['label'])}</text>"
        )
        val_x = pad_l + bw + (30 if motif.illustrated else 16)
        tips.append((pad_l + bw, cy))
        taken += [(0, by, pad_l + bw, by + bar_h), (val_x, by, val_x + len(val_text) * val_fs * motif.em, by + bar_h)]
        (values if motif.illustrated else parts).append(
            f"<text class='val' x='{val_x:.1f}' y='{cy + val_fs * 0.34:.1f}' text-anchor='start' "
            f"font-family='Geist Mono,Menlo,monospace' font-size='{val_fs}' font-weight='700' fill='{ink}' {halo}"
            f"style='font-variant-numeric:tabular-nums;{val_style}'{val_num_attrs}>"
            f"{esc(val_text)}</text>"
        )
        if won and "surface" not in palette:
            tag_w = 72
            tag_h = 26
            tx = max(pad_l + 10, pad_l + bw - tag_w - 10)
            if bw >= tag_w + 22:
                parts.append(
                    f"<g style='{val_style}'><rect x='{tx:.1f}' y='{cy - tag_h / 2:.1f}' width='{tag_w}' height='{tag_h}' fill='{palette['ink']}'/>"
                    f"<text x='{tx + tag_w / 2:.1f}' y='{cy + 7:.1f}' text-anchor='middle' font-family='Geist Mono,Menlo,monospace' "
                    f"font-size='16' font-weight='700' letter-spacing='1' fill='{palette['paper']}'>BEST</text></g>"
                )
    if motif.explains("bar_compare", card) and len(rows) > 1:
        order = sorted(range(n), key=lambda i: vals[i], reverse=winner_mode != "min")
        first, second = order[:2]
        margin = fmt_num(abs(vals[first] - vals[second]), unit)
        note = f"{margin} ahead of {rows[second]['label']}" if vals[first] != vals[second] else ""
        parts.append(motif.annotate(Plot(
            "bar_compare", card, (pad_l, pad_t, pad_l + plot_w, pad_t + plot_h), (width, height),
            focus=tips[first], focus_value=fmt_num(vals[first], unit), base=tips[second], base_value=fmt_num(vals[second], unit),
            note=note, difference=margin if note else "", taken=taken, animate=animate)))
    parts += values
    parts.append("</svg>")
    return "".join(parts)


def render_pareto_scatter_svg(card: dict, width: int, height: int, animate: bool = True, *, palette=PALETTE, style=None) -> str:
    motif = motif_for(style)
    x_axis = card.get("x_axis", {"label": "X", "bounds": [0, 100], "unit": ""})
    y_axis = card.get("y_axis", {"label": "Y", "bounds": [0, 100], "unit": ""})
    x_lo, x_hi = float(x_axis["bounds"][0]), float(x_axis["bounds"][1])
    y_lo, y_hi = float(y_axis["bounds"][0]), float(y_axis["bounds"][1])
    opt_x, opt_y = card.get("optimize", ["min", "max"])
    points = card.get("points", [])
    winner_idx = card.get("winner")

    pad_l = round(width * 0.14)
    pad_r = round(width * 0.08)
    pad_t = round(height * 0.08)
    pad_b = round(height * 0.18)
    plot_w = max(140, width - pad_l - pad_r)
    plot_h = max(140, height - pad_t - pad_b)
    tick_fs = max(18, min(24, round(min(width, height) * 0.032)))
    label_fs = max(22, min(28, round(min(width, height) * 0.036)))
    if motif.illustrated:
        tick_fs, label_fs = 28, 32

    def sx(x: float) -> float:
        return pad_l + ((x - x_lo) / max(x_hi - x_lo, 1e-6)) * plot_w

    def sy(y: float) -> float:
        return pad_t + plot_h - ((y - y_lo) / max(y_hi - y_lo, 1e-6)) * plot_h

    parts = [
        _chart_open(width, height, motif),
        "<defs><pattern id='domHatch' width='12' height='12' patternTransform='rotate(45 0 0)' patternUnits='userSpaceOnUse'>"
        f"<line x1='0' y1='0' x2='0' y2='12' stroke='{palette['ink']}' stroke-opacity='0.08' stroke-width='2'/>"
        "</pattern></defs>",
        f"<rect class='plot' x='{pad_l}' y='{pad_t}' width='{plot_w}' height='{plot_h}' fill='{palette.get('surface', '#faf8f3')}' stroke='{palette['rule']}' stroke-width='1.5'/>",
    ]

    # Gridlines & ticks
    for k in range(5):
        frac = k / 4.0
        gx = pad_l + frac * plot_w
        gy = pad_t + plot_h - frac * plot_h
        xv = x_lo + frac * (x_hi - x_lo)
        yv = y_lo + frac * (y_hi - y_lo)
        parts.append(f"<line x1='{gx:.1f}' y1='{pad_t}' x2='{gx:.1f}' y2='{pad_t + plot_h}' stroke='{palette['rule']}' stroke-width='1.2' stroke-dasharray='4 6'/>")
        parts.append(f"<line x1='{pad_l}' y1='{gy:.1f}' x2='{pad_l + plot_w}' y2='{gy:.1f}' stroke='{palette['rule']}' stroke-width='1.2' stroke-dasharray='4 6'/>")
        parts.append(
            f"<text x='{gx:.1f}' y='{pad_t + plot_h + tick_fs + (22 if motif.illustrated else 10):.1f}' text-anchor='middle' "
            f"font-family='Geist Mono,Menlo,monospace' font-size='{tick_fs}' fill='{palette['grey']}'>{esc(fmt_num(xv))}</text>"
        )
        parts.append(
            f"<text x='{pad_l - 14}' y='{gy + tick_fs * 0.34:.1f}' text-anchor='end' "
            f"font-family='Geist Mono,Menlo,monospace' font-size='{tick_fs}' fill='{palette['grey']}'>{esc(fmt_num(yv))}</text>"
        )

    # Sort frontier points along X to draw the Pareto curve and dominated region
    frontier_pts = sorted([p for p in points if p.get("frontier")], key=lambda p: p["x"])
    if len(frontier_pts) >= 2:
        worst_x = pad_l + plot_w if opt_x == "min" else pad_l
        worst_y = pad_t if opt_y == "min" else pad_t + plot_h
        poly_coords = [(sx(p["x"]), sy(p["y"])) for p in frontier_pts]
        # Close polygon toward the dominated corner
        if opt_x == "min" and opt_y == "min":
            dom_poly = [(sx(frontier_pts[0]["x"]), pad_t)] + poly_coords + [(pad_l + plot_w, sy(frontier_pts[-1]["y"])), (pad_l + plot_w, pad_t)]
        elif opt_x == "min" and opt_y == "max":
            dom_poly = [(sx(frontier_pts[0]["x"]), pad_t + plot_h)] + poly_coords + [(pad_l + plot_w, sy(frontier_pts[-1]["y"])), (pad_l + plot_w, pad_t + plot_h)]
        elif opt_x == "max" and opt_y == "max":
            dom_poly = [(pad_l, sy(frontier_pts[0]["y"]))] + poly_coords + [(sx(frontier_pts[-1]["x"]), pad_t + plot_h), (pad_l, pad_t + plot_h)]
        else:
            dom_poly = [(pad_l, sy(frontier_pts[0]["y"]))] + poly_coords + [(sx(frontier_pts[-1]["x"]), pad_t), (pad_l, pad_t)]
        pts_str = " ".join(f"{x:.1f},{y:.1f}" for x, y in dom_poly)
        dom_style = _anim("fadeIn", 0.55, 0.2) if animate else ""
        parts.append(f"<polygon points='{pts_str}' fill='url(#domHatch)' style='{dom_style}'/>")
        parts.append(f"<polygon points='{pts_str}' fill='{palette['ink']}' fill-opacity='0.045' style='{dom_style}'/>")
        # Label dominated region cleanly in the dominated corner
        dom_lx = worst_x + (-18 if worst_x > pad_l + plot_w * 0.5 else 18)
        dom_anchor = "end" if worst_x > pad_l + plot_w * 0.5 else "start"
        dom_ly = worst_y + (34 if worst_y < pad_t + plot_h * 0.5 else -18)
        parts.append(
            f"<text x='{dom_lx:.1f}' y='{dom_ly:.1f}' text-anchor='{dom_anchor}' font-family='Geist Mono,Menlo,monospace' "
            f"font-size='{max(15, tick_fs - 4)}' letter-spacing='1.5' fill='{palette['grey']}'>DOMINATED REGION</text>"
        )

        path_d = motif.trace(poly_coords)
        curve_style = f"stroke-dasharray:1;{_anim('drawPath', 0.60, 0.12)}" if animate else ""
        parts.append(f"<path d='{path_d}' pathLength='1' fill='none' stroke='{palette['accent']}' stroke-width='4.5' stroke-linecap='round' stroke-linejoin='round' style='{curve_style}'/>")

    # Axes lines & titles
    if motif.illustrated:
        parts.append(motif.axes(pad_l, pad_t, plot_w, plot_h, xticks=[pad_l + plot_w * k / 4 for k in range(5)], yticks=[pad_t + plot_h * k / 4 for k in range(5)]))
    else:
        parts.append(f"<line x1='{pad_l}' y1='{pad_t}' x2='{pad_l}' y2='{pad_t + plot_h}' stroke='{palette['ink']}' stroke-width='2.5'/>")
        parts.append(f"<line x1='{pad_l}' y1='{pad_t + plot_h}' x2='{pad_l + plot_w}' y2='{pad_t + plot_h}' stroke='{palette['ink']}' stroke-width='2.5'/>")
    parts.append(
        f"<text x='{pad_l + plot_w / 2:.1f}' y='{height - 14:.1f}' text-anchor='middle' "
        f"font-family='Geist Mono,Menlo,monospace' font-size='{tick_fs}' font-weight='700' fill='{palette['ink']}'>{esc(x_axis['label'].upper())}</text>"
    )
    parts.append(
        f"<text x='24' y='{pad_t + plot_h / 2:.1f}' text-anchor='middle' transform='rotate(-90 24 {pad_t + plot_h / 2:.1f})' "
        f"font-family='Geist Mono,Menlo,monospace' font-size='{tick_fs}' font-weight='700' fill='{palette['ink']}'>{esc(y_axis['label'].upper())}</text>"
    )

    # Points & smart labels
    for i, pt in enumerate(points):
        cx, cy = sx(pt["x"]), sy(pt["y"])
        is_win = (i == winner_idx) or (pt.get("role") == "winner")
        is_front = bool(pt.get("frontier"))
        delay = 0.22 + i * 0.08
        p_style = f"transform-origin:{cx:.1f}px {cy:.1f}px;{_anim('popIn', 0.34, delay, SPRING_EASE)}" if animate else ""
        if is_win:
            if animate:
                parts.append(
                    f"<circle cx='{cx:.1f}' cy='{cy:.1f}' r='26' fill='{palette['accent']}' opacity='0.28' "
                    f"data-pulse-ring='1' data-base-r='24' data-pulse-hz='1.15'/>"
                )
            parts.append(f"<circle cx='{cx:.1f}' cy='{cy:.1f}' r='22' fill='{palette['accent']}' fill-opacity='0.18' stroke='{palette['accent']}' stroke-width='3' style='{p_style}'/>")
            parts.append(f"<circle cx='{cx:.1f}' cy='{cy:.1f}' r='10' fill='{palette['accent']}' stroke='{palette['paper']}' stroke-width='3' style='{p_style}'/>")
        elif is_front:
            parts.append(f"<circle cx='{cx:.1f}' cy='{cy:.1f}' r='9' fill='{palette['paper']}' stroke='{palette['accent']}' stroke-width='4' style='{p_style}'/>")
        else:
            parts.append(f"<circle cx='{cx:.1f}' cy='{cy:.1f}' r='8' fill='{palette['grey']}' stroke='{palette['paper']}' stroke-width='2' style='{p_style}'/>")

        # Smart label placement clear of the rising/falling Pareto curve
        near_right = cx > pad_l + plot_w * 0.68
        near_top = cy < pad_t + plot_h * 0.22
        if is_front and not is_win:
            # Place frontier labels below-right (away from upward curve) when opt_y==max, else above-right
            lx = cx + 16 if not near_right else cx - 16
            ly = cy + (26 if opt_y == "max" else -18)
            anchor = "end" if near_right else "start"
        else:
            lx = cx - 16 if near_right else cx + 16
            ly = cy + (28 if near_top else -16)
            anchor = "end" if near_right else "start"
        if is_win:
            badge = pt["label"] if motif.illustrated else f"WINNER · {pt['label']}"
            bw = max(180, len(badge) * round(label_fs * 0.62) + 28)
            bh = label_fs + 16
            bx = max(pad_l + 8, min(pad_l + plot_w - bw - 8, (cx - bw - 22) if near_right else (cx + 24)))
            by = max(pad_t + 8, min(pad_t + plot_h - bh - 8, cy - bh / 2))
            b_style = _anim("fadeIn", 0.32, delay + 0.16) if animate else ""
            parts.append(
                f"<g style='{b_style}'><rect x='{bx:.1f}' y='{by:.1f}' width='{bw:.1f}' height='{bh:.1f}' fill='{palette['ink']}'/>"
                f"<text x='{bx + 14:.1f}' y='{by + label_fs + 2:.1f}' font-family='Geist Mono,Menlo,monospace' "
                f"font-size='{label_fs - 2}' font-weight='700' fill='{palette['paper']}'>{esc(badge)}</text></g>"
            )
        else:
            t_style = _anim("fadeIn", 0.28, delay + 0.1) if animate else ""
            parts.append(
                f"<text x='{lx:.1f}' y='{ly:.1f}' text-anchor='{anchor}' font-size='{label_fs}' "
                f"font-weight='{'700' if is_front else '500'}' fill='{palette['ink'] if is_front else palette['grey']}' style='{t_style}'>"
                f"{esc(pt['label'])}</text>"
            )

    parts.append("</svg>")
    return "".join(parts)


def _focus(points: list[dict], inflect: int) -> int:
    """The sample worth pointing at: the author's inflection, a record-setting last reading, or the peak."""
    values = [float(p["value"]) for p in points]
    if 0 <= inflect < len(points):
        return inflect
    if values and values[-1] in (max(values), min(values)):
        return len(values) - 1
    return values.index(max(values)) if values else 0


def render_spark_trend_svg(card: dict, width: int, height: int, animate: bool = True, *, palette=PALETTE, style=None) -> str:
    motif = motif_for(style)
    points = card.get("points", [])
    unit = card.get("unit", "")
    bounds = card.get("bounds")
    all_v = [float(p["value"]) for p in points]
    for p in points:
        if "lo" in p:
            all_v.extend([float(p["lo"]), float(p["hi"])])
    y_lo = float(bounds[0]) if bounds else min(all_v) * 0.9
    y_hi = float(bounds[1]) if bounds else max(all_v) * 1.1
    span = max(y_hi - y_lo, 1e-6)

    pad_l = round(width * 0.13)
    pad_r = round(width * 0.08)
    pad_t = round(height * 0.14)
    pad_b = round(height * 0.16)
    pad_l, pad_r, pad_t, pad_b = motif.pads("spark_trend", width, height, (pad_l, pad_r, pad_t, pad_b))
    plot_w = max(140, width - pad_l - pad_r)
    plot_h = max(140, height - pad_t - pad_b)
    tick_fs = max(18, min(24, round(min(width, height) * 0.032)))
    label_fs = max(22, min(28, round(min(width, height) * 0.036)))

    n = max(2, len(points))
    if motif.illustrated:
        tick_fs = 28
        longest = max((len(str(p["label"])) for p in points), default=1)
        label_fs = max(22, min(38, int(plot_w / (n - 1) * 0.86 / (longest * motif.em))))

    def sx(idx: int) -> float:
        return pad_l + (idx / (n - 1)) * plot_w

    def sy(v: float) -> float:
        return pad_t + plot_h - ((v - y_lo) / span) * plot_h

    parts = [
        _chart_open(width, height, motif),
        f"<rect class='plot' x='{pad_l}' y='{pad_t}' width='{plot_w}' height='{plot_h}' fill='{palette.get('surface', '#faf8f3')}' stroke='{palette['rule']}' stroke-width='1.5'/>",
    ]
    ticks = _ticks(y_lo, y_hi, motif)
    for k, yv in enumerate(ticks):
        gy = sy(yv)
        g_style = _anim("fadeIn", 0.28, k * 0.045) if animate else ""
        parts.append(f"<line class='guide' x1='{pad_l}' y1='{gy:.1f}' x2='{pad_l + plot_w}' y2='{gy:.1f}' stroke='{palette['rule']}' stroke-width='1.4' stroke-dasharray='4 6' style='{g_style}'/>")
        parts.append(
            f"<text x='{pad_l - 14}' y='{gy + tick_fs * 0.34:.1f}' text-anchor='end' "
            f"font-family='Geist Mono,Menlo,monospace' font-size='{tick_fs}' fill='{palette['grey']}' style='{g_style}'>{esc(fmt_num(yv))}</text>"
        )

    # Confidence band polygon if lo/hi exist
    if all("lo" in p and "hi" in p for p in points):
        upper = [(sx(i), sy(float(p["hi"]))) for i, p in enumerate(points)]
        lower = [(sx(i), sy(float(p["lo"]))) for i in range(len(points) - 1, -1, -1) for p in [points[i]]]
        band_pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in upper + lower)
        band_style = _anim("wipeClip", 0.60, 0.06) if animate else ""
        parts.append(f"<polygon points='{band_pts}' fill='{palette['accent']}' fill-opacity='0.14' style='{band_style}'/>")
        hi_path = motif.trace(upper)
        lo_path = motif.trace(lower[::-1])
        parts.append(f"<path d='{hi_path}' fill='none' stroke='{palette['accent']}' stroke-opacity='0.38' stroke-width='2' stroke-dasharray='5 5' style='{band_style}'/>")
        parts.append(f"<path d='{lo_path}' fill='none' stroke='{palette['accent']}' stroke-opacity='0.38' stroke-width='2' stroke-dasharray='5 5' style='{band_style}'/>")

    # Main trend polyline
    dots = [(sx(i), sy(float(p["value"]))) for i, p in enumerate(points)]
    line_d = motif.trace(dots)
    parts.append(motif.ribbon(dots, palette["accent"], pad_t + plot_h, animate))
    line_style = f"stroke-dasharray:1;{_anim('drawPath', 0.60, 0.06)}" if animate else ""
    parts.append(f"<path d='{line_d}' pathLength='1' fill='none' stroke='{palette['accent']}' stroke-width='{8 if motif.illustrated else 5.5}' stroke-linecap='round' stroke-linejoin='round' style='{line_style}'/>")

    trend = list(zip(dots, dots[1:]))
    if motif.illustrated:
        trend.append(((pad_l, 0), (pad_l, pad_t + plot_h)))  # Labels stay off the value axis.
    taken: list[Box] = [(x - 12, y - 12, x + 12, y + 12) for x, y in dots]

    # Inflection marker
    inflect = card.get("inflect")
    inf_idx = (inflect["index"] - 1) if inflect else -1
    if inflect and 0 <= inf_idx < len(points):
        ix = sx(inf_idx)
        iy = sy(float(points[inf_idx]["value"]))
        inf_style = _anim("fadeIn", 0.34, 0.45) if animate else ""
        parts.append(f"<line x1='{ix:.1f}' y1='{pad_t}' x2='{ix:.1f}' y2='{pad_t + plot_h}' stroke='{palette['ink']}' stroke-width='2.5' stroke-dasharray='6 5' style='{inf_style}'/>")
        tag_text = inflect["label"]
        tw = max(140, len(tag_text) * round(tick_fs * 0.64) + 28)
        th = tick_fs + 16
        tx = max(pad_l + 6, min(pad_l + plot_w - tw - 6, ix - tw / 2))
        ty = max(6, pad_t - th - 10)
        taken += [(tx - 8, ty, tx + tw + 8, ty + th + 6), (ix - 19, iy - 19, ix + 19, iy + 19)]
        trend.append(((ix, pad_t), (ix, pad_t + plot_h)))
        parts.append(
            f"<g style='{inf_style}'><rect x='{tx:.1f}' y='{ty:.1f}' width='{tw:.1f}' height='{th:.1f}' fill='{palette['ink']}'/>"
            f"<text x='{tx + tw / 2:.1f}' y='{ty + tick_fs + 3:.1f}' text-anchor='middle' font-family='Geist Mono,Menlo,monospace' "
            f"font-size='{tick_fs - 1}' font-weight='700' fill='{palette['flag']}'>{esc(tag_text)}</text></g>"
        )

    # Nodes, X labels, and endpoint values
    if motif.illustrated:
        parts.append(motif.axes(pad_l, pad_t, plot_w, plot_h, xticks=[x for x, _ in dots], yticks=[sy(v) for v in ticks]))
    else:
        parts.append(f"<line x1='{pad_l}' y1='{pad_t + plot_h}' x2='{pad_l + plot_w}' y2='{pad_t + plot_h}' stroke='{palette['ink']}' stroke-width='2.5'/>")
    focus = _focus(points, inf_idx)
    explained = motif.explains("spark_trend", card) and len(points) > 1
    focus_label = None
    values: list[str] = []
    for i, pt in enumerate(points):
        cx, cy = sx(i), sy(float(pt["value"]))
        delay = 0.14 + i * 0.09
        p_style = f"transform-origin:{cx:.1f}px {cy:.1f}px;{_anim('popIn', 0.3, delay, SPRING_EASE)}" if animate else ""
        is_key = i in (0, len(points) - 1, inf_idx)
        if i == inf_idx:
            parts.append(f"<circle cx='{cx:.1f}' cy='{cy:.1f}' r='17' fill='{palette['ink']}' fill-opacity='0.14' stroke='{palette['ink']}' stroke-width='3' style='{p_style}'/>")
        if animate and i == len(points) - 1:
            parts.append(
                f"<circle cx='{cx:.1f}' cy='{cy:.1f}' r='18' fill='{palette['accent']}' opacity='0.34' "
                f"data-pulse-ring='1' data-base-r='16' data-pulse-hz='1.25'/>"
            )
            parts.append(
                f"<circle cx='{cx:.1f}' cy='{cy:.1f}' r='28' fill='none' stroke='{palette['accent']}' "
                f"stroke-width='2.5' opacity='0.28' data-pulse-ring='1' data-base-r='22' data-pulse-hz='1.25'/>"
            )
        parts.append(f"<circle cx='{cx:.1f}' cy='{cy:.1f}' r='{'9' if is_key else '6.5'}' fill='{palette['accent'] if is_key else palette['paper']}' stroke='{palette['accent']}' stroke-width='3.5' style='{p_style}'/>")
        parts.append(
            f"<text x='{cx:.1f}' y='{pad_t + plot_h + label_fs + (30 if motif.illustrated else 12):.1f}' text-anchor='middle' "
            f"font-size='{label_fs if motif.illustrated else label_fs - 2}' font-weight='{'700' if is_key else '500'}' fill='{palette['ink'] if is_key else palette['grey']}'>{esc(pt['label'])}</text>"
        )
        if is_key and not (explained and motif.tabulates):
            shown = fmt_num(pt["value"], unit)
            val_fs = 40 if motif.illustrated else tick_fs + 1
            size = (len(shown) * val_fs * (motif.em if motif.illustrated else 0.61) + 8, val_fs * 1.1)
            box = place_label((cx, cy), size, 28 if motif.illustrated else 24 if i == inf_idx else 17,
                              (pad_l + (20 if motif.illustrated else 4), pad_t + 4, pad_l + plot_w + (14 if motif.brackets and explained and cy > pad_t + motif.bracket_top else pad_r - 4), pad_t + plot_h - 4), trend, taken)
            taken.append(box)
            if i == focus:
                focus_label = box
            t_style = _anim("fadeIn", 0.25, delay + 0.12) if animate else ""
            start_v = y_lo if i == 0 else float(points[0]["value"])
            v_attrs = anim_num_attrs(shown, start=start_v, dur=0.46, delay=delay) if animate else ""
            (values if motif.illustrated else parts).append(
                f"<text class='val' x='{(box[0] + box[2]) / 2:.1f}' y='{box[1] + val_fs * 0.9:.1f}' text-anchor='middle' "
                f"font-family='Geist Mono,Menlo,monospace' font-size='{val_fs}' font-weight='700' fill='{palette['ink']}' "
                f"stroke='{palette['paper'] if motif.illustrated else palette.get('surface', '#faf8f3')}' stroke-width='{12 if motif.illustrated else 5}' stroke-linejoin='round' paint-order='stroke' "
                f"style='font-variant-numeric:tabular-nums;{t_style}'{v_attrs}>"
                f"{esc(shown)}</text>"
            )

    if explained:
        # Measure from the first sample, or back from the last when the first is the story.
        origin = 0 if focus else len(points) - 1
        start, end = float(points[origin]["value"]), float(points[focus]["value"])
        difference = signed(end - start, fmt_num(abs(end - start), unit))
        moved = percent(start, end) or difference
        delta = card.get("delta")
        note = _delta_pill_text(delta) if delta else f"{moved} from {points[origin]['label']}" if start != end else ""
        parts.append(motif.annotate(Plot(
            "spark_trend", card, (pad_l, pad_t, pad_l + plot_w, pad_t + plot_h), (width, height),
            focus=dots[focus], focus_value=fmt_num(end, unit), base=dots[origin], base_value=fmt_num(start, unit),
            note=note, difference=difference if start != end else "", segments=trend, taken=taken,
            readings=[(x, str(p["label"]), fmt_num(p["value"])) for (x, _), p in zip(dots, points)], focus_label=focus_label, animate=animate)))
    parts += values
    parts.append("</svg>")
    return "".join(parts)


def render_waterfall_delta_svg(card: dict, width: int, height: int, animate: bool = True, *, palette=PALETTE, style=None) -> str:
    motif = motif_for(style)
    base = card.get("base", {"label": "Base", "value": 100.0})
    steps = card.get("steps", [])
    total = card.get("total", {"label": "Total", "value": 100.0})
    unit = card.get("unit", "")

    entries = [{"label": base["label"], "y0": 0.0, "y1": float(base["value"]), "val": float(base["value"]), "kind": "base"}]
    running = float(base["value"])
    for st in steps:
        dv = float(st["value"])
        nxt = running + dv
        entries.append({"label": st["label"], "y0": running, "y1": nxt, "val": dv, "kind": "neg" if dv < 0 else "pos"})
        running = nxt
    entries.append({"label": total["label"], "y0": 0.0, "y1": float(total["value"]), "val": float(total["value"]), "kind": "total"})

    vals = [0.0] + [e["y0"] for e in entries] + [e["y1"] for e in entries]
    raw_lo = min(vals)
    raw_hi = max(vals)
    pad_val = max((raw_hi - raw_lo) * 0.16, 1.0)
    y_lo = 0.0 if raw_lo >= 0.0 else raw_lo - pad_val * 0.4
    # Snap upper bound to a clean round tick multiple
    raw_top = raw_hi + pad_val
    step_unit = 10.0 ** max(0, math.floor(math.log10(max(raw_top, 1.0))) - 1)
    y_hi = math.ceil(raw_top / (step_unit * 4.0)) * (step_unit * 4.0)
    span = max(y_hi - y_lo, 1e-6)

    pad_l = round(width * 0.11)
    pad_r = round(width * 0.05)
    pad_t = round(height * 0.12)
    pad_b = round(height * 0.18)
    plot_w = max(140, width - pad_l - pad_r)
    plot_h = max(140, height - pad_t - pad_b)
    n = len(entries)
    slot_w = plot_w / n
    bar_w = min(slot_w * 0.62, 130)
    tick_fs = max(18, min(23, round(min(width, height) * 0.030)))
    label_fs = max(20, min(26, round(slot_w * 0.16)))
    value_fs = tick_fs + 1
    if motif.illustrated:
        pad_l, tick_fs = round(width * 0.13), 28
        plot_w = max(140, width - pad_l - pad_r)
        slot_w = plot_w / n
        bar_w = min(slot_w * 0.62, 130)
        longest = max(len(str(e["label"])) for e in entries)
        label_fs = max(22, min(36, int(slot_w * 0.92 / (longest * motif.em))))
        value_fs = max(24, min(36, int(slot_w * 0.98 / (7 * motif.em))))

    def sy(v: float) -> float:
        return pad_t + plot_h - ((v - y_lo) / span) * plot_h

    parts = [_chart_open(width, height, motif)]
    for k in range(5):
        frac = k / 4.0
        yv = y_lo + frac * span
        gy = sy(yv)
        parts.append(f"<line x1='{pad_l}' y1='{gy:.1f}' x2='{pad_l + plot_w}' y2='{gy:.1f}' stroke='{palette['rule']}' stroke-width='1.3' stroke-dasharray='4 6'/>")
        parts.append(
            f"<text x='{pad_l - 12}' y='{gy + tick_fs * 0.34:.1f}' text-anchor='end' "
            f"font-family='Geist Mono,Menlo,monospace' font-size='{tick_fs}' fill='{palette['grey']}'>{esc(fmt_num(yv))}</text>"
        )

    parts.append(motif.axes(pad_l, pad_t, plot_w, plot_h, yticks=[pad_t + plot_h * k / 4 for k in range(5)]))
    zero_y = sy(0.0)
    if not motif.illustrated or abs(zero_y - (pad_t + plot_h)) > 1:
        parts.append(f"<line x1='{pad_l}' y1='{zero_y:.1f}' x2='{pad_l + plot_w}' y2='{zero_y:.1f}' stroke='{palette['ink']}' stroke-width='2.5'/>")

    colors = {"base": palette["ink"], "neg": palette["ok"], "pos": palette["warn"], "total": palette["accent"]}
    for i, e in enumerate(entries):
        cx = pad_l + (i + 0.5) * slot_w
        bx = cx - bar_w / 2
        top_y = min(sy(e["y0"]), sy(e["y1"]))
        bot_y = max(sy(e["y0"]), sy(e["y1"]))
        bh = max(8.0, bot_y - top_y)
        delay = 0.07 + i * 0.07
        origin_y = bot_y if e["kind"] in ("base", "total", "pos") else top_y
        b_style = f"transform-origin:{cx:.1f}px {origin_y:.1f}px;{_anim('growY', 0.44, delay, SPRING_BAR_EASE)}" if animate else ""
        t_style = _anim("fadeIn", 0.26, delay + 0.16) if animate else ""

        # Connector bridge to next bar
        if i < n - 1:
            next_cx = pad_l + (i + 1.5) * slot_w
            conn_y = sy(e["y1"])
            parts.append(
                f"<line x1='{bx + bar_w:.1f}' y1='{conn_y:.1f}' x2='{next_cx - bar_w / 2:.1f}' y2='{conn_y:.1f}' "
                f"stroke='{palette['grey']}' stroke-width='2' stroke-dasharray='4 4' style='{t_style}'/>"
            )

        parts.append(motif.bar(bx, top_y, bar_w, bh, colors[e["kind"]], f' style="{b_style}"', data=True))
        shown = fmt_num(e["val"], unit) if e["kind"] in ("base", "total") else fmt_signed(e["val"], unit if len(entries) <= 5 else "")
        w_attrs = anim_num_attrs(shown, start=0.0, dur=0.44, delay=delay) if animate else ""
        val_y = top_y - 12 - motif.lift
        parts.append(
            f"<text x='{cx:.1f}' y='{val_y:.1f}' text-anchor='middle' font-family='Geist Mono,Menlo,monospace' "
            f"font-size='{value_fs}' font-weight='700' fill='{palette['ink'] if 'surface' in palette else colors[e['kind']]}' "
            f"style='font-variant-numeric:tabular-nums;{t_style}'{w_attrs}>{esc(shown)}</text>"
        )
        parts.append(
            f"<text x='{cx:.1f}' y='{pad_t + plot_h + label_fs + (26 if motif.illustrated else 14):.1f}' text-anchor='middle' "
            f"font-size='{label_fs}' font-weight='{'700' if e['kind'] in ('base', 'total') else '500'}' fill='{palette['ink']}'>{esc(e['label'])}</text>"
        )

    parts.append("</svg>")
    return "".join(parts)


def render_matrix_heatmap_svg(card: dict, width: int, height: int, animate: bool = True, *, palette=PALETTE, style=None) -> str:
    motif = motif_for(style)
    cols = card.get("cols", [])
    rows = card.get("rows", [])
    unit = card.get("unit", "")
    bounds = card.get("bounds") or [0.0, 100.0]
    lo, hi = float(bounds[0]), float(bounds[1])
    span = max(hi - lo, 1e-6)
    threshold = card.get("threshold")

    pad_l = round(width * (0.24 if width >= height else 0.27))
    pad_r = round(width * 0.03)
    pad_t = round(height * 0.13)
    pad_b = round(height * 0.16)
    grid_w = max(160, width - pad_l - pad_r)
    grid_h = max(140, height - pad_t - pad_b)
    nc = max(1, len(cols))
    nr = max(1, len(rows))
    gap = 10
    cell_w = (grid_w - gap * (nc - 1)) / nc
    cell_h = (grid_h - gap * (nr - 1)) / nr
    head_fs = max(20, min(28, round(min(cell_w * 0.16, 28))))
    val_fs = max(24, min(38, round(min(cell_w * 0.24, cell_h * 0.36))))
    if motif.illustrated:
        longest = max([len(str(row["label"])) for row in rows] + [8])
        head_fs = max(20, min(34, int((pad_l - 18) / (longest * motif.em)), int(cell_w * 0.98 / (max(map(len, cols), default=8) * 0.68))))

    parts = [_chart_open(width, height, motif)]
    for c_idx, col in enumerate(cols):
        cx = pad_l + c_idx * (cell_w + gap) + cell_w / 2
        parts.append(
            f"<text x='{cx:.1f}' y='{pad_t - 18:.1f}' text-anchor='middle' font-family='Geist Mono,Menlo,monospace' "
            f"font-size='{head_fs}' font-weight='700' fill='{palette['ink']}'>{esc(col.upper())}</text>"
        )

    for r_idx, row in enumerate(rows):
        ry = pad_t + r_idx * (cell_h + gap)
        parts.append(
            f"<text x='{pad_l - 18}' y='{ry + cell_h / 2 + head_fs * 0.34:.1f}' text-anchor='end' "
            f"font-size='{head_fs + 2}' font-weight='700' fill='{palette['ink']}'>{esc(row['label'])}</text>"
        )
        for c_idx, val in enumerate(row["cells"]):
            cx = pad_l + c_idx * (cell_w + gap)
            norm = max(0.0, min(1.0, (float(val) - lo) / span))
            passed = threshold is None or float(val) >= float(threshold) - 1e-9
            if "surface" in palette:
                end = palette["ok"] if passed else palette["accent"]
                fill = _interp_hex(palette["surface"], end, norm if threshold is None else 0.5 + 0.5 * norm)
            elif threshold is not None:
                fill = _interp_hex("#2d8656", "#16623b", 0.35 + 0.65 * norm) if passed else _interp_hex("#f5d79c", palette["accent"], 0.55)
            else:
                fill = _interp_hex("#ebe7dc", "#16623b", norm)
            ink = _choose_ink(fill, palette)
            delay = 0.06 + (r_idx * nc + c_idx) * 0.055
            c_style = f"transform-origin:{cx + cell_w / 2:.1f}px {ry + cell_h / 2:.1f}px;{_anim('popIn', 0.30, delay, SPRING_EASE)}" if animate else ""
            parts.append(f"<g style='{c_style}'>")
            parts.append(motif.cell(cx, ry, cell_w, cell_h, fill, palette["ink"]))
            hm_text = fmt_num(val, unit)
            hm_attrs = anim_num_attrs(hm_text, start=lo, dur=0.40, delay=delay) if animate else ""
            parts.append(
                f"<text x='{cx + cell_w / 2:.1f}' y='{ry + cell_h / 2 + val_fs * 0.32:.1f}' text-anchor='middle' "
                f"font-family='Geist Mono,Menlo,monospace' font-size='{val_fs}' font-weight='700' fill='{ink}' "
                f"style='font-variant-numeric:tabular-nums;'{hm_attrs}>{esc(hm_text)}</text>"
            )
            if threshold is not None:
                badge = "PASS" if passed else "MISS"
                parts.append(
                    f"<text x='{cx + cell_w - 12:.1f}' y='{ry + 22:.1f}' text-anchor='end' "
                    f"font-family='Geist Mono,Menlo,monospace' font-size='14' font-weight='700' fill='{ink}'>{badge}</text>"
                )
            parts.append("</g>")

    # Scale legend bar along bottom
    leg_y = pad_t + grid_h + 26
    leg_w = min(280, grid_w * 0.48)
    leg_x = pad_l
    parts.append(
        "<defs><linearGradient id='hmGrad' x1='0%' y1='0%' x2='100%' y2='0%'>"
        f"<stop offset='0%' stop-color='{palette.get('surface', '#ebe7dc')}'/><stop offset='100%' stop-color='{palette['ok']}'/></linearGradient></defs>"
    )
    parts.append(f"<rect x='{leg_x}' y='{leg_y}' width='{leg_w:.1f}' height='14' fill='url(#hmGrad)' stroke='{palette['ink']}' stroke-opacity='0.2'/>")
    parts.append(
        f"<text x='{leg_x}' y='{leg_y + 34}' font-family='Geist Mono,Menlo,monospace' font-size='17' fill='{palette['grey']}'>{esc(fmt_num(lo, unit))}</text>"
        f"<text x='{leg_x + leg_w:.1f}' y='{leg_y + 34}' text-anchor='end' font-family='Geist Mono,Menlo,monospace' font-size='17' fill='{palette['grey']}'>{esc(fmt_num(hi, unit))}</text>"
    )
    if threshold is not None:
        parts.append(
            f"<text x='{pad_l + grid_w:.1f}' y='{leg_y + 24}' text-anchor='end' font-family='Geist Mono,Menlo,monospace' "
            f"font-size='18' font-weight='700' fill='{palette['ink']}'>PASS FLOOR {esc(fmt_num(threshold, unit))}</text>"
        )
    parts.append("</svg>")
    return "".join(parts)


DATAVIZ_SVG_RENDERERS = {
    **dict.fromkeys(MAP_KINDS, render_map_svg),
    **dict.fromkeys(EDUCATION_KINDS, render_education),
    "bar_compare": render_bar_compare_svg,
    "pareto_scatter": render_pareto_scatter_svg,
    "spark_trend": render_spark_trend_svg,
    "waterfall_delta": render_waterfall_delta_svg,
    "matrix_heatmap": render_matrix_heatmap_svg,
}

KIND_KICKERS = {
    "bar_compare": "BAR COMPARE",
    "pareto_scatter": "PARETO FRONTIER",
    "spark_trend": "SPARK TREND",
    "waterfall_delta": "WATERFALL DELTA",
    "matrix_heatmap": "MATRIX HEATMAP",
}


def render_dataviz_svg(card: dict, width: int = 840, height: int = 500, animate: bool = False, *, style: str | None = None) -> str:
    """Render a chart or educational diagram in the deck's visual style."""
    kind = card["type"]
    if kind in EDUCATION_KINDS:
        return render_education(card, width, height, animate=animate, style=style)
    palette = STYLES[style].colors if style else PALETTE
    return DATAVIZ_SVG_RENDERERS[kind](card, width, height, animate=animate, palette=palette, style=style)


# ---------------------------------------------------------------------------
# Full-Frame HTML Builder for Pulse v1 Multi-Aspect Video Rendering
# ---------------------------------------------------------------------------

def _ambient_layer(w: int, h: int, palette, seed: int = 0) -> str:
    """Subtle non-intrusive geometric accents drifting continuously so settled beats stay alive."""
    x1 = round(w * (0.86 if seed % 2 == 0 else 0.14))
    y1 = round(h * (0.20 if seed % 3 == 0 else 0.78))
    x2 = round(w * (0.12 if seed % 2 == 0 else 0.88))
    y2 = round(h * (0.76 if seed % 3 == 0 else 0.22))
    phase = round(seed * 1.1, 2)
    accent = palette.get("accent", "#e5431f")
    rule = palette.get("rule", "#d6d2c7")
    return (
        f"<svg class='ambient' viewBox='0 0 {w} {h}' width='{w}' height='{h}' aria-hidden='true'>"
        f"<g data-ambient='1' data-amp-x='10' data-amp-y='8' data-speed='0.48' data-phase='{phase}'>"
        f"<circle cx='{x1}' cy='{y1}' r='6' fill='{accent}' opacity='0.22'/>"
        f"<circle cx='{x1}' cy='{y1}' r='18' fill='none' stroke='{accent}' stroke-width='1.5' opacity='0.14' data-pulse-ring='1' data-base-r='16' data-pulse-hz='0.75'/>"
        f"</g>"
        f"<g data-ambient='1' data-amp-x='-8' data-amp-y='9' data-speed='0.36' data-phase='{phase + 1.7:.2f}'>"
        f"<circle cx='{x2}' cy='{y2}' r='4.5' fill='{rule}' opacity='0.55'/>"
        f"</g>"
        f"</svg>"
    )


def _progress_html(beat_index: int, total_beats: int, seconds: float, track_cls: str, *, styled: bool) -> str:
    if not styled:
        return f"<div class='{track_cls}'><i style='animation:progBar {seconds:.3f}s linear 0s both'></i></div>"
    p_from = 100.0 * beat_index / max(1, total_beats)
    p_to = 100.0 * (beat_index + 1) / max(1, total_beats)
    return (
        f"<div class='{track_cls}'>"
        f"<i data-prog-from='{p_from:.3f}' data-prog-to='{p_to:.3f}' data-prog-dur='{seconds:.3f}' "
        f"style='width:{p_from:.3f}%'></i></div>"
    )


def _card_host(card: dict) -> str | None:
    return card.get("_voice_speaker") or card.get("host") or (None if card.get("type") == "quote_evidence" else card.get("speaker"))


def _speaker_badge_html(card: dict, speaker_order: list[str] | None = None, *, is_edu: bool = False) -> str:
    """Render a crisp active-host pill for dual-host VoxCPM2 dialogue beats."""
    speaker = _card_host(card)
    if not speaker:
        return ""
    order = speaker_order or [speaker]
    slot = order.index(speaker) % len(HOST_BADGE_STYLES) if speaker in order else 0
    st = HOST_BADGE_STYLES[slot]
    label = host_display_name(speaker).upper()
    pos_cls = "spbadge edu" if is_edu else "spbadge"
    return (
        f"<div class='{pos_cls}' style='background:{st['bg']};color:{st['fg']};"
        f"{_anim('popIn', 0.24, 0.02, SPRING_EASE)}'>"
        f"<span class='spdot' style='background:{st['dot']}'></span>"
        f"<span class='sprole'>{st['role']}</span>"
        f"<span class='spname'>{esc(label)}</span>"
        f"</div>"
    )


def _card_html(card: dict, aspect: str, profile: str, beat_index: int, total_beats: int, seconds: float,
               *, style: str | None = None, speaker_order: list[str] | None = None,
               structured: bool = False, plate_image: str = "", shutter_samples: int = 1) -> str:
    if card["type"] in WELCH_KINDS:
        from .welch3d import stage_html
        return stage_html(card, *ASPECT_DIMS[aspect], seconds, shutter_samples=shutter_samples, style=style)
    if card["type"] in DEMO_KINDS:
        body = _demo_html(card)
        motion = bind_motion(card, seconds) if card.get("motion") else _title_motion(card, seconds)
    else:
        body = _template_html(card, aspect, profile, beat_index, total_beats, seconds,
                                    style=style, speaker_order=speaker_order, structured=structured,
                                    plate_image=plate_image)
        motion = bind_motion(card, seconds) if card.get("motion") else []
    root = f"pulse-{card['type']}" + (" has-plate" if card.get("plate") else "")
    if card["type"] not in DEMO_KINDS and motif_for(style).name:
        root += " illustrated"
    if card.get("crop"):
        root += " cropped"
    body = body.replace("<div class='stage ", f"<div class='stage {root} ", 1)
    if not motion:
        return body
    actions = motion
    data = esc(json.dumps({"actions": actions, "seconds": seconds}, separators=(",", ":")))
    poster = card["type"] in ("hook", "callout", "flag") and not card.get("plate") and any(
        m["kind"] not in ("camera_dolly", "path_draw") for m in actions
    )
    cls = "type-poster " if poster else ""
    body = body.replace("<div class='stage ", f"<div data-pulse-motion='{data}' class='stage {cls}", 1)
    drawings = [m for m in actions if m["kind"] == "path_draw"]
    path = next((m["path"] for m in drawings if m.get("path")), None)
    if drawings and (path or not re.search(r"<path\b[^>]*\bstroke=", body)):
        path = path or "M102 1085 Q398 990 977 1021"
        stroke = (
            "<svg class='pulse-stroke' viewBox='0 0 1080 1440' fill='none'>"
            f"<path d='{esc(path)}' stroke='currentColor' stroke-width='15' stroke-linecap='round' stroke-linejoin='round'/>"
            "</svg>"
        )
        body = body.removesuffix("</div>") + stroke + "</div>"
    return body


def _demo_html(card: dict) -> str:
    """The stage for one beat of a shot. demo.js plays the shot from this pulse's offset."""
    shot = card["_shot"]
    region, title = shot["data"]["region"], card.get("title", "")
    head = ""
    if region["y"]:
        size = min(TITLE_PX, shot["data"]["focus"]["w"] / max(1, len(title.replace("*", "")) * 0.53))
        head = (f"<header class='demo-head' style='top:{region['y'] - HEADER}px;left:{SIDE_ROOM}px;right:{SIDE_ROOM}px'>"
                f"<div class='toprule'></div><h1 style='font-size:{size:.1f}px'>{rich(title)}</h1></header>")
    payload = esc(json.dumps({**shot["data"], "offset": shot["offset"]}, separators=(",", ":")))
    return (f"<div class='stage paper demo'>{head}<div class='demo-region' data-pulse-demo='{payload}' "
            f"style='top:{region['y']}px;height:{region['h']}px'></div></div>")


def _title_motion(card: dict, seconds: float) -> list[dict]:
    """A headline rises in with its beat and leaves with it, unless its neighbor keeps the same words."""
    if not card.get("title"):
        return []
    rise = {"kind": "mask_rise", "at": 0.0, "spring": None, "stagger": {"step_ms": 45, "origin": "start"}}
    motions = []
    if not card["_shot"]["title_held"][0]:
        motions.append({**rise, "cue": "enter", "duration": min(0.6, seconds / 3), "bezier": CURVES["quint"].bezier})
    if not card["_shot"]["title_held"][1]:
        motions.append({**rise, "cue": "exit", "duration": 0.22, "bezier": EXIT_BEZIER, "stagger": None})
    return motions


def attach_shots(timeline: list[dict], aspect: str, profile: str, *, strict: bool = False):
    """Compile every product shot against the recorded voice clock and hand each beat its slice."""
    cards = [e["card"] for e in timeline]
    for run in group_shots(cards):
        data, shot = compile_shot([cards[i] for i in run], [timeline[i]["seconds"] for i in run], aspect, profile, strict=strict)
        titles = [cards[i].get("title") for i in run]
        for n, i in enumerate(run):
            offset = (timeline[i]["start"] - timeline[run[0]]["start"]) / FPS
            cards[i]["_shot"] = {
                "data": data, "offset": round(offset, 6),
                "title_held": (n > 0 and titles[n - 1] == titles[n], n + 1 < len(run) and titles[n + 1] == titles[n]),
            }
            # Bind print evidence to the exact state visible on the pulse's last frame.
            end = offset + timeline[i]["seconds"] - 1 / FPS
            device = shot.switch["to"] if shot.switch and end >= shot.switch["at"] else shot.used[0]
            state = shot.state_at(device, end)
            timeline[i]["capture"] = {"device": device, "state": state,
                                      "sha256": shot.devices[device].track["states"][state]["sha256"]}
            timeline[i]["inputs"] = [
                {"frame": timeline[i]["start"] + math.ceil((event["at"] - offset) * FPS - 1e-6),
                 **({"key": event["key"]} if "key" in event else {"point": event["point"]})}
                for event in sorted(shot.clicks + shot.keys, key=lambda item: item["at"])
                if offset <= event["at"] <= end
            ]
            if n:
                cards[i]["transition"] = "cut"


def _staging(motif: Motif, card: dict, width: int, height: int, seconds: float, *, animate: bool = True) -> tuple[str, bool]:
    """The style's drawing for a narrative scene. Type-led kinetic scenes keep the whole frame."""
    chosen = motif.casting(card)
    if not chosen or (card.get("motion") and card["type"] in ("hook", "callout", "flag")):
        return "", False
    side_by_side = width > height * 1.35 and not chosen.owns_content
    size = (width * 0.48, height) if side_by_side else (width, height * chosen.share)
    return motif.cast(Stage(card["type"], card, *size, animate=animate, seconds=seconds, beside=side_by_side)), side_by_side


def _panel(aspect: str, profile: str, *, captioned: bool = False) -> Box:
    """The drawn panel: just outside the content, inside the edge zones, above any caption bar."""
    m = safe_margins(aspect, profile)
    w, h = ASPECT_DIMS[aspect]
    # Leave room for sketch strokes and their antialiasing at the safe edge.
    gap = 12
    floor = h - m["bottom"] + gap
    return (m["left"] - gap, m["top"] - gap, w - m["right"] + gap,
            min(floor, h - PROOF_CAPTION_H - 8) if captioned else floor)


def _cover(card: dict, title: str, style: str | None, aspect: str, profile: str) -> str:
    """The poster shares the hook's drawing, so the first cut changes only the words."""
    motif = motif_for(style)
    _, _, sw, sh = safe_box(aspect, profile)
    drawing, _ = _staging(motif, card, sw - motif.inset * 2, sh - motif.inset * 2 - 48, 2.0, animate=False)
    if not drawing:
        return cover_html(card, title)
    m = {side: margin + motif.inset for side, margin in safe_margins(aspect, profile).items()}
    w, h = ASPECT_DIMS[aspect]
    panel = _panel(aspect, profile)
    return cover_html(card, title, art=motif.backdrop(w, h, panel).replace("id='", "id='cover-").replace("url(#", "url(#cover-") + drawing,
                      padding=f"{m['top']}px {m['right']}px {m['bottom']}px {m['left']}px")


def _template_html(card: dict, aspect: str, profile: str, beat_index: int, total_beats: int, seconds: float,
                   *, style: str | None, speaker_order: list[str] | None,
                   structured: bool, plate_image: str) -> str:
    palette = STYLES[style].colors if style else PALETTE
    motif = motif_for(style)
    w, h = ASPECT_DIMS[aspect]
    m = safe_margins(aspect, profile)
    _, _, sw, sh = safe_box(aspect, profile)
    if not card.get("plate"):
        m = {side: margin + motif.inset for side, margin in m.items()}
        sw, sh = sw - motif.inset * 2, sh - motif.inset * 2
    kind = card["type"]
    wide, tall = w > h, h > w
    title_fs = 66 if wide else 56 if not tall else 60
    if motif.casting(card):
        title_fs = round(title_fs * 1.5)  # fitCopy shrinks long lines to their share of the scene.

    track = "prog light" if kind == "stamp" else "prog"
    progress = "" if card.get("_layer") else _progress_html(beat_index, total_beats, seconds, track, styled=bool(style))
    panel = _panel(aspect, profile, captioned=bool(card.get("proof_caption")))
    quiet = style == documentary.STYLE and kind in {"hook", "flow", "proof", "stamp"}
    ambient = (motif.backdrop(w, h, panel, seed=beat_index) if motif.illustrated or quiet
               else _ambient_layer(w, h, palette, seed=beat_index))

    def staged(copy: str) -> str:
        """Seat the words beside the style's drawing, or alone when it has none for this scene."""
        drawing, wide_scene = _staging(motif, card, sw, sh - 48, seconds)
        if not drawing:
            return f"<div class='hookwrap'>{copy}</div>"
        return (f"<div class='scene{' wide' if wide_scene else ''}'><div class='hookwrap copy'><div class='fit'>{copy}</div></div>"
                f"{drawing}</div>")

    speaker_badge = _speaker_badge_html(card, speaker_order, is_edu=(kind in EDUCATION_KINDS))
    if kind in EDUCATION_KINDS:
        # Reserve top strip when a speaker badge is shown so SVG title stays clean and unoccluded.
        badge_pad = 54 if speaker_badge else 0
        svg_h = max(240, sh - badge_pad - 18)
        svg = render_dataviz_svg(card, sw, svg_h, animate=True, style=style)
        body = (
            f"<div class='stage paper' style='padding:{m['top']}px {m['right']}px {m['bottom']}px {m['left']}px'>"
            f"{ambient}"
            f"{speaker_badge}"
            f"<div class='edubox'>{svg}</div>"
            f"{progress}"
            f"</div>"
        )
        return body
    if card.get("plate"):
        x, y, pw, ph = plate_rect(card, aspect, profile)
        if (pw, ph) == ASPECT_DIMS[aspect]:
            return f"<div class='stage paper'><div class='plate' style='position:absolute;inset:0'>{plate_image}</div></div>"
        headline = rich(card.get("headline") or card.get("text", ""))
        # Place the headline against the image, including when letterboxing a wide still.
        if aspect in BLEED_ASPECTS and profile == "v11":
            title_fs = min(58, title_fs)
            m["top"] = y - HEAD_CLEAR
        body = (
            f"<div class='stage paper' style='padding:{m['top']}px {m['right']}px {m['bottom']}px {m['left']}px'>"
            f"{ambient}"
            f"<div class='topband' style='{_anim('drawRule', 0.34, 0.0, OUT_EASE)}'>"
            f"<div class='mask-clip'><h1 style='font-size:{title_fs}px;{_anim('headlineRise', 0.18, 0.04, KINETIC_EASE)}'>{headline}</h1></div>"
            f"</div>"
            f"<div class='plate' style='position:absolute;left:{x}px;top:{y}px;width:{pw}px;height:{ph}px;"
            f"'>{plate_image}</div>{progress}</div>"
        )
        return body

    if kind == "delta":
        before_raw = str(card.get("before", "0"))
        after_raw = str(card.get("after", "0"))
        unit = str(card.get("unit", ""))
        before_disp = f"{before_raw}{unit}" if unit in ("%", "x", "X") or not unit else f"{before_raw} {unit}"
        after_disp = f"{after_raw}{unit}" if unit in ("%", "x", "X") or not unit else f"{after_raw} {unit}"
        try:
            start_num = float(before_raw.replace(",", ""))
        except ValueError:
            start_num = 0.0
        after_html = animated_num_span(after_disp, start=start_num, dur=0.52, delay=0.10, cls="delta-after")
        chip_html = (
            f"<div class='dpill delta-chip' style='{_anim('popIn', 0.32, 0.38, SPRING_EASE)}'>{esc(card['chip'])}</div>"
            if card.get("chip") else ""
        )
        kicker_html = (
            f"<div class='kicker' style='{_anim('rise', 0.20, 0.0, KINETIC_EASE)}'>DELTA</div>"
            if not style else ""
        )
        big_fs = 148 if wide else 134 if not tall else 160 if motif.illustrated else 124
        before_fs = 66 if wide else 58 if not tall else 52
        body = (
            f"<div class='stage paper' style='padding:{m['top']}px {m['right']}px {m['bottom']}px {m['left']}px'>"
            f"{ambient}"
            f"<div class='toprule' style='{_anim('drawRule', 0.36, 0.0, OUT_EASE)}'></div>"
            f"{speaker_badge}"
            + staged(
            f"{kicker_html}"
            f"<div class='delta-row' style='{_anim('fadeIn', 0.22, 0.04)}'>"
            f"<span class='delta-before' style='font-size:{before_fs}px'>{esc(before_disp)}</span>"
            f"<span class='delta-arrow' style='{_anim('growX', 0.28, 0.14, KINETIC_EASE)}'>{motif.delta_arrow()}</span>"
            f"</div>"
            f"<div class='bigstat delta-hero' style='font-size:{big_fs}px'>{after_html}</div>"
            f"<div class='delta-foot'>"
            f"<div class='mask-clip'><div class='hero' style='font-size:{title_fs}px;{_anim('headlineRise', 0.20, 0.18, KINETIC_EASE)}'>{rich(card.get("sub", ""))}</div></div>"
            f"{chip_html}"
            f"</div>")
            + f"{progress}"
            f"</div>"
        )
        return body

    if kind in MAP_KINDS:
        title = f"<h1>{rich(card['title'])}</h1>" if card.get("title") else ""
        note = f"<div class='map-note'>{rich(card['callout'])}</div>" if card.get("callout") else ""
        src = f"<div class='src'>{esc(card['source'])}</div>" if card.get("source") else ""
        svg = render_dataviz_svg(card, sw, max(240, sh - (280 if wide else 380)), animate=True, style=style)
        bottom = m['bottom'] + (PROOF_CAPTION_H if card.get("proof_caption") else 0)
        body = (
            f"<div class='stage paper geography' style='padding:{m['top']}px {m['right']}px {bottom}px {m['left']}px'>"
            f"{ambient if motif.illustrated else ''}{speaker_badge}{title}<div class='edubox'>{svg}</div>{note}{src}</div>"
        )
        return body

    if kind in DATAVIZ_KINDS:
        kicker = KIND_KICKERS[kind]
        src = f"<span class='src'>{esc(card['source'])}</span>" if card.get("source") else ""
        meta = src if style else f"<span class='kicker'>{kicker}</span><span class='idx'>{beat_index + 1:02d} / {total_beats:02d}</span>{src}"
        delta_html = ""
        if card.get("delta") and not (kind == "spark_trend" and motif.explains(kind, card)):
            dp_text = _delta_pill_text(card["delta"])
            dp_num = animated_num_span(dp_text, start=0.0, dur=0.46, delay=0.22)
            delta_html = f"<div class='dpill' style='{_anim('popIn', 0.32, 0.22, SPRING_EASE)}'>{dp_num}</div>"
        header_h = 152 if wide else 168 if not tall else 170 if motif.illustrated else 210
        footer_h = 34
        svg_w = sw
        svg_h = max(240, sh - header_h - footer_h - 18)
        svg = render_dataviz_svg(card, svg_w, svg_h, animate=True, style=style)
        body = (
            f"<div class='stage paper' style='padding:{m['top']}px {m['right']}px {m['bottom']}px {m['left']}px'>"
            f"{ambient}"
            f"<div class='topband' style='{_anim('drawRule', 0.34, 0.0, OUT_EASE)}'>"
            f"{speaker_badge}"
            f"<div class='meta' style='{_anim('fadeIn', 0.18, 0.0)}'>{meta}</div>"
            f"<div class='headrow'><div class='mask-clip'><h1 style='font-size:{title_fs}px;{_anim('headlineRise', 0.18, 0.04, KINETIC_EASE)}'>{rich(card.get('title', ''))}</h1></div>{delta_html}</div>"
            f"</div>"
            f"<div class='chartbox' style='{_anim('fadeIn', 0.24, 0.10)}'>{svg}</div>"
            f"{progress}"
            f"</div>"
        )
        return body

    if kind == "hook":
        kicker = f"<div class='kicker' style='{_anim('rise', 0.20, 0.0, KINETIC_EASE)}'>{esc(card['kicker'])}</div>" if card.get("kicker") else ""
        hero_fs = 128 if wide else 108 if not tall else 112
        if motif.casting(card):
            hero_fs = round(hero_fs * 1.35)
        body = (
            f"<div class='stage paper' style='padding:{m['top']}px {m['right']}px {m['bottom']}px {m['left']}px'>"
            f"{ambient}"
            f"<div class='toprule' style='{_anim('drawRule', 0.36, 0.0, OUT_EASE)}'></div>"
            f"{speaker_badge}"
            + staged(f"{kicker}<div class='mask-clip'><div class='hero' style='font-size:{hero_fs}px;{_anim('headlineRise', 0.22, 0.04, KINETIC_EASE)}'>{rich(card['text'])}</div></div>")
            + f"{progress}"
            f"</div>"
        )
        return body

    if kind == "callout":
        stat = ""
        if card.get("stat"):
            stat_span = animated_num_span(card["stat"], dur=0.50, delay=0.06)
            stat = f"<div class='bigstat' style='{_anim('popIn', 0.34, 0.04, SPRING_EASE)}'>{stat_span}</div>"
        src = f"<div class='src' style='margin-top:16px;{_anim('fadeIn', 0.24, 0.18)}'>{esc(card['source'])}</div>" if card.get("source") else ""
        surface = card.get("surface", "paper")
        light = " light" if surface == "ink" else ""
        callout_prog = _progress_html(beat_index, total_beats, seconds, f"prog{light}", styled=bool(style))
        body = (
            f"<div class='stage {surface}' style='padding:{m['top']}px {m['right']}px {m['bottom']}px {m['left']}px'>"
            f"{ambient}"
            f"<div class='toprule{light}' style='{_anim('drawRule', 0.36, 0.0, OUT_EASE)}'></div>"
            + staged(f"{stat}<div class='mask-clip'><div class='hero' style='font-size:{title_fs + 16}px;{_anim('headlineRise', 0.20, 0.10, KINETIC_EASE)}'>{rich(card['text'])}</div></div>{src}")
            + f"{callout_prog}"
            f"</div>"
        )
        return body

    if kind == "flag":
        lbl = f"<div class='kicker dark' style='{_anim('rise', 0.20, 0.0, KINETIC_EASE)}'>{esc(card['label'])}</div>" if card.get("label") else ""
        choices = "".join(
            f"<span class='choice {'on' if ch == card.get('chosen') else ''}' style='{_anim('popIn', 0.28, 0.14 + idx * 0.06, SPRING_EASE)}'>{esc(ch)}</span>"
            for idx, ch in enumerate(card.get("choices", []))
        )
        body = (
            f"<div class='stage flagbg' style='padding:{m['top']}px {m['right']}px {m['bottom']}px {m['left']}px'>"
            f"{ambient}"
            f"<div class='toprule' style='{_anim('drawRule', 0.36, 0.0, OUT_EASE)}'></div>"
            + staged(f"{lbl}<div class='mask-clip'><div class='hero' style='font-size:{title_fs + 14}px;{_anim('headlineRise', 0.20, 0.05, KINETIC_EASE)}'>{rich(card['text'])}</div></div>"
                     f"<div class='choices'>{choices}</div>")
            + f"{progress}"
            f"</div>"
        )
        return body

    if kind == "stamp":
        items_html = "".join(
            f"<div class='srow' style='{_anim('rise', 0.28, 0.08 + idx * 0.09, KINETIC_EASE)}'>"
            f"<span class='sname'>{esc(it['text'])}</span>"
            f"<span class='sstate {'live' if it.get('state') == 'LIVE' else 'done'}'>{esc(it.get('value', it.get('state', 'DONE')))}</span></div>"
            for idx, it in enumerate(card.get("items", []))
        )
        ground, title_color = ("paper", palette["ink"]) if motif.illustrated else ("ink", palette["paper"])
        title = f"<div class='mask-clip'><h1 style='font-size:{title_fs}px;color:{title_color};margin-bottom:{0 if motif.illustrated else 24}px;{_anim('headlineRise', 0.20, 0.04, KINETIC_EASE)}'>{rich(card['title'])}</h1></div>" if card.get("title") else ""
        body = (
            f"<div class='stage {ground}' style='padding:{m['top']}px {m['right']}px {m['bottom']}px {m['left']}px'>"
            f"{ambient}"
            f"<div class='toprule light' style='{_anim('drawRule', 0.36, 0.0, OUT_EASE)}'></div>"
            f"{speaker_badge}"
            + (staged(title) if motif.casting(card) else f"{title}<div class='srows'>{items_html}</div>")
            + f"{progress}"
            f"</div>"
        )
        return body

    if motif.casting(card):
        title = f"<h1 style='font-size:{title_fs}px;{_anim('headlineRise', 0.18, 0.04, KINETIC_EASE)}'>{rich(card['title'])}</h1>" if card.get("title") else ""
        return (
            f"<div class='stage paper' style='padding:{m['top']}px {m['right']}px {m['bottom']}px {m['left']}px'>"
            f"{ambient}{speaker_badge}{staged(title)}{progress}</div>"
        )

    if style or structured or card.get("motion"):
        # Share the page renderer for structured cards without a native animation.
        from .pages import CSS, Sheet
        moves = [("box", card["box"])] if "box" in card else []
        if lens := card.get("loupe"):
            moves.append(("loupe", {**lens, "origin": lens["from"]}))
        content = Sheet(style=style).card({"card": card, "moves": moves})
        if not style:
            content = f"<style>{CSS}</style>{content}"
        if kind == "proof" and profile == "v11" and aspect in BLEED_ASPECTS:
            m["left"] = m["right"] = MEDIA_INSET
            if card.get("proof_caption"):
                m["bottom"] = max(m["bottom"], PROOF_CAPTION_H)
        return (
            f"<div class='stage paper' style='padding:{m['top']}px {m['right']}px {m['bottom']}px {m['left']}px'>"
            f"{ambient if motif.illustrated else ''}{content}{progress}</div>"
        )

    # Fallback for any other beat kind rendered inside a Pulse v1 deck
    headline = card.get("title") or card.get("text") or card.get("headline") or kind
    body = (
        f"<div class='stage paper' style='padding:{m['top']}px {m['right']}px {m['bottom']}px {m['left']}px'>"
        f"<div class='toprule'></div>"
        f"<div class='hookwrap'><div class='kicker'>{esc(kind.upper())}</div><div class='hero' style='font-size:{title_fs + 10}px'>{rich(headline)}</div></div>"
        f"{progress}</div>"
    )
    return body


MOTION_CSS = """
.stage[data-pulse-motion] .pulse-stroke{position:absolute;inset:0;width:100%;height:100%;color:currentColor}
.stage[data-pulse-motion] .mask-clip{overflow:visible}
.stage[data-pulse-motion] .bigstat{animation:none!important}
.stage.type-poster *{animation:none!important;transition:none!important}
.stage.type-poster .ambient,.stage.type-poster .toprule,.stage.type-poster .prog{display:none}
.stage.type-poster .hookwrap{align-items:center;justify-content:center;gap:2vh;text-align:center}
.type-poster .mask-clip{width:max-content}
.type-poster .hero,.type-poster .anim-num,.type-poster .choice{
  display:block;font-family:Geist,'Helvetica Neue',Arial,sans-serif;font-weight:900;
  white-space:nowrap;letter-spacing:-.037em;line-height:1;word-spacing:normal;
}
.type-poster .anim-num{font-variant-numeric:tabular-nums;line-height:.9;letter-spacing:-.027em}
.type-poster .bigstat{color:inherit}
.pulse-digit{display:inline-block;clip-path:inset(0 -.06em)}
.pulse-digit>span{display:inline-block;position:relative;min-width:100%;text-align:center}
.pulse-digit>span::before,.pulse-digit>span::after{position:absolute;left:0;width:100%;text-align:center}
.pulse-digit>span::before{content:attr(data-above);bottom:118%}
.pulse-digit>span::after{content:attr(data-below);top:118%}
.stage.type-poster .hero .hl,.stage.type-poster .choice.on{
  display:block;font:italic 1em/.98 'Times New Roman',serif;letter-spacing:-.045em;
  background:none;padding:0;color:var(--highlight,var(--accent));
}
.type-poster .choices{margin:0;justify-content:center;flex-wrap:wrap}
.type-poster .choice{text-transform:none;border:0;padding:0}
.type-poster .pulse-stroke{color:var(--highlight)}
.type-poster .src{margin-left:0}
.type-poster.paper{--highlight:#e94723}
.type-poster.ink{--highlight:#d7fa72}
.type-poster.flagbg{--highlight:#e94723}
.type-poster.accent{--highlight:#f7f3eb}
.type-poster.ink .anim-num{color:var(--highlight)}
.type-poster.accent .anim-num{color:inherit}
"""


def _page_css(w: int, h: int, style: str | None = None, profile: str = "v11") -> str:
    p = STYLES[style].colors if style else PALETTE
    aspect = next((a for a, dims in ASPECT_DIMS.items() if dims == (w, h)), "1:1")
    margins = safe_margins(aspect, profile)
    css = f"""
*{{box-sizing:border-box;margin:0;padding:0}}
html,body{{width:{w}px;height:{h}px;overflow:hidden;background:{p['paper']}}}
body{{font-family:'Neue Haas Grotesk Display Pro','Helvetica Neue',Helvetica,Arial,sans-serif;font-variant-numeric:tabular-nums;-webkit-font-smoothing:antialiased;color:{p['ink']}}}
@keyframes rise{{from{{transform:translateY(26px);opacity:0}}to{{transform:translateY(0);opacity:1}}}}
@keyframes headlineRise{{from{{transform:translateY(14px);opacity:0}}to{{transform:translateY(0);opacity:1}}}}
@keyframes slideNumIn{{from{{transform:translateX(-10px);opacity:0}}to{{transform:translateX(0);opacity:1}}}}
@keyframes drawRule{{from{{transform:scaleX(0)}}to{{transform:scaleX(1)}}}}
@keyframes fadeIn{{from{{opacity:0}}to{{opacity:1}}}}
@keyframes popIn{{from{{transform:scale(0.6);opacity:0}}to{{transform:scale(1);opacity:1}}}}
@keyframes growX{{from{{transform:scaleX(0)}}to{{transform:scaleX(1)}}}}
@keyframes growY{{from{{transform:scaleY(0)}}to{{transform:scaleY(1)}}}}
@keyframes hubPulse{{0%{{transform:scale(1);opacity:1}}100%{{transform:scale(3);opacity:0}}}}
@keyframes drawInk{{from{{stroke-dashoffset:1.05}}to{{stroke-dashoffset:0}}}}
@keyframes drawPath{{from{{stroke-dashoffset:1}}to{{stroke-dashoffset:0}}}}
@keyframes wipeClip{{from{{clip-path:inset(0 100% 0 0)}}to{{clip-path:inset(0 0 0 0)}}}}
@keyframes penPass{{0%,33.3%{{opacity:1}}33.4%,100%{{opacity:0}}}}
@keyframes progBar{{from{{width:4%}}to{{width:100%}}}}
.mask-clip{{overflow:hidden;display:block}}
.ambient,.backdrop{{position:absolute;inset:0;pointer-events:none;z-index:0}}
.scene{{flex:1;min-height:0;display:flex;flex-direction:column}}
.scene.wide{{flex-direction:row;gap:4%}}
.scene .copy{{flex:1;min-height:0;min-width:0}}
.scene .fit{{display:flex;flex-direction:column;gap:inherit}}
.scene .cast{{flex:none;display:block;overflow:visible}}
.stage>*:not(.ambient,.backdrop,.mat){{position:relative;z-index:1}}
:where(.stage.pulse-delta) .delta-row{{display:flex;align-items:center;gap:22px}}
:where(.stage.pulse-delta) .delta-before{{font-family:'Geist Mono',Menlo,monospace;font-weight:600;color:{p['grey']};text-decoration:line-through;text-decoration-thickness:3px;font-variant-numeric:tabular-nums}}
:where(.stage.pulse-delta) .delta-arrow{{display:inline-block;transform-origin:left center;font-family:'Geist Mono',Menlo,monospace;font-size:64px;font-weight:700;color:{p['accent']}}}
:where(.stage.pulse-delta) .delta-hero{{font-variant-numeric:tabular-nums;line-height:0.92}}
:where(.stage.pulse-delta) .delta-foot{{display:flex;align-items:center;justify-content:space-between;gap:20px;flex-wrap:wrap}}
:where(.stage:is(.pulse-delta,.pulse-callout)) .anim-num{{font-variant-numeric:tabular-nums}}
:where(.stage.has-plate) .plate{{outline:1px solid #1d1d1b40;box-shadow:0 7px 17px #1d1d1b20}}
.stage{{position:absolute;inset:0;display:flex;flex-direction:column;justify-content:space-between;overflow:hidden}}
.stage.paper{{background:{p['paper']};color:{p['ink']}}}
.stage.ink{{background:{p['ink']};color:{p['paper']}}}
.stage.ink .src{{color:{p['mute']}}}
.stage.accent{{background:{p['accent']};color:{_choose_ink(p['accent'], p)}}}
.stage.accent .bigstat{{color:{p['paper']}}}
.stage.accent .hl{{background:{p['ink']};color:{p['paper']};padding:0 10px}}
.stage.accent .src{{background:{p['ink']};color:{p['paper']};padding:6px 12px}}
.stage.accent .prog i{{background:{p['ink']}}}
.stage.flagbg{{background:{p['flag']};color:{p['ink']}}}
.toprule{{height:6px;background:{p['ink']};margin-bottom:24px;flex:none;transform-origin:left center}}
.toprule.light{{background:{p['paper']}}}
.topband{{border-top:6px solid {p['ink']};padding-top:16px;flex:none;transform-origin:left center}}
.meta{{display:flex;align-items:center;gap:16px;margin-bottom:12px}}
.kicker{{display:inline-block;align-self:flex-start;background:{p['ink']};color:{p['paper']};font-family:'Geist Mono',Menlo,monospace;font-size:20px;font-weight:700;letter-spacing:0.08em;padding:7px 14px;text-transform:uppercase}}
.kicker.dark{{background:{p['ink']};color:{p['flag']}}}
.idx{{font-family:'Geist Mono',Menlo,monospace;font-size:20px;font-weight:700;color:{p['accent']}}}
.src{{margin-left:auto;font-family:'Geist Mono',Menlo,monospace;font-size:20px;color:{p['grey']}}}
.headrow{{display:flex;align-items:center;justify-content:space-between;gap:24px}}
h1{{font-weight:700;line-height:1;letter-spacing:-0.012em;word-spacing:0.05em;text-wrap:balance}}
.hl{{color:{p['accent']}}}
.flagbg .hl{{background:{p['ink']};color:{p['flag']};padding:0 8px}}
.dpill{{flex:none;background:{p['accent']};color:{p['paper']};font-family:'Geist Mono',Menlo,monospace;font-size:24px;font-weight:700;padding:10px 18px;letter-spacing:0.02em;white-space:nowrap}}
.geography{{gap:30px}}
.geography *{{animation-play-state:paused!important}}
.geography h1{{font-size:clamp(64px,8.6vmin,98px);line-height:1.04}}
.geography .map-note{{font-size:clamp(38px,4.7vmin,54px);line-height:1.15;letter-spacing:-.025em;text-wrap:balance}}
.geography .src{{margin-left:0}}
.geography + .proof-caption{{bottom:{margins["bottom"]}px;background:transparent;color:{p['grey']}}}
.chartbox{{flex:1;min-height:0;display:flex;align-items:center;justify-content:center;padding:8px 0}}
.edubox{{flex:1;min-height:0;display:flex;align-items:center;justify-content:center}}
.edubox>svg{{width:100%;height:100%;display:block}}
.spbadge{{align-self:flex-start;display:inline-flex;align-items:center;gap:10px;padding:7px 15px;font-family:'Geist Mono',Menlo,monospace;font-size:18px;font-weight:700;letter-spacing:0.06em;margin-bottom:8px;flex:none;border:2px solid {p['ink']}}}
.spbadge.edu{{margin-bottom:6px}}
.spdot{{width:10px;height:10px;border-radius:50%;flex:none}}
.sprole{{opacity:0.78}}
.spname{{letter-spacing:0.04em}}
.hookwrap{{flex:1;display:flex;flex-direction:column;justify-content:center;gap:24px}}
.hero{{font-weight:700;line-height:1;letter-spacing:-0.016em;word-spacing:0.05em;text-wrap:balance}}
:where(.stage:is(.pulse-delta,.pulse-callout)) .bigstat{{font-size:168px;font-weight:700;line-height:0.88;letter-spacing:-0.025em;color:{p['accent']}}}
:where(.stage.pulse-flag) .choices{{display:flex;gap:16px;margin-top:12px}}
:where(.stage.pulse-flag) .choice{{font-family:'Geist Mono',Menlo,monospace;font-size:32px;font-weight:700;padding:10px 22px;border:4px solid {p['ink']};text-transform:uppercase}}
:where(.stage.pulse-flag) .choice.on{{background:{p['ink']};color:{p['flag']}}}
:where(.stage.pulse-stamp) .srows{{flex:1;display:flex;flex-direction:column;justify-content:center;gap:22px}}
:where(.stage.pulse-stamp) .srow{{display:flex;align-items:center;justify-content:space-between;border-top:2px solid rgba(242,240,234,0.22);padding-top:18px}}
:where(.stage.pulse-stamp) .sname{{font-size:52px;font-weight:700;letter-spacing:-0.012em;word-spacing:0.05em;color:{p['paper']}}}
:where(.stage.pulse-stamp) .sstate{{font-family:'Geist Mono',Menlo,monospace;font-size:28px;font-weight:700;padding:8px 18px;letter-spacing:0.06em}}
:where(.stage.pulse-stamp) .sstate.done{{background:{p['paper']};color:{p['ink']}}}
:where(.stage.pulse-stamp) .sstate.live{{background:{p['accent']};color:{p['paper']}}}
.prog{{height:6px;background:rgba(29,29,27,0.12);flex:none;margin-top:8px;overflow:hidden}}
.prog.light{{background:rgba(242,240,234,0.18)}}
.prog i{{display:block;height:100%;background:{p['accent']}}}
"""

    if profile == "v11" and any((w, h) == ASPECT_DIMS[a] for a in BLEED_ASPECTS):
        css += """
.stage.has-plate .topband{display:flex;align-items:flex-end;height:132px;padding:0;border:0}
.stage.has-plate .plate{outline:1px solid #93887866!important;box-shadow:none!important;border-radius:0}
.stage.pulse-proof .card.proof{padding:0;border:0;background:none;box-shadow:none;gap:16px;border-radius:0}
.stage.pulse-proof .card.proof .band{flex:none;padding:0 4%;gap:8px;border:0}
.stage.pulse-proof .card.proof .media[data-fit]{flex:0 1 auto;aspect-ratio:var(--ratio)}
.stage.pulse-proof .card.proof .mid{font-size:5.4cqw;overflow-wrap:anywhere;text-wrap:balance}
.stage.pulse-proof .card.proof .media{background:none;box-shadow:none;border-radius:0;outline:0}
"""
    if not style:
        return css + MOTION_CSS + """
.stage .card{flex:1;min-height:0;aspect-ratio:auto;justify-content:center}
.stage.type-poster.paper,.stage.type-poster.flagbg{background:#f6f2e9;color:#161716}
.stage.type-poster.accent{background:#ff572c;color:#161716}
.stage.type-poster.ink{background:#171916;color:#f6f2e9}
"""
    from .pages import CSS
    panel = " ".join(f"{margins[side] - 32}px" for side in ("top", "right", "bottom", "left"))
    theme = STYLES[style].stylesheet()
    if motif_for(style).illustrated:
        # These scenes cut in, so their title and axes are already arriving on the first frame. A delta still counts up to its title.
        layers = MOTION_CSS + theme + ".stage:not(.pulse-delta) :is(.mask-clip>:is(h1,.hero),.chartbox){animation-delay:-.07s!important}"
    else:
        layers = theme + MOTION_CSS
    return CSS + css + layers + f"""
.stage{{--panel:{panel}}}
.stage .card{{flex:1;min-height:0;aspect-ratio:auto;justify-content:center}}
.stage .card:not(.proof,.split){{padding:4%;container-type:size}}
.stage .card pre{{font-size:min(3.7cqw,7cqh)}}
.stage .card .media{{cursor:default}}
"""


PAGE_SEEK_JS = MOTION_SEEK_JS
DEMO_CSS = Path(__file__).with_name("demo.css").read_text()


# ---------------------------------------------------------------------------
# Minimal Chrome DevTools Client + Audio Pipeline + Native MP4 Renderer
# ---------------------------------------------------------------------------

class _ChromeCDP:
    def __init__(self, chrome: str, width: int, height: int, *, webgpu: bool = False, work: Path | None = None):
        self.profile: str | None = None
        self.process: subprocess.Popen | None = None
        self.sock: socket.socket | None = None
        try:
            self.profile = tempfile.mkdtemp(prefix="pulse-v11-chrome-", dir=work)
            gpu = ["--enable-gpu", "--enable-unsafe-webgpu"] if webgpu else ["--disable-gpu"]
            self.process = subprocess.Popen(
                [
                    chrome,
                    "--headless=new",
                    *gpu,
                    "--disable-webgl",
                    "--disable-partial-raster",
                    "--hide-scrollbars",
                    "--no-first-run",
                    "--remote-debugging-port=0",
                    f"--user-data-dir={self.profile}",
                    f"--window-size={width},{height}",
                    "about:blank",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            port_file = Path(self.profile) / "DevToolsActivePort"
            deadline = time.time() + 20
            while not (port_file.exists() and len(port_file.read_text().splitlines()) == 2):
                if self.process.poll() is not None:
                    raise RuntimeError(f"Chrome exited early with status {self.process.returncode}")
                if time.time() > deadline:
                    raise RuntimeError("Chrome did not open its DevTools port")
                time.sleep(0.05)
            port, path = port_file.read_text().splitlines()
            self.sock = socket.create_connection(("127.0.0.1", int(port)), timeout=20)
            key = base64.b64encode(os.urandom(16)).decode()
            self.sock.sendall(
                f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode()
            )
            self.buffer = b""
            while b"\r\n\r\n" not in self.buffer:
                chunk = self.sock.recv(4096)
                if not chunk:
                    raise RuntimeError("Chrome closed DevTools socket during handshake")
                self.buffer += chunk
            self.sock.settimeout(None)
            self.buffer = self.buffer.split(b"\r\n\r\n", 1)[1]
            self.next_id = 0
            self.session = None
            target = self.call("Target.createTarget", {"url": "about:blank"})["targetId"]
            self.session = self.call("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]
            self.call("Emulation.setDeviceMetricsOverride", {"width": width, "height": height, "deviceScaleFactor": 1, "mobile": False})
        except BaseException:
            self.close()
            raise

    def _read(self, count: int) -> bytes:
        while len(self.buffer) < count:
            chunk = self.sock.recv(1 << 20)
            if not chunk:
                raise RuntimeError("Chrome closed DevTools socket")
            self.buffer += chunk
        data, self.buffer = self.buffer[:count], self.buffer[count:]
        return data

    def _message(self) -> dict:
        payload = b""
        while True:
            head = self._read(2)
            length = head[1] & 0x7F
            if length == 126:
                length = struct.unpack(">H", self._read(2))[0]
            elif length == 127:
                length = struct.unpack(">Q", self._read(8))[0]
            data = self._read(length)
            opcode = head[0] & 0x0F
            if opcode == 9:
                self._frame(data, 10)
                continue
            if opcode == 8:
                raise RuntimeError("Chrome closed DevTools socket")
            payload += data
            if head[0] & 0x80:
                return json.loads(payload)

    def _frame(self, data: bytes, opcode: int = 1):
        mask = os.urandom(4)
        size = len(data)
        head = bytes([0x80 | opcode]) + (
            bytes([0x80 | size]) if size < 126 else bytes([0xFE]) + struct.pack(">H", size) if size < 65536
            else bytes([0xFF]) + struct.pack(">Q", size)
        )
        self.sock.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def call(self, method: str, params: dict | None = None) -> dict:
        self.next_id += 1
        req = {"id": self.next_id, "method": method, "params": params or {}}
        if self.session:
            req["sessionId"] = self.session
        self._frame(json.dumps(req).encode())
        while True:
            reply = self._message()
            if reply.get("id") == self.next_id:
                if "error" in reply:
                    raise RuntimeError(f"{method}: {reply['error']}")
                return reply["result"]

    def evaluate(self, expression: str):
        res = self.call("Runtime.evaluate", {"expression": expression, "awaitPromise": True, "returnByValue": True})
        if "exceptionDetails" in res:
            raise RuntimeError(f"page script error: {res['exceptionDetails'].get('text')}")
        return res["result"].get("value")

    def open(self, page: Path):
        self.call("Page.navigate", {"url": page.as_uri()})
        deadline = time.time() + 20
        ready = f"location.pathname.endsWith('{page.name}') && document.readyState === 'complete' ? (window.studioError || window.ready) : 0"
        while (state := self.evaluate(ready)) != 1:
            if isinstance(state, str):
                raise RuntimeError(f"WebGPU stage: {state}")
            if time.time() > deadline:
                raise RuntimeError(f"page did not become ready: {page}")
            time.sleep(0.02)

    def shot(self, out: Path):
        data = self.call("Page.captureScreenshot", {"format": "png", "optimizeForSpeed": True})["data"]
        out.write_bytes(base64.b64decode(data))

    def close(self):
        try:
            if self.sock is not None:
                try:
                    self.sock.close()
                except OSError:
                    pass
                self.sock = None
        finally:
            try:
                if self.process is not None:
                    if self.process.poll() is None:
                        try:
                            self.process.terminate()
                        except OSError:
                            pass
                        try:
                            self.process.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            try:
                                self.process.kill()
                            except OSError:
                                pass
                            try:
                                self.process.wait(timeout=5)
                            except subprocess.TimeoutExpired:
                                pass
                    self.process = None
            finally:
                if self.profile is not None:
                    shutil.rmtree(self.profile, ignore_errors=True)
                    self.profile = None


def _run(cmd: list, stdin: str | None = None):
    res = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, input=stdin)
    if res.returncode != 0:
        raise RuntimeError(f"command failed: {' '.join(str(c) for c in cmd)[:400]}\n{res.stderr[-1500:]}")
    return res


def _synth_voices(cards: list[dict], voice_name: str, tempo: float, engine: str | None, work: Path) -> str:
    return _audio_synth_voices(cards, voice_name, tempo, engine, work)


def _dolly_plate(card: dict, work: Path, index: int, frames: int, aspect: str, profile: str) -> str:
    """Move the plate into the seekable stage so a dolly moves footage and typography together."""
    w, h = ASPECT_DIMS[aspect]
    x, y, pw, ph = plate_rect(card, aspect, profile)
    folder = work / f"plate_{index}"
    folder.mkdir()
    filters = plate_filter(card, aspect, profile, f"crop={pw}:{ph}:{x}:{y}:exact=1,format=rgb24", fps=FPS)
    _run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=s={w}x{h}:r={FPS}",
          *filters, "-frames:v", frames, "-start_number", 0, folder / "%04d.png"])
    return (f"<img data-frames='{frames}' data-fps='{FPS}' data-folder='{folder.name}' "
            "style='display:block;width:100%;height:100%'>")


@contextmanager
def _rendering_beat(entry: dict):
    card = entry["card"]
    name = card.get("title") or card.get("text") or card["type"]
    try:
        yield
    except Exception as error:
        raise ValueError(f"beat {entry['index'] + 1} ({name}): {error}") from error


class DurationBudgetError(ValueError):
    """The audio-locked timeline is outside the requested duration range."""


def narration_timeline(cards: list[dict], engineering: bool, paced: bool) -> tuple[list[dict], int]:
    """Resolve the shared render and interchange clock after measuring the takes."""
    proof_claims = cards[0].get("proves", [])
    for n, claim in enumerate(proof_claims, 1):
        cards[n]["proof_caption"] = f"{n}/{len(proof_claims)}   {claim}"
    if proof_claims:
        cards[1]["transition"] = "cut"
    timeline: list[dict] = []
    cursor = 0
    for idx, card in enumerate(cards):
        closing = bool(proof_claims) and idx == len(cards) - 1 and card["type"] == "callout"
        if "proves" in card:
            sec = MAX_COVER_SECONDS
            if card.get("_voice_seconds", 0) > sec:
                raise ValueError("proof narration exceeds three seconds. Shorten it or move it to the first demonstration.")
        elif engineering and card.get("_voice_seconds"):
            sec = documentary.narration_seconds(card["type"], card["_voice_seconds"],
                                                kinetic=bool(card.get("motion") or card.get("plate") == "clip"))
        elif paced and card.get("_voice_seconds"):
            breath = 0.45 if idx == len(cards) - 1 else 0.30
            sec = max(swiss_minimum(card["type"]), card["_voice_seconds"] + breath)
        elif card.get("_voice_seconds"):
            sec = swiss_beat_seconds(card["type"], card["_voice_seconds"])
        else:
            sec = float(card.get("seconds", swiss_minimum(card["type"])))
        frames = (math.ceil(sec * FPS - 1e-6) if paced or engineering else round(sec * FPS / GRID) * GRID)
        dolly_plate = card.get("plate") and (idx == 0 or any(m["kind"] == "camera_dolly" for m in card.get("motion", [])))
        # Capture full beat motion so animated numbers, SVG draws, pulsing dots, ambient drift,
        # and progress rails stay alive across the entire beat with zero dead frozen frames.
        motion_frames = 1 if "proves" in card or closing else frames
        if closing:
            card["transition"] = "cut"
        timeline.append({
            "index": idx,
            "card": card,
            "start": cursor,
            "frames": frames,
            "seconds": frames / FPS,
            "motion": motion_frames,
            "dolly_plate": dolly_plate,
        })
        cursor += frames
    return timeline, cursor


def render_v11_video(
    lowered_deck: dict,
    out_path: Path,
    *,
    aspect: str,
    engine: str | None = None,
    profile: str = "v11",
    playwright: bool = False,
    shutter_samples: int = 1,
    duration_budget: tuple[float, float] | None = None,
    measured_pacing: bool = False,
    exact_budget: bool = False,
    picture_timeline: list[dict] | None = None,
) -> dict:
    """Render a Pulse v1 deck (with data-viz primitives & safe-margin profiles) to 60fps H.264 MP4."""
    began = time.time()
    w, h = ASPECT_DIMS[aspect]
    chrome = next((c for c in CHROME_CANDIDATES if Path(c).exists() or shutil.which(c)), None)
    if not chrome and not playwright:
        raise RuntimeError("Google Chrome or Chromium is required to render Pulse v1 video")

    style = lowered_deck.get("style")
    engineering = style == documentary.STYLE
    cards = [dict(c) for c in lowered_deck["cards"]]
    if engineering:
        for card in cards:
            card.setdefault("enter", "cut")
    voice_cfg = lowered_deck.get("voice", {})
    voice_name = voice_cfg.get("name", "af_heart")
    tempo = float(voice_cfg.get("tempo", 1.65))
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix=".pulse-render-", dir=out_path.parent.resolve()) as tmp:
        work = Path(tmp)
        paced = measured_pacing
        if picture_timeline is None:
            voice_label = (_audio_synth_voices(cards, voice_name, tempo, engine, work, require_voxcpm2=True)
                           if paced else _synth_voices(cards, voice_name, tempo, engine, work))
            timeline, cursor = narration_timeline(cards, engineering, paced)
        else:
            # The bundle already measured the takes and aligned the words. Do not
            # synthesize again or quantize the clock a second time.
            timeline = [dict(entry, card=card) for entry, card in zip(picture_timeline, cards, strict=True)]
            cursor = sum(entry["frames"] for entry in timeline)
        speaker_order = list(dict.fromkeys(sp for c in cards if (sp := _card_host(c))))
        proof_claims = cards[0].get("proves", [])
        if exact_budget and duration_budget and not duration_budget[0] <= cursor / FPS <= duration_budget[1]:
            raise DurationBudgetError(
                f"measured duration {cursor / FPS:.2f}s is outside the deck budget "
                f"{duration_budget[0]:g}s..{duration_budget[1]:g}s"
            )
        if duration_budget:
            check_runtime(cursor / FPS, duration_budget)
        attach_shots(timeline, aspect, profile, strict=paced)
        for e in timeline:
            with _rendering_beat(e):
                image = (_dolly_plate(e["card"], work, e["index"], e["frames"], aspect, profile)
                         if e["dolly_plate"] else "")
                if proof_claims and e is timeline[-1] and e["card"]["type"] == "callout":
                    e["body"] = cover_html(e["card"], "", closing=True)
                else:
                    e["body"] = _card_html(e["card"], aspect, profile, e["index"], len(cards), e["seconds"], style=style,
                                                     speaker_order=speaker_order, structured=True, plate_image=image,
                                                     shutter_samples=shutter_samples)
                if (caption := e["card"].get("proof_caption")) and e["card"]["type"] not in WELCH_KINDS:
                    e["body"] += f'<div class="proof-caption">{esc(caption)}</div>'

        opening = timeline[0]
        if opening["card"].get("_layer"):
            # A reusable drawing has no deck-level poster or progress rail.
            pass
        elif "proves" in opening["card"]:
            opening["body"] = cover_html(opening["card"], lowered_deck.get("title", ""))
        elif opening["card"]["type"] == "hook" and not (engineering and opening["card"].get("plate") == "clip"):
            opening["body"] += _cover(opening["card"], lowered_deck.get("title", ""), style, aspect, profile)
        total_frames = cursor
        xfade_graph, transition_plan = build_xfade_filter(
            timeline, fps=FPS, default_enabled=not motif_for(style).illustrated,  # Two full-page drawings sliding past each other strobe.
        )
        for idx, e in enumerate(timeline):
            e["transition"] = transition_plan[idx]["transition"]
            e["pad_tail_frames"] = transition_plan[idx]["pad_tail_frames"]

        page_css = _page_css(w, h, style, profile) + DEMO_CSS + COVER_CSS
        if proof_claims and aspect == "3:4":
            # Reserve space for the numbered proof line inside the safe area.
            page_css += """
            .stage:not(.geography):has(+ .proof-caption){bottom:64px}
            .stage:not(.geography) + .proof-caption{bottom:64px}
            """

        def _capture_batch(entries: list[dict]):
            if not entries:
                return
            with ExitStack() as stack:
                webgpu = any(e["card"]["type"] in WELCH_KINDS for e in entries)
                if playwright:
                    from .demo_capture import chromium
                    page = stack.enter_context(chromium(webgpu=webgpu)).new_page(viewport={"width": w, "height": h})
                else:
                    browser = _ChromeCDP(chrome, w, h, webgpu=webgpu, work=work)
                    stack.callback(browser.close)
                for e in entries:
                    with _rendering_beat(e):
                        html_file = work / f"card_{e['index']:02d}.html"
                        html_file.write_text(
                            f"<!doctype html><meta charset='utf-8'><script>{WEBGL_AUDIT}</script><style>{page_css}</style>"
                            f"<body>{e['body']}<script>{PAGE_SEEK_JS}</script></body>"
                        )
                        fdir = work / f"frames_{e['index']:02d}"
                        fdir.mkdir(exist_ok=True)
                        if playwright:
                            page.goto(html_file.as_uri())
                            page.wait_for_function("window.ready === 1 || !!window.studioError")
                            if error := page.evaluate("window.studioError"):
                                raise RuntimeError(f"WebGPU stage: {error}")
                        else:
                            browser.open(html_file)
                        studio = e["card"]["type"] in WELCH_KINDS
                        lead = 0 if studio or e["index"] == 0 or e["card"].get("motion") or e["card"]["type"] in DEMO_KINDS else LEAD
                        for n in range(e["motion"]):
                            seek = f"window.seek({lead} + {n}/{FPS})"
                            frame = fdir / f"{n:04d}.png"
                            if studio:
                                # The studio composites WebGPU and annotations onto a single opaque canvas.
                                capture = f"({seek}, document.querySelector('[data-welch]').toDataURL('image/jpeg', .99).split(',')[1])"
                                encoded = page.evaluate(capture) if playwright else browser.evaluate(capture)
                                frame.with_suffix(".jpg").write_bytes(base64.b64decode(encoded))
                            elif playwright:
                                page.evaluate(seek)
                                page.screenshot(path=frame)
                            else:
                                browser.evaluate(seek)
                                browser.shot(frame)
                        evaluate = page.evaluate if playwright else browser.evaluate
                        if evaluate("window.pulseWebGLAttempts"):
                            raise ValueError("WebGL was requested; WebGPU required")
                        e["frames_dir"] = fdir

        workers = min(4, max(1, len(timeline)))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futs = [pool.submit(_capture_batch, timeline[k::workers]) for k in range(workers)]
            for fut in futs:
                fut.result()

        enc = [
            "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
            "-profile:v", "high", "-pix_fmt", "yuv420p", "-chroma_sample_location", "left",
            "-g", str(FPS), "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-an",
        ]
        yuv = "scale=in_range=full:out_range=tv:out_color_matrix=bt709:flags=lanczos,format=yuv420p,setsar=1"

        def _encode_seg(e: dict):
            with _rendering_beat(e):
                seg = work / f"seg_{e['index']:02d}.mp4"
                pattern = "%04d.jpg" if e["card"]["type"] in WELCH_KINDS else "%04d.png"
                seg_frames = e["frames"] + e["pad_tail_frames"]
                filters = ["-vf", f"tpad=stop_mode=clone:stop=-1,{yuv}"]
                if e["card"].get("plate") and not e["dolly_plate"]:
                    filters = plate_filter(
                        e["card"], aspect, profile, yuv,
                        duration_s=seg_frames / FPS, fps=FPS, ken_burns=not engineering and not (
                            profile == "v11" and aspect in BLEED_ASPECTS and e["card"]["type"] == "proof"),
                    )
                _run([
                    "ffmpeg", "-v", "error", "-y",
                    "-framerate", str(FPS), "-start_number", "0", "-i", e["frames_dir"] / pattern,
                    *filters,
                    "-frames:v", str(seg_frames), *enc, seg,
                ])
                e["segment"] = seg

        with ThreadPoolExecutor(max_workers=workers) as pool:
            list(pool.map(_encode_seg, timeline))

        silent = picture_timeline is not None
        audio_input = [] if silent else ["-i", master_narration(timeline, total_frames, work, fps=FPS)]
        audio_output = ["-an"] if silent else ["-c:a", "aac", "-b:a", "256k", "-ar", str(SR)]
        transitions_used = [e["transition"] for e in timeline[1:] if e["transition"] != "cut"]

        staged_mp4 = work / out_path.name
        if xfade_graph:
            seg_inputs = []
            for e in timeline:
                seg_inputs += ["-i", e["segment"]]
            audio_idx = len(timeline)
            _run([
                "ffmpeg", "-v", "error", "-y",
                *seg_inputs,
                *audio_input,
                "-filter_complex", xfade_graph,
                "-map", "[vout]", *([] if silent else ["-map", f"{audio_idx}:a"]),
                "-frames:v", str(total_frames),
                "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
                "-profile:v", "high", "-pix_fmt", "yuv420p", "-chroma_sample_location", "left",
                "-g", str(FPS), "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                *audio_output,
                "-movflags", "+faststart", staged_mp4,
            ])
        else:
            listing = work / "concat.txt"
            # Use the frame counts we encoded. Inferred MP4 durations can shift
            # the next segment by a fraction of a frame at a hard cut.
            listing.write_text("".join(
                f"file '{e['segment']}'\nduration {e['frames'] / FPS:.9f}\n"
                for e in timeline
            ))
            _run([
                "ffmpeg", "-v", "error", "-y",
                "-f", "concat", "-safe", "0", "-i", listing,
                *audio_input,
                "-c:v", "copy", *audio_output,
                "-movflags", "+faststart", staged_mp4,
            ])

        if silent:
            os.replace(staged_mp4, out_path)
            return {"frames": total_frames, "webgl_contexts": 0, "transitions": transitions_used}

        # Contact sheet
        contact = out_path.with_name(out_path.stem + "-contact.png")
        staged_contact = work / contact.name
        picks = [e["start"] + min(e["frames"] - 1, round(e["frames"] * 0.78)) for e in timeline]
        cols = min(4, len(picks))
        rows = math.ceil(len(picks) / cols)
        select = "+".join(f"eq(n,{n})" for n in picks)
        tile_w = 768 if w > h else 432
        tile_h = 432 if w > h else round(432 * h / w / 2) * 2
        _run([
            "ffmpeg", "-v", "error", "-y", "-i", staged_mp4,
            "-vf", f"select='{select}',scale={tile_w}:{tile_h}:flags=lanczos,tile={cols}x{rows}:padding=12:margin=12:color=0xf2f0ea",
            "-fps_mode", "vfr", "-frames:v", "1", "-update", "1", staged_contact,
        ])

        poster = inspect_frame(staged_mp4)
        if not poster["ok"]:
            raise ValueError(f"opening poster failed: {poster['error']}")
        lufs, peak = _loudness(staged_mp4)
        black_check = ""
        if not paced:  # Ship measures black frames with vforge.
            scan = _run(["ffmpeg", "-nostdin", "-v", "info", "-xerror", "-i", staged_mp4,
                         "-map", "0:v:0", "-vf", "blackframe=amount=98:threshold=38", "-f", "null", "-"])
            black_frames = len(re.findall(r"Parsed_blackframe[^\n]*?frame:\d+", scan.stderr))
            black_check = f" black:{black_frames}"
        os.replace(staged_contact, contact)
        os.replace(staged_mp4, out_path)
        measured = [{"kind": e["card"]["type"], "start": round(e["start"] / FPS, 2), "seconds": round(e["seconds"], 2),
                     **({"capture": e["capture"], "inputs": e["inputs"]} if "capture" in e else {}),
                     **({"id": e["card"]["id"], "frame": e["start"], "frames": e["frames"],
                         "voice_seconds": e["card"].get("_voice_seconds", 0)} if paced else {})} for e in timeline]
        elapsed = round(time.time() - began, 1)
        return {
            "ok": True,
            "contact": contact,
            "measured": measured,
            "receipt": {
                "ok": "1",
                "mp4": str(out_path),
                "contact": str(contact),
                "video": f"{w}x{h}@{FPS}",
                **({"shutter_samples": str(shutter_samples)} if shutter_samples > 1 else {}),
                "seconds": f"{total_frames / FPS:.2f}",
                "cards": str(len(timeline)),
                "audio": f"lufs:{lufs:.1f}",
                "peak": f"{peak:.1f}",
                "voice": voice_label,
                "profile": profile,
                **({"style": style} if style else {}),
                "transitions": f"{len(transitions_used)}:{','.join(transitions_used) or 'cut'}",
                "checks": "decode:0",
                "poster": poster,
                "webgl_contexts": 0,
                "render_s": f"{elapsed}",
            },
            "log": (
                f"ok=1 mp4={out_path} contact={contact} profile={profile} "
                f"video={w}x{h}@{FPS} seconds={total_frames / FPS:.2f} cards={len(timeline)} "
                f"transitions={len(transitions_used)} "
                f"audio=lufs:{lufs:.1f} peak:{peak:.1f} voice={voice_label} "
                f"checks=decode:0{black_check} render_s={elapsed}"
            ),
        }
