# Cut away or change the scene

In [the elevator lesson](films/intercut/ride.pulse) the car climbs, the camera cuts to a chart, and we come back to the car to watch it drop. A second film explains the two legs of the trip. When it ends, the car is still on the third floor.

Use **`insert`** to play something and leave the cast alone. Use **`drive`** to leave a subject in a new state. Use **`return to`** to recover a camera view. The [walkthrough](films/intercut/README.md) has the complete shots, measured takes, source files and a one-line edit to try.

```sh
# Run at the repository root with a configured Bloodshot SDK and CLI, Python 3.10+,
# ffmpeg and ffprobe. Only build trusted native modules.
./pulse/build.sh
B=./pulse/pulse
F=pulse/films/intercut/ride.pulse
$B check "$F" --native
$B why "$F" f174
$B preview "$F" --cue drop.arrival --handles 12f -o landing.mp4
$B deliver "$F" -o ride
```

Open `ride/cut.mp4` to watch, `ride/project.json` to edit in Bloodshot, or `ride/pulse/film.pulse` to change the words and direction. Use a fresh path for each export.

## Inspect a source before writing

```sh
S=pulse/films/intercut
$B parts "$S/elevator.json"
$B parts "$S/elevator.json" --mix "$S/replay.wav" --cues "$S/replay.cues.json"
$B parts "$S/legs.mp4" --cues "$S/legs.cues.json"
$B parts "$S/offset.blood"
$B parts "$F"
$B catalog compare at equal scale
$B catalog --kind template predict_and_watch --details --preview replay.mp4
```

`parts` reads public controls, markers and capabilities. It never runs a painter. Read unfamiliar code and review what a source contains before trusting it. Store the exact returned `digest` followed by a newline in `NAME.pin` beside the script, one per cast name. Include the selected mix and cue sheet in a probe. The same file with a different mix has a different pin. The pin detects changed bytes. It cannot establish permission, safety or meaning.

| Cast member | What the writer can direct | Example |
|---|---|---|
| `scene("elevator.json", start = ground)` | The project’s named markers and all animation between them. The child stays editable. | [Two copies of one scene](films/intercut/twins.pulse) |
| `scene("offset.blood", start = origin)` | An authored Bloodshot sequence with a verified duration and public marks. | [Native sequence](films/intercut/offset.blood) |
| `clip("legs.mp4", cues = "legs.cues.json")` | Whole playback and ranges. Add named markers to a pinned cue sheet for passage playback. | [Real screen recording](films/studio/scrub.pulse) |
| `blood("interval.blood", total = 8)` | Declared poses, controls, parts and tracked points. | [Two hiking trails](films/halfway/trails.pulse) |
| `rolling_circle(...)` and other built-ins | Typed controls and named poses. Rolling circles expose `hub`, `contact` and `pen`. | [Two pens](films/rolling/path.pulse) |
| `step_pipeline(from = "diagrams.pulse")` | The original drawing as a silent layer with progress and opacity. It can also play as an insert. | [The life of a letter](films/graphics/inside.pulse) |

A drawing without its own timeline needs a turn. A recording cannot expose physical controls such as a wheel angle. Use the original `recording(...)` interface to cite regions in a recording, or `clip(...)` for source frames and marked passages. A player’s `scene.json` is a lowered Pulse document. Use the editable child’s `project.json` for a live composition.

### Link sound and marks

```text
cast
  car = scene("elevator.json", start = ground, mix = "replay.wav", cues = "replay.cues.json")
  screen = clip("demo.mp4", cues = "demo.cues.json", start = ready)
```

A child composition brings its picture into the parent. For sound, link a separate audio-only mix. A movie can supply one complete embedded track or an explicitly selected replacement mix. The mix must start at zero and last the full picture interval, within one sample. Only `audio source` plays it.

A movie cue sheet describes the actual file. Its times are **local frame indices**. Markers name individual in-range pictures. A caption spans `[start, end)` and can end at the frame count. Use the project’s own markers for a child scene, and supply an empty `markers` map on its mix caption sheet.

```json
{
  "schema": "pulse.cues/1",
  "fps": 30,
  "frames": 126,
  "markers": { "ready": 0, "headline": 36, "counter": 96 },
  "captions": [{ "start": 0, "end": 36, "text": "Press play." }]
}
```

Real files include [the Studio marks](films/studio/studio.cues.json) and [the replay captions](films/intercut/replay.cues.json). Captions from a selected source mix go into the sidecar and the frame explanation. Supply any required burned-in captions as part of the independent scene.

## Give the screen to another film

```text
turn guess
  ask "How many floors did you travel?"
  think 1.4s
  rest 0s

insert legs as tally audio source reveals guess
```

`tally` is a named item between spoken turns. It plays every frame once at native speed, including any opening and closing holds. Its full length shifts everything after it. Omit `audio source` for silence. A film can begin or end with an insert. `think` without `until` requires a later named reveal. To lock a specific answer until it moves, use `think 1.4s until car.frame` with a later drive.

```text
turn endpoint
  say "You ended up {stop} floors higher." as stop | "That's your displacement." as net
  insert ruler from 200ms during net
```

A cover starts with the first frame of `net` and ends just before its exclusive end. The narrator and captions continue. Source sound stays off. At 30 fps `200ms` skips six pictures, then playback uses one source picture per film frame. Omit `from` for picture zero. Durations use seconds or milliseconds and round to the nearest frame. Pulse rejects a short source, overlapping covers, a second voice, and a cover hiding a move, label, required claim or camera transition.

Each playback has its own identity. In `insert left as replay` the replay starts at local zero even when `left` is holding another key. A second cast of the same file has another independent playhead.

Use a clean picture for a narrated cutaway. Muting a finished film leaves any text already drawn into its frames. [The Studio lesson](films/studio/scrub.pulse) borrows the underlying screen recording so only the host’s caption appears.

## Land on a word

```text
turn ride
  look at car fill 100%
  say "You start at ground level." | "The elevator climbs to floor {top}." as climb
  drive car from ground to summit during climb

turn drop
  return to ride
  say "Then it drops to floor [{stop}.](arrival)"
  drive car from summit to landing before arrival over 400ms
  claim arrival from car.frame equals 105f
```

The first drive follows the measured length of `climb`. The second runs for twelve frames immediately before `arrival`. The first frame of that word already shows the landing. `at` starts on the cue, `after` starts at its exclusive end, and `over` alone starts at the turn boundary. Use `during CUE` alone for a whole phrase. Use an explicit duration for the other drive forms.

Set `start` on a held scene or use its one unambiguous frame-zero key. `from` asserts the current key or the values of a pose. It cannot jump to the start of a passage. Leaving a view never resets the subject. An untimed return to or from a live child cuts to the saved framing, including a return from a close-up to a panel layout.

For film frames `[a,b)` and authored keys `i → j` the speed is `(j-i)/(b-a)`. Film frame `f` selects `i + floor((f-a) × (j-i)/(b-a))`. Frame `b` holds `j`. A 36-frame passage in 24 frames runs at 3/2. Giving the voice 36 frames restores native speed. The compiler retains the integer ratio. The source owns all its intermediate keys and easing. The destination needs at least one visible frame.

The current compositor accepts matching whole frame rates, forward movement from 1/16× to 16×, and holds. It supports one child level and budgets **four child canvases across the whole film**, totaling at most 3840 × 2160 pixels. A child keeps its canvas even when another project is on screen. Two nonoverlapping uses of the same packaged project can share its canvas. Showing it twice side by side uses two. Pulse checks this while scoring.

Keep the parent framing fixed over a live source. Animate its own camera inside the child. If a shot would exceed the budget, render that project explicitly, keep the editable source, and link the result with `clip`. A separate mix or pinned cue sheet can accompany the rendered movie. Explicitly conform variable-rate footage, nested projects or reverse passages before linking them. Pulse never bakes a child silently.

### Try a one-word retake

The [short reading](films/studio/tempo.pulse) and [longer reading](films/studio/tempo-longer.pulse) both include [the complete two-second film](films/studio/normal.pulse) at frame 90. The host resumes at frame 150 with the screen still on its first picture. The speaker says “Here comes the same title.” Add “exactly” before “the” and the same recording has twelve more frames to reach `headline`.

```sh
S=pulse/films/studio
$B diff "$S/tempo.pulse" "$S/tempo-longer.pulse"
$B deliver "$S/tempo.pulse" -o first-reading
$B deliver "$S/tempo-longer.pulse" --revise first-reading -o longer-reading
$B why "$S/tempo.pulse" f174
$B why "$S/tempo-longer.pulse" f186
```

Both frames show local picture 36. The first reading advances at 3/2× for 24 frames. The second uses the recording’s original speed for 36 frames. Both versions include aligned takes. Rebuilding them requires no recording service.

To try a different shot with the same words, open [the editable push-in](films/studio/focus.json) in Bloodshot. It uses the same recording. Its camera holds for eight frames, passes through a key at 21 and reaches the title at 36. In a copy of the Studio folder beside the original, change the `screen` declaration to `screen = scene("focus.json", start = ready)` in both readings. Review `$B parts PATH/TO/focus.json` and put its digest in the copy’s `screen.pin`. The `drive` and the claim stay the same. Keep the two versions in different folders because the pin belongs to the cast name.

## Give a drawing a pose

```text
pose rim.start = (angle = 0deg)
pose rim.lap = (angle = 360deg)
turn roll
  look at rim
  say "Watch the pen." as motion
  keep rim fixed except angle
  drive rim from start to lap during motion
  label rim.pen "On the rim" during motion from right
```

A pose names a bundle of writable controls. A part pose such as `pose graph.up.full = (up = 1)` owns just that part. Use `drive graph.up to full during climb`. Each drive changes only its listed properties. The compiler checks units, bounds, overlapping writers, derived values and protected controls. A pose drive can specify `ease smooth`, `ease in`, `ease out` or `linear`. A timed source retains its own easing.

Use `row`, `column` or `grid` followed by `match scale` for equal units across individual subjects. A shared cue synchronizes the panels. `keep floor fixed` protects independent controls. `keep plan fixed except across` allows just one intervention and its derived consequences. [The floor estimate](films/squares/estimate.pulse) combines the measurement, a controlled comparison, and a reveal.

A `label` follows a named point for the exact cue. The line and sketch styles use the same endpoint. `expect short.cursor inside box(97, 499, 404, 2) during meet` checks every frame in the drawing’s coordinates. A label checks location in the actual camera, clearance, measured width and overlaps with other labels on that side. These checks cannot inspect every pixel or infer what arbitrary artwork depicts. See [how to expose an anchor or a timed sequence](MOTION.md).

## Rehearse and revise

```sh
$B expand "$F" --map
$B script "$F"
$B record "$F"
$B plan "$F"
$B score "$F"
$B trace "$F" car.frame graph.distance ruler.frame
$B evidence "$F"
$B diag "$F"
$B review "$F" --story --json
$B review "$F" --whole --movie ride/cut.mp4 --json
$B preview "$F" --chapter answer --handles 500ms --revise ride -o ending.mp4
```

- `expand` shows the ordinary script behind the templates. `--map` retains each call site and definition. `script` can list the lines to record before rough timing fits. `record` alone is an offline checklist.
- Give `record` an aligned directory with `--import DIR`, or explicitly use `--edge` with the approved internal voices and the `edge-tts` package. Only missing lines are recorded. `--turn ride --retake` with either input replaces the selected recording while preserving the previous WAV and alignment in `takes/index.json` history. Identical requests share a take. Include all matching turns when replacing one.
- The take key covers text, pronunciation, delivery direction, voice, model version and rate. Specify `voice en-US-AvaMultilingualNeural at 1.5x model "edge-tts/7.4.2"` to select a particular model. Older unversioned films can use a unique match. Re-align every new recording. A measured group of words supplies only the outer edges. An interior cue requires finer alignment.
- `score` gives the intervals and samples behind the film. `why` connects the current frame to its camera, source, key, cue, line and active label points. Each chapter records entry and exit framing, questions, held keys and controls. Preview includes an attached approach and landing plus the requested handles. A preview can reuse a verified native layer or render just the necessary pictures for a narrated passage.
- `review` plans an optional reading offline. `--patterns` selects a versioned [rule pack](review-patterns.json). Only `--gemini` requests model review. Its observations are advisory. A successful render establishes neither learner understanding nor preference.

## Keep an artist’s edits

```sh
$B project "$F" -o first --movie
# Edit first/sources/car/child/project.json in Bloodshot. Leave its clock and public keys intact.
$B project "$F" --revise first -o next --movie
bloodshot project validate next/project.json --preflight
bloodshot project render next/project.json -o playback.mp4
```

A project keeps editable children, movie files, cue sheets and mixes under `sources/`. The native drawing, narration and captions live under `native/`. The compositor combines both. `conform.json` records every displayed picture in each placement, sampled through Bloodshot or the linked native player. `generated.json` records ownership. `revision.json` identifies changes in a revised edit.

If a text layer uses a custom typeface, choose a standalone `.ttf` or `.otf`. Pulse checks the face Bloodshot actually resolved, including when the writer used its installed PostScript name. A file change requires a fresh pin. A revised project carries the fonts used by independent artist layers with it. Bloodshot cannot package a member of an installed font collection.

`--revise` uses the previous generated baseline, the artist’s saved project and the newly compiled score. It preserves independent layers, new markers and child artwork. A changed public clock, a relinked file or competing edits to a generated clip require an explicit choice. Keep the old project. Adopt the desired child in the cast and review its new pin, or generate a fresh version separately. The exported `pulse/locations.json` records both original and packaged pins.

For a director who already owns the timeline, propose a placement on free tracks. The example starts at frame 567. Choose a matching canvas and rate. An existing marker can replace `f567`.

```sh
$B patch first --parent director.json --name trip --at f567 --track 0 -o proposal
$B patch next --parent proposal/project.json --previous proposal -o revised
```

Inspect `ops.json`, `patch.json` and the candidate `project.json`. The director’s file is left untouched. `--base REVISION` guards a known starting revision. Only the prefixed, generated clips, media and markers are placed. Extra artist tracks in the incoming package remain in that package. A candidate links its source files, so keep both packages available or run `bloodshot project package revised/project.json -o portable` after approval.

## Check a delivery

`deliver` requires measured takes and checks the complete rendered movie, stream lengths, canvas, frame rate, captions and pins. It also saves the score, evidence and a file inventory. The portable expanded script can be recompiled without its original template library. The archived `original.pulse` keeps the author’s paths.

For a public master, generate `deliver FILM --inventory`. Provide `--public --rights FILE` with `schema` set to `pulse.rights/1` and an `assets` map keyed by every inventory ID. Each entry needs the exact `digest` and a nonempty `permission` description. Use full `gemini-3.8-flash-tts` or a `recorded` take with `approved_recording` set to true. A voiced insert needs timed captions. For sound without speech, `no_dialogue` takes an array of exact insert names such as `["ambience"]`. Adopt any artist edits as pinned inputs before public delivery. These are local checks of the submitted attestations. Publishing is separate.
