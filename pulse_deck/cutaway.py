"""Compile typed axial assemblies into native Bloodshot Scene3D plates."""
import math
import os
import shutil
import subprocess
from pathlib import Path

from . import syntax as s

METALS = {"brass": (0.86, 0.43, 0.105), "steel": (0.65, 0.72, 0.81), "graphite": (0.12, 0.14, 0.17)}


def lower(commands):
    def vector(arg):
        if not isinstance(arg, s.Tup) or len(arg.items) != 3 or not all(
            isinstance(x, s.Num) and not x.unit and math.isfinite(x.value) and abs(x.value) <= 100
            for x in arg.items
        ):
            raise ValueError("expected three unitless numbers in (x, y, z), each within ±100")
        return [x.value for x in arg.items]

    parts = []
    camera = gap = None
    for cmd in commands:
        match cmd.name, cmd.args:
            case "camera", (a, s.Arrow(), b) if camera is None:
                camera = [vector(a), vector(b)]
                if any(p[2] < 1 for p in camera):
                    raise ValueError("camera endpoints require z >= 1")
            case "explode", (s.Num(value=n, unit=""),) if gap is None and 0 <= n <= 10:
                gap = n
            case ("ring" | "balls"), (s.Ref(path=(metal,)), dimensions) if metal in METALS:
                a, b, c = vector(dimensions)
                if cmd.name == "ring" and not (0 < a < b and c > 0):
                    raise ValueError("ring requires (positive inner radius, larger outer radius, positive height)")
                if cmd.name == "balls" and not (3 <= c <= 64 and int(c) == c and 0 < b <= a*math.sin(math.pi/c)):
                    raise ValueError("balls requires (pitch radius, non-overlapping ball radius, count 3..64)")
                parts.append([cmd.name, metal, a, b, c])
            case _:
                raise ValueError("use camera (x,y,z) -> (x,y,z), explode 0..10, ring or balls with steel, brass or graphite")
    if camera is None or gap is None or not 2 <= len(parts) <= 12:
        raise ValueError("cutaway needs one camera, one explode distance and 2..12 parts")
    return dict(camera=camera, gap=gap, parts=parts)


def source(spec, frames, fps):
    def num(x):
        return f"{x:.8f}"

    def vec(p):
        return "v(" + ", ".join(map(num, p)) + ")"

    fields, meshes, instances = [], [], []
    parts = spec["parts"]
    heights = [c if kind == "ring" else 2*b for kind, _, a, b, c in parts]
    y = -sum(heights)/2
    for i, (kind, metal, a, b, c) in enumerate(parts):
        fields.append(f"    part{i}: bloodshot.MeshId")
        if kind == "ring":
            mesh = f"ring({num(a)}, {num(b)}, {num(c)}, {num(min(b-a,c)*.14)}, 96)"
            centers = [(0, 0)]
        else:
            mesh = f"sphere({num(b)}, 3)"
            centers = [(a*math.cos(j*math.tau/c), a*math.sin(j*math.tau/c)) for j in range(int(c))]
        meshes.append(f"        part{i}: g.add(bloodshot.Mesh3D.{mesh})")
        rise = (i - (len(parts)-1)/2)*spec["gap"]
        for x, z in centers:
            pos = f"v({num(x)}, {num(y+heights[i]/2)} + ({num(rise)})*u, {num(z)})"
            instances.append(f"            stage.scene3d.instance(r.part{i}, bloodshot.Transform3D.at({pos}), "
                             f"bloodshot.Material3D {{ albedo: {vec(METALS[metal])}, metallic: 0.93, roughness: 0.26 }})")
        y += heights[i]
    text = Path(__file__).with_suffix(".blood.in").read_text()
    for key, value in dict(FIELDS="\n".join(fields), MESHES="\n".join(meshes), INSTANCES="\n".join(instances),
                           FROM=vec(spec["camera"][0]), TO=vec(spec["camera"][1]),
                           SECONDS=num(frames/fps), MS=math.ceil(frames*1000/fps)).items():
        text = text.replace(f"@{key}@", str(value))
    return text


def render(spec, frames, fps, work, index):
    """Compile in a private SDK copy; never change the caller's Bloodshot checkout."""
    sdk = Path(os.environ.get("PULSE_BLOODSHOT_SDK", "")).expanduser().resolve()
    if not (sdk / "scripts/bloodshot").is_file() or not (sdk / ".toolchain").is_dir():
        raise ValueError("set PULSE_BLOODSHOT_SDK to a Bloodshot v0.1.1 checkout after scripts/install-toolchain.sh")
    build = work / "sdk"
    if not build.exists():
        build.mkdir()
        for directory in ("src", "pkg", "scripts", "tools"):
            shutil.copytree(sdk / directory, build / directory)
        shutil.copyfile(sdk / "workspace.blood", build / "workspace.blood")
        (build / ".toolchain").symlink_to(sdk / ".toolchain", target_is_directory=True)
    program = work / f"cutaway-{index}.blood"
    program.write_text(source(spec, frames, fps))
    shutil.copyfile(program, build / "src/examples/flagship/beat_cutaway.blood")
    subprocess.run(["scripts/bloodshot", "build", "beat_cutaway"], cwd=build, check=True)
    output = work / f"cutaway-{index}.mp4"
    subprocess.run([str(build / "target/beat_cutaway"), "--size", "960x810", "--no-audio",
                    "--to", f"f{frames}", "-o", str(output)], cwd=build, check=True)
    return program, output
