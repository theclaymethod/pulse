"""Branch Education: take a component apart along its assembly axis."""
from __future__ import annotations

from .base import Change, Motif, Plot, Stage, appear, drawn


class Branch(Motif):
    name = "branch"
    illustrated = True
    em = .62

    def backdrop(self, width, height, panel, seed=0):
        return (f"<svg class='backdrop' viewBox='0 0 {width} {height}' aria-hidden='true'>"
                "<radialGradient id='worklight' cx='.5' cy='.66' r='.7'>"
                "<stop stop-color='#253f5e'/><stop offset='1' stop-color='#111e30'/></radialGradient>"
                "<rect width='100%' height='100%' fill='url(#worklight)'/></svg>")

    def svg_css(self):
        return f"""<style>
.pulse-branch text{{font-family:{self.font}}}
.pulse-branch .val{{font-family:Menlo,monospace}}
.pulse-branch .cell{{stroke:#0e1927;stroke-width:4;stroke-opacity:1}}
.pulse-branch circle[fill="{self.colors['accent']}"]{{stroke:#fff6ca;stroke-width:3}}
</style>"""

    def delta_arrow(self):
        return ("<svg width='112' height='48' viewBox='0 0 112 48' aria-hidden='true'>"
                "<g data-ambient='1' data-amp-x='4' data-amp-y='0' data-speed='.7' fill='currentColor'>"
                "<path d='M6 19H76V6L105 24L76 42V29H6Z'/></g></svg>")

    def axes(self, left, top, width, height, *, xticks=(), yticks=()):
        bottom = top + height
        ticks = "".join(f"M{x} {bottom}v10" for x in xticks)
        ticks += "".join(f"M{left} {y}h-10" for y in yticks)
        return (f"<path d='M{left} {top}V{bottom}h{width}{ticks}' fill='none' "
                f"stroke='{self.colors['grey']}' stroke-width='2'/>")

    def pads(self, role, width, height, default):
        left, right, top, bottom = default
        if role == "spark_trend":
            return max(left, 118), max(right, 74), max(150, top), max(bottom, 86)
        return left, right, max(132, top), bottom

    def bar(self, x, y, width, height, fill, attrs="", *, data=False):
        if not data:
            return super().bar(x, y, width, height, fill, attrs)
        # A bevel inside the measured rectangle. Its end is always the exact value.
        bevel = min(9, width * .16, height * .16)
        return (f"<g{attrs}>{super().bar(x, y, width, height, fill)}"
                f"<path d='M{x} {y}h{width}l-{bevel} {bevel}H{x + bevel}Z' fill='#fff' opacity='.45'/>"
                f"<path d='M{x} {y + height}h{width}v-{height}l-{bevel} {bevel}v{height - 2 * bevel}"
                f"H{x + bevel}Z' fill='#14172b' opacity='.38'/></g>")

    def ribbon(self, points, color, floor, animate=True):
        # Copper traces fall vertically from the measured line to the substrate.
        traces = []
        for (x, y), (u, v) in zip(points, points[1:]):
            count = max(1, round((u - x) / 15))
            for i in range(count):
                t = i / count
                traces.append(f"M{x + t * (u - x):.1f} {y + t * (v - y):.1f}V{floor}")
        return f'<path class="copper" d="{"".join(traces)}" stroke="{color}" opacity=".2" stroke-width="5"/>'


BRANCH = Branch()


def _slab(radius, depth, top, left, right):
    """Orthographic projection of a square with independently lit faces."""
    r, h = radius, radius * .39
    return (f"<path fill='{left}' d='M-{r} 0L0 {h}v{depth}l-{r} -{h}Z'/>"
            f"<path fill='{right}' d='M{r} 0L0 {h}v{depth}l{r} -{h}Z'/>"
            f"<path fill='{top}' d='M-{r} 0L0 -{h}L{r} 0L0 {h}Z' stroke='#fff' "
            "stroke-opacity='.48' stroke-width='1.4'/>")


def _plane(content):
    return f"<g transform='matrix(1 .39 -1 .39 0 0)'>{content}</g>"


def _socket():
    # Repeat pads, vias and traces in die coordinates before projecting the board.
    edge = []
    for i in range(-9, 10):
        x = i * 19
        bend = (i % 3) * 6 + 5
        edge.append(f"<path d='M{x} -192v22l{bend} {bend}v55' stroke='#84bbc6' stroke-width='2' fill='none'/>"
                    f"<circle cx='{x}' cy='-169' r='4.5' fill='#152237' stroke='#ffe092' stroke-width='2'/>"
                    f"<rect x='{x - 6}' y='-201' width='12' height='23' rx='2' fill='#f4bd62'/>")
    pads = "".join(f"<g transform='rotate({a})'>{''.join(edge)}</g>" for a in range(0, 360, 90))
    board = _slab(412, 22, "#176273", "#0e414e", "#092e40")
    return board + _plane(pads) + _slab(242, 14, "#243049", "#161f36", "#101928")


def _die(glyph):
    cells = []
    for j, row in enumerate(glyph):
        for i, bit in enumerate(row):
            x, y = (i - 3) * 38, (j - 3) * 38
            palette = ("#ffde84", "#fa913c", "#cd5327") if bit == "1" else ("#456eab", "#2e4875", "#263961")
            cells.append(f"<g transform='translate({x - y} {(x + y) * .39})'>{_slab(35, 12, *palette)}</g>")
    return _slab(280, 24, "#16253e", "#718cb5", "#334968") + "".join(cells)


def _assembly(scene, glyph):
    parts = ["<ellipse cx='0' cy='482' rx='359' ry='97' fill='#080f1e' opacity='.55'/>"]
    for x in (-275, 275):
        parts.append(drawn(f"M{x} 136V445", "#83a7c7", 2, scene.animate, dur=.65, extra=" opacity='.6'"))
    pins = "".join(f"<circle cx='{x}' cy='{y}' r='5' fill='#f4bf72'/>"
                   for x in range(-132, 133, 22) for y in range(-132, 133, 22))
    contact = (_slab(338, 14, "#fcd27f", "#c76b33", "#894022")
               + _slab(303, 5, "#2f4168", "#142541", "#101833") + _plane(pins))
    for i, (y, art) in enumerate(((409, _socket()), (281, contact), (128, _die(glyph)))):
        layer = appear(art, .04 + i * .11, scene.animate, effect="branchLift", dur=.68)
        if i == 2 and scene.animate:
            layer = f"<g data-ambient='1' data-amp-x='0' data-amp-y='8' data-speed='.55'>{layer}</g>"
        parts.append(f"<g transform='translate(0 {y})'>{layer}</g>")
    return f"<svg width='100%' height='100%' viewBox='-430 -12 860 620'>{''.join(parts)}</svg>"


@BRANCH.stage("hook", share=.57)
def inspect(scene: Stage):
    return _assembly(scene, ("0011100", "0100010", "0000010", "0001100", "0001000", "0000000", "0001000"))


@BRANCH.stage("callout", "flag", share=.54)
def signal(scene: Stage):
    return _assembly(scene, ("0001000", "0001000", "0001000", "0001000", "0001000", "0000000", "0001000"))


@BRANCH.stage("delta", share=.45)
def compare(scene: Stage):
    change = Change.read(scene.card)
    if not change or min(change.before, change.after) < 0:
        return signal(scene)
    parts = []
    for i, value in enumerate((change.before, change.after)):
        height = 270 * value / max(change.before, change.after, 1e-12)
        face = ("#97b5de", "#5278a5", "#385676") if not i else ("#ffdc87", "#f79443", "#c66128")
        column = f"<g transform='translate(0 -{height})'>{_slab(154, height, *face)}</g>"
        label = change.after_text if i else change.before_text
        parts.append(f"<g transform='translate({210 + 420*i} 352)'>"
                     + _slab(193, 12, "#1e4a62", "#10334b", "#092338")
                     + appear(column, i * .18, scene.animate, effect="growY", dur=.55)
                     + BRANCH.text(0, 143, label, 41, "accent" if i else "ink", anchor="middle", span=390)
                     + "</g>")
    return f"<svg width='100%' height='100%' viewBox='0 0 840 515'>{''.join(parts)}</svg>"


@BRANCH.stage("flow", "stamp", share=.8, owns_content=True)
def contacts(scene: Stage):
    items = scene.card.get("items") or [{"text": n} for n in scene.card.get("nodes", [])]
    w, h = scene.width, scene.height
    step = h / max(1, len(items))
    radius = min(122, step * .44, w * .14)
    x = radius + 10
    bus = drawn(f"M{x} {step/2}V{h - step/2}", "#ecab58", 6, scene.animate, dur=.6)
    parts = [bus]
    for i, item in enumerate(items):
        y = (i + .5) * step
        state = item.get("state", "")
        focus = state == "LIVE" if state else i == len(items) - 1
        face = "#ffbc62" if focus else "#8cb2dc"
        die = _slab(radius, 14, face, "#49678d", "#2c4669")
        die += _slab(radius * .56, 5, "#243852", "#19253a", "#162233")
        size = min(76, step * .42)
        line = (f"<g transform='translate({x} {y})'>{die}</g>"
                + BRANCH.text(2*x + 22, y + size * .3, item["text"], size, span=w - 2*x - (208 if state else 38)))
        if state:
            line += BRANCH.text(w - 4, y + size * .23, state, size * .62, "accent" if focus else "ok", anchor="end", span=158)
        parts.append(appear(line, i * .1, scene.animate, effect="branchLift"))
    return "".join(parts)


@BRANCH.annotates("spark_trend", "bar_compare")
def measure(plot: Plot):
    """A dimension line over the chart, from one measured point to the other."""
    if not plot.note:
        return ""
    width, _ = plot.canvas
    accent = BRANCH.colors["accent"]
    start, end = sorted((plot.base[0], plot.focus[0]))
    level = plot.frame[1] - 46
    size = min(44, (width - 24) / (len(plot.note) * BRANCH.em))
    half = len(plot.note) * size * BRANCH.em / 2
    middle = max(half + 8, min(width - half - 8, (start + end) / 2))
    delay = min(2.4, float(plot.card.get("seconds") or 2) * .45)
    line = drawn(f"M{start:.1f} {level + 26:.1f}V{level:.1f}H{end:.1f}V{level + 26:.1f}", accent, 3, plot.animate, delay=delay)
    words = BRANCH.text(middle, level - 24, plot.note, size, "accent", anchor="middle", weight=600)
    return line + appear(words, delay + .1, plot.animate, effect="rise")
