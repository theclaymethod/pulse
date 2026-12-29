import struct
import subprocess
from pathlib import Path

import pytest
from conftest import edit

from pulse_deck.effects import run
from pulse_deck.video import Landscape, Reel, Square, renderer_path


needs_renderer = pytest.mark.skipif(not renderer_path(), reason="fast-explainer is not installed")


def make_png(path: Path, width: int, height: int, shade: int = 180):
    import zlib

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    row = b"\x00" + bytes([shade, shade, shade]) * width
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(row * height)) + chunk(b"IEND", b""))


@needs_renderer
def test_reprojected_decks_pass_fast_explainer_validate_for_all_aspects(base, accepts, tmp_path):
    make_png(base / "shot.png", 1600, 1156)
    src = edit(
        '{ say "This capture',
        '{ loupe (0.50, 0.74) -> (0.66, 0.34) zoom 2 size 0.52; box (0.40, 0.68, 0.25, 0.12) "Claim"; say "This capture',
    )
    deck = accepts(src)
    for cls in (Square, Reel, Landscape):
        run(deck, cls(tmp_path / f"{cls.name}.mp4", render=False))
        res = subprocess.run(
            [renderer_path(), "validate", str(tmp_path / f"{cls.name}.deck.json")],
            capture_output=True, text=True,
        )
        assert res.returncode == 0, res.stderr
