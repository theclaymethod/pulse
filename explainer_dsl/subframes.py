"""Static types for the small, closed drawing language on studio surfaces."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, TypeAlias

from . import syntax as s

if TYPE_CHECKING:
    from .checker import Checker


# The JSON tree consists of constants, clock references and prefix operations.
Signal: TypeAlias = float | str | list["Signal"]


@dataclass(frozen=True)
class Subframe:
    kind: str
    options: dict[str, Signal]


PARAMETERS = {
    "matrix_mul": ("size",),
    "tensor_slice": ("size",),
    "memory_banks": ("banks", "bank_bytes"),
    "glyph_tiles": ("mode", "tile"),
    "bitstream": ("header",),
    "hex_stream": ("header",),
    "shader_graph": ("passes",),
    "code_trace": ("lines",),
    "spark_telemetry": ("metric",),
    "custom_canvas": ("grid", "bars", "nodes"),
}
BOUNDS = {
    "banks": (1, 256),
    "bank_bytes": (1, 2**24),
    "tile": (0, 255),
    "size": (2, 12),
    "grid": (2, 32),
    "rate": (0.05, 32),
    "phase": (0, 1),
}
ENUMS = {
    "mode": ("frame", "patch", "pack", "atlas", "assemble", "palette", "scan"),
    "metric": ("wave", "latency", "tokens"),
}


def scalar(check: Checker, node: s.Expr) -> float | None:
    value = check.number(node)
    if not value:
        return None
    if value.prov != "const":
        check.ground(node, value, "subframe")
    if value.unit or not math.isfinite(value.value):
        check.err("E0904", "expected a finite, unitless number", node.span)
        return None
    return value.value


def expression(check: Checker, node: s.Expr, depth: int = 0) -> Signal:
    """Lower to data, never JavaScript. Division by a varying signal is undefined at its zeros."""
    if depth > 16:
        check.err("E0904", "subframe expression exceeds 16 levels", node.span)
        return 0
    if isinstance(node, s.Ref) and node.path in (("t",), ("u",)):
        return node.path[0]
    if isinstance(node, s.Bin):
        a = expression(check, node.left, depth + 1)
        b = expression(check, node.right, depth + 1)
        if node.op == "/" and (not isinstance(b, (int, float)) or b == 0):
            check.err("E0904", "divide only by a nonzero constant", node.right.span)
        return [node.op, a, b]
    if isinstance(node, s.Call):
        if node.name in ("sin", "cos", "abs", "fract") and len(node.args) == 1:
            return [node.name, expression(check, node.args[0], depth + 1)]
        check.err("E0904", "use sin, cos, abs or fract with one argument", node.span)
        return 0
    return scalar(check, node) or 0


def _sequence(check: Checker, name: str, node: s.Expr) -> list:
    lo, hi = {"lines": (2, 7), "passes": (2, 4), "bars": (1, 32), "nodes": (1, 24)}[name]
    if not isinstance(node, s.Tup) or not lo <= len(node.items) <= hi:
        check.err("E0904", f"{name} needs a list of {lo}..{hi} entries", node.span)
        return []
    if name in ("lines", "passes"):
        return [_text(check, name, item, 32 if name == "lines" else 16) for item in node.items]
    if name == "bars":
        return [expression(check, item) for item in node.items]
    points = []
    for item in node.items:
        if isinstance(item, s.Tup) and len(item.items) == 2:
            points.append([expression(check, coord) for coord in item.items])
        else:
            check.err("E0904", "each node needs (x, y)", item.span)
    return points


def _text(check: Checker, name: str, item: s.Expr, limit: int) -> str:
    if isinstance(item, s.Str) and 0 < len(item.value.strip()) <= limit and item.value.isprintable():
        return item.value
    check.err("E0904", f"{name} needs quoted text of 1..{limit} characters", item.span)
    return ""


def subframe(check: Checker, node: s.Expr) -> Subframe | None:
    if not isinstance(node, s.Call) or node.name not in PARAMETERS:
        check.err("E0904", f"expected a subframe call such as {', '.join(PARAMETERS)}", node.span)
        return None
    keys = (*PARAMETERS[node.name], "rate", "phase")
    values = {}
    for i, arg in enumerate(node.args):
        if isinstance(arg, s.Named) and arg.name in keys:
            key, item = arg.name, arg.value
        elif not isinstance(arg, s.Named) and i < len(PARAMETERS[node.name]):
            key, item = keys[i], arg
        else:
            check.err("E0904", f"{node.name} takes options {', '.join(keys)}", arg.span)
            continue
        if key in values:
            check.err("E0102", f"duplicate subframe option {key}", arg.span)
            continue
        if key in BOUNDS:
            n = scalar(check, item)
            low, high = BOUNDS[key]
            integer = key not in ("rate", "phase")
            if n is None or not low <= n <= high or (integer and not n.is_integer()):
                kind = "an integer" if integer else "a number"
                check.err("E0904", f"{key} needs {kind} in {low}..{high}", item.span)
            values[key] = n
        elif key in ENUMS:
            values[key] = check.word(item, ENUMS[key], key)
        elif key == "header":
            values[key] = _text(check, key, item, 8)
        else:
            values[key] = _sequence(check, key, item)
    if node.name == "custom_canvas" and not ("bars" in values or "nodes" in values):
        check.err("E0904", "custom_canvas needs bars or nodes", node.span)
    return Subframe(node.name, values)
