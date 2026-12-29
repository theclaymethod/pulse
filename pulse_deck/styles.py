"""Pulse style packs. Keep layout profiles, media geometry and timing independent."""
from __future__ import annotations

import base64
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from types import MappingProxyType
from typing import Mapping


@dataclass(frozen=True)
class Face:
    """A bundled typeface, so a style letters the same on every machine."""
    family: str
    file: str
    weights: str = "400 700"
    slant: str = "normal"

    @lru_cache(maxsize=None)
    def css(self) -> str:
        data = base64.b64encode((Path(__file__).with_name("faces") / f"{self.file}.woff2").read_bytes()).decode()
        return (f"@font-face{{font-family:'{self.family}';font-weight:{self.weights};font-style:{self.slant};"
                f"src:url(data:font/woff2;base64,{data}) format('woff2')}}")


@dataclass(frozen=True)
class Style:
    colors: Mapping[str, str]
    font: str
    css: str
    faces: tuple[Face, ...] = ()

    def stylesheet(self) -> str:
        faces = "".join(face.css() for face in self.faces)
        tokens = "".join(f"--{key}:{value};" for key, value in self.colors.items())
        return f"{faces}:root{{{tokens}--face:{self.font};}}" + COMMON + self.css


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
:where(.stage:is(.pulse-delta,.pulse-callout)) .bigstat,:where(.card.callout) .stat,.hl,mark,:where(.card:is(.delta,.flow)) .to,.idx,:where(.card.matrix) .grid .bad,section.here .n{color:var(--accent_dark)}
:where(.card.delta) .figure s,:where(.card.matrix) .grid .off,:where(.card.matrix) .grid .warn,.chip.warn{color:var(--grey)}
:where(.card) .tag,:where(.card.split) .half .tag,:where(.card:is(.flow,.timeline)) .node.now,.dpill,:where(.stage.pulse-stamp) .sstate.live{background:var(--accent_dark);color:var(--paper)}
:where(.card) .tag.plain,:where(.card.split) .half .tag.plain{color:var(--ink);background:var(--paper)}
:where(.card) .tag.ink,:where(.card) .tag.ok{color:var(--paper);background:var(--ink)}
.flagbg .hl,.card.flag mark{background:none;color:inherit;padding:0}
.ink .hl{color:inherit}
:where(.stage.pulse-flag) .choices{flex-wrap:wrap}
:where(.stage.pulse-flag) .choice{text-transform:none;letter-spacing:-.02em}
.prog,.prog.light{background:var(--rule)}
.prog i{background:var(--accent)}
.toprule,.topband{border-color:var(--ink)}
.stage{isolation:isolate}
:where(.stage.has-plate) .plate{outline:1px solid var(--rule);box-shadow:0 8px 24px #14141320}
:where(.stage.pulse-delta) .delta-before{color:var(--grey)}
:where(.stage.pulse-delta) .delta-arrow{color:var(--accent)}
:where(.stage.pulse-stamp) .srow{border-color:color-mix(in srgb,currentColor 35%,transparent)}
.hookwrap{min-height:0}
"""

SANS = "'Helvetica Neue',Helvetica,Arial,sans-serif"

def _illustration(name):
    """Page type and layout for a style that also registers a motif in `motifs/`."""
    return """
/* Freeze before the first paint. Pulse samples the timeline with window.seek. */
.stage *{animation-play-state:paused!important}
.stage .mask-clip{overflow:visible;min-width:0}
.stage .headrow .mask-clip{flex:1}
.stage .headrow h1{overflow-wrap:normal}
.stage .hero,.stage h1,.card .mid,.card .big{line-height:1.12;word-spacing:normal}
.stage .srow{gap:20px}
.stage .sname{color:inherit;overflow-wrap:anywhere}
.stage .sstate,.card.stamp .item .tag{background:none;padding:0;color:inherit;letter-spacing:0}
.stage .sstate.live,.card.stamp .item .tag.ok{color:var(--ok);background:none}
.stage .src{font-size:27px}
.stage .meta:empty{display:none}
.stage .choices{gap:24px}
.stage .choice{font-size:38px}
.stage .prog{visibility:hidden;height:5px;margin-top:20px}
.stage .toprule{height:0;margin:0}
.stage .topband{border:0;padding-top:0}
.stage .hookwrap{gap:28px}
/* The words and their drawing are one group, centered in the frame. */
.stage .scene{justify-content:center}
.stage .scene:not(.wide) .copy{flex:0 1 auto}
.stage .scene.wide{align-items:center}
.stage .scene.wide .copy{align-self:stretch}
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
body .pulse-cover,.stage.type-poster :is(.hero,.anim-num,.choice),
.stage.type-poster .hero .hl,.stage.type-poster .choice.on{font-family:var(--face)}
.stage.type-poster:is(.paper,.flagbg){--highlight:var(--accent_dark)}
.stage.type-poster .hero .hl,.stage.type-poster .choice.on{color:var(--highlight)}
.stage.ink .bigstat,.stage.ink .src{color:var(--paper)}
.stage.accent .bigstat{color:inherit}
""" + Path(__file__).with_name(name + ".css").read_text()


STYLES = {
    "blood": Style(
        _colors(paper="#10090C", ink="#FFF3E9", surface="#241015", grey="#E2BDBE",
                rule="#72343F", signal="#FF414C", accent="#FF4C56", text="#FF6267",
                flag="#361017", ok="#83EBC6", bar="#D04C59", warn="#FFA884"),
        "'Pulse Display'," + SANS,
        """
.stage .hero,.stage h1,.stage .bigstat{font-weight:850;letter-spacing:-.06em}
.stage .hero .hl,.stage h1 .hl{color:var(--accent)}
.stage .hookwrap{justify-content:center}
.stage .toprule{height:84px;background:var(--signal);clip-path:polygon(0 48%,33% 48%,38% 27%,43% 68%,49% 0,54% 92%,60% 48%,100% 48%,100% 53%,61% 53%,53.5% 100%,49% 13%,43% 79%,38% 36%,34% 53%,0 53%)}
.stage.pulse-hook .hero{font-size:172px!important}
.stage .hero .hl{background:linear-gradient(105deg,#ff343e,#ff8c79);background-clip:text;color:transparent}
.stage .card{border-radius:0;border-left:6px solid var(--signal)}
.stage .prog i{background:linear-gradient(90deg,#a50726,#ff555c)}
""",
        (Face("Pulse Display", "display", "400 900"),)),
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
.hero,:where(.stage:is(.pulse-delta,.pulse-callout)) .bigstat,.hl{letter-spacing:-.055em}
.hero .hl,h1 .hl,:where(.stage:is(.pulse-delta,.pulse-callout)) .bigstat{color:var(--signal)}
.hookwrap{justify-content:flex-end;padding-bottom:6%}
:where(.stage.pulse-flag) .choice{border-width:3px}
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
.toprule:after,:where(.stage.pulse-stamp) .sstate.live:before{content:"";display:inline-block;width:18px;height:18px;
 border-radius:50%;background:#D9381E}
.toprule:after{float:right;transform:translateY(-8px)}
:where(.stage.pulse-stamp) .sstate.live:before{margin-right:12px}
.topband{border-top:2px solid var(--signal)}
.hookwrap{padding:0 4%}
.hero,:where(.stage:is(.pulse-delta,.pulse-callout)) .bigstat{font-weight:600;letter-spacing:-.055em}
.hero .hl,:where(.stage:is(.pulse-delta,.pulse-callout)) .bigstat{color:var(--signal)}
:where(.stage.pulse-flag) .choice{border:2px solid var(--grey);border-radius:10px}
:where(.stage.pulse-flag) .choice.on{background:var(--signal);color:var(--paper);border-color:var(--signal)}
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
.hero,h1,:where(.stage:is(.pulse-delta,.pulse-callout)) .bigstat,.card .big,.card .mid{font-weight:400;line-height:1.07;letter-spacing:-.025em}
.hl,mark{font-style:italic}
.paper .hero .hl,:where(.stage:is(.pulse-delta,.pulse-callout)) .bigstat{color:var(--signal)}
:where(.stage.pulse-flag) .choice{font-family:inherit;font-weight:400;font-size:42px;border-width:0 0 2px}
:where(.stage.pulse-flag) .choice.on{background:transparent;color:var(--ink);border-bottom:6px solid var(--signal)}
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
.hero,:where(.stage:is(.pulse-delta,.pulse-callout)) .bigstat,.card .big{font-weight:500;letter-spacing:-.045em}
.hookwrap{justify-content:flex-start;padding-top:9%}
.hero .hl{color:inherit;text-decoration:underline 9px var(--signal);text-underline-offset:10px}
.prog{height:18px;background:var(--ink);border-radius:4px}
.prog i{background:var(--signal)}
:where(.stage.pulse-flag) .choice{border:2px solid var(--rule);background:var(--surface);box-shadow:0 4px 0 #24242244;border-radius:6px}
:where(.stage.pulse-flag) .choice.on{background:var(--ok);color:#fff}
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
.hero,h1,:where(.stage:is(.pulse-delta,.pulse-callout)) .bigstat,.card .big{font-weight:500;letter-spacing:-.045em;line-height:1.02}
.hero .hl,mark{font-weight:750}
:where(.stage.pulse-flag) .choice,:where(.stage.has-plate) .plate{border:1px solid #fff;outline:none;background:#ffffff80;box-shadow:0 8px 24px #59473322}
:where(.stage.pulse-flag) .choice{border-radius:16px}
:where(.stage.pulse-flag) .choice.on{background:var(--ink)}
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
.hero,:where(.stage:is(.pulse-delta,.pulse-callout)) .bigstat,.card .big{letter-spacing:-.055em;line-height:1.01;font-weight:900}
.paper .hero .hl,:where(.stage:is(.pulse-delta,.pulse-callout)) .bigstat{color:var(--signal);text-shadow:-4px 3px var(--ink)}
:where(.stage.pulse-flag) .choice,:where(.stage.has-plate) .plate,.card{box-shadow:7px 7px var(--signal)}
:where(.stage.pulse-flag) .choice{border-width:4px}
.prog{height:12px}
"""),
    "vox": Style(
        _colors(paper="#FBF7ED", ink="#202224", surface="#FFFCF5", grey="#535655",
                rule="#D3CEC2", signal="#BA4527", text="#A93921", flag="#F8EDC9",
                ok="#234DA9", marker="#FFE339", sea="#E2ECEA", land="#B0C3B6", coast="#678881"),
        SANS, _illustration("vox")),
    "wendover": Style(
        _colors(paper="#0C1929", ink="#F2F6F7", surface="#142637", grey="#B3C6D3",
                rule="#354F62", signal="#FFB64C", text="#FFC164", flag="#15283A",
                ok="#63C8BC", sea="#102337", land="#25445A", coast="#507589"),
        "'Avenir Next'," + SANS, _illustration("wendover")),
    "branch": Style(
        _colors(paper="#111E30", ink="#F5F8FD", surface="#192C42", grey="#BCD0E4",
                rule="#3F5974", signal="#FFB455", text="#FFC06D", flag="#111E30",
                ok="#67DDC2", bar="#7B9FC6", warn="#FF9985", wash="#4A3524"),
        "'Avenir Next'," + SANS,
        _illustration("branch")),
    "codingtrain": Style(
        _colors(paper="#FFF9EE", ink="#302044", surface="#FFFCF6", grey="#514561",
                rule="#D8C9CC", signal="#D91B66", text="#B71051", flag="#FFF9EE",
                ok="#096654", bar="#6B60B9", warn="#AC4416", wash="#FFE27C"),
        "'Chalkboard SE','Comic Sans MS','Arial Rounded MT Bold',sans-serif",
        _illustration("codingtrain")),
    "xkcd": Style(
        _colors(paper="#FEFEFC", ink="#141414", surface="#FEFEFC", grey="#4F4F4F",
                rule="#C9C9C6", signal="#D4281C", text="#C22115", flag="#FEFEFC",
                ok="#2A6A35", blue="#2B66B0", wash="#F1EBD2", warn="#C22115", bar="#8D8D8A"),
        "'Pulse Hand','xkcd Script','Comic Neue','Comic Sans MS',cursive",
        _illustration("xkcd"),
        (Face("Pulse Hand", "hand"),)),
    "3b1b": Style(
        _colors(paper="#111111", ink="#FFFFFF", surface="#16181E", grey="#DDDDDD",
                rule="#444444", signal="#58C4DD", text="#58C4DD", flag="#111111",
                ok="#83C167", gold="#F0C656", yellow="#FFFF00", violet="#B189C6", grid="#29ABCA",
                warn="#FC6255", wash="#33301A"),
        "'Pulse Serif','CMU Serif','Latin Modern Roman','Cambria Math',Georgia,serif",
        _illustration("3b1b"),
        (Face("Pulse Serif", "serif"), Face("Pulse Serif", "serif-italic", slant="italic"))),
    "welch": Style(
        _colors(paper="#111010", ink="#F4ECDC", surface="#1A1817", grey="#C4B8A2",
                rule="#3D3832", signal="#FFD35A", text="#FFD35A", flag="#111010",
                ok="#8FB58A", bar="#948979", gold="#FFD35A", tan="#DFD0B9", brown="#948979",
                blue="#6FB7C4", warn="#F0876A", wash="#332B1A"),
        "'Pulse Sans','Myriad Pro','Source Sans 3'," + SANS,
        _illustration("welch"),
        (Face("Pulse Sans", "sans", "200 900"),)),
    "kurzgesagt": Style(
        _colors(paper="#1A1040", ink="#FFF8EC", surface="#271A5C", grey="#C9BCEB",
                rule="#4B3894", signal="#FFC24B", accent="#FF8A3D", text="#FFC24B", flag="#1A1040",
                ok="#5FE0B0", bar="#9A80EA", warn="#FF7A9A", gold="#FFC24B", violet="#CDB0FF",
                blue="#A3D3FF", wash="#3A2A7E"),
        "'Arial Rounded MT Bold','Varela Round',Nunito," + SANS,
        _illustration("kurzgesagt")),
    "mustard": Style(
        _colors(paper="#F0B840", ink="#16262F", surface="#F8DDA0", grey="#3E3726",
                rule="#C98E22", signal="#AE2F19", text="#84200F", flag="#F0B840",
                ok="#0E454B", bar="#1F6468", warn="#84200F", gold="#84200F", violet="#5A2F4C",
                blue="#1F6468", wash="#FDF4DC"),
        "Futura,'Avenir Next','Century Gothic'," + SANS,
        _illustration("mustard")),
    "fireship": Style(
        _colors(paper="#0D0E12", ink="#F7F8FA", surface="#16181F", grey="#AEB6C4",
                rule="#2C303B", signal="#FF5A1F", text="#FF8038", flag="#0D0E12",
                ok="#7EE787", bar="#737C8F", warn="#FF7B72", gold="#FFC83D", violet="#D2A8FF",
                blue="#79C0FF", wash="#33190F"),
        "'Pulse Display','Inter Tight',Inter," + SANS,
        _illustration("fireship"),
        (Face("Pulse Display", "display", "400 900"), Face("Pulse Code", "code", "400 800"))),
}
