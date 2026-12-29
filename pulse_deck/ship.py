"""Render, validate and package one portrait walkthrough."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from .asr_gate import run_asr_gate

FPS = 60


def lint_command() -> str:
    sibling = Path(__file__).resolve().parents[2] / "video-forge/.venv/bin/vforge"
    command = os.environ.get("PULSE_VFORGE") or shutil.which("vforge")
    if not command and sibling.is_file():
        command = str(sibling)
    if not command:
        raise ValueError("ship requires vforge on PATH, or set PULSE_VFORGE to its executable")
    return command


def _run(command: list[str | Path], label: str) -> str:
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode:
        raise ValueError(f"{label}: {result.stderr.strip() or result.stdout.strip()}")
    return result.stdout


def _beat_at(measured: list[dict], frame: int) -> tuple[int, dict]:
    return next(((i, row) for i, row in reversed(list(enumerate(measured, 1))) if row["frame"] <= frame),
                (1, measured[0]))


def lint(path: Path, command: str, deck, measured: list[dict]) -> dict:
    result = subprocess.run([command, "lint", path, "--jsonl"], capture_output=True, text=True)
    try:
        receipt = json.loads(result.stdout)
        metrics = receipt["metrics"]
        errors = receipt["errors"]
    except (ValueError, KeyError, TypeError) as error:
        raise ValueError(f"vforge lint did not return a media receipt: {result.stderr.strip()}") from error
    if errors:
        parts = [f"{e['metric']} = {e['actual']} (expected {e['expected']})" for e in errors]
        where = ""
        if "first_black_frame" in metrics or "first_black_second" in metrics:
            frame = metrics.get("first_black_frame", round(metrics.get("first_black_second", 0) * FPS))
            index, row = _beat_at(measured, frame)
            where = f" at beat {index} ({deck.beats[index - 1].id}, frame {row['frame']})"
        raise ValueError(f"vforge lint{where}: {', '.join(parts)}")
    if result.returncode:
        raise ValueError(f"vforge lint exited {result.returncode}: {result.stderr.strip()}")
    if (metrics.get("width"), metrics.get("height"), metrics.get("avg_frame_rate")) != (1080, 1440, "60/1"):
        raise ValueError("ship requires 1080x1440 at 60 fps")
    if metrics.get("audio_tracks") != 1 or abs(float(metrics["LUFS"]) + 14.0) > 0.15:
        raise ValueError(f"ship requires one 48 kHz audio track mastered to -14.0 LUFS; got {metrics.get('LUFS')} LUFS")
    return receipt


def _verify_narration(path: Path, deck, measured: list[dict], work: Path) -> list[dict]:
    results = []
    for number, (beat, timing) in enumerate(zip(deck.beats, measured, strict=True), 1):
        if not beat.say:
            continue
        clip = work / f"pulse-{number}.wav"
        _run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", str(timing["frame"] / FPS), "-i", path,
              "-t", str(timing["frames"] / FPS), "-ac", "1", "-ar", "16000", clip], f"extract beat {number}")
        receipt = run_asr_gate(clip, beat.say, require_backend=True)
        if not receipt.ok:
            raise ValueError(f"Whisper failed at beat {number} ({beat.id}): {', '.join(receipt.errors)}")
        results.append({"pulse": beat.id, **receipt.to_dict()})
    return results


def _frame(path: Path, number: int, out: Path):
    _run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", path, "-vf", f"select=eq(n\\,{number})",
          "-frames:v", "1", "-update", "1", out], f"extract frame {number}")
    if not out.is_file():
        raise ValueError(f"no rendered frame {number}")


def _contact_picks(measured: list[dict], count: int, *, has_cover: bool) -> list[int]:
    live = measured[1:] if has_cover else measured
    slots = 11 if has_cover else 12
    if has_cover and any(row.get("inputs") for row in live):
        # Sample each input just after it lands, plus each settled result.
        picks = {0}
        for row in live:
            end = row["frame"] + row["frames"] - 1
            picks.add(max(row["frame"], end - FPS // 4))
            for event in row.get("inputs", ()):
                picks.add(min(end, event["frame"] + FPS // 8))
        if len(picks) <= 12 and count - live[0]["frame"] >= 11:
            if len(picks) < 12:
                picks.add(live[0]["frame"])
            while len(picks) < 12:
                ordered = sorted(picks)[1:] + [count]
                a, b = max(zip(ordered, ordered[1:]), key=lambda pair: pair[1] - pair[0])
                picks.add((a + b) // 2)
            return sorted(picks)
    if len(live) > slots or count < 12:
        return [(2 * i + 1) * count // 24 for i in range(12)]
    per_shot, extra = divmod(slots, len(live))
    picks = [0] if has_cover else []
    for index, shot in enumerate(live):
        samples = per_shot + (index < extra)
        picks.extend(shot["frame"] + shot["frames"] * (i + 1) // (samples + 1) for i in range(samples))
    if len(set(picks)) < 12:
        return [(2 * i + 1) * count // 24 for i in range(12)]
    return picks


def _capture_print(deck, measured: list[dict]) -> list[dict]:
    """Resolve the render's final live states, never a second visit or a video decode."""
    from .demo_capture import load_manifest

    sources = []
    manifests = {}
    for beat, timing in zip(deck.beats, measured, strict=True):
        if not (ref := timing.get("capture")):
            continue
        path = Path(beat.card["demo"]["capture"])
        if path not in manifests:
            manifests[path] = load_manifest(path)
        track = manifests[path]["devices"][ref["device"]]
        if track.get("webgl_contexts") != 0:
            raise ValueError(f"unverified capture for {beat.id}, record again")
        state = track["states"][ref["state"]]
        if state["sha256"] != ref["sha256"]:
            raise ValueError(f"capture changed during render for {beat.id}")
        source = {**ref, "pulse": beat.id, "image": str(path.parent / state["image"]),
                  "title": beat.card.get("title", "").replace("*", "")}
        if state["action"] == "snapshot" and state.get("target"):
            rect = state["rects"][state["target"]]
            scale = track["viewport"]["scale"]
            source["crop"] = [round(v * scale) for v in
                              (rect["x"], rect["y"], rect["x"] + rect["w"], rect["y"] + rect["h"])]
        sources.append(source)
    return sources if len(sources) <= 3 else [sources[0], sources[len(sources) // 2], sources[-1]]


def _proof_card(deck, sources: list[dict], out: Path):
    from PIL import Image, ImageDraw, ImageFont, ImageOps

    def font(size: int, bold: bool = False):
        names = ("/System/Library/Fonts/HelveticaNeue.ttc", "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")
        for name in names:
            try:
                return ImageFont.truetype(name, size, index=int(bold) if name.startswith("/") else 0)
            except OSError:
                continue
        return ImageFont.load_default(size=size)

    paper, ink = "#f6f2e9", "#22241f"
    canvas = Image.new("RGB", (1080, 1350), paper)
    draw = ImageDraw.Draw(canvas)
    pictures = []
    for source in sources:
        with Image.open(source["image"]) as frame:
            if "crop" in source:
                x, y, right, bottom = source["crop"]
                frame = frame.crop((max(0, x), max(0, y), min(frame.width, right), min(frame.height, bottom)))
            pictures.append(frame.convert("RGB"))
    wide = len(pictures) == 3 and all(pic.width > pic.height for pic in pictures)
    left, top = (108, 48) if wide else (72, 70)
    width = 1080 - left * 2
    title = deck.title.replace("*", "")
    for size in range(78, 27, -2):
        heading = font(size, bold=True)
        if heading.getlength(title) <= width:
            break
    if heading.getlength(title) > width:
        raise ValueError("proof card title is too long to fit")
    draw.text((left, top), title, fill=ink, font=heading, anchor="lt")
    description = deck.beats[0].card.get("description") or deck.beats[0].card.get("request")
    if not wide:
        draw.line((left, 177, 1080 - left, 177), fill="#a49e91", width=2)
    start = 158
    if description:
        body = font(33)
        words = description.split()
        lines = [""]
        for word in words:
            line = f"{lines[-1]} {word}".strip()
            if body.getlength(line) > width and lines[-1]:
                lines.append(word)
            else:
                lines[-1] = line
        if len(lines) > 3:
            raise ValueError("proof card request needs to fit three lines")
        draw.multiline_text((left, 129 if wide else 208), "\n".join(lines), fill="#424b40", font=body, spacing=8)
        start += len(lines) * 42
    if len(sources) == 1:
        boxes = [(180, 326, 720, 960)]
    elif len(sources) == 2:
        boxes = [(72, 430, 450, 600), (558, 430, 450, 600)]
    elif wide:
        hero = (1300 - start - 120) * 2 // 3
        boxes = [(left, start, width, hero), (left, start + hero + 72, 420, hero // 2),
                 (552, start + hero + 72, 420, hero // 2)]
    else:
        boxes = [(72, 374, 594, 792), (684, 329, 324, 432), (684, 779, 324, 432)]
    for picture, source, (x, y, w, h) in zip(pictures, sources, boxes, strict=True):
        fitted = ImageOps.contain(picture, (w, h), Image.Resampling.LANCZOS)
        x += (w - fitted.width) // 2
        y += (h - fitted.height) // 2
        canvas.paste(fitted, (x, y))
        if wide and (caption := source.get("title")):
            label = font(32, bold=True)
            if label.getlength(caption) > w:
                label = font(int(31 * w / label.getlength(caption)), bold=True)
            draw.text((x, y + fitted.height + 15), caption, fill=ink, font=label, anchor="lt")
    canvas.save(out)


def drop(url: str, path: Path, caption: str, *, poster: Path | None = None) -> dict:
    endpoint = urlsplit(url)
    if endpoint.scheme != "https" and not (endpoint.scheme == "http" and endpoint.hostname in ("127.0.0.1", "localhost", "::1")):
        raise ValueError("drop requires an HTTPS URL")
    files = [path] + ([poster] if poster else [])
    wanted = {}
    for file in files:
        with file.open("rb") as stream:
            wanted[file.name] = hashlib.file_digest(stream, "sha256").hexdigest()
    cmd = ["curl", "--fail-with-body", "-sS", "--max-time", "180", "--form-string", f"text={caption}",
           "-F", f"file=@{path}"]
    if poster:
        cmd += ["-F", f"poster=@{poster}"]
    result = subprocess.run([*cmd, "--", url], capture_output=True, text=True)
    try:
        receipt = json.loads(result.stdout)
    except ValueError as error:
        raise ValueError(f"drop for {path.name} returned no JSON receipt") from error
    if result.returncode or not receipt.get("ok"):
        raise ValueError(f"drop for {path.name} failed: {receipt.get('error', 'endpoint rejected upload')}")
    received = {item["name"]: Path(item["key"]).stem for item in receipt.get("files", [])}
    if any(received.get(name) != digest for name, digest in wanted.items()):
        raise ValueError(f"drop receipt {receipt.get('seq')} did not confirm SHA-256 for {path.name}")
    return receipt


def package(deck, built, command: str, proof: Path, *, whisper: bool = False) -> dict:
    movie = built.path
    measured = built.measured
    result = lint(movie, command, deck, measured)
    if built.receipt.get("webgl_contexts") != 0:
        raise ValueError("render did not verify zero WebGL contexts")
    poster = movie.with_name(movie.stem + "-frame-0.png")
    contact = movie.with_name(movie.stem + "-contact.png")
    proof.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(prefix=".pulse-ship-", dir=movie.parent.resolve()) as tmp:
        work = Path(tmp)
        if whisper:
            result["whisper"] = _verify_narration(movie, deck, measured, work)
        _frame(movie, 0, poster)
        count = int(result["metrics"]["nb_frames"])
        picks = _contact_picks(measured, count, has_cover="proves" in deck.beats[0].card)
        select = "+".join(f"eq(n\\,{index})" for index in picks)
        _run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", movie,
              "-vf", f"select={select},scale=360:480:flags=lanczos,tile=4x3:padding=8:margin=8:color=0xf6f2e9",
              "-frames:v", "1", "-update", "1", contact], "contact sheet")
        sources = _capture_print(deck, measured)
        if sources:
            result["proof_sources"] = sources
        else:
            candidates = measured[1:-1] or measured
            if len(candidates) > 3:
                candidates = [candidates[0], candidates[len(candidates) // 2], candidates[-1]]
            for n, timing in enumerate(candidates):
                frame = work / f"proof-{n}.png"
                _frame(movie, timing["frame"] + int(timing["frames"] * 0.72), frame)
                sources.append({"image": str(frame)})
        _proof_card(deck, sources, proof)
    result["files"] = {k: str(v) for k, v in {"video": movie, "proof": proof, "frame_zero": poster, "contact": contact}.items()}
    result["webgl_contexts"] = 0
    return result


def save_receipt(result: dict, report: Path, *, title: str, drop_url: str | None = None):
    result["drops"] = []
    report.write_text(json.dumps(result, indent=2) + "\n")
    if drop_url:
        files = result["files"]
        result["drops"].append(drop(drop_url, Path(files["proof"]), f"{title} proof card"))
        report.write_text(json.dumps(result, indent=2) + "\n")
        result["drops"].append(drop(drop_url, Path(files["video"]), f"{title} walkthrough",
                                    poster=Path(files["frame_zero"])))
        report.write_text(json.dumps(result, indent=2) + "\n")
