"""Check Beat syntax, native adapter, real animated surface pixels and camera framing."""

import platform
import shutil
from pathlib import Path

import pytest

from explainer_dsl.checker import check
from explainer_dsl.cli import compile_file, main
from explainer_dsl.dataviz import (
    CHROME_CANDIDATES,
    PAGE_SEEK_JS,
    _card_html,
    _ChromeCDP,
)
from explainer_dsl.diagnostics import BeatError

FILM = Path(__file__).resolve().parents[1] / "examples/welch3d_cartridgeboy_v2_subframes.beat"


def test_showcase_binds_evidence_and_tracks_the_same_byte():
    deck, warnings = compile_file(FILM)
    assert not warnings and all(beat.grounded for beat in deck.beats)
    scenes = [beat.card["studio"] for beat in deck.beats]
    assert scenes[0]["cutaway"] and scenes[0]["camera"]["yaw"] == 24
    assert scenes[1]["camera"]["yaw"] == 38
    assert scenes[1]["rows"][0]["subframe"]["options"]["banks"] == 64
    assert scenes[2]["rows"][scenes[2]["focus"]]["label"] == "GSUB"
    chosen = [scene["rows"][scene["focus"]]["subframe"]["options"] for scene in scenes[3:]]
    assert [item["mode"] for item in chosen] == [
        "patch",
        "pack",
        "atlas",
        "assemble",
        "palette",
        "scan",
        "frame",
    ]
    assert {item["tile"] for item in chosen} == {0b00011011}
    assert "1,548 B" in deck.beats[7].card["takeaway"]
    assert "5,760" in deck.beats[-2].card["takeaway"]
    assert "59.7" in deck.beats[-1].card["takeaway"]


def test_portable_starter_uses_programmable_faces_and_cutaway(tmp_path):
    path = tmp_path / "weights.beat"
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


@pytest.mark.parametrize("call", PROGRAMS)
def test_each_kind_binds_to_either_surface(call):
    source = FILM.read_text().replace("memory_banks(banks=m.font.banks, rate=3)", call, 1)
    source = source.replace("subframe=glyph_tiles(mode=patch, tile=sample)", call, 1)
    deck, _ = check(source, FILM.parent)
    a, b = [deck.beats[i].card["studio"]["rows"][0]["subframe"] for i in (1, 3)]
    assert a == b and a["kind"] == call.split("(")[0]


@pytest.mark.parametrize(
    "invalid,code",
    [
        ("unknown()", "E0904"),
        ("matrix_mul(1)", "E0904"),
        ("tensor_slice(13)", "E0904"),
        ("memory_banks(banks=64.5)", "E0904"),
        ("memory_banks(257)", "E0904"),
        ("memory_banks(bank_bytes=4px)", "E0904"),
        ("memory_banks(banks=0)", "E0904"),
        ("memory_banks(4, banks=4)", "E0102"),
        ("glyph_tiles(tile=256)", "E0904"),
        ("glyph_tiles(mode=mystery)", "E0105"),
        ("bitstream(header=1)", "E0904"),
        ("hex_stream(rate=0)", "E0904"),
        ("code_trace(lines=1)", "E0904"),
        ('shader_graph(passes=["a"])', "E0904"),
        ("spark_telemetry(foo=7)", "E0904"),
        ("custom_canvas()", "E0904"),
        ("custom_canvas(nodes=[(1,2),3])", "E0904"),
        ("custom_canvas(bars=[sin(t)/0])", "E0904"),
        ("custom_canvas(bars=[1/t])", "E0904"),
        ("custom_canvas(bars=[run(t)])", "E0904"),
        ("custom_canvas(nodes=[(1,t)], grid=99)", "E0904"),
    ],
)
def test_invalid_subframes_have_diagnostics(invalid, code):
    source = FILM.read_text().replace("memory_banks(banks=m.font.banks, rate=3)", invalid, 1)
    with pytest.raises(BeatError) as err:
        check(source, FILM.parent)
    assert code in err.value.codes


@pytest.mark.parametrize(
    "before,after,code",
    [
        ('focus_slab "ROMC"', 'focus_slab "unknown"', "E0904"),
        ('layer "GSUB"', 'layer "ROMC"', "E0904"),
        ('focus_slab "ROMC"', 'focus_slab "ROMC" wobble', "E0105"),
        ('focus_slab "ROMC"', "focus_slab 2", "E0904"),
        ("camera_orbit(yaw=38, pitch=6)", "camera_orbit(yaw=61)", "E0901"),
        ("camera_orbit(yaw=38, pitch=6)", "camera_orbit(10, -11)", "E0901"),
        ("camera_orbit(yaw=38, pitch=6)", "camera_orbit(10, 1px)", "E0901"),
        ("cutaway: true", "cutaway: false", "E0904"),
        ("cutaway: true", 'cutaway: true; focus_slab "ROMC"', "E0103"),
        ("slice_plane(0.5 - 0.48 * cos(u * 6.283))", "slice_plane(2)", "E0904"),
        ("slice_plane(0.5 - 0.48 * cos(u * 6.283))", "slice_plane(0, 1)", "E0904"),
        ("color=cobalt", "color=cyan", "E0105"),
    ],
)
def test_bad_cameras_and_materials(before, after, code):
    with pytest.raises(BeatError) as err:
        check(FILM.read_text().replace(before, after, 1), FILM.parent)
    assert code in err.value.codes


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
                body, _ = _card_html(deck.beats[1].card, "3:4", "v11", 1, len(deck.beats), 2)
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
        body, _ = _card_html(deck.beats[1].card, "3:4", "v11", 1, len(deck.beats), 2)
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
