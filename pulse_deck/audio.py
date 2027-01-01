"""Local voice synthesis and single-track narration mastering."""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import tempfile
import urllib.error
import urllib.request
import wave
from collections.abc import Mapping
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
VOICE_CACHE = Path(os.environ.get("PULSE_VOICE_CACHE", Path.home() / ".cache/fast-explainer/voice"))
MLX_AUDIO_PYTHON = Path.home() / ".venvs/mlx-audio/bin/python"
EXPLAINER_CARDS_HOME = Path.home() / "dev/explainer-cards"
VOICE_PACK_HOME = Path.home() / "dev/voice-pack"

DEFAULT_VOICE = "studio-narrator"
INTERNAL_TEMPO = 1.5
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

CHATTERBOX_MODEL_ID = "mlx-community/chatterbox-turbo-4bit"
VOXCPM2_MODEL_ID = "mlx-community/VoxCPM2-8bit"
GROK_TTS_URL = "https://api.grok.com/v1/tts"
GROK_DEFAULT_VOICE = "eve"
GROK_DEFAULT_LANGUAGE = "en"
GROK_VOICES = ("ara", "eve", "leo", "rex", "sal")
_GROK_VOICE_ID_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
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
) -> tuple[str, int | None, float | None]:
    """Return (engine, inference_timesteps, cfg_value) for a voice-pack entry."""
    root = pack_home or VOICE_PACK_HOME
    manifest = root / "manifest.json"
    raw_engine = ""
    steps: int | None = None
    cfg: float | None = None
    if manifest.is_file():
        try:
            data = json.loads(manifest.read_text())
            entry = (data.get("voices") or {}).get(canonical) or {}
            raw_engine = str(entry.get("engine") or "").strip().lower()
            if entry.get("inference_timesteps") is not None:
                steps = int(entry["inference_timesteps"])
            if entry.get("cfg_value") is not None:
                cfg = float(entry["cfg_value"])
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            pass
    if raw_engine in ("voxcpm2", "voxcpm2-8bit") or (
        not raw_engine and canonical in VOXCPM2_VOICE_PACK_NAMES
    ):
        return (
            "voxcpm2",
            steps or VOXCPM2_INFERENCE_TIMESTEPS,
            cfg if cfg is not None else VOXCPM2_CFG_VALUE,
        )
    if raw_engine in ("chatterbox", "chatterbox-turbo-4bit"):
        return "chatterbox", None, None
    return "chatterbox", None, None


RETIRED_VOICES = frozenset({"qwen3", "qwen", "qwen3-tts", "v3"})
VOICE_MIGRATION = "Qwen TTS was removed. Use studio-narrator (VoxCPM2), ainthony (Chatterbox) or Kokoro."

VOICE_CHOICES = tuple(
    dict.fromkeys((
        *VOICE_ROTATION,
        "studio", "voice8", "voxcpm2",
        "ainthony", "chatterbox", "kokoro", "say", "v4", "v2", "v1",
        "grok", *(f"grok:{name}" for name in GROK_VOICES),
        "daimon", "damon", "herzog", "herzogpt", "herzog307",
        *sorted(_discover_voice_pack_aliases().keys() - RETIRED_VOICES),
    ))
)

_ENGINE_ALIASES = {
    "voxcpm2": "voxcpm2",
    "voxcpm2-8bit": "voxcpm2",
    "v4": "chatterbox",
    "chatterbox": "chatterbox",
    "v2": "kokoro",
    "v1": "kokoro",
    "kokoro": "kokoro",
    "grok": "grok",
    "say": "say",
}


def is_grok_voice(name: str | None) -> bool:
    raw = (name or "").strip().lower()
    return raw == "grok" or raw.startswith("grok:")


def parse_grok_voice(name: str | None) -> str:
    raw = (name or "").strip()
    lower = raw.lower()
    if not lower or lower == "grok":
        return GROK_DEFAULT_VOICE
    if not lower.startswith("grok:"):
        raise ValueError(f"expected grok:<voice>, got {name!r}")
    voice_id = raw.split(":", 1)[1].strip()
    if not voice_id or not _GROK_VOICE_ID_RE.fullmatch(voice_id):
        raise ValueError(
            f"invalid grok voice {voice_id!r}; expected one of {', '.join(GROK_VOICES)} or a valid voice ID"
        )
    return voice_id.lower() if voice_id.lower() in GROK_VOICES else voice_id


def grok_api_key_source(env: Mapping[str, str] | None = None) -> str | None:
    """Return the env var name supplying an xAI/Grok key without exposing its value."""
    source = os.environ if env is None else env
    for key_name in ("XAI_API_KEY", "GROK_API_KEY"):
        if (source.get(key_name) or "").strip():
            return key_name
    return None


def groq_key_warning(env: Mapping[str, str] | None = None) -> str | None:
    """Warn when GROQ_API_KEY is set without an xAI key (Groq != xAI/Grok)."""
    source = os.environ if env is None else env
    if grok_api_key_source(source) is None and (source.get("GROQ_API_KEY") or "").strip():
        return (
            "GROQ_API_KEY is set, which is for Groq (not xAI/Grok). "
            "Set XAI_API_KEY or GROK_API_KEY for grok:<voice> TTS."
        )
    return None


def _resolve_grok_api_key(env: Mapping[str, str] | None = None) -> tuple[str, str]:
    source = os.environ if env is None else env
    key_name = grok_api_key_source(source)
    if key_name is None:
        hint = groq_key_warning(source)
        detail = f" {hint}" if hint else " Export XAI_API_KEY (or GROK_API_KEY) to use grok:<voice> speech."
        raise ValueError(f"missing XAI_API_KEY/GROK_API_KEY for xAI speech.{detail}")
    return key_name, source[key_name].strip()


def build_grok_tts_request(
    text: str,
    voice_id: str = GROK_DEFAULT_VOICE,
    *,
    language: str = GROK_DEFAULT_LANGUAGE,
) -> tuple[str, dict[str, str]]:
    """Build the verified xAI TTS request per docs.grok.com quickstart (no guessed model field)."""
    resolved_voice = parse_grok_voice(voice_id if is_grok_voice(voice_id) else f"grok:{voice_id}")
    return GROK_TTS_URL, {
        "text": text,
        "voice_id": resolved_voice,
        "language": language,
    }


def _sanitize_error_text(text: str, secret: str) -> str:
    cleaned = text.replace(secret, "[REDACTED]") if secret else text
    return cleaned.strip()[:300]


def synthesize_grok_tts(
    text: str,
    voice_id: str,
    out_path: Path,
    *,
    language: str = GROK_DEFAULT_LANGUAGE,
    opener=None,
    env: Mapping[str, str] | None = None,
    timeout: float = 60.0,
) -> Path:
    """Synthesize binary MP3 speech via POST https://api.grok.com/v1/tts without leaking secrets."""
    key_name, api_key = _resolve_grok_api_key(env)
    url, payload = build_grok_tts_request(text, voice_id, language=language)
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "audio/mpeg, application/octet-stream",
        },
        method="POST",
    )
    open_fn = opener or urllib.request.urlopen
    try:
        with open_fn(req, timeout=timeout) as resp:
            audio = resp.read()
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            raw = exc.read()
            body = _sanitize_error_text(raw.decode("utf-8", errors="replace"), api_key)
        except Exception:
            body = ""
        suffix = f": {body}" if body else ""
        raise RuntimeError(f"xAI TTS HTTP {exc.code} (using {key_name}){suffix}") from None
    except urllib.error.URLError as exc:
        reason = _sanitize_error_text(str(exc.reason), api_key)
        raise RuntimeError(f"xAI TTS request failed (using {key_name}): {reason}") from None
    if not audio:
        raise RuntimeError(f"xAI TTS returned empty audio (voice={payload['voice_id']})")
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=out_path.parent, prefix=f".{out_path.stem}-", suffix=out_path.suffix, delete=False
        ) as tmp:
            tmp_path = Path(tmp.name)
            tmp.write(audio)
        os.replace(tmp_path, out_path)
        tmp_path = None
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)
    return out_path

def check_voice_request(*names: str | None) -> None:
    if any((name or "").strip().lower() in RETIRED_VOICES for name in names):
        raise ValueError(VOICE_MIGRATION)


@dataclass(frozen=True)
class VoiceProfile:
    engine: str
    voice: str
    fallback_from: str | None = None
    ref_audio: str | None = None
    inference_timesteps: int | None = None
    cfg_value: float | None = None

    @property
    def label(self) -> str:
        base = f"{self.engine}:{self.voice}"
        return f"{base}(fallback:{self.fallback_from})" if self.fallback_from else base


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
    """
    check_voice_request(voice_name, engine)
    mlx_available = mlx_audio_ready() if mlx_ok is None else mlx_ok
    kokoro_available = kokoro_ready() if kokoro_ok is None else kokoro_ok
    pack_home = voice_pack_home or VOICE_PACK_HOME
    pack_aliases = _discover_voice_pack_aliases(pack_home)

    raw_engine = (engine or "").strip().lower()
    raw_voice = (voice_name or "").strip()
    raw_voice_l = raw_voice.lower()

    if is_grok_voice(engine) or (not raw_engine and is_grok_voice(voice_name)):
        selected = engine if is_grok_voice(engine) else voice_name
        return VoiceProfile(engine="grok", voice=parse_grok_voice(selected))

    if raw_engine not in _ENGINE_ALIASES:
        pack_voice = pack_aliases.get(raw_engine) or pack_aliases.get(raw_voice_l)
        if pack_voice and (raw_engine in pack_aliases or (not raw_engine and raw_voice_l in pack_aliases)):
            ref_path = voice_pack_ref_path(pack_voice, pack_home)
            if not mlx_available or ref_path is None or not ref_path.is_file():
                return _fallback_to_kokoro_or_say(pack_voice, kokoro_ok=kokoro_available)
            pack_engine, pack_steps, pack_cfg = _voice_pack_meta(pack_voice, pack_home)
            return VoiceProfile(
                engine=pack_engine,
                voice=pack_voice,
                ref_audio=str(ref_path),
                inference_timesteps=pack_steps,
                cfg_value=pack_cfg,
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
            def_engine, def_steps, def_cfg = _voice_pack_meta(DEFAULT_VOICE, pack_home)
            return VoiceProfile(
                engine=def_engine,
                voice=DEFAULT_VOICE,
                ref_audio=str(ref_path),
                inference_timesteps=def_steps,
                cfg_value=def_cfg,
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
            _, target_steps, target_cfg = _voice_pack_meta(target, pack_home)
            return VoiceProfile(
                engine="voxcpm2",
                voice=target,
                ref_audio=str(ref_path),
                inference_timesteps=target_steps or VOXCPM2_INFERENCE_TIMESTEPS,
                cfg_value=target_cfg if target_cfg is not None else VOXCPM2_CFG_VALUE,
            )
        if raw_voice_l in pack_aliases and target != DEFAULT_VOICE:
            return _fallback_to_kokoro_or_say(target, kokoro_ok=kokoro_available)
        return VoiceProfile(
            engine="voxcpm2",
            voice="default",
            inference_timesteps=VOXCPM2_INFERENCE_TIMESTEPS,
            cfg_value=VOXCPM2_CFG_VALUE,
        )

    if canonical == "chatterbox":
        if not mlx_available:
            return _fallback_to_kokoro_or_say("chatterbox", kokoro_ok=kokoro_available)
        return VoiceProfile(engine="chatterbox", voice="default")

    if canonical == "grok":
        return VoiceProfile(engine="grok", voice=parse_grok_voice(raw_voice if is_grok_voice(raw_voice) else None))

    if canonical == "kokoro":
        if not kokoro_available:
            return VoiceProfile(engine="say", voice="Samantha", fallback_from="kokoro")
        if raw_engine == "v2" or raw_voice_l == "v2":
            speaker = "am_michael"
        elif raw_engine == "v1" or raw_voice_l == "v1":
            speaker = "af_heart"
        elif raw_voice and raw_voice_l not in ("kokoro", "chatterbox", "v4", "say"):
            speaker = raw_voice
        else:
            speaker = "am_michael"
        return VoiceProfile(engine="kokoro", voice=speaker)

    return VoiceProfile(engine="say", voice="Samantha")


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
    if engine == "chatterbox":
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


def _voice_trim_filter(tempo: float) -> str:
    """Head/tail-only dead-air trim (zero stop_periods=-1), optional tempo, and edge fades."""
    parts = [HEAD_TAIL_TRIM_FILTER]
    if abs(tempo - 1.0) > 1e-4:
        parts.append(f"atempo={tempo}")
    parts.append("afade=t=in:d=0.010,areverse,afade=t=in:d=0.025,areverse")
    return ",".join(parts)


def _voice_path(cache: Path, profile: VoiceProfile, tempo: float, text: str) -> Path:
    key_parts = [profile.engine, profile.voice, 150, round(tempo, 4), text]
    if profile.engine == "chatterbox":
        key_parts.append(CHATTERBOX_MODEL_ID)
        if profile.ref_audio:
            key_parts.append(profile.ref_audio)
    elif profile.engine == "voxcpm2":
        key_parts.extend((VOXCPM2_MODEL_ID, HEAD_TAIL_TRIM_FILTER))
        key_parts.append(profile.inference_timesteps or VOXCPM2_INFERENCE_TIMESTEPS)
        key_parts.append(profile.cfg_value if profile.cfg_value is not None else VOXCPM2_CFG_VALUE)
        if profile.ref_audio:
            key_parts.append(profile.ref_audio)
    elif profile.engine == "grok":
        key_parts.extend((GROK_TTS_URL, GROK_DEFAULT_LANGUAGE, HEAD_TAIL_TRIM_FILTER))
    key = hashlib.sha1(json.dumps(key_parts).encode()).hexdigest()
    return cache / f"{key}.wav"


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
    check_voice_request(voice_name, engine)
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
        if asr_gate or os.environ.get("PULSE_ASR_GATE") == "1":
            verify_cards_asr(
                voiced,
                max_wer=max_wer,
                min_numeric_recall=min_numeric_recall,
                transcriber=asr_transcriber,
            )
        speakers = list(dict.fromkeys(e["speaker"] for e in entries))
        return f"voxcpm2:{'+'.join(speakers)}"
    profile = resolve_voice_profile(voice_name=voice_name, engine=engine)
    if require_voxcpm2 and profile.engine != "voxcpm2":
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
            ext = "aiff" if profile.engine == "say" else "mp3" if profile.engine == "grok" else "wav"
            todo.setdefault(wav, (work / f"raw_{key}.{ext}", spoken_text))
    if todo:
        if profile.engine in ("chatterbox", "voxcpm2"):
            jobs = [{"text": spoken, "out": str(raw)} for raw, spoken in todo.values()]
            batch_kwargs: dict = {"ref_audio": profile.ref_audio}
            if profile.engine == "voxcpm2":
                batch_kwargs["inference_timesteps"] = profile.inference_timesteps or VOXCPM2_INFERENCE_TIMESTEPS
                batch_kwargs["cfg_value"] = profile.cfg_value if profile.cfg_value is not None else VOXCPM2_CFG_VALUE
            _mlx_synth_batch(jobs, profile.engine, profile.voice, **batch_kwargs)
        elif profile.engine == "grok":
            for raw, spoken in todo.values():
                synthesize_grok_tts(spoken, profile.voice, raw)
        elif profile.engine == "kokoro":
            jobs = [{"text": spoken, "out": str(raw), "voice": profile.voice} for raw, spoken in todo.values()]
            _run([EXPLAINER_CARDS_HOME / ".venv/bin/python", EXPLAINER_CARDS_HOME / "kokoro_tts.py"], stdin=json.dumps(jobs))
        else:
            for raw, spoken in todo.values():
                _run(["say", "-v", profile.voice, "-r", "150", "-o", raw, spoken])
        trim_filter = _voice_trim_filter(tempo)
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
    if asr_gate or os.environ.get("PULSE_ASR_GATE") == "1":
        verify_cards_asr(
            voiced,
            max_wer=max_wer,
            min_numeric_recall=min_numeric_recall,
            transcriber=asr_transcriber,
        )
    return profile.label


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
            f"volume={gain:.2f}dB,alimiter=limit=0.80:level=false:attack=2:release=40:latency=1",
            "-ar", SR, out,
        ])
        measured, _ = loudness(out)
        if abs(measured - target_lufs) < 0.08:
            break
        gain += target_lufs - measured



def master_narration(timeline: list[dict], total_frames: int, work: Path, *, fps: int = 60,
                     target_lufs: float = -14.0) -> Path:
    """Place each mono take exactly on its frame. Never overlap or truncate speech."""
    raw, out = work / "takes.wav", work / "narration.wav"
    length = round(total_frames * SR / fps)
    cursor = 0
    with wave.open(str(raw), "wb") as dest:
        dest.setparams((1, 2, SR, 0, "NONE", ""))
        for entry in timeline:
            path = entry["card"].get("_voice_wav")
            if not path:
                continue
            start = round(entry["start"] * SR / fps)
            with wave.open(str(path)) as take:
                if take.getparams()[:3] != (1, 2, SR):
                    raise ValueError(f"expected mono 48 kHz PCM16 narration: {path}")
                if start < cursor or start + take.getnframes() > length:
                    raise ValueError("narration exceeds its slot. Shorten the voice line.")
                dest.writeframesraw(bytes(2 * (start - cursor)))
                dest.writeframesraw(take.readframes(take.getnframes()))
                cursor = start + take.getnframes()
        dest.writeframesraw(bytes(2 * (length - cursor)))
    if cursor:
        normalize(raw, out, target_lufs)
    else:
        raw.replace(out)
    return out
