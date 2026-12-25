import importlib.util
import json
import subprocess
from pathlib import Path

import pytest
from conftest import BASE

from explainer_dsl.checker import check
from explainer_dsl.cli import ALL_TARGETS, build, build_all, main, publish_deck, watch
from explainer_dsl.diagnostics import BeatError
from explainer_dsl.effects import HANDLERS, run
from explainer_dsl.ir import KINDS
from explainer_dsl.video import Landscape, Square, renderer_path

EXAMPLES = Path(__file__).parent.parent / "examples"
ENGINE = Path.home() / "dev/explainer-cards/render_deck.py"
needs_renderer = pytest.mark.skipif(not renderer_path(), reason="fast-explainer is not installed")


def test_lowered_deck_matches_the_fast_explainer_schema(accepts, tmp_path):
    run(accepts(BASE), Square(tmp_path / "out.mp4", render=False))
    deck = json.loads((tmp_path / "out.deck.json").read_text())
    assert deck["voice"] == {"name": "af_heart", "tempo": 1.65}
    assert [card["type"] for card in deck["cards"]] == ["hook", "proof", "callout", "stamp"]
    assert deck["cards"][0] == {"type": "hook", "text": "Typed explainers *work*", "voice": "This deck passed the typechecker."}
    assert deck["cards"][2]["stat"] == "12"
    assert Path(deck["cards"][1]["media"]).is_absolute()


@needs_renderer
def test_lowered_deck_passes_the_renderer_validator(accepts, tmp_path):
    run(accepts(BASE), Square(tmp_path / "out.mp4", render=False))
    result = subprocess.run([renderer_path(), "validate", str(tmp_path / "out.deck.json")], capture_output=True, text=True)
    assert result.returncode == 0 and result.stdout.startswith("ok=1 cards=4")


@pytest.mark.skipif(not ENGINE.exists(), reason="explainer-cards checkout not found")
def test_budgets_stay_in_step_with_the_renderer_templates():
    spec = importlib.util.spec_from_file_location("render_deck", ENGINE)
    engine = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(engine)
    assert set(KINDS) == set(engine.TEMPLATES)
    for kind, template in engine.TEMPLATES.items():
        assert KINDS[kind]["seconds"] == template["seconds"], kind
        assert KINDS[kind]["caps"] == template["caps"], kind


def test_the_shipped_example_typechecks():
    deck, warnings = check((EXAMPLES / "beat_ships.beat").read_text(), EXAMPLES)
    assert not warnings and len(deck.beats) == 10 and deck.evidence_share >= 1 / 3
    assert deck.publish == ["CTX-PROD-236"] and deck.emits == ["square", "reel", "essay", "sheet"]


def test_the_bad_example_is_rejected_for_exactly_three_reasons():
    with pytest.raises(BeatError) as caught:
        check((EXAMPLES / "bad_claim.beat").read_text(), EXAMPLES)
    assert caught.value.codes == ["E0302", "E0201", "E0301"]
    assert [d.span.line for d in caught.value.diagnostics] == [8, 14, 19]


def test_cli_exit_codes_and_diagnostics(capsys):
    assert main(["check", str(EXAMPLES / "beat_ships.beat")]) == 0
    assert capsys.readouterr().out.startswith("ok=1 ")
    assert main(["check", str(EXAMPLES / "bad_claim.beat")]) == 1
    shown = capsys.readouterr().err
    assert "error[E0301]" in shown and "bad_claim.beat:19:45" in shown and "\u2014" not in shown


def test_a_rejected_deck_never_reaches_the_renderer(tmp_path):
    with pytest.raises(BeatError):
        build(EXAMPLES / "bad_claim.beat", "square", tmp_path / "never.mp4")
    assert not list(tmp_path.iterdir())


@needs_renderer
@pytest.mark.render
def test_a_valid_program_renders_a_real_square_video(tmp_path):
    deck, built, _ = build(EXAMPLES / "minimal.beat", "square", tmp_path / "minimal.mp4")
    assert built.ok, built.log
    assert built.receipt["ok"] == "1" and built.receipt["video"] == "1080x1080@60"
    assert built.receipt["cards"] == str(len(deck.beats)) and built.receipt["checks"] == "decode:0"
    assert "black:0" in built.log and "lufs:-14." in built.log
    assert [beat["kind"] for beat in built.measured] == [beat.kind for beat in deck.beats]
    assert built.measured[0]["start"] == 0.0
    assert built.path.stat().st_size > 100_000 and built.files["contact"].exists()
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                            "-of", "csv=p=0", str(built.path)], capture_output=True, text=True)
    assert probe.stdout.strip() == "1080,1080"
    manifest = json.loads((tmp_path / "minimal.manifest.json").read_text())
    assert manifest["receipt"]["ok"] == "1" and len(manifest["beats"]) == 4


@needs_renderer
@pytest.mark.render
def test_a_valid_program_renders_a_real_reel_video(tmp_path):
    deck, built, _ = build(EXAMPLES / "minimal.beat", "reel", tmp_path / "minimal.reel.mp4")
    assert built.ok, built.log
    assert built.receipt["ok"] == "1" and built.receipt["video"] == "1080x1920@60"
    assert built.receipt["cards"] == str(len(deck.beats)) and built.receipt["checks"] == "decode:0"
    assert "black:0" in built.log and "lufs:-14." in built.log
    assert built.path.stat().st_size > 100_000 and built.files["contact"].exists()
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                            "-of", "csv=p=0", str(built.path)], capture_output=True, text=True)
    assert probe.stdout.strip() == "1080,1920"


def test_cli_targets_lists_all_v1_handlers(capsys):
    assert main(["targets"]) == 0
    out = capsys.readouterr().out
    for name in ("square", "reel", "landscape", "essay", "sheet", "publish", "dry"):
        assert name in out


def test_landscape_target_lowers_to_16_9_and_validates(accepts, tmp_path):
    run(accepts(BASE), Landscape(tmp_path / "wide.mp4", render=False))
    deck = json.loads((tmp_path / "wide.deck.json").read_text())
    assert deck["aspect"] == "16:9"
    if renderer_path():
        res = subprocess.run([renderer_path(), "validate", str(tmp_path / "wide.deck.json")], capture_output=True, text=True)
        assert res.returncode == 0


def test_build_all_runs_all_five_canonical_targets(base, tmp_path, monkeypatch):
    from explainer_dsl.video import Built, Video

    deck_file = base / "deck.beat"
    deck_file.write_text(BASE)

    def fake_video_finish(self):
        self.out.parent.mkdir(parents=True, exist_ok=True)
        self.out.write_bytes(b"mp4")
        deck_json = self.out.with_suffix(".deck.json")
        deck_json.write_text(json.dumps(self.lowered(), indent=1))
        return Built(self.name, self.out, True, receipt={"ok": "1", "aspect": self.resolved}, files={"deck": deck_json})

    monkeypatch.setattr(Video, "finish", fake_video_finish)
    _, results, _ = build_all(deck_file, tmp_path / "out")
    assert [r.target for r in results] == list(ALL_TARGETS)
    assert all(r.ok for r in results)
    for target, ext in (("square", ".mp4"), ("reel", ".mp4"), ("landscape", ".mp4"), ("essay", ".html"), ("sheet", ".pdf")):
        assert (tmp_path / "out" / f"deck.{target}{ext}").exists()
        assert (tmp_path / "out" / f"deck.{target}.manifest.json").exists()


def test_cli_watch_once_builds_essay_preview(base, capsys):
    deck_file = base / "watch_demo.beat"
    deck_file.write_text(BASE)
    out_html = base / "preview.html"
    assert main(["watch", str(deck_file), "-o", str(out_html), "--once"]) == 0
    assert out_html.is_file() and "Typed explainers" in out_html.read_text()
    assert "[watch] ok=1" in capsys.readouterr().out


def test_watch_rebuilds_on_save_and_recovers_from_type_error(base, capsys):
    deck_file = base / "live.beat"
    deck_file.write_text(BASE)
    out_html = base / "live.essay.html"
    step = {"n": 0}

    def mutate(_interval):
        step["n"] += 1
        if step["n"] == 1:
            # Introduce a literal-string numeral error on save 1
            deck_file.write_text(BASE.replace("Real compiler *output*", "Site, *60fps shaders*"))
        elif step["n"] == 2:
            # Fix it on save 2
            deck_file.write_text(BASE.replace("Typed explainers *work*", "Beat v1.0 *ships*"))

    rc = watch(deck_file, out_html, interval=0.0, max_cycles=3, sleep=mutate)
    assert rc == 0
    captured = capsys.readouterr()
    assert "error[E0308]" in captured.err
    assert "Beat v1.0" in out_html.read_text()


def test_cli_publish_dry_run_default_and_execute_flag(base, capsys):
    deck_file = base / "pub.beat"
    deck_file.write_text(BASE.replace("  hook", '  publish "CTX-PROD-244"\n  hook'))
    artifact = base / "pub.square.mp4"
    artifact.write_bytes(b"mp4-bytes")

    assert main(["publish", str(deck_file), "--drop-url", "https://example.invalid/drop", "--file", str(artifact)]) == 0
    out = capsys.readouterr().out
    assert "dry_run=1" in out and "curl -fsS" in out and "CTX-PROD-244" in out
    manifest = json.loads((base / "pub.publish.manifest.json").read_text())
    assert manifest["receipt"]["mode"] == "dry-run"

    calls = []

    def fake_curl(cmd, **kwargs):
        calls.append(cmd)
        class R:
            returncode = 0
            stdout = '{"ok":true,"id":"abc123"}'
            stderr = ""
        return R()

    _, built, _ = publish_deck(
        deck_file,
        drop_url="https://example.invalid/drop",
        artifact=artifact,
        text="Ship Beat v1.0",
        execute=True,
        runner=fake_curl,
    )
    assert built.ok and len(calls) == 1
    assert built.receipt["mode"] == "execute"
    assert built.receipt["drops"][0]["response"] == {"ok": True, "id": "abc123"}


def test_cli_publish_rejects_invalid_deck_before_upload(base, capsys):
    deck_file = base / "bad.beat"
    deck_file.write_text(BASE.replace("Real compiler *output*", "Site, *60fps shaders*"))
    assert main(["publish", str(deck_file), "--drop-url", "https://example.invalid/drop", "--execute"]) == 1
    assert "error[E0308]" in capsys.readouterr().err


def test_installed_beat_cli_binary_works():
    binary = Path.home() / ".local/bin/beat"
    assert binary.exists() and binary.is_file()
    res = subprocess.run([str(binary), "check", str(EXAMPLES / "beat_ships.beat")], capture_output=True, text=True)
    assert res.returncode == 0 and res.stdout.startswith("ok=1 ")

