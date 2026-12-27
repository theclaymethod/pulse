import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from conftest import BASE, edit

from explainer_dsl.checker import check
from explainer_dsl.cli import ALL_TARGETS, build, build_all, main, publish_deck, watch
from explainer_dsl.diagnostics import BeatError
from explainer_dsl.effects import HANDLERS, run
from explainer_dsl.ir import KINDS
from explainer_dsl.video import Built, Landscape, Square, renderer_path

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


@pytest.mark.parametrize("seconds, ok", [(9.0, True), (5.0, False), (13.0, False)])
def test_a_finished_video_outside_its_declared_budget_fails_the_build(accepts, tmp_path, monkeypatch, seconds, ok):
    rendered = Built("square", tmp_path / "out.mp4", True, measured=[{"seconds": seconds / 2}, {"seconds": seconds / 2}])
    monkeypatch.setattr(Square, "produce", lambda self: rendered)
    deck = accepts(edit('deck "Fixture" {', 'deck "Fixture" : Explainer<1:1, 6s..12s> {'))
    built = run(deck, Square(tmp_path / "out.mp4"))
    assert built.ok is ok and built.receipt["runtime"] == f"{seconds:.2f}"
    assert ("error[E0204]" in built.log) is not ok


@pytest.mark.parametrize("header, stops", [(' : Explainer<1:1, 6s..32s>', True), ("", False)])
def test_locked_speech_is_held_to_a_declared_budget_before_capture(accepts, tmp_path, monkeypatch, header, stops):
    from explainer_dsl import dataviz

    class Captured(Exception):
        pass

    def speak(cards, *_, **__):
        for card in cards:
            card["_voice_seconds"] = 40.0
        return "test"

    def capture(*_, **__):
        raise Captured

    monkeypatch.delenv("BEAT_FAST_EXPLAINER", raising=False)
    monkeypatch.setattr(dataviz, "_synth_voices", speak)
    monkeypatch.setattr(dataviz, "attach_shots", capture)
    video = Square(tmp_path / "out.mp4")
    # Long enough that the locked speech runs past 32s, the default an undeclared deck must not be held to here.
    beats = '  proof shot "Same *output*" { say "The output is the same." }\n' * 8
    deck = accepts(edit('deck "Fixture"', f'deck "Fixture"{header}', edit("  stamp", beats + "  stamp")))
    if stops:
        built = run(deck, video)
        assert not built.ok and "error[E0204]" in built.log and "shorten lines by" in built.log
        assert float(built.receipt["runtime"]) > 32 and not built.path.exists()
    else:
        with pytest.raises(Captured):
            run(deck, video)


@pytest.mark.parametrize("seconds, ok", [(5.94, False), (5.96, True), (12.04, True), (12.06, False), (0, False), (float("nan"), False)])
def test_check_runtime_reads_a_budget_to_the_tenth(seconds, ok):
    from explainer_dsl.ir import DurationError, check_runtime
    if ok:
        check_runtime(seconds, (6, 12))
    else:
        with pytest.raises(DurationError):
            check_runtime(seconds, (6, 12))


def test_starred_flow_labels_and_delta_captions_draw_as_highlights(accepts, tmp_path, monkeypatch):
    from explainer_dsl import video as video_module
    from explainer_dsl.dataviz import _card_html
    from explainer_dsl.pages import Sheet
    body = '  flow "Source" -> "*Beat* & check": "Beat checks it."\n  delta m.css.before -> m.css.after "R&D *CSS*": "It got smaller."\n  stamp'
    deck = accepts(edit("  stamp", body))
    flow, delta = deck.beats[3].card, deck.beats[4].card
    for card, bold in ((flow, "Beat"), (delta, "CSS")):
        page = Sheet().card({"card": card, "moves": []})
        assert f"<mark>{bold}</mark>" in page and "*" not in page and "&amp;amp;" not in page
    native = _card_html(delta, "1:1", "v11", 4, 6, 2.0)[0]
    assert "R&amp;D <span class='hl'>CSS</span>" in native
    monkeypatch.setenv("BEAT_FAST_EXPLAINER", "/nonexistent")
    chosen = []
    monkeypatch.setattr(video_module, "render_v11_video", lambda *a, **k: chosen.append(1) or {"ok": 1, "receipt": {}, "measured": [], "log": ""})
    run(accepts(edit("  stamp", body.split("\n")[0] + "\n  stamp")), Square(tmp_path / "flow.mp4"))
    assert chosen == [1]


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



def test_inline_plate_tracks_evidence_and_changes_hash(base):
    from conftest import png

    source = BASE.replace('use shot = file("shot.png")', '').replace(
        'proof shot "Real compiler *output*" {', 'proof "Real compiler *output*" { media: "shot.png";')
    deck, warnings = check(source, base)
    assert not warnings
    assert deck.beats[1].grounded
    assert deck.beats[1].card["media"] == str((base / "shot.png").resolve())
    png(base / "shot.png", shade=32)
    assert check(source, base)[0].hash != deck.hash


@pytest.mark.parametrize("prop, code", [
    ('clip: "shot.png"', "E0302"),
    ('media: "missing.png"', "E0302"),
    ('media: "shot.png"; clip: "demo.mp4"', "E0102"),
    ('media: "shot.png"; media: "shot.png"', "E0102"),
])
def test_plate_requires_one_matching_source(rejects, prop, code):
    rejects(BASE.replace('proof shot "Real compiler *output*" {', f'proof "Proof" {{ {prop};'), code)


@pytest.mark.parametrize("duration, risk", [(2, False), (2.1, True)])
def test_cadence_checks_six_second_boundary(base, duration, risk):
    source = f'''deck "Timing" {{
      hook "Look" {{ for 1.5s }}
      proof "First" {{ media: "shot.png"; for 2s }}
      proof "Second" {{ media: "shot.png"; for 2s }}
      proof "Third" {{ media: "shot.png"; for {duration}s }}
      stamp "End" {{ item "A" DONE; item "B" DONE; item "C" DONE; for 2s }}
    }}'''
    _, warnings = check(source, base)
    assert any(w.code == "W0606" and w.severity == "warning" for w in warnings) == risk


def test_check_voice_override_rejects_retired_engine(base, capsys):
    path = base / "voice.beat"
    path.write_text(BASE.replace("  use shot", "  voice af_heart @ 1.4x\n  use shot"))
    assert main(["check", str(path)]) == 0
    assert "wpm=248" in capsys.readouterr().out
    with pytest.raises(SystemExit) as exc:
        main(["check", str(path), "--voice", "qwen3"])
    assert exc.value.code == 2 and "studio-narrator" in capsys.readouterr().err


@pytest.mark.render
def test_native_plates_show_full_image_and_late_clip_frames(base):
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=red:s=320x160:d=2",
                    "-vf", "drawbox=color=blue:t=fill:enable='gte(t,1.5)'", str(base / "clip.mp4")], check=True)
    path = base / "plates.beat"
    path.write_text('''deck "Plates" {
      hook "Look" { for 1.4s }
      proof "Still" { media: "shot.png"; for 2s }
      proof "Film" { clip: "clip.mp4"; for 2.4s }
      stamp "End" { item "A" DONE; item "B" DONE; item "C" DONE; for 2s }
    }''')
    _, built, _ = build(path, "square", base / "plates.mp4", music="m3")
    assert built.ok, built.log

    def pixel(t, x=540, y=540):
        return tuple(subprocess.check_output([
            "ffmpeg", "-v", "error", "-ss", str(t), "-i", str(built.path), "-frames:v", "1",
            "-vf", f"format=rgb24,crop=1:1:{x}:{y}", "-f", "rawvideo", "-",
        ]))

    assert all(190 <= n <= 210 for n in pixel(2))
    assert min(pixel(2, 90)) > 220
    assert pixel(4)[0] > 220
    assert min(pixel(4, y=305)) > 220
    assert pixel(5.2)[2] > 220
    assert pixel(5.7)[2] > 220


def test_distinct_plate_resets_cadence_and_copy_does_not(base):
    from conftest import png

    source = '''deck "Timing" {
      hook "Look" { for 1.5s }
      proof "First" { media: "shot.png"; for 2.2s }
      proof "Second" { media: "copy.png"; for 2.2s }
      proof "Third" { media: "shot.png"; for 2.2s }
      stamp "End" { item "A" DONE; item "B" DONE; item "C" DONE; for 2s }
    }'''
    (base / "copy.png").write_bytes((base / "shot.png").read_bytes())
    assert any(w.code == "W0606" for w in check(source, base)[1])
    png(base / "copy.png", shade=12)
    assert not check(source, base)[1]


def test_retired_deck_can_be_inspected_but_never_rendered(base):
    source = BASE.replace("  use shot", "  voice qwen3 @ 1.9x\n  use shot")
    deck, warnings = check(source, base)
    assert any(w.code == "W0611" and "studio-narrator" in w.message for w in warnings)
    path = base / "archived.beat"
    path.write_text(source)
    with pytest.raises(ValueError, match="studio-narrator"):
        build(path, "square", base / "archive.mp4")


def test_fframes_and_export_agree_on_checked_motion_and_timing(tmp_path):
    source = EXAMPLES / "kinetic_type_showcase.beat"
    out = tmp_path / "movie"
    deck, built, _ = build(source, "portrait", out, backend="fframes")
    assert built.ok and built.target == "fframes"
    other = tmp_path / "export"
    assert main(["export", str(source), "--to", "fframes", str(other)]) == 0
    ir = json.loads((out / "scene_ir.json").read_text())
    assert ir == json.loads((other / "scene_ir.json").read_text())
    assert (ir["width"], ir["height"], ir["fps"]) == (1080, 1440, 60)
    assert sum(round(scene["duration"] * 60) for scene in ir["scenes"]) == round(deck.seconds * 60)
    assert [layer["args"][0] for layer in ir["scenes"][0]["layers"][:2]] == ["One second.", deck.title]
    layers = [layer for scene in ir["scenes"] for layer in scene["layers"]]
    assert any(layer.get("ease") == {"spring": [720, 48, 1.5]} for layer in layers)
    assert any(layer["op"] == "morph_num" and layer["args"] == [0, 20] for layer in layers)


def test_fframes_preserves_existing_project_and_rejects_invalid_input(tmp_path):
    assert main(["build", str(EXAMPLES / "bad_claim.beat"), "--backend", "fframes", "-o", str(tmp_path)]) == 1
    assert not list(tmp_path.iterdir())
    manifest = tmp_path / "Cargo.toml"
    manifest.write_text("my project")
    assert main(["build", str(EXAMPLES / "minimal.beat"), "--backend", "fframes", "-o", str(tmp_path)]) == 1
    assert list(tmp_path.iterdir()) == [manifest] and manifest.read_text() == "my project"


def test_portrait_export_embeds_local_media_and_separate_poster_description(tmp_path):
    source = EXAMPLES / "minimal.beat"
    out = tmp_path / "rust"
    assert main(["build", str(source), "--target", "portrait", "--backend", "fframes", "-o", str(out)]) == 0
    ir = json.loads((out / "scene_ir.json").read_text())
    assert ir["scenes"][0]["layers"][-1]["args"] == ["Smallest honest deck"]
    assert (out / "still-1.png").read_bytes() == (EXAMPLES / "evidence/diagnostics.png").read_bytes()
    assert str(EXAMPLES.resolve()) not in json.dumps(ir)


def test_check_json_cli_replays_lowered_deck_and_identifies_spoken_edit(accepts, base, capsys):
    run(accepts(BASE), Square(base / "out.mp4", render=False))
    path = base / "out.deck.json"
    cmd = ["check-json", str(path), "--evidence", "metrics.json", "--json"]
    assert main(cmd) == 0
    assert json.loads(capsys.readouterr().out) == {"ok": True, "diagnostics": []}
    deck = json.loads(path.read_text())
    deck["cards"][2]["voice"] = "We passed 13 tests."
    path.write_text(json.dumps(deck))
    assert main(cmd) == 1
    [error] = json.loads(capsys.readouterr().out)["diagnostics"]
    assert (error["path"], error["code"]) == ("cards[2].voice", "E0308")
    assert "13" in error["message"] and error["help"]
    path.write_text("{")
    assert main(["check-json", str(path)]) == 1
    assert "E0002" in capsys.readouterr().err


@pytest.mark.parametrize("card,code,field", [
    ({"type": "callout", "text": "Faster", "stat": "10x", "seconds": 2}, "E0301", "stat"),
    ({"type": "callout", "text": "Tests passed", "voice": "We got 30x faster."}, "E0308", "voice"),
    ({"type": "proof", "headline": "Saved run", "media": "missing.png", "seconds": 2}, "E0302", "media"),
])
def test_json_cli_rejects_before_synthesis(base, monkeypatch, capsys, card, code, field):
    path = base / "deck.json"
    path.write_text(json.dumps({"cards": [card], "evidence": "metrics.json"}))
    monkeypatch.setattr("explainer_dsl.video.render_v11_video", lambda *a, **kw: pytest.fail("render started"))
    assert main(["check", str(path), "--json"]) == 1
    [error] = json.loads(capsys.readouterr().out)["diagnostics"]
    assert (error["code"], error["path"]) == (code, f"cards[0].{field}")
    for command in ("build", "build-json"):
        assert main([command, str(path), "-o", str(base / "out/movie.mp4")]) == 1
        assert f"error[{code}]" in capsys.readouterr().err
        assert not (base / "out").exists()


@pytest.mark.parametrize("seconds,budget", [(2.1, [1, 2]), (0.8, [1.8, 3])])
def test_json_cli_rechecks_measured_audio_before_capture(base, monkeypatch, capsys, seconds, budget):
    path = base / "deck.json"
    path.write_text(json.dumps({"budget": budget, "cards": [
        {"type": "callout", "text": "Saved run", "voice": "This is a saved run for the checker."},
    ]}))

    def synth(cards, name, tempo, engine, work):
        cards[0]["_voice_seconds"] = seconds
        return "say"

    monkeypatch.setattr("explainer_dsl.dataviz.CHROME_CANDIDATES", [str(path)])
    monkeypatch.setattr("explainer_dsl.dataviz._synth_voices", synth)
    monkeypatch.setattr("explainer_dsl.dataviz._ChromeCDP", lambda *a, **kw: pytest.fail("capture started"))
    assert main(["check", str(path)]) == 0
    assert main(["build", str(path), "--voice", "say", "-o", str(base / "movie.mp4")]) == 1
    error = capsys.readouterr().err
    assert "E0204" in error and "measured duration" in error
    assert not list(base.glob("movie*"))


@pytest.mark.parametrize("command,style,target,aspect", [
    ("build", "swiss", "square", "1:1"), ("build-json", "obsidian", "portrait", "3:4"),
    ("render", "hinoki", "landscape", "16:9"), ("build", "braun", "square", "1:1"),
    ("build-json", "real_engineering", "feed", "4:5"),
    ("build", "glass", "portrait", "3:4"), ("build", "riso", "landscape", "16:9"),
    ("render", "branch", "portrait", "3:4"), ("build-json", "codingtrain", "square", "1:1"),
])
def test_json_cli_builds_checked_media_and_records_eval(base, monkeypatch, capsys, command, style, target, aspect):
    from explainer_dsl.eval_runner import EvalReceipt

    path = base / "deck.json"
    source = json.dumps({"budget": [3, 6], "cards": [
        {"type": "hook", "text": "Tests passed", "say": "We passed twelve tests."},
        {"type": "proof", "headline": "Saved run", "media": "shot.png", "seconds": 2},
    ]})
    path.write_text(source)
    out = base / "movie.mp4"

    def render(deck, output, **opts):
        assert deck["cards"][0]["voice"] == "We passed twelve tests."
        assert Path(deck["cards"][1]["media"]).read_bytes() == (base / "shot.png").read_bytes()
        assert deck["style"] == style and deck["aspect"] == aspect
        assert (opts["engine"], opts["music"], opts["duration_budget"]) == ("say", "m1", (3, 6))
        output.touch()
        return dict(ok=True, receipt={"style": style}, measured=[{"start": 0}], log="rendered",
                    contact=base / "movie-contact.png")

    monkeypatch.setattr("explainer_dsl.video.render_v11_video", render)
    monkeypatch.setattr("explainer_dsl.cli.evaluate_video", lambda video, **kw: EvalReceipt(video, 100, True))
    args = [str(path), "--evidence", "metrics.json"]
    assert main(["check", *args, "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == {"ok": True, "diagnostics": []}
    assert main([command, *args, "--style", style, "--target", target, "--voice", "say",
                 "--music", "m1", "-o", str(out)]) == 0
    report = json.loads(out.with_suffix(".manifest.json").read_text())
    assert report["target"] == target and report["video_eval"]["score"] == 100
    assert report["files"]["contact"].endswith("movie-contact.png")
    assert path.read_text() == source


@pytest.mark.render
@pytest.mark.skipif(not shutil.which("say") or not shutil.which("video-eval"), reason="local speech and video-eval required")
def test_json_build_renders_local_mp4_and_contact_sheet(base, accepts):
    path = base / "input.deck.json"
    run(accepts(BASE), Square(base / "input.mp4", render=False))
    output = base / "movie.mp4"
    assert main(["build", str(path), "--style", "swiss", "--evidence", "metrics.json",
                 "--voice", "studio-narrator", "--music", "none", "-o", str(output)]) == 0
    manifest = json.loads(output.with_suffix(".manifest.json").read_text())
    assert manifest["receipt"]["webgl_contexts"] == 0
    assert Path(manifest["files"]["contact"]).stat().st_size > 0
    assert manifest["video_eval"]["fps"] == 60 and manifest["video_eval"]["decode_errors"] == 0
    assert len(manifest["measured"]) == 4


@pytest.mark.parametrize("field,value", [("voice", "say"), ("budget", [20, 3]), ("aspect", []), ("style", "unknown")])
def test_json_cli_rejects_malformed_options(base, capsys, field, value):
    path = base / "deck.json"
    path.write_text(json.dumps({field: value, "cards": [{"type": "hook", "text": "Ready", "seconds": 1.5}]}))
    assert main(["check", str(path), "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["diagnostics"][0]["path"] == field
    assert main(["build", str(path)]) == 1
    assert not list(base.glob("*.mp4"))
