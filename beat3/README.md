# Beat v3

Write a film as a cast and a sequence of turns. Mark a phrase, tie a change to it and tell the camera where to look. Objects keep their last state until the next change.

Browse the [standard library](LIBRARY.md) for a working script, the teaching patterns and narrated examples. Try `./beat3/beat3 catalog controlled_pair --details` to find the import and a real call.

See [the Bleed guide](BLEED.md) to drive named design layers from spoken lines and checked values.

Try the [shared layout study](prototypes/reflow/README.md). Two Bleed frames describe a change from a column to a row. A standalone Bloodshot scene and a narrated Beat lesson both use the same Blood placement code.

To direct an existing scene, start with [How far did you go?](films/intercut/ride.turn). The [walkthrough](films/intercut/README.md) shows how to play a separate film with sound, cover a phrase silently, and land an editable child on a word. [The directing guide](SCENES.md) covers sources, poses, retakes, preview and delivery.

See [the division of work between the author, the compiler and Bloodshot](DIRECTION.md) for the recommended technical direction and evaluation plan.

Start with [the elevator lesson](films/lift/distance.turn) for a complete example with narration. Change the top floor and inspect the script, the graph and the checked answer together. The [journey template](templates/journey.turn) connects the data to a reusable [native painter](films/lift/journey.blood). Its [motion declaration](MOTION.md) tells an agent which parts it can direct.

Try [the motion graphics library](GRAPHICS.md). In [the typography lesson](films/graphics/type.turn), change `style "swiss"` to `style "xkcd"` or `style "welch"` to redraw a title and two diagrams while keeping their arrangement, spoken lines and camera moves.

Start with [the teaching decision](AUTHORING.md). In [the queue](examples/dispatch.turn), the viewer gets two chances to predict who leaves. In [the wheel comparison](examples/two-pens.turn), the same question pattern leads to a controlled experiment. Both films use the [same Beat library](templates/teaching.turn).

Run from the repository root on macOS with Metal and a configured Bloodshot SDK. The build uses Blood 0.0.23 from the SDK. Set BLOODSHOT_SDK to its absolute directory if the default installation differs. The build uses a temporary SDK copy and writes only inside beat3.

Run `./beat3/beat3 --version` after building to compare [the tested source revisions](stack.lock.json) with the local tool paths, CLI versions and SDK compiler pin. Use `BLEED_CLI` for a Bleed executable. Bleed builds separately with Blood 0.0.25. Neither compiler needs to replace the other. Native exports carry a copy of the lock.

An optional local toolchain lives in `beat3/.build/stack/<bloodshot-short-sha>-<bleed-short-sha>/` using the first seven characters of each revision. Place the configured checkout under `sdk/`, its compositor at `sdk/target/project_render` and the CLIs at `bin/bloodshot` and `bin/bleed`. The launcher selects that directory when available. Explicit SDK and Bleed paths take precedence. A fresh checkout can use the installed tools. The lock records tested versions and does not download dependencies.

```sh
./beat3/build.sh
B=./beat3/beat3
$B catalog compare at equal scale
$B check beat3/films/intercut/ride.turn --native
$B deliver beat3/films/intercut/ride.turn -o ride
$B parts beat3/films/lift/journey.blood
$B check beat3/films/lift/distance.turn --native
$B graphics
$B templates beat3/templates/graphics.turn
$B templates beat3/templates/teaching.turn
$B plan beat3/examples/two-pens.turn
$B render beat3/examples/two-pens.turn --lint
$B check beat3/examples/queue.turn
$B score beat3/examples/queue.turn
$B diff beat3/examples/queue.turn beat3/examples/queue.pause.turn
$B render beat3/examples/studio.turn -o studio.mp4
```

See [the language](SPEC.md), [the camera edit](examples/bearing.orbit.turn) and [the spoken edit](examples/studio.phrase.turn). The examples default to silent captioned drafts. For measured timing, record the output of `beat3 lines FILM` and provide the take index described in the spec. The compiler never sends text to a speech service.

## Make a complete film

[The wheel that draws a straight line](films/orbits/straight.turn) follows one red pen through a prediction, a geometric explanation and a final illusion with eight pens. The 27 recorded lines use Gemini 3.8 Flash TTS with Charon. The takes and word timings are included. Rebuilding the movie requires ffmpeg and the SDK, with no speech API call.

```sh
F=beat3/films/orbits/straight.turn
./beat3/beat3 check "$F"
./beat3/beat3 plan "$F" > lesson.json
./beat3/review "$F" --story
./beat3/beat3 render "$F" --lint
./beat3/beat3 render "$F" --shutter-samples 4 --shutter-deg 110 -o wheel.mp4
./beat3/export "$F" my-wheel
```

## Add a drawing in Blood

In [the square floor](films/squares/double.turn) one number drives the spoken totals, the growing grid and the claims. The [drawing](films/squares/squares.blood) accepts named controls. Ordinary edits reuse the compiled painter. Read [how the compiler and player fit together](ARCHITECTURE.md) and [where the language needs more vocabulary](EXPRESSIVENESS.md).

```sh
F=beat3/films/squares/double.turn
./beat3/beat3 diag "$F"
./beat3/beat3 trace "$F" floor.columns floor.rows floor.count
./beat3/beat3 evidence "$F"
./beat3/beat3 timeline "$F" | ./beat3/beat3 inspect -
./beat3/beat3 render "$F" -o floor.mp4
```

The six recorded takes use Ryan at 1.5× for internal review. Check that you trust a native module before rendering. Other Bloodshot films can use [the inspector and rehearsal](beat/README.md) without a Beat script.

## Get a second reading

Use [Gemini Decision 2](SPEC.md#review-a-lesson) to flag issues in the script before spending time on a render. Then review the entire movie, including the sound and the transitions. For a detail that might flash by, check a specific frame.

```sh
./beat3/review "$F" --story --gemini
./beat3/review "$F" --movie wheel.mp4 --whole --gemini
./beat3/review "$F" --movie wheel.mp4 --only bet.spoiler --gemini
```

The review and packaging commands require Python 3.10+. Movie review uses ffprobe and ffmpeg. Only `--gemini` sends material to Google, with `GEMINI_API_KEY` or `GOOGLE_API_KEY`. Omit it to inspect the plan offline. Use `--json` for the complete report. Story and whole-film warnings identify a line and frame range. A frame review checks the exact image at the cue. Warnings never prevent rendering.

## Edit in Bloodshot

Use `./beat3/beat3 project "$F" -o edit --movie` for an [editable parent](native/PARENT.md) with the source package and movie. Use `--revise edit -o next` to carry artist edits into a new cut. `./beat3/beat3 patch` proposes the managed tracks on a director’s existing project.

For a native-only film, `./beat3/export "$F" my-film` produces an independent [Blood player](native/README.md) with an editable score and local media. From that directory, run `./build.sh`, then `./film -o custom.mp4`. Films with live projects or linked movies need the parent timeline, so the same command packages it automatically. `./beat3/beat3 export "$F" --to bloodshot` writes only the lowered scene JSON. Use `--to project -o DIR` for a Bloodshot project.
