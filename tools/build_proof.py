"""Regenerates the evidence, renders every target from one source, and assembles the proof sheet."""
from __future__ import annotations

import base64
import contextlib
import html
import io
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from explainer_dsl.cli import build, main  # noqa: E402
from explainer_dsl.pages import CHROME  # noqa: E402

EXAMPLES, OUT, EVIDENCE = ROOT / "examples", ROOT / "out", ROOT / "examples/evidence"
GOOD, BAD = EXAMPLES / "beat_ships.beat", EXAMPLES / "bad_claim.beat"
KEYWORDS = "deck voice emit use let hook flow proof callout rank split code flag stamp publish"
PALETTE = ":root{--paper:#f2f0ea;--ink:#1d1d1b;--grey:#716f68;--mute:#c9c6bc;--accent:#e5431f;--flag:#ffd21f;--ok:#1f8f55}"
FONTS = ("body{margin:0;background:var(--paper);color:var(--ink);-webkit-font-smoothing:antialiased;"
         "font-family:'Neue Haas Grotesk Display Pro','Helvetica Neue',Helvetica,Arial,sans-serif}"
         "pre,.mono{font-family:'Geist Mono','SF Mono',Menlo,monospace}")


def capture(url: str, out: Path, width: int, height: int, scale: int):
    """Headless Chrome sometimes exits nonzero after writing the file, so the file is the verdict."""
    for _ in range(3):
        out.unlink(missing_ok=True)
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--force-device-scale-factor={scale}",
                        f"--window-size={width},{height}", f"--screenshot={out}", url], capture_output=True)
        if out.exists() and out.stat().st_size > 1000:
            return
    raise RuntimeError(f"Chrome did not write {out}")


def shoot(page: str, out: Path, width: int, height: int, scale: int = 2):
    source = OUT / f"{out.stem}.html"
    source.write_text(page)
    capture(source.as_uri(), out, width, height, scale)


def uri(path: Path) -> str:
    kind = "jpeg" if path.suffix == ".jpg" else "png"
    return f"data:image/{kind};base64,{base64.b64encode(path.read_bytes()).decode()}"


def diagnostics_text() -> str:
    captured = io.StringIO()
    with contextlib.redirect_stderr(captured), contextlib.redirect_stdout(io.StringIO()):
        assert main(["check", str(BAD)]) == 1
    return captured.getvalue().replace(str(BAD), "bad_claim.beat").strip()


def diagnostics_html(text: str) -> str:
    lines = []
    for line in html.escape(text).split("\n"):
        if line.startswith("error"):
            line = re.sub(r"^(error(\[E\d+\])?)", r"<b class='e'>\1</b>", line)
            line = f"<b>{line}</b>"
        elif "^" in line:
            line = re.sub(r"(\^+)(.*)$", r"<span class='e'>\1\2</span>", line)
        elif "= help:" in line or "--&gt;" in line:
            line = f"<span class='g'>{line}</span>"
        lines.append(line)
    return "\n".join(lines)


def source_html(path: Path) -> str:
    rows = []
    for number, line in enumerate(path.read_text().rstrip("\n").split("\n"), 1):
        shown = html.escape(line)
        if line.strip().startswith("//"):
            shown = f"<span class='g'>{shown}</span>"
        else:
            shown = re.sub(r"(&quot;.*?&quot;)", r"<span class='s'>\1</span>", shown)
            shown = re.sub(rf"^(\s*)({'|'.join(KEYWORDS.split())})\b", r"\1<b>\2</b>", shown)
            shown = re.sub(r"\b(file|metrics|claim|caveat|Explainer)\b", r"<span class='e'>\1</span>", shown)
        rows.append(f"<span class='n'>{number:>2}</span>{shown}")
    return "\n".join(rows)


def evidence_capture(text: str):
    page = (f"<!DOCTYPE html><meta charset='utf-8'><style>{PALETTE}{FONTS}"
            "body{padding:40px 48px}h1{font-size:34px;letter-spacing:-.02em;margin:0 0 6px;border-top:6px solid var(--ink);padding-top:14px}"
            ".sub{font-size:20px;color:var(--grey);margin-bottom:30px}pre{font-size:25px;line-height:1.5;margin:0}"
            ".e{color:var(--accent)}.g{color:var(--grey)}</style>"
            "<h1>$ beat check bad_claim.beat</h1><div class='sub'>Three mistakes. None of them reach the renderer.</div>"
            f"<pre>{diagnostics_html(text)}</pre>")
    shoot(page, EVIDENCE / "diagnostics.png", 1600, 1156, 1)


def run_tests() -> dict:
    result = subprocess.run([str(ROOT / ".venv/bin/python"), "-m", "pytest", "-v", "--color=no"], cwd=ROOT, capture_output=True, text=True)
    cases = re.findall(r"^tests/(test_\w+)\.py::(\w+) (PASSED|FAILED|ERROR|SKIPPED)", result.stdout, re.M)
    passed = [(module, name) for module, name, state in cases if state == "PASSED"]
    caught = lambda part: sum("rejects" in name and part in module for module, name in passed)
    metrics = {
        "tests": {"total": len(cases), "passed": len(passed)},
        "caught": {"budget": caught("budget") + caught("parser"), "provenance": caught("provenance"), "story": caught("narrative")},
        "bad_programs": {"caught": sum("rejects" in name for _, name in passed)},
    }
    (EVIDENCE / "metrics.json").write_text(json.dumps(metrics, indent=1) + "\n")
    return metrics


def frame(video: Path, at: float, out: Path) -> Path:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{at:.2f}", "-i", str(video), "-frames:v", "1", "-q:v", "2", str(out)], check=True)
    return out


def proof_sheet(text: str, metrics: dict, builds: dict):
    square, reel = builds["square"], builds["reel"]
    shots = []
    for index in (0, 2, 3, 4, 5, 9):
        beat = square.measured[index]
        still = frame(square.path, beat["start"] + beat["seconds"] * 0.86, OUT / f"frame_{index:02d}.jpg")
        shots.append(f"<figure><img src='{uri(still)}'><figcaption>{index + 1:02d} {beat['kind']} · t {beat['start']:.1f}s</figcaption></figure>")
    lead = reel.measured[2]
    reel_still = frame(reel.path, lead["start"] + lead["seconds"] * 0.86, OUT / "frame_reel.jpg")
    essay_png, sheet_png = OUT / "essay.png", OUT / "sheet.png"
    capture(builds["essay"].path.as_uri(), essay_png, 1280, 960, 1)
    subprocess.run(["sips", "-s", "format", "png", "-Z", "1400", str(builds["sheet"].path), "--out", str(sheet_png)], capture_output=True, check=True)
    receipt = square.receipt
    handlers = [
        ("--target square", f"{receipt['video']} · {receipt['seconds']}s · Kokoro · ok={receipt['ok']}", OUT / "frame_02.jpg"),
        ("--target reel", f"{reel.receipt['video']} · {reel.receipt['seconds']}s · ok={reel.receipt['ok']}", reel_still),
        ("--target essay", "static page · voice becomes prose · hover loupe", essay_png),
        ("--target sheet", "contact sheet · PDF · one cell per beat", sheet_png),
    ]
    cells = "".join(f"<figure class='h'><div class='crop'><img src='{uri(path)}'></div><figcaption><b class='mono'>{name}</b><br>{note}</figcaption></figure>"
                    for name, note, path in handlers)
    rules = [
        ("Text&lt;Words &lt;= 5&gt;", "A headline is a label. Six words do not compile."),
        ("Beat&lt;Sec in 2.0..2.8&gt;", "A voice line that overruns its card is rejected."),
        ("Evidence&lt;Verified&gt;", "A proof binds to a real file, hashed at compile time."),
        ("Claim&lt;Unverified&gt;", "A guess needs exactly one flag that caveats it."),
        ("Deck&lt;Open → Closed&gt;", "Cold open at t = 0, a third evidence, then a resolution."),
        ("effect Voice, Camera", "The deck says what. A handler decides how."),
    ]
    listed = "".join(f"<li><b class='mono'>{name}</b><span>{note}</span></li>" for name, note in rules)
    page = f"""<!DOCTYPE html><meta charset='utf-8'><style>{PALETTE}{FONTS}
body{{width:1600px;padding:44px 48px 40px;box-sizing:border-box}}
header{{display:grid;grid-template-columns:repeat(12,1fr);gap:24px;border-top:8px solid var(--ink);padding-top:16px;margin-bottom:26px}}
h1{{grid-column:1/8;margin:0;font-size:92px;line-height:.9;letter-spacing:-.045em}}
h1 span{{color:var(--accent)}}
.lede{{grid-column:8/13;font-size:21px;line-height:1.22;letter-spacing:-.01em;align-self:end}}
.lede small{{display:block;font-size:12px;color:var(--grey);margin-top:10px;letter-spacing:.02em}}
.band{{display:grid;grid-template-columns:repeat(12,1fr);gap:24px;border-top:1px solid var(--ink);padding:14px 0 22px}}
h2{{font-size:12px;letter-spacing:.09em;text-transform:uppercase;margin:0 0 10px;display:flex;gap:10px}}
h2 i{{font-style:normal;color:var(--accent)}}
pre{{margin:0;font-size:9.6px;line-height:1.62;white-space:pre}}
.n{{color:var(--mute);margin-right:12px}}.g{{color:var(--grey)}}.e{{color:var(--accent)}}.s{{color:#4a4842}}
.src{{grid-column:1/10;overflow:hidden}}.rules{{grid-column:10/13}}
ul{{list-style:none;margin:0;padding:0}}
li{{border-top:1px solid var(--mute);padding:7px 0 8px;font-size:12.5px;line-height:1.25;display:flex;flex-direction:column;gap:2px}}
li b{{font-size:11px;color:var(--accent)}}
.diag{{grid-column:1/7}}.diag pre{{font-size:9.9px;line-height:1.5;background:#fff;border:1px solid var(--ink);padding:14px 16px}}
.frames{{grid-column:7/13}}.grid{{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}}
figure{{margin:0}}figure img{{display:block;width:100%;border:1px solid var(--ink)}}
figcaption{{font-size:10.5px;margin-top:4px;line-height:1.3;color:var(--grey)}}figcaption b{{color:var(--ink);font-size:11px}}
.receipt{{font-size:10px;margin-top:10px;border-top:1px solid var(--mute);padding-top:8px;line-height:1.5}}
.four{{grid-column:1/13;display:grid;grid-template-columns:repeat(4,1fr);gap:24px}}
.crop{{height:300px;overflow:hidden;border:1px solid var(--ink);background:#fff}}.crop img{{border:0;width:100%;height:100%;object-fit:cover;object-position:left top}}
footer{{border-top:1px solid var(--ink);padding-top:10px;font-size:11px;color:var(--grey);display:flex;justify-content:space-between}}
</style>
<header><h1>Beat<span>.</span></h1><div class='lede'>A typed language for visual explanation. A deck with an ungrounded claim,
an overlong headline or no ending is a compile error, not a bad video.
<small>CTX-PROD-236 · prototype · {metrics['tests']['passed']} of {metrics['tests']['total']} tests pass · inspired by fframes, HyperFrames and Blood</small></div></header>
<section class='band'><div class='src'><h2><i>01</i>Source · beat_ships.beat · 24 lines</h2><pre>{source_html(GOOD)}</pre></div>
<div class='rules'><h2><i>&nbsp;</i>What the types enforce</h2><ul>{listed}</ul></div></section>
<section class='band'><div class='diag'><h2><i>02</i>Typecheck · the same deck with three mistakes</h2><pre>{diagnostics_html(text)}</pre></div>
<div class='frames'><h2><i>03</i>Compile · real frames from the rendered 1080x1080 MP4</h2><div class='grid'>{''.join(shots)}</div>
<div class='receipt mono'>ok={receipt['ok']} video={receipt['video']} seconds={receipt['seconds']} cards={receipt['cards']}<br>audio={receipt['audio']} voice={receipt['voice']} wpm={receipt['wpm']} checks={receipt['checks']}</div></div></section>
<section class='band'><div class='four'><div style='grid-column:1/5'><h2><i>04</i>One source, four handlers · only the effect handler changes</h2></div>{cells}</div></section>
<footer><span>Every frame, number and diagnostic on this sheet was produced by the prototype in ~/dev/explainer-dsl.</span><span>Dec 24, 2026</span></footer>"""
    shoot(page, ROOT / "explainer_dsl_proof.png", 1600, 1745)


def run():
    OUT.mkdir(exist_ok=True)
    EVIDENCE.mkdir(exist_ok=True)
    for name in ("diagnostics.png", "compiled.png"):
        if not (EVIDENCE / name).exists():
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=white:s=1600x1156", "-frames:v", "1",
                            str(EVIDENCE / name)], check=True)
    text = diagnostics_text()
    evidence_capture(text)
    metrics = run_tests()
    _, minimal, _ = build(EXAMPLES / "minimal.beat", "square", OUT / "minimal.mp4")
    assert minimal.ok, minimal.log
    shutil.copy(minimal.files["contact"], EVIDENCE / "compiled.png")
    builds = {}
    for target, name in (("square", "beat_ships.square.mp4"), ("reel", "beat_ships.reel.mp4"),
                         ("essay", "beat_ships.essay.html"), ("sheet", "beat_ships.sheet.pdf")):
        _, builds[target], _ = build(GOOD, target, OUT / name)
        print(f"{target}: ok={int(builds[target].ok)} {builds[target].path}")
        print(builds[target].log)
        assert builds[target].ok
    proof_sheet(text, metrics, builds)
    print(json.dumps(metrics))
    print(ROOT / "explainer_dsl_proof.png")


if __name__ == "__main__":
    run()
