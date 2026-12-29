"""Aspect-fit media shared by the Swiss layout and its frame encoder."""
from pathlib import Path

from .craft_checks import PALETTE
from .geometry import ASPECT_DIMS, STILLS, media_size, safe_box
from .poster import PROOF_CAPTION_H

# Two lines of headline above the plate, the progress bar and drop shadow below it.
BLEED_ASPECTS = ("1:1", "3:4", "4:5")
MEDIA_INSET = 32
HEAD_CLEAR = 158
FOOT_CLEAR = 48
LENS_SHARE = 0.64
LENS_RING = 7
LENS_INSET = 10
LENS_IN = "st=0.45:d=0.2"


def _visible(card: dict) -> tuple[float, float, float, float]:
    """The framed region in source pixels."""
    sw, sh = media_size(card["media"])
    x, y, w, h = card.get("crop") or (0, 0, 1, 1)
    return x * sw, y * sh, w * sw, h * sh


def plate_rect(card: dict, aspect: str, profile: str) -> tuple[int, int, int, int]:
    x, y, width, height = safe_box(aspect, profile)
    _, _, sw, sh = _visible(card)
    # A finished shot with its own titles can use the entire canvas, without
    # cropping a different aspect ratio or covering a proof caption.
    if (card.get("plate") == "clip" and not card.get("headline") and not card.get("proof_caption")
            and not card.get("text") and not card.get("loupe")):
        w, h = ASPECT_DIMS[aspect]
        if sw * h == sh * w:
            return 0, 0, w, h
    room = height - HEAD_CLEAR - FOOT_CLEAR
    # Text keeps its safe margin. Media may extend into the gutters, but never
    # crop the source to force a particular width or cover an attached caption.
    available = width - 24
    if aspect in BLEED_ASPECTS and profile == "v11":
        # A crop can put lettering against the edge. Keep 92% of the width and round the 4% inset to a pixel.
        inset = round(ASPECT_DIMS[aspect][0] * 0.04) if card.get("crop") else MEDIA_INSET
        available = ASPECT_DIMS[aspect][0] - 2 * inset
        if card.get("proof_caption"):
            room -= max(0, PROOF_CAPTION_H - y)
    scale = min(available / sw, room / sh)
    w, h = (max(2, int(d * scale) // 2 * 2) for d in (sw, sh))
    return x + (width - w) // 2, y + HEAD_CLEAR + (room - h) // 2, w, h


def lens_rect(card: dict, w: int, h: int) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    """Return the lens as (x, y, size) on a w by h plate, and the (x, y, size) source square it magnifies."""
    vx, vy, vw, _ = _visible(card)
    sw, sh = media_size(card["media"])
    at_x, at_y, zoom = card["loupe"]
    scale = w / vw
    size = int(min(w, h) * LENS_SHARE) // 2 * 2
    source = max(2, min(round(size / (scale * zoom)), sw, sh))
    cx, cy = at_x * sw, at_y * sh

    def clamp(value: float, low: float, high: float) -> int:
        return round(max(low, min(high, value)))

    lens = (clamp((cx - vx) * scale - size / 2, LENS_INSET, w - size - LENS_INSET),
            clamp((cy - vy) * scale - size / 2, LENS_INSET, h - size - LENS_INSET), size)
    return lens, (clamp(cx - source / 2, 0, sw - source), clamp(cy - source / 2, 0, sh - source), source)


def _disc(size: int, radius: float) -> str:
    return f"clip({radius}-hypot(X-{(size - 1) / 2},Y-{(size - 1) / 2})+0.5,0,1)"


def plate_filter(
    card: dict,
    aspect: str,
    profile: str,
    output_filter: str,
    *,
    duration_s: float | None = None,
    fps: int = 60,
    ken_burns: bool = False,
) -> list:
    x, y, w, h = plate_rect(card, aspect, profile)
    # Decode the original stream at output cadence. A still or a short clip holds
    # its final frame. Only the deck soundtrack is mapped into the finished MP4.
    graph = ["[0:v]tpad=stop_mode=clone:stop=-1,format=rgba[paper]"]
    still = Path(card["media"]).suffix.lower() in STILLS
    if ken_burns and still and duration_s and duration_s > 0.2:
        # Smooth continuous Ken Burns micro-drift (1.00 -> 1.055) over the full beat so zero frames freeze.
        total_f = max(2, round(duration_s * fps))
        vx, vy, vw, vh = (round(v) for v in _visible(card))
        focus_x, focus_y = 0.5, 0.5
        if card.get("loupe"):
            sw, sh = media_size(card["media"])
            at_x, at_y, _ = card["loupe"]
            focus_x = max(0.05, min(0.95, (at_x * sw - vx) / max(1.0, vw)))
            focus_y = max(0.05, min(0.95, (at_y * sh - vy) / max(1.0, vh)))
        zoom_amp = 0.06 if card.get("loupe") else 0.045
        # Smooth cosine ease-in-out zoom centered softly toward focus point.
        z_expr = f"1+{zoom_amp:.4f}*(0.5-0.5*cos(PI*min(1,on/{total_f})))"
        cx_expr = f"(iw-iw/zoom)*{focus_x:.4f}"
        cy_expr = f"(ih-ih/zoom)*{focus_y:.4f}"
        base_crop = f"crop={vw}:{vh}:{vx}:{vy}:exact=1," if card.get("crop") else ""
        upscale_w, upscale_h = max(w * 2, vw), max(h * 2, vh)
        frame = (
            f"{base_crop}scale={upscale_w}:{upscale_h}:flags=lanczos,"
            f"zoompan=z='{z_expr}':x='{cx_expr}':y='{cy_expr}':d={total_f}:s={w}x{h}:fps={fps},format=rgba,setsar=1"
        )
    else:
        frame = f"scale={w}:{h}:flags=lanczos,setsar=1"
        if card.get("crop"):
            vx, vy, vw, vh = (round(v) for v in _visible(card))
            frame = f"crop={vw}:{vh}:{vx}:{vy}:exact=1,{frame}"
    source = "[1:v]setpts=PTS-STARTPTS,format=rgba"
    if not card.get("loupe"):
        graph += [f"{source},{frame}[plate]", f"[paper][plate]overlay={x}:{y}:format=rgb:eof_action=repeat,{output_filter}"]
    else:
        (lx, ly, size), (sx, sy, side) = lens_rect(card, w, h)
        # The fade runs on lens time, so the lens has to outlast a still or a very short clip.
        hold = f"loop=loop=-1:size=1,settb=1/{fps},setpts=N" if still else "tpad=stop_mode=clone:stop=-1"
        blank = f"color=c={PALETTE['accent'].replace('#', '0x')}:s={size}x{size}:r=1:d=1"
        disc, hole = _disc(size, size / 2), _disc(size, size / 2 - LENS_RING)
        lens_in = f"st=0.22:d=0.30" if ken_burns else LENS_IN
        lens_src = f"[near]crop={side}:{side}:{sx}:{sy}:exact=1,scale={size}:{size}:flags=lanczos,setsar=1[glass]"
        if ken_burns and still and duration_s and duration_s > 0.2:
            total_f = max(2, round(duration_s * fps))
            lens_z = f"1+0.09*(0.5-0.5*cos(PI*min(1,on/{total_f})))"
            lens_src = (
                f"[near]crop={side}:{side}:{sx}:{sy}:exact=1,"
                f"scale={size * 2}:{size * 2}:flags=lanczos,"
                f"zoompan=z='{lens_z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={total_f}:s={size}x{size}:fps={fps},"
                f"format=rgba,setsar=1[glass]"
            )
            hold = "tpad=stop_mode=clone:stop=-1"
        graph += [
            f"{source},split[whole][near]",
            f"[whole]{frame}[plate]",
            f"{blank},format=gray,geq=lum='255*{disc}'[mask]",
            f"{blank},format=rgba,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='255*{disc}*(1-{hole})'[ring]",
            lens_src,
            "[glass][mask]alphamerge[round]",
            f"[round][ring]overlay=format=auto:eof_action=repeat,{hold},fade=t=in:{lens_in}:alpha=1[lens]",
            f"[paper][plate]overlay={x}:{y}:format=rgb:eof_action=repeat[page]",
            f"[page][lens]overlay={x + lx}:{y + ly}:format=rgb:eof_action=repeat,{output_filter}",
        ]
    return ["-i", Path(card["media"]), "-filter_complex", ";".join(graph)]
