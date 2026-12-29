"""Offline equirectangular projection with a movable date line and spherical routes."""
from __future__ import annotations

import json
import math
from functools import cache
from html import escape
from pathlib import Path

from .maps import REGIONS
from .motifs import motif_for
from .motifs.base import anim, appear, drawn
from .styles import STYLES


@cache
def _land():
    # Public domain Natural Earth 1:110m land, rounded to .001 degree.
    rings = json.loads(Path(__file__).with_name("ne_110m_land.json").read_text())
    return "".join("M" + " ".join(f"{x},{y}" for x, y in ring) + "Z" for ring in rings)


def great_circle(a, b):
    """Sample the shorter arc in its 3D plane, unwrapping longitude as we go."""
    def vector(hub):
        lon, lat = map(math.radians, (hub["lon"], hub["lat"]))
        return math.cos(lat)*math.cos(lon), math.cos(lat)*math.sin(lon), math.sin(lat)

    u, v = vector(a), vector(b)
    dot = sum(x*y for x, y in zip(u, v))
    tangent = [y - dot*x for x, y in zip(u, v)]
    length = math.hypot(*tangent)
    angle = math.atan2(length, dot)
    if length < 1e-12:
        # At antipodes there is no unique shortest arc. Use a stable meridian.
        i = min(range(3), key=lambda j: abs(u[j]))
        tangent = [(j == i) - u[i]*x for j, x in enumerate(u)]
        length = math.hypot(*tangent)
    prev = a["lon"]
    for i in range(97):
        t = angle*i/96
        x, y, z = (p*math.cos(t) + q*math.sin(t)/length for p, q in zip(u, tangent))
        lon = math.degrees(math.atan2(y, x))
        prev += (lon - prev + 180) % 360 - 180
        yield prev, math.degrees(math.atan2(z, math.hypot(x, y)))


def render_map_svg(card, width, height, animate, *, palette, style):
    region = card["region"]
    west, south, east, north = REGIONS[region] if isinstance(region, str) else region
    cx, cy = (west + east)/2, (south + north)/2
    # True scale at the central parallel. Keep the same scale in both axes.
    parallel = max(.25, math.cos(math.radians(cy)))
    sy = min(width/((east-west)*parallel), height/(north-south))
    sx = sy*parallel
    w, h = (east-west)*sx, (north-south)*sy

    def point(lon, lat):
        return (lon-west)*sx, (north-lat)*sy

    def centered(lon):
        return cx + (lon-cx+180) % 360 - 180

    motif = motif_for(style)
    sea = palette.get("sea", palette["paper"])
    land = palette.get("land", palette["rule"])
    coast = palette.get("coast", palette["grey"])
    ink = palette["ink"]
    font = STYLES[style].font if style else "Helvetica,Arial,sans-serif"
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:.3f} {h:.3f}" '
             f'width="{width}" height="{height}" overflow="hidden" font-family="{font}">',
             f'<svg width="{w}" height="{h}" overflow="hidden">',
             f'<rect width="{w}" height="{h}" fill="{sea}"/>']
    for offset in (0, 360) if east > 180 else (0,):
        x, y = point(offset, 0)
        parts.append(f'<path d="{_land()}" fill="{land}" fill-rule="evenodd" stroke="{coast}" '
                     f'stroke-width="1.6" vector-effect="non-scaling-stroke" '
                     f'transform="translate({x} {y}) scale({sx} {-sy})"/>')
    step = 30 if east-west > 200 else 10 if east-west > 55 else 5
    grid = "".join(f"M{point(lon, 0)[0]:.2f} 0v{h}" for lon in range(-180, 361, step) if west < lon < east)
    grid += "".join(f"M0 {point(0, lat)[1]:.2f}h{w}" for lat in range(-90, 91, step) if south < lat < north)
    parts.append(f'<path d="{grid}" stroke="{coast}" opacity=".32" stroke-width="1.3"/>')

    hubs = {hub["id"]: hub for hub in card["hubs"]}
    pins = {key: point(centered(hub["lon"]), hub["lat"]) for key, hub in hubs.items()}
    focus = card.get("focus", [])
    size = min(35, max(22, min(width*.041, height*.063)))
    occupied = [(x-21, y-21, x+21, y+21) for x, y in pins.values()]
    labels = []
    readings = []

    def label(x, y, text, color, delay, *, route=False, below=False):
        if not (0 <= x <= w and 0 <= y <= h):
            return
        fs = min(size, w*.88/(.62*len(text)))
        tw, th = min(w, fs*(.61*len(text)+.82)), fs*1.48
        choices = (-2.6, 2.6, -4.4, 4.4, -6, 6) if route else (1.65, -1.65, 3.2, -3.2)

        def candidates():
            for dy in choices:
                top = max(0, min(h-th, y + dy*fs*(-1 if below else 1) - th/2))
                for dx in (0, -.28, .28, -.55, .55):
                    left = max(0, min(w-tw, x+tw*(dx-.5)))
                    overlaps = sum(left < r and left+tw > l and top < b and top+th > t
                                   for l, t, r, b in occupied)
                    yield overlaps, left, top

        _, left, top = min(candidates(), key=lambda c: c[0])
        occupied.append((left, top, left+tw, top+th))
        pin = motif.map_pin(left, top, tw, th, color) if route else ""
        leader = min(max(x, left+6), left+tw-6)
        line = f'<path d="M{x} {y}L{leader} {top if top > y else top+th}" stroke="{color}" stroke-width="2.5"/>'
        halo = "" if pin else f'stroke="{sea}" stroke-width="8" paint-order="stroke" stroke-linejoin="round"'
        copy = (f'<text x="{left+tw/2}" y="{top+th/2+fs*.34}" text-anchor="middle" '
                f'font-size="{fs}" font-weight="700" fill="{ink}" {halo}>{escape(text)}</text>')
        labels.append(appear(line + pin + copy, delay, animate))

    for i, route in enumerate(card["routes"]):
        a, b = route["from"], route["to"]
        active = focus == [a, b] if focus else route.get("style") != "secondary"
        color = palette["accent"] if active else palette["ok"]
        arc = list(great_circle(hubs[a], hubs[b]))
        lon, lat = arc[len(arc)//2]
        shift = centered(lon)-lon
        delay = .12 + min(.56, i*.18)
        # Translate the continuous path as a whole. The viewport clips both
        # copies at the seam, preserving dash progress across the date line.
        for offset in (shift-360, shift, shift+360):
            points = [point(px+offset, py) for px, py in arc]
            if max(x for x, _ in points) < 0 or min(x for x, _ in points) > w:
                continue
            occupied.extend((x-9, y-9, x+9, y+9) for x, y in points[::3])
            path = "M" + " ".join(f"{x:.2f},{y:.2f}" for x, y in points)
            parts.append(drawn(path, color, 8 if active else 5, animate, delay=delay, dur=1.04))
        text = route.get("label", "")
        if "value" in route:
            value = route["value"]
            shown = f"{int(value):,}" if value == int(value) else str(value)
            text = " ".join(filter(None, (text, shown, card.get("unit"))))
        if text:
            readings.append((*point(centered(lon), lat), text, color, delay+.57, not active))

    for key, (x, y) in pins.items():
        hub = hubs[key]
        hot = hub.get("highlight") or key in focus
        color = palette["accent"] if hot else ink
        if animate and hot:
            pulse = anim("hubPulse", 1.35, .12)
            parts.append(f'<circle cx="{x}" cy="{y}" r="16" fill="none" stroke="{color}" stroke-width="3" '
                         f'style="transform-origin:{x}px {y}px;{pulse}"/>')
        parts.append(f'<circle cx="{x}" cy="{y}" r="13" stroke="{color}" stroke-width="4" fill="{sea}"/>'
                     f'<circle cx="{x}" cy="{y}" r="7" fill="{color}"/>')
        label(x, y, hub["label"], color, .07, below=bool(readings) and y < h/2)
    for x, y, text, color, delay, below in readings:
        label(x, y, text, color, delay, route=True, below=below)
    return "".join(parts + labels) + "</svg></svg>"
