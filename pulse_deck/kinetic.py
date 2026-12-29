"""Check Pulse motion declarations, then bind their cues to the recorded voice clock."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass

from . import syntax as s
from .diagnostics import Span, suggest
from .ir import PulseIR, Motion, Spring, Stagger

TYPE_MOTIONS = ("word_slam", "mask_rise", "track_expand", "char_cascade", "split_reveal")
PRIMITIVES = (*TYPE_MOTIONS, "morph_num", "camera_dolly", "path_draw")


@dataclass(frozen=True)
class Curve:
    """A named character. An explicit duration swaps the spring for its fitted bezier."""
    seconds: float
    bezier: tuple[float, float, float, float]
    spring: Spring | None = None


CURVES = {
    "editorial": Curve(0.41, (0.17, 0.09, 0.13, 1.02), Spring(324, 36, 1)),
    "snappy": Curve(0.30, (0.17, 0.09, 0.13, 1.02), Spring(625, 50, 1)),
    "weighty": Curve(0.32, (0.21, 0.06, 0.12, 1.26), Spring(720, 48, 1.5)),
    "whip": Curve(0.21, (0.22, 0.04, 0.1, 1.26), Spring(920, 39, 0.8)),
    "gentle": Curve(0.68, (0.17, 0.09, 0.13, 1.02), Spring(121, 22, 1)),
    "quint": Curve(0.60, (0.16, 1, 0.3, 1)),
    "glide": Curve(0.90, (0.45, 0, 0.2, 1)),
    "roll": Curve(0.90, (0.3, 0, 0.1, 1)),
}
DEFAULT_CURVE = {
    "word_slam": "weighty", "mask_rise": "quint", "track_expand": "gentle", "char_cascade": "snappy",
    "split_reveal": "editorial", "morph_num": "roll", "camera_dolly": "glide", "path_draw": "glide",
}
EXIT_BEZIER = (0.3, 0, 0.8, 0.15)
EXIT_RATIO = 0.65
CASCADE_MS = 23
TIMED_EASES = ("linear", "cubic", "sine", "expo")
EASES = (*TIMED_EASES, *CURVES, "spring")
MOTION_OPTIONS = ("at", "on", "ease", "duration", "stagger")
PRIMITIVE_ALIASES = {"slam": "word_slam", "rise": "mask_rise", "cascade": "char_cascade",
                     "tracking": "track_expand", "reveal": "split_reveal", "counter": "morph_num",
                     "number_morph": "morph_num", "dolly": "camera_dolly", "draw": "path_draw"}
EASE_ALIASES = {"snap": "snappy", "soft": "gentle", "smooth": "glide", "heavy": "weighty",
                "bounce": "weighty", "elastic": "whip", "ease_out": "quint"}
_WORD = re.compile(r"[^\W_]+(?:['’][^\W_]+)*")


class MotionTypo(ValueError):
    def __init__(self, message, node, choices, aliases=None):
        super().__init__(message)
        name = node.name if isinstance(node, s.Named) else node.value if isinstance(node, s.Str) else _name(node)
        self.span = node.span
        if isinstance(node, s.Call) and name not in choices:
            self.span = Span(node.span.line, node.span.col, node.span.col + len(name))
        self.hint = suggest(name, choices, aliases)


def _words(text: str) -> list[str]:
    return _WORD.findall(text.casefold().replace("’", "'"))


def _name(node) -> str:
    if isinstance(node, s.Ref) and len(node.path) == 1:
        return node.path[0]
    if isinstance(node, s.Call):
        return node.name
    if isinstance(node, s.Bin) and node.op == "-":
        return f"{_name(node.left)}-{_name(node.right)}"
    return ""


def _scalar(value, what: str, units=("",)) -> float:
    if not isinstance(value, s.Num) or value.unit not in units or not math.isfinite(value.value):
        raise ValueError(f"{what} expects a finite number in {' or '.join(units) or 'unitless form'}")
    return value.value


def _seconds(value, what: str) -> float:
    n = _scalar(value, what, ("s", "ms"))
    return n / 1000 if value.unit == "ms" else n


def _path(value) -> str:
    # An intentionally small, absolute subset of SVG path data in the card's pixel plane.
    path = value.value.strip() if isinstance(value, s.Str) else ""
    commands = re.findall(r"([A-Z])([^A-Z]*)", path)
    arity = {"M": 2, "L": 2, "Q": 4, "C": 6, "Z": 0}
    if not path.startswith("M") or not any(command in "LQC" for command, _ in commands):
        raise ValueError("path_draw needs an SVG path starting with M and a drawing command")
    for command, coords in commands:
        numbers = coords.replace(",", " ").split()
        if len(numbers) != arity.get(command) or any(
            not re.fullmatch(r"-?\d+(?:\.\d+)?", n) or abs(float(n)) > 10000 for n in numbers
        ):
            raise ValueError("path_draw accepts absolute M, L, Q, C and Z commands with pixel coordinates")
    return path


def _spring(node) -> Spring:
    if not isinstance(node, s.Call) or node.name != "spring" or len(node.args) != 3:
        raise ValueError("expected spring(stiffness, damping, mass)")
    values = [_scalar(arg, "spring") for arg in node.args]
    if not all(0.0001 <= n <= 1_000_000 for n in values):
        raise ValueError("spring stiffness, damping and mass must each be in 0.0001..1000000")
    return Spring(*values)


def _stagger(node) -> Stagger:
    if not isinstance(node, s.Call) or node.name != "stagger" or len(node.args) not in (1, 2):
        raise ValueError("expected stagger(step_ms, from=start|center|end)")
    step = _scalar(node.args[0], "stagger step in milliseconds", ("", "ms"))
    if not 0 <= step <= 1000:
        raise ValueError("stagger step must be in 0..1000ms")
    origin = "start"
    if len(node.args) == 2:
        key = node.args[1]
        if isinstance(key, s.Named) and key.name != "from":
            raise MotionTypo(f"unknown stagger option `{key.name}`", key, ("from",))
        if not isinstance(key, s.Named) or key.name != "from" or not isinstance(key.value, s.Ref):
            raise ValueError("expected stagger(step_ms, from=start|center|end)")
        origin = _name(key.value)
        if origin not in ("start", "center", "end"):
            raise MotionTypo("stagger origin must be start, center or end", key.value, ("start", "center", "end"))
    return Stagger(step, origin)


def _options(items) -> dict:
    options = {}
    for item in items:
        if isinstance(item, s.Named):
            key, value = item.name, item.value
            if key not in MOTION_OPTIONS:
                raise MotionTypo(f"unknown motion option `{key}`", item, MOTION_OPTIONS,
                                 {"delay": "at", "curve": "ease", "easing": "ease", "dur": "duration"})
        elif isinstance(item, s.Ref) and _name(item) in ("enter", "exit"):
            key, value = "cue", item
        elif isinstance(item, s.Call) and item.name in ("stagger", "spring"):
            key, value = ("ease" if item.name == "spring" else "stagger"), item
        elif isinstance(item, s.Num):
            key, value = "duration", item
        elif isinstance(item, s.Ref) and _name(item) in EASES:
            key, value = "ease", item
        else:
            raise MotionTypo("expected a motion cue, duration, easing or stagger", item,
                             ("enter", "exit", "stagger", *EASES), EASE_ALIASES)
        if key in options:
            raise ValueError(f"duplicate motion option `{key}`")
        options[key] = value
    if len({"cue", "at", "on"} & options.keys()) > 1:
        raise ValueError("choose one motion cue: enter, exit, at= or on=")
    return options


def spoken_word(call, say: str | None) -> tuple[str, int, int]:
    """Find `word("...")` in a voice line, as (word, position, words in the line)."""
    if isinstance(call, s.Call) and call.name != "word":
        raise MotionTypo("expected a spoken word cue", call, ("word",))
    if not isinstance(call, s.Call) or call.name != "word" or len(call.args) != 1 or not isinstance(call.args[0], s.Str):
        raise ValueError('expected on=word("spoken word")')
    word = call.args[0].value.casefold().replace("’", "'")
    words = _words(say or "")
    if not _WORD.fullmatch(word) or word not in words:
        raise ValueError(f"word cue {word!r} must match one word in this pulse's say line")
    return word, words.index(word), len(words)


def check_motion(prop: s.Prop, beat: PulseIR) -> Motion:
    """Lower one declaration after interpolation, narration and duration checking."""
    if not prop.items:
        raise ValueError("motion needs a primitive")
    head, *tail = prop.items
    kind = _name(head)
    if kind not in PRIMITIVES:
        raise MotionTypo(f"unknown motion primitive `{kind}`", head, PRIMITIVES, PRIMITIVE_ALIASES)
    args = head.args if isinstance(head, s.Call) else ()
    opt = _options(tail)
    dolly = path = None
    if kind == "camera_dolly":
        if len(args) != 3:
            raise ValueError("expected camera_dolly(scale, pan_x, pan_y)")
        scale = _scalar(args[0], "camera scale")
        x, y = (_scalar(a, "camera pan", ("", "px")) for a in args[1:])
        if not 0.1 <= scale <= 10 or max(abs(x), abs(y)) > 4096:
            raise ValueError("camera_dolly scale must be 0.1..10 and pan within 4096px")
        dolly = (scale, x, y)
    elif kind == "path_draw":
        if len(args) not in (1, 2) or "duration" in opt:
            raise ValueError("expected path_draw(duration) with an optional SVG path")
        opt["duration"] = args[0]
        if len(args) == 2:
            path = _path(args[1])
    elif args:
        raise ValueError(f"{kind} takes no positional arguments")
    if kind == "morph_num" and not (
        beat.kind in ("delta", "stat_odometer") or
        (beat.kind == "callout" and "stat" in beat.card and not beat.card.get("plate"))
    ):
        raise ValueError("morph_num needs a delta, stat_odometer or a callout with a verified stat")
    title = next((beat.card[k] for k in ("text", "title", "headline", "sub") if beat.card.get(k)), "")
    if kind in TYPE_MOTIONS and not title.strip():
        raise ValueError(f"{kind} needs a headline or title")

    cue, at, word, index, count = _name(opt.get("cue")) or "enter", 0.0, None, 0, 0
    if "at" in opt:
        cue, at = "at", _seconds(opt["at"], "at")
        if not 0 <= at < beat.seconds:
            raise ValueError(f"at must be inside the {beat.seconds:g}s pulse")
    if "on" in opt:
        cue = "word"
        word, index, count = spoken_word(opt["on"], beat.say)

    ease_node = opt.get("ease")
    ease = _name(ease_node) if ease_node is not None else DEFAULT_CURVE[kind]
    if ease not in EASES or (ease != "spring" and isinstance(ease_node, s.Call)):
        raise MotionTypo(f"invalid motion easing, expected {' | '.join(EASES)}", ease_node, EASES, EASE_ALIASES)
    curve = CURVES.get(ease)
    leaving = cue == "exit" and kind != "camera_dolly"
    bezier = None
    if curve is None:
        spring = _spring(ease_node) if ease == "spring" else None
    elif leaving:
        spring, bezier = None, EXIT_BEZIER
    else:
        spring = None if "duration" in opt else curve.spring
        bezier = None if spring else curve.bezier
    stagger = _stagger(opt["stagger"]) if "stagger" in opt else None
    if stagger and kind not in ("word_slam", "mask_rise", "char_cascade", "track_expand"):
        raise ValueError(f"{kind} has no words or letters to stagger")
    if "duration" in opt:
        duration = _seconds(opt["duration"], "duration")
    else:
        duration = curve.seconds if curve else 0.5
        if leaving and not spring:
            duration = round(duration * EXIT_RATIO, 4)
    if not 0 < duration <= beat.seconds + 1e-9:
        raise ValueError(f"motion duration must be positive and fit the {beat.seconds:g}s pulse")
    text = title.replace("*", "")
    start = beat.seconds * index / count if count else at
    if kind == "char_cascade" and not stagger and not leaving:
        gaps = max(1, len("".join(text.split())) - 1)
        room = 1000 * (beat.seconds - start - duration)
        if room > 0:
            stagger = Stagger(min(CASCADE_MS, math.floor(room / gaps)), "start")
    if stagger:
        n = len(text.split()) if kind in ("word_slam", "mask_rise") else len("".join(text.split()))
        steps = (n - 1) // 2 if stagger.origin == "center" else n - 1
        if start + steps * stagger.step_ms / 1000 + duration > beat.seconds + 1e-9:
            raise ValueError("stagger would put the last element outside this pulse")
    return Motion(kind=kind, duration=duration, cue=cue, at=at, word=word, word_index=index,
                  word_count=count, ease=ease, spring=spring, bezier=bezier, stagger=stagger, dolly=dolly, path=path)


def word_start(card: dict, action: dict, seconds: float) -> float:
    """Use word starts if supplied by the aligner, otherwise use recorded speech length."""
    for entry in card.get("_word_timings", ()):
        if _words(entry["word"]) == [action["word"]] and 0 <= entry["start"] < seconds:
            return entry["start"]
    return (card.get("_voice_seconds") or seconds) * action["word_index"] / action["word_count"]


def bind_motion(card: dict, seconds: float) -> list[dict]:
    """Resolve every cue to a pulse-local start time."""
    return [{**motion, "at": word_start(card, motion, seconds)} if motion["cue"] == "word" else dict(motion)
            for motion in card["motion"]]
