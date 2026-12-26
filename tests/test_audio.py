"""Unit tests for Beat's local $0 voice backends, DSP music beds, ducking, and graceful fallback."""
from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

import pytest

from explainer_dsl.audio import (
    DEFAULT_VOICE,
    SR,
    VOICE_CHOICES,
    VOICE_PACK_HOME,
    VOICE_RANK,
    build_soundtrack,
    ducking_filter_graph,
    generate_m1_pulse,
    generate_m2_felt_piano,
    generate_m3_xspace,
    loudness,
    resolve_music_profile,
    resolve_voice_profile,
    voice_pack_ref_path,
    bun_path,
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
    v3 = resolve_voice_profile("qwen3", mlx_ok=True, kokoro_ok=True)
    assert v3.engine == "qwen3"
    assert v3.voice == "Ryan"
    assert v3.fallback_from is None

    v3_alias = resolve_voice_profile("v3", mlx_ok=True, kokoro_ok=True)
    assert v3_alias.engine == "qwen3"

    v3_flag = resolve_voice_profile("af_heart", engine="qwen3", mlx_ok=True, kokoro_ok=True)
    assert v3_flag.engine == "qwen3"
    assert v3_flag.voice == "Ryan"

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
    # Qwen3 falls back to Kokoro V2 (am_michael) when mlx-audio venv is absent.
    fb_k = resolve_voice_profile("qwen3", mlx_ok=False, kokoro_ok=True)
    assert fb_k.engine == "kokoro"
    assert fb_k.voice == "am_michael"
    assert fb_k.fallback_from == "qwen3"
    assert "fallback:qwen3" in fb_k.label

    # Qwen3 falls back to macOS say when both mlx-audio and Kokoro are absent.
    fb_s = resolve_voice_profile("qwen3", mlx_ok=False, kokoro_ok=False)
    assert fb_s.engine == "say"
    assert fb_s.voice == "Samantha"
    assert fb_s.fallback_from == "qwen3"

    # Chatterbox falls back cleanly too.
    fb_cb = resolve_voice_profile("chatterbox", mlx_ok=False, kokoro_ok=True)
    assert fb_cb.engine == "kokoro"
    assert fb_cb.voice == "am_michael"
    assert fb_cb.fallback_from == "chatterbox"

    # Kokoro falls back to say if absent.
    fb_ko = resolve_voice_profile("af_heart", engine="kokoro", mlx_ok=False, kokoro_ok=False)
    assert fb_ko.engine == "say"
    assert fb_ko.fallback_from == "kokoro"


def test_resolve_voice_unknown_engine_raises():
    with pytest.raises(ValueError, match="unknown voice engine"):
        resolve_voice_profile("af_heart", engine="nonexistent")


def test_resolve_music_profiles_and_fallback():
    m3 = resolve_music_profile("m3", bun_available=True)
    assert m3.preset == "m3"
    assert m3.fallback_from is None

    # Default picks M3 when bun is available, else falls back to M1.
    assert resolve_music_profile(None, bun_available=True).preset == "m3"
    fb = resolve_music_profile(None, bun_available=False)
    assert fb.preset == "m1"
    assert fb.fallback_from == "m3"

    assert resolve_music_profile("m3", bun_available=False).preset == "m1"
    assert resolve_music_profile("m1").preset == "m1"
    assert resolve_music_profile("m2").preset == "m2"
    assert resolve_music_profile("xspace", bun_available=True).preset == "m3"
    assert resolve_music_profile("pulse").preset == "m1"
    assert resolve_music_profile("felt").preset == "m2"
    assert resolve_music_profile("none").preset == "none"

    with pytest.raises(ValueError, match="unknown music preset"):
        resolve_music_profile("dubstep")


def test_parse_quoted_voice_and_music_statements():
    examples = Path(__file__).resolve().parent.parent / "examples"
    base_src = (examples / "minimal.beat").read_text()
    src_quoted = base_src.replace(
        'deck "Smallest honest deck" {',
        'deck "Smallest honest deck" {\n  voice "qwen3" @ 1.65x\n  music "m3"',
        1,
    )
    prog = parse(src_quoted)
    assert prog.deck is not None
    deck, _ = check(src_quoted, base=examples)
    assert deck.voice == "qwen3"
    assert deck.music == "m3"

    src_bare = base_src.replace(
        'deck "Smallest honest deck" {',
        'deck "Smallest honest deck" {\n  voice qwen3 @ 1.65x\n  music m2',
        1,
    )
    deck_bare, _ = check(src_bare, base=examples)
    assert deck_bare.voice == "qwen3"
    assert deck_bare.music == "m2"


def test_ducking_filter_graph_uses_sidechaincompress():
    graph = ducking_filter_graph()
    assert "sidechaincompress" in graph
    assert "asplit=2[vo][sc]" in graph
    assert "amix=inputs=2:normalize=0" in graph


def test_music_generators_produce_valid_stereo_wavs(tmp_path: Path):
    m1 = generate_m1_pulse(tmp_path / "m1.wav", 1.2)
    m2 = generate_m2_felt_piano(tmp_path / "m2.wav", 1.2)
    for wav_path in (m1, m2):
        assert wav_path.is_file()
        with wave.open(str(wav_path)) as w:
            assert w.getnchannels() == 2
            assert w.getframerate() == SR
            assert w.getnframes() > int(1.0 * SR)

    if bun_path():
        m3 = generate_m3_xspace(tmp_path / "m3.wav", 1.2)
        assert m3.is_file()
        with wave.open(str(m3)) as w:
            assert w.getnchannels() == 2
            assert w.getframerate() == SR
            assert w.getnframes() > int(1.0 * SR)


def test_build_soundtrack_ducks_and_hits_target_lufs(tmp_path: Path):
    voice_wav = _write_test_voice(tmp_path / "voice_clip.wav", seconds=1.2)
    timeline = [
        {"start": 12, "frames": 120, "card": {"_voice_wav": str(voice_wav)}, "cues": []},
        {"start": 132, "frames": 60, "card": {}, "cues": []},
    ]
    out_wav, music_label = build_soundtrack(timeline, total_frames=192, work=tmp_path, fps=60, music="m1", target_lufs=-14.0)
    assert out_wav.is_file()
    assert music_label == "m1"
    lufs, peak = loudness(out_wav)
    assert -14.6 <= lufs <= -13.4, f"expected ~-14.0 LUFS, got {lufs}"
    assert peak <= 0.0, f"expected non-clipping peak, got {peak}"


@pytest.mark.parametrize(
    "requested,expected_voice",
    [
        ("ainthony", "ainthony"),
        ("daimon", "daimon"),
        ("damon", "daimon"),
        ("matt-daimon", "daimon"),
        ("herzog", "herzog"),
        ("herzogpt", "herzog"),
        ("herzog307", "herzog"),
    ],
)
def test_voice_pack_voices_resolve_with_reference_wav(requested: str, expected_voice: str):
    assert requested in VOICE_CHOICES
    prof = resolve_voice_profile(requested, mlx_ok=True, kokoro_ok=True)
    assert prof.engine == "chatterbox"
    assert prof.voice == expected_voice
    assert prof.fallback_from is None
    assert prof.ref_audio is not None
    assert Path(prof.ref_audio).is_file()
    assert prof.label == f"chatterbox:{expected_voice}"


@pytest.mark.parametrize("voice_name", ["ainthony", "daimon", "herzog"])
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
    assert VOICE_PACK_HOME.is_dir()
    for name in ("ainthony", "daimon", "herzog"):
        ref = voice_pack_ref_path(name)
        assert ref is not None and ref.is_file(), f"missing reference wav for {name}: {ref}"


def test_default_voice_is_ainthony_and_never_qwen3(tmp_path: Path):
    assert DEFAULT_VOICE == "ainthony"
    assert VOICE_RANK == ("ainthony", "chatterbox", "am_michael", "af_heart")
    assert "qwen3" not in VOICE_RANK

    # Default with mlx + ainthony ref picks chatterbox:ainthony.
    default_prof = resolve_voice_profile(None, None, mlx_ok=True, kokoro_ok=True)
    assert default_prof.engine == "chatterbox"
    assert default_prof.voice == "ainthony"
    assert default_prof.ref_audio is not None and Path(default_prof.ref_audio).is_file()
    assert default_prof.fallback_from is None

    # Missing ainthony ref falls back to chatterbox:default (not qwen3).
    fb_cb = resolve_voice_profile(None, None, mlx_ok=True, kokoro_ok=True, voice_pack_home=tmp_path)
    assert fb_cb.engine == "chatterbox"
    assert fb_cb.voice == "default"
    assert fb_cb.fallback_from == "ainthony"

    # Missing mlx falls back to kokoro:am_michael (not qwen3).
    fb_k = resolve_voice_profile(None, None, mlx_ok=False, kokoro_ok=True)
    assert fb_k.engine == "kokoro"
    assert fb_k.voice == "am_michael"
    assert fb_k.fallback_from == "ainthony"

    # Missing both mlx and kokoro falls back to say (never qwen3).
    fb_s = resolve_voice_profile(None, None, mlx_ok=False, kokoro_ok=False)
    assert fb_s.engine == "say"
    assert fb_s.voice == "Samantha"
    assert fb_s.fallback_from == "ainthony"

    # Non-alias speaker without kokoro falls back to say (never qwen3).
    fb_named = resolve_voice_profile("af_heart", None, mlx_ok=True, kokoro_ok=False)
    assert fb_named.engine == "say"
    assert fb_named.voice == "Samantha"
