from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from . import pages, publish, video  # noqa: F401  (registers handlers)
from .checker import check
from .diagnostics import BeatError, render
from .effects import HANDLERS, run
from .ir import DeckIR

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


def compile_file(path: Path) -> tuple[DeckIR, str]:
    """Returns the checked deck and any rendered warnings. Raises BeatError on a type error."""
    source = path.read_text()
    deck, warnings = check(source, path.resolve().parent)
    return deck, render(warnings, source, str(path)) if warnings else ""


def manifest(deck: DeckIR, built=None) -> dict:
    data = {
        "deck": deck.hash, "title": deck.title, "seconds": deck.seconds, "wpm": deck.wpm,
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
    return data


def summary(deck: DeckIR) -> str:
    grounded = sum(b.grounded for b in deck.beats)
    return (f"ok=1 deck={deck.hash} beats={len(deck.beats)} est_seconds={deck.seconds:.1f} wpm={deck.wpm} "
            f"evidence={grounded}/{len(deck.beats)} claims_caveated={len(deck.claims)} effects={','.join(sorted(deck.effects))}")


def _target_out(path: Path, target: str, out: Path | None, multi: bool) -> Path:
    if out is None:
        return path.with_name(f"{path.stem}.{target}{SUFFIX[target]}")
    if multi:
        out_dir = out if out.suffix == "" else out.parent
        return out_dir / f"{path.stem}.{target}{SUFFIX[target]}"
    return out


def build(path: Path, target: str | None, out: Path | None, engine: str | None = None):
    deck, warnings = compile_file(path)
    target = target or (deck.emits[0] if deck.emits else DEFAULT_TARGET[deck.aspect])
    out = _target_out(path, target, out, multi=False)
    cls = HANDLERS[target]
    handler = cls(out, engine=engine) if issubclass(cls, video.Video) else cls(out)
    built = run(deck, handler)
    out.with_suffix(".manifest.json").write_text(json.dumps(manifest(deck, built), indent=1))
    return deck, built, warnings


def build_all(path: Path, out: Path | None = None, engine: str | None = None):
    deck, warnings = compile_file(path)
    results = []
    for target in ALL_TARGETS:
        target_out = _target_out(path, target, out, multi=True)
        cls = HANDLERS[target]
        handler = cls(target_out, engine=engine) if issubclass(cls, video.Video) else cls(target_out)
        built = run(deck, handler)
        target_out.with_suffix(".manifest.json").write_text(json.dumps(manifest(deck, built), indent=1))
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
                    deck, built, warnings = build(path, "essay", target_out)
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
    runner=None,
):
    deck, warnings = compile_file(path)
    chosen_target = target or (deck.emits[0] if deck.emits else DEFAULT_TARGET[deck.aspect])
    chosen_artifact = artifact or _target_out(path, chosen_target, None, multi=False)
    if artifact is None and (auto_build or (execute and not chosen_artifact.is_file())):
        _, built_target, _ = build(path, chosen_target, chosen_artifact, engine=engine)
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
    for name, text in (("check", "typecheck a deck"), ("trace", "print the effect trace"), ("build", "typecheck, then run a handler")):
        sub = commands.add_parser(name, help=text)
        sub.add_argument("file", type=Path)

    make = commands.choices["build"]
    make.add_argument("--target", choices=sorted(SUFFIX) + ["all"], help="handler; default follows the deck aspect")
    make.add_argument("-o", "--out", type=Path)
    make.add_argument("--voice", choices=["kokoro", "say"], help="speech engine for video targets")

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
    pub.add_argument("--voice", choices=["kokoro", "say"], help="speech engine when building")
    pub.add_argument("--execute", action="store_true", help="execute the real curl upload (default is dry-run)")

    commands.add_parser("targets", help="list handlers and the effects they handle")
    args = parser.parse_args(argv)

    if args.command == "targets":
        for name, cls in sorted(HANDLERS.items()):
            print(f"{name:<10} {cls.summary:<44} handles {' '.join(sorted(cls.handles))}")
        return 0

    try:
        if args.command == "build":
            if args.target == "all":
                deck, results, warnings = build_all(args.file, args.out, args.voice)
                if warnings:
                    print(warnings, file=sys.stderr)
                print(summary(deck))
                for built in results:
                    print(built.log if built.receipt or not built.ok else f"ok=1 {built.target}={built.path}")
                return 0 if all(b.ok for b in results) else 1
            deck, built, warnings = build(args.file, args.target, args.out, args.voice)
            if warnings:
                print(warnings, file=sys.stderr)
            print(summary(deck))
            print(built.log if built.receipt or not built.ok else f"ok=1 {built.target}={built.path}")
            return 0 if built.ok else 1

        if args.command == "watch":
            return watch(args.file, args.out, interval=args.interval, once=args.once)

        if args.command == "publish":
            deck, built, warnings = publish_deck(
                args.file,
                drop_url=args.drop_url,
                target=args.target,
                artifact=args.artifact,
                text=args.text,
                execute=args.execute,
                auto_build=args.auto_build,
                engine=args.voice,
            )
            if warnings:
                print(warnings, file=sys.stderr)
            print(summary(deck))
            print(built.log)
            return 0 if built.ok else 1

        deck, warnings = compile_file(args.file)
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
