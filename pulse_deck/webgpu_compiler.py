"""Typecheck Pulse scenes and specialize a WebGPU pipeline at compile time."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from string import Template

from . import syntax as s
from .diagnostics import PulseError, Diagnostic
from .ir import GpuLayer, SceneIR
from .parser import parse

# Required parameters have no default. Positional arguments follow declaration order.
_TIMING = {"start": 0.0, "end": None}
_INK = {"color": "#fff9ec", "x": 540.0, "y": 720.0}
_SDF = dict(radius=290.0, smooth_k=0.15, spin=0.0, contours=0.0, speed=1.0, **_INK, **_TIMING)
_EFFECTS = ("bloom", "chromatic_aberration", "kinetic_blur", "film_grain", "vignette", "camera_dolly", "dof")
_PARAMS = {
    "gpu_text_layer": dict(
        text=None,
        size=80.0,
        x=64.0,
        y=64.0,
        weight="bold",
        color="#fff9ec",
        rise=68.0,
        stiffness=130.0,
        damping=16.0,
        **_TIMING,
    ),
    "gpu_bar": dict(width=None, height=32.0, duration=None, **_INK, **_TIMING),
    "gpu_particles": dict(count=None, field="curl", radius=360.0, gain=1.0, **_INK, **_TIMING),
    "sdf_morph": {"from": None, "to": None, "duration": None, **_SDF},
    "sdf_boolean": dict(op=None, a="circle", b="box", **_SDF),
    **{name: {"amount": 1.0} for name in _EFFECTS},
}
_SHAPES = ("circle", "box", "ring", "grid")
_CHOICES = dict(
    field=("curl", "orbital", "vortex"),
    weight=("regular", "bold", "italic", "black"),
    op=("union", "subtract", "smooth_union"),
    a=_SHAPES,
    b=_SHAPES,
    **{"from": _SHAPES, "to": _SHAPES},
)
_LIMITS = {
    "size": (1, 1024),
    "count": (1, 1_000_000),
    "stiffness": (0.001, 1e5),
    "damping": (0, 1000),
    "smooth_k": (0, 2),
    "contours": (0, 200),
    "gain": (0, 8),
    "width": (1, 8192),
    "height": (1, 8192),
    "speed": (0, 100),
    "radius": (1, 1e4),
    "amount": (0, 1),
}


def _fail(node, message):
    raise PulseError([Diagnostic("E0900", message, node.span)])


def _color(node):
    if not isinstance(node, s.Str) or not re.fullmatch("#[0-9a-fA-F]{6}", node.value):
        _fail(node, "expected a quoted #RRGGBB color")
    return node.value


def _value(name, node):
    if name == "color":
        return _color(node)
    if name == "text":
        if not isinstance(node, s.Str) or not node.value.strip():
            _fail(node, "expected a nonempty string")
        return node.value
    if name in _CHOICES:
        if not isinstance(node, s.Ref) or len(node.path) != 1 or node.path[0] not in _CHOICES[name]:
            _fail(node, f"{name} must be one of {', '.join(_CHOICES[name])}")
        return node.path[0]
    units = ("", "s") if name in ("start", "end", "duration") else ("",)
    if not isinstance(node, s.Num) or node.unit not in units:
        _fail(node, f"expected a number for {name} (units: {units})")
    lo, hi = _LIMITS.get(name, (-1e6, 1e6))
    if not lo <= node.value <= hi or (name in ("count", "size") and not node.value.is_integer()):
        _fail(
            node,
            f"invalid {name}, expected {lo:g} to {hi:g}" + (" (integer)" if name in ("count", "size") else ""),
        )
    return node.value


def _layer(prop, seconds):
    if prop.name not in _PARAMS:
        _fail(prop, f"unknown WebGPU primitive {prop.name}")
    args = _PARAMS[prop.name].copy()
    seen = set()
    named = False
    for i, item in enumerate(prop.items):
        if isinstance(item, s.Named):
            named = True
            key, node = item.name, item.value
        elif named or i >= len(args):
            _fail(item, "unexpected positional argument")
        else:
            key, node = list(args)[i], item
        if key not in args or key in seen:
            _fail(item, f"unknown or repeated argument {key} in {prop.name}")
        seen.add(key)
        args[key] = _value(key, node)
    if "end" in args:
        if args["end"] is None:
            args["end"] = seconds
        if not 0 <= args["start"] < args["end"] <= seconds:
            _fail(prop, "layer requires 0 <= start < end <= scene duration")
    if "duration" in args:
        if args["duration"] is None:
            args["duration"] = args["end"] - args["start"]
        if args["duration"] <= 0:
            _fail(prop, "duration must be positive")
    for key, value in args.items():
        if value is None:
            _fail(prop, f"{prop.name} requires {key}")
    return GpuLayer(prop.name, args, prop.span)


def parse_scenes(source: str) -> tuple[SceneIR, ...]:
    return check_scenes(parse(source))


def check_scenes(program: s.Program) -> tuple[SceneIR, ...]:
    deck = program.deck
    if program.effects:
        _fail(program.effects[0], "custom effects cannot be executed on WebGPU")
    if not deck.stmts or deck.aspect:
        _fail(deck, "use a deck with scene blocks and specify pixel dimensions at render time")
    scenes = []
    cursor = 0.0
    for stmt in deck.stmts:
        if not isinstance(stmt, s.Pulse) or stmt.kind != "scene" or not stmt.props:
            _fail(stmt, "expected scene 5s { ... }")
        if len(stmt.items) not in (1, 2) or not isinstance(stmt.items[0], s.Num) or stmt.items[0].unit != "s":
            _fail(stmt, 'expected scene duration in seconds and optional "#RRGGBB"')
        seconds = _value("duration", stmt.items[0])
        if seconds <= 0:
            _fail(stmt, "scene duration must be positive")
        background = _color(stmt.items[1]) if len(stmt.items) == 2 else "#080811"
        layers = tuple(_layer(prop, seconds) for prop in stmt.props)
        effects = [layer.kind for layer in layers if layer.kind in _EFFECTS]
        if len(set(effects)) != len(effects) or len(effects) == len(layers):
            _fail(stmt, "a scene needs drawing layers and at most one of each effect")
        scenes.append(SceneIR(cursor, seconds, background, layers))
        cursor += seconds
    return tuple(scenes)


def spring(t: float, stiffness: float, damping: float) -> float:
    """Unit mass, unit step, initially stationary. Same solution as the shader."""
    if stiffness <= 0 or damping < 0:
        raise ValueError("expected positive stiffness and nonnegative damping")
    t = max(t, 0.0)
    h = damping / 2
    disc = stiffness - h * h
    w = math.sqrt(abs(disc))
    if abs(disc) < 1e-5:
        return 1 - (1 + h * t) * math.exp(-h * t)
    if disc > 0:
        return 1 - math.exp(-h * t) * (math.cos(w * t) + h / w * math.sin(w * t))
    slow = -stiffness / (h + w)
    fast = -h - w
    return 1 + (fast * math.exp(slow * t) - slow * math.exp(fast * t)) / (2 * w)


@dataclass(frozen=True)
class Compiled:
    width: int
    height: int
    seconds: float
    wgsl: str
    atlas: bytes
    atlas_size: tuple[int, int]
    particles: int
    text_layers: int
    post: bool

    @classmethod
    def read(cls, path: Path) -> Compiled:
        """Reload an emitted pipeline without the original fonts or source deck."""
        meta = json.loads(path.with_suffix(".json").read_text())
        meta["atlas_size"] = tuple(meta["atlas_size"])
        atlas = path.with_suffix(".r8").read_bytes()
        if len(atlas) != math.prod(meta["atlas_size"]):
            raise ValueError("atlas size does not match its manifest")
        return cls(wgsl=path.read_text(), atlas=atlas, **meta)

    def write(self, path: Path):
        """Save the standalone shader plus the font-independent texture and draw counts."""
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.wgsl)
        path.with_suffix(".r8").write_bytes(self.atlas)
        meta = {k: v for k, v in vars(self).items() if k not in ("wgsl", "atlas")}
        path.with_suffix(".json").write_text(json.dumps(meta, indent=2))


def _atlas(layers, font_dir):
    if not layers:
        return b"\0", (1, 1), []
    from PIL import Image, ImageDraw, ImageFont

    runs = []
    x = y = height = 0
    for layer in layers:
        a = layer.args
        weight = a["weight"]
        if font_dir:
            font = ImageFont.truetype(str(Path(font_dir) / f"{weight}.ttf"), int(a["size"]))
        elif Path("/System/Library/Fonts/HelveticaNeue.ttc").exists():
            font = ImageFont.truetype(
                "/System/Library/Fonts/HelveticaNeue.ttc",
                int(a["size"]),
                index={"regular": 0, "bold": 1, "italic": 2, "black": 9}[weight],
            )
        else:
            suffix = {"regular": "", "bold": "-Bold", "italic": "-Oblique", "black": "Condensed-Bold"}[weight]
            font = ImageFont.truetype(f"DejaVuSans{suffix}.ttf", int(a["size"]))
        left, top, right, bottom = font.getbbox(a["text"])
        w, h = right - left + 24, bottom - top + 24
        if x + w > 4096:
            x, y = 0, height
        if w > 4096 or y + h > 8192:
            _fail(layer, "text atlas exceeds 4096 x 8192 pixels")
        runs.append((x, y, w, h, left, top, font, a["text"]))
        height = max(height, y + h)
        x += w
    atlas = Image.new("L", (max(run[0] + run[2] for run in runs), height))
    pen = ImageDraw.Draw(atlas)
    for x, y, w, h, left, top, font, text in runs:
        pen.text((x + 12 - left, y + 12 - top), text, font=font, fill=255)
    return atlas.tobytes(), atlas.size, [run[:5] for run in runs]


def _rgb(color):
    return "vec3f(" + ", ".join(str(int(color[i : i + 2], 16) / 255) for i in (1, 3, 5)) + ")"


def _geometry(layer, local):
    a = layer.args
    if layer.kind == "gpu_bar":
        return f"""if {local} {{
            let p = pixel.xy - vec2f({a["x"]},{a["y"]});
            let w = {a["width"]} * min(1.0, (time - {a["start"]}) / {a["duration"]});
            if p.x >= 0.0 && p.x < w && p.y >= 0.0 && p.y < {a["height"]} {{
                rgb = {_rgb(a["color"])};
            }}
        }}"""
    if layer.kind == "sdf_morph":
        # Polynomial easing near both endpoints. k=0 gives a linear distance blend.
        distance = f"""let u = clamp(t / {a["duration"]}, 0.0, 1.0);
            let blend = mix(u, smoothstep(0.0,1.0,u), min(1.0, {a["smooth_k"]}));
            let d = mix({a["from"]}(p), {a["to"]}(p), blend);"""
    else:
        op = {
            "union": "min(da,db)",
            "subtract": "max(da,-db)",
            "smooth_union": f"smooth_union(da,db,{a['smooth_k']})",
        }[a["op"]]
        distance = f"""let delta = vec2f(0.3*cos(t*1.8),0.18*sin(t*2.0));
            let da = {a["a"]}(p+delta);
            let db = {a["b"]}(p-delta);
            let d = {op};"""
    return f"""if {local} {{
            let t = (time - {a["start"]}) * {a["speed"]};
            let p = rotate((pixel.xy - vec2f({a["x"]},{a["y"]})) / {a["radius"]}, -t*{a["spin"]});
            {distance}
            rgb = paint(rgb,p,d,t,{_rgb(a["color"])},{a["radius"]},{a["contours"]});
        }}"""


def _letters(index, rect, a, active, blur, dims):
    x, y, w, h, left = rect
    return f"""case {index}u: {{
            if {active} {{
                let t = time - {a["start"]};
                let p = spring(t,{a["stiffness"]},{a["damping"]});
                let offset = (1.0-p)*{a["rise"]};
                let velocity = (p-spring(t-0.008,{a["stiffness"]},{a["damping"]}))*{a["rise"]};
                let pixel = q * vec2f({w},{h});
                let pos = pixel + vec2f({a["x"] + left - 12},{a["y"] - 12}+offset);
                let dims = vec2f({dims[0]},{dims[1]});
                let uv = (vec2f({x},{y})+pixel)/dims;
                let alpha = {"1.0" if not a["rise"] else "clamp(p,0.0,1.0)"};
                let blur = min(2.5,abs(velocity)*{blur})/dims.y;
                return Sprite(clip(pos),uv,vec4f({_rgb(a["color"])},alpha),blur);
            }}
        }}"""


def compile_beat(source: str, width=1080, height=1440, *, font_dir=None) -> Compiled:
    """No device required. Only glyph masks need Pillow during compilation."""
    if not all(type(n) is int and 1 <= n <= 8192 for n in (width, height)):
        raise ValueError("pixel dimensions must be integers between 1 and 8192")
    scenes = parse_scenes(source)
    text = [layer for sc in scenes for layer in sc.layers if layer.kind == "gpu_text_layer"]
    atlas, dims, rects = _atlas(text, font_dir)
    geometry, letters, fields, post = [], [], [], []
    count = 0
    for sc in scenes:
        start = sc.start
        stop = sc.start + sc.seconds
        active = f"time >= {start} && time < {stop}"
        fx = {layer.kind: layer.args["amount"] for layer in sc.layers if layer.kind in _EFFECTS}
        if any(fx.get(k) for k in ("bloom", "chromatic_aberration", "film_grain", "vignette", "camera_dolly")):
            params = ", ".join(
                str(fx.get(k, 0.0)) for k in ("bloom", "chromatic_aberration", "film_grain", "vignette")
            )
            post.append(f"""if {active} {{
        fx = vec4f({params});
        zoom = 1.0 + {fx.get("camera_dolly", 0.0)} * 0.32 * smoothstep({start},{stop},time);
    }}""")
        shapes = []
        first = 0
        for layer in sc.layers:
            if layer.kind in _EFFECTS:
                continue
            a = dict(layer.args)
            a["start"] += start
            a["end"] += start
            visible = f"time >= {a['start']} && time < {a['end']}"
            if layer.kind == "gpu_text_layer":
                index = len(letters)
                letters.append(_letters(index, rects[index], a, visible, fx.get("kinetic_blur", 0.0), dims))
            elif layer.kind == "gpu_particles":
                last = first + int(a["count"])
                if last > 1_000_000:
                    _fail(layer, "scene exceeds one million particles")
                mode = _CHOICES["field"].index(a["field"])
                fields.append(f"""if {visible} && id >= {first}u && id < {last}u {{
        generated[id] = field(id,{mode}u,time - {a["start"]},vec2f({a["x"]},{a["y"]}),
                              {a["radius"]},{_rgb(a["color"])},{a["gain"]},{fx.get("dof", 0.0)});
        return;
    }}""")
                first = last
            else:
                shapes.append(_geometry(GpuLayer(layer.kind, a, layer.span), visible))
        count = max(count, first)
        geometry.append(f"""if {active} {{
        var rgb = {_rgb(sc.background)};
        {chr(10).join(shapes)}
        return vec4f(rgb,1);
    }}""")
    template = Template(Path(__file__).with_name("webgpu.wgsl").read_text())
    shader = template.substitute(
        width=width,
        height=height,
        count=f"{count}u",
        **{
            k: "\n    ".join(v)
            for k, v in {"geometry": geometry, "letters": letters, "fields": fields, "post": post}.items()
        },
    )
    return Compiled(
        width, height, scenes[-1].start + scenes[-1].seconds, shader, atlas, dims, count, len(text), bool(post)
    )
