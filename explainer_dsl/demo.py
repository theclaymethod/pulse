"""Product demo primitives: check their declarations, then compile a shot to plain numbers for demo.js.

Consecutive `demo_stage` beats with the same arguments are one continuous shot. The camera, cursor
and page carry on across the cut, so a beat is a line of narration and never a visible seam.
Every position comes from a DOM box in the capture manifest.
"""
from __future__ import annotations

import math
from dataclasses import asdict
from functools import lru_cache
from pathlib import Path

from . import syntax as s
from .demo_capture import cursor_point, load_manifest, replay_times
from .geometry import ASPECT_DIMS, safe_margins
from .ir import BeatIR
from .kinetic import CURVES, EXIT_BEZIER, spoken_word, word_start

FRAMES = ("browser", "macbook", "iphone", "frameless")
SHADOWS = ("soft", "deep", "none")
RIPPLES = ("ring", "press")
SIDES = ("top", "bottom", "left", "right")
SCALE_RANGE = (1.0, 4.0)
DIM_RANGE = (0.1, 0.9)
RADIUS_RANGE = (0.0, 80.0)
TILT_LIMIT = 20.0
LABEL_WORDS, LABEL_CHARS = 5, 28
TITLE_CHARS = 34

# Device chrome around the page, in page pixels.
INSETS = {
    "browser": {"top": 46, "right": 0, "bottom": 0, "left": 0, "radius": 12},
    "macbook": {"top": 24, "right": 18, "bottom": 46, "left": 18, "radius": 22},
    "iphone": {"top": 64, "right": 13, "bottom": 13, "left": 13, "radius": 56},
    "frameless": {"top": 0, "right": 0, "bottom": 0, "left": 0, "radius": 10},
}
# The laptop base reaches past the lid by this share of its width on each side.
LAPTOP_BASE = 0.05
SIDE_ROOM, TOP_ROOM = 48, 44
# How far a zoomed device's edge may sit inside the safe box, as a share of it, to center a control near that edge.
SLACK = (0.05, 0.2)
HEADER = 144
TITLE_PX = 76
PIN_PX, PIN_PAD, PIN_HEIGHT, PIN_LEADER, PIN_GAP = 38, 24, 74, 46, 14
GLYPH = 0.56
ARRIVAL_PAUSE = 0.10
PRESS_LAG = 0.05
LANDED = 0.6
MIN_HOLD = 0.35
MAX_SPEEDUP = 2.5
SOFTENS = 1.1

PARAMS = {
    "demo_stage": ("capture", "frame", "tilt_x", "tilt_y", "shadow", "device", "state"),
    "zoom_focus": ("target", "scale", "curve"),
    "cursor_path": ("from", "to", "curve"),
    "click_ripple": ("at", "style"),
    "play": ("to",),
    "spotlight_mask": ("target", "dim", "radius"),
    "callout_pin": ("target", "label", "side"),
    "device_switch": ("from", "to", "state", "curve"),
}
NEEDS = {
    "demo_stage": ("capture",), "zoom_focus": ("target",), "cursor_path": ("to",), "click_ripple": ("at",), "play": (),
    "spotlight_mask": ("target",), "callout_pin": ("target", "label"), "device_switch": ("from", "to"),
}
CURVE_DEFAULT = {"zoom_focus": "glide", "cursor_path": "snappy", "device_switch": "editorial"}


class DemoError(ValueError):
    def __init__(self, code: str, message: str, help: str = "", at: tuple[int, int] | None = None):
        super().__init__(message)
        self.code, self.help, self.at = code, help, at


def _bad(message: str, help: str = "") -> DemoError:
    return DemoError("E0801", message, help)


# declarations

def _text(node, what: str) -> str:
    if isinstance(node, s.Str):
        return node.value
    if isinstance(node, s.Ref):
        return ".".join(node.path)
    raise _bad(f"{what} must be a name or a string")


def _number(node, what: str, low: float, high: float, code: str = "E0801", unit: str = "") -> float:
    if not isinstance(node, s.Num) or node.unit not in ("", unit):
        raise _bad(f"{what} must be a number")
    if not low <= node.value <= high:
        raise DemoError(code, f"{what} {node.value:g} is outside {low:g} to {high:g}")
    return node.value


def _choice(node, what: str, choices) -> str:
    value = _text(node, what)
    if value not in choices:
        raise _bad(f"unknown {what} `{value}`, expected {' | '.join(choices)}")
    return value


def _arguments(call) -> dict:
    allowed = PARAMS[call.name]
    given = {}
    for arg in call.args:
        if not isinstance(arg, s.Named):
            raise _bad(f"{call.name} takes named arguments: {', '.join(allowed)}")
        if arg.name not in allowed:
            raise _bad(f"{call.name} has no argument `{arg.name}`, expected {', '.join(allowed)}")
        if arg.name in given:
            raise _bad(f"`{arg.name}` is set twice in {call.name}")
        given[arg.name] = arg.value
    if missing := [name for name in NEEDS[call.name] if name not in given]:
        raise _bad(f"{call.name} needs {', '.join(missing)}")
    return given


def check_stage(call: s.Call) -> dict:
    """Read the stage arguments. The checker binds `capture`, because a capture is evidence."""
    given = _arguments(call)
    return {
        "frame": _choice(given["frame"], "frame", FRAMES) if "frame" in given else "browser",
        "tilt": [_number(given[k], k, -TILT_LIMIT, TILT_LIMIT, unit="deg") if k in given else 0.0 for k in ("tilt_x", "tilt_y")],
        "shadow": _choice(given["shadow"], "shadow", SHADOWS) if "shadow" in given else "soft",
        "device": _text(given["device"], "device") if "device" in given else None,
        "state": _text(given["state"], "state") if "state" in given else None,
        "actions": [],
    }


def check_action(prop: s.Prop, beat: BeatIR) -> dict:
    call, *options = prop.items or (None,)
    if not isinstance(call, s.Call):
        raise _bad(f"{prop.name} is written: {prop.name}({', '.join(PARAMS[prop.name])})")
    given = _arguments(call)
    action = {"kind": prop.name, "cue": "auto", "at": 0.0, "word": None, "word_index": 0, "word_count": 0, "duration": None}
    for key in ("target", "from", "to", "at", "state"):
        if key in given:
            action["point" if key == "at" else key] = _text(given[key], key)
    if prop.name in CURVE_DEFAULT:
        action["curve"] = _choice(given["curve"], "curve", CURVES) if "curve" in given else CURVE_DEFAULT[prop.name]
    if prop.name == "zoom_focus":
        action["scale"] = _number(given["scale"], "zoom scale", *SCALE_RANGE, code="E0804", unit="x") if "scale" in given else 1.8
    elif prop.name == "click_ripple":
        action["style"] = _choice(given["style"], "style", RIPPLES) if "style" in given else "ring"
    elif prop.name == "spotlight_mask":
        action["dim"] = _number(given["dim"], "dim", *DIM_RANGE) if "dim" in given else 0.55
        action["radius"] = _number(given["radius"], "radius", *RADIUS_RANGE, unit="px") if "radius" in given else 12.0
    elif prop.name == "callout_pin":
        label = given["label"]
        if not isinstance(label, s.Str) or not label.value.strip():
            raise _bad("callout_pin label must be a string")
        if len(label.value.split()) > LABEL_WORDS or len(label.value) > LABEL_CHARS:
            raise DemoError("E0201", f"callout label holds {LABEL_WORDS} words and {LABEL_CHARS} characters at most",
                            "a pin names one thing, the voice line explains it")
        action["label"] = label.value
        action["side"] = _choice(given["side"], "side", SIDES) if "side" in given else "bottom"
    for option in options:
        if not isinstance(option, s.Named) or option.name not in ("at", "on", "duration"):
            raise _bad(f"{prop.name} takes at=, on=word(...) or duration= after its arguments")
        if option.name == "on":
            word, index, count = spoken_word(option.value, beat.say)
            cue = {"cue": "word", "word": word, "word_index": index, "word_count": count}
        else:
            value = option.value
            if not isinstance(value, s.Num) or value.unit not in ("s", "ms"):
                raise _bad(f"{option.name} is a time in s or ms")
            seconds = value.value / (1000 if value.unit == "ms" else 1)
            if option.name == "duration":
                if not 0 < seconds <= beat.seconds + 1e-9:
                    raise _bad(f"duration must be positive and fit the {beat.seconds:g}s beat")
                action["duration"] = seconds
                continue
            if not 0 <= seconds < beat.seconds:
                raise _bad(f"at must be inside the {beat.seconds:g}s beat")
            cue = {"cue": "at", "at": seconds}
        if action["cue"] != "auto":
            raise _bad("choose one cue: at= or on=")
        action.update(cue)
    return action


# geometry

@lru_cache(maxsize=32)
def _manifest(path: str, digest: str) -> dict:
    return load_manifest(Path(path))


def read_capture(path: str) -> dict:
    """Load a manifest once per version of its file."""
    stat = Path(path).stat()
    return _manifest(path, f"{stat.st_mtime_ns}:{stat.st_size}")


def curve_track(name: str, duration: float | None, *, leaving: bool = False) -> dict:
    """The motion fields demo.js passes to sampleMotion."""
    curve = CURVES[name]
    spring = asdict(curve.spring) if curve.spring and duration is None and not leaving else None
    return {"duration": duration or curve.seconds, "ease": name, "spring": spring,
            "bezier": None if spring else EXIT_BEZIER if leaving else curve.bezier}


def stage_boxes(aspect: str, titled: bool, profile: str = "v11") -> tuple[dict, dict]:
    """The region the stage paints, and the safe box inside it that every subject must stay within."""
    w, h = ASPECT_DIMS[aspect]
    margin = safe_margins(aspect, profile)
    top = margin["top"] + HEADER if titled else 0
    first = top + TOP_ROOM if titled else margin["top"]
    region = {"x": 0, "y": top, "w": w, "h": h - top}
    return region, {"x": SIDE_ROOM, "y": first, "w": w - 2 * SIDE_ROOM, "h": h - margin["bottom"] - first}


class Device:
    """One captured device placed on the stage. A pose is [scale, x, y] for its outer frame."""

    def __init__(self, track: dict, frame: str, focus: dict, edge: float):
        self.track, self.focus, self.edge = track, focus, edge
        self.frame = "iphone" if track["touch"] else frame
        self.inset = INSETS[self.frame]
        self.page = (track["viewport"]["w"], track["viewport"]["h"])
        self.w = self.page[0] + self.inset["left"] + self.inset["right"]
        self.h = self.page[1] + self.inset["top"] + self.inset["bottom"]
        span = self.w * (1 + 2 * LAPTOP_BASE) if self.frame == "macbook" else self.w
        self.fit = min(focus["w"] / span, focus["h"] / self.h)

    def pose(self, rect: dict, scale: float) -> tuple[list[float], bool]:
        """Center `rect` as far as the frame's own edges allow, at the largest scale that shows it whole."""
        f = self.focus
        whole = min(f["w"] * 0.96 / rect["w"], f["h"] * 0.96 / rect["h"])
        k = max(self.fit, min(self.fit * scale, whole))
        x = f["x"] + f["w"] / 2 - k * (self.inset["left"] + rect["x"] + rect["w"] / 2)
        y = f["y"] + f["h"] / 2 - k * (self.inset["top"] + rect["y"] + rect["h"] / 2)
        x, y = _hold(x, k * self.w, f["x"], f["w"], SLACK[0]), _hold(y, k * self.h, f["y"], f["h"], SLACK[1])
        return [k, x, self.clear_bar(rect, k, y)], k < self.fit * scale - 1e-6

    def clear_bar(self, rect: dict, k: float, y: float) -> float:
        """Show the browser bar whole or not at all, whichever moves the camera least and keeps `rect` in view."""
        bar, f = k * self.inset["top"], self.focus
        if self.frame != "browser" or not y < self.edge < y + bar:
            return y
        top, bottom = y + bar + k * rect["y"], y + bar + k * (rect["y"] + rect["h"])
        for target in sorted((f["y"], self.edge - bar), key=lambda to: abs(to - y)):
            if top + target - y >= f["y"] - 1 and bottom + target - y <= f["y"] + f["h"] + 1:
                return target
        return y

    def place(self, k: float, cx: float, cy: float) -> list[float]:
        return [k, cx - k * self.w / 2, cy - k * self.h / 2]

    def on_stage(self, rect: dict, pose: list[float]) -> dict:
        k, x, y = pose
        return {"x": x + k * (self.inset["left"] + rect["x"]), "y": y + k * (self.inset["top"] + rect["y"]),
                "w": k * rect["w"], "h": k * rect["h"]}


def _hold(at: float, size: float, low: float, room: float, slack: float) -> float:
    """Center what fits. Otherwise stop the frame's edges a little inside the box, so little empty stage shows."""
    if size <= room + 1e-6:
        return low + (room - size) / 2
    give = min(slack * room, size - room)
    return min(low + give, max(low + room - size - give, at))


def pin_box(rect: dict, label: str, side: str, focus: dict) -> dict:
    """The label box beside a target on stage. demo.js uses the same rule with the measured text width."""
    w, h, reach = len(label) * PIN_PX * GLYPH + 2 * PIN_PAD, PIN_HEIGHT, PIN_GAP + PIN_LEADER
    cx, cy = rect["x"] + rect["w"] / 2, rect["y"] + rect["h"] / 2
    x = {"left": rect["x"] - reach - w, "right": rect["x"] + rect["w"] + reach}.get(side, cx - w / 2)
    y = {"top": rect["y"] - reach - h, "bottom": rect["y"] + rect["h"] + reach}.get(side, cy - h / 2)
    if side in ("top", "bottom"):
        x = min(max(x, focus["x"]), focus["x"] + focus["w"] - w)
    else:
        y = min(max(y, focus["y"]), focus["y"] + focus["h"] - h)
    return {"x": x, "y": y, "w": w, "h": h}


def _overlaps(a: dict, b: dict, gap: float = 0) -> bool:
    return (a["x"] < b["x"] + b["w"] + gap and b["x"] < a["x"] + a["w"] + gap and
            a["y"] < b["y"] + b["h"] + gap and b["y"] < a["y"] + a["h"] + gap)


# shots

def shot_key(card: dict) -> tuple:
    demo = card["demo"]
    return (demo["capture"], demo["frame"], tuple(demo["tilt"]), demo["shadow"], demo["device"], demo["state"])


def group_shots(cards: list[dict]) -> list[list[int]]:
    """Runs of neighboring demo beats that continue one shot. An explicit transition starts a new one."""
    shots: list[list[int]] = []
    for i, card in enumerate(cards):
        if card["type"] != "demo_stage":
            continue
        carries_on = shots and shots[-1][-1] == i - 1 and shot_key(card) == shot_key(cards[i - 1])
        if carries_on and card.get("transition", "cut") == "cut":
            shots[-1].append(i)
        else:
            shots.append([i])
    return shots


class Shot:
    """Walk the declared actions in order, resolving each cue, target and pose."""

    def __init__(self, cards: list[dict], seconds: list[float], aspect: str, profile: str = "v11", *, strict: bool = True):
        self.cards, self.seconds, self.strict = cards, seconds, strict
        self.stage = cards[0]["demo"]
        self.manifest = read_capture(self.stage["capture"])
        self.titled = any(card.get("title") for card in cards)
        self.region, self.focus = stage_boxes(aspect, self.titled, profile)
        self.size = ASPECT_DIMS[aspect]
        self.devices = {name: Device(track, self.stage["frame"], self.focus, self.region["y"]) for name, track in self.manifest["devices"].items()}
        self.active = self.stage["device"] or next(iter(self.devices))
        self.warnings: list[tuple[tuple[int, int], str, str]] = []
        self.where = (0, -1)
        if self.active not in self.devices:
            raise self.error("E0803", f"capture has no device `{self.active}`", f"devices: {', '.join(self.devices)}")
        if self.stage["frame"] == "iphone" and not self.device.track["touch"]:
            raise self.error("E0801", f"frame=iphone needs a mobile capture, `{self.active}` is a desktop page")
        first = self.find_state(self.stage["state"]) if self.stage["state"] else 0
        whole = {"x": 0, "y": 0, "w": self.device.page[0], "h": self.device.page[1]}
        self.start_pose = self.device.pose(whole, 1)[0]
        self.plays = {self.active: [{"at": 0.0, "state": first, "fade": 0.0}]}
        self.moves: dict[str, list[dict]] = {self.active: []}
        self.used = [self.active]
        self.paths: list[dict] = []
        self.clicks: list[dict] = []
        self.keys: list[dict] = []
        self.spots: list[dict] = []
        self.pins: list[dict] = []
        self.switch: dict | None = None
        self.cues: list[list[tuple]] = [[] for _ in cards]
        self.hand: dict | None = None

    # lookups

    def error(self, code: str, message: str, help: str = "") -> DemoError:
        return DemoError(code, message, help, self.where)

    def warn(self, code: str, message: str):
        self.warnings.append((self.where, code, message))

    @property
    def device(self) -> Device:
        return self.devices[self.active]

    @property
    def states(self) -> list[dict]:
        return self.device.track["states"]

    @property
    def now_state(self) -> int:
        return self.plays[self.active][-1]["state"]

    def find_state(self, name: str, device: str | None = None) -> int:
        states = self.devices[device or self.active].track["states"]
        for state in states:
            if state.get("name") == name:
                return state["index"]
        names = [state["name"] for state in states if state.get("name")]
        raise self.error("E0803", f"no snapshot `{name}` on {device or self.active}", f"snapshots: {', '.join(names) or 'none'}")

    def state_at(self, device: str, t: float) -> int:
        plays = self.plays[device]
        return next((p["state"] for p in reversed(plays) if p["at"] <= t + 1e-9), plays[0]["state"])

    def key_for(self, target: str) -> str:
        known = self.device.track["selectors"]
        if target == "page" or target in known:
            return target
        for key, css in known.items():
            if css == target:
                return key
        raise self.error("E0803", f"unknown target `{target}`", f"captured targets: page, {', '.join(known)}")

    def rect(self, target: str, state: int | None = None) -> dict:
        key = self.key_for(target)
        if key == "page":
            return {"x": 0, "y": 0, "w": self.device.page[0], "h": self.device.page[1]}
        index = self.now_state if state is None else state
        found = self.states[index]["rects"].get(key)
        if not found or not found["visible"]:
            visible = [k for k, r in self.states[index]["rects"].items() if r["visible"]]
            raise self.error("E0803", f"`{target}` is not on screen at this moment",
                             f"visible in state {index}: {', '.join(visible) or 'nothing named'}")
        return found

    # time

    def begin(self, action: dict, auto: float) -> float:
        length = self.seconds[self.where[0]]
        local = auto
        if action["cue"] == "at":
            local = action["at"]
        elif action["cue"] == "word":
            local = word_start(self.cards[self.where[0]], action, length)
        if local > length - 0.1:
            if self.strict:
                raise self.error("E0801", f"{action['kind']} would start {local:.2f}s into a {length:.2f}s beat",
                                 "start it earlier, or move it to the next beat")
            local = max(0.0, length - 0.1)
        return local

    def advance(self, t: float, state: int, fade: float = 0.0):
        plays = self.plays[self.active]
        t = round(t, 4)
        if t < plays[-1]["at"] - 1e-6:
            if self.strict:
                raise self.error("E0801", "the page cannot run backwards, this starts before the previous action ends",
                                 "write actions in the order they happen, or drop at= to follow the previous one")
            t = plays[-1]["at"]
        plays.append({"at": t, "state": state, "fade": fade})

    def next_action(self, kinds: tuple[str, ...], key: str | None = None) -> dict | None:
        return next((st for st in self.states[self.now_state + 1:]
                     if st["action"] in kinds and (key is None or self.key_for(st["target"]) == key)), None)

    # primitives

    def compile(self) -> dict:
        offset = 0.0
        for beat, card in enumerate(self.cards):
            self.offset, self.length = offset, self.seconds[beat]
            self.clock = self.landed = 0.0
            self.arrival: float | None = None
            for index, action in enumerate(card["demo"]["actions"]):
                self.where = (beat, index)
                getattr(self, "do_" + action["kind"])(action)
            offset += self.length
            self.close(self.spots, offset, handoff=True)
            self.close(self.pins, offset, handoff=False)
        self.total = offset
        self.check_pins()
        return self.lowered()

    def close(self, items: list[dict], end: float, *, handoff: bool):
        """Annotations leave with their beat. A new spotlight takes over from the one before it."""
        for i, item in enumerate(items):
            if "out" in item:
                continue
            hold = item.pop("hold")
            limit = min(end, items[i + 1]["at"] + 0.1) if handoff and i + 1 < len(items) else end
            item["out"] = round(min(limit, item["at"] + hold) if hold else limit, 4)

    def do_zoom_focus(self, action):
        start = self.begin(action, self.clock)
        rect = self.rect(action["target"], self.state_at(self.active, self.offset + start))
        pose, held = self.device.pose(rect, action["scale"])
        if held:
            self.warn("W0806", f"`{action['target']}` fills the frame at {pose[0] / self.device.fit:.2f}x, so {action['scale']:g}x is held there")
        if pose[0] > SOFTENS * self.device.track["viewport"]["scale"]:
            self.warn("W0808", f"zoom shows {pose[0]:.1f} stage pixels per page pixel, the capture holds {self.device.track['viewport']['scale']:g}")
        track = curve_track(action["curve"], action["duration"])
        self.moves[self.active].append({**track, "at": round(self.offset + start, 4), "dolly": pose})
        self.landed = start + LANDED * track["duration"]

    def do_cursor_path(self, action):
        start = self.begin(action, self.clock)
        rect = self.rect(action["to"], self.state_at(self.active, self.offset + start))
        end = cursor_point(rect)
        here = self.hand if self.hand and self.hand["device"] == self.active else None
        if "from" in action:
            origin = cursor_point(self.rect(action["from"], self.state_at(self.active, self.offset + start)))
            if here and math.dist(origin, here["at"]) > 2:
                raise self.error("E0801", f"the cursor is not at `{action['from']}`, so it would jump", "drop from= to continue from where it is")
        else:
            w, h = self.device.page
            origin = here["at"] if here else (min(w * 0.94, end[0] + w * 0.24), min(h * 1.02, end[1] + h * 0.42))
        reach = math.dist(origin, end)
        if reach < 1:
            raise self.error("E0801", f"the cursor is already at `{action['to']}`")
        duration = action["duration"] or min(1.0, max(0.42, 0.36 + reach / 2600))
        landing = start + duration
        if landing > self.length:
            if self.strict:
                raise self.error("E0801", f"the cursor would arrive {landing - self.length:.2f}s after the beat ends", "start it earlier or set duration=")
            start = max(0.0, self.length - duration)
            duration = min(duration, self.length)
            landing = start + duration
        self.paths.append({**curve_track(action["curve"], round(duration, 4)), "at": round(self.offset + start, 4), "device": self.active,
                           "points": bow(origin, end)})
        self.hand = {"device": self.active, "at": end, "target": self.key_for(action["to"])}
        self.arrival = landing
        # The page shows its own hover style as the cursor lands.
        ahead = self.next_action(("hover", "click", "type", "scroll", "goto"))
        if ahead and ahead["action"] == "hover" and self.key_for(ahead["target"]) == self.hand["target"]:
            self.advance(self.offset + landing - 0.04, ahead["index"], 0.1)
        self.clock = landing

    def do_click_ripple(self, action):
        auto = self.clock if self.arrival is None else self.arrival + ARRIVAL_PAUSE
        start = self.begin(action, auto)
        t = self.offset + start
        key = self.key_for(action["point"])
        rect = self.rect(key, self.state_at(self.active, t))
        touch = self.device.track["touch"]
        if not touch and (not self.hand or self.hand["device"] != self.active or self.hand["target"] != key):
            raise self.error("E0801", f"the cursor is not on `{action['point']}` when it clicks", f'add cursor_path(to="{action["point"]}") first')
        if not touch and self.arrival is not None and start < self.arrival - 1e-6:
            raise self.error("E0801", "the click lands before the cursor arrives", "drop at= to click on arrival")
        self.clicks.append({"at": round(t, 4), "device": self.active, "point": list(cursor_point(rect)), "style": action["style"],
                            "rect": [rect[k] for k in "xywh"], "state": self.now_state})
        self.cues[self.where[0]].append((start, "click"))
        recorded = self.next_action(("click",), key)
        if recorded:
            self.warn_skipped(recorded["index"])
            before = self.states[self.now_state]
            fade = 0.18 if recorded["url"] != before["url"] else 0.1
            self.advance(t + PRESS_LAG, recorded["index"], fade)
        else:
            self.warn("W0807", f"the capture has no later click on `{action['point']}`, so this ripple changes nothing")
        self.clock = start + PRESS_LAG + 0.05

    def warn_skipped(self, index: int):
        skipped = sum(st["action"] in ("type", "scroll") for st in self.states[self.now_state + 1:index])
        if skipped:
            self.warn("W0807", f"{skipped} recorded frames are skipped here, add play() to show them")

    def do_play(self, action):
        start = self.begin(action, self.clock)
        pos = self.now_state
        ahead = self.states[pos + 1:]
        if "to" in action:
            last = self.find_state(action["to"])
            run = [st for st in ahead if st["index"] <= last]
        else:
            first = self.next_action(("type", "key", "scroll", "click", "goto"))
            if first and first["action"] in ("click", "goto"):
                raise self.error("E0801", f"the next recorded action is a {first['action']}, not typing or scrolling",
                                 "use cursor_path and click_ripple, or play(to=\"snapshot\")")
            run = [st for st in ahead if first and st["step"] == first["step"]]
        if not run:
            raise self.error("E0801", "nothing is left to play in this capture")
        instants = replay_times(run, self.states[pos]["at_ms"])
        total = instants[-1]
        room = self.length - start - 0.05
        length = action["duration"] or min(total, room)
        if length > room + 1e-6 or (total and total / max(length, 1e-6) > MAX_SPEEDUP and not action["duration"]):
            if self.strict:
                raise self.error("E0801", f"this run lasts {total:.2f}s and the beat has {room:.2f}s left",
                                 "lengthen the voice line, split the typing into two steps, or set duration=")
            length = max(0.1, room)
        previous = self.offset + start
        for i, (state, instant) in enumerate(zip(run, instants)):
            u = instant / total if total else (i + 1) / len(run)
            # Bound the wobble by adjacent intervals, even when a click takes
            # longer than the entire typing run or a snapshot shares this time.
            if state["action"] == "type" and i + 1 < len(run):
                if total:
                    gap = min(instant - (instants[i - 1] if i else 0), instants[i + 1] - instant)
                    u += 0.3 * math.sin(i * 2.4) * gap / total
                self.cues[self.where[0]].append((start + u * length, "key"))
            at = self.offset + start + max(0.0, u) * length
            if "point" in state:
                self.replay_pointer(state, previous, at)
            if "key" in state:
                self.keys.append({"at": round(at, 4), "device": self.active, "key": state["key"]})
                self.cues[self.where[0]].append((at - self.offset, "key"))
            self.advance(at, state["index"])
            previous = at
        self.clock = start + length

    def replay_pointer(self, state: dict, start: float, at: float):
        # Use the point sent to Chromium. A click may already have removed its target.
        point = state["point"]
        if not self.device.track["touch"]:
            w, h = self.device.page
            origin = (self.hand["at"] if self.hand and self.hand["device"] == self.active
                      else (w * 0.85, h * 0.85))
            moved = math.dist(origin, point) >= 1
            if state["action"] == "hover" or moved:
                points = bow(origin, point) if moved else [point] * 4
                # A critically damped spring settles by the recorded arrival.
                rate = 10 / max(at - start, 1 / 60)
                self.paths.append({"at": round(start, 4), "device": self.active, "points": points,
                                   "duration": at - start, "spring": {"stiffness": rate ** 2, "damping": 2 * rate, "mass": 1}})
            self.hand = {"device": self.active, "at": point, "target": state["target"]}
        if state["action"] == "click":
            self.clicks.append({"at": round(at, 4), "device": self.active, "point": point,
                                "style": "ring", "state": self.now_state})
            self.cues[self.where[0]].append((at - self.offset, "click"))

    def do_spotlight_mask(self, action):
        start = self.begin(action, max(self.clock, self.landed))
        self.rect(action["target"], self.state_at(self.active, self.offset + start))
        self.spots.append({"at": round(self.offset + start, 4), "device": self.active, "key": self.key_for(action["target"]),
                           "dim": action["dim"], "radius": action["radius"], "hold": action["duration"]})

    def do_callout_pin(self, action):
        start = self.begin(action, max(self.clock, self.landed))
        self.rect(action["target"], self.state_at(self.active, self.offset + start))
        self.pins.append({"at": round(self.offset + start, 4), "device": self.active, "key": self.key_for(action["target"]),
                          "label": action["label"], "side": action["side"], "hold": action["duration"], "where": self.where})
        if (action["duration"] or self.length - start) < MIN_HOLD + 0.6:
            self.warn("W0805", f"callout \"{action['label']}\" is up for under a second, start it earlier")

    def do_device_switch(self, action):
        if self.switch:
            raise self.error("E0801", "one shot switches device once", "start a new shot with different demo_stage arguments")
        if action["from"] != self.active:
            raise self.error("E0803", f"the stage shows `{self.active}`, not `{action['from']}`")
        if action["to"] not in self.devices or action["to"] == self.active:
            raise self.error("E0803", f"capture has no other device `{action['to']}`", f"devices: {', '.join(self.devices)}")
        start = self.begin(action, self.clock)
        t = round(self.offset + start, 4)
        old, new, f = self.device, self.devices[action["to"]], self.focus
        shown = self.states[self.now_state].get("name") or next(
            (st["name"] for st in reversed(self.states[:self.now_state + 1]) if st.get("name")), None)
        names = [st.get("name") for st in new.track["states"]]
        state = self.find_state(action["state"], action["to"]) if "state" in action else names.index(shown) if shown in names else 0
        track = curve_track(action["curve"], action["duration"] or 0.9)
        behind, front = companion_poses(old, new, f)
        self.moves[self.active].append({**track, "at": t, "dolly": behind})
        self.switch = {**track, "at": t, "from": self.active, "to": action["to"]}
        self.active = action["to"]
        self.used.append(self.active)
        self.plays[self.active] = [{"at": 0.0, "state": state, "fade": 0.0}]
        self.moves[self.active] = []
        self.front = front
        self.clock = self.landed = start + track["duration"] * 0.7

    # results

    def pose_at(self, device: str, t: float) -> list[float]:
        """Where the camera is headed at `t`."""
        rest = self.front if self.switch and device == self.switch["to"] else self.start_pose
        return next((m["dolly"] for m in reversed(self.moves[device]) if m["at"] <= t + 1e-9), rest)

    def rect_keys(self, item: dict) -> list[list[float]]:
        """The target's box over the annotation's life, following scrolls and layout changes."""
        device = self.devices[item["device"]]
        if item["key"] == "page":
            return [[0, 0, 0, *device.page]]
        keys = []
        times = [item["at"], *(p["at"] for p in self.plays[item["device"]] if item["at"] < p["at"] < item["out"])]
        for t in times:
            rect = device.track["states"][self.state_at(item["device"], t)]["rects"].get(item["key"])
            box = rect and [rect[k] for k in "xywh"]
            if box and (not keys or keys[-1][1:] != box):
                keys.append([t, *box])
        return keys

    def check_pins(self):
        placed = []
        for pin in self.pins:
            self.where = pin.pop("where")
            device = self.devices[pin["device"]]
            end = pin["out"] - 0.05
            rect = dict(zip("xywh", self.rect_keys(pin)[-1][1:]))
            on_stage = device.on_stage(rect, self.pose_at(pin["device"], end))
            box = pin_box(on_stage, pin["label"], pin["side"], self.focus)
            f = self.focus
            inside = box["x"] >= f["x"] - 1 and box["y"] >= f["y"] - 1 and box["x"] + box["w"] <= f["x"] + f["w"] + 1 and box["y"] + box["h"] <= f["y"] + f["h"] + 1
            if not inside or _overlaps(box, on_stage):
                room = [side for side in SIDES if self.fits(on_stage, pin["label"], side)]
                if self.strict:
                    raise self.error("E0805", f"callout \"{pin['label']}\" has no room on the {pin['side']} of `{pin['key']}`",
                                     f"try side={room[0]}" if room else "zoom out, or pin a smaller target")
            for other, other_box in placed:
                if other["at"] < pin["out"] and pin["at"] < other["out"] and _overlaps(box, other_box, 8) and self.strict:
                    raise self.error("E0805", f"callouts \"{other['label']}\" and \"{pin['label']}\" overlap",
                                     "put one on another side, or in the next beat")
            placed.append((pin, box))

    def fits(self, rect: dict, label: str, side: str) -> bool:
        box, f = pin_box(rect, label, side, self.focus), self.focus
        return (box["x"] >= f["x"] and box["y"] >= f["y"] and box["x"] + box["w"] <= f["x"] + f["w"]
                and box["y"] + box["h"] <= f["y"] + f["h"] and not _overlaps(box, rect))

    def lowered(self) -> dict:
        folder = Path(self.stage["capture"]).parent
        devices = {}
        for name in self.used:
            device, plays = self.devices[name], self.plays[name]
            shown = sorted({p["state"] for p in plays} | {c["state"] for c in self.clicks if c["device"] == name})
            devices[name] = {
                "frame": device.frame, "w": device.w, "h": device.h, "page": list(device.page), "inset": device.inset, "fit": device.fit,
                "touch": device.track["touch"], "js": device.track["js_enabled"],
                "rest": self.front if self.switch and name == self.switch["to"] else self.start_pose,
                "moves": self.moves[name], "plays": plays,
                "states": {i: {"src": (folder / device.track["states"][i]["image"]).resolve().as_uri(), "url": device.track["states"][i]["url"],
                               "background": device.track["states"][i]["background"]} for i in shown},
            }
        for item in (*self.spots, *self.pins):
            item["rects"] = self.rect_keys(item)
        for pin in self.pins:
            # A paper label reads on a dimmed page, an ink one on a lit page.
            pin["ink"] = not any(spot["at"] < pin["out"] and pin["at"] < spot["out"] for spot in self.spots)
        typing = [[p["at"] for p in self.plays[name] if self.devices[name].track["states"][p["state"]]["action"] == "type"] for name in self.used]
        return {
            "size": list(self.size), "region": self.region, "focus": self.focus, "seconds": round(self.total, 4),
            "tilt": self.stage["tilt"], "shadow": self.stage["shadow"], "devices": devices, "switch": self.switch,
            "paths": self.paths, "clicks": self.clicks, "spots": self.spots, "pins": self.pins, "keys": self.keys,
            "typing": sorted([t for times in typing for t in times] + [key["at"] for key in self.keys]),
            "pin": {"px": PIN_PX, "pad": PIN_PAD, "height": PIN_HEIGHT, "leader": PIN_LEADER, "gap": PIN_GAP},
        }


def bow(a: tuple[float, float], b: tuple[float, float]) -> list[list[float]]:
    """A cubic arc. Wrists pivot, so a hand leaves the straight line and settles back onto it."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    reach = math.hypot(dx, dy)
    lift = min(130.0, max(10.0, reach * 0.17)) * (1 if dx >= 0 else -1)
    nx, ny = dy / reach, -dx / reach
    return [list(a), [a[0] + dx * 0.26 + nx * lift, a[1] + dy * 0.26 + ny * lift],
            [a[0] + dx * 0.74 + nx * lift * 0.72, a[1] + dy * 0.74 + ny * lift * 0.72], list(b)]


def companion_poses(old: Device, new: Device, f: dict) -> tuple[list[float], list[float]]:
    """Both devices in view: the first steps back, the second stands in front of it."""
    cx, cy = f["x"] + f["w"] / 2, f["y"] + f["h"] / 2
    if f["w"] > f["h"]:
        back, front = old.fit * 0.94, new.fit
        wide, narrow = back * old.w, front * new.w
        left = cx - (wide + narrow * 0.6) / 2
        return old.place(back, left + wide / 2, cy), new.place(front, left + wide + narrow * 0.1, cy)
    back, front = old.fit * 0.94, new.fit * 0.86
    return (old.place(back, cx, f["y"] + back * old.h / 2),
            new.place(front, f["x"] + f["w"] * 0.66, f["y"] + f["h"] - front * new.h / 2))


def compile_shot(cards: list[dict], seconds: list[float], aspect: str, profile: str = "v11", *, strict: bool = True) -> tuple[dict, Shot]:
    shot = Shot(cards, seconds, aspect, profile, strict=strict)
    return shot.compile(), shot


def closing_still(cards: list[dict], seconds: list[float], index: int) -> tuple[Path, list[float] | None, str]:
    """The page as a beat leaves it, for handlers that print. Also the box that beat points at, in page fractions."""
    shot = next(run for run in group_shots(cards) if index in run)
    upto = shot[:shot.index(index) + 1]
    data, walked = compile_shot([cards[i] for i in upto], [seconds[i] for i in upto], "3:4", strict=False)
    device = walked.device
    state = device.track["states"][walked.now_state]
    image = Path(walked.stage["capture"]).parent / state["image"]
    marked = [item for item in (*data["pins"], *data["spots"]) if item["device"] == walked.active and item["out"] >= data["seconds"] - 1e-3]
    if not marked:
        return image, None, ""
    x, y, w, h = marked[0]["rects"][-1][1:]
    return image, [x / device.page[0], y / device.page[1], w / device.page[0], h / device.page[1]], marked[0].get("label", "")
