from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass


def _distance(a: str, b: str) -> int:
    """Levenshtein distance, keeping just the previous row."""
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        previous, row = row, [i]
        for j, y in enumerate(b, 1):
            row.append(min(previous[j] + 1, row[-1] + 1, previous[j - 1] + (x != y)))
    return row[-1]


def suggest(name: str, choices: Iterable[str], aliases: dict[str, str] | None = None) -> str:
    """Recommend a legal spelling in this context without accepting a typo."""
    options = sorted(set(choices))
    if not options:
        return ""
    key = name.lower().replace("-", "_")
    best = (aliases or {}).get(key)
    if best not in options:
        # At equal edit distance, prefer a transposition over dropping a prefix
        # (for example, "stmap" is closer in shape to "stamp" than to "map").
        best = min(options, key=lambda candidate: (_distance(key[:80], candidate.lower()),
                                                   abs(len(candidate) - len(key))))
    return f"Did you mean `{best}`?"


@dataclass(frozen=True)
class Span:
    line: int
    col: int
    end: int

    def to(self, other: "Span") -> "Span":
        if other.line != self.line:
            return self
        return Span(self.line, min(self.col, other.col), max(self.end, other.end))


@dataclass(frozen=True)
class Diagnostic:
    code: str
    message: str
    span: Span
    label: str = ""
    help: str = ""
    severity: str = "error"


class PulseError(Exception):
    def __init__(self, diagnostics: list[Diagnostic]):
        super().__init__(f"{len(diagnostics)} diagnostic(s)")
        self.diagnostics = diagnostics

    @property
    def codes(self) -> list[str]:
        return [d.code for d in self.diagnostics if d.severity == "error"]


WIDTH = 84
LEAD = 14


def render(diagnostics: list[Diagnostic], source: str, path: str = "<source>") -> str:
    lines = source.splitlines()
    blocks = []
    for d in sorted(diagnostics, key=lambda d: (d.span.line, d.span.col, d.code)):
        gutter = " " * len(str(d.span.line))
        text = lines[d.span.line - 1] if 0 < d.span.line <= len(lines) else ""
        col = d.span.col
        if len(text) > WIDTH:
            start = max(0, min(col - 1 - LEAD, len(text) - WIDTH))
            clipped = text[start:start + WIDTH]
            text = ("... " if start else "") + clipped + (" ..." if start + WIDTH < len(lines[d.span.line - 1]) else "")
            col = col - start + (4 if start else 0)
        carets = "^" * max(1, min(d.span.end - d.span.col, WIDTH))
        block = [
            f"{d.severity}[{d.code}]: {d.message}",
            f"{gutter}--> {path}:{d.span.line}:{d.span.col}",
            f"{gutter} |",
            f"{d.span.line} | {text}",
            f"{gutter} | {' ' * (col - 1)}{carets} {d.label}".rstrip(),
        ]
        if d.help:
            block.append(f"{gutter} = help: {d.help}")
        blocks.append("\n".join(block))
    errors = sum(d.severity == "error" for d in diagnostics)
    warnings = len(diagnostics) - errors
    if errors:
        tail = f"error: {path} does not typecheck ({errors} error{'s' * (errors != 1)}"
        tail += f", {warnings} warning{'s' * (warnings != 1)})" if warnings else ")"
        blocks.append(tail)
    return "\n\n".join(blocks)
