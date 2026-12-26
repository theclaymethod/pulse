from __future__ import annotations

from . import syntax as s
from .diagnostics import BeatError, Diagnostic
from .lexer import Token, lex


class Stop(Exception):
    pass


class Parser:
    def __init__(self, tokens: list[Token], problems: list[Diagnostic]):
        self.tokens = tokens
        self.at = 0
        self.problems = problems

    @property
    def tok(self) -> Token:
        return self.tokens[self.at]

    def next(self) -> Token:
        token = self.tok
        if token.kind != "eof":
            self.at += 1
        return token

    def error(self, message: str, token: Token | None = None, help: str = ""):
        token = token or self.tok
        self.problems.append(Diagnostic("E0002", message, token.span, "", help))
        raise Stop

    def expect(self, kind: str, what: str = "") -> Token:
        if self.tok.kind != kind:
            shown = "end of line" if self.tok.kind == "nl" else "end of file" if self.tok.kind == "eof" else repr(self.tok.text)
            self.error(f"expected {what or repr(kind)}, found {shown}")
        return self.next()

    def word(self, text: str) -> bool:
        return self.tok.kind == "id" and self.tok.text == text

    def skip_breaks(self):
        while self.tok.kind in ("nl", ";"):
            self.next()

    def program(self) -> s.Program:
        program = s.Program()
        self.skip_breaks()
        while self.tok.kind != "eof":
            try:
                if self.word("effect"):
                    program.effects.append(self.effect())
                elif self.word("deck"):
                    if program.deck:
                        self.error("a file holds one deck")
                    program.deck = self.deck()
                else:
                    self.error(f"expected `deck` or `effect`, found {self.tok.text!r}")
            except Stop:
                while self.tok.kind not in ("nl", "eof"):
                    self.next()
            self.skip_breaks()
        return program

    def effect(self) -> s.EffectDecl:
        start = self.next()
        name = self.expect("id", "an effect name")
        self.expect("{")
        ops = []
        self.skip_breaks()
        while self.tok.kind != "}":
            op = self.expect("id", "an operation name")
            self.expect("(")
            params = []
            while self.tok.kind != ")":
                param = self.expect("id", "a parameter name")
                self.expect(":")
                params.append((param.text, self.expect("id", "a type").text))
                if self.tok.kind == ",":
                    self.next()
            self.expect(")")
            returns = "Unit"
            if self.tok.kind == "->":
                self.next()
                returns = self.expect("id", "a return type").text
            ops.append(s.Op(op.text, tuple(params), returns))
            self.skip_breaks()
        self.expect("}")
        return s.EffectDecl(name.text, tuple(ops), start.span.to(name.span))

    def deck(self) -> s.Deck:
        self.next()
        title = self.expect("str", "a deck title string")
        deck = s.Deck(s.Str(title.text, title.span), title.span)
        if self.tok.kind == ":":
            self.next()
            self.expect("id", "`Explainer`")
            self.expect("<")
            first = self.expect("num", "an aspect such as 1:1")
            self.expect(":")
            second = self.expect("num", "an aspect such as 1:1")
            deck.aspect = f"{first.text}:{second.text}"
            deck.aspect_span = first.span.to(second.span)
            if self.tok.kind == ",":
                self.next()
                low = self.expect("num", "a duration such as 10s")
                self.expect("..")
                high = self.expect("num", "a duration such as 30s")
                deck.budget = (s.Num(low.value, low.unit, low.span), s.Num(high.value, high.unit, high.span))
            self.expect(">")
        self.expect("{")
        self.skip_breaks()
        while self.tok.kind not in ("}", "eof"):
            try:
                deck.stmts.append(self.statement())
                if self.tok.kind not in ("nl", ";", "}", "eof"):
                    self.error(f"unexpected {self.tok.text!r}", help="one statement per line, or separate with ;")
            except Stop:
                depth = 0
                while self.tok.kind != "eof" and not (self.tok.kind == "nl" and depth <= 0):
                    depth += {"{": 1, "}": -1}.get(self.tok.kind, 0)
                    self.next()
            self.skip_breaks()
        if self.tok.kind == "eof":
            self.problems.append(Diagnostic("E0002", "deck is missing its closing }", self.tok.span))
        else:
            self.next()
        return deck

    def statement(self):
        head = self.expect("id", "a statement")
        if head.text == "voice":
            if self.tok.kind == "str":
                name = self.next()
            else:
                name = self.expect("id", "a voice name")
            tempo = None
            if self.tok.kind == "@":
                self.next()
                number = self.expect("num", "a tempo such as 1.65x")
                tempo = s.Num(number.value, number.unit, number.span)
            return s.Voice(name.text, tempo, head.span.to(name.span))
        if head.text == "music":
            if self.tok.kind == "str":
                name = self.next()
            else:
                name = self.expect("id", "a music bed preset (m3, m1, m2, or none)")
            return s.Music(name.text, head.span.to(name.span))
        if head.text in ("use", "let"):
            name = self.expect("id", "a name")
            self.expect("=")
            value = self.expr()
            node = s.Use if head.text == "use" else s.Let
            return node(name.text, value, name.span)
        if head.text == "emit":
            targets = [self.expect("id", "a target name")]
            while self.tok.kind == ",":
                self.next()
                targets.append(self.expect("id", "a target name"))
            return s.Emit(tuple(s.Ref((t.text,), t.span) for t in targets), head.span)
        if head.text == "publish":
            card = self.expect("str", "a card id string")
            return s.Publish(s.Str(card.text, card.span), head.span)
        items = self.items()
        props = []
        if self.tok.kind == "{":
            self.next()
            self.skip_breaks()
            while self.tok.kind != "}":
                name = self.expect("id", "a property name")
                if name.text in ("media", "clip", "crop", "loupe", "surface", "transition", "host", "speaker") and self.tok.kind == ":":
                    self.next()
                args = self.layer_args() if head.text == "scene" else self.items()
                props.append(s.Prop(name.text, args, name.span))
                if self.tok.kind not in ("nl", ";", "}"):
                    self.error(f"unexpected {self.tok.text!r} in {name.text}")
                self.skip_breaks()
            self.next()
        return s.Beat(head.text, items, tuple(props), head.span)

    def layer_args(self) -> tuple[s.Item, ...]:
        self.expect("(")
        args = []
        while self.tok.kind != ")":
            if self.tok.kind == "id" and self.tokens[self.at + 1].kind == "=":
                key = self.next()
                self.next()
                args.append(s.NamedArg(key.text, self.expr(), key.span))
            else:
                args.append(self.expr())
            if self.tok.kind != ")":
                self.expect(",")
        self.next()
        return tuple(args)

    def items(self) -> tuple[s.Item, ...]:
        found: list[s.Item] = []
        while True:
            if self.tok.kind == "->":
                found.append(s.Arrow(self.next().span))
            elif self.tok.kind in ("str", "num", "id", "(", "[", "-"):
                found.append(self.expr())
            else:
                return tuple(found)

    def expr(self) -> s.Expr:
        left = self.term()
        while not isinstance(left, s.Str) and self.tok.kind in ("+", "-"):
            op = self.next()
            right = self.term()
            left = s.Bin(op.text, left, right, left.span.to(right.span))
        return left

    def term(self) -> s.Expr:
        left = self.primary()
        while self.tok.kind in ("*", "/"):
            op = self.next()
            right = self.primary()
            left = s.Bin(op.text, left, right, left.span.to(right.span))
        return left

    def primary(self) -> s.Expr:
        token = self.tok
        if token.kind == "str":
            self.next()
            return s.Str(token.text, token.span)
        if token.kind == "num":
            self.next()
            return s.Num(token.value, token.unit, token.span)
        if token.kind == "-":
            self.next()
            if self.tok.kind == "num":
                number = self.next()
                return s.Num(-number.value, number.unit, token.span.to(number.span))
            operand = self.primary()
            return s.Bin("-", s.Num(0.0, "", token.span), operand, token.span.to(operand.span))
        if token.kind == "(":
            self.next()
            parts = [self.expr()]
            while self.tok.kind == ",":
                self.next()
                parts.append(self.expr())
            close = self.expect(")")
            span = token.span.to(close.span)
            return parts[0] if len(parts) == 1 else s.Tup(tuple(parts), span)
        if token.kind == "[":
            self.next()
            parts = [self.expr()]
            while self.tok.kind == ",":
                self.next()
                parts.append(self.expr())
            return s.Tup(tuple(parts), token.span.to(self.expect("]").span))
        if token.kind == "id":
            self.next()
            if self.tok.kind == "(" and self.tok.span.line == token.span.line and self.tok.span.col == token.span.end:
                self.next()
                args = []
                while self.tok.kind != ")":
                    if self.tok.kind == "id" and self.tok.text == "sha" and args:
                        self.next()
                    args.append(self.expr())
                    if self.tok.kind == ",":
                        self.next()
                    elif self.tok.kind != ")":
                        self.error(f"expected , or ) in call to {token.text}")
                close = self.next()
                return s.Call(token.text, tuple(args), token.span.to(close.span))
            path, span = [token.text], token.span
            while self.tok.kind == "." and self.tok.span.col == span.end:
                self.next()
                part = self.expect("id", "a field name")
                path.append(part.text)
                span = span.to(part.span)
            return s.Ref(tuple(path), span)
        self.error(f"expected a value, found {token.text!r}")


def parse(source: str) -> s.Program:
    tokens, problems = lex(source)
    program = Parser(tokens, problems).program()
    if problems:
        syntax = [d for d in problems if d.code == "E0002"]
        raise BeatError([d for d in problems if d.code != "E0002"] + syntax[:1])
    if not program.deck and not program.effects:
        raise BeatError([Diagnostic("E0002", "file has no deck", tokens[-1].span, "", 'start with: deck "Title" { ... }')])
    return program
