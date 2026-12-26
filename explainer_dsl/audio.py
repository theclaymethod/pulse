"""Local $0 voice backends and DSP music beds for Beat.

Ranked defaults (qwen3 is opt-in only and never the default):
- Voices: studio-narrator (VoxCPM2 8-bit 48kHz via ~/dev/voice-pack/voices/studio-narrator) > ainthony (Chatterbox via ~/dev/voice-pack/voices/ainthony) > chatterbox (mlx-audio Chatterbox-Turbo 4bit) > am_michael (kokoro V2) > af_heart (kokoro V1) > say.
- Music beds: M3 (x-space Bun/JS DSP + Schroeder reverb) > M1 (fast-explainer Python DSP pulse) > M2 (handstand felt piano + warm pad).
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import random
import re
import shutil
import struct
import subprocess
import tempfile
import wave
from dataclasses import dataclass
from pathlib import Path

from .asr_gate import (
    DEFAULT_MAX_WER,
    DEFAULT_MIN_NUMERIC_RECALL,
    ASRGateResult,
    run_asr_gate,
)
from .tts_normalize import normalize_for_tts

SR = 48000
VOICE_CACHE = Path(os.environ.get("BEAT_VOICE_CACHE", Path.home() / ".cache/fast-explainer/voice"))
MLX_AUDIO_PYTHON = Path.home() / ".venvs/mlx-audio/bin/python"
EXPLAINER_CARDS_HOME = Path.home() / "dev/explainer-cards"
VOICE_PACK_HOME = Path.home() / "dev/voice-pack"
M3_SCRIPT = Path(__file__).parent / "dsp/m3_xspace.mjs"

DEFAULT_VOICE = "studio-narrator"
VOICE_ROTATION = (
    "studio-narrator",
    "british-editorial",
    "science-female",
    "cinematic-trailer",
    "founder-engineer",
    "warm-female-host",
    "kinetic-creator",
)
VOICE_RANK = ("studio-narrator", "ainthony", "chatterbox", "am_michael", "af_heart")
MUSIC_RANK = ("m3", "m1", "m2")

QWEN3_MODEL_ID = "mlx-community/Qwen3-TTS-12Hz-0.6B-CustomVoice-8bit"
QWEN3_DEFAULT_SPEAKER = "Ryan"
QWEN3_DEFAULT_INSTRUCT = "crisp, energetic tech-explainer narrator"
CHATTERBOX_MODEL_ID = "mlx-community/chatterbox-turbo-4bit"
VOXCPM2_MODEL_ID = "mlx-community/VoxCPM2-8bit"
VOXCPM2_INFERENCE_TIMESTEPS = 16
VOXCPM2_CFG_VALUE = 2.5
VOXCPM2_MAX_TOKENS = 1200
VOXCPM2_DEFAULT_INSTRUCT = (
    "A warm, articulate man in his early thirties speaking naturally and conversationally "
    "into a close studio microphone, clear and energetic like a great tech documentary host, "
    "relaxed steady pacing."
)
HEAD_TAIL_TRIM_FILTER = (
    "silenceremove=start_periods=1:start_threshold=-46dB:start_silence=0.03,"
    "areverse,"
    "silenceremove=start_periods=1:start_threshold=-46dB:start_silence=0.05,"
    "areverse"
)
WARM_BROADCAST_EQ_FILTER = (
    "highpass=f=80,"
    "acompressor=threshold=-18dB:ratio=2:attack=10:release=120:makeup=1"
)
VOXCPM2_VOICE_PACK_NAMES = frozenset(VOICE_ROTATION)

VOICE_PACK_ALIASES = {
    "studio-narrator": "studio-narrator",
    "studio": "studio-narrator",
    "voice8": "studio-narrator",
    "voxcpm2": "studio-narrator",
    "voxcpm2-8bit": "studio-narrator",
    "british-editorial": "british-editorial",
    "british": "british-editorial",
    "editorial": "british-editorial",
    "science-female": "science-female",
    "science": "science-female",
    "cinematic-trailer": "cinematic-trailer",
    "cinematic": "cinematic-trailer",
    "trailer": "cinematic-trailer",
    "founder-engineer": "founder-engineer",
    "founder": "founder-engineer",
    "engineer": "founder-engineer",
    "warm-female-host": "warm-female-host",
    "warm-host": "warm-female-host",
    "female-host": "warm-female-host",
    "kinetic-creator": "kinetic-creator",
    "kinetic": "kinetic-creator",
    "creator": "kinetic-creator",
    "ainthony": "ainthony",
    "daimon": "daimon",
    "damon": "daimon",
    "matt-daimon": "daimon",
    "herzog": "herzog",
    "herzogpt": "herzog",
    "herzog307": "herzog",
}


def _discover_voice_pack_aliases(pack_home: Path | None = None) -> dict[str, str]:
    root = pack_home or VOICE_PACK_HOME
    aliases = dict(VOICE_PACK_ALIASES)
    manifest = root / "manifest.json"
    if manifest.is_file():
        try:
            data = json.loads(manifest.read_text())
            for name, meta in (data.get("voices") or {}).items():
                key = str(name).strip().lower()
                if key:
                    aliases[key] = key
                    for alias in meta.get("aliases") or ():
                        a = str(alias).strip().lower()
                        if a:
                            aliases[a] = key
        except (OSError, json.JSONDecodeError):
            pass
    return aliases


def voice_pack_ref_path(voice_name: str, pack_home: Path | None = None) -> Path | None:
    root = pack_home or VOICE_PACK_HOME
    canonical = _discover_voice_pack_aliases(root).get(voice_name.strip().lower())
    if not canonical:
        return None
    manifest = root / "manifest.json"
    if manifest.is_file():
        try:
            data = json.loads(manifest.read_text())
            rel = ((data.get("voices") or {}).get(canonical) or {}).get("reference_wav")
            if rel:
                return root / rel
        except (OSError, json.JSONDecodeError):
            pass
    return root / "voices" / canonical / "reference.wav"


def _voice_pack_meta(
    canonical: str, pack_home: Path | None = None
) -> tuple[str, int | None, float | None, str | None]:
    """Return (engine, inference_timesteps, cfg_value, dsp) for a voice-pack entry."""
    root = pack_home or VOICE_PACK_HOME
    manifest = root / "manifest.json"
    raw_engine = ""
    steps: int | None = None
    cfg: float | None = None
    dsp: str | None = None
    if manifest.is_file():
        try:
            data = json.loads(manifest.read_text())
            entry = (data.get("voices") or {}).get(canonical) or {}
            raw_engine = str(entry.get("engine") or "").strip().lower()
            if entry.get("inference_timesteps") is not None:
                steps = int(entry["inference_timesteps"])
            if entry.get("cfg_value") is not None:
                cfg = float(entry["cfg_value"])
            if entry.get("dsp"):
                dsp = str(entry["dsp"]).strip().lower()
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            pass
    if raw_engine in ("voxcpm2", "voxcpm2-8bit") or (
        not raw_engine and canonical in VOXCPM2_VOICE_PACK_NAMES
    ):
        return (
            "voxcpm2",
            steps or VOXCPM2_INFERENCE_TIMESTEPS,
            cfg if cfg is not None else VOXCPM2_CFG_VALUE,
            dsp or "warm_broadcast",
        )
    if raw_engine in ("chatterbox", "chatterbox-turbo-4bit"):
        return "chatterbox", None, None, dsp
    return "chatterbox", None, None, dsp


VOICE_CHOICES = tuple(
    dict.fromkeys((
        *VOICE_ROTATION,
        "studio", "voice8", "voxcpm2",
        "ainthony", "chatterbox", "kokoro", "say", "v4", "v2", "v1", "qwen3", "v3",
        "daimon", "damon", "herzog", "herzogpt", "herzog307",
        *sorted(_discover_voice_pack_aliases().keys()),
    ))
)
MUSIC_CHOICES = ("m3", "m1", "m2", "xspace", "pulse", "felt", "none")

_ENGINE_ALIASES = {
    "voxcpm2": "voxcpm2",
    "voxcpm2-8bit": "voxcpm2",
    "v3": "qwen3",
    "qwen": "qwen3",
    "qwen3": "qwen3",
    "qwen3-tts": "qwen3",
    "v4": "chatterbox",
    "chatterbox": "chatterbox",
    "v2": "kokoro",
    "v1": "kokoro",
    "kokoro": "kokoro",
    "say": "say",
}

_MUSIC_ALIASES = {
    "m3": "m3",
    "xspace": "m3",
    "x-space": "m3",
    "m1": "m1",
    "pulse": "m1",
    "fast-explainer": "m1",
    "m2": "m2",
    "felt": "m2",
    "piano": "m2",
    "handstand": "m2",
    "none": "none",
    "off": "none",
}

_RESERVED_VOICE_TOKENS = frozenset({
    "voxcpm2", "voxcpm2-8bit", "studio", "voice8",
    *VOICE_ROTATION,
    "qwen3", "qwen", "qwen3-tts", "v3",
    "chatterbox", "v4",
    "kokoro", "v2", "v1",
    "say",
    "af_heart", "am_michael",
})


@dataclass(frozen=True)
class VoiceProfile:
    engine: str
    voice: str
    fallback_from: str | None = None
    ref_audio: str | None = None
    inference_timesteps: int | None = None
    cfg_value: float | None = None
    dsp: str | None = None

    @property
    def label(self) -> str:
        base = f"{self.engine}:{self.voice}"
        return f"{base}(fallback:{self.fallback_from})" if self.fallback_from else base


@dataclass(frozen=True)
class MusicProfile:
    preset: str
    fallback_from: str | None = None

    @property
    def label(self) -> str:
        return f"{self.preset}(fallback:{self.fallback_from})" if self.fallback_from else self.preset


def _run(cmd: list, stdin: str | None = None):
    res = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, input=stdin)
    if res.returncode != 0:
        raise RuntimeError(f"command failed: {' '.join(str(c) for c in cmd)[:400]}\n{res.stderr[-1500:]}")
    return res


def mlx_audio_ready(python_path: Path | None = None) -> bool:
    return (python_path or MLX_AUDIO_PYTHON).exists()


def kokoro_ready(home: Path | None = None) -> bool:
    root = home or EXPLAINER_CARDS_HOME
    py = root / ".venv/bin/python"
    return py.exists() and (root / "models/kokoro-v1.0.onnx").exists() and (root / "kokoro_tts.py").exists()


def bun_path() -> str | None:
    local = Path.home() / ".bun/bin/bun"
    return str(local) if local.exists() else shutil.which("bun")


def _fallback_to_kokoro_or_say(requested: str, *, kokoro_ok: bool) -> VoiceProfile:
    if kokoro_ok:
        return VoiceProfile(engine="kokoro", voice="am_michael", fallback_from=requested)
    return VoiceProfile(engine="say", voice="Samantha", fallback_from=requested)


def resolve_voice_profile(
    voice_name: str | None = None,
    engine: str | None = None,
    *,
    mlx_ok: bool | None = None,
    kokoro_ok: bool | None = None,
    voice_pack_home: Path | None = None,
) -> VoiceProfile:
    """Resolve requested voice/engine against ranked local backends with graceful fallback.

    Default ranking: studio-narrator (VoxCPM2 8-bit) > ainthony (Chatterbox voice-pack) > chatterbox > kokoro am_michael > kokoro af_heart > say.
    qwen3 is opt-in only (explicitly requested) and is never selected as a default or fallback.
    """
    mlx_available = mlx_audio_ready() if mlx_ok is None else mlx_ok
    kokoro_available = kokoro_ready() if kokoro_ok is None else kokoro_ok
    pack_home = voice_pack_home or VOICE_PACK_HOME
    pack_aliases = _discover_voice_pack_aliases(pack_home)

    raw_engine = (engine or "").strip().lower()
    raw_voice = (voice_name or "").strip()
    raw_voice_l = raw_voice.lower()

    if raw_engine not in _ENGINE_ALIASES:
        pack_voice = pack_aliases.get(raw_engine) or pack_aliases.get(raw_voice_l)
        if pack_voice and (raw_engine in pack_aliases or (not raw_engine and raw_voice_l in pack_aliases)):
            ref_path = voice_pack_ref_path(pack_voice, pack_home)
            if not mlx_available or ref_path is None or not ref_path.is_file():
                return _fallback_to_kokoro_or_say(pack_voice, kokoro_ok=kokoro_available)
            pack_engine, pack_steps, pack_cfg, pack_dsp = _voice_pack_meta(pack_voice, pack_home)
            return VoiceProfile(
                engine=pack_engine,
                voice=pack_voice,
                ref_audio=str(ref_path),
                inference_timesteps=pack_steps,
                cfg_value=pack_cfg,
                dsp=pack_dsp,
            )

    if raw_engine:
        canonical = _ENGINE_ALIASES.get(raw_engine)
        if canonical is None:
            raise ValueError(f"unknown voice engine {engine!r}; expected one of: {', '.join(VOICE_CHOICES)}")
    elif raw_voice_l in _ENGINE_ALIASES:
        canonical = _ENGINE_ALIASES[raw_voice_l]
    elif not raw_voice_l:
        ref_path = voice_pack_ref_path(DEFAULT_VOICE, pack_home)
        if mlx_available and ref_path is not None and ref_path.is_file():
            def_engine, def_steps, def_cfg, def_dsp = _voice_pack_meta(DEFAULT_VOICE, pack_home)
            return VoiceProfile(
                engine=def_engine,
                voice=DEFAULT_VOICE,
                ref_audio=str(ref_path),
                inference_timesteps=def_steps,
                cfg_value=def_cfg,
                dsp=def_dsp,
            )
        if mlx_available:
            ainthony_ref = voice_pack_ref_path("ainthony", pack_home)
            if ainthony_ref is not None and ainthony_ref.is_file():
                return VoiceProfile(
                    engine="chatterbox",
                    voice="ainthony",
                    fallback_from=DEFAULT_VOICE,
                    ref_audio=str(ainthony_ref),
                )
            return VoiceProfile(engine="chatterbox", voice="default", fallback_from=DEFAULT_VOICE)
        return _fallback_to_kokoro_or_say(DEFAULT_VOICE, kokoro_ok=kokoro_available)
    else:
        canonical = "kokoro" if kokoro_available else "say"

    if canonical == "voxcpm2":
        if not mlx_available:
            return _fallback_to_kokoro_or_say("voxcpm2", kokoro_ok=kokoro_available)
        target = pack_aliases.get(raw_voice_l, DEFAULT_VOICE)
        ref_path = voice_pack_ref_path(target, pack_home)
        if ref_path is not None and ref_path.is_file():
            _, target_steps, target_cfg, target_dsp = _voice_pack_meta(target, pack_home)
            return VoiceProfile(
                engine="voxcpm2",
                voice=target,
                ref_audio=str(ref_path),
                inference_timesteps=target_steps or VOXCPM2_INFERENCE_TIMESTEPS,
                cfg_value=target_cfg if target_cfg is not None else VOXCPM2_CFG_VALUE,
                dsp=target_dsp or "warm_broadcast",
            )
        if raw_voice_l in pack_aliases and target != DEFAULT_VOICE:
            return _fallback_to_kokoro_or_say(target, kokoro_ok=kokoro_available)
        return VoiceProfile(
            engine="voxcpm2",
            voice="default",
            inference_timesteps=VOXCPM2_INFERENCE_TIMESTEPS,
            cfg_value=VOXCPM2_CFG_VALUE,
            dsp="warm_broadcast",
        )

    if canonical == "qwen3":
        if not mlx_available:
            return _fallback_to_kokoro_or_say("qwen3", kokoro_ok=kokoro_available)
        speaker = QWEN3_DEFAULT_SPEAKER if (not raw_voice or raw_voice_l in _RESERVED_VOICE_TOKENS) else raw_voice
        return VoiceProfile(engine="qwen3", voice=speaker)

    if canonical == "chatterbox":
        if not mlx_available:
            return _fallback_to_kokoro_or_say("chatterbox", kokoro_ok=kokoro_available)
        return VoiceProfile(engine="chatterbox", voice="default")

    if canonical == "kokoro":
        if not kokoro_available:
            return VoiceProfile(engine="say", voice="Samantha", fallback_from="kokoro")
        if raw_engine == "v2" or raw_voice_l == "v2":
            speaker = "am_michael"
        elif raw_engine == "v1" or raw_voice_l == "v1":
            speaker = "af_heart"
        elif raw_voice and raw_voice_l not in ("kokoro", "qwen3", "qwen", "qwen3-tts", "v3", "chatterbox", "v4", "say"):
            speaker = raw_voice
        else:
            speaker = "am_michael"
        return VoiceProfile(engine="kokoro", voice=speaker)

    return VoiceProfile(engine="say", voice="Samantha")


def resolve_music_profile(music: str | None = None, *, bun_available: bool | None = None) -> MusicProfile:
    """Resolve music bed preset with graceful fallback (M3 > M1 > M2)."""
    raw = (music or "").strip().lower()
    if not raw:
        has_bun = (bun_path() is not None) if bun_available is None else bun_available
        return MusicProfile(preset="m3" if has_bun else "m1", fallback_from=None if has_bun else "m3")
    canonical = _MUSIC_ALIASES.get(raw)
    if canonical is None:
        raise ValueError(f"unknown music preset {music!r}; expected one of: {', '.join(MUSIC_CHOICES)}")
    if canonical == "m3":
        has_bun = (bun_path() is not None) if bun_available is None else bun_available
        if not has_bun:
            return MusicProfile(preset="m1", fallback_from="m3")
    return MusicProfile(preset=canonical)


def _mlx_synth_batch(
    jobs: list[dict],
    engine: str,
    speaker: str,
    python_path: Path | None = None,
    *,
    ref_audio: str | None = None,
    inference_timesteps: int | None = None,
    cfg_value: float | None = None,
):
    py = python_path or MLX_AUDIO_PYTHON
    if engine == "qwen3":
        script = r"""
import json, sys, numpy as np, soundfile as sf
from mlx_audio.tts.utils import load_model

payload = json.load(sys.stdin)
model = load_model(payload["model_id"])
speakers = None
for attr in ("get_supported_speakers", "supported_speakers", "speakers"):
    if hasattr(model, attr):
        val = getattr(model, attr)
        speakers = val() if callable(val) else val
        break
voice = payload["speaker"]
if isinstance(speakers, (list, tuple)) and speakers and voice not in speakers:
    voice = "Ryan" if "Ryan" in speakers else speakers[0]
gen_fn = getattr(model, "generate_custom_voice", None) or model.generate
use_custom = gen_fn.__name__ == "generate_custom_voice"
for job in payload["jobs"]:
    if use_custom:
        outs = list(gen_fn(text=job["text"], speaker=voice, language="English", instruct=payload["instruct"]))
    else:
        outs = list(gen_fn(text=job["text"], voice=voice, lang_code="en"))
    audio = np.concatenate([np.array(r.audio, dtype=np.float32).reshape(-1) for r in outs])
    sr = int(outs[0].sample_rate)
    sf.write(job["out"], audio, sr)
"""
        payload = {
            "model_id": QWEN3_MODEL_ID,
            "speaker": speaker,
            "instruct": QWEN3_DEFAULT_INSTRUCT,
            "jobs": jobs,
        }
    elif engine == "chatterbox":
        script = r"""
import json, sys, numpy as np, soundfile as sf
from mlx_audio.tts.utils import load_model

payload = json.load(sys.stdin)
model = load_model(payload["model_id"])
gen_kwargs = {}
if payload.get("ref_audio"):
    gen_kwargs["ref_audio"] = payload["ref_audio"]
for job in payload["jobs"]:
    outs = list(model.generate(text=job["text"], **gen_kwargs))
    audio = np.concatenate([np.array(r.audio, dtype=np.float32).reshape(-1) for r in outs])
    sr = int(outs[0].sample_rate)
    sf.write(job["out"], audio, sr)
"""
        payload = {"model_id": CHATTERBOX_MODEL_ID, "jobs": jobs}
        if ref_audio:
            payload["ref_audio"] = ref_audio
    elif engine == "voxcpm2":
        script = r"""
import json, sys, numpy as np, soundfile as sf
from mlx_audio.tts.utils import load_model

payload = json.load(sys.stdin)
model = load_model(payload["model_id"])
gen_kwargs = {
    "inference_timesteps": int(payload.get("inference_timesteps", 16)),
    "cfg_value": float(payload.get("cfg_value", 2.5)),
    "max_tokens": int(payload.get("max_tokens", 1200)),
}
if payload.get("ref_audio"):
    gen_kwargs["ref_audio"] = payload["ref_audio"]
elif payload.get("instruct"):
    gen_kwargs["instruct"] = payload["instruct"]
for job in payload["jobs"]:
    outs = list(model.generate(text=job["text"], **gen_kwargs))
    chunks = [
        np.array(r.audio, dtype=np.float32).reshape(-1)
        for r in outs
        if r.audio is not None and len(np.array(r.audio).reshape(-1)) > 0
    ]
    if not chunks:
        raise RuntimeError("voxcpm2 model returned empty audio")
    audio = np.concatenate(chunks)
    sr = int(outs[0].sample_rate)
    sf.write(job["out"], audio, sr)
"""
        payload = {
            "model_id": VOXCPM2_MODEL_ID,
            "inference_timesteps": inference_timesteps if inference_timesteps is not None else VOXCPM2_INFERENCE_TIMESTEPS,
            "cfg_value": cfg_value if cfg_value is not None else VOXCPM2_CFG_VALUE,
            "max_tokens": VOXCPM2_MAX_TOKENS,
            "jobs": jobs,
        }
        if ref_audio:
            payload["ref_audio"] = ref_audio
        else:
            payload["instruct"] = VOXCPM2_DEFAULT_INSTRUCT
    else:
        raise ValueError(f"unsupported mlx engine: {engine}")
    _run([py, "-c", script], stdin=json.dumps(payload))


def _voice_trim_filter(tempo: float, *, dsp: str | None = None) -> str:
    """Head/tail-only dead-air trim (zero stop_periods=-1), optional tempo, edge fades, and optional DSP."""
    parts = [HEAD_TAIL_TRIM_FILTER]
    if abs(tempo - 1.0) > 1e-4:
        parts.append(f"atempo={tempo}")
    parts.append("afade=t=in:d=0.010,areverse,afade=t=in:d=0.025,areverse")
    if dsp == "warm_broadcast":
        parts.append(WARM_BROADCAST_EQ_FILTER)
    return ",".join(parts)


def _voice_path(cache: Path, profile: VoiceProfile, tempo: float, text: str) -> Path:
    key_parts = [profile.engine, profile.voice, 150, round(tempo, 4), text]
    if profile.engine == "qwen3":
        key_parts.append(QWEN3_MODEL_ID)
    elif profile.engine == "chatterbox":
        key_parts.append(CHATTERBOX_MODEL_ID)
        if profile.ref_audio:
            key_parts.append(profile.ref_audio)
    elif profile.engine == "voxcpm2":
        key_parts.extend((VOXCPM2_MODEL_ID, HEAD_TAIL_TRIM_FILTER))
        key_parts.append(profile.inference_timesteps or VOXCPM2_INFERENCE_TIMESTEPS)
        key_parts.append(profile.cfg_value if profile.cfg_value is not None else VOXCPM2_CFG_VALUE)
        if profile.dsp:
            key_parts.append(profile.dsp)
        if profile.ref_audio:
            key_parts.append(profile.ref_audio)
    key = hashlib.sha1(json.dumps(key_parts).encode()).hexdigest()
    return cache / f"{key}.wav"


def cached_qwen_seconds(voice: str, tempo: float, text: str, *, normalize: bool = True) -> float | None:
    speaker = QWEN3_DEFAULT_SPEAKER if voice.lower() in _RESERVED_VOICE_TOKENS else voice
    spoken = normalize_for_tts(text) if normalize else text
    path = _voice_path(VOICE_CACHE, VoiceProfile("qwen3", speaker), tempo, spoken)
    try:
        with wave.open(str(path)) as audio:
            return audio.getnframes() / audio.getframerate()
    except (OSError, EOFError, wave.Error):
        return None


def verify_cards_asr(
    cards: list[dict],
    *,
    max_wer: float = DEFAULT_MAX_WER,
    min_numeric_recall: float = DEFAULT_MIN_NUMERIC_RECALL,
    preferred_backend: str | None = None,
    model: str | None = None,
    transcriber=None,
) -> list[ASRGateResult]:
    """Run the local ASR round-trip gate on each voiced card's synthesized WAV."""
    results: list[ASRGateResult] = []
    for card in cards:
        wav_path = card.get("_voice_wav")
        ref_text = card.get("voice")
        if not wav_path or not ref_text:
            continue
        res = run_asr_gate(
            Path(wav_path),
            str(ref_text),
            preferred_backend=preferred_backend,
            model=model,
            max_wer=max_wer,
            min_numeric_recall=min_numeric_recall,
            transcriber=transcriber,
        )
        card["_asr"] = res.to_dict()
        results.append(res)
    return results


def synth_voices(
    cards: list[dict],
    voice_name: str,
    tempo: float,
    engine: str | None,
    work: Path,
    *,
    cache_dir: Path | None = None,
    normalize: bool = True,
    asr_gate: bool = False,
    max_wer: float = DEFAULT_MAX_WER,
    min_numeric_recall: float = DEFAULT_MIN_NUMERIC_RECALL,
    asr_transcriber=None,
    require_voxcpm2: bool = False,
) -> str:
    """Synthesize voice narration for all voiced cards and attach `_voice_wav` / `_voice_seconds`.

    Applies `normalize_for_tts` ONLY to the TTS synthesis payload (`_voice_spoken`)
    so on-screen card text and `card["voice"]` stay untouched.
    """
    voiced = [c for c in cards if c.get("voice")]
    if not voiced:
        return "none"
    if any(c.get("host") or (c.get("type") != "quote_evidence" and c.get("speaker")) for c in voiced):
        from .dialogue import normalize_dialogue_speaker, synthesize_dialogue_turns

        cache = cache_dir or VOICE_CACHE
        turns: list[tuple[str, str]] = []
        alias_map = _discover_voice_pack_aliases()
        raw_default = (voice_name or "").strip().lower()
        fallback_speaker = (
            alias_map[raw_default]
            if raw_default in alias_map and alias_map[raw_default] in VOXCPM2_VOICE_PACK_NAMES
            else DEFAULT_VOICE
        )
        for card in voiced:
            raw_sp = card.get("host") or (None if card.get("type") == "quote_evidence" else card.get("speaker")) or fallback_speaker
            sp = normalize_dialogue_speaker(str(raw_sp))
            card["host"] = sp
            turns.append((sp, str(card["voice"])))
        entries = synthesize_dialogue_turns(
            turns,
            work,
            tempo=tempo,
            cache_dir=cache,
            normalize_text=normalize,
        )
        for card, entry in zip(voiced, entries):
            card["_voice_spoken"] = entry["spoken"]
            card["_voice_wav"] = str(entry["wav"])
            card["_voice_seconds"] = entry["seconds"]
            card["_voice_speaker"] = entry["speaker"]
        if asr_gate or os.environ.get("BEAT_ASR_GATE") == "1":
            verify_cards_asr(
                voiced,
                max_wer=max_wer,
                min_numeric_recall=min_numeric_recall,
                transcriber=asr_transcriber,
            )
        speakers = list(dict.fromkeys(e["speaker"] for e in entries))
        return f"voxcpm2:{'+'.join(speakers)}"
    profile = resolve_voice_profile(voice_name=voice_name, engine=engine)
    if require_voxcpm2 and (profile.engine != "voxcpm2" or tempo != 1):
        raise ValueError("native VoxCPM2-8bit needs the local MLX Audio environment")
    cache = cache_dir or VOICE_CACHE
    cache.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)
    todo: dict[Path, tuple[Path, str]] = {}
    for card in voiced:
        raw_text = str(card["voice"])
        spoken_text = normalize_for_tts(raw_text) if normalize else raw_text
        card["_voice_spoken"] = spoken_text
        wav = _voice_path(cache, profile, tempo, spoken_text)
        key = wav.stem
        card["_voice_wav"] = str(wav)
        if not wav.exists():
            ext = "aiff" if profile.engine == "say" else "wav"
            todo.setdefault(wav, (work / f"raw_{key}.{ext}", spoken_text))
    if todo:
        if profile.engine in ("qwen3", "chatterbox", "voxcpm2"):
            jobs = [{"text": spoken, "out": str(raw)} for raw, spoken in todo.values()]
            batch_kwargs: dict = {"ref_audio": profile.ref_audio}
            if profile.engine == "voxcpm2":
                batch_kwargs["inference_timesteps"] = profile.inference_timesteps or VOXCPM2_INFERENCE_TIMESTEPS
                batch_kwargs["cfg_value"] = profile.cfg_value if profile.cfg_value is not None else VOXCPM2_CFG_VALUE
            _mlx_synth_batch(jobs, profile.engine, profile.voice, **batch_kwargs)
        elif profile.engine == "kokoro":
            jobs = [{"text": spoken, "out": str(raw), "voice": profile.voice} for raw, spoken in todo.values()]
            _run([EXPLAINER_CARDS_HOME / ".venv/bin/python", EXPLAINER_CARDS_HOME / "kokoro_tts.py"], stdin=json.dumps(jobs))
        else:
            for raw, spoken in todo.values():
                _run(["say", "-v", profile.voice, "-r", "150", "-o", raw, spoken])
        trim_filter = _voice_trim_filter(tempo, dsp=profile.dsp)
        for wav, (raw, _) in todo.items():
            with tempfile.TemporaryDirectory(dir=cache, prefix=f".{wav.stem}-") as staging:
                pending = Path(staging) / wav.name
                _run(["ffmpeg", "-v", "error", "-y", "-i", raw, "-af", trim_filter,
                      "-ar", SR, "-ac", "1", pending])
                pending.replace(wav)
    for card in voiced:
        try:
            with wave.open(card["_voice_wav"]) as clip:
                card["_voice_seconds"] = clip.getnframes() / clip.getframerate()
            if not card["_voice_seconds"]:
                raise ValueError("empty narration")
        except (EOFError, OSError, ValueError, wave.Error) as error:
            raise ValueError(f"beat {card.get('id', card.get('title', card['type']))}: invalid narration: {error}") from error
    if asr_gate or os.environ.get("BEAT_ASR_GATE") == "1":
        verify_cards_asr(
            voiced,
            max_wer=max_wer,
            min_numeric_recall=min_numeric_recall,
            transcriber=asr_transcriber,
        )
    return profile.label


def _midi(note: int) -> float:
    return 440.0 * 2 ** ((note - 69) / 12.0)


def _tone(freq: float, seconds: float, decay: float, harmonics=((1, 1.0),), attack: float = 0.002) -> list[float]:
    count = int(seconds * SR)
    ramp = max(1, int(attack * SR))
    return [
        sum(g * math.sin(2 * math.pi * freq * h * i / SR) for h, g in harmonics)
        * math.exp(-decay * i / SR) * min(1.0, i / ramp) * min(1.0, (count - i) / 96)
        for i in range(count)
    ]


def _kick(seconds: float = 0.2, punch: float = 1.0) -> list[float]:
    count = int(seconds * SR)
    out = []
    for i in range(count):
        t = i / SR
        phase = 2 * math.pi * (48 * t + (130 / 30) * (1 - math.exp(-30 * t)))
        out.append(math.sin(phase) * math.exp(-t * 16 / punch) * min(1.0, i / 48) * min(1.0, (count - i) / 200))
    return out


def _noise(seconds: float, decay: float, rng: random.Random, dark: float = 0.0) -> list[float]:
    count = int(seconds * SR)
    out, prev, smooth = [], 0.0, 0.0
    for i in range(count):
        white = rng.uniform(-1, 1)
        smooth += (1 - dark) * (white - smooth)
        sample = smooth if dark else white - prev
        prev = white
        out.append(sample * math.exp(-decay * i / SR) * min(1.0, i / 24) * min(1.0, (count - i) / 96))
    return out


def _write_stereo_wav(path: Path, left: list[float], right: list[float], fade_s: float = 0.05):
    count = len(left)
    fade = int(fade_s * SR)
    peak = max(1e-6, max((abs(v) for v in left), default=0.0), max((abs(v) for v in right), default=0.0))
    scale = min(1.0, 0.92 / peak)
    buf = bytearray(count * 4)
    for i in range(count):
        g = scale * min(1.0, (count - i) / max(1, fade))
        lv = max(-1.0, min(1.0, math.tanh(left[i] * 1.1) * g))
        rv = max(-1.0, min(1.0, math.tanh(right[i] * 1.1) * g))
        struct.pack_into("<hh", buf, i * 4, int(lv * 32767), int(rv * 32767))
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as out:
        out.setnchannels(2)
        out.setsampwidth(2)
        out.setframerate(SR)
        out.writeframes(bytes(buf))


def generate_m1_pulse(out_wav: Path, total_seconds: float, timeline: list[dict] | None = None, fps: int = 60) -> Path:
    """M1: fast-explainer procedural pulse (150 BPM, pure Python stdlib)."""
    rng = random.Random(24)
    count = int(round(total_seconds * SR))
    left, right = [0.0] * count, [0.0] * count

    def put(sound: list[float], at: float, gain: float = 1.0, pan: float = 0.0):
        start = int(round(at * SR))
        gl, gr = gain * math.sqrt(0.5 * (1 - pan)), gain * math.sqrt(0.5 * (1 + pan))
        for i, val in enumerate(sound[: max(0, count - start)]):
            left[start + i] += val * gl
            right[start + i] += val * gr

    thump = _kick()
    hat = _noise(0.03, 150, rng)
    clap = _noise(0.08, 52, rng, dark=0.55)
    bass_line = [45, 45, 48, 43, 50, 45, 52, 47]
    step = 0.2
    for idx in range(int(total_seconds / step)):
        at = idx * step
        put(hat, at, 0.14, pan=0.22 if idx % 2 else -0.22)
        if idx % 4 == 2:
            put(clap, at, 0.28)
        if idx % 2 == 0 and not timeline:
            put(thump, at, 0.72)

    if timeline:
        for n, e in enumerate(timeline):
            at = e["start"] / fps
            put(thump, at, 0.90)
            put(_tone(_midi(bass_line[n % len(bass_line)]), 0.18, 9.0, ((1, 1.0), (2, 0.3)), 0.004), at, 0.48)
            for cue in e.get("cues", ()):
                when = at + cue[0]
                if cue[1] == "land":
                    put(_tone(_midi(84), 0.24, 12.0, ((1, 1.0), (2, 0.35))), when, 0.28)
                elif cue[1] == "tick":
                    put(_tone(_midi(78), 0.05, 70.0, ((1, 1.0), (2.2, 0.35)), 0.001), when, 0.24)
                elif cue[1] == "boom":
                    put(_kick(0.36, 2.0), when, 0.65)
                elif cue[1] == "stamp":
                    put(_tone(_midi(76 + 2 * (cue[2] % 5)), 0.16, 16.0), when, 0.28)
                    put(thump, when, 0.50)
                elif cue[1] == "chord":
                    for note in (57, 64, 69, 76):
                        put(_tone(_midi(note), min(0.55, max(0.15, total_seconds - when)), 5.0), when, 0.18)
    else:
        for n in range(max(1, int(total_seconds / 1.4))):
            at = n * 1.4
            put(thump, at, 0.85)
            put(_tone(_midi(bass_line[n % len(bass_line)]), 0.18, 9.0, ((1, 1.0), (2, 0.3)), 0.004), at, 0.50)
            for k in range(3):
                put(_tone(_midi(69 + 2 * ((n + k) % 5)), 0.16, 18.0, ((1, 1.0), (2, 0.3))), at + 0.2 * k, 0.24, -0.3 + 0.3 * k)

    put(_tone(_midi(81), 0.14, 14.0), max(0.0, total_seconds - 0.16), 0.35)
    _write_stereo_wav(out_wav, left, right, fade_s=0.05)
    return out_wav


def generate_m2_felt_piano(out_wav: Path, total_seconds: float, timeline: list[dict] | None = None, fps: int = 60) -> Path:
    """M2: handstand sound.py felt piano + warm pad (Dmaj9 / Bm9, pure Python stdlib)."""
    count = int(round(total_seconds * SR))
    left, right = [0.0] * count, [0.0] * count

    def put_hp(time_s: float, samples: list[float], pan: float):
        start = int(round(time_s * SR))
        gl = math.sqrt(max(0.0, 1.0 - pan))
        gr = math.sqrt(max(0.0, 1.0 + pan))
        for i, v in enumerate(samples[: max(0, count - start)]):
            left[start + i] += v * gl
            right[start + i] += v * gr

    def hp_tone(time_s: float, key: int, dur: float, amp: float, pan: float, kind: str):
        n = min(int(round(dur * SR)), max(0, count - int(round(time_s * SR))))
        if n <= 0:
            return
        w = 2.0 * math.pi * _midi(key) / SR
        samples = [0.0] * n
        for i in range(n):
            t = i / SR
            rel = min(1.0, max(0.0, (dur - t) / 0.16))
            if kind == "felt":
                a = (
                    math.sin(w * i)
                    + 0.34 * math.sin(2.002 * w * i) * math.exp(-3.0 * t)
                    + 0.15 * math.sin(3.013 * w * i) * math.exp(-6.0 * t)
                    + 0.07 * math.sin(5.13 * w * i) * math.exp(-17.0 * t)
                ) * (1.0 - math.exp(-115.0 * t)) * math.exp(-2.85 * t)
            elif kind == "root":
                a = (math.sin(w * i) + 0.22 * math.sin(2.0 * w * i) + 0.09 * math.sin(3.0 * w * i)) * (1.0 - math.exp(-20.0 * t)) * math.exp(-2.65 * t)
            else:
                a = (math.sin(w * i) + 0.51 * math.sin(1.002 * w * i + 0.2) + 0.13 * math.sin(2.0 * w * i)) * (math.sin(math.pi * t / max(0.01, dur)) ** 1.65)
            samples[i] = a * rel * amp
        put_hp(time_s, samples, pan)
        if kind == "felt":
            put_hp(time_s + 0.38, [v * 0.18 for v in samples], -pan)
            put_hp(time_s + 0.76, [v * 0.07 for v in samples], pan)

    chords = ([38, 54, 57, 61, 64], [35, 54, 57, 62, 66])
    bar_s = 2.5
    bars = max(1, math.ceil(total_seconds / bar_s))
    for bar in range(bars):
        tb = bar * bar_s
        root, *notes = chords[bar % len(chords)]
        for i, key in enumerate(notes):
            hp_tone(tb + 0.065 * i, key, 3.2, 0.055, (i - 1.5) * 0.44, "pad")
        hp_tone(tb, root + 12, 2.0, 0.42, 0.01, "root")
        hp_tone(tb + 1.25, root + 12, 1.4, 0.22, 0.01, "root")
        for i, (q, p) in enumerate([(0, 1), (1.0, 2), (2.0, 3), (2.5, 2)]):
            hp_tone(tb + q * 0.625, notes[p] + (12 if bar % 2 == 0 and i == 2 else 0), 2.1, 0.15, ((-1) ** i) * 0.35, "felt")

    put_hp(max(0.0, total_seconds - 0.18), _tone(_midi(74), 0.16, 12.0), 0.0)
    _write_stereo_wav(out_wav, left, right, fade_s=0.18)
    return out_wav


def generate_foley(out_wav: Path, total_seconds: float, timeline: list[dict], fps: int = 60) -> bool:
    """Quiet clicks and keystrokes for product demo cues. Returns False when the deck has none."""
    cues = [(e["start"] / fps + when, kind) for e in timeline for when, kind, *_ in e.get("cues", ()) if kind in ("click", "key")]
    if not cues:
        return False
    rng = random.Random(24)
    count = round(total_seconds * SR)
    track = [0.0] * count
    click = [a + b for a, b in zip(_tone(1650, 0.03, 190, ((1, 0.5), (2.7, 0.25)), 0.0004), _noise(0.03, 260, rng, dark=0.3))]
    keys = [[0.6 * a + b for a, b in zip(_tone(pitch, 0.035, 130, ((1, 0.35), (2.3, 0.2)), 0.0006), _noise(0.035, 190, rng, dark=0.6))]
            for pitch in (420, 465, 390, 505, 440)]
    for n, (at, kind) in enumerate(cues):
        sound, gain = (click, 0.55) if kind == "click" else (keys[n * 3 % len(keys)], 0.17 + 0.05 * (n % 3))
        start = round(at * SR)
        for i, value in enumerate(sound[:max(0, count - start)]):
            track[start + i] += value * gain
    _write_stereo_wav(out_wav, track, track, fade_s=0.01)
    return True


def generate_m3_xspace(out_wav: Path, total_seconds: float, bpm: int = 124) -> Path:
    """M3: x-space Bun/JS DSP + Schroeder room reverb."""
    bun = bun_path()
    if not bun:
        raise RuntimeError("bun is required for M3 x-space music bed")
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    _run([bun, M3_SCRIPT, out_wav, f"{total_seconds:.3f}", str(bpm)])
    return out_wav


def generate_music_bed(
    preset: str,
    out_wav: Path,
    total_seconds: float,
    timeline: list[dict] | None = None,
    fps: int = 60,
) -> MusicProfile:
    """Generate the requested music bed WAV with graceful fallback (M3 -> M1)."""
    profile = resolve_music_profile(preset)
    if profile.preset == "none":
        return profile
    if profile.preset == "m3":
        generate_m3_xspace(out_wav, total_seconds)
    elif profile.preset == "m2":
        generate_m2_felt_piano(out_wav, total_seconds, timeline=timeline, fps=fps)
    else:
        generate_m1_pulse(out_wav, total_seconds, timeline=timeline, fps=fps)
    return profile


def loudness(path: Path) -> tuple[float, float]:
    res = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-map", "0:a", "-af", "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    summary = res.stderr.split("Summary:")[-1]
    lufs = float(re.search(r"I:\s+(-?[\d.]+) LUFS", summary).group(1))
    peak = float(re.search(r"Peak:\s+(-?[\d.]+|-inf) dBFS", summary).group(1))
    return lufs, peak


def normalize(source: Path, out: Path, target_lufs: float = -14.0):
    gain = 0.0
    for _ in range(5):
        _run([
            "ffmpeg", "-v", "error", "-y", "-i", source, "-af",
            f"volume={gain:.2f}dB,alimiter=limit=0.80:level=false:attack=2:release=40",
            "-ar", SR, out,
        ])
        measured, _ = loudness(out)
        if abs(measured - target_lufs) < 0.08:
            break
        gain += target_lufs - measured


def ducking_filter_graph(*, threshold: float = 0.025, ratio: float = 6.0, attack_ms: int = 15, release_ms: int = 220) -> str:
    """ffmpeg filter_complex that sidechain-ducks input [1:a] (music) under [0:a] (voice)."""
    return (
        "[0:a]asplit=2[vo][sc];"
        f"[1:a][sc]sidechaincompress=threshold={threshold}:ratio={ratio:g}:"
        f"attack={attack_ms}:release={release_ms}:makeup=1[bed_duck];"
        "[vo][bed_duck]amix=inputs=2:normalize=0[m]"
    )


def build_soundtrack(
    timeline: list[dict],
    total_frames: int,
    work: Path,
    *,
    fps: int = 60,
    music: str | None = None,
    target_lufs: float = -14.0,
) -> tuple[Path, str]:
    """Build voice + ducked music bed soundtrack mastered to target_lufs (-14.0 LUFS)."""
    total = total_frames / fps
    music_profile = resolve_music_profile(music)
    raw = work / "bed_raw.wav"
    bed = work / "bed.wav"
    clips = [e for e in timeline if e["card"].get("_voice_wav")]

    if music_profile.preset != "none":
        music_profile = generate_music_bed(music_profile.preset, raw, total, timeline=timeline, fps=fps)

    if not clips:
        if music_profile.preset == "none":
            _run([
                "ffmpeg", "-v", "error", "-y",
                "-f", "lavfi", "-i", f"anullsrc=r={SR}:cl=stereo",
                "-t", f"{total:.3f}", bed,
            ])
        else:
            normalize(raw, bed, target_lufs)
        return bed, music_profile.label

    said_raw = work / "voice_raw.wav"
    said = work / "voice.wav"
    inputs, graph = [], []
    for k, e in enumerate(clips):
        inputs += ["-i", e["card"]["_voice_wav"]]
        delay_ms = round(e["start"] / fps * 1000)
        graph.append(f"[{k}:a]adelay={delay_ms}:all=1[a{k}]")
    labels = "".join(f"[a{k}]" for k in range(len(clips)))
    graph.append(f"{labels}amix=inputs={len(clips)}:normalize=0,apad=whole_dur={total},pan=stereo|c0=c0|c1=c0[v]")
    _run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(graph), "-map", "[v]", "-t", total, "-ar", SR, said_raw])
    normalize(said_raw, said, target_lufs)
    foley = work / "foley.wav"
    if generate_foley(foley, total, timeline, fps):
        dry = work / "voice_dry.wav"
        said.rename(dry)
        _run(["ffmpeg", "-v", "error", "-y", "-i", dry, "-i", foley, "-filter_complex", "[0:a][1:a]amix=inputs=2:normalize=0[m]",
              "-map", "[m]", "-ar", SR, said_raw])
        normalize(said_raw, said, target_lufs)

    if music_profile.preset == "none":
        shutil.copy2(said, bed)
        return bed, music_profile.label

    bed_pre = work / "bed_pre.wav"
    mixed = work / "mix_raw.wav"
    normalize(raw, bed_pre, -21.0)
    _run([
        "ffmpeg", "-v", "error", "-y",
        "-i", said, "-i", bed_pre,
        "-filter_complex", ducking_filter_graph(),
        "-map", "[m]", "-ar", SR, mixed,
    ])
    normalize(mixed, bed, target_lufs)
    return bed, music_profile.label
