"""Checked studio settings, scene data and offline WebGPU assets for Welch stages."""

from __future__ import annotations

import base64
import html
import json
import math
from dataclasses import asdict, dataclass, replace
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING

from . import syntax as s
from .cinema import CINEMA_PROPS, optics, particle_field, sim_clock
from .ir import WELCH_ROWS, PulseIR
from .styles import STYLES
from .subframes import Signal, Subframe, expression, subframe

if TYPE_CHECKING:
    from .checker import Checker, NumV

CAMERA_PROPS = ("camera_dolly", "camera_orbit")
STUDIO_PROPS = (*CAMERA_PROPS, *CINEMA_PROPS)
FACES = ("wave", "matrix", "bell", "sliders", "route", "banks", "quad", "swatches", "atlas", "bits", "raster")
PALETTE = {
    "cobalt": "#5B8DEF",
    "emerald": "#34C77B",
    "vermilion": "#E85D3F",
    "amber": "#F2A93B",
    "ivory": "#F4EFE6",
}
# Scale only known, compatible units. Values remain in their original units for labels.
SCALES = {
    "bytes": {
        "B": 1,
        "KB": 1e3,
        "MB": 1e6,
        "GB": 1e9,
        "TB": 1e12,
        "KiB": 1024,
        "MiB": 1024**2,
        "GiB": 1024**3,
    },
    "count": {"": 1, "K": 1e3, "M": 1e6, "Billion": 1e9},
}


@dataclass(frozen=True)
class Dolly:
    zoom: float = 1.035
    yaw: float = 12
    pitch: float = 2


@dataclass(frozen=True)
class StudioSettings:
    camera: Dolly = Dolly()
    cinema: dict | None = None
    particles: dict | None = None
    geometry_clock: float = 1
    particle_clock: float = 1


@dataclass(frozen=True)
class Measure:
    label: str
    color: str
    value: float
    display: str
    scale: float  # linear dimension, relative to the largest object


@dataclass(frozen=True)
class Layer:
    label: str
    color: str
    description: str
    symbol: str | None = None
    subframe: Subframe | None = None


@dataclass(frozen=True)
class StudioScene:
    camera: Dolly
    rows: tuple[Measure | Layer, ...]
    poster: bool
    ratio: str = ""
    focus: int | None = None
    framing: str = "roundtrip"
    cutaway: bool = False
    plane: Signal | None = None
    cinema: dict | None = None
    particles: dict | None = None
    geometry_clock: float = 1
    particle_clock: float = 1


def _options(check: Checker, values: tuple[s.Item, ...], keys: tuple[str, ...]) -> dict:
    """Positional shorthand and named options share the same validation."""
    result = {}
    for i, item in enumerate(values):
        if isinstance(item, s.Named):
            key, value = item.name, item.value
        elif i < len(keys):
            key, value = keys[i], item
        else:
            check.err("E0901", f"expected {', '.join(keys)}", item.span)
            continue
        if key not in keys:
            check.err("E0901", f"unknown option {key}, expected {', '.join(keys)}", item.span)
        elif key in result:
            check.err("E0102", f"duplicate {key}", item.span)
        else:
            result[key] = value
    return result


def _camera(check: Checker, prop: s.Prop, fallback: Dolly) -> Dolly:
    if prop.name == "camera_orbit":
        options = _options(check, prop.items, ("yaw", "pitch"))
        yaw = options.get("yaw")
        pitch = options.get("pitch", s.Num(0, "", prop.span))
        if not all(
            isinstance(v, s.Num) and not v.unit and abs(v.value) <= limit
            for v, limit in ((yaw, 60), (pitch, 10))
        ):
            check.err("E0901", "camera_orbit needs yaw ±60 and optional pitch ±10 degrees", prop.span)
            return fallback
        return Dolly(fallback.zoom, yaw.value, pitch.value)
    bounds = ((0.9, 1.08), (-18, 18), (-6, 6))
    axes = ("zoom", "yaw", "pitch")
    options = _options(check, prop.items, axes)
    values = [options.get(key) for key in axes]
    if not all(
        isinstance(v, s.Num) and not v.unit and lo <= v.value <= hi for v, (lo, hi) in zip(values, bounds)
    ):
        check.err(
            "E0901",
            "camera_dolly needs zoom 0.9..1.08, yaw ±18 and pitch ±6 degrees",
            prop.span,
            "camera outside the studio",
            "try camera_dolly(1.04, 12, 2)",
        )
        return fallback
    return Dolly(*(v.value for v in values))


def _settings(check: Checker, defaults: StudioSettings, props: dict[str, s.Prop]) -> StudioSettings:
    camera = defaults.camera
    for name in CAMERA_PROPS:
        if name in props:
            camera = _camera(check, props[name], camera)
    changes = {"camera": camera}
    if "cinema_post" in props:
        changes["cinema"] = optics(check, props["cinema_post"])
    if "particle_field" in props:
        changes["particles"] = particle_field(check, props["particle_field"])
    for name in ("sim_clock", "dust_clock"):
        if name in props:
            for clock, rate in sim_clock(check, props[name]).items():
                changes["geometry_clock" if clock == "geometry" else "particle_clock"] = rate
    return replace(defaults, **changes)


def check_studio(check: Checker, deck: s.Deck, enabled: bool) -> tuple[str | None, StudioSettings]:
    defaults = StudioSettings()
    seen = set()
    for stmt in deck.stmts:
        if not isinstance(stmt, (s.WelchStage, s.Theme)):
            continue
        if type(stmt) in seen:
            check.err("E0102", "duplicate theme or welch_stage", stmt.span)
        seen.add(type(stmt))
        if not enabled:
            check.err("E0901", "welch3d needs a 3D scene", stmt.span)
        if isinstance(stmt, s.Theme):
            continue
        settings = {}
        for prop in stmt.props:
            if prop.name not in STUDIO_PROPS:
                check.err("E0901", f"welch_stage accepts {', '.join(STUDIO_PROPS)}", prop.span)
            elif prop.name in settings:
                check.err("E0102", f"duplicate {prop.name}", prop.span)
            else:
                settings[prop.name] = prop
        defaults = _settings(check, defaults, settings)
    return ("welch3d" if enabled else None), defaults


def _dimension(unit: str) -> tuple[str, float]:
    for name, scales in SCALES.items():
        if unit in scales:
            return name, scales[unit]
    prefix, _, noun = unit.partition(" ")
    if noun in ("tokens", "weights", "parameters") and prefix in ("K", "M", "B"):
        return noun, {"K": 1e3, "M": 1e6, "B": 1e9}[prefix]
    return unit, 1


def _is_cut(item: s.Item) -> bool:
    return (isinstance(item, s.Ref) and item.path == ("cut",)) or (
        isinstance(item, s.Str) and item.value == "cut"
    )


def _display(number: NumV, places: int | None = None) -> str:
    """Keep the precision of the evidence, including sub-percent measurements."""
    unit = number.unit
    space = _dimension(unit)[0] == "bytes" or unit in ("tokens", "weights", "parameters")
    exact = f"{int(number.value):,}" if number.value.is_integer() else str(number.value)
    if places is not None:
        exact = f"{number.value:,.{places}f}"
    return exact + (" " if space else "") + unit


def _label(check: Checker, item: s.Item, field: str, limit: int) -> str:
    text = check.text(item, None, field, formatter=_display).strip()
    if not text or len(text) > limit:
        check.err("E0902", f"{field} needs 1..{limit} visible characters", item.span)
    return text


def lower_welch(
    check: Checker, node: s.Pulse, props: dict[str, list[s.Prop]], beat: PulseIR, defaults: StudioSettings
) -> None:
    """Lower into the same Render.show operation as every other Pulse card."""
    card = beat.card
    if len(node.items) == 1:
        card["title"] = _label(check, node.items[0], "title", 36)
    else:
        check.err("E0104", f"{node.kind} needs a quoted title", node.span)
    for name, limit in (("subtitle", 55), ("takeaway", 46), ("detail", 60)):
        if name in props:
            prop = props[name][0]
            if len(prop.items) != 1:
                check.err("E0105", f"{name} takes one line", prop.span)
            else:
                card[name] = _label(check, prop.items[0], name, limit)
    poster = beat.index == 0
    starts_hidden = any(
        prop.items and not _is_cut(prop.items[0])
        for name in ("enter", "transition")
        for prop in props.get(name, [])
    )
    if poster and (
        not card.get("subtitle")
        or card["subtitle"].casefold() == card.get("title", "").casefold()
        or starts_hidden
    ):
        check.err(
            "E0903",
            "frame zero needs a distinct subtitle and a fully visible stage",
            node.span,
            "poster must start composed",
            "add subtitle and remove entrance effects",
        )
    settings = _settings(check, defaults, {key: props[key][0] for key in STUDIO_PROPS if key in props})
    if "enter" not in props and "transition" not in props:
        card["enter"] = "cut"

    row = WELCH_ROWS[node.kind]
    measures = row in ("cube", "bar")
    items = props.get(row, [])
    low, high = {"cube": (2, 2), "bar": (2, 4), "layer": (2, 6), "stage": (2, 5)}[row]
    if not low <= len(items) <= high:
        check.err("E0902", f"{node.kind} needs {low}..{high} {row} entries", node.span)
        return
    layers, readings, dimensions = [], [], set()
    for item in items:
        if len(item.items) != 3 and (measures or len(item.items) != 4):
            shape = "metric" if measures else '"description"'
            check.err("E0902", f'expected {row} "label" {shape} color', item.span)
            continue
        name, value, *style = item.items
        surface = (
            "subframe"
            if any(isinstance(v, s.Call) or (isinstance(v, s.Named) and v.name == "subframe") for v in style)
            else "face"
        )
        opts = _options(check, style, ("color",) if measures else ("color", surface))
        if "color" not in opts:
            check.err("E0902", f"{row} needs a color", item.span)
            continue
        label = _label(check, name, row, 21)
        color = check.word(opts["color"], tuple(PALETTE), "studio color") or "ivory"
        if not measures:
            symbol = check.word(opts["face"], FACES, "face") if "face" in opts else None
            animated = subframe(check, opts["subframe"]) if "subframe" in opts else None
            layers.append(Layer(label, color, _label(check, value, "description", 22), symbol, animated))
            continue
        number = check.ground_dataviz(value, check.number(value), row)
        if not number:
            continue
        dim, factor = _dimension(number.unit)
        dimensions.add(dim)
        amount = number.value * factor
        if not math.isfinite(amount) or amount <= 0:
            check.err("E0902", f"{row} needs a positive finite measurement", value.span)
            continue
        display = _display(number)
        if isinstance(value, s.Call) and value.name == "round" and len(value.args) == 2:
            places = value.args[1]
            if isinstance(places, s.Num) and 0 <= places.value <= 10:
                display = _display(number, int(places.value))
        if len(display) > 15:
            check.err(
                "E0902", "label too wide, round the metric explicitly with round(value, places)", value.span
            )
        readings.append((label, color, amount, display))
    ratio = ""
    show_ratio = True
    if "ratio" in props:
        prop = props["ratio"][0]
        if len(prop.items) != 1:
            check.err("E0105", "ratio takes on or off", prop.span)
        else:
            show_ratio = check.word(prop.items[0], ("on", "off"), "ratio") == "on"
    if len(dimensions) > 1:
        check.err("E0305", f"{row} measurements need compatible units", node.span)
    if readings:
        peak = max(value for _, _, value, _ in readings)
        for label, color, amount, display in readings:
            fraction = amount / peak
            scale = math.cbrt(fraction) if row == "cube" else fraction
            if scale < 0.006:
                check.err(
                    "E0903",
                    f"{row} would disappear at this scale",
                    node.span,
                    "subpixel detail",
                    "use closer measurements or split the comparison",
                )
            layers.append(Measure(label, color, amount, display, scale))
        if row == "cube" and len(readings) == 2 and show_ratio:
            factor = readings[0][2] / readings[1][2]
            ratio = f"{factor:,.2f}".rstrip("0").rstrip(".") + "×" if factor >= 0.01 else f"{factor:.3g}×"
    focus, framing = None, "roundtrip"
    if "focus_slab" in props:
        prop = props["focus_slab"][0]
        if len(prop.items) not in (1, 2) or not isinstance(prop.items[0], s.Str):
            check.err("E0904", 'use focus_slab "layer name" with an optional camera move', prop.span)
        else:
            target = _label(check, prop.items[0], "focus_slab", 21)
            matches = [i for i, layer in enumerate(layers) if layer.label == target]
            if len(matches) != 1:
                check.err("E0904", f"focus_slab needs one unique layer or stage named {target!r}", prop.span)
            else:
                focus = matches[0]
            if len(prop.items) == 2:
                framing = check.word(prop.items[1], ("roundtrip", "arrive", "stay", "depart"), "camera move")
    cutaway, plane = "slice_plane" in props, None
    if "cutaway" in props:
        prop = props["cutaway"][0]
        if len(prop.items) == 1:
            cutaway = check.word(prop.items[0], ("true", "false"), "cutaway") == "true"
        else:
            check.err("E0904", "cutaway needs true or false", prop.span)
    if "slice_plane" in props:
        prop = props["slice_plane"][0]
        if not cutaway or len(prop.items) != 1:
            check.err("E0904", "slice_plane needs one expression and an enabled cutaway", prop.span)
        else:
            plane = expression(check, prop.items[0])
            if isinstance(plane, (float, int)) and not 0 <= plane <= 1:
                check.err("E0904", "slice_plane must be in 0..1", prop.span)
    card["studio"] = asdict(StudioScene(
        settings.camera, tuple(layers), poster, ratio, focus, framing, cutaway, plane,
        settings.cinema, settings.particles, settings.geometry_clock, settings.particle_clock,
    ))


@lru_cache(maxsize=1)
def _assets() -> str:
    root = Path(__file__).parent
    vendor = root / "welch_assets"
    fonts = ""
    for face in ("Inter", "Plex"):
        data = base64.b64encode((vendor / f"{face.lower()}.woff2").read_bytes()).decode()
        fonts += (
            f"@font-face{{font-family:{face};src:url(data:font/woff2;base64,{data});font-weight:100 900}}"
        )
    shaders = {"welchShader": "welch3d.wgsl", "cinemaShader": "cinema_post.wgsl", "particleShader": "particles.wgsl"}
    sources = "".join(f'<script id="{name}" type="text/wgsl">{(root / file).read_text()}</script>'
                      for name, file in shaders.items())
    studio = "\n".join((root / file).read_text()
                       for file in ("cinema_gpu.js", "welch_gpu.js", "subframes.js", "welch3d.js"))
    return f'<style>{fonts}</style>{sources}<script>{studio}</script>'


def stage_html(card: dict, width: int, height: int, seconds: float, *, shutter_samples: int = 1, style: str | None = None) -> str:
    """No server, network or module loader needed in the headless file:// page."""
    payload = {
        key: card[key] for key in ("type", "title", "subtitle", "takeaway", "detail", "studio", "proof_caption") if key in card
    }
    palette = PALETTE
    if style == "welch":
        colors = STYLES[style].colors
        palette = dict(PALETTE, cobalt=colors["blue"], amber=colors["gold"],
                       emerald=colors["ok"], ivory=colors["ink"])
        payload["font"] = STYLES[style].font
    data = html.escape(json.dumps(dict(payload, seconds=seconds, palette=palette, shutter_samples=shutter_samples)), quote=True)
    return (
        f'<canvas width="{width}" height="{height}" style="display:block" data-welch="{data}"></canvas>'
        + _assets()
    )


def scaffold(path: Path) -> Path:
    """Create a portable deck and its own editable measurements without overwrites."""
    if path.suffix != ".pulse":
        raise ValueError("choose a .pulse filename")
    metrics = path.with_suffix(".metrics.json")
    root = Path(__file__).parent
    template = (root / "welch3d.pulse").read_text()
    source = template.replace('"welch3d.metrics.json"', json.dumps(metrics.name, ensure_ascii=False))
    evidence = (root / "welch_assets" / "welch3d.metrics.json").read_text()
    path.parent.mkdir(parents=True, exist_ok=True)
    with metrics.open("x") as data:
        try:
            with path.open("x") as deck:
                data.write(evidence)
                deck.write(source)
        except OSError:
            metrics.unlink()
            raise
    return metrics
