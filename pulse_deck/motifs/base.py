"""The motif contract, the neutral motif and the scene descriptions passed to renderers."""
from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from typing import Callable, Mapping

from ..motion import OUT_EASE, anim_num_attrs, parse_numeric_display
from ..styles import STYLES
from .draw import straight, text_node

Point = tuple[float, float]
Box = tuple[float, float, float, float]


@dataclass(frozen=True)
class Stage:
    """A narrative scene's drawing area, in frame pixels."""
    role: str
    card: Mapping
    width: float
    height: float
    animate: bool = True
    seconds: float = 2.0
    beside: bool = False  # the words sit to the left instead of above

    @property
    def tune(self) -> Mapping:
        return self.card.get("motif") or {}

    @property
    def wide(self) -> bool:
        return self.width > self.height * 1.7


@dataclass
class Plot:
    """A finished chart and the reading its annotation should explain."""
    role: str
    card: Mapping
    frame: Box
    canvas: tuple[float, float]
    focus: Point
    focus_value: str
    base: Point
    base_value: str
    note: str
    difference: str
    segments: list[tuple[Point, Point]] = field(default_factory=list)
    taken: list[Box] = field(default_factory=list)
    readings: list[tuple[float, str, str]] = field(default_factory=list)
    focus_label: Box | None = None
    animate: bool = True

    @property
    def tune(self) -> Mapping:
        return self.card.get("motif") or {}


@dataclass(frozen=True)
class Cast:
    share: float
    draw: Callable[[Stage], str]
    owns_content: bool


class Motif:
    """Neutral drawing rules. A style subclasses the marks and registers its scenes.

    `stage` registers a drawing for narrative roles. `annotates` registers an explanation
    for chart roles. A role without a registration keeps Pulse's plain layout.
    """

    name: str | None = None
    illustrated = False
    tabulates = False  # the annotation prints every reading, so points need no labels
    freehand = False
    line_scale = 1.0
    em = 0.6
    capitals = False  # lettering is set in capitals, which run wider
    lift = 0.0  # height a bar's top face adds above its measured edge
    inset = 0  # room between a drawn panel border and the content
    brackets = False  # the annotation fills the right margin, so point labels keep out of it
    bracket_top = 90.0  # how far below the plot's top edge that margin starts to fill
    options: Mapping[str, tuple[str, ...]] = {}

    def __init__(self):
        self.casts: dict[str, Cast] = {}
        self.annotations: dict[str, Callable[[Plot], str]] = {}

    @property
    def colors(self) -> Mapping[str, str]:
        return STYLES[self.name].colors

    @property
    def font(self) -> str:
        return STYLES[self.name].font

    def stage(self, *roles: str, share: float, owns_content: bool = False):
        def register(draw):
            for role in roles:
                self.casts[role] = Cast(share, draw, owns_content)
            return draw
        return register

    def annotates(self, *roles: str):
        def register(draw):
            for role in roles:
                self.annotations[role] = draw
            return draw
        return register

    def casting(self, card: Mapping) -> Cast | None:
        """The registered drawing for a scene, unless its author opted out."""
        if (card.get("motif") or {}).get("off") or card.get("plate"):
            return None
        return self.casts.get(card["type"])

    def cast(self, stage: Stage) -> str:
        chosen = self.casting(stage.card)
        drawing = chosen.draw(stage) if chosen else ""
        if not drawing:
            return ""
        return (f"<svg class='cast motif-{self.name}' viewBox='0 0 {stage.width:.0f} {stage.height:.0f}' "
                f"width='{stage.width:.0f}' height='{stage.height:.0f}' aria-hidden='{str(not chosen.owns_content).lower()}'>"
                f"{drawing}</svg>")

    def annotate(self, plot: Plot) -> str:
        draw = self.annotations.get(plot.role)
        if not draw or plot.tune.get("off"):
            return ""
        if plot.tune.get("note"):
            plot = replace(plot, note=plot.tune["note"])
        return draw(plot)

    def explains(self, role: str, card: Mapping) -> bool:
        return role in self.annotations and not (card.get("motif") or {}).get("off")

    def pads(self, role: str, width: float, height: float, default: tuple) -> tuple:
        """Left, right, top and bottom chart padding, including room for annotations."""
        return default

    def backdrop(self, width: int, height: int, panel: Box, seed: int = 0) -> str:
        """The page itself: paper, blackboard or studio."""
        return ""

    def text(self, x: float, y: float, value: str, size: float, color: str = "ink", *, span: float | None = None,
             anchor: str = "start", weight: int | None = None, css: str = "", cls: str = "") -> str:
        if self.capitals and "val" not in cls.split():
            value = _capitals(value)
        if span:
            size = min(size, span / max(1, len(str(value)) * self.em))
        return text_node(x, y, value, size, self.colors.get(color, color), anchor=anchor, weight=weight, css=css, cls=cls)

    def counting(self, x: float, y: float, value: str, size: float, color: str = "ink", *, start: float = 0.0,
                 animate: bool = True, delay: float = 0.1, **kwargs) -> str:
        """A number that counts up and settles on its exact measured text."""
        node = self.text(x, y, value, size, color, cls="val", **kwargs)
        if animate and parse_numeric_display(value):
            node = node.replace("<text ", f"<text{anim_num_attrs(value, start=start, dur=.5, delay=delay)} ", 1)
        return node

    # Vector marks shared by charts and educational diagrams.

    def trace(self, points: list[Point]) -> str:
        return straight(points)

    def svg_css(self) -> str:
        return ""

    def axes(self, left, top, width, height, *, xticks=(), yticks=()) -> str:
        return ""

    def bar(self, x, y, width, height, fill, attrs="", *, data=False) -> str:
        return f'<rect x="{x:.1f}" y="{y:.1f}" width="{width:.1f}" height="{height:.1f}" fill="{fill}"{attrs}/>'

    def cell(self, x, y, width, height, fill, ink) -> str:
        return (f"<rect class='cell' x='{x:.1f}' y='{y:.1f}' width='{width:.1f}' height='{height:.1f}' fill='{fill}' "
                f"stroke='{ink}' stroke-opacity='0.14' stroke-width='1.5'/>")

    def ribbon(self, points: list[Point], color: str, floor: float, animate: bool = True) -> str:
        """Depth or shading drawn under a trend line."""
        return ""

    def map_pin(self, x, y, width, height, color):
        """Unstyled route annotations use a text halo alone."""
        return ""

    def delta_arrow(self) -> str:
        return "→"


def _capitals(value) -> str:
    """A unit after a number keeps its case."""
    return re.sub(r"(\d[\d.,]*\s)([^\s\d]+)|[^\d]+", lambda m: m[0] if m[1] else m[0].upper(), str(value))


def anim(name: str, dur: float, delay: float = 0.0, ease: str = OUT_EASE) -> str:
    return f"animation:{name} {dur:.3f}s {ease} {delay:.3f}s both;"


def appear(content: str, delay: float, animate: bool, *, effect: str = "fadeIn", dur: float = 0.26, origin: Point | None = None) -> str:
    if not animate:
        return f"<g>{content}</g>"
    pivot = f"transform-origin:{origin[0]:.1f}px {origin[1]:.1f}px;" if origin else ""
    return f'<g style="{pivot}{anim(effect, dur, delay)}">{content}</g>'


def drawn(d: str, color: str, weight: float, animate: bool, *, delay: float = 0.0, dur: float = 0.4,
          extra: str = "") -> str:
    """A stroke that draws itself once and then holds."""
    if not animate:
        return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{weight:g}" stroke-linecap="round" stroke-linejoin="round"{extra}/>'
    return (f'<path d="{d}" pathLength="1" fill="none" stroke="{color}" stroke-width="{weight:g}" stroke-linecap="round" '
            f'stroke-linejoin="round" style="stroke-dasharray:1.002 1.1;{anim("drawInk", dur, delay)}"{extra}/>')


@dataclass(frozen=True)
class Change:
    """A delta read as numbers, or None when either side is not numeric."""
    before: float
    after: float
    before_text: str
    after_text: str
    difference: str
    percent: str

    @classmethod
    def read(cls, card: Mapping) -> "Change | None":
        unit = str(card.get("unit", ""))
        joined = unit if unit in ("%", "x", "X") or not unit else f" {unit}"
        first, last = (parse_numeric_display(str(card.get(key, ""))) for key in ("before", "after"))
        if not first or not last:
            return None
        gap = last[0] - first[0]
        places = max(first[1], last[1])
        shown = f"{abs(gap):.{places}f}"
        if "." in shown:
            shown = shown.rstrip("0").rstrip(".")
        return cls(first[0], last[0], f"{card['before']}{joined}", f"{card['after']}{joined}",
                   signed(gap, f"{shown}{joined}"), percent(first[0], last[0]))


def percent(before: float, after: float) -> str:
    if before <= 0:
        return ""
    change = (after - before) / before * 100
    return signed(change, f"{abs(change):.1f}%".replace(".0%", "%"))


def signed(value: float, shown: str) -> str:
    """Prefix an already formatted magnitude with a typographic sign."""
    return ("+" if value > 0 else "\u2212" if value < 0 else "") + shown


PLAIN = Motif()

__all__ = ["Box", "Cast", "Change", "Motif", "PLAIN", "Plot", "Point", "Stage", "anim", "appear", "drawn", "percent", "signed"]
