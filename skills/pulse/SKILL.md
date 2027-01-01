---
name: pulse
description: Author, check, render, rescore, and verify Pulse explainer videos, UI walkthroughs, and agent updates with `bin/pulse` (Blood + Metal/Bloodshot + Bleed themes). Use when making short explainers, agent briefings, UI walkthroughs, or launch trailers, or diagnosing Pulse checks, themes, focus optics, and narration.
---

# Pulse

## Rendering policy

Use the Blood renderer through `bin/pulse` or Bloodshot for every film, cut, composite, overlay, transition and contact sheet. On macOS select `--backend avfoundation` for film rendering. `bin/pulse` hard-fails on `--backend ffmpeg` by default. Keep timing and layer decisions in Pulse or Blood source. Never run FFmpeg directly, generate filtergraphs, select its backend or hide a call behind a wrapper. Treat historical launch scripts as edit references only.

- **Comparisons (`side-by-side`, `top-bottom`, `wipe`):** use `bin/pulse compare --before A --after B --layout wipe -o out.mp4 --qa`.
- **Multi-clip cuts, captions & transitions:** use `bin/pulse compose spec.json -o out.mp4 --qa` (compiles directly to Bloodshot Metal/VideoToolbox + `bin/pulse verify`).
- **Launch guardrails & deterministic rig ingestion:** use `bin/pulse manifest verify PROJECT --next vN` (enforces 64-hex SHA-256 pins, Blood-only active scripts, and `webgl_contexts == 0`) and `bin/pulse ingest RIG_DIR [--manifest MANIFEST.yaml --write] [--emit-evidence FILE.json]`.

If a required operation lacks a native path, implement it in Blood/Bloodshot or report the exact gap and preserve the last verified master. Run `bin/pulse verify` on the result and inspect the picture and sound. Flag remaining internal FFmpeg use in the handoff. Pulse still has legacy capture, rig compositing, audio mixing, mux and verification dependencies. See `delivery/README.md` in the Pulse checkout for migration details.

Plain-text storytelling DSL compiled to native Blood + Metal/Bloodshot video (`1080×1440` portrait default, `30 fps`, zero Python, zero WebGL; **278 tokens** vs. **2,470** for equivalent HTML — **8.9× fewer**, `tiktoken o200k_base`).

## Workflow

1. **Draft:** run `bin/pulse update --help` (full grammar on one screen) or start from `update/templates/`.
2. **Storyboard (`<1 s`):** run `bin/pulse update my.pulse --stills sheet.png` to inspect 1 settled Metal frame per beat before spending TTS or encoding.
3. **Preflight:** run `bin/pulse update my.pulse --check --voice gemini:Kore --rate +60% -o out/my.mp4` to measure/cache voice, check `U1`–`U4` (all `>5 s` holds reported together), and run Bloodshot motion/overflow/contrast checks.
4. **Render & Verify:**
   ```sh
   bin/pulse update my.pulse --theme update/themes/update.bleed#kurzgesagt \
     --voice gemini:Kore --rate +60% -o out/my.mp4
   bin/pulse verify out/my.mp4 --width 1080 --height 1440 --audio [--cues my.pulse]
   ```
5. **Rescore without re-rendering video:** edit `sfx` / `music` / `--voice` and run:
   ```sh
   bin/pulse sound my.pulse --in out/my.mp4 -o out/my-v2.mp4
   ```

## Core Rules of Thumb

| Write | Avoid |
|---|---|
| `explain TITLE` or `update TITLE` | raw HTML/CSS or hand-keyframed timelines |
| Picture cue, then `say TEXT` | frame numbers on every line (only for manual timing) |
| Plain English for a zero-context viewer (2–3 key points) | file paths, ticket IDs, code names, or filler ("seamless") |
| `<= 20` spoken words per picture at `+60%` (`<= 5 s`) | 40-word paragraphs over one static card (`U4`) |
| `keep ID` + `move` / `focus` / `accumulate` | wiping and redrawing the same diagram |
| `rig PATH` (full color default, Metal `dof8` focus on `highlight`; add `mono` if monochrome fits) | flat unguided full-screen UI dumps |
| `proof FILE LINE` citing a real local line | invented numbers |

## References (Load on Demand)

| Need | Read |
|---|---|
| Card families, persistent stage, structured pages, `rig` walkthroughs, `mono`, `focus-mode`, shaders, aspects | [references/cards-and-stage.md](references/cards-and-stage.md) |
| All 16 Bleed themes, `knit`, two-character dialogue (`stick`, `ponytail`, `hat`, `bird`, `pi`), `plane` math | [references/themes-and-acting.md](references/themes-and-acting.md) |
| Voices (`gemini`, `edge`, offline), `--stills`, `pulse sound` stream-copy rescore, cue-lock verify, pitfalls | [references/sound-and-verify.md](references/sound-and-verify.md) |
| Launch trailers (Blood / Horror house style vs. explainer format) | [references/trailer-format.md](references/trailer-format.md) |
