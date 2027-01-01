# Pulse v1

Write a film as a cast and a sequence of turns. Mark a phrase, tie a change to it and tell the camera where to look. Objects keep their last state until the next change.

Browse the [standard library](LIBRARY.md) for a working script, the teaching patterns and narrated examples. Try `./pulse/pulse catalog controlled_pair --details` to find the import and a real call.

See [the Bleed guide](BLEED.md) to drive named design layers from spoken lines and checked values.

Try the [shared layout study](prototypes/reflow/README.md). Two Bleed frames describe a change from a column to a row. A standalone Bloodshot scene and a narrated Pulse lesson both use the same Blood placement code.

To direct an existing scene, start with [How far did you go?](films/intercut/ride.pulse). The [walkthrough](films/intercut/README.md) shows how to play a separate film with sound, cover a phrase silently, and land an editable child on a word. [The directing guide](SCENES.md) covers sources, poses, retakes, preview and delivery.

See [the division of work between the author, the compiler and Bloodshot](DIRECTION.md) for the recommended technical direction and evaluation plan.

Start with [the elevator lesson](films/lift/distance.pulse) for a complete example with narration. Change the top floor and inspect the script, the graph and the checked answer together. The [journey template](templates/journey.pulse) connects the data to a reusable [native painter](films/lift/journey.blood). Its [motion declaration](MOTION.md) tells an agent which parts it can direct.

Try [the motion graphics library](GRAPHICS.md). In [the typography lesson](films/graphics/type.pulse), change `style "swiss"` to `style "xkcd"` or `style "welch"` to redraw a title and two diagrams while keeping their arrangement, spoken lines and camera moves.

Start with [the teaching decision](AUTHORING.md). In [the queue](examples/dispatch.pulse), the viewer gets two chances to predict who leaves. In [the wheel comparison](examples/two-pens.pulse), the same question pattern leads to a controlled experiment. Both films use the [same Pulse library](templates/teaching.pulse).

Run from the repository root on macOS with Metal and a configured Bloodshot SDK. Run `scripts/install-toolchain.sh` inside the pinned Bloodshot checkout to install Blood 0.0.30 and its package snapshot. Set BLOODSHOT_SDK to its absolute directory if the default installation differs. The build uses a temporary SDK copy and writes only inside pulse.

Run `./pulse/pulse --version` after building to compare [the tested source revisions](stack.lock.json) with the local tool paths, CLI versions and SDK compiler pin. The optional Bleed editor CLI in the version report uses `BLEED_CLI`. [Design import](BLEED.md) runs the separate native compiler selected by `PULSE_BLEED_BIN`. Native exports carry a copy of the lock.

An optional local toolchain lives in `pulse/.build/stack/<bloodshot-short-sha>-<bleed-short-sha>/` using the first seven characters of each revision. Place the configured checkout under `sdk/`, its compositor at `sdk/target/project_render` and the CLIs at `bin/bloodshot` and `bin/bleed`. The launcher selects that directory when available. Explicit SDK and Bleed paths take precedence. A fresh checkout can use the installed tools. The lock records tested versions and does not download dependencies.

```sh
./pulse/build.sh
B=./pulse/pulse
$B catalog compare at equal scale
$B check pulse/films/intercut/ride.pulse --native
$B deliver pulse/films/intercut/ride.pulse -o ride
$B parts pulse/films/lift/journey.blood
$B check pulse/films/lift/distance.pulse --native
$B graphics
$B templates pulse/templates/graphics.pulse
$B templates pulse/templates/teaching.pulse
$B plan pulse/examples/two-pens.pulse
$B render pulse/examples/two-pens.pulse --lint
$B check pulse/examples/queue.pulse
$B score pulse/examples/queue.pulse
$B diff pulse/examples/queue.pulse pulse/examples/queue.pause.pulse
$B render pulse/examples/studio.pulse -o studio.mp4
```

See [the language](SPEC.md), [the camera edit](examples/bearing.orbit.pulse) and [the spoken edit](examples/studio.phrase.pulse). The examples default to silent captioned drafts. For measured timing, record the output of `pulse lines FILM` and provide the take index described in the spec. The compiler never sends text to a speech service.

## Make a complete film

[The wheel that draws a straight line](films/orbits/straight.pulse) follows one red pen through a prediction, a geometric explanation and a final illusion with eight pens. The 27 recorded lines use Gemini 3.8 Flash TTS with Charon. The takes and word timings are included. Rebuilding the movie requires ffmpeg and the SDK, with no speech API call.

```sh
F=pulse/films/orbits/straight.pulse
./pulse/pulse check "$F"
./pulse/pulse plan "$F" > lesson.json
./pulse/pulse render "$F" --lint
./pulse/pulse render "$F" --shutter-samples 4 --shutter-deg 110 -o wheel.mp4
./pulse/export "$F" my-wheel
```

## Set the shutter

Choose one angle for the render. A 180° exposure covers half of one output
frame, so a 30 fps film exposes for 1/60 second. Changing the angle never
changes the frame count or retimes narration.

```sh
bin/pulse render pulse/examples/two-pens.pulse --shutter-preset cinematic --still pen.png --at f272
bin/pulse render pulse/examples/two-pens.pulse --shutter-deg 110 --shutter-samples 6 -o wheels.mp4
```

| Preset | Degrees | Samples |
| --- | ---: | ---: |
| `off` | 0 | 1 |
| `crisp` | 90 | 4 |
| `cinematic` | 180 | 4 |
| `smooth` | 270 | 8 |
| `full` | 360 | 12 |

Use `--shutter-deg` for an integer from 0 to 360. Positive angles default
to four samples through 180°, eight through 270°, then twelve. Override with
`--shutter-samples`. Use one sample only with a closed shutter. With no
shutter flags, native films retain Bloodshot's defaults.

Native films accept 1–16 samples or `auto`, and `--shutter-kernel box|trap|hann`.
The same controls work on the native layer of `preview`, `deliver`, `project`
and `export FILM --to project DIR --movie`. External inserts retain their own
exposure. Existing videos and flat deck clips do not acquire scene depth or
new motion samples. See [Welch particle optics](../LANGUAGE_SPEC.md#welch-particle-optics)
for the WebGPU preview and render path.

## Add a drawing in Blood

In [the square floor](films/squares/double.pulse) one number drives the spoken totals, the growing grid and the claims. The [drawing](films/squares/squares.blood) accepts named controls. Ordinary edits reuse the compiled painter. Read [how the compiler and player fit together](ARCHITECTURE.md) and [where the language needs more vocabulary](EXPRESSIVENESS.md).

```sh
F=pulse/films/squares/double.pulse
./pulse/pulse diag "$F"
./pulse/pulse trace "$F" floor.columns floor.rows floor.count
./pulse/pulse evidence "$F"
./pulse/pulse timeline "$F" | ./pulse/pulse inspect -
./pulse/pulse render "$F" -o floor.mp4
```

The six recorded takes use Ryan at 1.5× for internal review. Check that you trust a native module before rendering. Other Bloodshot films can use [the inspector and rehearsal](inspector/README.md) without a Pulse script.

## Edit in Bloodshot

Use `./pulse/pulse project "$F" -o edit --movie` for an [editable parent](native/PARENT.md) with the source package and movie. Use `--revise edit -o next` to carry artist edits into a new cut. `./pulse/pulse patch` proposes the managed tracks on a director’s existing project.

For a native-only film, `./pulse/pulse export "$F" --to project my-film` produces an independent [Blood player](native/README.md) with an editable score and local media. From that directory, run `./build.sh`, then `./film -o custom.mp4`. Films with live projects or linked movies need the parent timeline, so the same command packages it automatically. `./pulse/pulse export "$F" --to bloodshot` writes only the lowered scene JSON. Use `./pulse/pulse project "$F" -o DIR` to force an editable Bloodshot parent.

## Offline speech and caption timing

Build the top-level launcher with `./cli/build.sh`. These commands use local Apple Silicon binaries and weights. The launcher does not download them.

```sh
./bin/pulse speak "Change the design and keep the timing." --rate 1.5 -o take.wav --timings > take.json
./bin/pulse align take.wav --json > words.json
./bin/pulse align movie.mp4 --json > captions.json
```

`speak` runs Supertonic M1 from `$HOME/os/p/tts-blood/tts_blood` or `PULSE_TTS_BIN`. Keep the matching `.scratch/weights/` beside the executable. Use one English sentence per take. The WAV is mono 44.1 kHz PCM16. `--timings` (also `--json`) returns estimates from the synthesis model.

`align` uses FFmpeg on PATH to decode the first audio stream to temporary mono 16 kHz PCM16. It runs `.scratch/refs/whisper-blood/whisper_blood` from the repository with `models/ggml-small.en.bin` beside that binary. Set `PULSE_WHISPER_BIN` or `PULSE_WHISPER_MODEL` to select other paths. Read `words[].word`, `start` and `end` from the JSON. Times are in seconds on a 20 ms grid. Recognition errors and silence can shift a boundary by more than one grid step.

## The film host

`./pulse/build.sh` compiles the film compiler and then [its host](host/src/main.blood), a Blood program installed as `pulse/pulse`.

These commands aren't ported to Blood yet and fail with a message:

- `review` (advisory script and movie review).
- `record --edge` (speech synthesis). `record` and `record --import` work.
- Imported and inline deck graphics, including `graphics` and the graphic entries in `catalog`. Set `PULSE_DECK_GRAPHICS` to an executable that accepts `--resolve JSON STYLE`, `--bake JSON`, `--collect SOURCE TARGET STYLE` and the `graphics` arguments. Films that only name a `style` for Blood painters don't need it.

## Interactive essays

Run `bin/pulse build examples/state_sim.pulse --target essay -o out/essay.html` from the repo root. A state simulation binds each slider position to a labeled state. In this example the second state is the default, with one error.

```text
state_sim "Ready to render" -> "Fix one error" -> "Fix both errors" {
  title "Render decision"
  parameter "Errors" (0, 1, 2)
  active 2
  for 2s
}
```

Use three or four states. The optional parameter needs one strictly increasing value per state, all with the same unit. Without it, the slider selects a step by number. The stage and text follow each other by hover, click or keyboard. Use `--target sheet` for a PDF with the selected state marked or `--target portrait` for a silent movie with the initial selection. Browser 3D scenes require a browser video target.

For a portable editing project, use `bin/pulse export examples/kinetic_type_showcase.pulse --to fframes --target portrait -o out/edit`. Choose a fresh directory. The project keeps relative media names, speech, timing and motion arguments in `scene_ir.json`.
