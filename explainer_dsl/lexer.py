from __future__ import annotations

from dataclasses import dataclass

from .diagnostics import Diagnostic, Span

EM_DASH = "\u2014"
BANNED_CYAN = "#00" + "ffff"
PUNCT = ["->", "..", "{", "}", "(", ")", "[", "]", "<", ">", ",", ";", ":", "=", "@", ".", "+", "-", "*", "/"]


@dataclass(frozen=True)
class Token:
    kind: str
    text: str
    span: Span
    value: float = 0.0
    unit: str = ""


def lex(source: str) -> tuple[list[Token], list[Diagnostic]]:
    tokens: list[Token] = []
    problems: list[Diagnostic] = []
    lines = source.split("\n")
    for number, line in enumerate(lines, 1):
        for banned, name, fix in (
            (EM_DASH, "em dash", "use a comma, a colon or two sentences"),
            (BANNED_CYAN, f"color {BANNED_CYAN}", "use a palette color from the handler theme"),
        ):
            at = line.lower().find(banned)
            while at != -1:
                problems.append(Diagnostic("E0001", f"banned token: {name}", Span(number, at + 1, at + 1 + len(banned)),
                                           "not allowed anywhere in a deck", fix))
                at = line.lower().find(banned, at + len(banned))
        i = 0
        while i < len(line):
            ch = line[i]
            if ch in " \t\r":
                i += 1
            elif line.startswith("//", i):
                break
            elif ch == '"':
                j = i + 1
                chars = []
                while j < len(line) and line[j] != '"':
                    if line[j] == "\\" and j + 1 < len(line):
                        j += 1
                    chars.append(line[j])
                    j += 1
                if j >= len(line):
                    problems.append(Diagnostic("E0002", "unterminated string", Span(number, i + 1, len(line) + 1),
                                               "string starts here", 'close it with " on the same line'))
                    break
                tokens.append(Token("str", "".join(chars), Span(number, i + 1, j + 2)))
                i = j + 1
            elif ch.isdigit():
                j = i
                while j < len(line) and line[j].isdigit():
                    j += 1
                if j + 1 < len(line) and line[j] == "." and line[j + 1].isdigit():
                    j += 1
                    while j < len(line) and line[j].isdigit():
                        j += 1
                value = float(line[i:j])
                k = j
                while k < len(line) and (line[k].isalpha() or line[k] == "%"):
                    k += 1
                tokens.append(Token("num", line[i:k], Span(number, i + 1, k + 1), value, line[j:k]))
                i = k
            elif ch.isalpha() or ch == "_":
                j = i
                while j < len(line) and (line[j].isalnum() or line[j] == "_"):
                    j += 1
                tokens.append(Token("id", line[i:j], Span(number, i + 1, j + 1)))
                i = j
            else:
                for mark in PUNCT:
                    if line.startswith(mark, i):
                        tokens.append(Token(mark, mark, Span(number, i + 1, i + 1 + len(mark))))
                        i += len(mark)
                        break
                else:
                    if ch != EM_DASH:
                        help = 'use straight double quotes, as in "Title"' if ch in "'‘’“”" else ""
                        problems.append(Diagnostic("E0002", f"unexpected character {ch!r}", Span(number, i + 1, i + 2), help=help))
                    i += 1
        tokens.append(Token("nl", "\n", Span(number, len(line) + 1, len(line) + 2)))
    tokens.append(Token("eof", "", Span(max(1, len(lines)), 1, 2)))
    return tokens, problems
