"""Link the same Bleed-derived diagram into an independent film and a narrated Pulse shot."""
import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PULSE = HERE.parents[1]
sys.path.insert(0, str(PULSE))
from bleed_scene import face, ink, literal, number, read_design
import stack

ROLES = ("decode", "shape", "rasterize", "paint")


def rail(cli, name):
    board, _ = read_design(cli, HERE / "layout.bleed", name)
    nodes = board["children"]
    if board["w"] != 1000 or sorted(n["name"] for n in nodes) != sorted(ROLES):
        raise ValueError(f"{name}: expected a 1000-unit board with one slot per role {ROLES}")
    centers = {}
    for n in nodes:
        x, y, w, h = (n.get(k, 0) for k in ("x", "y", "w", "h"))
        if n["kind"] != "rect" or min(x, y) < 0 or min(w, h) <= 0 or max(x+w, y+h) > 1000:
            raise ValueError(f"{name}/{n['name']}: draw a rectangle inside the board")
        centers[n["name"]] = x + w/2, y + h/2
    x, y = centers[ROLES[0]]
    dx, dy = centers[ROLES[1]][0] - x, centers[ROLES[1]][1] - y
    if (dx, dy) == (0, 0) or any(centers[k] != (x + i*dx, y + i*dy) for i, k in enumerate(ROLES)):
        raise ValueError(f"{name}: space {ROLES} evenly along a line")
    return f"x: {x}, y: {y}, dx: {dx}, dy: {dy}", centers["shape"]


def single(nodes, name, context):
    matches = [n for n in nodes if n["name"] == name]
    if len(matches) != 1:
        raise ValueError(f"{context}: expected exactly one {name!r}, found {len(matches)}")
    return matches[0]


def design(cli, name):
    board, _ = read_design(cli, HERE / f"{name}.bleed", "Pipeline")
    children = board["children"]
    parts = [n for n in children if n["kind"] == "instance"]
    names = sorted(p["name"] for p in parts)
    if names != sorted(ROLES):
        raise ValueError(f"{name}: expected one instance per role {ROLES}, got {names}")
    labels = [n for n in children if n["kind"] == "text"]
    output = [f'priv fn paper_{name}() -> ui.Color {{ {ink(board["fills"][0]["color"])} }}']
    output.append(f'priv fn style_{name}(i: u64) -> StageMark {{')
    for idx, role in enumerate(ROLES):
        part = single(parts, role, name)
        pulse = single(part["children"], "Pulse [width=span]", f"{name}/{role}")
        joint = single(part["children"], "Joint", f"{name}/{role}")
        label = single(labels, role.title() + " [color=highlight:fixed]", name)
        color = ink(pulse["fills"][0]["color"])
        fg = ink(joint["fills"][0]["color"])
        text = literal(label["text"]["content"])
        font = face(label["text"]["style"])
        if font not in ("ui.FACE_MONO", "ui.FACE_BOLD"):
            raise ValueError(f"{name}/{role}: this study supports mono and bold")
        props = (f'key: "{role}", label: {text}, ink: {fg}, accent: {color}, '
                 f'mono: {str(font == "ui.FACE_MONO").lower()}, span: {number(pulse["w"])}, '
                 f'weight: {number(pulse["h"])}, radius: {number(joint["w"]/2)}')
        mark = 'StageMark { ' + props + ' }'
        output.append('    ' + (f'if i == {idx} {{ return {mark} }}' if idx < 3 else mark))
    output.append('}')
    return '\n'.join(output)


def stage_sdk(src, target):
    """Only the staged SDK knows about the extra workspace member."""
    target.mkdir(parents=True)
    for name in ("pkg", "src", "scripts", "tools"):
        shutil.copytree(src / name, target / name, symlinks=True)
    (target / ".toolchain").symlink_to((src / ".toolchain").resolve(), target_is_directory=True)
    shutil.copytree(HERE / 'placement', target / 'pkg/placement')
    for path, key, new in (
        ("workspace.blood", '"pkg/motion",', '"pkg/placement",'),
        ("src/package.blood", 'Dep { name: "motion" }', 'Dep { name: "placement" }'),
    ):
        source = (src / path).read_text()
        if source.count(key) != 1:
            raise ValueError(f"{path}: expected one {key} in the SDK")
        (target / path).write_text(source.replace(key, key + "\n        " + new))


def build(cli, out, sdk=None):
    skins = [design(cli, s) for s in ("welch", "xkcd", "blood")]
    column, start = rail(cli, "Column")
    row, end = rail(cli, "Row")
    diagram = (HERE / 'diagram.blood.in').read_text().replace('@COLUMN@', column).replace('@ROW@', row)
    track = ', '.join(format(v, '.15g') for v in (*start, *end))
    adapter = (HERE / 'adapter.blood.in').read_text().replace('@SHAPING@', track)
    if sdk:
        stage_sdk(sdk, out / "sdk")
    else:
        # Simulate the current single-module linker using the same source.
        inline = (HERE / 'placement/layout.blood').read_text().split('\n\n', 1)[1]
        inline = inline.replace('pub struct ', 'priv struct ').replace('pub fn ', 'priv fn ')
        diagram = inline.replace('pub ', '') + '\n' + diagram.replace('placement.', '')
    core = '\n'.join([diagram, *skins])
    native = out / "native" / "src"
    native.mkdir(exist_ok=True, parents=True)
    (native / "main.blood").write_text((HERE / "standalone.blood").read_text() + '\n' + core)
    module = out / "pipeline.blood"
    module.write_text(adapter + '\n' + core)
    parts = subprocess.check_output([PULSE / "pulse", "parts", module], text=True)
    (out / 'parts.json').write_text(parts)
    (out / 'steps.pin').write_text(json.loads(parts)['digest'] + '\n')
    shutil.copytree(PULSE / 'films/graphics/takes', out / 'takes', dirs_exist_ok=True)
    lesson = (HERE / "lesson.pulse").read_text()
    for name in ("welch", "xkcd", "blood"):
        (out / f"{name}.pulse").write_text(lesson.replace('style "welch"', f'style "{name}"'))


def replay(out):
    """Place the standalone movie between the third and fourth spoken turns."""
    movie = out / "direct.mp4"
    meta = json.loads(subprocess.check_output([PULSE / "pulse", "parts", movie], text=True))
    lesson = (out / "xkcd.pulse").read_text()
    if not meta["insert"] or lesson.count("\nturn display\n") != 1:
        raise ValueError("Expected a playable direct.mp4 and a single display turn")
    script = lesson.replace("\ncast\n", '\ncast\n  demo = clip("direct.mp4")\n', 1)
    script = script.replace("\nturn display\n", "\ninsert demo as replay\n\nturn display\n")
    (out / "demo.pin").write_text(meta["digest"] + "\n")
    (out / "replay.pulse").write_text(script)


if __name__ == '__main__':
    stack.configure()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cli', default=os.environ.get('BLEED_CLI', 'bleed'))
    parser.add_argument('--sdk', type=Path, help='Build the package variant in a new SDK copy under OUTPUT/sdk')
    parser.add_argument('--replay', action='store_true', help='Add an existing OUTPUT/direct.mp4 to the sketch lesson')
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    try:
        if args.replay:
            replay(args.output)
        else:
            build(args.cli, args.output, args.sdk)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.error(str(error))
