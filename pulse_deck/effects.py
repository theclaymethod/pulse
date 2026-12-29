from __future__ import annotations

from pathlib import Path

from . import syntax as s
from .ir import DeckIR, OpCall
from .parser import parse

SIGNATURES: dict[str, dict[str, s.Op]] = {
    effect.name: {op.name: op for op in effect.ops}
    for effect in parse((Path(__file__).parent / "prelude.pulse").read_text()).effects
}


def op(effect: str, name: str, **args) -> OpCall:
    signature = SIGNATURES[effect][name]
    declared = [param for param, _ in signature.params]
    if sorted(args) != sorted(declared):
        raise TypeError(f"{effect}.{name} takes ({', '.join(declared)}), got ({', '.join(args)})")
    return OpCall(effect, name, args)


class UnhandledEffect(Exception):
    pass


class Handler:
    name = ""
    handles: frozenset[str] = frozenset()
    summary = ""

    def begin(self, deck: DeckIR):
        self.deck = deck

    def perform(self, call: OpCall):
        return getattr(self, f"{call.effect.lower()}_{call.op}")(**call.args)

    def finish(self):
        return None


HANDLERS: dict[str, type[Handler]] = {}


def register(cls: type[Handler]) -> type[Handler]:
    for effect in cls.handles:
        for name in SIGNATURES[effect]:
            if not callable(getattr(cls, f"{effect.lower()}_{name}", None)):
                raise TypeError(f"handler {cls.name} claims {effect} but has no {effect.lower()}_{name}")
    HANDLERS[cls.name] = cls
    return cls


def run(deck: DeckIR, handler: Handler):
    missing = sorted(deck.effects - handler.handles)
    if missing:
        raise UnhandledEffect(f"handler {handler.name} does not handle {', '.join(missing)}")
    handler.begin(deck)
    for call in deck.ops:
        handler.perform(call)
    return handler.finish()


class Multi:
    """Dispatch on (beat kind, handler class), most specific handler first."""

    def __init__(self):
        self.table: dict[tuple[str, type], object] = {}

    def when(self, kind: str, target: type):
        def bind(fn):
            self.table[(kind, target)] = fn
            return fn
        return bind

    def __call__(self, kind: str, handler: Handler, *args):
        for cls in type(handler).__mro__:
            for key in (kind, "*"):
                fn = self.table.get((key, cls))
                if fn:
                    return fn(handler, *args)
        raise LookupError(f"no method for ({kind}, {type(handler).__name__})")


@register
class DryRun(Handler):
    """Performs every effect with no output. The typechecker's clock."""

    name = "dry"
    handles = frozenset(SIGNATURES)
    summary = "trace only"

    def begin(self, deck):
        super().begin(deck)
        self.trace: list[str] = []
        self.clock = 0.0
        self.shown = 0

    def perform(self, call):
        if call.effect == "Camera" and call.op in ("cut", "wipe"):
            self.clock = self.deck.beats[self.shown].start
        shown = ", ".join(f"{k}={'<card>' if k == 'card' else v!r}" for k, v in call.args.items())
        self.trace.append(f"{self.clock:5.1f}s  {call.effect}.{call.op}({shown})")
        return super().perform(call)

    def voice_speak(self, text):
        from .checker import spoken_seconds
        return spoken_seconds(text, self.deck.pace)

    def camera_cut(self): pass
    def camera_wipe(self): pass
    def camera_loupe(self, origin, at, zoom, size): pass
    def camera_pan(self, to, side): pass
    def camera_box(self, rect, label): pass
    def render_target(self, aspect): return aspect
    def publish_drop(self, card_id): pass

    def render_show(self, card):
        self.shown += 1

    def finish(self):
        return self.trace
