"""Authoring defaults shared by the two Pulse front ends and the frame clock."""
from __future__ import annotations

import json
import sysconfig
from pathlib import Path

from .audio import DEFAULT_VOICE

STYLE = "real_engineering"
ALIASES = {"exploded_layers": "flow", "spec_sheet": "stamp"}
SHEET_HOLD = 3.2


def narration_seconds(kind: str, speech: float, *, kinetic: bool = False) -> float:
    """Let the last word land before the cut, even for speech longer than a Swiss beat."""
    if kinetic:
        return max(1.2 if kind == "hook" else 1.4, speech + 0.22)
    # Leave room for the voice clip’s own silence and frame rounding under
    # video-eval’s 400 ms tail limit on a narrated closing sheet.
    pause = 0.25 if kind == "stamp" else 0.4
    return max(2.8 if kind in ("flow", "proof", "stamp") else 2.4, speech + pause)


def json_defaults(deck, style=None):
    """Expand shorthand without modifying the input or skipping its evidence checks."""
    if not isinstance(deck, dict) or (style or deck.get("style")) != STYLE:
        return deck
    result = {**deck, "style": STYLE}
    voice = deck.get("voice", {})
    if isinstance(voice, dict):
        result["voice"] = {"name": DEFAULT_VOICE, "tempo": 1.0, **voice}
    if isinstance(deck.get("cards"), list):
        result["cards"] = [expand_card(c) for c in deck["cards"]]
    return result


def expand_card(card):
    if not isinstance(card, dict) or not isinstance(card.get("type"), str):
        return card
    kind = card["type"]
    card = {**card, "type": ALIASES.get(kind, kind)}
    if kind == "exploded_layers" and "layers" in card and "nodes" not in card:
        card["nodes"] = card.pop("layers")
    if card["type"] == "stamp" and not {"voice", "say", "seconds"}.intersection(card):
        card["seconds"] = SHEET_HOLD
    return card


def scaffold(path: Path) -> Path:
    """Copy the running example with a private, replaceable copy of its screenshot."""
    if path.suffix != ".pulse":
        raise ValueError("choose a .pulse filename")
    root = Path(__file__).resolve().parents[1] / "examples"
    if not (root / "real_engineering.pulse").is_file():
        root = Path(sysconfig.get_path("data")) / "share/pulse"
    media = path.with_suffix(".png")
    source = (root / "real_engineering.pulse").read_text().replace(
        '"evidence/diagnostics.png"', json.dumps(media.name, ensure_ascii=False))
    image = ((root / "evidence" if (root / "evidence").is_dir() else root) / "diagnostics.png").read_bytes()
    path.parent.mkdir(parents=True, exist_ok=True)
    with media.open("xb") as shot:
        try:
            with path.open("x") as deck:
                deck.write(source)
                shot.write(image)
        except OSError:
            media.unlink()
            raise
    return media
