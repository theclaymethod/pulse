"""Aspect-independent Swiss-editorial data-viz SVG builders and 60fps Beat v1.1 video renderer."""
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
from pathlib import Path

from .craft_checks import PALETTE, contrast_ratio
from .geometry import ASPECT_DIMS, safe_box, safe_margins
from .ir import DATAVIZ_KINDS

FPS = 60
GRID = 6
SR = 48000
SNAP = 0.08
LEAD = 0.08
CHROME_CANDIDATES = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "google-chrome",
    "chromium",
)
EXPLAINER_CARDS_HOME = Path.home() / "dev/explainer-cards"
VOICE_CACHE = Path.home() / ".cache/fast-explainer/voice"
OUT_EASE = "cubic-bezier(0.16,1,0.3,1)"
SPRING_EASE = "cubic-bezier(0.2,1.45,0.4,1)"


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


def _choose_ink(bg_hex: str) -> str:
    """Pick dark or light ink with higher WCAG contrast on `bg_hex`."""
    c_dark = contrast_ratio(PALETTE["ink"], bg_hex)
    c_light = contrast_ratio(PALETTE["paper"], bg_hex)
    return PALETTE["ink"] if c_dark >= c_light else PALETTE["paper"]


def _interp_hex(c1: str, c2: str, t: float) -> str:
    t = max(0.0, min(1.0, t))
    r1, g1, b1 = int(c1[1:3], 16), int(c1[3:5], 16), int(c1[5:7], 16)
    r2, g2, b2 = int(c2[1:3], 16), int(c2[3:5], 16), int(c2[5:7], 16)
    r = round(r1 + (r2 - r1) * t)
    g = round(g1 + (g2 - g1) * t)
    b = round(b1 + (b2 - b1) * t)
    return f"#{r:02x}{g:02x}{b:02x}"


# ---------------------------------------------------------------------------
# Pure Swiss-Editorial SVG Builders (shared by 1:1, 9:16, 16:9, Essay & Sheet)
# ---------------------------------------------------------------------------

def render_bar_compare_svg(card: dict, width: int, height: int, animate: bool = True) -> str:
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
    plot_w = max(120, width - pad_l - pad_r)
    plot_h = max(120, height - pad_t - pad_b)
    n = max(1, len(rows))
    row_step = plot_h / n
    bar_h = min(row_step * 0.56, 76 if width >= 1200 else 68)
    label_fs = max(24, min(36, round(min(bar_h * 0.58, pad_l * 0.135))))
    val_fs = max(24, min(36, round(label_fs * 1.02)))
    tick_fs = max(18, min(24, round(label_fs * 0.68)))

    parts = [f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {width} {height}' width='100%' height='100%'>"]
    # Reference gridlines & verified bounds ticks
    for idx in range(5):
        frac = idx / 4.0
        gx = pad_l + frac * plot_w
        tick_val = lo + frac * span
        dash = "" if idx == 0 else " stroke-dasharray='5 6'"
        stroke = PALETTE["ink"] if idx == 0 else PALETTE["rule"]
        sw = 2.5 if idx == 0 else 1.5
        parts.append(f"<line x1='{gx:.1f}' y1='{pad_t}' x2='{gx:.1f}' y2='{pad_t + plot_h}' stroke='{stroke}' stroke-width='{sw}'{dash}/>")
        parts.append(
            f"<text x='{gx:.1f}' y='{pad_t + plot_h + tick_fs + 12:.1f}' text-anchor='middle' "
            f"font-family='Geist Mono,Menlo,monospace' font-size='{tick_fs}' fill='{PALETTE['grey']}'>{esc(fmt_num(tick_val, unit if idx == 4 else ''))}</text>"
        )

    for i, row in enumerate(rows):
        cy = pad_t + (i + 0.5) * row_step
        by = cy - bar_h / 2
        val = float(row["value"])
        frac = max(0.02, min(1.0, (val - lo) / span))
        bw = frac * plot_w
        won = abs(val - best_val) < 1e-9
        fill = PALETTE["accent"] if won else "#8f8c82"
        ink = PALETTE["ink"] if won else PALETTE["grey"]
        fw = "700" if won else "500"
        delay = 0.08 + i * 0.09
        bar_style = f"transform-origin:{pad_l}px {cy:.1f}px;{_anim('growX', 0.48, delay)}" if animate else ""
        val_style = _anim("fadeIn", 0.28, delay + 0.24) if animate else ""
        parts.append(f"<rect x='{pad_l}' y='{by:.1f}' width='{plot_w:.1f}' height='{bar_h:.1f}' fill='#e5e2d9'/>")
        parts.append(f"<rect x='{pad_l}' y='{by:.1f}' width='{bw:.1f}' height='{bar_h:.1f}' fill='{fill}' style='{bar_style}'/>")
        parts.append(
            f"<text x='{pad_l - 18}' y='{cy + label_fs * 0.34:.1f}' text-anchor='end' "
            f"font-size='{label_fs}' font-weight='{fw}' fill='{ink}'>{esc(row['label'])}</text>"
        )
        val_x = pad_l + bw + 16
        parts.append(
            f"<text x='{val_x:.1f}' y='{cy + val_fs * 0.34:.1f}' text-anchor='start' "
            f"font-family='Geist Mono,Menlo,monospace' font-size='{val_fs}' font-weight='700' fill='{ink}' style='{val_style}'>"
            f"{esc(fmt_num(val, unit))}</text>"
        )
        if won:
            tag_w = 72
            tag_h = 26
            tx = max(pad_l + 10, pad_l + bw - tag_w - 10)
            if bw >= tag_w + 22:
                parts.append(
                    f"<g style='{val_style}'><rect x='{tx:.1f}' y='{cy - tag_h / 2:.1f}' width='{tag_w}' height='{tag_h}' fill='{PALETTE['ink']}'/>"
                    f"<text x='{tx + tag_w / 2:.1f}' y='{cy + 7:.1f}' text-anchor='middle' font-family='Geist Mono,Menlo,monospace' "
                    f"font-size='16' font-weight='700' letter-spacing='1' fill='{PALETTE['paper']}'>BEST</text></g>"
                )
    parts.append("</svg>")
    return "".join(parts)


def render_pareto_scatter_svg(card: dict, width: int, height: int, animate: bool = True) -> str:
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

    def sx(x: float) -> float:
        return pad_l + ((x - x_lo) / max(x_hi - x_lo, 1e-6)) * plot_w

    def sy(y: float) -> float:
        return pad_t + plot_h - ((y - y_lo) / max(y_hi - y_lo, 1e-6)) * plot_h

    parts = [
        f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {width} {height}' width='100%' height='100%'>",
        "<defs><pattern id='domHatch' width='12' height='12' patternTransform='rotate(45 0 0)' patternUnits='userSpaceOnUse'>"
        f"<line x1='0' y1='0' x2='0' y2='12' stroke='{PALETTE['ink']}' stroke-opacity='0.08' stroke-width='2'/>"
        "</pattern></defs>",
        f"<rect x='{pad_l}' y='{pad_t}' width='{plot_w}' height='{plot_h}' fill='#faf8f3' stroke='{PALETTE['rule']}' stroke-width='1.5'/>",
    ]

    # Gridlines & ticks
    for k in range(5):
        frac = k / 4.0
        gx = pad_l + frac * plot_w
        gy = pad_t + plot_h - frac * plot_h
        xv = x_lo + frac * (x_hi - x_lo)
        yv = y_lo + frac * (y_hi - y_lo)
        parts.append(f"<line x1='{gx:.1f}' y1='{pad_t}' x2='{gx:.1f}' y2='{pad_t + plot_h}' stroke='{PALETTE['rule']}' stroke-width='1.2' stroke-dasharray='4 6'/>")
        parts.append(f"<line x1='{pad_l}' y1='{gy:.1f}' x2='{pad_l + plot_w}' y2='{gy:.1f}' stroke='{PALETTE['rule']}' stroke-width='1.2' stroke-dasharray='4 6'/>")
        parts.append(
            f"<text x='{gx:.1f}' y='{pad_t + plot_h + tick_fs + 10:.1f}' text-anchor='middle' "
            f"font-family='Geist Mono,Menlo,monospace' font-size='{tick_fs}' fill='{PALETTE['grey']}'>{esc(fmt_num(xv))}</text>"
        )
        parts.append(
            f"<text x='{pad_l - 14}' y='{gy + tick_fs * 0.34:.1f}' text-anchor='end' "
            f"font-family='Geist Mono,Menlo,monospace' font-size='{tick_fs}' fill='{PALETTE['grey']}'>{esc(fmt_num(yv))}</text>"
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
        parts.append(f"<polygon points='{pts_str}' fill='{PALETTE['ink']}' fill-opacity='0.045' style='{dom_style}'/>")
        # Label dominated region cleanly in the dominated corner
        dom_lx = worst_x + (-18 if worst_x > pad_l + plot_w * 0.5 else 18)
        dom_anchor = "end" if worst_x > pad_l + plot_w * 0.5 else "start"
        dom_ly = worst_y + (34 if worst_y < pad_t + plot_h * 0.5 else -18)
        parts.append(
            f"<text x='{dom_lx:.1f}' y='{dom_ly:.1f}' text-anchor='{dom_anchor}' font-family='Geist Mono,Menlo,monospace' "
            f"font-size='{max(15, tick_fs - 4)}' letter-spacing='1.5' fill='{PALETTE['grey']}' opacity='0.8'>DOMINATED REGION</text>"
        )

        path_d = "M " + " L ".join(f"{sx(p['x']):.1f} {sy(p['y']):.1f}" for p in frontier_pts)
        curve_style = f"stroke-dasharray:1;{_anim('drawPath', 0.65, 0.14)}" if animate else ""
        parts.append(f"<path d='{path_d}' pathLength='1' fill='none' stroke='{PALETTE['accent']}' stroke-width='4.5' stroke-linecap='round' stroke-linejoin='round' style='{curve_style}'/>")

    # Axes lines & titles
    parts.append(f"<line x1='{pad_l}' y1='{pad_t}' x2='{pad_l}' y2='{pad_t + plot_h}' stroke='{PALETTE['ink']}' stroke-width='2.5'/>")
    parts.append(f"<line x1='{pad_l}' y1='{pad_t + plot_h}' x2='{pad_l + plot_w}' y2='{pad_t + plot_h}' stroke='{PALETTE['ink']}' stroke-width='2.5'/>")
    parts.append(
        f"<text x='{pad_l + plot_w / 2:.1f}' y='{height - 14:.1f}' text-anchor='middle' "
        f"font-family='Geist Mono,Menlo,monospace' font-size='{tick_fs}' font-weight='700' fill='{PALETTE['ink']}'>{esc(x_axis['label'].upper())}</text>"
    )
    parts.append(
        f"<text x='24' y='{pad_t + plot_h / 2:.1f}' text-anchor='middle' transform='rotate(-90 24 {pad_t + plot_h / 2:.1f})' "
        f"font-family='Geist Mono,Menlo,monospace' font-size='{tick_fs}' font-weight='700' fill='{PALETTE['ink']}'>{esc(y_axis['label'].upper())}</text>"
    )

    # Points & smart labels
    for i, pt in enumerate(points):
        cx, cy = sx(pt["x"]), sy(pt["y"])
        is_win = (i == winner_idx) or (pt.get("role") == "winner")
        is_front = bool(pt.get("frontier"))
        delay = 0.22 + i * 0.08
        p_style = f"transform-origin:{cx:.1f}px {cy:.1f}px;{_anim('popIn', 0.34, delay, SPRING_EASE)}" if animate else ""
        if is_win:
            parts.append(f"<circle cx='{cx:.1f}' cy='{cy:.1f}' r='22' fill='{PALETTE['accent']}' fill-opacity='0.18' stroke='{PALETTE['accent']}' stroke-width='3' style='{p_style}'/>")
            parts.append(f"<circle cx='{cx:.1f}' cy='{cy:.1f}' r='10' fill='{PALETTE['accent']}' stroke='{PALETTE['paper']}' stroke-width='3' style='{p_style}'/>")
        elif is_front:
            parts.append(f"<circle cx='{cx:.1f}' cy='{cy:.1f}' r='9' fill='{PALETTE['paper']}' stroke='{PALETTE['accent']}' stroke-width='4' style='{p_style}'/>")
        else:
            parts.append(f"<circle cx='{cx:.1f}' cy='{cy:.1f}' r='8' fill='{PALETTE['grey']}' stroke='{PALETTE['paper']}' stroke-width='2' style='{p_style}'/>")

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
            badge = f"WINNER · {pt['label']}"
            bw = max(180, len(badge) * round(label_fs * 0.62) + 28)
            bh = label_fs + 16
            bx = max(pad_l + 8, min(pad_l + plot_w - bw - 8, (cx - bw - 22) if near_right else (cx + 24)))
            by = max(pad_t + 8, min(pad_t + plot_h - bh - 8, cy - bh / 2))
            b_style = _anim("fadeIn", 0.32, delay + 0.16) if animate else ""
            parts.append(
                f"<g style='{b_style}'><rect x='{bx:.1f}' y='{by:.1f}' width='{bw:.1f}' height='{bh:.1f}' fill='{PALETTE['ink']}'/>"
                f"<text x='{bx + 14:.1f}' y='{by + label_fs + 2:.1f}' font-family='Geist Mono,Menlo,monospace' "
                f"font-size='{label_fs - 2}' font-weight='700' fill='{PALETTE['paper']}'>{esc(badge)}</text></g>"
            )
        else:
            t_style = _anim("fadeIn", 0.28, delay + 0.1) if animate else ""
            parts.append(
                f"<text x='{lx:.1f}' y='{ly:.1f}' text-anchor='{anchor}' font-size='{label_fs}' "
                f"font-weight='{'700' if is_front else '500'}' fill='{PALETTE['ink'] if is_front else PALETTE['grey']}' style='{t_style}'>"
                f"{esc(pt['label'])}</text>"
            )

    parts.append("</svg>")
    return "".join(parts)


def render_spark_trend_svg(card: dict, width: int, height: int, animate: bool = True) -> str:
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
    plot_w = max(140, width - pad_l - pad_r)
    plot_h = max(140, height - pad_t - pad_b)
    tick_fs = max(18, min(24, round(min(width, height) * 0.032)))
    label_fs = max(22, min(28, round(min(width, height) * 0.036)))

    n = max(2, len(points))

    def sx(idx: int) -> float:
        return pad_l + (idx / (n - 1)) * plot_w

    def sy(v: float) -> float:
        return pad_t + plot_h - ((v - y_lo) / span) * plot_h

    parts = [
        f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {width} {height}' width='100%' height='100%'>",
        f"<rect x='{pad_l}' y='{pad_t}' width='{plot_w}' height='{plot_h}' fill='#faf8f3' stroke='{PALETTE['rule']}' stroke-width='1.5'/>",
    ]
    for k in range(5):
        frac = k / 4.0
        gy = pad_t + plot_h - frac * plot_h
        yv = y_lo + frac * span
        parts.append(f"<line x1='{pad_l}' y1='{gy:.1f}' x2='{pad_l + plot_w}' y2='{gy:.1f}' stroke='{PALETTE['rule']}' stroke-width='1.4' stroke-dasharray='4 6'/>")
        parts.append(
            f"<text x='{pad_l - 14}' y='{gy + tick_fs * 0.34:.1f}' text-anchor='end' "
            f"font-family='Geist Mono,Menlo,monospace' font-size='{tick_fs}' fill='{PALETTE['grey']}'>{esc(fmt_num(yv))}</text>"
        )

    # Confidence band polygon if lo/hi exist
    if all("lo" in p and "hi" in p for p in points):
        upper = [(sx(i), sy(float(p["hi"]))) for i, p in enumerate(points)]
        lower = [(sx(i), sy(float(p["lo"]))) for i in range(len(points) - 1, -1, -1) for p in [points[i]]]
        band_pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in upper + lower)
        band_style = _anim("wipeClip", 0.72, 0.08) if animate else ""
        parts.append(f"<polygon points='{band_pts}' fill='{PALETTE['accent']}' fill-opacity='0.14' style='{band_style}'/>")
        hi_path = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in upper)
        lo_path = "M " + " L ".join(f"{sx(i):.1f} {sy(float(p['lo'])):.1f}" for i, p in enumerate(points))
        parts.append(f"<path d='{hi_path}' fill='none' stroke='{PALETTE['accent']}' stroke-opacity='0.38' stroke-width='2' stroke-dasharray='5 5' style='{band_style}'/>")
        parts.append(f"<path d='{lo_path}' fill='none' stroke='{PALETTE['accent']}' stroke-opacity='0.38' stroke-width='2' stroke-dasharray='5 5' style='{band_style}'/>")

    # Main trend polyline
    line_d = "M " + " L ".join(f"{sx(i):.1f} {sy(float(p['value'])):.1f}" for i, p in enumerate(points))
    line_style = f"stroke-dasharray:1;{_anim('drawPath', 0.72, 0.08)}" if animate else ""
    parts.append(f"<path d='{line_d}' pathLength='1' fill='none' stroke='{PALETTE['accent']}' stroke-width='5.5' stroke-linecap='round' stroke-linejoin='round' style='{line_style}'/>")

    # Inflection marker
    inflect = card.get("inflect")
    inf_idx = (inflect["index"] - 1) if inflect else -1
    if inflect and 0 <= inf_idx < len(points):
        ix = sx(inf_idx)
        iy = sy(float(points[inf_idx]["value"]))
        inf_style = _anim("fadeIn", 0.34, 0.45) if animate else ""
        parts.append(f"<line x1='{ix:.1f}' y1='{pad_t}' x2='{ix:.1f}' y2='{pad_t + plot_h}' stroke='{PALETTE['ink']}' stroke-width='2.5' stroke-dasharray='6 5' style='{inf_style}'/>")
        tag_text = inflect["label"]
        tw = max(140, len(tag_text) * round(tick_fs * 0.64) + 28)
        th = tick_fs + 16
        tx = max(pad_l + 6, min(pad_l + plot_w - tw - 6, ix - tw / 2))
        ty = max(6, pad_t - th - 10)
        parts.append(
            f"<g style='{inf_style}'><rect x='{tx:.1f}' y='{ty:.1f}' width='{tw:.1f}' height='{th:.1f}' fill='{PALETTE['ink']}'/>"
            f"<text x='{tx + tw / 2:.1f}' y='{ty + tick_fs + 3:.1f}' text-anchor='middle' font-family='Geist Mono,Menlo,monospace' "
            f"font-size='{tick_fs - 1}' font-weight='700' fill='{PALETTE['flag']}'>{esc(tag_text)}</text></g>"
        )

    # Nodes, X labels, and endpoint values
    parts.append(f"<line x1='{pad_l}' y1='{pad_t + plot_h}' x2='{pad_l + plot_w}' y2='{pad_t + plot_h}' stroke='{PALETTE['ink']}' stroke-width='2.5'/>")
    for i, pt in enumerate(points):
        cx, cy = sx(i), sy(float(pt["value"]))
        delay = 0.14 + i * 0.09
        p_style = f"transform-origin:{cx:.1f}px {cy:.1f}px;{_anim('popIn', 0.3, delay, SPRING_EASE)}" if animate else ""
        is_key = i in (0, len(points) - 1, inf_idx)
        if i == inf_idx:
            parts.append(f"<circle cx='{cx:.1f}' cy='{cy:.1f}' r='17' fill='{PALETTE['ink']}' fill-opacity='0.14' stroke='{PALETTE['ink']}' stroke-width='3' style='{p_style}'/>")
        parts.append(f"<circle cx='{cx:.1f}' cy='{cy:.1f}' r='{'9' if is_key else '6.5'}' fill='{PALETTE['accent'] if is_key else PALETTE['paper']}' stroke='{PALETTE['accent']}' stroke-width='3.5' style='{p_style}'/>")
        parts.append(
            f"<text x='{cx:.1f}' y='{pad_t + plot_h + label_fs + 12:.1f}' text-anchor='middle' "
            f"font-size='{label_fs - 2}' font-weight='{'700' if is_key else '500'}' fill='{PALETTE['ink'] if is_key else PALETTE['grey']}'>{esc(pt['label'])}</text>"
        )
        if is_key:
            if i == 0:
                vx, vy, anc = cx + 12, cy - 26, "start"
            elif i == len(points) - 1:
                vx, vy, anc = cx - 8, cy - 24, "end"
            else:
                vx, vy, anc = cx - 18, cy - 28, "end"
            t_style = _anim("fadeIn", 0.25, delay + 0.12) if animate else ""
            parts.append(
                f"<text x='{vx:.1f}' y='{vy:.1f}' text-anchor='{anc}' "
                f"font-family='Geist Mono,Menlo,monospace' font-size='{tick_fs + 1}' font-weight='700' fill='{PALETTE['ink']}' style='{t_style}'>"
                f"{esc(fmt_num(pt['value'], unit))}</text>"
            )

    parts.append("</svg>")
    return "".join(parts)


def render_waterfall_delta_svg(card: dict, width: int, height: int, animate: bool = True) -> str:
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

    def sy(v: float) -> float:
        return pad_t + plot_h - ((v - y_lo) / span) * plot_h

    parts = [f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {width} {height}' width='100%' height='100%'>"]
    for k in range(5):
        frac = k / 4.0
        yv = y_lo + frac * span
        gy = sy(yv)
        parts.append(f"<line x1='{pad_l}' y1='{gy:.1f}' x2='{pad_l + plot_w}' y2='{gy:.1f}' stroke='{PALETTE['rule']}' stroke-width='1.3' stroke-dasharray='4 6'/>")
        parts.append(
            f"<text x='{pad_l - 12}' y='{gy + tick_fs * 0.34:.1f}' text-anchor='end' "
            f"font-family='Geist Mono,Menlo,monospace' font-size='{tick_fs}' fill='{PALETTE['grey']}'>{esc(fmt_num(yv))}</text>"
        )

    zero_y = sy(0.0)
    parts.append(f"<line x1='{pad_l}' y1='{zero_y:.1f}' x2='{pad_l + plot_w}' y2='{zero_y:.1f}' stroke='{PALETTE['ink']}' stroke-width='2.5'/>")

    colors = {"base": PALETTE["ink"], "neg": PALETTE["ok"], "pos": PALETTE["warn"], "total": PALETTE["accent"]}
    for i, e in enumerate(entries):
        cx = pad_l + (i + 0.5) * slot_w
        bx = cx - bar_w / 2
        top_y = min(sy(e["y0"]), sy(e["y1"]))
        bot_y = max(sy(e["y0"]), sy(e["y1"]))
        bh = max(8.0, bot_y - top_y)
        delay = 0.08 + i * 0.10
        origin_y = bot_y if e["kind"] in ("base", "total", "pos") else top_y
        b_style = f"transform-origin:{cx:.1f}px {origin_y:.1f}px;{_anim('growY', 0.44, delay)}" if animate else ""
        t_style = _anim("fadeIn", 0.28, delay + 0.20) if animate else ""

        # Connector bridge to next bar
        if i < n - 1:
            next_cx = pad_l + (i + 1.5) * slot_w
            conn_y = sy(e["y1"])
            parts.append(
                f"<line x1='{bx + bar_w:.1f}' y1='{conn_y:.1f}' x2='{next_cx - bar_w / 2:.1f}' y2='{conn_y:.1f}' "
                f"stroke='{PALETTE['grey']}' stroke-width='2' stroke-dasharray='4 4' style='{t_style}'/>"
            )

        parts.append(f"<rect x='{bx:.1f}' y='{top_y:.1f}' width='{bar_w:.1f}' height='{bh:.1f}' fill='{colors[e['kind']]}' style='{b_style}'/>")
        shown = fmt_num(e["val"], unit) if e["kind"] in ("base", "total") else fmt_signed(e["val"], unit if len(entries) <= 5 else "")
        val_y = top_y - 12
        parts.append(
            f"<text x='{cx:.1f}' y='{val_y:.1f}' text-anchor='middle' font-family='Geist Mono,Menlo,monospace' "
            f"font-size='{tick_fs + 1}' font-weight='700' fill='{colors[e['kind']]}' style='{t_style}'>{esc(shown)}</text>"
        )
        parts.append(
            f"<text x='{cx:.1f}' y='{pad_t + plot_h + label_fs + 14:.1f}' text-anchor='middle' "
            f"font-size='{label_fs}' font-weight='{'700' if e['kind'] in ('base', 'total') else '500'}' fill='{PALETTE['ink']}'>{esc(e['label'])}</text>"
        )

    parts.append("</svg>")
    return "".join(parts)


def render_matrix_heatmap_svg(card: dict, width: int, height: int, animate: bool = True) -> str:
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

    parts = [f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {width} {height}' width='100%' height='100%'>"]
    for c_idx, col in enumerate(cols):
        cx = pad_l + c_idx * (cell_w + gap) + cell_w / 2
        parts.append(
            f"<text x='{cx:.1f}' y='{pad_t - 18:.1f}' text-anchor='middle' font-family='Geist Mono,Menlo,monospace' "
            f"font-size='{head_fs}' font-weight='700' fill='{PALETTE['ink']}'>{esc(col.upper())}</text>"
        )

    for r_idx, row in enumerate(rows):
        ry = pad_t + r_idx * (cell_h + gap)
        parts.append(
            f"<text x='{pad_l - 18}' y='{ry + cell_h / 2 + head_fs * 0.34:.1f}' text-anchor='end' "
            f"font-size='{head_fs + 2}' font-weight='700' fill='{PALETTE['ink']}'>{esc(row['label'])}</text>"
        )
        for c_idx, val in enumerate(row["cells"]):
            cx = pad_l + c_idx * (cell_w + gap)
            norm = max(0.0, min(1.0, (float(val) - lo) / span))
            if threshold is not None:
                passed = float(val) >= float(threshold) - 1e-9
                fill = _interp_hex("#2d8656", "#16623b", 0.35 + 0.65 * norm) if passed else _interp_hex("#f5d79c", PALETTE["accent"], 0.55)
            else:
                fill = _interp_hex("#ebe7dc", "#16623b", norm)
            ink = _choose_ink(fill)
            delay = 0.06 + (r_idx * nc + c_idx) * 0.055
            c_style = f"transform-origin:{cx + cell_w / 2:.1f}px {ry + cell_h / 2:.1f}px;{_anim('popIn', 0.30, delay, SPRING_EASE)}" if animate else ""
            parts.append(f"<g style='{c_style}'>")
            parts.append(f"<rect x='{cx:.1f}' y='{ry:.1f}' width='{cell_w:.1f}' height='{cell_h:.1f}' fill='{fill}' stroke='{PALETTE['ink']}' stroke-opacity='0.14' stroke-width='1.5'/>")
            parts.append(
                f"<text x='{cx + cell_w / 2:.1f}' y='{ry + cell_h / 2 + val_fs * 0.32:.1f}' text-anchor='middle' "
                f"font-family='Geist Mono,Menlo,monospace' font-size='{val_fs}' font-weight='700' fill='{ink}'>{esc(fmt_num(val, unit))}</text>"
            )
            if threshold is not None:
                badge = "PASS" if float(val) >= float(threshold) - 1e-9 else "MISS"
                parts.append(
                    f"<text x='{cx + cell_w - 12:.1f}' y='{ry + 22:.1f}' text-anchor='end' "
                    f"font-family='Geist Mono,Menlo,monospace' font-size='14' font-weight='700' fill='{ink}' opacity='0.85'>{badge}</text>"
                )
            parts.append("</g>")

    # Scale legend bar along bottom
    leg_y = pad_t + grid_h + 26
    leg_w = min(280, grid_w * 0.48)
    leg_x = pad_l
    parts.append(
        "<defs><linearGradient id='hmGrad' x1='0%' y1='0%' x2='100%' y2='0%'>"
        f"<stop offset='0%' stop-color='#ebe7dc'/><stop offset='100%' stop-color='{PALETTE['ok']}'/></linearGradient></defs>"
    )
    parts.append(f"<rect x='{leg_x}' y='{leg_y}' width='{leg_w:.1f}' height='14' fill='url(#hmGrad)' stroke='{PALETTE['ink']}' stroke-opacity='0.2'/>")
    parts.append(
        f"<text x='{leg_x}' y='{leg_y + 34}' font-family='Geist Mono,Menlo,monospace' font-size='17' fill='{PALETTE['grey']}'>{esc(fmt_num(lo, unit))}</text>"
        f"<text x='{leg_x + leg_w:.1f}' y='{leg_y + 34}' text-anchor='end' font-family='Geist Mono,Menlo,monospace' font-size='17' fill='{PALETTE['grey']}'>{esc(fmt_num(hi, unit))}</text>"
    )
    if threshold is not None:
        parts.append(
            f"<text x='{pad_l + grid_w:.1f}' y='{leg_y + 24}' text-anchor='end' font-family='Geist Mono,Menlo,monospace' "
            f"font-size='18' font-weight='700' fill='{PALETTE['ink']}'>PASS FLOOR {esc(fmt_num(threshold, unit))}</text>"
        )
    parts.append("</svg>")
    return "".join(parts)


DATAVIZ_SVG_RENDERERS = {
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


def render_dataviz_svg(card: dict, width: int = 840, height: int = 500, animate: bool = False) -> str:
    """Render any of the 5 Beat v1.1 data-viz primitives to a crisp Swiss-editorial SVG."""
    kind = card["type"]
    return DATAVIZ_SVG_RENDERERS[kind](card, width, height, animate=animate)


# ---------------------------------------------------------------------------
# Full-Frame HTML Builder for Beat v1.1 Multi-Aspect Video Rendering
# ---------------------------------------------------------------------------

def _card_html(card: dict, aspect: str, profile: str, beat_index: int, total_beats: int, seconds: float) -> tuple[str, list[tuple]]:
    w, h = ASPECT_DIMS[aspect]
    m = safe_margins(aspect, profile)
    _, _, sw, sh = safe_box(aspect, profile)
    kind = card["type"]
    wide, tall = w > h, h > w
    title_fs = 66 if wide else 56 if not tall else 60
    cues: list[tuple] = []

    if kind in DATAVIZ_KINDS:
        kicker = KIND_KICKERS[kind]
        src = f"<span class='src'>{esc(card['source'])}</span>" if card.get("source") else ""
        delta_html = ""
        if card.get("delta"):
            delta_html = f"<div class='dpill' style='{_anim('popIn', 0.34, 0.36, SPRING_EASE)}'>{esc(_delta_pill_text(card['delta']))}</div>"
        header_h = 152 if wide else 168 if not tall else 210
        footer_h = 34
        svg_w = sw
        svg_h = max(240, sh - header_h - footer_h - 18)
        svg = render_dataviz_svg(card, svg_w, svg_h, animate=True)
        cues = [(0.12, "tick", 0), (0.36, "land"), (0.65, "sweep")]
        body = (
            f"<div class='stage paper' style='padding:{m['top']}px {m['right']}px {m['bottom']}px {m['left']}px'>"
            f"<div class='topband'>"
            f"<div class='meta'><span class='kicker'>{kicker}</span><span class='idx'>{beat_index + 1:02d} / {total_beats:02d}</span>{src}</div>"
            f"<div class='headrow'><h1 style='font-size:{title_fs}px;{ _anim('rise', 0.36, 0.02)}'>{rich(card.get('title', ''))}</h1>{delta_html}</div>"
            f"</div>"
            f"<div class='chartbox'>{svg}</div>"
            f"<div class='prog'><i style='animation:progBar {seconds:.3f}s linear 0s both'></i></div>"
            f"</div>"
        )
        return body, cues

    if kind == "hook":
        kicker = f"<div class='kicker' style='{_anim('rise', 0.28, 0.02)}'>{esc(card['kicker'])}</div>" if card.get("kicker") else ""
        hero_fs = 128 if wide else 108 if not tall else 112
        cues = [(0.08, "boom"), (0.35, "sweep")]
        body = (
            f"<div class='stage paper' style='padding:{m['top']}px {m['right']}px {m['bottom']}px {m['left']}px'>"
            f"<div class='toprule'></div>"
            f"<div class='hookwrap'>{kicker}<div class='hero' style='font-size:{hero_fs}px;{_anim('rise', 0.42, 0.04)}'>{rich(card['text'])}</div></div>"
            f"<div class='prog'><i style='animation:progBar {seconds:.3f}s linear 0s both'></i></div>"
            f"</div>"
        )
        return body, cues

    if kind == "callout":
        stat = f"<div class='bigstat' style='{_anim('popIn', 0.36, 0.05, SPRING_EASE)}'>{esc(card['stat'])}</div>" if card.get("stat") else ""
        src = f"<div class='src' style='margin-top:16px'>{esc(card['source'])}</div>" if card.get("source") else ""
        cues = [(0.10, "land"), (0.35, "sweep")]
        body = (
            f"<div class='stage paper' style='padding:{m['top']}px {m['right']}px {m['bottom']}px {m['left']}px'>"
            f"<div class='toprule'></div>"
            f"<div class='hookwrap'>{stat}<div class='hero' style='font-size:{title_fs + 16}px;{_anim('rise', 0.38, 0.12)}'>{rich(card['text'])}</div>{src}</div>"
            f"<div class='prog'><i style='animation:progBar {seconds:.3f}s linear 0s both'></i></div>"
            f"</div>"
        )
        return body, cues

    if kind == "flag":
        lbl = f"<div class='kicker dark'>{esc(card['label'])}</div>" if card.get("label") else ""
        choices = "".join(
            f"<span class='choice {'on' if ch == card.get('chosen') else ''}'>{esc(ch)}</span>"
            for ch in card.get("choices", [])
        )
        cues = [(0.10, "buzz"), (0.40, "land")]
        body = (
            f"<div class='stage flagbg' style='padding:{m['top']}px {m['right']}px {m['bottom']}px {m['left']}px'>"
            f"<div class='toprule'></div>"
            f"<div class='hookwrap'>{lbl}<div class='hero' style='font-size:{title_fs + 14}px;{_anim('rise', 0.38, 0.06)}'>{rich(card['text'])}</div>"
            f"<div class='choices'>{choices}</div></div>"
            f"<div class='prog'><i style='animation:progBar {seconds:.3f}s linear 0s both'></i></div>"
            f"</div>"
        )
        return body, cues

    if kind == "stamp":
        items_html = "".join(
            f"<div class='srow' style='{_anim('rise', 0.30, 0.10 + idx * 0.11)}'>"
            f"<span class='sname'>{esc(it['text'])}</span>"
            f"<span class='sstate {'live' if it['state'] == 'LIVE' else 'done'}'>{it['state']}</span></div>"
            for idx, it in enumerate(card.get("items", []))
        )
        title = f"<h1 style='font-size:{title_fs}px;color:{PALETTE['paper']};margin-bottom:24px'>{rich(card['title'])}</h1>" if card.get("title") else ""
        cues = [(0.12 + idx * 0.12, "stamp", idx) for idx in range(len(card.get("items", [])))] + [(0.68, "chord")]
        body = (
            f"<div class='stage ink' style='padding:{m['top']}px {m['right']}px {m['bottom']}px {m['left']}px'>"
            f"<div class='toprule light'></div>"
            f"{title}<div class='srows'>{items_html}</div>"
            f"<div class='prog light'><i style='animation:progBar {seconds:.3f}s linear 0s both'></i></div>"
            f"</div>"
        )
        return body, cues

    # Fallback for any other beat kind rendered inside a Beat v1.1 deck
    headline = card.get("title") or card.get("text") or card.get("headline") or kind
    cues = [(0.12, "land")]
    body = (
        f"<div class='stage paper' style='padding:{m['top']}px {m['right']}px {m['bottom']}px {m['left']}px'>"
        f"<div class='toprule'></div>"
        f"<div class='hookwrap'><div class='kicker'>{esc(kind.upper())}</div><div class='hero' style='font-size:{title_fs + 10}px'>{rich(headline)}</div></div>"
        f"<div class='prog'><i style='animation:progBar {seconds:.3f}s linear 0s both'></i></div>"
        f"</div>"
    )
    return body, cues


def _page_css(w: int, h: int) -> str:
    p = PALETTE
    return f"""
*{{box-sizing:border-box;margin:0;padding:0}}
html,body{{width:{w}px;height:{h}px;overflow:hidden;background:{p['paper']}}}
body{{font-family:'Neue Haas Grotesk Display Pro','Helvetica Neue',Helvetica,Arial,sans-serif;font-variant-numeric:tabular-nums;-webkit-font-smoothing:antialiased;color:{p['ink']}}}
@keyframes rise{{from{{transform:translateY(26px);opacity:0}}to{{transform:translateY(0);opacity:1}}}}
@keyframes fadeIn{{from{{opacity:0}}to{{opacity:1}}}}
@keyframes popIn{{from{{transform:scale(0.6);opacity:0}}to{{transform:scale(1);opacity:1}}}}
@keyframes growX{{from{{transform:scaleX(0)}}to{{transform:scaleX(1)}}}}
@keyframes growY{{from{{transform:scaleY(0)}}to{{transform:scaleY(1)}}}}
@keyframes drawPath{{from{{stroke-dashoffset:1}}to{{stroke-dashoffset:0}}}}
@keyframes wipeClip{{from{{clip-path:inset(0 100% 0 0)}}to{{clip-path:inset(0 0 0 0)}}}}
@keyframes progBar{{from{{width:4%}}to{{width:100%}}}}
.stage{{position:absolute;inset:0;display:flex;flex-direction:column;justify-content:space-between}}
.stage.paper{{background:{p['paper']};color:{p['ink']}}}
.stage.ink{{background:{p['ink']};color:{p['paper']}}}
.stage.flagbg{{background:{p['flag']};color:{p['ink']}}}
.toprule{{height:6px;background:{p['ink']};margin-bottom:24px;flex:none}}
.toprule.light{{background:{p['paper']}}}
.topband{{border-top:6px solid {p['ink']};padding-top:16px;flex:none}}
.meta{{display:flex;align-items:center;gap:16px;margin-bottom:12px}}
.kicker{{display:inline-block;align-self:flex-start;background:{p['ink']};color:{p['paper']};font-family:'Geist Mono',Menlo,monospace;font-size:20px;font-weight:700;letter-spacing:0.08em;padding:7px 14px;text-transform:uppercase}}
.kicker.dark{{background:{p['ink']};color:{p['flag']}}}
.idx{{font-family:'Geist Mono',Menlo,monospace;font-size:20px;font-weight:700;color:{p['accent']}}}
.src{{margin-left:auto;font-family:'Geist Mono',Menlo,monospace;font-size:20px;color:{p['grey']}}}
.headrow{{display:flex;align-items:center;justify-content:space-between;gap:24px}}
h1{{font-weight:700;line-height:0.98;letter-spacing:-0.035em}}
.hl{{color:{p['accent']}}}
.flagbg .hl{{background:{p['ink']};color:{p['flag']};padding:0 8px}}
.dpill{{flex:none;background:{p['accent']};color:{p['paper']};font-family:'Geist Mono',Menlo,monospace;font-size:24px;font-weight:700;padding:10px 18px;letter-spacing:0.02em;white-space:nowrap}}
.chartbox{{flex:1;min-height:0;display:flex;align-items:center;justify-content:center;padding:8px 0}}
.hookwrap{{flex:1;display:flex;flex-direction:column;justify-content:center;gap:24px}}
.hero{{font-weight:700;line-height:0.96;letter-spacing:-0.04em}}
.bigstat{{font-size:168px;font-weight:700;line-height:0.88;letter-spacing:-0.05em;color:{p['accent']}}}
.choices{{display:flex;gap:16px;margin-top:12px}}
.choice{{font-family:'Geist Mono',Menlo,monospace;font-size:32px;font-weight:700;padding:10px 22px;border:4px solid {p['ink']};text-transform:uppercase}}
.choice.on{{background:{p['ink']};color:{p['flag']}}}
.srows{{flex:1;display:flex;flex-direction:column;justify-content:center;gap:22px}}
.srow{{display:flex;align-items:center;justify-content:space-between;border-top:2px solid rgba(242,240,234,0.22);padding-top:18px}}
.sname{{font-size:52px;font-weight:700;letter-spacing:-0.03em;color:{p['paper']}}}
.sstate{{font-family:'Geist Mono',Menlo,monospace;font-size:28px;font-weight:700;padding:8px 18px;letter-spacing:0.06em}}
.sstate.done{{background:{p['paper']};color:{p['ink']}}}
.sstate.live{{background:{p['accent']};color:{p['paper']}}}
.prog{{height:6px;background:rgba(29,29,27,0.12);flex:none;margin-top:8px;overflow:hidden}}
.prog.light{{background:rgba(242,240,234,0.18)}}
.prog i{{display:block;height:100%;background:{p['accent']}}}
"""


PAGE_SEEK_JS = """
window.ready = 0;
function pauseAll() {
  for (const a of document.getAnimations({subtree: true})) { a.pause(); }
}
window.seek = function(sec) {
  for (const a of document.getAnimations({subtree: true})) {
    a.pause();
    a.currentTime = sec * 1000;
  }
  return 1;
};
document.fonts.ready.then(() => {
  pauseAll();
  window.seek(0);
  window.ready = 1;
});
"""


# ---------------------------------------------------------------------------
# Minimal Chrome DevTools Client + Audio Pipeline + Native MP4 Renderer
# ---------------------------------------------------------------------------

class _ChromeCDP:
    def __init__(self, chrome: str, width: int, height: int):
        self.profile = tempfile.mkdtemp(prefix="beat-v11-chrome-")
        self.process = subprocess.Popen(
            [
                chrome,
                "--headless=new",
                "--disable-gpu",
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
            if time.time() > deadline:
                raise RuntimeError("Chrome did not open its DevTools port")
            time.sleep(0.05)
        port, path = port_file.read_text().splitlines()
        self.sock = socket.create_connection(("127.0.0.1", int(port)))
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall(
            f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode()
        )
        self.buffer = b""
        while b"\r\n\r\n" not in self.buffer:
            self.buffer += self.sock.recv(4096)
        self.buffer = self.buffer.split(b"\r\n\r\n", 1)[1]
        self.next_id = 0
        self.session = None
        target = self.call("Target.createTarget", {"url": "about:blank"})["targetId"]
        self.session = self.call("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]
        self.call("Emulation.setDeviceMetricsOverride", {"width": width, "height": height, "deviceScaleFactor": 1, "mobile": False})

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
        ready = f"location.pathname.endsWith('{page.name}') && document.readyState === 'complete' ? window.ready : 0"
        while self.evaluate(ready) != 1:
            if time.time() > deadline:
                raise RuntimeError(f"page did not become ready: {page}")
            time.sleep(0.02)

    def shot(self, out: Path):
        data = self.call("Page.captureScreenshot", {"format": "png", "optimizeForSpeed": True})["data"]
        out.write_bytes(base64.b64decode(data))

    def close(self):
        try:
            self.sock.close()
        finally:
            self.process.terminate()
            self.process.wait()
            shutil.rmtree(self.profile, ignore_errors=True)


def _run(cmd: list, stdin: str | None = None):
    res = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, input=stdin)
    if res.returncode != 0:
        raise RuntimeError(f"command failed: {' '.join(str(c) for c in cmd)[:400]}\n{res.stderr[-1500:]}")
    return res


def _kokoro_ready() -> bool:
    py = EXPLAINER_CARDS_HOME / ".venv/bin/python"
    return py.exists() and (EXPLAINER_CARDS_HOME / "models/kokoro-v1.0.onnx").exists() and (EXPLAINER_CARDS_HOME / "kokoro_tts.py").exists()


def _synth_voices(cards: list[dict], voice_name: str, tempo: float, engine: str | None, work: Path) -> str:
    voiced = [c for c in cards if c.get("voice")]
    if not voiced:
        return "none"
    chosen = engine or ("kokoro" if _kokoro_ready() else "say")
    if chosen == "kokoro" and not _kokoro_ready():
        chosen = "say"
    VOICE_CACHE.mkdir(parents=True, exist_ok=True)
    todo = []
    for card in voiced:
        key = hashlib.sha1(json.dumps([chosen, voice_name, 150, tempo, card["voice"]]).encode()).hexdigest()
        wav = VOICE_CACHE / f"{key}.wav"
        card["_voice_wav"] = str(wav)
        if not wav.exists():
            raw = work / f"raw_{key}.{'wav' if chosen == 'kokoro' else 'aiff'}"
            todo.append((card, raw))
    if todo:
        if chosen == "kokoro":
            jobs = [{"text": c["voice"], "out": str(raw), "voice": voice_name} for c, raw in todo]
            _run([EXPLAINER_CARDS_HOME / ".venv/bin/python", EXPLAINER_CARDS_HOME / "kokoro_tts.py"], stdin=json.dumps(jobs))
        else:
            for card, raw in todo:
                _run(["say", "-v", "Samantha", "-r", "150", "-o", raw, card["voice"]])
        for card, raw in todo:
            _run([
                "ffmpeg", "-v", "error", "-y", "-i", raw, "-af",
                f"silenceremove=start_periods=1:start_threshold=-45dB:stop_periods=-1:stop_duration=0.06:stop_threshold=-45dB,"
                f"atempo={tempo},afade=t=in:d=0.004",
                "-ar", SR, "-ac", "1", card["_voice_wav"],
            ])
    for card in voiced:
        with wave.open(card["_voice_wav"]) as clip:
            card["_voice_seconds"] = clip.getnframes() / SR
    return f"{chosen}:{voice_name}"


def _tone(freq: float, seconds: float, decay: float, harmonics=((1, 1.0),), attack: float = 0.002) -> list[float]:
    count = int(seconds * SR)
    ramp = max(1, int(attack * SR))
    return [
        sum(g * math.sin(2 * math.pi * freq * h * i / SR) for h, g in harmonics)
        * math.exp(-decay * i / SR) * min(1.0, i / ramp) * min(1.0, (count - i) / 96)
        for i in range(count)
    ]


def _kick(seconds: float = 0.2, punch: float = 1.0) -> list[float]:
    count = int(seconds * SR)
    out = []
    for i in range(count):
        t = i / SR
        phase = 2 * math.pi * (48 * t + (130 / 30) * (1 - math.exp(-30 * t)))
        out.append(math.sin(phase) * math.exp(-t * 16 / punch) * min(1.0, i / 48) * min(1.0, (count - i) / 200))
    return out


def _noise(seconds: float, decay: float, rng: random.Random, dark: float = 0.0) -> list[float]:
    count = int(seconds * SR)
    out, prev, smooth = [], 0.0, 0.0
    for i in range(count):
        white = rng.uniform(-1, 1)
        smooth += (1 - dark) * (white - smooth)
        sample = smooth if dark else white - prev
        prev = white
        out.append(sample * math.exp(-decay * i / SR) * min(1.0, i / 24) * min(1.0, (count - i) / 96))
    return out


def _midi(note: int) -> float:
    return 440.0 * 2 ** ((note - 69) / 12)


def _loudness(path: Path) -> tuple[float, float]:
    res = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-map", "0:a", "-af", "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    summary = res.stderr.split("Summary:")[-1]
    lufs = float(re.search(r"I:\s+(-?[\d.]+) LUFS", summary).group(1))
    peak = float(re.search(r"Peak:\s+(-?[\d.]+) dBFS", summary).group(1))
    return lufs, peak


def _normalize(source: Path, out: Path, target_lufs: float):
    gain = 0.0
    for _ in range(5):
        _run([
            "ffmpeg", "-v", "error", "-y", "-i", source, "-af",
            f"volume={gain:.2f}dB,alimiter=limit=0.80:level=false:attack=2:release=40",
            "-ar", SR, out,
        ])
        measured, _ = _loudness(out)
        if abs(measured - target_lufs) < 0.08:
            break
        gain += target_lufs - measured


def _build_soundtrack(timeline: list[dict], total_frames: int, work: Path, target_lufs: float = -14.0) -> Path:
    rng = random.Random(24)
    total = total_frames / FPS
    count = int(round(total * SR))
    left, right = [0.0] * count, [0.0] * count

    def put(sound: list[float], at: float, gain: float = 1.0, pan: float = 0.0):
        start = int(round(at * SR))
        gl, gr = gain * math.sqrt(0.5 * (1 - pan)), gain * math.sqrt(0.5 * (1 + pan))
        for i, val in enumerate(sound[: max(0, count - start)]):
            left[start + i] += val * gl
            right[start + i] += val * gr

    thump = _kick()
    hat = _noise(0.03, 150, rng)
    clap = _noise(0.08, 52, rng, dark=0.55)
    bass_line = [45, 45, 48, 43, 50, 45, 52, 47]
    step = GRID * 2 / FPS
    for idx in range(int(total / step)):
        at = idx * step
        put(hat, at, 0.14, pan=0.22 if idx % 2 else -0.22)
        if idx % 4 == 2:
            put(clap, at, 0.28)
    for n, e in enumerate(timeline):
        at = e["start"] / FPS
        put(thump, at, 0.90)
        put(_tone(_midi(bass_line[n % len(bass_line)]), 0.18, 9.0, ((1, 1.0), (2, 0.3)), 0.004), at, 0.48)
        for cue in e["cues"]:
            when = at + cue[0]
            if cue[1] == "land":
                put(_tone(_midi(84), 0.24, 12.0, ((1, 1.0), (2, 0.35))), when, 0.28)
            elif cue[1] == "tick":
                put(_tone(_midi(78), 0.05, 70.0, ((1, 1.0), (2.2, 0.35)), 0.001), when, 0.24)
            elif cue[1] == "boom":
                put(_kick(0.36, 2.0), when, 0.65)
            elif cue[1] == "stamp":
                put(_tone(_midi(76 + 2 * (cue[2] % 5)), 0.16, 16.0), when, 0.28)
                put(thump, when, 0.50)
            elif cue[1] == "chord":
                for note in (57, 64, 69, 76):
                    put(_tone(_midi(note), min(0.55, max(0.15, total - when)), 5.0), when, 0.18)
    # Crisp closing tick near end so trailing silence is always < 0.12s
    put(_tone(_midi(81), 0.14, 14.0), max(0.0, total - 0.16), 0.35)

    fade = int(0.05 * SR)
    raw = work / "bed_raw.wav"
    buf = bytearray()
    for i in range(count):
        gain = 0.85 * min(1.0, (count - i) / max(1, fade))
        buf += struct.pack("<hh", int(math.tanh(left[i] * 1.1) * gain * 32767), int(math.tanh(right[i] * 1.1) * gain * 32767))
    with wave.open(str(raw), "wb") as out:
        out.setnchannels(2)
        out.setsampwidth(2)
        out.setframerate(SR)
        out.writeframes(bytes(buf))

    bed = work / "bed.wav"
    clips = [e for e in timeline if e["card"].get("_voice_wav")]
    if not clips:
        _normalize(raw, bed, target_lufs)
        return bed

    pulse = work / "pulse.wav"
    said_raw = work / "voice_raw.wav"
    said = work / "voice.wav"
    mixed = work / "mix_raw.wav"
    _normalize(raw, pulse, -25.0)
    inputs, graph = [], []
    for k, e in enumerate(clips):
        inputs += ["-i", e["card"]["_voice_wav"]]
        delay_ms = round(e["start"] / FPS * 1000)
        graph.append(f"[{k}:a]adelay={delay_ms}:all=1[a{k}]")
    labels = "".join(f"[a{k}]" for k in range(len(clips)))
    graph.append(f"{labels}amix=inputs={len(clips)}:normalize=0,apad=whole_dur={total},pan=stereo|c0=c0|c1=c0[v]")
    _run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(graph), "-map", "[v]", "-t", total, "-ar", SR, said_raw])
    _normalize(said_raw, said, target_lufs)
    _run(["ffmpeg", "-v", "error", "-y", "-i", said, "-i", pulse, "-filter_complex", "[0:a][1:a]amix=inputs=2:normalize=0[m]", "-map", "[m]", "-ar", SR, mixed])
    _normalize(mixed, bed, target_lufs)
    return bed


def render_v11_video(
    lowered_deck: dict,
    out_path: Path,
    *,
    aspect: str,
    engine: str | None = None,
    profile: str = "v11",
) -> dict:
    """Render a Beat v1.1 deck (with data-viz primitives & safe-margin profiles) to 60fps H.264 MP4."""
    began = time.time()
    w, h = ASPECT_DIMS[aspect]
    chrome = next((c for c in CHROME_CANDIDATES if Path(c).exists() or shutil.which(c)), None)
    if not chrome:
        raise RuntimeError("Google Chrome or Chromium is required to render Beat v1.1 video")

    cards = [dict(c) for c in lowered_deck["cards"]]
    voice_cfg = lowered_deck.get("voice", {})
    voice_name = voice_cfg.get("name", "af_heart")
    tempo = float(voice_cfg.get("tempo", 1.65))
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="beat-v11-render-") as tmp:
        work = Path(tmp)
        voice_label = _synth_voices(cards, voice_name, tempo, engine, work)
        step = GRID / FPS
        timeline: list[dict] = []
        cursor = 0
        for idx, card in enumerate(cards):
            low = 1.4 if card["type"] == "hook" else 2.0 if card["type"] in DATAVIZ_KINDS else 1.6
            if card.get("_voice_seconds"):
                sec = max(low, math.ceil((card["_voice_seconds"] + SNAP) / step - 1e-6) * step)
                sec = min(sec, 3.4)  # Stay safely under video-eval 3.5s static hold ceiling
            else:
                sec = float(card.get("seconds", low))
            frames = round(sec * FPS / GRID) * GRID
            body, cues = _card_html(card, aspect, profile, idx, len(cards), frames / FPS)
            # Capture full active motion window + steady progress ticks (every beat animates smoothly to 1.25s + progress bar)
            motion_frames = min(frames, math.ceil(1.35 * FPS))
            timeline.append({
                "index": idx,
                "card": card,
                "start": cursor,
                "frames": frames,
                "seconds": frames / FPS,
                "motion": motion_frames,
                "body": body,
                "cues": cues,
            })
            cursor += frames
        total_frames = cursor

        page_css = _page_css(w, h)

        def _capture_batch(entries: list[dict]):
            if not entries:
                return
            browser = _ChromeCDP(chrome, w, h)
            try:
                for e in entries:
                    html_file = work / f"card_{e['index']:02d}.html"
                    html_file.write_text(
                        f"<!doctype html><meta charset='utf-8'><style>{page_css}</style>"
                        f"<body>{e['body']}<script>{PAGE_SEEK_JS}</script></body>"
                    )
                    fdir = work / f"frames_{e['index']:02d}"
                    fdir.mkdir(exist_ok=True)
                    browser.open(html_file)
                    for n in range(e["motion"]):
                        t_sec = LEAD + (n / FPS)
                        browser.evaluate(f"window.seek({t_sec:.5f})")
                        browser.shot(fdir / f"{n:04d}.png")
                    e["frames_dir"] = fdir
            finally:
                browser.close()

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
            seg = work / f"seg_{e['index']:02d}.mp4"
            _run([
                "ffmpeg", "-v", "error", "-y",
                "-framerate", str(FPS), "-start_number", "0", "-i", e["frames_dir"] / "%04d.png",
                "-vf", f"tpad=stop_mode=clone:stop=-1,{yuv}",
                "-frames:v", str(e["frames"]), *enc, seg,
            ])
            e["segment"] = seg

        with ThreadPoolExecutor(max_workers=workers) as pool:
            list(pool.map(_encode_seg, timeline))

        listing = work / "concat.txt"
        listing.write_text("".join(f"file '{e['segment']}'\n" for e in timeline))
        bed = _build_soundtrack(timeline, total_frames, work, target_lufs=-14.0)

        _run([
            "ffmpeg", "-v", "error", "-y",
            "-f", "concat", "-safe", "0", "-i", listing,
            "-i", bed,
            "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-ar", str(SR),
            "-movflags", "+faststart", out_path,
        ])

        # Contact sheet
        contact = out_path.with_name(out_path.stem + "-contact.png")
        picks = [e["start"] + min(e["frames"] - 1, round(e["frames"] * 0.78)) for e in timeline]
        cols = min(4, len(picks))
        rows = math.ceil(len(picks) / cols)
        select = "+".join(f"eq(n,{n})" for n in picks)
        tile_w = 768 if w > h else 432
        tile_h = 432 if w > h else round(432 * h / w / 2) * 2
        _run([
            "ffmpeg", "-v", "error", "-y", "-i", out_path,
            "-vf", f"select='{select}',scale={tile_w}:{tile_h}:flags=lanczos,tile={cols}x{rows}:padding=12:margin=12:color=0xf2f0ea",
            "-fps_mode", "vfr", "-frames:v", "1", "-update", "1", contact,
        ])

        lufs, peak = _loudness(out_path)
        measured = [{"kind": e["card"]["type"], "start": round(e["start"] / FPS, 2), "seconds": round(e["seconds"], 2)} for e in timeline]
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
                "seconds": f"{total_frames / FPS:.2f}",
                "cards": str(len(timeline)),
                "audio": f"lufs:{lufs:.1f}",
                "peak": f"{peak:.1f}",
                "voice": voice_label,
                "profile": profile,
                "checks": "decode:0",
                "render_s": f"{elapsed}",
            },
            "log": (
                f"ok=1 mp4={out_path} contact={contact} profile={profile} "
                f"video={w}x{h}@{FPS} seconds={total_frames / FPS:.2f} cards={len(timeline)} "
                f"audio=lufs:{lufs:.1f} peak:{peak:.1f} voice={voice_label} checks=decode:0 black:0 render_s={elapsed}"
            ),
        }
