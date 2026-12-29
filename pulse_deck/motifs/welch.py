"""A dark studio table: matte solids under one warm light, fine leaders and a few plain words."""
from __future__ import annotations

import math

from .base import Change, Motif, Plot, Point, Stage, anim, appear, drawn
from .draw import arrowhead, straight
from .layout import blocked, crossing, overlap, path_blocked
from .solid import Camera, Solid, lit, mix

GRAZE = "#fff3dc"  # the key light where it catches an edge
SLATE, STONE, BRASS = "#46697a", "#8d8170", "#d8a53c"
RELIEF = ("#1f3a45", "#3f6b76", "#9a8c74", "#e6bb5c")  # valley to ridge


def relief(t: float) -> str:
    """Height as pigment, from cool valleys to warm ridges."""
    at = max(0.0, min(.9999, t)) * (len(RELIEF) - 1)
    return mix(RELIEF[int(at)], RELIEF[int(at) + 1], at % 1)


class Welch(Motif):
    name = "welch"
    illustrated = True
    tabulates = True
    em = 0.52
    lift = 26.0
    options = {"pin": ("on", "none")}

    def svg_css(self) -> str:
        c = self.colors
        return f"""<style>
.pulse-welch text{{font-family:{self.font};font-variant-numeric:tabular-nums}}
.pulse-welch .plot{{fill:none;stroke:none}}
.pulse-welch .guide{{stroke:{c['brown']};stroke-opacity:.34;stroke-dasharray:none;stroke-width:1.5}}
.pulse-welch .cell{{stroke:{c['paper']};stroke-opacity:1;stroke-width:3}}
.pulse-welch>path[pathLength][stroke="{c['accent']}"]{{stroke-width:5}}
.pulse-welch circle[fill="{c['accent']}"]{{stroke:{c['accent']};stroke-width:0}}
.pulse-welch circle[fill="{c['paper']}"]{{fill:{c['accent']};stroke-width:0}}
.pulse-welch [data-pulse-ring]{{fill:none}}
.pulse-welch .val{{stroke:none}}
.pulse-welch [fill="{c['wash']}"]{{stroke:{c['gold']};stroke-width:2}}
</style><defs><linearGradient id="face" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#5a4a28"/><stop offset=".55" stop-color="#2b251b"/><stop offset="1" stop-color="#191613"/></linearGradient>
<linearGradient id="matte" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{GRAZE}" stop-opacity=".20"/><stop offset=".5" stop-color="{GRAZE}" stop-opacity="0"/><stop offset="1" stop-color="#0c0a09" stop-opacity=".30"/></linearGradient></defs>"""

    def axes(self, left, top, width, height, *, xticks=(), yticks=()) -> str:
        bottom, right = top + height, left + width
        brown = self.colors["brown"]
        lines = [[(left, top - 26), (left, bottom), (right + 34, bottom)]] + [[(x, bottom), (x, bottom + 9)] for x in xticks]
        tips = " ".join(straight(arrowhead(tip, way, 15, .40)) + " Z" for tip, way in (((left, top - 38), (0, -1)), ((right + 46, bottom), (1, 0))))
        return (f'<path d="{" ".join(map(straight, lines))}" stroke="{brown}" stroke-width="2.6" fill="none"/>'
                f'<path d="{tips}" fill="{brown}"/>')

    def bar(self, x, y, width, height, fill, attrs="", *, data=False) -> str:
        box = f'x="{x:.1f}" y="{y:.1f}" width="{width:.1f}" height="{height:.1f}"'
        if data:
            return f'<g{attrs}>{slab(x, y, width, height, fill, (x + width + 260, y - 420), .945)}</g>'
        return f'<rect {box} fill="{fill}"{attrs}/>'

    def ribbon(self, points, color, floor, animate=True) -> str:
        """The trend as the cut face of a solid. Its measured edge is the front one."""
        middle = (points[0][0] + points[-1][0]) / 2, min(y for _, y in points) - 420
        back = [_toward(p, middle, .085) for p in points]
        tops = []
        for i in range(len(points) - 1):
            (ax, ay), (bx, by) = points[i], points[i + 1]
            shade = .95 - .42 * abs(by - ay) / math.dist(points[i], points[i + 1])
            tops.append((abs((ax + bx) / 2 - middle[0]), f'<path d="{straight([points[i], points[i + 1], back[i + 1], back[i]])} Z" fill="{lit(mix(color, "#6d5524", .45), shade)}"/>'))
        front = [(points[0][0], floor), *points, (points[-1][0], floor)]
        seams = " ".join(straight([p, (p[0], floor)]) for p in points[1:-1])
        ridges = " ".join(straight([p, q]) for p, q in zip(points[1:-1], back[1:-1]))
        return ("".join(face for _, face in sorted(tops, reverse=True))
                + f'<path d="{straight(back)}" fill="none" stroke="{GRAZE}" stroke-opacity=".45" stroke-width="1.5"/><path d="{ridges}" stroke="#0c0a09" stroke-opacity=".35" stroke-width="1.5" fill="none"/>'
                f'<path d="{straight(front)} Z" fill="url(#face)"/><path d="{seams}" stroke="{GRAZE}" stroke-opacity=".13" stroke-width="1.5" fill="none"/>')

    def delta_arrow(self) -> str:
        return ("<svg viewBox='0 0 104 48' width='104' height='48' aria-hidden='true'>"
                "<g data-ambient='1' data-amp-x='3' data-amp-y='0' data-speed='.65'>"
                "<path d='M 6 24 H 84' stroke='currentColor' stroke-width='3'/><path d='M 80 15 L 99 24 L 80 33 Z' fill='currentColor'/></g></svg>")

    def pads(self, role, width, height, default):
        left, right, top, bottom = default
        if role == "spark_trend":
            return left, right, max(top, 176), min(bottom + 62, 176)
        if role == "bar_compare":
            return left, right, max(top, 118), bottom
        return default

    def backdrop(self, width, height, panel, seed=0) -> str:
        """Matte charcoal with one warm key from the upper left and the light falling off across the table."""
        return (f"<svg class='backdrop' viewBox='0 0 {width} {height}' preserveAspectRatio='none' aria-hidden='true'><defs>"
                "<radialGradient id='key' gradientUnits='userSpaceOnUse' cx='" f"{width * .2:.0f}' cy='{-height * .1:.0f}' r='{max(width, height) * 1.15:.0f}" "'><stop offset='0' stop-color='#3d342a'/><stop offset='.38' stop-color='#231f1b'/><stop offset='.75' stop-color='#141312'/><stop offset='1' stop-color='#0d0d0d'/></radialGradient>"
                "<radialGradient id='table' gradientUnits='userSpaceOnUse' cx='0' cy='0' r='1' gradientTransform='translate(" f"{width * .5:.0f} {height * .72:.0f}) scale({width * .62:.0f} {height * .26:.0f}" ")'><stop offset='0' stop-color='#54483a' stop-opacity='.40'/><stop offset='1' stop-color='#54483a' stop-opacity='0'/></radialGradient></defs>"
                f"<rect width='{width}' height='{height}' fill='url(#key)'/><rect width='{width}' height='{height}' fill='url(#table)'/></svg>")

    # Reusable table pieces.

    def node(self, at: Point, color: str, animate: bool, *, delay: float = .3) -> str:
        """The dot that anchors a leader."""
        x, y = at
        return appear(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="10.5" fill="#0c0a09" fill-opacity=".55"/><circle cx="{x:.1f}" cy="{y:.1f}" r="7" fill="{self.colors[color]}"/>',
                      delay, animate, effect="popIn", dur=.2, origin=at)

    def leader(self, points: list[Point], animate: bool, *, color: str = "tan", delay: float = .34) -> str:
        casing = drawn(straight(points), "#0c0a09", 6, animate, delay=delay, dur=.3, extra=' stroke-opacity=".42"')
        return casing + drawn(straight(points), self.colors[color], 2.4, animate, delay=delay, dur=.3)

    def pin(self, target: Point, shelf: float, end_x: float, animate: bool, *, color: str = "tan", dot: str = "gold", delay: float = .34, end: float | None = None) -> str:
        """A fine line that leaves its target at 45 degrees and turns onto a level shelf."""
        side = 1 if end_x >= target[0] else -1
        # Steepen the climb where 45 degrees would overshoot the shelf.
        run = min(abs(shelf - target[1]), max(60.0, abs(end_x - target[0]) * .62)) if end is None else abs(shelf - target[1])
        return self.leader([target, (target[0] + side * run, shelf), (end_x if end is None else end, shelf)], animate, color=color, delay=delay) + self.node(target, dot, animate, delay=delay - .1)

    def shadow(self, center: Point, reach: float, *, flat: float = .30) -> str:
        return f'<ellipse cx="{center[0]:.1f}" cy="{center[1]:.1f}" rx="{reach:.1f}" ry="{reach * flat:.1f}" fill="#050404" fill-opacity=".72" style="filter:blur(26px)"/>'

    def turning(self, solid: Solid, scene: Stage, sweep: float = 13.0, *, delay: float = 0.0) -> str:
        """A solid on a slow turntable."""
        body = solid.svg(sweep=sweep if scene.animate else 0, seconds=max(1.0, scene.seconds))
        return appear(body, delay, scene.animate, effect="fadeIn", dur=.3)


def _toward(point: Point, eye: Point, part: float) -> Point:
    return point[0] + (eye[0] - point[0]) * part, point[1] + (eye[1] - point[1]) * part


def slab(x, y, width, height, fill, eye: Point, scale: float) -> str:
    """A block in one-point perspective. The front face is the measured rectangle, untouched."""
    corners = {"tl": (x, y), "tr": (x + width, y), "br": (x + width, y + height), "bl": (x, y + height)}
    back = {key: _toward(p, eye, 1 - scale) for key, p in corners.items()}
    faces = []
    if eye[0] > x + width:
        faces.append(([corners["tr"], corners["br"], back["br"], back["tr"]], .30))
    elif eye[0] < x:
        faces.append(([corners["tl"], corners["bl"], back["bl"], back["tl"]], .46))
    if eye[1] < y:
        faces.append(([corners["tl"], corners["tr"], back["tr"], back["tl"]], .97))
    sides = "".join(f'<path d="{straight(points)} Z" fill="{lit(fill, shade)}"/>' for points, shade in faces)
    box = f'x="{x:.1f}" y="{y:.1f}" width="{width:.1f}" height="{height:.1f}"'
    # The base rectangle keeps the exact data pigment. The sheen over it is only light.
    return (f'{sides}<rect {box} fill="{lit(fill, .74)}"/><rect {box} fill="url(#matte)"/>'
            f'<path d="{straight([back["tl"], back["tr"]])}" stroke="{GRAZE}" stroke-opacity=".40" stroke-width="1.5"/>'
            f'<path d="{straight([corners["bl"], corners["tl"], corners["tr"]])}" stroke="{GRAZE}" stroke-opacity=".34" stroke-width="1.4" fill="none"/>'
            f'<path d="{straight([corners["tl"], corners["tr"]])}" stroke="{GRAZE}" stroke-opacity=".92" stroke-width="2.6" stroke-linecap="round"/>')


WELCH = Welch()
MATTE = WELCH.svg_css()[WELCH.svg_css().index("<defs>"):]


def _shelf(scene: Stage, target: Point, delay: float) -> str:
    """Tie the point to the sentence, which rests on the shelf above it or sits to its left."""
    if scene.beside:
        return WELCH.pin(target, target[1] - 110, 6, scene.animate, delay=delay)
    return WELCH.pin(target, 16, 4, scene.animate, delay=delay)


def _valley(x: float, z: float) -> float:
    """A loss surface whose lowest point is the origin."""
    r = x * x + z * z
    hills = .15 * math.sin(3.7 * x + .9) * math.sin(3.3 * z - .4) * (1 - math.exp(-3.2 * r))
    return .66 * (1 - math.exp(-1.35 * r)) + hills + .22 * math.exp(-((x + .15) ** 2 + (z - .95) ** 2) / .16)


def _descent(height, start: Point, rate: float = .022, steps: int = 400) -> list[tuple[float, float, float]]:
    """Gradient descent with momentum, stopped once it settles."""
    (x, z), dx, dz, path = start, 0.0, 0.0, []
    for _ in range(steps):
        path.append((x, height(x, z) + .012, z))
        gx, gz = ((height(x + a, z + b) - height(x - a, z - b)) / .002 for a, b in ((.001, 0), (0, .001)))
        dx, dz = .72 * dx - rate * gx, .72 * dz - rate * gz
        x, z = x + dx, z + dz
        if math.hypot(x, z) < .012 and math.hypot(dx, dz) < .004:
            break
    return [*path[::3], (0.0, height(0, 0) + .012, 0.0)]


@WELCH.stage("hook", share=.62)
def descends_the_surface(scene: Stage) -> str:
    """The question is a landscape. A path runs down it to the point the leader names."""
    w, h = scene.width, scene.height
    camera = Camera((w * .5, h * .62), min(w * .35, h * .37), pitch=33)
    block = Solid(camera)
    block.terrain(_valley, lambda y: relief(y / .86), cells=26, base=-.20)
    route = _descent(_valley, (.93, .12))
    ink = ' pathLength="1" style="stroke-dasharray:1.002 1.1;' + anim("drawInk", .8, .2) + '"' if scene.animate else ""
    block.line(route, "#0c0a09", 11, opacity=.5, extra=ink)
    block.line(route, WELCH.colors["gold"], 6, extra=ink)
    target = camera.project((0, _valley(0, 0) + .012, 0))
    return (WELCH.shadow((w * .5, camera.project((-.2, -.20, -.2))[1] + 8), w * .46) + WELCH.turning(block, scene) + _shelf(scene, target, .5))


def _fold(x: float, z: float) -> float:
    """A plane creased by two hinges, as a pair of ReLUs folds it."""
    return .74 * max(0.0, .92 * x + .40 * z) + .46 * max(0.0, -.42 * x + .90 * z)


@WELCH.stage("callout", share=.54)
def folds_a_plane(scene: Stage) -> str:
    """A flat sheet bent along two creases. The leader marks where they meet."""
    w, h = scene.width, scene.height
    camera = Camera((w * .5, h * .64), min(w * .35, h * .38), pitch=31)
    block = Solid(camera)
    block.terrain(_fold, lambda y: relief(.12 + y / 1.15), cells=24, base=-.18)
    for dx, dz in ((.40, -.92), (.90, .42)):
        ends = [(-dx, -dz), (dx, dz)]
        reach = 1 / max(abs(dx), abs(dz))
        block.line([(x * reach * t, _fold(x * reach * t, z * reach * t) + .008, z * reach * t) for x, z in ends[1:] for t in (i / 12 - 1 for i in range(25))],
                   WELCH.colors["gold"], 4.5)
    return (WELCH.shadow((w * .5, camera.project((-.2, -.18, -.2))[1] + 8), w * .46) + WELCH.turning(block, scene) + _shelf(scene, camera.project((0, .008, 0)), .42))


@WELCH.stage("flag", share=.58)
def spreads_the_reading(scene: Stage) -> str:
    """One number on top of a hill of readings, ringed at equal distances from the middle."""
    w, h = scene.width, scene.height

    def hill(x, z):
        return .98 * math.exp(-(x * x + z * z) / .24)

    camera = Camera((w * .5, h * .66), min(w * .35, h * .40), pitch=30)
    block = Solid(camera)
    block.terrain(hill, lambda y: relief(y / .98), cells=28, base=-.18)
    for radius, opacity in ((.36, .95), (.62, .75), (.86, .5)):
        ring = [(radius * math.cos(a), hill(radius, 0) + .012, radius * math.sin(a)) for a in (i * math.tau / 60 for i in range(61))]
        # Only the arc on the viewer's side of the hill can be seen.
        near = [p for p in ring if radius > .5 or p[0] + p[2] < radius * .55]
        cut = next((i for i, (p, q) in enumerate(zip(near, near[1:])) if math.dist(p, q) > .3), None)
        near = near[cut + 1:] + near[:cut + 1] if cut is not None else near
        block.line(near, WELCH.colors["gold"], 3.4, opacity=opacity)
    parts = [WELCH.shadow((w * .5, camera.project((-.2, -.18, -.2))[1] + 8), w * .46), WELCH.turning(block, scene), _shelf(scene, camera.project((0, .99, 0)), .4)]
    if scene.tune.get("note"):
        parts.append(appear(WELCH.text(w / 2, h - 8, scene.tune["note"], 38, "tan", span=w * .9, anchor="middle"), .5, scene.animate))
    return "".join(parts)


@WELCH.stage("delta", share=.60)
def stands_columns(scene: Stage) -> str:
    """Two blocks cut to scale from zero, with the difference dimensioned over the shorter one."""
    change = Change.read(scene.card)
    if not change or min(change.before, change.after) < 0 or not max(change.before, change.after):
        return ""
    w, h = scene.width, scene.height
    c = WELCH.colors
    ground = h - 92
    nearly_level = min(change.before, change.after) > max(change.before, change.after) * .72
    room = ground - (150 if nearly_level else 76)
    scale = room / max(change.before, change.after)
    width = min(270.0, w * .28)
    lefts = (w * .09, w * .60)
    tops = [ground - max(8.0, value * scale) for value in (change.before, change.after)]
    eye = (w * .49, -h * .16)
    floor = [(-90, ground + 26), (w + 90, ground + 26), _toward((w + 90, ground + 26), eye, .30), _toward((-90, ground + 26), eye, .30)]
    rays = " ".join(straight([(x, ground + 26), _toward((x, ground + 26), eye, .30)]) for x in (w * i / 12 for i in range(-1, 14)))
    bands = " ".join(straight([_toward(floor[0], eye, t), _toward(floor[1], eye, t)]) for t in (.09, .17, .24, .30))
    parts = [f'{MATTE}<defs><linearGradient id="sweep" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="#4a4035" stop-opacity=".85"/><stop offset="1" stop-color="#4a4035" stop-opacity="0"/></linearGradient></defs>',
             f'<path d="{straight(floor)} Z" fill="url(#sweep)"/><path d="{rays} {bands}" stroke="{GRAZE}" stroke-opacity=".07" stroke-width="1.5" fill="none"/>']
    for i, (fill, label) in enumerate(((STONE, change.before_text), (BRASS, change.after_text))):
        rise = f' style="transform-origin:{lefts[i]:.1f}px {ground:.1f}px;{anim("growY", .42, .06 + i * .1)}"' if scene.animate else ""
        parts.append(WELCH.shadow((lefts[i] + width * .56, ground + 2), width * .66, flat=.13))
        parts.append(f"<g{rise}>{slab(lefts[i], tops[i], width, ground - tops[i], fill, eye, .87)}</g>")
        parts.append(WELCH.text(lefts[i] + width / 2, ground + 78, label, 46, "tan" if i == 0 else "ink", span=w * .34, anchor="middle", weight=500))
    note = scene.tune.get("note", change.difference)
    grew = change.after >= change.before
    low, high = max(tops), min(tops)
    side = -1 if grew else 1  # which way the note reads from the dimension line
    x = lefts[1] - 54 if grew else lefts[0] + width + 54
    edges = [(lefts[0] + width, tops[0]), (lefts[1], tops[1])]
    guides = [[edges[0], (x + (12 if grew else -12), tops[0])], [(x - (12 if grew else -12), tops[1]), edges[1]]]
    parts.append(appear(f'<path d="{" ".join(map(straight, guides))}" stroke="{c["tan"]}" stroke-width="2" stroke-opacity=".8" fill="none"/>', .3, scene.animate))
    if low - high > 34:
        tips = " ".join(straight(arrowhead((x, y), (0, way), 14, .42)) + " Z" for y, way in ((high, -1), (low, 1)))
        parts.append(drawn(straight([(x, low - 12), (x, high + 12)]), c["tan"], 2.4, scene.animate, delay=.36, dur=.2) + appear(f'<path d="{tips}" fill="{c["tan"]}"/>', .42, scene.animate))
    size = min(64.0, (x - 26 if grew else w - x - 26) / (max(1, len(note)) * WELCH.em))
    level = (low + high) / 2 + size * .34 if low - high > size * 1.2 else high - 26
    # Clear the shorter block's receding top.
    if low - high > size * 2 or nearly_level:
        level = min(level, low - (low - eye[1]) * .13 - 18)
    parts.append(appear(WELCH.text(x + side * 26, max(size * .8, level), note, size, "gold", anchor="end" if grew else "start", weight=600), .48, scene.animate))
    return "".join(parts)


def _layer(index: int, count: int) -> str:
    return BRASS if index == count - 1 else (SLATE, STONE)[index % 2]


@WELCH.stage("flow", share=.86, owns_content=True)
def explodes_stack(scene: Stage) -> str:
    """The pipeline as separated plates on one axis, each read off by a level leader."""
    nodes = scene.card["nodes"]
    w, h = scene.width, scene.height
    n = len(nodes)
    lane = w * (.30 if scene.wide else .335)
    gap = 1.42 if n < 4 else 1.05
    scale = min(lane / 1.52, h / (gap * n + .62))
    camera = Camera((lane, h * .5), scale, pitch=24, distance=7.5)
    heights = [gap * ((n - 1) / 2 - i) for i in range(n)]
    parts = [WELCH.shadow((lane, camera.project((0, heights[-1] - .3, 0))[1] + scale * .30), scale * 1.25)]
    column = lane + scale * 1.62
    size = min([84.0, *((w - column - 6) / (len(node) * WELCH.em) for node in nodes)])
    for i in reversed(range(n)):
        plate = Solid(camera)
        plate.slab(1.0, heights[i], .17, _layer(i, n), grid=8)
        parts.append(appear(WELCH.turning(plate, scene, 10), .04 + (n - 1 - i) * .1, scene.animate, effect="rise", dur=.34))
    for i, node in enumerate(nodes):
        target = camera.project((0, heights[i], 0))
        parts.append(WELCH.leader([target, (column - 22, target[1])], scene.animate, delay=.24 + i * .1) + WELCH.node(target, "gold", scene.animate, delay=.2 + i * .1))
        parts.append(appear(WELCH.text(column, target[1] + size * .32, node, size, weight=500), .3 + i * .1, scene.animate))
    return "".join(parts)


@WELCH.stage("stamp", share=.72, owns_content=True)
def assembles_block(scene: Stage) -> str:
    """The same plates, now seated together as one finished block."""
    items = scene.card.get("items", [])
    w, h = scene.width, scene.height
    n = max(1, len(items))
    lane = w * (.24 if scene.wide else .27)
    thick = min(.62, 1.7 / n)
    scale = min(lane / 1.42, h / (thick * n + 1.7))
    camera = Camera((lane, h * .5), scale, pitch=24, distance=7.5)
    parts = [WELCH.shadow((lane, camera.project((0, -thick * n / 2, 0))[1] + scale * .34), scale * 1.3)]
    column = lane + scale * 1.44 + 64
    row = min(210.0, h / n)
    size = min([72.0, row * .42, *((w - column) / (len(item["text"]) * WELCH.em) for item in items)])
    for i in reversed(range(len(items))):
        plate = Solid(camera)
        top = thick * (n / 2 - i)
        plate.slab(1.0, top, thick - .05, _layer(i, n), grid=8 if i == 0 else 0)
        parts.append(appear(plate.svg(), .04 + (n - 1 - i) * .12, scene.animate, effect="rise", dur=.34))
    for i, item in enumerate(items):
        corner = camera.project((1.0, thick * (n / 2 - i) - (thick - .05) / 2, -1.0))
        y = h / 2 + (i - (n - 1) / 2) * row
        points = [corner, (column - 52, y), (column - 18, y)]
        parts.append(WELCH.leader(points, scene.animate, delay=.2 + i * .1) + WELCH.node(corner, "gold", scene.animate, delay=.16 + i * .1))
        parts.append(appear(WELCH.text(column, y + size * .12, item["text"], size, weight=500)
                            + WELCH.text(column, y + size * .12 + size * .74, item["state"].capitalize(), size * .62, "gold" if item["state"] == "LIVE" else "ok"), .26 + i * .1, scene.animate))
    return "".join(parts)


def _readings(plot: Plot, y: float) -> str:
    """The measured table under the floor plate, one column per sample."""
    slot = (plot.frame[2] - plot.frame[0]) / max(1, len(plot.readings) - 1)
    size = min([34.0, *(slot * .92 / (max(1, len(value)) * WELCH.em) for _, _, value in plot.readings)])
    if size < 20:
        return ""
    return "".join(WELCH.text(x, y, value, size, "gold" if abs(x - plot.focus[0]) < 1 else "ink", anchor="middle") for x, _, value in plot.readings)


@WELCH.annotates("spark_trend")
def pins_reading(plot: Plot) -> str:
    """A 45 degree leader reads the key point and the full table sits below the floor."""
    left, top, right, bottom = plot.frame
    fx, fy = plot.focus
    parts = [_readings(plot, bottom + 124)]
    if plot.tune.get("pin") == "none":
        return "".join(parts)
    big, small = 62.0, 36.0
    note = plot.note
    width = max(len(plot.focus_value) * big, len(note) * small) * WELCH.em
    options = []
    for side in (-1, 1):
        for run in (side, -side):
            # A shelf that folds back over its own leader carries the note above the value instead of below.
            above = 0 if run == side else small * 1.5
            for shelf in range(round(84 + above), max(round(85 + above), round(fy - 60)), 24):
                elbow = fx + side * (fy - shelf)
                start, end = sorted((elbow, elbow + run * width))
                label = (start, shelf - big - above, end, shelf + (0 if above else small * 1.5))
                outside = max(0.0, 4 - start) + max(0.0, end - plot.canvas[0] + 4)
                lines = [line for line in plot.segments if not line[0][0] == line[1][0] == left]
                crossed = path_blocked([(fx + side * 24, fy - 24), (elbow, shelf)], lines, [])
                hidden = sum(crossing(label, *line) for line in lines)
                covered = sum(overlap(label, box) for box in plot.taken)
                on_axis = start < left and label[3] > top
                options.append((outside * 20 + crossed * 900 + on_axis * 900 + hidden * 8 + covered + (shelf - 84) + (run != side) * 120, -side, side, run, shelf, elbow, start, above))
    if not options:
        return "".join(parts)
    _, _, side, run, shelf, elbow, start, above = min(options)
    end = elbow + run * width
    parts.append(WELCH.pin(plot.focus, shelf, elbow, plot.animate, end=end))
    parts.append(appear(WELCH.counting(start, shelf - 16, plot.focus_value, big, "gold", start=0, animate=plot.animate, weight=600), .3, plot.animate))
    if note:
        y = shelf - big - small * .45 if above else shelf + small * 1.2
        parts.append(appear(WELCH.text(start, y, note, small, "grey"), .46, plot.animate))
    return "".join(parts)


@WELCH.annotates("bar_compare")
def pins_winner(plot: Plot) -> str:
    fx, fy = plot.focus
    if plot.tune.get("pin") == "none" or not plot.note:
        return ""
    size = min(48.0, plot.canvas[0] * .62 / (len(plot.note) * WELCH.em))
    shelf = 64.0
    target = fx - 46, fy
    above = [box for box in plot.taken if box[3] < fy]
    path = [(target[0] - 22, fy - 22), (target[0] - (fy - shelf), shelf)]
    if blocked((min(path[0][0], path[1][0]), shelf, max(path[0][0], path[1][0]), fy - 22), [], above) or path[1][0] < 40:
        return appear(WELCH.text(plot.frame[0], shelf - 14, plot.note, size), .4, plot.animate)
    return (WELCH.pin(target, shelf, 6, plot.animate, dot="ink")
            + appear(WELCH.text(6, shelf - 14, plot.note, size), .44, plot.animate))
