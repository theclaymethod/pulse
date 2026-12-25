"""Beat v2.2 Motion & SVG Animation Engine tests."""
from __future__ import annotations

import json
import re
from pathlib import Path
from xml.etree import ElementTree

import pytest

from explainer_dsl.checker import check
from explainer_dsl.craft_checks import BANNED_CYAN
from explainer_dsl.dataviz import (
    _card_html,
    _page_css,
    render_bar_compare_svg,
    render_matrix_heatmap_svg,
    render_pareto_scatter_svg,
    render_spark_trend_svg,
    render_waterfall_delta_svg,
)
from explainer_dsl.diagnostics import BeatError
from explainer_dsl.motion import (
    TRANSITIONS,
    anim_num_attrs,
    animated_num_span,
    build_xfade_filter,
    ease_out_cubic,
    ease_out_expo,
    interpolate_number,
    normalize_transition,
    parse_numeric_display,
    resolve_beat_transition,
    transition_duration_frames,
)
from explainer_dsl.plates import plate_filter
from explainer_dsl.styles import STYLES


# --- 1. Animated number interpolation & tabular-nums ---

def test_ease_curves_are_monotone_and_clamped():
    assert ease_out_cubic(-1.0) == 0.0
    assert ease_out_cubic(0.0) == 0.0
    assert ease_out_cubic(1.0) == 1.0
    assert ease_out_cubic(2.0) == 1.0
    assert 0.85 < ease_out_cubic(0.5) < 0.90  # 1 - 0.5^3 = 0.875
    assert ease_out_expo(0.0) == 0.0
    assert ease_out_expo(1.0) == 1.0
    assert ease_out_expo(0.5) > ease_out_cubic(0.5)


@pytest.mark.parametrize("text, expected", [
    ("25.4%", (25.4, 1, "", "%")),
    ("48.5 KB", (48.5, 1, "", " KB")),
    ("100%", (100.0, 0, "", "%")),
    ("+62.6%", (62.6, 1, "", "%")),
    ("-85.9% · Faster", (-85.9, 1, "", "% · Faster")),
    ("3", (3.0, 0, "", "")),
])
def test_parse_numeric_display_handles_units_and_suffixes(text, expected):
    assert parse_numeric_display(text) == expected


def test_interpolate_number_count_up_and_delta_countdown_lock_exact_final():
    # delta countdown: 63.5% -> 25.4% over 0.52s
    assert interpolate_number(63.5, 25.4, 0.0, dur=0.52, decimals=1, suffix="%", final_text="25.4%") == "63.5%"
    mid = interpolate_number(63.5, 25.4, 0.26, dur=0.52, decimals=1, suffix="%", final_text="25.4%")
    mid_val = float(mid.rstrip("%"))
    assert 25.4 < mid_val < 35.0  # ease-out cubic reaches 87.5% at half time
    assert interpolate_number(63.5, 25.4, 0.52, dur=0.52, decimals=1, suffix="%", final_text="25.4%") == "25.4%"
    assert interpolate_number(63.5, 25.4, 1.50, dur=0.52, decimals=1, suffix="%", final_text="25.4%") == "25.4%"

    # 0 -> 48.5 KB
    assert interpolate_number(0.0, 48.5, 0.0, dur=0.48, decimals=1, suffix=" KB", final_text="48.5 KB") == "0.0 KB"
    assert interpolate_number(0.0, 48.5, 0.60, dur=0.48, decimals=1, suffix=" KB", final_text="48.5 KB") == "48.5 KB"


def test_animated_num_span_uses_tabular_nums_and_preserves_final():
    span = animated_num_span("25.4%", start=63.5, dur=0.52, delay=0.10)
    assert "font-variant-numeric:tabular-nums" in span
    assert "data-from='63.5'" in span
    assert "data-to='25.4'" in span
    assert "data-final='25.4%'" in span
    assert ">25.4%</span>" in span

    attrs = anim_num_attrs("+62.6%", start=0.0, dur=0.46, delay=0.22)
    assert "data-prefix='+'" in attrs and "data-suffix='%'" in attrs


# --- 2. Living SVG animations inside all 5 data-viz templates ---

def test_spark_trend_svg_has_draw_on_pulse_ring_and_anim_numbers():
    card = {
        "type": "spark_trend",
        "unit": "%",
        "bounds": [0, 100],
        "points": [
            {"label": "A", "value": 25.0},
            {"label": "B", "value": 52.0},
            {"label": "C", "value": 88.5},
        ],
    }
    svg = render_spark_trend_svg(card, 900, 500, animate=True)
    ElementTree.fromstring(svg)
    assert "drawPath" in svg and "0.600s" in svg
    assert "data-pulse-ring='1'" in svg
    assert "data-anim-num='1'" in svg
    assert "font-variant-numeric:tabular-nums" in svg
    assert BANNED_CYAN not in svg.lower() and "\u2014" not in svg


def test_bar_compare_svg_has_70ms_spring_stagger_and_anim_numbers():
    card = {
        "type": "bar_compare",
        "unit": "KB",
        "bounds": [0, 100],
        "rows": [
            {"label": "Before", "value": 63.5},
            {"label": "After", "value": 25.4},
            {"label": "Target", "value": 20.0},
        ],
        "winner": "min",
    }
    svg = render_bar_compare_svg(card, 900, 500, animate=True)
    ElementTree.fromstring(svg)
    assert "growX" in svg
    assert "0.070s" in svg and "0.140s" in svg and "0.210s" in svg
    assert "slideNumIn" in svg
    assert "cubic-bezier(0.22,1.18,0.36,1)" in svg
    assert svg.count("data-anim-num='1'") == 3
    assert "data-pulse-ring='1'" in svg


def test_waterfall_pareto_heatmap_svgs_animate_cleanly():
    wf = render_waterfall_delta_svg({
        "type": "waterfall_delta", "unit": "KB",
        "base": {"label": "Raw", "value": 100},
        "steps": [{"label": "Cut", "value": -40}],
        "total": {"label": "Out", "value": 60},
    }, 900, 500, animate=True)
    ElementTree.fromstring(wf)
    assert "growY" in wf and wf.count("data-anim-num='1'") == 3

    ps = render_pareto_scatter_svg({
        "type": "pareto_scatter",
        "x_axis": {"label": "Size", "bounds": [0, 100]},
        "y_axis": {"label": "Score", "bounds": [0, 100]},
        "optimize": ["min", "max"],
        "points": [
            {"label": "A", "x": 10, "y": 50, "frontier": True},
            {"label": "B", "x": 40, "y": 85, "frontier": True, "role": "winner"},
            {"label": "C", "x": 80, "y": 60, "frontier": False},
        ],
        "winner": 1,
    }, 900, 500, animate=True)
    ElementTree.fromstring(ps)
    assert "drawPath" in ps and "data-pulse-ring='1'" in ps

    hm = render_matrix_heatmap_svg({
        "type": "matrix_heatmap", "unit": "%", "bounds": [0, 100],
        "cols": ["A", "B"], "rows": [{"label": "R1", "cells": [95, 100]}],
    }, 900, 500, animate=True)
    ElementTree.fromstring(hm)
    assert hm.count("data-anim-num='1'") == 2


# --- 3. Delta card & all 6 styles kinetic HTML ---

@pytest.mark.parametrize("style_name", tuple(STYLES))
def test_delta_card_and_styles_carry_kinetic_motion(style_name):
    card = {"type": "delta", "before": "63.5", "after": "25.4", "unit": "%", "sub": "Smaller *bundle*", "chip": "Shipped"}
    body, cues = _card_html(card, "1:1", "v11", 1, 5, 2.2, style=style_name)
    assert "data-from='63.5'" in body and "data-to='25.4'" in body
    assert "data-final='25.4%'" in body
    assert "drawRule" in body and "headlineRise" in body
    assert "data-ambient='1'" in body
    assert "data-prog-from='20.000'" in body and "data-prog-to='40.000'" in body
    assert cues
    css = _page_css(1080, 1080, style=style_name)
    assert "headlineRise" in css and "drawRule" in css and "slideNumIn" in css
    assert BANNED_CYAN not in body.lower() and "\u2014" not in body


# --- 4. Transition parsing, editorial defaults & exact xfade duration ---

def test_normalize_transition_and_editorial_defaults():
    assert normalize_transition("none") == "cut"
    assert normalize_transition("wipe") == "wipeleft"
    for name in TRANSITIONS:
        assert normalize_transition(name) is not None
    with pytest.raises(ValueError):
        normalize_transition("starwars_spiral")

    assert resolve_beat_transition({"type": "hook"}, None, 0) == "cut"
    assert resolve_beat_transition({"type": "delta"}, {"type": "hook"}, 1) == "smoothleft"
    assert resolve_beat_transition({"type": "delta"}, {"type": "callout"}, 2) == "slideup"
    assert resolve_beat_transition({"type": "bar_compare"}, {"type": "delta"}, 2) == "wipeleft"
    assert resolve_beat_transition({"type": "proof", "loupe": [0.5, 0.5, 2]}, {"type": "bar_compare"}, 3) == "circleopen"
    assert resolve_beat_transition({"type": "stamp"}, {"type": "proof"}, 4) == "slideup"
    assert resolve_beat_transition({"type": "delta", "transition": "slideleft"}, {"type": "hook"}, 1) == "slideleft"
    assert resolve_beat_transition({"type": "delta", "enter": "cut"}, {"type": "hook"}, 1) == "cut"


def test_build_xfade_filter_preserves_exact_total_duration_and_beat_starts():
    timeline = [
        {"index": 0, "start": 0, "frames": 120, "card": {"type": "hook"}},
        {"index": 1, "start": 120, "frames": 150, "card": {"type": "delta"}},
        {"index": 2, "start": 270, "frames": 120, "card": {"type": "bar_compare", "transition": "cut"}},
        {"index": 3, "start": 390, "frames": 120, "card": {"type": "stamp", "transition": "fadeblack"}},
    ]
    graph, plan = build_xfade_filter(timeline, fps=60, transition_s=0.16)
    assert graph is not None
    assert plan[0]["pad_tail_frames"] == transition_duration_frames(120, 150, fps=60, seconds=0.16)
    assert plan[1]["transition"] == "smoothleft"
    assert plan[1]["pad_tail_frames"] == 0  # followed by explicit cut
    assert plan[2]["transition"] == "cut"
    assert plan[2]["pad_tail_frames"] == 10
    assert plan[3]["transition"] == "fadeblack"
    assert "xfade=transition=smoothleft" in graph
    assert "concat=n=2:v=1:a=0" in graph
    assert "xfade=transition=fadeblack" in graph
    assert "offset=2.000000" in graph
    assert "offset=6.500000" in graph


def test_checker_accepts_transition_prop_and_rejects_invalid(tmp_path: Path):
    (tmp_path / "m.json").write_text(json.dumps({"before": 63.5, "after": 25.4}))
    good = '''deck "Motion" : Explainer<1:1, 5s..20s> {
      use m = metrics("m.json")
      hook "Fast *motion*" { for 1.5s }
      delta m.before -> m.after "Drop" { unit "%"; transition: slideup; for 2s }
      stamp "Done" { item "A" DONE; item "B" DONE; item "C" DONE; transition: fadeblack; for 2s }
    }'''
    deck, _ = check(good, tmp_path)
    assert deck.beats[1].card["transition"] == "slideup"
    assert deck.beats[2].card["transition"] == "fadeblack"

    bad = good.replace("slideup", "tornado")
    with pytest.raises(BeatError) as caught:
        check(bad, tmp_path)
    assert "E0105" in caught.value.codes


def test_plate_filter_ken_burns_enables_zoompan(tmp_path: Path):
    import subprocess
    img = tmp_path / "plate.png"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=white:s=400x400", "-frames:v", "1", str(img)], check=True)
    card = {"type": "proof", "media": str(img), "plate": "media", "loupe": [0.5, 0.5, 2.0]}
    args = plate_filter(card, "1:1", "v11", "format=yuv420p", duration_s=2.0, fps=60, ken_burns=True)
    graph = args[args.index("-filter_complex") + 1]
    assert "zoompan=" in graph and "format=rgba" in graph
