from __future__ import annotations

from . import syntax as s
from .cinema import CINEMA_PROPS, NAMED_CINEMA_CALLS
from .diagnostics import PulseError, Diagnostic, suggest
from .ir import ALL_TARGETS, WELCH_KINDS
from .kinetic import PRIMITIVES
from .lexer import Token, lex
from .subframes import PARAMETERS as SUBFRAMES

DEMO_ACTIONS = ("zoom_focus", "cursor_path", "click_ripple", "play", "spotlight_mask", "callout_pin", "device_switch")
NAMED_CALLS = ("stagger", "demo_stage", *DEMO_ACTIONS, *SUBFRAMES, *NAMED_CINEMA_CALLS)


class Stop(Exception):
    pass


class Parser:
    def __init__(self, tokens: list[Token], problems: list[Diagnostic]):
        self.tokens = tokens
        self.at = 0
        self.problems = problems
        self.hold: s.Prop | None = None
        self.transition: s.Prop | None = None
        self.motif: s.Prop | None = None
        self.prefix: tuple[str, ...] = ()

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
                elif self.word("capture"):
                    program.captures.append(self.capture())
                else:
                    self.error(f"expected `deck`, `capture` or `effect`, found {self.tok.text!r}",
                               help=suggest(self.tok.text, ("deck", "effect", "capture")))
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

    def capture(self) -> s.Capture:
        start = self.next()
        name = self.expect("str", "a capture name string")
        self.expect("{")
        steps = []
        self.skip_breaks()
        while self.tok.kind != "}":
            step = self.expect("id", "a capture step")
            steps.append(s.Prop(step.text, self.items(), step.span))
            if self.tok.kind not in ("nl", ";", "}"):
                self.error(f"unexpected {self.tok.text!r} in {step.text}")
            self.skip_breaks()
        self.next()
        return s.Capture(s.Str(name.text, name.span), tuple(steps), start.span.to(name.span))

    def deck(self) -> s.Deck:
        self.next()
        title = self.expect("str", "a deck title string")
        deck = s.Deck(s.Str(title.text, title.span), title.span)
        if self.tok.kind == "num":
            deck.budget = self.budget()
        elif self.tok.kind == ":":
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
                deck.budget = self.budget()
            self.expect(">")
        self.expect("{")
        self.skip_breaks()
        while self.tok.kind not in ("}", "eof"):
            try:
                if self.word("hold"):
                    token = self.next()
                    duration = self.expect("num", "a hold in seconds, such as 2.5s")
                    if duration.unit != "s" or duration.value <= 0:
                        self.error("hold needs positive seconds", duration, "try `hold 2.5s`")
                    self.hold = s.Prop("for", (s.Num(duration.value, duration.unit, duration.span),), token.span)
                elif self.word("transition"):
                    token = self.next()
                    self.transition = s.Prop("transition", (self.primary(),), token.span)
                elif self.word("motif"):
                    token = self.next()
                    self.motif = s.Prop("motif", self.items(named=True), token.span)
                else:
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
            self.error("deck is missing its closing }", help="add `}` after the last scene")
        else:
            self.next()
        return deck

    def budget(self):
        low = self.expect("num", "a duration such as 10s")
        self.expect("..")
        high = self.expect("num", "a duration such as 30s")
        return (s.Num(low.value, low.unit, low.span), s.Num(high.value, high.unit, high.span))

    def statement(self):
        self.prefix = ()
        head = self.expect("id", "a statement")
        if head.text in ("style", "theme"):
            name = self.expect("str", 'a quoted style such as "3b1b"')
            directive = s.Theme if head.text == "theme" and name.text == "welch3d" else s.Style
            return directive(name.text, head.span.to(name.span))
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
        if head.text in ("use", "let"):
            name = self.expect("id", "a name")
            if head.text == "use" and self.tok.kind == "str":
                path = self.primary()
                kind = "metrics" if path.value.lower().endswith((".json", ".csv")) else "file"
                return s.Use(name.text, s.Call(kind, (path,), path.span), name.span)
            self.expect("=")
            value = self.expr()
            node = s.Use if head.text == "use" else s.Let
            return node(name.text, value, name.span)
        if head.text == "emit":
            targets = [self.expect("id", "a target name")]
            if targets[0].text == "all":
                return s.Emit(tuple(s.Ref((t,), targets[0].span) for t in ALL_TARGETS), head.span)
            while self.tok.kind == ",":
                self.next()
                targets.append(self.expect("id", "a target name"))
            return s.Emit(tuple(s.Ref((t.text,), t.span) for t in targets), head.span)
        if head.text == "publish":
            card = self.expect("str", "a card id string")
            return s.Publish(s.Str(card.text, card.span), head.span)
        items = (self.demo_call(head), *self.items()) if head.text == "demo_stage" and self.tok.kind == "(" else self.items()
        if head.text == "welch_stage" and (items or self.tok.kind != "{"):
            self.error("welch_stage takes a block of studio defaults", head)
        props = []
        if self.tok.kind == ":":
            self.next()
            if self.tok.kind in ("str", "num"):
                value = self.primary()
                # Only the last value is timing. Strings before it stay on screen, as in `flag "Limit": "Text": "Speech"`.
                while isinstance(value, s.Str) and self.tok.kind == ":" and self.tokens[self.at + 1].kind in ("str", "num"):
                    items += (value,)
                    self.next()
                    value = self.primary()
                props.append(s.Prop("say" if isinstance(value, s.Str) else "for", (value,), value.span))
            if not props or self.tok.kind == ",":
                if props:
                    self.next()
                while True:
                    props.extend(self.properties(head.text))
                    if self.tok.kind != ",":
                        break
                    self.next()
        if self.tok.kind == "{":
            self.next()
            self.skip_breaks()
            while self.tok.kind != "}":
                if self.tok.kind == "eof":
                    self.error(f"{head.text} is missing its closing }}", help="close the scene with `}`")
                props.extend(self.properties(head.text))
                if self.tok.kind not in ("nl", ";", "}"):
                    self.error(f"unexpected {self.tok.text!r} in {head.text}", help="separate properties with ; or a newline")
                self.skip_breaks()
            close = self.next()
            if head.text == "welch_stage":
                return s.WelchStage(tuple(props), head.span, close.span.line)
        if self.hold and not any(p.name in ("say", "for") for p in props):
            props.append(self.hold)
        if self.transition and not any(p.name in ("transition", "enter") for p in props):
            props.append(self.transition)
        if self.motif and head.text not in WELCH_KINDS and not any(p.name == "motif" for p in props):
            props.append(self.motif)
        return s.Pulse(head.text, items, tuple(props), head.span)

    def demo_call(self, name: Token) -> s.Call:
        args, close = self.arguments(name.text)
        return s.Call(name.text, args, name.span.to(close.span))

    def arguments(self, name: str, *, layer: bool = False) -> tuple[tuple[s.Expr | s.Named, ...], Token]:
        """The parenthesized arguments of a call, and its closing token."""
        self.expect("(")
        args = []
        named = layer or name in NAMED_CALLS
        if named:
            self.skip_breaks()
        while self.tok.kind != ")":
            if self.word("sha") and args:
                self.next()
            args.append(self.argument(named))
            if named:
                self.skip_breaks()
            if self.tok.kind == ",":
                self.next()
                if named:
                    self.skip_breaks()
            elif self.tok.kind != ")":
                self.error(f"expected , or ) in call to {name}")
        return tuple(args), self.next()

    def properties(self, kind: str) -> list[s.Prop]:
        name = self.tok
        if kind == "proof" and self.word("cutaway"):
            self.next()
            self.expect("{")
            commands = []
            self.skip_breaks()
            while self.tok.kind != "}":
                op = self.expect("id", "camera, explode, ring or balls")
                commands.append(s.Call(op.text, self.items(), op.span))
                self.skip_breaks()
            self.next()
            return [s.Prop("cutaway", tuple(commands), name.span)]
        if kind == "scene":
            self.expect("id", "a GPU layer")
            args, _ = self.arguments(name.text, layer=True)
            return [s.Prop(name.text, args, name.span)]
        if (kind in WELCH_KINDS or kind == "welch_stage") and name.text in (
            "camera_dolly", "camera_orbit", "slice_plane", *CINEMA_PROPS
        ):
            self.next()
            args, _ = self.arguments(name.text, layer=True)
            return [s.Prop(name.text, args, name.span)]
        if name.kind == "id" and name.text in PRIMITIVES:
            return [s.Prop("motion", self.items(named=True), name.span)]
        self.expect("id", "a property name")
        if self.tok.kind == ":":
            self.next()
        if name.text == "from":
            prefix = self.primary()
            if not isinstance(prefix, s.Ref):
                self.error("expected an evidence path after `from`", name, "try `from m.results`")
            self.prefix = prefix.path
            return []
        if name.text in DEMO_ACTIONS and self.tok.kind == "(":
            values = (self.demo_call(name), *self.items(named=True))
            return [s.Prop(name.text, values, name.span)]
        # Keep key=value options on mistyped motions so the checker can point to the name.
        values = self.items(named=True)
        if name.text in ("rows", "lines") and values:
            return [s.Prop(name.text[:-1], (value,), value.span) for value in values]
        if kind in ("stamp", "spec_sheet") and name.text in ("done", "live") and values:
            state = s.Ref((name.text.upper(),), name.span)
            return [s.Prop("item", (value, state), value.span) for value in values]
        return [s.Prop(name.text, values, name.span)]

    def argument(self, named: bool):
        if named and self.tok.kind == "id" and self.tokens[self.at + 1].kind == "=":
            key = self.next()
            self.next()
            return s.Named(key.text, self.expr(), key.span)
        return self.expr()

    def items(self, *, named: bool = False) -> tuple[s.Item, ...]:
        found: list[s.Item] = []
        while True:
            if self.tok.kind == "->":
                found.append(s.Arrow(self.next().span))
            elif self.tok.kind in ("str", "num", "id", "(", "[", "-", "."):
                found.append(self.argument(named))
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
        if token.kind == ".":
            if not self.prefix:
                self.error("relative field without a source", help="add `from m.results` earlier in this scene")
            return self.reference(self.prefix, token.span, relative=True)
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
                args, close = self.arguments(token.text)
                return s.Call(token.text, args, token.span.to(close.span))
            return self.reference((token.text,), token.span)
        self.error(f"expected a value, found {token.text!r}")

    def reference(self, path, span, relative=False):
        while self.tok.kind == "." and (relative or self.tok.span.col == span.end):
            relative = False
            self.next()
            part = self.expect("id", "a field name")
            path += (part.text,)
            span = span.to(part.span)
        return s.Ref(path, span)


def parse(source: str) -> s.Program:
    tokens, problems = lex(source)
    program = Parser(tokens, problems).program()
    if problems:
        syntax = [d for d in problems if d.code == "E0002"]
        raise PulseError([d for d in problems if d.code != "E0002"] + syntax[:1])
    if not program.deck and not program.effects and not program.captures:
        raise PulseError([Diagnostic("E0002", "file has no deck", tokens[-1].span, "", 'start with: deck "Title" { ... }')])
    return program
