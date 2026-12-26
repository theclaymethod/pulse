import hashlib
import http.server
import importlib.util
import json
import math
import shutil
import subprocess
import sys
import threading
from functools import partial
from pathlib import Path

import pytest
from conftest import png

from explainer_dsl.audio import generate_foley
from explainer_dsl.checker import check
from explainer_dsl.dataviz import CHROME_CANDIDATES, DEMO_CSS, PAGE_SEEK_JS, _card_html, _ChromeCDP, _page_css, attach_shots
from explainer_dsl.demo import DemoError, bow, compile_shot, group_shots, stage_boxes
from explainer_dsl.demo_capture import CaptureError, build_script, capture_all, cursor_point, describe, load_manifest, load_scripts
from explainer_dsl.diagnostics import BeatError
from explainer_dsl.effects import run
from explainer_dsl.geometry import ASPECT_DIMS
from explainer_dsl.pages import Essay
from explainer_dsl.parser import parse
from explainer_dsl.video import Portrait

SITE = "https://example.test/"
LINK = {"x": 100, "y": 300, "w": 120, "h": 40, "visible": True}
FIELD = {"x": 360, "y": 200, "w": 720, "h": 300, "visible": True}
TOGGLE = {"x": 1200, "y": 6, "w": 175, "h": 34, "visible": True}
RAW = {"x": 1290, "y": 9, "w": 82, "h": 28, "visible": True}
FOOTER = {"x": 0, "y": 1400, "w": 1440, "h": 60, "visible": False}
STAGE = "demo_stage(capture=site, frame=browser)"
SAY = "Every one of these words gives the camera time to move."


def shifted(rect, dy):
    return {**rect, "y": rect["y"] + dy}


def record(folder: Path, device: str, touch: bool, steps: list[dict]) -> dict:
    states = []
    for index, step in enumerate(steps):
        image = f"{device}-{index:03d}.png"
        png(folder / image, shade=40 + index * 8)
        states.append({"index": index, "step": index, "at_ms": 0, "image": image, "url": SITE, "background": "rgb(250, 250, 250)", "scroll_y": 0,
                       "sha256": hashlib.sha256((folder / image).read_bytes()).hexdigest(), **step})
    size = (390, 844, 3) if touch else (1440, 900, 2)
    return {"url": SITE, "viewport": dict(zip(("w", "h", "scale"), size)), "touch": touch, "js_enabled": False, "browser": "test",
            "selectors": {"link": "a.open", "field": "#field", "toggle": ".toggle", "raw": ".raw", "footer": "footer"}, "states": states}


@pytest.fixture
def site(tmp_path):
    """A recorded visit: follow a link, type six keys, scroll, then flip a switch."""
    folder = tmp_path / "captures" / "site"
    folder.mkdir(parents=True)
    page = {"field": FIELD, "toggle": TOGGLE, "raw": RAW, "footer": FOOTER}
    desktop = [
        {"action": "goto", "name": "home", "rects": {"link": LINK, "footer": FOOTER}},
        {"action": "hover", "target": "link", "rects": {"link": LINK, "footer": FOOTER}},
        {"action": "click", "target": "link", "url": SITE + "app", "rects": page},
        *({"action": "type", "target": "field", "step": 3, "at_ms": 60 * (n + 1), "rects": page} for n in range(6)),
        {"action": "snapshot", "name": "typed", "at_ms": 360, "rects": page},
        *({"action": "scroll", "step": 10, "at_ms": 360 + 50 * (n + 1), "rects": {**page, "field": shifted(FIELD, -20 * (n + 1))}} for n in range(4)),
        {"action": "snapshot", "name": "scrolled", "at_ms": 560, "rects": {**page, "field": shifted(FIELD, -80)}},
        {"action": "hover", "target": "raw", "at_ms": 560, "rects": page},
        {"action": "click", "target": "raw", "at_ms": 560, "rects": page},
    ]
    small = {"field": {"x": 0, "y": 84, "w": 390, "h": 700, "visible": True}, "link": {"x": 20, "y": 30, "w": 90, "h": 30, "visible": True}}
    mobile = [
        {"action": "goto", "name": "home", "rects": small},
        {"action": "click", "target": "field", "rects": small},
        {"action": "snapshot", "name": "typed", "rects": small},
    ]
    (folder / "selectors.json").write_text(json.dumps({
        "schema": "beat.capture/1", "name": "site", "captured_at": "2026-01-01T00:00:00Z",
        "devices": {"desktop": record(folder, "desktop", False, desktop), "mobile": record(folder, "mobile", True, mobile)}}))
    return tmp_path


def beat(*actions, stage=STAGE, title='"One *page*"', say=SAY):
    return f'  {stage} {title} {{\n' + "".join(f"    {action}\n" for action in actions) + f'    say "{say}"\n  }}\n'


def deck(*beats, emit="portrait"):
    return (f'deck "Demo" : Explainer<1:1, 2s..60s> {{\n  emit {emit}\n  use site = capture("captures/site")\n'
            '  hook "See it *live*" { say "See it live." }\n' + "".join(beats) +
            '  stamp "Done" { item "One" DONE; item "Two" DONE; item "Three" LIVE; say "That is it." }\n}\n')


def compiled(root, *beats, aspect="3:4", emit="portrait"):
    ir, warnings = check(deck(*beats, emit=emit), root)
    stages = [b for b in ir.beats if b.kind == "demo_stage"]
    data, shot = compile_shot([b.card for b in stages], [b.seconds for b in stages], aspect)
    return data, shot, warnings


def fails(root, code, *beats, says=""):
    with pytest.raises(BeatError) as caught:
        check(deck(*beats), root)
    found = [d for d in caught.value.diagnostics if d.code == code]
    assert found, caught.value.codes
    assert says in f"{found[0].message} {found[0].help}", found[0]
    return found[0]


def warned(warnings, code):
    return [w for w in warnings if w.code == code]


# syntax

def test_capture_blocks_parse_beside_the_deck():
    program = parse('capture "a" {\n  url "https://a.test"\n  click(go)\n}\ncapture "b" { goto }\n')
    assert [block.name.value for block in program.captures] == ["a", "b"]
    assert [step.name for step in program.captures[0].steps] == ["url", "click"]
    assert program.deck is None


def test_stage_and_actions_take_named_arguments_over_several_lines(site):
    stage = "demo_stage(\n    capture=site,\n    frame=browser,\n    tilt_x=9deg, tilt_y=-13,\n    shadow=deep\n  )"
    data, _, _ = compiled(site, beat('zoom_focus(\n      target="link",\n      scale=2x\n    ) at=200ms', stage=stage))
    assert data["tilt"] == [9, -13] and data["shadow"] == "deep"
    assert data["devices"]["desktop"]["moves"][0]["at"] == 0.2


@pytest.mark.parametrize("source, says", [
    (beat("zoom_focus(target=link, depth=2)"), "no argument `depth`"),
    (beat("zoom_focus(link)"), "named arguments"),
    (beat("zoom_focus(target=link, target=link)"), "set twice"),
    (beat("zoom_focus(scale=2)"), "needs target"),
    (beat("zoom_focus(target=link, curve=wobble)"), "unknown curve"),
    (beat("click_ripple(at=link, style=splash)"), "unknown style"),
    (beat("spotlight_mask(target=link, dim=1.4)"), "dim 1.4 is outside"),
    (beat("zoom_focus(target=link) at=9s"), "at must be inside"),
    (beat('zoom_focus(target=link) at=1s on=word("camera")'), "one cue"),
    (beat("play()", stage="demo_stage(capture=site, frame=tablet)"), "unknown frame"),
    (beat("play()", stage="demo_stage(capture=site, tilt_x=45)"), "tilt_x 45 is outside"),
    (beat("play()", stage="demo_stage(capture=site, frame=iphone)"), "needs a mobile capture"),
])
def test_bad_declarations_are_rejected(site, source, says):
    fails(site, "E0801", source, says=says)


def test_a_stage_title_and_a_pin_label_stay_short(site):
    fails(site, "E0201", beat("play()", title='"Considerably internationalized documentation"'))
    fails(site, "E0201", beat('callout_pin(target=link, label="one two three four five six")'))


# capture scripts

SCRIPT = {"url": SITE, "viewport": "mobile", "js_enabled": False, "selectors": {"field": "#f"},
          "steps": ["goto", {"click": "field"}, {"type": ["field", "hi", 45]}, {"scroll": 300}, {"hover": "field"}, {"wait": 20}, {"snapshot": "end"}]}


def test_one_script_reads_the_same_from_beat_yaml_and_json(tmp_path):
    yaml = pytest.importorskip("yaml")
    (tmp_path / "tour.json").write_text(json.dumps(SCRIPT))
    (tmp_path / "tour.yaml").write_text(yaml.safe_dump(SCRIPT))
    (tmp_path / "tour.beat").write_text(f'''capture "tour" {{
  url "{SITE}"
  viewport mobile
  js_enabled false
  select field "#f"
  goto; click(field); type(field, "hi", 45); scroll(300); hover(field); wait(20ms); snapshot("end")
}}''')
    scripts = [load_scripts(tmp_path / f"tour.{kind}") for kind in ("json", "yaml", "beat")]
    assert scripts[0] == scripts[1] == scripts[2]
    assert scripts[0][0].viewport == (390, 844) and scripts[0][0].scale == 3
    assert scripts[0][0].steps[2].args == {"target": "field", "text": "hi", "cadence_ms": 45}


@pytest.mark.parametrize("change, says", [
    ({"url": "example.test"}, "absolute"),
    ({"viewport": "watch"}, "unknown viewport"),
    ({"steps": []}, "no steps"),
    ({"steps": [{"drag": "field"}]}, "unknown capture action"),
    ({"steps": [{"type": ["field"]}]}, "needs text"),
    ({"steps": [{"type": ["field", "hi", 0]}]}, "cadence_ms"),
    ({"js_enabled": "no"}, "true or false"),
    ({"selectors": {"page": "main"}}, "whole viewport"),
    ({"zoom": 2}, "unknown capture setting"),
    ({"name": "../up"}, "letters, digits"),
])
def test_bad_scripts_are_rejected(change, says):
    with pytest.raises(CaptureError, match=says):
        build_script({**SCRIPT, **change}, "tour")


def test_a_script_error_in_beat_points_at_its_line(tmp_path):
    (tmp_path / "tour.beat").write_text(f'capture "tour" {{\n  url "{SITE}"\n  goto\n  drag(field)\n}}')
    with pytest.raises(BeatError) as caught:
        load_scripts(tmp_path / "tour.beat")
    assert caught.value.diagnostics[0].span.line == 4


def test_two_scripts_cannot_record_the_same_device(tmp_path):
    (tmp_path / "tour.json").write_text(json.dumps({"captures": [{**SCRIPT, "name": "a"}, {**SCRIPT, "name": "a"}]}))
    with pytest.raises(CaptureError, match="records mobile twice"):
        load_scripts(tmp_path / "tour.json")


# the manifest is evidence

def test_a_missing_capture_names_the_command_that_records_it(site):
    shutil.rmtree(site / "captures")
    assert "beat demo capture" in fails(site, "E0802", beat("play()")).help


def test_an_edited_screenshot_no_longer_passes(site):
    png(site / "captures/site/desktop-004.png", shade=1)
    fails(site, "E0802", beat("play()"), says="desktop-004.png changed")


def test_a_deleted_screenshot_no_longer_passes(site):
    (site / "captures/site/mobile-001.png").unlink()
    fails(site, "E0802", beat("play()"), says="mobile-001.png is missing")


def test_a_stage_needs_a_capture_and_not_another_kind_of_evidence(site):
    png(site / "shot.png")
    source = deck(beat("play()", stage="demo_stage(capture=shot)")).replace("  use site", '  use shot = file("shot.png")\n  use site')
    with pytest.raises(BeatError) as caught:
        check(source, site)
    assert "E0802" in caught.value.codes


def test_a_stage_takes_a_capture_path_directly(site):
    ir, _ = check(deck(beat("zoom_focus(target=link)", stage='demo_stage(capture="captures/site")')), site)
    stage = next(b for b in ir.beats if b.kind == "demo_stage")
    assert stage.card["demo"]["capture"].endswith("captures/site/selectors.json")
    assert ir.evidence[stage.evidence[0]].kind == "capture"


def test_describe_lists_states_and_visible_targets(site):
    text = describe(site / "captures/site")
    assert "site/desktop  1440x900 @2x  js=off" in text
    assert "3..8  type field" in text
    assert "footer" not in text


# targets and scales

def test_unknown_targets_list_the_recorded_ones(site):
    assert "link, field" in fails(site, "E0803", beat("zoom_focus(target=buton)")).help


def test_a_target_that_is_off_screen_or_not_there_yet_is_rejected(site):
    fails(site, "E0803", beat("spotlight_mask(target=footer)"), says="not on screen")
    fails(site, "E0803", beat("zoom_focus(target=field)"), says="visible in state 0: link")


def test_a_raw_css_selector_works_as_a_target(site):
    by_name, _, _ = compiled(site, beat("zoom_focus(target=link)"))
    by_css, _, _ = compiled(site, beat('zoom_focus(target="a.open")'))
    assert by_name["devices"] == by_css["devices"]


@pytest.mark.parametrize("scale", ["0.5", "4.5", "40x"])
def test_zoom_scale_has_a_range(site, scale):
    fails(site, "E0804", beat(f"zoom_focus(target=link, scale={scale})"), says="outside 1 to 4")


def test_unknown_snapshots_and_devices_are_rejected(site):
    fails(site, "E0803", beat("play()", stage="demo_stage(capture=site, state=ending)"), says="home, typed, scrolled")
    fails(site, "E0803", beat("play()", stage="demo_stage(capture=site, device=tablet)"), says="desktop, mobile")
    fails(site, "E0803", beat("device_switch(from=desktop, to=watch)"), says="no other device")


@pytest.mark.parametrize("aspect, emit", [("3:4", "portrait"), ("16:9", "landscape"), ("1:1", "square")])
@pytest.mark.parametrize("target", ["link", "field", "toggle", "raw", "page"])
@pytest.mark.parametrize("scale", [1, 1.8, 4])
def test_a_zoomed_target_is_never_clipped(site, aspect, emit, target, scale):
    stage = "demo_stage(capture=site, state=typed)" if target != "link" else STAGE
    data, shot, _ = compiled(site, beat(f"zoom_focus(target={target}, scale={scale})", stage=stage), aspect=aspect, emit=emit)
    device = shot.device
    box = device.on_stage(shot.rect(target), data["devices"]["desktop"]["moves"][0]["dolly"])
    focus = data["focus"]
    assert box["x"] >= focus["x"] - 1 and box["x"] + box["w"] <= focus["x"] + focus["w"] + 1
    assert box["y"] >= focus["y"] - 1 and box["y"] + box["h"] <= focus["y"] + focus["h"] + 1
    w, h = ASPECT_DIMS[aspect]
    assert focus["x"] + focus["w"] <= w and focus["y"] + focus["h"] <= h


def test_a_zoom_too_big_for_its_target_is_held_and_reported(site):
    data, _, warnings = compiled(site, beat("zoom_focus(target=field, scale=4)", stage="demo_stage(capture=site, state=typed)"))
    pose, fit = data["devices"]["desktop"]["moves"][0]["dolly"], data["devices"]["desktop"]["fit"]
    assert pose[0] < 4 * fit
    assert warned(warnings, "W0806")


def test_a_zoom_past_the_recorded_pixels_is_reported(site):
    _, _, warnings = compiled(site, beat("zoom_focus(target=link, scale=4)"))
    assert warned(warnings, "W0808")
    _, _, warnings = compiled(site, beat("zoom_focus(target=link, scale=2)"))
    assert not warned(warnings, "W0808")


# cursor and clicks

def test_the_cursor_travels_an_arc_and_lands_on_the_target(site):
    data, _, _ = compiled(site, beat("cursor_path(to=link)"))
    path = data["paths"][0]
    start, bend, _, end = path["points"]
    assert end == list(cursor_point(LINK))
    off_line = abs((end[0] - start[0]) * (start[1] - bend[1]) - (start[0] - bend[0]) * (end[1] - start[1])) / math.dist(start, end)
    assert off_line >= 9
    assert 0.42 <= path["duration"] <= 1


def test_every_arc_bends_whichever_way_it_goes():
    for b in ((500, 0), (-500, 0), (0, 500), (0, -500), (12, 9)):
        points = bow((0, 0), b)
        length = math.hypot(*b)
        assert abs(points[1][0] * b[1] - points[1][1] * b[0]) / length >= 9


def test_the_cursor_never_teleports_between_paths(site):
    data, _, _ = compiled(site, beat("cursor_path(to=link)", "click_ripple(at=link)"), beat("cursor_path(to=field)", "cursor_path(to=toggle)"))
    for before, after in zip(data["paths"], data["paths"][1:]):
        assert before["points"][-1] == after["points"][0]
        assert after["at"] >= before["at"] + before["duration"] - 1e-6


def test_a_from_that_would_jump_is_rejected(site):
    stage = "demo_stage(capture=site, state=typed)"
    fails(site, "E0801", beat("cursor_path(to=field)", "cursor_path(from=toggle, to=raw)", stage=stage), says="would jump")


def test_a_click_waits_for_the_cursor_and_then_turns_the_page(site):
    data, shot, _ = compiled(site, beat("cursor_path(to=link)", "click_ripple(at=link)"))
    path, click = data["paths"][0], data["clicks"][0]
    assert click["at"] == pytest.approx(path["at"] + path["duration"] + 0.1, abs=1e-3)
    assert click["point"] == path["points"][-1]
    turned = data["devices"]["desktop"]["plays"][-1]
    assert turned["state"] == 2 and turned["at"] > click["at"]
    assert shot.cues[0] == [(pytest.approx(click["at"], abs=1e-3), "click")]


def test_a_click_without_a_cursor_on_the_target_is_rejected(site):
    fails(site, "E0801", beat("click_ripple(at=link)"), says="cursor_path")
    fails(site, "E0801", beat("cursor_path(to=link) at=0.6s", "click_ripple(at=link) at=0.7s"), says="before the cursor arrives")


def test_a_ripple_that_changes_nothing_is_reported(site):
    _, _, warnings = compiled(site, beat("cursor_path(to=field)", "click_ripple(at=field)", stage="demo_stage(capture=site, state=typed)"))
    assert warned(warnings, "W0807")


def test_a_click_that_skips_recorded_typing_is_reported(site):
    _, _, warnings = compiled(site, beat("cursor_path(to=link)", "click_ripple(at=link)", "cursor_path(to=raw)", "click_ripple(at=raw)"))
    assert "10 recorded frames are skipped" in warned(warnings, "W0807")[0].message


# page playback

def test_play_shows_every_key_in_order(site):
    data, shot, _ = compiled(site, beat("cursor_path(to=link)", "click_ripple(at=link)", "play()"))
    plays = data["devices"]["desktop"]["plays"]
    assert [p["state"] for p in plays] == [0, 1, 2, 3, 4, 5, 6, 7, 8]
    assert [p["at"] for p in plays] == sorted(p["at"] for p in plays)
    assert sum(kind == "key" for _, kind in shot.cues[0]) == 5


def test_play_to_a_snapshot_runs_through_the_steps_before_it(site):
    data, _, _ = compiled(site, beat("play(to=scrolled)", stage="demo_stage(capture=site, state=typed)"))
    assert data["devices"]["desktop"]["plays"][-1]["state"] == 14


def test_the_page_cannot_run_backwards(site):
    fails(site, "E0801", beat("cursor_path(to=link)", "click_ripple(at=link)", "play() at=0.2s"), says="cannot run backwards")


def test_play_needs_typing_or_scrolling_next(site):
    fails(site, "E0801", beat("play()"), says="next recorded action is a click")


def test_a_run_too_long_for_its_beat_is_rejected(site):
    path = site / "captures/site/selectors.json"
    data = json.loads(path.read_text())
    for n, state in enumerate(data["devices"]["desktop"]["states"][3:]):
        state["at_ms"] = 3000 * (n + 1)
    path.write_text(json.dumps(data))
    fails(site, "E0801", beat("play()", stage="demo_stage(capture=site, state=home)").replace("play()", "play(to=typed)"), says="left")


# annotations

def test_a_spotlight_follows_its_target_through_a_scroll(site):
    data, _, _ = compiled(site, beat("spotlight_mask(target=field) at=0s", "play()", stage="demo_stage(capture=site, state=typed)"))
    tops = [box[2] for box in data["spots"][0]["rects"]]
    assert tops == [200, 180, 160, 140, 120]


def test_annotations_leave_with_their_beat(site):
    ir, _ = check(deck(beat("spotlight_mask(target=link) at=0.2s", 'callout_pin(target=link, label="Go") at=0.3s'), beat("cursor_path(to=link)")), site)
    first, second = [b for b in ir.beats if b.kind == "demo_stage"]
    data, _ = compile_shot([first.card, second.card], [first.seconds, second.seconds], "3:4")
    assert data["spots"][0]["out"] == data["pins"][0]["out"] == pytest.approx(first.seconds)


def test_overlapping_callouts_are_rejected(site):
    fails(site, "E0805", beat('callout_pin(target=toggle, label="First label") at=0.1s', 'callout_pin(target=raw, label="Second label") at=0.2s',
                              stage="demo_stage(capture=site, state=typed)"), says="overlap")


def test_callouts_that_take_turns_or_sides_are_fine(site):
    stage = "demo_stage(capture=site, state=typed)"
    compiled(site, beat('callout_pin(target=field, label="Above it", side=top) at=0.1s', 'callout_pin(target=field, label="Below it", side=bottom) at=0.2s', stage=stage))
    compiled(site, beat('callout_pin(target=toggle, label="First") at=0.1s duration=1s', 'callout_pin(target=raw, label="Second") at=1.2s', stage=stage))


def test_a_callout_with_no_room_suggests_a_side_that_has_it(site):
    stage = "demo_stage(capture=site, state=typed)"
    found = fails(site, "E0805", beat("zoom_focus(target=toggle, scale=2)", 'callout_pin(target=toggle, label="Pure CSS", side=right)', stage=stage))
    side = found.help.removeprefix("try side=")
    compiled(site, beat("zoom_focus(target=toggle, scale=2)", f'callout_pin(target=toggle, label="Pure CSS", side={side})', stage=stage))


def test_a_pin_up_for_under_a_second_is_reported(site):
    _, _, warnings = compiled(site, beat('callout_pin(target=link, label="Blink") at=2.4s'))
    assert warned(warnings, "W0805")


def test_a_pin_is_ink_on_a_lit_page_and_paper_on_a_dimmed_one(site):
    lit, _, _ = compiled(site, beat('callout_pin(target=link, label="Go")'))
    dimmed, _, _ = compiled(site, beat("spotlight_mask(target=link)", 'callout_pin(target=link, label="Go")'))
    assert lit["pins"][0]["ink"] and not dimmed["pins"][0]["ink"]


# shots

def test_matching_stages_are_one_shot_and_anything_else_cuts():
    def card(**changes):
        base = {"capture": "a", "frame": "browser", "tilt": [0, 0], "shadow": "soft", "device": None, "state": None}
        return {"type": "demo_stage", "transition": changes.pop("transition", "cut"), "demo": {**base, **changes}}
    other = {"type": "hook"}
    assert group_shots([other, card(), card(), card(tilt=[5, 0]), other, card(), card(transition="fade")]) == [[1, 2], [3], [5], [6]]


def test_camera_and_page_carry_on_across_a_cut(site):
    data, _, _ = compiled(site, beat("cursor_path(to=link)", "click_ripple(at=link)"), beat("zoom_focus(target=field)", "play()"))
    ir, _ = check(deck(beat("cursor_path(to=link)", "click_ripple(at=link)"), beat("zoom_focus(target=field)", "play()")), site)
    first = next(b for b in ir.beats if b.kind == "demo_stage").seconds
    assert data["devices"]["desktop"]["moves"][0]["at"] == pytest.approx(first)
    assert data["devices"]["desktop"]["plays"][3]["at"] >= first


@pytest.mark.parametrize("aspect", ["3:4", "16:9"])
def test_device_switch_lands_on_the_same_snapshot_with_the_phone_in_frame(site, aspect):
    emit = {"3:4": "portrait", "16:9": "landscape"}[aspect]
    data, shot, _ = compiled(site, beat("device_switch(from=desktop, to=mobile)", stage="demo_stage(capture=site, state=typed)"), aspect=aspect, emit=emit)
    assert data["switch"]["from"] == "desktop" and data["switch"]["ease"] == "editorial"
    phone = data["devices"]["mobile"]
    assert phone["frame"] == "iphone" and phone["plays"][0]["state"] == 2
    k, x, y = phone["rest"]
    region, focus = stage_boxes(aspect, True)
    assert x >= focus["x"] and x + k * phone["w"] <= focus["x"] + focus["w"] + 1
    assert y >= region["y"] and y + k * phone["h"] <= focus["y"] + focus["h"] + 1


def test_a_shot_switches_device_once(site):
    fails(site, "E0801", beat("device_switch(from=desktop, to=mobile) at=0s"), beat("device_switch(from=mobile, to=desktop)"), says="once")


def test_compiling_with_the_recorded_voice_never_fails_the_render(site):
    ir, _ = check(deck(beat("cursor_path(to=link)", "click_ripple(at=link)", "play()", 'callout_pin(target=field, label="Go")')), site)
    card = next(b.card for b in ir.beats if b.kind == "demo_stage")
    data, _ = compile_shot([card], [1.6], "3:4", strict=False)
    assert all(p["at"] <= 1.6 for p in data["devices"]["desktop"]["plays"])
    with pytest.raises(DemoError):
        compile_shot([card], [0.4], "3:4")


# output

def test_clicks_and_keys_make_sound_and_silence_stays_silent(tmp_path):
    out = tmp_path / "foley.wav"
    assert not generate_foley(out, 1.0, [{"start": 0, "cues": [(0.1, "whoosh")]}])
    assert generate_foley(out, 1.0, [{"start": 30, "cues": [(0.1, "click"), (0.2, "key")]}])
    assert out.stat().st_size > 1000


def test_demo_styles_never_reach_other_cards():
    selectors = [part.strip() for line in DEMO_CSS.splitlines() for part in line.split("{", 1)[0].split(",")]
    assert selectors and all(part.startswith((".stage.demo", ".demo-")) for part in selectors)


def test_the_essay_prints_the_closing_page_with_its_pin(site):
    ir, _ = check(deck(beat("zoom_focus(target=link)", 'callout_pin(target=link, label="Start here")'), emit="essay"), site)
    out = site / "essay.html"
    run(ir, Essay(out))
    html = out.read_text()
    assert "Start here" in html and "data:image/png" in html


@pytest.fixture(scope="module")
def browser():
    binary = next((c for c in CHROME_CANDIDATES if shutil.which(c)), None)
    if not binary:
        pytest.skip("Chromium is required for the renderer integration checks")
    chrome = _ChromeCDP(binary, *ASPECT_DIMS["3:4"])
    try:
        yield chrome
    finally:
        chrome.close()


def open_beats(browser, root, *beats):
    """Load the first demo beat the way the renderer does and return the whole timeline."""
    ir, _ = check(deck(*beats), root)
    handler = Portrait(root / "x.mp4", render=False)
    run(ir, handler)
    timeline, start = [], 0
    for index, (card, b) in enumerate(zip(handler.lowered()["cards"], ir.beats)):
        timeline.append({"index": index, "card": card, "seconds": b.seconds, "start": start})
        start += round(b.seconds * 60)
    attach_shots(timeline, "3:4", "v11")

    def show(index):
        entry = timeline[index]
        body, _ = _card_html(entry["card"], "3:4", "v11", index, len(timeline), entry["seconds"], structured=True)
        page = root / f"beat{index}.html"
        page.write_text(f"<!doctype html><meta charset='utf-8'><style>{_page_css(*ASPECT_DIMS['3:4'])}{DEMO_CSS}</style>"
                        f"<body>{body}<script>{PAGE_SEEK_JS}</script></body>")
        browser.open(page)
        return entry["seconds"]
    return show


def pixels(browser, path, at):
    browser.evaluate(f"window.seek({at})")
    browser.shot(path)
    return path.read_bytes()


def test_a_frame_depends_only_on_its_time(browser, site):
    show = open_beats(browser, site, beat("zoom_focus(target=link, scale=2)", "cursor_path(to=link)", "click_ripple(at=link, style=press)", "play()",
                                          stage="demo_stage(capture=site, tilt_x=9, tilt_y=-13)"))
    show(1)
    shot = partial(pixels, browser, site / "frame.png")
    forward = [shot(at) for at in (0.3, 1.1, 1.9)]
    backward = [shot(at) for at in (1.9, 1.1, 0.3)]
    assert forward == backward[::-1]
    assert len(set(forward)) == 3


def test_the_last_frame_of_a_beat_meets_the_first_of_the_next(browser, site):
    show = open_beats(browser, site, beat("zoom_focus(target=link, scale=2) at=1.9s"), beat("cursor_path(to=link) at=1s"))
    where = "document.querySelector('.device').style.transform"
    end = show(1)
    browser.evaluate(f"window.seek({end})")
    leaving = browser.evaluate(where)
    show(2)
    browser.evaluate("window.seek(0)")
    assert browser.evaluate(where) == leaving != "none"


def test_spotlight_and_pin_stay_locked_to_the_zoomed_control(browser, site):
    show = open_beats(browser, site, beat("zoom_focus(target=raw, scale=2.5) at=0.1s", "spotlight_mask(target=raw) at=0.2s",
                                          'callout_pin(target=raw, label="Raw text") at=0.3s', stage="demo_stage(capture=site, state=typed)"))
    show(1)
    for at in (0.5, 0.8, 1.6):
        browser.evaluate(f"window.seek({at})")
        control, spot, dot = json.loads(browser.evaluate("""(() => {
          const page = document.querySelector('.page').getBoundingClientRect(), device = document.querySelector('.device');
          const k = device.getBoundingClientRect().width / device.offsetWidth;
          const box = s => { const r = document.querySelector(s).getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; };
          return JSON.stringify([[page.x + k * %f, page.y + k * %f], box('.spot'), box('.pin-dot')]);
        })()""" % (RAW["x"] + RAW["w"] / 2, RAW["y"] + RAW["h"] / 2)))
        assert math.dist(control, spot) < 2
        assert abs(dot[0] - control[0]) < 2 and dot[1] > control[1]


def test_the_cursor_moves_in_small_steps(browser, site):
    show = open_beats(browser, site, beat("cursor_path(to=link) at=0.2s", stage="demo_stage(capture=site)"))
    show(1)
    points = json.loads(browser.evaluate("""(() => {
      const seen = [];
      for (let f = 14; f < 90; f++) {
        window.seek(f / 60);
        const m = new DOMMatrix(document.querySelector('.cursor').style.transform);
        seen.push([m.e, m.f]);
      }
      return JSON.stringify(seen);
    })()"""))
    steps = [math.dist(a, b) for a, b in zip(points, points[1:])]
    assert max(steps) < 70 and sum(steps) > 100


# a real page

PAGE = """<!doctype html><title>Tour</title><style>body{margin:0;height:3000px;font:20px sans-serif}
a,label,textarea{position:absolute;left:40px}textarea{top:140px;width:300px;height:80px}label{top:300px;padding:8px}
#raw{position:absolute;opacity:0}#raw:checked~label{background:#111;color:#fff}</style>"""


@pytest.fixture
def live(tmp_path):
    pytest.importorskip("playwright")
    root = tmp_path / "www"
    root.mkdir()
    (root / "index.html").write_text(PAGE + "<a href='two.html' style='top:60px'>Open</a><script>document.title='ran'</script>")
    (root / "two.html").write_text(PAGE + "<input type=checkbox id=raw><textarea></textarea><label for=raw>Raw</label>")

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            """Keep request lines out of the test output."""

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=root))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/"
    server.shutdown()
    server.server_close()


def test_capture_records_a_real_visit_with_javascript_off(live, tmp_path):
    common = {"name": "tour", "url": live, "js_enabled": False, "selectors": {"open": "a", "field": "textarea", "raw": "label"}}
    steps = ["goto", {"snapshot": "home"}, {"click": "open"}, {"type": ["field", "hey", 40]}, {"click": "raw"}, {"scroll": [200, 100]}]
    scripts = [build_script({**common, "viewport": form, "steps": steps}, "tour") for form in ("desktop", "mobile")]
    manifest = load_manifest(capture_all(scripts, tmp_path / "out")[0])
    assert set(manifest["devices"]) == {"desktop", "mobile"}
    desktop = manifest["devices"]["desktop"]
    states = desktop["states"]
    assert [s["action"] for s in states[:9]] == ["goto", "snapshot", "hover", "click", "type", "type", "type", "hover", "click"]
    assert states[0]["rects"]["open"]["x"] == 40 and "field" not in states[0]["rects"]
    assert states[3]["url"].endswith("two.html") and states[3]["rects"]["field"]["y"] == 140
    assert states[6]["at_ms"] == 120
    assert len({s["sha256"] for s in states[3:7]}) == 4
    assert states[-1]["scroll_y"] == 200 and states[-1]["rects"]["raw"]["y"] == 100
    size = subprocess.run(["file", tmp_path / "out/tour/mobile-000.png"], capture_output=True, text=True, check=True).stdout
    assert "1170 x" in size


def test_capture_says_which_target_was_not_found(live, tmp_path, monkeypatch):
    monkeypatch.setattr("explainer_dsl.demo_capture.MAX_TIMEOUT_MS", 400)
    script = build_script({"url": live, "steps": ["goto", {"click": "#gone"}]}, "tour")
    with pytest.raises(CaptureError, match="tour on desktop"):
        capture_all([script], tmp_path / "out")


def test_retina_capture_reuses_a_verified_sixty_fps_plate(live, tmp_path):
    Image = pytest.importorskip("PIL.Image")
    script = build_script({
        "url": live, "viewport": [420, 600], "deviceScaleFactor": 2,
        "steps": ["goto", {"click": "a"}, {"click": "textarea"}, {"key": "A"}, {"snapshot": "typed"}],
    }, "tour")
    root = tmp_path / "out"
    path, = capture_all([script], root, cached=True, plates=True)
    original = path.read_bytes()
    track = load_manifest(path)["devices"]["mobile"]
    assert track["webgl_contexts"] == 0 and track["states"][-2]["action"] == "key"
    with Image.open(path.parent / track["states"][-1]["image"]) as saved:
        assert saved.size == (840, 1200)
    plate = path.parent / track["plate"]["file"]
    rate = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
                                    "-show_entries", "stream=avg_frame_rate", "-of", "csv=p=0", plate], text=True)
    assert rate.strip() == "60/1"
    assert capture_all([script], root, cached=True, plates=True) == [path]
    assert path.read_bytes() == original
    plate.write_bytes(b"corrupt")
    with pytest.raises(CaptureError, match="capture plate for mobile"):
        load_manifest(path)
    capture_all([script], root, cached=True, plates=True)
    assert load_manifest(path)["devices"]["mobile"]["plate"]["fps"] == 60


def test_capture_rejects_webgl_requests_in_the_live_document(tmp_path):
    pytest.importorskip("playwright")
    page = tmp_path / "app.html"
    page.write_text('<script>new OffscreenCanvas(20, 20).getContext("webgl2")</script>')
    script = build_script({"url": page.as_uri(), "steps": ["goto"]}, "tour")
    with pytest.raises(CaptureError, match="tour/desktop requested webgl2"):
        capture_all([script], tmp_path / "out")


def test_the_cli_reports_a_bad_script_without_a_traceback(tmp_path):
    (tmp_path / "tour.json").write_text('{"url": "nope", "steps": ["goto"]}')
    root = Path(__file__).parents[1]
    done = subprocess.run([sys.executable, "-m", "explainer_dsl.cli", "demo", "capture", str(tmp_path / "tour.json")],
                          capture_output=True, text=True, cwd=root)
    assert done.returncode == 1 and done.stderr.startswith("error[E0802]") and "Traceback" not in done.stderr


def test_playwright_is_only_needed_to_record():
    assert importlib.util.find_spec("explainer_dsl.demo_capture")
    code = "import sys; import explainer_dsl.checker, explainer_dsl.dataviz; sys.exit('playwright' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).parents[1]).returncode == 0
