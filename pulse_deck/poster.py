"""Opening typography and a first-frame check independent of the browser renderer."""
from __future__ import annotations

import html
import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path


MAX_COVER_SECONDS = 3.0


def subtitle(card: dict, title: str) -> str:
    headline = card.get("text", "").replace("*", "").casefold().strip(" .!?")
    options = (card.get("description"), title, card.get("voice"), card.get("kicker"))
    for value in options:
        text = " ".join((value or "").replace("*", "").split())
        if text and text.casefold().strip(" .!?") != headline:
            return text
    return ""


def cover_html(card: dict, title: str, *, closing: bool = False, art: str = "", padding: str = "") -> str:
    headline = html.escape(card["text"]).replace("\n", " ")
    headline = re.sub(r"\*(.+?)\*", r"<em>\1</em>", headline)
    if "proves" in card:
        request = html.escape(card["request"])
        claims = "".join(f"<li>{html.escape(claim)}</li>" for claim in card["proves"])
        return (f'<div class="pulse-cover proof-cover"><strong>{headline}</strong>'
                f'<section><h2>Original Request</h2><p>{request}</p></section>'
                f'<section><h2>What This Video Proves</h2><ol>{claims}</ol></section></div>')
    if closing:
        return f'<div class="pulse-cover proof-cover"><strong>{headline}</strong></div>'
    description = html.escape(subtitle(card, title))
    if not description:
        raise ValueError('add a distinct one-line description to the opening hook')
    if art:
        return (f'<div class="pulse-cover staged" style="padding:{padding}"><div class="words"><strong>{headline}</strong>'
                f'<p>{description}</p></div>{art}</div>')
    return (f'<div class="pulse-cover"><strong>{headline}</strong>'
            f'<p>{description}</p></div>')


COVER_CSS = """
.pulse-cover{position:absolute;inset:0;z-index:99;display:flex;flex-direction:column;
 justify-content:center;align-items:flex-start;padding:10% 7%;gap:4vmin;font-family:'Helvetica Neue',Arial,sans-serif;
 color:var(--ink,#1d1d1b);background:var(--paper,#f6f2e9)}
.pulse-cover.staged{gap:0;align-items:stretch;justify-content:flex-start}
.pulse-cover .words{position:relative;z-index:1;flex:1;min-height:0;display:flex;flex-direction:column;justify-content:center;gap:3vmin}
.pulse-cover .cast{position:relative;z-index:1;flex:none;margin-bottom:48px;align-self:flex-end;overflow:visible}
.pulse-cover .backdrop{position:absolute;inset:0}
.pulse-cover strong{font-size:14vmin;line-height:1;letter-spacing:-.04em;
 font-weight:700;text-wrap:balance;max-width:100%}
.pulse-cover strong em{color:var(--accent_dark,#b83113);font-style:normal}
.pulse-cover p{border-top:.45vmin solid currentColor;line-height:1.22;
 padding-top:3vmin;font-size:5vmin;letter-spacing:-.016em;white-space:nowrap;width:100%}
.proof-cover{gap:5vmin;padding:8% 8.2%;color:#23241f;background:#f6f2e9}
.proof-cover strong{font-size:10vmin;line-height:.98}
.proof-cover strong em{display:block}
.proof-cover section{width:100%;border-top:2px solid #a6a193;padding-top:2.6vmin}
.proof-cover h2{font-size:3vmin;margin:0 0 1.6vmin;font-weight:700;color:#3c4c42}
.proof-cover p,.proof-cover ol{font-size:3.7vmin;line-height:1.24;white-space:normal;margin:0}
.proof-cover p{border:0;padding:0}
.proof-cover ol{padding-left:1.08em}
.proof-cover li{padding-left:.35em;margin-bottom:.6em}
.proof-caption{position:absolute;z-index:90;bottom:0;left:0;right:0;color:#344039;background:#f6f2e9;
 padding:23px 4%;box-sizing:border-box;height:84px;font:600 31px/1.2 'Helvetica Neue',Arial,sans-serif;text-align:center;white-space:pre-wrap}
"""

PROOF_CAPTION_H = 84

# The title and subtitle never inherit a scene's transform, mask, or opacity.
COVER_JS = """
// A slightly smaller size that saves a whole line beats a stranded word.
function saveLine(type) {
  const sizes = type.map(el => parseFloat(getComputedStyle(el).fontSize));
  const resize = scale => type.forEach((el, i) => { el.style.fontSize = (sizes[i] * scale).toFixed(1) + 'px'; });
  const lines = () => Math.max(...type.map(el => Math.round(el.offsetHeight / parseFloat(getComputedStyle(el).lineHeight))));
  const before = lines();
  if (before < 3) return;
  for (let scale = .98; scale > .8; scale -= .02) {
    resize(scale);
    if (lines() < before) return;
  }
  resize(1);
}
// Hang the poster's drawing where the scene draws it and note where its title has to land,
// so the fade between them changes nothing but the description.
function inkBox(el) {
  const range = document.createRange();
  range.selectNodeContents(el);
  return range.getBoundingClientRect();
}
function seatDrawing(cover, words) {
  const scene = document.querySelector('.scene:not(.wide)'), drawing = scene?.querySelector('.cast');
  if (!drawing) return;
  words.style.flex = '0 0 ' + (drawing.getBoundingClientRect().top - words.getBoundingClientRect().top) + 'px';
}
function landTitle(cover) {
  const title = cover.querySelector('.words strong'), hero = document.querySelector('.scene:not(.wide) .hero');
  if (!title || !hero) return;
  for (const a of hero.closest('.copy').getAnimations({subtree: true})) a.currentTime = 1e4;
  const [from, to, box] = [inkBox(title), inkBox(hero), title.getBoundingClientRect()];
  title.style.transformOrigin = (from.left - box.left) + 'px ' + (from.top - box.top) + 'px';
  cover.landing = {title, x: to.left - from.left, y: to.top - from.top,
    scale: parseFloat(getComputedStyle(hero).fontSize) / parseFloat(getComputedStyle(title).fontSize)};
}
function prepareCover() {
  const cover = document.querySelector('.pulse-cover');
  if (!cover) return;
  if (cover.classList.contains('proof-cover')) {
    if (cover.scrollHeight > cover.clientHeight + 1 || cover.scrollWidth > cover.clientWidth + 1)
      throw Error('Shorten the request or proof claims to fit the opening cover');
    return;
  }
  const words = cover.querySelector('.words');
  if (words) {
    seatDrawing(cover, words);
    const lines = [...words.children];
    const tall = () => lines.reduce((sum, el) => sum + el.offsetHeight, 24) > words.clientHeight;
    for (let size = parseFloat(getComputedStyle(lines[0]).fontSize); size > 40 && tall();) lines[0].style.fontSize = (size -= 2) + 'px';
    saveLine([lines[0]]);
  }
  for (const el of (words ?? cover).children) {
    let size = parseFloat(getComputedStyle(el).fontSize);
    while (size > 24 && (el.scrollWidth > el.clientWidth + 1 || el.offsetHeight > innerHeight * .54)) {
      el.style.fontSize = (size -= 2) + 'px';
    }
    if (!el.textContent.trim() || el.scrollWidth > el.clientWidth + 1 || el.offsetHeight > innerHeight * .54)
      throw Error('Shorten the opening title or description to fit the poster');
  }
  landTitle(cover);
}
function seekCover(sec) {
  const cover = document.querySelector('.pulse-cover');
  if (!cover || cover.classList.contains('proof-cover')) return;
  const landing = cover.landing;
  cover.style.opacity = Math.min(1, Math.max(0, ((landing ? .65 : .5) - sec) / .15));
  if (!landing) return;
  const part = Math.min(1, Math.max(0, (sec - .35) / .15)), at = part * part * (3 - 2 * part);
  landing.title.style.transform = `translate(${landing.x * at}px, ${landing.y * at}px) scale(${1 + (landing.scale - 1) * at})`;
  cover.querySelector('.words p').style.opacity = 1 - part;
}
"""

# Vision reads the decoded pixels, including text split over several lines.
_VISION = """
import Foundation
import Vision
let request = VNRecognizeTextRequest()
request.recognitionLevel = .fast
request.usesCPUOnly = true
let data = FileHandle.standardInput.readDataToEndOfFile()
do { try VNImageRequestHandler(data: data, options: [:]).perform([request]) }
catch { exit(1) }
for result in request.results ?? [] {
    if let line = result.topCandidates(1).first { print(line.string) }
}
"""


def inspect_frame(path: Path) -> dict:
    """Measure high-contrast ink and look for two distinct lines of text."""
    result = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-frames:v", "1", "-vf", "scale=720:-1",
         "-pix_fmt", "gray", "-f", "image2pipe", "-vcodec", "pgm", "-"], capture_output=True)
    if result.returncode or not result.stdout.startswith(b"P5\n"):
        return {"ok": False, "error": "cannot decode the first frame"}
    _, dims, _, pixels = result.stdout.split(b"\n", 3)
    width, height = map(int, dims.split())
    bg = Counter(pixels).most_common(1)[0][0]
    ink = pixels.translate(bytes(int(abs(i-bg) >= 64) for i in range(256)))
    fraction = sum(ink) / (width * height)
    # Portable fallback counts bands with repeated strokes, excluding solid rules.
    rows = [ink[i:i+width].count(b"\x00\x01") >= 3 for i in range(0, len(ink), width)]
    bands = len(re.findall(b"\x01{5,}", bytes(rows)))
    check = dict(ink_fraction=round(fraction, 5), text_bands=bands, method="luma")
    if fraction < .01:
        return dict(check, ok=False, error="less than 1% high-contrast ink on frame zero")
    if sys.platform == "darwin" and shutil.which("swift"):
        png = subprocess.run(["ffmpeg", "-v", "error", "-i", "-", "-f", "image2pipe", "-c:v", "png", "-"],
                             input=result.stdout, capture_output=True)
        try:
            ocr = subprocess.run(["swift", "-e", _VISION], input=png.stdout, capture_output=True, timeout=30)
            if ocr.returncode == 0:
                lines = [s for s in ocr.stdout.decode().splitlines() if any(c.isalnum() for c in s)]
                check.update(method="Vision", lines=lines)
                bands = len(lines)
        except (OSError, subprocess.TimeoutExpired):
            pass
    if bands < 2:
        return dict(check, ok=False, error="frame zero needs a visible title and description")
    return dict(check, ok=True)
