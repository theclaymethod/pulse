"""Minimal comic figures: named poses on a jointed body, drawn with a wandering pen.

Coordinates are fractions of a standing figure's height. The feet sit on y = 0 and up is
positive. A pose moves joints. A character changes only the head. Adding either is one entry.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache

from .draw import handmade, quadratic, sketched
from .layout import distance_to

Joint = tuple[float, float]

HEAD = (.004, .876)
RADIUS = .094  # tall radius of a slightly narrow head
NARROW = .9
HIP = (0.0, .405)
COLLAR = .20  # where the arms leave the spine, measured from the chin
RAISED = ((.14, .60), (.215, .77))


@dataclass(frozen=True)
class Pose:
    """Each limb is (bend, end). `left` and `right` are the viewer's left and right."""
    left_arm: tuple[Joint, Joint]
    right_arm: tuple[Joint, Joint]
    left_leg: tuple[Joint, Joint] = ((-.040, .20), (-.092, 0.0))
    right_leg: tuple[Joint, Joint] = ((.052, .21), (.088, 0.0))
    head: Joint = HEAD
    hip: Joint = HIP
    sway: float = .010  # how far the spine bows toward the viewer's right
    square: bool = False  # knees and elbows keep their corners


POSES = {
    "stand": Pose(((-.070, .57), (-.078, .405)), ((.082, .57), (.074, .40)), sway=.012),
    "explain": Pose(((-.082, .575), (-.066, .415)), ((.095, .570), (.232, .672)), head=(.030, .872), hip=(-.012, .405), sway=-.004,
                    left_leg=((-.056, .21), (-.118, 0.0)), right_leg=((.036, .21), (.070, 0.0))),
    "point": Pose(((-.082, .575), (-.066, .415)), ((.130, .680), (.290, .755)), head=(.022, .874), hip=(-.010, .405), sway=-.004),
    "shrug": Pose(((-.118, .555), (-.252, .655)), ((.128, .560), (.262, .665)), head=(.026, .862), sway=.012,
                  left_leg=((-.048, .21), (-.100, 0.0))),
    "think": Pose(((-.110, .560), (.055, .555)), ((.150, .575), (.078, .752)), head=(.018, .872), hip=(-.012, .405), sway=.006),
    "cheer": Pose(((-.115, .790), (-.170, .985)), ((.120, .785), (.196, .970)), head=(-.004, .880), sway=.014,
                  left_leg=((-.075, .215), (-.158, 0.0)), right_leg=((.066, .22), (.150, 0.0))),
    "check": Pose(((-.082, .575), (-.066, .415)), ((.110, .565), (.225, .690)), head=(.028, .870), hip=(-.010, .405)),
    "listen": Pose(((-.062, .575), (-.050, .405)), ((.078, .575), (.052, .420)), head=(.020, .872), hip=(-.012, .405), sway=.004),
    "sit": Pose(((.060, .420), (.205, .452)), ((.085, .435), (.238, .458)), head=(.052, .772), hip=(-.050, .290), sway=-.014,
                left_leg=((.142, .300), (.118, 0.0)), right_leg=((.165, .292), (.176, 0.0)), square=True),
}
@lru_cache(maxsize=None)
def _spine(pose: str) -> tuple[Joint, ...]:
    shape = POSES[pose]
    chin = shape.head[0], shape.head[1] - RADIUS
    middle = (chin[0] + shape.hip[0]) / 2 + shape.sway * 2, (chin[1] + shape.hip[1]) / 2
    return tuple(quadratic(chin, middle, shape.hip, 10))


FIGURES = ("cueball", "megan", "ponytail", "blackhat")


@dataclass(frozen=True)
class Figure:
    """A placed figure. Facing -1 mirrors the pose."""
    x: float
    ground: float
    height: float
    pose: str = "stand"
    who: str = "cueball"
    facing: int = 1
    reach: Joint | None = None

    def at(self, joint: Joint) -> Joint:
        return self.x + joint[0] * self.height * self.facing, self.ground - joint[1] * self.height

    @property
    def weight(self) -> float:
        return max(3.6, self.height * .0165)

    @property
    def head(self) -> Joint:
        return self.at(POSES[self.pose].head)

    @property
    def shoulder(self) -> Joint:
        return self.at(_spine(self.pose)[round(COLLAR * 10)])

    @property
    def overhead(self) -> bool:
        """Whether a straight arm to the target would cross the face, so the hand is held out to the side."""
        return bool(self.reach) and distance_to(self.head, self.shoulder, self.reach) < self.height * RADIUS * 1.25

    @property
    def hand(self) -> Joint:
        """The gesturing hand, straightened toward `reach` when the figure has a target."""
        if not self.reach:
            return self.at(POSES[self.pose].right_arm[1])
        if self.overhead:
            return self.at(RAISED[1])
        x, y = self.shoulder
        angle = math.atan2(self.reach[1] - y, self.reach[0] - x)
        return x + math.cos(angle) * self.height * .30, y + math.sin(angle) * self.height * .30

    @property
    def box(self) -> tuple[float, float, float, float]:
        half = self.height * .18
        return self.x - half, self.ground - self.height, self.x + half, self.ground

    def strokes(self, seed) -> list[str]:
        pose = POSES[self.pose]
        wander, pace = self.height * .0032, self.height * .42

        def limb(name, start, bend, end):
            # Most of the way to a smooth arc. A little of the joint stays, so elbows and knees read.
            corner = .86 if pose.square else .34
            curve = quadratic(start, bend, end, 8)
            jointed = [(start[0] + (bend[0] - start[0]) * i / 4, start[1] + (bend[1] - start[1]) * i / 4) for i in range(4)] + [
                (bend[0] + (end[0] - bend[0]) * i / 4, bend[1] + (end[1] - bend[1]) * i / 4) for i in range(5)]
            return handmade([(p[0] + (q[0] - p[0]) * corner, p[1] + (q[1] - p[1]) * corner) for p, q in zip(curve, jointed)],
                            (seed, name), wander, pace)

        hip, shoulder = self.at(pose.hip), self.shoulder
        parts = [handmade([self.at(p) for p in _spine(self.pose)], (seed, "spine"), wander, pace)]
        for name, joints in (("left-leg", pose.left_leg), ("right-leg", pose.right_leg)):
            parts.append(limb(name, hip, *map(self.at, joints)))
        parts.append(limb("left-arm", shoulder, *map(self.at, pose.left_arm)))
        if self.reach:
            hand = self.hand
            middle = self.at(RAISED[0]) if self.overhead else ((shoulder[0] + hand[0]) / 2, (shoulder[1] + hand[1]) / 2 + self.height * .026)
            parts.append(limb("right-arm", shoulder, middle, hand))
        else:
            parts.append(limb("right-arm", shoulder, *map(self.at, pose.right_arm)))
        return parts

    def head_path(self, seed) -> str:
        """A quick ellipse that overshoots its own start, as a pen does."""
        x, y = self.head
        tall, wide = self.height * RADIUS, self.height * RADIUS * NARROW
        ring = [(x + wide * math.cos(a) * (1 + .018 * math.sin(2 * a + 1)), y + tall * math.sin(a) * (1 + .014 * math.cos(3 * a)))
                for a in (math.radians(-64 + i * 368 / 28) for i in range(29))]
        return handmade(ring, (seed, "head"), self.height * .0022, self.height * .3)

    def _on_head(self, path: str) -> str:
        """Place a path written in head radii, with +x toward the way the figure faces."""
        x, y = self.head
        r, numbers, out = self.height * RADIUS, [], []
        for token in path.split():
            if token.isalpha():
                out.append(token)
                continue
            numbers.append(float(token))
            if len(numbers) == 2:
                out.append(f"{x + numbers[0] * r * self.facing:.1f} {y + numbers[1] * r:.1f}")
                numbers = []
        return " ".join(out)

    def headwear(self, ink: str, paper: str) -> str:
        weight = self.weight
        if self.who == "megan":
            # A dark bob: fringe across the brow, the back falling to the shoulder.
            hair = self._on_head("M .86 -.50 C .62 -1.20 -.30 -1.36 -.84 -.92 C -1.30 -.52 -1.22 .30 -1.30 .92 C -1.34 1.22 -1.36 1.38 -1.46 1.56 "
                                 "C -1.12 1.52 -.86 1.40 -.70 1.16 C -.62 1.30 -.58 1.34 -.46 1.42 C -.42 1.02 -.60 .72 -.62 .28 "
                                 "C -.62 -.06 -.42 -.32 -.16 -.52 C .18 -.38 .52 -.36 .86 -.50 Z")
            return f'<path d="{hair}" fill="{ink}" stroke="{ink}" stroke-width="{weight * .5:.1f}"/>'
        if self.who == "ponytail":
            cap = self._on_head("M .82 -.44 C .30 -.40 -.20 -.52 -.52 -.70 C -.70 -.42 -.84 -.20 -.92 .10")
            tail = self._on_head("M -.80 -.62 C -1.24 -.92 -1.78 -.60 -1.80 .04 C -1.82 .52 -1.98 .80 -2.16 1.00 C -1.70 1.02 -1.34 .62 -1.30 .10 C -1.28 -.20 -1.12 -.34 -.88 -.30")
            strand = self._on_head("M -1.12 -.52 C -1.50 -.40 -1.52 .10 -1.62 .52")
            return (f'<path d="{tail}" fill="{paper}"/><path d="{cap}"/><path d="{strand}" stroke-width="{weight * .7:.1f}"/>')
        if self.who == "blackhat":
            hat = self._on_head("M -1.52 -.50 C -.60 -.62 .60 -.62 1.52 -.46 L 1.50 -.62 C 1.20 -.68 .96 -.70 .84 -.72 L .78 -1.34 C .30 -1.42 -.34 -1.42 -.80 -1.36 "
                                "L -.86 -.74 C -1.06 -.72 -1.30 -.70 -1.52 -.66 Z")
            return f'<path d="{hat}" fill="{ink}" stroke="{ink}" stroke-width="{weight * .6:.1f}"/>'
        return ""

    def draw(self, seed, ink: str, paper: str) -> str:
        """Ink over a wider pass of paper, so the figure cuts cleanly through anything behind it."""
        weight = self.weight
        strokes = "".join(f'<path d="{d}"/>' for d in self.strokes(seed))
        head = self.head_path(seed)
        return (f'<g class="figure" fill="none" stroke-linecap="round" stroke-linejoin="round">'
                f'<g stroke="{paper}" stroke-linecap="butt" stroke-width="{weight + 11:.1f}">{strokes}<path d="{head}"/></g>'
                f'<g stroke="{ink}" stroke-width="{weight:.1f}">{strokes}<path d="{head}" fill="{paper}"/>{self.headwear(ink, paper)}</g></g>')


def desk(x: float, ground: float, height: float, facing: int = 1) -> list[str]:
    """Strokes for a table, an open laptop and a chair around a seated figure at `x`."""
    seat = Figure(x, ground, height, facing=facing)
    lines = (((.135, .405), (.62, .408)), ((.585, .405), (.592, 0.0)), ((.262, .403), (.258, 0.0)),  # table
             ((.215, .421), (.358, .419), (.430, .600)),  # laptop
             ((-.150, .270), (.085, .268)), ((-.128, .270), (-.162, .540)), ((-.118, .268), (-.142, 0.0)), ((.062, .268), (.070, 0.0)))  # chair
    return [sketched([seat.at(p) for p in line], ("desk", i), height * .0028, height * .45) for i, line in enumerate(lines)]


__all__ = ["FIGURES", "Figure", "POSES", "RADIUS", "desk"]
