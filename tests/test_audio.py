"""Check decoded silence and mastered loudness with real audio files."""
from __future__ import annotations

import math
import struct
import wave
from pathlib import Path


from pulse_deck.audio import (
    SR,
    master_narration,
    loudness,
)


def _write_test_voice(path: Path, seconds: float = 1.0, freq: float = 320.0) -> Path:
    n = int(round(seconds * SR))
    buf = bytearray(n * 2)
    for i in range(n):
        val = 0.45 * math.sin(2.0 * math.pi * freq * i / SR)
        struct.pack_into("<h", buf, i * 2, int(val * 32767))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(bytes(buf))
    return path


def test_silent_narration_preserves_exact_frames(tmp_path):
    path = master_narration([], 91, tmp_path)
    with wave.open(str(path)) as audio:
        assert audio.getnframes() == 91 * 800
        assert not any(audio.readframes(audio.getnframes()))


def test_master_narration_hits_target_lufs(tmp_path: Path):
    voice_wav = _write_test_voice(tmp_path / "voice_clip.wav", seconds=1.2)
    timeline = [
        {"start": 12, "frames": 120, "card": {"_voice_wav": str(voice_wav)}, "cues": []},
        {"start": 132, "frames": 60, "card": {}, "cues": []},
    ]
    out_wav = master_narration(timeline, total_frames=192, work=tmp_path, fps=60, target_lufs=-14.0)
    assert out_wav.is_file()
    lufs, peak = loudness(out_wav)
    assert -14.6 <= lufs <= -13.4, f"expected ~-14.0 LUFS, got {lufs}"
    assert peak <= 0.0, f"expected non-clipping peak, got {peak}"
