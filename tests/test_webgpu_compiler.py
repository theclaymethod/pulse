"""Verify the scene language, mathematical clock and actual native shader output."""

import json
import math
from pathlib import Path

import pytest

from pulse_deck.cli import main
from pulse_deck.webgpu_compiler import Compiled, compile_beat, spring
from pulse_deck.webgpu_renderer import Renderer

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def test_write_shader_and_atlas(tmp_path):
    pytest.importorskip("PIL")
    source = EXAMPLES / "webgpu_showcase.pulse"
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
    assert main(["check", str(EXAMPLES / "webgpu_benchmark.pulse")]) == 0
    assert "scenes=1 seconds=5" in capsys.readouterr().out
    source = tmp_path / "mixed.pulse"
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
    program = compile_beat((EXAMPLES / "webgpu_showcase.pulse").read_text())
    r = Renderer(program, device=device)
    intro, morph, cloud, repeat = r.frames([2.5, 8.5, 13.5, 13.5])
    assert len(intro) == 1080 * 1440 * 4
    assert intro != morph != cloud == repeat
    assert max(intro[0::4]) == 255
    assert r.frame(2.5) == intro
