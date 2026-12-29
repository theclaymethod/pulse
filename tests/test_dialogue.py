"""Tests for Pulse dual-host VoxCPM2-8bit dialogue reconciliation."""
from __future__ import annotations

import json
import math
import wave
from pathlib import Path

import pytest

from pulse_deck.checker import check
from pulse_deck.dataviz import _card_html
from pulse_deck.dialogue import (
    DIALOGUE_SAMPLE_RATE,
    host_display_name,
    join_dialogue_turns,
)
from pulse_deck.diagnostics import PulseError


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


def test_join_dialogue_turns_real_ffmpeg_loudness(tmp_path: Path):
    wav_a = tmp_path / "a.wav"
    wav_b = tmp_path / "b.wav"
    out = tmp_path / "mix.wav"
    _write_sine_wav(wav_a, seconds=0.8, freq=220.0)
    _write_sine_wav(wav_b, seconds=0.8, freq=330.0)
    _, starts_s, total_s = join_dialogue_turns([wav_a, wav_b], out, target_lufs=-14.0)
    assert out.is_file()
    assert starts_s[0] == 0.0
    assert abs(starts_s[1] - 0.8) < 0.02
    assert abs(total_s - 1.6) < 0.02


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
    with pytest.raises(PulseError) as err:
        check(src.replace('speaker "british-editorial"', 'speaker "qwen3"', 1), tmp_path)
    assert "E0105" in err.value.codes

    # Verify speaker badge renders cleanly in card HTML.
    body = _card_html(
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
