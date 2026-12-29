# Pulse v1

Pulse is a language for directing educational films. Give a spoken phrase a name, then tell a diagram or a Bloodshot scene what to do when the viewer hears it.

```pulse
turn ride
  look at car fill 100%
  say "You start at ground level." | "The elevator climbs to floor {top}." as climb
  drive car from ground to summit during climb
```

Build the [film compiler](pulse/README.md) with a configured Bloodshot SDK. Run these commands from the checkout.

```sh
./pulse/build.sh
bin/pulse --version
bin/pulse check pulse/films/intercut/ride.pulse
bin/pulse project pulse/films/intercut/ride.pulse -o out/ride --movie
```

See the [language guide](pulse/SPEC.md), [templates](pulse/LIBRARY.md), [Bleed bridge](pulse/BLEED.md) and [tested revisions](pulse/stack.lock.json). The [launch storyboards](launch/README.md) use frames from the example films.

## Graphic decks

Pulse is a typed language for fast visual explanation. A `.pulse` deck is typechecked (budget refinements, JSON/CSV metric & media & numeral provenance, narrative typestate, and pre-render craft checks for safe margins, holds, contrast, and font floors), lowered to effect operations, and handed to a handler: `square` (1080x1080), `portrait` (1080×1440), `reel` (1080x1920), `landscape` (1920x1080), `essay` (static interactive HTML), `sheet` (contact-sheet PDF), or `publish` (real drop uploader), all from one source.

### Pick up Pulse in an agent

From the checkout root, install the [Pulse skill](skills/pulse/SKILL.md) once. Choose a user-wide or project-local destination and use either a symlink or a copy. Keep the checkout for the CLI and examples.

```sh
dest="$HOME/.agents/skills/pulse"  # or dest=".agents/skills/pulse"
mkdir -p "$(dirname "$dest")"
ln -s "$PWD/skills/pulse" "$dest"  # or cp -R skills/pulse "$dest"
```

Start a fresh session in the checkout with this three-line prompt.

```text
Use $pulse to check this checkout and explain any missing prerequisites.
Render the silent portrait example locally without calling a speech service.
Open the contact sheet and report the MP4 path, black frames and WebGL contexts.
```

### Narrate an internal brief

Use `bin/pulse render brief.pulse --internal -o brief.mp4` for an internal explainer. The same preset works with `check`, `build`, `ship`, `capture` and narrated `export` bundles, including Bloodshot. It selects VoxCPM2 Studio Narrator, keeps explicit dialogue speakers and sets a 1.5× speech floor. Faster valid deck tempos stay in effect. Pulse adjusts speech before timing the visuals, so a minimum reading hold can still outlast the spoken line. Omit `--internal` for consumer videos.

### Build a video directly from JSON

Use a fast-explainer deck or Pulse’s lowered `.deck.json`. The build runs the same static checks as `check` before synthesizing speech. A separate check needs no renderer, speech model or network.

```sh
bin/pulse check deck.json --evidence fixtures/metrics.json --json
bin/pulse build deck.json --evidence fixtures/metrics.json --style swiss \
  --target square --voice studio-narrator --strict -o out/demo.mp4
```

`build-json` and `check-json` select JSON explicitly. `build`, `render` and `check` recognize the `.json` extension. The video target defaults to the deck aspect or square. Choose one of `square`, `portrait`, `feed`, `reel` or `landscape`. The native renderer supports `swiss`, `obsidian`, `hinoki`, `braun`, `glass`, `riso`, `xkcd`, `3b1b`, `welch`, `kurzgesagt`, `mustard`, `vox`, `wendover`, `branch`, `codingtrain` and `fireship`. Use Chrome and FFmpeg locally, or select `--backend playwright` with the demo extra.

A JSON build produces the 60 fps MP4, `demo-contact.png`, `demo.manifest.json` and a `demo.eval.json` report from local `video-eval`. Evaluation runs automatically. Add `--strict` to fail on a missing evaluator, a score below 100 or a failed check. The manifest records the measured timeline, renderer receipt and evaluation. Use `vforge lint out/demo.mp4 --jsonl` for an independent media check.

### Check evidence and timing

```sh
bin/pulse check-json deck.json --evidence fixtures/metrics.json
bin/pulse check-json out/demo.deck.json --evidence ../examples/evidence/metrics.json --json
```

Paths, including repeated `--evidence` arguments, are relative to the deck. With `--json` the command prints `ok` and a list of `diagnostics`. Each error includes a code, a zero-based path such as `cards[2].voice`, the problem and a suggested repair. Errors exit 1. Keep using the renderer validator for its full schema.

```python
from pathlib import Path
from pulse_deck.json_checker import check_json, check_json_file

errors = check_json_file("deck.json", evidence=["fixtures/metrics.json"])
errors = check_json({"cards": [{"type": "callout", "text": "Tests passed",
                                "stat": "77", "voice": "We passed seventy seven tests."}]},
                    base=Path("examples"), evidence=["evidence/metrics.json"])
```

- Attach the exact JSON or CSV used for the figures. Pulse's lowering resolves bindings to display strings and drops declarations. Supply the original measurements, including any derived values that were computed in the source. An image, a number repeated in speech or a neighboring file cannot authenticate a figure.
- As an alternative to CLI attachments, the preflight accepts deck `evidence` as a path, list or name-to-path map. A file entry can be `{"path":"bench.json","sha256":"<digest prefix>"}`. Cards and claims may reference those names or attach files directly. Use CLI attachments to keep a strict renderer deck unchanged.
- Comparisons such as `3.2x`, “three point two times faster” and “50% better” need a matching measurement and a visible scope flag or explicit caveat. Store multipliers as e.g. `{"speedup":3.2}` or `{"value":3.2,"unit":"x"}`. Bind a caveat on the card or in `"claims":{"gain":{"value":"3.2x","evidence":"bench","caveat":"One laptop only"}}`. A claim can also point to a flag with a zero-based `caveated_by` index.
- The checker applies template word and timing limits, plus a default 32-second ceiling. Set `budget` to a maximum in seconds or a `[minimum, maximum]` pair. The static check estimates spoken time. After synthesis, the build checks the exact frame count against the same inclusive range. An out-of-range timeline fails with `E0204` before frame capture.

Pulse checks digits and English metric phrases in narration. An unsupported on-screen comparison reports `E0301`, a missing attachment reports `E0302` and an ungrounded spoken number reports `E0308`. Use one of `voice` or `say` per JSON card. Give an opening hook a distinct description, deck title or narration line for its poster. In `.pulse`, prefer `say "We passed {m.tests.passed} tests."` so the speech follows the evidence automatically. Raw narration can restate measured, computed or caveated values. Whole-number chart summaries and explicit approximations can round a measurement. Digit edits and spoken decimals require matching values. Structural counts, dates and versions remain ordinary prose.

Static matching checks quantities and available units. It cannot determine whether two real values have swapped captions, a caveat is persuasive, or the deck answers the original brief.

### Choose a video backend

```sh
bin/pulse build examples/minimal.pulse --backend playwright --target portrait -o out/demo.mp4
bin/pulse build examples/webgpu_showcase.pulse --backend webgpu -o out/scene.wgsl
bin/pulse build examples/kinetic_type_showcase.pulse --backend fframes -o out/film
bin/pulse export examples/minimal.pulse --to fframes out/other-film
cd out/film
cargo check
cargo run -- frame 0 poster.png
cargo run -- render movie.mp4
```

The browser backend renders a narrated card deck. Install the `demo` extra for explicit Playwright capture or omit the backend to use Pulse’s Chrome client. The `webgpu` extra runs silent GPU scene decks through the same compiler as `pulse webgpu`. Choose a `.wgsl` or `.mp4` output.

### Hand off a film

Run `bin/pulse export brief.pulse --style vox -o out/brief` with an empty or new output directory. Use `voice "studio-narrator" @ 1x` in the source and the same style and aspect in the browser render to match the bundle clock. Export uses native VoxCPM2 Studio Narrator by default and honors explicit dialogue speakers. It needs FFmpeg, the local voice pack and, for speech, mlx_whisper with a cached model. Export stops on missing alignment or any normalized word error. Silent decks get a silent track and an empty word list.

- `beats.json` gives each beat’s start frame and sample, frame count, spoken line, evidence references and the global word grid. The 60 fps clock has exactly 800 samples per frame. Whisper word boundaries are estimates in sample units, with exclusive ends.
- `narration.wav` is mono 48 kHz PCM16. Place it at frame zero.
- `evidence.json` maps source IDs to relative paths under `plates/`, hashes and claims. Original clips and captured states travel with the bundle. Supply Blender, WebGPU or live footage as inputs.
- `tokens.json` holds the palette, typeface and motion in beat order.

### Render a Bloodshot project

```sh
bin/pulse export brief.pulse --to bloodshot --style vox -o out/brief
cd out/brief
bloodshot project validate bloodshot.json
bloodshot project render bloodshot.json --engine metal -o bloodshot.mp4
```

Pulse exports a Bloodshot v1 project with one measured narration track. Keep the folder together. Use Bloodshot 0.1.1 and select `--engine metal` on macOS. For internal explainers, add `--internal` to the Pulse export command.

Simple title, proof and choice layouts use editable Bloodshot layers and CoreText measurement. Rich decks use Pulse’s native scene renderer for the entire picture so transitions span cuts without changing the narration clock. Charts, diagrams, demos, proof covers, authored motion and repeated stills select this path automatically. It requires local Chrome or Chromium, plus WebGPU for studio scenes. Pulse writes a silent `motion.mp4` and places one trimmed clip per beat in Bloodshot. You can edit the cuts, but changing a graphic or its text requires editing the deck and exporting again. The Rust preview is a simplified layout reference.

A screenshot cannot supply an interaction. Use a recorded clip or demo for live behavior and a chart or pipeline for changes over time.

On macOS, Bloodshot 0.1.1 needs a separate Metal project renderer. If the standalone release reports a missing `scripts/bloodshot`, build the helper in a matching v0.1.1 source checkout with `scripts/install-toolchain.sh` then `scripts/bloodshot _project-render --build-only`. Set `BLOODSHOT_PROJECT_RENDER` to the absolute path of `target/project_render` in that checkout. The project editor composites on Metal. For a native MetalRT assembly, point Pulse at the toolchain-ready SDK checkout and export [the bearing example](examples/bearing.pulse).

```sh
export PULSE_BLOODSHOT_SDK=/absolute/path/to/bloodshot
bin/pulse check examples/bearing.pulse
bin/pulse export examples/bearing.pulse --to bloodshot --style welch -o out/bearing
bloodshot project render out/bearing/bloodshot.json -o out/bearing.mp4
```

Inside a `proof`, use one `cutaway` in place of a media file. The camera moves between two (x, y, z) positions looking at the origin. Both z values must be at least 1. The parts stack bottom to top. The gap between neighbors grows from zero to the `explode` distance (0–10 scene units) over the measured beat.

```pulse
cutaway {
  camera (-3, 5, 10) -> (3, 3, 9)
  explode 0.72
  ring steel (0.6, 1.2, 0.24)
  balls brass (0.9, 0.17, 14)
  ring steel (0.6, 1.2, 0.24)
}
```

Use 2–12 parts in steel, brass or graphite. Rings take inner radius, outer radius and height. Balls take pitch radius, ball radius and count (3–64). Pulse builds the generated Blood scene in a private SDK copy and saves its source and silent 960×810 clip together under `plates/`. The generated illustration does not count toward the deck’s evidence minimum. Change the deck and export again to adjust the 3D motion.

For a comparison on the identical measured clock, run the following in the exported directory. The Rust preview uses the first frame of each movie. The last command attaches the bundle narration without re-encoding the picture.

```sh
cargo run -- render silent.mp4
ffmpeg -i silent.mp4 -i narration.wav -c:v copy -c:a aac -movflags +faststart fframes.mp4
```

### Silent fframes project

Both fframes commands typecheck a card deck and write a new or empty project directory. The default is `<stem>.fframes`. It contains `Cargo.toml`, `src/main.rs`, `scene_ir.json` and local stills. The Rust program embeds the scene data and media at compile time. Rendering requires macOS with Metal, system fonts and FFmpeg for MP4 output. Cargo resolves fframes and its Skia renderer at exactly 1.5.0. Rust 1.101.0 built and rendered the portrait export of `examples/minimal.pulse` (390 frames at 60 fps). Rust 1.90.0 rejects `map_or_default` in fframes-media.

The native export is a silent visual interpretation at 60 fps. It uses the checked timeline, which can differ from the browser’s measured narration. It draws spring type, masks, tracking, numbers, paths and zooms. Captured demos use their closing still. Structured cards use text and rows. Browser-only exits, clip playback, pointer motion, audio and transitions stay in the browser render. Use the browser backend for the complete narrated walkthrough.

### Make a 3D explainer

```sh
bin/pulse new --template welch3d storage.pulse
bin/pulse check storage.pulse
bin/pulse render storage.pulse -o storage.mp4
```

The starter compares weight storage at two bit depths. Edit the narration in `storage.pulse` and the measurements in `storage.metrics.json`. Pulse creates both files together and refuses to overwrite either. The first scene is a complete poster at time zero.

Use Chromium with hardware WebGPU, FFmpeg and the local VoxCPM2 science-female voice. The default portrait render is 1080×1440 at 60 fps. The native WGSL shaders and fonts ship with Pulse. The renderer works offline and shows “WebGPU required” when it cannot acquire a hardware adapter.

To watch a single four-pixel patch turn into a glyph, render the [CartridgeBOY walkthrough](examples/welch3d_cartridgeboy_v2_subframes.pulse). Its `focus_slab` moves, animated surfaces and cutaway are all written in Pulse. The lighthouse is generated from geometric shapes and uses no game assets.

See the [3D scene reference](LANGUAGE_SPEC.md#welch-3d-studio) and the [Clarity example](examples/welch3d_clarity_steering.pulse). Its [measurements](examples/evidence/clarity_steering.json) come from two separate simulations. One measures forecast error and the other counts questions to reach a certainty threshold.

Render the font explainers from the checked-in decks and their adjacent evidence folder.

```sh
bin/pulse render examples/welch3d_font_compute_medgemma.pulse -o out/font-compute.mp4
bin/pulse render examples/welch3d_cartridgeboy.pulse -o out/cartridgeboy.mp4
bin/pulse render examples/welch3d_cartridgeboy_v2_subframes.pulse -o out/subframes.mp4
```

[Font compute](examples/welch3d_font_compute_medgemma.pulse) separates the MedFont specialist comparison from the SVG and sharded WebGPU experiments. [CartridgeBOY](examples/welch3d_cartridgeboy.pulse) draws the architecture using generated patterns. Its only input is [aggregate measurements](examples/evidence/cartridgeboy.json). Keep cartridges and packed fonts private. Neither is needed for the render.

### Make the first frame readable

```pulse
hook "Pulse *Unified*": "Can one script explain how a font writes?", description "One live font demo, rendered two ways."
```

Give the opening hook a distinct one-line `description` of up to 64 characters. If omitted, Pulse looks for a distinct deck title, spoken line or kicker. The browser holds the complete title and explanation for 350 ms before fading into the scene. The checker flags missing copy. The renderer and `pulse eval` decode frame zero and require at least 1% high-contrast ink and two lines of type. Pulse uses Vision on macOS when available and a text-band estimate elsewhere. Inspect the first frame yourself to verify the wording.

### Evaluate a portrait proof

```sh
bin/pulse eval demo.mp4 --aspect 3:4 --mode proof --strict
```

`--aspect 3:4` and `--target portrait` select 1080×1440 when building a deck and require it when scoring a video. Use `--aspect 4:5` or `--target feed` for 1080×1350. Pulse detects both presets automatically, even with older versions of video-eval. FFprobe verifies the frame dimensions, square pixels and display orientation. `pulse eval deck.pulse --target all` includes portrait.

Use `--mode proof` to report the opening hold. Both modes reject an opening still longer than three seconds. Pause to read the claims.

The evaluation JSON preserves the original score, checks and reviews under `video_eval` and the measured intervals under `picture`. `proof_cover_s` records any allowance. The Pulse score includes the poster check.

### Write for the narrator

Assume the viewer has no context and will only watch the video quickly once. Stick to 2-3 ideas and explain them like you're talking to a friend. Save any punchy lines for a few big moments.

Pair a technical term with a plain explanation on the same or an adjacent beat. For example, “Inference means the model guesses the next letter.” The advisory `W_JARGON` suggests glosses on first use. The TTS preprocessor distinguishes “live demo” from “we live here” and expands technical names only for synthesis. The display and ASR reference retain the original spelling. Studio Narrator at 1.00× uses the local 48 kHz VoxCPM2 voice at native speed.

Use `pulse eval score --video clip.mp4 --pulse deck.pulse --note "…"` to record feedback without inventing a numeric score. `pulse eval meta` separates written feedback from rated videos.

### Choose a visual style

Add one line inside the deck, such as `style "xkcd"`. Change the quoted name to restyle
the same scenes. [Try the six-scene TypeMan example](examples/style_switch.pulse),
which reads its frame rates from [the benchmark data](examples/evidence/font_benchmarks.json).
A CLI option overrides the declaration for one build.

```bash
bin/pulse render examples/style_switch.pulse -o out/sketch.mp4
bin/pulse render examples/style_switch.pulse --style 3b1b --target feed -o out/board.mp4
bin/pulse render examples/style_switch.pulse --style welch --target square -o out/studio.mp4
bin/pulse render examples/style_switch.pulse --style mustard -o out/poster.mp4
```

Phone targets include `portrait` (1080×1440), `feed` (1080×1350) and `square` (1080×1080).
When mixing studio footage with cards, keep `theme "welch3d"` and add the visual style alongside it.
The Welch pack also sets the WebGPU studio's material palette and heading type. The other packs
leave the 3D materials intact.

```sh
bin/pulse check examples/font_computers_v11.pulse --style obsidian
bin/pulse render examples/font_computers_v11.pulse --target square --style riso --profile v11 --voice studio-narrator -o out/pitch.mp4
bin/pulse build examples/minimal.pulse --target essay --style hinoki -o out/pitch.html
```

Use `--style` on `check`, `build`, `render`, `watch`, or when building from source with `eval` or `publish --build`. Without either setting, Pulse keeps its original renderer selection. The same evidence works across styles. The documentary style also adjusts the default voice and pacing. The build manifest records the style in its receipt.

| Style | Treatment |
| --- | --- |
| `real_engineering` | Exploded diagrams on drafting blue, wide screenshots, condensed headlines and a quiet closing spec sheet on archival paper |
| `xkcd` | Black pen on white paper, inside a hand-ruled panel. Small-headed stick figures ask the question from beside a desk, stand on the shorter column, shrug at a caveat and celebrate a finished list. Lettering is drawn capitals. Lines wander between samples and pass through the exact data points. |
| `3b1b` | Manim on a black canvas. Flat strokes on a blue number plane, Riemann rectangles, tangents, vectors with solid tips, tapered gold braces, and Computer Modern with italic variables |
| `welch` | A dark studio table under one warm light. Matte slabs, terrain and columns in true perspective on a slow turntable, fine leaders ending in a dot, and a tabular readout under each trend |
| `kurzgesagt` | A flat-vector cosmos. Planets with lit rims, layered hills and round birds that watch the chart, react to a caveat and say what changed |
| `mustard` | A jet-age travel poster in a paper mat. Airliners fly the trend and leave triple-stripe contrails, a banner tows the winning margin, and lists arrive on a split-flap board |
| `vox` | Cream paper, charcoal headlines, yellow marker bars, terracotta and cobalt routes |
| `wendover` | Navy charts, amber and teal flight paths, ringed hubs and distance pins |
| `branch` | A Branch Education cutaway. A chip lifts off its socket layer by layer, copper traces drop from the curve, and a dimension line measures the change |
| `codingtrain` | The Coding Train's sketchbook. A locomotive trails rainbow steam, a pen marks the key reading and a track connects each step |
| `fireship` | Fireship's hundred seconds. A flame burns inside a clock of a hundred ticks on editor black, and claims, changes and steps appear as real code, diffs and shell pipes |
| `swiss` | Archival paper, vermilion, strong rules and bottom-aligned headlines |
| `obsidian` | Slate panels on black, brass accents and a vermilion light |
| `hinoki` | Cypress and cedar, centered serif type and persimmon italics |
| `braun` | Matte gray, instrument ticks, orange progress against graphite and olive controls |
| `glass` | Translucent cards with highlighted edges over warm stone |
| `riso` | Cobalt type, coral overprint and a fine halftone on newsprint |

#### Offline maps

Build the same [Pacific comparison](examples/pacific.json) in each style, or start from
[the Pulse version](examples/pacific.pulse). The JSON film opens with a reading hold.
Use proof mode to score it with that hold.

```sh
bin/pulse build examples/pacific.json --style vox -o out/vox.mp4
bin/pulse build examples/pacific.json --style wendover -o out/wendover.mp4
bin/pulse eval out/vox.mp4 --deck examples/pacific.json --mode proof --strict
bin/pulse build examples/pacific.pulse --style wendover --target essay -o out/map.html
```

A `route_map` or `map` card projects [Natural Earth land](https://www.naturalearthdata.com/downloads/110m-physical-vectors/110m-land/)
from a bundled SVG-ready coordinate file. No tile server, client library or GPU is required.
The [measurements](examples/evidence/pacific.json) use [OurAirports coordinates](https://ourairports.com/data/)
and a spherical Earth. They describe shortest distances between airports. Actual flight paths vary.
See the [map grammar and checks](LANGUAGE_SPEC.md#offline-route-maps).

#### Make a short documentary

```sh
bin/pulse new --template real_engineering film.pulse
bin/pulse render film.pulse --target portrait -o film.mp4
bin/pulse build-json examples/real_engineering.json --target square -o square.mp4
```

Start an explainer on a short question. Cut to the mechanism, then show the consequence. Reserve `request` and `proves` for a walkthrough that needs a readable proof sheet. Those fields freeze the opening for three seconds.

For an assembly, render the actual parts and camera in Blender first. Keep the projected screen, input and machine state on the same frame clock. In Real Engineering, a matching-aspect clip with an empty headline plays edge to edge on a `hook`, `proof`, or closing `flag`. Put the opening title and final outcome in the footage itself when using that format. Supply a headline when the footage needs a separate caption. The `exploded_layers` diagram is for abstract flows.

```pulse
hook "Where’s the *CPU?*" {
  motion: mask_rise enter stagger(55ms)
  say "Where’s the processor?"
}
proof "" {
  clip: "assembly.mp4"
  transition cut
  say "Look beneath the screen."
}
```

The [compiler example](examples/real_engineering.pulse) comes with a replaceable
`film.png`. Use `style "real_engineering"` or `--style real_engineering` on an existing deck.
The [Direct JSON example](examples/real_engineering.json) uses the same defaults.

- `exploded_layers "Source" -> "Checks" -> "Frames"` turns two or three labels into an animated assembly. Existing `flow` cards work too.
- `proof` fits the full screenshot inside 32 px side margins on square, portrait and feed video with profile v11. Tall images shrink to preserve their edges. Use `crop` for a deliberate close-up with 4% side margins.
- `spec_sheet` accepts rows like `item "Framing" "Near full width"`. Omit narration for a silent 3.2 second ending. Existing `stamp` rows still work.

Pulse uses Studio Narrator at native speed by default. Narrated documentary clips and motion cues reserve 0.22 seconds after speech, with a 1.2 second opening floor and 1.4 seconds for other shots. Static scenes reserve 0.4 seconds, or 0.25 seconds for a narrated `spec_sheet` or `stamp`. Proof covers last three seconds.

For a speech-only proof, give the final sheet a spoken conclusion such as `say "Show the report, then isolate the error."`. A silent sheet can fail the trailing-silence check. Run `bin/pulse eval film.mp4 --deck film.pulse --mode proof --strict` when the opening sheet is intentionally held for reading.
#### Style motifs

Illustrated styles draw a different picture for the same scene. A deck names roles. Each style's motif in `pulse_deck/motifs/` decides what they look like.

| Role | `xkcd` | `3b1b` | `welch` | `kurzgesagt` | `mustard` |
| --- | --- | --- | --- | --- | --- |
| `hook` | A visitor with a question at someone's desk | A Riemann sum under a function, with a moving tangent | A path descending a loss surface | A telescope aimed at a ringed planet | An airliner climbing past the sun |
| `callout` | Two figures, one speaking | A linear map carrying its basis vectors | A plane folded along two creases | A sun and its orbits | A turbofan, seen from the front |
| `spark_trend` | A figure pointing at the reading | Projections and a brace on the change | A leader pin and a readout table | A lit ridge and a bird with the news | An aircraft drawing its own contrail |
| `bar_compare` | A figure reading out the lead | A brace on the margin | A pinned winner | Glossy pills and a bird reporting the lead | A towed banner with the lead |
| `delta` | Two columns, with a figure on the shorter one | A braced interval on a number line | Two solid columns and a dimension line | Two towers with birds on the roofs | Two jets in a vertical climb |
| `flow` | Hand-ruled boxes | Labelled blocks joined by arrows | An exploded stack | A rocket touring planets | Luggage labels on a flight path |
| `flag` | A shrug and a dry note | A normal curve, shaded to one deviation | A hill of readings with level rings | A bird drifting near a black hole | A detour around a storm |
| `stamp` | A hand-ticked list | Results gathered by a brace | The stack seated as one block | Checked planets and a small party | A split-flap board and parked tails |

| Role | `branch` | `codingtrain` | `fireship` |
| --- | --- | --- | --- |
| `hook` | A chip lifted off its socket | A locomotive with rainbow steam | A flame in a hundred-tick clock |
| `callout` | The same assembly with a signal lit | The locomotive | The claim declared as a constant, with the block on fire |
| `spark_trend` | Copper traces and a dimension line | A rainbow line with the reading circled | A burning line and a code comment |
| `bar_compare` | A dimension line on the lead | The winning value underlined | A code comment with the lead |
| `delta` | Two silicon blocks at scale | Two trains racing to scale | A diff with bars to scale |
| `flow` | Chips on a power bus | Stations on a track | Commands piped into each other |
| `flag` | The assembly with a warning lit | A crossing sign | A line that might throw |
| `stamp` | Chips on a power bus | Stations on a track | A finished terminal run |

`vox` and `wendover` draw maps and routes. Their other scenes use the type-led layout.


Notes such as "+62.6% from Raw" come from the scene's own data. Nothing needs configuring. To adjust one scene, add a `motif` property. A style ignores options that belong to another.

```
flag "Your browser *may differ.*" { motif pose="think" note="batteries not included" }
hook "Read the numbers" { motif off }
```

`motif off` at deck level turns the drawings off for the scenes after it.

To add a style, register its colors and type in `styles.py`, then subclass `Motif` in a new module, decorate one function per role, and list the instance in `motifs/__init__.py`:

```python
class Ledger(Motif):
    name = "ledger"
    illustrated = True

LEDGER = Ledger()

@LEDGER.stage("hook", share=.5)
def opens_book(scene):       # scene.width, scene.height, scene.card, scene.tune
    return LEDGER.text(0, 80, "Assets", 60)

@LEDGER.annotates("spark_trend")
def circles_total(plot):     # plot.focus, plot.note, plot.segments, plot.taken
    return ""
```

A role without a registration keeps the plain layout. Renderers call `motif_for(style)` to select the drawing. Every drawing is a function of its scene and a fixed seed, so any frame renders the same whether it is reached directly or in sequence.

The three styles embed their type from `pulse_deck/faces/`, so a frame looks the same on every machine. The hand lettering is original to Pulse and is drawn by `tools/hand_font.py`. The serif is a subset of CMU Serif and the sans a subset of Source Sans 3, both renamed under the SIL Open Font License.

Styled videos use Pulse's native frame renderer. Inline `media:` and `clip:` use the same aspect-fit geometry across styles. Legacy structured cards use the print layout where a native animation is unavailable, including stills and boxed loupe details for named proofs. For legacy camera moves, leave off `--style` and use the original named proof syntax.

The style registry in `pulse_deck/styles.py` separates signal colors, data marks and text. The checker requires at least 4.5:1 for normal text and 3:1 for large type and data marks. These checks cover the renderer's palette. Source images and clips retain their original pixels.

To compare a six-beat deck across all styles, run `python tools/build_style_sheet.py pitch.pulse -o out/styles.png`. Chrome and FFmpeg capture six square frames per style and stack the rows in a 1080-pixel-wide PNG.

### Write each number once

```pulse
callout "{m.speedup}x faster than Playwright": "WebGPU rendered more than twice as fast."
flag "Limit": "This covers one machine.": "Both ran on the same laptop."
```

Start a `callout` with its number to make that number the hero. The rest becomes the caption. The last string after a colon is spoken and any before it stay on screen. In a flag, a one-word first string is the label and a longer one opens the text. Speech can only use numbers the deck shows, and "300 frames" never counts as "300x". See [Say each number once](LANGUAGE_SPEC.md#say-each-number-once).

### Put screenshots and clips in the video

Use one local image or video on a `hook`, `proof`, or `callout`. Paths resolve from the deck and enter its evidence manifest by SHA-256.

```pulse
proof "The full editor" { media: "shots/editor.png"; for 2.4s }
proof "Drag to reorder" { clip: "demo.mp4"; say "Drag a row to move it." }
```

Reuse one screenshot without repeating the frame. `crop` and `loupe` take fractions of the source media, 0 to 1, so they hold at any resolution and aspect:

```pulse
hook  "Real sun on *living paper*" { media: "app.png"; say "..." }
proof "Scrub the *hours*" { media: "app.png"; crop: [0.25, 0.5, 0.5, 0.45]; loupe: [0.6, 0.9, 2]; say "..." }
```

`crop: [x, y, w, h]` fills the plate with that region. `loupe: [x, y, zoom]` fades in a lens over the point, magnified 1.2 to 6 times relative to the plate.

Without framing, Pulse fits the whole plate inside the Swiss safe area. Images support PNG, JPEG and WebP. MP4, MOV and WebM clips start at zero, play muted under the deck soundtrack and hold their final frame if short. The first inline plate selects the Swiss renderer for the whole video. Use the original named `proof shot "Title"` syntax for the legacy camera renderer.

### Film a product demo of a live page

`pulse demo capture` drives a URL in headless Chromium and records crisp states plus the box of every named selector. `demo_stage` beats then zoom, click, type, spotlight and label by selector name, never by pixel.

```
pip install 'pulse[demo]'
pulse demo capture examples/font_lab_demo.pulse
pulse render examples/font_lab_demo.pulse -o out/font_lab_demo.mp4
```

The primitives, script format and error codes are in [LANGUAGE_SPEC.md](LANGUAGE_SPEC.md#product-demos).

### Turn an end-to-end journey into a walkthrough

```sh
pulse ship --from-e2e examples/neural-foundry.e2e.yaml -o out/neural-foundry.mp4
```

The [Foundry journey](examples/neural-foundry.e2e.yaml) starts Neural Foundry v2 on loopback, drives Kart Circuit, checks the input after driving and rewinding, and opens Raw Text. It expects the Foundry checkout at `~/dev/neural-foundry-unified` with Bun dependencies installed and the Rust WebAssembly target ready. Edit `cmd` for a different checkout. The [companion deck](examples/neural-foundry.pulse) supplies the narration and framing.

For a two-device example, run the [Sherpa journey](examples/sherpa.e2e.yaml) with Sherpa at `~/dev/sherpa` (revision `60eb6a06`, Node dependencies installed).

```sh
pulse ship --from-e2e examples/sherpa.e2e.yaml -o out/sherpa.mp4
```

Pulse starts two offline demos on loopback ports 45410 and 45411. Each gets its own fictional household. The [walkthrough](examples/sherpa.pulse) compares the same MRI quotes on mobile and desktop, opens the fee breakdown and previews the redacted brief. It stops before sharing anything. Pulse shuts down both demos after capture.

`pulse capture --from-e2e` runs the same pipeline. Both commands always record fresh browser evidence. Pass a Pulse capture script named `tour.e2e.yaml`, `tour.yaml` or `tour.json` beside `tour.pulse`, or pass the deck explicitly as a positional argument. A single `.pulse` file with embedded capture blocks also works. Use `pulse demo capture` for capture alone.

Each `play(to=...)` follows the recorded pointer, shows click feedback and displays explicit key presses. The proof card uses original screenshots from the same take. Match `proof_sources` in the ship receipt with each pulse's `capture` in the render manifest by SHA-256.

### Ship a voiced walkthrough

```sh
pulse new --template walkthrough field-notes.pulse
pulse ship field-notes.pulse
pulse ship examples/unified_showcase.pulse --asr --shutter-samples 2 -o out/unified.mp4
```

The starter opens a note in a working desktop and mobile example. Replace its capture URLs, selectors, and steps with your app's. Add `cmd "bun run dev --port 4511"` alongside a loopback `url` if Pulse should start the app. Pulse runs the command from the deck's directory and stops it after capture. `--refresh-capture` records new plates after the app changes.

Shipping needs Chrome or Chromium, FFmpeg, the Python `demo` and `webgpu` extras, local MLX Audio with VoxCPM2-8bit, and `vforge`. Set `PULSE_VFORGE` if the executable is outside your PATH and the sibling Video Forge checkout. The default Studio Narrator speaks at 1.00×. Changes to one line reuse the other cached voice clips. Pulse uses measured narration and breath gaps to lay out the film.

The command delivers a 1080×1440, 60 fps MP4, a matching 1080×1350 proof card, a 4×3 contact sheet, a frame-zero PNG, and a receipt beside the movie. Use `--proof` to name the proof card. `vforge lint` verifies the encoded audio and video. `--asr` also checks each narrated beat with local Whisper at 5% maximum WER and 100% numeric recall. `--drop URL` uploads the validated proof and movie with its poster, then compares each receipt's SHA-256 with the local file.

### Check timing before you render

Run `pulse check pitch.pulse --voice studio-narrator --profile v11` with the same overrides as your build. The checker estimates speech duration before synthesis. Documentary videos use measured audio for the final cuts. Archived decks with retired voices get W0611 during analysis. Set `voice "studio-narrator" @ 1x` before rendering.

Add `--auto-tempo` to `check`, `build` or `render` to replace the deck's tempo with the one between 1.35x and 2.05x that keeps the deck in 220 to 245 WPM with the fewest W0608 lines. If a line is too long at every tempo in that band, W0608 still reports it, so shorten the line. The choice ignores the voice cache, so `check` and `build` always agree.

W0606 marks a predicted gap over six seconds between substantial visual changes. Repeating the same image under a new name or changing only text on a paper layout may leave the picture too similar. Switch plates, `crop` to a different region, or set `surface: ink` or `surface: accent` on a `callout`. This check estimates scene changes from the deck. Clip motion, low-contrast cuts and external edits can change the result. Use `pulse build pitch.pulse --voice studio-narrator --profile v11 --eval --strict` to measure the encoded frames.

Pulse v1 adds 5 typed, aspect-independent Swiss-editorial data-visualization primitives (`bar_compare`, `pareto_scatter`, `spark_trend`, `waterfall_delta`, `matrix_heatmap`) with strict JSON/CSV provenance (`E0308` / `E0309`), static pre-render craft checks (`E0601`-`E0605`), and closed-loop `pulse eval` / `pulse render --eval --strict` integration with `~/.local/bin/video-eval`.

Design and research: [LANGUAGE_SPEC.md](LANGUAGE_SPEC.md). v1.1 proof: `pulse_v11_dataviz_hillclimb_proof.png`.

```
pulse check   examples/font_computers_v11.pulse
pulse check   examples/bad_claim.pulse                 # type errors, exit 1
pulse trace   examples/minimal.pulse                   # flat effect program
pulse render  examples/font_computers_v11.pulse --target square|reel|landscape|all --voice studio-narrator --eval --strict
pulse eval    out/font_computers_v11.reel.mp4 --strict
pulse watch   examples/pulse_ships.pulse                # auto-recheck & rebuild essay on save
pulse publish examples/pulse_ships.pulse --drop-url URL # dry-run by default; add --execute to upload
pulse targets
```

### Local `$0` Audio Stack (Ranked Defaults)

- **Local voices** are selected with `--voice` or `voice "studio-narrator" @ 1x` inside a deck. Use `studio-narrator` for VoxCPM2 8-bit, `ainthony` or `chatterbox` for Chatterbox, and `am_michael` or `af_heart` for Kokoro.
Pulse masters one dry mono narration track to −14 LUFS. Add the score and sound effects in the editor after export.

Run the [Blood end-to-end suite](tests/README.md) to check the compiler and rendered outputs. The guide also covers recording and replaying CLI journeys and running the retained Python integrations.

```sh
tests/run
.venv/bin/python tools/build_v11_proof.py
```

Installed CLI wrapper: `~/.local/bin/pulse`. Needs `python3` 3.11 or newer. Video targets need `~/.local/bin/fast-explainer` or Google Chrome + `ffmpeg`; `pulse eval` uses `~/.local/bin/video-eval`.

### Compile timed scenes to WebGPU

The experimental `webgpu` command runs silent scene decks on a native WebGPU adapter. A scene deck uses Pulse's lexer, parser and diagnostics. Each scene has an explicit duration and optional background. Keep conventional narrated cards in a separate deck.

```pulse
deck "Turn" {
  scene 5s "#090712" {
    sdf_morph(from=circle, to=grid, radius=390, smooth_k=0.8, contours=22, color="#774cff")
    gpu_particles(72000, field=curl, radius=320, color="#fd805a")
    gpu_text_layer("Turn", size=138, x=60, y=80, stiffness=120, damping=13)
    bloom(0.3)
    dof(0.5)
  }
}
```

Run from the checkout with Python 3.13, FFmpeg and a WebGPU adapter. The optional dependencies below leave the standard Pulse commands unchanged.

```sh
uv venv --python 3.13 .scratch/venv
source .scratch/venv/bin/activate
uv pip install wgpu==0.33.0 pillow==13.0.0
bin/pulse check examples/webgpu_showcase.pulse
bin/pulse webgpu examples/webgpu_showcase.pulse -o .scratch/showcase.wgsl
bin/pulse webgpu .scratch/showcase.wgsl -o .scratch/beat_webgpu_compiler_demo.mp4 --crf 19
```

A `.pulse` input can render directly to MP4. For a compiled build, keep the emitted WGSL, JSON draw manifest and R8 text atlas together. Font rasterization happens once on the CPU. Compilation uses Helvetica Neue on macOS or DejaVu Sans elsewhere. Supply `--font-dir` with files named after the weights used in the deck to override these fonts. The showcase typography was fitted on macOS.

- Default output is 1080 × 1440 at 60 fps. Set `--width` and `--height` at compilation and `--fps` at encoding. Coordinates and sizes are pixels, relative to the upper left. Shape and particle coordinates specify a center. Text and bars use a top-left origin.
- Use `start=0.5s` and `end=2s` for scene-local visibility. Layers draw in groups, first shapes and bars, then additive particles, then text. Each frame reads a single 16-byte uniform with seconds at offset zero. The compute pass regenerates positions from particle indices and time, so seeking needs no simulation warmup.
- `sdf_morph` blends the distance fields of `circle`, `box`, `ring` or `grid`. Set `duration` for the blend time and `smooth_k` for endpoint easing. `sdf_boolean(op=smooth_union, a=ring, b=box)` also supports `union` and `subtract`. Here `smooth_k` sets the join radius in normalized coordinates. Set `contours` above zero for luminous distance bands.
- `gpu_particles` supports `curl`, `orbital` and `vortex`. `gpu_text_layer` supports `regular`, `bold`, `black` and `italic`. The WGSL unit-step spring handles all damping regimes. Set `rise=0` to show type immediately. `gpu_bar(width=600, duration=2s)` fills linearly.
- Effects accept amounts from 0 to 1. `dof` softens particles by depth and `kinetic_blur` samples moving text. The optional final pass applies `camera_dolly`, `chromatic_aberration`, `bloom`, `vignette` and `film_grain`.

#### Reproduce the frame benchmark

Install Chrome and run `uv pip install playwright==1.66.1 pytest`, then `python -m tools.benchmark_webgpu`. The script writes the videos, timing breakdowns and independent pixel comparisons to `.scratch/`. Run `python -m pytest tests/test_webgpu_compiler.py` for the compiler and native pipeline checks. The macOS proof builder, `python -m tools.build_webgpu_proof`, reads the receipts and four frames of the encoded showcase. The showcase itself records the original measurements below.

All paths render the same four lines of spring-driven type from `examples/webgpu_benchmark.pulse`, using 300 frames at 1080 × 1440 and 60 fps. The DOM benchmark uses Pulse's page CSS and seek clock with a text-only DOM translation. The CDP run uses Pulse's existing Chrome client and PNG capture method. The Playwright run uses the same Chrome executable and page. Both write PNG sequences. All paths use libx264, veryfast, CRF 16 and BT.709. Timing includes source processing, startup and encoding through the finished MP4. Browser teardown and verification are separate.

Run `python -m tools.benchmark_webgpu gpu` for the native path alone. It compares all 300 sequential RGBA frames with independent direct seeks after timing. WebGPU submits up to four timestamps per command buffer and rotates two readback buffers. FFmpeg crops the row padding before color conversion. The public `Renderer.frames()` API still returns tightly packed bytes.

On a shared M1 Max, eight pairs alternating which version ran first measured median throughput of 84.2532 fps at `affc626` and 108.7515 fps with batching (+29.08%). Batching won six pairs. Its range was 51.6399 to 162.4604 fps. The encoded MP4 was byte-identical across pairs. The earlier measurements below came from a separate run.

| Renderer | Frames/s | ms/frame | Elapsed |
| --- | ---: | ---: | ---: |
| Playwright DOM | 15.2778 | 65.4546 | 19.6364 s |
| Pulse Chrome CDP | 15.0095 | 66.6246 | 19.9874 s |
| Pulse WebGPU on Metal | 35.6938 | 28.0161 | 8.4048 s |

One sequential run on a shared Apple M1 Max measured 2.3363× the throughput of Playwright. Screenshot capture and PNG writes took 14.7472 s for Playwright and 16.5718 s for CDP. Two WebGPU renders of the moving text at 2.500 s matched all 1,555,200 RGBA pixels. Advancing 250 ms changed 88,706 pixels. This checks repeatability on this device. Font rasterization and driver math may differ across machines.
