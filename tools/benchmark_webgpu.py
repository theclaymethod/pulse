"""Run from repo root with python -m tools.benchmark_webgpu [playwright cdp gpu]."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from time import perf_counter

from explainer_dsl import dataviz as dom
from explainer_dsl.demo_capture import WEBGL_AUDIT
from explainer_dsl.webgpu_compiler import parse_scenes
from explainer_dsl.webgpu_renderer import encoder

SOURCE = Path("examples/webgpu_benchmark.beat")
OUT = Path(".scratch")
W, H, FPS, N = 1080, 1440, 60, 300


def html(scene):
    """Mirror the benchmark's text subset with actual DOM text and Beat's seek clock."""
    assert scene.seconds == N / FPS and all(l.kind == "gpu_text_layer" for l in scene.layers)
    layers = json.dumps([l.args for l in scene.layers]).replace("<", r"\u003c")
    return (
        f'<!doctype html><meta charset="utf-8"><style>{dom._page_css(W, H)}'
        f"body{{background:{scene.background}}}</style><body><script>{WEBGL_AUDIT}{dom.PAGE_SEEK_JS}"
        f"const layers={layers};"
        + """
    const seekBeat = window.seek;
    for (const l of layers) {
        l.el = document.createElement('div');
        l.el.textContent = l.text;
        Object.assign(l.el.style, {position:'absolute', whiteSpace:'pre', left:l.x+'px',
            fontSize:l.size+'px', fontWeight:l.weight==='bold'?700:400, lineHeight:1,
            fontFamily:'Helvetica Neue', color:l.color});
        document.body.appendChild(l.el);
        const ctx = document.createElement('canvas').getContext('2d');
        ctx.font = (l.weight==='bold'?'700 ':'400 ')+l.size+'px "Helvetica Neue"';
        const m = ctx.measureText(l.text);
        l.el.style.top = (l.y + m.actualBoundingBoxAscent - (l.size + m.fontBoundingBoxAscent - m.fontBoundingBoxDescent)/2)+'px';
    }
    window.seek = sec => {
        seekBeat(sec);
        for (const l of layers) {
            const t = Math.max(0,sec-l.start), h=l.damping/2, w=Math.sqrt(l.stiffness-h*h);
            const p = 1 - Math.exp(-h*t)*(Math.cos(w*t)+h/w*Math.sin(w*t));
            l.el.style.transform = 'translateY('+((1-p)*l.rise)+'px)';
            l.el.style.opacity = sec<l.end ? Math.min(1,p) : 0;
        }
    };
    </script>"""
    )


def capture(kind):
    start = perf_counter()
    page_path = (OUT / "bench.html").resolve()
    page_path.write_text(html(parse_scenes(SOURCE.read_text())[0]))
    frames = OUT / f"{kind}_frames"
    frames.mkdir(exist_ok=True)
    out = OUT / f"{kind}.mp4"
    chrome = next(c for c in dom.CHROME_CANDIDATES if Path(c).exists() or shutil.which(c))
    if kind == "cdp":
        browser = dom._ChromeCDP(chrome, W, H)
    else:
        from playwright.sync_api import sync_playwright

        driver = sync_playwright().start()
        browser = driver.chromium.launch(executable_path=chrome, args=["--disable-gpu", "--disable-webgl"])
    try:
        if kind == "cdp":
            browser.open(page_path)
            evaluate, screenshot = browser.evaluate, browser.shot
        else:
            page = browser.new_page(viewport={"width": W, "height": H})
            page.goto(page_path.as_uri())
            page.wait_for_function("window.ready === 1")
            evaluate = page.evaluate

            def screenshot(path):
                page.screenshot(path=path, type="png")

        ready = perf_counter()
        seek = 0.0
        for i in range(N):
            t = perf_counter()
            evaluate(f"window.seek({i / FPS:.8f})")
            seek += perf_counter() - t
            screenshot(frames / f"{i:04d}.png")
        captured = perf_counter()
        assert evaluate("window.beatWebGLAttempts") == 0
        subprocess.run(encoder(W, H, FPS, N, out, frames / "%04d.png"), check=True)
        done = perf_counter()
    finally:
        browser.close()
        if kind == "playwright":
            driver.stop()
    return {
        "wall": done - start,
        "setup": ready - start,
        "seek": seek,
        "capture_png": captured - ready - seek,
        "encode": done - captured,
        "teardown_excluded": perf_counter() - done,
    }


def check_repeatability():
    from explainer_dsl.webgpu_compiler import compile_beat
    from explainer_dsl.webgpu_renderer import Renderer

    results = {}
    program = compile_beat(SOURCE.read_text(), W, H)
    sequential = Renderer(program)
    direct = Renderer(program, device=sequential.device)
    frames = sequential.frames(i / FPS for i in range(N))
    # Seek out of order across batch boundaries without retaining a whole film.
    for start in range(0, N, 5):
        indices = range(start, min(start + 5, N))
        sought = {i: direct.frame(i / FPS) for i in reversed(indices)}
        for i in indices:
            if next(frames) != sought[i]:
                raise RuntimeError(f"direct seek differs from sequential RGBA at frame {i}")
    assert next(frames, None) is None
    results["direct_vs_sequential"] = {"frames": N, "total_pixels": W * H * N, "different": 0}
    for name, t in (("benchmark", 2.5), ("showcase", 2.5), ("showcase", 13.5)):
        program = compile_beat(Path(f"examples/webgpu_{name}.beat").read_text(), W, H)
        renderer = Renderer(program)
        first = renderer.frame(t)
        later = renderer.frame(t + 0.25)
        replay = Renderer(program).frame(t)

        def difference(other, first=first):
            return sum(
                a != b for a, b in zip(memoryview(first).cast("I"), memoryview(other).cast("I"), strict=True)
            )

        results[f"{name}-{t}"] = {
            "total_pixels": W * H,
            "different": difference(replay),
            "difference_at_250ms": difference(later),
        }
    (OUT / "determinism.json").write_text(json.dumps(results, indent=2))
    if any(row["different"] for row in results.values()) or not results["benchmark-2.5"]["difference_at_250ms"]:
        raise RuntimeError(f"failed seek comparison: {results}")
    print("repeatability", results)


def main():
    OUT.mkdir(exist_ok=True)
    os.environ["TMPDIR"] = str(OUT.resolve())
    kinds = sys.argv[1:] or ["playwright", "cdp", "gpu"]
    for kind in kinds:
        if kind == "gpu":
            from explainer_dsl.webgpu_compiler import compile_beat
            from explainer_dsl.webgpu_renderer import render_video

            start = perf_counter()
            program = compile_beat(SOURCE.read_text(), W, H)
            result = render_video(program, OUT / "gpu.mp4", FPS)
            result["wall"] = perf_counter() - start
            assert "gl" not in result["backend"].lower(), result["backend"]
        elif kind in ("playwright", "cdp"):
            result = capture(kind)
        else:
            raise ValueError(kind)
        result.update(frames=N, fps=N / result["wall"], ms_frame=1000 * result["wall"] / N)
        meta = json.loads(
            subprocess.check_output(
                ["ffprobe", "-v", "error", "-show_streams", "-of", "json", OUT / f"{kind}.mp4"]
            )
        )["streams"][0]
        assert (
            meta["width"],
            meta["height"],
            int(meta["nb_frames"]),
            meta["r_frame_rate"],
            meta["codec_name"],
            meta["pix_fmt"],
        ) == (W, H, N, f"{FPS}/1", "h264", "yuv420p")
        print(kind, result, flush=True)
        (OUT / f"{kind}.json").write_text(json.dumps(result, indent=2))
    if "gpu" in kinds:
        check_repeatability()


if __name__ == "__main__":
    main()
