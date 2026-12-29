from __future__ import annotations

import json
import shlex
import subprocess
from pathlib import Path

from .checker import spoken_seconds
from .effects import SIGNATURES, Handler, register
from .video import Built


@register
class PublishDrop(Handler):
    """Real Publish.drop effect handler: builds and optionally executes a curl multipart upload."""

    name = "publish"
    handles = frozenset(SIGNATURES)
    summary = "publish artifact to a drop URL (dry-run by default)"

    def __init__(
        self,
        drop_url: str,
        artifact: Path,
        text: str | None = None,
        execute: bool = False,
        runner=subprocess.run,
    ):
        self.drop_url = drop_url
        self.artifact = Path(artifact)
        self.text = text
        self.execute = execute
        self.runner = runner

    def begin(self, deck):
        super().begin(deck)
        self.drops: list[str] = []

    def render_target(self, aspect):
        return aspect

    def render_show(self, card):
        pass

    def camera_cut(self):
        pass

    def camera_wipe(self):
        pass

    def camera_loupe(self, origin, at, zoom, size):
        pass

    def camera_pan(self, to, side):
        pass

    def camera_box(self, rect, label):
        pass

    def voice_speak(self, text):
        return spoken_seconds(text, self.deck.pace)

    def publish_drop(self, card_id):
        self.drops.append(card_id)

    def finish(self) -> Built:
        targets = self.drops or [self.deck.title]
        records: list[dict] = []
        lines: list[str] = []
        all_ok = True

        for card_id in targets:
            caption = self.text if self.text is not None else f"{self.deck.title} ({card_id}) [deck {self.deck.hash}]"
            cmd = ["curl", "-fsS", "-F", f"text={caption}", "-F", f"file=@{self.artifact}", self.drop_url]
            if not self.execute:
                records.append({
                    "card_id": card_id,
                    "mode": "dry-run",
                    "drop_url": self.drop_url,
                    "artifact": str(self.artifact),
                    "text": caption,
                    "command": cmd,
                    "ok": True,
                })
                lines.append(f"ok=1 dry_run=1 card_id={card_id} artifact={self.artifact}")
                lines.append(f"cmd={shlex.join(cmd)}")
                lines.append("hint: pass --execute to perform the upload")
                continue

            if not self.artifact.is_file():
                all_ok = False
                msg = f"artifact not found: {self.artifact}"
                records.append({
                    "card_id": card_id,
                    "mode": "execute",
                    "drop_url": self.drop_url,
                    "artifact": str(self.artifact),
                    "text": caption,
                    "command": cmd,
                    "ok": False,
                    "error": msg,
                })
                lines.append(f"ok=0 card_id={card_id} error={msg}")
                continue

            result = self.runner(cmd, capture_output=True, text=True)
            ok = result.returncode == 0
            all_ok = all_ok and ok
            raw = (result.stdout or "").strip()
            parsed = None
            if raw:
                try:
                    parsed = json.loads(raw)
                except ValueError:
                    parsed = None
            records.append({
                "card_id": card_id,
                "mode": "execute",
                "drop_url": self.drop_url,
                "artifact": str(self.artifact),
                "text": caption,
                "command": cmd,
                "ok": ok,
                "returncode": result.returncode,
                "response": parsed if parsed is not None else raw,
                "stderr": (result.stderr or "").strip(),
            })
            if ok:
                lines.append(f"ok=1 published=1 card_id={card_id} artifact={self.artifact} response={raw or 'ok'}")
            else:
                lines.append(f"ok=0 card_id={card_id} returncode={result.returncode} stderr={(result.stderr or '').strip()}")

        receipt = {
            "ok": "1" if all_ok else "0",
            "mode": "execute" if self.execute else "dry-run",
            "drop_url": self.drop_url,
            "drops": records,
        }
        return Built(self.name, self.artifact, all_ok, receipt=receipt, files={"artifact": self.artifact}, log="\n".join(lines))
