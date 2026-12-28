"""Replay the checked-in examples and repair single mutations. No render, network or ledger."""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from explainer_dsl import syntax as s
from explainer_dsl.checker import check
from explainer_dsl.cli import ALL_TARGETS, manifest
from explainer_dsl.diagnostics import BeatError
from explainer_dsl.ir import WELCH_KINDS, WELCH_ROWS
from explainer_dsl.kinetic import DEFAULT_CURVE
from explainer_dsl.lexer import lex
from explainer_dsl.parser import parse
from explainer_dsl.subframes import PARAMETERS

EXAMPLES = ROOT / "examples"


def factor_paths(fields):
    # Factor the most frequent shared object path. Strings are opaque to the lexer.
    prefixes = Counter()
    spans = []
    for i, field in enumerate(fields):
        tokens, _ = lex(field)
        for j, token in enumerate(tokens[:-4]):
            if token.kind == "id" and tokens[j + 1].kind == "." and tokens[j + 3].kind == ".":
                prefix = f"{token.text}.{tokens[j + 2].text}"
                prefixes[prefix] += 1
                spans.append((i, token.span.col - 1, prefix))
    if prefixes:
        best, count = prefixes.most_common(1)[0]
        if count >= 3:
            for i, start, prefix in reversed(spans):
                if prefix == best:
                    fields[i] = fields[i][:start] + fields[i][start + len(prefix):]
            fields.insert(0, "from " + best)


def _property_source(lines, tokens, indices, prop):
    start = prop.span
    index = indices[(start.line, start.col)]
    depth = 0
    for token in tokens[index:]:
        if depth == 0 and token.kind in (";", "}", "nl", "eof"):
            stop = token.span
            break
        depth += (token.kind in ("(", "[", "{")) - (token.kind in (")", "]", "}"))
    source = lines[start.line - 1:stop.line]
    source[-1] = source[-1][:stop.col - 1]
    source[0] = source[0][start.col - 1:]
    return "\n".join(source).strip()


def compact(source):
    """Rewrite card properties, preserving grouped calls and strings."""
    program = parse(source)
    deck = program.deck
    if any(isinstance(b, s.Beat) and b.kind == "scene" for b in deck.stmts):
        # The GPU layer language has no card properties to abbreviate.
        return source
    lines = source.splitlines()
    tokens, _ = lex(source)
    indices = {(token.span.line, token.span.col): i for i, token in enumerate(tokens)}
    title = lines[deck.span.line - 1].split("{")[0].strip()
    default_aspect = "3:4" if any(isinstance(b, s.Beat) and b.kind in WELCH_KINDS for b in deck.stmts) else "1:1"
    title = re.sub(rf" : Explainer<{default_aspect}, (.+)>$", r" \1", title)
    output = lines[:deck.span.line - 1] + [title + " {"] if program.captures else [title + " {"]
    holds = Counter(p.items[0].value for b in deck.stmts if isinstance(b, s.Beat) for p in b.props if p.name == "for")
    hold = next((v for v, count in holds.most_common(1) if count > 1), None)
    if hold:
        output.append(f"  hold {hold:g}s")
    default_cut = False
    for b in deck.stmts:
        line = lines[b.span.line - 1].strip()
        if isinstance(b, s.WelchStage):
            # A studio declaration can span multiple lines. Keep the whole block.
            block = "\n".join(lines[b.span.line - 1:b.end_line])
            # Drop camera keys only when the arguments are in positional order.
            for prop in reversed(b.props):
                keys = {"camera_dolly": ["zoom", "yaw", "pitch"], "camera_orbit": ["yaw", "pitch"]}.get(prop.name)
                if keys and [getattr(item, "name", None) for item in prop.items] == keys:
                    stage = block.splitlines()
                    for item in reversed(prop.items):
                        i = item.span.line - b.span.line
                        stage[i] = stage[i][:item.span.col - 1] + stage[i][item.value.span.col - 1:]
                    block = "\n".join(stage)
            output.extend(block.splitlines())
            continue
        if not isinstance(b, s.Beat):
            if line == "voice af_heart @ 1.65x":
                continue
            line = re.sub(r'^use (\w+)\s*= (?:file|table|metrics)\((".*")\)$', r'use \1 \2', line)
            if line == "emit " + ", ".join(ALL_TARGETS):
                line = "emit all"
            output.append("  " + line)
            continue
        head = line.split(" {", 1)[0]
        if b.kind == "demo_stage" and b.items and isinstance(b.items[0], s.Call):
            # The browser frame is implicit. Only drop a real argument, never title text.
            args = b.items[0].args
            frames = [a for a in args if isinstance(a, s.Named) and a.name == "frame"]
            if len(frames) == 1 and isinstance(frames[0].value, s.Ref) and frames[0].value.path == ("browser",):
                frame = frames[0]
                start = frame.span.col - b.span.col
                end = frame.value.span.end - b.span.col
                if frame.span.line == b.span.line and end <= len(head):
                    if frame is args[-1]:
                        head = head[:start].rstrip().removesuffix(",") + head[end:]
                    else:
                        head = head[:start] + head[end:].lstrip().removeprefix(",").lstrip()
        entries = []
        clock = ""
        for p in b.props:
            raw = _property_source(lines, tokens, indices, p)
            multiline = "\n" in raw
            if multiline and p.name != "cutaway":
                raw = " ".join(line.strip() for line in raw.splitlines())
            value = raw[len(p.name):].lstrip(": ")
            if b.kind in WELCH_KINDS and not multiline:
                # Only elide names already in positional order. String content is opaque.
                surface = "subframe" if any(isinstance(v, s.Named) and v.name == "subframe" for v in p.items) else "face"
                keys = {"camera_dolly": ("zoom", "yaw", "pitch"), "camera_orbit": ("yaw", "pitch")}.get(
                    p.name, ("", "", "color", surface))
                pairs = list(zip(keys, p.items))
                for _, item in pairs.copy():
                    value_node = item.value if isinstance(item, s.Named) else item
                    if isinstance(value_node, s.Call) and value_node.name in PARAMETERS:
                        pairs.extend(zip(PARAMETERS[value_node.name], value_node.args))
                for key, item in sorted(pairs, key=lambda pair: pair[1].span.col, reverse=True):
                    if isinstance(item, s.Named) and item.name == key:
                        raw = raw[:item.span.col-p.span.col] + raw[item.value.span.col-p.span.col:]
                value = raw[len(p.name):].lstrip(": ")
            if p.name == "transition" and value == "cut":
                if not default_cut:
                    output.append("  transition cut")
                    default_cut = True
            elif p.name == "say":
                clock = value
            elif p.name == "for":
                if p.items[0].value != hold:
                    clock = value
            elif p.name == "motion":
                kind = re.split(r"[ (]", value)[0]
                value = value.replace(" enter", "").replace(" ease=" + DEFAULT_CURVE[kind], "")
                value = value.replace(" duration=", " ").replace(" ease=", " ").replace(", from=start", "")
                entries.append(("", value))
            elif p.name == "item" and not isinstance(p.items[-1], s.Str):
                text, state = value.rsplit(" ", 1)
                entries.append((state.lower(), text))
            elif p.name in ("row", "line") and len(p.items) == 1:
                entries.append((p.name + "s", value))
            else:
                entries.append((p.name, value))
        fields = []
        for i, (key, value) in enumerate(entries):
            if key in ("rows", "lines", "done", "live") and i and entries[i - 1][0] == key:
                fields[-1] += " " + value
            else:
                fields.append(f"{key} {value}".strip())
        factor_paths(fields)
        inline = "  " + head + ": " + ", ".join(filter(None, [clock, *fields]))
        if len(inline) <= max(130, len(line) + 2):
            output.append(inline)
        else:
            output.append("  " + head + (": " + clock if clock else "") + " {")
            if b.kind in WELCH_KINDS:
                # Keep related rows and the two lines of the conclusion together.
                row = WELCH_ROWS[b.kind] + " "
                packed = []
                for field in fields:
                    paired = packed and (
                        (packed[-1].startswith(row) and field.startswith(row))
                        or (packed[-1].startswith("takeaway ") and field.startswith("detail "))
                    )
                    if paired and len(packed[-1]) + len(field) + 6 <= 130:
                        packed[-1] += "; " + field
                    else:
                        packed.append(field)
                fields = packed
            output.extend("    " + field for field in fields)
            output.append("  }")
    return "\n".join([*output, "}", ""])


def measure(source):
    # Only the deck is rewritten. Capture instructions run separately in Chromium.
    deck = parse(source).deck
    tokens, errors = lex("\n".join(source.splitlines()[deck.span.line - 1:]))
    assert not errors
    live = [t for t in tokens if t.kind not in ("nl", "eof")]
    return Counter(lines=len({t.span.line for t in live}), tokens=len(live),
                   boilerplate=sum(t.kind not in ("str", "num") for t in live))


def result(source):
    try:
        deck, warnings = check(source, EXAMPLES)
    except BeatError as err:
        return [(d.code, d.message) for d in err.diagnostics]
    return (manifest(deck), deck.emits, [d.code for d in warnings])


# Each pair is (mutation, expected correction). Use independently specified answers.
CASES = {
    "scene": [("hok", "hook"), ("intro", "hook"), ("proff", "proof"), ("calout", "callout"),
              ("stmap", "stamp"), ("outro", "stamp"), ("screenshot", "proof"), ("call_out", "callout")],
    "property": [("sya", "say"), ("voiceover", "say"), ("narration", "say"), ("badeg", "badge"),
                 ("soruce", "source"), ("statt", "stat"), ("itme", "item")],
    "primitive": [("word_slma", "word_slam"), ("word-slam", "word_slam"), ("mask_irse", "mask_rise"), ("cascade", "char_cascade"),
                  ("reveal", "split_reveal"), ("tracking", "track_expand"), ("dolly", "camera_dolly"),
                  ("draw", "path_draw"), ("morph_nmu", "morph_num")],
    "curve": [("editoral", "editorial"), ("snap", "snappy"), ("weightly", "weighty"), ("whpi", "whip"),
              ("gentel", "gentle"), ("qunit", "quint"), ("gilde", "glide"), ("rol", "roll"),
              ("smooth", "glide"), ("heavy", "weighty")],
    "option": [("duartion", "duration"), ("curve", "ease"), ("easing", "ease"), ("delay", "at"),
               ("form", "from"), ("centre", "center")],
}


def recovery():
    base = (EXAMPLES / "minimal.beat").read_text()
    for group, cases in CASES.items():
        for typo, answer in cases:
            source = base
            if group in ("primitive", "curve", "option"):
                motion = {"primitive": answer + {"camera_dolly": "(1.1, 0, 0)", "path_draw": "(0.4s)"}.get(answer, ""),
                          "curve": f"word_slam ease={answer}",
                          "option": "word_slam ease=snappy duration=0.3s at=0.1s stagger(20ms, from=center)"}[group]
                anchor = "stat m.tests.passed;" if answer == "morph_num" else 'say "This deck'
                source = source.replace(anchor, f"motion: {motion}; " + anchor)
            clean = result(source)
            assert isinstance(clean, tuple), (group, answer, clean)
            broken = re.sub(r"\b" + answer + r"\b", typo, source, count=1)
            try:
                check(broken, EXAMPLES)
            except BeatError as err:
                for d in err.diagnostics:
                    if f"Did you mean `{answer}`?" not in d.help:
                        continue
                    lines = broken.splitlines(keepends=True)
                    line = lines[d.span.line - 1]
                    col = d.span.col - 1
                    if line[col:d.span.end - 1] == typo:
                        lines[d.span.line - 1] = line[:col] + answer + line[d.span.end - 1:]
                        if result("".join(lines)) == clean:
                            break
                else:
                    yield group, typo, False
                    continue
                yield group, typo, True
            else:
                yield group, typo, False


def benchmark():
    totals = [Counter(), Counter()]
    decks, gpu_decks = {}, {}
    for path in sorted(EXAMPLES.glob("*.beat")):
        original = path.read_text()
        if any(isinstance(b, s.Beat) and b.kind == "scene" for b in parse(original).deck.stmts):
            from explainer_dsl.webgpu_compiler import parse_scenes
            gpu_decks[path.name] = dict(scenes=len(parse_scenes(original)), **measure(original))
            continue
        short = compact(original)
        assert result(original) == result(short), f"changed semantics for {path.name}"
        pair = [measure(original), measure(short)]
        decks[path.name] = pair
        for total, counts in zip(totals, pair):
            total.update(counts)
    probes = list(recovery())
    missed = [f"{group}/{typo}" for group, typo, ok in probes if not ok]
    return dict(decks=decks, gpu_decks=gpu_decks, before=totals[0], after=totals[1],
                reduction_pct={k: round(100 * (1 - totals[1][k] / n), 2) for k, n in totals[0].items()},
                probes=len(probes), recovered=len(probes) - len(missed), missed=missed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--show", type=Path, help="show the compact form of one example")
    args = parser.parse_args()
    if args.show:
        print(compact(args.show.read_text()), end="")
    else:
        data = benchmark()
        print(json.dumps(data, indent=2))
        sys.exit(bool(data["missed"]))
