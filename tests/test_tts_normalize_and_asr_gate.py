"""Exercise ASR CLI diagnostics with a deterministic transcript."""
from __future__ import annotations

import json
import math
import struct
import wave
from pathlib import Path


from pulse_deck.audio import SR
from pulse_deck.cli import main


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


def test_cli_asr_subcommand_pass_and_fail(tmp_path, monkeypatch, capsys):
    wav = _write_wav(tmp_path / "line.wav")
    monkeypatch.setattr(
        "pulse_deck.asr_gate.transcribe_local",
        lambda *a, **k: "Three. Groceries sync. Sir, added. Loose, updated.",
    )
    monkeypatch.setattr(
        "pulse_deck.asr_gate.detect_asr_backend",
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
        "pulse_deck.asr_gate.transcribe_local",
        lambda *a, **k: "Three. Groceries sync: four added, six updated.",
    )
    rc_pass = main(["asr", str(wav), "--text", "Three. Groceries sync: 4 added, 6 updated.", "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert rc_pass == 0
    assert payload["status"] == "pass"
    assert payload["metrics"]["wer"] == 0.0
    assert payload["metrics"]["numeric_entity_recall"] == 1.0
