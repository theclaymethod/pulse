from __future__ import annotations

import copy
import math
import struct
import subprocess
from functools import lru_cache
from pathlib import Path

STILLS = (".png", ".jpg", ".jpeg", ".webp")
ASPECT_DIMS: dict[str, tuple[int, int]] = {
    "1:1": (1080, 1080),
    "3:4": (1080, 1440),
    "4:5": (1080, 1350),
    "9:16": (1080, 1920),
    "16:9": (1920, 1080),
}

# Fractional edge guard bands enforced by video-eval (top, bottom, left, right).
VIDEO_EVAL_ZONES: dict[str, tuple[float, float, float, float]] = {
    "1:1": (0.04, 0.04, 0.04, 0.04),
    "3:4": (0.06, 0.06, 0.04, 0.04),
    "4:5": (0.06, 0.06, 0.04, 0.04),
    "9:16": (0.10, 0.16, 0.04, 0.04),
    "16:9": (0.04, 0.04, 0.04, 0.04),
}

# Aspect-aware safe padding in pixels.
# v10 reproduces the original Beat v1.0 uniform 72px portrait margin (baseline before hill-climb).
# v11 enforces phone-safe 9:16 top/bottom clearance (>=11.5% top, >=17.5% bottom) and >=6% edges everywhere.
SAFE_MARGINS: dict[str, dict[str, dict[str, int]]] = {
    "v10": {
        "1:1": {"top": 72, "bottom": 76, "left": 72, "right": 72},
        "3:4": {"top": 96, "bottom": 96, "left": 72, "right": 72},
        "4:5": {"top": 96, "bottom": 96, "left": 72, "right": 72},
        "9:16": {"top": 72, "bottom": 76, "left": 72, "right": 72},
        "16:9": {"top": 84, "bottom": 88, "left": 120, "right": 120},
    },
    "v11": {
        "1:1": {"top": 72, "bottom": 72, "left": 72, "right": 72},
        "3:4": {"top": 96, "bottom": 96, "left": 72, "right": 72},
        "4:5": {"top": 96, "bottom": 96, "left": 72, "right": 72},
        "9:16": {"top": 224, "bottom": 344, "left": 72, "right": 72},
        "16:9": {"top": 72, "bottom": 72, "left": 112, "right": 112},
    },
}


def safe_margins(aspect: str, profile: str = "v11") -> dict[str, int]:
    """Return pixel margins {top, bottom, left, right} for `aspect` under layout `profile`."""
    if profile not in SAFE_MARGINS:
        raise ValueError(f"unknown layout profile {profile!r}")
    if aspect not in ASPECT_DIMS:
        raise ValueError(f"unknown aspect {aspect!r}")
    return dict(SAFE_MARGINS[profile][aspect])


def safe_box(aspect: str, profile: str = "v11") -> tuple[int, int, int, int]:
    """Return (x, y, width, height) of the content-safe frame for `aspect`."""
    w, h = ASPECT_DIMS[aspect]
    m = safe_margins(aspect, profile)
    return (m["left"], m["top"], w - m["left"] - m["right"], h - m["top"] - m["bottom"])


def margin_violations(aspect: str, margins: dict[str, int]) -> list[str]:
    """Return any edges where `margins` encroach into video-eval's safe zones."""
    w, h = ASPECT_DIMS[aspect]
    top_f, bot_f, left_f, right_f = VIDEO_EVAL_ZONES[aspect]
    checks = (
        ("top", margins["top"], math.ceil(h * top_f)),
        ("bottom", margins["bottom"], math.ceil(h * bot_f)),
        ("left", margins["left"], math.ceil(w * left_f)),
        ("right", margins["right"], math.ceil(w * right_f)),
    )
    return [side for side, actual, needed in checks if actual < needed]


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _image_dimensions(path: Path) -> tuple[int, int] | None:
    """Fast pure-Python dimension reader for PNG, JPEG, and WebP."""
    data = path.read_bytes()
    if len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR":
        return struct.unpack(">II", data[16:24])
    if len(data) >= 4 and data[:2] == b"\xff\xd8":
        i = 2
        while i + 4 <= len(data):
            while i < len(data) and data[i] != 0xFF:
                i += 1
            while i < len(data) and data[i] == 0xFF:
                i += 1
            if i >= len(data):
                break
            marker = data[i]
            i += 1
            if marker in (0xD8, 0xD9, 0x01) or 0xD0 <= marker <= 0xD7:
                continue
            if i + 2 > len(data):
                break
            length = struct.unpack(">H", data[i:i + 2])[0]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                if i + 7 <= len(data):
                    height, width = struct.unpack(">HH", data[i + 3:i + 7])
                    return width, height
                break
            i += length
    if len(data) >= 30 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        chunk = data[12:16]
        if chunk == b"VP8X":
            w = 1 + int.from_bytes(data[24:27], "little")
            h = 1 + int.from_bytes(data[27:30], "little")
            return w, h
        if chunk == b"VP8 " and len(data) >= 30:
            w, h = struct.unpack("<HH", data[26:30])
            return w & 0x3FFF, h & 0x3FFF
        if chunk == b"VP8L" and len(data) >= 25:
            bits = struct.unpack("<I", data[21:25])[0]
            return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    return None


@lru_cache(maxsize=256)
def _cached_media_size(resolved: str, mtime_ns: int, size: int) -> tuple[int, int]:
    path = Path(resolved)
    if path.suffix.lower() in STILLS:
        dims = _image_dimensions(path)
        if dims:
            return dims
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", resolved],
        capture_output=True, text=True, check=True,
    )
    w, h = (int(v) for v in probe.stdout.strip().split(",")[:2])
    return w, h


def media_size(path: str | Path) -> tuple[int, int]:
    resolved = Path(path).resolve()
    stat = resolved.stat()
    return _cached_media_size(str(resolved), stat.st_mtime_ns, stat.st_size)


def proof_viewport(aspect: str, media_path: str | Path, fill: bool = False) -> tuple[int, int, int]:
    """Return (viewport_width, viewport_height, header_height) matching fast-explainer proof_geometry."""
    w, h = ASPECT_DIMS[aspect]
    wide, tall = w > h, h > w
    if wide:
        head = 150
    elif tall:
        head = 420
    elif Path(media_path).suffix.lower() in STILLS or fill:
        head = 300
    else:
        head = h - round(w * 9 / 32) * 2
    return w, h - head, head


def visible_rect(
    src_w: int,
    src_h: int,
    vw: int,
    vh: int,
    is_still: bool = True,
    crop: list[float] | tuple[float, float, float] | None = None,
    gravity: float = 0.5,
) -> tuple[float, float, float, float]:
    """Return (vx, vy, vis_w, vis_h) in source pixels visible inside the renderer viewport."""
    if is_still:
        x0, y0, crop_w = crop if crop else (0.0, 0.0, float(src_w))
        scale = max(vw / crop_w, vh / src_h)
        vis_w, vis_h = vw / scale, vh / scale
        vx = float(math.floor(_clamp(float(x0), 0.0, max(0.0, src_w - vis_w))))
        vy = float(math.floor(_clamp(float(y0), 0.0, max(0.0, src_h - vis_h))))
        return vx, vy, vis_w, vis_h
    scale = max(vw / src_w, vh / src_h)
    vis_w, vis_h = vw / scale, vh / scale
    vx = max(0.0, src_w - vis_w) * gravity
    vy = max(0.0, src_h - vis_h) * gravity
    return vx, vy, vis_w, vis_h


def project_point(
    u: float,
    v: float,
    src_w: int,
    src_h: int,
    rect: tuple[float, float, float, float],
) -> tuple[float, float]:
    """Map a normalized source-media point (u, v) to normalized viewport coordinates."""
    vx, vy, vis_w, vis_h = rect
    return ((u * src_w - vx) / vis_w, (v * src_h - vy) / vis_h)


def unproject_point(
    u_vp: float,
    v_vp: float,
    src_w: int,
    src_h: int,
    rect: tuple[float, float, float, float],
) -> tuple[float, float]:
    """Inverse of project_point: map a viewport point back to normalized source-media coordinates."""
    vx, vy, vis_w, vis_h = rect
    return ((vx + u_vp * vis_w) / src_w, (vy + v_vp * vis_h) / src_h)


def reproject_proof(card: dict, aspect: str, src_size: tuple[int, int] | None = None) -> dict:
    """Reproject source-media loupe/box coordinates into viewport coordinates for `aspect`.

    When the target aspect crops a still or video along X or Y and the author did not set
    an explicit `crop`/`pan_to`, automatically frames the visible window around the loupe/box
    anchor so the exact same source pixel stays on screen and centered in the target ring.
    """
    if card.get("type") != "proof" or "media" not in card:
        return copy.deepcopy(card)
    has_loupe = bool(card.get("loupe"))
    has_box = bool(card.get("box"))
    if not has_loupe and not has_box:
        return copy.deepcopy(card)

    out = copy.deepcopy(card)
    media_path = Path(out["media"])
    is_still = media_path.suffix.lower() in STILLS
    src_w, src_h = src_size if src_size is not None else media_size(media_path)
    vw, vh, _ = proof_viewport(aspect, media_path, bool(out.get("fill")))

    # Collect target anchor points in source pixel coordinates.
    anchors: list[tuple[float, float]] = []
    if has_loupe:
        ox, oy = out["loupe"]["from"]
        anchors.append((ox * src_w, oy * src_h))
    if has_box:
        bx, by, bw, bh = out["box"]["rect"]
        anchors.append(((bx + bw / 2.0) * src_w, (by + bh / 2.0) * src_h))
    anchor_x = sum(p[0] for p in anchors) / len(anchors)
    anchor_y = sum(p[1] for p in anchors) / len(anchors)

    # Auto-frame when aspect crops the media and author did not lock crop/pan.
    if is_still and not out.get("crop") and not out.get("pan_to"):
        scale = max(vw / src_w, vh / src_h)
        vis_w, vis_h = vw / scale, vh / scale
        max_vx = max(0.0, src_w - vis_w)
        max_vy = max(0.0, src_h - vis_h)
        vx_i = max(0, min(int(round(anchor_x - vis_w / 2.0)), int(math.floor(max_vx)))) if max_vx > 1.0 else 0
        vy_i = max(0, min(int(round(anchor_y - vis_h / 2.0)), int(math.floor(max_vy)))) if max_vy > 1.0 else 0
        if vx_i > 0 or vy_i > 0:
            out["crop"] = [vx_i, vy_i, src_w]
    elif not is_still and not out.get("crop") and "gravity" not in out:
        scale = max(vw / src_w, vh / src_h)
        vis_w, vis_h = vw / scale, vh / scale
        if src_w - vis_w > 1.0:
            out["gravity"] = round(_clamp((anchor_x - vis_w / 2.0) / (src_w - vis_w), 0.0, 1.0), 4)
        elif src_h - vis_h > 1.0:
            out["gravity"] = round(_clamp((anchor_y - vis_h / 2.0) / (src_h - vis_h), 0.0, 1.0), 4)

    rect = visible_rect(src_w, src_h, vw, vh, is_still=is_still, crop=out.get("crop"), gravity=out.get("gravity", 0.5))

    if has_box:
        bx, by, bw, bh = out["box"]["rect"]
        x1, y1 = project_point(bx, by, src_w, src_h, rect)
        x2, y2 = project_point(bx + bw, by + bh, src_w, src_h, rect)
        cx1, cy1 = _clamp(x1, 0.0, 1.0), _clamp(y1, 0.0, 1.0)
        cx2, cy2 = _clamp(x2, 0.0, 1.0), _clamp(y2, 0.0, 1.0)
        out["box"]["rect"] = [round(cx1, 4), round(cy1, 4), round(max(0.0, cx2 - cx1), 4), round(max(0.0, cy2 - cy1), 4)]

    if has_loupe:
        lens = out["loupe"]
        ox, oy = lens["from"]
        ax, ay = lens["at"]
        zoom = float(lens["zoom"])
        size = float(lens["size"])
        fx, fy = project_point(ox, oy, src_w, src_h, rect)
        fx, fy = _clamp(fx, 0.0, 1.0), _clamp(fy, 0.0, 1.0)
        # Keep the circular lens comfortably inside the media height on wide 16:9 panes.
        size_vp = round(min(size, 0.72 * vh / vw), 4)
        at_x, at_y = project_point(ax, ay, src_w, src_h, rect)
        rx = (size_vp * vw / 2.0 + 14.0) / vw
        ry = (size_vp * vw / 2.0 + 14.0) / vh
        at_x = _clamp(at_x, rx, 1.0 - rx) if rx < 0.5 else 0.5
        at_y = _clamp(at_y, ry, 1.0 - ry) if ry < 0.5 else 0.5

        # If clamping pushed the lens onto the origin ring (common in 16:9), nudge horizontally clear.
        size_px = size_vp * vw
        small_px = size_px / zoom
        min_sep = (size_px + small_px) * 0.52
        dist = math.hypot((at_x - fx) * vw, (at_y - fy) * vh)
        if dist < min_sep and rx < 0.5:
            dy_px = (at_y - fy) * vh
            need_dx = math.sqrt(max(0.0, min_sep * min_sep - dy_px * dy_px)) / vw
            prefer_right = (ax >= ox)
            candidates = [fx + need_dx, fx - need_dx] if prefer_right else [fx - need_dx, fx + need_dx]
            best = max(
                (_clamp(c, rx, 1.0 - rx) for c in candidates),
                key=lambda cx: math.hypot((cx - fx) * vw, dy_px),
            )
            at_x = best

        out["loupe"] = {
            "from": [round(fx, 4), round(fy, 4)],
            "at": [round(at_x, 4), round(at_y, 4)],
            "size": size_vp,
            "zoom": zoom,
        }

    return out
