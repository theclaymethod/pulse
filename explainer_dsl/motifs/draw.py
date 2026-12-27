"""Seeded vector geometry with no style of its own."""
from __future__ import annotations

import math
import random
from html import escape

Point = tuple[float, float]


def straight(points) -> str:
    return "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in points) if points else ""


def quadratic(a: Point, control: Point, b: Point, steps: int = 14) -> list[Point]:
    return [((1 - t) ** 2 * a[0] + 2 * (1 - t) * t * control[0] + t * t * b[0],
             (1 - t) ** 2 * a[1] + 2 * (1 - t) * t * control[1] + t * t * b[1])
            for t in (i / steps for i in range(steps + 1))]


def smooth(points) -> str:
    """A Catmull-Rom path through every point."""
    if len(points) < 3:
        return straight(points)
    out = [f"M {points[0][0]:.1f} {points[0][1]:.1f}"]
    padded = [points[0], *points, points[-1]]
    for p, a, b, q in zip(padded, padded[1:], padded[2:], padded[3:]):
        c = a[0] + (b[0] - p[0]) / 6, a[1] + (b[1] - p[1]) / 6
        d = b[0] - (q[0] - a[0]) / 6, b[1] - (q[1] - a[1]) / 6
        out.append(f"C {c[0]:.1f} {c[1]:.1f} {d[0]:.1f} {d[1]:.1f} {b[0]:.1f} {b[1]:.1f}")
    return " ".join(out)


def resample(points, spacing: float) -> list[Point]:
    found = [points[0]]
    for a, b in zip(points, points[1:]):
        count = max(1, round(math.dist(a, b) / spacing))
        found += [(a[0] + (b[0] - a[0]) * i / count, a[1] + (b[1] - a[1]) * i / count) for i in range(1, count + 1)]
    return found


def inked(points, seed, amount: float = 1.2, spacing: float = 22.0) -> str:
    """One pen pass. The hand drifts between the ends and always lands on them."""
    points = resample(points, spacing)
    rng = random.Random(str(seed))
    phase, other = rng.uniform(0, 6.28), rng.uniform(0, 6.28)
    last = max(1, len(points) - 1)
    drifted = []
    for i, (x, y) in enumerate(points):
        settle = min(1.0, i / 2, (last - i) / 2)
        drifted.append((x + settle * amount * (math.sin(phase + i * .9) + rng.uniform(-.45, .45)),
                        y + settle * amount * (math.cos(other + i * .7) + rng.uniform(-.45, .45))))
    return smooth(drifted)


def brace(a: Point, b: Point, depth: float) -> str:
    """A curly brace from a to b whose tip points left of the a-to-b direction."""
    length = math.dist(a, b)
    ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
    nx, ny = uy, -ux
    bend = min(depth * .5, length / 4)

    def at(along, out):
        return f"{a[0] + ux * along + nx * out:.1f} {a[1] + uy * along + ny * out:.1f}"

    mid, half = length / 2, depth / 2
    return (f"M {at(0, 0)} C {at(0, half * .8)} {at(bend * .5, half)} {at(bend * 1.4, half)} "
            f"L {at(mid - bend * 1.4, half)} C {at(mid - bend * .5, half)} {at(mid - bend * .1, half * 1.25)} {at(mid, depth)} "
            f"C {at(mid + bend * .1, half * 1.25)} {at(mid + bend * .5, half)} {at(mid + bend * 1.4, half)} "
            f"L {at(length - bend * 1.4, half)} C {at(length - bend * .5, half)} {at(length, half * .8)} {at(length, 0)}")


def heading(a: Point, b: Point) -> tuple[float, float]:
    length = math.dist(a, b) or 1.0
    return (b[0] - a[0]) / length, (b[1] - a[1]) / length


def arrowhead(tip: Point, toward: tuple[float, float], size: float, spread: float = .5) -> list[Point]:
    """The three points of an open arrowhead ending at `tip`."""
    ux, uy = toward
    back = tip[0] - ux * size, tip[1] - uy * size
    return [(back[0] - uy * size * spread, back[1] + ux * size * spread), tip,
            (back[0] + uy * size * spread, back[1] - ux * size * spread)]


def text_node(x, y, value, size, color, *, anchor="start", weight=None, css="", cls="") -> str:
    bold = f' font-weight="{weight}"' if weight else ""
    style = f' style="{css}"' if css else ""
    named = f' class="{cls}"' if cls else ""
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size:.1f}" text-anchor="{anchor}" fill="{color}"'
            f'{bold}{named}{style}>{escape(str(value))}</text>')
