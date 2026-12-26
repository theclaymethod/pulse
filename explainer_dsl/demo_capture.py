"""Drive a live page through declared UI actions and record what a product demo needs to replay it.

Every action yields a crisp PNG state plus the exact DOM box of every named selector, so
the demo primitives aim at real controls instead of pixel guesses.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urljoin

from . import syntax as s
from .diagnostics import BeatError, Diagnostic
from .parser import parse

SCHEMA = "beat.capture/1"
MANIFEST = "selectors.json"
VIEWPORTS = {"desktop": (1440, 900), "mobile": (390, 844)}
PIXEL_SCALE = {"desktop": 2, "mobile": 3}
ACTIONS = {
    "goto": ("url",),
    "wait": ("ms",),
    "click": ("target",),
    "type": ("target", "text", "cadence_ms"),
    "scroll": ("y", "duration_ms"),
    "hover": ("target",),
    "snapshot": ("name",),
}
REQUIRED = {"goto": 0, "type": 2}
DEFAULTS = {"cadence_ms": 60.0, "duration_ms": 600.0}
SETTINGS = ("url", "viewport", "device", "js_enabled", "scale", "selectors", "steps", "name", "color_scheme")
SCROLL_FPS = 60
MAX_FRAMES = 900
MAX_TIMEOUT_MS = 10_000
MAX_BROWSERS = 3
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")
PAGE_BACKGROUND = """() => {
  for (let el = document.elementFromPoint(innerWidth / 2, 1); el; el = el.parentElement) {
    const color = getComputedStyle(el).backgroundColor;
    if (color !== 'transparent' && !/[,/]\\s*0\\)$/.test(color)) return color;
  }
  return 'white';
}"""


class CaptureError(ValueError):
    """The script is malformed, or the page did not behave as the script says."""


@dataclass(frozen=True)
class Step:
    action: str
    args: dict


@dataclass(frozen=True)
class CaptureScript:
    name: str
    url: str
    device: str = "desktop"
    viewport: tuple[int, int] = VIEWPORTS["desktop"]
    scale: float = 2
    js_enabled: bool = True
    color_scheme: str = "light"
    selectors: dict[str, str] = field(default_factory=dict)
    steps: tuple[Step, ...] = ()


def _number(value, what: str, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
        raise CaptureError(f"{what} must be a number from {low:g} to {high:g}, got {value!r}")
    return float(value)


def _step(raw) -> Step:
    """Accept `{click: hero}`, `{type: [field, "text", 45]}` or `{type: {target: field, text: "..."}}`."""
    if isinstance(raw, str):
        raw = {raw: []}
    if not isinstance(raw, dict) or len(raw) != 1:
        raise CaptureError(f"a step holds one action, got {raw!r}")
    (action, given), = raw.items()
    if action not in ACTIONS:
        raise CaptureError(f"unknown capture action `{action}`, expected {' | '.join(ACTIONS)}")
    fields = ACTIONS[action]
    if isinstance(given, dict):
        args = dict(given)
    else:
        values = given if isinstance(given, (list, tuple)) else [given]
        if len(values) > len(fields):
            raise CaptureError(f"{action} takes ({', '.join(fields)})")
        args = dict(zip(fields, values))
    if unknown := sorted(set(args) - set(fields)):
        raise CaptureError(f"{action} has no argument {', '.join(unknown)}, expected ({', '.join(fields)})")
    if missing := [f for f in fields[:REQUIRED.get(action, 1)] if args.get(f) in (None, "")]:
        raise CaptureError(f"{action} needs {', '.join(missing)}")
    for key in ("target", "text", "name", "url"):
        if key in args and not isinstance(args[key], str):
            raise CaptureError(f"{action} {key} must be text, got {args[key]!r}")
    limits = {"ms": (0, 30_000), "cadence_ms": (1, 2_000), "duration_ms": (0, 10_000), "y": (0, 1_000_000)}
    for key, bounds in limits.items():
        if key in fields and (key in args or key in DEFAULTS):
            args[key] = _number(args.get(key, DEFAULTS.get(key)), f"{action} {key}", *bounds)
    return Step(action, args)


def build_script(data: dict, default_name: str) -> CaptureScript:
    if not isinstance(data, dict):
        raise CaptureError("a capture is a mapping with url and steps")
    if unknown := sorted(set(data) - set(SETTINGS)):
        raise CaptureError(f"unknown capture setting {', '.join(unknown)}, expected {', '.join(SETTINGS)}")
    name = str(data.get("name", default_name))
    if not NAME.fullmatch(name):
        raise CaptureError(f"capture name {name!r} must be letters, digits, - or _")
    url = data.get("url")
    if not isinstance(url, str) or not re.match(r"(https?|file)://", url):
        raise CaptureError(f"capture `{name}` needs an absolute http, https or file url")
    viewport = data.get("viewport", "desktop")
    if isinstance(viewport, str):
        if viewport not in VIEWPORTS:
            raise CaptureError(f"unknown viewport `{viewport}`, expected {' | '.join(VIEWPORTS)} or [width, height]")
        device, size = viewport, VIEWPORTS[viewport]
    else:
        pair = [viewport.get("width"), viewport.get("height")] if isinstance(viewport, dict) else viewport
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise CaptureError("viewport is desktop, mobile or [width, height]")
        size = tuple(int(_number(v, "viewport side", 200, 4096)) for v in pair)
        device = "mobile" if size[0] < 600 else "desktop"
    form = device
    device = str(data.get("device", device))
    if not NAME.fullmatch(device):
        raise CaptureError(f"device {device!r} must be letters, digits, - or _")
    js = data.get("js_enabled", True)
    if not isinstance(js, bool):
        raise CaptureError(f"js_enabled must be true or false, got {js!r}")
    scheme = data.get("color_scheme", "light")
    if scheme not in ("light", "dark"):
        raise CaptureError("color_scheme must be light or dark")
    selectors = data.get("selectors") or {}
    if not isinstance(selectors, dict) or not all(isinstance(v, str) and v for v in selectors.values()):
        raise CaptureError("selectors maps names to selector strings")
    if "page" in selectors:
        raise CaptureError("`page` always means the whole viewport, so a selector needs another name")
    steps = data.get("steps") or ()
    if not isinstance(steps, (list, tuple)) or not steps:
        raise CaptureError(f"capture `{name}` has no steps")
    return CaptureScript(name, url, device, size, _number(data.get("scale", PIXEL_SCALE[form]), "scale", 1, 4), js, scheme,
                         {str(k): v for k, v in selectors.items()}, tuple(_step(raw) for raw in steps))


def _literal(node):
    if isinstance(node, (s.Str, s.Num)):
        return node.value
    if isinstance(node, s.Ref):
        word = ".".join(node.path)
        return {"true": True, "on": True, "false": False, "off": False}.get(word, word)
    if isinstance(node, s.Tup):
        return [_literal(item) for item in node.items]
    raise CaptureError("expected a string, number, name or (list)")


def _milliseconds(node, value):
    return value * 1000 if isinstance(node, s.Num) and node.unit == "s" else value


def _from_block(block: s.Capture) -> CaptureScript:
    data: dict = {"name": block.name.value, "selectors": {}, "steps": []}
    span = block.span
    try:
        for prop in block.steps:
            span = prop.span
            nodes = prop.items[0].items if len(prop.items) == 1 and isinstance(prop.items[0], s.Tup) else prop.items
            values = [_milliseconds(node, _literal(node)) for node in nodes]
            if prop.name in ACTIONS:
                step = {prop.name: values}
                _step(step)
                data["steps"].append(step)
            elif prop.name == "select":
                if len(values) != 2:
                    raise CaptureError('a selector is written: select name "css selector"')
                data["selectors"][values[0]] = values[1]
            elif prop.name in ("url", "viewport", "device", "js_enabled", "scale", "color_scheme"):
                if not values:
                    raise CaptureError(f"{prop.name} needs a value")
                data[prop.name] = values if len(values) > 1 else values[0]
            else:
                raise CaptureError(f"unknown capture step `{prop.name}`, expected select, url, viewport, device, js_enabled, "
                                   f"scale, color_scheme or {', '.join(ACTIONS)}")
        span = block.span
        return build_script(data, block.name.value)
    except CaptureError as error:
        raise BeatError([Diagnostic("E0801", str(error), span)]) from error


def load_scripts(path: Path) -> list[CaptureScript]:
    """Read every capture in a .beat, .yaml, .yml or .json file."""
    text = path.read_text()
    if path.suffix == ".beat":
        scripts = [_from_block(block) for block in parse(text).captures]
        if not scripts:
            raise CaptureError(f'{path.name} has no `capture "name" {{ ... }}` block')
    else:
        if path.suffix == ".json":
            data = json.loads(text)
        else:
            try:
                import yaml
            except ImportError as error:
                raise CaptureError("YAML scripts need PyYAML: pip install 'explainer-dsl[demo]', or write the script as JSON") from error
            data = yaml.safe_load(text)
        entries = data["captures"] if isinstance(data, dict) and "captures" in data else [data]
        if not isinstance(entries, list):
            raise CaptureError("captures must be a list")
        scripts = [build_script(entry, path.stem) for entry in entries]
    seen = set()
    for script in scripts:
        if (script.name, script.device) in seen:
            raise CaptureError(f"capture `{script.name}` records {script.device} twice, set `device` to tell them apart")
        seen.add((script.name, script.device))
    return scripts


@contextmanager
def chromium(*, webgpu: bool = False):
    """A headless browser that always closes, preferring the installed Chrome over a download."""
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError as error:
        raise CaptureError("capture needs Playwright: pip install 'explainer-dsl[demo]'") from error
    with sync_playwright() as driver:
        options = {"args": ["--enable-gpu", "--enable-unsafe-webgpu", "--disable-webgl"]} if webgpu else {}
        try:
            browser = driver.chromium.launch(channel="chrome", **options)
        except Error:
            browser = driver.chromium.launch(**options)
        try:
            yield browser
        finally:
            browser.close()


def cursor_point(rect: dict) -> tuple[float, float]:
    """Where a hand lands on a control: right of and below the middle, so the label stays readable."""
    return (rect["x"] + rect["w"] / 2 + min(rect["w"] * 0.26, 30), rect["y"] + rect["h"] / 2 + min(rect["h"] * 0.22, 10))


class _Recorder:
    def __init__(self, page, script: CaptureScript, folder: Path):
        self.page, self.script, self.folder = page, script, folder
        # A selector used directly in a step is a target too, under its own text.
        used = [step.args["target"] for step in script.steps if "target" in step.args]
        self.selectors = {**script.selectors, **{t: t for t in used if t not in script.selectors}}
        self.states: list[dict] = []
        self.clock = 0.0

    def locate(self, target: str):
        return self.page.locator(self.selectors[target]).first

    def box(self, target: str) -> dict | None:
        found = self.page.locator(self.selectors[target])
        box = found.first.bounding_box() if found.count() else None
        if not box or not box["width"] or not box["height"]:
            return None
        w, h = self.script.viewport
        across = min(w, box["x"] + box["width"]) - max(0, box["x"])
        down = min(h, box["y"] + box["height"]) - max(0, box["y"])
        shown = max(0, across) * max(0, down) / (box["width"] * box["height"])
        return {"x": round(box["x"], 3), "y": round(box["y"], 3), "w": round(box["width"], 3), "h": round(box["height"], 3),
                "visible": shown >= 0.6}

    def reach(self, target: str, action: str) -> dict:
        self.locate(target).wait_for(state="visible", timeout=MAX_TIMEOUT_MS)
        box = self.box(target)
        if not box or not box["visible"]:
            raise CaptureError(f"{action}: `{target}` is outside the viewport, scroll to it first")
        # A trial click proves the control receives input. It may scroll a strip that clips it, so measure again after.
        point = cursor_point(box)
        self.locate(target).click(trial=True, position={"x": point[0] - box["x"], "y": point[1] - box["y"]}, timeout=MAX_TIMEOUT_MS)
        return self.box(target)

    def record(self, action: str, *, target: str | None = None, name: str | None = None, step: int):
        if len(self.states) >= MAX_FRAMES:
            raise CaptureError(f"capture passed {MAX_FRAMES} frames, shorten the typing or scrolling")
        index = len(self.states)
        image = f"{self.script.device}-{index:03d}.png"
        shot = self.page.screenshot(animations="disabled", caret="hide")
        (self.folder / image).write_bytes(shot)
        state = {
            "index": index, "step": step, "action": action, "at_ms": round(self.clock, 2), "image": image,
            "sha256": hashlib.sha256(shot).hexdigest(), "url": self.page.url,
            "background": self.page.evaluate(PAGE_BACKGROUND),
            "scroll_y": self.page.evaluate("scrollY"),
            "rects": {key: box for key in self.selectors if (box := self.box(key))},
        }
        if target:
            state["target"] = target
        if name:
            state["name"] = name
        self.states.append(state)

    def settle(self):
        """Wait for navigation, fonts and layout. Two equal screenshots in a row mean the page is still."""
        self.page.wait_for_load_state("load", timeout=MAX_TIMEOUT_MS)
        previous = None
        for _ in range(20):
            shot = hashlib.sha256(self.page.screenshot(animations="disabled", caret="hide")).digest()
            if shot == previous:
                return
            previous = shot
            self.page.wait_for_timeout(60)

    def touch(self) -> bool:
        return self.script.viewport[0] < 600

    def press(self, target: str):
        point = cursor_point(self.reach(target, "click"))
        if self.touch():
            self.page.touchscreen.tap(*point)
        else:
            self.page.mouse.click(*point)
        # A link navigates a moment after the click returns.
        self.page.wait_for_timeout(250)
        self.settle()

    def hover(self, target: str, step: int):
        point = cursor_point(self.reach(target, "hover"))
        if not self.touch():
            self.page.mouse.move(*point)
            self.settle()
        self.record("hover", target=target, step=step)

    def run(self):
        for number, step in enumerate(self.script.steps):
            args = step.args
            match step.action:
                case "goto":
                    self.page.goto(urljoin(self.script.url, args.get("url") or ""), wait_until="load", timeout=MAX_TIMEOUT_MS)
                    self.settle()
                    self.record("goto", step=number)
                case "wait":
                    self.page.wait_for_timeout(args["ms"])
                    self.clock += args["ms"]
                    self.record("wait", step=number)
                case "hover":
                    self.hover(args["target"], number)
                case "click":
                    self.hover(args["target"], number)
                    self.press(args["target"])
                    self.record("click", target=args["target"], step=number)
                case "type":
                    field_box = self.locate(args["target"])
                    if not field_box.evaluate("el => el === document.activeElement"):
                        self.press(args["target"])
                    for key in args["text"]:
                        self.page.keyboard.type(key)
                        self.clock += args["cadence_ms"]
                        self.record("type", target=args["target"], step=number)
                case "scroll":
                    self.scroll(args["y"], args["duration_ms"], number)
                case "snapshot":
                    if any(state.get("name") == args["name"] for state in self.states):
                        raise CaptureError(f"snapshot name `{args['name']}` is used twice")
                    self.settle()
                    self.record("snapshot", name=args["name"], step=number)

    def scroll(self, y: float, duration_ms: float, step: int):
        start = self.page.evaluate("scrollY")
        frames = max(1, round(duration_ms / 1000 * SCROLL_FPS))
        for frame in range(1, frames + 1):
            u = frame / frames
            at = start + (y - start) * u * u * (3 - 2 * u)
            self.page.evaluate("y => window.scrollTo({top: y, behavior: 'instant'})", at)
            self.clock += duration_ms / frames
            self.record("scroll", step=step)


def capture_device(browser, script: CaptureScript, folder: Path) -> dict:
    width, height = script.viewport
    touch = width < 600
    context = browser.new_context(
        viewport={"width": width, "height": height}, device_scale_factor=script.scale, java_script_enabled=script.js_enabled,
        color_scheme=script.color_scheme, reduced_motion="reduce", is_mobile=touch, has_touch=touch)
    try:
        recorder = _Recorder(context.new_page(), script, folder)
        recorder.run()
    finally:
        context.close()
    return {
        "url": script.url, "viewport": {"w": width, "h": height, "scale": script.scale}, "touch": touch,
        "js_enabled": script.js_enabled, "browser": browser.version, "selectors": recorder.selectors, "states": recorder.states,
    }


def _record_device(script: CaptureScript, folder: Path) -> dict:
    from playwright.sync_api import Error

    for stale in folder.glob(f"{script.device}-[0-9][0-9][0-9].png"):
        stale.unlink()
    try:
        with chromium() as browser:
            return capture_device(browser, script, folder)
    except Error as error:
        raise CaptureError(f"{script.name} on {script.device}: {str(error).splitlines()[0]}") from error


def capture_all(scripts: list[CaptureScript], out: Path) -> list[Path]:
    """Record every script side by side. Scripts that share a name become devices in one manifest."""
    folders = {script.name: out / script.name for script in scripts}
    for folder in folders.values():
        folder.mkdir(parents=True, exist_ok=True)
    # Playwright's sync driver belongs to one thread, so each recording runs its own browser.
    with ThreadPoolExecutor(MAX_BROWSERS) as pool:
        tracks = list(pool.map(lambda script: _record_device(script, folders[script.name]), scripts))
    manifests = []
    for name, folder in folders.items():
        manifest = folder / MANIFEST
        manifest.write_text(json.dumps({
            "schema": SCHEMA, "name": name, "captured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "devices": {script.device: track for script, track in zip(scripts, tracks) if script.name == name},
        }, indent=1) + "\n")
        manifests.append(manifest)
    return manifests


def load_manifest(path: Path) -> dict:
    """Read a manifest and prove that every recorded image is still the one that was captured."""
    source = path / MANIFEST if path.is_dir() else path
    if not source.is_file():
        raise CaptureError(f"no {MANIFEST} at {path}")
    try:
        data = json.loads(source.read_text())
    except ValueError as error:
        raise CaptureError(f"{source.name} is not valid JSON") from error
    if not isinstance(data, dict) or data.get("schema") != SCHEMA or not data.get("devices"):
        raise CaptureError(f"{source} is not a {SCHEMA} manifest")
    for device, track in data["devices"].items():
        if not track.get("states"):
            raise CaptureError(f"{device} has no captured states")
        for state in track["states"]:
            image = source.parent / state["image"]
            if not image.is_file():
                raise CaptureError(f"captured image {state['image']} is missing")
            if hashlib.sha256(image.read_bytes()).hexdigest() != state["sha256"]:
                raise CaptureError(f"captured image {state['image']} changed since it was recorded")
    return data


def describe(manifest: Path) -> str:
    """A readable index of states and targets, for whoever writes the deck."""
    data = load_manifest(manifest)
    lines = []
    for device, track in data["devices"].items():
        view = track["viewport"]
        lines.append(f"{data['name']}/{device}  {view['w']}x{view['h']} @{view['scale']:g}x  js={'on' if track['js_enabled'] else 'off'}  {track['url']}")
        runs: list[list[dict]] = []
        for state in track["states"]:
            if runs and state["action"] in ("type", "scroll") and runs[-1][-1]["step"] == state["step"]:
                runs[-1].append(state)
            else:
                runs.append([state])
        for run in runs:
            first, last = run[0], run[-1]
            span = f"{first['index']}" if first is last else f"{first['index']}..{last['index']}"
            what = " ".join(filter(None, (first["action"], first.get("target"), first.get("name"))))
            seen = ", ".join(f"{key} ({r['x']:g}, {r['y']:g}, {r['w']:g}, {r['h']:g})" for key, r in last["rects"].items() if r["visible"])
            lines.append(f"  {span:>9}  {what:<24} {seen}")
    return "\n".join(lines)
