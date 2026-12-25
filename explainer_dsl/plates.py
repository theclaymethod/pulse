"""Aspect-fit media shared by the Swiss layout and its frame encoder."""
from pathlib import Path

from .craft_checks import PALETTE
from .geometry import STILLS, media_size, safe_box

# Two lines of headline above the plate, the progress bar and drop shadow below it.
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
    room = height - HEAD_CLEAR - FOOT_CLEAR
    scale = min((width - 24) / sw, room / sh)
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


def plate_filter(card: dict, aspect: str, profile: str, output_filter: str) -> list:
    x, y, w, h = plate_rect(card, aspect, profile)
    # Decode the original stream at output cadence. A still or a short clip holds
    # its final frame. Only the deck soundtrack is mapped into the finished MP4.
    graph = ["[0:v]tpad=stop_mode=clone:stop=-1,format=rgba[paper]"]
    frame = f"scale={w}:{h}:flags=lanczos,setsar=1"
    if card.get("crop"):
        vx, vy, vw, vh = (round(v) for v in _visible(card))
        frame = f"crop={vw}:{vh}:{vx}:{vy}:exact=1,{frame}"
    source = "[1:v]setpts=PTS-STARTPTS,format=rgba"
    if not card.get("loupe"):
        graph += [f"{source},{frame}[plate]", f"[paper][plate]overlay={x}:{y}:format=rgb:eof_action=repeat,{output_filter}"]
    else:
        (lx, ly, size), (sx, sy, side) = lens_rect(card, w, h)
        still = Path(card["media"]).suffix.lower() in STILLS
        # The fade runs on lens time, so the lens has to outlast a still or a very short clip.
        hold = "loop=loop=-1:size=1,settb=1/60,setpts=N" if still else "tpad=stop_mode=clone:stop=-1"
        blank = f"color=c={PALETTE['accent'].replace('#', '0x')}:s={size}x{size}:r=1:d=1"
        disc, hole = _disc(size, size / 2), _disc(size, size / 2 - LENS_RING)
        graph += [
            f"{source},split[whole][near]",
            f"[whole]{frame}[plate]",
            f"{blank},format=gray,geq=lum='255*{disc}'[mask]",
            f"{blank},format=rgba,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='255*{disc}*(1-{hole})'[ring]",
            f"[near]crop={side}:{side}:{sx}:{sy}:exact=1,scale={size}:{size}:flags=lanczos,setsar=1[glass]",
            "[glass][mask]alphamerge[round]",
            f"[round][ring]overlay=format=auto:eof_action=repeat,{hold},fade=t=in:{LENS_IN}:alpha=1[lens]",
            f"[paper][plate]overlay={x}:{y}:format=rgb:eof_action=repeat[page]",
            f"[page][lens]overlay={x + lx}:{y + ly}:format=rgb:eof_action=repeat,{output_filter}",
        ]
    return ["-i", Path(card["media"]), "-filter_complex", ";".join(graph)]
