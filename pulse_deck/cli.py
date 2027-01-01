from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from . import agent_evals as evs
from . import pages, publish, video  # noqa: F401  (registers handlers)
from .asr_gate import (
    DEFAULT_MAX_WER,
    DEFAULT_MIN_NUMERIC_RECALL,
    extract_reference_script,
    run_asr_gate,
)
from .audio import VOICE_CHOICES, check_voice_request, is_grok_voice, parse_grok_voice
from .checker import check
from .demo_capture import CaptureError, capture_all, describe, load_scripts
from .diagnostics import PulseError, render
from .effects import HANDLERS, run
from .eval_runner import EvalReceipt, evaluate_video
from .ir import ALL_TARGETS, DeckIR
from .styles import STYLES

def _voice_arg(value: str) -> str:
    try:
        check_voice_request(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None
    if value in VOICE_CHOICES:
        return value
    if is_grok_voice(value):
        try:
            parse_grok_voice(value)
            return value
        except ValueError as exc:
            raise argparse.ArgumentTypeError(str(exc)) from None
    raise argparse.ArgumentTypeError(
        f"invalid voice {value!r}; expected grok:<voice> or one of: {', '.join(VOICE_CHOICES)}"
    )


SUFFIX = {
    "square": ".mp4",
    "portrait": ".mp4",
    "feed": ".mp4",
    "reel": ".mp4",
    "landscape": ".mp4",
    "wide": ".mp4",
    "essay": ".html",
    "sheet": ".pdf",
}
DEFAULT_TARGET = {"4:5": "feed", "3:4": "portrait", "1:1": "square", "9:16": "reel", "16:9": "landscape"}


def compile_file(path: Path, engine: str | None = None, profile: str | None = None, style: str | None = None,
                 fit_tempo: bool = False, *, trace: evs.Trace | None = None,
                 measured_pacing: bool = False, internal: bool = False) -> tuple[DeckIR, str]:
    """Returns the checked deck and any rendered warnings. Raises PulseError on a type error."""
    source = path.read_text()
    if trace:
        trace.source = source
    deck, warnings = check(source, path.resolve().parent, engine=engine, profile=profile, style=style,
                           fit_tempo=fit_tempo, measured_pacing=measured_pacing, internal=internal)
    if trace:
        trace.deck = deck
        trace.diagnostics(warnings)
    return deck, render(warnings, source, str(path)) if warnings else ""


def manifest(deck: DeckIR, built=None, eval_receipt: EvalReceipt | None = None) -> dict:
    data = {
        "deck": deck.hash, "title": deck.title, "seconds": deck.seconds, "wpm": deck.wpm, "tempo": deck.tempo,
        "evidence_share": round(deck.evidence_share, 3),
        "beats": [{"id": b.id, "kind": b.kind, "start": b.start, "seconds": round(b.seconds, 2), "grounded": b.grounded,
                   "evidence": b.evidence, "claims": b.claims} for b in deck.beats],
        "evidence": {name: {"kind": e.kind, "path": e.path, "sha256": e.sha256} for name, e in deck.evidence.items()},
        "claims": deck.claims,
        "publish": deck.publish,
    }
    return _with_receipt(data, built, eval_receipt)


def _with_receipt(data, built, eval_receipt):
    if built:
        data["target"] = built.target
        data["receipt"] = built.receipt
        if getattr(built, "measured", None):
            data["measured"] = built.measured
        data["files"] = {name: str(path) for name, path in built.files.items()}
    if eval_receipt:
        data["video_eval"] = {
            "score": eval_receipt.score,
            "ok": eval_receipt.ok,
            "aspect": eval_receipt.aspect,
            "fps": eval_receipt.fps,
            "decode_errors": eval_receipt.decode_errors,
            "black_frames": eval_receipt.black_frames,
            "cyan_pixels": eval_receipt.cyan_pixels,
            "lufs": eval_receipt.lufs,
            "true_peak_dbtp": eval_receipt.true_peak_dbtp,
            "failed_checks": eval_receipt.failed_checks,
            "failed_review": eval_receipt.failed_review,
            "report": str(eval_receipt.report_path) if eval_receipt.report_path else None,
        }
        if eval_receipt.asr is not None:
            data["video_eval"]["asr_gate"] = eval_receipt.asr.to_dict()
    return data


def summary(deck: DeckIR) -> str:
    grounded, could = deck.evidence_count
    runtime = f"runtime={deck.runtime[0]:.1f}..{deck.runtime[1]:.1f} " if deck.runtime else ""
    return (f"ok=1 deck={deck.hash} beats={len(deck.beats)} est_seconds={deck.seconds:.1f} {runtime}"
            f"wpm={deck.wpm} tempo={deck.tempo:g}x evidence={grounded}/{could} claims_caveated={len(deck.claims)} effects={','.join(sorted(deck.effects))}")


def _target_out(path: Path, target: str, out: Path | None, multi: bool) -> Path:
    if out is None:
        return path.with_name(f"{path.stem}.{target}{SUFFIX[target]}")
    if multi:
        out_dir = out if out.suffix == "" else out.parent
        return out_dir / f"{path.stem}.{target}{SUFFIX[target]}"
    return out


def build(
    path: Path,
    target: str | None,
    out: Path | None,
    engine: str | None = None,
    *,
    profile: str | None = None,
    style: str | None = None,
    run_eval: bool = False,
    strict_eval: bool = False,
    eval_mode: str = "standard",
    fit_tempo: bool = False,
    trace: evs.Trace | None = None,
    backend: str | None = None,
    shutter_samples: int = 1,
    measured_pacing: bool = False,
    internal: bool = False,
    fresh_captures: list[Path] | None = None,
):
    if internal:
        engine = "voxcpm2"
    deck, warnings = compile_file(path, engine, profile, style, fit_tempo, trace=trace,
                                  measured_pacing=measured_pacing, internal=internal)
    if fresh_captures is not None:
        used = {Path(b.card["demo"]["capture"]) for b in deck.beats if b.kind == "demo_stage"}
        if not used or used != set(fresh_captures):
            raise CaptureError("the deck's demo stages must use the captures recorded by --from-e2e")
    if backend != "bloodshot" and any("cutaway" in beat.card for beat in deck.beats):
        raise ValueError("cutaway requires pulse export --to bloodshot")
    if measured_pacing and not any(beat.say for beat in deck.beats):
        raise ValueError("ship needs narration; add a say line or use pulse render for a silent deck")
    target = target or (deck.emits[0] if deck.emits else DEFAULT_TARGET[deck.aspect])
    if deck.theme == "welch3d" and (backend == "fframes" or not issubclass(HANDLERS[target], video.Video)):
        raise ValueError("welch3d requires a browser video target, try pulse render --target portrait")
    if shutter_samples != 1 and deck.theme != "welch3d":
        raise ValueError("--shutter-samples requires a welch3d browser video")
    if internal:
        from .audio import DEFAULT_VOICE, resolve_voice_profile
        if not issubclass(HANDLERS[target], video.Video):
            raise ValueError("--internal needs a video target")
        profile_voice = resolve_voice_profile(DEFAULT_VOICE, engine)
        if profile_voice.engine != "voxcpm2" or profile_voice.voice != DEFAULT_VOICE:
            raise ValueError("--internal needs local VoxCPM2 and the Studio Narrator voice pack")
    if backend and not issubclass(HANDLERS[target], video.Video):
        raise ValueError(f"{backend} requires a video target")
    if backend in ("bundle", "bloodshot"):
        from .handoff import export_bundle
        out = out or path.with_suffix(f".{backend}")
        frames = export_bundle(
            deck,
            out,
            HANDLERS[target].aspect,
            style,
            bloodshot=backend == "bloodshot",
            internal=internal,
            engine=engine,
        )
        return deck, video.Built(backend, out, True, receipt={"frames": frames},
                                 log=f"ok=1 {backend}={out} frames={frames}"), warnings
    if backend == "fframes":
        from .fframes import export_project
        if run_eval or strict_eval or engine:
            raise ValueError("fframes generates a silent project. Run pulse eval on an encoded video.")
        out = out or path.with_suffix(".fframes")
        if out.suffix.lower() == ".mp4":
            raise ValueError("fframes output is a Rust project directory")
        frames = export_project(deck, out, HANDLERS[target].aspect, style)
        return deck, video.Built("fframes", out, True, receipt={"frames": frames},
                                 log=f"ok=1 fframes={out} frames={frames}"), warnings
    out = _target_out(path, target, out, multi=False)
    built = _build_target(deck, path, target, out, engine, profile, style, run_eval, strict_eval, backend,
                          shutter_samples=shutter_samples, measured_pacing=measured_pacing, eval_mode=eval_mode)
    return deck, built, warnings


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f".{path.stem}-", dir=path.parent.resolve()) as tmp:
        staged = Path(tmp) / path.name
        staged.write_text(text)
        os.replace(staged, path)


def _rebase_staged(built, staging: Path, out: Path) -> None:
    staging_resolved = staging.resolve()
    prefixes = list(dict.fromkeys((f"{staging}/", f"{staging_resolved}/")))
    dest_prefix = "" if out.parent == Path(".") else f"{out.parent}/"

    def _remap_path(value: Path) -> Path:
        try:
            if value.resolve().parent == staging_resolved:
                return out.with_name(value.name)
        except OSError:
            pass
        return value

    def _remap_str(text: str) -> str:
        for prefix in prefixes:
            text = text.replace(prefix, dest_prefix)
        return text

    built.path = _remap_path(built.path)
    built.files = {k: _remap_path(Path(v)) if isinstance(v, (Path, str)) and Path(v).resolve().parent == staging_resolved else v
                   for k, v in built.files.items()}
    built.receipt = {k: _remap_str(v) if isinstance(v, str) else v for k, v in built.receipt.items()}
    built.log = _remap_str(built.log)
    if built.video_eval:
        built.video_eval.video = _remap_path(built.video_eval.video)
        if built.video_eval.report_path:
            built.video_eval.report_path = _remap_path(built.video_eval.report_path)


def _commit_staged(staging: Path, out: Path, manifest_path: Path, manifest_data: dict) -> None:
    staged_manifest = staging / manifest_path.name
    staged_manifest.write_text(json.dumps(manifest_data, indent=1))
    for item in sorted(staging.iterdir()):
        if item.name == manifest_path.name or not item.is_file():
            continue
        os.replace(item, out.with_name(item.name))
    os.replace(staged_manifest, manifest_path)


def _build_target(deck, path, target, out, engine, profile, style, run_eval, strict_eval, backend,
                  *, shutter_samples=1, measured_pacing=False, eval_mode="standard"):
    out.parent.mkdir(parents=True, exist_ok=True)
    cls = HANDLERS[target]
    with tempfile.TemporaryDirectory(prefix=".pulse-build-", dir=out.parent.resolve()) as tmp:
        staging = Path(tmp)
        staged_out = staging / out.name
        if issubclass(cls, video.Video):
            handler = cls(staged_out, engine=engine, profile=profile, style=style, shutter_samples=shutter_samples,
                          measured_pacing=measured_pacing)
            handler.playwright = backend == "playwright"
        else:
            handler = cls(staged_out, style=style)
        built = run(deck, handler)
        if deck.style:
            built.receipt["style"] = deck.style
        if run_eval and issubclass(cls, video.Video):
            _evaluate_build(built, path, strict_eval, aspect=cls.aspect, mode=eval_mode)
        _rebase_staged(built, staging, out)
        if built.ok:
            _commit_staged(staging, out, out.with_suffix(".manifest.json"), manifest(deck, built, built.video_eval))
    return built


def _evaluate_build(built, path, strict_eval, *, aspect, mode="standard"):
    if built.ok and built.path.is_file():
        receipt = evaluate_video(built.path, deck=path, strict=strict_eval, mode=mode, aspect=aspect)
        built.video_eval = receipt
        built.receipt["video_eval_score"] = str(receipt.score)
        built.log = (built.log + "\n" + receipt.summary_line()).strip()
        if strict_eval and not receipt.ok:
            built.ok = False
        if receipt.report_path:
            built.files["eval"] = receipt.report_path


def build_all(
    path: Path,
    out: Path | None = None,
    engine: str | None = None,
    *,
    profile: str | None = None,
    style: str | None = None,
    run_eval: bool = False,
    strict_eval: bool = False,
    fit_tempo: bool = False,
    trace: evs.Trace | None = None,
    backend: str | None = None,
):
    deck, warnings = compile_file(path, engine, profile, style, fit_tempo, trace=trace)
    if deck.theme == "welch3d":
        raise ValueError("welch3d requires a single browser video target, try --target portrait")
    results = []
    for target in ALL_TARGETS:
        target_out = _target_out(path, target, out, multi=True)
        built = _build_target(deck, path, target, target_out, engine, profile, style, run_eval, strict_eval, backend)
        results.append(built)
    return deck, results, warnings


def _snapshot(files: list[Path]) -> dict[str, tuple[int, int] | None]:
    snap: dict[str, tuple[int, int] | None] = {}
    for file in files:
        try:
            st = file.stat()
            snap[str(file)] = (st.st_mtime_ns, st.st_size)
        except OSError:
            snap[str(file)] = None
    return snap


def watch(
    path: Path,
    out: Path | None = None,
    interval: float = 0.25,
    once: bool = False,
    max_cycles: int | None = None,
    sleep=time.sleep,
    style: str | None = None,
) -> int:
    """Recheck `path` and rebuild its HTML essay preview whenever source or evidence changes."""
    target_out = out or path.with_name(f"{path.stem}.essay.html")
    tracked: list[Path] = [path]
    last_snap: dict[str, tuple[int, int] | None] | None = None
    cycles = 0
    last_ok = True

    try:
        while True:
            current = _snapshot(tracked)
            if current != last_snap:
                last_snap = current
                cycles += 1
                try:
                    deck, built, warnings = build(path, "essay", target_out, style=style)
                    tracked = [path] + [Path(e.path) for e in deck.evidence.values()]
                    last_snap = _snapshot(tracked)
                    if warnings:
                        print(warnings, file=sys.stderr)
                    print(f"[watch] {summary(deck)} essay={built.path}", flush=True)
                    last_ok = built.ok
                except PulseError as error:
                    print(render(error.diagnostics, path.read_text(), str(path)), file=sys.stderr, flush=True)
                    last_ok = False
                except OSError as error:
                    print(f"[watch] error reading {path}: {error}", file=sys.stderr, flush=True)
                    last_ok = False
            if once or (max_cycles is not None and cycles >= max_cycles):
                return 0 if last_ok else 1
            sleep(interval)
    except KeyboardInterrupt:
        return 0


def publish_deck(
    path: Path,
    drop_url: str,
    target: str | None = None,
    artifact: Path | None = None,
    text: str | None = None,
    execute: bool = False,
    auto_build: bool = False,
    engine: str | None = None,
    runner=None,
    style: str | None = None,
):
    deck, warnings = compile_file(path, engine, style=style)
    chosen_target = target or (deck.emits[0] if deck.emits else DEFAULT_TARGET[deck.aspect])
    chosen_artifact = artifact or _target_out(path, chosen_target, None, multi=False)
    if artifact is None and (auto_build or (execute and not chosen_artifact.is_file())):
        _, built_target, _ = build(path, chosen_target, chosen_artifact, engine=engine, style=style)
        if not built_target.ok:
            return deck, built_target, warnings
    kwargs = {"drop_url": drop_url, "artifact": chosen_artifact, "text": text, "execute": execute}
    if runner is not None:
        kwargs["runner"] = runner
    handler = publish.PublishDrop(**kwargs)
    built = run(deck, handler)
    manifest_path = path.with_name(f"{path.stem}.publish.manifest.json")
    _atomic_write_text(manifest_path, json.dumps(manifest(deck, built), indent=1))
    return deck, built, warnings


def _eval_action(action, argv, trace):
    parser = argparse.ArgumentParser(prog=f"pulse eval {action}")
    parser.add_argument("--json", action="store_true", dest="as_json")
    if action == "score":
        parser.add_argument("--video", type=Path, required=True)
        parser.add_argument("--scores", help="optional for qualitative notes, 1-5 each, ordered " + " / ".join(evs.AXES))
        parser.add_argument("--note", default="")
        parser.add_argument("--pulse", type=Path)
        parser.add_argument("--commit")
        parser.add_argument("--voice")
        parser.add_argument("--backend")
    args = parser.parse_args(argv)
    if action == "score":
        trace.path = args.pulse
        data = evs.score(args)
        trace.backend = data["backend"]
    elif action == "report":
        data = evs.report(evs.observations())
    else:
        data = evs.meta(evs.observations(), evs.read(evs.scores_path()))
    evs.display(action, data, args.as_json)
    return 0


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    # Both film scripts and standalone graphic decks use the public Pulse CLI.
    if argv and argv[0] == "--version":
        print("Pulse v1.0.0")
        return 0
    if argv:
        native = argv[0] in {
            "graphics", "parts", "expand", "diag", "timeline", "inspect", "evidence",
            "why", "bleed", "templates", "project", "patch", "plan", "score", "lines",
            "record", "script", "preview", "deliver", "catalog", "review", "diff",
        }
        if argv[0] in {"check", "render", "trace", "export"}:
            source = next((Path(a) for a in argv[1:] if a.endswith(".pulse")), None)
            if source and source.is_file():
                with source.open(encoding="utf-8-sig", errors="surrogateescape") as script:
                    first = next((line.strip() for line in script if line.strip() and
                                  not line.lstrip().startswith(("//", "#"))), "")
                native = first.split()[:1] in (["film"], ["import"], ["template"])
        if native:
            compiler = Path(__file__).resolve().parents[1] / "pulse" / "pulse"
            if not compiler.is_file():
                sys.exit("Build the Pulse film compiler with ./pulse/build.sh in the source checkout.")
            return subprocess.call([str(compiler), *argv])
    if not argv or argv[0] not in evs.COMMANDS:
        return _run(argv, None)
    action = argv[1] if argv[0] == "eval" and len(argv) > 1 and argv[1] in evs.ACTIONS else None
    trace = evs.Trace(f"eval {action}" if action else argv[0])
    status = 1
    try:
        status = _eval_action(action, argv[2:], trace) if action else _run(argv, trace)
    except SystemExit as exc:
        status = exc.code
        if status:
            trace.errors.append(("CLI_USAGE", "invalid arguments"))
        raise
    except (OSError, ValueError) as exc:
        trace.errors.append(("IO" if isinstance(exc, OSError) else "INVALID_INPUT", str(exc)))
        print(f"error: {exc}", file=sys.stderr)
    except Exception as exc:
        trace.errors.append(("INTERNAL", type(exc).__name__))
        raise
    finally:
        if status or "--help" not in argv and "-h" not in argv:
            trace.finish(status)
    return status


def _observe_build(trace, built, strict):
    trace.backend = trace.backend or built.target
    trace.warnings.extend(line for line in built.log.splitlines() if line.startswith("warning:"))
    if built.video_eval:
        trace.evaluation(built.video_eval, strict)
    elif not built.ok:
        trace.errors.append(("RENDER", built.log or f"{built.target} failed"))
    if built.ok and built.path.suffix.lower() == ".mp4":
        trace.videos.append((built.path, built.target, built.receipt.get("voice")))
        print("Score 1-5 (Hook / Type&Motion / Voice / Pacing / Visuals) + 1-line note", file=sys.stderr)


def _ship(args, trace):
    from .ship import lint_command, package, save_receipt

    command = lint_command()
    if not 1 <= args.shutter_samples <= 32:
        raise ValueError("--shutter-samples must be in 1..32")
    if args.file.suffix != ".pulse":
        raise ValueError("ship expects a .pulse deck")
    out = args.out or args.file.with_suffix(".mp4")
    proof = args.proof or out.with_name(out.stem + "-proof.png")
    poster = out.with_name(out.stem + "-frame-0.png")
    contact = out.with_name(out.stem + "-contact.png")
    if out.suffix != ".mp4" or proof.suffix != ".png" or proof.resolve() in {poster.resolve(), contact.resolve()}:
        raise ValueError("ship needs an MP4 output and a separate PNG proof card")
    base = args.file.resolve().parent
    source = args.from_e2e or args.file
    scripts = load_scripts(source, optional=not args.from_e2e)
    recorded = capture_all(scripts, base / "captures", cwd=source.resolve().parent,
                           cached=not (args.from_e2e or args.refresh_capture), plates=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    proof.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".pulse-ship-", dir=out.parent.resolve()) as tmp:
        staging = Path(tmp)
        deck, built, warnings = build(args.file, "portrait", staging / out.name, engine="voxcpm2",
                                      backend="playwright", trace=trace, measured_pacing=True, internal=args.internal,
                                      shutter_samples=args.shutter_samples, fresh_captures=recorded if args.from_e2e else None)
        if warnings:
            print(warnings, file=sys.stderr)
        if not built.ok:
            raise ValueError(built.log)
        result = package(deck, built, command, staging / "proof" / proof.name, whisper=args.asr)
        destinations = {"video": out, "proof": proof, "frame_zero": poster, "contact": contact}
        for name, destination in destinations.items():
            src = Path(result["files"][name])
            try:
                os.replace(src, destination)
            except OSError:
                with tempfile.TemporaryDirectory(prefix=".pulse-ship-", dir=destination.parent.resolve()) as ptmp:
                    staged_dst = Path(ptmp) / destination.name
                    shutil.copy2(src, staged_dst)
                    os.replace(staged_dst, destination)
            result["files"][name] = str(destination)
        deck_json = out.with_suffix(".deck.json")
        os.replace(built.files["deck"], deck_json)
        built.files.update(deck=deck_json, contact=contact)
        built.path = out
        built.receipt.update(mp4=str(out), contact=str(contact))
        built.log = built.log.replace(str(staging) + "/", str(out.parent) + "/")
        result["file"] = str(out)
        staged_manifest = staging / out.with_suffix(".manifest.json").name
        staged_manifest.write_text(json.dumps(manifest(deck, built), indent=1))
        os.replace(staged_manifest, out.with_suffix(".manifest.json"))
    save_receipt(result, out.with_suffix(".ship.json"), title=deck.title, drop_url=args.drop)
    _observe_build(trace, built, True)
    print(built.log)
    print(json.dumps(result, indent=2))
    return 0


def _json_command(args, trace) -> int:
    from dataclasses import asdict
    from .dataviz import DurationBudgetError
    from .json_checker import load_checked_json

    deck, errors = load_checked_json(args.file, style=getattr(args, "style", None), evidence=args.evidence)
    trace.errors.extend((d.code, d.message) for d in errors)
    checking = args.command in ("check", "check-json")
    if checking and args.json:
        print(json.dumps({"ok": not errors, "diagnostics": [asdict(d) for d in errors]}))
        return int(bool(errors))
    if errors:
        for d in errors:
            print(f"error[{d.code}]: {args.file} {d.path}: {d.message}\n  help: {d.help}", file=sys.stderr)
        return 1
    if checking:
        print(f"ok=1 file={args.file}")
        return 0

    if not 1 <= args.shutter_samples <= 32:
        raise ValueError("--shutter-samples must be in 1..32")
    target = args.target or DEFAULT_TARGET[deck.get("aspect", "1:1")]
    if SUFFIX.get(target) != ".mp4" or args.backend not in (None, "playwright"):
        raise ValueError("JSON builds require a single native video target (square, portrait, feed, reel or landscape)")
    out = _target_out(args.file, target, args.out, multi=False)
    if out.suffix.lower() != ".mp4":
        raise ValueError("JSON builds require an .mp4 output")
    outputs = (out, out.with_suffix(".eval.json"), out.with_suffix(".manifest.json"), out.with_name(out.stem + "-contact.png"))
    if args.file.resolve() in {p.resolve() for p in outputs}:
        raise ValueError("output sidecar would overwrite the source deck, choose a different -o path")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".pulse-json-", dir=out.parent.resolve()) as tmp:
        staging = Path(tmp)
        staged_out = staging / out.name
        try:
            built = video.render_json(
                deck, args.file, target, staged_out, aspect=HANDLERS[target].aspect, engine=args.voice,
                profile=args.profile or "v11", style=args.style,
                playwright=args.backend == "playwright", shutter_samples=args.shutter_samples,
            )
        except DurationBudgetError as error:
            trace.errors.append(("E0204", str(error)))
            print(f"error[E0204]: {args.file} budget: {error}", file=sys.stderr)
            return 1
        except RuntimeError as error:
            raise ValueError(str(error)) from error
        _evaluate_build(built, args.file, args.strict_eval, aspect=HANDLERS[target].aspect)
        _rebase_staged(built, staging, out)
        if built.ok:
            data = {"source": str(args.file), "evidence": deck.get("evidence", {}), "attachments": args.evidence,
                    "budget": deck.get("budget")}
            _commit_staged(staging, out, out.with_suffix(".manifest.json"), _with_receipt(data, built, built.video_eval))
    _observe_build(trace, built, args.strict_eval)
    print(built.log)
    return int(not built.ok)


def _run(argv, trace) -> int:
    parser = argparse.ArgumentParser(prog="pulse", description="Pulse v1 compiles narrated films and graphic decks. Try pulse catalog or pulse check FILE.pulse.")
    commands = parser.add_subparsers(dest="command", required=True)
    new = commands.add_parser("new", help="create a deck and its companion evidence")
    new.add_argument("--template", choices=("welch3d", "walkthrough", "real_engineering"), required=True)
    new.add_argument("file", type=Path)
    for name, help_text in (("ship", "render and validate a voiced walkthrough and proof card"),
                            ("capture", "record a live E2E journey and ship both outputs")):
        ship = commands.add_parser(name, help=help_text)
        ship.add_argument("file", type=Path, nargs="?", help="narrated .pulse deck (defaults to the E2E file's companion deck)")
        ship.add_argument("--from-e2e", type=Path, metavar="FLOW", required=name == "capture",
                          help="run fresh .pulse, YAML or JSON browser steps and ship both outputs")
        ship.add_argument("-o", "--out", type=Path, help="portrait MP4 path")
        ship.add_argument("--proof", type=Path, help="proof card PNG path")
        ship.add_argument("--drop", metavar="URL", help="upload the validated proof card, video and frame-zero poster")
        ship.add_argument("--asr", action="store_true", help="check every voiced beat with local Whisper")
        if name == "ship":
            ship.add_argument("--refresh-capture", action="store_true", help="record again after the live app changes")
        else:
            ship.set_defaults(refresh_capture=True)
        ship.add_argument("--shutter-samples", type=int, default=1, metavar="N")
    for name, text in (
        ("check", "typecheck a deck"),
        ("trace", "print the effect trace"),
        ("build", "typecheck, then run a handler"),
        ("build-json", "check a JSON deck, render native video and evaluate it"),
        ("render", "alias for build"),
    ):
        sub = commands.add_parser(name, help=text)
        sub.add_argument("file", type=Path)

    preflight = commands.add_parser("check-json", help="check JSON deck evidence, copy and timing without rendering")
    preflight.add_argument("file", type=Path, help="fast-explainer or lowered Pulse deck.json")
    for cmd in ("check-json", "check", "build", "build-json", "render"):
        commands.choices[cmd].add_argument("--evidence", action="append", default=[], metavar="FILE",
                                           help="attach JSON/CSV metrics relative to a JSON deck (repeatable)")
    for cmd in ("check", "check-json"):
        commands.choices[cmd].add_argument("--json", action="store_true", help="print JSON deck diagnostics as JSON")
    commands.choices["check"].add_argument("--profile", choices=["v10", "v11"])
    commands.choices["check"].add_argument("--voice", type=_voice_arg, metavar="VOICE")
    for cmd_name in ("check", "build", "render"):
        commands.choices[cmd_name].add_argument(
            "--auto-tempo", dest="fit_tempo", action="store_true",
            help="estimate legacy deck timing (retired voices cannot render)")
    for cmd_name in ("build", "build-json", "render"):
        make = commands.choices[cmd_name]
        json_only = cmd_name == "build-json"
        make.add_argument("--backend", choices=("playwright",) if json_only else ("playwright", "webgpu", "fframes"),
                          help="browser video, GPU scene shader/video, or a Rust project directory")
        targets = [k for k, v in SUFFIX.items() if v == ".mp4"] if json_only else sorted(SUFFIX) + ["all"]
        make.add_argument("--target", choices=targets, help="handler; default follows the deck aspect")
        make.add_argument("-o", "--out", type=Path)
        make.add_argument("--shutter-samples", type=int, default=1, metavar="N",
                          help="Welch WebGPU shutter samples per output frame, 1..32 (default: 1)")
        make.add_argument("--voice", type=_voice_arg, metavar="VOICE", help="speech backend (default: studio-narrator; also grok:<voice>, ainthony, chatterbox/v4, v2/am_michael, v1/af_heart)")
        make.add_argument("--profile", choices=["v10", "v11"], help="layout margin profile (default v11 for data-viz)")
        make.add_argument("--eval", dest="run_eval", action="store_true", help="score rendered video(s) with video-eval (automatic for JSON)")
        make.add_argument("--strict", dest="strict_eval", action="store_true", help="fail build if video-eval score < 100")

    export = commands.add_parser("export", help="export a timed bundle, editable Bloodshot project or silent Rust project")
    export.add_argument("file", type=Path)
    export.add_argument("--to", choices=["bundle", "fframes", "bloodshot"], default="bundle")
    export.add_argument("directory", type=Path, nargs="?")
    export.add_argument("-o", "--out", type=Path)
    export.add_argument("--target", choices=[k for k, v in SUFFIX.items() if v == ".mp4"])
    export.add_argument("--style", choices=tuple(STYLES))
    export.add_argument("--voice", type=_voice_arg, metavar="VOICE", help="speech backend override (e.g. grok:eve or studio-narrator)")

    for cmd in ("check", "build", "render", "ship", "capture", "export"):
        commands.choices[cmd].add_argument(
            "--internal", action="store_true",
            help="internal .pulse brief with VoxCPM2 Studio Narrator at 1.5x or faster")

    ev = commands.add_parser("eval", help="evaluate video or run report, score, meta",
                             epilog="Also: pulse eval report | score --video clip.mp4 --scores 4/5/5/4/5 | meta")
    ev.add_argument("file", type=Path, help="rendered .mp4 file or .pulse source")
    ev.add_argument("--deck", type=Path, help="optional .pulse source when evaluating an .mp4")
    shape = ev.add_mutually_exclusive_group()
    shape.add_argument("--target", choices=[*DEFAULT_TARGET.values(), "all"],
                       help="render target or expected video shape (all is for .pulse files)")
    shape.add_argument("--aspect", choices=list(DEFAULT_TARGET), help="render or require this aspect (3:4 is 1080x1440)")
    ev.add_argument("--mode", choices=("standard", "proof"), default="standard",
                    help="proof reports the opening hold. Covers may last at most 3 seconds in either mode")
    ev.add_argument("-o", "--out", type=Path, help="optional output path for JSON report or built video")
    ev.add_argument("--profile", choices=["v10", "v11"], help="layout margin profile when building from .pulse")
    ev.add_argument("--strict", action="store_true", help="exit 1 if score < 100")
    ev.add_argument("--json", dest="as_json", action="store_true", help="print raw video-eval JSON receipt")
    ev.add_argument("--no-asr", dest="run_asr", action="store_false", default=None, help="skip local Whisper ASR round-trip gate")
    ev.add_argument("--asr", dest="run_asr", action="store_true", help="force local Whisper ASR round-trip gate")

    asr = commands.add_parser("asr", help="run local Whisper ASR round-trip gate (WER <= 5%%, numeric recall == 100%%)")
    asr.add_argument("file", type=Path, help="synthesized .wav or rendered .mp4 file")
    asr.add_argument("--deck", type=Path, help=".pulse or .deck.json file supplying reference narration")
    asr.add_argument("--text", help="explicit reference narration string")
    asr.add_argument("--backend", help="preferred local Whisper backend (mlx-whisper, whisper-cli, faster-whisper, whisper)")
    asr.add_argument("--model", help="local Whisper model override")
    asr.add_argument("--max-wer", type=float, default=DEFAULT_MAX_WER, help="maximum allowed WER fraction (default 0.05)")
    asr.add_argument("--min-numeric-recall", type=float, default=DEFAULT_MIN_NUMERIC_RECALL, help="minimum numeric entity recall (default 1.0)")
    asr.add_argument("--require-backend", action="store_true", help="fail if no local Whisper binary is installed")
    asr.add_argument("--json", dest="as_json", action="store_true", help="print raw ASR gate JSON receipt")

    watcher = commands.add_parser("watch", help="auto-recheck and rebuild HTML essay preview on save")
    watcher.add_argument("file", type=Path)
    watcher.add_argument("-o", "--out", type=Path, help="output HTML essay path")
    watcher.add_argument("--interval", type=float, default=0.25, help="poll interval in seconds")
    watcher.add_argument("--once", action="store_true", help="run a single check+build cycle and exit")

    pub = commands.add_parser("publish", help="typecheck and publish deck artifact to a drop URL (dry-run by default)")
    pub.add_argument("file", type=Path)
    pub.add_argument("--drop-url", required=True, help="drop endpoint URL")
    pub.add_argument("--target", choices=sorted(SUFFIX), help="target artifact to publish")
    pub.add_argument("--file", dest="artifact", type=Path, help="explicit artifact file to upload")
    pub.add_argument("--text", help="custom caption text for the drop")
    pub.add_argument("--build", dest="auto_build", action="store_true", help="build the target before publishing")
    pub.add_argument("--voice", type=_voice_arg, metavar="VOICE", help="speech backend when building (default: studio-narrator; also grok:<voice>, ainthony, chatterbox/v4, v2/am_michael, v1/af_heart)")
    pub.add_argument("--execute", action="store_true", help="execute the real curl upload (default is dry-run)")

    for cmd in ("check", "check-json", "build", "build-json", "render", "eval", "watch", "publish"):
        commands.choices[cmd].add_argument("--style", choices=tuple(STYLES), help="visual style when compiling a deck")

    demo = commands.add_parser("demo", help="record live pages for product demo beats").add_subparsers(dest="demo_command", required=True)
    record = demo.add_parser("capture", help="run a capture script in headless Chromium, writing PNG states and selectors.json")
    record.add_argument("file", type=Path, help=".pulse file with capture blocks, or a .yaml or .json script")
    record.add_argument("-o", "--out", type=Path, help="folder that holds one subfolder per capture (default: captures/ beside the script)")
    inspect = demo.add_parser("inspect", help="list the states and targets a capture recorded")
    inspect.add_argument("file", type=Path, help="selectors.json or the folder that holds it")

    gpu = commands.add_parser("webgpu", help="compile Pulse scenes to WGSL or render a silent MP4")
    gpu.add_argument("file", type=Path)
    gpu.add_argument("-o", "--out", type=Path, required=True, help="output .wgsl or .mp4")
    gpu.add_argument("--width", type=int, default=1080)
    gpu.add_argument("--height", type=int, default=1440)
    gpu.add_argument("--fps", type=int, default=60)
    gpu.add_argument("--crf", type=int, default=16)
    gpu.add_argument("--font-dir", type=Path, help="directory containing regular.ttf, bold.ttf, italic.ttf, black.ttf")

    doc = commands.add_parser("doctor", help="check local tools, Bloodshot compatibility and speech keys")
    doc.add_argument("--json", action="store_true", help="print machine-readable JSON output")
    commands.add_parser("targets", help="list handlers and the effects they handle")
    # Keep FILE and DIRECTORY together for argparse's optional positional.
    if argv[:1] == ["export"] and "--to" in argv:
        i = argv.index("--to")
        argv = ["export", *argv[i:i+2], *argv[1:i], *argv[i+2:]]
    args = parser.parse_args(argv)
    if args.command in ("capture", "ship"):
        if args.file is None:
            if not args.from_e2e:
                commands.choices["ship"].error("supply a deck or --from-e2e FLOW")
            source = args.from_e2e
            args.file = source if source.suffix == ".pulse" else source.with_name(source.stem.removesuffix(".e2e") + ".pulse")
        if not args.file.is_file():
            raise ValueError(f"missing narration deck {args.file}, supply a .pulse file alongside --from-e2e")
        args.command = "ship"
    if args.command == "new":
        if args.template == "walkthrough":
            from .walkthrough import scaffold
        elif args.template == "real_engineering":
            from .documentary import scaffold
        else:
            from .welch3d import scaffold
        try:
            companion = scaffold(args.file)
        except (OSError, ValueError) as error:
            print(f"error: {error}", file=sys.stderr)
            return 1
        print(f"Created {args.file} and {companion}")
        return 0
    if args.command == "doctor":
        from .doctor import format_doctor, run_doctor
        ok, checks = run_doctor()
        print(format_doctor(checks, as_json=args.json, overall_ok=ok))
        return 0 if ok else 1
    if args.command == "export":
        if args.directory and args.out:
            export.error("specify the output directory once")
        if args.directory and args.directory.suffix == ".pulse" and args.file.suffix != ".pulse":
            args.file, args.directory = args.directory, args.file
        args.backend = args.to
    if trace:
        trace.path = getattr(args, "deck", None) or args.file
        trace.backend = getattr(args, "backend", None) or getattr(args, "target", None) or {"check": "checker", "eval": "video-eval"}.get(args.command)

    if args.command == "targets":
        for name, cls in sorted(HANDLERS.items()):
            print(f"{name:<10} {cls.summary:<44} handles {' '.join(sorted(cls.handles))}")
        return 0

    try:
        if getattr(args, "internal", False):
            if args.file.suffix.lower() == ".json" or getattr(args, "backend", None) in ("webgpu", "fframes"):
                raise ValueError("--internal requires a narrated .pulse deck and a speech-capable backend")
            if getattr(args, "voice", None) or getattr(args, "fit_tempo", False) or getattr(args, "target", None) == "all":
                raise ValueError("--internal selects Studio Narrator and its tempo for a single video target")
        if args.command in ("check-json", "build-json", "check", "build", "render"):
            if args.command.endswith("-json") or args.file.suffix.lower() == ".json":
                if getattr(args, "fit_tempo", False):
                    raise ValueError("--auto-tempo requires a .pulse deck")
                return _json_command(args, trace)
            if args.evidence or getattr(args, "json", False):
                raise ValueError("--evidence and --json require a JSON deck")

        if args.command == "ship":
            return _ship(args, trace)

        if args.command == "demo":
            if args.demo_command == "inspect":
                print(describe(args.file))
                return 0
            scripts = load_scripts(args.file)
            for path in capture_all(scripts, args.out or args.file.parent / "captures", cwd=args.file.resolve().parent,
                                    plates=True):
                print(describe(path))
                print(f"ok=1 manifest={path}")
            return 0

        if args.command == "check":
            from .parser import parse
            from .syntax import Pulse
            from .webgpu_compiler import check_scenes
            program = parse(args.file.read_text())
            if program.deck and any(isinstance(s, Pulse) and s.kind == "scene" for s in program.deck.stmts):
                scenes = check_scenes(program)
                print(f"ok=1 scenes={len(scenes)} seconds={sum(s.seconds for s in scenes):g}")
                return 0

        if args.command == "export":
            deck, built, warnings = build(args.file, args.target, args.directory or args.out,
                                          engine=args.voice, style=args.style, backend=args.backend,
                                          trace=trace, internal=args.internal)
            if warnings:
                print(warnings, file=sys.stderr)
            print(built.log)
            return 0
        if args.command in ("build", "render"):
            if not 1 <= args.shutter_samples <= 32:
                raise ValueError("--shutter-samples must be in 1..32")
            if args.shutter_samples != 1 and (args.backend in ("fframes", "webgpu") or args.target == "all"):
                raise ValueError("--shutter-samples requires a single welch3d browser video")
        if args.command in ("build", "render") and args.backend in ("webgpu", "fframes"):
            if args.target and SUFFIX.get(args.target) != ".mp4":
                raise ValueError(f"{args.backend} requires a single video target")
            if args.backend == "webgpu":
                from .geometry import ASPECT_DIMS
                if args.run_eval or args.strict_eval or args.voice or args.style or args.fit_tempo:
                    raise ValueError("webgpu supports silent GPU scene decks only")
                args.width, args.height = ASPECT_DIMS[HANDLERS[args.target or "portrait"].aspect]
                args.out = args.out or args.file.with_suffix(".mp4")
                args.fps, args.crf, args.font_dir = 60, 16, None
                args.command = "webgpu"
        if args.command == "webgpu":
            from .webgpu_compiler import Compiled, compile_beat
            from .webgpu_renderer import render_video
            try:
                if args.file.suffix == ".wgsl":
                    if args.out.suffix != ".mp4":
                        gpu.error("a compiled shader needs .mp4 output")
                    program = Compiled.read(args.file)
                else:
                    program = compile_beat(args.file.read_text(), args.width, args.height, font_dir=args.font_dir)
                if args.out.suffix == ".wgsl":
                    program.write(args.out)
                    print(f"compiled {program.seconds:g}s to {args.out}")
                elif args.out.suffix == ".mp4":
                    print(json.dumps(render_video(program, args.out, args.fps, args.crf)))
                else:
                    gpu.error("expected .wgsl or .mp4 output")
            except (ValueError, OSError, ImportError, subprocess.CalledProcessError) as exc:
                print(f"webgpu: {exc}", file=sys.stderr)
                return 1
            return 0
        if args.command in ("build", "render"):
            base = args.file.resolve().parent
            capture_all(load_scripts(args.file, optional=True), base / "captures", cwd=base, cached=True, plates=True)
            if args.target == "all":
                deck, results, warnings = build_all(
                    args.file,
                    args.out,
                    args.voice,
                    profile=args.profile, style=args.style,
                    run_eval=args.run_eval,
                    strict_eval=args.strict_eval,
                    fit_tempo=args.fit_tempo, trace=trace, backend=args.backend,
                )
                if warnings:
                    print(warnings, file=sys.stderr)
                print(summary(deck))
                for built in results:
                    _observe_build(trace, built, args.strict_eval)
                    print(built.log if built.log or not built.ok else f"ok=1 {built.target}={built.path}")
                return 0 if all(b.ok for b in results) else 1
            deck, built, warnings = build(
                args.file,
                args.target,
                args.out,
                args.voice,
                profile=args.profile, style=args.style,
                run_eval=args.run_eval,
                strict_eval=args.strict_eval,
                fit_tempo=args.fit_tempo, trace=trace, backend=args.backend,
                shutter_samples=args.shutter_samples, internal=args.internal,
            )
            if warnings:
                print(warnings, file=sys.stderr)
            _observe_build(trace, built, args.strict_eval)
            print(summary(deck))
            print(built.log if built.log or not built.ok else f"ok=1 {built.target}={built.path}")
            return 0 if built.ok else 1

        if args.command == "eval":
            target = DEFAULT_TARGET[args.aspect] if args.aspect else args.target
            if args.file.suffix.lower() == ".pulse":
                targets = DEFAULT_TARGET.values() if target == "all" else (target,)
                receipts: list[EvalReceipt] = []
                for tgt in targets:
                    _, built, warnings = build(
                        args.file,
                        tgt,
                        args.out if len(targets) == 1 else None,
                        profile=args.profile, style=args.style,
                        run_eval=True,
                        eval_mode=args.mode,
                        strict_eval=args.strict, trace=trace,
                    )
                    if warnings:
                        print(warnings, file=sys.stderr)
                    _observe_build(trace, built, True)
                    if not built.video_eval:
                        print(built.log or "error: no video evaluation receipt", file=sys.stderr)
                        return 1
                    receipts.append(built.video_eval)
                if args.as_json:
                    print(json.dumps([r.raw for r in receipts] if len(receipts) > 1 else receipts[0].raw, indent=2))
                else:
                    for rec in receipts:
                        print(rec.summary_line())
                return 0 if all(r.ok for r in receipts) else 1

            if target == "all":
                raise ValueError("--target all requires a .pulse file")
            eval_kwargs = {"deck": args.deck, "output": args.out, "strict": args.strict,
                           "mode": args.mode, "aspect": HANDLERS[target].aspect if target else None}
            if args.run_asr is not None:
                eval_kwargs["run_asr"] = args.run_asr
            receipt = evaluate_video(args.file, **eval_kwargs)
            trace.evaluation(receipt)
            if args.as_json:
                print(json.dumps(receipt.raw if receipt.raw else {"error": receipt.error}, indent=2))
            else:
                print(receipt.summary_line())
                if receipt.asr and receipt.asr.errors:
                    for err in receipt.asr.errors:
                        print(f"error: {err}", file=sys.stderr)
                elif receipt.asr and receipt.asr.warnings:
                    for warn in receipt.asr.warnings:
                        print(f"warning: {warn}", file=sys.stderr)
            return 0 if receipt.ok else 1

        if args.command == "asr":
            ref_text = args.text
            if ref_text is None and args.deck is not None:
                ref_text = extract_reference_script(args.deck)
            elif ref_text is None:
                sibling = args.file.with_suffix(".deck.json")
                if sibling.is_file():
                    ref_text = extract_reference_script(sibling)
                else:
                    print("error: provide --deck <file.pulse|.deck.json> or --text <reference>", file=sys.stderr)
                    return 1
            res = run_asr_gate(
                args.file,
                ref_text,
                preferred_backend=args.backend,
                model=args.model,
                max_wer=args.max_wer,
                min_numeric_recall=args.min_numeric_recall,
                require_backend=args.require_backend,
            )
            if args.as_json:
                print(json.dumps(res.to_dict(), indent=2))
            else:
                print(res.summary_line())
                for err in res.errors:
                    print(f"error: {err}", file=sys.stderr)
                for warn in res.warnings:
                    print(f"warning: {warn}", file=sys.stderr)
            return 0 if res.ok else 1

        if args.command == "watch":
            return watch(args.file, args.out, interval=args.interval, once=args.once, style=args.style)

        if args.command == "publish":
            deck, built, warnings = publish_deck(
                args.file,
                drop_url=args.drop_url,
                target=args.target,
                artifact=args.artifact,
                text=args.text,
                execute=args.execute,
                auto_build=args.auto_build, style=args.style,
                engine=args.voice,
            )
            if warnings:
                print(warnings, file=sys.stderr)
            print(summary(deck))
            print(built.log)
            return 0 if built.ok else 1

        deck, warnings = compile_file(
            args.file, getattr(args, "voice", None), getattr(args, "profile", None), getattr(args, "style", None),
            getattr(args, "fit_tempo", False), trace=trace, internal=getattr(args, "internal", False)
        )
        if warnings:
            print(warnings, file=sys.stderr)
        if args.command == "trace":
            print("\n".join(run(deck, HANDLERS["dry"]())))
        print(summary(deck))
        return 0
    except PulseError as error:
        if trace:
            trace.diagnostics(error.diagnostics)
        source = trace.source if trace and trace.source is not None else args.file.read_text()
        print(render(error.diagnostics, source, str(args.file)), file=sys.stderr)
        return 1
    except CaptureError as error:
        print(f"error[E0802]: {error}", file=sys.stderr)
        return 1
    except RuntimeError as error:
        if args.command != "ship":
            raise
        if trace:
            trace.errors.append(("SHIP", str(error)))
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
