"""Closed-loop integration with ~/.local/bin/video-eval."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class EvalReceipt:
    video: Path
    score: int
    ok: bool
    aspect: str = ""
    fps: float = 0.0
    decode_errors: int = 0
    black_frames: int = 0
    cyan_pixels: int = 0
    lufs: float | None = None
    true_peak_dbtp: float | None = None
    failed_checks: list[str] = field(default_factory=list)
    failed_review: list[str] = field(default_factory=list)
    raw: dict = field(default_factory=dict)
    report_path: Path | None = None
    error: str = ""

    def summary_line(self) -> str:
        if self.error:
            return f"eval ok=0 video={self.video.name} error={self.error}"
        failed = self.failed_checks + [f"{k}*" for k in self.failed_review]
        status = "pass" if not failed else ",".join(failed)
        lufs = f"{self.lufs:.1f}" if self.lufs is not None else "-"
        peak = f"{self.true_peak_dbtp:.1f}" if self.true_peak_dbtp is not None else "-"
        return (
            f"eval score={self.score}/100 aspect={self.aspect} fps={self.fps:g} "
            f"decode={self.decode_errors} black={self.black_frames} cyan={self.cyan_pixels} "
            f"lufs={lufs} peak={peak} status={status} video={self.video.name}"
        )


def video_eval_path() -> str | None:
    override = os.environ.get("BEAT_VIDEO_EVAL")
    if override:
        return override
    local = Path.home() / ".local/bin/video-eval"
    return str(local) if local.exists() else shutil.which("video-eval")


def evaluate_video(
    video: Path,
    *,
    deck: Path | None = None,
    output: Path | None = None,
    strict: bool = False,
    runner=subprocess.run,
) -> EvalReceipt:
    """Run video-eval on `video` and return a structured EvalReceipt."""
    video = Path(video)
    binary = video_eval_path()
    if not binary:
        return EvalReceipt(video=video, score=0, ok=False, error="video-eval is not installed at ~/.local/bin/video-eval")
    if not video.is_file():
        return EvalReceipt(video=video, score=0, ok=False, error=f"video not found: {video}")

    cmd = [binary, str(video), "--json"]
    if deck is not None:
        cmd += ["--deck", str(deck)]
    report_path = output or video.with_suffix(".eval.json")
    cmd += ["-o", str(report_path)]

    result = runner(cmd, capture_output=True, text=True)
    raw_text = (result.stdout or "").strip()
    if not raw_text and report_path.is_file():
        raw_text = report_path.read_text().strip()
    if not raw_text:
        return EvalReceipt(video=video, score=0, ok=False, error=(result.stderr or "video-eval returned empty output").strip())
    try:
        data = json.loads(raw_text)
    except ValueError as exc:
        return EvalReceipt(video=video, score=0, ok=False, error=f"invalid video-eval JSON: {exc}")

    if "error" in data:
        return EvalReceipt(video=video, score=0, ok=False, raw=data, report_path=report_path, error=str(data["error"]))

    checks = data.get("checks", {})
    review = data.get("review", {})
    stream = data.get("stream", {})
    picture = data.get("picture", {})
    audio = data.get("audio") or {}
    failed_checks = [k for k, v in checks.items() if not v]
    failed_review = [k for k, v in review.items() if not v]
    score = int(data.get("score", 0))
    ok = (score == 100) if strict else (not failed_checks)
    return EvalReceipt(
        video=video,
        score=score,
        ok=ok,
        aspect=str(stream.get("aspect", "")),
        fps=float(stream.get("fps", 0.0)),
        decode_errors=int(picture.get("decode_errors", 0)),
        black_frames=int(picture.get("black_frames", 0)),
        cyan_pixels=int(picture.get("cyan_pixels", 0)),
        lufs=audio.get("lufs"),
        true_peak_dbtp=audio.get("true_peak_dbtp"),
        failed_checks=failed_checks,
        failed_review=failed_review,
        raw=data,
        report_path=report_path,
    )
