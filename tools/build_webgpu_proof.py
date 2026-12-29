"""Compose the measured M1 Max proof using the actual encoded reel and benchmark receipts."""

import io
import json
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(".scratch")
INK, VIOLET, PAPER = "#16121d", "#5333bb", "#fffaf0"
FONT = "/System/Library/Fonts/HelveticaNeue.ttc"


def main():
    dom, cdp, gpu = [json.loads((OUT / f"{s}.json").read_text()) for s in ("playwright", "cdp", "gpu")]
    diff = json.loads((OUT / "determinism.json").read_text())["benchmark-2.5"]
    video = OUT / "beat_webgpu_compiler_demo.mp4"
    scale = 2
    sheet = Image.new("RGB", (1080 * scale, 1350 * scale), PAPER)
    pen = ImageDraw.Draw(sheet)

    def text(x, y, label, size, face=0, fill=INK, right=False):
        font = ImageFont.truetype(FONT, size * scale, index=face)
        pen.text((x * scale, y * scale), label, font=font, fill=fill, anchor="rt" if right else "lt")

    def rule(y, col=INK, width=2):
        pen.line((56 * scale, y * scale, 1024 * scale, y * scale), fill=col, width=width * scale)

    text(51, 51, "Pulse rendered 300 frames", 89, 9)
    text(51, 146, f"{dom['wall'] / gpu['wall']:.2f}× as fast as Playwright.", 82, 9, VIOLET)
    for index, t in enumerate((7.1, 10.85, 12.48, 21.36)):
        still = subprocess.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-ss",
                str(t),
                "-i",
                str(video),
                "-frames:v",
                "1",
                "-f",
                "image2pipe",
                "-c:v",
                "png",
                "-",
            ]
        )
        frame = Image.open(io.BytesIO(still))
        sheet.paste(
            frame.resize((234 * scale, 312 * scale), Image.Resampling.LANCZOS),
            ((56 + index * 245) * scale, 257 * scale),
        )

    text(56, 608, "Five seconds of spring-driven type at 1080 × 1440, 60 fps.", 35, 1)
    text(56, 662, f"One run on a shared {gpu['adapter']}. Timing includes startup and H.264 encoding.", 26)
    rule(728)
    text(56, 749, "Renderer", 29, 1)
    for x, label in [(586, "fps"), (792, "ms/frame"), (1024, "Elapsed")]:
        text(x, 749, label, 29, 1, right=True)
    for i, (label, row) in enumerate(
        [("Playwright DOM", dom), ("Pulse via Chrome CDP", cdp), ("Pulse via WebGPU", gpu)]
    ):
        y = 811 + i * 65
        rule(y - 20, "#c6c0b9", 1)
        face, col = (1, VIOLET) if i == 2 else (0, INK)
        text(56, y, label, 34, face, col)
        for x, value in [
            (586, f"{row['fps']:.4f}"),
            (792, f"{row['ms_frame']:.4f}"),
            (1024, f"{row['wall']:.4f} s"),
        ]:
            text(x, y, value, 33, face, col, right=True)
    rule(997)
    text(56, 1032, f"PNG capture took {dom['capture_png']:.2f} of Playwright’s {dom['wall']:.2f} seconds.", 36, 1)
    text(56, 1087, "WebGPU streams pixels from Metal directly into FFmpeg.", 32)
    for x, label in [(56, ".pulse"), (249, "WGSL"), (462, "Metal"), (669, "RGBA"), (879, "H.264")]:
        text(x, 1169, label, 44, 1, VIOLET)
    for x in [179, 394, 603, 811]:
        pen.line([x * scale, 1187 * scale, (x + 48) * scale, 1187 * scale], fill=INK, width=3 * scale)
        pen.line([v * scale for v in (x + 35, 1175, x + 48, 1187, x + 35, 1199)], fill=INK, width=3 * scale)
    text(
        56,
        1267,
        f"At 2.500 s, {diff['different']:,} of {diff['total_pixels']:,} pixels changed between renders.",
        31,
        1,
    )
    sheet.resize((1080, 1350), Image.Resampling.LANCZOS).save(OUT / "proof.png")


if __name__ == "__main__":
    main()
