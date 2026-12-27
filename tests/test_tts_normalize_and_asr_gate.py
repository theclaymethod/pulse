"""Unit and integration tests for Pre-TTS normalizer and Local ASR Round-Trip Gate (CTX-PROD-345)."""
from __future__ import annotations

import json
import math
import struct
import wave
from pathlib import Path

import pytest

from explainer_dsl.asr_gate import (
    DEFAULT_MAX_WER,
    DEFAULT_MIN_NUMERIC_RECALL,
    canonicalize_for_asr,
    detect_asr_backend,
    evaluate_transcript_gate,
    extract_numeric_entities,
    probe_asr_backends,
    run_asr_gate,
    score_transcript,
)
from explainer_dsl.audio import SR, synth_voices, verify_cards_asr
from explainer_dsl.cli import main
from explainer_dsl.eval_runner import evaluate_video
from explainer_dsl.tts_normalize import (
    int_to_words,
    normalize_for_tts,
    ordinal_to_words,
)


def _write_wav(path: Path, seconds: float = 0.5) -> Path:
    n = int(round(seconds * SR))
    buf = bytearray(n * 2)
    for i in range(n):
        val = 0.25 * math.sin(2.0 * math.pi * 300.0 * i / SR)
        struct.pack_into("<h", buf, i * 2, int(val * 32767))
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(bytes(buf))
    return path


# --- 1. Pre-TTS Spoken-Form Normalizer ---

@pytest.mark.parametrize(
    "raw,expected",
    [
        ("Watch a live demo.", "Watch a lyve demo."),
        ("Live font, live UI, live stream.", "lyve font, lyve U I, lyve stream."),
        ("Live ternary weights.", "lyve ternary weights."),
        ("We live here. They live well.", "We live here. They live well."),
        ("Deliver LiveBitNet.", "Deliver LiveBitNet."),
        ("GSUB WOFF2 BPC fframes LoRA MLX", "G sub woff two B P C F frames Laura M L X"),
        ("Three. Groceries sync: 4 added, 6 updated.", "Three. Groceries sync: four added, six updated."),
        ("One. 8 dishes browse like a menu.", "One. eight dishes browse like a menu."),
        ("Compile WOFF2 and WOFF binaries.", "Compile woff two and woff binaries."),
        ("Drop Claude, Codex, or T3 traces.", "Drop Claude, Codex, or T three traces."),
        ("CRC-8 rejects tampered frames.", "C R C eight rejects tampered frames."),
        ("All 2xx responses return in 50ms.", "All two hundred responses return in fifty milliseconds."),
        ("1st place beat 2nd, 3rd, and 21st.", "first place beat second, third, and twenty first."),
        ("Pi is 3.14 and gain is -14.0 LUFS.", "Pi is three point one four and gain is minus fourteen point zero L U F S."),
        ("95.2% frozen vs 5% WER budget.", "ninety five point two percent frozen vs five percent W E R budget."),
        ("Budget: 1KB, 118.4KB, 2.5 MB, 60fps.", "Budget: one kilobyte, one hundred eighteen point four kilobytes, two point five megabytes, sixty frames per second."),
        ("Peak at -1.6 dB and 240 WPM.", "Peak at minus one point six decibels and two hundred forty words per minute."),
        ("GSUB and COLR power font logic.", "G sub and color power font logic."),
        ("Use the CLI, API, GPU, JSONL, MCP, RL, and ODE solver.", "Use the C L I, A P I, G P U, J S O N L, M C P, R L, and O D E solver."),
        ("Verify SHA digest offline.", "Verify S H A digest offline."),
        ("Scores pianissimo to forte.", "Scores pianissimo to for-tay."),
        ("50ms Hann windowed checksum lock.", "fifty milliseconds Hahn windowed check sum lock."),
        ("Runs in Chromium at 16:9 and v2.1.", "Runs in Chrome-ium at sixteen by nine and version two point one."),
        ("Zero-cost $0 local render.", "Zero-cost zero dollars local render."),
        ("16-tone FSK spectrum with 64-bit hash.", "sixteen tone F S K spectrum with sixty four bit hash."),
    ],
)
def test_normalize_for_tts_rewrites(raw: str, expected: str):
    assert normalize_for_tts(raw) == expected


def test_int_and_ordinal_helpers():
    assert int_to_words(0) == "zero"
    assert int_to_words(105) == "one hundred five"
    assert int_to_words(1250) == "one thousand two hundred fifty"
    assert ordinal_to_words(1) == "first"
    assert ordinal_to_words(8) == "eighth"
    assert ordinal_to_words(12) == "twelfth"
    assert ordinal_to_words(20) == "twentieth"
    assert ordinal_to_words(100) == "one hundredth"
    assert ordinal_to_words(101) == "one hundred first"


def test_normalize_for_tts_phonetic_pitfalls_toggle_and_custom_lexicon():
    assert normalize_for_tts("A live demo with LoRA.", phonetic_pitfalls=False) == "A live demo with LoRA."
    assert "for-tay" in normalize_for_tts("pianissimo to forte", phonetic_pitfalls=True)
    assert "forte" in normalize_for_tts("pianissimo to forte", phonetic_pitfalls=False)
    assert normalize_for_tts("Try foo bar.", custom_lexicon={"foo": "fuh"}) == "Try fuh bar."


def test_synth_voices_normalizes_only_tts_input_not_display_fields(tmp_path, monkeypatch):
    captured_jobs: list[dict] = []

    def fake_mlx_batch(jobs, engine, speaker, python_path=None, *, ref_audio=None):
        captured_jobs.extend(jobs)
        for job in jobs:
            _write_wav(Path(job["out"]), seconds=0.4)

    monkeypatch.setattr("explainer_dsl.audio.mlx_audio_ready", lambda *a, **k: True)
    monkeypatch.setattr("explainer_dsl.audio._mlx_synth_batch", fake_mlx_batch)

    card = {
        "type": "callout",
        "text": "WOFF2 + T3: 4 added, 6 updated",
        "stat": "4 added",
        "voice": "WOFF2 and T3 sync: 4 added, 6 updated in 50ms.",
    }
    label = synth_voices([card], "chatterbox", 1.5, "chatterbox", tmp_path / "work", cache_dir=tmp_path / "cache")
    assert label == "chatterbox:default"
    # On-screen display fields and original script string remain crisp and unmodified.
    assert card["text"] == "WOFF2 + T3: 4 added, 6 updated"
    assert card["stat"] == "4 added"
    assert card["voice"] == "WOFF2 and T3 sync: 4 added, 6 updated in 50ms."
    # TTS synthesis input received normalized spoken English.
    expected_spoken = "woff two and T three sync: four added, six updated in fifty milliseconds."
    assert card["_voice_spoken"] == expected_spoken
    assert len(captured_jobs) == 1
    assert captured_jobs[0]["text"] == expected_spoken


# --- 2. Local ASR Round-Trip Gate: Scoring & All 7 DIRECTOR_AUDIT Hallucinations ---

def test_canonical_numeric_entity_extraction_matches_digits_and_words():
    assert extract_numeric_entities("Three. Groceries sync: 4 added, 6 updated.") == ["3", "4", "6"]
    assert extract_numeric_entities("Three groceries sync four added six updated") == ["3", "4", "6"]
    assert extract_numeric_entities("All 105 checks pass at 3.14ms.") == ["105", "3.14"]
    assert extract_numeric_entities("All one hundred and five checks pass at three point one four milliseconds.") == ["105", "3.14"]


def test_score_transcript_exact_pass_across_spoken_and_digit_forms():
    ref = "Three. Groceries sync: 4 added, 6 updated."
    hyp = "Three, groceries sync, four added, six updated."
    m = score_transcript(ref, hyp)
    assert m.wer == 0.0
    assert m.numeric_entity_recall == 1.0
    assert m.missing_numbers == []
    assert m.mismatches == []

    gate = evaluate_transcript_gate(ref, hyp)
    assert gate.status == "pass"
    assert gate.ok is True
    assert gate.errors == []


@pytest.mark.parametrize(
    "video_id,reference,hallucinated,expect_numeric_fail",
    [
        # 1. meal_picker_walkthrough (0:12 & 0:07)
        (
            "meal_picker_4_6",
            "Three. Groceries sync: 4 added, 6 updated.",
            "Three. Groceries sync. Sir, added. Loose, updated.",
            True,
        ),
        (
            "meal_picker_8_dishes",
            "One. 8 dishes browse like a menu.",
            "One. By dishes browse like a menu.",
            True,
        ),
        # 2. 04_partitura (0:06 & 0:11)
        (
            "partitura_forte",
            "Scores token volume from pianissimo to forte.",
            "Scores token volume from pianissimo to forty.",
            False,
        ),
        (
            "partitura_t3",
            "Drop Claude, Codex, or T3 traces to read and play back the run.",
            "Drop Claude, Codex, or T-sen traces to read and play back the run.",
            True,
        ),
        # 3. 10_specimen_book (0:03 & 0:10)
        (
            "specimen_woff_sha",
            "Automated checks verify every WOFF binary and SHA digest offline.",
            "Automated checks verify every war binary and shah digest offline.",
            False,
        ),
        (
            "specimen_chromium",
            "Each font binary interprets keystrokes purely via Chromium OpenType shaping.",
            "Each font ban-ery interprets keystrokes purely via Crew-me-um OpenType shaping.",
            False,
        ),
        # 4. 09_chirp_drop (0:09 & 0:12)
        (
            "chirp_checksum",
            "Substituted symbols fail checksum verification immediately instead of passing.",
            "Sus-tate-ed syllables fail tech-sum verification immediately instead of passing.",
            False,
        ),
        (
            "chirp_hann",
            "50ms Hann windowed symbols lock across arbitrary microphone buffers.",
            "Fifty millisecond hand window symbols lock across arbitrary microphone buffers.",
            False,
        ),
        # 5. 01_lullaby_strip (0:08)
        (
            "lullaby_pin_live",
            "Web Audio previews every pin live before you print.",
            "Web Audio previews every ping liv before you print.",
            False,
        ),
        # 6. beat_v12 (0:07 & 0:13)
        (
            "beat_v12_export",
            "Gravity Press fits the frame, right down to the export button.",
            "Gravity Press fits the frame, right down to the expert button.",
            False,
        ),
        (
            "beat_v12_build",
            "One build puts the whole story together.",
            "One view puts the whole story together.",
            False,
        ),
        # 7. wave_tanks (0:13 & 0:15)
        (
            "wave_tanks_try",
            "Try four experiments in your browser.",
            "Chai four experiments in your browser.",
            False,
        ),
        (
            "wave_tanks_pause",
            "Pause and step through the physics.",
            "Pass and step through the physics.",
            False,
        ),
    ],
)
def test_asr_gate_catches_all_7_director_audit_hallucinations(
    video_id: str, reference: str, hallucinated: str, expect_numeric_fail: bool
):
    result = evaluate_transcript_gate(reference, hallucinated, max_wer=DEFAULT_MAX_WER, min_numeric_recall=DEFAULT_MIN_NUMERIC_RECALL)
    assert result.status == "fail", f"{video_id} should have failed ASR gate"
    assert result.ok is False
    assert result.metrics is not None
    assert result.metrics.wer > DEFAULT_MAX_WER
    if expect_numeric_fail:
        assert result.metrics.numeric_entity_recall < 1.0
        assert len(result.metrics.missing_numbers) >= 1
        assert any("numeric entity recall" in err for err in result.errors)
    assert any("WER" in err for err in result.errors)


def test_asr_gate_graceful_skip_when_no_local_whisper_installed(tmp_path):
    wav = _write_wav(tmp_path / "clip.wav")
    probed = probe_asr_backends(which=lambda _: None, find_spec=lambda _: None, ggml_dirs=(tmp_path,))
    assert all(not b.available for b in probed)
    assert {b.name for b in probed} == {"mlx-whisper", "whisper-cli", "faster-whisper", "whisper"}

    res = run_asr_gate(
        wav,
        "4 added, 6 updated.",
        which=lambda _: None,
        find_spec=lambda _: None,
        ggml_dirs=(tmp_path,),
    )
    assert res.status == "skipped"
    assert res.ok is True
    assert res.backend == "none"
    assert len(res.availability) == 4
    assert any("no local Whisper backend available" in w for w in res.warnings)
    assert "status=skipped" in res.summary_line()

    # When require_backend=True, missing local binary fails explicitly.
    strict_res = run_asr_gate(
        wav,
        "4 added, 6 updated.",
        require_backend=True,
        which=lambda _: None,
        find_spec=lambda _: None,
        ggml_dirs=(tmp_path,),
    )
    assert strict_res.status == "fail"
    assert strict_res.ok is False


def test_detect_asr_backend_priority_and_whisper_cli_needs_model(tmp_path):
    # whisper-cli binary present without ggml model -> unavailable, falls through to whisper.
    backend, probed = detect_asr_backend(
        which=lambda name: f"/usr/bin/{name}" if name in ("whisper-cli", "whisper") else None,
        find_spec=lambda _: None,
        ggml_dirs=(tmp_path,),
    )
    assert backend is not None and backend.name == "whisper"
    wcli_info = next(b for b in probed if b.name == "whisper-cli")
    assert not wcli_info.available and "no ggml" in wcli_info.reason

    # Adding a ggml model activates whisper-cli ahead of whisper.
    (tmp_path / "ggml-base.en.bin").write_bytes(b"fake")
    backend2, _ = detect_asr_backend(
        which=lambda name: f"/usr/bin/{name}" if name in ("whisper-cli", "whisper") else None,
        find_spec=lambda _: None,
        ggml_dirs=(tmp_path,),
    )
    assert backend2 is not None and backend2.name == "whisper-cli"


# --- 3. Integrations: audio.py, eval_runner.py, cli.py ---

def test_verify_cards_asr_and_synth_voices_asr_gate(tmp_path, monkeypatch):
    def fake_mlx_batch(jobs, engine, speaker, python_path=None, *, ref_audio=None):
        for job in jobs:
            _write_wav(Path(job["out"]), seconds=0.35)

    monkeypatch.setattr("explainer_dsl.audio.mlx_audio_ready", lambda *a, **k: True)
    monkeypatch.setattr("explainer_dsl.audio._mlx_synth_batch", fake_mlx_batch)

    cards = [{"type": "hook", "voice": "Three. Groceries sync: 4 added, 6 updated."}]
    synth_voices(
        cards,
        "chatterbox",
        1.5,
        "chatterbox",
        tmp_path / "work",
        cache_dir=tmp_path / "cache",
        asr_gate=True,
        asr_transcriber=lambda _: "Three. Groceries sync. Sir, added. Loose, updated.",
    )
    assert cards[0]["_asr"]["status"] == "fail"
    assert cards[0]["_asr"]["metrics"]["numeric_entity_recall"] < 1.0
    assert cards[0]["_asr"]["metrics"]["missing_numbers"] == ["4", "6"]

    # Clean transcript passes.
    res = verify_cards_asr(cards, transcriber=lambda _: "Three. Groceries sync: four added, six updated.")
    assert len(res) == 1 and res[0].ok is True and res[0].metrics.wer == 0.0


def test_evaluate_video_flags_asr_failure_even_when_old_score_is_100(tmp_path):
    video = tmp_path / "meal_picker.mp4"
    video.write_bytes(b"mp4")
    deck_json = tmp_path / "meal_picker.deck.json"
    deck_json.write_text(json.dumps({
        "cards": [{"type": "proof", "voice": "Three. Groceries sync: 4 added, 6 updated."}]
    }))
    fake_payload = {
        "file": "meal_picker.mp4",
        "score": 100,
        "checks": {"aspect": True, "decode": True, "lufs": True},
        "review": {"margins": True},
        "stream": {"aspect": "1:1", "fps": 60.0},
        "picture": {"decode_errors": 0, "black_frames": 0, "cyan_pixels": 0},
        "audio": {"lufs": -14.0, "true_peak_dbtp": -1.3},
    }

    def fake_run(cmd, **kwargs):
        class R:
            returncode = 0
            stdout = json.dumps(fake_payload)
            stderr = ""
        return R()

    receipt = evaluate_video(
        video,
        deck=deck_json,
        strict=True,
        runner=fake_run,
        run_asr=True,
        asr_transcriber=lambda _: "Three. Groceries sync. Sir, added. Loose, updated.",
    )
    assert receipt.score == 100
    assert receipt.ok is False
    assert "asr_wer" in receipt.failed_checks
    assert "asr_numeric" in receipt.failed_checks
    assert receipt.asr is not None and receipt.asr.status == "fail"
    assert "asr status=fail" in receipt.summary_line()

    # Now with clean narration transcript -> passes completely.
    clean = evaluate_video(
        video,
        deck=deck_json,
        strict=True,
        runner=fake_run,
        run_asr=True,
        asr_transcriber=lambda _: "Three. Groceries sync: four added, six updated.",
    )
    assert clean.ok is True
    assert clean.asr is not None and clean.asr.status == "pass"


def test_cli_asr_subcommand_pass_and_fail(tmp_path, monkeypatch, capsys):
    wav = _write_wav(tmp_path / "line.wav")
    monkeypatch.setattr(
        "explainer_dsl.asr_gate.transcribe_local",
        lambda *a, **k: "Three. Groceries sync. Sir, added. Loose, updated.",
    )
    monkeypatch.setattr(
        "explainer_dsl.asr_gate.detect_asr_backend",
        lambda *a, **k: (
            type("B", (), {"name": "mlx-whisper", "available": True, "binary": "/bin/mlx", "model": "tiny", "reason": "ok", "to_dict": lambda self: {"name": "mlx-whisper", "available": True}})(),
            [],
        ),
    )
    rc_fail = main(["asr", str(wav), "--text", "Three. Groceries sync: 4 added, 6 updated."])
    captured = capsys.readouterr()
    assert rc_fail == 1
    assert "asr status=fail" in captured.out
    assert "numeric entity recall" in captured.err

    monkeypatch.setattr(
        "explainer_dsl.asr_gate.transcribe_local",
        lambda *a, **k: "Three. Groceries sync: four added, six updated.",
    )
    rc_pass = main(["asr", str(wav), "--text", "Three. Groceries sync: 4 added, 6 updated.", "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert rc_pass == 0
    assert payload["status"] == "pass"
    assert payload["metrics"]["wer"] == 0.0
    assert payload["metrics"]["numeric_entity_recall"] == 1.0
