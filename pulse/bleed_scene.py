"""Lower fixed Bleed drawings to a typed @motion interface and native Blood calls."""

import json
import math
import re
import subprocess

IDENT = r"[a-z][a-z0-9_]*"
TAG = re.compile(r"\[([a-z]+)=(" + IDENT + r")(?::(" + IDENT + r"|[0-9]+))?\]")
TYPES = {
    "rect",
    "ellipse",
    "frame",
    "instance",
    "group",
    "component",
    "vector",
    "text",
    "line",
}


def number(v):
    if not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ValueError("Expected a finite Bleed coordinate")
    return f"{v:.6f}"


def ink(value):
    if not isinstance(value, str) or not re.fullmatch("#[0-9a-fA-F]{6}", value):
        raise ValueError(f"Expected an opaque sRGB color, got {value!r}")
    rgb = ",".join(f"{c}u8" for c in bytes.fromhex(value[1:]))
    return f"ui.Color.srgb({rgb},1.0)"


def literal(text):
    # Only this compiler may interpolate a value into Blood source.
    if any(ord(c) < 32 for c in text) or "$" in text:
        raise ValueError("Use one line per text layer, without Blood interpolation")
    return json.dumps(text, ensure_ascii=False)


def read_design(binary, source, name):
    def run(*args):
        result = subprocess.run(
            [binary, "--file", source, *args],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        if result.returncode:
            raise ValueError(
                f"Bleed {args[0]} failed. {result.stderr.strip() or result.stdout[:240]}"
            )
        return json.loads(result.stdout)

    def rpc(method, **params):
        reply = run("exec", method, json.dumps(params))
        if not reply.get("ok"):
            raise ValueError(f"{method} failed in Bleed. {reply.get('error')}")
        return reply["result"]

    matches = [
        n
        for n in rpc("tree.get", depth=1).get("children", [])
        if n["kind"] in ("frame", "component") and n["name"] == name
    ]
    if len(matches) != 1:
        raise ValueError(
            f"Expected one top-level frame or component named {name!r} on the active page"
        )
    root = matches[0]["id"]
    rules = rpc("rules.get", frame_id=root)["rules"]
    lint = run("lint")
    if lint.get("errors"):
        raise ValueError(f"Bleed lint errors. {lint['issues'][:3]}")

    def visit(key, ancestors):
        if key in ancestors:
            raise ValueError(f"Circular layer reference at {key}")
        item = rpc("node.get", id=key)
        n = item["node"]
        if (
            n["kind"] not in TYPES
            or n.get("layout")
            or n.get("rotation")
            or n.get("effects")
            or n.get("blend", "normal") != "normal"
        ):
            raise ValueError(
                f"{key} requires a fixed, unrotated layer with a normal blend and no filters"
            )
        if n.get("hidden") or not n.get("visible", True):
            raise ValueError(
                f"{key} is hidden. Bind a visible slot to direct a reveal."
            )
        # The snapshot already contains resolved geometry and instance overrides.
        for binding in n.get("bindings", []):
            var = binding["var_id"]
            value = rpc("token.resolve", id=var, node_id=key)["value"]
            prop = binding["prop"]
            if prop in ("font_family", "font_weight", "font_size"):
                style = n["text"].setdefault("style", {})
                style[prop] = value if prop == "font_family" else float(value)
            elif prop in ("text", "content", "text_content"):
                n["text"]["content"] = value
            elif prop in ("fill", "stroke"):
                layer = n["fills" if prop == "fill" else "strokes"][
                    binding.get("index", 0)
                ]
                layer.get("paint", layer)["color"] = value
        for prop, _, arg in TAG.findall(n["name"]):
            if prop == "color" and arg:
                n["alternate"] = rpc("token.resolve", name=arg, node_id=key)["value"]
        n["children"] = [
            visit(child, ancestors | {key}) for child in item.get("children", [])
        ]
        return n

    board = visit(root, set())
    if board.get("w") != board.get("h") or not board.get("w", 0) > 0:
        raise ValueError(
            "Use a square artboard. Pulse fits it into the film above the narration."
        )
    return board, {"rules": rules.get("base", {}), "lint": lint}


def face(style):
    family = style.get("font_family", "Inter").casefold()
    if family in ("sf mono", "menlo", "ibm plex mono", "jetbrains mono", "monospace"):
        return "ui.FACE_MONO"
    if family not in (
        "inter",
        "system",
        "system-ui",
        "sf pro",
        "sf pro display",
        "sf pro text",
        "sans-serif",
    ):
        raise ValueError(
            f"No native typeface mapping for {family!r}. Use Inter, SF Pro or a mono family."
        )
    weight = style.get("font_weight", 400)
    return "ui.FACE_" + (
        "BOLD"
        if weight >= 700
        else "SEMIBOLD"
        if weight >= 600
        else "MEDIUM"
        if weight >= 500
        else "REGULAR"
    )


def mesh(fill):
    if (
        fill.get("shader_id") != "mesh_gradient"
        or fill.get("shader_code")
        or fill.get("code")
    ):
        raise ValueError(
            "Only the built-in mesh_gradient has a native Metal mapping. Custom WGSL needs a separate shot."
        )
    params = {v["name"]: v for v in fill["shader_params"]}
    fields = []
    for i, key in enumerate("abcd", 1):
        v = params[f"color{i}"]
        color = "#" + "".join(f"{round(255 * v.get(k, 0)):02x}" for k in "xyz")
        fields.append(f"{key}: {ink(color)}")
    for key in ("speed", "swirl", "distortion", "grain"):
        fields.append(f"{key}: {number(params[key].get('x', 0))}")
    return "ArtMesh { " + ", ".join(fields) + " }"


class Scene:
    def __init__(self, board):
        self.scale = 1000.0 / board["w"]
        self.controls = {}
        self.body = []
        self.instances = []
        self.effects = []
        self.visit(board, 0, 0, "", "1.0", True)

    def slots(self, n, prefix):
        slots = {}
        if "[" in TAG.sub("", n["name"]):
            raise ValueError(
                "Use [number=seconds:60], [text=state], [visible=answer], [width=span] or [color=tint:token]"
            )
        for kind, key, arg in TAG.findall(n["name"]):
            if kind in slots:
                raise ValueError(f"Repeated {kind} binding")
            key = prefix + key
            limit, initial = 1, 0
            if kind == "number" and n["kind"] == "text":
                if not (arg or "100").isdigit() or int(arg or "100") <= 0:
                    raise ValueError("Number slots need a positive maximum")
                limit = int(arg or "100")
            elif kind == "text" and n["kind"] == "text" and not arg:
                limit = n["text"]["content"].count("|")
                if not limit:
                    raise ValueError("Separate text options with |")
            elif kind == "width" and n["kind"] == "rect" and not arg:
                initial = 1
            elif kind == "color" and arg and n.get("fills"):
                ink(n["alternate"])
            elif kind != "visible" or arg:
                raise ValueError(f"Invalid {kind} slot for {n['kind']}")
            spec = (kind, limit, initial)
            if self.controls.setdefault(key, spec) != spec:
                raise ValueError(f"Conflicting declarations of {key}")
            slots[kind] = "a." + key
        if "number" in slots and "text" in slots:
            raise ValueError("Choose a numeric or a text slot for this layer")
        return slots

    def visit(self, n, ox, oy, prefix, parent_alpha, root=False):
        try:
            self.layer(n, ox, oy, prefix, parent_alpha, root)
        except (KeyError, IndexError, TypeError, ValueError) as e:
            raise ValueError(f"{n['name']} ({n['id']}). {e}") from e

    def layer(self, n, ox, oy, prefix, parent_alpha, root):
        s, kind = self.scale, n["kind"]
        if kind == "instance":
            if not re.fullmatch(IDENT, n["name"]):
                raise ValueError(
                    "Use a lowercase instance name to qualify its controls"
                )
            prefix += n["name"] + "_"
            if prefix in self.instances:
                raise ValueError(
                    "Instance names must be distinct under the same parent"
                )
            self.instances.append(prefix)
        slots = self.slots(n, prefix)
        x = ox if root else ox + s * n.get("x", 0)
        y = oy if root else oy + s * n.get("y", 0)
        w, h = s * n.get("w", 0), s * n.get("h", 0)
        if min(x, y, w, h) < -0.001 or max(x + w, y + h) > 1000.001:
            raise ValueError("Keep layer bounds inside the artboard")
        alpha = parent_alpha
        if n.get("opacity", 1) != 1:
            alpha += "*" + number(n["opacity"])
        if "visible" in slots:
            alpha += "*" + slots["visible"]

        def pigment(p, tint=False):
            if p.get("kind") != "solid" or p.get("opacity", 1) != 1:
                raise ValueError("Use a solid fill or the mesh gradient")
            color = ink(p["color"])
            if tint and "color" in slots:
                color = f"art_mix({color},{ink(n['alternate'])},{slots['color']})"
            return (
                f"{color}.with_alpha(({alpha}).to_f32())" if alpha != "1.0" else color
            )

        fills, strokes = n.get("fills", []), n.get("strokes", [])
        if len(fills) > 1 or len(strokes) > 1:
            raise ValueError("Flatten paint stacks to one fill and one stroke")
        args = ",".join(map(number, (x, y, w, h)))
        key = '"art_' + re.sub("[^a-zA-Z0-9_]", "_", n["id"]) + '"'
        if fills and fills[0]["kind"] == "shader":
            if (
                strokes
                or n.get("radii")
                or any(k != "visible" for k in slots)
                or kind not in ("frame", "rect", "component", "instance")
            ):
                raise ValueError("Use a plain rectangular mesh layer")
            self.body.append(f"art_mesh(mut stage,f,{mesh(fills[0])},{args},{alpha})")
            self.effects.append("mesh_gradient")
        else:
            fill = pigment(fills[0], True) if fills else "ui.Color.clear()"
            stroke = pigment(strokes[0]["paint"]) if strokes else "ui.Color.clear()"
            weight = number(strokes[0].get("weight", 1) * s) if strokes else "0.0"
            if kind == "text":
                if strokes or not fills:
                    raise ValueError("Use filled text without outlines")
                data = n["text"]
                style = data.get("style", {})
                string = data.get("content", "")
                if data.get("runs") or style.get("italic"):
                    raise ValueError("Use a single upright style per text layer")
                if "number" in slots:
                    if string.count("{}") != 1:
                        raise ValueError("Place {} at the number in the text")
                    phrase = literal(string).replace(
                        "{}", "$" + "{" + slots["number"] + ".round().to_u64()}"
                    )
                elif "text" in slots:
                    options = [literal(v) for v in string.split("|")]
                    phrase = options[-1]
                    for i in reversed(range(len(options) - 1)):
                        phrase = f"if {slots['text']} < {i + 0.5} {{ {options[i]} }} else {{ {phrase} }}"
                else:
                    phrase = literal(string)
                align = {"left": "0.0", "center": "0.5", "right": "1.0"}[
                    data.get("align", style.get("align", "left"))
                ]
                size = number(style.get("font_size", 16) * s)
                self.body.append(
                    f"art_text(mut view,mut stage,f,{key},{phrase},{number(x)},{number(y)},{number(w)},{size},{face(style)},{fill},{align})"
                )
            elif kind in ("vector", "line"):
                if fills:
                    self.polygon(n["vector"], x, y, fill)
                if strokes:
                    self.path(n, x, y, stroke, weight, key)
                if not strokes and not fills:
                    raise ValueError("A path needs a stroke or fill")
            elif fills or strokes:
                radius = n.get("radii", 0)
                if isinstance(radius, list):
                    if len(set(radius[:4])) != 1:
                        raise ValueError("Use matching corner radii")
                    radius = radius[0]
                if kind == "ellipse":
                    if w != h:
                        raise ValueError("Use equal ellipse axes for a circle")
                    radius = w / (2 * s)
                span = number(w) + ("*" + slots["width"] if "width" in slots else "")
                self.body.append(
                    f"art_panel(mut stage,f,{number(x)},{number(y)},{span},{number(h)},{number(radius * s)},{fill},{stroke},{weight})"
                )
        for child in n["children"]:
            self.visit(child, x, y, prefix, alpha)

    def polygon(self, path, x, y, fill):
        # Bloodshot fills a convex fan. Reject unsupported contours instead of
        # bridging a hole or silently filling the inside of a concave boundary.
        pts = path["pts"]
        if len(pts) < 3 or path["verbs"] != [0] + [1] * (len(pts) - 1) + [4]:
            raise ValueError(
                "Use one closed polygon for a fill. Curves may be stroked."
            )
        sides = set()
        for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1], strict=True):
            for u, v in pts:
                cross = (x1 - x0) * (v - y0) - (y1 - y0) * (u - x0)
                if abs(cross) > 1e-7:
                    sides.add(cross > 0)
            if len(sides) > 1:
                raise ValueError("Split a concave or crossing fill into convex shapes")
        if not sides:
            raise ValueError("A filled polygon needs a nonzero area")
        points = ",".join(
            f"f.pt({number(x + self.scale * u)},{number(y + self.scale * v)})"
            for u, v in pts
        )
        self.body.append(f"stage.fill_polygon([{points}],{fill},1.0)")

    def path(self, n, x, y, stroke, weight, key):
        path = (
            n.get("vector")
            if n["kind"] == "vector"
            else {"verbs": [0, 1], "pts": [[0, 0], [n.get("w", 0), n.get("h", 0)]]}
        )
        if not path or float(weight) <= 0:
            raise ValueError("Expected a vector with a visible stroke")
        points = iter(path["pts"])

        def point():
            p = next(points, None)
            if not p:
                raise ValueError("Truncated vector")
            return (
                f"f.pt({number(x + self.scale * p[0])},{number(y + self.scale * p[1])})"
            )

        ident = "path" + str(len(self.body))
        style = ident + "_style"
        self.body.extend(
            [
                f"let {ident} = bloodshot.Sketch.new()",
                f"let {style} = ui.canvas.StrokeStyle {{ ink: {stroke}, width: ({weight}*f.scale).to_f32() }}",
            ]
        )
        a = start = None
        for v in path["verbs"]:
            if v == 0:
                a = start = point()
                continue
            if not a or v not in (1, 2, 3, 4):
                raise ValueError(
                    "Expected a move and line, quadratic, cubic or close verbs"
                )
            args = [a, start] if v == 4 else [a] + [point() for _ in range(v)]
            call = {1: "line", 2: "bezier", 3: "cubic", 4: "line"}[v]
            pts = ",".join(args)
            if v == 3:
                pts = "[" + pts + "]"
            if v != 4 or a != start:
                self.body.append(f"{ident}.{call}({pts},{style})")
            a = args[-1]
        if next(points, None) is not None:
            raise ValueError("Unconsumed vector coordinates")
        self.body.append(
            'view.canvas("${f.name}.'
            + key.strip('"')
            + '",ui.Size { w: stage.canvas.w,h: stage.canvas.h },{ mut c, _ => let _ = bloodshot.paint_sketch('
            + ident
            + ",mut c) })"
        )

    def compile(self, subject, header):
        code = [
            header,
            "namespace bloodshot.pulse",
            "@motion {",
            '    styles "3b1b", "welch"',
            "    bounds box(0, 0, 1000, 1000)",
        ]
        if not self.controls:
            self.controls["visible"] = ("visible", 1, 1)
        for k, (_, limit, initial) in self.controls.items():
            code.append(f"    inputs({k} = control(0, {limit}, {initial}))")
        code.extend(
            [
                "}",
                "",
                "pub fn paint_"
                + subject
                + "(mut view: ui.View<bloodshot.PreviewMsg>, mut stage: bloodshot.Stage, f: ShotFrame, a: Controls_"
                + subject
                + ") {",
            ]
        )
        if self.controls == {"visible": ("visible", 1, 1)}:
            code.append("    if a.visible < 0.5 { return }")
        return "\n".join(code + ["    " + s for s in self.body] + ["}"]) + "\n"
