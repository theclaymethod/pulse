"""An optical bench: glass-anodized slabs under one studio light, read with precision leader pins."""
from __future__ import annotations

import math

from .base import Change, Motif, Plot, Point, Stage, anim, appear, drawn
from .draw import straight
from .layout import blocked, crossing, overlap, path_blocked

ISO_X, ISO_Y = math.cos(math.radians(30)), math.sin(math.radians(30))


class Welch(Motif):
    name = "welch"
    illustrated = True
    tabulates = True
    em = 0.6
    lift = 16.0
    options = {"pin": ("on", "none")}

    def svg_css(self) -> str:
        c = self.colors
        return f"""<style>
.beat-welch text{{font-family:{self.font};letter-spacing:-.015em}}
.beat-welch .val,.beat-welch [font-family]{{font-family:'SF Mono','Geist Mono',Menlo,monospace;letter-spacing:-.05em}}
.beat-welch .plot{{fill:url(#wall);stroke:none}}
.beat-welch .cell{{rx:7px;stroke:#7089a6;stroke-opacity:.6}}
.beat-welch .cell,.beat-welch .slab{{filter:drop-shadow(0 8px 7px #0009)}}
.beat-welch circle[fill="{c['accent']}"]{{fill:{c['signal']};stroke:{c['ink']}}}
.beat-welch path[pathLength]{{filter:drop-shadow(0 7px 5px #000c)}}
.beat-welch [fill="{c['wash']}"]{{stroke:{c['gold']};stroke-width:3}}
</style><defs><linearGradient id="wall" x1="0" y1="0" x2=".5" y2="1"><stop offset="0" stop-color="#2a3a52" stop-opacity=".75"/><stop offset=".6" stop-color="#121a27" stop-opacity=".4"/><stop offset="1" stop-color="#0a0d13" stop-opacity=".1"/></linearGradient>
<linearGradient id="fade" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{c['signal']}" stop-opacity=".5"/><stop offset="1" stop-color="{c['signal']}" stop-opacity="0"/></linearGradient></defs>"""

    def axes(self, left, top, width, height, *, xticks=(), yticks=()) -> str:
        """The chart stands on a machined floor plate that comes toward the viewer."""
        bottom, right = top + height, left + width
        plate = [(left, bottom), (right, bottom), (right + 26, bottom + 20), (left - 26, bottom + 20)]
        front = [(left - 26, bottom + 20), (right + 26, bottom + 20), (right + 26, bottom + 27), (left - 26, bottom + 27)]
        ticks = " ".join(straight([(x, bottom), (left - 26 + (x - left) / max(1, width) * (width + 52), bottom + 20)]) for x in xticks)
        return (f'<path class="floor" d="{straight(plate)} Z" fill="#33445c"/><path class="floor" d="{straight(front)} Z" fill="#182131"/>'
                f'<path d="{straight([plate[3], plate[2]])}" stroke="#c9dcf5" stroke-opacity=".75" stroke-width="2" fill="none"/>'
                f'<path d="{straight([(left, top), (left, bottom), (right, bottom)])}" stroke="#8ea6c4" stroke-width="2" fill="none"/>'
                f'<path d="{ticks}" stroke="#0a0d13" stroke-opacity=".6" stroke-width="2" fill="none"/>')

    def bar(self, x, y, width, height, fill, attrs="", *, data=False) -> str:
        if data:
            return f'<g class="slab"{attrs}>{prism(x, y, width, height, fill, 15)}</g>'
        box = f'x="{x:.1f}" y="{y:.1f}" width="{width:.1f}" height="{height:.1f}"'
        if min(width, height) > 10:
            return (f'<g class="slab"{attrs}><rect {box} rx="5" fill="{fill}"/>'
                    f'<path d="M{x+4:.1f} {y+1:.1f}h{width-8:.1f}" stroke="#ffffff" stroke-opacity=".54" stroke-width="2" fill="none"/></g>')
        return f'<rect {box} fill="{fill}"{attrs}/>'

    def ribbon(self, points, color, floor) -> str:
        """The trend as a machined blade: a lit face, a shaded underside and a glow to the floor."""
        depth = [(x - 11, y + 17) for x, y in points]
        area = [(points[0][0], floor), *points, (points[-1][0], floor)]
        posts = "".join(f'<path d="{straight([(x, y), (x, floor)])}" stroke="#8ea6c4" stroke-opacity=".3" stroke-width="2"/>' for x, y in points)
        return (f'<path d="{straight(area)} Z" fill="url(#fade)"/>{posts}'
                f'<path d="{straight([*points, *reversed(depth)])} Z" fill="#1c3f75"/>')

    def delta_arrow(self) -> str:
        return ("<svg viewBox='0 0 104 48' width='104' height='48' aria-hidden='true'>"
                "<g data-ambient='1' data-amp-x='3' data-amp-y='0' data-speed='.65'>"
                "<path d='M 6 24 H 94 M 78 9 L 94 24 L 78 39' fill='none' stroke='currentColor' stroke-width='4'/></g></svg>")

    def pads(self, role, width, height, default):
        left, right, top, bottom = default
        if role == "spark_trend":
            return left, right, max(top, 128), min(bottom + 62, 176)
        if role == "bar_compare":
            return left, right, max(top, 118), bottom
        return default

    def backdrop(self, width, height, panel, seed=0) -> str:
        """One key light, two receding plates and the anodized slab that carries the scene."""
        left, top, right, bottom = panel

        def plate(inset, rise, face, rim, shade):
            x, y, w, h = left + inset, top - rise, right - left - inset * 2, bottom - top
            return (f"<rect x='{x}' y='{y}' width='{w}' height='{h}' rx='20' fill='{face}'/>"
                    f"<rect x='{x + 1}' y='{y + 1}' width='{w - 2}' height='{h - 2}' rx='19' fill='none' stroke='url(#{rim})' stroke-width='2' stroke-opacity='{shade}'/>")

        return (f"<svg class='backdrop' viewBox='0 0 {width} {height}' aria-hidden='true'><defs>"
                "<radialGradient id='key' cx='.24' cy='-.04' r='.95'><stop offset='0' stop-color='#6f97cf' stop-opacity='.62'/><stop offset='.4' stop-color='#2b456d' stop-opacity='.32'/><stop offset='1' stop-color='#0a0d13' stop-opacity='0'/></radialGradient>"
                "<linearGradient id='alloy' x1='.1' y1='0' x2='.62' y2='1'><stop offset='0' stop-color='#33475f'/><stop offset='.26' stop-color='#1b2636'/><stop offset='.62' stop-color='#111824'/><stop offset='1' stop-color='#0c1119'/></linearGradient>"
                "<linearGradient id='rim' x1='0' y1='0' x2='.5' y2='1'><stop offset='0' stop-color='#eaf4ff'/><stop offset='.2' stop-color='#7f9cc2'/><stop offset='.6' stop-color='#2a384c'/><stop offset='1' stop-color='#3c5474'/></linearGradient>"
                "<filter id='lift' x='-10%' y='-10%' width='120%' height='125%'><feDropShadow dx='0' dy='26' stdDeviation='22' flood-color='#000' flood-opacity='.75'/></filter></defs>"
                f"<rect width='{width}' height='{height}' fill='url(#key)'/>"
                f"{plate(44, 34, '#131c29', 'rim', '.4')}{plate(22, 18, '#182333', 'rim', '.62')}"
                f"<g filter='url(#lift)'>{plate(0, 0, 'url(#alloy)', 'rim', '1')}</g>"
                f"<path d='M{left + 26} {top + 1.5}H{left + (right - left) * .62:.0f}' stroke='#fff' stroke-opacity='.8' stroke-width='2.5' stroke-linecap='round'/></svg>")

    # Reusable bench pieces.

    def readout(self, x, y, value, size, color="gold", **kwargs) -> str:
        return self.text(x, y, value, size, color, css="font-family:'SF Mono','Geist Mono',Menlo,monospace;letter-spacing:-.05em;font-variant-numeric:tabular-nums", **kwargs)

    def node(self, at: Point, color: str, animate: bool, *, delay: float = .3) -> str:
        """The target a leader pin is reading."""
        pigment = self.colors[color]
        x, y = at
        rings = (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="19" fill="none" stroke="{pigment}" stroke-width="2.5"/>'
                 f'<circle cx="{x:.1f}" cy="{y:.1f}" r="8" fill="{pigment}"/>')
        return appear(rings, delay, animate, effect="popIn", dur=.2, origin=at)

    def pin(self, target: Point, shelf: float, end_x: float, animate: bool, *, color: str = "gold", delay: float = .34, end: float | None = None) -> str:
        """A hairline that leaves its target at 45 degrees and turns onto a level shelf."""
        side = 1 if end_x >= target[0] else -1
        end_x = end_x if end is None else end
        rise = abs(shelf - target[1])
        elbow = target[0] + side * rise, shelf
        direction = math.copysign(1, shelf - target[1])
        start = target[0] + side * 19 * .71, target[1] + direction * 19 * .71
        return (drawn(straight([start, elbow, (end_x, shelf)]), self.colors[color], 2.6, animate, delay=delay, dur=.3)
                + self.node(target, color, animate, delay=delay - .1))

    def glass(self, center: Point, reach: float, thick: float, tint: str, *, opacity: float = .8) -> str:
        """One plate in axonometric view, lit from the upper left."""
        x, y = center
        u, v = reach * ISO_X, reach * ISO_Y
        top = [(x, y - v), (x + u, y), (x, y + v), (x - u, y)]
        left = [top[3], top[2], (x, y + v + thick), (x - u, y + thick)]
        right = [top[2], top[1], (x + u, y + thick), (x, y + v + thick)]
        return (f'<g opacity="{opacity}"><path d="{straight(left)} Z" fill="#0e1520"/><path d="{straight(left)} Z" fill="{tint}" fill-opacity=".5"/>'
                f'<path d="{straight(right)} Z" fill="#0b1018"/><path d="{straight(right)} Z" fill="{tint}" fill-opacity=".24"/>'
                f'<path d="{straight(top)} Z" fill="#1a2738"/><path d="{straight(top)} Z" fill="{tint}" fill-opacity=".34"/></g>'
                f'<path d="{straight([top[3], top[0], top[1]])}" fill="none" stroke="#eaf4ff" stroke-opacity=".85" stroke-width="2.5" stroke-linejoin="round"/>'
                f'<path d="{straight([top[3], top[2], top[1]])}" fill="none" stroke="#9fc0ea" stroke-opacity=".5" stroke-width="2" stroke-linejoin="round"/>')

    def beam(self, a: Point, b: Point, color: str, animate: bool, *, weight: float = 5, delay: float = .1, dur: float = .4) -> str:
        pigment = self.colors[color]
        return (f'<g style="filter:drop-shadow(0 0 9px {pigment})">{drawn(straight([a, b]), pigment, weight, animate, delay=delay, dur=dur)}</g>')

    def shadow(self, center: Point, reach: float) -> str:
        return f'<ellipse cx="{center[0]:.1f}" cy="{center[1]:.1f}" rx="{reach:.1f}" ry="{reach * .42:.1f}" fill="#000" fill-opacity=".5" style="filter:blur(18px)"/>'


def _shade(color: str, factor: float) -> str:
    channels = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return "#" + "".join(f"{max(0, min(255, round(v * factor))):02x}" for v in channels)


def prism(x, y, width, height, fill, depth) -> str:
    """A solid block with a lit top and a shaded side, never moving its measured edge."""
    side = [(x + width, y), (x + width + depth, y - depth * .7), (x + width + depth, y + height - depth * .7), (x + width, y + height)]
    top = [(x, y), (x + depth, y - depth * .7), (x + width + depth, y - depth * .7), (x + width, y)]
    return (f'<rect x="{x:.1f}" y="{y:.1f}" width="{width:.1f}" height="{height:.1f}" fill="{fill}"/>'
            f'<path d="{straight(side)} Z" fill="{_shade(fill, .48)}"/><path d="{straight(top)} Z" fill="{_shade(fill, 1.34)}"/>'
            f'<path d="{straight([(x, y), (x + width, y)])}" stroke="#ffffff" stroke-opacity=".7" stroke-width="2" fill="none"/>')


WELCH = Welch()


def _leader(scene: Stage, target: Point, delay: float) -> str:
    """Tie a lit target to the sentence, which rests on the shelf above it or sits to its left."""
    return WELCH.pin(target, target[1] - 110 if scene.beside else 26, 6, scene.animate, delay=delay)


@WELCH.stage("hook", share=.56)
def probes_stack(scene: Stage) -> str:
    """A beam passes through three plates. A leader pin ties the lit target to the sentence above."""
    w, h = scene.width, scene.height
    c = WELCH.colors
    x = w * .56
    reach = min(w * .34, h * .52)
    gap = min(h * .19, reach * .36)
    base = h * .70
    centers = [(x, base - gap * i) for i in range(3)]
    parts = [WELCH.shadow((x, base + reach * .34), reach * .9)]
    for i, center in enumerate(centers):
        plate = WELCH.glass(center, reach * (1 - .09 * i), 20, (c["signal"], c["signal"], "#9fc0ea")[i], opacity=.9 - .1 * i)
        parts.append(appear(plate, .04 + i * .09, scene.animate, effect="rise", dur=.34))
        if i < 2:
            parts.append(WELCH.beam(center, (x, base - gap * (i + 1) + 8), "gold", scene.animate, delay=.3))
    target = centers[2]
    parts.append(WELCH.beam((x, 8), target, "gold", scene.animate, delay=.2))
    parts.append(_leader(scene, (x - reach * .42, target[1] + 2), .4))
    return "".join(parts)


@WELCH.stage("callout", share=.46)
def focuses_light(scene: Stage) -> str:
    """Parallel rays meet at one point."""
    w, h = scene.width, scene.height
    axis, lens, focus = h * .56, w * .40, w * .80
    tall = h * .36
    parts = [f'<path d="{straight([(0, axis), (w, axis)])}" stroke="#8ea6c4" stroke-opacity=".5" stroke-width="2" stroke-dasharray="16 9 3 9"/>']
    for i in range(-2, 3):
        y = axis + i * tall * .38
        parts.append(WELCH.beam((0, y), (lens, y), "signal", scene.animate, weight=4, delay=.04, dur=.26))
        parts.append(WELCH.beam((lens, y), (focus, axis), "signal", scene.animate, weight=4, delay=.26, dur=.26))
    body = f"M{lens:.1f} {axis - tall:.1f}Q{lens + 78:.1f} {axis:.1f} {lens:.1f} {axis + tall:.1f}Q{lens - 78:.1f} {axis:.1f} {lens:.1f} {axis - tall:.1f}Z"
    parts.append(f'<path d="{body}" fill="#9fc0ea" fill-opacity=".24" stroke="#eaf4ff" stroke-width="2.5"/>')
    parts.append(_leader(scene, (focus, axis), .5))
    return "".join(parts)


@WELCH.stage("flag", share=.52)
def shows_tolerance(scene: Stage) -> str:
    """A reading that lands off-center but inside its tolerance ring."""
    w, h = scene.width, scene.height
    c = WELCH.colors
    x, y = w * .60, h * .62
    reach = min(w * .40, h * .60)
    parts = [WELCH.shadow((x, y + reach * .42), reach * .9), WELCH.glass((x, y), reach, 24, c["signal"], opacity=.85)]
    for i, part in enumerate((.56, .37, .18)):
        ring = (f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="{reach * part * 1.1:.1f}" ry="{reach * part * .63:.1f}" fill="none" '
                f'stroke="{c["grey"]}" stroke-opacity="{.5 + i * .15:.2f}" stroke-width="2.5"{" stroke-dasharray=" + chr(34) + "12 9" + chr(34) if i == 0 else ""}/>')
        parts.append(appear(ring, .06 + i * .08, scene.animate, effect="popIn", origin=(x, y)))
    cross = [straight([(x - 26, y), (x + 26, y)]), straight([(x, y - 16), (x, y + 16)])]
    parts.append(f'<path d="{" ".join(cross)}" stroke="{c["ink"]}" stroke-width="3" fill="none"/>')
    parts.append(_leader(scene, (x - reach * .30, y - reach * .20), .4))
    if scene.tune.get("note"):
        parts.append(appear(WELCH.readout(6, h - 16, scene.tune["note"], 36, span=w * .9), .5, scene.animate))
    return "".join(parts)


@WELCH.stage("delta", share=.56)
def machines_columns(scene: Stage) -> str:
    """Two blocks cut to scale from zero, with the difference dimensioned between them."""
    change = Change.read(scene.card)
    if not change or min(change.before, change.after) < 0 or not max(change.before, change.after):
        return ""
    w, h = scene.width, scene.height
    c = WELCH.colors
    ground, room = h - 92, h - 92 - 120
    scale = room / max(change.before, change.after)
    width, depth = min(190.0, w * .20), 34
    lefts = (w * .13, w * .50)
    tops = [ground - max(8.0, value * scale) for value in (change.before, change.after)]
    floor = [(w * .06, ground - 26), (w * .92, ground - 26), (w * .98, ground + 22), (0, ground + 22)]
    parts = [f'<path d="{straight(floor)} Z" fill="#33445c" fill-opacity=".8"/><path d="{straight([floor[3], floor[2]])}" stroke="#c9dcf5" stroke-width="2.5"/>',
             f'<path d="{straight([floor[3], floor[2], (floor[2][0], ground + 34), (0, ground + 34)])} Z" fill="#141d2b"/>']
    for i, (value, fill, label) in enumerate(((change.before, "#74869f", change.before_text), (change.after, c["signal"], change.after_text))):
        rise = f' style="transform-origin:{lefts[i]:.1f}px {ground:.1f}px;{anim("growY", .42, .06 + i * .1)}"' if scene.animate else ""
        parts.append(f'<g class="slab"{rise}>{prism(lefts[i], tops[i], width, ground - tops[i], fill, depth)}</g>')
        parts.append(WELCH.readout(lefts[i] + width / 2, ground + 78, label, 38, "grey" if i == 0 else "ink", span=w * .36, anchor="middle"))
    note = scene.tune.get("note", change.difference)
    grew = change.after >= change.before
    high, low = min(tops), max(tops)
    # The dimension sits on the open side of the shorter block, clear of the leader.
    if grew:
        x = lefts[1] + width + depth + 46
        guides = ([(lefts[0] + width + depth + 6, tops[0]), (x + 18, tops[0])], [(lefts[1] + width + depth + 6, tops[1]), (x + 18, tops[1])])
    else:
        x = lefts[1] - 38
        guides = ([(lefts[0] + width + depth + 6, tops[0]), (x + 18, tops[0])], [(lefts[1] - 4, tops[1]), (x - 18, tops[1])])
    parts.append(appear(f'<path d="{" ".join(map(straight, guides))}" stroke="{c["grey"]}" stroke-width="2" stroke-dasharray="9 7" fill="none"/>', .3, scene.animate))
    parts.append(drawn(straight([(x, low), (x, high)]), c["gold"], 3, scene.animate, delay=.36, dur=.2))
    ends = " ".join(straight([(x - 11, y + 11), (x + 11, y - 11)]) for y in (low, high))
    parts.append(appear(f'<path d="{ends}" stroke="{c["gold"]}" stroke-width="3.5"/>', .4, scene.animate))
    target = lefts[1] + width * .55, tops[1] - depth * .35
    size = min(56.0, w * (.46 if grew else .30) / (max(1, len(note)) * WELCH.em))
    shelf = 34 if grew else max(size + 10, target[1] - 84)
    if scene.tune.get("pin") != "none":
        parts.append(WELCH.pin(target, shelf, 6 if grew else w - 6, scene.animate, delay=.4))
    spot = (6, shelf + size * .98, "start") if grew else (w - 6, shelf - 16, "end")
    parts.append(appear(WELCH.readout(spot[0], spot[1], note, size, anchor=spot[2]), .48, scene.animate))
    return "".join(parts)


@WELCH.stage("stamp", share=.82, owns_content=True)
def racks_modules(scene: Stage) -> str:
    """Finished work as modules in a rack, each read by its own pin."""
    items = scene.card.get("items", [])
    w, h = scene.width, scene.height
    c = WELCH.colors
    row = min(330.0, h / max(1, len(items)))
    tall = min(196.0, row * .62)
    size = min(68.0, tall * .44)
    parts = []
    for i, item in enumerate(items):
        y = 28 + row * i
        live = item["state"] == "LIVE"
        color = "gold" if live else "ok"
        depth = 24
        width = w - depth - 4
        module = (f'<path d="{straight([(0, y), (depth, y - depth * .8), (width + depth, y - depth * .8), (width, y)])} Z" fill="#54708f"/>'
                  f'<path d="{straight([(width, y), (width + depth, y - depth * .8), (width + depth, y + tall - depth * .8), (width, y + tall)])} Z" fill="#0c121b"/>'
                  f'<rect x="0" y="{y:.1f}" width="{width:.1f}" height="{tall:.1f}" fill="#1c2738"/>'
                  f'<path d="M0 {y:.1f}H{width:.1f}" stroke="#eaf4ff" stroke-width="2.5"/>')
        parts.append(f'<g style="filter:drop-shadow(0 16px 12px #000a)">{appear(module, .04 + i * .09, scene.animate, effect="rise")}</g>')
        middle = y + tall / 2
        name = min(size, (width * .56) / (len(item["text"]) * WELCH.em))
        parts.append(appear(WELCH.text(34, middle + name * .34, item["text"], name, weight=600), .08 + i * .09, scene.animate))
        start = 34 + len(item["text"]) * name * WELCH.em + 26
        state_w = len(item["state"]) * size * .8 * WELCH.em
        target = width - state_w - 74
        if target - start > 60:
            parts.append(drawn(straight([(start, middle), (target - 19, middle)]), c[color], 2.6, scene.animate, delay=.16 + i * .1, dur=.22))
        parts.append(WELCH.node((target, middle), color, scene.animate, delay=.2 + i * .1))
        parts.append(appear(WELCH.readout(width - 30, middle + size * .28, item["state"], size * .8, color, anchor="end"), .24 + i * .1, scene.animate))
    return "".join(parts)


@WELCH.stage("flow", share=.86, owns_content=True)
def explodes_stack(scene: Stage) -> str:
    """The pipeline as an exploded stack with a beam through every layer, labelled by leader pins."""
    nodes = scene.card["nodes"]
    w, h = scene.width, scene.height
    c = WELCH.colors
    n = len(nodes)
    x = w * .30
    reach = min(w * .32, h * .78 / (n * .72 + .6))
    top = reach * ISO_Y + 40
    gap = (h - top - reach * ISO_Y - 50) / max(1, n - 1)
    parts = [WELCH.shadow((x, h - 34), reach * .8)]
    spots = [(x, top + gap * i) for i in range(n)]
    for i in reversed(range(n)):
        last = i == n - 1
        plate = WELCH.glass(spots[i], reach, 26, c["signal"] if not last else c["ok"], opacity=.92)
        parts.append(appear(plate, .04 + i * .1, scene.animate, effect="rise", dur=.34))
        if i:
            parts.append(WELCH.beam((x, spots[i - 1][1] + reach * ISO_Y + 26), spots[i], "gold", scene.animate, delay=.2 + i * .06, dur=.24))
    parts.append(WELCH.beam((x, 0), spots[0], "gold", scene.animate, delay=.14, dur=.2))
    for i, node in enumerate(nodes):
        color = "ok" if i == n - 1 else "gold"
        target = x + reach * .46, spots[i][1] - 6
        size = min(78.0, w * .36 / (len(node) * WELCH.em))
        shelf = target[1] - 58
        parts.append(WELCH.pin(target, shelf, w - 4, scene.animate, color=color, delay=.24 + i * .1))
        parts.append(appear(WELCH.text(w - 6, shelf + size * 1.0, node, size, anchor="end", weight=600), .3 + i * .1, scene.animate))
    return "".join(parts)


def _readings(plot: Plot, y: float) -> str:
    """The measured table under the floor plate, one column per sample."""
    slot = (plot.frame[2] - plot.frame[0]) / max(1, len(plot.readings) - 1)
    size = min([34.0, *(slot * .92 / (max(1, len(value)) * WELCH.em) for _, _, value in plot.readings)])
    if size < 20:
        return ""
    return "".join(WELCH.readout(x, y, value, size, "gold" if abs(x - plot.focus[0]) < 1 else "ink", anchor="middle") for x, _, value in plot.readings)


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
        return appear(WELCH.readout(plot.frame[0], shelf - 14, plot.note, size), .4, plot.animate)
    return (WELCH.pin(target, shelf, 6, plot.animate)
            + appear(WELCH.readout(6, shelf - 14, plot.note, size), .44, plot.animate))
