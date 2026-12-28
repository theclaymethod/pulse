"""Unit tests for Beat's local $0 voice backends, dry mastering, and graceful fallback."""
from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

import pytest

from explainer_dsl.audio import (
    DEFAULT_VOICE,
    HEAD_TAIL_TRIM_FILTER,
    MLX_AUDIO_PYTHON,
    SR,
    VOICE_CHOICES,
    VOICE_PACK_HOME,
    VOICE_RANK,
    VOICE_ROTATION,
    VOXCPM2_CFG_VALUE,
    VOXCPM2_INFERENCE_TIMESTEPS,
    VOXCPM2_MODEL_ID,
    _mlx_synth_batch,
    _voice_trim_filter,
    master_narration,
    loudness,
    resolve_voice_profile,
    synth_voices,
    voice_pack_ref_path,
)
from explainer_dsl.checker import check
from explainer_dsl.parser import parse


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


def test_resolve_voice_profiles_ranked_and_aliases():
    for alias in ("v3", "qwen", "qwen3", "qwen3-tts", " QWEN3 "):
        assert alias not in VOICE_CHOICES
        with pytest.raises(ValueError, match="studio-narrator"):
            resolve_voice_profile(alias, mlx_ok=True, kokoro_ok=True)
        with pytest.raises(ValueError, match="Chatterbox"):
            resolve_voice_profile("af_heart", engine=alias, mlx_ok=True, kokoro_ok=True)

    v4 = resolve_voice_profile("chatterbox", mlx_ok=True, kokoro_ok=True)
    assert v4.engine == "chatterbox"
    assert v4.voice == "default"

    v2 = resolve_voice_profile("v2", mlx_ok=True, kokoro_ok=True)
    assert v2.engine == "kokoro"
    assert v2.voice == "am_michael"

    v1 = resolve_voice_profile("v1", mlx_ok=True, kokoro_ok=True)
    assert v1.engine == "kokoro"
    assert v1.voice == "af_heart"

    legacy = resolve_voice_profile("af_heart", mlx_ok=True, kokoro_ok=True)
    assert legacy.engine == "kokoro"
    assert legacy.voice == "af_heart"


def test_resolve_voice_graceful_fallback():
    for kokoro in (False, True):
        with pytest.raises(ValueError, match="Kokoro"):
            resolve_voice_profile("qwen3", mlx_ok=False, kokoro_ok=kokoro)

    # Chatterbox falls back cleanly too.
    fb_cb = resolve_voice_profile("chatterbox", mlx_ok=False, kokoro_ok=True)
    assert fb_cb.engine == "kokoro"
    assert fb_cb.voice == "am_michael"
    assert fb_cb.fallback_from == "chatterbox"

    # VoxCPM2 falls back cleanly too.
    fb_vx = resolve_voice_profile("af_heart", engine="voxcpm2", mlx_ok=False, kokoro_ok=True)
    assert fb_vx.engine == "kokoro"
    assert fb_vx.voice == "am_michael"
    assert fb_vx.fallback_from == "voxcpm2"

    # Kokoro falls back to say if absent.
    fb_ko = resolve_voice_profile("af_heart", engine="kokoro", mlx_ok=False, kokoro_ok=False)
    assert fb_ko.engine == "say"
    assert fb_ko.fallback_from == "kokoro"


def test_resolve_voice_unknown_engine_raises():
    with pytest.raises(ValueError, match="unknown voice engine"):
        resolve_voice_profile("af_heart", engine="nonexistent")


@pytest.mark.parametrize("preset", ["m3", "none", '"pulse"'])
def test_removed_music_directive_is_rejected(preset):
    from explainer_dsl.diagnostics import BeatError
    base = Path(__file__).resolve().parents[1] / "examples"
    source = (base / "minimal.beat").read_text()
    check(source, base)
    with pytest.raises(BeatError):
        check(source.replace("{", "{ music " + preset + "\n", 1), base)


def test_parse_quoted_voice_statements():
    examples = Path(__file__).resolve().parent.parent / "examples"
    base_src = (examples / "minimal.beat").read_text()
    src_quoted = base_src.replace(
        'deck "Smallest honest deck" {',
        'deck "Smallest honest deck" {\n  voice "chatterbox" @ 1.65x',
        1,
    )
    prog = parse(src_quoted)
    assert prog.deck is not None
    deck, _ = check(src_quoted, base=examples)
    assert deck.voice == "chatterbox"

    src_bare = base_src.replace(
        'deck "Smallest honest deck" {',
        'deck "Smallest honest deck" {\n  voice chatterbox @ 1.65x',
        1,
    )
    deck_bare, _ = check(src_bare, base=examples)
    assert deck_bare.voice == "chatterbox"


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


@pytest.mark.parametrize(
    "requested,expected_engine,expected_voice",
    [
        ("studio-narrator", "voxcpm2", "studio-narrator"),
        ("studio", "voxcpm2", "studio-narrator"),
        ("voice8", "voxcpm2", "studio-narrator"),
        ("voxcpm2", "voxcpm2", "studio-narrator"),
        ("british-editorial", "voxcpm2", "british-editorial"),
        ("british", "voxcpm2", "british-editorial"),
        ("editorial", "voxcpm2", "british-editorial"),
        ("science-female", "voxcpm2", "science-female"),
        ("science", "voxcpm2", "science-female"),
        ("cinematic-trailer", "voxcpm2", "cinematic-trailer"),
        ("cinematic", "voxcpm2", "cinematic-trailer"),
        ("trailer", "voxcpm2", "cinematic-trailer"),
        ("founder-engineer", "voxcpm2", "founder-engineer"),
        ("founder", "voxcpm2", "founder-engineer"),
        ("engineer", "voxcpm2", "founder-engineer"),
        ("warm-female-host", "voxcpm2", "warm-female-host"),
        ("warm-host", "voxcpm2", "warm-female-host"),
        ("female-host", "voxcpm2", "warm-female-host"),
        ("kinetic-creator", "voxcpm2", "kinetic-creator"),
        ("kinetic", "voxcpm2", "kinetic-creator"),
        ("creator", "voxcpm2", "kinetic-creator"),
        ("ainthony", "chatterbox", "ainthony"),
        ("daimon", "chatterbox", "daimon"),
        ("damon", "chatterbox", "daimon"),
        ("matt-daimon", "chatterbox", "daimon"),
        ("herzog", "chatterbox", "herzog"),
        ("herzogpt", "chatterbox", "herzog"),
        ("herzog307", "chatterbox", "herzog"),
    ],
)
def test_voice_pack_voices_resolve_with_reference_wav(requested: str, expected_engine: str, expected_voice: str):
    assert requested in VOICE_CHOICES
    prof = resolve_voice_profile(requested, mlx_ok=True, kokoro_ok=True)
    assert prof.engine == expected_engine
    assert prof.voice == expected_voice
    assert prof.fallback_from is None
    assert prof.ref_audio is not None
    assert Path(prof.ref_audio).is_file()
    assert Path(prof.ref_audio) == VOICE_PACK_HOME / "voices" / expected_voice / "reference.wav"
    assert prof.label == f"{expected_engine}:{expected_voice}"
    if expected_engine == "voxcpm2":
        assert prof.inference_timesteps == 16
        assert prof.cfg_value == 2.5


@pytest.mark.parametrize(
    "voice_name",
    [
        "studio-narrator",
        "british-editorial",
        "science-female",
        "cinematic-trailer",
        "founder-engineer",
        "warm-female-host",
        "kinetic-creator",
        "ainthony",
        "daimon",
        "herzog",
    ],
)
def test_voice_pack_voices_fallback_when_ref_or_mlx_missing(tmp_path: Path, voice_name: str):
    # Missing reference.wav falls back cleanly to Kokoro am_michael.
    fb_missing_ref = resolve_voice_profile(voice_name, mlx_ok=True, kokoro_ok=True, voice_pack_home=tmp_path)
    assert fb_missing_ref.engine == "kokoro"
    assert fb_missing_ref.voice == "am_michael"
    assert fb_missing_ref.fallback_from == voice_name
    assert f"fallback:{voice_name}" in fb_missing_ref.label

    # Missing mlx-audio falls back cleanly to Kokoro am_michael or macOS say.
    fb_no_mlx = resolve_voice_profile(voice_name, mlx_ok=False, kokoro_ok=True)
    assert fb_no_mlx.engine == "kokoro"
    assert fb_no_mlx.fallback_from == voice_name

    fb_no_any = resolve_voice_profile(voice_name, mlx_ok=False, kokoro_ok=False)
    assert fb_no_any.engine == "say"
    assert fb_no_any.fallback_from == voice_name


def test_voice_pack_manifest_and_refs_present():
    import json

    assert VOICE_PACK_HOME.is_dir()
    manifest_data = json.loads((VOICE_PACK_HOME / "manifest.json").read_text())
    voices_meta = manifest_data["voices"]
    round2_voices = (
        "british-editorial",
        "science-female",
        "cinematic-trailer",
        "founder-engineer",
        "warm-female-host",
        "kinetic-creator",
    )
    for name in (*VOICE_ROTATION, "ainthony", "daimon", "herzog"):
        ref = voice_pack_ref_path(name)
        assert ref is not None and ref.is_file(), f"missing reference wav for {name}: {ref}"
        assert (VOICE_PACK_HOME / "voices" / name / "reference.txt").is_file()
    for name in round2_voices:
        meta = voices_meta[name]
        assert meta["engine"] == "voxcpm2-8bit"
        assert meta["model_id"] == "mlx-community/VoxCPM2-8bit"
        assert meta["sample_rate"] == 48000
        assert meta["cfg_value"] == 2.5
        assert meta["inference_timesteps"] == 16
        assert meta["dsp"] == "warm_broadcast"
        assert meta["use_case"]
        assert meta["aliases"]


def test_default_voice_is_studio_narrator_and_never_qwen3(tmp_path: Path):
    assert DEFAULT_VOICE == "studio-narrator"
    assert VOICE_ROTATION == (
        "studio-narrator",
        "british-editorial",
        "science-female",
        "cinematic-trailer",
        "founder-engineer",
        "warm-female-host",
        "kinetic-creator",
    )
    assert VOICE_RANK == ("studio-narrator", "ainthony", "chatterbox", "am_michael", "af_heart")
    assert "qwen3" not in VOICE_RANK
    assert "qwen3" not in VOICE_ROTATION

    # Default with mlx + studio-narrator ref picks voxcpm2:studio-narrator.
    default_prof = resolve_voice_profile(None, None, mlx_ok=True, kokoro_ok=True)
    assert default_prof.engine == "voxcpm2"
    assert default_prof.voice == "studio-narrator"
    assert default_prof.inference_timesteps == 16
    assert default_prof.cfg_value == 2.5
    assert default_prof.ref_audio is not None and Path(default_prof.ref_audio).is_file()
    assert default_prof.fallback_from is None

    # Missing studio-narrator ref with ainthony ref present falls back to chatterbox:ainthony.
    ainthony_dir = tmp_path / "voices" / "ainthony"
    ainthony_dir.mkdir(parents=True)
    _write_test_voice(ainthony_dir / "reference.wav", seconds=0.5)
    fb_ainthony = resolve_voice_profile(None, None, mlx_ok=True, kokoro_ok=True, voice_pack_home=tmp_path)
    assert fb_ainthony.engine == "chatterbox"
    assert fb_ainthony.voice == "ainthony"
    assert fb_ainthony.fallback_from == "studio-narrator"

    # Missing all voice-pack refs falls back to chatterbox:default (not qwen3).
    empty_pack = tmp_path / "empty_pack"
    empty_pack.mkdir()
    fb_cb = resolve_voice_profile(None, None, mlx_ok=True, kokoro_ok=True, voice_pack_home=empty_pack)
    assert fb_cb.engine == "chatterbox"
    assert fb_cb.voice == "default"
    assert fb_cb.fallback_from == "studio-narrator"

    # Missing mlx falls back to kokoro:am_michael (not qwen3).
    fb_k = resolve_voice_profile(None, None, mlx_ok=False, kokoro_ok=True)
    assert fb_k.engine == "kokoro"
    assert fb_k.voice == "am_michael"
    assert fb_k.fallback_from == "studio-narrator"

    # Missing both mlx and kokoro falls back to say (never qwen3).
    fb_s = resolve_voice_profile(None, None, mlx_ok=False, kokoro_ok=False)
    assert fb_s.engine == "say"
    assert fb_s.voice == "Samantha"
    assert fb_s.fallback_from == "studio-narrator"

    # Non-alias speaker without kokoro falls back to say (never qwen3).
    fb_named = resolve_voice_profile("af_heart", None, mlx_ok=True, kokoro_ok=False)
    assert fb_named.engine == "say"
    assert fb_named.voice == "Samantha"


def test_voxcpm2_backend_wiring_and_head_tail_trim(tmp_path: Path, monkeypatch):
    assert VOXCPM2_MODEL_ID == "mlx-community/VoxCPM2-8bit"
    assert VOXCPM2_INFERENCE_TIMESTEPS == 16
    assert VOXCPM2_CFG_VALUE == 2.5
    assert "stop_periods=-1" not in HEAD_TAIL_TRIM_FILTER
    assert "areverse" in HEAD_TAIL_TRIM_FILTER

    f_native = _voice_trim_filter(1.0)
    assert "stop_periods=-1" not in f_native
    assert "atempo=" not in f_native


    f_fast = _voice_trim_filter(1.5)
    assert "stop_periods=-1" not in f_fast
    assert "atempo=1.5" in f_fast

    # Verify _mlx_synth_batch sends expected model_id, ref_audio, cfg_value, and inference_timesteps to mlx-audio python.
    recorded_runs: list[tuple[list, str | None]] = []

    def fake_run(cmd, stdin=None):
        recorded_runs.append((cmd, stdin))

    monkeypatch.setattr("explainer_dsl.audio._run", fake_run)
    _mlx_synth_batch(
        [{"text": "Hello world.", "out": str(tmp_path / "out.wav")}],
        "voxcpm2",
        "british-editorial",
        ref_audio=str(VOICE_PACK_HOME / "voices/british-editorial/reference.wav"),
        inference_timesteps=16,
        cfg_value=2.5,
    )
    assert len(recorded_runs) == 1
    cmd, stdin_json = recorded_runs[0]
    assert cmd[0] == MLX_AUDIO_PYTHON
    assert str(cmd[0]).endswith("/.venvs/mlx-audio/bin/python")
    assert stdin_json is not None
    import json
    payload = json.loads(stdin_json)
    assert payload["model_id"] == "mlx-community/VoxCPM2-8bit"
    assert payload["inference_timesteps"] == 16
    assert payload["cfg_value"] == 2.5
    assert payload["ref_audio"].endswith("voices/british-editorial/reference.wav")

    # Verify synth_voices routes default "" and all rotating voices -> voxcpm2 with real ffmpeg head/tail trim.
    monkeypatch.undo()
    seen_calls: list[dict] = []

    def fake_mlx_batch(jobs, engine, speaker, python_path=None, *, ref_audio=None, inference_timesteps=None, cfg_value=None):
        seen_calls.append({
            "jobs": jobs,
            "engine": engine,
            "speaker": speaker,
            "ref_audio": ref_audio,
            "inference_timesteps": inference_timesteps,
            "cfg_value": cfg_value,
        })
        for job in jobs:
            _write_test_voice(Path(job["out"]), seconds=0.6)

    monkeypatch.setattr("explainer_dsl.audio.mlx_audio_ready", lambda *a, **k: True)
    monkeypatch.setattr("explainer_dsl.audio._mlx_synth_batch", fake_mlx_batch)
    cards = [{"type": "callout", "voice": "Local narration at forty eight kilohertz."}]
    label = synth_voices(cards, "", 1.0, None, tmp_path / "work", cache_dir=tmp_path / "cache")
    assert label == "voxcpm2:studio-narrator"
    assert len(seen_calls) == 1
    assert seen_calls[0]["engine"] == "voxcpm2"
    assert seen_calls[0]["speaker"] == "studio-narrator"
    assert seen_calls[0]["inference_timesteps"] == 16
    assert seen_calls[0]["cfg_value"] == 2.5
    assert seen_calls[0]["ref_audio"].endswith("voices/studio-narrator/reference.wav")
    assert Path(cards[0]["_voice_wav"]).is_file()
    assert cards[0]["_voice_seconds"] > 0.4

    for idx, voice_name in enumerate(VOICE_ROTATION, start=1):
        sub_cards = [{"type": "callout", "voice": f"Roster check {idx} for {voice_name}."}]
        sub_label = synth_voices(
            sub_cards,
            voice_name,
            1.0,
            None,
            tmp_path / f"work_{voice_name}",
            cache_dir=tmp_path / f"cache_{voice_name}",
        )
        assert sub_label == f"voxcpm2:{voice_name}"
        call = seen_calls[-1]
        assert call["engine"] == "voxcpm2"
        assert call["speaker"] == voice_name
        assert call["inference_timesteps"] == 16
        assert call["cfg_value"] == 2.5
        assert call["ref_audio"].endswith(f"voices/{voice_name}/reference.wav")
        assert Path(sub_cards[0]["_voice_wav"]).is_file()
