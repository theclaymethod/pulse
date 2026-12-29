"""Style motifs: how each visual style stages Pulse's semantic scene roles.

A deck names roles (`hook`, `delta`, `spark_trend`). A motif decides what those roles
look like: who stands in the frame, how a peak is pointed out, what frames the page.
Renderers ask `motif_for(style)` and never compare style names.
"""
from __future__ import annotations

from .base import PLAIN, Motif
from .branch import BRANCH
from .codingtrain import TRAIN
from .editorial import VOX, WENDOVER
from .engineering import ENGINEERING
from .fireship import FIRESHIP
from .kurzgesagt import KURZGESAGT
from .manim import MANIM
from .mustard import MUSTARD
from .welch import WELCH
from .xkcd import XKCD

MOTIFS: dict[str, Motif] = {motif.name: motif for motif in (XKCD, MANIM, WELCH, KURZGESAGT, MUSTARD, VOX, WENDOVER, BRANCH, TRAIN, FIRESHIP, ENGINEERING)}


def motif_for(style: str | None) -> Motif:
    return MOTIFS.get(style, PLAIN)


def tunings() -> dict[str, tuple[str, ...]]:
    """Every option a scene's `motif` property accepts, across all registered styles."""
    merged: dict[str, tuple[str, ...]] = {}
    for motif in MOTIFS.values():
        for name, values in motif.options.items():
            merged[name] = tuple(dict.fromkeys((*merged.get(name, ()), *values)))
    return merged
