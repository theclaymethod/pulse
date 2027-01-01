# Pulse

https://github.com/theclaymethod/pulse/releases/download/v2.2.1/Pulse-v7.mp4

*(Watch [Pulse-v7.mp4](https://github.com/theclaymethod/pulse/releases/download/v2.2.1/Pulse-v7.mp4) — rendered on Pulse v2.2.0 + Metal.)*

Pulse is a plain-text storytelling language written in [Blood](https://github.com/anomalyco/blood). Agents write a short script — **278 tokens** instead of **2,470** for the same explainer in HTML (**8.9× fewer**, `tiktoken o200k_base`) — and Pulse compiles it straight to a verified, voiced, Metal-rendered MP4 at **182 fps** average and **96.6 MB** peak RSS ([benchmark](launch/pulse/v7/BENCHMARK.md)). Zero Python. Zero WebGL.

## Agent / Grok Bot Prompt

```text
Set up Pulse from https://github.com/theclaymethod/pulse and read its skill at skills/pulse/SKILL.md.
```

Install the skill locally:

```sh
./scripts/install-skill.sh
```

## Quickstart

With the [pinned SDK](pulse/stack.lock.json) installed, the build uses its bundled compiler by default. To use Blood `0.0.30`, set `export BLOOD_BIN="$(command -v blood)"` first.

```sh
# 1. Build the native Blood CLI, renderer, and verifier
./cli/build.sh && ./update/build.sh && ./delivery/build.sh

# 2. Check timing, contrast, and motion before rendering
bin/pulse update update/explainers/intent-debt.pulse --check \
  --theme update/themes/update.bleed#kurzgesagt

# 3. Render with Edge or Gemini TTS and verify the MP4 (add --aspect 16:9|9:16|1:1 for other formats)
bin/pulse update update/explainers/intent-debt.pulse \
  --theme update/themes/update.bleed#kurzgesagt \
  --voice edge:en-US-AvaMultilingualNeural --rate +60% \
  -o out/intent-debt.mp4
bin/pulse verify out/intent-debt.mp4 --width 1080 --height 1440 --audio
```

Supports `3:4` (`1080×1440`, default), `16:9` (`1920×1080`), `9:16` (`1080×1920`), and `1:1` (`1080×1080`) via `--aspect` or `aspect 16:9` in a script. Run `bin/pulse update --help` for the full grammar on one screen, or read [update/AUTHORING.md](update/AUTHORING.md) and [skills/pulse/SKILL.md](skills/pulse/SKILL.md).

## Capture a local WebGPU scene

Build with `./cli/build.sh && ./capture/build.sh`. Install Chrome (or set
`PULSE_CHROME`), FFmpeg and ffprobe. Start the relevant server in its own
checkout, then run the matching command from Pulse.

| Scene | Server command |
| --- | --- |
| Slop City ([Relic](https://github.com/theclaymethod/vengeance) root, with [its materials baked](https://github.com/theclaymethod/vengeance/tree/main/examples/slop-city#set-up)) | `python3 -m http.server 17907 --bind 127.0.0.1` |
| Singularity (`visual-cstack-singularity`) | `python3 -m http.server 8918 --bind 127.0.0.1` |
| Relic (repository root) | `python3 -m http.server 17907 --bind 127.0.0.1` |

```sh
bin/pulse capture slop-city 'http://127.0.0.1:17907/examples/slop-city/?road=rain' 180 -o out/slop-city.mp4
bin/pulse capture singularity http://127.0.0.1:8918/ 180 -o out/disk.mp4
bin/pulse capture relic http://127.0.0.1:17907/examples/fire/ 180 --target portrait -o out/fire.mp4
```

The count is frames at 60 fps (180 gives three seconds). Default size is
1920×1080. Capture records the visible viewport including controls, without audio.
Pulse enables Slop City measure mode and steps the route at 30 Hz (60 for swing).
Singularity uses the scene's initial camera and advances disk time with `freeze`.
Relic accepts other animated `examples/<name>/` pages that use the main
window's animation frames. Pulse steps those callbacks, `performance.now()` and
`Date.now()` together. Network requests, timers and workers still use real time.

Use trusted local URLs. Pulse waits for WebGPU work before each screenshot,
rejects WebGL requests and reports `webgl_contexts=0` on success. Supply one
`-o NAME.mp4`. A successful capture replaces a regular file only after checking
the opening image and decoded frame count. Failures preserve the previous movie.

## Dialogue, Acting, and Geometry

```text
explain Why Friday Deploys Break
hook Friday at *4:55 PM*
actor stick celebrate at left | Ready to ship!
actor ponytail shrug at right | On a Friday?
say Two characters trade dialogue right on stage.
```

- **Rigs:** `stick`, `ponytail`, `hat` (XKCD), `bird`, `bird2` (Kurzgesagt), `pi`, `pi2` (3B1B).
- **Poses:** `point`, `push`, `lift`, `shrug`, `think`, `react`, `celebrate`, `walk`, `listen`.
- **Math planes:** `plane x, y | vec v: 3,2 | vec w: -1,3* | curve sin` with live animated tangents.
- **Examples:** [character acting](launch/pulse/character-acting/proof.pulse) · [two-character dialogue](launch/pulse/dialogue/proof.pulse).

## 16 Themes & 5 Audio-Reactive Metal Shaders

Pass `--theme update/themes/update.bleed#MODE` (`>= 7:1` ink contrast, `>= 3.1:1` fading contrast):

- **Base:** `Paper`, `Signal`, `Blueprint`, `Poster`.
- **Creator:** `kurzgesagt`, `xkcd`, `mustard`, `vox`, `3b1b`, `wendover`, `welch`, `fireship`, `riso`, `blood`, `codingtrain`.
- **Knit:** `knit` — pair with `shader knit` to dye type, charts, lists, and actors into Metal stockinette wool that unravels cleanly across cuts.
- **Shaders (`shader NAME...`):** `field`, `ribbon`, `beat`, `ink`, `knit`, or `none` ([example](update/examples/shaders/shaders.pulse) · [knit example](update/examples/shaders/knit.pulse)).

## Repo Layout

| Path | Role |
|---|---|
| [cli/](cli/) | Native Blood `pulse` CLI (`bin/pulse`) |
| [update/](update/) | Explainer & agent-update DSL, layout/actor engine, 16 Bleed themes, 5 Metal shaders |
| [bleed/](bleed/) | Native Blood `.bleed` theme compiler |
| [delivery/](delivery/) | MP4 & audio verifier (`bin/pulse verify`) |
| [gpu/](gpu/) | Standalone WGSL/Metal scene host |
| [deck/](deck/) | Typed `.pulse` graphic deck compiler |
| [tests/](tests/) | Bloodwork end-to-end test suite (`./tests/run smoke`) |
| [launch/pulse/v7/](launch/pulse/v7/) | Source, WGSL shaders, score, and [BENCHMARK.md](launch/pulse/v7/BENCHMARK.md) for `Pulse-v7.mp4` |
| [skills/pulse/SKILL.md](skills/pulse/SKILL.md) | Agent skill reference |

MIT License — see [LICENSE](LICENSE).

## Build a presentation and a silent film from one deck

Build the CLI and update renderer as above, then run `./deck/build.sh`.
Keep a chart image and clip next to the deck. For example, save this as
`slides.pulse` alongside `chart.png` and `motion.mp4`.

```pulse
deck "A week of sample orders" {
  use chart = file("chart.png")
  hook "Where did orders come from?" { say "Compare the shop with the website." }
  proof chart "Weekly orders" { say "The website took more orders than the shop." }
  callout "Follow the web orders" { clip "motion.mp4"; say "Watch the same orders move from the ring into bars." }
  flag "Which channel led?" { choices "Store" "Web"; chosen "Web"; say "Most orders came from the website." }
}
```

```sh
bin/pulse build slides.pulse --target essay -o slides.html
bin/pulse build slides.pulse --target portrait -o film.mp4
```

The HTML embeds both assets. The film uses the checked beat durations at 30 fps.
The example gives the clip 2.6 seconds on screen. A longer clip cuts to the
answer at that point. The `say` lines set timing without calling a voice service.
Use distinct output stems to keep both manifests.

The film path supports an opening hook, media cards with headings and a closing
choice with a selected answer. It uses the update renderer's kinetic and rig
layouts. HTML styles stay in the essay. Use paths without whitespace for film
media. For custom camera moves, narration or additional scene types, use
[update scripts](update/AUTHORING.md).

### Check a moving clip against the film

Give each clip `for 2s` for a 60-frame comparison at 30 fps. Seek the embedded
video to `(n + 0.5) / 30` seconds and the film to `(start + n + 0.5) / 30`,
where `start` is the first film frame of the clip, counted from zero. Wait for
the presented frame with `requestVideoFrameCallback` and check its `mediaTime`.
Try frames 59, 4, 31, 0 and 45 in that order to catch stale frames after a
backward jump. Compare the visible media region after scaling and encoding.

For source captures, compare the same poses against sequential playback before
encoding. At time `t = n / 30` the Pillars sweep uses phase `-0.4 + 0.4 * t`
and tilt `34 * sin(phase)` in degrees. Reset the frame clock and use the first
moving exposure. Paper's fan opens from rest with `1 - exp(-3.2 * t)` with
motion enabled and no drag. These shortcuts belong to those scenes. For a
settled exposure or a gesture with history, capture sequentially and use the
resulting clip. Pulse checks for missing and empty files, but cannot tell
whether a still frame was intentional.
