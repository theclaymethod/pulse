"""Bloodshot project v1 from the measured bundle with Pulse style parity."""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any

from .geometry import media_size, safe_margins


@dataclass(frozen=True)
class StyleSpec:
    head_font: str
    body_font: str
    mono_font: str = "Menlo-Regular"
    head_weight: str = "bold"
    body_weight: str = "medium"
    head_tracking: float = -0.03
    body_tracking: float = -0.005
    hook_align: str = "center"  # "bottom" | "center"
    hook_rule: bool = True
    hook_rule_color: str = "ink"
    hook_rule_height: int = 4
    subtitle_color: str = "accent_dark"
    accent_text_color: str = "signal"
    bg_gradient_to: str | None = None
    bg_gradient_angle: float = 155.0
    flag_bg_key: str = "flag"
    flag_gradient_to: str | None = None
    top_bar: str | None = None  # "swiss" | "rule" | None
    top_bar_color: str = "ok"
    top_bar_height: int = 2
    grid_overlay: bool = False
    progress_height: int = 0
    progress_color: str = "signal"
    plate_card: bool = False
    plate_card_top_bar: int = 0
    plate_card_top_color: str = "ink"
    plate_radius: int = 0
    plate_border_hex: str | None = None
    plate_border_width: int = 0
    plate_shadow_alpha: float = 0.0
    plate_shadow_dy: int = 0
    plate_shadow_softness: int = 0
    choice_radius: int = 0
    choice_bg_key: str = "surface"
    choice_bg_hex: str | None = None
    choice_border_hex: str | None = None
    choice_border_width: int = 2
    choice_top_highlight_hex: str | None = None
    choice_top_highlight_h: int = 0
    choice_shadow_alpha: float = 0.0
    choice_shadow_dy: int = 0
    choice_shadow_softness: int = 0
    chosen_bg_key: str = "ink"
    chosen_bg_hex: str | None = None
    chosen_text_key: str = "paper"
    chosen_text_hex: str | None = None
    chosen_border_key: str | None = None
    chosen_accent_bar_key: str | None = None
    chosen_accent_bar_h: int = 0


STYLE_SPECS: dict[str, StyleSpec] = {
    "swiss": StyleSpec(
        head_font="HelveticaNeue-Bold",
        body_font="HelveticaNeue-Medium",
        head_tracking=-0.045,
        body_tracking=-0.01,
        hook_align="bottom",
        hook_rule=True,
        hook_rule_color="ink",
        hook_rule_height=4,
        subtitle_color="accent_dark",
        accent_text_color="signal",
        flag_bg_key="flag",
        top_bar="swiss",
        top_bar_color="ink",
        top_bar_height=10,
        progress_height=9,
        progress_color="signal",
        plate_card=True,
        plate_card_top_bar=4,
        plate_card_top_color="ink",
        plate_radius=0,
        plate_border_hex="#DCD7CB",
        plate_border_width=1,
        choice_radius=0,
        choice_bg_key="surface",
        choice_border_hex="#141413",
        choice_border_width=3,
        chosen_bg_key="accent_dark",
        chosen_text_key="paper",
        chosen_border_key="ink",
    ),
    "wendover": StyleSpec(
        head_font="AvenirNext-DemiBold",
        body_font="AvenirNext-Medium",
        head_tracking=-0.035,
        body_tracking=-0.006,
        hook_align="center",
        hook_rule=True,
        hook_rule_color="ok",
        hook_rule_height=2,
        subtitle_color="grey",
        accent_text_color="accent_dark",
        bg_gradient_to="#102337",
        bg_gradient_angle=160.0,
        flag_bg_key="flag",
        flag_gradient_to="#0C1929",
        top_bar="rule",
        top_bar_color="ok",
        top_bar_height=2,
        grid_overlay=True,
        progress_height=3,
        progress_color="ok",
        plate_card=True,
        plate_card_top_bar=3,
        plate_card_top_color="ok",
        plate_radius=2,
        plate_border_hex="#354F62",
        plate_border_width=1,
        plate_shadow_alpha=0.35,
        plate_shadow_dy=14,
        plate_shadow_softness=28,
        choice_radius=4,
        choice_bg_key="surface",
        choice_border_hex="#354F62",
        choice_border_width=2,
        choice_shadow_alpha=0.25,
        choice_shadow_dy=8,
        choice_shadow_softness=18,
        chosen_bg_hex="#18384A",
        chosen_text_key="ink",
        chosen_border_key="ok",
        chosen_accent_bar_key="ok",
        chosen_accent_bar_h=4,
    ),
    "welch": StyleSpec(
        head_font="GillSans-SemiBold",
        body_font="GillSans",
        head_tracking=-0.012,
        body_tracking=0.0,
        hook_align="bottom",
        hook_rule=False,
        subtitle_color="grey",
        accent_text_color="signal",
        bg_gradient_to="#2F2922",
        bg_gradient_angle=150.0,
        flag_bg_key="paper",
        flag_gradient_to="#241E19",
        top_bar=None,
        progress_height=0,
        plate_card=False,
        plate_radius=6,
        plate_border_hex="#FFF3DC40",
        plate_border_width=2,
        plate_shadow_alpha=0.6,
        plate_shadow_dy=24,
        plate_shadow_softness=44,
        choice_radius=4,
        choice_bg_hex="#2A2520",
        choice_border_width=0,
        choice_top_highlight_hex="#FFF3DCB0",
        choice_top_highlight_h=2,
        choice_shadow_alpha=0.45,
        choice_shadow_dy=16,
        choice_shadow_softness=26,
        chosen_bg_hex="#4C3C1B",
        chosen_text_key="signal",
        chosen_accent_bar_key="signal",
        chosen_accent_bar_h=3,
    ),
}

DEFAULT_SPEC = StyleSpec(
    head_font="HelveticaNeue-Bold",
    body_font="HelveticaNeue-Medium",
)


def _even(value: float) -> int:
    return round(value / 2) * 2


def _srgb_to_linear(channel: float) -> float:
    return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4


def _hex_to_linear_rgba(color: str) -> list[float]:
    raw = color.lstrip("#")
    if len(raw) == 6:
        raw += "FF"
    r, g, b, a = (int(raw[i:i + 2], 16) / 255.0 for i in (0, 2, 4, 6))
    return [round(_srgb_to_linear(r), 4), round(_srgb_to_linear(g), 4),
            round(_srgb_to_linear(b), 4), round(a, 4)]


def _clip_frames(path: Path, fps: int) -> int:
    duration = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
        "stream=duration", "-of", "csv=p=0", str(path),
    ], text=True).strip()
    if not duration or duration == "N/A":
        raise ValueError(f"bloodshot requires a known clip duration: {path.name}")
    return int(Fraction(duration) * fps)


def _parse_spans(text: str) -> list[tuple[str, bool]]:
    """Split Pulse *emphasis* markup into (segment, highlighted) tuples."""
    spans: list[tuple[str, bool]] = []
    pos = 0
    for match in re.finditer(r"\*(.+?)\*", text):
        if match.start() > pos:
            spans.append((text[pos:match.start()], False))
        spans.append((match.group(1), True))
        pos = match.end()
    if pos < len(text):
        spans.append((text[pos:], False))
    return spans or [(text, False)]


def _spans_to_words(spans: list[tuple[str, bool]]) -> list[tuple[str, bool]]:
    words: list[tuple[str, bool]] = []
    for segment, em in spans:
        for token in segment.split():
            words.append((token, em))
    return words


def _text_source(
    text: str,
    *,
    size: int,
    color: str,
    font: str,
    weight: str = "bold",
    align: str = "left",
    tracking_em: float = 0.0,
) -> dict[str, Any]:
    src: dict[str, Any] = {
        "type": "text",
        "text": text,
        "size": max(6, min(1024, int(round(size)))),
        "color": color,
        "font": font,
        "align": align,
    }
    if font == "system":
        src["weight"] = weight
    if abs(tracking_em) >= 1e-4:
        src["tracking_em"] = round(max(-1.0, min(1.0, tracking_em)), 4)
    return src


def _measure_texts(w: int, h: int, fps: int, probes: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Measure exact CoreText glyph metrics via Bloodshot's built-in measurer."""
    if not probes:
        return {}
    clips = []
    for idx, (key, src) in enumerate(probes.items()):
        clips.append({
            "id": key,
            "src": key,
            "track": idx,
            "at": 0,
            "duration": 1,
            "audio": False,
            "in": 0,
            "rect": [0, 0, w, h],
        })
    project = {"version": 1, "rate": str(fps), "size": [w, h], "media": probes, "clips": clips}
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "measure.json"
        path.write_text(json.dumps(project, ensure_ascii=False))
        res = subprocess.run(["bloodshot", "project", "measure", str(path)], capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"bloodshot measure failed ({res.returncode}): {res.stdout}{res.stderr}")
    return json.loads(res.stdout)["metrics"]


def _fit_contain(src_w: int, src_h: int, box_x: int, box_y: int, box_w: int, box_h: int) -> tuple[int, int, int, int]:
    scale = min(box_w / src_w, box_h / src_h)
    fw = max(2, _even(src_w * scale))
    fh = max(2, _even(src_h * scale))
    fx = _even(box_x + (box_w - fw) / 2)
    fy = _even(box_y + (box_h - fh) / 2)
    return fx, fy, fw, fh


def _wrap_words(
    words: list[tuple[str, bool]],
    max_width: float,
    measure_fn,
    space_w: float,
) -> list[list[tuple[str, bool]]]:
    if not words:
        return []
    lines: list[list[tuple[str, bool]]] = []
    current: list[tuple[str, bool]] = []
    cur_w = 0.0
    for word, em in words:
        ww = measure_fn(word)
        needed = ww if not current else cur_w + space_w + ww
        if current and needed > max_width:
            lines.append(current)
            current = [(word, em)]
            cur_w = ww
        else:
            current.append((word, em))
            cur_w = needed
    if current:
        lines.append(current)
    # Balance a two-line wrap so neither line is an awkward orphan.
    if len(lines) == 2 and len(lines[1]) == 1 and len(lines[0]) >= 3:
        split = len(lines[0]) - 1
        left, right = lines[0][:split], lines[0][split:] + lines[1]
        left_w = sum(measure_fn(wd) for wd, _ in left) + space_w * (len(left) - 1)
        right_w = sum(measure_fn(wd) for wd, _ in right) + space_w * (len(right) - 1)
        if left_w <= max_width and right_w <= max_width:
            lines = [left, right]
    return lines


def _motion_props(scene_layers: list[dict[str, Any]], fps: int, size: int) -> dict[str, Any]:
    """Translate the primary type motion cue from scene_ir.json into Bloodshot keyframes."""
    for layer in scene_layers:
        op = layer.get("op")
        if op in ("mask_rise", "track_expand", "word_slam"):
            start = max(0, round(layer.get("at", 0) * fps))
            end = start + max(1, round(layer.get("dur", 0.35) * fps))
            ease = "linear" if layer.get("ease") == "linear" else "smooth"
            return {
                "transform": {
                    "ty": [
                        {"at": start, "value": round(size * 0.32, 1), "ease": ease},
                        {"at": end, "value": 0},
                    ],
                },
            }
    return {}


def _color_value(colors: dict[str, str], key: str | None, override: str | None = None, default: str = "#FFFFFF") -> str:
    if override:
        return override
    if key and key in colors:
        return colors[key]
    return default


def _svg_path_commands(d: str) -> list[list[Any]]:
    """Convert basic M/L/C/H/V/Z SVG path commands into Bloodshot path commands."""
    tokens = re.findall(r"[MLCHVZ]|-?\d+(?:\.\d+)?", d)
    cmds: list[list[Any]] = []
    i = 0
    cx = cy = 0.0
    op = ""
    while i < len(tokens):
        if tokens[i] in "MLCHVZ":
            op = tokens[i]
            i += 1
        if op == "M":
            cx, cy = float(tokens[i]), float(tokens[i + 1])
            cmds.append(["M", cx, cy])
            i += 2
            op = "L"
        elif op == "L":
            cx, cy = float(tokens[i]), float(tokens[i + 1])
            cmds.append(["L", cx, cy])
            i += 2
        elif op == "H":
            cx = float(tokens[i])
            cmds.append(["L", cx, cy])
            i += 1
        elif op == "V":
            cy = float(tokens[i])
            cmds.append(["L", cx, cy])
            i += 1
        elif op == "C":
            vals = [float(tokens[i + j]) for j in range(6)]
            cx, cy = vals[4], vals[5]
            cmds.append(["C", *vals])
            i += 6
        elif op == "Z":
            cmds.append(["Z"])
            op = ""
        else:
            break
    return cmds


def _add_path_and_camera(add, scene: dict[str, Any], w: int, h: int, fps: int, duration: int, next_track):
    for layer in scene.get("layers", []):
        if layer.get("op") == "path_draw":
            cmds = _svg_path_commands(layer["args"][0])
            if cmds:
                start = max(0, round(layer.get("at", 0) * fps))
                end = min(duration, start + max(1, round(layer.get("dur", 0.5) * fps)))
                add(next_track(), {
                    "type": "path",
                    "viewbox": [w, h],
                    "commands": cmds,
                    "stroke": layer["color"],
                    "stroke_width": float(layer.get("stroke", 6)),
                    "trim_end": [
                        {"at": start, "value": 0, "ease": "smooth"},
                        {"at": end, "value": 100},
                    ],
                }, rect=[0, 0, w, h])


def _camera_transform(scene: dict[str, Any], fps: int) -> dict[str, Any] | None:
    for layer in scene.get("layers", []):
        if layer.get("op") == "camera_dolly":
            args = layer.get("args", [1, 1])
            start = max(0, round(layer.get("at", 0) * fps))
            end = start + max(1, round(layer.get("dur", 0.6) * fps))
            s0, s1 = float(args[0]), float(args[1])
            return {
                "scale_x": [{"at": start, "value": s0, "ease": "smooth"}, {"at": end, "value": s1}],
                "scale_y": [{"at": start, "value": s0, "ease": "smooth"}, {"at": end, "value": s1}],
            }
    return None


def _space_width(w: int, h: int, fps: int, cache: dict[tuple[str, int, float], float],
                 font: str, size: int, weight: str, tracking_em: float) -> float:
    key = (font, size, round(tracking_em, 4))
    if key in cache:
        return cache[key]
    probes = {
        "a": _text_source("H", size=size, color="#FFFFFF", font=font, weight=weight, tracking_em=tracking_em),
        "ab": _text_source("H H", size=size, color="#FFFFFF", font=font, weight=weight, tracking_em=tracking_em),
    }
    m = _measure_texts(w, h, fps, probes)
    sw = max(size * 0.22, m["ab"]["advance"] - 2.0 * m["a"]["advance"])
    cache[key] = sw
    return sw


def _layout_rich_text(
    text: str,
    *,
    max_width: int,
    max_size: int,
    min_size: int,
    font: str,
    weight: str,
    tracking_em: float,
    w: int,
    h: int,
    fps: int,
    space_cache: dict[tuple[str, int, float], float],
    max_lines: int = 3,
) -> tuple[int, list[list[tuple[str, bool, float]]], float, float, float]:
    """Return (size, wrapped_lines_with_widths, line_height, ascent, space_w)."""
    words = _spans_to_words(_parse_spans(text))
    unique_words = sorted({wd for wd, _ in words})
    size = max_size
    while size >= min_size:
        probes = {
            f"w{idx}": _text_source(wd, size=size, color="#FFFFFF", font=font, weight=weight, tracking_em=tracking_em)
            for idx, wd in enumerate(unique_words)
        }
        metrics = _measure_texts(w, h, fps, probes)
        adv = {wd: metrics[f"w{idx}"]["advance"] for idx, wd in enumerate(unique_words)}
        sample_m = next(iter(metrics.values()))
        sw = _space_width(w, h, fps, space_cache, font, size, weight, tracking_em)
        lines = _wrap_words(words, max_width, lambda wd: adv[wd], sw)
        max_line_w = max(
            (sum(adv[wd] for wd, _ in ln) + sw * max(0, len(ln) - 1) for ln in lines),
            default=0.0,
        )
        if len(lines) <= max_lines and max_line_w <= max_width + 1:
            rich = [[(wd, em, adv[wd]) for wd, em in ln] for ln in lines]
            return size, rich, size * 1.12, sample_m["ascent"], sw
        size = max(min_size, size - 4) if size > min_size else size - 1
    # Final fallback at min_size.
    size = min_size
    probes = {
        f"w{idx}": _text_source(wd, size=size, color="#FFFFFF", font=font, weight=weight, tracking_em=tracking_em)
        for idx, wd in enumerate(unique_words)
    }
    metrics = _measure_texts(w, h, fps, probes)
    adv = {wd: metrics[f"w{idx}"]["advance"] for idx, wd in enumerate(unique_words)}
    sample_m = next(iter(metrics.values()))
    sw = _space_width(w, h, fps, space_cache, font, size, weight, tracking_em)
    lines = _wrap_words(words, max_width, lambda wd: adv[wd], sw)
    rich = [[(wd, em, adv[wd]) for wd, em in ln] for ln in lines]
    return size, rich, size * 1.12, sample_m["ascent"], sw


def _group_line_runs(line: list[tuple[str, bool, float]], space_w: float) -> list[tuple[str, bool, float, float]]:
    """Group consecutive words of the same emphasis state into (text, em, offset_x, width)."""
    runs: list[tuple[str, bool, float, float]] = []
    x = 0.0
    i = 0
    while i < len(line):
        em = line[i][1]
        start_x = x
        tokens = [line[i][0]]
        run_w = line[i][2]
        x += line[i][2]
        j = i + 1
        while j < len(line) and line[j][1] == em:
            tokens.append(line[j][0])
            run_w += space_w + line[j][2]
            x += space_w + line[j][2]
            j += 1
        runs.append((" ".join(tokens), em, start_x, run_w))
        if j < len(line):
            x += space_w
        i = j
    return runs


def _emit_rich_lines(
    add,
    next_track,
    lines: list[list[tuple[str, bool, float]]],
    *,
    x: int,
    top_y: int,
    line_height: float,
    size: int,
    space_w: float,
    font: str,
    weight: str,
    tracking_em: float,
    ink_color: str,
    accent_color: str,
    motion_props: dict[str, Any] | None = None,
) -> int:
    """Emit styled multi-run headline lines; return bottom y of the text block."""
    box_h = _even(size * 1.42)
    cur_y = float(top_y)
    for line in lines:
        runs = _group_line_runs(line, space_w)
        for text, em, dx, rw in runs:
            props = dict(motion_props or {})
            add(
                next_track(),
                _text_source(
                    text,
                    size=size,
                    color=accent_color if em else ink_color,
                    font=font,
                    weight=weight,
                    align="left",
                    tracking_em=tracking_em,
                ),
                rect=[_even(x + dx), _even(cur_y), _even(rw + size * 0.4), box_h],
                **props,
            )
        cur_y += line_height
    return _even(top_y + len(lines) * line_height)


def _add_backdrop(add, next_track, spec: StyleSpec, colors: dict[str, str], is_flag: bool, w: int, h: int) -> None:
    if is_flag:
        c0 = colors.get(spec.flag_bg_key, colors["paper"])
        c1 = spec.flag_gradient_to
    else:
        c0 = colors["paper"]
        c1 = spec.bg_gradient_to
    if c1:
        add(next_track(), {"type": "gradient", "from": c0, "to": c1, "angle": spec.bg_gradient_angle})
    else:
        add(next_track(), {"type": "solid", "color": c0})

    if spec.grid_overlay:
        # Subtle Wendover cartographic coordinate lines (low opacity structural grid).
        grid_color = colors.get("coast", colors["rule"]) + "2E"
        cmds: list[list[Any]] = []
        for gx in (int(w * 0.25), int(w * 0.50), int(w * 0.75)):
            cmds.extend([["M", gx, 0], ["L", gx, h]])
        for gy in (int(h * 0.20), int(h * 0.40), int(h * 0.60), int(h * 0.80)):
            cmds.extend([["M", 0, gy], ["L", w, gy]])
        add(next_track(), {
            "type": "path",
            "viewbox": [w, h],
            "commands": cmds,
            "stroke": grid_color,
            "stroke_width": 1.0,
        }, rect=[0, 0, w, h])


def _add_chrome(add, next_track, spec: StyleSpec, colors: dict[str, str], w: int, h: int, pad_x: int,
                top_margin: int, bottom_margin: int, beat_index: int, total_beats: int) -> None:
    top_y = _even(top_margin)
    if spec.top_bar == "swiss":
        bar_h = max(2, _even(spec.top_bar_height))
        add(next_track(), {"type": "solid", "color": colors["ink"]},
            rect=[pad_x, top_y, w - 2 * pad_x, bar_h])
        add(next_track(), {"type": "solid", "color": colors["signal"]},
            rect=[pad_x, top_y, _even((w - 2 * pad_x) * 0.25), bar_h])
    elif spec.top_bar == "rule":
        bar_h = max(2, _even(spec.top_bar_height))
        add(next_track(), {"type": "solid", "color": _color_value(colors, spec.top_bar_color)},
            rect=[pad_x, top_y, w - 2 * pad_x, bar_h])

    if spec.progress_height > 0 and total_beats > 1:
        ph = max(2, _even(spec.progress_height))
        py = _even(h - bottom_margin - ph)
        pw = w - 2 * pad_x
        add(next_track(), {"type": "solid", "color": colors["rule"]}, rect=[pad_x, py, pw, ph])
        frac = (beat_index + 1) / total_beats
        add(next_track(), {"type": "solid", "color": _color_value(colors, spec.progress_color)},
            rect=[pad_x, py, max(4, _even(pw * frac)), ph])


def _subtitle_from_scene(scene: dict[str, Any], headline_plain: str) -> str:
    for layer in scene.get("layers", []):
        text = str(layer.get("args", [""])[0]).strip()
        if text and text.casefold() != headline_plain.casefold() and not headline_plain.casefold().startswith(text.casefold()):
            return text
    return ""


def write_project(root: Path, *, native_motion: bool = False) -> None:
    grid = json.loads((root / "beats.json").read_text())
    layout = json.loads((root / "scene_ir.json").read_text())
    tokens = json.loads((root / "tokens.json").read_text()) if (root / "tokens.json").is_file() else {}
    style_name = tokens.get("style") or ""
    spec = STYLE_SPECS.get(style_name, DEFAULT_SPEC)
    colors: dict[str, str] = tokens.get("colors") or {
        "paper": "#F5F1E8", "ink": "#141413", "surface": "#FBF8F1",
        "grey": "#534F48", "rule": "#DCD7CB", "signal": "#D9381E",
        "accent_dark": "#BD2E18", "flag": "#E9E2D4", "ok": "#375944",
    }

    w, h = layout["width"], layout["height"]
    fps = grid["fps"]
    total_beats = len(grid["beats"])
    aspect = tokens.get("aspect") or ("3:4" if (w, h) == (1080, 1440) else None)
    if aspect:
        margins = safe_margins(aspect, "v11")
    else:
        margins = {"top": _even(h * 0.07), "bottom": _even(h * 0.07), "left": _even(w * 0.07), "right": _even(w * 0.07)}
    top_margin = max(margins["top"], _even(h * 0.068))
    bottom_margin = max(margins["bottom"], _even(h * 0.068))
    pad_x = max(margins["left"], margins["right"], _even(w * 0.075))
    content_w = w - 2 * pad_x
    media: dict[str, str | dict[str, Any]] = {"voice": "narration.wav"}
    clips: list[dict[str, Any]] = [{
        "id": "voice", "src": "voice", "track": 0, "at": 0, "in": 0,
        "duration": grid["frames"], "video": False,
    }]
    if native_motion:
        if _clip_frames(root / "motion.mp4", fps) != grid["frames"]:
            raise ValueError("native animation does not match the narration clock")
        media["motion"] = "motion.mp4"
    space_cache: dict[tuple[str, int, float], float] = {}

    for i, (beat, scene) in enumerate(zip(grid["beats"], layout["scenes"], strict=True)):
        start, duration = beat["start_frame"], beat["frames"]
        if native_motion:
            clips.append({"id": f"motion-{i}", "src": "motion", "track": 1, "at": start,
                          "in": start, "duration": duration, "audio": False, "rect": [0, 0, w, h]})
            continue
        card = beat["card"]
        kind = beat["kind"]
        track_cursor = [1]

        def next_track() -> int:
            t = track_cursor[0]
            track_cursor[0] += 1
            return t

        def add(track: int, source: str | dict[str, Any], *, offset: int = 0, length: int = duration, **props: Any) -> None:
            key = f"b{i}t{track}f{offset}"
            media[key] = source
            clips.append({
                "id": key, "src": key, "track": track, "at": start + offset,
                "duration": length, "audio": False, "in": 0, **props,
            })

        _add_backdrop(add, next_track, spec, colors, is_flag=(kind == "flag"), w=w, h=h)
        _add_chrome(add, next_track, spec, colors, w, h, pad_x, top_margin, bottom_margin, i, total_beats)

        accent_text = _color_value(colors, spec.accent_text_color, default=colors["signal"])
        subtitle_color = _color_value(colors, spec.subtitle_color, default=colors["accent_dark"])
        ink_color = colors["ink"]

        if kind == "hook":
            raw_head = card.get("text") or card.get("headline") or ""
            plain_head = " ".join(raw_head.replace("*", "").split())
            desc = card.get("description") or _subtitle_from_scene(scene, plain_head)
            max_head = min(132, round(min(w, h) * 0.118))
            head_size, head_lines, lh, _, sw = _layout_rich_text(
                raw_head, max_width=content_w, max_size=max_head, min_size=56,
                font=spec.head_font, weight=spec.head_weight, tracking_em=spec.head_tracking,
                w=w, h=h, fps=fps, space_cache=space_cache, max_lines=3,
            )
            sub_size = min(50, max(32, round(min(w, h) * 0.044)))
            if desc:
                sub_m = _measure_texts(w, h, fps, {
                    "s": _text_source(desc, size=sub_size, color=subtitle_color, font=spec.body_font,
                                      weight=spec.body_weight, tracking_em=spec.body_tracking),
                })["s"]
                if sub_m["advance"] > content_w:
                    sub_size = max(24, int(sub_size * content_w / sub_m["advance"]))
            sub_h = _even(sub_size * 1.4) if desc else 0
            gap_above = 36 if spec.hook_rule else 22
            gap_below = 26 if spec.hook_rule else 0
            block_h = len(head_lines) * lh + (gap_above + spec.hook_rule_height + gap_below + sub_h if desc else 0)
            if spec.hook_align == "bottom":
                top_y = _even(h - bottom_margin - spec.progress_height - 56 - block_h)
            else:
                top_y = _even((h - block_h) / 2 - 20)
            top_y = max(top_margin + 56, top_y)
            # Keep frame 0 poster immediately legible (never hidden or slid off-screen at t=0).
            motion = None if i == 0 else _motion_props(scene.get("layers", []), fps, head_size)
            bottom_y = _emit_rich_lines(
                add, next_track, head_lines, x=pad_x, top_y=top_y, line_height=lh,
                size=head_size, space_w=sw, font=spec.head_font, weight=spec.head_weight,
                tracking_em=spec.head_tracking, ink_color=ink_color, accent_color=accent_text,
                motion_props=motion,
            )
            if desc:
                rule_y = _even(bottom_y + gap_above)
                if spec.hook_rule:
                    add(next_track(), {"type": "solid", "color": _color_value(colors, spec.hook_rule_color)},
                        rect=[pad_x, rule_y, content_w, max(2, _even(spec.hook_rule_height))])
                    sub_y = _even(rule_y + spec.hook_rule_height + gap_below)
                else:
                    sub_y = _even(bottom_y + gap_above)
                add(next_track(),
                    _text_source(desc, size=sub_size, color=subtitle_color, font=spec.body_font,
                                 weight=spec.body_weight, align="left", tracking_em=spec.body_tracking),
                    rect=[pad_x, sub_y, content_w, sub_h])
            _add_path_and_camera(add, scene, w, h, fps, duration, next_track)

        elif kind == "flag":
            raw_head = card.get("text") or card.get("headline") or ""
            choices: list[str] = list(card.get("choices") or [])
            chosen = card.get("chosen")
            head_size, head_lines, lh, _, sw = _layout_rich_text(
                raw_head, max_width=content_w, max_size=min(104, round(min(w, h) * 0.094)),
                min_size=52, font=spec.head_font, weight=spec.head_weight,
                tracking_em=spec.head_tracking, w=w, h=h, fps=fps, space_cache=space_cache, max_lines=3,
            )
            motion = _motion_props(scene.get("layers", []), fps, head_size)
            top_y = _even(h * 0.21)
            bottom_y = _emit_rich_lines(
                add, next_track, head_lines, x=pad_x, top_y=top_y, line_height=lh,
                size=head_size, space_w=sw, font=spec.head_font, weight=spec.head_weight,
                tracking_em=spec.head_tracking, ink_color=ink_color, accent_color=accent_text,
                motion_props=motion,
            )
            if choices:
                gap_choices = 28
                row_y = _even(bottom_y + 84)
                btn_h = 128
                btn_w = _even((content_w - gap_choices * (len(choices) - 1)) / len(choices))
                btn_font_size = min(46, max(28, round(btn_h * 0.36)))
                for ci, label in enumerate(choices):
                    bx = _even(pad_x + ci * (btn_w + gap_choices))
                    is_chosen = (chosen is not None and label == chosen)
                    if is_chosen:
                        bg = _color_value(colors, spec.chosen_bg_key, spec.chosen_bg_hex, colors["ink"])
                        fg = _color_value(colors, spec.chosen_text_key, spec.chosen_text_hex, colors["paper"])
                        border_col = _color_value(colors, spec.chosen_border_key) if spec.chosen_border_key else None
                    else:
                        bg = _color_value(colors, spec.choice_bg_key, spec.choice_bg_hex, colors["surface"])
                        fg = ink_color
                        border_col = spec.choice_border_hex
                    effects: list[dict[str, Any]] = []
                    if border_col and spec.choice_border_width > 0:
                        effects.append({
                            "type": "frame",
                            "radius": spec.choice_radius,
                            "border_width": spec.choice_border_width,
                            "border": _hex_to_linear_rgba(border_col),
                            "shadow_alpha": spec.choice_shadow_alpha,
                            "shadow_dx": 0,
                            "shadow_dy": spec.choice_shadow_dy,
                            "shadow_softness": spec.choice_shadow_softness,
                        })
                    elif spec.choice_shadow_alpha > 0:
                        effects.append({
                            "type": "drop_shadow",
                            "radius": spec.choice_shadow_softness,
                            "dx": 0,
                            "dy": spec.choice_shadow_dy,
                            "tint": [0, 0, 0, spec.choice_shadow_alpha],
                            "opacity": 1.0,
                        })
                    btn_props: dict[str, Any] = {"rect": [bx, row_y, btn_w, btn_h]}
                    if effects:
                        btn_props["effects"] = effects
                    add(next_track(), {"type": "solid", "color": bg, "radius": spec.choice_radius}, **btn_props)
                    if is_chosen and spec.chosen_accent_bar_key and spec.chosen_accent_bar_h > 0:
                        add(next_track(),
                            {"type": "solid", "color": _color_value(colors, spec.chosen_accent_bar_key)},
                            rect=[bx, row_y, btn_w, max(2, _even(spec.chosen_accent_bar_h))])
                    elif not is_chosen and spec.choice_top_highlight_hex and spec.choice_top_highlight_h > 0:
                        add(next_track(),
                            {"type": "solid", "color": spec.choice_top_highlight_hex},
                            rect=[bx, row_y, btn_w, max(2, _even(spec.choice_top_highlight_h))])
                    add(next_track(),
                        _text_source(label, size=btn_font_size, color=fg, font=spec.head_font,
                                     weight=spec.head_weight, align="center", tracking_em=-0.01),
                        rect=[bx, row_y, btn_w, btn_h])
            _add_path_and_camera(add, scene, w, h, fps, duration, next_track)

        elif kind in ("proof", "demo_stage") or card.get("media"):
            raw_head = card.get("headline") or card.get("title") or card.get("text") or ""
            head_size, head_lines, lh, _, sw = _layout_rich_text(
                raw_head, max_width=content_w, max_size=min(100, round(min(w, h) * 0.092)),
                min_size=50, font=spec.head_font, weight=spec.head_weight,
                tracking_em=spec.head_tracking, w=w, h=h, fps=fps, space_cache=space_cache, max_lines=2,
            )
            motion = _motion_props(scene.get("layers", []), fps, head_size)
            head_top = _even(top_margin + (spec.top_bar_height + 44 if spec.top_bar else 28))
            head_bottom = _emit_rich_lines(
                add, next_track, head_lines, x=pad_x, top_y=head_top, line_height=lh,
                size=head_size, space_w=sw, font=spec.head_font, weight=spec.head_weight,
                tracking_em=spec.head_tracking, ink_color=ink_color, accent_color=accent_text,
                motion_props=motion,
            )
            path = card.get("media")
            if not path:
                still = next(root.glob(f"still-{i}.*"), None)
                path = still.name if still else None
            if path:
                if Path(path).is_absolute() or not (root / path).resolve().is_relative_to(root.resolve()):
                    raise ValueError(f"bloodshot requires a bundled plate at beat {i + 1}")
                src_w, src_h = media_size(root / path)
                card_pad = 24 if spec.plate_card else 0
                avail_x = pad_x + card_pad
                avail_y = _even(head_bottom + 48 + card_pad)
                avail_w = content_w - 2 * card_pad
                avail_h = _even(h - bottom_margin - spec.progress_height - 48 - avail_y - card_pad)
                fx, fy, fw, fh = _fit_contain(src_w, src_h, avail_x, avail_y, avail_w, avail_h)
                if spec.plate_card:
                    cx = _even(fx - card_pad)
                    cy = _even(fy - card_pad)
                    cw = _even(fw + 2 * card_pad)
                    ch = _even(fh + 2 * card_pad)
                    card_effects: list[dict[str, Any]] = []
                    if spec.plate_border_hex and spec.plate_border_width > 0:
                        card_effects.append({
                            "type": "frame",
                            "radius": spec.plate_radius,
                            "border_width": spec.plate_border_width,
                            "border": _hex_to_linear_rgba(spec.plate_border_hex),
                            "shadow_alpha": spec.plate_shadow_alpha,
                            "shadow_dx": 0,
                            "shadow_dy": spec.plate_shadow_dy,
                            "shadow_softness": spec.plate_shadow_softness,
                        })
                    card_props: dict[str, Any] = {"rect": [cx, cy, cw, ch]}
                    if card_effects:
                        card_props["effects"] = card_effects
                    add(next_track(), {"type": "solid", "color": colors["surface"], "radius": spec.plate_radius}, **card_props)
                    if spec.plate_card_top_bar > 0:
                        add(next_track(),
                            {"type": "solid", "color": _color_value(colors, spec.plate_card_top_color)},
                            rect=[cx, cy, cw, max(2, _even(spec.plate_card_top_bar))])
                plate_props: dict[str, Any] = {"rect": [fx, fy, fw, fh], "fit": "contain"}
                if not spec.plate_card and (spec.plate_border_hex or spec.plate_shadow_alpha > 0):
                    plate_props["effects"] = [{
                        "type": "frame",
                        "radius": spec.plate_radius,
                        "border_width": spec.plate_border_width,
                        "border": _hex_to_linear_rgba(spec.plate_border_hex or "#FFFFFF40"),
                        "shadow_alpha": spec.plate_shadow_alpha,
                        "shadow_dx": 0,
                        "shadow_dy": spec.plate_shadow_dy,
                        "shadow_softness": spec.plate_shadow_softness,
                    }]
                cam = _camera_transform(scene, fps)
                if cam:
                    plate_props["transform"] = cam
                length = duration
                if card.get("plate") == "clip":
                    length = min(duration, _clip_frames(root / path, fps))
                if length:
                    add(next_track(), path, length=length, **plate_props)
                if length < duration:
                    # Bloodshot rejects out-of-bounds trims. Hold the final decoded picture.
                    hold = f"hold-{i}.png"
                    subprocess.run(["ffmpeg", "-v", "error", "-i", str(root / path), "-map", "0:v:0",
                                    "-update", "1", str(root / hold)], check=True)
                    add(next_track(), hold, offset=length, length=duration - length, **plate_props)
            _add_path_and_camera(add, scene, w, h, fps, duration, next_track)

        else:
            # Generic fallback for all other beat kinds using shared scene_ir layers.
            for layer in scene["layers"]:
                op = layer["op"]
                if op == "camera_dolly":
                    continue
                if op == "path_draw":
                    _add_path_and_camera(add, {"layers": [layer]}, w, h, fps, duration, next_track)
                    continue
                size = round(layer["size"])
                x, y = _even(layer["x"]), _even(layer["y"] - size * 1.1)
                label = layer["args"][0]
                if op == "morph_num":
                    label = f"{layer['args'][1]:.{layer['digits']}f}{layer['suffix']}"
                font = spec.mono_font if layer.get("font") == "mono" else spec.head_font
                props: dict[str, Any] = {}
                if op in ("mask_rise", "track_expand", "word_slam"):
                    props = _motion_props([layer], fps, size)
                add(next_track(),
                    _text_source(label, size=size, color=layer["color"], font=font,
                                 weight=spec.head_weight, align="left", tracking_em=spec.head_tracking),
                    rect=[x, y, w - 2 * x, _even(size * 1.5)], **props)

    project = {"version": 1, "rate": str(fps), "size": [w, h], "media": media, "clips": clips}
    (root / "bloodshot.json").write_text(json.dumps(project, ensure_ascii=False, indent=2) + "\n")
