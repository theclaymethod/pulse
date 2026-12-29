# pulsegpu

Native replacement for `pulse webgpu`. Blood parses and compiles the deck, `native/host.c` drives [wgpu-native](https://github.com/gfx-rs/wgpu-native) on its Metal backend only, and FFmpeg encodes. macOS arm64 only.

```sh
gpu/pulsegpu launch/shaders/titles.wgsl --fps 30 -o out/titles.mp4
gpu/pulsegpu examples/webgpu_showcase.pulse -o out/show.wgsl   # also writes .r8 and .json
gpu/pulsegpu out/show.wgsl -o out/show.mp4
```

The first run calls [build.sh](build.sh), which downloads a checksum-pinned wgpu-native and needs Pulse's pinned Blood (or `BLOOD_BIN`). `ffmpeg` must be on PATH. Deck compilation reads the shader template at `pulse_deck/webgpu.wgsl`.

A `.wgsl` input uses `fullscreen` and `backdrop` with a float clock at binding 0. Size and length come from the `.json` beside it. Without one, pass `--seconds`.
