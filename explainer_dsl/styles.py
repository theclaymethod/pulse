"""Beat style packs. Keep layout profiles, media geometry and timing independent."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Mapping


@dataclass(frozen=True)
class Style:
    colors: Mapping[str, str]
    font: str
    css: str

    def stylesheet(self) -> str:
        tokens = "".join(f"--{key}:{value};" for key, value in self.colors.items())
        return f":root{{{tokens}--face:{self.font};}}" + COMMON + self.css


def _colors(*, paper, ink, surface, grey, rule, signal, text, flag, ok, accent=None, warn=None, bar=None, **pigments):
    # Signal is the original pigment. Data marks need 3:1 and small type needs
    # 4.5:1, so neither has to borrow the other one's color.
    return MappingProxyType(dict(
        paper=paper, ink=ink, surface=surface, grey=grey, rule=rule, mute=rule, bar=bar or grey,
        signal=signal, accent=accent or signal, accent_dark=text, flag=flag,
        ok=ok, warn=warn or text, **pigments,
    ))


COMMON = """
body{font-family:var(--face)}
.card{background:var(--surface);border-color:var(--rule)}
.card:where(.rank) .bar:not(.won) i{background:var(--bar)}
.hero,h1,.big,.mid{text-wrap:balance;overflow-wrap:anywhere}
:where(.stage:is(.beat-delta,.beat-callout)) .bigstat,:where(.card.callout) .stat,.hl,mark,:where(.card:is(.delta,.flow)) .to,.idx,:where(.card.matrix) .grid .bad,section.here .n{color:var(--accent_dark)}
:where(.card.delta) .figure s,:where(.card.matrix) .grid .off,:where(.card.matrix) .grid .warn,.chip.warn{color:var(--grey)}
:where(.card) .tag,:where(.card.split) .half .tag,:where(.card:is(.flow,.timeline)) .node.now,.dpill,:where(.stage.beat-stamp) .sstate.live{background:var(--accent_dark);color:var(--paper)}
:where(.card) .tag.plain,:where(.card.split) .half .tag.plain{color:var(--ink);background:var(--paper)}
:where(.card) .tag.ink,:where(.card) .tag.ok{color:var(--paper);background:var(--ink)}
.flagbg .hl,.card.flag mark{background:none;color:inherit;padding:0}
.ink .hl{color:inherit}
:where(.stage.beat-flag) .choices{flex-wrap:wrap}
:where(.stage.beat-flag) .choice{text-transform:none;letter-spacing:-.02em}
.prog,.prog.light{background:var(--rule)}
.prog i{background:var(--accent)}
.toprule,.topband{border-color:var(--ink)}
.stage{isolation:isolate}
:where(.stage.has-plate) .plate{outline:1px solid var(--rule);box-shadow:0 8px 24px #14141320}
:where(.stage.beat-delta) .delta-before{color:var(--grey)}
:where(.stage.beat-delta) .delta-arrow{color:var(--accent)}
:where(.stage.beat-stamp) .srow{border-color:color-mix(in srgb,currentColor 35%,transparent)}
.hookwrap{min-height:0}
"""

SANS = "'Helvetica Neue',Helvetica,Arial,sans-serif"

def _illustration(name):
    """Page type and layout for a style that also registers a motif in `motifs/`."""
    return """
/* Freeze before the first paint. Beat samples the timeline with window.seek. */
.stage *{animation-play-state:paused!important}
.stage .mask-clip{overflow:visible;min-width:0}
.stage .headrow .mask-clip{flex:1}
.stage .headrow h1{overflow-wrap:normal}
.stage .hero,.stage h1,.card .mid,.card .big{line-height:1.12;word-spacing:normal}
.stage .srow{gap:20px}
.stage .sname{color:var(--ink);overflow-wrap:anywhere}
.stage .sstate,.card.stamp .item .tag{background:none;padding:0;color:var(--grey);letter-spacing:0}
.stage .sstate.live,.card.stamp .item .tag.ok{color:var(--ok);background:none}
.stage .src{font-size:25px}
.stage .meta:empty{display:none}
.stage .choices{gap:24px}
.stage .choice{font-size:38px}
.stage .prog{height:5px;margin-top:20px}
.stage .toprule{height:0;margin:0}
.stage .topband{border:0;padding-top:0}
.stage .hookwrap{gap:28px}
.scene .src,.scene .delta-foot{margin-left:0;justify-content:flex-start}
.stage .headrow h1{font-size:82px!important}
.stage .scene :is(.hero,h1,.bigstat){overflow-wrap:normal}
.card:has(>.cast){justify-content:flex-start}
.card>.cast{flex:1;min-height:0;width:100%;height:auto}
.stage .delta-before{text-decoration:none}
.stage .delta-row{gap:32px}
.stage .delta-arrow{line-height:1}
.stage .delta-arrow svg{display:block}
.stage .bigstat{line-height:1.1;overflow-wrap:anywhere}
.stage .card:not(.proof,.split){border:0;background:transparent;box-shadow:none}
.card:is(.flow,.timeline,.stamp,.code)>.tag.plain{font:600 6cqw/1.16 var(--face);
 text-transform:none;letter-spacing:0;background:none;padding:0;border:0}
.card .bar em{font-style:normal}
body .beat-cover,.stage.type-poster :is(.hero,.anim-num,.choice),
.stage.type-poster .hero .hl,.stage.type-poster .choice.on{font-family:var(--face)}
.stage.type-poster:is(.paper,.flagbg){--highlight:var(--accent_dark)}
.stage.type-poster .hero .hl,.stage.type-poster .choice.on{color:var(--highlight)}
.stage.ink .bigstat,.stage.ink .src{color:var(--paper)}
.stage.accent .bigstat{color:inherit}
.stage.ink .prog i{background:var(--paper)}
""" + Path(__file__).with_name(name + ".css").read_text()


STYLES = {
    "real_engineering": Style(
        _colors(paper="#18222D", ink="#F4EBD9", surface="#233444", grey="#C2CFD4", rule="#687D88",
                signal="#FFBD65", text="#FFBD65", flag="#203547", ok="#9AD4B7"),
        "'Avenir Next Condensed','DIN Condensed','Arial Narrow'," + SANS,
        Path(__file__).with_name("real_engineering.css").read_text()),
    "swiss": Style(
        _colors(paper="#F5F1E8", ink="#141413", surface="#FBF8F1", grey="#534F48",
                rule="#DCD7CB", signal="#D9381E", text="#BD2E18", flag="#E9E2D4", ok="#375944"),
        SANS,
        """
.toprule{height:10px}
.toprule:after{content:"";display:block;width:25%;height:100%;background:var(--signal)}
.hero,:where(.stage:is(.beat-delta,.beat-callout)) .bigstat,.hl{letter-spacing:-.055em}
.hero .hl,h1 .hl,:where(.stage:is(.beat-delta,.beat-callout)) .bigstat{color:var(--signal)}
.hookwrap{justify-content:flex-end;padding-bottom:6%}
:where(.stage.beat-flag) .choice{border-width:3px}
.prog{height:9px}
.card{border-top:4px solid var(--ink)}
"""),
    "obsidian": Style(
        _colors(paper="#111214", ink="#F3EFE6", surface="#1B1D22", grey="#C3C1BA",
                rule="#383A41", signal="#D98A1E", text="#EAAA50", flag="#25272C", ok="#A5C499"),
        "'Avenir Next'," + SANS,
        """
.stage:is(.paper,.flagbg):before{content:"";position:absolute;inset:var(--panel);z-index:-1;
 background:linear-gradient(145deg,#24262c,var(--surface) 42%);border:1px solid #ffffff21;
 border-radius:28px;box-shadow:inset 0 1px #ffffff12,0 14px 28px #0005}
.toprule{height:2px;background:var(--rule)}
.toprule:after,:where(.stage.beat-stamp) .sstate.live:before{content:"";display:inline-block;width:18px;height:18px;
 border-radius:50%;background:#D9381E}
.toprule:after{float:right;transform:translateY(-8px)}
:where(.stage.beat-stamp) .sstate.live:before{margin-right:12px}
.topband{border-top:2px solid var(--signal)}
.hookwrap{padding:0 4%}
.hero,:where(.stage:is(.beat-delta,.beat-callout)) .bigstat{font-weight:600;letter-spacing:-.055em}
.hero .hl,:where(.stage:is(.beat-delta,.beat-callout)) .bigstat{color:var(--signal)}
:where(.stage.beat-flag) .choice{border:2px solid var(--grey);border-radius:10px}
:where(.stage.beat-flag) .choice.on{background:var(--signal);color:var(--paper);border-color:var(--signal)}
.prog{height:5px;border-radius:5px}
:where(.stage.has-plate) .plate,.card{box-shadow:0 15px 32px #0006}
"""),
    "hinoki": Style(
        _colors(paper="#EFE6D8", ink="#261C15", surface="#F7F1E7", grey="#604837",
                rule="#DFCBB1", signal="#C84B28", text="#96381F", flag="#DFCBB1", ok="#495838"),
        "Baskerville,Georgia,serif",
        """
.toprule{height:2px;background:currentColor}
.topband{border-width:2px}
.hookwrap{text-align:center;align-items:center;padding-inline:7%;gap:46px}
.hero,h1,:where(.stage:is(.beat-delta,.beat-callout)) .bigstat,.card .big,.card .mid{font-weight:400;line-height:1.07;letter-spacing:-.025em}
.hl,mark{font-style:italic}
.paper .hero .hl,:where(.stage:is(.beat-delta,.beat-callout)) .bigstat{color:var(--signal)}
:where(.stage.beat-flag) .choice{font-family:inherit;font-weight:400;font-size:42px;border-width:0 0 2px}
:where(.stage.beat-flag) .choice.on{background:transparent;color:var(--ink);border-bottom:6px solid var(--signal)}
.prog{height:3px}
:where(.stage.has-plate) .plate{outline:12px solid var(--rule);box-shadow:none}
.card{border-width:0 0 4px}
"""),
    "braun": Style(
        _colors(paper="#EAEAE6", ink="#242422", surface="#F3F3EF", grey="#4E524B",
                rule="#D2D3CD", signal="#E85D1A", accent="#BB4411", text="#A5370A",
                flag="#DADCD5", ok="#5A6B53"),
        SANS,
        """
.toprule{height:24px;background:
 repeating-linear-gradient(90deg,currentColor 0 3px,transparent 3px 10%) top/100% 100%,
 repeating-linear-gradient(90deg,currentColor 0 2px,transparent 2px 2%) top/100% 40% no-repeat}
.topband{border-width:3px}
.hero,:where(.stage:is(.beat-delta,.beat-callout)) .bigstat,.card .big{font-weight:500;letter-spacing:-.045em}
.hookwrap{justify-content:flex-start;padding-top:9%}
.hero .hl{color:inherit;text-decoration:underline 9px var(--signal);text-underline-offset:10px}
.prog{height:18px;background:var(--ink);border-radius:4px}
.prog i{background:var(--signal)}
:where(.stage.beat-flag) .choice{border:2px solid var(--rule);background:var(--surface);box-shadow:0 4px 0 #24242244;border-radius:6px}
:where(.stage.beat-flag) .choice.on{background:var(--ok);color:#fff}
:where(.stage.has-plate) .plate,.card{outline:4px solid var(--ink);box-shadow:inset 0 3px 5px #24242222}
"""),
    "glass": Style(
        _colors(paper="#E6DFD6", ink="#272524", surface="#F7F5F0", grey="#55504B",
                rule="#D0C9C1", signal="#624A40", text="#5A4338", flag="#DCD4C8", ok="#3F574D"),
        "-apple-system,BlinkMacSystemFont," + SANS,
        """
.stage:is(.paper,.flagbg){background:
 linear-gradient(116deg,transparent 60%,#fff9 60.2%,transparent 85%),
 linear-gradient(32deg,#ada294 8%,#ede8df 42%,#c6b9aa 42.2%,#faf7f2 94%)}
.stage:is(.paper,.flagbg):before,.card{background:linear-gradient(135deg,#ffffffe0,#fffaf3a8);
 border:1px solid #ffffffed;border-radius:32px;backdrop-filter:blur(34px);
 box-shadow:inset 0 1px 2px white,0 25px 48px #49382630,0 3px 6px #49382612}
.stage:is(.paper,.flagbg):before{content:"";position:absolute;inset:var(--panel);z-index:-1}
.toprule{height:1px;background:#fff}
.topband{border-top:1px solid white}
.hookwrap{padding:0 5%}
.hero,h1,:where(.stage:is(.beat-delta,.beat-callout)) .bigstat,.card .big{font-weight:500;letter-spacing:-.045em;line-height:1.02}
.hero .hl,mark{font-weight:750}
:where(.stage.beat-flag) .choice,:where(.stage.has-plate) .plate{border:1px solid #fff;outline:none;background:#ffffff80;box-shadow:0 8px 24px #59473322}
:where(.stage.beat-flag) .choice{border-radius:16px}
:where(.stage.beat-flag) .choice.on{background:var(--ink)}
.prog{height:4px;border-radius:4px}
"""),
    "riso": Style(
        _colors(paper="#F4EFE4", ink="#1D3B8B", surface="#FBF7EE", grey="#344875",
                rule="#D8D5D3", signal="#E84A3C", text="#AD2F27", flag="#F6DAD0", ok="#1D3B8B"),
        "'Arial Black','Helvetica Neue',sans-serif",
        """
.stage:is(.paper,.flagbg),.card{background-image:radial-gradient(#1D3B8B14 1.4px,transparent 1.6px);
 background-size:7px 7px}
.toprule,.topband{border-color:currentColor;box-shadow:0 5px var(--signal)}
.toprule{height:12px}
.topband{box-shadow:none;border-width:10px}
.hero,:where(.stage:is(.beat-delta,.beat-callout)) .bigstat,.card .big{letter-spacing:-.055em;line-height:1.01;font-weight:900}
.paper .hero .hl,:where(.stage:is(.beat-delta,.beat-callout)) .bigstat{color:var(--signal);text-shadow:-4px 3px var(--ink)}
:where(.stage.beat-flag) .choice,:where(.stage.has-plate) .plate,.card{box-shadow:7px 7px var(--signal)}
:where(.stage.beat-flag) .choice{border-width:4px}
.prog{height:12px}
"""),
    "xkcd": Style(
        _colors(paper="#FAF7F0", ink="#1F1F1B", surface="#FFFCF6", grey="#494842",
                rule="#C5C7C0", signal="#C93B2B", text="#BE3323", flag="#FAF7F0",
                ok="#275DAD", blue="#275DAD", wash="#FFE5A0", warn="#C93B2B"),
        "Noteworthy,'Chalkboard SE','Bradley Hand','Comic Sans MS',cursive",
        _illustration("xkcd")),
    "3b1b": Style(
        _colors(paper="#0E1117", ink="#F4F6FA", surface="#141923", grey="#B9C5D9",
                rule="#364358", signal="#58C4DD", text="#58C4DD", flag="#0E1117",
                ok="#83C167", gold="#F0C654", violet="#C78DFF", warn="#FC6255", wash="#39311D"),
        "'STIX Two Text','Cambria Math',Baskerville,Georgia,serif",
        _illustration("3b1b")),
    "welch": Style(
        _colors(paper="#0A0D13", ink="#F2F5FA", surface="#131822", grey="#B6C4D7",
                rule="#354359", signal="#4A8FE7", text="#82B9FF", flag="#0A0D13",
                ok="#48B884", bar="#74869F", gold="#E89B3C", warn="#FF8977", wash="#392B1D"),
        "'Avenir Next'," + SANS,
        _illustration("welch")),
}
