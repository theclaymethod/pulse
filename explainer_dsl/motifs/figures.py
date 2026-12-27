"""Minimal comic figures: named poses on a jointed body, drawn with a wandering pen.

Coordinates are fractions of the figure's height. The feet sit on y = 0 and up is positive.
A pose moves joints. A character changes only the head. Adding either is one table entry.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .draw import inked, quadratic
from .layout import distance_to

Joint = tuple[float, float]

HEAD = (0.0, .885)
RADIUS = .108
SHOULDER = (0.0, .70)
HIP = (0.0, .40)
RAISED = ((.15, .60), (.225, .78))


@dataclass(frozen=True)
class Pose:
    """Each limb is (bend, end). `left` and `right` are the viewer's left and right."""
    left_arm: tuple[Joint, Joint]
    right_arm: tuple[Joint, Joint]
    left_leg: tuple[Joint, Joint] = ((-.055, .21), (-.115, 0.0))
    right_leg: tuple[Joint, Joint] = ((.055, .21), (.115, 0.0))
    head: Joint = HEAD
    marks: tuple[tuple[Joint, ...], ...] = field(default=())


POSES = {
    "stand": Pose(((-.10, .54), (-.085, .37)), ((.10, .54), (.085, .37))),
    "explain": Pose(((-.15, .56), (-.02, .43)), ((.15, .58), (.30, .74)),
                    marks=(((.30, .74), (.35, .765)), ((.30, .74), (.345, .725)))),
    "point": Pose(((-.15, .56), (-.02, .43)), ((.14, .71), (.29, .77))),
    "shrug": Pose(((-.17, .53), (-.29, .70)), ((.17, .53), (.29, .70)), head=(.018, .872),
                  marks=(((-.29, .70), (-.355, .715)), ((.29, .70), (.355, .715)))),
    "think": Pose(((-.15, .57), (-.01, .47)), ((.21, .70), (.105, .895)), head=(-.012, .885),
                  marks=(((.17, .99), (.205, 1.03)), ((.20, .935), (.25, .95)))),
    "cheer": Pose(((-.17, .80), (-.22, 1.03)), ((.17, .80), (.22, 1.03)),
                  left_leg=((-.08, .22), (-.17, 0.0)), right_leg=((.08, .22), (.17, 0.0))),
    "check": Pose(((-.15, .56), (-.02, .43)), ((.16, .60), (.27, .70))),
    "listen": Pose(((-.11, .54), (-.03, .41)), ((.12, .55), (.04, .41))),
}
FIGURES = ("cueball", "ponytail")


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
        return max(3.6, self.height * .0185)

    @property
    def head(self) -> Joint:
        return self.at(POSES[self.pose].head)

    @property
    def overhead(self) -> bool:
        """Whether a straight arm to the target would cross the face, so the hand is held out to the side."""
        return bool(self.reach) and distance_to(self.head, self.at(SHOULDER), self.reach) < self.height * RADIUS * 1.22

    @property
    def hand(self) -> Joint:
        """The gesturing hand, straightened toward `reach` when the figure has a target."""
        if not self.reach:
            return self.at(POSES[self.pose].right_arm[1])
        if self.overhead:
            return self.at(RAISED[1])
        shoulder = self.at(SHOULDER)
        angle = math.atan2(self.reach[1] - shoulder[1], self.reach[0] - shoulder[0])
        return shoulder[0] + math.cos(angle) * self.height * .31, shoulder[1] + math.sin(angle) * self.height * .31

    @property
    def box(self) -> tuple[float, float, float, float]:
        half = self.height * .19
        return self.x - half, self.ground - self.height, self.x + half, self.ground

    def strokes(self, seed) -> list[str]:
        pose = POSES[self.pose]
        amount = self.height * .0034

        def limb(name, start, bend, end):
            # Halfway between a jointed limb and a smooth arc, so elbows and knees still read.
            curve = quadratic(start, bend, end, 6)
            jointed = [(start[0] + (bend[0] - start[0]) * i / 3, start[1] + (bend[1] - start[1]) * i / 3) for i in range(3)] + [
                (bend[0] + (end[0] - bend[0]) * i / 3, bend[1] + (end[1] - bend[1]) * i / 3) for i in range(4)]
            points = [((p[0] + q[0]) / 2, (p[1] + q[1]) / 2) for p, q in zip(curve, jointed)]
            return inked(points, (seed, name), amount, self.height * .07)

        neck = pose.head[0], pose.head[1] - RADIUS
        parts = [limb("torso", self.at(neck), self.at((.008, .55)), self.at(HIP))]
        for name, (bend, end) in (("left-leg", pose.left_leg), ("right-leg", pose.right_leg)):
            parts.append(limb(name, self.at(HIP), self.at(bend), self.at(end)))
        parts.append(limb("left-arm", self.at(SHOULDER), *map(self.at, pose.left_arm)))
        if self.reach:
            shoulder, hand = self.at(SHOULDER), self.hand
            middle = self.at(RAISED[0]) if self.overhead else ((shoulder[0] + hand[0]) / 2, (shoulder[1] + hand[1]) / 2 + self.height * .02)
            parts.append(limb("right-arm", shoulder, middle, hand))
        else:
            parts.append(limb("right-arm", self.at(SHOULDER), *map(self.at, pose.right_arm)))
            parts += [inked([self.at(p) for p in mark], (seed, i), amount * .5) for i, mark in enumerate(pose.marks)]
        return parts

    def head_path(self, seed) -> str:
        x, y = self.head
        radius = self.height * RADIUS
        ring = [(x + radius * math.cos(a), y + radius * math.sin(a))
                for a in (math.radians(-70 + i * 372 / 26) for i in range(27))]
        return inked(ring, (seed, "head"), self.height * .0028, self.height * .06)

    def hair_path(self) -> str:
        """A swept cap and a tied tail, both behind the direction she faces."""
        x, y = self.head
        r, f = self.height * RADIUS, self.facing

        def p(u, v):
            return f"{x + u * r * f:.1f} {y + v * r:.1f}"

        return (f"M {p(1.0, -.36)} C {p(.72, -1.3)} {p(-.72, -1.42)} {p(-1.08, -.42)} "
                f"C {p(-1.5, -.62)} {p(-2.02, -.1)} {p(-1.9, 1.12)} C {p(-1.72, .74)} {p(-1.5, .46)} {p(-1.1, .1)} "
                f"C {p(-.98, .3)} {p(-.94, .36)} {p(-.86, .44)} C {p(-.78, -.1)} {p(-.3, -.52)} {p(1.0, -.36)} Z")

    def draw(self, seed, ink: str, paper: str) -> str:
        weight = self.weight
        strokes = "".join(f'<path d="{d}"/>' for d in self.strokes(seed))
        hair = f'<path d="{self.hair_path()}" fill="{ink}" stroke="none"/>' if self.who == "ponytail" else ""
        return (f'<g class="figure" fill="none" stroke="{ink}" stroke-width="{weight:.1f}" stroke-linecap="round" stroke-linejoin="round">'
                f'{strokes}<path d="{self.head_path(seed)}" fill="{paper}"/>{hair}</g>')
