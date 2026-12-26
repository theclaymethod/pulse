"""Check Beat motion declarations, then bind their cues to the recorded voice clock."""
from __future__ import annotations

import math
import re

from . import syntax as s
from .ir import BeatIR, Motion, Spring, Stagger

TYPE_MOTIONS = ("word_slam", "mask_rise", "track_expand", "char_cascade", "split_reveal")
PRIMITIVES = (*TYPE_MOTIONS, "morph_num", "camera_dolly", "path_draw")
EASES = ("linear", "cubic", "sine", "expo", "spring")
_WORD = re.compile(r"[^\W_]+(?:['’][^\W_]+)*")


def _words(text: str) -> list[str]:
    return _WORD.findall(text.casefold().replace("’", "'"))


def _name(node) -> str:
    if isinstance(node, s.Ref) and len(node.path) == 1:
        return node.path[0]
    if isinstance(node, s.Call):
        return node.name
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
        if not isinstance(key, s.Named) or key.name != "from" or not isinstance(key.value, s.Ref):
            raise ValueError("expected stagger(step_ms, from=start|center|end)")
        origin = _name(key.value)
        if origin not in ("start", "center", "end"):
            raise ValueError("stagger origin must be start, center or end")
    return Stagger(step, origin)


def _options(items) -> dict:
    options = {}
    for item in items:
        if isinstance(item, s.Named):
            key, value = item.name, item.value
            if key not in ("at", "on", "ease", "duration", "stagger"):
                raise ValueError(f"unknown motion option `{key}`")
        elif isinstance(item, s.Ref) and _name(item) in ("enter", "exit"):
            key, value = "cue", item
        elif isinstance(item, s.Call) and item.name in ("stagger", "spring"):
            key, value = ("ease" if item.name == "spring" else "stagger"), item
        else:
            raise ValueError("expected enter, exit, at=, on=, duration=, ease=, spring(...) or stagger(...)")
        if key in options:
            raise ValueError(f"duplicate motion option `{key}`")
        options[key] = value
    if len({"cue", "at", "on"} & options.keys()) > 1:
        raise ValueError("choose one motion cue: enter, exit, at= or on=")
    return options


def check_motion(prop: s.Prop, beat: BeatIR) -> Motion:
    """Lower one declaration after interpolation, narration and duration checking."""
    if not prop.items:
        raise ValueError("motion needs a primitive")
    head, *tail = prop.items
    kind = _name(head)
    if kind not in PRIMITIVES:
        raise ValueError(f"unknown motion primitive `{kind}`, expected {' | '.join(PRIMITIVES)}")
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
            raise ValueError(f"at must be inside the {beat.seconds:g}s beat")
    if "on" in opt:
        call = opt["on"]
        if not isinstance(call, s.Call) or call.name != "word" or len(call.args) != 1 or not isinstance(call.args[0], s.Str):
            raise ValueError('expected on=word("spoken word")')
        word = call.args[0].value.casefold().replace("’", "'")
        words = _words(beat.say or "")
        if not _WORD.fullmatch(word) or word not in words:
            raise ValueError(f"word cue {word!r} must match one word in this beat's say line")
        cue, index, count = "word", words.index(word), len(words)

    ease_node = opt.get("ease")
    ease = _name(ease_node) if ease_node is not None else "cubic"
    if ease not in EASES or (ease != "spring" and isinstance(ease_node, s.Call)):
        raise ValueError(f"invalid motion easing, expected {' | '.join(EASES)}")
    spring = _spring(ease_node) if ease == "spring" else None
    stagger = _stagger(opt["stagger"]) if "stagger" in opt else None
    if stagger and kind not in ("word_slam", "mask_rise", "char_cascade", "track_expand"):
        raise ValueError(f"{kind} has no words or letters to stagger")
    duration = _seconds(opt["duration"], "duration") if "duration" in opt else 0.5
    if not 0 < duration <= beat.seconds + 1e-9:
        raise ValueError(f"motion duration must be positive and fit the {beat.seconds:g}s beat")
    if stagger:
        text = title.replace("*", "")
        n = len(text.split()) if kind in ("word_slam", "mask_rise") else len("".join(text.split()))
        steps = (n - 1) // 2 if stagger.origin == "center" else n - 1
        start = beat.seconds * index / count if count else at
        if start + steps * stagger.step_ms / 1000 + duration > beat.seconds + 1e-9:
            raise ValueError("stagger would put the last element outside this beat")
    return Motion(kind=kind, duration=duration, cue=cue, at=at, word=word, word_index=index,
                  word_count=count, ease=ease, spring=spring, stagger=stagger, dolly=dolly, path=path)


def bind_motion(card: dict, seconds: float) -> list[dict]:
    """Use word starts if supplied by the aligner, otherwise use recorded speech length."""
    actions = []
    for motion in card["motion"]:
        action = dict(motion)
        if action["cue"] == "word":
            speech = card.get("_voice_seconds") or seconds
            start = speech * action["word_index"] / action["word_count"]
            for entry in card.get("_word_timings", ()):
                if _words(entry["word"]) == [action["word"]] and 0 <= entry["start"] < seconds:
                    start = entry["start"]
                    break
            action["at"] = start
        actions.append(action)
    return actions
