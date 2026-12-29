"""A jet-age travel poster: airliners, triple-stripe contrails, a runway axis and a split-flap board."""
from __future__ import annotations

import math
import random

from .base import Change, Motif, Plot, Point, Stage, anim, appear
from .draw import heading, smooth, straight
from .layout import clear_spot, crossing, grow, overlap, two_lines

INK, CREAM, RED, TEAL, SKY, DEEP, GOLD = "#16262F", "#FBEFD0", "#C23A20", "#1F6468", "#8FC1B1", "#123F45", "#F0B840"
LIVERY = (RED, CREAM, TEAL)
CRAFT = ("airliner", "delta")


class Mustard(Motif):
    name = "mustard"
    illustrated = True
    em = 0.76
    capitals = True
    brackets = True
    inset = 24
    bracket_top = -math.inf
    options = {"craft": CRAFT}

    def svg_css(self) -> str:
        c = self.colors
        return f"""<style>
.pulse-mustard{{overflow:visible}}
.pulse-mustard text{{font-family:{self.font};font-weight:700}}
.pulse-mustard text:not(.val,[font-family]){{text-transform:uppercase;letter-spacing:.01em}}
.pulse-mustard .plot{{fill:none;stroke:none}}
.pulse-mustard .guide{{stroke:{c['ink']};stroke-opacity:.28;stroke-width:2;stroke-dasharray:none}}
.pulse-mustard path[pathLength]{{stroke:{RED};stroke-width:13;stroke-linecap:butt}}
.pulse-mustard circle[fill="{c['accent']}"]:not([data-pulse-ring]){{fill:{CREAM};stroke:{INK};stroke-width:6}}
.pulse-mustard circle[fill="{c['paper']}"]{{fill:{CREAM};stroke:{INK};stroke-width:5}}
.pulse-mustard .cell{{rx:0;stroke:{c['paper']};stroke-width:7;stroke-opacity:1}}
.pulse-mustard rect[fill="{c['wash']}"]{{stroke:{INK};stroke-width:4}}
</style>"""

    def ribbon(self, points, color, floor, animate=True) -> str:
        """The trend is a contrail, so the cream and teal bands of the livery trail under its measured edge."""
        style = f' style="{anim("wipeClip", .6, .06)}"' if animate else ""
        bands = "".join(f'<path d="{straight([(x, y + drop) for x, y in points])}" fill="none" stroke="{band}" stroke-width="13" stroke-linejoin="round"/>'
                        for drop, band in ((25, TEAL), (13, CREAM)))
        return f"<g{style}>{bands}</g>"

    def axes(self, left, top, width, height, *, xticks=(), yticks=()) -> str:
        """Charts over time stand on a runway. Ranked bars leave from a gate line."""
        bottom, right = top + height, left + width
        if not yticks:
            return f'<path d="M{left:.1f} {top - 10:.1f}V{bottom + 8:.1f}" stroke="{INK}" stroke-width="9"/>'
        dashes = f'<path d="M{left + 14:.1f} {bottom + 8:.1f}H{right + 26:.1f}" stroke="{CREAM}" stroke-width="3.5" stroke-dasharray="26 18"/>'
        return f'<rect x="{left - 4:.1f}" y="{bottom:.1f}" width="{width + 38:.1f}" height="16" fill="{INK}"/>{dashes}'

    def bar(self, x, y, width, height, fill, attrs="", *, data=False) -> str:
        box = f'<rect x="{x:.1f}" y="{y:.1f}" width="{width:.1f}" height="{height:.1f}" fill="{fill}"'
        if not data:
            return f"{box}{attrs}/>"
        trim = ""
        if width > height:
            pin = height * .13
            trim = "".join(f'<rect x="{x:.1f}" y="{y + at:.1f}" width="{width:.1f}" height="{pin * .55:.1f}" fill="{band}"/>'
                           for at, band in ((pin * .8, GOLD), (height - pin * 1.35, GOLD)))
            if height > 43 and width > height * 1.9:
                trim += f'<g transform="translate({x + width - 10:.1f} {y + height / 2:.1f}) scale({height / 104:.3f})">{_planform(CREAM, INK)}</g>'
        elif height > 26:
            trim = f'<rect x="{x + width * .14:.1f}" y="{y:.1f}" width="{width * .08:.1f}" height="{height:.1f}" fill="{GOLD}"/><rect x="{x + width * .78:.1f}" y="{y:.1f}" width="{width * .08:.1f}" height="{height:.1f}" fill="{GOLD}"/>'
        return f"<g{attrs}>{box}/>{trim}</g>"

    def delta_arrow(self) -> str:
        return ("<svg viewBox='0 0 150 56' width='150' height='56' aria-hidden='true'>"
                "<g data-ambient='1' data-amp-x='5' data-amp-y='0' data-speed='.7'>"
                f"<path d='M4 20H70M16 28H70M4 36H70' stroke='currentColor' stroke-width='5'/><g transform='translate(146 28) scale(.62)'>{_planform(INK, RED)}</g></g></svg>")

    def pads(self, role, width, height, default):
        left, right, top, bottom = default
        if role == "spark_trend":
            return left, max(right, round(width * .21)), 176, bottom
        if role == "bar_compare" and height > width * .72:
            return max(left, round(width * .335)), right, top, bottom + round(height * .27)
        return default

    def backdrop(self, width, height, panel, seed=0) -> str:
        """A printed sheet, sunrays over a desert horizon, held in a paper mat that crops the artwork."""
        rng = random.Random(f"mustard-{seed}")
        left, top, right, bottom = panel
        cx, cy = width * (.5 + .16 * ((seed % 3) - 1)), bottom - 46
        reach = math.hypot(width, height) * 1.1
        rays = "".join(
            f"M{cx:.0f} {cy:.0f}L{cx + reach * math.cos(a):.0f} {cy + reach * math.sin(a):.0f}L{cx + reach * math.cos(a + step / 2):.0f} {cy + reach * math.sin(a + step / 2):.0f}Z"
            for step in (math.pi / 14,) for a in (math.pi + step * i for i in range(14)))
        far = _buttes(width, height, bottom - 28, rng, 26)
        near = _buttes(width, height, bottom - 12, rng, 13)
        opening = f"M{left} {top}V{bottom}H{right}V{top}Z"
        return (f"<svg class='backdrop' viewBox='0 0 {width} {height}' aria-hidden='true'><rect width='{width}' height='{height}' fill='{GOLD}'/>"
                f"<path d='{rays}' fill='#E9AB2E'/>"
                f"<path d='{far}' fill='{TEAL}'/><path d='{near}' fill='{DEEP}'/></svg>"
                f"<svg class='mat' viewBox='0 0 {width} {height}' aria-hidden='true'><path d='M0 0H{width}V{height}H0Z{opening}' fill='{CREAM}'/>"
                f"<path d='{opening}' fill='none' stroke='{INK}' stroke-width='6'/></svg>")

    # Reusable pieces of the airfield.

    def stripes(self, points: list[Point], width: float, animate: bool, *, delay: float = 0.0, dur: float = .6) -> str:
        """Three parallel bands that sweep along a path."""
        out = []
        for i, color in enumerate(LIVERY):
            shift = (i - 1) * width
            moved = []
            for j, p in enumerate(points):
                ux, uy = heading(points[max(0, j - 1)], points[min(len(points) - 1, j + 1)])
                moved.append((p[0] - uy * shift, p[1] + ux * shift))
            path = smooth(moved)
            look = f' style="stroke-dasharray:1.002 1.1;{anim("drawInk", dur, delay + i * .04, "cubic-bezier(.5,0,.2,1)")}"' if animate else ""
            out.append(f'<path d="{path}" pathLength="1" fill="none" stroke="{color}" stroke-width="{width + .8:.1f}"{look}/>')
        return "".join(out)

    def cloud(self, x: float, y: float, w: float, animate: bool, *, color: str = CREAM, drift: float = 14, phase: float = 0) -> str:
        """Flat streamlined cloud, printed in one pass."""
        t = w * .11
        rows = ((.18, 0, .46), (.05, 1, .78), (0, 2, 1), (.22, 3, .56))
        body = "".join(f'<rect x="{x + w * a:.1f}" y="{y + t * i * .94:.1f}" width="{w * s:.1f}" height="{t:.1f}" rx="{t / 2:.1f}" fill="{color}"/>' for a, i, s in rows)
        live = f" data-ambient='1' data-amp-x='{drift}' data-amp-y='0' data-speed='.16' data-phase='{phase}'" if animate else ""
        return f"<g{live}>{body}</g>"

    def craft(self, at: Point, length: float, angle: float, animate: bool, *, kind: str = "airliner", delay: float = 0.0, fly: float = 0.0) -> str:
        """An aircraft in profile, centered on `at`, that flies in along its own heading."""
        body = _airliner() if kind == "airliner" else _supersonic()
        scale = length / 400
        drawing = f'<g transform="scale({scale:.3f})">{body}</g>'
        if animate:
            drawing = f"<g data-ambient='1' data-amp-x='0' data-amp-y='{max(2.0, length * .012):.1f}' data-speed='.5'>{drawing}</g>"
            if fly:
                drawing = f'<g style="--from:{-fly:.0f}px;{anim("mustFly", .72, delay)}">{drawing}</g>'
        flip = " scale(1 -1)" if abs(angle) > 90 else ""
        return f'<g transform="translate({at[0]:.1f} {at[1]:.1f}) rotate({angle:.1f}){flip}">{drawing}</g>'

    def plate(self, box, value: str, size: float, animate: bool, *, delay: float = .4, fill: str = INK, ink: str = CREAM, cls: str = "") -> str:
        """An enamel sign with an inset rule."""
        left, top, right, bottom = box
        lines = two_lines(value, (right - left - 44) / (size * self.em))
        first = (top + bottom) / 2 - (len(lines) - 1) * size * .57 + size * .36
        words = "".join(self.text((left + right) / 2, first + i * size * 1.14, line, size, ink, anchor="middle", weight=700, cls=cls) for i, line in enumerate(lines))
        return appear(f'<rect x="{left:.1f}" y="{top:.1f}" width="{right - left:.1f}" height="{bottom - top:.1f}" rx="10" fill="{fill}"/>'
                      f'<rect x="{left + 7:.1f}" y="{top + 7:.1f}" width="{right - left - 14:.1f}" height="{bottom - top - 14:.1f}" rx="5" fill="none" stroke="{ink}" stroke-width="2.5"/>{words}',
                      delay, animate, effect="mustSwing", dur=.42, origin=((left + right) / 2, top))

    def kind(self, scene, default: str = "airliner") -> str:
        return scene.tune.get("craft", default)


def _airliner() -> str:
    """Four hundred units long, nose along +x, centered on the origin."""
    windows = "".join(f'<rect x="{x}" y="-15" width="7" height="10" rx="3.5"/>' for x in range(-116, 132, 13))
    return (f'<path d="M14 -20L-52 -68L-72 -68L-34 -20Z" fill="{DEEP}"/>'
            f'<path d="M-132 -20L-170 -96H-203L-190 -14Z" fill="{RED}"/><path d="M-150 -56L-170 -96H-203L-198 -66Z" fill="{CREAM}"/><path d="M-160 -76L-170 -96H-203L-201 -84Z" fill="{TEAL}"/>'
            f'<path d="M200 4C186 -14 160 -25 122 -26H-128C-164 -26 -190 -22 -204 -14L-202 -8C-160 14 -120 25 -72 26H128C166 26 194 16 200 4Z" fill="{CREAM}"/>'
            f'<path d="M200 4C194 16 166 26 128 26H-72C-120 25 -160 14 -202 -8L-190 -6C-140 8 -90 12 -60 12H150C176 12 192 9 200 4Z" fill="#D9BF8C"/>'
            f'<path d="M199 1C190 -1 180 -2 168 -2H-198L-190 5H150C174 5 190 5 200 4Z" fill="{RED}"/>'
            f'<g fill="{INK}">{windows}<path d="M178 -14C170 -20 160 -23 148 -24L152 -13Z"/></g>'
            f'<path d="M-160 -10L-212 -24H-228L-192 -2Z" fill="{TEAL}"/>'
            f'<rect x="-52" y="35" width="50" height="19" rx="9.5" fill="{INK}"/><rect x="-6" y="35" width="8" height="19" rx="4" fill="{GOLD}"/>'
            f'<path d="M40 10L-80 92H-112L-46 10Z" fill="{TEAL}"/><path d="M40 10L-80 92H-90L24 10Z" fill="{SKY}"/><path d="M-62 80L-80 92H-112L-102 80Z" fill="{RED}"/>'
            f'<rect x="-84" y="62" width="50" height="19" rx="9.5" fill="{INK}"/><rect x="-38" y="62" width="8" height="19" rx="4" fill="{GOLD}"/>')


def _supersonic() -> str:
    """A needle-nosed delta, the shape every 1960s poster promised."""
    windows = "".join(f'<rect x="{x}" y="-9" width="6" height="7" rx="3"/>' for x in range(-90, 96, 13))
    return (f'<path d="M-118 -12L-168 -84H-200L-186 -8Z" fill="{RED}"/><path d="M-148 -56L-168 -84H-200L-196 -62Z" fill="{CREAM}"/>'
            f'<path d="M200 8C160 -8 128 -17 88 -17H-150L-204 -4L-150 13H92C140 14 176 12 200 8Z" fill="{CREAM}"/>'
            f'<path d="M200 8C176 12 140 14 92 13H-150L-196 -2H100C150 -2 180 3 200 8Z" fill="{RED}"/>'
            f'<g fill="{INK}">{windows}<path d="M132 -10C124 -14 116 -16 106 -17L110 -8Z"/></g>'
            f'<path d="M86 8C10 12 -60 34 -138 66H-176L-160 8Z" fill="{TEAL}"/><path d="M86 8C10 12 -60 34 -138 66H-150C-80 32 -20 14 40 8Z" fill="{SKY}"/>'
            f'<rect x="-150" y="24" width="56" height="16" rx="6" fill="{INK}"/><rect x="-98" y="24" width="8" height="16" rx="3" fill="{GOLD}"/>')


def _planform(body: str, trim: str) -> str:
    """The same aircraft from above. Its nose touches the origin."""
    return (f'<path d="M-40 -6L-84 -41H-97L-80 -6ZM-40 6L-84 41H-97L-80 6ZM-100 -5L-114 -19H-122L-114 -4ZM-100 5L-114 19H-122L-114 4Z" fill="{body}"/>'
            f'<path d="M0 0C-10 -7 -22 -8.500 -34 -8.500H-104L-120 0L-104 8.500H-34C-22 8.500 -10 7 0 0Z" fill="{body}"/>'
            f'<path d="M-24 -2.500H-108L-114 0L-108 2.500H-24Z" fill="{trim}"/>')


def _buttes(width, height, level, rng, tall) -> str:
    x, out = rng.uniform(-60, 80), [f"M0 {height}L0 {level:.0f}"]
    while x < width:
        span, rise = rng.uniform(80, 210), rng.uniform(tall * .45, tall)
        out.append(f"L{x:.0f} {level:.0f}L{x + rise * .7:.0f} {level - rise:.0f}L{x + span - rise * .7:.0f} {level - rise:.0f}L{x + span:.0f} {level:.0f}")
        x += span + rng.uniform(50, 240)
    return " ".join(out) + f"L{max(width, x):.0f} {level:.0f}L{max(width, x):.0f} {height}Z"


def _plate_size(value: str, size: float, widest: float) -> tuple[float, float, float]:
    em = Mustard.em
    size = min(size, (widest - 56) / (max(map(len, two_lines(value, (widest - 56) / (size * em)))) * em))
    lines = two_lines(value, (widest - 56) / (size * em))
    return max(map(len, lines)) * size * em + 56, len(lines) * size * 1.14 + 40, size


MUSTARD = Mustard()


@MUSTARD.stage("hook", share=.62)
def takes_off(scene: Stage) -> str:
    """An airliner climbs past a printed sun, trailing its livery."""
    w, h = scene.width, scene.height
    m = MUSTARD
    sun = w * .56, h * .52
    r = min(h * .43, w * .40)
    disc = "".join(f'<circle cx="{sun[0]:.1f}" cy="{sun[1]:.1f}" r="{r * s:.1f}" fill="{color}"/>'
                   for s, color in ((1, CREAM), (.86, "#F4A32B"), (.7, "#E2702A"), (.52, RED)))
    bars = "".join(f'<rect x="{sun[0] - r:.1f}" y="{sun[1] + r * at:.1f}" width="{r * 2:.1f}" height="{r * tall:.1f}" fill="{GOLD}"/>'
                   for at, tall in ((.34, .045), (.50, .07), (.68, .10)))
    at = w * .57, h * .42
    angle = -15.0
    length = min(w * .80, h * 1.2)
    ux, uy = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    tail = at[0] - ux * length * .46, at[1] - uy * length * .46
    trail = [(-w * .09, h * 1.03), (w * .02, h * .90), (w * .10, h * .76), (tail[0] + 10, tail[1])]
    return (appear(disc + bars, .02, scene.animate, effect="mustRise", dur=.6)
            + m.cloud(w * .60, h * .70, w * .42, scene.animate, phase=1.2) + m.stripes(trail, h * .032, scene.animate, delay=.04, dur=.5)
            + m.craft(at, length, angle, scene.animate, kind=m.kind(scene), fly=w * .9)
            + m.cloud(w * .20, h * .84, w * .36, scene.animate, phase=.2) + m.cloud(-w * .02, h * .10, w * .24, scene.animate, color="#F8DDA0", phase=2.4))


@MUSTARD.stage("callout", share=.58)
def spins_turbine(scene: Stage) -> str:
    """The number gets an engine: a turbofan, head on, at full power."""
    w, h = scene.width, scene.height
    m = MUSTARD
    at = w * .5, h * .52
    r = min(h * .46, w * .36)
    start = 0.0 if scene.beside else -w * .2
    bands = "".join(f'<rect x="{start:.1f}" y="{at[1] + (i - 1.5) * r * .26:.1f}" width="{w * 1.2 - start:.1f}" height="{r * .26 + .8:.1f}" fill="{color}"/>' for i, color in enumerate(LIVERY))
    blades = "".join(
        f'<g transform="rotate({i * 20})"><path d="M{r * .18:.1f} {-r * .04:.1f}Q{r * .46:.1f} {-r * .20:.1f} {r * .80:.1f} {-r * .13:.1f}L{r * .80:.1f} {r * .10:.1f}Q{r * .48:.1f} {r * .0:.1f} {r * .18:.1f} {r * .05:.1f}Z" fill="{CREAM}"/>'
        f'<path d="M{r * .18:.1f} {r * .01:.1f}Q{r * .48:.1f} {-r * .08:.1f} {r * .80:.1f} {r * .0:.1f}L{r * .80:.1f} {r * .10:.1f}Q{r * .48:.1f} {r * .0:.1f} {r * .18:.1f} {r * .05:.1f}Z" fill="{SKY}"/></g>' for i in range(18))
    turn = ' style="animation:mustSpin 1.9s linear infinite"' if scene.animate else ""
    swirl = f'<path d="M0 0C{r * .02:.1f} {-r * .12:.1f} {r * .14:.1f} {-r * .1:.1f} {r * .17:.1f} 0" stroke="{CREAM}" stroke-width="{r * .05:.1f}" fill="none" stroke-linecap="round"/>'
    engine = (f'<circle r="{r:.1f}" fill="{INK}"/><circle r="{r * .955:.1f}" fill="{CREAM}"/><path d="M0 {-r * .955:.1f}A{r * .955:.1f} {r * .955:.1f} 0 0 1 0 {r * .955:.1f}A{r * 1.25:.1f} {r * 1.25:.1f} 0 0 0 0 {-r * .955:.1f}Z" fill="#D9BF8C"/>'
              f'<circle r="{r * .82:.1f}" fill="{DEEP}"/><g{turn}>{blades}<circle r="{r * .24:.1f}" fill="{RED}"/>{swirl}</g>'
              f'<circle r="{r * .82:.1f}" fill="none" stroke="{INK}" stroke-width="{r * .03:.1f}"/>')
    return (appear(bands, .0, scene.animate, effect="mustWipe", dur=.5)
            + f'<g transform="translate({at[0]:.1f} {at[1]:.1f})">{appear(engine, .04, scene.animate, effect="mustRise", dur=.55)}</g>')


@MUSTARD.stage("flag", share=.62)
def meets_weather(scene: Stage) -> str:
    """A caveat is weather on the route, so the flight path bends around it."""
    w, h = scene.width, scene.height
    m = MUSTARD
    note = scene.tune.get("note")
    storm = w * .46, h * .20
    bank = (m.cloud(storm[0] + w * .04, storm[1] - h * .13, w * .40, scene.animate, color=TEAL, drift=8, phase=1)
            + m.cloud(storm[0], storm[1], w * .52, scene.animate, color=DEEP, drift=10)
            + m.cloud(storm[0] + w * .12, storm[1] + h * .10, w * .42, scene.animate, color=INK, drift=7, phase=2))
    bolts = ""
    for i, (x, y, s) in enumerate(((.66, .50, 1.0), (.86, .48, .74))):
        s *= h * .30
        flash = f' style="animation:mustFlash {1.3 + i * .5:.1f}s linear {-.2 - i * .7:.1f}s infinite"' if scene.animate else ""
        bolts += (f'<path{flash} d="M{w * x:.1f} {h * y:.1f}l{-s * .26:.1f} {s * .5:.1f}h{s * .2:.1f}l{-s * .16:.1f} {s * .46:.1f}l{s * .46:.1f} {-s * .62:.1f}h{-s * .22:.1f}l{s * .16:.1f} {-s * .34:.1f}Z" fill="{RED}" stroke="{CREAM}" stroke-width="5" stroke-linejoin="round"/>')
    low = h * (.80 if note else .88)
    sun = appear(f'<circle cx="{w * .22:.1f}" cy="{h * .24:.1f}" r="{w * .13:.1f}" fill="{CREAM}"/><circle cx="{w * .22:.1f}" cy="{h * .24:.1f}" r="{w * .10:.1f}" fill="{RED}"/>', .02, scene.animate, effect="mustRise", dur=.6)
    path = [(w * .03 if scene.beside else -w * .04, h * .46), (w * .10, h * .50), (w * .24, h * .62), (w * .40, low - h * .03), (w * .56, low)]
    trail = m.stripes(path, h * .021, scene.animate, dur=.6)
    ahead = f'<path d="{smooth([(w * .80, low - h * .01), (w * .92, low - h * .05), (w * 1.04, low - h * .14)])}" fill="none" stroke="{INK}" stroke-width="6" stroke-dasharray="18 14"/>'
    plane = m.craft((w * .665, low - h * .004), w * .30, 0, scene.animate, kind=m.kind(scene), fly=w * .5)
    said = ""
    if note:
        wide, high, size = _plate_size(note, 38, w * .8)
        said = m.plate((w * .5 - wide / 2, h - high, w * .5 + wide / 2, h), note, size, scene.animate)
    return sun + bank + bolts + trail + appear(ahead, .5, scene.animate) + plane + said


@MUSTARD.stage("delta", share=.58)
def climbs_higher(scene: Stage) -> str:
    """Two aircraft in a vertical climb. Each contrail is cut to scale from the runway."""
    change = Change.read(scene.card)
    if not change or min(change.before, change.after) < 0 or not max(change.before, change.after):
        return ""
    w, h = scene.width, scene.height
    m = MUSTARD
    c = m.colors
    ground = h - 78
    room = ground - 34
    scale = room / max(change.before, change.after)
    width = min(150.0, w * .17)
    grew = change.after >= change.before
    centers = (w * .20, w * .58)
    tops = [ground - max(10.0, value * scale) for value in (change.before, change.after)]
    parts = [m.cloud(w * .30, ground - room * .30, w * .24, scene.animate, color="#F8DDA0", phase=1.5)]
    for i, (label, hues, shape) in enumerate(((change.before_text, (DEEP, SKY, TEAL), TEAL), (change.after_text, LIVERY, RED))):
        x, top = centers[i], tops[i]
        plane_len = min(width * 1.72, (ground - top) * .8)
        columns = "".join(f'<rect x="{x - width * .30 + j * width * .2:.1f}" y="{top + plane_len * .86:.1f}" width="{width * .2 + .8:.1f}" height="{max(0, ground - top - plane_len * .86):.1f}" fill="{hue}"/>' for j, hue in enumerate(hues))
        plane = f'<g transform="translate({x:.1f} {top:.1f}) rotate(-90) scale({plane_len / 122:.3f})">{_planform(CREAM if i else "#F8DDA0", shape)}</g>'
        outline = f'<g transform="translate({x:.1f} {top - 5:.1f}) rotate(-90) scale({(plane_len + 10) / 122:.3f} {(plane_len + 14) / 122:.3f})">{_planform(INK, INK)}</g>'
        climb = f' style="--from:{ground - top + 60:.0f}px;{anim("mustClimb", .7, .04 + i * .12)}"' if scene.animate else ""
        parts.append(f'<g clip-path="url(#must-air-{round(w)})"><g{climb}>{columns}{outline}{plane}</g></g>')
        parts.append(m.text(x, ground + 66, label, 44, "ink", span=w * .42, anchor="middle", weight=700, cls="val"))
    clip = f'<clipPath id="must-air-{round(w)}"><rect x="{-w * .1:.0f}" y="{-h:.0f}" width="{w * 1.2:.0f}" height="{h + ground:.0f}"/></clipPath>'
    runway = f'<rect x="0" y="{ground:.1f}" width="{w:.1f}" height="16" fill="{INK}"/><path d="M14 {ground + 8:.1f}H{w - 14:.1f}" stroke="{CREAM}" stroke-width="3.5" stroke-dasharray="26 18"/>'
    if change.before != change.after:
        note = scene.tune.get("note", change.difference)
        high, low = min(tops), max(tops)
        x = w * .74 if grew else w * .045
        starts = (centers[0] + width * .4, centers[1] + width * .4) if grew else (centers[1] - width * .4, centers[0] - width * .4)
        lines = f'<path d="M{starts[0]:.1f} {low:.1f}H{x:.1f}M{starts[1]:.1f} {high:.1f}H{x:.1f}" stroke="{INK}" stroke-width="3.5" stroke-dasharray="14 10"/>'
        parts.append(appear(lines, .46, scene.animate))
        gauge = f'M{x:.1f} {low:.1f}V{high:.1f}M{x - 15:.1f} {low:.1f}H{x + 15:.1f}M{x - 15:.1f} {high:.1f}H{x + 15:.1f}'
        parts.append(appear(f'<path d="{gauge}" stroke="{c["accent_dark"]}" stroke-width="8"/>', .5, scene.animate))
        wide, tall, size = _plate_size(note, 46, w - x - 24 if grew else w * .3)
        middle = (high + low) / 2
        left = x + 24 if grew else w * .78
        parts.append(m.plate((left, middle - tall / 2, left + wide, middle + tall / 2), note, size, scene.animate, delay=.52, cls="val"))
    return clip + "".join(parts) + runway


@MUSTARD.stage("stamp", share=.9, owns_content=True)
def posts_departures(scene: Stage) -> str:
    """A split-flap board clatters onto each finished item."""
    items = scene.card.get("items", [])
    w, h = scene.width, scene.height
    parked = 0.0 if scene.wide else h * .30
    longest = max((len(item["text"]) for item in items), default=1)
    states = max((len(item["state"]) for item in items), default=4)
    margin = 26
    cell = (w - margin * 2) / (longest + states + 1)
    row = min((h - parked - margin * 2 - 20) / max(1, len(items)), cell * 2.7)
    tall = min(row * .82, cell * 1.75)
    board = margin * 2 + row * len(items)
    if parked:
        parked = min(w * .46, h - board - 80)
    rng = random.Random("flaps")
    parts = [f'<rect x="0" y="0" width="{w:.1f}" height="{board:.1f}" rx="16" fill="{INK}"/>',
             f'<rect x="9" y="9" width="{w - 18:.1f}" height="{board - 18:.1f}" rx="9" fill="none" stroke="{GOLD}" stroke-width="3"/>']
    size = min(tall * .72, cell * 1.0)
    for r, item in enumerate(items):
        top = margin + row * r + (row - tall) / 2
        name, state = item["text"].upper().ljust(longest), item["state"].rjust(states)
        shown = "ok" if item["state"] != "LIVE" else "live"
        for column, letter in enumerate(name + " " + state):
            if column == longest:
                continue
            x = margin + column * cell
            tint = CREAM if column < longest else GOLD if shown == "live" else SKY
            flap = _flap(x + 2, top, cell - 4, tall, letter, size, tint)
            parts.append(flap)
            if not scene.animate or letter == " ":
                continue
            stop = .10 + r * .10 + column * .022
            for turn in range(3):
                wrong = _flap(x + 2, top, cell - 4, tall, rng.choice("ABCDEFGHKLNOPRSTUVXYZ"), size, tint, quiet=True)
                parts.append(f'<g style="{anim("mustGone", .02, stop + (2 - turn) * .055, "linear")}">{wrong}</g>')
    cells = len(parts)
    if parked:
        parts.append(MUSTARD.cloud(w * .08, board + 44, w * .26, scene.animate, color="#F8DDA0"))
        for i, (share, reach, look) in enumerate(((.02, .82, (TEAL, CREAM, RED)), (.35, 1.0, (RED, CREAM, TEAL)), (.68, .82, (DEEP, GOLD, CREAM)))):
            parts.append(appear(_tailfin(w * share, h, w * .32, parked * reach, look), .16 + i * .09, scene.animate, effect="mustRise", dur=.5))
    return f'<g transform="translate(0 20)">{"".join(parts[:cells])}</g>{"".join(parts[cells:])}'


def _flap(x, y, w, h, letter, size, tint, *, quiet: bool = False) -> str:
    text = "" if letter == " " else MUSTARD.text(x + w / 2, y + h / 2 + size * .36, letter, size, tint, anchor="middle", weight=700)
    if quiet:
        text = text.replace("<text ", "<text aria-hidden='true' ", 1)
    return (f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="6" fill="#24404B"/><path d="M{x:.1f} {y + h / 2:.1f}h{w:.1f}v{h / 2 - 6:.1f}q0 6 -6 6h{12 - w:.1f}q-6 0 -6 -6Z" fill="#1D343E"/>'
            f'{text}<path d="M{x:.1f} {y + h / 2:.1f}h{w:.1f}" stroke="{INK}" stroke-opacity=".75" stroke-width="2"/>')


def _tailfin(x, floor, w, tall, look) -> str:
    """An aircraft tail parked at the gate, painted with its line's colors."""
    main, stripe, trim = look
    root = floor - tall * .16

    def edge(t):  # A swept leading edge and a trailing edge that leans the same way.
        return x + w * (.04 + .56 * t), x + w * (.80 + .15 * t)

    def band(a, b, color, spread=0.0):
        (la, ra), (lb, rb) = edge(a), edge(b)
        rise = root - (root - floor + tall) * a, root - (root - floor + tall) * b
        return (f'<path d="M{la - spread * 1.6:.1f} {rise[0] + spread:.1f}L{lb - spread:.1f} {rise[1] - spread:.1f}H{rb + spread:.1f}L{ra + spread:.1f} {rise[0] + spread:.1f}Z" '
                f'fill="{color}" stroke="{color}" stroke-width="4" stroke-linejoin="round"/>')

    (la, ra), (lb, rb) = edge(.70), edge(.70)
    disc = f'<circle cx="{(la + ra) / 2 + w * .02:.1f}" cy="{root - tall * .84 * .70:.1f}" r="{w * .13:.1f}" fill="{stripe}"/>'
    hull = (f'<path d="M{x - w * .06:.1f} {floor:.1f}V{root - 2:.1f}H{x + w * .84:.1f}Q{x + w * 1.0:.1f} {root + 4:.1f} {x + w * 1.02:.1f} {floor:.1f}Z" fill="{CREAM}" stroke="{INK}" stroke-width="7" stroke-linejoin="round"/>'
            f'<rect x="{x - w * .06 + 3:.1f}" y="{floor - tall * .07:.1f}" width="{w * 1.06:.1f}" height="{tall * .035:.1f}" fill="{main}"/>')
    return f'{band(0, 1, INK, 5)}{band(0, 1, main)}{band(.12, .24, stripe)}{band(.24, .36, trim)}{disc}{hull}'


@MUSTARD.stage("flow", share=.9, owns_content=True)
def flies_route(scene: Stage) -> str:
    """Luggage labels for each stop, joined by one flight."""
    nodes = scene.card["nodes"]
    w, h = scene.width, scene.height
    m = MUSTARD
    n = len(nodes)
    looks = ((TEAL, CREAM), (CREAM, INK), (DEEP, GOLD), (SKY, INK))
    if scene.wide:
        slot = w / n
        wide, tall = slot * .74, min(h * .34, slot * .5)
        spots = [(slot * (i + .5), h * (.34 if i % 2 else .62)) for i in range(n)]
    else:
        slot = h / n
        wide, tall = w * .58, min(slot * .56, 214)
        spots = [(w * (.70 if i % 2 else .30), slot * (i + .5)) for i in range(n)]
    longest = max(len(node) for node in nodes)
    size = min(tall * .46, (wide - 70) / (longest * m.em))
    parts = []
    legs = []
    for (ax, ay), (bx, by) in zip(spots, spots[1:]):
        if scene.wide:
            legs.append([(ax + wide / 2, ay), ((ax + bx) / 2, (ay + by) / 2), (bx - wide / 2, by)])
        else:
            out = 1 if bx > ax else -1
            legs.append([(ax + out * wide * .5, ay + tall * .06), (bx + out * wide * .30, ay + slot * .16), (bx + out * wide * .24, by - tall / 2 - 4)])
    for i, leg in enumerate(legs):
        parts.append(m.stripes(leg, 11, scene.animate, delay=.10 + i * .16, dur=.34))
    for i, (node, (x, y)) in enumerate(zip(nodes, spots)):
        last = i == n - 1
        fill, ink = (RED, CREAM) if last else looks[i % len(looks)]
        tilt = 0 if scene.wide else (-3, 3)[i % 2]
        cut = tall * .26
        half_w, half_h = wide / 2, tall / 2

        def tag(inset):
            a, b, k = half_w - inset, half_h - inset, cut - inset * .4
            return straight([(-a + k, -b), (a - k, -b), (a, -b + k), (a, b - k), (a - k, b), (-a + k, b), (-a, b - k), (-a, -b + k)]) + " Z"

        label = (f'<path d="{tag(-7)}" fill="{INK}"/><path d="{tag(0)}" fill="{fill}"/><path d="{tag(13)}" fill="none" stroke="{ink}" stroke-width="4"/>'
                 + m.text(0, size * .36, node, size, ink, anchor="middle", weight=700))
        parts.append(f'<g transform="translate({x:.1f} {y:.1f}) rotate({tilt})">{appear(label, .04 + i * .16, scene.animate, effect="mustStamp", dur=.34)}</g>')
    if not scene.wide:
        x, y = spots[-1]
        side = 1 if (n - 1) % 2 == 0 else -1
        length = min(w * .34, 320)
        at = (w * .82 if side > 0 else w * .18), y + tall * .06
        parts.append(m.craft(at, length, -14 if side > 0 else 194, scene.animate, kind=m.kind(scene), delay=.10 + n * .14, fly=w * .30))
    return "".join(parts)


@MUSTARD.annotates("spark_trend")
def leads_contrail(plot: Plot) -> str:
    """The aircraft that drew the line, and a sign that says how far it climbed."""
    left, top, right, bottom = plot.frame
    m = MUSTARD
    trend = [line for line in plot.segments if not line[0][0] == line[1][0]]
    before, end = trend[-1]
    slope = max(-24.0, min(24.0, math.degrees(math.atan2(end[1] - before[1], end[0] - before[0]))))
    length = min(210.0, (plot.canvas[0] - right) * 1.12)
    ux, uy = math.cos(math.radians(slope)), math.sin(math.radians(slope))
    at = end[0] + ux * (length * .5 + 14), end[1] + uy * (length * .5 + 14)
    parts = [m.craft(at, length, slope, plot.animate, kind=m.kind(plot), delay=.12, fly=(right - left) * .9)]
    hull = (at[0] - length * .55, at[1] - length * .34, at[0] + length * .55, at[1] + length * .3)
    avoid = [*plot.taken, hull]
    contrail = [*plot.segments, *(((a[0], a[1] + 32), (b[0], b[1] + 32)) for a, b in trend)]
    if plot.note:
        wide, tall, size = _plate_size(plot.note, 50, (right - left) * .74)
        spot = clear_spot((wide, tall), (left + 26, 10, plot.canvas[0] - 8, bottom - 26), plot.focus, contrail, avoid, reach=90, margin=18)
        edge = spot[3] if spot[3] < plot.focus[1] else spot[1]
        way = 1 if edge == spot[3] else -1
        stem = (max(spot[0] + 30, min(spot[2] - 30, plot.focus[0])), edge)
        ux, uy = heading(stem, plot.focus)
        tip = plot.focus[0] - ux * 26, plot.focus[1] - uy * 26
        others = [box for box in plot.taken if not (box[0] < plot.focus[0] < box[2] and box[1] < plot.focus[1] < box[3])]
        reachable = (plot.focus[1] - edge) * way > 40 and not any(crossing(grow(box, 4), stem, tip) for box in [*others, hull])
        if reachable:
            parts.append(appear(f'<path d="{straight([stem, tip])}" stroke="{INK}" stroke-width="5"/>', .6, plot.animate))
        parts.append(m.plate(spot, plot.note, size, plot.animate, delay=.46))
        avoid.append(spot)
    for i, (share, wide) in enumerate(((.60, .26), (.10, .2))):
        x = left + (right - left) * share
        size = (right - left) * wide
        box = (x - 16, bottom - 30 - size * .44, x + size + 16, bottom - 24)
        if not any(crossing(box, p, q) for p, q in contrail) and not any(overlap(box, other) for other in avoid):
            parts.insert(0, m.cloud(x, box[1], size, plot.animate, color="#F8DDA0", phase=i * 1.7))
    return "".join(parts)


@MUSTARD.annotates("bar_compare")
def tows_banner(plot: Plot) -> str:
    """Below the lanes, a low flypast tows the winner's margin on a banner."""
    bottom = plot.frame[3]
    width, height = plot.canvas
    m = MUSTARD
    room = height - bottom - 84
    if room < 130 or not plot.note:
        return ""
    wide, tall, size = _plate_size(plot.note, 50, width * .60)
    middle = bottom + 84 + room * .48
    length = width * .27
    nose = width * .83
    left = nose - length * .62 - 46 - wide
    wave = 9

    def ripple(y):
        return [(left + wide * i / 12, y + wave * math.sin(i * .95)) for i in range(13)]

    top_edge, low_edge = ripple(middle - tall / 2), ripple(middle + tall / 2)
    cloth = f"{smooth(top_edge)} L {smooth(list(reversed(low_edge)))[2:]} Z"
    lines = two_lines(plot.note, (wide - 44) / (size * m.em))
    first = middle - (len(lines) - 1) * size * .57 + size * .36
    words = "".join(m.text(left + wide / 2, first + i * size * 1.14, line, size, "ink", anchor="middle", weight=700) for i, line in enumerate(lines))
    rope = f'<path d="M{left + wide:.1f} {middle - tall * .3:.1f}L{nose - length * .5:.1f} {middle:.1f}L{left + wide:.1f} {middle + tall * .3:.1f}" fill="none" stroke="{INK}" stroke-width="4"/>'
    tow = (f'{rope}<path d="{cloth}" fill="{CREAM}" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>{words}'
           + m.craft((nose, middle), length, 0, plot.animate, kind=m.kind(plot)))
    if plot.animate:
        tow = f'<g style="--from:{-width:.0f}px;{anim("mustFly", .8, .22)}">{tow}</g>'
    below = middle + tall * .62
    sky = m.cloud(width * .02, below, width * .26, plot.animate, color="#F8DDA0") if below + width * .12 < height else ""
    return sky + tow
