"""Portable handoff for editors, with an fframes preview on the same clock."""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import wave
from dataclasses import replace
from pathlib import Path

from . import documentary
from .asr_gate import detect_asr_backend, score_transcript
from .audio import SR, is_grok_voice, master_narration, synth_voices
from .craft_checks import PALETTE
from .dataviz import FPS, narration_timeline
from .demo_capture import load_manifest
from .fframes import export_project
from .ir import DeckIR, check_runtime
from .kinetic import bind_motion
from .styles import STYLES


def _portable_words(timeline: list[dict]) -> list[dict]:
    """Estimate within each recorded take, excluding pauses between beats."""
    grid = []
    for entry in timeline:
        card = entry["card"]
        tokens = card.get("_voice_spoken", "").split()
        origin = entry["start"] * SR // FPS
        samples = round(card.get("_voice_seconds", 0) * SR)
        for i, token in enumerate(tokens):
            grid.append(dict(word=token, start_sample=origin + samples * i // len(tokens),
                             end_sample=origin + samples * (i + 1) // len(tokens)))
    return grid


def _words(wav: Path, script: str) -> list[dict]:
    if not script:
        return []
    backend, _ = detect_asr_backend("mlx-whisper")
    if not backend or not backend.binary or not backend.model:
        raise ValueError("install mlx_whisper and cache a local Whisper model to export word timings")
    result = subprocess.run([backend.binary, str(wav), "--model", backend.model, "--language", "en",
                             "--output-format", "json", "--output-dir", str(wav.parent),
                             "--verbose", "False", "--word-timestamps", "True"], capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f"word alignment failed: {result.stderr[-600:]}")
    data = json.loads(wav.with_suffix(".json").read_text())
    words = [w for segment in data["segments"] for w in segment.get("words", [])]
    score = score_transcript(script, " ".join(w["word"] for w in words))
    if not words or score.wer or score.missing_numbers:
        raise ValueError(f"word alignment needs a clean transcript, WER={score.wer:.1%}: {score.mismatches[:4]}")
    with wave.open(str(wav)) as audio:
        length = audio.getnframes()
    grid = []
    for word in words:
        start, end = (round(word[key] * SR) for key in ("start", "end"))
        if not 0 <= start < end <= length or (grid and start < grid[-1]["end_sample"]):
            raise ValueError(f"invalid word interval for {word['word']!r}")
        grid.append(dict(word=word["word"].strip(), start_sample=start, end_sample=end))
    return grid


def _copy_capture(source: Path, dest: Path) -> None:
    manifest = load_manifest(source)
    for track in manifest["devices"].values():
        names = [state["image"] for state in track["states"]]
        if track.get("plate"):
            names.append(track["plate"]["file"])
        for name in names:
            path = Path(name)
            if path.is_absolute() or ".." in path.parts or not (source.parent / path).resolve().is_relative_to(source.parent):
                raise ValueError(f"capture asset outside recording: {name}")
            (dest.parent / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source.parent / path, dest.parent / path)
    load_manifest(dest)


def export_bundle(
    deck: DeckIR,
    out: Path,
    aspect: str,
    style: str | None,
    *,
    bloodshot: bool = False,
    internal: bool = False,
    engine: str | None = None,
) -> int:
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise ValueError(f"choose an empty bundle directory: {out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    style = style or deck.style
    with tempfile.TemporaryDirectory(dir=out.parent.resolve()) as tmp:
        work = Path(tmp)
        job = work / "bundle"
        cards = [dict(b.card, voice=b.say or "") for b in deck.beats]
        if internal:
            tempo = deck.tempo
            voice = synth_voices(cards, "studio-narrator", tempo, "studio-narrator", work, require_voxcpm2=True)
        elif engine or is_grok_voice(deck.voice):
            chosen = engine or deck.voice
            tempo = deck.tempo if (engine is None or is_grok_voice(engine) or is_grok_voice(deck.voice)) else 1.0
            voice = synth_voices(cards, chosen, tempo, engine, work, require_voxcpm2=False)
        else:
            tempo = 1.0
            voice = synth_voices(cards, "studio-narrator", tempo, "studio-narrator", work, require_voxcpm2=True)
        timeline, frames = narration_timeline(cards, style == documentary.STYLE, False)
        if deck.budget_declared:
            check_runtime(frames / FPS, deck.budget)
        wav = master_narration(timeline, frames, work, fps=FPS)
        portable = sys.platform.startswith("linux")
        words = _portable_words(timeline) if portable else _words(wav, " ".join(c["_voice_spoken"] for c in cards if c.get("voice")))
        generated = {}
        preview, beats, motion = [], [], []
        for beat, entry in zip(deck.beats, timeline, strict=True):
            card = dict(beat.card)
            if "cutaway" in card:
                if not bloodshot:
                    raise ValueError("cutaway requires pulse export --to bloodshot")
                from .cutaway import render
                program, movie = render(card["cutaway"], entry["frames"], FPS, work, beat.index)
                generated[beat.index] = (program, movie)
                card.update(plate="clip", media=str(movie))
                entry["card"].update(plate="clip", media=str(movie))
            if card.get("plate") == "clip":
                still = work / f"{beat.index}.png"
                subprocess.run(["ffmpeg", "-v", "error", "-i", card["media"], "-frames:v", "1", str(still)], check=True)
                card.update(plate="media", media=str(still))
            origin = entry["start"] * SR // FPS
            end = origin + entry["frames"] * SR // FPS
            entry["card"]["_word_timings"] = [
                dict(word=w["word"], start=(w["start_sample"] - origin) / SR)
                for w in words if origin <= w["start_sample"] < end
            ]
            actions = bind_motion(entry["card"], entry["seconds"]) if card.get("motion") else []
            timed = tuple(replace(m, at=a["at"], word_count=0) for m, a in zip(beat.motion, actions, strict=True))
            preview.append(replace(beat, start=entry["start"] / FPS, seconds=entry["seconds"], card=card, motion=timed))
            beats.append(dict(id=beat.id, kind=beat.kind, start_frame=entry["start"], frames=entry["frames"],
                              start_sample=origin, end_sample=end, say=beat.say,
                              evidence=beat.evidence, claims=beat.claims))
            motion.append(actions)
        export_project(replace(deck, beats=preview, seconds=frames/FPS), job, aspect, style)
        shutil.copyfile(wav, job / "narration.wav")
        evidence, paths = {}, {}
        for name, item in deck.evidence.items():
            if not any(name in b.evidence for b in deck.beats):
                continue
            source = Path(item.path).resolve()
            if source not in paths:
                dest = job / "plates" / str(len(paths)) / source.name
                dest.parent.mkdir(parents=True)
                shutil.copyfile(source, dest)
                with dest.open("rb") as copied:
                    if hashlib.file_digest(copied, "sha256").hexdigest() != item.sha256:
                        raise ValueError(f"evidence changed while exporting: {source.name}")
                if item.kind == "capture":
                    _copy_capture(source, dest)
                paths[source] = dest.relative_to(job).as_posix()
            evidence[name] = dict(path=paths[source], kind=item.kind, sha256=item.sha256)
        for beat, record in zip(deck.beats, beats, strict=True):
            # Preserve framing, transition and split-plate placement without host paths.
            body = json.dumps(beat.card)
            for source, relative in paths.items():
                body = body.replace(json.dumps(str(source)), json.dumps(relative))
            record["card"] = json.loads(body)
            if beat.index in generated:
                program, movie = generated[beat.index]
                folder = job / "plates" / movie.stem
                folder.mkdir(parents=True)
                for asset in (program, movie):
                    shutil.copyfile(asset, folder / asset.name)
                record["card"].update(plate="clip", media=(folder / movie.name).relative_to(job).as_posix())
        preset = STYLES[style] if style else None
        files = {
            "beats": dict(fps=FPS, frames=frames, sample_rate=SR, voice=voice, tempo=tempo, beats=beats,
                          word_source=("proportional" if portable else "mlx-whisper") if words else None, words=words),
            "tokens": dict(style=style, aspect=aspect, colors=dict(preset.colors if preset else PALETTE),
                           font=preset.font if preset else None, motion=motion),
            "evidence": dict(sources=evidence, claims=deck.claims),
        }
        for name, data in files.items():
            (job / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2) + "\n")
        if bloodshot:
            from .bloodshot import write_project
            # Keep simple layouts editable. Complex scenes share native timing
            # across cuts, including the outgoing tail of each transition.
            native = any(
                b.kind not in {"hook", "proof", "flag"} or b.motion
                or any(k in b.card for k in ("proves", "crop", "loupe", "transition"))
                or (b.kind == "hook" and b.card.get("media"))
                for b in deck.beats
            ) or sum(b.card.get("plate") == "media" for b in deck.beats) > 1
            if native:
                from .dataviz import render_v11_video
                picture = job / "motion.mp4"
                receipt = render_v11_video(dict(cards=cards, style=style, title=deck.title), picture,
                                 aspect=aspect, picture_timeline=timeline)
                (job / "motion-receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
            write_project(job, native_motion=native)
        job.replace(out)
        return frames
