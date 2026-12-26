"""Dual-host VoxCPM2-8bit dialogue engine for Beat.

Reconciled from voice-pack/.wt-dialogue-mode onto Beat's 7-voice VoxCPM2-8bit
VOICE_ROTATION (48 kHz mono references, cfg_value=2.5, inference_timesteps=16,
warm_broadcast DSP, head/tail-only silence trim with zero stop_periods=-1).
Zero qwen3, zero kokoro, zero chatterbox fallback in dialogue mode.
"""
from __future__ import annotations

import array
import hashlib
import json
import math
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
    ducking_filter_graph,
    generate_music_bed,
    loudness,
    normalize,
    voice_pack_ref_path,
)
from .tts_normalize import normalize_for_tts

DIALOGUE_SAMPLE_RATE = SR
DEFAULT_CROSSFADE_S = 0.120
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


def read_stereo_f32(path: Path, *, sr: int = DIALOGUE_SAMPLE_RATE) -> tuple[array.array, int]:
    """Decode any audio file via ffmpeg to interleaved float32 stereo frames at `sr` Hz."""
    raw = subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", str(path),
        "-ar", str(sr), "-ac", "2", "-f", "f32le", "-",
    ])
    samples = array.array("f")
    samples.frombytes(raw)
    if len(samples) % 2:
        samples.append(0.0)
    return samples, len(samples) // 2


def write_stereo_wav(path: Path, samples: array.array, *, sr: int = DIALOGUE_SAMPLE_RATE) -> Path:
    """Write interleaved float32 stereo samples to a 24-bit PCM stereo WAV via ffmpeg."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [
            "ffmpeg", "-v", "error", "-y",
            "-f", "f32le", "-ar", str(sr), "-ac", "2", "-i", "-",
            "-c:a", "pcm_s24le", str(path),
        ],
        input=samples.tobytes(),
        capture_output=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"failed writing stereo WAV {path}: {proc.stderr.decode()[-800:]}")
    return path


def crossfade_turns(
    clips: list[array.array],
    *,
    sr: int = DIALOGUE_SAMPLE_RATE,
    overlap_s: float = DEFAULT_CROSSFADE_S,
) -> tuple[array.array, list[int]]:
    """Overlap adjacent interleaved stereo float32 clips with equal-power cos/sin crossfades.

    Returns (mixed_samples, start_frame_offsets). Preserves constant energy across overlaps:
    cos(theta)^2 + sin(theta)^2 == 1.
    """
    if not clips:
        raise ValueError("Need at least one audio clip to crossfade")
    overlap = max(0, round(overlap_s * sr))
    frame_counts = [len(c) // 2 for c in clips]
    if overlap > 0 and any(fc < overlap for fc in frame_counts):
        raise ValueError(f"Need at least {overlap_s * 1000:.0f} ms ({overlap} frames) per clip")
    if len(clips) == 1 or overlap == 0:
        starts = [0]
        for fc in frame_counts[:-1]:
            starts.append(starts[-1] + fc)
        out = array.array("f")
        for c in clips:
            out.extend(c)
        return out, starts

    starts = [0]
    for fc in frame_counts[:-1]:
        starts.append(starts[-1] + fc - overlap)
    total_frames = starts[-1] + frame_counts[-1]
    out = array.array("f", [0.0]) * (total_frames * 2)

    # Precompute equal-power ramp across overlap frames.
    denom = max(1, overlap - 1)
    cos_w = [math.cos((math.pi / 2.0) * (k / denom)) for k in range(overlap)]
    sin_w = [math.sin((math.pi / 2.0) * (k / denom)) for k in range(overlap)]

    for i, (start, clip, fc) in enumerate(zip(starts, clips, frame_counts)):
        base = start * 2
        if i == 0:
            out[base : base + fc * 2] = clip[: fc * 2]
            continue
        for k in range(overlap):
            idx = base + k * 2
            cw, sw = cos_w[k], sin_w[k]
            out[idx] = out[idx] * cw + clip[k * 2] * sw
            out[idx + 1] = out[idx + 1] * cw + clip[k * 2 + 1] * sw
        tail_src = overlap * 2
        tail_dst = base + tail_src
        out[tail_dst : base + fc * 2] = clip[tail_src : fc * 2]
    return out, starts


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
        _, steps, cfg, dsp = _voice_pack_meta(speaker)
        normalized_jobs.append({
            "speaker": speaker,
            "text": str(job["text"]),
            "out": str(job["out"]),
            "ref_audio": str(ref_path),
            "inference_timesteps": int(job.get("inference_timesteps") or steps or VOXCPM2_INFERENCE_TIMESTEPS),
            "cfg_value": float(job["cfg_value"]) if job.get("cfg_value") is not None else (cfg if cfg is not None else VOXCPM2_CFG_VALUE),
            "dsp": job.get("dsp") or dsp or "warm_broadcast",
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


def _dialogue_cache_path(cache: Path, speaker: str, tempo: float, text: str, ref_audio: str, steps: int, cfg: float, dsp: str) -> Path:
    key = hashlib.sha1(
        json.dumps([
            "voxcpm2", speaker, 150, round(tempo, 4), text, _voice_trim_filter(tempo, dsp=dsp),
            VOXCPM2_MODEL_ID, steps, cfg, dsp, ref_audio,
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
        _, steps, cfg, dsp = _voice_pack_meta(speaker)
        steps = steps or VOXCPM2_INFERENCE_TIMESTEPS
        cfg = cfg if cfg is not None else VOXCPM2_CFG_VALUE
        dsp = dsp or "warm_broadcast"
        wav = _dialogue_cache_path(cache, speaker, tempo, spoken, str(ref_path), steps, cfg, dsp)
        entry = {
            "index": idx,
            "speaker": speaker,
            "text": raw_text,
            "spoken": spoken,
            "wav": wav,
            "ref_audio": str(ref_path),
            "inference_timesteps": steps,
            "cfg_value": cfg,
            "dsp": dsp,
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
                "dsp": dsp,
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
            trim_filter = _voice_trim_filter(tempo, dsp=entry["dsp"])
            _run([
                "ffmpeg", "-v", "error", "-y", "-i", raw,
                "-af", trim_filter,
                "-ar", str(DIALOGUE_SAMPLE_RATE), "-ac", "1", str(entry["wav"]),
            ])

    for entry in prepared:
        with wave.open(str(entry["wav"])) as clip:
            entry["seconds"] = clip.getnframes() / DIALOGUE_SAMPLE_RATE
    return prepared


def mix_dialogue_turns(
    turn_wavs: list[Path],
    out_wav: Path,
    *,
    overlap_s: float = DEFAULT_CROSSFADE_S,
    target_lufs: float = DEFAULT_DIALOGUE_LUFS,
    music: str | None = None,
    work_dir: Path | None = None,
) -> tuple[Path, list[float], float]:
    """Match each turn to `target_lufs`, equal-power crossfade, optionally duck music, master final WAV."""
    if not turn_wavs:
        raise ValueError("No turn WAVs provided")
    out_wav = Path(out_wav)
    out_wav.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(dir=work_dir or out_wav.parent) as tmp:
        work = Path(tmp)
        clips: list[array.array] = []
        for idx, wav in enumerate(turn_wavs):
            norm_wav = work / f"norm_{idx:02d}.wav"
            normalize(Path(wav), norm_wav, target_lufs)
            samples, _ = read_stereo_f32(norm_wav, sr=DIALOGUE_SAMPLE_RATE)
            clips.append(samples)

        mixed, start_frames = crossfade_turns(clips, sr=DIALOGUE_SAMPLE_RATE, overlap_s=overlap_s)
        dry_wav = work / "dialogue_dry.wav"
        write_stereo_wav(dry_wav, mixed, sr=DIALOGUE_SAMPLE_RATE)
        total_s = (len(mixed) // 2) / DIALOGUE_SAMPLE_RATE

        if music and music.strip().lower() not in ("none", "off"):
            bed_raw = work / "bed_raw.wav"
            bed_pre = work / "bed_pre.wav"
            mixed_wav = work / "dialogue_mixed.wav"
            generate_music_bed(music, bed_raw, total_s)
            normalize(bed_raw, bed_pre, -21.0)
            _run([
                "ffmpeg", "-v", "error", "-y",
                "-i", dry_wav, "-i", bed_pre,
                "-filter_complex", ducking_filter_graph(),
                "-map", "[m]", "-ar", str(DIALOGUE_SAMPLE_RATE), mixed_wav,
            ])
            normalize(mixed_wav, out_wav, target_lufs)
        else:
            normalize(dry_wav, out_wav, target_lufs)

        starts_s = [round(sf / DIALOGUE_SAMPLE_RATE, 4) for sf in start_frames]
        return out_wav, starts_s, total_s


def render_dialogue_wav(
    script: list[dict],
    out_wav: Path,
    *,
    tempo: float = 1.0,
    overlap_s: float = DEFAULT_CROSSFADE_S,
    music: str | None = None,
    target_lufs: float = DEFAULT_DIALOGUE_LUFS,
    timings_path: Path | None = None,
    cache_dir: Path | None = None,
) -> dict:
    """End-to-end dual-host VoxCPM2-8bit dialogue script -> mastered 48kHz stereo WAV."""
    turns = parse_dialogue_turns(script, require_two_hosts=True)
    out_wav = Path(out_wav)
    with tempfile.TemporaryDirectory(dir=out_wav.parent) as tmp:
        entries = synthesize_dialogue_turns(turns, Path(tmp), tempo=tempo, cache_dir=cache_dir)
        _, starts_s, total_s = mix_dialogue_turns(
            [e["wav"] for e in entries],
            out_wav,
            overlap_s=overlap_s,
            target_lufs=target_lufs,
            music=music,
            work_dir=Path(tmp),
        )
    lufs, peak = loudness(out_wav)
    if timings_path is not None:
        Path(timings_path).write_text(json.dumps(starts_s, indent=1))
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
        "overlap_ms": round(overlap_s * 1000),
    }


def main(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Render a two-host VoxCPM2-8bit dialogue WAV (-14 LUFS, 48kHz).")
    parser.add_argument("script", type=Path, help="JSON array of {speaker, line} objects")
    parser.add_argument("-o", "--output", required=True, type=Path)
    parser.add_argument("--music", choices=["m3", "m1", "m2", "none"], default="none")
    parser.add_argument("--tempo", type=float, default=1.0)
    parser.add_argument("--overlap-ms", type=float, default=DEFAULT_CROSSFADE_S * 1000)
    parser.add_argument("--timings", type=Path, help="Write turn start times in seconds (JSON array)")
    args = parser.parse_args(argv)
    if not 0.5 <= args.tempo <= 2.0:
        parser.error("tempo must be between 0.5 and 2.0")
    script = json.loads(args.script.read_text())
    receipt = render_dialogue_wav(
        script,
        args.output,
        tempo=args.tempo,
        overlap_s=args.overlap_ms / 1000.0,
        music=None if args.music == "none" else args.music,
        timings_path=args.timings,
    )
    print(json.dumps(receipt))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
