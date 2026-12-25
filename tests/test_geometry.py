import importlib.util
import json
import struct
import subprocess
from pathlib import Path

import pytest
from conftest import BASE, edit, png

from explainer_dsl.effects import run
from explainer_dsl.geometry import (
    media_size,
    project_point,
    proof_viewport,
    reproject_proof,
    unproject_point,
    visible_rect,
)
from explainer_dsl.video import Landscape, Reel, Square, renderer_path

ENGINE = Path.home() / "dev/explainer-cards/render_deck.py"
needs_renderer = pytest.mark.skipif(not renderer_path(), reason="fast-explainer is not installed")


def make_png(path: Path, width: int, height: int, shade: int = 180):
    import zlib

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    row = b"\x00" + bytes([shade, shade, shade]) * width
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(row * height)) + chunk(b"IEND", b""))


def unproject_card_loupe(card: dict, aspect: str, src_w: int, src_h: int) -> tuple[float, float]:
    vw, vh, _ = proof_viewport(aspect, card["media"], bool(card.get("fill")))
    is_still = Path(card["media"]).suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")
    rect = visible_rect(src_w, src_h, vw, vh, is_still=is_still, crop=card.get("crop"), gravity=card.get("gravity", 0.5))
    return unproject_point(card["loupe"]["from"][0], card["loupe"]["from"][1], src_w, src_h, rect)


def unproject_card_box(card: dict, aspect: str, src_w: int, src_h: int) -> tuple[float, float, float, float]:
    vw, vh, _ = proof_viewport(aspect, card["media"], bool(card.get("fill")))
    is_still = Path(card["media"]).suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")
    rect = visible_rect(src_w, src_h, vw, vh, is_still=is_still, crop=card.get("crop"), gravity=card.get("gravity", 0.5))
    bx, by, bw, bh = card["box"]["rect"]
    x1, y1 = unproject_point(bx, by, src_w, src_h, rect)
    x2, y2 = unproject_point(bx + bw, by + bh, src_w, src_h, rect)
    return x1, y1, x2 - x1, y2 - y1


def test_media_size_reads_png_and_tracks_updates(tmp_path):
    img = tmp_path / "sample.png"
    make_png(img, 320, 180)
    assert media_size(img) == (320, 180)
    make_png(img, 640, 480)
    assert media_size(img) == (640, 480)


def test_media_size_reads_jpeg_via_pure_python_header(tmp_path):
    # Minimal valid JPEG SOF0 header: SOI + SOF0(len=11, p=8, h=120, w=200, comps=1) + EOI
    sof0 = b"\xff\xc0" + struct.pack(">HBHHB", 11, 8, 120, 200, 1) + b"\x01\x11\x00"
    jpg = tmp_path / "tiny.jpg"
    jpg.write_bytes(b"\xff\xd8" + sof0 + b"\xff\xd9")
    assert media_size(jpg) == (200, 120)


@pytest.mark.skipif(not ENGINE.exists(), reason="explainer-cards checkout not found")
def test_proof_viewport_matches_fast_explainer_geometry():
    spec = importlib.util.spec_from_file_location("render_deck", ENGINE)
    engine = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(engine)
    for aspect in ("1:1", "9:16", "16:9"):
        engine.set_aspect(aspect)
        for sample in ("shot.png", "clip.mp4"):
            expected_head, expected_tall = engine.proof_geometry({"media": sample})
            vw, vh, head = proof_viewport(aspect, sample)
            assert (vw, vh, head) == (engine.W, expected_tall, expected_head), (aspect, sample)


@pytest.mark.parametrize("src_size", [(1600, 1156), (1000, 1000), (900, 1600), (2400, 800)])
@pytest.mark.parametrize("origin", [(0.50, 0.74), (0.20, 0.30), (0.82, 0.22), (0.15, 0.85)])
def test_loupe_hits_exact_same_source_pixel_across_all_aspects(src_size, origin):
    src_w, src_h = src_size
    card = {
        "type": "proof",
        "media": "/tmp/fake.png",
        "headline": "Test",
        "loupe": {"from": list(origin), "at": [0.66, 0.34], "size": 0.52, "zoom": 2.0},
    }
    for aspect in ("1:1", "9:16", "16:9"):
        projected = reproject_proof(card, aspect, src_size=src_size)
        u, v = unproject_card_loupe(projected, aspect, src_w, src_h)
        assert abs(u * src_w - origin[0] * src_w) < 0.75, (aspect, src_size, origin, projected)
        assert abs(v * src_h - origin[1] * src_h) < 0.75, (aspect, src_size, origin, projected)


def test_loupe_lens_circle_never_clips_viewport_edges():
    card = {
        "type": "proof",
        "media": "/tmp/fake.png",
        "headline": "Test",
        "loupe": {"from": [0.50, 0.74], "at": [0.95, 0.05], "size": 0.52, "zoom": 2.0},
    }
    for aspect in ("1:1", "9:16", "16:9"):
        projected = reproject_proof(card, aspect, src_size=(1600, 1156))
        vw, vh, _ = proof_viewport(aspect, card["media"])
        lens = projected["loupe"]
        radius_px = lens["size"] * vw / 2.0
        cx, cy = lens["at"][0] * vw, lens["at"][1] * vh
        assert cx - radius_px >= 0 and cx + radius_px <= vw, (aspect, lens)
        assert cy - radius_px >= 0 and cy + radius_px <= vh, (aspect, lens)


def test_loupe_auto_frames_landscape_still_for_reel_and_wide():
    card = {
        "type": "proof",
        "media": "/tmp/fake.png",
        "headline": "Test",
        "loupe": {"from": [0.50, 0.74], "at": [0.66, 0.34], "size": 0.52, "zoom": 2.0},
    }
    square = reproject_proof(card, "1:1", src_size=(1600, 1156))
    reel = reproject_proof(card, "9:16", src_size=(1600, 1156))
    wide = reproject_proof(card, "16:9", src_size=(1600, 1156))
    assert "crop" not in square
    assert reel["crop"][0] > 300 and reel["crop"][2] == 1600
    assert wide["crop"][1] > 300 and wide["crop"][2] == 1600


def test_explicit_user_crop_is_preserved_during_reprojection():
    card = {
        "type": "proof",
        "media": "/tmp/fake.png",
        "headline": "Test",
        "crop": [200, 100, 1000],
        "loupe": {"from": [0.50, 0.50], "at": [0.70, 0.30], "size": 0.4, "zoom": 2.0},
    }
    projected = reproject_proof(card, "1:1", src_size=(1600, 1156))
    assert projected["crop"] == [200, 100, 1000]
    u, v = unproject_card_loupe(projected, "1:1", 1600, 1156)
    assert abs(u - 0.50) < 1e-3 and abs(v - 0.50) < 1e-3


@pytest.mark.parametrize("aspect", ["1:1", "9:16", "16:9"])
def test_box_hits_exact_same_source_region_across_all_aspects(aspect):
    src_w, src_h = 1600, 1156
    target = [0.35, 0.55, 0.25, 0.18]
    card = {
        "type": "proof",
        "media": "/tmp/fake.png",
        "headline": "Boxed",
        "box": {"rect": target, "label": "Error"},
    }
    projected = reproject_proof(card, aspect, src_size=(src_w, src_h))
    ux, uy, uw, uh = unproject_card_box(projected, aspect, src_w, src_h)
    assert abs((ux - target[0]) * src_w) < 1.0
    assert abs((uy - target[1]) * src_h) < 1.0
    assert abs((uw - target[2]) * src_w) < 1.0
    assert abs((uh - target[3]) * src_h) < 1.0


def test_combined_loupe_and_box_share_consistent_visible_window():
    src_w, src_h = 1600, 1156
    card = {
        "type": "proof",
        "media": "/tmp/fake.png",
        "headline": "Both",
        "loupe": {"from": [0.55, 0.65], "at": [0.75, 0.30], "size": 0.4, "zoom": 2.0},
        "box": {"rect": [0.45, 0.60, 0.20, 0.12], "label": "Focus"},
    }
    for aspect in ("1:1", "9:16", "16:9"):
        projected = reproject_proof(card, aspect, src_size=(src_w, src_h))
        u, v = unproject_card_loupe(projected, aspect, src_w, src_h)
        ux, uy, uw, uh = unproject_card_box(projected, aspect, src_w, src_h)
        assert abs(u - 0.55) < 0.002 and abs(v - 0.65) < 0.002
        assert abs(ux - 0.45) < 0.002 and abs(uy - 0.60) < 0.002


def test_video_proof_uses_gravity_and_reprojects_loupe():
    card = {
        "type": "proof",
        "media": "/tmp/demo.mp4",
        "headline": "Clip",
        "loupe": {"from": [0.75, 0.50], "at": [0.35, 0.30], "size": 0.4, "zoom": 2.0},
    }
    projected = reproject_proof(card, "9:16", src_size=(1920, 1080))
    assert "gravity" in projected and 0.5 < projected["gravity"] <= 1.0
    u, v = unproject_card_loupe(projected, "9:16", 1920, 1080)
    assert abs(u * 1920 - 0.75 * 1920) < 1.0 and abs(v * 1080 - 0.50 * 1080) < 1.0


def test_project_and_unproject_are_exact_inverses():
    rect = (384.0, 0.0, 832.32, 1156.0)
    u_vp, v_vp = project_point(0.50, 0.74, 1600, 1156, rect)
    u, v = unproject_point(u_vp, v_vp, 1600, 1156, rect)
    assert abs(u - 0.50) < 1e-9 and abs(v - 0.74) < 1e-9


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
