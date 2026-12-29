"""Local CLI observations and the separate, explicit owner review ledger."""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from . import syntax as s
from .diagnostics import PulseError
from .ir import ALL_KINDS, DeckIR
from .kinetic import PRIMITIVES
from .parser import parse

AXES = ("Hook", "Type&Motion", "Voice", "Pacing", "Visuals")
COMMANDS = ("check", "check-json", "build", "build-json", "render", "eval", "export", "ship", "capture")
ACTIONS = ("report", "score", "meta")


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def log_path() -> Path | None:
    override = os.getenv("PULSE_EVAL_LOG")
    if override is not None:
        return None if override.lower() in ("", "off", "0", "false") else Path(override).expanduser()
    if "pytest" in sys.modules or "PYTEST_CURRENT_TEST" in os.environ:
        return None
    return Path.home() / ".pulse/evals/traces.jsonl"


def scores_path() -> Path | None:
    log = log_path()
    if log is None and ("pytest" in sys.modules or "PYTEST_CURRENT_TEST" in os.environ):
        return None
    return (log.parent if log else Path.home() / ".pulse/evals") / "owner_scores.jsonl"


def _rows(lines):
    for line in lines:
        try:
            row = json.loads(line)
        except (ValueError, UnicodeError):
            continue
        if isinstance(row, dict):
            yield row


def read(path: Path | None):
    if path is None:
        return
    try:
        with path.open("rb") as stream:
            yield from _rows(stream)
    except FileNotFoundError:
        return


def _backwards(stream):
    """Find the last matching attempt without loading a growing log into memory."""
    pos, suffix = stream.seek(0, 2), b""
    while pos:
        size = min(pos, 8192)
        pos -= size
        stream.seek(pos)
        parts = (stream.read(size) + suffix).split(b"\n")
        suffix = parts[0]
        yield from reversed(parts[1:])
    yield suffix


def session(row):
    command = row.get("command")
    return ("build" if command == "render" else command, row.get("path_hash") or row.get("file_hash"))


def append(path: Path, row: dict):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with os.fdopen(os.open(path, os.O_RDWR | os.O_CREAT | os.O_APPEND, 0o600), "a+b") as stream:
        # Serialize the read and append together. Closing releases the lock after flush.
        fcntl.flock(stream, fcntl.LOCK_EX)
        if row.get("path_hash"):
            for prev in _rows(_backwards(stream)):
                if session(prev) == session(row):
                    if prev.get("success") is False and type(prev.get("attempt_index")) is int:
                        row["attempt_index"] = prev["attempt_index"] + 1
                    break
        if stream.seek(0, 2):
            stream.seek(-1, 2)
            if stream.read(1) != b"\n":
                stream.write(b"\n")
        stream.write(json.dumps(row, separators=(",", ":")).encode() + b"\n")


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def file_digest(path):
    try:
        with path.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest()
    except OSError:
        return None


def source_info(source, locations=()):
    """Recover vocabulary even for a deck rejected after parsing."""
    try:
        deck = parse(source).deck
    except PulseError:
        deck = None
    stmts = deck.stmts if deck else []
    beats = [stmt for stmt in stmts if isinstance(stmt, s.Pulse)]
    names = {b.kind for b in beats if b.kind in ALL_KINDS}
    for b in beats:
        for prop in b.props:
            if prop.name == "motion" and prop.items:
                first = prop.items[0]
                name = first.path[0] if isinstance(first, s.Ref) else getattr(first, "name", None)
                if name in PRIMITIVES:
                    names.add(name)
    voice = next((n.name for n in reversed(stmts) if isinstance(n, s.Voice)), None)
    sites = set()
    for location in locations:
        stmt = next((n for n in reversed(stmts) if (n.span.line, n.span.col) <= location), None)
        if isinstance(stmt, s.Pulse):
            sites.add(stmt.kind)
    return len(beats), names, voice, sorted(sites)


@dataclass
class Trace:
    command: str
    path: Path | None = None
    backend: str | None = None
    source: str | None = None
    deck: DeckIR | None = None
    locations: list[tuple[int, int]] = field(default_factory=list)
    errors: list[tuple[str, str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    videos: list[tuple[Path, str, str | None]] = field(default_factory=list)
    started: float = field(default_factory=time.perf_counter)

    def diagnostics(self, diagnostics):
        for d in diagnostics:
            if d.severity == "error":
                self.errors.append((d.code, d.message))
                self.locations.append((d.span.line, d.span.col))
            else:
                self.warnings.append(f"{d.code} {d.message}")

    def evaluation(self, receipt, strict=True):
        failures = receipt.failed_checks + receipt.failed_review
        if not receipt.ok and strict:
            self.errors.append(("VIDEO_EVAL", receipt.error or ", ".join(failures) or f"score {receipt.score}/100"))
        else:
            self.warnings.extend(f"VIDEO_EVAL {name}" for name in failures)
            if receipt.error:
                self.warnings.append(f"VIDEO_EVAL {receipt.error}")

    def finish(self, status):
        # Observations must never mask a compiler error or invalidate a good build.
        try:
            log = log_path()
            if log:
                append(log, self.row(status))
        except Exception:
            pass

    def row(self, status):
        duration = round((time.perf_counter() - self.started) * 1000, 2)
        count, names, content, sites = 0, set(), None, []
        if self.path:
            if self.source is None and self.path.is_file():
                if self.path.suffix.lower() == ".pulse":
                    try:
                        self.source = self.path.read_text()
                    except (OSError, UnicodeError):
                        pass
                else:
                    content = file_digest(self.path)
            if self.source is not None:
                content = digest(self.source)
                if self.deck is None:
                    count, names, _, sites = source_info(self.source, self.locations)
        if self.deck is not None:
            count = len(self.deck.beats)
            names = {b.kind for b in self.deck.beats} | {m.kind for b in self.deck.beats for m in b.motion}
        if status and not self.errors:
            self.errors.append(("CLI_FAILURE", "command failed"))
        videos = [dict(video_hash=value, backend=target, voice=voice)
                  for path, target, voice in self.videos if (value := file_digest(path))]
        return dict(ts=now(), command=self.command, file_hash=content, videos=videos,
                    path_hash=digest(str(self.path.resolve())) if self.path else None,
                    success=status == 0, duration_ms=duration, error_codes=[c for c, _ in self.errors],
                    error_messages=[msg[:240] for _, msg in self.errors],
                    warnings=list(dict.fromkeys(w[:240] for w in self.warnings)), scene_count=count,
                    primitives_used=sorted(names), failing_constructs=sites, backend=self.backend, attempt_index=1)


def _render_info(video_hash, source_hash):
    """A matching filename alone does not establish which version was scored."""
    path = log_path()
    if video_hash and path and path.is_file():
        with path.open("rb") as stream:
            for row in _rows(_backwards(stream)):
                if not row.get("success") or not isinstance(row.get("videos"), list):
                    continue
                if source_hash and row.get("file_hash") != source_hash:
                    continue
                for video in row["videos"]:
                    if isinstance(video, dict) and video.get("video_hash") == video_hash:
                        return {**video, "file_hash": row.get("file_hash")}
    return {}


def score(args):
    if args.scores is None and not args.note.strip():
        raise ValueError("supply --scores or a qualitative --note")
    if args.scores is not None and not re.fullmatch(r"[1-5](/[1-5]){4}", args.scores):
        raise ValueError("use five scores from 1 to 5, e.g. 4/5/5/4/5 in order " + " / ".join(AXES))
    if len(args.note.splitlines()) > 1 or "\n" in args.note or "\r" in args.note:
        raise ValueError("keep the note on one line")
    source = args.pulse.read_text() if args.pulse else None
    commit = args.commit
    if not commit:
        try:
            commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True,
                                    cwd=(args.pulse or args.video).parent, timeout=2).stdout.strip() or None
        except (OSError, subprocess.TimeoutExpired):
            pass
    source_hash = digest(source) if source is not None else None
    video_hash = file_digest(args.video) if args.video.is_file() else None
    match = _render_info(video_hash, source_hash)
    voice = args.voice or match.get("voice") or (source_info(source)[2] if source else None)
    row = dict(ts=now(), video=str(args.video.resolve()), scores=dict(zip(AXES, map(int, args.scores.split("/")))) if args.scores else None,
               note=args.note, pulse=str(args.pulse.resolve()) if args.pulse else None, commit=commit,
               video_hash=video_hash, file_hash=source_hash or match.get("file_hash"),
               voice=voice, backend=args.backend or match.get("backend"))
    path = scores_path()
    if path is None:
        raise ValueError("set PULSE_EVAL_LOG to a test path before recording reviews")
    append(path, row)
    return row


def observations():
    for row in read(log_path()):
        if (row.get("command") in COMMANDS and isinstance(row.get("success"), bool)
                and type(row.get("attempt_index")) is int and row["attempt_index"] >= 1
                and all(row.get(k) is None or isinstance(row[k], str) for k in ("file_hash", "path_hash"))
                and all(isinstance(row.get(k, []), list) and all(isinstance(s, str) for s in row.get(k, []))
                        for k in ("error_codes", "primitives_used", "warnings", "failing_constructs"))
                and "error_codes" in row and "primitives_used" in row):
            yield row


def report(rows):
    matrix = {name: {"pass": 0, "fail": 0} for name in (*ALL_KINDS, *PRIMITIVES)}
    failures, constructs, warnings = Counter(), Counter(), Counter()
    first = passed = green = retries = 0
    for row in rows:
        ok, attempt = row["success"], row["attempt_index"]
        if attempt == 1:
            first += 1
            passed += ok
        if ok:
            green += 1
            retries += attempt - 1
        else:
            failures.update(sorted(set(row["error_codes"])))
            constructs.update(sorted(set(row.get("failing_constructs", row["primitives_used"]))))
        warnings.update(sorted({w.split()[0] for w in row.get("warnings", []) if w.strip()}))
        for name in set(row["primitives_used"]):
            if name in matrix:
                matrix[name]["pass" if ok else "fail"] += 1
    return dict(first_attempts=first, first_passes=passed, first_try_pass_rate=passed / first if first else None,
                completed=green, mean_retries_to_green=retries / green if green else None,
                top_failing_rules=dict(failures.most_common()), top_failing_constructs=dict(constructs.most_common()),
                warnings=dict(warnings.most_common()), primitive_coverage=matrix)


def meta(rows, scores):
    by_hash, pending, retry_cost = {}, {}, Counter()
    retry_messages = Counter()
    for row in rows:
        key = session(row)
        if row["attempt_index"] > 1 and key in pending:
            codes, details = pending[key]
            retry_cost.update(codes)
            retry_messages.update(details)
        if row["success"]:
            pending.pop(key, None)
            if row.get("file_hash") and row["primitives_used"]:
                by_hash[row["file_hash"]] = row["primitives_used"]
        else:
            messages = row.get("error_messages", [])
            pairs = zip(row["error_codes"], messages) if isinstance(messages, list) else ()
            details = dict.fromkeys(f"{code} {message}" for code, message in pairs if isinstance(message, str))
            pending[key] = tuple(dict.fromkeys(row["error_codes"])), tuple(details)
    groups = defaultdict(Counter)
    total = linked = 0
    low_scores = Counter()
    notes = []
    for review in scores:
        axes = review.get("scores")
        if axes is None and isinstance(review.get("note"), str) and review["note"].strip():
            notes.append(dict(video=review.get("video"), note=review["note"]))
            continue
        if not isinstance(axes, dict) or not all(type(axes.get(a)) is int and 1 <= axes[a] <= 5 for a in AXES):
            continue
        total += 1
        names = by_hash.get(review.get("file_hash")) if isinstance(review.get("file_hash"), str) else None
        if not names:
            continue
        linked += 1
        low_scores.update(axis for axis, value in axes.items() if axis in AXES and value <= 3)
        for name in set(names):
            groups[name].update(reviews=1, visuals_5=int(axes["Visuals"] == 5), pacing_low=int(axes["Pacing"] <= 3))
    advice = []
    for code, count in retry_cost.most_common(5):
        fix = {"E0002": "show the correct block or quotation at the caret",
               "E0101": "review scene aliases and misspelled names", "E0103": "show valid fields for this scene",
               "E0701": "check primitive, curve and cue examples", "E0202": "shorten narration before synthesis",
               "E0308": "bind numerals to verified metrics"}.get(code, "review the failing examples and improve the fix hint")
        example = next((msg for msg, _ in retry_messages.most_common() if msg.startswith(code + " ")), code)
        unit = "retry" if count == 1 else "retries"
        advice.append(f"{example} preceded {count} {unit}. {fix.capitalize()}.")
    for axis, action in (("Hook", "Open on the claim before showing the setup."),
                         ("Type&Motion", "Compare one entrance against the current stack of motions."),
                         ("Voice", "Listen to the native-speed take and check for clipped pauses.")):
        if low_scores[axis]:
            advice.append(f"{axis} scored <=3 in {low_scores[axis]}/{linked} linked reviews. {action}")
    for metric, label, action in (("visuals_5", "5/5 visuals", "Test the same treatment on another cut."),
                                  ("pacing_low", "pacing <=3", "Try a shorter cut.")):
        cohorts = defaultdict(list)
        for name, counts in sorted(groups.items()):
            if counts[metric]:
                cohorts[counts[metric], counts["reviews"]].append(name)
        for (hits, seen), names in cohorts.items():
            noun = "review" if seen == 1 else "reviews"
            advice.append(f"{', '.join(names)} appeared in {seen} {noun}, {hits} with {label}. {action}")
    if not linked:
        advice.append("Run pulse check and score the same source revision with --pulse to compare primitives.")
    return dict(reviews=total, linked_reviews=linked, qualitative_notes=notes, retries_by_rule=dict(retry_cost.most_common()),
                retry_diagnostics=dict(retry_messages.most_common()), by_primitive=dict(groups), recommendations=advice)


def display(action, data, as_json):
    if as_json:
        print(json.dumps(data, indent=2))
    elif action == "score":
        print("Saved " + (" / ".join(f"{a} {n}" for a, n in data["scores"].items()) if data["scores"] else "qualitative note"))
    elif action == "meta":
        print(f"Language & Meta Adjustment Recommendations ({data['linked_reviews']}/{data['reviews']} reviews linked)")
        print("Associations only. Multiple primitives can appear in one video.")
        for entry in data["qualitative_notes"]:
            print(f"- {Path(entry['video'] or 'Video').name} (unscored) {entry['note']}")
        for message in data["recommendations"]:
            print(f"- {message}")
    else:
        rate, mean = data["first_try_pass_rate"], data["mean_retries_to_green"]
        print("Agent First-Try Pass Rate", f"{rate:.1%}" if rate is not None else "n/a",
              f"({data['first_passes']}/{data['first_attempts']})")
        print("Mean Retries to Green", f"{mean:.2f}" if mean is not None else "n/a", f"({data['completed']} completed)")
        for title, key in (("Top Failing Rules", "top_failing_rules"), ("Top Failing Constructs", "top_failing_constructs"),
                           ("Warnings", "warnings")):
            print(title, ", ".join(f"{k} ({v})" for k, v in data[key].items()) or "none")
        print("Primitive Coverage Matrix   pass  fail")
        for name, counts in data["primitive_coverage"].items():
            print(f"{name:<26} {counts['pass']:>5} {counts['fail']:>5}")
