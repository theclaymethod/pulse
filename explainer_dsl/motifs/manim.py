"""A mathematical blackboard: planes, vectors, braces and dashed projections that explain quantities."""
from __future__ import annotations

import json
import math
from html import escape

from .base import Change, Motif, Plot, Point, Stage, appear, drawn
from .draw import arrowhead, brace, heading, quadratic, smooth, straight
from .layout import clear_spot, nice_step

CELL = 72


class Manim(Motif):
    name = "3b1b"
    illustrated = True
    line_scale = .68
    em = 0.5
    brackets = True
    options = {"brace": ("on", "none")}

    def svg_css(self) -> str:
        c = self.colors
        return f"""<style>
.beat-3b1b text{{font-family:{self.font};font-weight:500}}
.beat-3b1b .val,.beat-3b1b .var{{font-style:italic}}
.beat-3b1b .plot,.beat-3b1b .guide{{fill:none;stroke:none}}
.beat-3b1b path[pathLength]{{filter:drop-shadow(0 0 7px #58c4dd99)}}
.beat-3b1b circle[fill="{c['accent']}"]{{fill:{c['gold']};stroke:{c['gold']};filter:drop-shadow(0 0 8px #f0c654b0)}}
.beat-3b1b .cell{{stroke:{c['ink']};stroke-width:2;stroke-opacity:.62}}
.beat-3b1b [fill="{c['wash']}"]{{stroke:{c['gold']};stroke-width:3}}
.beat-3b1b line[stroke="{c['accent']}"]{{filter:drop-shadow(0 0 5px #58c4dd70)}}
</style>"""

    def axes(self, left, top, width, height, *, xticks=(), yticks=()) -> str:
        bottom, right = top + height, left + width
        lines = [[(left, top - 22), (left, bottom), (right + 26, bottom)]]
        lines += [[(x, bottom - 9), (x, bottom + 9)] for x in xticks]
        lines += [[(left - 9, y), (left + 9, y)] for y in yticks]
        lines += [arrowhead((left, top - 24), (0, -1), 18), arrowhead((right + 28, bottom), (1, 0), 18)]
        return (f'<path d="{" ".join(map(straight, lines))}" stroke="{self.colors["ink"]}" stroke-width="3" fill="none" '
                'stroke-linecap="round" stroke-linejoin="round" style="filter:drop-shadow(0 0 4px #f4f6fa55)"/>')

    def bar(self, x, y, width, height, fill, attrs="", *, data=False) -> str:
        box = f'x="{x:.1f}" y="{y:.1f}" width="{width:.1f}" height="{height:.1f}"'
        if data:
            return (f'<rect {box} fill="{fill}" fill-opacity=".42" stroke="{fill}" stroke-width="4"'
                    f'{attrs.replace("style=" + chr(34), "style=" + chr(34) + "filter:drop-shadow(0 0 7px " + fill + "88);")}/>')
        return f'<rect {box} fill="{fill}"{attrs}/>'

    def delta_arrow(self) -> str:
        return ("<svg viewBox='0 0 104 48' width='104' height='48' aria-hidden='true'>"
                "<g data-ambient='1' data-amp-x='3' data-amp-y='0' data-speed='.65'>"
                "<path d='M 6 24 H 94 M 74 7 L 94 24 L 74 41' fill='none' stroke='currentColor' stroke-width='4' "
                "stroke-linecap='round' stroke-linejoin='round'/></g></svg>")

    def pads(self, role, width, height, default):
        left, right, top, bottom = default
        if role == "spark_trend":
            return left, max(right, round(width * .235)), 76, bottom
        if role == "bar_compare":
            return left, right, top + 20, bottom
        return default

    def backdrop(self, width, height, panel, seed=0) -> str:
        """A number plane centered on the frame, brighter every other line."""
        lines = {"minor": "", "major": ""}
        for size, across in ((width, True), (height, False)):
            for k in range(-int(size / CELL) - 1, int(size / CELL) + 2):
                at = size / 2 + k * CELL / 2
                if 0 <= at <= size:
                    lines["major" if k % 2 == 0 else "minor"] += f"M{at:.0f} 0V{height}" if across else f"M0 {at:.0f}H{width}"
        return (f"<svg class='backdrop' viewBox='0 0 {width} {height}' aria-hidden='true'>"
                "<radialGradient id='fall' cx='.5' cy='.46' r='.72'><stop offset='.35' stop-color='#fff'/><stop offset='1' stop-color='#3a3a3a'/></radialGradient>"
                f"<mask id='edge'><rect width='{width}' height='{height}' fill='url(#fall)'/></mask><g mask='url(#edge)' fill='none' stroke='#58C4DD'>"
                f"<path d='{lines['minor']}' stroke-opacity='.09' stroke-width='1'/><path d='{lines['major']}' stroke-opacity='.26' stroke-width='1.6'/></g></svg>")

    # Reusable board pieces.

    def italic(self, x, y, value, size, color="ink", **kwargs) -> str:
        return self.text(x, y, value, size, color, css="font-style:italic", **kwargs)

    def glow(self, color: str, reach: int = 8) -> str:
        return f' filter="drop-shadow(0 0 {reach}px {self.colors[color]}aa)"'

    def vector(self, start: Point, tip: Point, color: str, animate: bool, *, weight: float = 7, delay: float = .1, dur: float = .32) -> str:
        """A luminous arrow with a solid head."""
        ux, uy = heading(start, tip)
        size = weight * 4
        points = arrowhead(tip, (ux, uy), size, .46)
        pigment = self.colors[color]
        neck = tip[0] - ux * size * .8, tip[1] - uy * size * .8
        head = appear(f'<path d="{straight(points)} Z" fill="{pigment}"/>', delay + dur * .72, animate, effect="popIn", dur=.16, origin=neck)
        return f'<g style="filter:drop-shadow(0 0 8px {pigment}aa)">{drawn(straight([start, neck]), pigment, weight, animate, delay=delay, dur=dur)}{head}</g>'

    def curved_vector(self, points: list[Point], color: str, animate: bool, *, weight: float = 6, delay: float = .2) -> str:
        pigment = self.colors[color]
        tip = points[-1]
        way = heading(points[-3], tip)
        neck = tip[0] - way[0] * weight * 3, tip[1] - way[1] * weight * 3
        head = appear(f'<path d="{straight(arrowhead(tip, way, weight * 4, .46))} Z" fill="{pigment}"/>', delay + .3, animate, effect="popIn", dur=.16, origin=neck)
        return f'<g style="filter:drop-shadow(0 0 8px {pigment}aa)">{drawn(smooth([*points[:-2], neck]), pigment, weight, animate, delay=delay, dur=.4)}{head}</g>'

    def dashed(self, a: Point, b: Point, color: str, animate: bool, *, delay: float = .3) -> str:
        line = (f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" y2="{b[1]:.1f}" stroke="{self.colors[color]}" '
                'stroke-width="3" stroke-dasharray="11 10" stroke-linecap="round"/>')
        return appear(line, delay, animate)

    def curly(self, a: Point, b: Point, color: str, animate: bool, *, depth: float = 34, delay: float = .4) -> str:
        pigment = self.colors[color]
        middle = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        body = (f'<path d="{brace(a, b, depth)}" fill="none" stroke="{pigment}" stroke-width="5" stroke-linecap="round" '
                f'stroke-linejoin="round" style="filter:drop-shadow(0 0 7px {pigment}88)"/>')
        return appear(body, delay, animate, effect="popIn", dur=.26, origin=middle)

    def dot(self, at: Point, color: str, animate: bool, *, r: float = 13, delay: float = .2) -> str:
        pigment = self.colors[color]
        return appear(f'<circle cx="{at[0]:.1f}" cy="{at[1]:.1f}" r="{r}" fill="{pigment}" style="fill:{pigment};stroke:none;filter:drop-shadow(0 0 10px {pigment})"/>',
                      delay, animate, effect="popIn", dur=.2, origin=at)

    def tracer(self, points: list[Point], floor: float, wall: float, animate: bool, *, dur: float, delay: float = .1, slope: float = 0) -> str:
        """A dot riding the curve, with live projections to both axes and an optional tangent."""
        end = points[-1]
        gold = self.colors["gold"]
        spec = escape(json.dumps({"points": [[round(x, 1), round(y, 1)] for x, y in points], "floor": round(floor, 1),
                                  "wall": round(wall, 1), "dur": round(dur, 3), "delay": delay, "slope": slope}, separators=(",", ":")))
        live = f' data-tracer="{spec}"' if animate else ""
        guide = f'stroke="{gold}" stroke-width="3" stroke-dasharray="11 10" stroke-linecap="round"'
        before = points[-4]
        ux, uy = heading(before, end)
        tangent = (f'<line data-part="tangent" x1="{end[0] - ux * slope:.1f}" y1="{end[1] - uy * slope:.1f}" x2="{end[0] + ux * slope:.1f}" '
                   f'y2="{end[1] + uy * slope:.1f}" stroke="{self.colors["ok"]}" stroke-width="6" stroke-linecap="round" '
                   f'style="filter:drop-shadow(0 0 8px {self.colors["ok"]}aa)"/>' if slope else "")
        return (f'<g{live}><line data-part="drop" x1="{end[0]:.1f}" y1="{end[1]:.1f}" x2="{end[0]:.1f}" y2="{floor:.1f}" {guide}/>'
                f'<line data-part="reach" x1="{end[0]:.1f}" y1="{end[1]:.1f}" x2="{wall:.1f}" y2="{end[1]:.1f}" {guide}/>{tangent}'
                f'<circle data-part="dot" cx="{end[0]:.1f}" cy="{end[1]:.1f}" r="14" fill="{gold}" style="filter:drop-shadow(0 0 11px {gold})"/></g>')


MANIM = Manim()


def _curve(left, right, low, high, steps=44) -> list[Point]:
    """A logistic rise drawn in frame pixels."""
    def at(t):
        return 1 / (1 + math.exp(-9 * (t - .46)))
    floor, span = at(0), at(1) - at(0)
    return [(left + (right - left) * i / steps, low + (high - low) * (at(i / steps) - floor) / span) for i in range(steps + 1)]


@MANIM.stage("hook", share=.54)
def traces_function(scene: Stage) -> str:
    """The question becomes a function: a point climbs it and projects onto both axes."""
    w, h = scene.width, scene.height
    left, floor, top = w * .10, h * .86, h * .09
    right = w * .93
    curve = _curve(left + 20, right - w * .10, floor - h * .06, top + h * .13)
    body = MANIM.axes(left, top + 20, right - left - 20, floor - top - 20)
    line = drawn(smooth(curve), MANIM.colors["accent"], 9, scene.animate, delay=.06, dur=.62)
    stop = curve[: round(len(curve) * .74)]
    return (body + f'<g style="filter:drop-shadow(0 0 11px #58c4ddb0)">{line}</g>'
            + MANIM.tracer(stop, floor, left, scene.animate, dur=max(.8, scene.seconds * .8), slope=w * .13)
            + MANIM.italic(right + 8, floor + 46, "x", 44, anchor="middle")
            + MANIM.italic(left + 30, top + 26, "f(x)", 44, "accent"))


@MANIM.stage("callout", share=.50)
def combines_vectors(scene: Stage) -> str:
    """Two basis vectors and the sum they make."""
    w, h = scene.width, scene.height
    origin = w * .24, h * .84
    a, b = (w * .30, -h * .10), (w * .12, -h * .50)
    first, second = (origin[0] + a[0], origin[1] + a[1]), (origin[0] + b[0], origin[1] + b[1])
    total = first[0] + b[0], first[1] + b[1]
    return (MANIM.axes(w * .10, h * .10, w * .80, h * .74)
            + MANIM.dashed(first, total, "warn", scene.animate) + MANIM.dashed(second, total, "ok", scene.animate)
            + MANIM.vector(origin, first, "ok", scene.animate, delay=.06) + MANIM.vector(origin, second, "warn", scene.animate, delay=.14)
            + MANIM.vector(origin, total, "gold", scene.animate, weight=9, delay=.32))


@MANIM.stage("flag", share=.52)
def bounds_error(scene: Stage) -> str:
    """A caveat is an error band: the value may land anywhere inside it."""
    w, h = scene.width, scene.height
    c = MANIM.colors
    left, right, floor, top = w * .10, w * .76, h * .86, h * .10
    curve = _curve(left + 16, right - 10, floor - h * .13, top + h * .24)
    spread = h * .105
    upper = [(x, y - spread * (.25 + .75 * i / 44)) for i, (x, y) in enumerate(curve)]
    lower = [(x, y + spread * (.25 + .75 * i / 44)) for i, (x, y) in enumerate(curve)]
    band = f'<path d="{straight([*upper, *reversed(lower)])} Z" fill="{c["warn"]}" fill-opacity=".2"/>'
    edges = "".join(f'<path d="{smooth(edge)}" fill="none" stroke="{c["warn"]}" stroke-width="3" stroke-dasharray="11 10" stroke-linecap="round"/>' for edge in (upper, lower))
    note = scene.tune.get("note", "± ε")
    size = min(66.0, w * .15 / (max(3, len(note)) * MANIM.em))
    return (MANIM.axes(left, top + 16, right - left, floor - top - 16) + appear(band + edges, .2, scene.animate)
            + f'<g style="filter:drop-shadow(0 0 11px #58c4ddb0)">{drawn(smooth(curve), c["accent"], 8, scene.animate, delay=.04, dur=.5)}</g>'
            + MANIM.curly((right + 14, upper[-1][1]), (right + 14, lower[-1][1]), "gold", scene.animate)
            + appear(MANIM.italic(right + 66, (upper[-1][1] + lower[-1][1]) / 2 + size * .32, note, size, "gold"), .5, scene.animate))


@MANIM.stage("delta", share=.52)
def measures_interval(scene: Stage) -> str:
    """Both readings sit on a number line and a brace names the distance between them."""
    change = Change.read(scene.card)
    if not change or change.before == change.after:
        return ""
    w, h = scene.width, scene.height
    c = MANIM.colors
    low, high = sorted((change.before, change.after))
    step = nice_step((high - low) * 1.7, 6)
    start = math.floor((low - (high - low) * .3) / step) * step
    stop = math.ceil((high + (high - low) * .3) / step) * step
    if low >= 0:
        start = max(0.0, start)
    left, right, y = w * .05, w * .93, h * .72

    def at(value):
        return left + 24 + (right - left - 60) * (value - start) / (stop - start)

    ticks = [start + i * step for i in range(round((stop - start) / step) + 1)]
    marks = " ".join(straight([(at(v), y - 13), (at(v), y + 13)]) for v in ticks)
    head = straight(arrowhead((right + 10, y), (1, 0), 20))
    line = (f'<path d="{straight([(left, y), (right + 10, y)])} {marks} {head}" fill="none" stroke="{c["ink"]}" stroke-width="4" '
            'stroke-linecap="round" stroke-linejoin="round" style="filter:drop-shadow(0 0 4px #f4f6fa55)"/>')
    labels = "".join(MANIM.text(at(v), y + 62, f"{v:g}", 34, "grey", anchor="middle") for v in ticks)
    a, b = at(change.before), at(change.after)
    mean, lift = (a + b) / 2, min(h * .34, abs(b - a) * .5)
    arc = quadratic((a, y - 24), (mean, y - 24 - lift * 2), (b, y - 26), 20)
    top = y - 24 - lift - 34
    note = scene.tune.get("note", f"Δ = {change.difference}")
    span = min(w * .9, max(abs(b - a) * 1.5, w * .5))
    size = min(68.0, span / (len(note) * MANIM.em))
    middle = max(size * len(note) * MANIM.em / 2, min(w - size * len(note) * MANIM.em / 2, mean))
    left_end, right_end = sorted((a, b))
    show_brace = scene.tune.get("brace") != "none"
    return (line + labels + MANIM.dashed((a, y), (a, top + 8), "grey", scene.animate, delay=.2)
            + MANIM.dashed((b, y), (b, top + 8), "gold", scene.animate, delay=.3)
            + MANIM.curved_vector(arc, "accent", scene.animate) + MANIM.dot((a, y), "ink", scene.animate, delay=.06) + MANIM.dot((b, y), "gold", scene.animate, r=16, delay=.46)
            + (MANIM.curly((left_end, top), (right_end, top), "gold", scene.animate, depth=40) if show_brace else "")
            + appear(MANIM.italic(middle, top - 62, note, size, "gold", anchor="middle"), .5, scene.animate))


@MANIM.stage("stamp", share=.84, owns_content=True)
def gathers_results(scene: Stage) -> str:
    """The results of a proof, gathered by one brace and closed with a tombstone."""
    items = scene.card.get("items", [])
    w, h = scene.width, scene.height
    c = MANIM.colors
    row = min(210.0, (h - 90) / max(1, len(items)))
    size = min(84.0, row * .5)
    top = max(8.0, (h - 90 - row * len(items)) * .32)
    bottom = top + row * len(items)
    parts = [MANIM.curly((66, bottom - 8), (66, top + 8), "gold", scene.animate, depth=52, delay=.08)]
    for i, item in enumerate(items):
        y = top + row * (i + .5)
        live = item["state"] == "LIVE"
        color = "gold" if live else "ok"
        parts.append(appear(MANIM.text(110, y + size * .3, item["text"], size, span=w - 110 - 240), .08 + i * .1, scene.animate))
        parts.append(appear(MANIM.italic(w - 74, y + size * .3, item["state"].lower(), size * .72, color, anchor="end"), .16 + i * .1, scene.animate))
        tick = straight([(w - 50, y + 2), (w - 35, y + 18), (w - 8, y - 20)])
        parts.append(f'<g style="filter:drop-shadow(0 0 7px {c[color]}aa)">{drawn(tick, c[color], 7, scene.animate, delay=.2 + i * .1, dur=.18)}</g>')
        if i:
            parts.append(f'<path d="M110 {y - row / 2:.1f}H{w:.1f}" stroke="{c["rule"]}" stroke-width="2"/>')
    parts.append(appear(f'<rect x="{w - 46:.1f}" y="{bottom + 30:.1f}" width="38" height="38" fill="{c["ink"]}"/>', .5, scene.animate))
    return "".join(parts)


@MANIM.stage("flow", share=.82, owns_content=True)
def composes_maps(scene: Stage) -> str:
    """Each step is an object. Luminous arrows are the maps between them."""
    nodes = scene.card["nodes"]
    w, h = scene.width, scene.height
    n = len(nodes)
    hues = ["accent", "violet", "gold", "warn", "ok"]
    if scene.wide:
        spots = [(w * (i + .5) / n, h * (.36 if i % 2 else .58)) for i in range(n)]
    else:
        spots = [(w * (.24 + .52 * i / max(1, n - 1)), h * (.10 + .74 * i / max(1, n - 1))) for i in range(n)]
    size = min([104.0, *(w * (.9 / n if scene.wide else .46) / (len(node) * MANIM.em) for node in nodes)])
    parts = []
    for i, (node, (x, y)) in enumerate(zip(nodes, spots)):
        hue = "ok" if i == n - 1 else hues[i % len(hues)]
        half = len(node) * size * MANIM.em / 2 + 34
        tall = size * .78
        box = (f'<rect x="{x - half:.1f}" y="{y - tall:.1f}" width="{half * 2:.1f}" height="{tall * 2:.1f}" rx="{tall:.1f}" fill="{MANIM.colors["paper"]}" '
               f'stroke="{MANIM.colors[hue]}" stroke-width="5" style="filter:drop-shadow(0 0 10px {MANIM.colors[hue]}88)"/>')
        parts.append(appear(box, .06 + i * .13, scene.animate, effect="popIn", origin=(x, y)))
        parts.append(appear(MANIM.italic(x, y + size * .3, node, size, hue, anchor="middle"), .08 + i * .13, scene.animate))
        if i < n - 1:
            u, v = spots[i + 1]
            after = len(nodes[i + 1]) * size * MANIM.em / 2 + 34
            if scene.wide:
                path = quadratic((x + half + 12, y), ((x + u) / 2, min(y, v) - 40), (u - after - 12, v), 14)
            else:
                path = quadratic((x + half * .5, y + tall + 14), (x + half * .55, (y + v) / 2 + 20), (u - after * .4, v - tall - 14), 14)
            parts.append(MANIM.curved_vector(path, "ink", scene.animate, weight=5, delay=.12 + i * .13))
    return "".join(parts)


@MANIM.annotates("spark_trend")
def projects(plot: Plot) -> str:
    """Drop the key reading onto both axes and brace the distance it covered."""
    left, top, right, bottom = plot.frame
    fx, fy = plot.focus
    _, by = plot.base
    parts = [MANIM.dashed((fx, fy + 14), (fx, bottom), "gold", plot.animate), MANIM.dashed((fx - 14, fy), (left, fy), "gold", plot.animate)]
    gap = abs(fy - by)
    x = right + 34
    label = plot.tune.get("note") or plot.difference
    if gap > 70 and plot.tune.get("brace") != "none":
        parts.append(MANIM.dashed(plot.base, (x - 6, by), "grey", plot.animate, delay=.36))
        if fx < right - 4:
            parts.append(MANIM.dashed((fx + 14, fy), (x - 6, fy), "gold", plot.animate, delay=.36))
        parts.append(MANIM.curly((x, min(fy, by)), (x, max(fy, by)), "gold", plot.animate, depth=36, delay=.46))
        room = plot.canvas[0] - x - 46
        words = label.split()
        size = min(54.0, room / (max(map(len, words)) * MANIM.em))
        middle = (fy + by) / 2 - (len(words) - 1) * size * .55
        parts.append(appear("".join(MANIM.italic(x + 46, middle + size * .3 + i * size * 1.1, word, size, "gold") for i, word in enumerate(words)), .54, plot.animate))
    elif label:
        size = 42.0
        spot = clear_spot((len(label) * size * MANIM.em, size * 1.1), (left + 20, 6, right, bottom), plot.focus, plot.segments, plot.taken)
        parts.append(appear(MANIM.italic((spot[0] + spot[2]) / 2, spot[3] - 10, label, size, "gold", anchor="middle"), .5, plot.animate))
    return "".join(parts)


@MANIM.annotates("bar_compare")
def braces_margin(plot: Plot) -> str:
    """Project both bar tips to the axis and brace the gap between them."""
    left, top, right, bottom = plot.frame
    (fx, fy), (bx, by) = plot.focus, plot.base
    parts = [MANIM.dashed((fx, fy), (fx, bottom), "gold", plot.animate), MANIM.dashed((bx, by), (bx, bottom), "grey", plot.animate)]
    label = plot.tune.get("note") or plot.difference
    if abs(fx - bx) > 44 and label and plot.tune.get("brace") != "none":
        a, b = sorted((fx, bx))
        y = max(66.0, top - 8)
        parts.append(MANIM.dashed((fx, fy), (fx, y + 4), "gold", plot.animate))
        if by < fy:
            parts.append(MANIM.dashed((bx, by), (bx, y + 4), "grey", plot.animate))
        parts.append(MANIM.curly((a, y), (b, y), "gold", plot.animate, depth=30, delay=.44))
        size = min(44.0, plot.canvas[0] * .7 / (len(label) * MANIM.em))
        half = len(label) * size * MANIM.em / 2
        parts.append(appear(MANIM.italic(max(half, min(plot.canvas[0] - half, (a + b) / 2)), y - 40, label, size, "gold", anchor="middle"), .52, plot.animate))
    return "".join(parts)
