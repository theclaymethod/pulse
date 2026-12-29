---
name: pulse
description: Author or fix .pulse explainer decks, render videos with bin/pulse, or diagnose Pulse narration and export checks. Excludes music beats and generic video editing.
---

# Pulse explainer videos

Run commands from the pulse checkout containing `bin/pulse` and `examples/`. A copied skill contains instructions only. Use a fresh output name for each project.

## Check the workstation

Install uv, Python 3.11+, FFmpeg with ffprobe, and Chrome or Chromium. On Linux put `google-chrome` or `chromium` on PATH. The native renderer uses Chrome and FFmpeg on Linux and macOS. Omit `--backend` to select it.

```sh
uv sync --locked
uv run bin/pulse doctor
```

The entry-point warning from uv is harmless with the checkout launcher. Read individual checks even on exit 1. For this deck workflow, exit 0 requires the core tools plus xAI credentials or a ready offline VoxCPM2 installation. Linux checks only xAI for that speech requirement and uses proportional word timing. macOS also requires Bloodshot and MLX Whisper **for doctor to pass**, even though silent Chrome renders need neither. Gemini and OpenAI checks only detect keys. Missing optional providers can print FAIL on exit 0.

Fix missing core tools before capture. If only speech, alignment or Bloodshot is missing, proceed with this silent example. Static checking alone needs neither a browser nor a voice.

## Render without sending text anywhere

```sh
mkdir -p out
cat > out/pickup.pulse <<'DECK'
deck "Check before capture" : Explainer<3:4, 5s..12s> {
  style "swiss"
  hold 2.5s
  hook "Catch errors *early*": 1.5s
  proof "Read the diagnostic": media "../examples/evidence/diagnostics.png"
  stamp "Fix the source": 2s, done "Read the error" "Edit the deck", live "Check again"
}
DECK
uv run bin/pulse check out/pickup.pulse &&
  uv run bin/pulse render out/pickup.pulse --target portrait -o out/pickup.mp4
```

## Adapt the deck

- Pair `Explainer<3:4>` with `--target portrait` (1080×1440), `16:9` with `landscape` (1920×1080), or `1:1` with `square` (1080×1080). Keep an explicit style for ordinary 3:4 cards or the checker can reject the aspect. Try `swiss`, `obsidian` or `hinoki`. See `uv run bin/pulse render --help` for styles.
- Open with a `hook`. Show a capture with `proof`, a change with `delta`, alternatives with `split`, a process with `flow` or `timeline`, and measured values with `callout`, `rank` or `bar_compare`. Use `flag` for limits and `stamp` for the outcome. See `examples/minimal.pulse` for file and metric bindings. Resolve evidence relative to the deck and use real source values.
- The header range budgets the whole deck. `hold` sets the default for subsequent silent cards. A local `: 1.5s` or `for 1.5s` overrides it. Each kind has its own limits in `pulse_deck/ir.py`. For native narration replace the hook duration with `{ say "Catch errors early." }`. Check again. Speech timing is estimated until synthesis, so inspect the measured timeline and shorten lines that overrun.
- For speech, follow [voice setup and external audio](references/voices.md) before rendering. For silence omit all speech, keep explicit timing and use `render`. `ship` needs narration.
- Keep WebGL contexts at zero. For GPU scenes use WebGPU only. If unavailable, report `WebGPU required` and stop that render.

On macOS with Bloodshot and its Metal project renderer installed, optionally run the following. Export creates an editable bundle. The second command renders it.

```sh
uv run bin/pulse export out/pickup.pulse --to bloodshot out/metal
bloodshot project render out/metal/bloodshot.json --engine metal -o out/metal.mp4
```

## Verify the delivered MP4

Read the native render summary for `decode:0 black:0` and check `receipt.webgl_contexts` equals 0 in `out/pickup.manifest.json`. Open `out/pickup-contact.png` and inspect every card for missing evidence, clipped type and poor contrast. Play through cuts and listen for clipped speech or unintended gaps.

After a remux or another renderer, check the actual final file again. Set `film` to its path.

```sh
film=out/pickup.mp4
ffmpeg -hide_banner -nostats -xerror -i "$film" -vf blackframe=amount=98:threshold=38 -an -f null -
ffmpeg -hide_banner -nostats -i "$film" -vn -af ebur128=peak=true -f null -
```

Require successful decode and zero black-frame detections (no `Parsed_blackframe` frame lines). For speech, target integrated `I` near −14 LUFS in the final summary. Skip loudness for silence. Return the source, MP4, contact sheet and measured results. Manifests can contain absolute paths, so review them before sharing.
