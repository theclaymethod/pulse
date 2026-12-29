"""Offscreen WebGPU capture with bounded, pipelined RGBA readback."""

from __future__ import annotations

import struct
import subprocess
from collections import deque
from contextlib import closing
from itertools import islice
from pathlib import Path
from time import perf_counter

from .webgpu_compiler import Compiled

CLOCK = struct.Struct("<f12x")


def encoder(width, height, fps, frames, out, png_sequence=None, crf=16, *, pitch=None):
    # Raw WebGPU rows are padded to 256 bytes. Crop the padding in FFmpeg
    # before scaling so the pipe can consume the mapped buffer directly.
    raw_width = pitch // 4 if pitch else width
    crop = f"crop={width}:{height}:0:0," if raw_width != width else ""
    source = (
        ["-i", str(png_sequence)]
        if png_sequence
        else ["-f", "rawvideo", "-pixel_format", "rgba", "-video_size", f"{raw_width}x{height}", "-i", "pipe:0"]
    )
    return [
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-framerate",
        str(fps),
        *source,
        "-vf",
        crop + "scale=in_range=full:out_range=tv:out_color_matrix=bt709:flags=lanczos,format=yuv420p,setsar=1",
        "-frames:v",
        str(frames),
        "-r",
        str(fps),
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        str(crf),
        "-profile:v",
        "high",
        "-pix_fmt",
        "yuv420p",
        "-chroma_sample_location",
        "left",
        "-g",
        str(fps),
        "-colorspace",
        "bt709",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-an",
        "-movflags",
        "+faststart",
        str(out),
    ]


class Renderer:
    """One pipeline per compiled deck, with a bounded ring of asynchronous readbacks."""

    def __init__(self, program: Compiled, *, device=None):
        import wgpu

        self.program = program
        self.device = d = (
            device or wgpu.gpu.request_adapter_sync(power_preference="high-performance").request_device_sync()
        )
        self.info = dict(d.adapter.info)
        self.width, self.height = program.width, program.height
        self.pitch = (self.width * 4 + 255) & ~255
        self.frame_bytes = self.pitch * self.height
        # Double-buffer batches, limiting each slot to 24 MiB or one large frame.
        self.batch_size = max(1, min(4, (24 << 20) // self.frame_bytes))
        self.stride = max(CLOCK.size, d.limits["min-uniform-buffer-offset-alignment"])
        self.times = bytearray(self.stride * self.batch_size)
        self.clock = d.create_buffer(size=len(self.times), usage=wgpu.BufferUsage.UNIFORM | wgpu.BufferUsage.COPY_DST)
        self.buffers = [
            d.create_buffer(
                size=self.batch_size * self.frame_bytes, usage=wgpu.BufferUsage.COPY_DST | wgpu.BufferUsage.MAP_READ
            )
            for _ in range(2)
        ]
        target = wgpu.TextureUsage.RENDER_ATTACHMENT
        self.output = d.create_texture(
            size=(self.width, self.height, 1), format="rgba8unorm", usage=target | wgpu.TextureUsage.COPY_SRC
        )
        self.view = self.output.create_view()
        module = d.create_shader_module(code=program.wgsl)
        sampler = d.create_sampler(min_filter="linear", mag_filter="linear")
        self.scene_view = self.view
        self.compute = self.finish = None
        resources = {4: sampler}

        def binds(pipeline, ids):
            layout = pipeline.get_bind_group_layout(0)
            groups = []
            for slot in range(self.batch_size if 0 in ids else 1):
                resources[0] = {"buffer": self.clock, "offset": slot * self.stride, "size": CLOCK.size}
                groups.append(d.create_bind_group(
                    layout=layout, entries=[{"binding": i, "resource": resources[i]} for i in ids]
                ))
            return pipeline, groups if 0 in ids else groups * self.batch_size

        def pipeline(vert, frag, ids, blend=None):
            pipe = d.create_render_pipeline(
                layout="auto",
                vertex={"module": module, "entry_point": vert},
                fragment={
                    "module": module,
                    "entry_point": frag,
                    "targets": [{"format": "rgba8unorm", "blend": blend}],
                },
            )
            return binds(pipe, ids)

        self.draws = [(pipeline("fullscreen", "backdrop", [0]), 3, 1)]
        if program.particles:
            storage = d.create_buffer(size=32 * program.particles, usage=wgpu.BufferUsage.STORAGE)
            resources[1] = resources[2] = {"buffer": storage}
            self.compute = binds(
                d.create_compute_pipeline(layout="auto", compute={"module": module, "entry_point": "particles"}),
                [0, 1],
            )
            additive = {"src_factor": "one", "dst_factor": "one", "operation": "add"}
            points = pipeline("point_vertex", "point_fragment", [2], {"color": additive, "alpha": additive})
            self.draws.append((points, 6, program.particles))
        if program.text_layers:
            w, h = program.atlas_size
            mask = d.create_texture(
                size=(w, h, 1),
                format="r8unorm",
                usage=wgpu.TextureUsage.TEXTURE_BINDING | wgpu.TextureUsage.COPY_DST,
            )
            d.queue.write_texture({"texture": mask}, program.atlas, {"bytes_per_row": w}, (w, h, 1))
            resources[3] = mask.create_view()
            over = {
                "color": {"src_factor": "src-alpha", "dst_factor": "one-minus-src-alpha", "operation": "add"},
                "alpha": {"src_factor": "one", "dst_factor": "one-minus-src-alpha", "operation": "add"},
            }
            self.draws.append((pipeline("text_vertex", "text_fragment", [0, 3, 4], over), 6, program.text_layers))
        if program.post:
            scene = d.create_texture(
                size=(self.width, self.height, 1),
                format="rgba8unorm",
                usage=target | wgpu.TextureUsage.TEXTURE_BINDING,
            )
            resources[5] = self.scene_view = scene.create_view()
            self.finish = pipeline("fullscreen", "finish", [0, 4, 5])

    def _record(self, cmd, slot, buffer):
        if self.compute:
            compute = cmd.begin_compute_pass()
            compute.set_pipeline(self.compute[0])
            compute.set_bind_group(0, self.compute[1][slot])
            compute.dispatch_workgroups((self.program.particles + 63) // 64)
            compute.end()

        def draw(view, layers):
            render = cmd.begin_render_pass(
                color_attachments=[
                    {"view": view, "load_op": "clear", "store_op": "store", "clear_value": (0, 0, 0, 1)}
                ]
            )
            for (pipe, groups), vertices, instances in layers:
                render.set_pipeline(pipe)
                render.set_bind_group(0, groups[slot])
                render.draw(vertices, instances)
            render.end()

        draw(self.scene_view, self.draws)
        if self.finish:
            draw(self.view, [(self.finish, 3, 1)])
        cmd.copy_texture_to_buffer(
            {"texture": self.output},
            {"buffer": buffer, "offset": slot * self.frame_bytes, "bytes_per_row": self.pitch},
            (self.width, self.height, 1),
        )

    def _submit(self, batch, buffer):
        for slot, t in enumerate(batch):
            if not 0 <= t < self.program.seconds:
                raise ValueError(f"timestamp outside [0, {self.program.seconds})")
            CLOCK.pack_into(self.times, slot * self.stride, t)
        cmd = self.device.create_command_encoder()
        for slot in range(len(batch)):
            self._record(cmd, slot, buffer)
        # Queue order protects the uniform slices until this submission finishes.
        self.device.queue.write_buffer(self.clock, 0, self.times)
        self.device.queue.submit([cmd.finish()])
        return buffer.map_async("READ", size=len(batch) * self.frame_bytes)

    def _mapped_batches(self, times):
        """Borrow padded RGBA until the next iteration or close."""
        times = iter(times)
        pending = deque()
        free = deque(self.buffers)
        try:
            while free or pending:
                while free:
                    batch = tuple(islice(times, self.batch_size))
                    if not batch:
                        free.clear()
                        break
                    buf = free.popleft()
                    pending.append((buf, self._submit(batch, buf)))
                if not pending:
                    break
                buf, ready = pending.popleft()
                ready.sync_wait()
                try:
                    yield buf.read_mapped(copy=False)
                finally:
                    buf.unmap()
                free.append(buf)
        finally:
            for buf, ready in pending:
                ready.sync_wait()
                buf.unmap()

    def frames(self, times):
        """Yield owned, tightly packed RGBA bytes in input order."""
        row = self.width * 4
        with closing(self._mapped_batches(times)) as batches:
            for data in batches:
                for start in range(0, len(data), self.frame_bytes):
                    end = start + self.frame_bytes
                    if row == self.pitch:
                        yield bytes(data[start:end])
                    else:
                        yield b"".join(data[i : i + row] for i in range(start, end, self.pitch))

    def frame(self, seconds):
        with closing(self.frames([seconds])) as frames:
            return next(frames)


def render_video(program: Compiled, out: Path, fps=60, crf=16):
    if program.width % 2 or program.height % 2 or fps <= 0:
        raise ValueError("H.264 requires even dimensions and a positive frame rate")
    n = round(program.seconds * fps)
    if n < 1:
        raise ValueError("no frames at this frame rate")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    start = perf_counter()
    renderer = Renderer(program)
    ready = perf_counter()
    cmd = encoder(program.width, program.height, fps, n, out, crf=crf, pitch=renderer.pitch)
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as ffmpeg:
        with closing(renderer._mapped_batches(i / fps for i in range(n))) as batches:
            for data in batches:
                ffmpeg.stdin.write(data)
        ffmpeg.stdin.close()
        if ffmpeg.wait():
            raise subprocess.CalledProcessError(ffmpeg.returncode, cmd)
    end = perf_counter()
    return {
        "adapter": renderer.info["device"],
        "backend": renderer.info["backend_type"],
        "frames": n,
        "setup": ready - start,
        "stream_encode": end - ready,
        "wall": end - start,
    }
