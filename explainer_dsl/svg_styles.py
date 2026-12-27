"""Vector marks shared by the chart and educational renderers."""
from __future__ import annotations

from math import ceil, hypot, sin

from .styles import ILLUSTRATED, STYLES


def trace(points, style):
    """Ink wanders between samples, never at a measured point or a tick."""
    if not points:
        return ""
    x, y = points[0]
    path = [f"M {x:.1f} {y:.1f}"]
    for u, v in points[1:]:
        if style == "xkcd":
            dx, dy = u - x, v - y
            length = hypot(dx, dy)
            steps = ceil(length / 9)
            for i in range(1, steps):
                t = i / steps
                phase = x * .13 + y * .31 + i
                offset = (1.3 * sin(phase * .55) + .75 * sin(phase * 2.7)) / length
                path.append(f"L{x + dx*t - dy*offset:.1f} {y + dy*t + dx*offset:.1f}")
        path.append(f"L {u:.1f} {v:.1f}")
        x, y = u, v
    return " ".join(path)


def vector_style(style):
    """Scope SVG rules to the drawing so they also work in standalone SVG files."""
    if style not in ILLUSTRATED:
        return ""
    c = STYLES[style].colors
    font = STYLES[style].font
    if style == "xkcd":
        return f"""<style>
.beat-xkcd text:not([font-family="Menlo"]){{font-family:{font}}}
.beat-xkcd :is(path,line,polygon){{stroke-linejoin:round;stroke-linecap:round}}
.beat-xkcd .plot{{fill:none;stroke:none}}
.beat-xkcd circle:not([data-pulse-ring]){{stroke-width:4}}
</style>"""
    if style == "3b1b":
        return f"""<style>
.beat-3b1b text:not([font-family]){{font-family:{font};font-weight:500}}
.beat-3b1b .plot{{fill:none;stroke:none}}
.beat-3b1b path[pathLength]{{stroke-width:3.8;filter:drop-shadow(0 0 5px #58c4dd80)}}
.beat-3b1b circle[fill="{c['accent']}"]{{fill:{c['gold']};filter:drop-shadow(0 0 5px #f0c65480)}}
.beat-3b1b .cell{{stroke:{c['ink']};stroke-width:2;stroke-opacity:.62}}
.beat-3b1b [fill="{c['wash']}"]{{stroke:{c['gold']};stroke-width:3}}
.beat-3b1b line[stroke="{c['accent']}"]{{filter:drop-shadow(0 0 5px #58c4dd70)}}
</style>"""
    return f"""<style>
.beat-welch text:not([font-family]){{font-family:{font};letter-spacing:-.02em}}
.beat-welch .plot,.beat-welch .cell{{rx:7px;stroke:#7089a6;stroke-opacity:.6}}
.beat-welch .cell,.beat-welch .slab{{filter:drop-shadow(0 5px 4px #0007)}}
.beat-welch circle[fill="{c['accent']}"]{{fill:{c['gold']};stroke:{c['paper']}}}
.beat-welch path[pathLength]{{stroke-width:6;filter:drop-shadow(0 5px 3px #000b)}}
.beat-welch [fill="{c['wash']}"]{{stroke:{c['gold']};stroke-width:3}}
.beat-welch .val{{fill:{c['gold']}}}
</style>"""


def chart_open(width, height, style):
    cls = f" class='beat-{style}'" if style in ILLUSTRATED else ""
    return (f"<svg xmlns='http://www.w3.org/2000/svg'{cls} viewBox='0 0 {width} {height}' "
            f"width='100%' height='100%'>{vector_style(style)}")


def delta_arrow(style):
    """A small continuous nudge in the direction of the new reading."""
    if style not in ILLUSTRATED:
        return "→"
    if style == "xkcd":
        path = "M 6 25 Q 44 18 94 24 M 69 6 Q 83 17 95 24 L 70 42"
    else:
        path = "M 6 24 H 94 M 74 5 L 94 24 L 74 43"
    weight = 3 if style == "3b1b" else 5
    return (
        "<svg viewBox='0 0 104 48' width='104' height='48' aria-hidden='true'>"
        "<g data-ambient='1' data-amp-x='3' data-amp-y='0' data-speed='.65'>"
        f"<path d='{path}' fill='none' stroke='currentColor' stroke-width='{weight}' "
        "stroke-linecap='round' stroke-linejoin='round'/></g></svg>"
    )


def axes(style, left, top, width, height, *, xticks=0, yticks=0):
    if style not in ILLUSTRATED:
        return ""
    bottom, right = top + height, left + width
    c = STYLES[style].colors
    lines = [[(left, top), (left, bottom), (right, bottom)]]
    for i in range(xticks):
        x = left + width * i / (xticks - 1)
        lines.append([(x, bottom - 6), (x - (2 if style == "xkcd" else 0), bottom + 8)])
    for i in range(yticks):
        y = bottom - height * i / (yticks - 1)
        lines.append([(left - 7, y), (left + 7, y)])
    if style != "welch":
        lines.extend([[(left - 8, top + 7), (left, top - 8), (left + 8, top + 7)],
                      [(right - 7, bottom - 8), (right + 8, bottom), (right - 7, bottom + 8)]])
    paths = " ".join(trace(points, style) for points in lines)
    weight = 4 if style == "xkcd" else 2
    return (f'<path d="{paths}" stroke="{c["ink"]}" stroke-width="{weight}" fill="none" '
            'stroke-linecap="round" stroke-linejoin="round"/>')


def rectangle(x, y, width, height, fill, style, attrs="", *, bar=False):
    """Preserve animation origins in chart coordinates across all mark designs."""
    if style == "xkcd":
        points = [(x, y), (x + width, y), (x + width, y + height), (x, y + height), (x, y)]
        ink = STYLES[style].colors["ink"]
        return (f'<path d="{trace(points, style)}Z" fill="{fill}" stroke="{ink}" '
                f'stroke-width="{3.2 if bar else 2}"{attrs}/>')
    box = f'x="{x:.1f}" y="{y:.1f}" width="{width:.1f}" height="{height:.1f}"'
    if style == "3b1b" and bar:
        return f'<rect {box} fill="{fill}" fill-opacity=".68" stroke="{fill}" stroke-width="3"{attrs}/>'
    if style == "welch" and min(width, height) > 10:
        return (f'<g class="slab"{attrs}><rect {box} rx="5" fill="{fill}"/>'
                f'<path d="M{x+4:.1f} {y+1:.1f}h{width-8:.1f}" stroke="#ffffff" stroke-opacity=".54" stroke-width="2"/></g>')
    return f'<rect {box} fill="{fill}"{attrs}/>'
