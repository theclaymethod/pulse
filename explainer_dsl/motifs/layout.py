"""Find clear space for labels, notes and figures around measured marks."""
from __future__ import annotations

import math

from .base import Box, Point


def overlap(a: Box, b: Box) -> float:
    return max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(0.0, min(a[3], b[3]) - max(a[1], b[1]))


def crossing(box: Box, p: Point, q: Point) -> float:
    """Length of segment p-q inside `box` (Liang-Barsky clipping)."""
    dx, dy = q[0] - p[0], q[1] - p[1]
    enter, leave = 0.0, 1.0
    for step, near, far in ((dx, box[0] - p[0], box[2] - p[0]), (dy, box[1] - p[1], box[3] - p[1])):
        if step == 0:
            if near > 0 or far < 0:
                return 0.0
            continue
        first, last = sorted((near / step, far / step))
        enter, leave = max(enter, first), min(leave, last)
    return max(0.0, leave - enter) * math.hypot(dx, dy)


def intersects(a: Point, b: Point, c: Point, d: Point) -> bool:
    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0


def distance_to(point: Point, a: Point, b: Point) -> float:
    """Distance from a point to segment a-b."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = max(0.0, min(1.0, ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / (dx * dx + dy * dy or 1.0)))
    return math.dist(point, (a[0] + dx * t, a[1] + dy * t))


def grow(box: Box, by: float) -> Box:
    return box[0] - by, box[1] - by, box[2] + by, box[3] + by


def blocked(box: Box, lines, boxes) -> float:
    return sum(crossing(box, p, q) for p, q in lines) * (box[3] - box[1]) + sum(overlap(box, other) for other in boxes)


def path_blocked(points: list[Point], lines, boxes) -> bool:
    steps = list(zip(points, points[1:]))
    return (any(intersects(p, q, c, d) for p, q in steps for c, d in lines)
            or any(crossing(box, p, q) > 0 for p, q in steps for box in boxes))


def clear_spot(size: tuple[float, float], frame: Box, near: Point, lines, boxes, *, reach: float = 60,
               margin: float = 16) -> Box:
    """The unobstructed box in `frame` whose edge sits closest to `reach` away from `near`."""
    width, height = size
    best, best_cost = None, math.inf
    columns = max(1, round((frame[2] - frame[0] - width) / 24))
    rows = max(1, round((frame[3] - frame[1] - height) / 20))
    for row in range(rows + 1):
        for column in range(columns + 1):
            x = frame[0] + max(0.0, frame[2] - frame[0] - width) * column / columns
            y = frame[1] + max(0.0, frame[3] - frame[1] - height) * row / rows
            box = (x, y, x + width, y + height)
            gap = math.hypot(max(x - near[0], 0, near[0] - box[2]), max(y - near[1], 0, near[1] - box[3]))
            cost = blocked(grow(box, margin), lines, boxes) * 50 + abs(gap - reach)
            if cost < best_cost - 1e-6:
                best, best_cost = box, cost
    return best


def place_label(at: Point, size: tuple[float, float], gap: float, frame: Box, lines, boxes: list[Box]) -> Box:
    """Put a label beside `at` where it stays in `frame` and touches the fewest lines and boxes.

    Candidates run outward from the point, so the first clear spot is also the nearest.
    """
    (cx, cy), (w, h) = at, size
    best, best_cost = None, math.inf
    for reach in (gap, gap + h * 0.6, gap + h * 1.3, gap + h * 2.2):
        for ax, ay in ((0, -1), (1, -1), (-1, -1), (1, 0), (-1, 0), (0, 1), (1, 1), (-1, 1)):
            x = cx + ax * (reach + w / 2) - w / 2 if ay == 0 else cx + ax * (gap / 2 + w / 2) - w / 2
            y = cy + ay * (reach + h / 2) - h / 2
            x = max(frame[0], min(frame[2] - w, x))
            y = max(frame[1], min(frame[3] - h, y))
            box = (x, y, x + w, y + h)
            cost = blocked(box, lines, boxes)
            if cost < best_cost - 1e-6:
                best, best_cost = box, cost
            if best_cost == 0:
                return best
    return best


def two_lines(note: str, room: float) -> list[str]:
    """One line when it fits in `room` characters, otherwise two of similar length."""
    words = note.split()
    if len(note) <= room or len(words) < 2:
        return [note]
    cut = min(range(1, len(words)), key=lambda i: abs(len(" ".join(words[:i])) - len(" ".join(words[i:]))))
    halves = " ".join(words[:cut]), " ".join(words[cut:])
    return [half.strip("· ") for half in halves if half.strip("· ")]


def nice_step(span: float, count: int = 4) -> float:
    """The 1, 2, 2.5 or 5 step that divides `span` into about `count` parts."""
    raw = span / max(1, count)
    scale = 10 ** math.floor(math.log10(raw))
    return next(scale * unit for unit in (1, 2, 2.5, 5, 10) if scale * unit >= raw * .999)
