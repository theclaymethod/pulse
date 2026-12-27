"""A comic panel: figures deliver the line, stand beside the data and point at what matters."""
from __future__ import annotations

import math
import re
from dataclasses import replace
from itertools import product

from .base import Change, Motif, Plot, Point, Stage, anim, appear, drawn
from .draw import arrowhead, heading, inked, quadratic, straight
from .figures import FIGURES, POSES, RADIUS, Figure
from .layout import clear_spot, crossing, distance_to, grow, overlap, path_blocked

BOIL = 3


class Xkcd(Motif):
    name = "xkcd"
    illustrated = True
    freehand = True
    em = 0.66
    capitals = True
    options = {"pose": tuple(POSES), "figure": FIGURES}

    def trace(self, points: list[Point]) -> str:
        """Ink wanders between samples, never at a measured point or a tick."""
        if not points:
            return ""
        x, y = points[0]
        path = [f"M {x:.1f} {y:.1f}"]
        for u, v in points[1:]:
            dx, dy = u - x, v - y
            length = math.hypot(dx, dy)
            steps = math.ceil(length / 9)
            for i in range(1, steps):
                t = i / steps
                phase = x * .13 + y * .31 + i
                offset = (1.5 * math.sin(phase * .42) + .7 * math.sin(phase * 1.9)) / length
                path.append(f"L{x + dx*t - dy*offset:.1f} {y + dy*t + dx*offset:.1f}")
            path.append(f"L {u:.1f} {v:.1f}")
            x, y = u, v
        return " ".join(path)

    def svg_css(self) -> str:
        return f"""<style>
.beat-xkcd text:not([font-family="Menlo"]){{font-family:{self.font};font-weight:700}}
.beat-xkcd :is(path,line,polygon){{stroke-linejoin:round;stroke-linecap:round}}
.beat-xkcd .plot,.beat-xkcd .guide{{fill:none;stroke:none}}
.beat-xkcd circle:not([data-pulse-ring]){{stroke-width:4}}
</style>"""

    def text(self, x, y, value, size, color="ink", *, cls="", **kwargs) -> str:
        """Comic lettering is all capitals, but a unit after a number keeps its case."""
        if "val" not in cls.split():
            value = re.sub(r"(\d[\d.,]*\s)([^\s\d]+)|[^\d]+", lambda m: m[0] if m[1] else m[0].upper(), str(value))
        return super().text(x, y, value, size, color, cls=cls, **kwargs)

    def axes(self, left, top, width, height, *, xticks=(), yticks=()) -> str:
        bottom, right = top + height, left + width
        lines = [[(left, top - 6), (left, bottom), (right + 6, bottom)]]
        lines += [[(x, bottom - 7), (x - 2, bottom + 9)] for x in xticks]
        lines += [[(left - 8, y), (left + 8, y + 1)] for y in yticks]
        lines += [arrowhead((left, top - 12), (0, -1), 17), arrowhead((right + 14, bottom), (1, 0), 17)]
        paths = " ".join(self.trace(points) for points in lines)
        return f'<path d="{paths}" stroke="{self.colors["ink"]}" stroke-width="4.5" fill="none"/>'

    def bar(self, x, y, width, height, fill, attrs="", *, data=False) -> str:
        points = [(x, y), (x + width, y), (x + width, y + height), (x, y + height), (x, y)]
        ink = self.colors["ink"]
        outline = (f'<path d="{self.trace(points)}Z" fill="{fill}" stroke="{ink}" '
                   f'stroke-width="{4 if data else 2}"{"" if data else attrs}/>')
        if not data:
            return outline
        hatch = " ".join(straight(line) for line in _hatching(x + 7, y + 7, width - 14, height - 14, 22))
        return f'<g{attrs}>{outline}<path d="{hatch}" stroke="{self.colors["paper"]}" stroke-opacity=".5" stroke-width="3.4" fill="none"/></g>'

    def cell(self, x, y, width, height, fill, ink) -> str:
        return self.bar(x, y, width, height, fill)

    def delta_arrow(self) -> str:
        return _nudge("M 6 25 Q 44 18 94 24 M 69 6 Q 83 17 95 24 L 70 42", 6)

    def pads(self, role, width, height, default):
        left, right, top, bottom = default
        if role == "spark_trend":
            return left, right, 150, bottom
        if role == "bar_compare" and height > width * .72:
            return left, right, top, bottom + round(height * .27)
        return default

    def backdrop(self, width, height, panel, seed=0) -> str:
        """The panel border, ruled by hand and gone over once more."""
        left, top, right, bottom = panel
        ink = self.colors["ink"]
        sides = [((left, top), (right, top)), ((right, top), (right, bottom)),
                 ((right, bottom), (left, bottom)), ((left, bottom), (left, top))]
        first = "".join(f'<path d="{inked(side, (seed, i), 2.1, 90)}"/>' for i, side in enumerate(sides))
        second = "".join(
            f'<path d="{inked([(a[0] + 2, a[1] + 3), (a[0] + (b[0] - a[0]) * part, a[1] + (b[1] - a[1]) * part + 2)], (seed, "again", i), 2.4, 90)}"/>'
            for i, ((a, b), part) in enumerate(zip(sides, (.42, .3, .55, .24))))
        return (f"<svg class='backdrop' viewBox='0 0 {width} {height}' aria-hidden='true'>"
                "<filter id='pen' x='-4%' y='-12%' width='108%' height='124%'>"
                "<feTurbulence type='fractalNoise' baseFrequency='.028' numOctaves='2' seed='11'/>"
                "<feDisplacementMap in='SourceGraphic' scale='5' xChannelSelector='R' yChannelSelector='G'/></filter>"
                f"<g fill='none' stroke='{ink}' stroke-linecap='round'><g stroke-width='5'>{first}</g>"
                f"<g stroke-width='2.6'>{second}</g></g></svg>")

    # Reusable comic pieces.

    def person(self, figure: Figure, animate: bool, *, delay: float = 0.0) -> str:
        """The figure, redrawn from three pen passes so it breathes instead of freezing."""
        ink, paper = self.colors["ink"], self.colors["paper"]
        if not animate:
            return figure.draw(0, ink, paper)
        passes = "".join(
            f'<g style="animation:penPass .54s steps(1) {i * .18 - .54:.2f}s infinite both">{figure.draw(i, ink, paper)}</g>'
            for i in range(BOIL))
        return appear(passes, delay, True, effect="popIn", dur=.24, origin=(figure.x, figure.ground))

    def tail(self, start: Point, end: Point, animate: bool, *, bow: float = 26, delay: float = .16) -> str:
        """The thin line that ties spoken words to whoever says them."""
        ux, uy = heading(start, end)
        middle = (start[0] + end[0]) / 2 + uy * bow, (start[1] + end[1]) / 2 - ux * bow
        return drawn(inked(quadratic(start, middle, end), "tail", .8), self.colors["ink"], 4, animate, delay=delay, dur=.18)

    def curved_arrow(self, points: list[Point], animate: bool, *, color="signal", delay=.4) -> str:
        tip = points[-1]
        head = arrowhead(tip, heading(points[-4], tip), 23, .62)
        color = self.colors[color]
        return (drawn(inked(points, "arrow", .9), color, 5, animate, delay=delay, dur=.22)
                + drawn(self.trace(head), color, 5, animate, delay=delay + .2, dur=.1))

    def ground(self, left: float, right: float, y: float) -> str:
        return f'<path d="{inked([(left, y), (right, y)], ("ground", round(left)), 1.6, 70)}" fill="none" stroke="{self.colors["ink"]}" stroke-width="4" stroke-linecap="round"/>'

    def pencil(self, hand: Point, tip: Point) -> str:
        """A pencil held at the hand with its point on `tip`."""
        ux, uy = heading(hand, tip)
        nib = tip[0] - ux * 20, tip[1] - uy * 20
        end = hand[0] - ux * 34, hand[1] - uy * 34
        nx, ny = -uy * 8, ux * 8
        body = [(nib[0] + nx, nib[1] + ny), (end[0] + nx, end[1] + ny), (end[0] - nx, end[1] - ny), (nib[0] - nx, nib[1] - ny)]
        ink = self.colors["ink"]
        return (f'<path d="{straight(body)} Z" fill="{self.colors["wash"]}" stroke="{ink}" stroke-width="4" stroke-linejoin="round"/>'
                f'<path d="{straight([body[0], tip, body[3]])}" fill="{self.colors["paper"]}" stroke="{ink}" stroke-width="4" stroke-linejoin="round"/>')

    def pointer(self, hand: Point, tip: Point) -> str:
        ink = self.colors["ink"]
        return (f'<path d="{inked([hand, tip], "pointer", .5, 60)}" fill="none" stroke="{ink}" stroke-width="5" stroke-linecap="round"/>'
                f'<circle cx="{tip[0]:.1f}" cy="{tip[1]:.1f}" r="6" fill="{ink}" stroke="none"/>')

    def tuned(self, scene, pose: str, who: str) -> tuple[str, str]:
        return scene.tune.get("pose", pose), scene.tune.get("figure", who)


def _hatching(x, y, width, height, gap) -> list[list[Point]]:
    """Parallel 45 degree strokes trimmed to a box."""
    lines = []
    for at in range(gap, int(width + height), gap):
        low = min(at, height)
        high = max(0.0, at - width)
        lines.append([(x + at - low, y + low), (x + at - high, y + high)])
    return lines


def _nudge(path: str, weight: float) -> str:
    return ("<svg viewBox='0 0 104 48' width='104' height='48' aria-hidden='true'>"
            "<g data-ambient='1' data-amp-x='3' data-amp-y='0' data-speed='.65'>"
            f"<path d='{path}' fill='none' stroke='currentColor' stroke-width='{weight}' "
            "stroke-linecap='round' stroke-linejoin='round'/></g></svg>")


XKCD = Xkcd()


def _spoken(scene: Stage, speaker: Figure) -> str:
    """Lead from the sentence, above or to the left, to the speaker's head."""
    x, y = speaker.head
    clear = speaker.height * .16
    if scene.beside:
        return XKCD.tail((max(4.0, x - clear - scene.width * .2), y - speaker.height * .1), (x - clear, y - 8), scene.animate, bow=12)
    return XKCD.tail((x - scene.width * .05, 6), (x - 4, y - clear), scene.animate, bow=-20)


@XKCD.stage("hook", share=.52)
@XKCD.stage("callout", share=.46)
def speaks(scene: Stage) -> str:
    """One figure delivers the line. The other takes it in."""
    w, h = scene.width, scene.height
    ground, tall = h - 14, min(h * .82, 520)
    pose, who = XKCD.tuned(scene, "explain", "cueball")
    speaker = Figure(w * .33, ground, tall, pose, who)
    listener = Figure(w * .70, ground, tall * .95, "listen", "ponytail" if who == "cueball" else "cueball", facing=-1)
    return (XKCD.ground(w * .10, w * .92, ground)
            + XKCD.person(listener, scene.animate, delay=.04) + XKCD.person(speaker, scene.animate)
            + _spoken(scene, speaker))


@XKCD.stage("flag", share=.52)
def shrugs(scene: Stage) -> str:
    w, h = scene.width, scene.height
    note = scene.tune.get("note", "* actual mileage may vary")
    ground, tall = h - 92, min((h - 92) * .82, 480)
    pose, who = XKCD.tuned(scene, "shrug", "cueball")
    figure = Figure(w * .42, ground, tall, pose, who)
    head = figure.head
    marks = "".join(
        appear(XKCD.text(head[0] + dx * tall, head[1] + dy * tall, "?", size * tall, color, css=f"font-family:{XKCD.font}", weight=700),
               .24 + i * .08, scene.animate, effect="popIn", origin=(head[0] + dx * tall, head[1] + dy * tall))
        for i, (dx, dy, size, color) in enumerate(((.24, .02, .22, "signal"), (.40, -.06, .16, "blue"))))
    return (XKCD.ground(w * .20, w * .66, ground) + XKCD.person(figure, scene.animate) + marks
            + _spoken(scene, figure)
            + appear(XKCD.text(w * .5, h - 18, note, 40, "blue", span=w * .94, anchor="middle", weight=700), .3, scene.animate))


@XKCD.stage("delta", share=.56)
def compares(scene: Stage) -> str:
    """Two columns drawn to scale from zero, with a figure pointing at the new one."""
    change = Change.read(scene.card)
    if not change or min(change.before, change.after) < 0 or not max(change.before, change.after):
        return ""
    w, h = scene.width, scene.height
    c = XKCD.colors
    ground, room = h - 58, h - 150
    scale = room / max(change.before, change.after)
    width = min(150.0, w * .16)
    lefts = (w * .47, w * .72)
    parts = [XKCD.ground(w * .06, w * .96, ground)]
    tops = []
    for i, (value, label, fill) in enumerate(((change.before, change.before_text, c["grey"]), (change.after, change.after_text, c["signal"]))):
        tall = max(8.0, value * scale)
        x, top = lefts[i], ground - tall
        tops.append(top)
        grow_up = f' style="transform-origin:{x + width / 2:.1f}px {ground:.1f}px;{anim("growY", .4, .08 + i * .12)}"' if scene.animate else ""
        parts.append(XKCD.bar(x, top, width, tall, fill, grow_up, data=True))
        parts.append(XKCD.text(x + width / 2, ground + 48, label, 40, span=w * .235, anchor="middle", weight=700, cls="val"))
    grew = change.after >= change.before
    pose, who = XKCD.tuned(scene, "point" if grew else "explain", "cueball")
    target = lefts[1] + width * .5, tops[1]
    tall = min(430.0, room * .80)
    figure = Figure(w * .18, ground, tall, pose, who, reach=(target[0] - w * .3, tops[1] - 40) if pose == "point" else None)
    parts.append(XKCD.person(figure, scene.animate))
    note = scene.tune.get("note", change.difference)
    # The note takes the open space beside the taller column.
    size = min(62.0, w * (.42 if grew else .32) / (max(1, len(note)) * XKCD.em))
    note_x, note_y = (w * .30, max(size, tops[1] + 8)) if grew else (w * .82, max(size, tops[0] + size * .8))
    if grew:
        arrow = quadratic((note_x + size * XKCD.em * len(note) / 2 + 16, note_y - size * .34),
                          (target[0] - 14, note_y - size * .9), (target[0], tops[1] - 14))
    else:
        arrow = quadratic((target[0] + 20, note_y + 20), (target[0] + 44, (note_y + tops[1]) / 2), (target[0], tops[1] - 14))
    parts.append(appear(XKCD.text(note_x, note_y, note, size, "blue", anchor="middle", weight=700, cls="val"), .34, scene.animate))
    if math.dist(arrow[0], arrow[-1]) > 60:
        parts.append(XKCD.curved_arrow(arrow, scene.animate, color="blue"))
    return "".join(parts)


def span_of(items, width: float, wide: bool) -> float:
    """The largest lettering that leaves room for the longest item and its state."""
    longest = max((len(item["text"]) for item in items), default=1)
    return (width * (.64 if wide else 1) - 330) / (longest * XKCD.em)


@XKCD.stage("stamp", share=.86, owns_content=True)
def checks_off(scene: Stage) -> str:
    """A hand-ticked list, with someone pleased to be done with it."""
    items = scene.card.get("items", [])
    w, h = scene.width, scene.height
    aside = not scene.wide
    tall = min(400.0, h * .36) if aside else min(400.0, h * .8)
    list_h = h - tall - 40 if aside else h
    row = min(176.0, list_h / max(1, len(items)))
    size = min(76.0, row * .5, (span_of(items, w, scene.wide)))
    span = w if aside else w * .64
    box = min(74.0, row * .5)
    parts = []
    for i, item in enumerate(items):
        y = 10 + row * i + (row - box) / 2
        live = item["state"] == "LIVE"
        square = [(4, y), (4 + box, y + 1), (4 + box, y + box), (5, y + box), (4, y)]
        parts.append(f'<path d="{XKCD.trace(square)}" fill="none" stroke="{XKCD.colors["ink"]}" stroke-width="4.5" stroke-linejoin="round"/>')
        tick = quadratic((14, y + box * .48), (box * .36, y + box * .78), (box * .42, y + box * .84), 4) + quadratic(
            (box * .44, y + box * .84), (box * .72, y + box * .2), (box * 1.24, y - box * .14), 7)
        parts.append(drawn(inked(tick, ("tick", i), 1.0), XKCD.colors["signal"], 8, scene.animate, delay=.14 + i * .12, dur=.18))
        base = y + box / 2 + size * .34
        parts.append(XKCD.text(box + 40, base, item["text"], size, span=span - box - 220, weight=700))
        parts.append(appear(XKCD.text(span - 6, base, item["state"], size * .72, "signal" if live else "blue", anchor="end", weight=700),
                            .2 + i * .12, scene.animate))
    pose, who = XKCD.tuned(scene, "cheer", "ponytail")
    left = w * .70 if aside else w * .84
    parts.append(XKCD.ground(left - w * .16, left + w * .16, h - 12))
    parts.append(XKCD.person(Figure(left, h - 12, tall * .88, pose, who), scene.animate, delay=.2))
    if aside and who == "ponytail":
        parts.append(XKCD.ground(w * .26, left - w * .18, h - 12))
        parts.append(XKCD.person(Figure(w * .40, h - 12, tall * .9, "stand"), scene.animate, delay=.1))
    return "".join(parts)


@XKCD.stage("flow", share=.84, owns_content=True)
def walks_through(scene: Stage) -> str:
    """Hand-ruled boxes in order, with a figure at the end of the chain."""
    nodes = scene.card["nodes"]
    w, h = scene.width, scene.height
    c = XKCD.colors
    n = len(nodes)
    parts = []
    if scene.wide:
        slot = w / n
        boxes = [(slot * i + 20, h * .22, slot * (i + 1) - 74, h * .62) for i in range(n)]
    else:
        slot = h / n
        tall = min(190.0, slot * .62)
        boxes = [(8, slot * i + 28, w * .56, slot * i + 28 + tall) for i in range(n)]
    for i, (box, node) in enumerate(zip(boxes, nodes)):
        last = i == n - 1
        corners = [(box[0], box[1]), (box[2], box[1]), (box[2], box[3]), (box[0], box[3]), (box[0], box[1])]
        fill = c["wash"] if last else c["paper"]
        body = f'<path d="{XKCD.trace(corners)}Z" fill="{fill}" stroke="{c["ink"]}" stroke-width="5" stroke-linejoin="round"/>'
        middle = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        size = min(76.0, (box[2] - box[0] - 40) / (len(node) * XKCD.em))
        parts.append(appear(body, .06 + i * .12, scene.animate))
        parts.append(appear(XKCD.text(*middle, node, size, anchor="middle", weight=700, css="dominant-baseline:central"), .08 + i * .12, scene.animate))
        if not last:
            after = boxes[i + 1]
            if scene.wide:
                path = quadratic((box[2] + 10, middle[1]), ((box[2] + after[0]) / 2, middle[1] - 24), (after[0] - 12, middle[1]))
            else:
                path = quadratic((middle[0] - 20, box[3] + 12), (middle[0] + 40, (box[3] + after[1]) / 2), (middle[0], after[1] - 12))
            parts.append(XKCD.curved_arrow(path, scene.animate, color="blue", delay=.14 + i * .12))
    if not scene.wide:
        pose, who = XKCD.tuned(scene, "point", "ponytail")
        last_box = boxes[-1]
        tall = min(400.0, h * .5)
        figure = Figure(w * .83, h - 14, tall, pose, who, facing=-1,
                        reach=(last_box[2] + 22, last_box[1] + 30) if pose == "point" else None)
        if pose == "point":
            parts.append(appear(XKCD.pointer(figure.hand, (last_box[2] + 22, last_box[1] + 30)), .3, scene.animate))
        parts += [XKCD.ground(w * .66, w * .98, h - 14), XKCD.person(figure, scene.animate, delay=.1)]
    return "".join(parts)


def _posted(plot: Plot, taken) -> tuple[Figure, Point] | None:
    """Stand a figure in the open part of the plot with a clear line to the focus.

    The value axis is the floor. When the data leaves no room there, the figure gets a drawn
    ledge in open space, and may point at the reading's label instead.
    """
    left, top, right, bottom = plot.frame
    targets = [(plot.focus, 34)]
    if plot.focus_label:
        a, b, c, d = plot.focus_label
        targets += [((a, (b + d) / 2), 20), (((a + c) / 2, b), 20)]
        taken = [*taken, grow(plot.focus_label, 14)]
    ledges = range(int(top + 190), int(bottom - 40), 30)
    for floors, tallest, aims in (((bottom - 5,), min(380, (bottom - top) * .66), targets[:1]),
                                  (ledges, min(260, (bottom - top) * .45), targets)):
        best, best_score = None, -math.inf
        for floor, height, (target, clearance) in product(floors, range(int(tallest), 149, -20), aims):
            for x, facing in product(range(int(left + height * .22), int(right - height * .2), 14), (1, -1)):
                if (target[0] - x) * facing < -height * .1:
                    continue
                figure = Figure(x, floor, height, "point", facing=facing, reach=target)
                space = grow(figure.box, 16)
                if any(crossing(space, p, q) > 0 for p, q in plot.segments) or any(overlap(space, box) > 0 for box in taken):
                    continue
                hand = figure.hand
                length = math.dist(hand, target)
                ux, uy = heading(hand, target)
                tip = target[0] - ux * clearance, target[1] - uy * clearance
                if length < 90 or distance_to(figure.head, hand, tip) < height * RADIUS + 5 or path_blocked([hand, tip], plot.segments, taken):
                    continue
                score = height * 1.6 - abs(length - height * .7)
                if score > best_score:
                    best, best_score = (figure, tip), score
        if best:
            return best
    return None


@XKCD.annotates("spark_trend")
def points_out(plot: Plot) -> str:
    """The figure points at the reading and a note says how far it moved."""
    others = [box for box in plot.taken if not (box[0] < plot.focus[0] < box[2] and box[1] < plot.focus[1] < box[3])]
    parts, avoid = [], list(plot.taken)
    placed = _posted(plot, others)
    if placed:
        figure, tip = placed
        pose, who = XKCD.tuned(plot, "point", "cueball")
        figure = replace(figure, pose=pose, who=who, reach=figure.reach if pose == "point" else None)
        if pose == "point":
            parts.append(appear(XKCD.pointer(figure.hand, tip), .42, plot.animate))
        if figure.ground < plot.frame[3] - 5:
            parts.append(XKCD.ground(figure.x - figure.height * .3, figure.x + figure.height * .3, figure.ground))
        parts.append(XKCD.person(figure, plot.animate, delay=.12))
        avoid.append(grow(figure.box, 24))
        avoid.append((min(figure.hand[0], tip[0]), min(figure.hand[1], tip[1]), max(figure.hand[0], tip[0]), max(figure.hand[1], tip[1])))
    if plot.note:
        left, top, right, bottom = plot.frame
        size = min(50.0, (right - left) * .62 / (len(plot.note) * XKCD.em))
        width, height = len(plot.note) * size * XKCD.em, size * 1.1
        room = left + 26, 34, right, bottom - 30
        # Stand back far enough for an arrow, or settle for sitting beside the reading.
        lines = [*plot.segments, ((left, bottom), (right, bottom))]
        for stand_off in (100, 0):
            crowd = [grow(plot.focus_label, stand_off)] if plot.focus_label else []
            spot = clear_spot((width, height), room, plot.focus, lines, avoid + crowd, reach=210, margin=20)
            arrow = _reach_from(spot, plot.focus, lines, others + avoid[len(plot.taken):], plot.focus_label)
            if arrow and not path_blocked([(spot[0], spot[3]), (spot[2], spot[3])], plot.segments, plot.taken):
                break
        parts.append(appear(XKCD.text((spot[0] + spot[2]) / 2, spot[3] - size * .24, plot.note, size, "blue", anchor="middle", weight=700), .5, plot.animate))
        if arrow:
            parts.append(XKCD.curved_arrow(arrow, plot.animate, color="blue", delay=.56))
    return "".join(parts)


def _reach_from(spot, focus: Point, segments, others, label) -> list[Point] | None:
    """The shortest curved arrow from a note to the reading, or its label, that crosses neither ink nor words."""
    targets = [(focus, 28, None)]
    if label:
        targets += [((label[0], (label[1] + label[3]) / 2), 22, (1, 0)), (((label[0] + label[2]) / 2, label[1]), 22, (0, 1))]
    left, top, right, bottom = spot
    exits = [((right + 12, (top + bottom) / 2), (1, 0)), ((left - 12, (top + bottom) / 2), (-1, 0)),
             ((left + (right - left) * .3, bottom + 8), (0, 1)), ((left + (right - left) * .7, bottom + 8), (0, 1))]
    best, best_length = None, math.inf
    for target, clearance, entry in targets:
        for start, way in exits:
            dx, dy = target[0] - start[0], target[1] - start[1]
            length = math.hypot(dx, dy)
            if not 70 < length < best_length or dx * way[0] + dy * way[1] <= length * .45:
                continue
            for bow in (-.22, .22, -.34, .34):
                path = quadratic(start, (start[0] + dx / 2 - dy * bow, start[1] + dy / 2 + dx * bow), target)
                kept = [p for p in path if math.dist(p, target) > clearance]
                room = [grow((min(p[0], q[0]), min(p[1], q[1]), max(p[0], q[0]), max(p[1], q[1])), 14) for p, q in zip(kept, kept[1:-2])]
                square_on = not entry or sum(a * b for a, b in zip(heading(path[-4], target), entry)) > .7
                if len(kept) > 5 and square_on and not path_blocked(kept, segments, others) and not any(crossing(box, c, d) for box in room for c, d in segments):
                    best, best_length = kept, length
                    break
    return best


@XKCD.annotates("bar_compare")
def presents(plot: Plot) -> str:
    """Below the bars, a figure reads out the winner's margin."""
    left, top, right, bottom = plot.frame
    width, height = plot.canvas
    floor = height - 14
    room = floor - bottom - 62
    if room < 150 or not plot.note:
        return ""
    pose, who = XKCD.tuned(plot, "explain", "cueball")
    tall = min(290.0, room)
    figure = Figure(width * .80, floor, tall, pose, who, facing=-1)
    span = width * .58
    size = min(54.0, span / (len(plot.note) * XKCD.em) * (2 if len(plot.note) > 16 else 1))
    lines = [plot.note]
    if len(plot.note) * size * XKCD.em > span:
        words = plot.note.split()
        cut = min(range(1, len(words)), key=lambda i: abs(len(" ".join(words[:i])) - len(" ".join(words[i:])))) if len(words) > 1 else 1
        lines = [line for line in (" ".join(words[:cut]), " ".join(words[cut:])) if line]
        size = min(size, span / (max(map(len, lines)) * XKCD.em))
    baseline = max(bottom + 96 + size, figure.head[1] + size * .3 - (len(lines) - 1) * size * .56)
    note = "".join(XKCD.text(width * .31, baseline + i * size * 1.12, line, size, "blue", anchor="middle", weight=700) for i, line in enumerate(lines))
    edge = width * .31 + max(map(len, lines)) * size * XKCD.em / 2 + 14
    head = figure.head[0] - tall * .15, figure.head[1] - tall * .02
    tail = XKCD.tail((edge, baseline - size * .3 + (len(lines) - 1) * size * .5), head, plot.animate, bow=16, delay=.4) if head[0] - edge > 26 else ""
    return (XKCD.ground(width * .62, width * .97, floor) + XKCD.person(figure, plot.animate, delay=.1)
            + appear(note, .34, plot.animate) + tail)
