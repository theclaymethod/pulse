"""Draw Beat Hand, the comic lettering behind `style "xkcd"`, from single pen strokes.

    uv run --with fonttools --with brotli --with shapely tools/hand_font.py

Glyphs are skeletons on a grid where the baseline is 0 and capitals reach 100. Every letter is
drawn three times and `calt` cycles through the takes, so a repeated letter is never a stamp.
"""
from __future__ import annotations

import math
import random
from pathlib import Path

from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from shapely import union_all
from shapely.geometry import LineString, Point, Polygon
from shapely.geometry.polygon import orient

OUT = Path(__file__).resolve().parents[1] / "explainer_dsl/faces/hand.woff2"
SCALE, WIDEN, PEN, TAKES = 7.0, 1.17, 10.0, 3
BOWL_P = "~8 99 36 99 50 76 38 50 9 46"
ROUND_A = "~42 50 28 62 10 48 8 18 22 0 38 16 43 46"
RIGHT_BOWL = "~8 38 24 60 44 46 44 14 26 0 8 14"
RING_O = "o33 100 11 82 6 42 20 5 42 1 60 24 61 64 50 92"

# width | strokes. "~" smooths a stroke, "o" closes it into a ring, "." drops a dot, anything else keeps its corners.
GLYPHS = {
    "A": (64, "3 0 31 101 61 0", "13 35 51 36"), "B": (56, "8 0 8 100", "~8 99 34 99 46 80 36 58 10 53", "~10 53 40 52 53 28 38 3 7 1"),
    "C": (60, "~56 84 42 99 22 95 7 70 6 35 20 6 40 1 58 14"), "D": (62, "8 1 9 99", "~6 99 34 95 57 66 55 32 34 5 6 1"),
    "E": (54, "9 100 8 1 51 3", "8 53 43 54", "8 99 50 98"), "F": (50, "9 0 9 99 50 98", "9 52 42 53"),
    "G": (66, "~57 84 42 99 22 95 7 70 6 35 20 6 40 1 57 12 59 40", "60 43 36 42"), "H": (63, "8 0 8 100", "55 0 56 100", "8 51 56 52"),
    "I": (18, "9 0 9 100"), "J": (48, "~40 100 40 60 39 25 26 2 10 4 3 20"), "K": (59, "8 0 8 100", "54 99 9 44", "22 58 57 0"),
    "L": (49, "9 100 8 1 48 3"), "M": (77, "6 0 12 100 38 30 64 100 71 0"), "N": (64, "8 0 9 100 55 1 56 100"), "O": (68, RING_O),
    "P": (55, "8 0 9 99", BOWL_P), "Q": (68, RING_O, "40 26 66 -8"), "R": (59, "8 0 9 99", BOWL_P, "26 47 56 0"),
    "S": (54, "~49 86 34 99 14 92 10 70 28 54 46 38 44 12 24 0 4 13"), "T": (58, "2 99 56 98", "29 98 29 0"),
    "U": (62, "~8 100 7 60 9 22 26 1 46 8 55 35 55 100"), "V": (60, "3 100 30 0 58 100"), "W": (84, "3 100 22 1 42 78 62 1 81 100"),
    "X": (58, "5 100 54 0", "53 100 4 0"), "Y": (58, "3 100 29 48 56 100", "29 48 28 0"), "Z": (57, "5 98 51 98 4 2 54 3"),
    "a": (52, ROUND_A, "43 60 44 2"), "b": (52, "8 100 8 1", RIGHT_BOWL), "c": (47, "~42 50 26 62 9 44 8 16 24 0 43 10"),
    "d": (52, "43 100 44 1", "~43 40 28 61 9 46 8 16 24 0 43 16"), "e": (50, "~8 32 28 32 43 36 36 58 20 62 7 38 10 10 26 0 44 10"),
    "f": (37, "~38 94 24 101 16 84 16 50 16 0", "3 56 34 57"), "g": (52, "~42 50 28 62 10 48 8 22 22 4 38 18 43 46", "~43 60 44 10 40 -22 22 -30 6 -20"),
    "h": (50, "8 100 8 0", "~8 36 24 60 40 50 42 28 42 0"), "i": (18, "9 60 9 0", ".9 84"), "j": (24, "~16 60 16 0 12 -24 0 -28", ".16 84"),
    "k": (45, "8 100 8 0", "38 60 9 26", "18 34 42 0"), "l": (18, "9 100 9 0"),
    "m": (68, "8 60 8 0", "~8 38 20 60 32 50 34 28 34 0", "~34 38 46 60 58 50 60 28 60 0"), "n": (50, "8 60 8 0", "~8 36 24 60 40 50 42 28 42 0"),
    "o": (50, "o25 62 9 46 9 15 24 0 40 12 42 42"), "p": (52, "8 60 7 -30", RIGHT_BOWL), "q": (52, ROUND_A, "43 60 44 -30"),
    "r": (36, "8 60 8 0", "~8 32 18 54 34 58"), "s": (44, "~38 52 22 62 9 50 20 34 36 22 32 3 18 -1 4 9"),
    "t": (38, "~17 92 16 40 20 6 36 2", "3 62 34 62"), "u": (50, "~7 60 8 20 20 0 36 10 42 36", "42 60 43 0"), "v": (44, "3 60 22 0 42 60"),
    "w": (64, "3 60 17 0 32 48 47 0 61 60"), "x": (44, "4 60 40 0", "39 60 3 0"), "y": (46, "4 60 22 8", "42 60 22 8 8 -30"), "z": (46, "5 60 39 60 4 1 41 1"),
    "0": (56, "o28 100 9 78 7 34 20 3 37 2 49 33 48 74"), "1": (56, "15 80 31 100 31 0"),
    "2": (56, "~8 78 18 98 38 98 48 78 38 50 20 24 5 2", "5 2 52 3"), "3": (56, "~8 90 28 101 46 84 38 58 20 53", "~20 53 44 48 50 22 32 0 5 9"),
    "4": (56, "39 0 39 100 4 32 55 33"), "5": (56, "48 98 13 97 10 56", "~10 56 30 64 48 46 46 16 26 0 5 9"),
    "6": (56, "~44 97 20 78 7 42 10 10 28 0 46 12 46 38 30 52 9 34"), "7": (56, "5 98 50 98 20 0"),
    "8": (56, "o29 53 11 67 12 89 30 100 46 88 44 67 29 53 9 35 10 9 30 0 49 11 48 36"),
    "9": (56, "~48 70 34 50 14 56 8 78 22 99 42 94 48 70", "~48 74 46 36 34 0"),
    ".": (19, ".9 3"), ",": (19, "11 6 4 -14"), "!": (20, "10 100 10 30", ".10 3"), "?": (48, "~6 82 20 101 40 92 40 68 24 50 22 30", ".22 3"),
    ":": (19, ".9 50", ".9 5"), ";": (19, ".10 50", "11 6 4 -14"), "'": (16, "8 101 7 78"), '"': (29, "8 101 7 78", "20 101 19 78"),
    "-": (40, "4 42 34 43"), "–": (62, "4 42 56 43"), "−": (56, "6 44 50 45"), "+": (56, "5 44 50 45", "28 67 28 22"), "=": (56, "6 58 50 59", "6 32 50 33"),
    "×": (50, "9 62 41 26", "41 62 9 26"), "±": (56, "6 54 50 55", "28 76 28 33", "6 12 50 13"), "/": (44, "4 -8 38 104"), "\\": (44, "4 104 38 -8"),
    "(": (31, "~26 108 10 80 8 30 26 -10"), ")": (31, "~5 108 21 80 23 30 5 -10"), "[": (30, "26 106 8 106 8 -8 26 -8"), "]": (30, "4 106 22 106 22 -8 4 -8"),
    "%": (80, "o18 98 7 84 13 66 26 74 27 90", "64 100 16 0", "o62 34 51 20 57 2 70 10 71 26"),
    "*": (42, "21 100 20 60", "4 90 37 70", "38 91 4 69"), "&": (70, "~62 48 50 12 28 0 8 12 12 38 36 66 34 92 20 98 12 80 26 50 64 0"),
    "#": (64, "22 98 14 2", "48 98 40 2", "4 66 60 67", "2 34 58 35"), "$": (54, "~49 80 34 92 14 86 10 68 28 52 46 38 44 16 24 8 4 18", "29 108 27 -8"),
    "<": (50, "42 76 6 45 43 14"), ">": (50, "7 76 43 45 6 14"), "~": (56, "~5 38 16 52 30 44 40 36 51 50"), "_": (56, "2 -8 54 -8"), "|": (18, "9 112 9 -14"),
    "^": (44, "6 72 22 100 38 72"), "`": (24, "6 100 16 82"), "{": (34, "~28 108 16 100 18 66 6 50 18 34 16 0 28 -8"), "}": (34, "~6 108 18 100 16 66 28 50 16 34 18 0 6 -8"),
    "@": (84, "~58 60 42 68 28 50 32 28 48 30 58 62", "~58 62 58 32 72 32 78 56 64 92 34 94 8 66 10 24 36 0 68 8"),
    "…": (57, ".9 3", ".28 3", ".47 3"), "‘": (16, "10 100 7 80"), "’": (16, "9 101 5 80"), "“": (29, "10 100 7 80", "22 100 19 80"), "”": (29, "9 101 5 80", "21 101 17 80"),
    "•": (30, ".15 45"), "°": (34, "o17 100 7 86 17 72 28 86"), "Δ": (66, "4 1 33 99 62 1 4 1"), "→": (82, "4 45 74 46", "54 68 76 46 55 24"),
    "←": (82, "78 45 8 46", "28 68 6 46 27 24"), "µ": (50, "~7 60 8 20 20 0 36 10 42 36", "42 60 43 0", "7 60 6 -28"),
}
ALIASES = {0x3BC: "µ", 0xA0: "space", 0x2010: "-", 0x2011: "-", 0x2202: "d"}


def smooth(points, steps=9, ring=False):
    padded = [points[-1], *points, points[0], points[1]] if ring else [points[0], *points, points[-1]]
    found = [points[0]]
    for p, a, b, q in zip(padded, padded[1:], padded[2:], padded[3:]):
        for i in range(1, steps + 1):
            t = i / steps
            found.append(tuple(.5 * (2 * a[k] + (b[k] - p[k]) * t + (2 * p[k] - 5 * a[k] + 4 * b[k] - q[k]) * t * t
                                     + (3 * a[k] - p[k] - 3 * b[k] + q[k]) * t ** 3) for k in (0, 1)))
    return found


def corners(points, spacing=9.0):
    """Each side bows a little, the way a quick straight stroke does."""
    found = [points[0]]
    for a, b in zip(points, points[1:]):
        length = math.dist(a, b)
        count = max(2, round(length / spacing))
        bow = length * .012
        for i in range(1, count + 1):
            t = i / count
            lift = bow * math.sin(math.pi * t)
            found.append((a[0] + (b[0] - a[0]) * t - (b[1] - a[1]) / length * lift, a[1] + (b[1] - a[1]) * t + (b[0] - a[0]) / length * lift))
    return found


def draw(char: str, take: int):
    rng = random.Random(f"{char}{take}")
    width, *strokes = GLYPHS[char]
    turn, drop = math.radians(rng.uniform(-1.6, 1.6)), rng.uniform(-1.6, 1.6)
    shapes = []
    for stroke in strokes:
        dot, ring, soft = (stroke[0] == mark for mark in ".o~")
        numbers = [float(v) for v in stroke.lstrip(".o~").split()]
        points = [(x * WIDEN + rng.uniform(-1.3, 1.3), y + rng.uniform(-1.3, 1.3)) for x, y in zip(numbers[::2], numbers[1::2])]
        path = points if dot else smooth(points, ring=ring) if soft or ring else corners(points)
        phase = rng.uniform(0, 6.28)
        path = [(x + .5 * math.sin(phase + i * .8), y + .5 * math.cos(phase * 1.7 + i * .66)) for i, (x, y) in enumerate(path)]
        if ring:
            path[-1] = path[0]
        path = [(x * math.cos(turn) - y * math.sin(turn), x * math.sin(turn) + y * math.cos(turn) + drop) for x, y in path]
        shapes.append(Point(path[0]).buffer(PEN * .66, 5) if dot else LineString(path).buffer(PEN / 2, 5))
    return union_all(shapes).simplify(.14), width * WIDEN


def outline(shape):
    pen = TTGlyphPen(None)
    for part in [shape] if isinstance(shape, Polygon) else shape.geoms:
        part = orient(part, -1)
        for ring in (part.exterior, *part.interiors):
            points = [(round(x * SCALE), round(y * SCALE)) for x, y in ring.coords[:-1]]
            pen.moveTo(points[0])
            for point in points[1:]:
                pen.lineTo(point)
            pen.closePath()
    return pen.glyph()


def profile(shape, width):
    """How far the ink sits from each side of its slot, in horizontal bands."""
    bands = []
    for y in range(4, 100, 8):
        found = shape.intersection(LineString([(-30, y), (150, y)]).buffer(5))
        bands.append((found.bounds[0], width - found.bounds[2]) if not found.is_empty else None)
    return bands


def kern(left, right):
    """Close or open a pair until the white between the letters looks even."""
    gaps = [min(24.0, a[1] + b[0]) for a, b in zip(left, right) if a and b]
    if len(gaps) < 2:
        return 0
    white = .5 * min(gaps) + .5 * sum(gaps) / len(gaps)
    return round(max(-13.0, min(2.0, 12.0 - white)) * SCALE)


def main():
    names = {char: f"g{ord(char):04X}" for char in GLYPHS}
    glyphs, metrics, shapes = {".notdef": outline(Polygon([(0, 0), (40, 0), (40, 90), (0, 90)])), "space": TTGlyphPen(None).glyph()}, {".notdef": (400, 0), "space": (330, 0)}, {}
    for char, name in names.items():
        for take in range(TAKES):
            shape, width = draw(char, take)
            key = name if not take else f"{name}.{take}"
            glyphs[key] = outline(shape)
            metrics[key] = (round((width + 6) * SCALE), 0)
            shapes.setdefault(char, (shape, width))
    builder = FontBuilder(1000, isTTF=True)
    builder.setupGlyphOrder(list(glyphs))
    builder.setupCharacterMap({32: "space", **{ord(c): n for c, n in names.items()}, **{code: names.get(c, c) for code, c in ALIASES.items()}})
    builder.setupGlyf(glyphs)
    table = builder.font["glyf"]
    builder.setupHorizontalMetrics({k: (advance, getattr(table[k], "xMin", 0)) for k, (advance, _) in metrics.items()})
    builder.setupHorizontalHeader(ascent=880, descent=-260)
    builder.setupNameTable({"familyName": "Beat Hand", "styleName": "Regular"})
    builder.setupOS2(sTypoAscender=880, sTypoDescender=-260, sTypoLineGap=0, usWinAscent=900, usWinDescent=280, sCapHeight=700, sxHeight=434)
    builder.setupPost(underlinePosition=-90, underlineThickness=70)

    takes = ["[" + " ".join(name + (f".{take}" if take else "") for name in names.values()) + "]" for take in range(TAKES)]
    cycle = "\n".join(f"sub {takes[i]} {takes[0]}' by {takes[i + 1]};" for i in range(TAKES - 1))
    letters = [c for c in names if c.isalpha() or c in "?!,.'"]
    sides = {c: profile(*shapes[c]) for c in letters}
    family = {c: "[" + " ".join(names[c] + (f".{t}" if t else "") for t in range(TAKES)) + "]" for c in letters}
    pairs = "\n".join(f"pos {family[a]} {family[b]} {value};" for a in letters for b in letters
                      if (a.isupper() == b.isupper() or not (a + b).isalpha()) and (value := kern(sides[a], sides[b])))
    addOpenTypeFeaturesFromString(builder.font, f"feature calt {{\n{cycle}\n}} calt;\nfeature kern {{\n{pairs}\n}} kern;")
    builder.font.flavor = "woff2"
    builder.save(OUT)
    print(OUT.name, OUT.stat().st_size)


if __name__ == "__main__":
    main()
