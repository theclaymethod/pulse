"""A hundred seconds of code: a flame on a black editor, a burning clock and real syntax colors."""
from __future__ import annotations

import math
import re

from .base import Change, Motif, Plot, Stage, anim, appear
from .draw import heading, straight
from .layout import grow, overlap

INK, PANEL, COMMENT = "#F7F8FA", "#16181F", "#7FAE6E"
KEYWORD, NAME, NUMBER, STRING, PLAIN_CODE = "#D2A8FF", "#79C0FF", "#FFB454", "#A5D6A7", "#D5DAE3"
RED, GREEN = "#FF7B72", "#7EE787"
FIRE = ("#FF3D2E", "#FF7A1A", "#FFC83D")
CODE_EM = .6

# One flame, three temperatures. Each stands on the origin, about 280 units tall. The style sheet
# holds the shape each one licks toward, point for point.
FLAME = (
    ("M0 0C-64 0 -102 -40 -102 -96C-102 -142 -74 -166 -62 -206C-50 -190 -42 -180 -30 -172C-34 -216 -8 -256 42 -282C34 -240 54 -214 74 -186C94 -158 102 -130 102 -96C102 -40 64 0 0 0Z", "url(#fs-outer)", 1.7),
    ("M0 0C-46 0 -70 -29 -70 -67C-70 -106 -42 -122 -28 -158C-17 -146 -10 -138 -2 -132C0 -156 12 -176 30 -192C30 -160 70 -120 70 -67C70 -29 46 0 0 0Z", "url(#fs-middle)", 1.3),
    ("M0 0C-27 0 -41 -18 -41 -42C-41 -70 -15 -84 -5 -112C10 -90 41 -72 41 -42C41 -18 27 0 0 0Z", "#FFE9A8", .9),
)


class Fireship(Motif):
    name = "fireship"
    illustrated = True
    em = CODE_EM
    brackets = True
    bracket_top = -math.inf

    def defs(self) -> str:
        return (f"<defs><linearGradient id='fs-outer' x1='0' y1='0' x2='0' y2='1'><stop offset='0' stop-color='{FIRE[1]}'/><stop offset='1' stop-color='{FIRE[0]}'/></linearGradient>"
                f"<linearGradient id='fs-middle' x1='0' y1='0' x2='0' y2='1'><stop offset='0' stop-color='{FIRE[2]}'/><stop offset='1' stop-color='{FIRE[1]}'/></linearGradient>"
                f"<linearGradient id='fs-line' gradientUnits='userSpaceOnUse' x1='100' y1='0' x2='860' y2='0'><stop offset='0' stop-color='{FIRE[0]}'/><stop offset='1' stop-color='{FIRE[2]}'/></linearGradient>"
                f"<linearGradient id='fs-bar' x1='0' y1='0' x2='1' y2='0'><stop offset='0' stop-color='{FIRE[0]}'/><stop offset='1' stop-color='{FIRE[1]}'/></linearGradient>"
                f"<linearGradient id='fs-heat' x1='0' y1='0' x2='0' y2='1'><stop offset='0' stop-color='{FIRE[1]}' stop-opacity='.42'/><stop offset='1' stop-color='{FIRE[0]}' stop-opacity='0'/></linearGradient></defs>")

    def svg_css(self) -> str:
        c = self.colors
        return f"""<style>
.pulse-fireship{{overflow:visible}}
.pulse-fireship text{{font-family:{self.font};font-weight:600}}
.pulse-fireship :is(.val,.code,[font-family]){{font-family:'Pulse Code',Menlo,monospace;font-weight:600}}
.pulse-fireship .plot{{fill:none;stroke:none}}
.pulse-fireship .guide{{stroke:{c['rule']};stroke-dasharray:none;stroke-width:2}}
.pulse-fireship>path[pathLength]{{stroke:url(#fs-line);stroke-width:11}}
.pulse-fireship circle[fill="{c['accent']}"]:not([data-pulse-ring]){{fill:{INK};stroke-width:0}}
.pulse-fireship circle[fill="{c['paper']}"]{{fill:{INK};stroke-width:0}}
.pulse-fireship [data-pulse-ring]{{display:none}}
.pulse-fireship .cell{{rx:8px;stroke:{c['paper']};stroke-width:6;stroke-opacity:1}}
.pulse-fireship [fill="{c['wash']}"]{{stroke:{c['accent']};stroke-width:3}}
</style>{self.defs()}"""

    def cast(self, stage: Stage) -> str:
        return super().cast(stage).replace(">", ">" + self.defs(), 1)

    def backdrop(self, width, height, panel, seed=0) -> str:
        """Editor black, with a little heat under the page."""
        return (f"<svg class='backdrop' viewBox='0 0 {width} {height}' aria-hidden='true'>"
                "<radialGradient id='fs-ember' cx='.5' cy='1.06' r='.62'><stop offset='0' stop-color='#3A140A'/><stop offset='1' stop-color='#0D0E12'/></radialGradient>"
                f"<rect width='{width}' height='{height}' fill='url(#fs-ember)'/></svg>")

    def pads(self, role, width, height, default):
        left, right, top, bottom = default
        if role == "spark_trend":
            return left, max(right, 118), 150, bottom
        return left, right, max(top, 104), bottom

    def ribbon(self, points, color, floor, animate=True) -> str:
        area = [(points[0][0], floor), *points, (points[-1][0], floor)]
        style = f' style="{anim("wipeClip", .6, .06)}"' if animate else ""
        return f'<path d="{straight(area)} Z" fill="url(#fs-heat)"{style}/>'

    def axes(self, left, top, width, height, *, xticks=(), yticks=()) -> str:
        bottom = top + height
        spine = f"M{left:.1f} {bottom:.1f}H{left + width:.1f}" if yticks else f"M{left:.1f} {top - 8:.1f}V{bottom:.1f}"
        return f'<path d="{spine}" stroke="{self.colors["bar"]}" stroke-width="4" fill="none"/>'

    def bar(self, x, y, width, height, fill, attrs="", *, data=False) -> str:
        won = data and fill == self.colors["accent"]
        return (f'<rect x="{x:.1f}" y="{y:.1f}" width="{width:.1f}" height="{height:.1f}" rx="{min(6, width / 2) if data else 0:.1f}" '
                f'fill="{"url(#fs-bar)" if won else fill}"{attrs}/>')

    def delta_arrow(self) -> str:
        return ("<svg viewBox='0 0 104 48' width='104' height='48' aria-hidden='true'>"
                "<g data-ambient='1' data-amp-x='4' data-amp-y='0' data-speed='.8'>"
                "<path d='M6 24H90M68 4L92 24L68 44' fill='none' stroke='currentColor' stroke-width='9'/></g></svg>")

    # Fire and code, the two things every scene is built from.

    def flame(self, at, tall: float, animate: bool, *, lean: float = 0.0, phase: float = 0.0) -> str:
        """A burning flame that stands on `at`."""
        return "".join(self.heat(i, at, tall, animate, lean=lean, phase=phase) for i in range(len(FLAME)))

    def heat(self, layer: int, at, tall: float, animate: bool, *, lean: float = 0.0, phase: float = 0.0) -> str:
        d, fill, beat = FLAME[layer]
        live = f' style="animation:fsBurn{layer} {beat}s ease-in-out {-phase - layer * .37:.2f}s infinite alternate"' if animate else ""
        return f'<g transform="translate({at[0]:.1f} {at[1]:.1f}) rotate({lean:.1f}) scale({tall / 282:.4f})"><path d="{d}" fill="{fill}"{live}/></g>'

    def line(self, x: float, y: float, parts, size: float, animate: bool, delay: float = 0.0, *, dur: float = .22) -> str:
        """One line of code. It types itself from left to right."""
        out = []
        for word, color in parts:
            if word.strip():
                pad = len(word) - len(word.lstrip())
                out.append(self.text(x + pad * size * CODE_EM, y, word.strip(), size, color, cls="code"))
            x += len(word) * size * CODE_EM
        style = f' style="{anim("wipeClip", dur, delay, "steps(9)")}"' if animate else ""
        return f"<g{style}>{''.join(out)}</g>"

    def panel(self, x: float, y: float, w: float, h: float) -> str:
        return f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="20" fill="{PANEL}" stroke="{self.colors["rule"]}" stroke-width="2"/>'

    def cursor(self, x: float, y: float, size: float, animate: bool) -> str:
        blink = ' style="animation:fsBlink 1s steps(1) infinite"' if animate else ""
        return f'<rect x="{x:.1f}" y="{y - size * .84:.1f}" width="{size * CODE_EM:.1f}" height="{size * 1.08:.1f}" fill="{self.colors["accent"]}"{blink}/>'

    def listing(self, lines, box, animate: bool, *, largest: float = 74.0) -> str:
        """A block of code set as large as its longest line allows."""
        x, y, w, h = box
        longest = max(sum(len(word) for word, _ in parts) for parts in lines)
        size = min(largest, (w - 96) / (longest * CODE_EM), (h - 64) / (len(lines) * 1.5))
        step = size * 1.5
        first = y + (h - step * len(lines)) / 2 + step * .5 + size * .34
        return self.panel(x, y, w, h) + "".join(
            self.line(x + 48, first + i * step, parts, size, animate, .10 + i * .10) for i, parts in enumerate(lines))


FIRESHIP = Fireship()


def _identifier(words: str) -> str:
    """The scene's own words as a variable name."""
    found = re.findall(r"[^\W_]+", words.replace("*", "").replace("'", "").replace("\u2019", ""))[:4]
    name = "".join([word.lower() if not i else word[:1].upper() + word[1:].lower() for i, word in enumerate(found)]) or "value"
    return f"_{name}" if name[0].isdigit() else name


def _literal(value: str) -> tuple[str, str]:
    return (value, NUMBER) if re.fullmatch(r"[+-]?[\d,]*\.?\d+", value) else (f'"{value}"', STRING)


@FIRESHIP.stage("hook", share=.64)
def ignites(scene: Stage) -> str:
    """A flame inside a clock of a hundred seconds. The clock burns around once as the line lands."""
    w, h = scene.width, scene.height
    at = w * .5, h * .5
    r = min(h * .48, w * .42)
    ticks = []
    for i in range(100):
        a = math.radians(i * 3.6 - 90)
        near = r * (.875 if i % 5 else .835)
        d = f"M{at[0] + near * math.cos(a):.1f} {at[1] + near * math.sin(a):.1f}L{at[0] + r * math.cos(a):.1f} {at[1] + r * math.sin(a):.1f}"
        hue = _blend(FIRE[0], FIRE[2], i / 99)
        ticks.append(f'<path d="{d}" stroke="{FIRESHIP.colors["rule"]}" stroke-width="{r * .024:.1f}" stroke-linecap="round"/>')
        lit = f' style="{anim("fsLight", .05, .08 + i / 99 * max(.8, scene.seconds * .62), "linear")}"' if scene.animate else ""
        ticks.append(f'<path d="{d}" stroke="{hue}" stroke-width="{r * .024:.1f}" stroke-linecap="round"{lit}/>')
    fire = FIRESHIP.flame((0, 0), r * 1.24, scene.animate)
    stand = at[0], at[1] + r * .60
    if scene.animate:
        fire = f'<g style="{anim("fsIgnite", .42, .02)}">{fire}</g>'
    return f'{"".join(ticks)}<g transform="translate({stand[0]:.1f} {stand[1]:.1f})">{fire}</g>'


def _blend(a: str, b: str, share: float) -> str:
    pairs = zip((int(a[i:i + 2], 16) for i in (1, 3, 5)), (int(b[i:i + 2], 16) for i in (1, 3, 5)))
    return "#" + "".join(f"{round(x + (y - x) * share):02X}" for x, y in pairs)


@FIRESHIP.stage("callout", share=.56)
def declares(scene: Stage) -> str:
    """The claim as code: the scene's words are the name, its number is the value. The block is on fire."""
    w, h = scene.width, scene.height
    card = scene.card
    name = _identifier(card.get("text", ""))
    lines = [[("const ", KEYWORD), (name, NAME)], [("  = ", PLAIN_CODE), _literal(str(card["stat"])), (";", PLAIN_CODE)]] if card.get("stat") else [
        [("export ", KEYWORD), ("default", KEYWORD)], [("  ", PLAIN_CODE), (name, NAME), (";", PLAIN_CODE)]]
    tall = min(h * .52, 340)
    top = min(h - tall, h * .46)
    # Painted a temperature at a time, so neighboring flames merge into one fire.
    hearth = [(.10, .46), (.22, .70), (.36, .60), (.50, 1.0), (.65, .66), (.78, .80), (.90, .48)]
    fire = "".join(FIRESHIP.heat(layer, (w * x, top + 34), (top + 28) * share, scene.animate, phase=i * .61)
                   for layer in range(len(FLAME)) for i, (x, share) in enumerate(hearth))
    if scene.animate:
        fire = f'<g transform="translate(0 {top + 34:.1f})"><g style="{anim("fsIgnite", .46, .16)}"><g transform="translate(0 {-top - 34:.1f})">{fire}</g></g></g>'
    return fire + FIRESHIP.listing(lines, (0, top, w, tall), scene.animate, largest=92)


@FIRESHIP.stage("flag", share=.60)
def throws(scene: Stage) -> str:
    """A caveat is the line that might throw."""
    w, h = scene.width, scene.height
    note = scene.tune.get("note")
    lines = [[("try ", KEYWORD), ("{", PLAIN_CODE)], [("  ship", NAME), ("();", PLAIN_CODE)],
             [("} ", PLAIN_CODE), ("catch ", KEYWORD), ("(", PLAIN_CODE), ("surprise", RED), (") {", PLAIN_CODE)],
             [("  // " + note, COMMENT)] if note else [("  rethink", NAME), ("();", PLAIN_CODE)], [("}", PLAIN_CODE)]]
    tall = min(h * .92, 660)
    box = 0, (h - tall) / 2, w, tall
    longest = max(sum(len(word) for word, _ in parts) for parts in lines)
    size = min(74, (w - 96) / (longest * CODE_EM), (tall - 64) / (len(lines) * 1.5))
    step = size * 1.5
    base = box[1] + (tall - step * len(lines)) / 2 + step * 1.5 + size * .34
    start, wave = 48 + size * CODE_EM * 2, size * .16
    squiggle = f"M{start:.1f} {base + size * .30:.1f}" + "".join(f"q{wave:.1f} {-wave * 1.3 if i % 2 else wave * 1.3:.1f} {wave * 2:.1f} 0" for i in range(round(size * CODE_EM * 7 / (wave * 2))))
    under = f'<path d="{squiggle}" fill="none" stroke="{RED}" stroke-width="{size * .075:.1f}" stroke-linecap="round"/>'
    if scene.animate:
        under = f'<g style="{anim("wipeClip", .3, .62)}">{under}</g>'
    return FIRESHIP.listing(lines, box, scene.animate) + under


@FIRESHIP.stage("delta", share=.56)
def commits(scene: Stage) -> str:
    """The change as a diff. Each bar is drawn to scale."""
    change = Change.read(scene.card)
    if not change or min(change.before, change.after) < 0 or not max(change.before, change.after):
        return ""
    w, h = scene.width, scene.height
    m = FIRESHIP
    foot = 92 if change.before != change.after else 0
    row = min(250.0, (h - foot - 30) / 2)
    size = min(row * .36, (w * .74) / (max(len(change.before_text), len(change.after_text)) * CODE_EM))
    inset = 38 + size * CODE_EM * 1.6
    reach = w - inset - 40
    parts = []
    for i, (sign, value, shown, color, ground) in enumerate((("-", change.before, change.before_text, RED, "#2B1518"), ("+", change.after, change.after_text, GREEN, "#12291B"))):
        top = 24 + i * (row + 6)
        long = max(8.0, reach * value / max(change.before, change.after))
        bar = f'<rect x="{inset:.1f}" y="{top + row * .66:.1f}" width="{long:.1f}" height="{row * .15:.1f}" rx="5" fill="{color}"' + (
            f' style="transform-origin:{inset:.1f}px 0;{anim("growX", .46, .14 + i * .14)}"' if scene.animate else "") + "/>"
        words = m.text(38, top + row * .48, "\u2212" if i == 0 else sign, size, color, cls="code") + m.text(inset, top + row * .48, shown, size, color if i else INK, cls="val")
        parts.append(appear(f'<rect x="0" y="{top:.1f}" width="{w:.1f}" height="{row:.1f}" rx="16" fill="{ground}"/>', .02 + i * .1, scene.animate) + bar
                     + appear(words, .08 + i * .12, scene.animate, effect="rise"))
    if foot:
        note = f"// {scene.tune.get('note', change.difference)}"
        parts.append(m.line(0, row * 2 + 30 + 68, [(note, COMMENT)], min(50, w / (len(note) * CODE_EM)), scene.animate, .5, dur=.3))
    return "".join(parts)


@FIRESHIP.stage("flow", share=.84, owns_content=True)
def pipes(scene: Stage) -> str:
    """Steps are commands, and each one feeds the next."""
    nodes = scene.card["nodes"]
    w, h = scene.width, scene.height
    m = FIRESHIP
    longest = max(map(len, nodes))
    step = min(264.0, (h - 72) / len(nodes))
    size = min(step * .54, (w - 120) / ((longest + 3.4) * CODE_EM))
    tall = step * len(nodes) + 40
    parts = [m.panel(0, 0, w, tall)]
    for i, node in enumerate(nodes):
        y = 20 + step * (i + .5) + size * .34
        last = i == len(nodes) - 1
        x = 48 + size * CODE_EM * 2
        parts.append(m.line(48, y, [("|" if i else "$", "accent"), (" " + node, INK if not last else "gold")], size, scene.animate, .06 + i * .16, dur=.26))
        if last:
            parts.append(appear(m.cursor(x + (len(node) + .35) * size * CODE_EM, y, size, scene.animate), .30 + i * .16, scene.animate))
    return f'<g transform="translate(0 32)">{"".join(parts)}</g>'


@FIRESHIP.stage("stamp", share=.84, owns_content=True)
def passes(scene: Stage) -> str:
    """A finished run in the terminal. The live build is the one still burning."""
    items = scene.card.get("items", [])
    w, h = scene.width, scene.height
    m = FIRESHIP
    step = min(250.0, (h - 72) / max(1, len(items)))
    longest = max((len(item["text"]) for item in items), default=1)
    states = max((len(item["state"]) for item in items), default=1)
    size = min(step * .40, (w - 150) / ((longest + states * .8 + 2.4) * CODE_EM))
    parts = [m.panel(0, 0, w, step * len(items) + 40)]
    for i, item in enumerate(items):
        y = 20 + step * (i + .5)
        live = item["state"] == "LIVE"
        mark = m.flame((44 + size * .38, y + size * .46), size * 1.15, scene.animate) if live else (
            f'<path d="{straight([(44, y + size * .02), (44 + size * .26, y + size * .30), (44 + size * .76, y - size * .32)])}" fill="none" stroke="{GREEN}" stroke-width="{size * .15:.1f}"/>')
        row = (mark + m.text(44 + size * 1.3, y + size * .34, item["text"], size, INK, cls="code")
               + m.text(w - 44, y + size * .32, item["state"], size * .8, "accent_dark" if live else GREEN, anchor="end", cls="code"))
        parts.append(appear(row, .06 + i * .12, scene.animate, effect="rise"))
    return f'<g transform="translate(0 32)">{"".join(parts)}</g>'


@FIRESHIP.annotates("spark_trend", "bar_compare")
def comments(plot: Plot) -> str:
    """The chart explains itself the way code does, and the newest reading is still on fire."""
    m = FIRESHIP
    parts = []
    if plot.role == "spark_trend" and plot.segments:
        trend = [line for line in plot.segments if line[0][0] != line[1][0]]
        before, end = trend[-1] if trend else (plot.base, plot.focus)
        room = plot.canvas[0] - end[0]
        if end == plot.focus and room > 70:
            ux, uy = heading(before, end)
            lean = math.degrees(math.atan2(uy, ux)) + 90
            tall = min(118.0, room * .92)
            base = end[0] + ux * 12, end[1] + uy * 12
            tip = base[0] + ux * tall, base[1] + uy * tall
            body = grow((end[0] + 30, min(end[1], tip[1]), max(end[0] + 31, tip[0]), max(end[1], tip[1])), 12)
            if not any(overlap(body, box) for box in plot.taken):
                fire = m.flame(base, tall, plot.animate, lean=lean)
                parts.append(appear(fire, .5, plot.animate))
    if plot.note:
        note = f"// {plot.note}"
        size = min(52.0, plot.canvas[0] / (len(note) * CODE_EM))
        parts.append(m.line(0, 58, [(note, COMMENT)], size, plot.animate, .34, dur=.34))
    return "".join(parts)
