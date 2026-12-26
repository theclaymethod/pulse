from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from . import pages, publish, video  # noqa: F401  (registers handlers)
from .asr_gate import (
    DEFAULT_MAX_WER,
    DEFAULT_MIN_NUMERIC_RECALL,
    extract_reference_script,
    run_asr_gate,
)
from .audio import MUSIC_CHOICES, VOICE_CHOICES
from .checker import check
from .diagnostics import BeatError, render
from .effects import HANDLERS, run
from .eval_runner import EvalReceipt, evaluate_video
from .ir import DeckIR
from .styles import STYLES

SUFFIX = {
    "square": ".mp4",
    "reel": ".mp4",
    "landscape": ".mp4",
    "wide": ".mp4",
    "essay": ".html",
    "sheet": ".pdf",
}
ALL_TARGETS = ("square", "reel", "landscape", "essay", "sheet")
DEFAULT_TARGET = {"1:1": "square", "9:16": "reel", "16:9": "landscape"}


def compile_file(path: Path, engine: str | None = None, profile: str | None = None, style: str | None = None,
                 fit_tempo: bool = False) -> tuple[DeckIR, str]:
    """Returns the checked deck and any rendered warnings. Raises BeatError on a type error."""
    source = path.read_text()
    deck, warnings = check(source, path.resolve().parent, engine=engine, profile=profile, style=style, fit_tempo=fit_tempo)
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
    grounded = sum(b.grounded for b in deck.beats)
    return (f"ok=1 deck={deck.hash} beats={len(deck.beats)} est_seconds={deck.seconds:.1f} wpm={deck.wpm} tempo={deck.tempo:g}x "
            f"evidence={grounded}/{len(deck.beats)} claims_caveated={len(deck.claims)} effects={','.join(sorted(deck.effects))}")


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
    music: str | None = None,
    profile: str | None = None,
    style: str | None = None,
    run_eval: bool = False,
    strict_eval: bool = False,
    fit_tempo: bool = False,
):
    deck, warnings = compile_file(path, engine, profile, style, fit_tempo)
    target = target or (deck.emits[0] if deck.emits else DEFAULT_TARGET[deck.aspect])
    out = _target_out(path, target, out, multi=False)
    built = _build_target(deck, path, target, out, engine, music, profile, style, run_eval, strict_eval)
    return deck, built, warnings


def _build_target(deck, path, target, out, engine, music, profile, style, run_eval, strict_eval):
    cls = HANDLERS[target]
    if issubclass(cls, video.Video):
        handler = cls(out, engine=engine, profile=profile, music=music, style=style)
    else:
        handler = cls(out, style=style)
    built = run(deck, handler)
    if style:
        built.receipt["style"] = style
    eval_receipt = None
    if run_eval and built.ok and issubclass(cls, video.Video) and built.path.is_file():
        eval_receipt = evaluate_video(built.path, deck=path, strict=strict_eval)
        built.receipt["video_eval_score"] = str(eval_receipt.score)
        built.log = (built.log + "\n" + eval_receipt.summary_line()).strip()
        if strict_eval and not eval_receipt.ok:
            built.ok = False
        if eval_receipt.report_path:
            built.files["eval"] = eval_receipt.report_path
    out.with_suffix(".manifest.json").write_text(json.dumps(manifest(deck, built, eval_receipt), indent=1))
    return built


def build_all(
    path: Path,
    out: Path | None = None,
    engine: str | None = None,
    *,
    music: str | None = None,
    profile: str | None = None,
    style: str | None = None,
    run_eval: bool = False,
    strict_eval: bool = False,
    fit_tempo: bool = False,
):
    deck, warnings = compile_file(path, engine, profile, style, fit_tempo)
    results = []
    for target in ALL_TARGETS:
        target_out = _target_out(path, target, out, multi=True)
        built = _build_target(deck, path, target, target_out, engine, music, profile, style, run_eval, strict_eval)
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
                except BeatError as error:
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
    music: str | None = None,
    runner=None,
    style: str | None = None,
):
    deck, warnings = compile_file(path, engine, style=style)
    chosen_target = target or (deck.emits[0] if deck.emits else DEFAULT_TARGET[deck.aspect])
    chosen_artifact = artifact or _target_out(path, chosen_target, None, multi=False)
    if artifact is None and (auto_build or (execute and not chosen_artifact.is_file())):
        _, built_target, _ = build(path, chosen_target, chosen_artifact, engine=engine, music=music, style=style)
        if not built_target.ok:
            return deck, built_target, warnings
    kwargs = {"drop_url": drop_url, "artifact": chosen_artifact, "text": text, "execute": execute}
    if runner is not None:
        kwargs["runner"] = runner
    handler = publish.PublishDrop(**kwargs)
    built = run(deck, handler)
    manifest_path = path.with_name(f"{path.stem}.publish.manifest.json")
    manifest_path.write_text(json.dumps(manifest(deck, built), indent=1))
    return deck, built, warnings


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="beat", description="Beat: a typed language for fast visual explanation.")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, text in (
        ("check", "typecheck a deck"),
        ("trace", "print the effect trace"),
        ("build", "typecheck, then run a handler"),
        ("render", "alias for build"),
    ):
        sub = commands.add_parser(name, help=text)
        sub.add_argument("file", type=Path)

    commands.choices["check"].add_argument("--profile", choices=["v10", "v11"])
    commands.choices["check"].add_argument("--voice", choices=list(VOICE_CHOICES))
    for cmd_name in ("check", "build", "render"):
        commands.choices[cmd_name].add_argument(
            "--auto-tempo", dest="fit_tempo", action="store_true",
            help="replace the deck's qwen3 tempo with the 1.35x..2.05x value that best fits 220-245 wpm and every line budget")
    for cmd_name in ("build", "render"):
        make = commands.choices[cmd_name]
        make.add_argument("--target", choices=sorted(SUFFIX) + ["all"], help="handler; default follows the deck aspect")
        make.add_argument("-o", "--out", type=Path)
        make.add_argument("--voice", choices=list(VOICE_CHOICES), help="speech backend (default: studio-narrator; ranked: studio-narrator > ainthony > chatterbox/v4 > v2/am_michael > v1/af_heart; qwen3 opt-in)")
        make.add_argument("--music", choices=list(MUSIC_CHOICES), help="music bed preset (ranked: m3 > m1 > m2, or none)")
        make.add_argument("--profile", choices=["v10", "v11"], help="layout margin profile (default v11 for data-viz)")
        make.add_argument("--eval", dest="run_eval", action="store_true", help="score rendered video(s) with video-eval")
        make.add_argument("--strict", dest="strict_eval", action="store_true", help="fail build if video-eval score < 100")

    ev = commands.add_parser("eval", help="score a rendered MP4 (or build+score a .beat deck) with video-eval")
    ev.add_argument("file", type=Path, help="rendered .mp4 file or .beat source")
    ev.add_argument("--deck", type=Path, help="optional .beat source when evaluating an .mp4")
    ev.add_argument("--target", choices=["square", "reel", "landscape", "all"], help="target when given a .beat file")
    ev.add_argument("-o", "--out", type=Path, help="optional output path for JSON report or built video")
    ev.add_argument("--profile", choices=["v10", "v11"], help="layout margin profile when building from .beat")
    ev.add_argument("--strict", action="store_true", help="exit 1 if score < 100")
    ev.add_argument("--json", dest="as_json", action="store_true", help="print raw video-eval JSON receipt")
    ev.add_argument("--no-asr", dest="run_asr", action="store_false", default=None, help="skip local Whisper ASR round-trip gate")
    ev.add_argument("--asr", dest="run_asr", action="store_true", help="force local Whisper ASR round-trip gate")

    asr = commands.add_parser("asr", help="run local Whisper ASR round-trip gate (WER <= 5%%, numeric recall == 100%%)")
    asr.add_argument("file", type=Path, help="synthesized .wav or rendered .mp4 file")
    asr.add_argument("--deck", type=Path, help=".beat or .deck.json file supplying reference narration")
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
    pub.add_argument("--voice", choices=list(VOICE_CHOICES), help="speech backend when building (default: studio-narrator; ranked: studio-narrator > ainthony > chatterbox/v4 > v2/am_michael > v1/af_heart; qwen3 opt-in)")
    pub.add_argument("--music", choices=list(MUSIC_CHOICES), help="music bed preset when building (ranked: m3 > m1 > m2, or none)")
    pub.add_argument("--execute", action="store_true", help="execute the real curl upload (default is dry-run)")

    for cmd in ("check", "build", "render", "eval", "watch", "publish"):
        commands.choices[cmd].add_argument("--style", choices=tuple(STYLES), help="visual style when compiling a deck")

    gpu = commands.add_parser("webgpu", help="compile Beat scenes to WGSL or render a silent MP4")
    gpu.add_argument("file", type=Path)
    gpu.add_argument("-o", "--out", type=Path, required=True, help="output .wgsl or .mp4")
    gpu.add_argument("--width", type=int, default=1080)
    gpu.add_argument("--height", type=int, default=1440)
    gpu.add_argument("--fps", type=int, default=60)
    gpu.add_argument("--crf", type=int, default=16)
    gpu.add_argument("--font-dir", type=Path, help="directory containing regular.ttf, bold.ttf, italic.ttf, black.ttf")

    commands.add_parser("targets", help="list handlers and the effects they handle")
    args = parser.parse_args(argv)

    if args.command == "targets":
        for name, cls in sorted(HANDLERS.items()):
            print(f"{name:<10} {cls.summary:<44} handles {' '.join(sorted(cls.handles))}")
        return 0

    try:
        if args.command == "check":
            from .parser import parse
            from .syntax import Beat
            from .webgpu_compiler import check_scenes
            program = parse(args.file.read_text())
            if program.deck and any(isinstance(s, Beat) and s.kind == "scene" for s in program.deck.stmts):
                scenes = check_scenes(program)
                print(f"ok=1 scenes={len(scenes)} seconds={sum(s.seconds for s in scenes):g}")
                return 0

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
            if args.target == "all":
                deck, results, warnings = build_all(
                    args.file,
                    args.out,
                    args.voice,
                    music=args.music,
                    profile=args.profile, style=args.style,
                    run_eval=args.run_eval,
                    strict_eval=args.strict_eval,
                    fit_tempo=args.fit_tempo,
                )
                if warnings:
                    print(warnings, file=sys.stderr)
                print(summary(deck))
                for built in results:
                    print(built.log if built.log or not built.ok else f"ok=1 {built.target}={built.path}")
                return 0 if all(b.ok for b in results) else 1
            deck, built, warnings = build(
                args.file,
                args.target,
                args.out,
                args.voice,
                music=args.music,
                profile=args.profile, style=args.style,
                run_eval=args.run_eval,
                strict_eval=args.strict_eval,
                fit_tempo=args.fit_tempo,
            )
            if warnings:
                print(warnings, file=sys.stderr)
            print(summary(deck))
            print(built.log if built.log or not built.ok else f"ok=1 {built.target}={built.path}")
            return 0 if built.ok else 1

        if args.command == "eval":
            if args.file.suffix.lower() == ".beat":
                targets = ("square", "reel", "landscape") if args.target == "all" else (args.target,)
                receipts: list[EvalReceipt] = []
                for tgt in targets:
                    _, built, warnings = build(
                        args.file,
                        tgt,
                        args.out if len(targets) == 1 else None,
                        profile=args.profile, style=args.style,
                        run_eval=True,
                        strict_eval=args.strict,
                    )
                    if warnings:
                        print(warnings, file=sys.stderr)
                    if not built.path.is_file():
                        print(built.log, file=sys.stderr)
                        return 1
                    report = built.files.get("eval")
                    if report and Path(report).is_file():
                        data = json.loads(Path(report).read_text())
                        rec = EvalReceipt(
                            video=built.path,
                            score=int(data.get("score", 0)),
                            ok=(int(data.get("score", 0)) == 100) if args.strict else built.ok,
                            aspect=str(data.get("stream", {}).get("aspect", "")),
                            fps=float(data.get("stream", {}).get("fps", 0.0)),
                            decode_errors=int(data.get("picture", {}).get("decode_errors", 0)),
                            black_frames=int(data.get("picture", {}).get("black_frames", 0)),
                            cyan_pixels=int(data.get("picture", {}).get("cyan_pixels", 0)),
                            lufs=(data.get("audio") or {}).get("lufs"),
                            true_peak_dbtp=(data.get("audio") or {}).get("true_peak_dbtp"),
                            failed_checks=[k for k, v in data.get("checks", {}).items() if not v],
                            failed_review=[k for k, v in data.get("review", {}).items() if not v],
                            raw=data,
                            report_path=Path(report),
                        )
                        receipts.append(rec)
                if args.as_json:
                    print(json.dumps([r.raw for r in receipts] if len(receipts) > 1 else receipts[0].raw, indent=2))
                else:
                    for rec in receipts:
                        print(rec.summary_line())
                return 0 if all(r.ok for r in receipts) else 1

            eval_kwargs = {"deck": args.deck, "output": args.out, "strict": args.strict}
            if args.run_asr is not None:
                eval_kwargs["run_asr"] = args.run_asr
            receipt = evaluate_video(args.file, **eval_kwargs)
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
                    print("error: provide --deck <file.beat|.deck.json> or --text <reference>", file=sys.stderr)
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
                music=args.music,
            )
            if warnings:
                print(warnings, file=sys.stderr)
            print(summary(deck))
            print(built.log)
            return 0 if built.ok else 1

        deck, warnings = compile_file(
            args.file, getattr(args, "voice", None), getattr(args, "profile", None), getattr(args, "style", None),
            getattr(args, "fit_tempo", False)
        )
        if warnings:
            print(warnings, file=sys.stderr)
        if args.command == "trace":
            print("\n".join(run(deck, HANDLERS["dry"]())))
        print(summary(deck))
        return 0
    except BeatError as error:
        print(render(error.diagnostics, args.file.read_text(), str(args.file)), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
