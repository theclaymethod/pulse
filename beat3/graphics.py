"""Compile selected Beat artwork with the original template, typography and motion code.

The authoring adapter runs at build time. Only silent visual layers reach Bloodshot.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))

from explainer_dsl import dataviz, ir, kinetic, styles, pages, publish  # register print and essay targets
from explainer_dsl.checker import Checker, check
from explainer_dsl.diagnostics import BeatError
from explainer_dsl.education import TEMPLATES
from explainer_dsl.parser import parse
from explainer_dsl.video import Video


INLINE = tuple(k for k, spec in TEMPLATES.items()
               if spec.columns in ("text", "date event", "symbol meaning", "label target")
               and not {"stat", "distance"}.intersection(spec.fields.split()))


def catalog():
    return dict(kinds=list(ir.ALL_KINDS), styles=list(styles.STYLES),
                motion=list(kinetic.PRIMITIVES), aspects=list(dataviz.ASPECT_DIMS),
                inline=[*kinetic.TYPE_MOTIONS, "hook", "callout", *INLINE],
                rows={kind: dict(columns=TEMPLATES[kind].columns.split(),
                                 fields=TEMPLATES[kind].fields.split()) for kind in INLINE})


def inline(req):
    """Keep a single source of truth for row types, design limits and kinetic curves."""
    kind = req["kind"]
    slots = [a for a in req["args"] if not a["name"]]
    fields = {a["name"]: a for a in req["args"] if a["name"]}
    if not slots or slots[0]["kind"] != "string":
        raise ValueError("Start with a title")
    title = json.dumps(slots.pop(0)["text"], ensure_ascii=False)
    props = []

    def literal(a):
        if a["kind"] == "string":
            return json.dumps(a["text"], ensure_ascii=False)
        if a["unit"] or not float(a["number"]).is_integer():
            raise ValueError("Row indices must be whole numbers")
        return str(int(a["number"]))

    def option(name, choices, default):
        if name not in fields:
            return default
        value = fields.pop(name)["text"]
        if value not in choices:
            raise ValueError(f"Expected {name} from {', '.join(choices)}")
        return value

    if kind in kinetic.TYPE_MOTIONS or kind in ("hook", "callout"):
        if slots:
            raise ValueError("A headline takes a single line of text")
        # A text-only entrance takes the full frame. Plain hooks and callouts
        # leave the style's own stage free for illustrations and figures.
        motion = kind if kind in kinetic.TYPE_MOTIONS else option("motion", kinetic.TYPE_MOTIONS, None)
        kind = "callout" if kind == "callout" else "hook"
        if motion:
            curve = option("ease", kinetic.TIMED_EASES + tuple(kinetic.CURVES), kinetic.DEFAULT_CURVE[motion])
            effect = f"motion: {motion} enter ease={curve}"
            if "stagger" in fields:
                gap = fields.pop("stagger")
                if gap["kind"] != "number" or gap["unit"] not in ("s", "ms"):
                    raise ValueError("stagger needs a duration")
                effect += f" stagger({gap['number']:f}{gap['unit']})"
            props.append(effect)
        elif "ease" in fields or "stagger" in fields:
            raise ValueError("Choose a text motion before setting ease or stagger")
        if "surface" in fields:
            props.append("surface: " + option("surface", ("paper", "ink", "accent"), "paper"))
        seconds = "1.5s" if kind == "hook" else "2s"
    elif kind in INLINE:
        template = TEMPLATES[kind]
        width = len(template.columns.split())
        if len(slots) % width:
            raise ValueError(f"Each row needs {template.columns}")
        for i in range(0, len(slots), width):
            props.append("row " + " ".join(map(literal, slots[i:i+width])))
        for key in template.fields.split():
            if key in fields:
                value = option(key, ("yes", "no"), "") if key == "chosen" else literal(fields.pop(key))
                props.append(f"{key} {value}")
        seconds = "2.5s"
    else:
        raise ValueError(f'Use {kind}(from = "file.beat") for a checked source. See beat3 graphics')
    if fields:
        raise ValueError(f"Unexpected graphic field {next(iter(fields))}")
    # Only grammar-owned names and quoted literal data cross this boundary.
    body = "; ".join([*props, "for " + seconds])
    source = f'deck "Graphic" : Explainer<1:1, 1s..4s> {{\n{kind} {title} {{ {body} }}\n}}'
    checker = Checker(ROOT, None)
    deck = checker.deck(parse(source).deck, style=req["style"] or "swiss", graphic_only=True)
    if any(d.severity == "error" for d in checker.diags):
        raise BeatError(checker.diags)
    if len(deck.beats) != 1:
        raise ValueError("An inline graphic must contain one drawing")
    return lower(deck, req["style"] or "swiss", req["aspect"])


def artwork(path, style, aspect):
    if style and style not in styles.STYLES:
        raise ValueError(f"Unknown style {style!r}. See beat3 graphics")
    if aspect not in dataviz.ASPECT_DIMS:
        raise ValueError(f"Unknown aspect {aspect!r}. See beat3 graphics")
    if path.suffix != ".beat":
        raise ValueError("A graphic needs a .beat source")
    try:
        deck, _ = check(path.read_text(), base=path.parent, style=style or None)
    except BeatError as e:
        raise ValueError(" ".join(f"{d.code} {d.message}" for d in e.diagnostics)) from e
    return lower(deck, style, aspect)


def lower(deck, style, aspect):
    video = Video(ROOT / ".build" / "graphics.mp4", render=False, style=style or None)
    video.aspect = aspect
    video.begin(deck)
    for beat in deck.beats:
        video.render_show(beat.card)
    return video.lowered()


def describe(deck):
    count = {}
    for card in deck["cards"]:
        kind = card["type"]
        count[kind] = count.get(kind, 0) + 1
        yield dict(kind=kind, take=count[kind], title=card.get("title") or card.get("text", ""),
                   motion=[m["kind"] for m in card.get("motion", [])])


def select(deck, req):
    matches = [c for c in deck["cards"] if c["type"] == req["kind"]]
    take = req["take"]
    if not matches:
        raise ValueError(f"No {req['kind']} in {req['source']}. See beat3 graphics FILE.beat")
    if not take and len(matches) > 1:
        raise ValueError(f"Choose take = 1..{len(matches)} for {req['kind']}")
    if take > len(matches):
        raise ValueError(f"Only {len(matches)} {req['kind']} in {req['source']}")
    return matches[(take or 1) - 1]


def renderer_digest():
    """Invalidate compiled motion when the graphics implementation or fonts change."""
    h = hashlib.sha256(Path(__file__).read_bytes())
    base = ROOT.parent / "explainer_dsl"
    for file in sorted(base.rglob("*")):
        if file.is_file() and file.suffix in {".py", ".js", ".css", ".json", ".wgsl", ".woff2", ".ttf", ".otf"}:
            h.update(str(file.relative_to(base)).encode() + b"\0")
            h.update(hashlib.sha256(file.read_bytes()).digest())
    return h


def resolve(requests, *, bake=False):
    bank = {}
    renderer = None
    for index, req in enumerate(requests):
        path = Path(req["source"]).resolve() if req["source"] else None
        aspect = req["aspect"]
        spec = (path, req["style"], aspect)
        try:
            if req["style"] and req["style"] not in styles.STYLES:
                raise ValueError(f"Unknown style {req['style']!r}. See beat3 graphics")
            if not req["kind"]:
                # A native painter needs just the palette, never a video plate.
                colors = styles.STYLES[req["style"]].colors
                yield dict(key="", path="", width=0, height=0, frames=0, fps=0, title="", style=req["style"],
                           paper=list(bytes.fromhex(colors["paper"][1:])), ink=list(bytes.fromhex(colors["ink"][1:])))
                continue
            if renderer is None:
                renderer = renderer_digest()
            if aspect not in dataviz.ASPECT_DIMS:
                raise ValueError(f"Unknown aspect {aspect!r}")
            if path:
                if spec not in bank:
                    bank[spec] = artwork(*spec)
                deck = bank[spec]
                card = dict(select(deck, req), _layer=True)
            else:
                deck = inline(req)
                card = dict(deck["cards"][0], _layer=True)
            card.pop("proves", None)
            style = deck.get("style")
            data = dict(title=deck.get("title", ""), style=style, cards=[card], aspect=aspect)
            digest = renderer.copy()
            digest.update(json.dumps(data, sort_keys=True, ensure_ascii=False).encode())
            key = digest.hexdigest()
            timeline, frames = dataviz.narration_timeline([card], style == "real_engineering", False)
            w, h = dataviz.ASPECT_DIMS[aspect]
            target = ROOT / ".build" / "graphics" / (key + ".mp4")
            if bake:
                if req["key"] != key:
                    raise ValueError("Artwork changed after checking. Recompile the film")
                # Captures and file-backed images can change at stable paths.
                volatile = card["type"] in ("demo_stage", "proof") or card.get("plate")
                if volatile or not target.is_file():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with tempfile.TemporaryDirectory(dir=target.parent) as work:
                        output = Path(work) / "layer.mp4"
                        info = dataviz.render_v11_video(data, output, aspect=aspect, picture_timeline=timeline)
                        if info["webgl_contexts"] or info["frames"] != frames:
                            raise ValueError("Template failed frame or backend checks")
                        output.replace(target)
            colors = styles.STYLES[style or "swiss"].colors
            yield dict(key=key, frames=frames, fps=dataviz.FPS, width=w, height=h,
                       paper=list(bytes.fromhex(colors["paper"].removeprefix("#"))),
                       ink=list(bytes.fromhex(colors["ink"].removeprefix("#"))),
                       path=str(target), style=style or "swiss", title=card.get("title") or card.get("text", ""))
        except (ValueError, OSError, RuntimeError, BeatError) as exc:
            message = " ".join(f"{d.code} {d.message}" for d in exc.diagnostics) if isinstance(exc, BeatError) else str(exc)
            error = ValueError(f"{path or 'Inline graphic'} ({req['kind']}) {message}")
            error.index = index
            raise error from exc


def materialize(scene):
    items = [t for t in scene["things"] if t["kind"] == "graphic"]
    if not items:
        return
    for item, built in zip(items, resolve([t["art"] for t in items], bake=True), strict=True):
        item["path"] = built["path"]


def main(argv):
    parser = argparse.ArgumentParser(prog="beat3 graphics", description="List templates or inspect the graphics in a .beat source.")
    parser.add_argument("source", nargs="?", type=Path)
    parser.add_argument("--style", default="")
    parser.add_argument("--aspect", default="1:1")
    args = parser.parse_args(argv)
    data = list(describe(artwork(args.source.resolve(), args.style, args.aspect))) if args.source else catalog()
    print(json.dumps(data, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        if sys.argv[1:2] == ["--resolve"]:
            # Preserve source lines even when more than one subject is imported.
            requests = json.loads(sys.argv[2])
            default = sys.argv[3] if len(sys.argv) > 3 else ""
            if default and default not in styles.STYLES:
                print(len(requests))  # The film header follows the subject indices.
                sys.exit(f"Unknown style {default!r}. See beat3 graphics")
            print(json.dumps(list(resolve(requests)), ensure_ascii=False))
        else:
            main(sys.argv[1:])
    except (OSError, ValueError) as exc:
        if sys.argv[1:2] == ["--resolve"]:
            print(getattr(exc, "index", 0))
        sys.exit(str(exc))
