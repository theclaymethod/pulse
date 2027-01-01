"""Cuts the Relic launch trailer to the Dune chant score.

usage: uv run --with pillow python launch/relic/cut.py [SHOT ...]
With names, only those shots are conformed again before the cut. MOONSHOTS names the sibling demo checkouts.
"""
import os
import random
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
M = Path(os.environ.get("MOONSHOTS", Path.home() / "dev/moonshots"))
B = ROOT / ".scratch/relic/build"
O = ROOT / "out/relic"
B.mkdir(parents=True, exist_ok=True)

FPS, W, H = 60, 1920, 1080

CITY = M / "blood-vgpu/.scratch/metro/flight.mp4"
JET = M / "blood-vgpu/.scratch/maverick/combat-proof/gameplay.mp4"
SDF_RACE = M / "neural-sdf-fzero/.scratch/sdf-singularity-race.mp4"
SDF_PLAY = M / "neural-sdf-fzero/.scratch/gameplay-pass/gameplay.mp4"
V = M / "vengeance/.scratch"
CLOUD = V / "cloud-lab-bake/renders/cloud-lab-compare.mp4"
FOAM = V / "eval-foam/foam-mode2-compare.mp4"
TYPO = V / "eval-typo-gadget/typo-gadget-compare.mp4"
FISSURE = V / "eval-fissure/fissure-compare.mp4"
RELAY = M / "blood-vgpu/.scratch/relay-wasm-player/relay-wasm-proof.mp4"
VELVET = V / "moonshots/velvet-silk-bullet-time.mp4"
CASCADE = V / "moonshots/cascade.mp4"
MOSS = V / "moss-garden/final/moss.png"
FOREST = V / "moonshots/forest-trail-4-lights.png"


def run(*args):
    subprocess.run([str(a) for a in args], check=True)


def font(style, size):
    path = "/System/Library/Fonts/Avenir Next.ttc"
    for i in range(16):
        f = ImageFont.truetype(path, size, index=i)
        if f.getname()[1] == style:
            return f
    raise SystemExit(f"no Avenir Next {style}")


def tracked(draw, xy, text, f, fill, tracking=0, anchor="l"):
    width = sum(f.getlength(c) for c in text) + tracking * (len(text) - 1)
    x, y = xy
    x -= {"l": 0, "m": width / 2, "r": width}[anchor]
    for c in text:
        draw.text((x, y), c, font=f, fill=fill, anchor="ls")
        x += f.getlength(c) + tracking


def card(name, items, shade=()):
    """A transparent 1920x1080 type layer. items: (x, baseline, text, style, size, grey, anchor, tracking)."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for top, bottom, a0, a1 in shade:
        for y in range(top, bottom):
            d.line([(0, y), (W, y)], fill=(0, 0, 0, int(a0 + (a1 - a0) * (y - top) / (bottom - top))))
    for x, y, text, style, size, grey, anchor, tracking in items:
        tracked(d, (x, y), text, font(style, size), (grey, grey, grey, 255), tracking, anchor)
    path = B / f"type.{name}.png"
    img.save(path)
    return path


def rain(name, frames, seed):
    """White streaks on black, screened over the picture."""
    out = B / f"rain.{name}.mkv"
    if out.exists():
        return out
    rnd = random.Random(seed)
    drops = [(rnd.uniform(-100, W + 300), rnd.uniform(0, H + 200), rnd.uniform(34, 58), rnd.uniform(40, 100),
              rnd.randint(40, 150)) for _ in range(520)]
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{W}x{H}",
                          "-r", str(FPS), "-i", "-", "-vf", "gblur=sigma=0.7", "-c:v", "libx264", "-preset",
                          "veryfast", "-qp", "12", str(out)], stdin=subprocess.PIPE)
    for n in range(frames):
        img = Image.new("L", (W, H), 0)
        d = ImageDraw.Draw(img)
        for x, y, speed, length, level in drops:
            yy = (y + speed * n) % (H + 200) - 100
            xx = (x - speed * n * 0.14) % (W + 400) - 100
            d.line([(xx, yy), (xx - length * 0.14, yy + length)], fill=level, width=1)
        p.stdin.write(img.tobytes())
    p.stdin.close()
    if p.wait():
        raise SystemExit("rain encode failed")
    return out


def push(z0, z1, frames, cx=0.5, cy=0.5):
    z = f"({z0}+({z1}-{z0})*on/{frames})"
    x = f"clip({cx},1/(2*{z}),1-1/(2*{z}))"
    y = f"clip({cy},1/(2*{z}),1-1/(2*{z}))"
    corners = []
    for i, (sx, sy) in enumerate((("-", "-"), ("+", "-"), ("-", "+"), ("+", "+"))):
        corners.append(f"x{i}='W*({x}{sx}1/(2*{z}))':y{i}='H*({y}{sy}1/(2*{z}))'")
    return f"perspective={':'.join(corners)}:eval=frame:interpolation=cubic"


FIT = f"scale={W}:{H}:flags=lanczos,setsar=1"
NIGHT = ("eq=saturation=0.55,curves=all='0/0 0.2/0.07 0.45/0.19 0.65/0.32 0.85/0.62 1/0.82',"
         "colorbalance=bs=0.09:bm=0.06:rm=-0.04:bh=0.02,vignette=angle=PI/4")
DUSK = "eq=saturation=0.85,curves=all='0/0 0.3/0.17 0.65/0.52 1/0.92',colorbalance=bs=0.05:rh=0.03,vignette=angle=PI/5"


def shot(name, frames, inputs, graph):
    """Renders `graph`, which ends in [v], to exactly `frames` frames."""
    out = B / f"shot.{name}.mkv"
    args = ["ffmpeg", "-v", "error", "-nostdin", "-y"]
    for i in inputs:
        args += i
    graph += (";[v]scale=out_color_matrix=bt709:out_range=tv,format=yuv444p,"
              "setparams=range=tv:colorspace=bt709:color_primaries=bt709:color_trc=bt709[w]")
    run(*args, "-filter_complex", graph, "-map", "[w]", "-frames:v", frames, "-c:v", "libx264", "-preset",
        "veryfast", "-qp", "8", "-pix_fmt", "yuv444p", out)
    got = int(subprocess.check_output(["ffprobe", "-v", "error", "-count_packets", "-show_entries",
                                       "stream=nb_read_packets", "-of", "csv=p=0", str(out)]))
    if got != frames:
        raise SystemExit(f"{name} has {got} of {frames} frames")


def clip(path, start, seconds, speed=1.0):
    return ["-ss", f"{start}", "-t", f"{seconds * speed + 0.2}", "-i", str(path)]


def still(path, seconds):
    return ["-loop", "1", "-framerate", str(FPS), "-t", f"{seconds + 0.2}", "-i", str(path)]


def simple(name, frames, source, chain, speed=1.0, type_layer=None, type_fade=0.25, rain_layer=None, rain_level=0.3, after=None):
    inputs = [source]
    graph = f"[0:v]setpts=(PTS-STARTPTS)/{speed},fps={FPS},{chain},format=gbrp[p0]"
    last, n = "p0", 1
    if rain_layer:
        inputs.append(["-i", str(rain_layer[0])])
        graph += (f";[{n}:v]trim=start_frame={rain_layer[1]},setpts=PTS-STARTPTS,format=gbrp[r];"
                  f"[{last}][r]blend=all_mode=screen:all_opacity={rain_level}[p1]")
        last, n = "p1", n + 1
    if after:
        graph += f";[{last}]{after}[p3]"
        last = "p3"
    if type_layer:
        inputs.append(still(type_layer, frames / FPS))
        fade = f",fade=t=in:st=0:d={type_fade}:alpha=1" if type_fade else ""
        graph += f";[{n}:v]format=rgba{fade}[t];[{last}][t]overlay=format=gbrp[p2]"
        last = "p2"
    shot(name, frames, inputs, graph + f";[{last}]null[v]")


def wipe(name, path, start, source_seconds, crop_y, project, before, after, gain, credit, headline=None):
    """Original on the left, Relic on the right of a divider that travels left across one framing."""
    frames = 180
    speed = source_seconds / 3
    items = [(70, 972, "Original", "Regular", 30, 150, "l", 1), (70, 1032, before, "Medium", 50, 215, "l", 0),
             (1850, 972, "Relic", "Regular", 30, 150, "r", 1), (1850, 1032, after, "Demi Bold", 50, 255, "r", 0),
             (960, 990, gain, "Demi Bold", 62, 255, "m", 0), (960, 1042, f"{project}  ·  {credit}", "Regular", 24, 130, "m", 0)]
    type_layer = card(name, items)
    inputs = [clip(path, start, 3, speed), still(type_layer, 3)]
    # The divider holds on the original, sweeps to a quarter of the frame, then rests there.
    u = "clip((T-0.45)/1.5,0,1)"
    edge = f"W*(0.985-0.72*({u})*({u})*(3-2*({u})))"
    graph = (f"[0:v]setpts=(PTS-STARTPTS)/{speed},fps={FPS},split[a][b];"
             f"[a]crop=1280:600:0:{crop_y},scale=1920:900:flags=lanczos,setsar=1,format=gbrp[top];"
             f"[b]crop=1280:600:0:{720 + crop_y},scale=1920:900:flags=lanczos,setsar=1,format=gbrp[bot];"
             f"[top][bot]blend=all_expr='if(lt(abs(X-{edge}),2),255,if(lt(X,{edge}),A,B))',"
             f"pad=1920:1080:0:0:black[pic];[1:v]format=rgba[t];[pic][t]overlay=format=gbrp")
    if headline:
        head = card(name + ".head", [(960, 92, headline, "Demi Bold", 52, 255, "m", 0)], shade=((0, 190, 190, 0),))
        inputs.append(still(head, 3))
        graph += "[o];[2:v]format=rgba,fade=t=out:st=2.6:d=0.4:alpha=1[h];[o][h]overlay=format=gbrp"
    shot(name, frames, inputs, graph + "[v]")


def search_card(name, headline, detail=""):
    items = [(960, 930, headline, "Demi Bold", 54, 255, "m", 0)]
    if detail:
        items.append((960, 990, detail, "Regular", 32, 195, "m", 0))
    return card(name, items, shade=((760, 1080, 0, 225),))


def ladder(name, frames, size, detail):
    type_layer = card(name, [(960, 590, size, "Demi Bold", 250, 255, "m", -4),
                             (960, 710, detail, "Medium", 54, 235, "m", 1),
                             (960, 990, "Autoresearch and hill-climbing down the Pareto ladder", "Medium", 34, 220, "m", 0)])
    simple(name, frames, clip(FOAM, 0.5, frames / FPS),
           f"crop=1280:600:0:{720 + 84},scale=2304:1080:flags=lanczos,crop=1920:1080,setsar=1,gblur=sigma=5,"
           f"eq=brightness=-0.3:saturation=0.5,{push(1.0, 1.08, frames)}", type_layer=type_layer, type_fade=0)


def fissure(name, frames, at, type_layer):
    simple(name, frames, clip(FISSURE, at, frames / FPS),
           f"crop=960:530:440:546,{FIT},{push(1.0, 1.04, frames)}", type_layer=type_layer, type_fade=0)


def forest(name, frames, panel, type_layer):
    simple(name, frames, still(FOREST, frames / FPS),
           f"crop=832:468:{panel * 960 + 64}:62,{FIT},{push(1.0, 1.05, frames)}", type_layer=type_layer, type_fade=0)


def mood(name, frames, path, at, crop_y, type_layer):
    simple(name, frames, clip(path, at, frames / FPS),
           f"crop=1067:600:106:{720 + crop_y},{FIT},{push(1.0, 1.04, frames)}", type_layer=type_layer, type_fade=0)


def shots():
    """(name, frames, builder) in film order. None as a builder is pure black."""
    opening_rain = lambda: rain("open", 840, 7)
    yield "black_rain", 300, lambda: simple(
        "black_rain", 300, ["-f", "lavfi", "-t", "5.2", "-i", f"color=black:s={W}x{H}:r={FPS}"], "setsar=1",
        rain_layer=(opening_rain(), 0), rain_level=0.45, after="fade=t=in:st=0:d=4")
    yield "puddle", 300, lambda: simple(
        "puddle", 300, clip(CITY, 0.0, 5), f"{FIT},{push(2.25, 2.5, 300, 0.40, 0.78)},{NIGHT},eq=gamma=1.4,fade=t=in:st=0:d=0.9",
        rain_layer=(opening_rain(), 300))
    yield "street", 240, lambda: simple(
        "street", 240, clip(CITY, 5.0, 4), f"{FIT},{push(1.12, 1.22, 240, 0.5, 0.55)},{NIGHT}",
        rain_layer=(opening_rain(), 600))
    yield "silence", 36, None
    yield "breath", 24, lambda: simple(
        "breath", 24, clip(CITY, 10.6, 0.4), f"{FIT},{push(1.9, 2.0, 24, 0.86, 0.72)},{DUSK},fade=t=in:st=0:d=0.4")
    yield "leave_car", 120, lambda: simple(
        "leave_car", 120, clip(CITY, 11.4, 2), f"{FIT},{DUSK}", rain_layer=(rain("city", 240, 11), 0), rain_level=0.16)
    yield "skyline", 120, lambda: simple("skyline", 120, clip(CITY, 15.6, 2), f"{FIT},{push(1.0, 1.06, 120)}")
    yield "jet_dive", 120, lambda: simple("jet_dive", 120, clip(JET, 0.0, 2), f"{FIT},{push(1.07, 1.1, 120, 0.5, 0.45)}")
    yield "jet_gates", 120, lambda: simple("jet_gates", 120, clip(JET, 2.0, 2), f"{FIT},{push(1.07, 1.1, 120, 0.5, 0.45)}")
    yield "portal", 90, lambda: simple("portal", 90, clip(SDF_RACE, 0.2, 1.5), FIT)
    yield "racers", 90, lambda: simple("racers", 90, clip(SDF_PLAY, 3.4, 1.5), f"crop=1600:900:160:90,{FIT}")

    yield "cloud", 180, lambda: wipe(
        "cloud", CLOUD, 6.3, 3.0, 56, "Cloud Lab, WebGPU", "37 FPS", "125 FPS", "3.37× faster", "lovisdotio/cloud-lab",
        headline="Keep your Blender, WebGL or WebGPU project. Ablate what’s slow.")
    yield "foam", 180, lambda: wipe(
        "foam", FOAM, 0.0, 2.6, 84, "Foam, WebGPU", "14.5 FPS", "65 FPS", "4.36× faster", "jeantimex/foam")
    yield "gadget", 180, lambda: wipe(
        "gadget", TYPO, 0.0, 3.0, 60, "Gadget, WebGPU", "GI 2.41 ms", "GI 1.06 ms", "2.27× faster GI", "typo.toys/gadget")
    yield "relay", 180, lambda: simple(
        "relay", 180, clip(RELAY, 1.5, 3), "crop=1707:800:106:140,scale=1920:900:flags=lanczos,setsar=1,pad=1920:1080:0:0:black",
        type_layer=card("relay", [(70, 972, "A Blender film, replayed live in WebGPU", "Medium", 36, 220, "l", 0),
                                  (70, 1032, "The Relay by Derek Nee, MIT code, CC BY 4.0 art", "Regular", 24, 130, "l", 0),
                                  (1850, 1012, "22 KB Blood WASM", "Demi Bold", 56, 255, "r", 0)]), type_fade=0)

    yield "moss", 60, lambda: simple("moss", 60, still(MOSS, 1), f"{FIT},{push(1.04, 1.14, 60, 0.35, 0.5)}")
    yield "cascade", 60, lambda: simple("cascade", 60, clip(CASCADE, 2.2, 1), FIT)
    # Source 2.1 s is where the cloth clock reaches 0.08x, so it lands on the 42.0 s cue.
    yield "velvet", 240, lambda: simple("velvet", 240, clip(VELVET, 0.1, 4), FIT)

    relight = lambda: search_card("relight", "312 bytes swaps the light")
    search = lambda: search_card("search", "Autoresearch + hill-climbing")
    for i, at in enumerate((1.0, 2.55, 3.6, 5.0)):
        n, f = f"fissure{i}", (22, 23)[i % 2]
        yield n, f, lambda n=n, f=f, at=at: fissure(n, f, at, search())
    for i in range(4):
        n, f = f"forest{i}", (22, 23)[i % 2]
        yield n, f, lambda n=n, f=f, i=i: forest(n, f, i, relight())
    for i, at in enumerate((2.75, 3.15, 3.55)):
        n = f"foam_mood{i}"
        yield n, 30, lambda n=n, at=at: mood(n, 30, FOAM, at, 84, relight())
    for i, at in enumerate((0.6, 2.3, 3.6, 5.0)):
        n, f = f"gadget_mood{i}", (22, 23)[i % 2]
        yield n, f, lambda n=n, f=f, at=at: mood(n, f, TYPO, at, 60, relight())

    yield "rung1", 60, lambda: ladder("rung1", 60, "4,920 B", "1.02 ms compute   26.90 dB")
    yield "rung2", 60, lambda: ladder("rung2", 60, "2,088 B", "0.37 ms compute   26.91 dB")
    yield "rung3", 60, lambda: ladder("rung3", 60, "840 B", "0.20 ms compute   26.92 dB")
    yield "adapter", 30, lambda: ladder("adapter", 30, "+312 B", "per new lighting mood")
    yield "final_flash", 30, lambda: fissure("final_flash", 30, 5.3, search())
    yield "true_silence", 90, None

    def close():
        type_layer = card("title", [(960, 612, "RELIC", "Medium", 220, 240, "m", 72)])
        graph = (f"[1:v]format=gbrp[r];[0:v]format=gbrp[k];[k][r]blend=all_mode=screen:all_opacity=0.42[b];"
                 f"[2:v]format=rgba[t];[b][t]overlay=format=gbrp,fade=t=out:st=11:d=1.4[v]")
        shot("close", 750, [["-f", "lavfi", "-t", "12.7", "-i", f"color=black:s={W}x{H}:r={FPS}"],
                            ["-i", str(rain("close", 750, 23))], still(type_layer, 12.5)], graph)

    yield "close", 750, close


def main():
    film = list(shots())
    total = sum(f for _, f, _ in film)
    if total != 68 * FPS:
        raise SystemExit(f"the cut is {total} frames, not {68 * FPS}")
    asked = set(sys.argv[1:])
    unknown = asked - {n for n, _, _ in film}
    if unknown:
        raise SystemExit(f"no shot named {' '.join(sorted(unknown))}")
    for name, frames, build in film:
        if build is None:
            shot(name, frames, [["-f", "lavfi", "-t", f"{frames / FPS + 0.2}", "-i",
                                 f"color=black:s={W}x{H}:r={FPS}"]], "[0:v]setsar=1[v]")
        elif name in asked or not (B / f"shot.{name}.mkv").exists():
            print(name, flush=True)
            build()

    listing = B / "concat.txt"
    listing.write_text("".join(f"file 'shot.{n}.mkv'\n" for n, _, _ in film))
    out = O / "Relic-Launch-Trailer-Dune.mp4"
    run("ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "concat", "-safe", "0", "-i", listing,
        "-i", O / "Relic-Trailer-score-dune-chant.wav", "-map", "0:v", "-map", "1:a", "-t", "68",
        "-vf", f"settb=1/{FPS},setpts=N,format=yuv420p", "-r", str(FPS),
        "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-profile:v", "high",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-movflags", "+faststart", out)
    run(ROOT / "bin/pulse", "verify", out, "--frames", "4080", "--fps", "60", "--width", str(W), "--height", str(H),
        "--audio")


main()
