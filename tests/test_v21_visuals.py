import subprocess

import pytest
from conftest import edit, png

from pulse_deck.cli import build
from pulse_deck.plates import plate_filter, plate_rect

PLATE = 'proof shot "Real compiler *output*" {'


def plate(props):
    return edit(PLATE, f'proof "Real compiler *output*" {{ media: "shot.png"; {props};')


def test_essay_frames_a_cropped_plate(base):
    path = base / "essay.pulse"
    path.write_text(plate("crop: [0.5, 0.25, 0.5, 0.5]; loupe: [0.7, 0.5, 2]"))
    page = build(path, "essay", base / "essay.html")[1].path.read_text()
    assert "width:200.00%;margin-left:-100.00%;margin-top:-50.00%" in page and "data-loupe=" in page


def quadrants(path):
    """Red, green, blue and white quarters, so a crop or a lens is identifiable by color."""
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=white:s=400x400", "-vf",
                    "drawbox=0:0:200:200:red:fill,drawbox=200:0:200:200:lime:fill,drawbox=0:200:200:200:blue:fill",
                    "-frames:v", "1", str(path)], check=True)


@pytest.mark.parametrize("media", ["quad.png", "quad.mp4"])
@pytest.mark.parametrize("framing, points", [
    ({"crop": [0, 0.5, 0.5, 0.5]}, {(0.1, 0.1): (0, 0, 255), (0.9, 0.9): (0, 0, 255)}),
    ({"loupe": [0.25, 0.25, 3]}, {(0.52, 0.3): (255, 0, 0), (0.9, 0.2): (0, 255, 0), (0.9, 0.9): (255, 255, 255)}),
])
def test_encoded_plate_pixels_show_the_framed_region(base, framing, points, media):
    quadrants(base / "quad.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", str(base / "quad.png"), "-t", "0.2", "-crf", "1",
                    "-pix_fmt", "yuv444p", str(base / "quad.mp4")], check=True)
    png(base / "paper.png", shade=128, size=1080)
    card = {"type": "proof", "media": str(base / media), "plate": "media", **framing}
    out = base / "frame.rgb"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", "60", "-i", str(base / "paper.png"),
                    *map(str, plate_filter(card, "1:1", "v11", "format=rgb24")), "-frames:v", "50", "-f", "rawvideo", str(out)], check=True)
    last = out.read_bytes()[-1080 * 1080 * 3:]
    x, y, w, h = plate_rect(card, "1:1", "v11")
    for (u, v), color in points.items():
        at = (int(y + v * h) * 1080 + int(x + u * w)) * 3
        assert all(abs(a - b) <= 6 for a, b in zip(last[at:at + 3], color)), (u, v, tuple(last[at:at + 3]))
