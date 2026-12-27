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


def sketched(points, seed, scale: float = 1.7, length: float = 120.0, *, hold: float = 24.0, step: float = 7.0) -> str:
    """A line as a hand draws it.

    The pen rides a sine wave whose phase moves at an uneven pace, the same walk matplotlib's
    `xkcd()` sketch uses. The wave closes to nothing at every given point, so measured data
    and shared corners stay exact.
    """
    rng = random.Random(str(seed))
    phase = rng.uniform(0, 6.28)
    path = [points[0]]
    for a, b in zip(points, points[1:]):
        size = math.dist(a, b)
        if size < .01:
            continue
        ux, uy = (b[0] - a[0]) / size, (b[1] - a[1]) / size
        count = max(1, round(size / step))
        for i in range(1, count + 1):
            along = size * i / count
            phase += size / count / length * math.tau * 2 ** rng.uniform(-1, 1)
            drift = scale * math.sin(phase) * min(1.0, along / hold, (size - along) / hold)
            path.append((a[0] + ux * along - uy * drift, a[1] + uy * along + ux * drift))
    return smooth(path)


def handmade(points, seed, scale: float = 1.2, length: float = 90.0) -> str:
    """One continuous curve through `points`, wandering along its whole length."""
    points = resample(points, 9.0)
    rng = random.Random(str(seed))
    phase, last = rng.uniform(0, 6.28), len(points) - 1
    path = [points[0]]
    for i in range(1, last):
        (px, py), (x, y), (qx, qy) = points[i - 1:i + 2]
        ux, uy = heading((px, py), (qx, qy))
        phase += math.dist((px, py), (x, y)) / length * math.tau * 2 ** rng.uniform(-1, 1)
        drift = scale * math.sin(phase) * min(1.0, i / 2, (last - i) / 2)
        path.append((x - uy * drift, y + ux * drift))
    return smooth([*path, points[-1]])


def brace(a: Point, b: Point, depth: float) -> str:
    """A filled curly brace from a to b, thick in the arms and fine at the tips, as TeX sets it.

    Its point sits left of the a-to-b direction.
    """
    length = math.dist(a, b)
    ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
    nx, ny = uy, -ux
    bend = min(depth * .95, length / 4)
    arm, pen = depth * .50, depth * .17

    def at(along, out):
        return f"{a[0] + ux * along + nx * out:.1f} {a[1] + uy * along + ny * out:.1f}"

    def half(side):
        """Outer edge from tip to point, then the inner edge back."""
        def p(along, out):
            return at(along if side > 0 else length - along, out)
        mid = length / 2
        out = (f"M {p(0, 0)} C {p(bend * .04, arm * .72)} {p(bend * .45, arm + pen / 2)} {p(bend, arm + pen / 2)} "
               f"L {p(mid - bend, arm + pen / 2)} C {p(mid - bend * .42, arm + pen / 2)} {p(mid - bend * .06, depth * .80)} {p(mid, depth)} ")
        back = (f"C {p(mid + pen * .1, depth * .66)} {p(mid - bend * .40, arm - pen / 2)} {p(mid - bend, arm - pen / 2)} "
                f"L {p(bend, arm - pen / 2)} C {p(bend * .52, arm - pen / 2)} {p(bend * .16, arm * .56)} {p(0, 0)} Z")
        return out + back

    return f"{half(1)} {half(-1)}"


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


def monotone(points) -> str:
    """A smooth path through every point that never rises above or dips below its neighbors."""
    if len(points) < 3 or any(b[0] <= a[0] for a, b in zip(points, points[1:])):
        return straight(points)
    slopes = [(b[1] - a[1]) / (b[0] - a[0]) for a, b in zip(points, points[1:])]
    tangents = [slopes[0], *(0.0 if a * b <= 0 else 2 * a * b / (a + b) for a, b in zip(slopes, slopes[1:])), slopes[-1]]
    out = [f"M {points[0][0]:.1f} {points[0][1]:.1f}"]
    for (ax, ay), (bx, by), before, after in zip(points, points[1:], tangents, tangents[1:]):
        third = (bx - ax) / 3
        out.append(f"C {ax + third:.1f} {ay + before * third:.1f} {bx - third:.1f} {by - after * third:.1f} {bx:.1f} {by:.1f}")
    return " ".join(out)
