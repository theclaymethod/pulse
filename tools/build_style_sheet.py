"""Compare all styles on six beats, using the video renderer's HTML and plates."""
from __future__ import annotations

import argparse
import html
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from explainer_dsl.cli import compile_file
from explainer_dsl.dataviz import CHROME_CANDIDATES, PAGE_SEEK_JS, _ChromeCDP, _card_html, _page_css
from explainer_dsl.effects import run
from explainer_dsl.plates import plate_filter
from explainer_dsl.styles import STYLES
from explainer_dsl.video import Square


def capture(deck_file: Path, work: Path, dest: Path):
    deck, _ = compile_file(deck_file, profile="v11")
    if len(deck.beats) != 6:
        raise ValueError("The comparison sheet needs a six-beat deck.")
    work.mkdir(parents=True, exist_ok=True)
    video = Square(work / "pitch.mp4", render=False)
    run(deck, video)
    cards = video.lowered()["cards"]
    chrome = next(c for c in CHROME_CANDIDATES if shutil.which(c))
    browser = _ChromeCDP(chrome, 1080, 1080)
    rows = []
    try:
        for style in STYLES:
            frames = []
            css = _page_css(1080, 1080, style)
            for i, card in enumerate(cards):
                frame = work / f"{style}-{i}.png"
                page = frame.with_suffix(".html")
                body, _ = _card_html(card, "1:1", "v11", i, len(cards), deck.beats[i].seconds, style=style)
                page.write_text(f"<!doctype html><meta charset='utf-8'><style>{css}</style>"
                                f"<body>{body}<script>{PAGE_SEEK_JS}</script></body>")
                browser.open(page)
                browser.evaluate("window.seek(1.35)")
                if card.get("plate"):
                    base = work / "plate.png"
                    browser.shot(base)
                    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", base,
                                    *plate_filter(card, "1:1", "v11", "format=rgb24"),
                                    "-frames:v", "1", "-update", "1", frame], check=True)
                else:
                    browser.shot(frame)
                frames.append(f"<img src='{frame.name}'>")
            rows.append(f"<section><h2>{style}</h2><div>{''.join(frames)}</div></section>")
        browser.call("Emulation.setDeviceMetricsOverride", {
            "width": 1080, "height": 98 + len(rows) * 209, "deviceScaleFactor": 1, "mobile": False,
        })
        sheet = work / "sheet.html"
        sheet.write_text("""<!doctype html><meta charset="utf-8"><style>
        *{box-sizing:border-box;margin:0}
        body{padding:22px 26px;background:#fff;color:#131416;font-family:'Helvetica Neue',Arial,sans-serif}
        h1{font-size:39px;line-height:50px;letter-spacing:-1.55px;margin-bottom:4px}
        h2{font-size:23px;line-height:40px;letter-spacing:-.6px}
        section{height:209px}
        div{display:flex;gap:8px}img{display:block;width:164px;height:164px}
        </style>""" + f"<h1>{html.escape(deck.title)} in {len(rows)} Beat styles</h1>" + "".join(rows) + "<script>window.ready=1</script>")
        browser.open(sheet)
        browser.evaluate("Promise.all([...document.images].map(i=>i.decode())).then(()=>true)")
        dest.parent.mkdir(parents=True, exist_ok=True)
        browser.shot(dest)
    finally:
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("deck", type=Path)
    parser.add_argument("-o", "--out", type=Path, required=True)
    args = parser.parse_args()
    capture(args.deck, Path("out/style-frames").resolve(), args.out)
