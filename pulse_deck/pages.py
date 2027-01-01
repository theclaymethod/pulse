from __future__ import annotations

import base64
import html
import json
import os
import re
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

from .dataviz import KIND_KICKERS, _delta_pill_text, render_dataviz_svg
from .demo import closing_still
from .effects import SIGNATURES, Handler, Multi, register
from .ir import EDUCATION_KINDS, MAP_KINDS, SVG_KINDS
from .motifs import motif_for
from .motifs.base import Stage
from .video import Built
from .styles import STYLES

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
STILLS = (".png", ".jpg", ".jpeg", ".webp")
MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
MARKS = {"ok": "●", "warn": "◐", "bad": "✕", "off": "·"}
draw = Multi()


PLATE_LENS = 0.4


def esc(text) -> str:
    return html.escape(str(text))


def rich(text) -> str:
    return re.sub(r"\*(.+?)\*", r"<mark>\1</mark>", esc(text))


@lru_cache(maxsize=None)
def still(path: str, at: float = 0.0) -> tuple[str, int, int]:
    """A data URI plus pixel size for a still, or for one frame of a clip."""
    source = Path(path)
    if source.suffix.lower() in STILLS:
        data, mime = source.read_bytes(), MIME[source.suffix.lower()]
    else:
        with tempfile.TemporaryDirectory() as work:
            frame = Path(work) / "frame.jpg"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(at), "-i", path, "-frames:v", "1", "-q:v", "3", str(frame)], check=True)
            data, mime = frame.read_bytes(), "image/jpeg"
        source = None
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                            "-of", "csv=p=0", path], capture_output=True, text=True, check=True)
    width, height = (int(v) for v in probe.stdout.strip().split(",")[:2])
    return f"data:{mime};base64,{base64.b64encode(data).decode()}", width, height


def media(spec: dict, moves: list, side: str = "") -> str:
    uri, width, height = still(spec["media"], float(spec.get("start", 0)))
    style = "width:100%"
    if spec.get("crop"):
        if spec.get("plate"):
            x, y, span = (part * edge for part, edge in zip(spec["crop"], (width, height, width)))
        else:
            x, y, span = spec["crop"]
        style = f"width:{width / span * 100:.2f}%;margin-left:{-x / span * 100:.2f}%;margin-top:{-y / span * 100:.2f}%"
    extras, attrs = "", ""
    for name, args in moves:
        if name == "box":
            x, y, w, h = (v * 100 for v in args["rect"])
            extras += (f"<div class='boxed' style='left:{x:.1f}%;top:{y:.1f}%;width:{w:.1f}%;height:{h:.1f}%'>"
                       f"<span class='tag'>{esc(args['label'])}</span></div>")
        if name == "loupe":
            attrs = f" data-loupe='{esc(json.dumps(args))}'"
    if not spec.get("crop") and not side:
        attrs += f" data-fit style='--ratio:{width / height:.8f}'"
    return f"<div class='media'{attrs}><div class='frame' style='{style}'><img alt='' src='{uri}'>{extras}</div></div>"


class Page(Handler):
    """Shared by every handler that answers effects with HTML instead of frames."""

    handles = frozenset(SIGNATURES)

    def __init__(self, out: Path = Path("."), style: str | None = None):
        self.style = self.style_override = style
        self.out = Path(out)

    def begin(self, deck):
        super().begin(deck)
        self.style = self.style_override or deck.style
        self.style_css = STYLES[self.style].stylesheet() if self.style else ""
        self.sections: list[dict] = []
        self.drops: list[str] = []
        self.wipe = False

    def render_target(self, aspect):
        return "reflow"

    def camera_cut(self):
        self.wipe = False

    def camera_wipe(self):
        self.wipe = True

    def render_show(self, card):
        beat = self.deck.beats[len(self.sections)]
        self.sections.append({"pulse": beat, "card": card, "moves": [], "say": "", "wipe": self.wipe})
        if card.get("plate") and card.get("loupe"):
            x, y, zoom = card["loupe"]
            self.camera_loupe(origin=[x, y], at=[x, y], zoom=zoom, size=PLATE_LENS)

    def camera_loupe(self, **args):
        self.sections[-1]["moves"].append(("loupe", args))

    def camera_pan(self, **args):
        self.sections[-1]["moves"].append(("pan", args))

    def camera_box(self, **args):
        self.sections[-1]["moves"].append(("box", args))

    def voice_speak(self, text):
        self.sections[-1]["say"] = text
        return 0.0

    def publish_drop(self, card_id):
        self.drops.append(card_id)

    def card(self, section) -> str:
        card = section["card"]
        kind = card["type"]
        if self.style and card.get("plate"):
            kind = "proof"
            card = {**card, "headline": card.get("headline") or card.get("text", "")}
        motif = motif_for(self.style)
        chosen = motif.casting(card)
        art = motif.cast(Stage(kind, card, 900, 760 if chosen.owns_content else 480, animate=False)) if chosen else ""
        words = titled(card) if art and chosen.owns_content else draw(kind, self, card, section["moves"])
        return f"<div class='card {kind}'>{words}{art}</div>"

    def chips(self, beat) -> str:
        found = [f"<span class='chip ok'>{esc(name)} sha256 {self.deck.evidence[name].sha256[:8]}</span>" for name in beat.evidence]
        found += [f"<span class='chip warn'>claim {esc(name)}, caveated</span>" for name in beat.claims]
        return "".join(found)

    def ledger(self) -> str:
        rows = "".join(
            f"<tr><td>{esc(e.name)}</td><td>{e.kind}</td><td>{esc(Path(e.path).name)}</td><td class='mono'>{e.sha256[:16]}</td></tr>"
            for e in self.deck.evidence.values())
        claims = "".join(
            f"<tr><td>{esc(name)}</td><td>claim</td><td>{esc(c['value'])}</td><td>caveated in beat {c['caveated_by'] + 1}</td></tr>"
            for name, c in self.deck.claims.items() if c["caveated_by"] is not None)
        drops = "".join(f"<tr><td>publish</td><td>drop</td><td>{esc(d)}</td><td>recorded, not sent</td></tr>" for d in self.drops)
        return f"<table class='ledger'><tr><th>Name</th><th>Kind</th><th>Source</th><th>Proof</th></tr>{rows}{claims}{drops}</table>"


@draw.when("hook", Page)
def _(page, card, moves):
    kicker = f"<div class='tag'>{esc(card['kicker'])}</div>" if card.get("kicker") else ""
    return f"{kicker}<div class='big'>{rich(card['text'])}</div>"


@draw.when("delta", Page)
def _(page, card, moves):
    chip = f"<span class='tag'>{esc(card['chip'])}</span>" if card.get("chip") else ""
    return (f"<div class='figure'><s>{esc(card['before'])}</s><span class='to'>→</span><b>{esc(card['after'])}</b>"
            f"<small>{esc(card.get('unit', ''))}</small></div><div class='sub'>{rich(card['sub'])} {chip}</div>")


@draw.when("proof", Page)
def _(page, card, moves):
    badge = f"<span class='tag'>{esc(card['badge'])}</span>" if card.get("badge") else ""
    return f"<div class='band'>{badge}<div class='mid'>{rich(card['headline'])}</div></div>{media(card, moves)}"


@draw.when("split", Page)
def _(page, card, moves):
    halves = ""
    for side in "ab":
        won = card.get("winner") == side
        tag = f"<span class='tag {'' if won else 'plain'}'>{esc(card[side]['label'])}{' ✓' if won else ''}</span>"
        halves += f"<div class='half'>{media(card[side], [])}{tag}</div>"
    return f"<div class='halves {card.get('layout', 'cols')}'>{halves}</div>"


@draw.when("rank", Page)
def _(page, card, moves):
    values = [bar["value"] for bar in card["bars"]]
    best = (min if card.get("winner") == "min" else max)(values)
    rows = "".join(
        f"<div class='bar {'won' if bar['value'] == best else ''}'><span>{esc(bar['label'])}</span>"
        f"<i style='width:{bar['value'] / max(values) * 62 if max(values) else 0:.1f}%'></i><em>{bar['value']:g}</em></div>"
        for bar in card["bars"])
    return f"<div class='mid'>{rich(card['title'])}</div><div class='bars'>{rows}</div>"


def titled(card) -> str:
    return f"<div class='tag plain'>{esc(card['title'])}</div>" if card.get("title") else ""


@draw.when("flow", Page)
def _(page, card, moves):
    nodes = "<span class='to'>→</span>".join(f"<span class='node'>{rich(node)}</span>" for node in card["nodes"])
    return f"{titled(card)}<div class='flowrow'>{nodes}</div>"


@draw.when("timeline", Page)
def _(page, card, moves):
    steps = "".join(f"<span class='node {'now' if i == card['active'] else ''}'>{esc(step)}</span>"
                    for i, step in enumerate(card["steps"], 1))
    return f"{titled(card)}<div class='steps'>{steps}</div>"


@draw.when("code", Page)
def _(page, card, moves):
    lines = "".join(f"<div class='{'hot' if i == card.get('highlight') else ''}'>{esc(line)}</div>"
                    for i, line in enumerate(card["lines"], 1))
    return f"{titled(card)}<pre>{lines}</pre>"


@draw.when("callout", Page)
def _(page, card, moves):
    stat = f"<div class='stat'>{esc(card['stat'])}</div>" if card.get("stat") else ""
    source = f"<div class='sub'>{esc(card['source'])}</div>" if card.get("source") else ""
    return f"{stat}<div class='mid'>{rich(card['text'])}</div>{source}"


@draw.when("matrix", Page)
def _(page, card, moves):
    head = "".join(f"<th>{esc(col)}</th>" for col in card["cols"])
    rows = "".join(
        f"<tr><td>{esc(row['label'])}</td>{''.join(f'<td class={cell}>{MARKS[cell]}</td>' for cell in row['cells'])}</tr>"
        for row in card["rows"])
    return f"{titled(card)}<table class='grid'><tr><th></th>{head}</tr>{rows}</table>"


@draw.when("flag", Page)
def _(page, card, moves):
    label = f"<div class='tag ink'>{esc(card['label'])}</div>" if card.get("label") else ""
    choices = "".join(f"<span class='tag {'ink' if choice == card.get('chosen') else 'plain'}'>{esc(choice)}</span>"
                      for choice in card.get("choices", []))
    return f"{label}<div class='mid'>{rich(card['text'])}</div><div class='row'>{choices}</div>"


@draw.when("stamp", Page)
def _(page, card, moves):
    items = "".join(f"<div class='item'><span>{esc(item['text'])}</span><span class='tag {'ok' if item.get('state') == 'LIVE' else 'ink'}'>"
                    f"{esc(item.get('value', item.get('state', 'DONE')))}</span></div>" for item in card["items"])
    return f"{titled(card)}<div class='items'>{items}</div>"


@draw.when("demo_stage", Page)
def _(page, card, moves):
    """A page cannot play the shot, so it shows the state the beat ends on and boxes what it points at."""
    beats = page.deck.beats
    index = next(i for i, beat in enumerate(beats) if beat.card is card or beat.card == card)
    image, box, name = closing_still([beat.card for beat in beats], [beat.seconds for beat in beats], index)
    title = f"<div class='band'><div class='mid'>{rich(card['title'])}</div></div>" if card.get("title") else ""
    return title + media({"media": str(image)}, [("box", {"rect": box, "label": name})] if box else [])


def _draw_dataviz(page, card, moves):
    kind = card["type"]
    if kind in EDUCATION_KINDS:
        return f'<div class="dvsvg">{render_dataviz_svg(card, 820, 780, style=page.style)}</div>'
    kicker = "" if page.style or kind in MAP_KINDS else f"<span class='tag ink'>{KIND_KICKERS[kind]}</span>"
    delta = f"<span class='tag'>{esc(_delta_pill_text(card['delta']))}</span>" if card.get("delta") else ""
    src = f"<div class='sub'>{esc(card['source'])}</div>" if card.get("source") else ""
    if kind in MAP_KINDS and card.get("callout"):
        src = f"<div class='sub'>{rich(card['callout'])}</div>" + src
    svg = render_dataviz_svg(card, width=820, height=500, animate=False, style=page.style)
    return f"<div class='dvhead'>{kicker}{delta}</div><div class='mid'>{rich(card.get('title', ''))}</div><div class='dvsvg'>{svg}</div>{src}"


for _dv_kind in SVG_KINDS:
    draw.when(_dv_kind, Page)(_draw_dataviz)


CSS = """
:root{--paper:#f2f0ea;--ink:#1d1d1b;--grey:#716f68;--mute:#c9c6bc;--accent:#e5431f;--flag:#ffd21f;--ok:#1f8f55}
*{box-sizing:border-box;margin:0}
body{background:var(--paper);color:var(--ink);font-family:'Neue Haas Grotesk Display Pro','Helvetica Neue',Helvetica,Arial,sans-serif;-webkit-font-smoothing:antialiased}
.mono,:where(.card.code) pre{font-family:'Geist Mono',Menlo,monospace}
mark{background:none;color:var(--accent)}
.card{container-type:inline-size;position:relative;overflow:hidden;background:#fff;border:1px solid var(--ink);display:flex;flex-direction:column;justify-content:center;gap:3cqw;padding:6cqw;aspect-ratio:var(--card-aspect,1/1)}
.card .big{font-size:11cqw;font-weight:700;line-height:.98;letter-spacing:-.03em}
.card .mid{font-size:7.4cqw;font-weight:700;line-height:1.02;letter-spacing:-.02em}
.card .sub{font-size:4.2cqw;color:var(--grey);display:flex;gap:2cqw;align-items:center}
:where(.card) .tag{display:inline-block;align-self:flex-start;background:var(--accent);color:#fff;font-size:3.2cqw;font-weight:700;letter-spacing:.06em;text-transform:uppercase;padding:.9cqw 1.8cqw}
:where(.card) .tag.plain{background:none;color:var(--ink);border:1px solid var(--ink)}
:where(.card) .tag.ink{background:var(--ink)}
:where(.card) .tag.ok{background:var(--ok)}
:where(.card.delta) .figure{font-size:20cqw;font-weight:700;letter-spacing:-.04em;line-height:1;display:flex;align-items:baseline;gap:2.5cqw;flex-wrap:wrap}
:where(.card.delta) .figure s{color:var(--mute);font-size:.55em;text-decoration-thickness:.06em}
:where(.card.delta) .figure small{font-size:.3em;color:var(--grey);letter-spacing:0}
:where(.card:is(.delta,.flow)) .to{color:var(--accent);font-weight:700}
:where(.card.callout) .stat{font-size:26cqw;font-weight:700;letter-spacing:-.05em;line-height:.9;color:var(--accent)}
.card.proof .media[data-fit]{container-type:size;display:grid;place-items:center;grid-template-columns:100%;grid-template-rows:100%}
.card.proof .media[data-fit] .frame{max-width:calc(100cqh * var(--ratio));outline:1px solid #93887866}
.card.proof,.card.split,.card.demo_stage{padding:0;gap:0;justify-content:flex-start}
:where(.card:is(.proof,.demo_stage)) .band{padding:4cqw 5cqw;display:flex;flex-direction:column;gap:2cqw;border-bottom:1px solid var(--ink)}
:where(.card:is(.proof,.split,.demo_stage)) .media{position:relative;overflow:hidden;flex:1;min-height:0;background:var(--mute);cursor:crosshair}
:where(.card:is(.proof,.split,.demo_stage)) .media .frame{position:relative;display:block}
:where(.card:is(.proof,.split,.demo_stage)) .media img{display:block;width:100%;height:auto;max-width:none}
:where(.card:is(.proof,.split,.demo_stage)) .boxed{position:absolute;border:.8cqw solid var(--accent)}
:where(.card:is(.proof,.split,.demo_stage)) .boxed .tag{position:absolute;left:-.8cqw;bottom:100%}
:where(.card:is(.proof,.split,.demo_stage)) .lens{position:absolute;border:.8cqw solid var(--accent);border-radius:50%;background-repeat:no-repeat;box-shadow:0 0 0 .4cqw #fff;pointer-events:none;transform:translate(-50%,-50%)}
:where(.card:is(.proof,.split,.demo_stage)) .ring{position:absolute;border:.6cqw solid var(--accent);border-radius:50%;pointer-events:none;transform:translate(-50%,-50%)}
:where(.card.split) .halves{display:flex;flex:1;min-height:0}
:where(.card.split) .halves.rows{flex-direction:column}
:where(.card.split) .half{position:relative;flex:1;min-width:0;min-height:0;display:flex;border-right:1px solid var(--ink)}
:where(.card.split) .half .tag{position:absolute;left:3cqw;top:3cqw;background:var(--accent);color:#fff;border:0}
:where(.card.split) .half .tag.plain{background:#fff;color:var(--ink);border:1px solid var(--ink)}
:where(.card.rank) .bars{display:flex;flex-direction:column;gap:2.4cqw}
:where(.card.rank) .bar{display:flex;align-items:center;gap:2cqw;font-size:4.2cqw}
:where(.card.rank) .bar span{width:30%;font-weight:700}
:where(.card.rank) .bar i{display:block;height:6cqw;background:var(--mute)}
:where(.card.rank) .bar.won i{background:var(--accent)}
:where(.card.rank) .bar em{font-style:normal;font-weight:700}
:where(.card.flow) .flowrow,:where(.card.timeline) .steps,:where(.card.flag) .row{display:flex;flex-wrap:wrap;gap:2cqw;align-items:center;font-size:5cqw}
:where(.card:is(.flow,.timeline)) .node{border:1px solid var(--ink);padding:1.6cqw 2.4cqw;font-weight:700}
:where(.card:is(.flow,.timeline)) .node.now{background:var(--accent);color:#fff;border-color:var(--accent)}
:where(.card.code) pre{font-size:3.7cqw;line-height:1.7;background:var(--ink);color:var(--paper);padding:4cqw;white-space:pre-wrap}
:where(.card.code) pre .hot{color:var(--flag)}
:where(.card.matrix) .grid{border-collapse:collapse;font-size:4.4cqw;width:100%}
:where(.card.matrix) .grid th,:where(.card.matrix) .grid td{border-bottom:1px solid var(--mute);padding:1.6cqw 1cqw;text-align:left}
:where(.card.matrix) .grid .ok{color:var(--ok)}:where(.card.matrix) .grid .warn{color:#b98a00}:where(.card.matrix) .grid .bad{color:var(--accent)}:where(.card.matrix) .grid .off{color:var(--mute)}
.card.flag{background:var(--flag)}
:where(.card) .dvhead{display:flex;justify-content:space-between;align-items:center;gap:2cqw}
:where(.card) .dvsvg{flex:1;min-height:0;display:flex;align-items:center;justify-content:center}
:where(.card) .dvsvg svg{width:100%;height:100%;display:block}
:where(.card.stamp) .items{display:flex;flex-direction:column;gap:2cqw}
:where(.card.stamp) .item{display:flex;justify-content:space-between;align-items:center;font-size:6cqw;font-weight:700;border-bottom:1px solid var(--ink);padding-bottom:1.4cqw}
.chip{font:500 11px/1 'Geist Mono',Menlo,monospace;border:1px solid var(--ink);padding:5px 7px;display:inline-block;margin:0 6px 6px 0}
.chip.ok{border-color:var(--ok);color:var(--ok)}.chip.warn{border-color:#b98a00;color:#8a6700}
.ledger{border-collapse:collapse;width:100%;font-size:13px}
.ledger th,.ledger td{text-align:left;padding:8px 10px 8px 0;border-top:1px solid var(--mute)}
.ledger th{font-weight:700;border-top:2px solid var(--ink)}
"""

ESSAY_CSS = """
main{max-width:1120px;margin:0 auto;padding:72px 40px 120px}
header{display:grid;grid-template-columns:repeat(12,1fr);gap:24px;border-top:6px solid var(--ink);padding-top:20px;margin-bottom:72px}
header h1{grid-column:1/9;font-size:76px;line-height:.94;letter-spacing:-.035em}
header dl{grid-column:9/13;font-size:13px;display:grid;grid-template-columns:auto 1fr;gap:6px 14px;align-content:start}
header dt{color:var(--grey)}
section{display:grid;grid-template-columns:repeat(12,1fr);gap:24px;padding:28px 0;border-top:1px solid var(--ink);scroll-margin-top:24px}
section.wipe{border-top:6px solid var(--ink);margin-top:36px}
section.here .n{color:var(--accent)}
.rail{grid-column:1/3;font-size:13px;line-height:1.5}
.rail .n{font-size:44px;font-weight:700;letter-spacing:-.03em;line-height:1}
.rail .mono{color:var(--grey);font-size:11px}
.stage{grid-column:3/8;--card-aspect:4/3}
.prose{grid-column:8/13}
.prose p{font-size:27px;line-height:1.2;letter-spacing:-.012em;margin-bottom:16px}
h2{font-size:13px;letter-spacing:.08em;text-transform:uppercase;margin:72px 0 12px}
.hint{font-size:12px;color:var(--grey);margin-top:8px}
"""

ESSAY_JS = """
document.querySelectorAll('.media[data-loupe]').forEach(box => {
  const spec = JSON.parse(box.dataset.loupe), img = box.querySelector('img');
  const lens = document.createElement('div'), ring = document.createElement('div');
  lens.className = 'lens'; ring.className = 'ring'; box.append(ring, lens);
  const place = (ox, oy) => {
    const br = box.getBoundingClientRect(), ir = img.getBoundingClientRect();
    const iw = ir.width || box.clientWidth, ih = ir.height || box.clientHeight;
    const dx = ir.left - br.left, dy = ir.top - br.top;
    const size = spec.size * box.clientWidth, small = size / spec.zoom;
    const fx = dx + ox * iw, fy = dy + oy * ih;
    const ax = Math.max(size / 2, Math.min(box.clientWidth - size / 2, dx + spec.at[0] * iw));
    const ay = Math.max(size / 2, Math.min(box.clientHeight - size / 2, dy + spec.at[1] * ih));
    Object.assign(ring.style, {left: fx + 'px', top: fy + 'px', width: small + 'px', height: small + 'px'});
    Object.assign(lens.style, {left: ax + 'px', top: ay + 'px', width: size + 'px', height: size + 'px',
      backgroundImage: `url(${img.src})`, backgroundSize: `${iw * spec.zoom}px ${ih * spec.zoom}px`,
      backgroundPosition: `${-(ox * iw * spec.zoom - size / 2)}px ${-(oy * ih * spec.zoom - size / 2)}px`});
  };
  const rest = () => place(spec.origin[0], spec.origin[1]);
  img.complete ? rest() : img.addEventListener('load', rest);
  addEventListener('resize', rest);
  box.addEventListener('mousemove', e => {
    const ir = img.getBoundingClientRect();
    if (!ir.width || !ir.height) return;
    place((e.clientX - ir.left) / ir.width, (e.clientY - ir.top) / ir.height);
  });
  box.addEventListener('mouseleave', rest);
});
const beats = [...document.querySelectorAll('section')];
let here = 0;
const go = n => { here = Math.max(0, Math.min(beats.length - 1, n)); beats[here].scrollIntoView({behavior: 'smooth', block: 'center'}); };
addEventListener('keydown', e => { if (['ArrowDown', 'j'].includes(e.key)) { e.preventDefault(); go(here + 1); } if (['ArrowUp', 'k'].includes(e.key)) { e.preventDefault(); go(here - 1); } });
const watch = new IntersectionObserver(seen => seen.forEach(s => {
  if (!s.isIntersecting) return;
  beats.forEach(b => b.classList.remove('here')); s.target.classList.add('here'); here = beats.indexOf(s.target);
}), {rootMargin: '-45% 0px -45% 0px'});
beats.forEach(b => watch.observe(b));
"""


@register
class Essay(Page):
    """Voice becomes prose, the camera becomes a hover loupe, a wipe becomes a chapter rule."""

    name, summary = "essay", "static interactive web essay"

    def finish(self) -> Built:
        deck = self.deck
        body = ""
        for section in self.sections:
            beat = section["pulse"]
            hint = "<div class='hint'>Move over the capture to steer the loupe.</div>" if any(m[0] == "loupe" for m in section["moves"]) else ""
            body += (
                f"<section class='{'wipe' if section['wipe'] else ''}'><div class='rail'><div class='n'>{beat.index + 1:02d}</div>"
                f"<div>{beat.kind}</div><div class='mono'>t {beat.start:.1f}s<br>{beat.id}</div></div>"
                f"<div class='stage'>{self.card(section)}{hint}</div>"
                f"<div class='prose'><p>{esc(section['say'])}</p>{self.chips(beat)}</div></section>")
        meta = {"Deck": deck.hash, "Beats": len(deck.beats), "Evidence": f"{deck.evidence_share:.0%} of beats",
                "Spoken": f"{deck.seconds:.1f}s at {deck.wpm} wpm", "Keys": "J and K step through beats"}
        facts = "".join(f"<dt>{key}</dt><dd>{esc(value)}</dd>" for key, value in meta.items())
        page = (f"<!DOCTYPE html><html lang='en'><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
                f"<title>{esc(deck.title)}</title><style>{CSS}{ESSAY_CSS}{self.style_css}</style><main><header><h1>{esc(deck.title)}</h1><dl>{facts}</dl></header>"
                f"{body}<h2>Evidence ledger</h2>{self.ledger()}</main><script>{ESSAY_JS}</script></html>")
        self.out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".pulse-page-", dir=self.out.parent.resolve()) as tmp:
            staged_html = Path(tmp) / self.out.name
            staged_html.write_text(page)
            os.replace(staged_html, self.out)
        return Built(self.name, self.out, True, files={"html": self.out})


SHEET_CSS = """
@page{size:A4 landscape;margin:12mm}
body{-webkit-print-color-adjust:exact;print-color-adjust:exact}
h1{font-size:30px;letter-spacing:-.03em;border-top:5px solid var(--ink);padding-top:10px}
.meta{font-size:11px;color:var(--grey);margin:6px 0 16px}
.cells{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}
.cell{break-inside:avoid}
.cell .head{display:flex;justify-content:space-between;font-size:10px;font-weight:700;margin-bottom:4px}
.cell p{font-size:10.5px;line-height:1.3;margin-top:5px}
.cell .chip{font-size:8px;padding:3px 4px;margin:4px 4px 0 0}
h2{font-size:10px;letter-spacing:.08em;text-transform:uppercase;margin:18px 0 6px;break-before:avoid}
.ledger{font-size:10px}
"""


@register
class Sheet(Page):
    """One page, every beat a cell. Chrome prints it to PDF."""

    name, summary = "sheet", "contact-sheet PDF"

    def finish(self) -> Built:
        deck = self.deck
        cells = "".join(
            f"<div class='cell'><div class='head'><span>{s['pulse'].index + 1:02d} {s['pulse'].kind}</span>"
            f"<span>t {s['pulse'].start:.1f}s</span></div>{self.card(s)}<p>{esc(s['say'])}</p>{self.chips(s['pulse'])}</div>"
            for s in self.sections)
        page = (f"<!DOCTYPE html><html lang='en'><meta charset='utf-8'><title>{esc(deck.title)}</title><style>{CSS}{SHEET_CSS}{self.style_css}</style>"
                f"<h1>{esc(deck.title)}</h1><div class='meta'>deck {deck.hash} · {len(deck.beats)} beats · {deck.seconds:.1f}s · "
                f"{deck.evidence_share:.0%} evidence</div><div class='cells'>{cells}</div><h2>Evidence ledger</h2>{self.ledger()}</html>")
        self.out.parent.mkdir(parents=True, exist_ok=True)
        source = self.out.with_suffix(".html")
        with tempfile.TemporaryDirectory(prefix=".pulse-sheet-", dir=self.out.parent.resolve()) as tmp:
            staging = Path(tmp)
            staged_html = staging / source.name
            staged_pdf = staging / self.out.name
            staged_html.write_text(page)
            if not Path(CHROME).exists():
                os.replace(staged_html, source)
                return Built(self.name, source, False, files={"html": source}, log="Google Chrome is needed to print the PDF")
            result = subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                                     f"--print-to-pdf={staged_pdf.resolve()}", staged_html.resolve().as_uri()], capture_output=True, text=True)
            ok = staged_pdf.exists() and staged_pdf.read_bytes().startswith(b"%PDF")
            if ok:
                os.replace(staged_html, source)
                os.replace(staged_pdf, self.out)
        return Built(self.name, self.out, ok, files={"pdf": self.out, "html": source}, log="" if ok else result.stderr.strip()[-400:])


@draw.when("proof", Sheet)
def _(page, card, moves):
    """Print has no hover, so the loupe target becomes a boxed region."""
    fixed = []
    for name, args in moves:
        if name == "loupe":
            half = args["size"] / args["zoom"] / 2
            x, y = args["origin"]
            fixed.append(("box", {"rect": [x - half, y - half, half * 2, half * 2], "label": "Detail"}))
        elif name == "box":
            fixed.append((name, args))
    badge = f"<span class='tag'>{esc(card['badge'])}</span>" if card.get("badge") else ""
    return f"<div class='band'>{badge}<div class='mid'>{rich(card['headline'])}</div></div>{media(card, fixed)}"
