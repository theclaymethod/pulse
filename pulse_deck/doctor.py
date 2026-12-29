"""Environment health check for Pulse (`pulse doctor`). Never prints secret values."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from pathlib import Path

from .asr_gate import detect_asr_backend
from .audio import (
    DEFAULT_VOICE,
    GROK_TTS_URL,
    MLX_AUDIO_PYTHON,
    VOICE_PACK_HOME,
    VOXCPM2_MODEL_ID,
    grok_api_key_source,
    groq_key_warning,
    voice_pack_ref_path,
)
from .dataviz import CHROME_CANDIDATES

BLOODSHOT_TARGET_VERSION = "0.1.1-dev.c069a6e"
BLOODSHOT_COMPAT_PREFIX = "0.1.1"
_HF_HUB_DIR = Path.home() / ".cache/huggingface/hub"


@dataclass(frozen=True)
class DoctorCheck:
    name: str
    ok: bool
    required: bool
    detail: str
    fix: str = ""


def _run_version(cmd: list[str]) -> str | None:
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    if res.returncode != 0:
        return None
    text = (res.stdout or res.stderr).strip()
    return text.splitlines()[0].strip() if text else None


def _version_tuple(raw: str | None) -> tuple[int, ...] | None:
    if not raw:
        return None
    m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", raw)
    if not m:
        return None
    return tuple(int(p) for p in m.groups() if p is not None)


def _check_python_uv() -> DoctorCheck:
    py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    py_ok = sys.version_info >= (3, 11)
    uv_bin = shutil.which("uv")
    uv_ver = _run_version([uv_bin, "--version"]) if uv_bin else None
    uv_ok = bool(uv_bin and uv_ver)
    if py_ok and uv_ok:
        return DoctorCheck("python/uv", True, True, f"Python {py_ver} (>=3.11), {uv_ver}")
    missing = []
    fixes = []
    if not py_ok:
        missing.append(f"Python {py_ver} (<3.11)")
        fixes.append("uv python install 3.12" if sys.platform.startswith("linux") else "brew install python@3.12")
    if not uv_ok:
        missing.append("uv not found")
        fixes.append("curl -LsSf https://astral.sh/uv/install.sh | sh")
    return DoctorCheck("python/uv", False, True, "; ".join(missing), " && ".join(fixes))


def _check_ffmpeg() -> DoctorCheck:
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        missing = "ffmpeg" if not ffmpeg else "ffprobe"
        return DoctorCheck(
            "ffmpeg",
            False,
            True,
            f"{missing} not found on PATH",
            "sudo apt install ffmpeg" if sys.platform.startswith("linux") else "brew install ffmpeg",
        )
    ver = _run_version([ffmpeg, "-version"]) or "ffmpeg ok"
    return DoctorCheck("ffmpeg", True, True, f"{ver} (ffprobe ok)")


def _check_chromium() -> DoctorCheck:
    found = next((c for c in CHROME_CANDIDATES if Path(c).exists() or shutil.which(c)), None)
    if found:
        return DoctorCheck("chromium", True, True, found)
    return DoctorCheck(
        "chromium",
        False,
        True,
        "Google Chrome or Chromium not found",
        "sudo apt install chromium" if sys.platform.startswith("linux") else "brew install --cask google-chrome",
    )


def _check_bloodshot() -> DoctorCheck:
    binary = shutil.which("bloodshot")
    if not binary:
        return DoctorCheck(
            "bloodshot",
            False,
            True,
            f"bloodshot not found (expected {BLOODSHOT_TARGET_VERSION} or compatible {BLOODSHOT_COMPAT_PREFIX}.x)",
            f"Install Bloodshot {BLOODSHOT_TARGET_VERSION} (or compatible {BLOODSHOT_COMPAT_PREFIX}.x) onto PATH (e.g. ~/.local/bin/bloodshot)",
        )
    ver = _run_version([binary, "--version"]) or ""
    exact = BLOODSHOT_TARGET_VERSION in ver
    parsed = _version_tuple(ver)
    compat = parsed is not None and parsed[:3] >= (0, 1, 1) and parsed[:2] == (0, 1)
    if exact:
        return DoctorCheck("bloodshot", True, True, f"{ver} (exact match)")
    if compat:
        return DoctorCheck("bloodshot", True, True, f"{ver} (compatible with {BLOODSHOT_TARGET_VERSION})")
    return DoctorCheck(
        "bloodshot",
        False,
        True,
        f"found {ver or 'unknown version'} at {binary}; expected {BLOODSHOT_TARGET_VERSION} or compatible {BLOODSHOT_COMPAT_PREFIX}.x",
        f"bloodshot update  # or install {BLOODSHOT_TARGET_VERSION}",
    )


def _check_xai_tts(env: Mapping[str, str]) -> DoctorCheck:
    key_source = grok_api_key_source(env)
    if key_source:
        return DoctorCheck(
            "xai-tts",
            True,
            False,
            f"{key_source} set (POST {GROK_TTS_URL}; value redacted)",
        )
    groq_warn = groq_key_warning(env)
    if groq_warn:
        return DoctorCheck(
            "xai-tts",
            False,
            False,
            groq_warn,
            'export XAI_API_KEY="<your-xai-key>"  # or GROK_API_KEY; do NOT use GROQ_API_KEY',
        )
    return DoctorCheck(
        "xai-tts",
        False,
        False,
        f"XAI_API_KEY/GROK_API_KEY not set (POST {GROK_TTS_URL})",
        'export XAI_API_KEY="<your-xai-key>"  # or GROK_API_KEY from console.x.ai',
    )


def _check_gemini_tts(env: Mapping[str, str]) -> DoctorCheck:
    for key_name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        if (env.get(key_name) or "").strip():
            return DoctorCheck(
                "gemini-tts",
                True,
                False,
                f"{key_name} set (gemini-3.8-flash-tts; key check only, value redacted)",
            )
    return DoctorCheck(
        "gemini-tts",
        False,
        False,
        "GEMINI_API_KEY/GOOGLE_API_KEY not set (gemini-3.8-flash-tts; key check only)",
        'export GEMINI_API_KEY="<your-gemini-key>"  # or route via api-budget-guard / gemini-api',
    )


def _check_openai_speech(env: Mapping[str, str]) -> DoctorCheck:
    if (env.get("OPENAI_API_KEY") or "").strip():
        return DoctorCheck(
            "openai-speech",
            True,
            False,
            "OPENAI_API_KEY set (gpt-realtime-2.1-mini; key check only; value redacted)",
        )
    return DoctorCheck(
        "openai-speech",
        False,
        False,
        "OPENAI_API_KEY not set (gpt-realtime-2.1-mini; key check only)",
        'export OPENAI_API_KEY="<your-openai-key>"  # or eval "$(ai-budget env --project pulse)"',
    )


def _check_voxcpm2_offline() -> DoctorCheck:
    py_ok = MLX_AUDIO_PYTHON.exists()
    manifest = VOICE_PACK_HOME / "manifest.json"
    ref = voice_pack_ref_path(DEFAULT_VOICE, VOICE_PACK_HOME)
    ref_ok = manifest.is_file() and ref is not None and ref.is_file()
    cache_dir = _HF_HUB_DIR / f"models--{VOXCPM2_MODEL_ID.replace('/', '--')}"
    model_ok = cache_dir.is_dir()
    if py_ok and ref_ok and model_ok:
        return DoctorCheck("voxcpm2-offline", True, False, f"ready ({MLX_AUDIO_PYTHON}, {DEFAULT_VOICE}, {VOXCPM2_MODEL_ID})")
    missing = []
    fixes = []
    if not py_ok:
        missing.append(f"missing {MLX_AUDIO_PYTHON}")
        fixes.append("uv venv ~/.venvs/mlx-audio --python 3.12 && uv pip install --python ~/.venvs/mlx-audio/bin/python mlx-audio soundfile numpy")
    if not ref_ok:
        missing.append(f"missing voice-pack ref ({ref or manifest})")
        fixes.append(f"install voice-pack manifest + {DEFAULT_VOICE}/reference.wav in {VOICE_PACK_HOME}")
    if not model_ok:
        missing.append(f"missing HF cache for {VOXCPM2_MODEL_ID}")
        fixes.append(f"~/.venvs/mlx-audio/bin/python -c 'from mlx_audio.tts.utils import load_model; load_model(\"{VOXCPM2_MODEL_ID}\")'")
    return DoctorCheck("voxcpm2-offline", False, False, "; ".join(missing), " && ".join(fixes))


def _check_mlx_whisper() -> DoctorCheck:
    backend, _ = detect_asr_backend("mlx-whisper")
    if backend and backend.available and backend.binary and backend.model:
        return DoctorCheck("mlx-whisper", True, True, f"{backend.binary} ({backend.model})")
    reason = backend.reason if backend else "mlx_whisper not available"
    return DoctorCheck(
        "mlx-whisper",
        False,
        True,
        f"{reason} (needed for word-aligned pulse export)",
        "uv tool install mlx-whisper && uvx hf download mlx-community/whisper-small-mlx",
    )


def run_doctor(env: Mapping[str, str] | None = None) -> tuple[bool, list[DoctorCheck]]:
    """Run all Pulse environment checks without printing or returning any secret values."""
    source = os.environ if env is None else env
    checks = [_check_python_uv(), _check_ffmpeg(), _check_chromium()]
    linux = sys.platform.startswith("linux")
    if linux:
        checks.append(DoctorCheck("renderer", True, True, "Native Chrome + ffmpeg (no Metal required)"))
    else:
        checks.append(_check_bloodshot())
    checks.extend((_check_xai_tts(source), _check_gemini_tts(source), _check_openai_speech(source)))
    if linux:
        checks.append(DoctorCheck("word-timing", True, True, "Proportional to recorded speech duration (no MLX required)"))
    else:
        checks.extend((_check_voxcpm2_offline(), _check_mlx_whisper()))
    core_ok = all(c.ok for c in checks if c.required)
    tts_ready = any(c.ok for c in checks if c.name in ("xai-tts", "voxcpm2-offline"))
    return (core_ok and tts_ready), checks


def format_doctor(checks: list[DoctorCheck], *, as_json: bool = False, overall_ok: bool | None = None) -> str:
    if overall_ok is None:
        core_ok = all(c.ok for c in checks if c.required)
        tts_ready = any(c.ok for c in checks if c.name in ("xai-tts", "voxcpm2-offline"))
        overall_ok = core_ok and tts_ready
    if as_json:
        return json.dumps({"ok": overall_ok, "checks": [asdict(c) for c in checks]}, indent=2)
    lines = []
    for c in checks:
        tag = "PASS" if c.ok else "FAIL"
        lines.append(f"[{tag}] {c.name:<16} {c.detail}")
        if not c.ok and c.fix:
            lines.append(f"       fix: {c.fix}")
    status = "ok=1" if overall_ok else "ok=0"
    lines.append(f"{status} passed={sum(c.ok for c in checks)}/{len(checks)}")
    return "\n".join(lines)
