import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import BASE, edit

from evals.agent_ergonomics_bench import EXAMPLES, benchmark, compact, result
from explainer_dsl.cli import main
from explainer_dsl.eval_runner import EvalReceipt
from explainer_dsl.ir import ALL_KINDS
from explainer_dsl.kinetic import PRIMITIVES
from explainer_dsl.parser import parse

MINIMAL = EXAMPLES / "minimal.beat"
BAD = EXAMPLES / "bad_claim.beat"


@pytest.fixture
def log(tmp_path, monkeypatch):
    path = tmp_path / "evals" / "traces.jsonl"
    monkeypatch.setenv("BEAT_EVAL_LOG", str(path))
    return path


def rows(log):
    return [json.loads(line) for line in log.read_text().splitlines()]


def report(capsys, action="report"):
    capsys.readouterr()
    assert main(["eval", action, "--json"]) == 0
    return json.loads(capsys.readouterr().out)


def test_default_test_run_never_creates_owner_ledgers(monkeypatch, tmp_path):
    monkeypatch.delenv("BEAT_EVAL_LOG", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    assert main(["check", str(MINIMAL)]) == 0
    assert not (tmp_path / ".beat").exists()


@pytest.mark.parametrize("setting", ["off", "0", "false", ""])
def test_explicit_opt_out_is_inherited_by_cli(tmp_path, setting):
    env = dict(os.environ, HOME=str(tmp_path), BEAT_EVAL_LOG=setting)
    env.pop("PYTEST_CURRENT_TEST", None)
    subprocess.run([sys.executable, "-m", "explainer_dsl.cli", "check", str(MINIMAL)], check=True, env=env)
    assert not (tmp_path / ".beat").exists()


def test_normal_invocation_uses_private_home_ledger(tmp_path):
    env = dict(os.environ, HOME=str(tmp_path))
    for key in ("BEAT_EVAL_LOG", "PYTEST_CURRENT_TEST"):
        env.pop(key, None)
    subprocess.run([sys.executable, "-m", "explainer_dsl.cli", "check", str(MINIMAL)], check=True, env=env)
    path = tmp_path / ".beat/evals/traces.jsonl"
    assert rows(path)[0]["scene_count"] == 4
    assert path.stat().st_mode & 0o077 == 0


def test_trace_records_hash_and_vocabulary_without_source(log):
    path = EXAMPLES / "kinetic_type_showcase.beat"
    assert main(["check", str(path)]) == 0
    row, = rows(log)
    assert row["ts"] and row["duration_ms"] >= 0
    assert row["file_hash"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert row["attempt_index"] == 1 and row["success"] and row["command"] == "check"
    assert row["scene_count"] == 10 and set(PRIMITIVES) <= set(row["primitives_used"])
    assert not row["warnings"] and not row["error_codes"] and not row["error_messages"]
    assert str(path) not in log.read_text() and "How long is one second?" not in log.read_text()


def test_failed_check_keeps_all_codes_and_points_to_implicated_scenes(log, capsys):
    assert main(["check", str(BAD)]) == 1
    row, = rows(log)
    assert not row["success"] and row["scene_count"] == 9
    assert row["error_codes"] == ["E0302", "E0201", "E0301"]
    assert len(row["error_messages"]) == 3
    assert report(capsys)["top_failing_constructs"] == {"proof": 1, "callout": 1}


def test_warning_is_not_a_failure(log, capsys):
    assert main(["check", str(MINIMAL), "--auto-tempo"]) == 0
    row, = rows(log)
    assert row["success"] and row["warnings"][0].startswith("W0609")
    assert report(capsys)["warnings"] == {"W0609": 1}


@pytest.mark.parametrize("cmd", ["render", "build"])
def test_real_essay_build_has_one_trace(cmd, log, tmp_path):
    out = tmp_path / "page.html"
    assert main([cmd, str(MINIMAL), "--target", "essay", "-o", str(out)]) == 0
    row, = rows(log)
    assert row["command"] == cmd and row["backend"] == "essay" and row["success"]
    assert "Typed explainers" in out.read_text()


@pytest.mark.parametrize("cmd", ["check", "build", "render", "eval"])
def test_rejected_source_logs_once_even_for_nested_commands(cmd, log):
    assert main([cmd, str(BAD)]) == 1
    row, = rows(log)
    assert not row["success"] and row["command"] == cmd and "E0302" in row["error_codes"]


def test_missing_source_diagnosed_and_recorded(log, tmp_path):
    assert main(["check", str(tmp_path / "none.beat")]) == 1
    assert rows(log)[0]["error_codes"] == ["IO"]


def test_invalid_utf8_still_records_failure(log, tmp_path):
    path = tmp_path / "binary.beat"
    path.write_bytes(b"\xff")
    assert main(["check", str(path)]) == 1
    assert not rows(log)[0]["success"]


def test_usage_error_and_help(log):
    with pytest.raises(SystemExit) as caught:
        main(["check"])
    assert caught.value.code == 2
    with pytest.raises(SystemExit):
        main(["eval", "score", "--help"])
    row, = rows(log)
    assert row["error_codes"] == ["CLI_USAGE"]


def test_video_eval_keeps_machine_output_and_failed_checks(log, capsys, monkeypatch, tmp_path):
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"video")
    receipt = EvalReceipt(video, 83, False, failed_checks=["decode"], raw={"score": 83})
    monkeypatch.setattr("explainer_dsl.cli.evaluate_video", lambda *a, **k: receipt)
    assert main(["eval", str(video), "--deck", str(MINIMAL), "--json"]) == 1
    assert json.loads(capsys.readouterr().out) == {"score": 83}
    row, = rows(log)
    assert row["error_codes"] == ["VIDEO_EVAL"] and row["error_messages"] == ["decode"]
    assert row["scene_count"] == 4 and row["backend"] == "video-eval"


def test_eval_from_source_uses_actual_failure_even_without_report(log, monkeypatch, tmp_path, capsys):
    from explainer_dsl.video import Built, Video

    def finish(self):
        self.out.write_bytes(b"local video")
        return Built(self.name, self.out, True)

    monkeypatch.setattr(Video, "finish", finish)
    monkeypatch.setattr("explainer_dsl.cli.evaluate_video",
                        lambda path, **kw: EvalReceipt(path, 0, False, error="missing binary"))
    assert main(["eval", str(MINIMAL), "-o", str(tmp_path / "clip.mp4")]) == 1
    assert "Hook / Type&Motion / Voice / Pacing / Visuals" in capsys.readouterr().err
    row, = rows(log)
    assert row["error_messages"] == ["missing binary"] and not row["success"]


def test_failed_log_write_cannot_change_compiler_result(log, monkeypatch):
    monkeypatch.setenv("BEAT_EVAL_LOG", str(log.parent))
    log.parent.mkdir()
    assert main(["check", str(MINIMAL)]) == 0
    assert main(["check", str(BAD)]) == 1


def test_retry_across_edits_and_interleaved_paths(log, base, capsys):
    path = base / "story.beat"
    path.write_text('deck "unfinished" {')
    assert main(["check", str(path)]) == 1
    assert main(["check", str(MINIMAL)]) == 0
    path.write_text(edit("  hook ", "  hok "))
    assert main(["check", str(path)]) == 1
    path.write_text(BASE)
    assert main(["check", str(path)]) == 0
    assert main(["check", str(path)]) == 0
    assert [r["attempt_index"] for r in rows(log)] == [1, 1, 2, 3, 1]
    assert len({r["file_hash"] for r in rows(log)}) == 4
    data = report(capsys)
    assert data["first_try_pass_rate"] == pytest.approx(2/3)
    assert data["mean_retries_to_green"] == pytest.approx(2/3)
    assert data["top_failing_rules"]["E0002"] == 1
    assert data["primitive_coverage"]["hook"] == {"pass": 3, "fail": 0}
    assert set(data["primitive_coverage"]) == {*ALL_KINDS, *PRIMITIVES}
    assert report(capsys) == data
    meta = report(capsys, "meta")
    assert meta["retries_by_rule"]["E0002"] == meta["retries_by_rule"]["E0101"] == 1


def test_build_and_render_share_retry_history_only_with_each_other(log):
    for cmd in ("build", "check", "render"):
        assert main([cmd, str(BAD)]) == 1
    assert [r["attempt_index"] for r in rows(log)] == [1, 1, 2]


def test_partial_log_tail_and_unrelated_large_rows(log, capsys):
    assert main(["check", str(BAD)]) == 1
    with log.open("ab") as stream:
        stream.write(json.dumps({"padding": "x" * 20000}).encode() + b'\n{"partial":')
    assert main(["check", str(BAD)]) == 1
    assert json.loads(log.read_text().splitlines()[-1])["attempt_index"] == 2
    data = report(capsys)
    assert data["first_attempts"] == 1 and data["completed"] == 0 and data["mean_retries_to_green"] is None


def test_parallel_failures_have_one_ordered_attempt_each(log):
    procs = [subprocess.Popen([sys.executable, "-m", "explainer_dsl.cli", "check", str(BAD)],
                              stderr=subprocess.DEVNULL) for _ in range(5)]
    assert [p.wait(timeout=30) for p in procs] == [1] * 5
    assert [r["attempt_index"] for r in rows(log)] == [1, 2, 3, 4, 5]


def test_empty_report_and_meta_are_honest(log, capsys):
    data = report(capsys)
    assert data["first_try_pass_rate"] is None and data["mean_retries_to_green"] is None
    assert report(capsys, "meta")["linked_reviews"] == 0
    assert main(["eval", "report"]) == 0
    assert "n/a" in capsys.readouterr().out


@pytest.mark.parametrize("bad", ["4/4/4/4", "1/2/3/4/5/5", "1/2/3/4/6", "0/5/5/5/5", "12345", "4/5/5.0/4/5"])
def test_invalid_scores_leave_no_reviews(bad, log):
    assert main(["eval", "score", "--video", "clip.mp4", "--scores", bad]) == 1
    assert not log.with_name("owner_scores.jsonl").exists()
    assert not rows(log)[0]["success"]


def test_multiline_note_rejected(log):
    assert main(["eval", "score", "--video", "clip.mp4", "--scores", "1/2/3/4/5", "--note", "one\ntwo"]) == 1
    assert not log.with_name("owner_scores.jsonl").exists()


def test_owner_axes_provenance_and_separate_trace(log, tmp_path):
    video = tmp_path / "mobile.mp4"
    assert main(["eval", "score", "--video", str(video), "--scores", "1/2/3/4/5", "--beat", str(MINIMAL),
                 "--note", "tighter cut", "--commit", "abc", "--voice", "studio-narrator", "--backend", "reel"]) == 0
    row, = rows(log.with_name("owner_scores.jsonl"))
    assert row["scores"] == {"Hook": 1, "Type&Motion": 2, "Voice": 3, "Pacing": 4, "Visuals": 5}
    assert row["voice"] == "studio-narrator" and row["commit"] == "abc" and row["backend"] == "reel"
    assert row["video"] == str(video) and row["beat"] == str(MINIMAL) and row["note"] == "tighter cut"
    assert "tighter cut" not in log.read_text()
    assert rows(log)[0]["command"] == "eval score"


def test_meta_only_links_matching_revisions_and_counts_each_video_once(log, base, capsys):
    path = base / "deck.beat"
    path.write_text(BASE)
    cmd = ["eval", "score", "--video", "clip.mp4", "--beat", str(path), "--scores", "4/5/5/3/5"]
    assert main(["check", str(path)]) == main(["check", str(path)]) == 0
    assert main(cmd) == 0
    path.write_text(BASE.replace("Fixture", "Unseen edit"))
    assert main(cmd) == 0
    assert main(["eval", "score", "--video", "another.mp4", "--scores", "4/4/3/4/4"]) == 0
    data = report(capsys, "meta")
    assert data["reviews"] == 3 and data["linked_reviews"] == 1
    assert data["by_primitive"]["proof"] == {"reviews": 1, "visuals_5": 1, "pacing_low": 1}
    assert any("shorter cut" in tip for tip in data["recommendations"])
    assert report(capsys)["first_attempts"] == 2


def test_meta_separates_strong_visuals_from_weak_pacing(log, capsys):
    for name, scores in (("minimal", "4/4/3/3/4"), ("kinetic_type_showcase", "5/5/5/4/5")):
        path = EXAMPLES / (name + ".beat")
        assert main(["check", str(path)]) == 0
        assert main(["eval", "score", "--video", name + ".mp4", "--beat", str(path), "--scores", scores]) == 0
    data = report(capsys, "meta")
    assert data["by_primitive"]["word_slam"] == {"reviews": 1, "visuals_5": 1, "pacing_low": 0}
    assert data["by_primitive"]["proof"] == {"reviews": 1, "visuals_5": 0, "pacing_low": 1}
    assert data["by_primitive"]["hook"]["reviews"] == 2
    assert rows(log.with_name("owner_scores.jsonl"))[-1]["voice"] == "kinetic-creator"


@pytest.mark.parametrize("path", sorted(EXAMPLES.glob("*.beat")), ids=lambda p: p.stem)
def test_examples_keep_manifest_or_all_rejection_reasons(path):
    source = path.read_text()
    assert result(compact(source)) == result(source)


def test_measured_savings_and_exact_repairs():
    data = benchmark()
    assert data["probes"] == data["recovered"] >= 35
    assert data["reduction_pct"]["lines"] >= 25 and data["reduction_pct"]["boilerplate"] >= 25


def test_silent_defaults_and_explicit_overrides(accepts):
    source = '''deck "Short" 6s..12s {
      use m "metrics.json"
      hold 2s
      hook "Watch": 1.5s
      transition cut
      callout "Count": from m.tests, stat .passed
      proof "Capture": "See it.", media "shot.png", transition fade
      stamp "Result": done "Parsed" "Checked", live "Shown"
    }'''
    deck = accepts(source)
    first, second, third, fourth = deck.beats
    assert first.seconds == 1.5 and "transition" not in first.card
    assert second.card["stat"] == "12" and second.seconds == 2 and second.grounded
    assert third.say == "See it." and third.card["transition"] == "fade"
    assert fourth.card["transition"] == "cut" and fourth.card["items"][-1]["state"] == "LIVE"


def test_relative_fields_are_scoped_to_scene(rejects):
    source = edit("stat m.tests.passed", "from m.tests; stat .passed").replace('stamp "Done" {', 'stamp "Done" { item .total DONE;')
    assert "from" in rejects(source, "E0002").help


@pytest.mark.parametrize("value, code", [("99", "E0301"), ("m.tests.lost", "E0303"), ("claim(3)", "E0301")])
def test_compact_stats_still_need_provenance(value, code, rejects):
    source = edit('{ stat m.tests.passed; say "Every test in the suite passes." }', f': "All passed.", stat {value}')
    rejects(source, code)


@pytest.mark.parametrize("timing, code", [("9s", "E0202"), ('"Talk.", for 1.5s', "E0102"),
                                         ('"Talk.", say "Twice."', "E0102"), ("1ms", "E0202")])
def test_compact_timing_keeps_existing_checks(timing, code, rejects):
    rejects(edit('{ say "This deck passed the typechecker." }', ": " + timing), code)


@pytest.mark.parametrize("decl, fix", [("motion: word-slam", "word_slam"), ("motion: counter", "morph_num"),
                                       ("word_salm ease=snappy", "word_slam"), ("moton: word_slam ease=gentle", "motion"),
                                       ("motion: word_slam ease=editoral", "editorial"), ("word_slam curve=soft", "ease"),
                                       ("word_slam on=wrod(\"deck\")", "word"), ("word_slam stagger(20ms, frum=end)", "from")])
def test_typos_explain_local_fix(decl, fix, rejects):
    d = rejects(edit('{ say "This deck', '{ ' + decl + '; say "This deck'), "E0103" if decl.startswith(("word_salm", "moton")) else "E0701")
    assert f"Did you mean `{fix}`?" in d.help


def test_syntax_help_for_quotes_and_blocks(rejects):
    assert "double quotes" in rejects("deck 'Title' {}", "E0002").help
    assert "}" in rejects('deck "Title" {', "E0002").help


def test_prelude_still_parses():
    effects = parse((EXAMPLES.parent / "explainer_dsl/prelude.beat").read_text()).effects
    assert [e.name for e in effects] == ["Voice", "Camera", "Render", "Publish"]


def test_render_receipt_follows_video_bytes_but_not_a_replaced_file(log, tmp_path, monkeypatch, capsys):
    from explainer_dsl.video import Built, Video

    def finish(self):
        self.out.write_bytes(b"first cut")
        return Built(self.name, self.out, True, receipt={"voice": "native:studio-narrator"})

    monkeypatch.setattr(Video, "finish", finish)
    path = tmp_path / "clip.mp4"
    assert main(["render", str(MINIMAL), "-o", str(path)]) == 0
    moved = path.rename(tmp_path / "renamed.mp4")
    cmd = ["eval", "score", "--video", str(moved), "--scores", "5/5/5/4/5"]
    assert main(cmd) == 0
    moved.write_bytes(b"new cut")
    assert main(cmd) == 0
    first, second = rows(log.with_name("owner_scores.jsonl"))
    assert first["backend"] == "square" and first["voice"] == "native:studio-narrator"
    assert first["file_hash"] == rows(log)[0]["file_hash"]
    assert second["file_hash"] is second["voice"] is second["backend"] is None
    assert report(capsys, "meta")["linked_reviews"] == 1


def test_meta_distinguishes_syntax_errors_from_unretried_attempts(log, base, capsys):
    path = base / "copy.beat"
    for source in ['deck "Unclosed', 'deck "Unclosed', 'deck "Missing brace" {']:
        path.write_text(source)
        assert main(["check", str(path)]) == 1
    meta = report(capsys, "meta")
    assert meta["retry_diagnostics"] == {"E0002 unterminated string": 2}
    assert "unterminated string" in meta["recommendations"][0]


def test_low_ratings_produce_axis_specific_recommendations(log, capsys):
    assert main(["check", str(MINIMAL)]) == 0
    assert main(["eval", "score", "--video", "a.mp4", "--beat", str(MINIMAL), "--scores", "2/3/1/4/4"]) == 0
    tips = report(capsys, "meta")["recommendations"]
    assert all(any(tip.startswith(axis) for tip in tips) for axis in ("Hook", "Type&Motion", "Voice"))
    assert not any("shorter cut" in tip for tip in tips)


def test_default_hold_cannot_silently_overrun_a_scene(rejects):
    source = edit('hook "Typed explainers *work*" { say "This deck passed the typechecker." }',
                  'hold 2.5s\n  hook "Typed explainers *work*"')
    rejects(source, "E0202")


def test_compact_options_preserve_duplicate_detection(rejects):
    rejects(edit('{ say "This deck', '{ word_slam snappy ease=gentle; say "This deck'), "E0701")
