"""Prepends the 6 s pre-roll to the 68 s Dune cut built by launch/relic/cut.py.

usage: uv run --with pillow --with numpy python launch/relic/preroll.py
"""
import os
import subprocess
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[2]
M = Path(os.environ.get("MOONSHOTS", Path.home() / "dev/moonshots"))
V = M / "vengeance/.scratch"
B = ROOT / ".scratch/relic/build"
P = ROOT / ".scratch/relic/preroll"
O = ROOT / "out/relic"
P.mkdir(parents=True, exist_ok=True)
FPS, W, H, SR = 60, 1920, 1080, 48000
CUT = 40
FIT = f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},setsar=1"

# (source, start seconds, source playback rate, framing before FIT)
CUTS = [
    (M / "blood-vgpu/.scratch/maverick/combat-proof/gameplay.mp4", 1.5, 1.0, ""),
    (M / "neural-sdf-fzero/.scratch/sdf-singularity-race.mp4", 7.9, 1.0, ""),
    (V / "moonshots/cascade.mp4", 2.9, 1.0, ""),
    (V / "cloud-lab-bake/renders/cloud-lab-compare.mp4", 7.4, 1.0, "crop=1067:600:106:776,"),
    (M / "blood-vgpu/.scratch/metro/flight.mp4", 19.5, 2.0, ""),
    (V / "moss-garden/final/moss.png", 0.0, 1.0, ""),
    (V / "eval-foam/foam-mode2-compare.mp4", 2.4, 1.0, "crop=1067:600:106:804,"),
    (M / "blood-vgpu/.scratch/relay-wasm-player/relay-wasm-proof.mp4", 3.0, 1.0, "crop=1422:800:249:140,"),
    (V / "moonshots/velvet-silk-bullet-time.mp4", 2.4, 1.0, ""),
]
TOTAL = CUT * len(CUTS)
SECONDS = TOTAL / FPS


def run(*args):
    subprocess.run([str(a) for a in args], check=True)


def title():
    path = "/System/Library/Fonts/Avenir Next.ttc"
    font = next(f for f in (ImageFont.truetype(path, 88, index=i) for i in range(16)) if f.getname()[1] == "Demi Bold")
    text = "A neural engine for real-time graphics"
    shade = Image.new("L", (W, H), 0)
    ImageDraw.Draw(shade).rectangle([-200, 420, W + 200, 660], fill=150)
    shade = shade.filter(ImageFilter.GaussianBlur(90))
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    img.putalpha(shade)
    glow = Image.new("L", (W, H), 0)
    ImageDraw.Draw(glow).text((W / 2, H / 2), text, font=font, fill=210, anchor="mm")
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    shadow.putalpha(glow.filter(ImageFilter.GaussianBlur(10)))
    img.alpha_composite(shadow)
    ImageDraw.Draw(img).text((W / 2, H / 2), text, font=font, fill=(255, 255, 255, 255), anchor="mm")
    img.save(P / "title.png")
    return P / "title.png"


def picture():
    args, graph = [], []
    for i, (src, start, rate, frame) in enumerate(CUTS):
        if src.suffix == ".png":
            args += ["-loop", "1", "-framerate", FPS, "-t", "1", "-i", src]
        else:
            args += ["-ss", start, "-t", CUT / FPS * rate + 0.3, "-i", src]
        graph.append(
            f"[{i}:v]setpts=(PTS-STARTPTS)/{rate},fps={FPS},{frame}{FIT},"
            f"scale=w='trunc({W}*(1.04+0.06*n/{CUT})/2)*2':h=-2:eval=frame:flags=bicubic,crop={W}:{H},"
            f"trim=end_frame={CUT},setpts=N/{FPS}/TB,"
            f"eq=brightness='0.22*max(0,1-n/6)':eval=frame,format=gbrp[c{i}]")
    n = len(CUTS)
    args += ["-loop", "1", "-framerate", FPS, "-t", SECONDS, "-i", title()]
    graph.append("".join(f"[c{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[cuts]")
    graph.append(f"[{n}:v]format=rgba[t];[cuts][t]overlay=format=gbrp,"
                 f"fade=t=out:start_frame={TOTAL - 16}:nb_frames=15,"
                 "scale=out_color_matrix=bt709:out_range=tv,format=yuv444p,"
                 "setparams=range=tv:colorspace=bt709:color_primaries=bt709:color_trc=bt709[w]")
    out = B / "shot.preroll.mkv"
    run("ffmpeg", "-v", "error", "-nostdin", "-y", *args, "-filter_complex", ";".join(graph), "-map", "[w]",
        "-frames:v", TOTAL, "-c:v", "libx264", "-preset", "veryfast", "-qp", "8", "-pix_fmt", "yuv444p", out)


def read_wav(path):
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-f", "f64le",
                                   "-ac", "2", "-ar", str(SR), "-"])
    return np.frombuffer(raw, "<f8").reshape(-1, 2)


def percussion(length):
    """A drum hit on every cut, growing, under a noise riser. The last hit rings past the join."""
    rng = np.random.default_rng(3)
    out = np.zeros((length, 2))

    def add(at, sig):
        i = int(round(at * SR))
        out[i:i + len(sig)] += sig[:length - i]

    def lowpass(x, hz):
        spec = np.fft.rfft(x, axis=0)
        f = np.fft.rfftfreq(len(x), 1 / SR)
        return np.fft.irfft(spec / (1 + (f / hz) ** 4)[:, None], len(x), axis=0)

    for k in range(len(CUTS)):
        last = k == len(CUTS) - 1
        t = np.arange(int(SR * (2.2 if last else 0.6))) / SR
        freq = 48 + 55 * np.exp(-t / 0.035)
        body = np.sin(2 * np.pi * np.cumsum(freq) / SR) * np.exp(-t / (0.42 if last else 0.15))
        skin = lowpass(rng.standard_normal((len(t), 2)), 1800) * np.exp(-t / 0.028)[:, None] * 1.4
        hit = (body[:, None] + skin) * np.minimum(1, t / 0.002)[:, None]
        add(k * CUT / FPS, hit * (1.0 if last else 0.4 + 0.45 * k / len(CUTS)))

    t = np.arange(int(SR * SECONDS)) / SR
    noise = lowpass(rng.standard_normal((len(t), 2)), 2600)
    swell = (t / SECONDS) ** 3 * np.clip((SECONDS - t) / 0.35, 0, 1)
    add(0, noise * swell[:, None] * 0.55)
    return out


def soundtrack():
    score = read_wav(O / "Relic-Trailer-score-dune-chant.wav")
    if len(score) != 68 * SR:
        raise SystemExit(f"score has {len(score)} samples, not {68 * SR}")
    head = int(SECONDS * SR)
    hits = percussion(head + 2 * SR)
    hits[-SR // 2:] *= np.linspace(1, 0, SR // 2)[:, None]

    def lufs(x):
        err = subprocess.run(["ffmpeg", "-nostdin", "-f", "f64le", "-ar", str(SR), "-ac", "2", "-i", "-",
                              "-af", "ebur128", "-f", "null", "-"], input=x.astype("<f8").tobytes(),
                             capture_output=True, check=True).stderr.decode()
        return float(err.split("Integrated loudness:")[1].split("I:")[1].split("LUFS")[0])

    hits *= 10 ** ((-11.5 - lufs(hits[:head])) / 20)
    hits = np.tanh(hits / 0.75) * 0.75
    mix = np.concatenate([np.zeros((head, 2)), score])
    mix[:len(hits)] += hits
    pcm = (np.clip(mix, -1, 1) * (2 ** 23 - 1)).astype("<i4")
    with wave.open(str(P / "score-74.wav"), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(3)
        w.setframerate(SR)
        w.writeframes(pcm.reshape(-1, 1).view("u1")[:, :3].tobytes())
    return P / "score-74.wav"


def main():
    picture()
    audio = soundtrack()
    film = (B / "concat.txt").read_text()
    listing = B / "concat-preroll.txt"
    listing.write_text("file 'shot.preroll.mkv'\n" + film)
    tmp = P / "trailer-74.mp4"
    run("ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "concat", "-safe", "0", "-i", listing, "-i", audio,
        "-map", "0:v", "-map", "1:a", "-t", "74",
        "-vf", f"settb=1/{FPS},setpts=N,format=yuv420p", "-r", FPS,
        "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-profile:v", "high",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-c:a", "aac", "-b:a", "320k", "-ar", SR, "-movflags", "+faststart", tmp)
    os.replace(tmp, O / "Relic-Launch-Trailer-Dune.mp4")


main()
