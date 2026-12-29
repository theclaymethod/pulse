"""The same geographic and graph invariants apply to both Pulse front ends."""
from __future__ import annotations

import sys
from collections.abc import Callable

from . import syntax as s

# Longitudes may extend past the seam internally. Authored bounds never do.
REGIONS = {
    "world": (-180, -90, 180, 90),
    "north_america": (-170, 5, -50, 83),
    "europe": (-25, 34, 45, 72),
    "east_asia": (95, 5, 155, 60),
    "pacific": (118, -12, 261, 78),
}
ROUTE_STYLES = ("primary", "secondary")


def _number(value):
    return type(value) in (int, float) and abs(value) <= sys.float_info.max


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def check_map(card: dict, error: Callable[[str, str], None]) -> None:
    """Report errors at relative card paths, also used to select source spans."""
    region = card.get("region")
    if isinstance(region, list):
        if len(region) != 4 or not all(map(_number, region)):
            error("region", "expected [west, south, east, north] in degrees")
        else:
            west, south, east, north = region
            if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
                error("region", "require -180 <= west < east <= 180 and -90 <= south < north <= 90")
    elif not isinstance(region, str) or region not in REGIONS:
        error("region", f"expected {', '.join(REGIONS)} or [west, south, east, north]")

    def rows(name, fields):
        values = card.get(name)
        if not isinstance(values, list) or (name == "hubs" and not values):
            error(name, "expected a nonempty hub array" if name == "hubs" else "expected a route array")
            return
        for i, row in enumerate(values):
            path = f"{name}[{i}]"
            if not isinstance(row, dict):
                error(path, "expected an object")
                continue
            for key in row.keys() - fields:
                error(f"{path}.{key}", "unknown map field")
            yield path, row

    ids = set()
    for path, hub in rows("hubs", {"id", "label", "lat", "lon", "highlight"}):
        name = hub.get("id")
        if not _text(name):
            error(path + ".id", "expected a nonempty hub ID")
        elif name in ids:
            error(path + ".id", f"duplicate hub ID {name!r}")
        else:
            ids.add(name)
        if not _text(hub.get("label")):
            error(path + ".label", "expected a nonempty hub label")
        for key, limit in (("lat", 90), ("lon", 180)):
            x = hub.get(key)
            if not _number(x) or abs(x) > limit:
                error(f"{path}.{key}", f"expected {key} in [-{limit}, {limit}] degrees")
        if type(hub.get("highlight", False)) is not bool:
            error(path + ".highlight", "expected a boolean")

    pairs = set()
    for path, route in rows("routes", {"from", "to", "label", "value", "style"}):
        for key in ("from", "to"):
            name = route.get(key)
            if not _text(name) or name not in ids:
                error(f"{path}.{key}", f"unknown hub ID {name!r}")
        if all(_text(route.get(k)) for k in ("from", "to")):
            pairs.add((route["from"], route["to"]))
        if "label" in route and not _text(route["label"]):
            error(path + ".label", "expected a nonempty route label")
        if "value" in route and not _number(route["value"]):
            error(path + ".value", "expected a finite number")
        if route.get("style", "primary") not in ROUTE_STYLES:
            error(path + ".style", "expected primary or secondary")

    if "focus" in card:
        focus = card["focus"]
        if not (isinstance(focus, list) and len(focus) == 2 and all(map(_text, focus)) and tuple(focus) in pairs):
            error("focus", "expected [from, to] naming a declared route")
    for key in ("title", "unit", "source", "callout"):
        if key in card and not _text(card[key]):
            error(key, "expected nonempty text")


def lower_map(checker, node: s.Pulse, props: dict, card: dict) -> None:
    """Lower positional hub coordinates and named route options to the JSON shape."""
    spans = {}
    card.update(hubs=[], routes=[])

    def name(item):
        if isinstance(item, s.Ref) and len(item.path) == 1:
            return item.path[0]
        if isinstance(item, s.Str):
            return item.value
        checker.err("E0105", "expected an identifier or string", item.span)
        return ""

    def degrees(item):
        value = checker.number(item)
        if value and value.unit:
            checker.err("E0105", "coordinates take plain degrees", item.span)
        return value.value if value else None

    for prop in props.get("region", []):
        spans["region"] = prop.span
        if len(prop.items) == 1:
            item = prop.items[0]
            card["region"] = [degrees(v) for v in item.items] if isinstance(item, s.Tup) else name(item)
    for prop in props.get("hub", []):
        items = prop.items
        if not (len(items) in (3, 4) and isinstance(items[2], s.Tup) and len(items[2].items) == 2
                and (len(items) == 3 or name(items[3]) == "highlight")):
            checker.err("E0105", 'write hub id "Label" (lat, lon) [highlight]', prop.span)
            continue
        lat, lon = map(degrees, items[2].items)
        spans[f"hubs[{len(card['hubs'])}]"] = prop.span
        hub = dict(id=name(items[0]), label=checker.text(items[1], 4, "hub label"), lat=lat, lon=lon)
        if len(items) == 4:
            hub["highlight"] = True
        card["hubs"].append(hub)
    for key in ("route", "focus"):
        for prop in props.get(key, []):
            items = prop.items
            if len(items) < 3 or not isinstance(items[1], s.Arrow) or (key == "focus" and len(items) != 3):
                checker.err("E0105", f"write {key} origin -> destination", prop.span)
                continue
            a, b = name(items[0]), name(items[2])
            if key == "focus":
                spans[key] = prop.span
                card[key] = [a, b]
                continue
            spans[f"routes[{len(card['routes'])}]"] = prop.span
            route = {"from": a, "to": b}
            for opt in items[3:]:
                if not isinstance(opt, s.Named) or opt.name not in ("label", "value", "style") or opt.name in route:
                    checker.err("E0105", 'use label="Text", value=m.metric or style=secondary once each', opt.span)
                elif opt.name == "style":
                    route["style"] = name(opt.value)
                elif opt.name == "label":
                    route["label"] = checker.text(opt.value, 5, "route label")
                elif (value := checker.number(opt.value)) is not None:
                    if value.prov != "verified":
                        checker.err("E0308", "route value requires verified evidence", opt.span)
                    else:
                        checker.show(opt.value, value, "route value")
                        route["value"] = value.value
                        if value.unit and card.setdefault("unit", value.unit) != value.unit:
                            checker.err("E0305", "route units must match", opt.span)
            card["routes"].append(route)

    def report(path, message):
        checker.err("E0105", f"{path}: {message}", spans.get(path.split(".")[0], node.span))

    check_map(card, report)
