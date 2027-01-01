"""Dual-host VoxCPM2-8bit dialogue engine for Pulse.

Reconciled from voice-pack/.wt-dialogue-mode onto Pulse's 7-voice VoxCPM2-8bit
VOICE_ROTATION (48 kHz mono references, cfg_value=2.5, inference_timesteps=16,
head/tail-only silence trim with zero stop_periods=-1).
Zero qwen3, zero kokoro, zero chatterbox fallback in dialogue mode.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path

from .audio import (
    MLX_AUDIO_PYTHON,
    SR,
    VOICE_CACHE,
    VOICE_PACK_ALIASES,
    VOICE_PACK_HOME,
    VOICE_ROTATION,
    VOXCPM2_CFG_VALUE,
    VOXCPM2_INFERENCE_TIMESTEPS,
    VOXCPM2_MAX_TOKENS,
    VOXCPM2_MODEL_ID,
    _discover_voice_pack_aliases,
    _run,
    _voice_pack_meta,
    _voice_trim_filter,
    loudness,
    master_narration,
    voice_pack_ref_path,
)
from .tts_normalize import normalize_for_tts

DIALOGUE_SAMPLE_RATE = SR
DEFAULT_HOST_PAIR = ("british-editorial", "founder-engineer")
DEFAULT_DIALOGUE_LUFS = -14.0

# Display labels for speaker badges (Swiss-editorial uppercase badges).
_DISPLAY_NAMES = {
    "studio-narrator": "Studio Narrator",
    "british-editorial": "British Editorial",
    "science-female": "Science Female",
    "cinematic-trailer": "Cinematic Trailer",
    "founder-engineer": "Founder Engineer",
    "warm-female-host": "Warm Female Host",
    "kinetic-creator": "Kinetic Creator",
}

# Crisp, accessible WCAG AA badge palettes (no banned cyan).
HOST_BADGE_STYLES = (
    {"bg": "#1d1d1b", "fg": "#f2f0ea", "dot": "#e5431f", "role": "HOST A"},
    {"bg": "#1748ad", "fg": "#f2f0ea", "dot": "#ffda45", "role": "HOST B"},
)


def dialogue_aliases(pack_home: Path | None = None) -> dict[str, str]:
    """Return lowercase alias -> canonical mapping restricted strictly to VOICE_ROTATION."""
    allowed = frozenset(VOICE_ROTATION)
    discovered = _discover_voice_pack_aliases(pack_home)
    out = {k: v for k, v in VOICE_PACK_ALIASES.items() if v in allowed}
    for k, v in discovered.items():
        if v in allowed:
            out[k] = v
    for name in VOICE_ROTATION:
        out[name] = name
    return out


def normalize_dialogue_speaker(name: str, *, pack_home: Path | None = None) -> str:
    """Resolve a speaker name/alias strictly to one of the 7 VoxCPM2-8bit VOICE_ROTATION voices."""
    if not isinstance(name, str):
        raise ValueError(f"Unknown dialogue speaker {name!r}; expected one of: {', '.join(VOICE_ROTATION)}")
    key = name.strip().lower()
    canonical = dialogue_aliases(pack_home).get(key)
    if canonical is None:
        raise ValueError(
            f"Unsupported dialogue speaker {name!r}; dual-host mode requires a VoxCPM2-8bit "
            f"VOICE_ROTATION voice: {', '.join(VOICE_ROTATION)}"
        )
    return canonical


def host_display_name(canonical: str, *, pack_home: Path | None = None) -> str:
    """Return a clean human-readable display name for a VOICE_ROTATION speaker."""
    root = pack_home or VOICE_PACK_HOME
    manifest = root / "manifest.json"
    if manifest.is_file():
        try:
            data = json.loads(manifest.read_text())
            disp = ((data.get("voices") or {}).get(canonical) or {}).get("display_name")
            if disp:
                return str(disp).replace(" (F)", "").strip()
        except (OSError, json.JSONDecodeError):
            pass
    return _DISPLAY_NAMES.get(canonical, canonical.replace("-", " ").title())


def parse_dialogue_turns(
    script: list[dict],
    *,
    require_two_hosts: bool = True,
    pack_home: Path | None = None,
) -> list[tuple[str, str]]:
    """Validate and normalize a JSON array of dialogue turns in speaking order."""
    if not isinstance(script, list) or not script:
        raise ValueError("Expected a non-empty JSON array of dialogue turns")
    turns: list[tuple[str, str]] = []
    for idx, row in enumerate(script, 1):
        if not isinstance(row, dict):
            raise ValueError(f"Expected object at turn {idx}")
        line = row.get("line")
        if not isinstance(line, str) or not line.strip():
            raise ValueError(f"Missing speech text at turn {idx}")
        speaker = normalize_dialogue_speaker(row.get("speaker"), pack_home=pack_home)
        turns.append((speaker, line.strip()))
    distinct = list(dict.fromkeys(speaker for speaker, _ in turns))
    if require_two_hosts and len(distinct) != 2:
        raise ValueError(
            f"Dual-host dialogue requires exactly 2 distinct VoxCPM2 speakers, got {len(distinct)}: {distinct}"
        )
    return turns


def build_voxcpm2_dialogue_payload(
    jobs: list[dict],
    *,
    max_tokens: int = VOXCPM2_MAX_TOKENS,
) -> dict:
    """Build single-model VoxCPM2-8bit batch payload covering multiple speakers in one load."""
    normalized_jobs: list[dict] = []
    for job in jobs:
        speaker = normalize_dialogue_speaker(job["speaker"])
        ref_path = job.get("ref_audio") or voice_pack_ref_path(speaker)
        if not ref_path or not Path(ref_path).is_file():
            raise ValueError(f"Missing VoxCPM2 reference WAV for speaker {speaker!r}: {ref_path}")
        _, steps, cfg = _voice_pack_meta(speaker)
        normalized_jobs.append({
            "speaker": speaker,
            "text": str(job["text"]),
            "out": str(job["out"]),
            "ref_audio": str(ref_path),
            "inference_timesteps": int(job.get("inference_timesteps") or steps or VOXCPM2_INFERENCE_TIMESTEPS),
            "cfg_value": float(job["cfg_value"]) if job.get("cfg_value") is not None else (cfg if cfg is not None else VOXCPM2_CFG_VALUE),
        })
    return {
        "model_id": VOXCPM2_MODEL_ID,
        "max_tokens": int(max_tokens),
        "jobs": normalized_jobs,
    }


def voxcpm2_dialogue_python_script() -> str:
    """Offline Python snippet that loads VoxCPM2-8bit ONCE for all dialogue turns."""
    return r"""
import json, os, sys, numpy as np, soundfile as sf
os.environ.setdefault("HF_HUB_OFFLINE", "1")
from mlx_audio.tts.utils import load_model

payload = json.load(sys.stdin)
model = load_model(payload["model_id"])
max_tokens = int(payload.get("max_tokens", 1200))
for job in payload["jobs"]:
    outs = list(model.generate(
        text=job["text"],
        ref_audio=job["ref_audio"],
        inference_timesteps=int(job.get("inference_timesteps", 16)),
        cfg_value=float(job.get("cfg_value", 2.5)),
        max_tokens=max_tokens,
    ))
    chunks = [
        np.array(r.audio, dtype=np.float32).reshape(-1)
        for r in outs
        if r.audio is not None and len(np.array(r.audio).reshape(-1)) > 0
    ]
    if not chunks:
        raise RuntimeError(f"voxcpm2 returned empty audio for {job['speaker']}")
    audio = np.concatenate(chunks)
    sf.write(job["out"], audio, int(outs[0].sample_rate))
"""


def _dialogue_cache_path(cache: Path, speaker: str, tempo: float, text: str, ref_audio: str, steps: int, cfg: float) -> Path:
    key = hashlib.sha1(
        json.dumps([
            "voxcpm2", speaker, 150, round(tempo, 4), text, _voice_trim_filter(tempo),
            VOXCPM2_MODEL_ID, steps, cfg, ref_audio,
        ]).encode()
    ).hexdigest()
    return cache / f"{key}.wav"


def synthesize_dialogue_turns(
    turns: list[tuple[str, str]],
    work: Path,
    *,
    tempo: float = 1.0,
    cache_dir: Path | None = None,
    normalize_text: bool = True,
    python_path: Path | None = None,
    batch_runner=None,
) -> list[dict]:
    """Synthesize all dialogue turns using a single VoxCPM2-8bit model load and head/tail trim."""
    cache = cache_dir or VOICE_CACHE
    cache.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)

    prepared: list[dict] = []
    todo: list[dict] = []
    for idx, (raw_speaker, raw_text) in enumerate(turns):
        speaker = normalize_dialogue_speaker(raw_speaker)
        spoken = normalize_for_tts(raw_text) if normalize_text else raw_text
        ref_path = voice_pack_ref_path(speaker)
        if ref_path is None or not ref_path.is_file():
            raise ValueError(f"Missing VoxCPM2 reference WAV for {speaker!r}")
        _, steps, cfg = _voice_pack_meta(speaker)
        steps = steps or VOXCPM2_INFERENCE_TIMESTEPS
        cfg = cfg if cfg is not None else VOXCPM2_CFG_VALUE
        wav = _dialogue_cache_path(cache, speaker, tempo, spoken, str(ref_path), steps, cfg)
        entry = {
            "index": idx,
            "speaker": speaker,
            "text": raw_text,
            "spoken": spoken,
            "wav": wav,
            "ref_audio": str(ref_path),
            "inference_timesteps": steps,
            "cfg_value": cfg,
        }
        prepared.append(entry)
        if not wav.exists():
            entry["raw"] = work / f"raw_turn_{idx:02d}_{wav.stem}.wav"
            todo.append({
                "speaker": speaker,
                "text": spoken,
                "out": str(entry["raw"]),
                "ref_audio": str(ref_path),
                "inference_timesteps": steps,
                "cfg_value": cfg,
            })

    if todo:
        payload = build_voxcpm2_dialogue_payload(todo)
        if batch_runner is not None:
            batch_runner(payload)
        else:
            py = python_path or MLX_AUDIO_PYTHON
            _run([py, "-c", voxcpm2_dialogue_python_script()], stdin=json.dumps(payload))
        for entry in prepared:
            raw = entry.get("raw")
            if raw is None:
                continue
            trim_filter = _voice_trim_filter(tempo)
            wav = entry["wav"]
            with tempfile.TemporaryDirectory(dir=cache, prefix=f".{wav.stem}-") as staging:
                pending = Path(staging) / wav.name
                _run([
                    "ffmpeg", "-v", "error", "-y", "-i", raw,
                    "-af", trim_filter,
                    "-ar", str(DIALOGUE_SAMPLE_RATE), "-ac", "1", str(pending),
                ])
                pending.replace(wav)

    for entry in prepared:
        with wave.open(str(entry["wav"])) as clip:
            entry["seconds"] = clip.getnframes() / DIALOGUE_SAMPLE_RATE
    return prepared


def join_dialogue_turns(turn_wavs: list[Path], out_wav: Path, *,
                        target_lufs: float = DEFAULT_DIALOGUE_LUFS,
                        work_dir: Path | None = None) -> tuple[Path, list[float], float]:
    """Join speakers in script order on a single narration track."""
    if not turn_wavs:
        raise ValueError("No turn WAVs provided")
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work_dir or out_wav.parent) as tmp:
        work = Path(tmp)
        timeline = []
        cursor = 0
        for i, wav in enumerate(turn_wavs):
            take = work / f"turn-{i}.wav"
            _run(["ffmpeg", "-v", "error", "-i", wav, "-ac", 1, "-ar", SR, take])
            timeline.append({"start": cursor, "card": {"_voice_wav": take}})
            with wave.open(str(take)) as clip:
                cursor += clip.getnframes()
        master_narration(timeline, cursor, work, fps=SR, target_lufs=target_lufs).replace(out_wav)
        return out_wav, [e["start"] / SR for e in timeline], cursor / SR


def render_dialogue_wav(
    script: list[dict],
    out_wav: Path,
    *,
    tempo: float = 1.0,
    target_lufs: float = DEFAULT_DIALOGUE_LUFS,
    timings_path: Path | None = None,
    cache_dir: Path | None = None,
) -> dict:
    """End-to-end dual-host VoxCPM2-8bit dialogue script -> mastered 48kHz mono WAV."""
    turns = parse_dialogue_turns(script, require_two_hosts=True)
    out_wav = Path(out_wav)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out_wav.parent.resolve()) as tmp:
        entries = synthesize_dialogue_turns(turns, Path(tmp), tempo=tempo, cache_dir=cache_dir)
        _, starts_s, total_s = join_dialogue_turns(
            [e["wav"] for e in entries],
            out_wav,
            target_lufs=target_lufs,
            work_dir=Path(tmp),
        )
    lufs, peak = loudness(out_wav)
    if timings_path is not None:
        tp = Path(timings_path)
        tp.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=tp.parent.resolve(), prefix=f".{tp.stem}-") as ttmp:
            staged_t = Path(ttmp) / tp.name
            staged_t.write_text(json.dumps(starts_s, indent=1))
            os.replace(staged_t, tp)
    speakers = list(dict.fromkeys(s for s, _ in turns))
    return {
        "out": str(out_wav),
        "speakers": speakers,
        "turns": len(turns),
        "starts": starts_s,
        "seconds": round(total_s, 3),
        "lufs": round(lufs, 2),
        "peak_dbfs": round(peak, 2),
        "sample_rate": DIALOGUE_SAMPLE_RATE,
    }


def main(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Render a two-host VoxCPM2-8bit dialogue WAV (-14 LUFS, 48kHz).")
    parser.add_argument("script", type=Path, help="JSON array of {speaker, line} objects")
    parser.add_argument("-o", "--output", required=True, type=Path)
    parser.add_argument("--tempo", type=float, default=1.0)
    parser.add_argument("--timings", type=Path, help="Write turn start times in seconds (JSON array)")
    args = parser.parse_args(argv)
    if not 0.5 <= args.tempo <= 2.0:
        parser.error("tempo must be between 0.5 and 2.0")
    script = json.loads(args.script.read_text())
    receipt = render_dialogue_wav(
        script,
        args.output,
        tempo=args.tempo,
        timings_path=args.timings,
    )
    print(json.dumps(receipt))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
