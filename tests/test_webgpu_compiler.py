"""Verify the scene language, mathematical clock and actual native shader output."""

import json
import math
import struct
from pathlib import Path

import pytest

from explainer_dsl.cli import main
from explainer_dsl.diagnostics import BeatError
from explainer_dsl.webgpu_compiler import Compiled, compile_beat, parse_scenes, spring
from explainer_dsl.webgpu_renderer import CLOCK, Renderer

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def test_scene_timing_and_defaults():
    intro, outro = parse_scenes("""deck "Two" {
        scene 0.5s { gpu_particles(41, field=vortex) }
        scene 2s "#020304" { sdf_morph(from=box, to=ring, start=0.5s) }
    }""")
    assert intro.layers[0].args["count"] == 41
    assert intro.layers[0].args["field"] == "vortex"
    assert outro.start == 0.5
    assert outro.background == "#020304"
    assert outro.layers[0].args["duration"] == 1.5


@pytest.mark.parametrize(
    "bad",
    [
        "gpu_particles(0)",
        "gpu_particles(42.1)",
        "gpu_particles(1000001)",
        "gpu_particles(1,field=wind)",
        "gpu_particles(1, count=2)",
        "gpu_particles(1, typo=0)",
        "gpu_particles(2, start=2s)",
        "gpu_particles(2, end=3s)",
        "gpu_particles(3s)",
        "gpu_particles(field=curl, 10)",
        "gpu_text_layer(42)",
        'gpu_text_layer("")',
        'gpu_text_layer("A",stiffness=0)',
        'gpu_text_layer("A",damping=-2)',
        'gpu_text_layer("A",color="#aa")',
        "sdf_boolean(op=nand)",
        "sdf_morph(to=ring)",
        "sdf_morph(from=grid,to=cat)",
        "sdf_morph(from=ring,to=box,duration=0s)",
        "sdf_boolean(op=union,smooth_k=-1)",
        "bloom(1.1)",
        "dof(0.5)",
        "unknown()",
        "gpu_particles(32); bloom(0.1); bloom(0.2)",
    ],
)
def test_diagnostics_before_device_creation(bad):
    with pytest.raises(BeatError) as error:
        compile_beat('deck "Bad" {\n scene 2s { ' + bad + " }\n}")
    assert error.value.diagnostics[0].span.line == 2
    assert "E0900" in error.value.codes


def test_single_uniform_and_timestamp_layout():
    assert CLOCK.size == 16
    assert CLOCK.pack(2.5) == struct.pack("<4f", 2.5, 0, 0, 0)


def test_spring_analytic_limits():
    assert spring(-1, 100, 4) == 0
    assert spring(math.pi / 10, 100, 0) == pytest.approx(2)
    assert spring(0.1, 100, 20) == pytest.approx(1 - 2 / math.e)
    assert spring(1, 2, 3) == pytest.approx(1 - 2 / math.e + math.exp(-2))
    assert spring(0.35, 100, 4) > 1
    assert spring(100, 100, 1000) == pytest.approx(1, abs=5e-5)
    with pytest.raises(ValueError):
        spring(0.2, -2, 3)


def test_write_shader_and_atlas(tmp_path):
    pytest.importorskip("PIL")
    source = EXAMPLES / "webgpu_showcase.beat"
    path = tmp_path / "hero.wgsl"
    assert main(["webgpu", str(source), "-o", str(path)]) == 0
    info = json.loads(path.with_suffix(".json").read_text())
    assert info["particles"] == 72000 and info["seconds"] == 22
    raw = path.with_suffix(".r8").read_bytes()
    assert len(raw) == math.prod(info["atlas_size"])
    assert min(raw) == 0 and max(raw) == 255
    assert Compiled.read(path) == compile_beat(source.read_text())
    path.with_suffix(".r8").write_bytes(b"bad")
    with pytest.raises(ValueError, match="atlas size"):
        Compiled.read(path)


def test_cli_checks_scenes_and_rejects_mixed_decks(tmp_path, capsys):
    assert main(["check", str(EXAMPLES / "webgpu_benchmark.beat")]) == 0
    assert "scenes=1 seconds=5" in capsys.readouterr().out
    source = tmp_path / "mixed.beat"
    source.write_text('deck "X" { scene 1s { gpu_particles(16) }; hook "unhandled" }')
    assert main(["check", str(source)]) == 1
    assert "E0900" in capsys.readouterr().err


@pytest.fixture(scope="module")
def device():
    wgpu = pytest.importorskip("wgpu")
    if not wgpu.gpu.enumerate_adapters_sync():
        pytest.skip("no WebGPU adapter")
    return wgpu.gpu.request_adapter_sync().request_device_sync()


def test_compiled_springs_on_gpu(device):
    # Exercise the generated function on-device for all damping regimes.
    from wgpu.utils.compute import compute_with_buffers

    program = compile_beat('deck "Clock" { scene 1s { gpu_particles(1) } }')
    code = (
        program.wgsl
        + """
        @group(0) @binding(6) var<storage, read_write> values: array<f32>;
        @compute @workgroup_size(1) fn main(@builtin(global_invocation_id) id: vec3u) {
            values[id.x] = spring(0.23, 100.0, f32(id.x)*10.0);
        }
    """
    )
    values = compute_with_buffers({}, {6: (5, "f")}, code)[6]
    assert list(values) == pytest.approx([spring(0.23, 100, i * 10) for i in range(5)], abs=2e-5)


def test_unaligned_readback_scene_cuts_and_order(device):
    source = """deck "Cuts" {
      scene 1s "#120012" { gpu_bar(65,height=5,x=0,y=0,color="#ff3300") }
      scene 1s "#008800" { gpu_bar(65,height=5,x=0,y=0,color="#005500") }
    }"""
    r = Renderer(compile_beat(source, 65, 5), device=device)
    frames = list(r.frames([0.0, 0.5, 1.0, 0.5, 0.0]))
    assert frames[0] == frames[4] == bytes.fromhex("120012ff") * 325
    assert frames[2] == bytes.fromhex("008800ff") * 325
    assert frames[1] == frames[3] != frames[0]
    assert frames[1][:4] == bytes.fromhex("ff3300ff")
    assert frames[1][-4:] == bytes.fromhex("120012ff")
    with pytest.raises(ValueError):
        r.frame(2.0)


@pytest.mark.parametrize("mode", ["curl", "orbital", "vortex"])
def test_real_particle_draw_and_seek(device, mode):
    source = f"""deck "P" {{
      scene 5s {{
        gpu_particles(1097, field={mode}, x=88, y=72, radius=49, color="#ffaa23")
        dof(0.65)
        bloom(0.45)
        camera_dolly(0.4)
      }}
    }}"""
    r = Renderer(compile_beat(source, 176, 144), device=device)
    a, b, c = r.frames([2.5, 0.5, 2.5])
    assert a == c != b
    assert len(set(a[::4])) > 30


def test_boolean_operations_produce_different_masks(device):
    pixels = []
    for op in ("union", "subtract", "smooth_union"):
        source = f"""deck "S" {{ scene 1s {{
            sdf_boolean(op={op},a=circle,b=ring,x=64,y=64,radius=44,smooth_k=0.45)
        }} }}"""
        data = Renderer(compile_beat(source, 128, 128), device=device).frame(0.25)
        pixels.append(sum(value > 128 for value in data[::4]))
    union, subtract, smooth = pixels
    assert 0 < subtract < union < smooth


def test_full_pipeline_at_delivery_resolution(device):
    pytest.importorskip("PIL")
    program = compile_beat((EXAMPLES / "webgpu_showcase.beat").read_text())
    r = Renderer(program, device=device)
    intro, morph, cloud, repeat = r.frames([2.5, 8.5, 13.5, 13.5])
    assert len(intro) == 1080 * 1440 * 4
    assert intro != morph != cloud == repeat
    assert max(intro[0::4]) == 255
    assert r.frame(2.5) == intro
