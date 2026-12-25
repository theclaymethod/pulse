"""Aspect-fit media shared by the Swiss layout and its frame encoder."""
from pathlib import Path

from .geometry import media_size, safe_box


def plate_rect(card: dict, aspect: str, profile: str) -> tuple[int, int, int, int]:
    x, y, width, height = safe_box(aspect, profile)
    # Keep two lines of headline clear, plus room for the edge and shadow.
    top = 158
    sw, sh = media_size(card["media"])
    scale = min((width - 24) / sw, (height - top - 24) / sh)
    w, h = (max(2, int(d * scale) // 2 * 2) for d in (sw, sh))
    return x + (width - w) // 2, y + top + (height - top - h) // 2, w, h


def plate_filter(card: dict, aspect: str, profile: str, output_filter: str) -> list:
    x, y, w, h = plate_rect(card, aspect, profile)
    # Decode the original stream at output cadence. A still or a short clip holds
    # its final frame. Only the deck soundtrack is mapped into the finished MP4.
    return [
        "-i", Path(card["media"]), "-filter_complex",
        f"[0:v]tpad=stop_mode=clone:stop=-1,format=rgba[paper];"
        f"[1:v]setpts=PTS-STARTPTS,scale={w}:{h}:flags=lanczos,setsar=1,format=rgba[plate];"
        f"[paper][plate]overlay={x}:{y}:format=rgb:eof_action=repeat,{output_filter}",
    ]
