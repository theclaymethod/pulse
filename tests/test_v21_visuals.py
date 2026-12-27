import random
import re
import subprocess

import pytest
from conftest import BASE, edit, png

from explainer_dsl.checker import check, find_bare_numerals
from explainer_dsl.cli import build
from explainer_dsl.dataviz import _card_html, _page_css, render_spark_trend_svg
from explainer_dsl.geometry import ASPECT_DIMS, safe_box
from explainer_dsl.motifs.layout import crossing, overlap
from explainer_dsl.plates import lens_rect, plate_filter, plate_rect

PLATE = 'proof shot "Real compiler *output*" {'


def plate(props):
    return edit(PLATE, f'proof "Real compiler *output*" {{ media: "shot.png"; {props};')


# --- crop, loupe and progress bar on inline plates ---

def test_plate_crop_and_loupe_lower_to_media_fractions(accepts):
    card = accepts(plate("crop: [0.5, 0.25, 0.4, 0.5]; loupe: [0.7, 0.5, 2.5]")).beats[1].card
    assert card["crop"] == [0.5, 0.25, 0.4, 0.5] and card["loupe"] == [0.7, 0.5, 2.5]


@pytest.mark.parametrize("props", [
    "crop: [0.5, 0, 0.6, 1]", "crop: [-0.1, 0, 0.5, 0.5]", "crop: [0, 0, 0.01, 1]", "crop: [100, 200, 640, 480]",
    "crop: [0, 0, 1]", "loupe: [1.2, 0.5, 2]", "loupe: [0.5, 0.5, 1]", "loupe: [0.5, 0.5, 9]", "loupe: [0.5, 0.5]",
    "crop: [0, 0, 0.4, 0.4]; loupe: [0.8, 0.8, 2]", "loupe (0.5, 0.5) -> (0.2, 0.2) zoom 2",
])
def test_plate_rejects_framing_outside_the_media(rejects, props):
    rejects(plate(props), "E0105", 5)


def test_crop_and_loupe_need_a_plate(rejects):
    rejects(edit('{ stat m.tests.passed', '{ crop: [0, 0, 0.5, 0.5]; stat m.tests.passed'), "E0104", 6)


def test_legacy_proof_camera_syntax_still_checks(accepts):
    card = accepts(edit(PLATE, PLATE + " crop (0, 0, 48); loupe (0.5, 0.5) -> (0.2, 0.2) zoom 2;")).beats[1].card
    assert card["crop"] == [0, 0, 48] and "loupe" not in card


@pytest.mark.parametrize("aspect", ASPECT_DIMS)
@pytest.mark.parametrize("crop", [None, [0, 0, 1, 0.2], [0.4, 0, 0.1, 1], [0.8, 0.8, 0.2, 0.2]])
def test_plate_and_lens_stay_clear_of_headline_progress_bar_and_edges(base, aspect, crop):
    card = {"type": "proof", "media": str(base / "shot.png"), "plate": "media", "loupe": [0.45, 0.1, 2]}
    if crop:
        card |= {"crop": crop, "loupe": [crop[0] + crop[2], crop[1] + crop[3], 3]}
    sx, sy, sw, sh = safe_box(aspect, "v11")
    x, y, w, h = plate_rect(card, aspect, "v11")
    if aspect in ("1:1", "3:4", "4:5"):
        assert 0.02 * 1080 <= x and x + w <= 0.98 * 1080
        if crop and crop[2] / crop[3] > 1.5:
            assert .92 <= w / 1080 <= .96
    else:
        assert sx <= x and x + w <= sx + sw
    assert sy + 158 <= y and y + h <= sy + sh - 14 - 24
    (lx, ly, size), (ox, oy, side) = lens_rect(card, w, h)
    assert 0 <= lx <= w - size and 0 <= ly <= h - size
    assert 0 <= ox <= 96 - side and 0 <= oy <= 96 - side


def test_every_swiss_card_carries_one_progress_bar(base):
    media = {"type": "proof", "headline": "Look", "media": str(base / "shot.png"), "plate": "media"}
    for card in (media, {"type": "hook", "text": "Look"}, {"type": "callout", "text": "Look", "surface": "ink"}):
        assert _card_html(card, "1:1", "v11", 0, 2, 2.0)[0].count("animation:progBar") == 1


def test_recropping_a_plate_counts_as_a_visual_change(base):
    def risky(last):
        source = f'''deck "Timing" {{
          hook "Look" {{ media: "shot.png"; for 1.5s }}
          proof "First" {{ media: "shot.png"; for 2.5s }}
          proof "Second" {{ media: "shot.png"; {last}; for 2.5s }}
          stamp "End" {{ item "A" DONE; item "B" DONE; item "C" DONE; for 2s }}
        }}'''
        return any(w.code == "W0606" for w in check(source, base)[1])
    assert risky("enter cut") and risky("loupe: [0.5, 0.5, 2]") and not risky("crop: [0, 0, 0.5, 0.5]")


def test_essay_frames_a_cropped_plate(base):
    path = base / "essay.beat"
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


# --- numeral provenance ---

@pytest.mark.parametrize("text", ["2xx OK", "4xx Err", "A 15-key pad", "PLUS 2 2", "MULT 2 3", "64-bit hashes"])
def test_identifier_tokens_are_not_measurements(text):
    assert find_bare_numerals(text) == []


@pytest.mark.parametrize("text, token", [
    ("2x faster", "2x"), ("9xx users", "9x"), ("SAVED 40", "40"), ("SAVED 40 90%", "40"), ("Drops 15-20 ms", "15"),
    ("A 30-second build", "30"), ("PLUS 2 2.5", "2"), ("15-key pad is 40% faster", "40%"), ("200 OK", "200"),
])
def test_measurements_beside_identifiers_still_need_evidence(text, token):
    assert find_bare_numerals(text)[0][0] == token


# --- callout surfaces ---

def stat_ladder(surface):
    return f'''deck "Ladder" {{
      use m = metrics("metrics.json")
      hook "Look" {{ for 1.6s }}
      callout "First" {{ stat m.tests.passed; {surface} for 2.2s }}
      callout "Second" {{ stat m.tests.total; for 2.2s }}
      callout "Third" {{ stat m.tests.total; for 1.5s }}
      stamp "End" {{ item "A" DONE; item "B" DONE; item "C" DONE; for 2s }}
    }}'''


@pytest.mark.parametrize("surface, risky", [("", True), ("surface: ink;", False), ("surface accent;", False)])
def test_callout_surface_breaks_a_paper_run(base, surface, risky):
    assert any(w.code == "W0606" for w in check(stat_ladder(surface), base, profile="v11")[1]) == risky


def test_callout_surface_is_typed_and_excludes_plates(rejects):
    rejects(edit("{ stat m.tests.passed;", "{ surface: blue; stat m.tests.passed;"), "E0105", 6)
    rejects(edit("{ stat m.tests.passed;", '{ media: "shot.png"; surface: ink; stat m.tests.passed;'), "E0105", 6)
    rejects(edit("{ say \"This deck", '{ surface: ink; say "This deck'), "E0103", 4)


# --- spark_trend labels and display type ---

def label_collisions(card, width=936, height=560):
    svg = render_spark_trend_svg(card, width, height, animate=False)
    path = [tuple(map(float, p.split())) for p in re.search(r"<path d='M ([^']+)' pathLength", svg).group(1).split(" L ")]
    labels = []
    for match in re.finditer(r"<text (?:class='val' )?x='([\d.-]+)' y='([\d.-]+)' text-anchor='(\w+)' font-family='[^']+' "
                             r"font-size='(\d+)' font-weight='700' fill='#1d1d1b'[^>]*>([^<]+)", svg):
        x, y, size, text = float(match[1]), float(match[2]), int(match[4]), match[5]
        w = len(text) * size * 0.6
        left = x - {"start": 0, "middle": w / 2, "end": w}[match[3]]
        labels.append((left, y - size * 0.72, left + w, y))
    pill = re.search(r"<g[^>]*><rect x='([\d.]+)' y='([\d.]+)' width='([\d.]+)' height='([\d.]+)'", svg)
    boxes = [(x, y, x + w, y + h) for x, y, w, h in [map(float, pill.groups())]] if pill else []
    assert len(labels) == (3 if pill else 2)
    assert all(0 <= b[0] and b[2] <= width and 0 <= b[1] and b[3] <= height for b in labels)
    hits = sum(crossing(box, p, q) > 0 for box in labels for p, q in zip(path, path[1:]))
    return hits + sum(overlap(a, b) > 0 for i, a in enumerate(labels) for b in labels[i + 1:] + boxes)


def test_sunlit_page_labels_no_longer_collide():
    points = [{"label": name, "value": v} for name, v in
              (("Lamp", 2700), ("Dusk", 7000), ("Dawn", 3500), ("Mid", 5100), ("Noon", 5709))]
    card = {"points": points, "unit": "K", "bounds": [2000, 7500], "inflect": {"index": 2, "label": "Blue hour"}}
    assert label_collisions(card) == 0


def test_spark_labels_stay_clear_across_random_series():
    rng = random.Random(332)
    for _ in range(400):
        n = rng.randint(3, 8)
        card = {"points": [{"label": f"P{i}", "value": rng.uniform(0, 9999)} for i in range(n)], "unit": rng.choice(["", "K", "ms"]),
                "bounds": [0, 10000]}
        middle = rng.randint(2, n - 1)
        if rng.random() < 0.7:
            card["inflect"] = {"index": middle, "label": "Upper band"}
        assert label_collisions(card) == 0, card


def test_display_type_keeps_word_spaces_open():
    css = _page_css(1080, 1080)
    for selector in ("h1", r"\.hero", r"\.sname"):
        rule = re.search(selector + r"\{([^}]*)\}", css).group(1)
        assert float(re.search(r"letter-spacing:(-?[\d.]+)em", rule).group(1)) >= -0.02
        assert "word-spacing:0.05em" in rule
