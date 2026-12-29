"""The Coding Train: a rolling sketchbook of chunky ink and candy colors."""
from __future__ import annotations

from .base import Change, Motif, Plot, Stage, appear, drawn
from .draw import sketched

INK = "#302044"
PINK = "#f34783"
GOLD = "#ffc839"
MINT = "#53d9bb"
BLUE = "#7197ff"
PAPER = "#fff9ee"
PAINT = (PINK, GOLD, MINT, BLUE)


class CodingTrain(Motif):
    name = "codingtrain"
    illustrated = True
    em = .64

    def backdrop(self, width, height, panel, seed=0):
        return (f"<svg class='backdrop' viewBox='0 0 {width} {height}' aria-hidden='true'>"
                "<pattern id='dotbook' width='36' height='36' patternUnits='userSpaceOnUse'>"
                "<circle cx='18' cy='18' r='2.2' fill='#d6c5c9'/></pattern>"
                "<rect width='100%' height='100%' fill='url(#dotbook)'/></svg>")

    def svg_css(self):
        return f"""<style>
.pulse-codingtrain text{{font-family:{self.font};font-weight:700}}
.pulse-codingtrain .plot{{stroke:none;fill:none}}
.pulse-codingtrain .cell{{stroke:{INK};stroke-width:3;stroke-opacity:1;rx:12px}}
.pulse-codingtrain circle[fill="{self.colors['accent']}"]{{fill:{GOLD};stroke:{INK};stroke-width:4}}
</style>"""

    def pads(self, role, width, height, default):
        left, right, top, bottom = default
        if role == "spark_trend":
            return max(122, left), max(74, right), max(top, 132), max(86, bottom)
        return left, right, max(top, 104), bottom

    def trace(self, points):
        return sketched(points, "marker", 1.6)

    def delta_arrow(self):
        return ("<svg width='112' height='60' viewBox='0 0 112 60' aria-hidden='true'>"
                "<g data-ambient='1' data-amp-x='5' data-amp-y='2' data-speed='.85'>"
                "<path d='M10 34Q46 13 99 30M78 8L99 30L75 47' stroke='currentColor' stroke-width='8' "
                "stroke-linejoin='round' stroke-linecap='round' fill='none'/></g></svg>")

    def axes(self, left, top, width, height, *, xticks=(), yticks=()):
        bottom = top + height
        axes = sketched([(left, top), (left, bottom), (left + width + 12, bottom)], "book")
        return f"<path d='{axes}' stroke='{INK}' stroke-width='5' fill='none' stroke-linecap='round'/>"

    def bar(self, x, y, width, height, fill, attrs="", *, data=False):
        if not data:
            return super().bar(x, y, width, height, fill, attrs)
        r = min(width / 2, height / 2, 18)
        return (f"<g{attrs}><rect x='{x}' y='{y}' width='{width}' height='{height}' rx='{r}' fill='{fill}' "
                f"stroke='{INK}' stroke-width='4'/><path d='M{x + r} {y + r * .6}h{width - 2*r}' "
                "stroke='white' opacity='.66' stroke-width='5' stroke-linecap='round'/></g>")

    def ribbon(self, points, color, floor, animate=True):
        d = self.trace(points)
        return "".join(f"<path class='rainbow' d='{d}' transform='translate(0 {i * 8})' stroke='{c}' "
                       "stroke-width='9' fill='none' stroke-linecap='round'/>"
                       for i, c in ((3, BLUE), (2, MINT), (1, GOLD)))


TRAIN = CodingTrain()


def _wheel(x, y, r, animate):
    spokes = "".join(f"<path transform='rotate({a})' d='M0 -{r * .76}V0'/>" for a in range(0, 360, 45))
    turn = " style='animation:trainRoll 1.8s linear infinite'" if animate else ""
    return (f"<g transform='translate({x} {y})'><circle r='{r}' fill='{INK}'/>"
            f"<circle r='{r * .83}' fill='{GOLD}'/><g{turn}>{spokes}"
            f"<circle cy='-{r * .49}' r='{r * .18}' fill='{PAPER}'/></g>"
            f"<circle r='{r * .25}' fill='{PINK}'/></g>")


def _engine(animate):
    # Wheels and crank pins rotate around their own axles, independent of the cab.
    windows = "".join(f"<rect x='{x}' y='217' width='60' height='86' rx='24' fill='{PAPER}'/>"
                      f"<path d='M{x + 12} 269l32 -30m-20 44l18 -17' stroke='#91bdff' stroke-width='6'/>"
                      for x in (208, 290))
    return f"""<g stroke="{INK}" stroke-width="9" stroke-linecap="round" stroke-linejoin="round">
<path d="M176 417h-69m35 -24v49" fill="none"/>
<path d="M174 193h208v242H174z" fill="{PINK}"/>
<path d="M135 195q-9 -59 145 -59t142 59z" fill="{GOLD}"/>
{windows}
<path d="M391 316q1 -106 82 -101q48 6 48 96" fill="{GOLD}"/>
<path d="M582 296l-21 -131h97l-20 131" fill="{PINK}"/>
<rect x="543" y="141" width="134" height="39" rx="16" fill="{GOLD}"/>
<rect x="365" y="265" width="346" height="149" rx="48" fill="{MINT}"/>
<path d="M408 292h151" stroke="{PAPER}" stroke-width="13"/>
<path d="M440 269v142m162 -142v142" stroke="{INK}"/>
<path d="M681 261q92 6 72 150h-75z" fill="{BLUE}"/>
<circle cx="719" cy="300" r="30" fill="{GOLD}"/>
<path d="M712 290l9 -5" stroke="white"/>
<path d="M175 395h561l75 115H660l-23 -64H175Z" fill="{PINK}"/>
<path d="M690 431l20 52m20 -52l28 52" stroke="{PAPER}"/>
<path d="M215 339h94" stroke="{PAPER}"/>
{_wheel(267, 442, 82, animate)}
{_wheel(449, 460, 61, animate)}
{_wheel(593, 460, 61, animate)}
</g>"""


@TRAIN.stage("hook", "callout", share=.56)
def departure(scene: Stage):
    parts = []
    for i, color in enumerate(PAINT):
        path = f"M{581 + i * 19} 140C{581 + i * 19} {60 - 18*i} 457 {90 - 18*i} 365 {90 - 18*i}H{138 - i*25}"
        parts.append(drawn(path, color, 20, scene.animate, dur=.7, delay=.13 + i * .04))
    parts.append(drawn("M31 534Q395 527 826 534", INK, 11, scene.animate))
    for i, (x, y, size) in enumerate(((88,246,35), (473,157,22), (772,129,38), (817,216,15))):
        star = (f"<g transform='translate({x} {y}) scale({size/32})'>"
                f"<path d='M0 -38Q4 -6 32 0Q4 4 0 38Q-5 5 -32 0Q-5 -5 0 -38Z' "
                f"fill='{PAINT[i]}' stroke='{INK}' stroke-width='6'/></g>")
        parts.append(appear(star, .16 + .08 * i, scene.animate, effect="trainBounce", origin=(x, y), dur=.54))
    parts.append(appear(_engine(scene.animate), 0, scene.animate, effect="trainArrive", dur=.59))
    return f"<svg width='100%' height='100%' viewBox='0 0 860 565'>{''.join(parts)}</svg>"


@TRAIN.stage("flag", share=.45)
def crossing(scene: Stage):
    sign = f"""<g stroke="{INK}" stroke-width="12" stroke-linejoin="round">
<path d="M415 206v227h30V206" fill="{MINT}"/>
<path d="M235 432h390" stroke-linecap="round"/>
<path d="M424 20Q430 6 442 20L626 193Q640 204 627 217L441 392Q430 405 417 392L230 216Q218 204 230 191Z" fill="{GOLD}"/>
<path d="M417 109h29l-7 124h-15Z" fill="{PINK}"/>
<circle cx="431" cy="284" r="18" fill="{PINK}"/>
</g>"""
    art = appear(sign, .05, scene.animate, effect="trainBounce", origin=(430, 433), dur=.6)
    return f"<svg width='100%' height='100%' viewBox='0 0 860 450'>{art}</svg>"


@TRAIN.stage("delta", share=.42)
def race(scene: Stage):
    change = Change.read(scene.card)
    if not change or min(change.before, change.after) < 0:
        return departure(scene)
    parts = []
    for i, value in enumerate((change.before, change.after)):
        length = 610 * value / max(change.before, change.after, 1e-12)
        y = 102 + i * 202
        line = drawn(f"M20 {y}h{length}", (BLUE, PINK)[i], 20, scene.animate, delay=.13 * i, dur=.54)
        car = f"<g transform='translate({length + 4} {y - 109}) scale(.224)'>{_engine(scene.animate)}</g>"
        label = change.after_text if i else change.before_text
        parts += [line, appear(car, .1 + .13*i, scene.animate, effect="trainArrive", dur=.54),
                  TRAIN.text(20, y + 64, label, 43, weight=700, span=730)]
    return f"<svg width='100%' height='100%' viewBox='0 0 820 390'>{''.join(parts)}</svg>"


@TRAIN.stage("flow", "stamp", share=.8, owns_content=True)
def stations(scene: Stage):
    items = scene.card.get("items") or [{"text": n} for n in scene.card.get("nodes", [])]
    w, h = scene.width, scene.height
    step = h / max(1, len(items))
    radius = min(45, step * .28)
    points = [(w * (.12 if i % 2 else .07), (i + .5) * step) for i in range(len(items))]
    parts, stops = [], []
    for i, ((x, y), item) in enumerate(zip(points, items)):
        if i:
            a, b = points[i - 1]
            parts.append(drawn(f"M{a} {b}C{a} {b + step*.6} {x} {y - step*.6} {x} {y}", INK, 8, scene.animate, delay=.1*i))
        state = item.get("state", "")
        size = min(86, step * .46)
        node = f"<circle cx='{x}' cy='{y}' r='{radius}' fill='{PAINT[i % 4]}' stroke='{INK}' stroke-width='7'/>"
        node += TRAIN.text(w * .23, y + size * .3, item["text"], size, weight=700, span=w * (.5 if state else .74))
        if state:
            node += TRAIN.text(w - 5, y + size * .23, state, size * .6, "accent_dark" if state == "LIVE" else "ok",
                               anchor="end", weight=700, span=w * .21)
        elif i == len(items) - 1 and i and len(item["text"]) * TRAIN.em * size < w * .36:
            node += f"<g transform='translate({w * .64} {y - 160}) scale({w * .36 / 860:.3f})'>{_engine(scene.animate)}</g>"
        stops.append(appear(node, i * .1, scene.animate, effect="trainBounce", origin=(x, y), dur=.44))
    return "".join(parts + stops)


@TRAIN.annotates("spark_trend", "bar_compare")
def circle_reading(plot: Plot):
    x, y = plot.focus
    delay = min(2.4, float(plot.card.get("seconds") or 2) * .45)
    if plot.role == "spark_trend":
        mark = f"M{x-20} {y-4}c0 -22 43 -28 41 3s-48 26 -44 -2q2 -16 17 -20"
    else:  # A bar's value sits right beside its tip, so the pen underlines it instead.
        wide = len(plot.focus_value) * TRAIN.em * 34
        mark = f"M{x+30} {y+27}q{wide*.5} -9 {wide} -2q-{wide*.3} 1 -{wide*.62} 9"
    circle = drawn(mark, INK, 5, plot.animate, delay=delay, dur=.34)
    if not plot.note:
        return circle
    w, _ = plot.canvas
    note = TRAIN.text(w/2, 44, plot.note, 48, "accent_dark", weight=700, anchor="middle", span=w - 50)
    return circle + appear(note, delay + .1, plot.animate, effect="trainBounce", origin=(w/2, 30), dur=.48)
