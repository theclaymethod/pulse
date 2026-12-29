"""Checked optics, particle fields and independent Welch clocks."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from . import syntax as s
from .subframes import expression

if TYPE_CHECKING:
    from .checker import Checker

CINEMA_PROPS = ("cinema_post", "particle_field", "sim_clock", "dust_clock")
OPTICS = {
    "motion_blur": (("amount", 0.5, 0, 2),),
    "dof": (("focus", 20, 0.1, 1000), ("aperture", 0.45, 0, 2), ("anamorphic", 1, 0.25, 4)),
    "bloom": (("threshold", 0.65, 0, 16), ("intensity", 0.45, 0, 4)),
    "halation": (("amount", 0.3, 0, 2),),
    "grain": (("amount", 0.025, 0, 0.2),),
}
MODES = ("chalk_wake", "data_flow", "dust_drift")
NAMED_CINEMA_CALLS = (*OPTICS, "rack_focus")


def _options(check: Checker, values: tuple[s.Item, ...], keys: tuple[str, ...]) -> dict:
    """Collect the existing positional and named call forms."""
    result = {}
    positional = iter(keys)
    for item in values:
        if isinstance(item, s.Named):
            key, value = item.name, item.value
        else:
            key, value = next(positional, None), item
        if key not in keys:
            check.err("E0905", f"expected options {', '.join(keys)}", item.span)
        elif key in result:
            check.err("E0102", f"duplicate {key}", item.span)
        else:
            result[key] = value
    return result


def _number(check: Checker, arg: s.Item, key: str, low: float, high: float, *,
            rate: bool = False, integer: bool = False) -> float:
    if isinstance(arg, s.Num) and arg.unit == "x" and rate:
        arg = s.Num(arg.value, "", arg.span)
    value = check.number(arg)
    if (value and value.prov == "const" and not value.unit and math.isfinite(value.value)
            and low <= value.value <= high and (not integer or value.value.is_integer())):
        return value.value
    kind = "an integer" if integer else "a constant multiplier" if rate else "a constant number"
    check.err("E0905", f"{key} needs {kind} in {low}..{high}", arg.span)
    return low


def _off(items: tuple[s.Item, ...]) -> bool:
    return len(items) == 1 and isinstance(items[0], s.Ref) and items[0].path == ("off",)


def _focus(check: Checker, arg: s.Item) -> dict:
    if isinstance(arg, s.Call) and arg.name == "rack_focus":
        opts = _options(check, arg.args, ("from", "to", "start", "end"))
        if not {"from", "to"} <= opts.keys():
            check.err("E0905", "rack_focus needs from and to distances", arg.span)
        rack = {key: _number(check, opts[key], key, low, high) if key in opts else default
                for key, default, low, high in (("from", 20, 0.1, 1000), ("to", 20, 0.1, 1000),
                                                 ("start", 0, 0, 1), ("end", 1, 0, 1))}
        if rack["start"] >= rack["end"]:
            check.err("E0905", "rack_focus end must follow start", arg.span)
        return {"rack": rack}
    signal = expression(check, arg)
    if isinstance(signal, (int, float)) and not 0.1 <= signal <= 1000:
        check.err("E0905", "focus distance must be in 0.1..1000 world units", arg.span)
    return {"signal": signal}


def optics(check: Checker, prop: s.Prop) -> dict | None:
    if _off(prop.items):
        return None
    result = {}
    for arg in prop.items:
        if isinstance(arg, s.Call) and arg.name in OPTICS:
            name, args = arg.name, arg.args
        elif isinstance(arg, s.Ref) and arg.path in (("motion_blur",), ("halation",)):
            name, args = arg.path[0], ()
        else:
            check.err("E0905", f"cinema_post accepts {', '.join(OPTICS)}", arg.span)
            continue
        if name in result:
            check.err("E0102", f"duplicate {name}", arg.span)
            continue
        spec = OPTICS[name]
        options = _options(check, args, tuple(entry[0] for entry in spec))
        values = {}
        for key, default, low, high in spec:
            if key == "focus":
                values[key] = _focus(check, options[key]) if key in options else {"signal": default}
            else:
                values[key] = _number(check, options[key], key, low, high) if key in options else default
        result[name] = values
    return result


def particle_field(check: Checker, prop: s.Prop) -> dict | None:
    if _off(prop.items):
        return None
    spec = (("count", 24000, 1, 150000), ("seed", 1, 0, 2**32 - 1),
            ("size", 0.017, 0.001, 0.15), ("intensity", 0.8, 0, 4))
    opts = _options(check, prop.items, ("count", "mode", "seed", "size", "intensity"))
    values = {}
    for key, default, low, high in spec:
        integer = key in ("count", "seed")
        value = _number(check, opts[key], key, low, high, integer=integer) if key in opts else default
        values[key] = int(value) if integer else value
    values["mode"] = check.word(opts["mode"], MODES, "particle mode") if "mode" in opts else "dust_drift"
    return values


def sim_clock(check: Checker, prop: s.Prop) -> dict:
    keys = ("particles",) if prop.name == "dust_clock" else ("geometry", "particles")
    options = _options(check, prop.items, keys)
    if not prop.items:
        check.err("E0905", f"{prop.name} needs {', '.join(keys)}", prop.span)
    return {key: _number(check, item, key, 0, 32, rate=True) for key, item in options.items()}
