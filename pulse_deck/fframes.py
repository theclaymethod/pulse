"""Lower checked Pulse cards to the timed, layer-based Smarty fframes interchange."""
from __future__ import annotations

import json
import shutil
import tempfile
import textwrap
from pathlib import Path

from .craft_checks import PALETTE
from .demo import closing_still
from .geometry import ASPECT_DIMS, STILLS
from .ir import PulseIR, DeckIR, Motion
from .kinetic import TYPE_MOTIONS
from .motion import parse_numeric_display
from .poster import subtitle
from .styles import STYLES

TEMPLATE = Path(__file__).with_name("fframes_project")
FPS = 60


def _timing(motion: Motion, seconds: float) -> dict:
    start = seconds * motion.word_index / motion.word_count if motion.word_count else motion.at
    spring = motion.spring
    ease = {"spring": [spring.stiffness, spring.damping, spring.mass]} if spring else (
        "linear" if motion.ease == "linear" else "out")
    return dict(at=min(start, seconds - 1 / FPS), dur=motion.duration, ease=ease)


def _plain(value) -> str:
    return " ".join(str(value).replace("*", "").split())


def _lines(card: dict) -> list[str]:
    if card.get("items"):
        return [f"{item['text']}   {item['state']}" for item in card["items"]]
    if card.get("lines"):
        return card["lines"]
    for key in ("nodes", "steps", "choices"):
        if card.get(key) and all(isinstance(item, str) for item in card[key]):
            return ["  →  ".join(card[key])]
    if card.get("cols") and card.get("rows"):
        return ["   ".join(card["cols"]), *[
            "   ".join(map(str, row if isinstance(row, list) else [row["label"], *row["cells"]]))
            for row in card["rows"]
        ]]
    if card["type"] == "split":
        return [card["a"]["label"] + "   /   " + card["b"]["label"]]
    rows = card.get("rows") or card.get("bars") or card.get("points") or card.get("steps") or []
    return ["   ".join(str(v) for k, v in row.items() if isinstance(v, (str, int, float)) and k != "color")
            if isinstance(row, dict) else str(row) for row in rows]


def _scene(beat: PulseIR, seconds: float, w: int, h: int, colors, description: str, has_image: bool) -> dict:
    card = beat.card
    surface = card.get("surface") or ("ink" if beat.kind == "stamp" else "paper")
    bg = colors[surface]
    ink = colors["paper"] if surface in ("ink", "accent") else colors["ink"]
    accent = colors["accent_dark"] if surface == "paper" else ink
    x, width = round(w * .075), round(w * .85)
    title = next((_plain(card[k]) for k in ("title", "headline", "text", "sub") if card.get(k)), "")
    rows = [_plain(s) for s in _lines(card) if s]
    motions = {m.kind: m for m in beat.motion if m.cue != "exit"}
    move = next((m for m in motions.values() if m.kind in TYPE_MOTIONS), None)
    layers = []
    # The native language has three type entrances. Use the nearest reveal
    # for browser-only choreography and never start the poster off-screen.
    effect = {"char_cascade": "word_slam", "split_reveal": "mask_rise"}.get(move.kind, move.kind) if move else "text"
    head = textwrap.wrap(title, 22, break_on_hyphens=False)
    size = min(round(min(w, h) * .112), round(width / (.68 * max(map(len, head), default=1))))
    baseline = h * (.18 if has_image or rows else .43) - max(0, len(head) - 1) * size * .46
    baseline = max(size * 1.4, baseline)
    preceding = 0
    for line in head:
        layer = dict(op=effect, args=[line], x=x, y=round(baseline), size=size, color=ink)
        if move:
            layer.update(_timing(move, seconds))
            if effect == "track_expand":
                layer["start"] = -size * .05
            if effect == "word_slam" and move.stagger:
                step = move.stagger.step_ms
                layer["stagger"] = {"stagger": [step]}
                layer["at"] = min(seconds - 1 / FPS, layer["at"] + preceding * step / 1000)
        layers.append(layer)
        baseline += size * 1.08
        preceding += len(line.split())

    if description:
        layers.append(dict(op="text", args=[description], x=x, y=round(baseline + h * .03),
                           size=min(52, width / (.62 * len(description))), color=accent))
    for i, row in enumerate(rows):
        step = h * .57 / max(1, len(rows))
        layers.append(dict(op="text", args=[row], x=x, y=round(h * .34 + i * step),
                           size=min(54, width / (.66 * max(1, len(row))), step * .76), color=ink,
                           font="mono" if beat.kind == "code" else "display"))
    stat = card.get("after", card.get("stat"))
    if stat is not None:
        value = str(stat)
        morph = motions.get("morph_num")
        if "before" in card and not morph:
            value = f"{card['before']} → {value}"
        if card.get("unit") and not value.endswith(card["unit"]):
            value += card["unit"]
        parsed = parse_numeric_display(value)
        layer = dict(op="text", args=[value], x=x, y=round(h * .72), color=accent,
                     size=min(w * .16, width / (.7 * max(1, len(value)))))
        if morph and parsed and not parsed[2]:
            end, digits, _, suffix = parsed
            before = parse_numeric_display(card.get("before", "0"))
            layer.update(op="morph_num", args=[before[0] if before else 0, end],
                         digits=min(6, digits), suffix=suffix, **_timing(morph, seconds))
        layers.append(layer)
    for motion in motions.values():
        time = _timing(motion, seconds)
        if motion.dolly:
            zoom, dx, dy = motion.dolly
            # Translate a pan plus zoom to the equivalent fixed point.
            px, py = (dx / (1 - zoom), dy / (1 - zoom)) if zoom != 1 else (0, 0)
            layers.append(dict(op="camera_dolly", args=[1, zoom], x=w / 2 + px, y=h / 2 + py, **time))
        if motion.kind == "path_draw":
            path = _plain(motion.path) if motion.path else f"M{x} {round(h*.76)} h{width}"
            layers.append(dict(op="path_draw", args=[path], stroke=9, length=width if not motion.path else 2*w,
                               color=accent, **time))
    if not layers and not has_image:
        raise ValueError(f"{beat.kind} has no native text or supported layers")
    return dict(name=f"{beat.index+1} {title or beat.kind}", duration=seconds, bg=bg, layers=layers)


def export_project(deck: DeckIR, out: Path, aspect: str, style: str | None = None) -> int:
    """Generate in isolation. Never replace a user's Cargo project or stale media."""
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise ValueError(f"choose an empty project directory: {out}")
    w, h = ASPECT_DIMS[aspect]
    style = style or deck.style
    colors = STYLES[style].colors if style else PALETTE
    scenes, media = [], {}
    cards = [beat.card for beat in deck.beats]
    durations = [beat.seconds for beat in deck.beats]
    cursor = 0
    for i, beat in enumerate(deck.beats):
        end = round((beat.start + beat.seconds) * FPS)
        if end <= cursor:
            raise ValueError(f"scene {i+1} does not span a frame")
        card = beat.card
        if beat.kind == "demo_stage":
            media[i] = closing_still(cards, durations, i)[0]
        elif card.get("media") and card.get("plate") != "clip":
            media[i] = Path(card["media"])
        desc = subtitle(dict(card, voice=beat.say), deck.title) if not i else ""
        if i == 0 and not desc:
            raise ValueError("add a distinct one-line description to the opening hook")
        scenes.append(_scene(beat, (end - cursor) / FPS, w, h, colors, desc, i in media))
        cursor = end
    data = dict(width=w, height=h, fps=FPS, scenes=scenes)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        job = Path(tmp) / "project"
        (job / "src").mkdir(parents=True)
        assets = []
        for i, path in media.items():
            if path.suffix.lower() not in STILLS:
                raise ValueError(f"unsupported fframes image format: {path.suffix}")
            name = f"still-{i}{path.suffix.lower()}"
            shutil.copyfile(path, job / name)
            assets.append(f'({i}, ImageData::new_from_bytes("{name}", include_bytes!("../{name}")).map_err(|e| format!("{{e:?}}"))?),')
        source = (TEMPLATE / "main.rs.in").read_text()
        for token, value in (("WIDTH", w), ("HEIGHT", h), ("FPS", FPS), ("ASSETS", "\n        ".join(assets))):
            source = source.replace(f"@{token}@", str(value))
        (job / "src/main.rs").write_text(source)
        shutil.copyfile(TEMPLATE / "Cargo.toml", job / "Cargo.toml")
        (job / "scene_ir.json").write_text(json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2) + "\n")
        job.replace(out)
    return cursor
