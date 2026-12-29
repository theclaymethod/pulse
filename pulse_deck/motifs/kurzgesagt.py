"""A flat-vector cosmos: glowing planets, layered hills and round birds that react to the data."""
from __future__ import annotations

import math
import random

from .base import Change, Motif, Plot, Point, Stage, anim, appear, drawn
from .draw import monotone, smooth, straight
from .layout import blocked, clear_spot, crossing, intersects, overlap, two_lines

# Light, base and shadow of every flat pigment.
RAMPS = {
    "sun": ("#FFE795", "#FFC24B", "#F5843A"),
    "coral": ("#FFAD94", "#FF6F61", "#C23A6B"),
    "pink": ("#FFB3D9", "#F0609F", "#A12F8D"),
    "teal": ("#A2F2D2", "#35C9A6", "#167F8E"),
    "blue": ("#A3D3FF", "#4E93FF", "#2C53CC"),
    "violet": ("#CDB0FF", "#9364EE", "#5B36B8"),
    "night": ("#5A42AE", "#402B8C", "#2A1A63"),
}
LOOKS = ("stand", "point", "cheer", "drift")
BIRDS = ("blue", "coral", "teal", "sun", "pink", "violet")


class Kurzgesagt(Motif):
    name = "kurzgesagt"
    illustrated = True
    em = 0.6
    options = {"bird": BIRDS, "mood": LOOKS}

    def defs(self) -> str:
        ramps = "".join(
            f"<linearGradient id='kz-{name}' x1='0' y1='0' x2='.35' y2='1'><stop offset='0' stop-color='{light}'/>"
            f"<stop offset='.42' stop-color='{base}'/><stop offset='1' stop-color='{dark}'/></linearGradient>"
            for name, (light, base, dark) in RAMPS.items())
        return (f"<defs>{ramps}<linearGradient id='kz-under' x1='0' y1='0' x2='0' y2='1'><stop offset='0' stop-color='#F0609F' stop-opacity='.95'/>"
                "<stop offset='1' stop-color='#5B36B8' stop-opacity='.55'/></linearGradient></defs>")

    def svg_css(self) -> str:
        c = self.colors
        return f"""<style>

.pulse-kurzgesagt{{overflow:visible}}
.pulse-kurzgesagt text{{font-family:{self.font};font-weight:400}}
.pulse-kurzgesagt .plot{{fill:#ffffff0d;stroke:none;rx:26px}}
.pulse-kurzgesagt .guide{{stroke:#ffffff;stroke-opacity:.13;stroke-width:3;stroke-dasharray:1 15;stroke-linecap:round}}
.pulse-kurzgesagt path[pathLength]{{stroke-width:12;filter:drop-shadow(0 0 13px #ffc24b99)}}
.pulse-kurzgesagt circle[fill="{c['accent']}"]:not([data-pulse-ring]){{fill:{c['ink']};stroke:{c['accent']};stroke-width:6}}
.pulse-kurzgesagt circle[fill="{c['paper']}"]{{r:9px;fill:{c['ink']};stroke:{c['accent']};stroke-width:5}}
.pulse-kurzgesagt .cell{{rx:20px;stroke:{c['paper']};stroke-width:8;stroke-opacity:1}}
.pulse-kurzgesagt [fill="{c['wash']}"]{{rx:18px;stroke:{c['accent']};stroke-width:4}}
</style>{self.defs()}"""

    def cast(self, stage: Stage) -> str:
        return super().cast(stage).replace(">", ">" + self.defs(), 1)

    def trace(self, points) -> str:
        return monotone(points)

    def ribbon(self, points, color, floor, animate=True) -> str:
        """The trend is a range of hills. Every ridge below it repeats the measured one."""
        ridges = []
        for i, opacity in enumerate((.9, .55, .5)):
            shifted = [(x, min(floor, y + i * 46)) for x, y in points]
            body = f"{monotone(shifted)} L {points[-1][0]:.1f} {floor:.1f} L {points[0][0]:.1f} {floor:.1f} Z"
            fill = "url(#kz-under)" if i == 0 else ("#7B3FC4", "#3F2A9B")[i - 1]
            style = f' style="{anim("wipeClip", .6, .06 + i * .05)}"' if animate else ""
            ridges.append(f'<path d="{body}" fill="{fill}" fill-opacity="{opacity}"{style}/>')
        return "".join(ridges)

    def axes(self, left, top, width, height, *, xticks=(), yticks=()) -> str:
        bottom, right = top + height, left + width
        dots = "".join(f'<circle cx="{x:.1f}" cy="{bottom:.1f}" r="7" fill="{RAMPS["violet"][0]}"/>' for x in xticks)
        lines = [[(left, bottom), (right, bottom)]] if yticks else [[(left, top - 8), (left, bottom)]]
        return (f'<path d="{" ".join(map(straight, lines))}" stroke="{RAMPS["violet"][1]}" stroke-width="7" stroke-linecap="round" fill="none"/>'
                f'{dots if yticks else ""}')

    def bar(self, x, y, width, height, fill, attrs="", *, data=False) -> str:
        round_ = min(26.0, width / 2, height / 2)
        box = f'<rect x="{x:.1f}" y="{y:.1f}" width="{width:.1f}" height="{height:.1f}" rx="{round_:.1f}" fill="{fill}"'
        if not data:
            return f"{box}{attrs}/>"
        shine = f'<rect x="{x + 12:.1f}" y="{y + 9:.1f}" width="{max(0, width - 24):.1f}" height="{min(12, height * .2):.1f}" rx="6" fill="#ffffff" fill-opacity=".42"/>'
        shade = (f'<path d="M{x:.1f} {y + height - round_:.1f}Q{x:.1f} {y + height:.1f} {x + round_:.1f} {y + height:.1f}H{x + width - round_:.1f}'
                 f'Q{x + width:.1f} {y + height:.1f} {x + width:.1f} {y + height - round_:.1f}V{y + height * .62:.1f}Q{x + width / 2:.1f} {y + height * .9:.1f} {x:.1f} {y + height * .62:.1f}Z" '
                 'fill="#2A1A63" fill-opacity=".26"/>')
        return f'<g{attrs}>{box}/>{shade}{shine if min(width, height) > 34 else ""}</g>'

    def delta_arrow(self) -> str:
        return ("<svg viewBox='0 0 104 48' width='104' height='48' aria-hidden='true'>"
                "<g data-ambient='1' data-amp-x='4' data-amp-y='0' data-speed='.8'>"
                "<path d='M 8 24 H 88 M 68 7 L 90 24 L 68 41' fill='none' stroke='currentColor' stroke-width='11' "
                "stroke-linecap='round' stroke-linejoin='round'/></g></svg>")

    def pads(self, role, width, height, default):
        left, right, top, bottom = default
        if role == "spark_trend":
            return left, right, 120, bottom
        if role == "bar_compare" and height > width * .72:
            return left, right, top, bottom + round(height * .27)
        return default

    def backdrop(self, width, height, panel, seed=0) -> str:
        """Deep space lit from one corner, with a horizon of hills under the scene."""
        rng = random.Random(f"kurz-sky-{seed}")
        glow = width * (.86 if seed % 2 else .14), height * .30
        halos = "".join(f"<circle cx='{glow[0]:.0f}' cy='{glow[1]:.0f}' r='{width * r:.0f}' fill='{color}' fill-opacity='{alpha}'/>"
                        for r, color, alpha in ((1.02, "#4A2A9E", .30), (.74, "#5B36B8", .26), (.46, "#7440C9", .20)))
        stars = []
        for i in range(74):
            x, y = rng.uniform(0, width), rng.uniform(0, height * .93)
            big = i % 7 == 0 and height > width * 1.2  # They need the clear bands a tall frame leaves above and below the words.
            if big:
                x, y = rng.uniform(.08, .92) * width, rng.choice((rng.uniform(.047, .062), rng.uniform(.872, .905))) * height
            beat = f"animation:kzTwinkle {rng.uniform(1.6, 3.4):.2f}s ease-in-out {-rng.uniform(0, 3):.2f}s infinite;transform-origin:{x:.0f}px {y:.0f}px"
            tint = rng.choice(("#FFF8EC", "#FFE795", "#CDB0FF", "#A3D3FF"))
            faint = .55 if .05 < x / width < .95 else .22  # Far stars at the edges, so nothing bright meets the frame.
            stars.append(f"<path d='{_spark(x, y, rng.uniform(9, 17))}' fill='{tint}' style='{beat}'/>" if big
                         else f"<circle cx='{x:.0f}' cy='{y:.0f}' r='{rng.uniform(1.6, 3.8):.1f}' fill='{tint}' fill-opacity='{faint}' style='{beat}'/>")
        hills = "".join(f"<path d='{_hills(width, height, height * share, rng, tall)}' fill='{color}'/>"
                        for share, tall, color in ((.925, 46, "#2E1C6E"), (.952, 34, "#3D2587"), (.978, 24, "#52309F")))
        return (f"<svg class='backdrop' viewBox='0 0 {width} {height}' aria-hidden='true'>"
                "<linearGradient id='kz-sky' x1='0' y1='0' x2='0' y2='1'><stop offset='0' stop-color='#150C36'/><stop offset='.55' stop-color='#1A1040'/><stop offset='1' stop-color='#2A1762'/></linearGradient>"
                f"<rect width='{width}' height='{height}' fill='url(#kz-sky)'/>{halos}{''.join(stars)}{hills}</svg>")

    # Reusable pieces of the world.

    def planet(self, at: Point, r: float, hue: str, *, kind: str = "craters", glow: bool = True) -> str:
        x, y = at
        light, base, dark = RAMPS[hue]
        halo = "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r * s:.1f}" fill="{base}" fill-opacity="{a}"/>'
                       for s, a in ((1.55, .07), (1.32, .11), (1.13, .18))) if glow else ""
        marks = ""
        if kind == "bands":
            marks = "".join(_band(r, top * r, low * r, color, alpha) for top, low, color, alpha in
                            ((-.62, -.38, light, .8), (-.12, .16, dark, .55), (.34, .5, light, .55), (.68, .84, dark, .6)))
        elif kind == "craters":
            marks = "".join(f'<ellipse cx="{u * r:.1f}" cy="{v * r:.1f}" rx="{s * r:.1f}" ry="{s * r * .8:.1f}" fill="{dark}" fill-opacity=".55"/>'
                            f'<ellipse cx="{u * r + s * r * .12:.1f}" cy="{v * r + s * r * .16:.1f}" rx="{s * r * .8:.1f}" ry="{s * r * .6:.1f}" fill="{light}" fill-opacity=".45"/>'
                            for u, v, s in ((-.42, -.36, .20), (.22, -.62, .11), (.08, .02, .15), (-.52, .30, .12), (.16, .54, .19)))
        ring_back = ring_front = ""
        if kind == "rings":
            marks = _band(r, -.30 * r, -.02 * r, light, .7) + _band(r, .3 * r, .52 * r, dark, .5)
            for part, sweep in (("back", 1), ("front", 0)):
                arcs = "".join(f'<path d="M{-r * s:.1f} 0A{r * s:.1f} {r * s * .27:.1f} 0 0 {sweep} {r * s:.1f} 0" fill="none" stroke="{color}" stroke-width="{r * w:.1f}"/>'
                               for s, w, color in ((1.75, .13, RAMPS["sun"][1]), (1.52, .10, RAMPS["sun"][0])))
                ring_back, ring_front = (arcs, ring_front) if part == "back" else (ring_back, arcs)
        shade = f'<path d="M0 {-r:.1f}A{r:.1f} {r:.1f} 0 0 1 0 {r:.1f}A{r * 1.3:.1f} {r * 1.3:.1f} 0 0 0 0 {-r:.1f}Z" fill="#1A1040" fill-opacity=".34" transform="rotate(38)"/>'
        return (f'{halo}<g transform="translate({x:.1f} {y:.1f})"><g transform="rotate(-16)">{ring_back}<circle r="{r:.1f}" fill="url(#kz-{hue})"/>{marks}</g>{shade}'
                f'<g transform="rotate(-16)">{ring_front}</g></g>')

    def ground(self, w: float, h: float, top: float, reach: float, *, center: float | None = None) -> tuple[str, "callable"]:
        """A small world to stand on, and the height of its surface at any x."""
        middle = w / 2 if center is None else center
        cy = top + reach

        def surface(x):
            return cy - math.sqrt(max(0.0, reach * reach - (x - middle) ** 2))

        low = h + 300  # The world runs on under the progress bar and off the page.

        def cap(depth, fill):
            r = reach - depth
            half = math.sqrt(max(0.0, r * r - (cy - low) ** 2)) if cy > low else r
            return f'<path d="M{middle - half:.1f} {low:.1f}A{r:.1f} {r:.1f} 0 0 1 {middle + half:.1f} {low:.1f}Z" fill="{fill}"/>'

        spots = "".join(f'<ellipse cx="{middle + u * w:.1f}" cy="{surface(middle + u * w) + d:.1f}" rx="{s * w:.1f}" ry="{s * w * .3:.1f}" fill="#4A2FA5" fill-opacity=".7"/>'
                        for u, d, s in ((-.24, 66, .05), (.06, 92, .07), (.27, 58, .035)))
        halo = f'<circle cx="{middle:.1f}" cy="{cy:.1f}" r="{reach + 30:.1f}" fill="#9364EE" fill-opacity=".13"/>'
        # The lit rim dims into the body before the page edge, as a horizon does.
        rim = (f'<linearGradient id="kz-rim" gradientUnits="userSpaceOnUse" x1="-24" y1="0" x2="{w + 24:.0f}" y2="0">'
               + "".join(f'<stop offset="{at}" stop-color="{color}"/>' for at, color in ((0, "#6B49C9"), (.15, RAMPS["teal"][1]), (.85, RAMPS["teal"][1]), (1, "#6B49C9")))
               + "</linearGradient>")
        return f'{halo}{rim}{cap(0, "url(#kz-rim)")}{cap(13, "#7A52DB")}{cap(44, "#6240C4")}{spots}', surface

    def tree(self, x: float, y: float, size: float, hue: str = "teal") -> str:
        light, base, dark = RAMPS[hue]
        return (f'<path d="M{x:.1f} {y + 4:.1f}V{y - size * .5:.1f}" stroke="#2A1A63" stroke-width="{size * .1:.1f}" stroke-linecap="round"/>'
                f'<ellipse cx="{x:.1f}" cy="{y - size * .72:.1f}" rx="{size * .27:.1f}" ry="{size * .36:.1f}" fill="{base}"/>'
                f'<path d="M{x:.1f} {y - size * 1.08:.1f}A{size * .27:.1f} {size * .36:.1f} 0 0 1 {x:.1f} {y - size * .36:.1f}Z" fill="{dark}" fill-opacity=".75"/>'
                f'<ellipse cx="{x - size * .1:.1f}" cy="{y - size * .84:.1f}" rx="{size * .06:.1f}" ry="{size * .1:.1f}" fill="{light}" fill-opacity=".9"/>')

    def bird(self, at: Point, size: float, animate: bool, *, hue: str = "blue", mood: str = "stand", facing: int = 1,
             aim: Point | None = None, helmet: bool = False, delay: float = 0.0, extra: str = "") -> str:
        """A round bird on two thin legs. `at` is where its feet touch down."""
        x, y = at
        light, base, dark = RAMPS[hue]
        seed = random.Random(f"{hue}{round(x)}")
        local = 0.0
        look = (3.5, 0.0)
        if aim:
            dx, dy = (aim[0] - x) * facing, aim[1] - (y - size * .6)
            length = math.hypot(dx, dy) or 1
            look = dx / length * 5, dy / length * 5
            local = math.degrees(math.atan2(dy, dx))
        rest = f'<path d="M-16 -64C6 -62 9 -38 -7 -24C-23 -29 -28 -52 -16 -64Z" fill="{dark}"/>'

        def wing(pivot, angle, fill):
            return (f'<g transform="translate({pivot[0]} {pivot[1]}) rotate({angle:.1f})"><path d="M0 -9C18 -15 40 -13 55 -1C49 1 46 3 45 5C39 5 37 8 34 9C28 9 25 12 20 11C10 12 2 10 0 9Z" fill="{fill}"/></g>')

        back = front = ""
        if mood == "point":
            back, front = wing((31, -44), max(-58.0, min(24.0, local)) if aim else -28, dark), rest
        elif mood in ("cheer", "drift"):
            lift = (-58, -122) if mood == "cheer" else (-16, -160)
            flap = ' style="animation:kzFlap .42s ease-in-out infinite alternate;transform-origin:0px -52px"' if animate else ""
            back, front = f"<g{flap}>{wing((26, -56), lift[0], dark)}{wing((-26, -56), lift[1], dark)}</g>", ""
        else:
            front = rest
        blink = f' style="animation:kzBlink 3.1s linear {-seed.uniform(.4, 2.2):.2f}s infinite;transform-origin:0px -72px"' if animate else ""
        eyes = "".join(f'<circle cx="{ex}" cy="-72" r="{er}" fill="#FFF8EC"/><circle cx="{ex + look[0]:.1f}" cy="{-72 + look[1]:.1f}" r="{er * .52:.1f}" fill="#1B1142"/>'
                       f'<circle cx="{ex + look[0] + 1.6:.1f}" cy="{-74 + look[1]:.1f}" r="1.7" fill="#ffffff"/>' for ex, er in ((9, 10), (29, 8.5)))
        egg = "M0 -98C27 -98 39 -73 39 -50C39 -25 22 -11 0 -11C-22 -11 -39 -25 -39 -50C-39 -73 -27 -98 0 -98Z"
        legs = "" if mood == "drift" else ('<path d="M-11 -15V-1M-19 -1H-4M12 -15V-1M4 -1H20" stroke="#F5843A" stroke-width="4.6" stroke-linecap="round" fill="none"/>')
        glass = ('<circle cx="6" cy="-66" r="50" fill="#A3D3FF" fill-opacity=".11" stroke="#FFF8EC" stroke-width="4.5"/>'
                 '<path d="M-26 -88Q-16 -104 4 -106" stroke="#ffffff" stroke-width="6" stroke-linecap="round" fill="none"/>') if helmet else ""
        body = (f'<path d="M-30 -38L-64 -56L-57 -40L-66 -28L-26 -20Z" fill="{dark}"/>{legs}{back}'
                f'<path d="M-6 -95Q-14 -112 -2 -121Q0 -110 5 -108Q9 -116 18 -114Q12 -104 10 -94Z" fill="{dark}"/>'
                f'<path d="{egg}" fill="{base}"/><path d="M0 -98C-27 -98 -39 -73 -39 -50C-39 -25 -22 -11 0 -11C-16 -18 -27 -33 -27 -54C-27 -76 -16 -93 0 -98Z" fill="{dark}" fill-opacity=".7"/>'
                f'<ellipse cx="10" cy="-33" rx="21" ry="18" fill="{light}"/>'
                f'<g{blink}>{eyes}</g><path d="M14 -62L46 -56Q32 -44 17 -48Q11 -54 14 -62Z" fill="#FFC24B"/><path d="M15 -53L46 -56Q32 -44 17 -48Z" fill="#F5843A"/>{front}{glass}{extra}')
        idle = ""
        if animate:
            tempo, phase = (2.4, "kzDrift") if mood == "drift" else (.62 if mood == "cheer" else 1.1, "kzHop" if mood == "cheer" else "kzBreathe")
            idle = f' style="animation:{phase} {tempo}s ease-in-out {-seed.uniform(0, 1):.2f}s infinite alternate"'
        scale = size / 100
        return appear(f'<g transform="translate({x:.1f} {y:.1f}) scale({scale * facing:.3f} {scale:.3f})"><g{idle}>{body}</g></g>',
                      delay, animate, effect="kzPop", dur=.42, origin=at)

    def rocket(self, size: float) -> str:
        """A small rocket flying along +x, centered on the origin."""
        s = size / 100
        return (f'<g transform="scale({s:.3f})"><g style="animation:kzFlame .16s linear infinite alternate;transform-origin:-40px 0px"><path d="M-40 -13Q-92 0 -40 13Z" fill="#FF6F61"/><path d="M-40 -8Q-70 0 -40 8Z" fill="#FFE795"/></g>'
                '<path d="M-22 -17L-50 -36L-42 -10ZM-22 17L-50 36L-42 10Z" fill="#F0609F"/>'
                '<path d="M-42 -17Q14 -31 54 0Q14 31 -42 17Z" fill="#FFF8EC"/><path d="M-42 17Q14 31 54 0Q10 14 -42 6Z" fill="#CDB0FF"/>'
                '<path d="M24 -18Q42 -10 54 0Q42 10 24 18Q32 0 24 -18Z" fill="#FF6F61"/><circle cx="2" cy="0" r="10" fill="#2C53CC"/><circle cx="2" cy="0" r="6.5" fill="#A3D3FF"/></g>')

    def orbiting(self, drawing: str, at: Point, rx: float, ry: float, seconds: float, start: float, animate: bool) -> str:
        """Carry a drawing around an ellipse. Still pictures rest at its starting angle."""
        if not animate:
            angle = math.radians(start * 360)
            return f'<g transform="translate({at[0] + rx * math.cos(angle):.1f} {at[1] + ry * math.sin(angle):.1f})">{drawing}</g>'
        return (f'<g transform="translate({at[0]:.1f} {at[1]:.1f})"><g style="--rx:{rx:.1f}px;--ry:{ry:.1f}px;animation:kzOrbit {seconds}s linear {-seconds * start:.2f}s infinite;'
                f'transform:translate(calc(var(--rx)*cos(var(--kz-turn))),calc(var(--ry)*sin(var(--kz-turn))))">{drawing}</g></g>')

    def bubble(self, box, note: str, size: float, tip: Point, animate: bool, *, delay: float = .4) -> str:
        """What a bird has to say, with a tail toward its beak."""
        left, top, right, bottom = box
        x = max(left + 48, min(right - 48, tip[0]))
        y = bottom if tip[1] > bottom else top
        way = 1 if tip[1] > bottom else -1
        lines = two_lines(note, (right - left - 48) / (size * self.em))
        first = (top + bottom) / 2 - (len(lines) - 1) * size * .58 + size * .35
        words = "".join(self.text((left + right) / 2, first + i * size * 1.16, line, size, "paper", anchor="middle") for i, line in enumerate(lines))
        lean = max(-44.0, min(44.0, (tip[0] - x) * .5))
        tail = f'M{x - 22:.1f} {y - way * 3:.1f}L{x + lean + 4:.1f} {y + way * min(38, abs(tip[1] - y) * .7):.1f}L{x + 22:.1f} {y - way * 3:.1f}Z'
        return appear(f'<g><rect x="{left:.1f}" y="{top + 8:.1f}" width="{right - left:.1f}" height="{bottom - top:.1f}" rx="30" fill="#0F0829" fill-opacity=".35"/></g>'
                      f'<path d="{tail}" fill="#FFF8EC"/><rect x="{left:.1f}" y="{top:.1f}" width="{right - left:.1f}" height="{bottom - top:.1f}" rx="30" fill="#FFF8EC"/>{words}',
                      delay, animate, effect="kzPop", dur=.4, origin=(x, y))

    def tuned(self, scene, hue: str, mood: str) -> dict:
        return {"hue": scene.tune.get("bird", hue), "mood": scene.tune.get("mood", mood)}


def _spark(x: float, y: float, r: float) -> str:
    waist = r * .16
    return (f"M{x:.1f} {y - r:.1f}Q{x + waist:.1f} {y - waist:.1f} {x + r:.1f} {y:.1f}Q{x + waist:.1f} {y + waist:.1f} {x:.1f} {y + r:.1f}"
            f"Q{x - waist:.1f} {y + waist:.1f} {x - r:.1f} {y:.1f}Q{x - waist:.1f} {y - waist:.1f} {x:.1f} {y - r:.1f}Z")


def _hills(width, height, level, rng, tall) -> str:
    points = [(width * i / 6, level + rng.uniform(-tall, tall) * .5) for i in range(7)]
    return f"{smooth(points)} L {width} {height} L 0 {height} Z"


def _band(r, top, low, color, alpha) -> str:
    a, b = math.sqrt(r * r - top * top), math.sqrt(r * r - low * low)
    sag = r * .1
    return (f'<path d="M{-a:.1f} {top:.1f}Q0 {top + sag:.1f} {a:.1f} {top:.1f}A{r:.1f} {r:.1f} 0 0 1 {b:.1f} {low:.1f}Q0 {low + sag:.1f} {-b:.1f} {low:.1f}'
            f'A{r:.1f} {r:.1f} 0 0 1 {-a:.1f} {top:.1f}Z" fill="{color}" fill-opacity="{alpha}"/>')


def _bubble_size(note: str, size: float, widest: float) -> tuple[float, float, float]:
    """Width, height and type size of a speech bubble no wider than `widest`."""
    em = Kurzgesagt.em
    size = min(size, (widest - 60) / (max(map(len, two_lines(note, (widest - 60) / (size * em)))) * em))
    lines = two_lines(note, (widest - 60) / (size * em))
    return max(map(len, lines)) * size * em + 60, len(lines) * size * 1.16 + 34, size


KURZGESAGT = Kurzgesagt()


@KURZGESAGT.stage("hook", share=.62)
def wonders(scene: Stage) -> str:
    """A bird on a small world points its telescope at the question."""
    w, h = scene.width, scene.height
    k = KURZGESAGT
    tall = min(h * .40, w * .34)
    world, surface = k.ground(w, h, h * .74, w * .92)
    big = w * .77, h * .21
    r = min(w * .13, h * .165)
    eye = w * .30
    stand = eye + tall * .70, surface(eye + tall * .70)
    pivot = stand[0], stand[1] - tall * .64
    angle = math.degrees(math.atan2(big[1] - pivot[1], big[0] - pivot[0]))
    s = tall / 118
    scope = (f'<path d="M{pivot[0]:.1f} {pivot[1]:.1f}L{stand[0] - tall * .2:.1f} {stand[1]:.1f}M{pivot[0]:.1f} {pivot[1]:.1f}L{stand[0] + tall * .2:.1f} {stand[1]:.1f}M{pivot[0]:.1f} {pivot[1]:.1f}V{stand[1] - 4:.1f}" stroke="#2A1A63" stroke-width="{6 * s:.1f}" stroke-linecap="round"/>'
             f'<g transform="translate({pivot[0]:.1f} {pivot[1]:.1f}) rotate({angle:.1f}) scale({s:.3f})"><path d="M-34 -7H6V7H-34Z" fill="#C23A6B"/><path d="M-40 -9H-32V9H-40Z" fill="#FFE795"/>'
             '<path d="M2 -11H52V11H2Z" fill="#FF6F61"/><path d="M2 3H52V11H2Z" fill="#C23A6B"/><path d="M50 -15H62V15H50Z" fill="#FFC24B"/><circle r="6" fill="#FFF8EC"/></g>')
    beam = f'<path d="M{pivot[0] + tall * .5:.1f} {pivot[1] - tall * .34:.1f}L{big[0] - r * .9:.1f} {big[1] + r * .1:.1f}L{big[0] + r * .3:.1f} {big[1] + r * 1.0:.1f}Z" fill="#FFE795" fill-opacity=".14"/>'
    moon = k.orbiting(f'<circle r="{r * .2:.1f}" fill="#FFF8EC"/><circle cx="{r * .05:.1f}" cy="{r * .04:.1f}" r="{r * .07:.1f}" fill="#CDB0FF"/>', big, r * 1.95, r * .62, 5.2, .12, scene.animate)
    small = w * .83
    return (world + k.tree(w * .07, surface(w * .07) + 4, tall * .62, "pink") + k.tree(w * .15, surface(w * .15) + 4, tall * .42)
            + k.tree(w * .95, surface(w * .95) + 4, tall * .5, "pink")
            + beam + appear(k.planet(big, r, "coral", kind="rings"), .04, scene.animate, effect="kzPop", dur=.5, origin=big) + moon + scope
            + k.bird((eye, surface(eye) + 3), tall, scene.animate, aim=big, delay=.08, **k.tuned(scene, "blue", "stand"))
            + k.bird((small, surface(small) + 3), tall * .56, scene.animate, hue="sun", mood="cheer", facing=-1, aim=big, delay=.2))


@KURZGESAGT.stage("callout", share=.58)
def orbits_sun(scene: Stage) -> str:
    """The number is the sun. Everything else goes around it."""
    w, h = scene.width, scene.height
    k = KURZGESAGT
    at = w * .5, h * .5
    r = min(h * .23, w * .17)
    beats = "".join(
        f'<circle cx="{at[0]:.1f}" cy="{at[1]:.1f}" r="{r * s:.1f}" fill="#FFC24B" fill-opacity="{a}"'
        + (f' style="animation:kzGlow 1.5s ease-in-out {-i * .3:.1f}s infinite alternate;transform-origin:{at[0]:.1f}px {at[1]:.1f}px"' if scene.animate else "") + "/>"
        for i, (s, a) in enumerate(((2.0, .08), (1.62, .12), (1.3, .20))))
    paths = "".join(f'<ellipse cx="{at[0]:.1f}" cy="{at[1]:.1f}" rx="{w * a:.1f}" ry="{h * b:.1f}" fill="none" stroke="#CDB0FF" stroke-opacity=".5" stroke-width="3.5" stroke-dasharray="1 13" stroke-linecap="round"/>'
                    for a, b in ((.29, .32), (.42, .44)))
    glint = f'<path d="M{at[0] - r * .55:.1f} {at[1] - r * .42:.1f}Q{at[0] - r * .3:.1f} {at[1] - r * .76:.1f} {at[0] + r * .1:.1f} {at[1] - r * .74:.1f}" stroke="#FFF8EC" stroke-width="{r * .09:.1f}" stroke-linecap="round" fill="none"/>'
    sun = f'<circle cx="{at[0]:.1f}" cy="{at[1]:.1f}" r="{r:.1f}" fill="url(#kz-sun)"/>{glint}'
    movers = (k.orbiting(k.planet((0, 0), r * .30, "teal", glow=False), at, w * .29, h * .32, 6.4, .58, scene.animate)
              + k.orbiting(k.planet((0, 0), r * .42, "coral", kind="bands", glow=False), at, w * .42, h * .44, 11, .92, scene.animate)
              + k.orbiting(k.planet((0, 0), r * .2, "violet", glow=False), at, w * .42, h * .44, 11, .34, scene.animate))
    return (beats + paths + appear(sun, .02, scene.animate, effect="kzPop", dur=.5, origin=at) + movers
            + k.bird((w * .15, h * .96), min(190.0, h * .38), scene.animate, helmet=True, aim=at, delay=.16, **k.tuned(scene, "pink", "drift")))


@KURZGESAGT.stage("flag", share=.62)
def faces_unknown(scene: Stage) -> str:
    """A caveat is a black hole: we can see its edge and nothing past it."""
    w, h = scene.width, scene.height
    k = KURZGESAGT
    at = w * .63, h * .46
    r = min(w * .15, h * .22)

    def disk(front: bool) -> str:
        rings = []
        for i, (s, width, color, alpha) in enumerate(((2.5, .30, "#A12F8D", .75), (2.15, .30, "#F0609F", .9), (1.82, .26, "#F5843A", 1), (1.54, .2, "#FFE795", 1))):
            rx, ry = r * s, r * s * .27
            arc = f'M{-rx:.1f} 0A{rx:.1f} {ry:.1f} 0 0 {0 if front else 1} {rx:.1f} 0'
            rings.append(f'<path d="{arc}" fill="none" stroke="{color}" stroke-opacity="{alpha}" stroke-width="{r * width:.1f}"/>')
        return "".join(rings)

    halo = "".join(f'<circle r="{r * s:.1f}" fill="{color}" fill-opacity="{a}"/>' for s, color, a in ((2.1, "#F0609F", .10), (1.66, "#F0609F", .16), (1.36, "#FFC24B", .30)))
    halo += f'<circle r="{r * 1.17:.1f}" fill="#FFE795"/>'
    dust = "".join(k.orbiting(f'<circle r="{size}" fill="{color}"/>', (0, 0), r * s, r * s * .27, turn, start, scene.animate)
                   for s, size, color, turn, start in ((2.5, 8, "#FFE795", 3.4, .08), (2.15, 6, "#FFF8EC", 2.6, .46), (2.7, 10, "#FFB3D9", 4.2, .7), (1.9, 6, "#FFF8EC", 2.2, .9)))
    hole = (f'<g transform="translate({at[0]:.1f} {at[1]:.1f}) rotate(-14)">{halo}{disk(False)}<circle r="{r:.1f}" fill="#0B0620"/>{disk(True)}{dust}</g>')
    tall = min(h * .34, w * .27)
    world, surface = k.ground(w, h, h * .86, w * .9, center=w * .3)
    x = w * .17
    note = scene.tune.get("note")
    said = ""
    if note:
        wide, high, size = _bubble_size(note, 42, w * .6)
        said = k.bubble((w * .32, h * .97 - high, w * .32 + wide, h * .97), note, size, (x + tall * .5, h * .97 - high - 8), scene.animate)
    return (appear(hole, .02, scene.animate, effect="kzPop", dur=.55, origin=at) + world
            + k.bird((x, surface(x) + 3), tall, scene.animate, helmet=True, aim=at, delay=.12, **k.tuned(scene, "teal", "stand")) + said)


@KURZGESAGT.stage("delta", share=.58)
def compares_towers(scene: Stage) -> str:
    """Two glowing towers cut to scale from zero, with a bird on each roof."""
    change = Change.read(scene.card)
    if not change or min(change.before, change.after) < 0 or not max(change.before, change.after):
        return ""
    w, h = scene.width, scene.height
    k = KURZGESAGT
    ground = h - 74
    tall = min(150.0, h * .22)
    room = ground - tall * 1.52
    scale = room / max(change.before, change.after)
    width = min(210.0, w * .23)
    grew = change.after >= change.before
    lefts = (w * .10, w * .52)
    tops = [ground - max(10.0, value * scale) for value in (change.before, change.after)]
    parts = [f'<ellipse cx="{w / 2:.1f}" cy="{ground + 6:.1f}" rx="{w * .5:.1f}" ry="20" fill="#9364EE" fill-opacity=".35"/>',
             f'<path d="M{w * .02:.1f} {ground:.1f}H{w * .98:.1f}" stroke="{RAMPS["teal"][1]}" stroke-width="9" stroke-linecap="round"/>']
    for i, (label, hue) in enumerate(((change.before_text, "violet"), (change.after_text, "sun"))):
        left, top = lefts[i], tops[i]
        light, base, dark = RAMPS[hue]
        body = [f'<rect x="{left - 16:.1f}" y="{top + 12:.1f}" width="{width + 32:.1f}" height="{ground - top - 12:.1f}" rx="26" fill="{base}" fill-opacity=".16"/>',
                f'<path d="M{left:.1f} {ground:.1f}V{top + 18:.1f}Q{left:.1f} {top:.1f} {left + 18:.1f} {top:.1f}H{left + width - 18:.1f}Q{left + width:.1f} {top:.1f} {left + width:.1f} {top + 18:.1f}V{ground:.1f}Z" fill="url(#kz-{hue})"/>',
                f'<path d="M{left + width * .7:.1f} {top:.1f}H{left + width - 18:.1f}Q{left + width:.1f} {top:.1f} {left + width:.1f} {top + 18:.1f}V{ground:.1f}H{left + width * .7:.1f}Z" fill="{dark}" fill-opacity=".55"/>']
        rows = int((ground - top - 56) / 52)
        for row, column in ((r, c) for r in range(rows) for c in range(3)):
            lit = (row * 7 + column * 3 + i) % 4
            body.append(f'<rect x="{left + width * (.12 + column * .29):.1f}" y="{top + 34 + row * 52:.1f}" width="{width * .18:.1f}" height="28" rx="9" '
                        f'fill="{light if lit else "#2A1A63"}" fill-opacity="{.95 if lit else .5}"/>')
        rise = f' style="transform-origin:{left:.1f}px {ground:.1f}px;animation:kzGrow .62s cubic-bezier(.3,.7,.3,1) {.06 + i * .12:.2f}s both"' if scene.animate else ""
        parts.append(f"<g{rise}>{''.join(body)}</g>")
        parts.append(k.text(left + width / 2, ground + 56, label, 42, "grey" if i == 0 else "ink", span=w * .38, anchor="middle", cls="val"))
        happy = (i == 1) == grew
        parts.append(k.bird((left + width / 2, top + 3), tall, scene.animate, delay=.34 + i * .1, facing=1 if i == 0 else -1,
                            aim=(lefts[1 - i] + width / 2, tops[1 - i] - tall * .6),
                            **(k.tuned(scene, "coral", "cheer") if happy else {"hue": "teal", "mood": "stand"})))
    note = scene.tune.get("note", change.difference)
    if change.before != change.after:
        c = RAMPS["pink"][0]
        high, low = min(tops), max(tops)
        x = lefts[0] + width / 2 if grew else lefts[1] + width / 2
        x = lefts[1] + width + 44 if grew else lefts[0] - 34
        side = 1 if grew else -1
        near = lefts[1] + width if grew else lefts[0]
        dashes = f'<path d="M{(lefts[0] + width if grew else lefts[1]):.1f} {low:.1f}H{x + side * 16:.1f}M{near:.1f} {high:.1f}H{x + side * 16:.1f}" stroke="{c}" stroke-width="5" stroke-dasharray="1 13" stroke-linecap="round"/>'
        size = min(64.0, (w - x - 26 if grew else w * .3) / (max(1, len(note.split()[0])) * k.em))
        parts.append(appear(dashes, .42, scene.animate))
        parts.append(drawn(f"M{x:.1f} {low:.1f}V{high:.1f}", c, 9, scene.animate, delay=.46, dur=.3))
        words = note.split() if grew else [note]
        base_line = (high + low) / 2 - (len(words) - 1) * size * .55 + size * .35
        for i, word in enumerate(words):
            parts.append(appear(k.text(x + 26 if grew else w * .5, base_line + i * size * 1.1, word, size, c, anchor="start" if grew else "middle", cls="val"), .5, scene.animate))
    return "".join(parts)


@KURZGESAGT.stage("stamp", share=.9, owns_content=True)
def celebrates(scene: Stage) -> str:
    """Every finished item is a planet reached. The birds are delighted."""
    items = scene.card.get("items", [])
    w, h = scene.width, scene.height
    k = KURZGESAGT
    party = 0.0 if scene.wide else min(330.0, h * .32)
    row = min(230.0 if scene.wide else 170.0, (h - party - 40) / max(1, len(items)))
    tall = row * .8
    hues = ("coral", "teal", "violet", "pink", "blue", "sun")
    parts = []
    for i, item in enumerate(items):
        y = 24 + row * i
        live = item["state"] == "LIVE"
        middle = y + tall / 2
        r = tall * .36
        spot = 14 + tall * .5, middle
        state_w = len(item["state"]) * tall * .3 * k.em
        size = min(tall * .42, (w - tall * 1.3 - state_w - 70) / (len(item["text"]) * k.em))
        tick = straight([(spot[0] - r * .46, middle + r * .02), (spot[0] - r * .1, middle + r * .38), (spot[0] + r * .5, middle - r * .36)])
        panel = (f'<rect x="0" y="{y + 9:.1f}" width="{w:.1f}" height="{tall:.1f}" rx="{tall / 2:.1f}" fill="#0F0829" fill-opacity=".4"/>'
                 f'<rect x="0" y="{y:.1f}" width="{w:.1f}" height="{tall:.1f}" rx="{tall / 2:.1f}" fill="{"#5B36B8" if live else "#38237E"}"/>'
                 + k.planet(spot, r, "sun" if live else hues[i % 5], kind="", glow=False)
                 + k.text(tall * 1.12, middle + size * .35, item["text"], size)
                 + k.text(w - tall * .36, middle + tall * .11, item["state"], tall * .3, "accent_dark" if live else "ok", anchor="end"))
        parts.append(appear(panel, .05 + i * .11, scene.animate, effect="kzSlide", dur=.46))
        parts.append(drawn(tick, "#FFF8EC", r * .24, scene.animate, delay=.3 + i * .11, dur=.18))
    if party:
        world, surface = k.ground(w, h, h - party * .34, w * .95)
        rng = random.Random("confetti")
        for i in range(34):
            x, y = rng.uniform(0, w), h - party + rng.uniform(-10, party * .6)
            fall = f"animation:kzConfetti {rng.uniform(1.3, 2.4):.2f}s linear {-rng.uniform(0, 2):.2f}s infinite;" if scene.animate else ""
            parts.append(f'<g style="{fall}"><rect x="{x:.1f}" y="{y:.1f}" width="12" height="20" rx="4" fill="{RAMPS[rng.choice(hues)][i % 2]}" transform="rotate({rng.uniform(0, 180):.0f} {x:.1f} {y:.1f})"/></g>')
        parts.append(world)
        flock = ((.18, .50, "coral", 1), (.38, .62, "blue", 1), (.62, .56, "sun", -1), (.83, .47, "pink", -1))
        for i, (share, size, hue, facing) in enumerate(flock):
            tuned = k.tuned(scene, hue, "cheer") if i == 1 else {"hue": hue, "mood": "cheer"}
            parts.append(k.bird((w * share, surface(w * share) + 3), party * size, scene.animate, facing=facing, delay=.12 + i * .08, **tuned))
    return "".join(parts)


@KURZGESAGT.stage("flow", share=.9, owns_content=True)
def tours_planets(scene: Stage) -> str:
    """Each step is a planet and a rocket makes the trip."""
    nodes = scene.card["nodes"]
    w, h = scene.width, scene.height
    k = KURZGESAGT
    n = len(nodes)
    hues = ("violet", "teal", "coral", "pink", "blue")
    kinds = ("craters", "bands", "craters", "bands", "craters")
    if scene.wide:
        slot = w / n
        r = min(slot * .24, h * .22)
        spots = [(slot * (i + .5), h * (.36 if i % 2 else .52)) for i in range(n)]
    else:
        slot = h / n
        r = min(w * .185, slot * .33)
        spots = [(w * (.76 if i % 2 else .24), slot * (i + .5)) for i in range(n)]
    curve: list[Point] = []
    for (ax, ay), (bx, by) in zip(spots, spots[1:]):
        for step in range(0, 13):
            t = step / 12
            ease = t * t * (3 - 2 * t)
            curve.append((ax + (bx - ax) * (t if scene.wide else ease), ay + (by - ay) * (ease if scene.wide else t)))
    route = smooth(curve)
    parts = [f'<path d="{route}" fill="none" stroke="#CDB0FF" stroke-opacity=".75" stroke-width="6" stroke-dasharray="1 17" stroke-linecap="round"/>']
    for i, (node, at) in enumerate(zip(nodes, spots)):
        last = i == n - 1
        size = r * (1.16 if last else 1)
        parts.append(appear(k.planet(at, size, "sun" if last else hues[i % 5], kind="rings" if last else kinds[i % 5]), .05 + i * .13, scene.animate, effect="kzPop", dur=.48, origin=at))
        fit = min(86.0, (slot * .9 if scene.wide else w * .46) / (len(node) * k.em))
        if scene.wide:
            label = k.text(at[0], at[1] + size + fit * 1.5, node, fit, anchor="middle")
        else:
            side = -1 if i % 2 else 1
            label = k.text(at[0] + side * (size * (1.95 if last else 1.42)), at[1] + fit * .35, node, fit, "accent_dark" if last else "ink", anchor="start" if side > 0 else "end")
        parts.append(appear(label, .12 + i * .13, scene.animate, effect="rise", dur=.3))
    if len(curve) > 2:
        craft = k.rocket(r * 1.1)
        arrive = 100 * (1 - .47 / max(1, n - 1))
        if scene.animate:
            seconds = max(.9, scene.seconds * .72)
            craft = f"<g style=\"offset-path:path('{route}');offset-rotate:auto;--to:{arrive:.0f}%;animation:kzTravel {seconds:.2f}s cubic-bezier(.5,.1,.3,1) .2s both\">{craft}</g>"
        else:
            (ax, ay), (bx, by) = curve[len(curve) // 2 - 1], curve[len(curve) // 2]
            craft = f'<g transform="translate({bx:.1f} {by:.1f}) rotate({math.degrees(math.atan2(by - ay, bx - ax)):.1f})">{craft}</g>'
        parts.append(craft)
    if not scene.wide:
        at = spots[-1]
        side = 1 if (n - 1) % 2 == 0 else -1
        parts.append(k.bird((at[0], at[1] - r * 1.12), r * .95, scene.animate, aim=(w / 2, 0), facing=side, delay=.4, **k.tuned(scene, "blue", "cheer")))
    return "".join(parts)


def _perch(plot: Plot) -> tuple[Point, float, int] | None:
    """The biggest bird that can stand on the axis without touching the line or a label."""
    left, top, right, bottom = plot.frame
    best, best_score = None, 0.0
    for size in range(round(min(220, (bottom - top) * .42)), 89, -20):
        half = size * .62
        for x in range(round(left + half + 10), round(right - half), 16):
            box = x - half, bottom - size * 1.24, x + half, bottom
            if any(crossing(box, p, q) > 0 for p, q in plot.segments[:-1]) or any(overlap(box, other) > 0 for other in plot.taken):
                continue
            score = size * 2.2 - abs(plot.focus[0] - x)
            if score > best_score:
                best, best_score = ((x, bottom - 3), size, 1 if plot.focus[0] >= x else -1), score
    return best


@KURZGESAGT.annotates("spark_trend")
def climbs(plot: Plot) -> str:
    """A bird under the ridge points at the reading and says how far it moved."""
    left, top, right, bottom = plot.frame
    k = KURZGESAGT
    parts, avoid, speaker = [], list(plot.taken), None
    if perch := _perch(plot):
        at, size, facing = perch
        speaker = at[0] + facing * size * .2, at[1] - size * 1.1
        parts.append(k.bird(at, size, plot.animate, facing=facing, aim=plot.focus, delay=.24, **k.tuned(plot, "blue", "point")))
        avoid.append((at[0] - size * .8, at[1] - size * 1.24, at[0] + size * .8, at[1]))
    if plot.note:
        near = speaker or plot.focus
        room = (left + 24, 14, right, bottom - 24)
        for largest, widest in ((46, .62), (42, .42), (36, .36)):
            wide, high, size = _bubble_size(plot.note, largest, (right - left) * widest)
            spot = clear_spot((wide, high), room, near, plot.segments, avoid, reach=46, margin=14)
            if not blocked(spot, plot.segments, avoid):
                break
        middle = (spot[0] + spot[2]) / 2, (spot[1] + spot[3]) / 2
        if speaker and any(intersects(middle, speaker, p, q) for p, q in plot.segments):
            # The bubble only fits across the line from the bird, so it hangs from the reading instead.
            near = plot.focus
        parts.append(k.bubble(spot, plot.note, size, near, plot.animate, delay=.5))
    return "".join(parts)


@KURZGESAGT.annotates("bar_compare")
def reports_margin(plot: Plot) -> str:
    """Below the bars, one bird reads the lead out to another."""
    bottom = plot.frame[3]
    width, height = plot.canvas
    k = KURZGESAGT
    room = height - bottom - 74
    if room < 150 or not plot.note:
        return ""
    world, surface = k.ground(width, height, height - room * .24, width * 1.3)
    tall = min(210.0, room * .78)
    at = width * .80, surface(width * .80) + 3
    wide, high, size = _bubble_size(plot.note, 50, width * .56)
    middle = max(bottom + 82 + high / 2, at[1] - tall * .74)
    box = (width * .06, middle - high / 2, width * .06 + wide, middle + high / 2)
    tail = f'<path d="M{box[2] - 6:.1f} {middle - 20:.1f}L{min(box[2] + 58, at[0] - tall * .56):.1f} {middle + 6:.1f}L{box[2] - 6:.1f} {middle + 22:.1f}Z" fill="#FFF8EC"/>'
    lines = two_lines(plot.note, (wide - 48) / (size * k.em))
    first = middle - (len(lines) - 1) * size * .58 + size * .35
    words = "".join(k.text((box[0] + box[2]) / 2, first + i * size * 1.16, line, size, "paper", anchor="middle") for i, line in enumerate(lines))
    said = f'<rect x="{box[0]:.1f}" y="{box[1]:.1f}" width="{wide:.1f}" height="{high:.1f}" rx="30" fill="#FFF8EC"/>{tail}{words}'
    return (world + k.tree(width * .95, surface(width * .95) + 4, tall * .5, "pink")
            + k.bird(at, tall, plot.animate, facing=-1, aim=(width * .3, middle), delay=.16, **k.tuned(plot, "coral", "point"))
            + appear(said, .4, plot.animate, effect="kzPop", dur=.4, origin=(box[2], middle)))
