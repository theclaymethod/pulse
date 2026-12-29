"""Check Pulse syntax, native adapter, real animated surface pixels and camera framing."""

import platform
import shutil
from pathlib import Path

import pytest

from pulse_deck.checker import check
from pulse_deck.cli import compile_file, main
from pulse_deck.dataviz import (
    CHROME_CANDIDATES,
    PAGE_SEEK_JS,
    _card_html,
    _ChromeCDP,
)

FILM = Path(__file__).resolve().parents[1] / "examples/welch3d_cartridgeboy_v2_subframes.pulse"


def test_portable_starter_uses_programmable_faces_and_cutaway(tmp_path):
    path = tmp_path / "weights.pulse"
    assert main(["new", "--template", "welch3d", str(path)]) == 0
    deck, warnings = compile_file(path)
    assert not warnings
    assert deck.beats[0].card["studio"]["cutaway"]
    for beat in deck.beats[1:3]:
        studio = beat.card["studio"]
        assert studio["focus"] is not None
        assert all(row["subframe"] for row in studio["rows"])


PROGRAMS = [
    "matrix_mul(size=3, rate=5)",
    "tensor_slice(4)",
    "memory_banks(8, 256)",
    "glyph_tiles(atlas, 27)",
    'bitstream(header="SFNT")',
    'hex_stream("COLR")',
    'shader_graph(passes=["Input", "Filter", "Output"])',
    'code_trace(lines=["lookup", "emit"])',
    "spark_telemetry(metric=tokens)",
    "custom_canvas(grid=8, bars=[0.4, abs(sin(t))], nodes=[(u, 0.5), (fract(t), 0.1)])",
]


CONTEXT_GUARD = """window.kinds = [];
        for (const proto of [HTMLCanvasElement.prototype,OffscreenCanvas.prototype]) {
          const original = proto.getContext;
          proto.getContext = function(kind,...args) {
            window.kinds.push(kind);
            if (/webgl/i.test(kind)) throw Error('Unexpected graphics context');
            return original.call(this, kind, ...args);
          };
        }"""


def test_surface_clock_changes_pixels_with_the_camera_at_the_same_pose(tmp_path):
    """Change only the program phase. Camera motion cannot make a static placeholder pass."""
    chrome = next((p for p in CHROME_CANDIDATES if Path(p).exists() or shutil.which(p)), None)
    if not chrome:
        pytest.skip("Chromium required")
    browser = _ChromeCDP(chrome, 1080, 1440, webgpu=True)
    try:
        for index, program in enumerate(PROGRAMS):
            images = []
            for step, offset in enumerate((0, 0.6)):
                call = program[:-1] + f", phase={offset})"
                source = FILM.read_text().replace("memory_banks(banks=m.font.banks, rate=3)", call, 1)
                deck, _ = check(source, FILM.parent)
                body = _card_html(deck.beats[1].card, "3:4", "v11", 1, len(deck.beats), 2)
                path = tmp_path / f"program-{index}-{step}.html"
                path.write_text(
                    f"<!doctype html><meta charset=utf-8><script>{CONTEXT_GUARD}</script>{body}<script>{PAGE_SEEK_JS}</script>"
                )
                browser.open(path)
                images.append(
                    browser.evaluate("""(() => {
                  window.seek(0.78);
                  const crop = document.createElement('canvas');
                  crop.width = 600;
                  crop.height = 330;
                  crop.getContext('2d').drawImage(document.querySelector('canvas'),-240,-530);
                  return crop.toDataURL();
                })()""")
                )
                assert set(browser.evaluate("window.kinds")) == {"webgpu", "2d"}
            assert images[0] != images[1], program
    finally:
        browser.close()


def test_native_webgpu_seek_parity_and_roundtrip(tmp_path):
    chrome = next((p for p in CHROME_CANDIDATES if Path(p).exists() or shutil.which(p)), None)
    if not chrome:
        pytest.skip("Chromium required")
    deck, _ = compile_file(FILM)
    browser = _ChromeCDP(chrome, 1080, 1440, webgpu=True)
    try:
        body = _card_html(deck.beats[1].card, "3:4", "v11", 1, len(deck.beats), 2)
        path = tmp_path / "focus.html"
        path.write_text(
            f"<!doctype html><meta charset=utf-8><script>{CONTEXT_GUARD}</script>{body}<script>{PAGE_SEEK_JS}</script>"
        )
        browser.open(path)
        info = browser.evaluate("window.welchAdapter")
        assert info["isFallbackAdapter"] is False
        if platform.system() == "Darwin" and platform.machine() == "arm64":
            assert info["vendor"] == "apple" and info["architecture"].startswith("metal")
        result = browser.evaluate("""(() => {
          const c=document.querySelector('canvas'), ctx=c.getContext('2d');
          const pixels=()=>ctx.getImageData(0,0,c.width,c.height).data;
          const images=[], identical=[];
          let cyan=0;
          for(let i=0;i<=63;i++) {
            window.seek(i/60);
            if(i===13||i===63) images.push(pixels());
          }
          for(const [n,frame] of [[1,63],[0,13]]) {
            window.seek(1.9);
            window.seek(frame/60);
            const p=pixels();
            identical.push(images[n].every((v,i)=>v===p[i]));
            for(let i=0;i<p.length;i+=4)
              if(p[i]===0 && p[i+1]===255 && p[i+2]===255) cyan++;
          }
          // Measure the visible width of the focused bank cells in the actual composite.
          const widths=[0,1,2].map(t=>{
            window.seek(t);
            const p=pixels();let lo=1080,hi=0;
            for(let y=265;y<1140;y++)for(let x=0;x<1080;x++) {
              const i=(y*1080+x)*4;
              if(p[i]===49 && p[i+1]===66 && p[i+2]===90){lo=Math.min(x,lo);hi=Math.max(x,hi)}
            }
            return Math.max(0,hi-lo);
          });
          return {identical,cyan,widths,different:images[0].some((v,i)=>images[1][i]!==v)};
        })()""")
        assert result["identical"] == [True, True]
        assert result["different"] and not result["cyan"]
        start, middle, end = result["widths"]
        assert middle > 400 and max(start, end) < middle * 0.8, result
        assert set(browser.evaluate("window.kinds")) == {"webgpu", "2d"}
        assert not browser.evaluate("window.studioError")
        missing = tmp_path / "missing.html"
        missing.write_text(
            "<script>Object.defineProperty(navigator,'gpu',{value:undefined})</script>" + path.read_text()
        )
        with pytest.raises(RuntimeError, match="native WebGPU adapter"):
            browser.open(missing)
        assert browser.evaluate("document.querySelector('p').innerText") == "WebGPU required"
        assert not any("webgl" in k.lower() for k in browser.evaluate("window.kinds"))
    finally:
        browser.close()
