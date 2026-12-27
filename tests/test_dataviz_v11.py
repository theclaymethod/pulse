"""Beat v1.1 tests: 5 data-viz primitives, JSON/CSV provenance, craft checks, and video-eval integration."""
from __future__ import annotations

import json
import textwrap
from pathlib import Path

import pytest

from explainer_dsl.checker import check
from explainer_dsl.cli import build, main
from explainer_dsl.craft_checks import (
    BANNED_CYAN,
    PALETTE,
    check_deck_craft,
    check_palette_contrast,
    contrast_ratio,
    estimate_min_font_px,
)
from explainer_dsl.dataviz import render_dataviz_svg
from explainer_dsl.diagnostics import BeatError, Span
from explainer_dsl.effects import run
from explainer_dsl.eval_runner import EvalReceipt, evaluate_video
from explainer_dsl.geometry import margin_violations, safe_box, safe_margins
from explainer_dsl.ir import DATAVIZ_KINDS
from explainer_dsl.pages import Essay
from explainer_dsl.video import Landscape, Reel, Square

EXAMPLES = Path(__file__).parent.parent / "examples"


@pytest.fixture
def dv_base(tmp_path: Path) -> Path:
    metrics = {
        "bounds": {
            "zero": 0,
            "lat_max": {"value": 420, "unit": "us"},
            "kb_min": {"value": 0, "unit": "KB"},
            "kb_max": {"value": 250, "unit": "KB"},
            "acc_min": {"value": 70, "unit": "%"},
            "acc_max": {"value": 100, "unit": "%"},
            "fps_min": {"value": 30, "unit": "fps"},
            "fps_max": {"value": 65, "unit": "fps"},
            "p_min": {"value": 80, "unit": "%"},
            "p_max": {"value": 100, "unit": "%"},
            "floor": {"value": 99, "unit": "%"},
        },
        "lat": {
            "a": {"value": 55.67, "unit": "us"},
            "b": {"value": 117.67, "unit": "us"},
            "c": {"value": 396.0, "unit": "us"},
        },
        "pareto": {
            "x1": {"value": 11.0, "unit": "KB"},
            "y1": {"value": 76.4, "unit": "%"},
            "x2": {"value": 83.6, "unit": "KB"},
            "y2": {"value": 83.2, "unit": "%"},
            "x3": {"value": 122.2, "unit": "KB"},
            "y3": {"value": 94.2, "unit": "%"},
            "x4": {"value": 180.0, "unit": "KB"},
            "y4": {"value": 80.0, "unit": "%"},
        },
        "trend": {
            "s0": {"value": 36.4, "unit": "fps"},
            "s0_lo": {"value": 33.8, "unit": "fps"},
            "s0_hi": {"value": 39.1, "unit": "fps"},
            "s1": {"value": 52.6, "unit": "fps"},
            "s1_lo": {"value": 50.9, "unit": "fps"},
            "s1_hi": {"value": 54.4, "unit": "fps"},
            "s2": {"value": 59.19, "unit": "fps"},
            "s2_lo": {"value": 58.7, "unit": "fps"},
            "s2_hi": {"value": 59.72, "unit": "fps"},
        },
        "bridge": {
            "raw": {"value": 312.0, "unit": "KB"},
            "d1": {"value": -118.4, "unit": "KB"},
            "d2": {"value": -118.5, "unit": "KB"},
            "total": {"value": 75.1, "unit": "KB"},
            "wrong_total": {"value": 99.9, "unit": "KB"},
        },
    }
    (tmp_path / "bench.json").write_text(json.dumps(metrics))
    (tmp_path / "parity.csv").write_text(
        "font,harfbuzz,harfrust,chrome\n"
        "MiniMaze,100%,100%,100%\n"
        "TypeMan,100%,100%,100%\n"
        "FontDOOM,100%,99.4%,100%\n"
    )
    return tmp_path


def wrap_deck(body: str, budget: str = "4s..24s", use_csv: bool = False) -> str:
    uses = '  use m = metrics("bench.json")\n'
    if use_csv:
        uses += '  use p = table("parity.csv")\n'
    return (
        f'deck "DataViz Fixture" : Explainer<1:1, {budget}> {{\n'
        f"{uses}"
        f'  hook "Beat v1.1 *charts*" {{ say "Beat checks every plotted number." }}\n'
        f"{textwrap.indent(textwrap.dedent(body).strip(), '  ')}\n"
        f'  stamp "Verified" {{ item "Charts" DONE; item "Proof" DONE; item "Eval" LIVE; say "Charts, proof and eval verified." }}\n'
        f"}}\n"
    )


# --- 1. All 5 data-viz primitives typecheck and lower cleanly ---

def test_bar_compare_typechecks_and_computes_delta(dv_base):
    src = wrap_deck("""
        bar_compare "Shaping *latency*" {
          unit "us"
          bounds (m.bounds.zero, m.bounds.lat_max)
          row "Habit" m.lat.a
          row "MiniMaze" m.lat.b
          row "FontDOOM" m.lat.c
          winner min
          delta m.lat.c -> m.lat.a "Faster"
          source "HarfBuzz, Dec 25"
          say "Habit shapes seven times faster than FontDOOM."
        }
    """)
    deck, warnings = check(src, dv_base)
    assert not warnings
    beat = deck.beats[1]
    assert beat.kind == "bar_compare" and beat.grounded
    assert beat.card["winner"] == "min"
    assert beat.card["bounds"] == [0.0, 420.0]
    assert beat.card["delta"]["pct"] == pytest.approx(-85.9, abs=0.2)
    assert len(beat.card["rows"]) == 3


def test_pareto_scatter_computes_true_frontier(dv_base):
    src = wrap_deck("""
        pareto_scatter "Size vs *accuracy*" {
          x_axis "WOFF2 KB" (m.bounds.kb_min, m.bounds.kb_max)
          y_axis "Accuracy %" (m.bounds.acc_min, m.bounds.acc_max)
          optimize (min, max)
          point "BitNet v1" (m.pareto.x1, m.pareto.y1) frontier
          point "BitNet v2" (m.pareto.x2, m.pareto.y2) frontier
          point "Distilled" (m.pareto.x3, m.pareto.y3) winner
          point "Dense" (m.pareto.x4, m.pareto.y4)
          say "Distilled student leads the Pareto frontier."
        }
    """)
    deck, warnings = check(src, dv_base)
    assert not warnings
    pts = deck.beats[1].card["points"]
    assert [p["frontier"] for p in pts] == [True, True, True, False]
    assert deck.beats[1].card["winner"] == 2
    assert deck.beats[1].grounded


def test_pareto_scatter_warns_when_winner_is_dominated(dv_base):
    src = wrap_deck("""
        pareto_scatter "Size vs *accuracy*" {
          x_axis "WOFF2 KB" (m.bounds.kb_min, m.bounds.kb_max)
          y_axis "Accuracy %" (m.bounds.acc_min, m.bounds.acc_max)
          optimize (min, max)
          point "BitNet v1" (m.pareto.x1, m.pareto.y1)
          point "BitNet v2" (m.pareto.x2, m.pareto.y2)
          point "Dense" (m.pareto.x4, m.pareto.y4) winner
          say "Dense is dominated by BitNet version two."
        }
    """)
    _, warnings = check(src, dv_base)
    assert any(w.code == "W0309" for w in warnings)


def test_spark_trend_with_confidence_band_and_inflection(dv_base):
    src = wrap_deck("""
        spark_trend "TypeMan *frame rate*" {
          unit "fps"
          bounds (m.bounds.fps_min, m.bounds.fps_max)
          point "Raw" m.trend.s0 (m.trend.s0_lo, m.trend.s0_hi)
          point "MarkSet" m.trend.s1 (m.trend.s1_lo, m.trend.s1_hi)
          point "Shipped" m.trend.s2 (m.trend.s2_lo, m.trend.s2_hi)
          inflect 2 "MarkFilter cut"
          delta m.trend.s0 -> m.trend.s2 "Gain"
          say "Mark filtering pushes frame rate past fifty nine."
        }
    """)
    deck, warnings = check(src, dv_base)
    assert not warnings
    card = deck.beats[1].card
    assert card["inflect"] == {"index": 2, "label": "MarkFilter cut"}
    assert card["points"][0]["lo"] == 33.8 and card["points"][0]["hi"] == 39.1
    assert card["delta"]["pct"] == pytest.approx(62.6, abs=0.2)


def test_waterfall_delta_checks_additive_conservation(dv_base):
    src = wrap_deck("""
        waterfall_delta "WOFF2 *size bridge*" {
          unit "KB"
          base "Raw TTF" m.bridge.raw
          step "Prune" m.bridge.d1
          step "Brotli" m.bridge.d2
          total "WOFF2" m.bridge.total
          say "Pruning and brotli cut raw tables down to seventy five."
        }
    """)
    deck, warnings = check(src, dv_base)
    assert not warnings
    assert deck.beats[1].card["total"]["value"] == 75.1
    assert deck.beats[1].grounded


def test_waterfall_delta_rejects_unbalanced_bridge(dv_base):
    src = wrap_deck("""
        waterfall_delta "WOFF2 *size bridge*" {
          unit "KB"
          base "Raw TTF" m.bridge.raw
          step "Prune" m.bridge.d1
          step "Brotli" m.bridge.d2
          total "WOFF2" m.bridge.wrong_total
          say "This waterfall total does not match the steps."
        }
    """)
    with pytest.raises(BeatError) as caught:
        check(src, dv_base)
    assert "E0309" in caught.value.codes


def test_matrix_heatmap_reads_verified_csv_table(dv_base):
    src = wrap_deck("""
        matrix_heatmap "Engine *parity*" {
          unit "%"
          bounds (m.bounds.p_min, m.bounds.p_max)
          cols "HarfBuzz" "HarfRust" "Chrome"
          row "MiniMaze" p.MiniMaze.harfbuzz p.MiniMaze.harfrust p.MiniMaze.chrome
          row "TypeMan" p.TypeMan.harfbuzz p.TypeMan.harfrust p.TypeMan.chrome
          row "FontDOOM" p.FontDOOM.harfbuzz p.FontDOOM.harfrust p.FontDOOM.chrome
          threshold m.bounds.floor
          say "Every engine passes ninety nine percent pixel parity."
        }
    """, use_csv=True)
    deck, warnings = check(src, dv_base)
    assert not warnings
    beat = deck.beats[1]
    assert beat.grounded and "p" in beat.evidence
    assert beat.card["rows"][2]["cells"] == [100.0, 99.4, 100.0]
    assert beat.card["threshold"] == 99.0


def test_csv_also_works_via_metrics_call(dv_base):
    src = wrap_deck("""
        matrix_heatmap "Engine *parity*" {
          cols "HarfBuzz" "HarfRust"
          row "MiniMaze" p.MiniMaze.harfbuzz p.MiniMaze.harfrust
          row "FontDOOM" p.FontDOOM.harfbuzz p.FontDOOM.harfrust
          say "CSV binds cleanly through metrics too."
        }
    """, use_csv=True).replace('table("parity.csv")', 'metrics("parity.csv")')
    deck, _ = check(src, dv_base)
    assert deck.beats[1].card["rows"][1]["cells"] == [100.0, 99.4]


# --- 2. Strict E0308 provenance rejection for every data-viz slot ---

def test_rejects_literal_value_in_bar_compare_with_e0308(dv_base):
    src = wrap_deck("""
        bar_compare "Shaping *latency*" {
          row "Habit" 55.67us
          row "MiniMaze" m.lat.b
          say "Literal bar value must fail typechecking."
        }
    """)
    with pytest.raises(BeatError) as caught:
        check(src, dv_base)
    assert "E0308" in caught.value.codes


def test_rejects_literal_bounds_in_bar_compare_with_e0308(dv_base):
    src = wrap_deck("""
        bar_compare "Shaping *latency*" {
          bounds (0, 500)
          row "Habit" m.lat.a
          row "MiniMaze" m.lat.b
          say "Literal axis bounds must fail typechecking."
        }
    """)
    with pytest.raises(BeatError) as caught:
        check(src, dv_base)
    assert caught.value.codes.count("E0308") == 2


def test_rejects_literal_delta_in_bar_compare_with_e0308(dv_base):
    src = wrap_deck("""
        bar_compare "Shaping *latency*" {
          row "Habit" m.lat.a
          row "MiniMaze" m.lat.b
          delta 396 -> m.lat.a "Faster"
          say "Literal delta value must fail typechecking."
        }
    """)
    with pytest.raises(BeatError) as caught:
        check(src, dv_base)
    assert "E0308" in caught.value.codes


def test_rejects_literal_point_and_axis_in_pareto_scatter_with_e0308(dv_base):
    src = wrap_deck("""
        pareto_scatter "Size vs *accuracy*" {
          x_axis "WOFF2 KB" (0, 250)
          y_axis "Accuracy %" (m.bounds.acc_min, m.bounds.acc_max)
          point "BitNet v1" (11.0, 76.4)
          point "BitNet v2" (m.pareto.x2, m.pareto.y2)
          point "Distilled" (m.pareto.x3, m.pareto.y3)
          say "Literal scatter points and bounds must fail."
        }
    """)
    with pytest.raises(BeatError) as caught:
        check(src, dv_base)
    assert caught.value.codes.count("E0308") >= 4


def test_rejects_literal_confidence_band_in_spark_trend_with_e0308(dv_base):
    src = wrap_deck("""
        spark_trend "TypeMan *frame rate*" {
          point "Raw" m.trend.s0 (30, 40)
          point "MarkSet" m.trend.s1 (m.trend.s1_lo, m.trend.s1_hi)
          point "Shipped" m.trend.s2 (m.trend.s2_lo, m.trend.s2_hi)
          say "Literal confidence band must fail typechecking."
        }
    """)
    with pytest.raises(BeatError) as caught:
        check(src, dv_base)
    assert caught.value.codes.count("E0308") == 2


def test_rejects_literal_waterfall_step_with_e0308(dv_base):
    src = wrap_deck("""
        waterfall_delta "WOFF2 *size bridge*" {
          base "Raw TTF" m.bridge.raw
          step "Prune" -118.4KB
          step "Brotli" m.bridge.d2
          total "WOFF2" m.bridge.total
          say "Literal waterfall step must fail typechecking."
        }
    """)
    with pytest.raises(BeatError) as caught:
        check(src, dv_base)
    assert "E0308" in caught.value.codes


def test_rejects_literal_heatmap_cell_and_threshold_with_e0308(dv_base):
    src = wrap_deck("""
        matrix_heatmap "Engine *parity*" {
          cols "HarfBuzz" "HarfRust"
          row "MiniMaze" 100% p.MiniMaze.harfrust
          row "TypeMan" p.TypeMan.harfbuzz p.TypeMan.harfrust
          threshold 99%
          say "Literal heatmap cell and threshold must fail."
        }
    """, use_csv=True)
    with pytest.raises(BeatError) as caught:
        check(src, dv_base)
    assert caught.value.codes.count("E0308") == 2


def test_rejects_bare_numeral_in_dataviz_title_with_e0308(dv_base):
    src = wrap_deck("""
        bar_compare "Saves *86%* latency" {
          row "Habit" m.lat.a
          row "MiniMaze" m.lat.b
          say "Bare numeral in chart title must fail."
        }
    """)
    with pytest.raises(BeatError) as caught:
        check(src, dv_base)
    assert "E0308" in caught.value.codes


# --- 3. Geometry, bounds, and arithmetic refinements ---

def test_rejects_point_outside_pareto_axis_bounds(dv_base):
    src = wrap_deck("""
        pareto_scatter "Size vs *accuracy*" {
          x_axis "WOFF2 KB" (m.pareto.x2, m.bounds.kb_max)
          y_axis "Accuracy %" (m.bounds.acc_min, m.bounds.acc_max)
          point "BitNet v1" (m.pareto.x1, m.pareto.y1)
          point "BitNet v2" (m.pareto.x2, m.pareto.y2)
          point "Distilled" (m.pareto.x3, m.pareto.y3)
          say "Out of range point must fail."
        }
    """)
    with pytest.raises(BeatError) as caught:
        check(src, dv_base)
    assert "E0105" in caught.value.codes


def test_rejects_spark_trend_band_not_bracketing_value(dv_base):
    src = wrap_deck("""
        spark_trend "TypeMan *frame rate*" {
          point "Raw" m.trend.s0 (m.trend.s1_lo, m.trend.s1_hi)
          point "MarkSet" m.trend.s1
          point "Shipped" m.trend.s2
          say "Band that misses value must fail."
        }
    """)
    with pytest.raises(BeatError) as caught:
        check(src, dv_base)
    assert "E0105" in caught.value.codes


def test_rejects_spark_trend_out_of_range_inflect_index(dv_base):
    src = wrap_deck("""
        spark_trend "TypeMan *frame rate*" {
          point "Raw" m.trend.s0
          point "MarkSet" m.trend.s1
          point "Shipped" m.trend.s2
          inflect 5 "Impossible"
          say "Out of range inflection index must fail."
        }
    """)
    with pytest.raises(BeatError) as caught:
        check(src, dv_base)
    assert "E0105" in caught.value.codes


def test_unary_negation_and_math_helpers_preserve_provenance(dv_base):
    src = wrap_deck("""
        let neg_lat = -m.lat.a
        let abs_lat = abs(neg_lat)
        let gain_pct = pct(m.trend.s0, m.trend.s2)
        let fastest = min(m.lat.a, m.lat.b, m.lat.c)
        bar_compare "Shaping *latency*" {
          row "Fastest" fastest
          row "Abs" abs_lat
          say "Unary negation and helpers keep verified provenance."
        }
        callout "Gain is *{gain_pct}*" { say "Verified percentage gain interpolates cleanly." }
    """)
    deck, _ = check(src, dv_base)
    assert deck.beats[1].grounded
    assert deck.beats[2].card["text"] == "Gain is *62.6%*"


# --- 4. Static pre-render craft checks (E0601-E0605) ---

def test_safe_margins_v10_fails_portrait_and_v11_passes_all_aspects():
    assert margin_violations("9:16", safe_margins("9:16", "v10")) == ["top", "bottom"]
    for aspect in ("1:1", "9:16", "16:9"):
        assert margin_violations(aspect, safe_margins(aspect, "v11")) == []
        x, y, w, h = safe_box(aspect, "v11")
        assert x > 0 and y > 0 and w > 600 and h > 600


def test_craft_check_catches_v10_portrait_margin_violation(dv_base):
    deck, _ = check((EXAMPLES / "font_computers_v11.beat").read_text(), EXAMPLES)
    diags = check_deck_craft(deck, profile="v10", aspects=("9:16",))
    assert any(d.code == "E0603" and "9:16" in d.message for d in diags)
    assert not any(d.code == "E0603" for d in check_deck_craft(deck, profile="v11"))


def test_craft_check_catches_static_hold_over_3_5s(dv_base):
    deck, _ = check((EXAMPLES / "font_computers_v11.beat").read_text(), EXAMPLES)
    deck.beats[1].seconds = 4.2
    diags = check_deck_craft(deck, profile="v11")
    assert any(d.code == "E0601" for d in diags)


def test_craft_check_catches_low_contrast_and_banned_cyan():
    span = Span(1, 1, 10)
    assert contrast_ratio(PALETTE["ink"], PALETTE["paper"]) > 12.0
    assert not check_palette_contrast(PALETTE, span)
    bad = {**PALETTE, "accent": BANNED_CYAN, "grey": "#e8e6df"}
    codes = [d.code for d in check_palette_contrast(bad, span)]
    assert codes.count("E0604") >= 2


def test_craft_check_catches_font_floor_overflow(dv_base):
    card = {
        "type": "bar_compare",
        "rows": [{"label": "SuperLongUnbreakableBenchmarkLabelName", "value": 10.0}],
    }
    assert estimate_min_font_px(card, "9:16", "v11") < 20.0
    src = wrap_deck("""
        bar_compare "Font *floor*" {
          row "SuperLongUnbreakableBenchmarkName" m.lat.a
          row "MiniMaze" m.lat.b
          say "Overlong row labels shrink below the phone font floor."
        }
    """)
    with pytest.raises(BeatError) as caught:
        check(src, dv_base)
    assert "E0605" in caught.value.codes


# --- 5. Multi-aspect SVG, Essay HTML, and Deck lowering ---

def test_all_five_dataviz_primitives_render_valid_svg_without_banned_tokens():
    deck, warnings = check((EXAMPLES / "font_computers_v11.beat").read_text(), EXAMPLES)
    assert not warnings
    seen = set()
    for beat in deck.beats:
        if beat.kind in DATAVIZ_KINDS:
            seen.add(beat.kind)
            for w, h in ((936, 700), (936, 1100), (1696, 720)):
                svg = render_dataviz_svg(beat.card, w, h, animate=True)
                assert svg.startswith("<svg") and svg.endswith("</svg>")
                assert "\u2014" not in svg
                assert BANNED_CYAN not in svg.lower()
    assert seen == set(DATAVIZ_KINDS)


def test_essay_handler_renders_all_five_dataviz_svgs(tmp_path):
    deck, _ = check((EXAMPLES / "font_computers_v11.beat").read_text(), EXAMPLES)
    out_html = tmp_path / "showcase.essay.html"
    built = run(deck, Essay(out_html))
    assert built.ok and out_html.is_file()
    html_text = out_html.read_text()
    for kind in DATAVIZ_KINDS:
        assert f"class='card {kind}'" in html_text
    assert html_text.count("<svg") >= 5
    assert "\u2014" not in html_text and BANNED_CYAN not in html_text.lower()


def test_video_handlers_lower_all_three_aspects(tmp_path):
    deck, _ = check((EXAMPLES / "font_computers_v11.beat").read_text(), EXAMPLES)
    for cls, aspect in ((Square, "1:1"), (Reel, "9:16"), (Landscape, "16:9")):
        out = tmp_path / f"out.{cls.name}.mp4"
        run(deck, cls(out, render=False))
        lowered = json.loads(out.with_suffix(".deck.json").read_text())
        assert lowered["aspect"] == aspect
        assert [c["type"] for c in lowered["cards"]] == [
            "hook", "bar_compare", "pareto_scatter", "spark_trend", "waterfall_delta", "matrix_heatmap", "stamp"
        ]


# --- 6. Closed-loop beat eval & render --eval integration ---

def test_evaluate_video_parses_100_score_receipt(tmp_path):
    video = tmp_path / "sample.mp4"
    video.write_bytes(b"mp4")
    fake_payload = {
        "file": "sample.mp4",
        "score": 100,
        "checks": {"aspect": True, "fps": True, "h264": True, "faststart": True, "decode": True,
                   "frame0": True, "black": True, "holds": True, "cyan": True, "loudness": True,
                   "peak": True, "leading": True, "trailing": True},
        "review": {"cadence": True, "flicker": True, "margins": True, "contrast": True},
        "stream": {"width": 1080, "height": 1920, "aspect": "9:16", "fps": 60.0},
        "picture": {"decode_errors": 0, "black_frames": 0, "cyan_pixels": 0},
        "audio": {"lufs": -14.0, "true_peak_dbtp": -1.8},
    }

    def fake_run(cmd, **kwargs):
        class R:
            returncode = 0
            stdout = json.dumps(fake_payload)
            stderr = ""
        return R()

    receipt = evaluate_video(video, strict=True, runner=fake_run)
    assert receipt.ok and receipt.score == 100 and receipt.aspect == "9:16"
    assert receipt.decode_errors == 0 and receipt.black_frames == 0 and receipt.cyan_pixels == 0
    assert "score=100/100" in receipt.summary_line()


def test_evaluate_video_strict_fails_on_margin_deduction(tmp_path):
    video = tmp_path / "sample.mp4"
    video.write_bytes(b"mp4")
    fake_payload = {
        "file": "sample.mp4",
        "score": 94,
        "checks": {"aspect": True, "decode": True},
        "review": {"margins": False},
        "stream": {"aspect": "9:16", "fps": 60.0},
        "picture": {"decode_errors": 0, "black_frames": 0, "cyan_pixels": 0},
        "audio": {"lufs": -14.0, "true_peak_dbtp": -1.5},
    }

    def fake_run(cmd, **kwargs):
        class R:
            returncode = 0
            stdout = json.dumps(fake_payload)
            stderr = ""
        return R()

    receipt = evaluate_video(video, strict=True, runner=fake_run)
    assert not receipt.ok and receipt.score == 94 and receipt.failed_review == ["margins"]
    assert "margins*" in receipt.summary_line()


def test_cli_eval_and_render_with_eval_flag(tmp_path, monkeypatch, capsys):
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"mp4")
    fake = EvalReceipt(
        video=video, score=100, ok=True, aspect="1:1", fps=60.0,
        lufs=-14.0, true_peak_dbtp=-1.8, raw={"score": 100}, report_path=tmp_path / "clip.eval.json",
    )
    monkeypatch.setattr("explainer_dsl.cli.evaluate_video", lambda *a, **kw: fake)
    assert main(["eval", str(video), "--strict"]) == 0
    assert "score=100/100" in capsys.readouterr().out

    assert main(["eval", str(video), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["score"] == 100


def test_build_with_eval_embeds_video_eval_in_manifest(tmp_path, monkeypatch):
    from explainer_dsl.video import Built, Video

    def fake_finish(self):
        self.out.parent.mkdir(parents=True, exist_ok=True)
        self.out.write_bytes(b"mp4")
        return Built(self.name, self.out, True, receipt={"ok": "1"})

    monkeypatch.setattr(Video, "finish", fake_finish)
    monkeypatch.setattr(
        "explainer_dsl.cli.evaluate_video",
        lambda vid, **kw: EvalReceipt(
            video=vid, score=100, ok=True, aspect="1:1", fps=60.0,
            lufs=-14.0, true_peak_dbtp=-1.8, report_path=vid.with_suffix(".eval.json"),
        ),
    )
    out_mp4 = tmp_path / "showcase.square.mp4"
    _, built, _ = build(EXAMPLES / "font_computers_v11.beat", "square", out_mp4, run_eval=True, strict_eval=True)
    assert built.ok and built.receipt["video_eval_score"] == "100"
    manifest_data = json.loads(out_mp4.with_suffix(".manifest.json").read_text())
    assert manifest_data["video_eval"]["score"] == 100 and manifest_data["video_eval"]["ok"] is True


def test_real_showcase_deck_typechecks_cleanly():
    deck, warnings = check((EXAMPLES / "font_computers_v11.beat").read_text(), EXAMPLES)
    assert not warnings
    assert len(deck.beats) == 7
    assert deck.evidence_share >= 5 / 7 - 1e-6
    assert set(deck.evidence) == {"m", "p"}


def test_csv_table_supports_sha256_pinning_and_rejects_drift(dv_base):
    import hashlib

    digest = hashlib.sha256((dv_base / "parity.csv").read_bytes()).hexdigest()
    good = wrap_deck("""
        matrix_heatmap "Engine *parity*" {
          cols "HarfBuzz" "HarfRust"
          row "MiniMaze" p.MiniMaze.harfbuzz p.MiniMaze.harfrust
          row "TypeMan" p.TypeMan.harfbuzz p.TypeMan.harfrust
          say "Pinned CSV table passes provenance check."
        }
    """, use_csv=True).replace('table("parity.csv")', f'table("parity.csv", sha "{digest[:12]}")')
    deck, _ = check(good, dv_base)
    assert deck.evidence["p"].sha256 == digest

    bad = good.replace(digest[:12], "000000000000")
    with pytest.raises(BeatError) as caught:
        check(bad, dv_base)
    assert "E0304" in caught.value.codes


def test_cli_render_alias_with_eval_strict(tmp_path, monkeypatch, capsys):
    from explainer_dsl.video import Built, Video

    def fake_finish(self):
        self.out.parent.mkdir(parents=True, exist_ok=True)
        self.out.write_bytes(b"mp4")
        return Built(self.name, self.out, True, receipt={"ok": "1"})

    monkeypatch.setattr(Video, "finish", fake_finish)
    monkeypatch.setattr(
        "explainer_dsl.cli.evaluate_video",
        lambda vid, **kw: EvalReceipt(
            video=vid, score=100, ok=True, aspect="9:16", fps=60.0,
            lufs=-14.0, true_peak_dbtp=-1.9, report_path=vid.with_suffix(".eval.json"),
        ),
    )
    out = tmp_path / "out.reel.mp4"
    rc = main(["render", str(EXAMPLES / "font_computers_v11.beat"), "--target", "reel", "--eval", "--strict", "-o", str(out)])
    assert rc == 0
    assert "score=100/100" in capsys.readouterr().out


def test_parser_separates_string_label_from_negative_number():
    from explainer_dsl.parser import parse

    prog = parse('deck "Neg" { waterfall_delta "T" { step "Prune" -118.4KB; for 2.4s } }')
    prop = prog.deck.stmts[0].props[0]
    assert len(prop.items) == 2
    assert prop.items[0].value == "Prune" and prop.items[1].value == -118.4 and prop.items[1].unit == "KB"



@pytest.mark.parametrize("old,new,code", [
    ("region pacific", "region [20, -30, 0, 80]", "E0105"),
    ("region pacific", "region [-181, -30, 10, 80]", "E0105"),
    ("region pacific", "region europee", "E0105"),
    ("m.airports.RJTT.lat", "-91", "E0105"),
    ("m.airports.KSFO.lon", "181", "E0105"),
    ('hub sfo "San Francisco"', 'hub hnd "San Francisco"', "E0105"),
    ('"Tokyo"', '""', "E0105"),
    ("route hnd -> sfo", "route hnd -> xxx", "E0105"),
    ("focus hnd -> sfo", "focus sfo -> hnd", "E0105"),
    ("value=m.direct", "value=9876", "E0308"),
    ("value=m.direct", 'label="9876 km"', "E0308"),
    ("value=m.direct", 'style=unknown', "E0105"),
    ('"Tokyo"', '"Tokyo 9876"', "E0308"),
    ('"Tokyo"', '"Gate A9876"', "E0308"),
    ("{m.via}", "9876 km", "E0308"),
])
def test_invalid_beat_maps_fail_before_render(old, new, code):
    source = (EXAMPLES / "pacific.beat").read_text()
    with pytest.raises(BeatError) as exc:
        check(source.replace(old, new, 1), EXAMPLES)
    assert code in exc.value.codes


@pytest.mark.parametrize("kind", ["map", "route_map"])
def test_map_styles_share_evidence_geometry_and_timing(kind, tmp_path):
    from xml.etree import ElementTree
    from explainer_dsl.json_checker import check_json

    source = (EXAMPLES / "pacific.beat").read_text().replace('route_map "', f'{kind} "')
    direct = json.loads((EXAMPLES / "pacific.json").read_text())
    assert not check_json(direct, EXAMPLES)
    decks = [check(source, EXAMPLES, style=style)[0] for style in ("vox", "wendover")]
    assert decks[0].evidence == decks[1].evidence
    assert [(b.card, b.seconds) for b in decks[0].beats] == [(b.card, b.seconds) for b in decks[1].beats]
    for deck in decks:
        card = deck.beats[1].card
        assert deck.beats[1].grounded
        for key in ("routes", "hubs", "focus", "region", "unit"):
            assert card[key] == direct["cards"][1][key]
        for w, h in ((936, 700), (936, 1100), (1696, 720)):
            svg = render_dataviz_svg(card, w, h, animate=True, style=deck.style)
            text = "".join(ElementTree.fromstring(svg).itertext())
            assert all(v in text for v in ("Tokyo", "San Francisco", "8,285 km"))
            assert BANNED_CYAN not in svg.lower() and "\u2014" not in svg
        page = tmp_path / f"{deck.style}.html"
        run(deck, Essay(page))
        assert "8,285 km" in page.read_text()


def test_great_circle_takes_short_path_across_date_line():
    from explainer_dsl.map_svg import great_circle

    points = list(great_circle({"lat": 35, "lon": 140}, {"lat": 38, "lon": -122}))
    assert points[0] == pytest.approx((140, 35))
    assert points[-1] == pytest.approx((238, 38))
    assert max(abs(a[0] - b[0]) for a, b in zip(points, points[1:])) < 2
    assert max(p[1] for p in points) > 45
