"""A comic panel: figures deliver the line, stand beside the data and point at what matters."""
from __future__ import annotations

import math
import re
from dataclasses import replace
from itertools import product

from .base import Change, Motif, Plot, Point, Stage, anim, appear, drawn
from .draw import arrowhead, handmade, heading, quadratic, sketched, straight
from .figures import FIGURES, POSES, RADIUS, Figure, desk
from .layout import clear_spot, crossing, distance_to, grow, overlap, path_blocked

BOIL = 3
HALO = 11


class Xkcd(Motif):
    name = "xkcd"
    illustrated = True
    freehand = True
    em = 0.60
    capitals = True
    inset = 26
    options = {"pose": tuple(POSES), "figure": FIGURES}

    def trace(self, points: list[Point]) -> str:
        """Ink wanders between samples, never at a measured point or a tick."""
        return sketched(points, tuple(round(v) for v in (*points[0], *points[-1])), 1.7, 160) if points else ""

    def svg_css(self) -> str:
        return f"""<style>
.beat-xkcd text{{font-family:{self.font};font-weight:400}}
.beat-xkcd :is(path,line,polygon){{stroke-linejoin:round;stroke-linecap:round}}
.beat-xkcd .plot,.beat-xkcd .guide{{fill:none;stroke:none}}
.beat-xkcd circle:not([data-pulse-ring]){{stroke-width:4}}
.beat-xkcd [data-pulse-ring]{{display:none}}
</style>"""

    def text(self, x, y, value, size, color="ink", *, cls="", **kwargs) -> str:
        """Comic lettering is all capitals, but a unit after a number keeps its case."""
        if "val" not in cls.split():
            value = re.sub(r"(\d[\d.,]*\s)([^\s\d]+)|[^\d]+", lambda m: m[0] if m[1] else m[0].upper(), str(value))
        return super().text(x, y, value, size, color, cls=cls or "lettered", **kwargs)

    def halo(self, d: str, weight: float) -> str:
        """Paper laid under a stroke, so crossing lines read as one passing in front of the other."""
        return f'<path d="{d}" fill="none" stroke="{self.colors["paper"]}" stroke-width="{weight + HALO:g}" stroke-linecap="round" stroke-linejoin="round"/>'

    def ink(self, d: str, weight: float = 4, *, fill: str = "none", halo: bool = False) -> str:
        return (self.halo(d, weight) if halo else "") + (
            f'<path d="{d}" fill="{fill}" stroke="{self.colors["ink"]}" stroke-width="{weight:g}" stroke-linecap="round" stroke-linejoin="round"/>')

    def axes(self, left, top, width, height, *, xticks=(), yticks=()) -> str:
        bottom, right = top + height, left + width
        spine = [(left - 1, top - 14), (left, bottom), (right + 18, bottom + 1)]
        ticks = [[(x, bottom), (x - 1, bottom - 13)] for x in xticks if x > left + 8] + [[(left, y), (left + 13, y + 1)] for y in yticks if y < bottom - 8]
        heads = [arrowhead((left - 1, top - 17), (.04, -1), 19, .46), arrowhead((right + 22, bottom + 1), (1, .05), 19, .46)]
        return self.ink(self.trace(spine), 4.5, halo=True) + self.ink(" ".join(map(self.trace, [*ticks, *heads])), 4)

    def bar(self, x, y, width, height, fill, attrs="", *, data=False) -> str:
        """Flat color inside a pen outline. The outline runs past its corners, as ruled boxes do."""
        d = self.box(x, y, width, height)
        if data:
            return f'<g{attrs}>{self.ink(d, 4.5, fill=fill, halo=True)}</g>'
        return f'<path d="{d}" fill="{fill}" stroke="{self.colors["ink"]}" stroke-width="3"{attrs}/>'

    def box(self, x, y, width, height) -> str:
        return self.trace([(x, y), (x + width, y), (x + width, y + height), (x, y + height), (x, y), (x + min(14, width / 4), y - 1)])

    def cell(self, x, y, width, height, fill, ink) -> str:
        return self.bar(x, y, width, height, fill)

    def ribbon(self, points, color, floor) -> str:
        return self.halo(self.trace(points), 8)

    def delta_arrow(self) -> str:
        return ("<svg viewBox='0 0 112 48' width='112' height='48' aria-hidden='true'>"
                "<g data-ambient='1' data-amp-x='3' data-amp-y='0' data-speed='.65'>"
                "<path d='M 5 28 C 34 17 66 17 100 25 M 78 7 Q 89 17 101 25 Q 90 32 81 43' fill='none' stroke='currentColor' stroke-width='5' "
                "stroke-linecap='round' stroke-linejoin='round'/></g></svg>")

    def pads(self, role, width, height, default):
        left, right, top, bottom = default
        if role == "spark_trend":
            return left, right, 150, bottom
        if role == "bar_compare" and height > width * .72:
            return left, right, top, bottom + round(height * .32)
        return default

    def backdrop(self, width, height, panel, seed=0) -> str:
        """The panel border: four ruled strokes, each a little past its corner."""
        left, top, right, bottom = panel
        sides = [((left - 3, top), (right + 2, top + 1)), ((right, top - 2), (right - 1, bottom + 3)),
                 ((right + 3, bottom), (left - 2, bottom + 1)), ((left, bottom + 2), (left + 1, top - 3))]
        return (f"<svg class='backdrop' viewBox='0 0 {width} {height}' aria-hidden='true'>"
                + "".join(self.ink(sketched(side, (seed, i), 1.5, 260, hold=40, step=14), 4.5) for i, side in enumerate(sides)) + "</svg>")

    # Reusable comic pieces.

    def boiling(self, draw) -> str:
        """Three takes of one drawing in turn, so the ink breathes instead of freezing."""
        return "".join(f'<g style="animation:penPass .54s steps(1) {i * .18 - .54:.2f}s infinite both">{draw(i)}</g>' for i in range(BOIL))

    def person(self, figure: Figure, animate: bool, *, delay: float = 0.0) -> str:
        ink, paper = self.colors["ink"], self.colors["paper"]
        if not animate:
            return figure.draw(0, ink, paper)
        return appear(self.boiling(lambda take: figure.draw(take, ink, paper)), delay, True, effect="popIn", dur=.24, origin=(figure.x, figure.ground))

    def workstation(self, figure: Figure, animate: bool, *, delay: float = 0.0) -> str:
        """Someone at a desk. The desk stays put while the person breathes."""
        strokes = self.ink(" ".join(desk(figure.x, figure.ground, figure.height, figure.facing)), figure.weight * .92, halo=True)
        return appear(strokes, delay, animate, dur=.2) + self.person(figure, animate, delay=delay)

    def tail(self, start: Point, end: Point, animate: bool, *, bow: float = 18, delay: float = .16) -> str:
        """The thin line that ties spoken words to whoever says them."""
        ux, uy = heading(start, end)
        middle = (start[0] + end[0]) / 2 + uy * bow, (start[1] + end[1]) / 2 - ux * bow
        return drawn(handmade(quadratic(start, middle, end), "tail", .8), self.colors["ink"], 3.6, animate, delay=delay, dur=.18)

    def curved_arrow(self, points: list[Point], animate: bool, *, delay=.4) -> str:
        """A bent arrow with a loose open head, one barb longer than the other."""
        tip, ink = points[-1], self.colors["ink"]
        ux, uy = heading(points[-4], tip)
        barbs = [(tip[0] - ux * 23 + uy * 13, tip[1] - uy * 23 - ux * 13), tip, (tip[0] - ux * 19 - uy * 15, tip[1] - uy * 19 + ux * 15)]
        return (drawn(handmade(points, "arrow", 1.1), ink, 4.2, animate, delay=delay, dur=.22)
                + drawn(self.trace(barbs), ink, 4.2, animate, delay=delay + .2, dur=.1))

    def ground(self, left: float, right: float, y: float) -> str:
        return self.ink(sketched([(left, y), (right, y)], ("ground", round(left)), 1.5, 170), 4)

    def pointer(self, hand: Point, tip: Point) -> str:
        return self.ink(sketched([hand, tip], "pointer", .8, 110), 4.4)

    def tuned(self, scene, pose: str, who: str) -> tuple[str, str]:
        return scene.tune.get("pose", pose), scene.tune.get("figure", who)


XKCD = Xkcd()


def _spoken(scene: Stage, speaker: Figure) -> str:
    """Lead from the sentence, above or to the left, to the speaker's head."""
    x, y = speaker.head
    clear = speaker.height * .135
    if scene.beside:
        return XKCD.tail((-6, y - speaker.height * .06), (x - clear, y - 8), scene.animate, bow=10)
    return XKCD.tail((x - scene.width * .035, 8), (x - 6, y - clear), scene.animate, bow=-12)


@XKCD.stage("hook", share=.60)
def asks_at_the_desk(scene: Stage) -> str:
    """Someone wanders over with the question. Someone else was trying to work."""
    w, h = scene.width, scene.height
    pose, who = XKCD.tuned(scene, "explain", "cueball")
    ground, tall = h - 12, min(h * .84, w * .60, 560)
    speaker = Figure(w * .23, ground, tall, pose, who)
    worker = Figure(w * .60, ground, tall, "sit", "megan" if who != "megan" else "cueball")
    return (XKCD.workstation(worker, scene.animate, delay=.04) + XKCD.person(speaker, scene.animate)
            + XKCD.ground(w * .02, w * .99, ground) + _spoken(scene, speaker))


@XKCD.stage("callout", share=.50)
def speaks(scene: Stage) -> str:
    """One figure delivers the line. The other takes it in."""
    w, h = scene.width, scene.height
    ground, tall = h - 12, min(h * .84, 520)
    pose, who = XKCD.tuned(scene, "explain", "cueball")
    speaker = Figure(w * .33, ground, tall, pose, who)
    listener = Figure(w * .68, ground, tall * .97, "listen", "megan" if who != "megan" else "cueball", facing=-1)
    return (XKCD.person(listener, scene.animate, delay=.04) + XKCD.person(speaker, scene.animate)
            + XKCD.ground(w * .10, w * .92, ground) + _spoken(scene, speaker))


@XKCD.stage("flag", share=.54)
def shrugs(scene: Stage) -> str:
    w, h = scene.width, scene.height
    note = scene.tune.get("note", "* actual mileage may vary")
    ground, tall = h - 84, min((h - 84) * .84, 500)
    pose, who = XKCD.tuned(scene, "shrug", "cueball")
    figure = Figure(w * .46, ground, tall, pose, who)
    return (XKCD.person(figure, scene.animate) + XKCD.ground(w * .18, w * .76, ground) + _spoken(scene, figure)
            + appear(XKCD.text(w * .5, h - 14, note, 38, "grey", span=w * .94, anchor="middle"), .3, scene.animate))


@XKCD.stage("delta", share=.60)
def compares(scene: Stage) -> str:
    """Two columns drawn to scale from zero. Whoever stands on the short one can see the gap."""
    change = Change.read(scene.card)
    if not change or min(change.before, change.after) < 0 or not max(change.before, change.after):
        return ""
    w, h = scene.width, scene.height
    c = XKCD.colors
    ground, room = h - 62, h - 62 - 158
    scale = room / max(change.before, change.after)
    width = min(240.0, w * .25)
    lefts = (w * .20, w * .60)
    parts = []
    tops = [ground - max(8.0, value * scale) for value in (change.before, change.after)]
    for i, (label, fill) in enumerate(((change.before_text, c["bar"]), (change.after_text, c["signal"]))):
        x = lefts[i]
        grow_up = f' style="transform-origin:{x + width / 2:.1f}px {ground:.1f}px;{anim("growY", .4, .08 + i * .12)}"' if scene.animate else ""
        parts.append(XKCD.bar(x, tops[i], width, ground - tops[i], fill, grow_up, data=True))
        parts.append(XKCD.text(x + width / 2, ground + 50, label, 42, span=w * .30, anchor="middle", cls="val"))
    parts.append(XKCD.ground(w * .06, w * .96, ground))
    grew = change.after >= change.before
    short, high = (0, 1) if grew else (1, 0)
    pose, who = XKCD.tuned(scene, "point" if grew else "explain", "cueball")
    note = scene.tune.get("note", change.difference)
    size = min(62.0, w * .42 / (max(1, len(note)) * XKCD.em))
    headroom = tops[short] - 10
    tall = min(330.0, headroom * .82)
    if tall >= 150:
        stand = lefts[short] + width * (.36 if grew else .64), tops[short] - 3
        side = 1 if grew else -1
        aim = lefts[high] + (0 if grew else width), tops[high] + 12
        reach = aim if pose == "point" and stand[1] - tall * .7 > tops[high] else None
        parts.append(XKCD.person(Figure(*stand, tall, pose, who, facing=side, reach=reach), scene.animate, delay=.22))
    middle, half = lefts[high] + width / 2, size * XKCD.em * len(note) / 2
    note_x = max(half, min(w - half, middle))
    baseline = tops[high] - 146 + size
    parts.append(appear(XKCD.text(note_x, baseline, note, size, anchor="middle", cls="val"), .34, scene.animate))
    start = note_x - half * .62, baseline + 20
    parts.append(XKCD.curved_arrow(quadratic(start, (start[0] + 4, tops[high] - 30), (middle - 4, tops[high] - 13), 10), scene.animate))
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
        parts.append(XKCD.ink(XKCD.box(4, y, box, box), 4))
        tick = quadratic((14, y + box * .48), (box * .36, y + box * .78), (box * .42, y + box * .84), 4) + quadratic(
            (box * .44, y + box * .84), (box * .72, y + box * .2), (box * 1.24, y - box * .14), 7)
        parts.append(drawn(handmade(tick, ("tick", i), 1.0), XKCD.colors["ink"], 6.5, scene.animate, delay=.14 + i * .12, dur=.18))
        base = y + box / 2 + size * .34
        parts.append(XKCD.text(box + 40, base, item["text"], size, span=span - box - 220))
        parts.append(appear(XKCD.text(span - 6, base, item["state"], size * .72, "signal" if live else "grey", anchor="end"),
                            .2 + i * .12, scene.animate))
    pose, who = XKCD.tuned(scene, "cheer", "megan")
    left = w * .70 if aside else w * .84
    parts.append(XKCD.ground(left - w * .16, left + w * .16, h - 12))
    parts.append(XKCD.person(Figure(left, h - 12, tall * .88, pose, who), scene.animate, delay=.2))
    if aside and who != "cueball":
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
        body = XKCD.ink(XKCD.box(box[0], box[1], box[2] - box[0], box[3] - box[1]), 4.5, fill=c["wash"] if last else c["paper"])
        middle = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        size = min(76.0, (box[2] - box[0] - 40) / (len(node) * XKCD.em))
        parts.append(appear(body, .06 + i * .12, scene.animate))
        parts.append(appear(XKCD.text(*middle, node, size, anchor="middle", css="dominant-baseline:central"), .08 + i * .12, scene.animate))
        if not last:
            after = boxes[i + 1]
            if scene.wide:
                path = quadratic((box[2] + 10, middle[1]), ((box[2] + after[0]) / 2, middle[1] - 24), (after[0] - 12, middle[1]))
            else:
                path = quadratic((middle[0] - 20, box[3] + 12), (middle[0] + 40, (box[3] + after[1]) / 2), (middle[0], after[1] - 12))
            parts.append(XKCD.curved_arrow(path, scene.animate, delay=.14 + i * .12))
    if not scene.wide:
        pose, who = XKCD.tuned(scene, "point", "megan")
        last_box = boxes[-1]
        tall = min(400.0, h * .5)
        figure = Figure(w * .83, h - 14, tall, pose, who, facing=-1,
                        reach=(last_box[2] + 22, last_box[1] + 30) if pose == "point" else None)
        parts += [XKCD.ground(w * .66, w * .98, h - 14), XKCD.person(figure, scene.animate, delay=.1)]
        if pose == "point":
            parts.append(appear(XKCD.pointer(figure.hand, (last_box[2] + 22, last_box[1] + 30)), .3, scene.animate))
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
        if figure.ground < plot.frame[3] - 5:
            parts.append(XKCD.ground(figure.x - figure.height * .3, figure.x + figure.height * .3, figure.ground))
        parts.append(XKCD.person(figure, plot.animate, delay=.12))
        if pose == "point":
            parts.append(appear(XKCD.pointer(figure.hand, tip), .42, plot.animate))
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
        parts.append(appear(XKCD.text((spot[0] + spot[2]) / 2, spot[3] - size * .24, plot.note, size, anchor="middle"), .5, plot.animate))
        if arrow:
            parts.append(XKCD.curved_arrow(arrow, plot.animate, delay=.56))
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
    room = floor - bottom - 96
    if room < 150 or not plot.note:
        return ""
    pose, who = XKCD.tuned(plot, "stand", "cueball")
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
    baseline = max(bottom + 104 + size, figure.head[1] + size * .3 - (len(lines) - 1) * size * .56)
    note = "".join(XKCD.text(width * .31, baseline + i * size * 1.12, line, size, anchor="middle") for i, line in enumerate(lines))
    edge = width * .31 + max(map(len, lines)) * size * XKCD.em / 2 + 14
    head = figure.head[0] - tall * .15, figure.head[1] - tall * .02
    tail = XKCD.tail((edge, baseline - size * .3 + (len(lines) - 1) * size * .5), head, plot.animate, bow=-10, delay=.4) if head[0] - edge > 26 else ""
    return (XKCD.ground(width * .62, width * .97, floor) + XKCD.person(figure, plot.animate, delay=.1)
            + appear(note, .34, plot.animate) + tail)
