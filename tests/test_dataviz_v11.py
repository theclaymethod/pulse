"""Pulse v1 tests: 5 data-viz primitives, JSON/CSV provenance, craft checks, and video-eval integration."""
from __future__ import annotations

import json
import textwrap
from pathlib import Path

import pytest

from pulse_deck.checker import check
from pulse_deck.cli import build, main
from pulse_deck.craft_checks import (
    BANNED_CYAN,
)
from pulse_deck.dataviz import render_dataviz_svg
from pulse_deck.diagnostics import PulseError
from pulse_deck.effects import run
from pulse_deck.eval_runner import EvalReceipt
from pulse_deck.ir import DATAVIZ_KINDS
from pulse_deck.pages import Essay
from pulse_deck.video import Landscape, Reel, Square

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
        f'  hook "Pulse v1 *charts*" {{ say "Pulse checks every plotted number." }}\n'
        f"{textwrap.indent(textwrap.dedent(body).strip(), '  ')}\n"
        f'  stamp "Verified" {{ item "Charts" DONE; item "Proof" DONE; item "Eval" LIVE; say "Charts, proof and eval verified." }}\n'
        f"}}\n"
    )


def test_all_five_dataviz_primitives_render_valid_svg_without_banned_tokens():
    deck, warnings = check((EXAMPLES / "font_computers_v11.pulse").read_text(), EXAMPLES)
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
    deck, _ = check((EXAMPLES / "font_computers_v11.pulse").read_text(), EXAMPLES)
    out_html = tmp_path / "showcase.essay.html"
    built = run(deck, Essay(out_html))
    assert built.ok and out_html.is_file()
    html_text = out_html.read_text()
    for kind in DATAVIZ_KINDS:
        assert f"class='card {kind}'" in html_text
    assert html_text.count("<svg") >= 5
    assert "\u2014" not in html_text and BANNED_CYAN not in html_text.lower()


def test_video_handlers_lower_all_three_aspects(tmp_path):
    deck, _ = check((EXAMPLES / "font_computers_v11.pulse").read_text(), EXAMPLES)
    for cls, aspect in ((Square, "1:1"), (Reel, "9:16"), (Landscape, "16:9")):
        out = tmp_path / f"out.{cls.name}.mp4"
        run(deck, cls(out, render=False))
        lowered = json.loads(out.with_suffix(".deck.json").read_text())
        assert lowered["aspect"] == aspect
        assert [c["type"] for c in lowered["cards"]] == [
            "hook", "bar_compare", "pareto_scatter", "spark_trend", "waterfall_delta", "matrix_heatmap", "stamp"
        ]


def test_build_with_eval_embeds_video_eval_in_manifest(tmp_path, monkeypatch):
    from pulse_deck.video import Built, Video

    def fake_finish(self):
        self.out.parent.mkdir(parents=True, exist_ok=True)
        self.out.write_bytes(b"mp4")
        return Built(self.name, self.out, True, receipt={"ok": "1"})

    monkeypatch.setattr(Video, "finish", fake_finish)
    monkeypatch.setattr(
        "pulse_deck.cli.evaluate_video",
        lambda vid, **kw: EvalReceipt(
            video=vid, score=100, ok=True, aspect="1:1", fps=60.0,
            lufs=-14.0, true_peak_dbtp=-1.8, report_path=vid.with_suffix(".eval.json"),
        ),
    )
    out_mp4 = tmp_path / "showcase.square.mp4"
    _, built, _ = build(EXAMPLES / "font_computers_v11.pulse", "square", out_mp4, run_eval=True, strict_eval=True)
    assert built.ok and built.receipt["video_eval_score"] == "100"
    manifest_data = json.loads(out_mp4.with_suffix(".manifest.json").read_text())
    assert manifest_data["video_eval"]["score"] == 100 and manifest_data["video_eval"]["ok"] is True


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
    with pytest.raises(PulseError) as caught:
        check(bad, dv_base)
    assert "E0304" in caught.value.codes


def test_cli_render_alias_with_eval_strict(tmp_path, monkeypatch, capsys):
    from pulse_deck.video import Built, Video

    def fake_finish(self):
        self.out.parent.mkdir(parents=True, exist_ok=True)
        self.out.write_bytes(b"mp4")
        return Built(self.name, self.out, True, receipt={"ok": "1"})

    monkeypatch.setattr(Video, "finish", fake_finish)
    monkeypatch.setattr(
        "pulse_deck.cli.evaluate_video",
        lambda vid, **kw: EvalReceipt(
            video=vid, score=100, ok=True, aspect="9:16", fps=60.0,
            lufs=-14.0, true_peak_dbtp=-1.9, report_path=vid.with_suffix(".eval.json"),
        ),
    )
    out = tmp_path / "out.reel.mp4"
    rc = main(["render", str(EXAMPLES / "font_computers_v11.pulse"), "--target", "reel", "--eval", "--strict", "-o", str(out)])
    assert rc == 0
    assert "score=100/100" in capsys.readouterr().out


@pytest.mark.parametrize("kind", ["map", "route_map"])
def test_map_styles_share_evidence_geometry_and_timing(kind, tmp_path):
    from xml.etree import ElementTree
    from pulse_deck.json_checker import check_json

    source = (EXAMPLES / "pacific.pulse").read_text().replace('route_map "', f'{kind} "')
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
