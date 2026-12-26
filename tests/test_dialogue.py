"""Tests for Beat dual-host VoxCPM2-8bit dialogue reconciliation."""
from __future__ import annotations

import array
import json
import math
import wave
from pathlib import Path

import pytest

from explainer_dsl.audio import (
    HEAD_TAIL_TRIM_FILTER,
    VOICE_ROTATION,
    VOXCPM2_CFG_VALUE,
    VOXCPM2_INFERENCE_TIMESTEPS,
    VOXCPM2_MODEL_ID,
    synth_voices,
)
from explainer_dsl.checker import check
from explainer_dsl.dataviz import _card_html
from explainer_dsl.dialogue import (
    DEFAULT_CROSSFADE_S,
    DIALOGUE_SAMPLE_RATE,
    build_voxcpm2_dialogue_payload,
    crossfade_turns,
    host_display_name,
    mix_dialogue_turns,
    normalize_dialogue_speaker,
    parse_dialogue_turns,
    synthesize_dialogue_turns,
)
from explainer_dsl.diagnostics import BeatError


def _write_sine_wav(path: Path, seconds: float = 0.6, freq: float = 220.0, sr: int = DIALOGUE_SAMPLE_RATE):
    n = int(round(seconds * sr))
    frames = bytearray()
    for i in range(n):
        val = int(0.35 * 32767 * math.sin(2.0 * math.pi * freq * i / sr))
        frames.extend(val.to_bytes(2, "little", signed=True))
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(bytes(frames))


def test_speaker_normalization_restricted_to_voxcpm2_rotation():
    for voice in VOICE_ROTATION:
        assert normalize_dialogue_speaker(voice) == voice
        assert normalize_dialogue_speaker(f"  {voice.upper()}  ") == voice
    assert normalize_dialogue_speaker("british") == "british-editorial"
    assert normalize_dialogue_speaker("founder") == "founder-engineer"
    assert normalize_dialogue_speaker("science") == "science-female"
    assert normalize_dialogue_speaker("studio") == "studio-narrator"
    assert normalize_dialogue_speaker("warm-host") == "warm-female-host"
    assert normalize_dialogue_speaker("kinetic") == "kinetic-creator"
    assert normalize_dialogue_speaker("trailer") == "cinematic-trailer"

    for banned in ("qwen3", "qwen3:Ryan", "ryan", "kokoro", "af_heart", "am_michael", "ainthony", "herzog", "unknown"):
        with pytest.raises(ValueError):
            normalize_dialogue_speaker(banned)


def test_parse_dialogue_turns_validation():
    rows = [
        {"speaker": " british ", "line": " Welcome back. "},
        {"speaker": "FOUNDER", "line": "Let's walk through it."},
        {"speaker": "british-editorial", "line": "Show the data."},
    ]
    assert parse_dialogue_turns(rows) == [
        ("british-editorial", "Welcome back."),
        ("founder-engineer", "Let's walk through it."),
        ("british-editorial", "Show the data."),
    ]
    for bad in ({}, [], [None], [{"speaker": "british", "line": "  "}], [{"speaker": "qwen3", "line": "Hi"}]):
        with pytest.raises(ValueError):
            parse_dialogue_turns(bad)
    # Alias collapse counts as one host; 3 distinct hosts rejected in dual-host mode.
    with pytest.raises(ValueError):
        parse_dialogue_turns([
            {"speaker": "british", "line": "Hi"},
            {"speaker": "editorial", "line": "Hello"},
        ])
    with pytest.raises(ValueError):
        parse_dialogue_turns([
            {"speaker": "british", "line": "One"},
            {"speaker": "founder", "line": "Two"},
            {"speaker": "science", "line": "Three"},
        ])


def test_crossfade_timing_and_equal_power():
    sr = DIALOGUE_SAMPLE_RATE
    overlap = round(DEFAULT_CROSSFADE_S * sr)
    assert overlap == 5760

    clips = [array.array("f", [1.0, 1.0]) * (sr * n) for n in (1, 2, 1)]
    mixed, starts = crossfade_turns(clips, sr=sr, overlap_s=DEFAULT_CROSSFADE_S)
    assert starts == [0, sr - overlap, 3 * sr - 2 * overlap]
    assert len(mixed) // 2 == 4 * sr - 2 * overlap

    # Verify equal-power crossfade energy cos^2 + sin^2 == 1 on orthogonal L/R channels.
    left = array.array("f", [1.0, 0.0] * sr)
    right = array.array("f", [0.0, 1.0] * sr)
    out, _ = crossfade_turns([left, right], sr=sr, overlap_s=DEFAULT_CROSSFADE_S)
    mid_start = sr - overlap
    assert abs(out[mid_start * 2] - 1.0) < 1e-6
    assert abs(out[mid_start * 2 + 1] - 0.0) < 1e-6
    end_idx = (sr - 1) * 2
    assert abs(out[end_idx] - 0.0) < 1e-5
    assert abs(out[end_idx + 1] - 1.0) < 1e-5
    for k in range(0, overlap, 256):
        idx = (mid_start + k) * 2
        power = out[idx] ** 2 + out[idx + 1] ** 2
        assert abs(power - 1.0) < 1e-5

    with pytest.raises(ValueError):
        crossfade_turns([array.array("f", [0.0, 0.0] * 100)], sr=sr, overlap_s=DEFAULT_CROSSFADE_S)


def test_single_model_voxcpm2_payload_and_trim_hygiene(tmp_path: Path):
    assert "stop_periods=-1" not in HEAD_TAIL_TRIM_FILTER
    recorded: list[dict] = []

    def fake_runner(payload: dict):
        recorded.append(payload)
        for job in payload["jobs"]:
            _write_sine_wav(Path(job["out"]), seconds=0.65, freq=260.0)

    turns = [
        ("british-editorial", "First line from host A."),
        ("founder-engineer", "Second line from host B."),
    ]
    entries = synthesize_dialogue_turns(
        turns,
        tmp_path / "work",
        tempo=1.0,
        cache_dir=tmp_path / "cache",
        batch_runner=fake_runner,
    )
    assert len(recorded) == 1
    payload = recorded[0]
    assert payload["model_id"] == VOXCPM2_MODEL_ID == "mlx-community/VoxCPM2-8bit"
    assert len(payload["jobs"]) == 2
    for job, expected_sp in zip(payload["jobs"], ("british-editorial", "founder-engineer")):
        assert job["speaker"] == expected_sp
        assert job["inference_timesteps"] == VOXCPM2_INFERENCE_TIMESTEPS == 16
        assert job["cfg_value"] == VOXCPM2_CFG_VALUE == 2.5
        assert job["ref_audio"].endswith(f"voices/{expected_sp}/reference.wav")
        assert "qwen3" not in job["ref_audio"].lower()
        assert "kokoro" not in job["ref_audio"].lower()
    assert all(Path(e["wav"]).is_file() and e["seconds"] > 0.5 for e in entries)


def test_mix_dialogue_turns_real_ffmpeg_loudness(tmp_path: Path):
    wav_a = tmp_path / "a.wav"
    wav_b = tmp_path / "b.wav"
    out = tmp_path / "mix.wav"
    _write_sine_wav(wav_a, seconds=0.8, freq=220.0)
    _write_sine_wav(wav_b, seconds=0.8, freq=330.0)
    _, starts_s, total_s = mix_dialogue_turns([wav_a, wav_b], out, overlap_s=0.120, target_lufs=-14.0)
    assert out.is_file()
    assert starts_s[0] == 0.0
    assert abs(starts_s[1] - 0.68) < 0.02
    assert abs(total_s - 1.48) < 0.02


def test_checker_speaker_host_and_quote_evidence_isolation(tmp_path: Path):
    metrics = tmp_path / "m.json"
    metrics.write_text(json.dumps({
        "kb": {"before": {"value": 100, "unit": "KB"}, "after": {"value": 40, "unit": "KB"}},
        "fps": {"base": {"value": 30, "unit": "fps"}, "now": {"value": 60, "unit": "fps"}, "goal": {"value": 60, "unit": "fps"}},
    }))
    src = """
deck "Dual host edu" : Explainer<1:1, 6s..20s> {
  use m = metrics("m.json")
  hook "Two voices, *one* deck" {
    speaker "british-editorial"
    for 1.5s
  }
  split_before_after "Cut bundle size" {
    before "{m.kb.before}"
    after "{m.kb.after}"
    speaker founder
    for 2.5s
  }
  stat_odometer "Frame rate" {
    baseline m.fps.base
    stat m.fps.now
    goal m.fps.goal
    speaker "british-editorial"
    for 2.5s
  }
  quote_evidence "Insight over numbers" {
    quote "The purpose of computing is insight, not numbers."
    speaker "Richard Hamming"
    date "1962"
    source "Numerical Methods"
    host "science-female"
    for 2.5s
  }
  takeaway_stamp "Verify every claim" {
    row "Name source"
    row "Match loudness"
    row "Check frames"
    verdict "Shipped"
    speaker "british-editorial"
    for 2.5s
  }
}
"""
    deck, warnings = check(src, tmp_path)
    assert not warnings
    assert deck.beats[0].card["host"] == "british-editorial"
    assert deck.beats[1].card["host"] == "founder-engineer"
    assert deck.beats[2].card["host"] == "british-editorial"
    assert deck.beats[3].card["speaker"] == "Richard Hamming"
    assert deck.beats[3].card["host"] == "science-female"
    assert deck.beats[4].card["host"] == "british-editorial"

    # Reject banned qwen3 / kokoro speaker in DSL.
    with pytest.raises(BeatError) as err:
        check(src.replace('speaker "british-editorial"', 'speaker "qwen3"', 1), tmp_path)
    assert "E0105" in err.value.codes

    # Verify speaker badge renders cleanly in card HTML.
    body, _ = _card_html(
        deck.beats[1].card,
        "1:1",
        "v11",
        1,
        len(deck.beats),
        2.5,
        speaker_order=["british-editorial", "founder-engineer"],
    )
    assert "HOST B" in body
    assert "FOUNDER ENGINEER" in body
    assert "spbadge" in body
    assert host_display_name("founder-engineer") == "Founder Engineer"
