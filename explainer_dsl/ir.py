from __future__ import annotations

import math
from dataclasses import dataclass, field

from .diagnostics import Span
from .education import TEMPLATES

ASPECTS = ("1:1", "9:16", "16:9")
ALL_TARGETS = ("square", "reel", "landscape", "essay", "sheet")
WPM_RANGE = (220, 310)
DEFAULT_TEMPO = 1.65
# Measured from renderer receipts: 289 wpm at 1.65x, 316 wpm at 1.75x, silences trimmed.
SPEECH_WPM_PER_TEMPO = 177
# The renderer's own conservative clock for budgeting a beat before speech exists.
PACE_WPM = 255
PACE_TEMPO = 1.75
SNAP = 0.08
GRID = 0.1
VOICE_GRACE = 0.4
EVIDENCE_SHARE = 1 / 3
DEFAULT_BUDGET = (6.0, 32.0)
MAX_HOLD_SECONDS = 3.5
# The Swiss renderer cuts here, just under video-eval's static hold ceiling, even mid-sentence.
MAX_VOICED_SECONDS = 3.4

# seconds range, word caps per text field. Mirrors fast-explainer v2 templates.
KINDS: dict[str, dict] = {
    "hook": {"seconds": (1.2, 1.6), "caps": {"text": 6, "kicker": 3}},
    "delta": {"seconds": (1.6, 2.2), "caps": {"sub": 3, "chip": 3}},
    "proof": {"seconds": (2.0, 2.8), "caps": {"headline": 5, "badge": 2}},
    "split": {"seconds": (2.0, 2.8), "caps": {}},
    "rank": {"seconds": (1.8, 2.4), "caps": {"title": 4}},
    "flow": {"seconds": (1.8, 2.2), "caps": {"title": 3}},
    "code": {"seconds": (1.8, 2.6), "caps": {"title": 3}},
    "timeline": {"seconds": (1.8, 2.4), "caps": {"title": 3}},
    "callout": {"seconds": (1.4, 2.2), "caps": {"text": 8, "source": 3}},
    "matrix": {"seconds": (1.8, 2.4), "caps": {"title": 4}},
    "flag": {"seconds": (1.4, 2.0), "caps": {"text": 10, "label": 1}},
    "stamp": {"seconds": (1.5, 2.0), "caps": {"title": 3}},
}

# Beat v1.1 typed, aspect-independent Swiss-editorial data-visualization primitives.
DATAVIZ_KINDS: dict[str, dict] = {
    "bar_compare": {"seconds": (2.0, 3.2), "caps": {"title": 5, "source": 4, "delta_label": 3}},
    "pareto_scatter": {"seconds": (2.2, 3.4), "caps": {"title": 5, "x_label": 3, "y_label": 3, "source": 4}},
    "spark_trend": {"seconds": (2.0, 3.2), "caps": {"title": 5, "inflect_label": 3, "delta_label": 3, "source": 4}},
    "waterfall_delta": {"seconds": (2.2, 3.4), "caps": {"title": 5, "source": 4}},
    "matrix_heatmap": {"seconds": (2.0, 3.2), "caps": {"title": 5, "source": 4}},
}

# A device replaying a live capture. See demo.py for its camera, cursor and annotations.
DEMO_KINDS: dict[str, dict] = {"demo_stage": {"seconds": (1.6, 3.4), "caps": {"title": 5}}}

EDUCATION_KINDS = {kind: {"seconds": (2.0, 3.4), "caps": {"title": 6}} for kind in TEMPLATES}
MAP_KINDS = {kind: {"seconds": (2.0, 3.4), "caps": {"title": 6, "callout": 10, "source": 5,
                                                     "hubs.label": 4, "routes.label": 5}}
             for kind in ("route_map", "map")}
SVG_KINDS: dict[str, dict] = {**DATAVIZ_KINDS, **EDUCATION_KINDS, **MAP_KINDS}
WELCH_ROWS = {"tensor_cube": "cube", "exploded_stack": "layer", "pipeline_flow": "stage", "bar_risers": "bar"}
WELCH_KINDS = {kind: {"seconds": (1.2, 8.0), "caps": {"title": 8}} for kind in WELCH_ROWS}
ALL_KINDS: dict[str, dict] = {**KINDS, **SVG_KINDS, **DEMO_KINDS, **WELCH_KINDS}


def swiss_minimum(kind: str) -> float:
    return 1.4 if kind == "hook" else 2.0 if kind in SVG_KINDS else 1.6


def grid_seconds(speech: float) -> float:
    return math.ceil((speech + SNAP) / GRID - 1e-6) * GRID


class DurationError(ValueError):
    """A video whose real length misses the runtime its deck declared."""

    def __init__(self, message: str, seconds: float):
        super().__init__(f"error[E0204]: {message}")
        self.seconds = seconds


def check_runtime(seconds: float, budget: tuple[float, float]) -> None:
    """Hold the audio-locked length of a video to its budget, to the tenth of a second a budget is written in."""
    low, high = budget
    if not math.isfinite(seconds) or seconds <= 0:
        raise DurationError("the renderer reported no usable video length", seconds)
    if not low - 0.05 <= seconds <= high + 0.05:
        fix = (f"Add a beat or lengthen lines by {low - seconds:.2f}s" if seconds < low
               else f"Cut a beat or shorten lines by {seconds - high:.2f}s")
        raise DurationError(f"the video runs {seconds:.2f}s, outside the budget of {low:g}s..{high:g}s. {fix}, or change the budget", seconds)


def swiss_beat_seconds(kind: str, speech: float) -> float:
    """Length of a voiced beat. The checker and the renderer share this clock."""
    if kind in WELCH_KINDS:
        # Continuous 3D shots hold for the entire recorded line, including native-speed packs.
        return max(WELCH_KINDS[kind]["seconds"][0], grid_seconds(speech))
    return min(max(swiss_minimum(kind), grid_seconds(speech)), MAX_VOICED_SECONDS)


@dataclass(frozen=True)
class Evidence:
    name: str
    kind: str
    path: str
    sha256: str
    span: Span


@dataclass(frozen=True)
class Spring:
    stiffness: float
    damping: float
    mass: float


@dataclass(frozen=True)
class Stagger:
    step_ms: float
    origin: str


@dataclass(frozen=True)
class Motion:
    kind: str
    duration: float
    cue: str = "enter"
    at: float = 0.0
    word: str | None = None
    word_index: int = 0
    word_count: int = 0
    ease: str = "cubic"
    spring: Spring | None = None
    bezier: tuple[float, float, float, float] | None = None
    stagger: Stagger | None = None
    dolly: tuple[float, float, float] | None = None
    path: str | None = None


@dataclass(frozen=True)
class OpCall:
    effect: str
    op: str
    args: dict


@dataclass
class BeatIR:
    index: int
    kind: str
    card: dict
    say: str | None
    seconds: float
    start: float
    span: Span
    evidence: list[str] = field(default_factory=list)
    claims: list[str] = field(default_factory=list)
    grounded: bool = False
    # Bound numbers on screen, as (metric paths, value). `repeats` marks a beat whose only figure already had a card of its own.
    figures: set[tuple[frozenset[str], float]] = field(default_factory=set)
    repeats: bool = False
    ops: list[OpCall] = field(default_factory=list)
    motion: tuple[Motion, ...] = ()
    id: str = ""


def evidence_count(beats: list[BeatIR]) -> tuple[int, int]:
    """Beats that show new evidence, out of the beats that could.

    A flag admits a limit or records a decision, so it never counts against a deck.
    """
    body = [beat for beat in beats if beat.kind != "flag"]
    return sum(beat.grounded and not beat.repeats for beat in body), len(body)


@dataclass
class DeckIR:
    title: str
    aspect: str
    voice: str
    tempo: float
    wpm: int
    pace: int
    beats: list[BeatIR]
    evidence: dict[str, Evidence]
    claims: dict[str, dict]
    publish: list[str]
    emits: list[str]
    seconds: float
    effects: set[str]
    hash: str = ""
    music: str | None = None
    theme: str | None = None
    budget: tuple[float, float] = DEFAULT_BUDGET
    style: str | None = None
    budget_declared: bool = False
    # Shortest and longest finished video to expect, when the voice's rate is known. `seconds` is the planning clock.
    runtime: tuple[float, float] | None = None

    @property
    def ops(self) -> list[OpCall]:
        program = [OpCall("Render", "target", {"aspect": self.aspect})]
        for beat in self.beats:
            program += beat.ops
        program += [OpCall("Publish", "drop", {"card_id": card}) for card in self.publish]
        return program

    @property
    def evidence_count(self) -> tuple[int, int]:
        return evidence_count(self.beats)

    @property
    def evidence_share(self) -> float:
        shown, total = self.evidence_count
        return shown / total if total else 0.0


@dataclass(frozen=True)
class GpuLayer:
    kind: str
    args: dict[str, float | str]
    span: Span


@dataclass(frozen=True)
class SceneIR:
    start: float
    seconds: float
    background: str
    layers: tuple[GpuLayer, ...]
