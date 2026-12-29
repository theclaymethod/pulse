"""Self-contained educational SVGs, shared by print and seekable video."""

from __future__ import annotations

from html import escape
from math import cos, hypot, pi, radians, sin
from textwrap import wrap

from .motion import anim_num_attrs
from .motifs import motif_for
from .styles import STYLES

INK, PAPER, WHITE = "#182128", "#f2f0ea", "#ffffff"
RED, BLUE, GREEN = "#b32e15", "#1748ad", "#006149"
YELLOW, RULE, GRAY = "#ffda45", "#d6d6ce", "#49535c"
DEFAULT_COLORS = INK, PAPER, WHITE, RED, BLUE, GREEN, YELLOW, RULE, GRAY


def render_education(card, width, height, animate=False, *, style=None):
    motif = motif_for(style)
    illustrated = motif.illustrated
    font = "Helvetica Neue,Arial,sans-serif"
    tint, glint = "#b7c9ed", "#aec8ff"
    if illustrated:
        c = STYLES[style].colors
        font = STYLES[style].font
        INK, PAPER, WHITE = c["ink"], c["paper"], c["surface"]
        RED, BLUE, GREEN = c["warn"], c.get("blue", c["accent"]), c["ok"]
        YELLOW, RULE, GRAY = c["wash"], c["rule"], c["grey"]
        tint, glint = RULE, BLUE
    else:
        INK, PAPER, WHITE, RED, BLUE, GREEN, YELLOW, RULE, GRAY = DEFAULT_COLORS
    cls = f' class="pulse-{style}"' if illustrated else ""
    kind = card["type"]
    rows = card["rows"]
    active = card.get("active")
    n = len(rows)
    # Use a common drawing plane. Give tall frames extra space between title and figure.
    gap = max(0, min(170, int(450 * (height / width - 1))))
    out = [
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 900 {860 + 2 * gap}" font-family="{font}"{cls} '
            'font-weight="700" style="font-variant-numeric:tabular-nums">'
        )
    ]
    add = out.append
    add(motif.svg_css())

    def motion(effect="rise", delay=0, duration=0.48):
        if not animate:
            return ""
        origin = "left" if effect == "growX" else "center"
        return (
            f' style="transform-box:fill-box;transform-origin:{origin};'
            f'animation:{effect} {duration}s cubic-bezier(.2,.8,.2,1) {delay}s both"'
        )

    def rect(x, y, w, h, fill, anim=""):
        if illustrated:
            add(motif.bar(x, y, w, h, fill, anim))
            return
        add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}"{anim}/>')

    def line(x, y, u, v, color=INK, weight=4, anim=""):
        if motif.freehand:
            path = motif.trace([(x, y), (u, v)])
            add(f'<path d="{path}" fill="none" stroke="{color}" stroke-width="{weight}"{anim}/>')
            return
        if motif.line_scale != 1:
            weight = max(2, weight * motif.line_scale)
        add(
            f'<line x1="{x}" y1="{y}" x2="{u}" y2="{v}" stroke="{color}" stroke-width="{weight}"{anim}/>'
        )

    def circle(x, y, radius, color, anim=""):
        add(f'<circle cx="{x}" cy="{y}" r="{radius}" fill="{color}"{anim}/>')

    def poly(points, color, anim=""):
        if motif.freehand:
            path = motif.trace([*points, points[0]])
            add(f'<path d="{path}Z" fill="{color}"{anim}/>')
            return
        coords = " ".join(f"{x},{y}" for x, y in points)
        add(f'<polygon points="{coords}" fill="{color}"{anim}/>')

    def text(x, y, value, size, color=INK, span=840, anchor="start", anim="", face=""):
        value = str(value)
        shown = value.upper() if motif.capitals else value
        # Constrain long labels without expanding short ones.
        units = sum(
            0.31 if c in "ilI.,: !'" else 0.88 if c in "MW@" else motif.em if motif.capitals else 0.61 for c in shown
        )
        if face == "Menlo":
            units = len(value) * 0.615
        fit = (
            f' textLength="{span}" lengthAdjust="spacingAndGlyphs"'
            if units * size > span
            else ""
        )
        font = f' font-family="{face}"' if face else ""
        add(
            f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" text-anchor="{anchor}"'
            f' xml:space="preserve"{font}{fit}{anim}>{escape(value)}</text>'
        )

    def center(x, y, value, size, color=INK, span=840, anim=""):
        text(x, y, value, size, color, span, "middle", anim)

    def block(value, x, y, span, size, chars, color=INK):
        lines = wrap(value, chars)
        for i, part in enumerate(lines):
            center(
                x, y + (i - (len(lines) - 1) / 2) * size * 1.12, part, size, color, span
            )

    def arrow(x, y, u, v, color, weight=8):
        d = hypot(u - x, v - y)
        a, b = (u - x) / d, (v - y) / d
        p, q = u - a * 24, v - b * 24
        if motif.freehand:
            line(x, y, u, v, color, weight)
            line(u, v, p - b * 14, q + a * 14, color, weight)
            line(u, v, p + b * 14, q - a * 14, color, weight)
            return
        line(x, y, p, q, color, weight)
        poly([(u, v), (p - b * 14, q + a * 14), (p + b * 14, q - a * 14)], color)

    text(12, 89, card["title"], 74, span=868)
    line(14, 130, 886, 130, INK, 5)
    add(f'<g transform="translate(0 {gap})">')
    if kind in ("active_evidence", "doc_redaction"):
        reveal = kind == "doc_redaction"
        rect(34, 191, 842, 642, RULE)
        rect(22, 179, 842, 642, WHITE)
        rect(22, 179, 842, 86, INK)
        text(53, 235, card["source"], 34, WHITE, 775)
        for i, (label,) in enumerate(rows):
            y = 315 + (i + 0.5) * (330 if reveal else 455) / n
            if i == active:
                rect(52, y - 44, 775, 60, YELLOW, motion("growX", 0.16, 0.78))
            text(66, y, label, 42, span=743, face="Georgia")
            if reveal and i != active:
                rect(56, y - 43, 775, 56, INK)
            elif reveal and animate:
                add(
                    '<g style="transform-box:fill-box;transform-origin:right;animation:growX .62s ease .08s reverse both">'
                )
                rect(56, y - 43, 775, 56, INK)
                add("</g>")
        if reveal:
            add(f"<g{motion('popIn', 0.54)}>")
            rect(43, 670, 798, 121, RED)
            center(442, 750, rows[active][0], 62, WHITE, 760)
            add("</g>")
    elif kind == "equation_morph":
        colors = [BLUE, RED, GREEN, INK]
        if illustrated and "gold" in c:
            colors = [BLUE, c["gold"], GREEN, c.get("violet", INK)]
        slot = 850 / n
        for i, (symbol, meaning) in enumerate(rows):
            x = 25 + slot * (i + 0.5)
            if i and symbol[0] in "=×+−÷/":
                center(x - slot * 0.5, 417, symbol[0], 90, INK, 70)
                symbol = symbol[1:].strip()
            if i == active:
                rect(
                    x - slot * 0.35,
                    230,
                    slot * 0.70,
                    295,
                    YELLOW,
                    motion("growX", 0.15),
                )
            center(
                x, 426, symbol, 134, colors[i], slot * 0.64, motion("popIn", 0.12 * i)
            )
            line(x, 540, x, 625, colors[i], 5)
            circle(x, 625, 10, colors[i])
            center(x, 701, meaning, 39, colors[i], slot * 0.94)
    elif kind == "split_before_after":
        for i, key in enumerate(("before", "after")):
            x = 229 + 442 * i
            add(f"<g{motion('wipeClip', 0.16, 0.83) if i else ''}>")
            rect(x - 221, 194, 442, 620, [INK, YELLOW][i])
            color = [WHITE, INK][i]
            center(x, 321, key.title(), 48, color)
            block(card[key], x, 553, 395, 78 if len(card[key]) <= 10 else 42, 14, color)
            add("</g>")
    elif kind == "timeline_scrubber":
        dy = 480 / (n - 1)
        line(243, 255, 243, 735, GRAY, 6)
        line(243, 255, 243, 255 + active * dy, RED, 10, motion("wipeClip"))
        for i, (date, event) in enumerate(rows):
            y = 255 + i * dy
            if i == active:
                rect(12, y - 54, 876, 108, YELLOW, motion("growX", 0.18))
            text(181, y + 16, date, 47, INK, 155, "end")
            circle(
                243,
                y,
                26 if i == active else 16,
                RED if i == active else INK,
                motion("popIn", 0.1 * i),
            )
            text(309, y + 16, event, 46, span=560)
    elif kind in ("mechanism_explode", "layer_stack"):
        hardware = kind == "mechanism_explode"
        for i in reversed(range(n)):
            y = 271 + i * 459 / (n - 1)
            hot = i == active
            x = 273 if hardware else 382 + (80 if hot else 0)
            w = 211 if hardware else 316
            color = YELLOW if hot else (WHITE if i % 2 == 0 else tint)
            effect = "eduPeel" if hot and not hardware else "rise"
            if animate and effect == "eduPeel":
                add(
                    "<style>@keyframes eduPeel{from{transform:translateX(-80px)}to{transform:translateX(0)}}</style>"
                )
            add(f"<g{motion(effect, 0.1 * (n - i))}>")
            if hardware and i == 0:
                for dy, fill in [
                    (24, INK),
                    (0, YELLOW if hot else BLUE),
                    (0, WHITE),
                    (0, INK),
                ]:
                    add(
                        f'<ellipse cx="{x}" cy="{y + dy}" rx="{w}" ry="{w * 0.32}" fill="{fill}"/>'
                    )
                    if fill in (BLUE, YELLOW):
                        w *= 0.76
                    if fill == WHITE:
                        w *= 0.91
                add(
                    f'<ellipse cx="{x - 39}" cy="{y - 14}" rx="46" ry="10" fill="{glint}"/>'
                )
            else:
                for dy, fill in [(21, INK), (0, color)]:
                    poly(
                        [
                            (x - w, y + dy),
                            (x, y - 67 + dy),
                            (x + w, y + dy),
                            (x, y + 67 + dy),
                        ],
                        fill,
                    )
                if hardware:
                    for j in range(-3, 4):
                        line(x + 39 * j - 27, y + 9, x + 39 * j + 27, y - 9, INK, 5)
            if hardware:
                line(415, y, 553, y, RED, 5)
                circle(415, y, 11, RED)
                text(572, y + 13, rows[i][0], 37, span=306)
            else:
                center(x, y + 14, rows[i][0], 41, INK, 429)
            add("</g>")
    elif kind == "step_pipeline":
        dy = 493 / (n - 1)
        for i, (label,) in enumerate(rows):
            y = 247 + i * dy
            if i:
                add(f"<g{motion('fadeIn', i * 0.14)} >")
                arrow(175, y - dy + 48, 175, y - 49, INK)
                add("</g>")
            add(f"<g{motion('rise', i * 0.14)}>")
            rect(125, y - 47, 651, 94, BLUE if i == active else WHITE)
            rect(125, y - 47, 100, 94, YELLOW if i == active else INK)
            center(175, y + 17, i + 1, 46, INK if i == active else WHITE)
            text(267, y + 17, label, 48, WHITE if i == active else INK, 480)
            add("</g>")
    elif kind == "myth_vs_reality":
        for i, key in enumerate(("myth", "reality")):
            y = 184 + i * 331
            rect(12, y, 876, 299, WHITE if not i else GREEN)
            text(49, y + 74, key.title(), 44, RED if not i else WHITE)
            block(card[key], 450, y + 188, 802, 55, 26, INK if not i else WHITE)
            if not i:
                line(47, y + 208, 851, y + 124, RED, 12, motion("growX", 0.28))
            else:
                line(773, y + 55, 794, y + 77, WHITE, 10)
                line(790, y + 77, 836, y + 29, WHITE, 10)
    elif kind == "quote_evidence":
        text(12, 350, "“", 211, RED, face="Georgia")
        lines = wrap(card["quote"], 25)
        for i, part in enumerate(lines):
            text(
                45,
                377 + i * 67,
                part,
                61,
                span=811,
                anim=motion("rise", 0.08 * i),
                face="Georgia",
            )
        text(46, 720, card["speaker"], 46, BLUE, 565)
        text(853, 720, card["date"], 40, INK, 210, "end")
        text(46, 791, card["source"], 33, GRAY, 804)
    elif kind == "stat_odometer":
        start, value, goal = (card[k] for k in ("baseline", "stat", "goal"))
        unit = card["unit"]
        rect(22, 213, 855, 387, INK)
        morph = animate and any(m["kind"] == "morph_num" for m in card.get("motion", []))
        if animate and not morph:
            for i in range(10):
                val = start + (value - start) * i / 10
                center(
                    450,
                    478,
                    f"{val:.2f} {unit}",
                    141,
                    WHITE,
                    793,
                    f' style="animation:eduCount .08s steps(1) {i * 0.08}s both"',
                )
            add(
                "<style>@keyframes eduCount{0%,100%{opacity:0}1%,99%{opacity:1}}</style>"
            )
        final = f"{value:g} {unit}"
        attrs = anim_num_attrs(final, start=start) if morph else motion("fadeIn", 0.8, 0.05)
        center(450, 478, final, 141, WHITE, 793, attrs)
        rect(22, 600, 855, 32, RULE)
        rect(22, 600, 855 * value / goal, 32, BLUE, motion("growX", 0, 0.91))
        rect(22, 687, 382, 98, YELLOW)
        center(213, 753, f"{value - start:+g} {unit}", 47, INK, 353)
        text(872, 752, f"Goal: {goal:g} {unit}", 39, INK, 430, "end")
    elif kind == "code_spotlight":
        rect(12, 183, 876, 511, INK)
        for i, (label,) in enumerate(rows):
            y = 209 + 455 * (i + 0.5) / n
            if i == active:
                rect(12, y - 33, 876, 69, YELLOW)
                rect(12, y + 33, 876, 5, RED, motion("growX", 0.1))
            text(
                43, y + 13, label, 38, INK if i == active else WHITE, 812, face="Menlo"
            )
        text(27, 789, card["note"], 47, BLUE, 836, anim=motion("rise", 0.42))
    elif kind == "decision_tree":
        poly([(450, 178), (594, 292), (450, 406), (306, 292)], INK)
        center(450, 331, "?", 109, WHITE)
        for i, key in enumerate(("yes", "no")):
            x = 228 + i * 444
            hot = card["chosen"] == key
            color = BLUE if hot else GRAY
            line(450, 405, x, 405, color, 10 if hot else 4)
            arrow(x, 405, x, 581, color)
            rect(x - 94, 437, 188, 83, YELLOW if hot else PAPER)
            center(x, 497, key.title(), 51, INK)
            rect(
                x - 210,
                597,
                420,
                196,
                color if hot else WHITE,
                motion("wipeClip", 0.27),
            )
            block(card[key], x, 710, 387, 45, 16, WHITE if hot else INK)
    elif kind == "funnel_flow":
        dy = 637 / n
        fills = [INK, BLUE, GREEN, GRAY, RED] if illustrated else [INK, BLUE, "#5782cc", "#8ea8df", RED]
        for i, (label, value) in enumerate(rows):
            y = 178 + dy * i
            w = 247 * value / rows[0][1]
            v = 247 * rows[min(i + 1, n - 1)][1] / rows[0][1]
            poly(
                [
                    (269 - w, y),
                    (269 + w, y),
                    (269 + v, y + dy - 10),
                    (269 - v, y + dy - 10),
                ],
                fills[i] if i < n - 1 else RED,
                motion("rise", 0.12 * i),
            )
            text(545, y + dy * 0.39, label, 36, GRAY, 335)
            text(545, y + dy * 0.76, f"{value:g} {card['unit']}", 45, INK, 335)
    elif kind == "spectrum_gauge":
        for i, (label, value) in enumerate(rows):
            y = 194 + 490 * (i + 0.5) / n
            x = 55 + 7.9 * value
            text(53, y - 42, label, 45, span=500)
            text(847, y - 42, f"{value:g}%", 43, BLUE, 260, "end")
            rect(55, y, 790, 20, RULE)
            rect(55, y, x - 55, 20, BLUE, motion("growX", i * 0.13))
            circle(x, y + 10, 31, INK, motion("popIn", 0.27 + i * 0.13))
            circle(x, y + 10, 16, YELLOW)
        text(46, 783, card["left"], 37, GRAY, 395)
        text(854, 783, card["right"], 37, GRAY, 395, "end")
    elif kind == "node_network":
        points = [
            (450 + 322 * sin(i * 2 * pi / n), 492 - 267 * cos(i * 2 * pi / n))
            for i in range(n)
        ]
        for i, (_, target) in enumerate(rows):
            x, y = points[i]
            u, v = points[target]
            dx, dy = u - x, v - y
            scale = max(abs(dx) / 116, abs(dy) / 57)
            arrow(
                x,
                y,
                u - dx / scale,
                v - dy / scale,
                RED if i == active else GRAY,
                13 if i == active else 6,
            )
        for i, (name, _) in enumerate(rows):
            x, y = points[i]
            hot = i in (active, rows[active][1])
            rect(
                x - 111,
                y - 49,
                222,
                98,
                YELLOW if hot else INK,
                motion("popIn", i * 0.08),
            )
            center(x, y + 13, name, 36, INK if hot else WHITE, 206)
    elif kind == "versus_matrix":
        slot = 565 / len(card["cols"])
        rect(320, 205, 565, 118, INK)
        for j, label in enumerate(card["cols"]):
            center(320 + (j + 0.5) * slot, 279, label, 39, WHITE, slot - 22)
        for i, (label, *marks) in enumerate(rows):
            y = 403 + i * 156
            text(21, y + 17, label, 43, span=278)
            line(17, y + 79, 884, y + 79, GRAY, 2)
            for j, mark in enumerate(marks):
                x = 320 + (j + 0.5) * slot
                add(f"<g{motion('popIn', 0.09 * (i + j))}>")
                if mark == "yes":
                    circle(x, y, 47, GREEN)
                    line(x - 24, y - 1, x - 4, y + 19, WHITE, 9)
                    line(x - 9, y + 19, x + 26, y - 20, WHITE, 9)
                else:
                    for sign in (-1, 1):
                        line(x - 24, y + 24 * sign, x + 24, y - 24 * sign, RED, 11)
                add("</g>")
    elif kind == "map_callout":
        add(
            '<svg x="14" y="177" width="872" height="527" viewBox="14 177 872 527" overflow="hidden">'
        )
        land, contour, river = (WHITE, RULE, BLUE) if illustrated else ("#dbe6d2", "#99b29b", "#88bde3")
        rect(14, 177, 872, 527, land)
        for i in range(10):
            y = 190 + i * 46
            add(
                f'<path d="M14 {y} Q240 {y + 126} 445 {y + 22} T886 {y + 15}" fill="none" stroke="{contour}" stroke-width="3"/>'
            )
        add(
            f'<path d="M393 177 C190 403 695 452 457 704" stroke="{river}" stroke-width="55" fill="none"/>'
        )
        add("</svg>")
        angle = radians(card["bearing"])
        dx, dy = 175 * sin(angle), -175 * cos(angle)
        x, y, u, v = 450 - dx, 440 - dy, 450 + dx, 440 + dy
        arrow(x, y, u, v, INK, 10)
        for a, b, key, sign in [(x, y, "origin", 1), (u, v, "destination", -1)]:
            circle(a, b, 22, RED, motion("popIn", 0.25))
            circle(a, b, 9, WHITE)
            cy = b + (1 if b > 440 else -1 if b < 440 else sign) * 52
            rect(a - 149, cy - 30, 298, 60, WHITE)
            center(a, cy + 12, card[key], 35, INK, 279)
        text(23, 795, f"{card['distance']:g} {card['unit']}", 59, span=349)
        text(874, 793, f"Bearing {card['bearing']:g}°", 44, INK, 473, "end")
    elif kind == "takeaway_stamp":
        for i, (label,) in enumerate(rows):
            y = 251 + 140 * i
            circle(80, y, 51, INK, motion("popIn", i * 0.14))
            center(80, y + 17, i + 1, 48, WHITE)
            text(166, y + 18, label, 51, span=709)
        add('<g transform="rotate(-4 450 721)">')
        add(f"<g{motion('popIn', 0.5)}>")
        rect(157, 645, 586, 153, RED)
        rect(165, 653, 570, 137, PAPER)
        center(450, 751, card["verdict"], 78, RED, 541)
        add("</g></g>")
    elif kind == "citation_strip":
        rect(43, 207, 828, 619, RULE)
        rect(24, 186, 828, 619, WHITE)
        rect(24, 186, 828, 104, INK)
        text(51, 253, card["source"], 40, WHITE, 779, face="Menlo")
        for i, (label, value) in enumerate(rows):
            y = 300 + (i + 0.5) * 358 / n
            text(51, y + 14, label, 37, GRAY, 398)
            text(827, y + 14, value, 42, INK, 348, "end", motion("rise", i * 0.13))
            line(52, y + 177 / n, 825, y + 177 / n, RULE, 3)
        if card.get("digests") and not card.get("unverified"):
            rect(49, 697, 220, 76, GREEN)
            center(159, 747, "Verified", 36, WHITE)
            text(
                297,
                746,
                "SHA256 " + ", ".join(d[:12] for d in card["digests"]),
                31,
                INK,
                527,
                face="Menlo",
            )
        else:
            text(50, 751, "Unverified claim", 38, RED)
    add("</g></svg>")
    return "".join(out)
