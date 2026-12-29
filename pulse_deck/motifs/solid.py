"""Lit solids in true perspective, drawn as SVG faces that a slow camera can orbit.

World units are arbitrary, y is up, and the subject sits around the origin. Faces are stored in
painter's order for a camera between 0 and 90 degrees of yaw, so an orbit inside that quarter
never needs to sort. A point on the vertical axis stays put on screen while everything turns.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from html import escape
from typing import Callable

Point = tuple[float, float]
Vertex = tuple[float, float, float]

KEY = (-.42, .84, -.34)  # toward the key light: high, to the viewer's left


def mix(a: str, b: str, t: float) -> str:
    t = max(0.0, min(1.0, t))
    return "#" + "".join(f"{round(int(a[i:i + 2], 16) * (1 - t) + int(b[i:i + 2], 16) * t):02x}" for i in (1, 3, 5))


def lit(color: str, amount: float) -> str:
    """Matte shading: toward a warm black in shade, toward a warm white where the light grazes."""
    return mix("#0c0a09", color, amount / .8) if amount < .8 else mix(color, "#fff3dc", (amount - .8) * .9)


@dataclass(frozen=True)
class Camera:
    center: Point  # where the world origin lands on screen
    scale: float
    yaw: float = 38.0
    pitch: float = 27.0
    distance: float = 5.2

    def project(self, vertex: Vertex, yaw: float | None = None) -> Point:
        turn, tip = math.radians(self.yaw if yaw is None else yaw), math.radians(self.pitch)
        x, y, z = vertex
        side, deep = x * math.cos(turn) - z * math.sin(turn), x * math.sin(turn) + z * math.cos(turn)
        rise, deep = y * math.cos(tip) + deep * math.sin(tip), deep * math.cos(tip) - y * math.sin(tip)
        size = self.scale * self.distance / (self.distance + deep)
        return self.center[0] + side * size, self.center[1] - rise * size


@dataclass
class Solid:
    camera: Camera
    vertices: list[Vertex] = field(default_factory=list)
    faces: list[tuple[list[int], str]] = field(default_factory=list)  # (vertex indices, svg attributes)

    def add(self, points: list[Vertex], attributes: str) -> None:
        start = len(self.vertices)
        self.vertices += [tuple(round(v, 4) for v in p) for p in points]
        self.faces.append((list(range(start, len(self.vertices))), attributes))

    def face(self, points: list[Vertex], color: str, *, edge: str | None = None, opacity: float = 1.0) -> None:
        (ax, ay, az), (bx, by, bz), (cx, cy, cz) = points[0], points[1], points[-1]
        u, v = (bx - ax, by - ay, bz - az), (cx - ax, cy - ay, cz - az)
        n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        size = math.hypot(*n) or 1.0
        dot = abs(sum(a * b for a, b in zip(n, KEY))) / size
        # Upright faces turned from the key take only the fill light.
        fill = lit(color, .16 + .86 * dot)
        self.add(points, f'fill="{fill}" stroke="{edge or fill}" stroke-width="{1.1 if edge else .9}" stroke-linejoin="round"' + (f' fill-opacity="{opacity}"' if opacity < 1 else ""))

    def line(self, points: list[Vertex], color: str, weight: float, *, opacity: float = 1.0, extra: str = "") -> None:
        self.add(points, f'fill="none" stroke="{color}" stroke-width="{weight}" stroke-opacity="{opacity}" stroke-linecap="round" stroke-linejoin="round"{extra}')

    def slab(self, half: float, top: float, thick: float, color: str, *, grid: int = 0) -> None:
        """A flat plate centered on the axis, with its two near sides and a soft highlight on the lit edges."""
        low, d = top - thick, half
        near, left, right, far = (-half, -d), (-half, d), (half, -d), (half, d)
        self.face([(left[0], top, left[1]), (near[0], top, near[1]), (near[0], low, near[1]), (left[0], low, left[1])], color)
        self.face([(near[0], top, near[1]), (right[0], top, right[1]), (right[0], low, right[1]), (near[0], low, near[1])], color)
        self.face([(near[0], top, near[1]), (left[0], top, left[1]), (far[0], top, far[1]), (right[0], top, right[1])], color)
        for k in range(1, grid):
            at = 2 * k / grid - 1
            for a, b in (((at * half, top, -d), (at * half, top, d)), ((-half, top, at * d), (half, top, at * d))):
                self.line([a, b], "#fff3dc", 1.2, opacity=.20)
        self.line([(left[0], top, left[1]), (far[0], top, far[1]), (right[0], top, right[1])], "#fff3dc", 1.2, opacity=.30)
        self.line([(left[0], top, left[1]), (near[0], top, near[1]), (right[0], top, right[1])], "#fff3dc", 2.4, opacity=.86)
        self.line([(near[0], top, near[1]), (near[0], low, near[1])], "#fff3dc", 1.4, opacity=.34)

    def terrain(self, height: Callable[[float, float], float], tint: Callable[[float], str], *, cells: int = 28, base: float = -.42, wall: str = "#3a342d") -> None:
        """A surface cut from a solid block: shaded cells under a fine wireframe, then the two near walls."""
        steps = [2 * i / cells - 1 for i in range(cells + 1)]
        for i in reversed(range(cells)):
            for j in reversed(range(cells)):
                corners = [(steps[i], steps[j]), (steps[i], steps[j + 1]), (steps[i + 1], steps[j + 1]), (steps[i + 1], steps[j])]
                points = [(x, height(x, z), z) for x, z in corners]
                color = tint(sum(p[1] for p in points) / 4)
                self.face(points, color, edge=mix(color, "#fff3dc", .30))
        for rim in ([(-1.0, height(-1, z), z) for z in reversed(steps)], [(x, height(x, -1), -1.0) for x in steps]):
            foot = [(p[0], base, p[2]) for p in reversed(rim)]
            shade = .34 if rim[0][0] == rim[-1][0] else .20
            self.add([*rim, *foot], f'fill="{lit(wall, shade + .3)}" stroke="{lit(wall, shade + .3)}" stroke-width="1"')
            self.line(rim, "#fff3dc", 2.4, opacity=.9)
        self.line([(-1.0, height(-1, -1), -1.0), (-1.0, base, -1.0)], "#fff3dc", 1.4, opacity=.32)

    def svg(self, *, sweep: float = 0.0, seconds: float = 0.0) -> str:
        """The faces at rest. With a sweep, the camera eases through that many degrees around the axis."""
        def path(indices, yaw):
            points = [self.camera.project(self.vertices[i], yaw) for i in indices]
            return "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in points)

        live = ""
        if sweep:
            c = self.camera
            spec = {"v": [v for vertex in self.vertices for v in vertex], "n": [len(f[0]) for f in self.faces], "at": [round(v, 2) for v in c.center],
                    "scale": round(c.scale, 2), "yaw": c.yaw, "pitch": c.pitch, "distance": c.distance, "sweep": sweep, "seconds": round(seconds, 3)}
            live = f' data-orbit="{escape(json.dumps(spec, separators=(",", ":")))}"'
        return f'<g{live}>' + "".join(f'<path d="{path(indices, None)}{"Z" if "fill=\"none\"" not in attributes else ""}" {attributes}/>' for indices, attributes in self.faces) + "</g>"
