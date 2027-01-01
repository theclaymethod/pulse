from __future__ import annotations

import copy
import json
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from . import documentary
from .audio import VOICE_ROTATION, check_voice_request, is_grok_voice
from .checker import spoken_seconds
from .dataviz import render_v11_video
from .effects import SIGNATURES, Handler, register
from .eval_runner import EvalReceipt
from .geometry import reproject_proof
from .ir import ALL_KINDS, DEMO_KINDS, PACE_TEMPO, SVG_KINDS, WELCH_KINDS, WPM_RANGE, DurationError, check_runtime
from .json_checker import json_budget


@dataclass
class Built:
    target: str
    path: Path
    ok: bool
    receipt: dict = field(default_factory=dict)
    files: dict = field(default_factory=dict)
    log: str = ""
    measured: list = field(default_factory=list)
    video_eval: EvalReceipt | None = None


def renderer_path() -> str | None:
    override = os.environ.get("PULSE_FAST_EXPLAINER")
    if override:
        return override
    local = Path.home() / ".local/bin/fast-explainer"
    return str(local) if local.exists() else shutil.which("fast-explainer")


def _native_result(built: Built, result: dict) -> Built:
    built.ok = bool(result["ok"])
    built.receipt = result["receipt"]
    built.measured = result["measured"]
    built.log = result["log"]
    if result.get("contact"):
        built.files["contact"] = result["contact"]
    return built


def render_json(deck: dict, source: Path, target: str, out: Path, *, aspect: str, engine: str | None,
                profile: str, style: str | None, playwright: bool, shutter_samples: int) -> Built:
    """Send an already checked Direct JSON deck through the native video backend."""
    data = copy.deepcopy(documentary.json_defaults(deck, style))
    data["aspect"] = aspect
    if style:
        data["style"] = style
    if shutter_samples != 1 and not any(c["type"] in WELCH_KINDS for c in data["cards"]):
        raise ValueError("--shutter-samples requires a welch3d browser video")
    voice = data.setdefault("voice", {})
    voice.setdefault("tempo", PACE_TEMPO)
    for i, card in enumerate(data["cards"]):
        if card["type"] not in ALL_KINDS:
            raise ValueError(f"cards[{i}]: no native renderer for {card['type']!r}")
        if "say" in card:
            card["voice"] = card.pop("say")
        panels = (card["a"], card["b"]) if card["type"] == "split" else (card,)
        for spec in panels:
            if "media" in spec:
                media = spec["media"]
                path = media["path"] if isinstance(media, dict) else media
                spec["media"] = str((source.parent / path).resolve())
    result = render_v11_video(
        data, out, aspect=aspect, engine=engine, profile=profile,
        playwright=playwright, shutter_samples=shutter_samples, duration_budget=json_budget(data), exact_budget=True,
    )
    return _native_result(Built(target, out, True, files={"deck": source}), result)


class Video(Handler):
    """Handles a deck by lowering it to a fast-explainer v2 JSON deck and rendering it."""

    aspect: str | None = None
    handles = frozenset(SIGNATURES)

    def __init__(
        self,
        out: Path,
        engine: str | None = None,
        render: bool = True,
        profile: str | None = None,
        style: str | None = None,
        shutter_samples: int = 1,
        measured_pacing: bool = False,
    ):
        self.playwright = False
        self.shutter_samples = shutter_samples
        self.measured_pacing = measured_pacing
        self.style = self.style_override = style
        self.out, self.engine, self.render, self.profile = Path(out), engine, render, profile

    def begin(self, deck):
        super().begin(deck)
        self.style = self.style_override or deck.style
        self.cards: list[dict] = []
        self.wipe = False
        self.drops: list[str] = []
        self.resolved = self.aspect or deck.aspect

    def render_target(self, aspect):
        self.resolved = self.aspect or aspect
        return self.resolved

    def camera_cut(self):
        self.wipe = False

    def camera_wipe(self):
        self.wipe = True

    def render_show(self, card):
        shown = copy.deepcopy(card)
        if self.measured_pacing:
            shown["id"] = self.deck.beats[len(self.cards)].id
        if self.wipe:
            shown["enter"] = "wipe"
        self.cards.append(shown)

    def camera_loupe(self, origin, at, zoom, size):
        self.cards[-1]["loupe"] = {"from": origin, "at": at, "size": size, "zoom": zoom}

    def camera_pan(self, to, side):
        (self.cards[-1][side] if side else self.cards[-1])["pan_to"] = to

    def camera_box(self, rect, label):
        self.cards[-1]["box"] = {"rect": rect, "label": label}

    def voice_speak(self, text):
        self.cards[-1]["voice"] = text
        return spoken_seconds(text, self.deck.pace)

    def publish_drop(self, card_id):
        self.drops.append(card_id)

    def lowered(self) -> dict:
        # Static HTML cards position annotations in the original image coordinates.
        cards = [card if self.style or card.get("plate") else reproject_proof(card, self.resolved)
                 for card in self.cards]
        data = {"aspect": self.resolved, "voice": {"name": self.deck.voice, "tempo": self.deck.tempo}, "cards": cards}
        if self.deck.theme:
            data["theme"] = self.deck.theme
        if self.style:
            data["style"] = self.style
        return data

    def finish(self) -> Built:
        """Render, holding the video to the runtime the deck declared.

        The native renderer stops as soon as the speech is locked, before it captures a frame. An external renderer
        reports its timing only once the video exists.
        """
        built = Built(self.name, self.out, True, files={"deck": self.out.with_suffix(".deck.json")})
        try:
            built = self.produce()
            if built.ok and built.measured and self.deck.budget_declared:
                runtime = sum(beat["seconds"] for beat in built.measured)
                check_runtime(runtime, self.deck.budget)
                built.receipt["runtime"] = f"{runtime:.2f}"
        except DurationError as error:
            built.ok = False
            built.receipt.update(ok="0", runtime=f"{error.seconds:.2f}")
            built.log = f"{built.log}\n{error}".strip()
        return built

    def produce(self) -> Built:
        self.out.parent.mkdir(parents=True, exist_ok=True)
        deck_json = self.out.with_suffix(".deck.json")
        lowered = self.lowered()
        # Allow a local native-speed pack for renders of legacy decks with the default voice.
        pack = os.environ.get("PULSE_NATIVE_VOICE") if self.render and not self.engine and self.deck.voice == "af_heart" else None
        if pack:
            if pack not in VOICE_ROTATION:
                raise ValueError(f"unknown PULSE_NATIVE_VOICE {pack!r}")
            lowered["voice"] = {"name": pack, "tempo": 1.0}
        if self.render:
            check_voice_request(lowered["voice"]["name"], self.engine)
        built = Built(self.name, self.out, True, files={"deck": deck_json})
        with tempfile.TemporaryDirectory(prefix=".pulse-video-", dir=self.out.parent.resolve()) as tmp:
            staging = Path(tmp)
            staged_deck = staging / deck_json.name
            staged_deck.write_text(json.dumps(lowered, indent=1))
            if not self.render:
                os.replace(staged_deck, deck_json)
                return built
            uses_dataviz = any(card.get("type") in SVG_KINDS or card.get("type") in WELCH_KINDS or card.get("type") in DEMO_KINDS for card in lowered["cards"])
            # fast-explainer prints the stars in a flow label, so those decks need the native renderer.
            uses_motion = any(card.get("motion") or card.get("transition") or card["type"] == "delta"
                              or card["type"] == "flow" and any("*" in node for node in card["nodes"]) for card in lowered["cards"])
            native = (
                self.resolved in ("3:4", "4:5")
                or (lowered["voice"]["name"] in VOICE_ROTATION and lowered["voice"]["tempo"] == 1)
                or is_grok_voice(lowered["voice"]["name"])
                or is_grok_voice(self.engine)
            )
            staged_out = staging / self.out.name
            if self.playwright or self.engine == "voxcpm2" or not os.environ.get("PULSE_FAST_EXPLAINER") or native or self.style or uses_dataviz or uses_motion or self.profile is not None or any(c.get("plate") for c in self.cards):
                result = render_v11_video(
                    dict(lowered, title=self.deck.title),
                    staged_out,
                    playwright=self.playwright,
                    aspect=self.resolved,
                    shutter_samples=self.shutter_samples,
                    engine=self.engine,
                    profile=self.profile or "v11",
                    duration_budget=self.deck.budget if self.deck.budget_declared or self.measured_pacing else None,
                    measured_pacing=self.measured_pacing,
                )
                if result.get("ok"):
                    staged_contact = result.get("contact")
                    final_contact = self.out.with_name(Path(staged_contact).name) if staged_contact else None
                    if staged_contact and Path(staged_contact).exists():
                        os.replace(staged_contact, final_contact)
                        result["contact"] = final_contact
                    os.replace(staged_deck, deck_json)
                    os.replace(staged_out, self.out)
                    result["receipt"]["mp4"] = str(self.out)
                    if final_contact is not None:
                        result["receipt"]["contact"] = str(final_contact)
                        result["log"] = result["log"].replace(str(staged_contact), str(final_contact))
                    result["log"] = result["log"].replace(str(staged_out), str(self.out))
                return _native_result(built, result)
            binary = renderer_path()
            if not binary:
                return Built(self.name, self.out, False, files=built.files, log="fast-explainer is not installed")
            command = [binary, "render", str(staged_deck), "-o", str(staged_out), "--aspect", self.resolved, "-v"]
            if self.engine:
                command += ["--voice", self.engine]
            result = subprocess.run(command, capture_output=True, text=True)
            timing = re.findall(r"^\s*\d+\s+(\w+)\s+([\d.]+)s\s+([\d.]+)s", result.stdout, re.M)
            built.measured = [{"kind": kind, "start": float(start), "seconds": float(length)} for kind, start, length in timing]
            receipt = result.stdout[result.stdout.rfind("ok="):] if "ok=" in result.stdout else ""
            built.log = (receipt + result.stderr).strip()
            for token in receipt.split():
                key, _, value = token.partition("=")
                if value:
                    built.receipt[key] = value
            built.ok = result.returncode == 0 and built.receipt.get("ok") == "1"
            measured = int(built.receipt.get("wpm", 0))
            if measured and not WPM_RANGE[0] <= measured <= WPM_RANGE[1]:
                built.log += f"\nwarning: measured wpm={measured} is outside WPM<{WPM_RANGE[0]}..{WPM_RANGE[1]}>; adjust `voice ... @ tempo`"
            if built.ok and staged_out.exists():
                if built.receipt.get("contact"):
                    contact_src = Path(built.receipt["contact"])
                    if contact_src.exists() and contact_src.resolve().parent == staging.resolve():
                        contact_dst = self.out.with_name(contact_src.name)
                        os.replace(contact_src, contact_dst)
                        built.receipt["contact"] = str(contact_dst)
                        built.files["contact"] = contact_dst
                        built.log = built.log.replace(str(contact_src), str(contact_dst))
                    else:
                        built.files["contact"] = contact_src
                os.replace(staged_deck, deck_json)
                os.replace(staged_out, self.out)
                if built.receipt.get("mp4") == str(staged_out):
                    built.receipt["mp4"] = str(self.out)
                built.log = built.log.replace(str(staged_out), str(self.out))
            return built


@register
class Square(Video):
    name, aspect, summary = "square", "1:1", "1080x1080 voiced MP4"


@register
class Feed(Video):
    name, aspect, summary = "feed", "4:5", "1080x1350 voiced MP4"


@register
class Portrait(Video):
    name, aspect, summary = "portrait", "3:4", "1080x1440 voiced MP4"


@register
class Reel(Video):
    name, aspect, summary = "reel", "9:16", "1080x1920 voiced MP4"


@register
class Landscape(Video):
    name, aspect, summary = "landscape", "16:9", "1920x1080 voiced MP4"


@register
class Wide(Landscape):
    name, aspect, summary = "wide", "16:9", "1920x1080 voiced MP4 (alias)"
