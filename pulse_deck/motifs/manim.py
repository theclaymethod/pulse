"""Manim on a black canvas: number planes, Riemann sums, linear maps and braces that explain quantities."""
from __future__ import annotations

import json
import math
import re
from html import escape

from .base import Change, Motif, Plot, Point, Stage, appear, drawn
from .draw import arrowhead, brace, heading, quadratic, smooth, straight
from .layout import clear_spot, nice_step

BLEED = 420  # how far a plane runs past the drawing, so the frame edge crops it


def _blend(a: str, b: str, t: float) -> str:
    return "#" + "".join(f"{round(int(a[i:i + 2], 16) * (1 - t) + int(b[i:i + 2], 16) * t):02x}" for i in (1, 3, 5))


class Manim(Motif):
    name = "3b1b"
    illustrated = True
    line_scale = .8
    em = 0.51
    brackets = True
    options = {"brace": ("on", "none")}

    def svg_css(self) -> str:
        c = self.colors
        return f"""<style>
.pulse-3b1b text{{font-family:{self.font};font-weight:400}}
.pulse-3b1b .var{{font-style:italic}}
.pulse-3b1b .plot{{fill:none;stroke:none}}
.pulse-3b1b .guide{{stroke:{c['grid']};stroke-width:2;stroke-opacity:.42;stroke-dasharray:none}}
.pulse-3b1b circle[fill="{c['accent']}"]{{fill:{c['yellow']};stroke:{c['yellow']}}}
.pulse-3b1b circle[fill="{c['paper']}"]{{fill:{c['accent']}}}
.pulse-3b1b [data-pulse-ring]{{fill:none}}
.pulse-spark_trend .pulse-3b1b .val{{stroke:none}}
.pulse-3b1b .cell{{stroke:{c['ink']};stroke-width:2;stroke-opacity:.8}}
.pulse-3b1b [fill="{c['wash']}"]{{stroke:{c['yellow']};stroke-width:3}}
</style>"""

    def axes(self, left, top, width, height, *, xticks=(), yticks=()) -> str:
        bottom, right = top + height, left + width
        lines = [[(left, top - 22), (left, bottom), (right + 26, bottom)]]
        lines += [[(x, bottom - 10), (x, bottom + 10)] for x in xticks]
        lines += [[(left - 10, y), (left + 10, y)] for y in yticks]
        ink = self.colors["ink"]
        tips = " ".join(straight(arrowhead(tip, way, 20, .42)) + " Z" for tip, way in (((left, top - 38), (0, -1)), ((right + 42, bottom), (1, 0))))
        return f'<path d="{" ".join(map(straight, lines))}" stroke="{ink}" stroke-width="3" fill="none"/><path d="{tips}" fill="{ink}"/>'

    def bar(self, x, y, width, height, fill, attrs="", *, data=False) -> str:
        box = f'x="{x:.1f}" y="{y:.1f}" width="{width:.1f}" height="{height:.1f}"'
        if data:
            return f'<rect {box} fill="{fill}" fill-opacity=".62" stroke="{fill}" stroke-width="3"{attrs}/>'
        return f'<rect {box} fill="{fill}"{attrs}/>'

    def ribbon(self, points, color, floor, animate=True) -> str:
        """The region under a curve, shaded flat as `get_area_under_graph` does."""
        area = [(points[0][0], floor), *points, (points[-1][0], floor)]
        return f'<path d="{straight(area)} Z" fill="{color}" fill-opacity=".24"/>'

    def delta_arrow(self) -> str:
        return ("<svg viewBox='0 0 104 48' width='104' height='48' aria-hidden='true'>"
                "<g data-ambient='1' data-amp-x='3' data-amp-y='0' data-speed='.65'>"
                "<path d='M 6 24 H 76' stroke='currentColor' stroke-width='5'/><path d='M 72 11 L 98 24 L 72 37 Z' fill='currentColor'/></g></svg>")

    def pads(self, role, width, height, default):
        left, right, top, bottom = default
        if role == "spark_trend":
            return left, max(right, round(width * .235)), 84, bottom
        if role == "bar_compare":
            return left, right, top + 44, bottom
        return default

    # Reusable board pieces.

    def tex(self, x, y, value, size, color="ink", **kwargs) -> str:
        """Set math the way TeX does: variables in italic, numerals, operators and words upright."""
        node = self.text(x, y, value, size, color, **kwargs)
        start, end = node.index(">") + 1, node.rindex("<")
        body = re.sub(r"(?<![\w&;#])([a-zα-ω])(?![\w;])", r'<tspan font-style="italic">\1</tspan>', node[start:end])
        return node[:start] + body + node[end:]

    def reach(self, scene: Stage) -> tuple[float, float, float, float]:
        """Run the board off the frame, except toward words that sit beside it."""
        return -70 if scene.beside else -BLEED, 0, scene.width + BLEED, scene.height + BLEED

    def dissolved(self, content: str, area: tuple[float, float, float, float], *, top: float, left: float = 0, floor: float | None = None) -> str:
        """Fade a board out over `top` pixels below the words, `left` pixels beside them, and down to `floor`."""
        x, y, right, bottom = area
        box = f'x="{x:.1f}" y="{y:.1f}" width="{right - x:.1f}" height="{bottom - y:.1f}"'
        ramps = [("below", (x, y), (x, y + top))] if top else []
        ramps += [("beside", (x, y), (x + left, y))] if left else []
        ramps += [("floor", (x, floor), (x, floor - top))] if floor else []
        for name, clear, solid in ramps:
            content = (f'<defs><linearGradient id="ramp-{name}" gradientUnits="userSpaceOnUse" x1="{clear[0]:.1f}" y1="{clear[1]:.1f}" x2="{solid[0]:.1f}" y2="{solid[1]:.1f}">'
                       '<stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset="1" stop-color="#fff"/></linearGradient>'
                       f'<mask id="fade-{name}" maskUnits="userSpaceOnUse" {box}><rect {box} fill="url(#ramp-{name})"/></mask></defs>'
                       f'<g mask="url(#fade-{name})">{content}</g>')
        return content

    def plane(self, origin: Point, unit: float, scene: Stage, *, labels: tuple = ()) -> str:
        """`NumberPlane`: blue lines at each unit, faint ones between, white axes with ticks and numerals."""
        area = self.reach(scene)
        c = self.colors
        left, top, right, bottom = area
        x0, y0 = origin
        lines = {"minor": [], "major": []}
        for start, stop, zero, flat in ((left, right, x0, False), (top, bottom, y0, True)):
            for k in range(math.ceil((start - zero) / unit * 2), math.floor((stop - zero) / unit * 2) + 1):
                at = zero + k * unit / 2
                lines["minor" if k % 2 else "major"].append([(left, at), (right, at)] if flat else [(at, top), (at, bottom)])
        axes = [[(left, y0), (right, y0)], [(x0, top), (x0, bottom)]]
        marks = [[(x0 + k * unit, y0 - 9), (x0 + k * unit, y0 + 9)] for k in range(math.ceil((left - x0) / unit), math.floor((right - x0) / unit) + 1) if k]
        marks += [[(x0 - 9, y0 - k * unit), (x0 + 9, y0 - k * unit)] for k in range(math.ceil((y0 - bottom) / unit), math.floor((y0 - top) / unit) + 1) if k]
        numerals = "".join(self.text(x0 + v * unit, y0 + 44, str(v), 30, anchor="middle") for v in labels)
        d = {name: " ".join(map(straight, group)) for name, group in (*lines.items(), ("axes", axes), ("marks", marks))}
        board = (f'<g fill="none"><path d="{d["minor"]}" stroke="{c["grid"]}" stroke-opacity=".17" stroke-width="1.5"/>'
                 f'<path d="{d["major"]}" stroke="{c["grid"]}" stroke-opacity=".52" stroke-width="2"/>'
                 f'<path d="{d["axes"]} {d["marks"]}" stroke="{c["ink"]}" stroke-width="3"/></g>')
        return self.dissolved(board, area, top=unit * 1.5, left=unit * 1.5 if scene.beside else 0, floor=scene.height + 60) + numerals

    def vector(self, start: Point, tip: Point, color: str, animate: bool, *, weight: float = 9, delay: float = .1, dur: float = .32) -> str:
        """A `Vector`: a flat stroke with a solid triangular tip."""
        ux, uy = heading(start, tip)
        size = min(weight * 3.6, math.dist(start, tip) * .4)
        pigment = self.colors[color]
        neck = tip[0] - ux * size * .92, tip[1] - uy * size * .92
        head = appear(f'<path d="{straight(arrowhead(tip, (ux, uy), size, .46))} Z" fill="{pigment}"/>', delay + dur * .72, animate, effect="popIn", dur=.16, origin=neck)
        shaft = drawn(straight([start, neck]), pigment, weight, animate, delay=delay, dur=dur).replace('stroke-linecap="round"', 'stroke-linecap="butt"')
        return shaft + head

    def curved_vector(self, points: list[Point], color: str, animate: bool, *, weight: float = 6, delay: float = .2) -> str:
        pigment = self.colors[color]
        tip = points[-1]
        way = heading(points[-3], tip)
        neck = tip[0] - way[0] * weight * 3, tip[1] - way[1] * weight * 3
        head = appear(f'<path d="{straight(arrowhead(tip, way, weight * 4, .46))} Z" fill="{pigment}"/>', delay + .3, animate, effect="popIn", dur=.16, origin=neck)
        return drawn(smooth([*points[:-2], neck]), pigment, weight, animate, delay=delay, dur=.4) + head

    def dashed(self, a: Point, b: Point, color: str, animate: bool, *, delay: float = .3) -> str:
        line = (f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" y2="{b[1]:.1f}" stroke="{self.colors[color]}" '
                'stroke-width="3" stroke-dasharray="12 9"/>')
        return appear(line, delay, animate)

    def curly(self, a: Point, b: Point, color: str, animate: bool, *, depth: float = 34, delay: float = .4) -> str:
        middle = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        body = f'<path d="{brace(a, b, depth)}" fill="{self.colors[color]}"/>'
        return appear(body, delay, animate, effect="popIn", dur=.26, origin=middle)

    def dot(self, at: Point, color: str, animate: bool, *, r: float = 12, delay: float = .2) -> str:
        pigment = self.colors[color]
        return appear(f'<circle cx="{at[0]:.1f}" cy="{at[1]:.1f}" r="{r}" fill="{pigment}" style="fill:{pigment};stroke:none"/>',
                      delay, animate, effect="popIn", dur=.2, origin=at)

    def tracer(self, points: list[Point], floor: float, wall: float, animate: bool, *, dur: float, delay: float = .1, slope: float = 0) -> str:
        """A dot riding the curve, with live projections to both axes and an optional tangent."""
        end = points[-1]
        yellow, ink = self.colors["yellow"], self.colors["ink"]
        spec = escape(json.dumps({"points": [[round(x, 1), round(y, 1)] for x, y in points], "floor": round(floor, 1),
                                  "wall": round(wall, 1), "dur": round(dur, 3), "delay": delay, "slope": slope}, separators=(",", ":")))
        live = f' data-tracer="{spec}"' if animate else ""
        guide = f'stroke="{ink}" stroke-width="3" stroke-dasharray="12 9"'
        ux, uy = heading(points[-4], end)
        tangent = (f'<line data-part="tangent" x1="{end[0] - ux * slope:.1f}" y1="{end[1] - uy * slope:.1f}" x2="{end[0] + ux * slope:.1f}" '
                   f'y2="{end[1] + uy * slope:.1f}" stroke="{yellow}" stroke-width="6"/>' if slope else "")
        return (f'<g{live}><line data-part="drop" x1="{end[0]:.1f}" y1="{end[1]:.1f}" x2="{end[0]:.1f}" y2="{floor:.1f}" {guide}/>'
                f'<line data-part="reach" x1="{end[0]:.1f}" y1="{end[1]:.1f}" x2="{wall:.1f}" y2="{end[1]:.1f}" {guide}/>{tangent}'
                f'<circle data-part="dot" cx="{end[0]:.1f}" cy="{end[1]:.1f}" r="13" fill="{ink}"/></g>')

    def riemann(self, curve, origin: Point, unit: float, start: float, stop: float, step: float, animate: bool) -> str:
        """`get_riemann_rectangles`: left-hand sums graded from blue to green, outlined in black."""
        c = self.colors
        count = round((stop - start) / step)
        parts = []
        for i in range(count):
            x = start + i * step
            tall = curve(x) * unit
            color = _blend(c["accent"], c["ok"], i / max(1, count - 1))
            box = (f'<rect x="{origin[0] + x * unit:.1f}" y="{origin[1] - tall:.1f}" width="{step * unit:.1f}" height="{tall:.1f}" fill="{color}" '
                   f'fill-opacity=".78" stroke="{c["paper"]}" stroke-width="2.5"/>')
            parts.append(appear(box, .10 + i * .028, animate, effect="growY", dur=.34, origin=(origin[0] + x * unit, origin[1])))
        return "".join(parts)


MANIM = Manim()


def _logistic(top: float, middle: float, pace: float, base: float = 0.0):
    return lambda x: base + top / (1 + math.exp(-pace * (x - middle)))


def _graph(curve, origin: Point, unit: float, start: float, stop: float, steps: int = 60) -> list[Point]:
    return [(origin[0] + x * unit, origin[1] - curve(x) * unit) for x in (start + (stop - start) * i / steps for i in range(steps + 1))]


@MANIM.stage("hook", share=.60)
def traces_function(scene: Stage) -> str:
    """The question becomes a function. A tangent climbs it while the sum underneath fills in."""
    w, h = scene.width, scene.height
    unit = min(w / 8.2, h / 5.4)
    origin = (w - unit * 7) / 2, h - unit * .95
    curve = _logistic(3.15, 3.1, 1.35, .28)
    ride = _graph(curve, origin, unit, .9, 4.6)
    shown = _graph(curve, origin, unit, -.4, 7.1)
    c = MANIM.colors
    end = shown[-1]
    return (MANIM.plane(origin, unit, scene, labels=(1, 2, 3, 4, 5, 6, 7))
            + MANIM.riemann(curve, origin, unit, 0, 7, .25, scene.animate)
            + drawn(smooth(shown), c["accent"], 7, scene.animate, delay=.06, dur=.62)
            + MANIM.tracer(ride, origin[1], origin[0], scene.animate, dur=max(.8, scene.seconds * .8), slope=unit * 1.25)
            + MANIM.tex(end[0] - unit * .1, end[1] - unit * .32, "f(x)", 58, "accent", anchor="end"))


@MANIM.stage("callout", share=.54)
def applies_map(scene: Stage) -> str:
    """A linear map: the grid shears, and the basis vectors carry it along."""
    w, h = scene.width, scene.height
    c = MANIM.colors
    unit = min(w / 3.9, h / 3.7)
    origin = w * .34, h * .84
    i_hat, j_hat = (1.9, .55), (-.45, 1.9)

    def at(a, b):
        return origin[0] + (a * i_hat[0] + b * j_hat[0]) * unit, origin[1] - (a * i_hat[1] + b * j_hat[1]) * unit

    lines = [k / 2 for k in range(-12, 13)]
    grid = " ".join([straight([at(k, -6), at(k, 6)]) for k in lines] + [straight([at(-6, k), at(6, k)]) for k in lines])
    axes = " ".join([straight([at(-9, 0), at(9, 0)]), straight([at(0, -9), at(0, 9)])])
    square = straight([at(0, 0), at(1, 0), at(1, 1), at(0, 1)])
    i_tip, j_tip, total = at(1, 0), at(0, 1), at(1, 1)
    board = f'<g fill="none"><path d="{grid}" stroke="{c["grid"]}" stroke-width="2" stroke-opacity=".5"/><path d="{axes}" stroke="{c["ink"]}" stroke-width="3"/></g>'
    return (MANIM.dissolved(appear(board, 0, scene.animate), MANIM.reach(scene), top=h * .3, left=w * .2 if scene.beside else 0)
            + appear(f'<path d="{square} Z" fill="{c["yellow"]}" fill-opacity=".22"/>', .3, scene.animate)
            + MANIM.dashed(i_tip, total, "warn", scene.animate) + MANIM.dashed(j_tip, total, "ok", scene.animate)
            + MANIM.vector(at(0, 0), i_tip, "ok", scene.animate, delay=.06) + MANIM.vector(at(0, 0), j_tip, "warn", scene.animate, delay=.14)
            + MANIM.vector(at(0, 0), total, "yellow", scene.animate, delay=.32))


@MANIM.stage("flag", share=.54)
def spreads_out(scene: Stage) -> str:
    """A caveat is a distribution: the middle is likely, and the rest still happens."""
    w, h = scene.width, scene.height
    c = MANIM.colors
    unit = min(w / 7.6, h / 4.6)
    origin = w / 2, h - unit * 1.42

    def bell(x):
        return 2.55 * math.exp(-x * x / 1.7)

    curve = _graph(bell, origin, unit, -4.6, 4.6, 80)
    sigma = 1.0
    inside = _graph(bell, origin, unit, -sigma, sigma, 30)
    left, right = origin[0] - sigma * unit, origin[0] + sigma * unit
    fill = f'<path d="{straight([(left, origin[1]), *inside, (right, origin[1])])} Z" fill="{c["accent"]}" fill-opacity=".55"/>'
    tails = f'<path d="{straight([(curve[0][0], origin[1]), *curve, (curve[-1][0], origin[1])])} Z" fill="{c["accent"]}" fill-opacity=".16"/>'
    note = scene.tune.get("note", "μ ± σ")
    size = min(56.0, w * .8 / (max(3, len(note)) * MANIM.em))
    return (MANIM.plane(origin, unit, scene) + appear(tails + fill, .22, scene.animate)
            + drawn(smooth(curve), c["accent"], 7, scene.animate, delay=.04, dur=.6)
            + MANIM.dashed((origin[0], origin[1]), (origin[0], origin[1] - bell(0) * unit), "ink", scene.animate, delay=.3)
            + MANIM.curly((right, origin[1] + 20), (left, origin[1] + 20), "gold", scene.animate, depth=36)
            + appear(MANIM.tex(origin[0], origin[1] + 62 + size * .8, note, size, "gold", anchor="middle",
                               css=f"paint-order:stroke;stroke:{c['paper']};stroke-width:14px"), .5, scene.animate))


@MANIM.stage("delta", share=.50)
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
    left, right, y = 0, w, h * .74

    def at(value):
        return left + 34 + (right - left - 92) * (value - start) / (stop - start)

    ticks = [start + i * step for i in range(round((stop - start) / step) + 1)]
    minor = [start + i * step / 5 for i in range(round((stop - start) / step) * 5 + 1) if i % 5]
    marks = " ".join([straight([(at(v), y - 16), (at(v), y + 16)]) for v in ticks] + [straight([(at(v), y - 8), (at(v), y + 8)]) for v in minor])
    line = (f'<path d="{straight([(left, y), (right - 18, y)])} {marks}" fill="none" stroke="{c["ink"]}" stroke-width="3.5"/>'
            f'<path d="{straight(arrowhead((right, y), (1, 0), 24, .42))} Z" fill="{c["ink"]}"/>')
    labels = "".join(MANIM.text(at(v), y + 66, f"{v:g}", 40, anchor="middle") for v in ticks)
    a, b = at(change.before), at(change.after)
    mean, lift = (a + b) / 2, min(h * .22, abs(b - a) * .42)
    arc = quadratic((a, y - 26), (mean, y - 26 - lift * 2), (b, y - 28), 20)
    top = y - 26 - lift - 32
    note = scene.tune.get("note", f"Δ = {change.difference}")
    size = min(72.0, max(40.0, top - 84), min(w * .9, max(abs(b - a) * 1.5, w * .55)) / (len(note) * MANIM.em))
    half = size * len(note) * MANIM.em / 2
    middle = max(half, min(w - half, mean))
    ends = sorted((a, b))
    show_brace = scene.tune.get("brace") != "none"
    span = f'<path d="{straight([(a, y), (b, y)])}" stroke="{c["gold"]}" stroke-width="9"/>'
    return (line + labels + appear(span, .3, scene.animate) + MANIM.dashed((a, y - 22), (a, top + 8), "accent", scene.animate, delay=.2)
            + MANIM.dashed((b, y - 22), (b, top + 8), "yellow", scene.animate, delay=.3)
            + MANIM.curved_vector(arc, "ink", scene.animate) + MANIM.dot((a, y), "accent", scene.animate, r=15, delay=.06) + MANIM.dot((b, y), "yellow", scene.animate, r=15, delay=.46)
            + (MANIM.curly((ends[0], top), (ends[1], top), "gold", scene.animate, depth=42) if show_brace else "")
            + appear(MANIM.tex(middle, top - 64, note, size, "gold", anchor="middle"), .5, scene.animate))


@MANIM.stage("stamp", share=.70, owns_content=True)
def gathers_results(scene: Stage) -> str:
    """The results of a proof, gathered by one brace. The last is boxed, as a conclusion is."""
    items = scene.card.get("items", [])
    w, h = scene.width, scene.height
    c = MANIM.colors
    row = min(190.0, h / max(1, len(items)))
    size = min(84.0, row * .5)
    top = max(4.0, (h - row * len(items)) * .2)
    bottom = top + row * len(items)
    parts = [MANIM.curly((62, bottom - 8), (62, top + 8), "gold", scene.animate, depth=52, delay=.08)]
    if items:
        tall = min(row * .86, size * 1.5)
        parts.append(appear(f'<rect x="82" y="{bottom - row / 2 - tall / 2:.1f}" width="{w - 74:.1f}" height="{tall:.1f}" fill="{c["yellow"]}" fill-opacity=".13" '
                            f'stroke="{c["yellow"]}" stroke-width="4"/>', 0, scene.animate, dur=.1))
    for i, item in enumerate(items):
        y = top + row * (i + .5)
        color = "yellow" if item["state"] == "LIVE" else "ok"
        parts.append(appear(MANIM.text(104, y + size * .3, item["text"], size, span=w - 104 - 250), .08 + i * .1, scene.animate))
        parts.append(appear(MANIM.text(w - 72, y + size * .3, item["state"].lower(), size * .74, color, anchor="end"), .16 + i * .1, scene.animate))
        tick = straight([(w - 50, y + 4), (w - 35, y + 20), (w - 6, y - 20)])
        parts.append(drawn(tick, c[color], 7, scene.animate, delay=.2 + i * .1, dur=.18).replace('linecap="round"', 'linecap="butt"').replace('linejoin="round"', 'linejoin="miter"'))
    return "".join(parts)


@MANIM.stage("flow", share=.80, owns_content=True)
def composes_maps(scene: Stage) -> str:
    """Each step is a labelled block and a plain arrow is the map to the next."""
    nodes = scene.card["nodes"]
    w, h = scene.width, scene.height
    c = MANIM.colors
    n = len(nodes)
    hues = ["accent", "gold", "violet", "warn"]
    size = min([92.0, 92.0 if scene.wide else h / (n * 3.4), *((w * .9 / n if scene.wide else w * .62) / ((len(node) + 2) * MANIM.em) for node in nodes)])
    tall = size * 1.9
    if scene.wide:
        wide = min(w / n * .66, max(len(node) for node in nodes) * size * MANIM.em + size * 1.4)
        spots = [(w * (i + .5) / n, h * .5) for i in range(n)]
    else:
        wide = max(w * .44, max(len(node) for node in nodes) * size * MANIM.em + size * 1.6)
        gap = min(150.0, (h - 60 - tall * n) / max(1, n - 1))
        first = max(48.0, (h - tall * n - gap * (n - 1)) * .3) + tall / 2
        spots = [(w / 2, first + i * (tall + gap)) for i in range(n)]
    parts = []
    for i, (node, (x, y)) in enumerate(zip(nodes, spots)):
        pigment = c["ok" if i == n - 1 else hues[i % len(hues)]]
        box = (f'<rect x="{x - wide / 2:.1f}" y="{y - tall / 2:.1f}" width="{wide:.1f}" height="{tall:.1f}" fill="{_blend(c["paper"], pigment, .24)}" '
               f'stroke="{pigment}" stroke-width="4"/>')
        parts.append(appear(box, .06 + i * .13, scene.animate, effect="popIn", origin=(x, y)))
        parts.append(appear(MANIM.text(x, y + size * .32, node, size, anchor="middle"), .08 + i * .13, scene.animate))
        if i < n - 1:
            u, v = spots[i + 1]
            ends = ((x + wide / 2 + 12, y), (u - wide / 2 - 12, v)) if scene.wide else ((x, y + tall / 2 + 12), (u, v - tall / 2 - 12))
            parts.append(MANIM.vector(*ends, "ink", scene.animate, weight=8, delay=.12 + i * .13))
    return "".join(parts)


@MANIM.annotates("spark_trend")
def projects(plot: Plot) -> str:
    """Drop the key reading onto both axes and brace the distance it covered."""
    left, top, right, bottom = plot.frame
    fx, fy = plot.focus
    _, by = plot.base
    parts = [MANIM.dashed((fx, fy + 14), (fx, bottom), "yellow", plot.animate), MANIM.dashed((fx - 14, fy), (left, fy), "yellow", plot.animate)]
    gap = abs(fy - by)
    x = right + 34
    label = plot.tune.get("note") or plot.difference
    if gap > 70 and plot.tune.get("brace") != "none":
        clear = max([plot.base[0], *(box[2] + 10 for box in plot.taken if box[0] - 40 < plot.base[0] < box[2] and box[1] - 4 < by < box[3] + 4)])
        parts.append(MANIM.dashed((clear, by), (x - 6, by), "grey", plot.animate, delay=.36))
        if fx < right - 4:
            parts.append(MANIM.dashed((fx + 14, fy), (x - 6, fy), "yellow", plot.animate, delay=.36))
        parts.append(MANIM.curly((x, min(fy, by)), (x, max(fy, by)), "gold", plot.animate, depth=36, delay=.46))
        room = plot.canvas[0] - x - 46
        words = label.split()
        size = min(54.0, room / (max(map(len, words)) * MANIM.em))
        middle = (fy + by) / 2 - (len(words) - 1) * size * .55
        parts.append(appear("".join(MANIM.tex(x + 46, middle + size * .3 + i * size * 1.1, word, size, "gold") for i, word in enumerate(words)), .54, plot.animate))
    elif label:
        size = 42.0
        spot = clear_spot((len(label) * size * MANIM.em, size * 1.1), (left + 20, 6, right, bottom), plot.focus, plot.segments, plot.taken)
        parts.append(appear(MANIM.tex((spot[0] + spot[2]) / 2, spot[3] - 10, label, size, "gold", anchor="middle"), .5, plot.animate))
    return "".join(parts)


@MANIM.annotates("bar_compare")
def braces_margin(plot: Plot) -> str:
    """Project both bar tips to the axis and brace the gap between them."""
    left, top, right, bottom = plot.frame
    (fx, fy), (bx, by) = plot.focus, plot.base
    parts = [MANIM.dashed((fx, fy), (fx, bottom), "yellow", plot.animate), MANIM.dashed((bx, by), (bx, bottom), "grey", plot.animate)]
    label = plot.tune.get("note") or plot.difference
    if abs(fx - bx) > 44 and label and plot.tune.get("brace") != "none":
        a, b = sorted((fx, bx))
        y = max(92.0, top - 8)
        parts.append(MANIM.dashed((fx, fy), (fx, y + 4), "yellow", plot.animate))
        if by < fy:
            parts.append(MANIM.dashed((bx, by), (bx, y + 4), "grey", plot.animate))
        parts.append(MANIM.curly((a, y), (b, y), "gold", plot.animate, depth=30, delay=.44))
        size = min(44.0, plot.canvas[0] * .7 / (len(label) * MANIM.em))
        half = len(label) * size * MANIM.em / 2
        parts.append(appear(MANIM.tex(max(half, min(plot.canvas[0] - half, (a + b) / 2)), y - 40, label, size, "gold", anchor="middle"), .52, plot.animate))
    return "".join(parts)
