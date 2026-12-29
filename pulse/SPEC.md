# Pulse v1 language

A .pulse file declares a film title, frame size, rate, voice and cast, followed by named turns. See [a complete film](examples/queue.pulse).

```
turn guess
  ask "Which message leaves first?"
  think 1.2s until queue.served

turn serve
  say "[{queue.first_arrival}'s](out). First in, first out."
  change queue.served to 1 at out over 1.6s
```

- Mark spoken phrases with `[text](name)`. Use `at`, `during`, `before` or `after` with a phrase and optionally `over 700ms`. A change sets an absolute destination. A camera move can run independently. The score uses absolute frame indices.
- A question reserves thinking time. With `until`, a later change to the protected property answers it. With `think 1.4s` alone, identify the answer with `reveals QUESTION` on a later turn or whole insert. The compiler rejects premature motion of a protected answer and movement in the thinking pause. A close-up that might hint at the answer produces a note.
- A fifo has two to six names, joined, buffer and served channels. The first_arrival fact always names the original first person. A message must finish joining before it can leave. T17 reports the first frame that breaks this rule. A thrust_bearing has three to sixteen balls and load, gap and turned channels. See [bearing](examples/bearing.pulse).
- A source selects one matching line. A recording declares named rectangles in source pixels and advances its clock in seconds. See [Studio](examples/studio.pulse). Both require a sibling file named after the cast member with extension .pin containing blake3: followed by the file digest in hex. T10 prints the observed digest. Review the file before changing a pin.
- The optional `takes/index.json` beside the script contains a `takes` array. Each entry has `text`, `voice`, `rate`, `wav` relative to takes, `seconds`, and `words` with `start` and `end` in seconds and a `heard` boolean. Optional `count` groups consecutive words sharing an observed interval. Only the two outer edges are known. A phrase cannot start or end inside the group. Unknown phrase edges fail checking. `voice NAME at 1.5x model "VERSION"` selects a model. The per-turn strings `delivery "..."` and `pronounce "..."` also participate in take selection. `record` checks or imports alignments and records a digest. Missing takes use estimates for drafts. `deliver` requires all measured takes.
- The JSON score identifies itself as pulse.score/1. It includes turns, moves, shots and notes. Use diff to inspect changes in timing and pose. Check reports diagnostics with a source line and exits unsuccessfully on errors. Render uses Bloodshot directly.

## Scenes, inserts and drives

See [the source and timing guide](SCENES.md) and [a complete narrated film](films/intercut/ride.pulse). Use `parts` before writing a direction. A cast name identifies one instance. A clip, editable project or timed Blood scene can play independently of its held state.

```text
item      ::= "chapter" ID [STRING]
            | "insert" SOURCE "as" ID ["audio" "source"] ["reveals" ID]
            | "pose" TARGET "." KEY "=" "(" CONTROL "=" VALUE {"," CONTROL "=" VALUE} ")"
direction ::= "insert" SOURCE ["from" DURATION] "during" CUE
            | "drive" TARGET ["from" KEY] "to" KEY timing
            | "label" SUBJECT "." ANCHOR STRING "during" CUE
              ["from" ("left" | "right")] ["style" ("line" | "sketch")]
timing    ::= "during" CUE | [("before" | "at" | "after") CUE] "over" DURATION
```

A whole insert is a named, nonspoken item with `timing = "source"`. It extends the clock by the entire source and defaults to silence. An inline insert borrows the screen for the cue, keeps speech and captions, starts at the given local offset or zero, and trims the tail. Both play at native rate. Neither writes to the named instance. `audio source` requires a selected complete mix. A nested composition needs a separate mix in the parent.

Use `scene("child.json", start = KEY)`, `scene("shot.blood", start = KEY)` or `clip("demo.mp4", cues = "demo.cues.json", start = KEY)`. A unique key at local zero can supply `start`. A keyless source can be inserted. `from` asserts the held key or the values of an authored pose. The first frame after the motion holds its destination. For local keys `i < j` over film interval `[a,b)` the picture at `f` is `i + floor((f-a)(j-i)/(b-a))`. The score stores a reduced rational rate. Source easing remains authoritative. Pose drives interpolate only named writable properties and accept a curve override.

The score adds `sources`, `placements`, `poses`, `drives`, `actions`, `chapters`, `leaders`, `recordings` and `cells`. The compiler keeps `pulse.score/1` and `pulse.plan/1`. `why FILM f174` connects a sample to its source and writer. `expand FILM --map` preserves template calls and definition lines. Chapters begin at item boundaries and carry entry and exit state. Cues and intervals use zero-based film frames with excluded ends.

## Motion graphics

A film can declare one default graphic style, for example `style "xkcd"`. A local `style = "welch"` overrides it. Choose an inline graphic such as `hook("A new shape")` or select a checked source with `step_pipeline(from = "diagrams.pulse", take = 1)`. The take is a one-based occurrence of that kind. Ambiguous selections require it. Run `pulse graphics` for the catalog and `pulse graphics FILE.pulse` for source selections.

Each graphic has `progress` and `opacity` in 0..1. Absent explicit values, opacity starts at 1 and progress starts at 0 if directed or bound, otherwise 1. A progress move defaults to linear timing over the source duration. T21 identifies invalid graphic arguments or source content. See [composition and export](GRAPHICS.md).

## Quantities, controls and claims

Use `table rooms = "rooms.json"` with a `rooms.pin` and `let side = cell(rooms, floor, side)` to read a cited numeric value by stable row and field names. The [table](films/squares/rooms.json) declares `schema` equal to `pulse.table/1`, a nonempty `source`, and `rows` with `id` and `cells`. Each cell has a unique `name` within the row, a finite `value` and an optional `unit` of `deg`, `%`, `s`, `ms` or `f`. Frame values are nonnegative integers. [A floor estimate](films/squares/estimate.pulse) uses a cell in speech, a drawing and a checked claim. `evidence` preserves the source and pin.

Declare a quantity with `let side = 3` and reuse earlier names in arithmetic such as `let area = side * side`. Expressions support parentheses, `round(x)`, `+`, `-`, `*` and `/`. Plain numbers, degrees, percentages and time are distinct. Milliseconds become seconds. Sums require the same unit. Products require at least one scalar. Divide by a nonzero scalar or cancel equal units. Use `@area` in a numeric slot and `{area}` in speech. A changed line needs a matching take.

```text
let side = 3
let area = side * side
cast
  grid = blood("grid.blood", width = control(1, 8, @side), count = control(1, 64, @area))
bind grid.count = round(grid.width) * round(grid.width)

turn first
  say "We start with {area} squares." as start
  look at grid
  claim start from grid.count equals @area
```

The module must be trusted and pinned in `grid.pin` beside the film. Each control has a minimum, maximum and initial value with matching units. Module and control names start with a lowercase ASCII letter, followed by lowercase letters, digits or underscores. Repeated uses of a module require the same code and ordered names and units. Define `paint_grid(mut view: ui.View<bloodshot.PreviewMsg>, mut stage: bloodshot.Stage, frame: ShotFrame, controls: Controls_grid)` in `namespace bloodshot.pulse`. The compiler generates the struct with one f64 field per input. Use `frame.pt(x,y)` to place points on a local 1000 × 1000 surface inside the solved camera. See the [complete example](films/squares/double.pulse) and [painter](films/squares/squares.blood).

`bind` drives a custom control from constants, animated channels and earlier bindings. Each target has one writer. A bound control cannot also receive a change. The compiler evaluates the expression and validates its range and units for every displayed frame. Use `trace FILM CHANNEL...` for the samples. The plan includes the formulas and the score carries samples for playback.

Name the spoken phrase, then cite its support. All intervals exclude the end.

- `claim motion from line` links a pinned source excerpt to its unique source line.
- `claim play from studio.preview between 0s and 1.7s` locates a named region and interval within a pinned recording. The times are on the recording clock.
- `claim start from grid.count equals @area` checks that the view targets the subject and that the channel agrees within 1e-8 on each frame of the phrase.

`evidence FILM` prints a local ledger with paths, reference details and film intervals. A citation establishes provenance. It leaves interpretation to a reviewer. T18 identifies quantity or binding failures, T19 identifies invalid evidence and T20 identifies a malformed native declaration.

## Native motion declarations

A trusted Blood module can declare its interface once with [`@motion`](MOTION.md). `pulse parts FILE.blood` returns `pulse.motion/1`. `pulse expand FILE.blood` emits native source. Use `blood("journey.blood", top = 8, stop = 3)` to assign bounded input values. A motion part starts at 0. Its declared verb directs it to 1, using its default duration and curve unless the cue supplies them. The ordinary `change` form can reset or scrub a part.

`enter lift.note 200ms after lift.arrow` starts the note six frames after the arrow lands at 30 fps. A dotted name after `after` on a motion verb refers to the last preceding move of that channel in the current turn. A simple name refers to a spoken cue. Unknown parts and invalid values fail checking. T22 reports invalid motion declarations, calls or dependencies. T4 rejects overlapping writes.

`check FILM` checks lesson data and the pinned interface. `check FILM --native` also compiles the trusted native player without rendering. `render FILM --lint` additionally runs Bloodshot verification. Plain checking cannot type-check the implementation of an arbitrary Blood function.

## Diagnostics

T23 identifies invalid source contracts or unsupported live framing. T24 covers keys, poses and playback. T25 covers inserts, sound and visibility. T26 covers chapter boundaries. T27 covers data tables. T28 covers labels and tracking. T4 reports a conflicting writer and its interval. A changed input can fail T10 before a later direction is checked.

`diag FILM` emits `pulse.diag/1` with source lines and zero-based frames. A line of zero means no source location. Errors discovered before scheduling use frame zero. `timeline FILM` emits a reduced view of camera and speech spans. `inspect JSON` accepts that format from any editor. See the [foreign input contract and trial rules](inspector/README.md). A camera instruction starts a view interval even when the camera moves continuously.

Story and cut review include the same diagnostics. Only the local inspector proposes tested timeline edits. A model warning is a LOOK with no patch and does not prevent rendering.

## Teaching templates

Use `import "std:math"` to include a [standard library](LIBRARY.md) module. `pulse templates std:math` lists its signatures. The launcher resolves a single lowercase module name relative to the installed library. A painter such as `blood("std:staircase.blood", rows = 6)` uses the installed source and its sibling `.blood.pin`. The same digest check applies to local painters with a film-local pin. Standard names cannot include directories. Delivery snapshots the expanded script and its dependencies.

Use `pulse templates LIBRARY.pulse` to discover the available patterns. The `pulse.templates/1` response lists definition lines and each input's name, kind, required flag and fallback. The fallback is a string with the source units retained, or the contents of a quoted string. Discovery reads declarations. Run `check` on an actual film to verify the instantiated directions against the cast.

```
template predict
  input question text
  input answer channel
  input pause duration = 1.4s
  turn guess
    ask $question
    think $pause until $answer
    rest 0s
```

Declare a template in the film or put it in a library and write `import "../templates/teaching.pulse"` at the top level. Paths resolve from the film. Imported files contain definitions only. Every input precedes the body. A definition can include cast declarations, bindings, layouts, turns and other template calls. Bindings resolve in expansion order even when several share a call site. Use subject inputs to name public pieces that later turns can reference. Calls can use any definition in the film's library.

```
use predict as first
  question = "Which message leaves first?"
  answer = line.served

turn dequeue reveals first.guess
  say "Ana arrived first." | "Her message leaves first." as out
  keep line.joined fixed
  change line.served to 1 at out over 1.2s
```

Supply one token per input. `text` accepts a nonempty quoted line including Pulse phrase marks. `caption` takes one plain caption. `subject` takes a simple name, `channel` a dotted pair, `duration` seconds or milliseconds, `angle` degrees, `percent` a positive percentage through 100%, `number` a unitless value, `integer` a whole unitless value, `key` a simple name for a pose or control and `curve` one of the motion curves below. A subject can select a member, as in `$wheel.pin`. Text stays a single token. A dollar sign in a quoted line is literal.

Each instance qualifies its turns. For example, `use demonstrate as next` produces `next.viewer.guess` and `next.show`. References in `reveals` and `return to` inside the template are local. The cast is shared. T14 rejects unknown, repeated, missing or mistyped bindings and recursive expansion. Expansion allows 32 nested calls and 50,000 output lines.

In `say $setup | $comparison as lift`, each clause becomes one caption. The cue spans the spoken words in the second clause. Write a quoted string or pass a plain caption input for each clause. A literal clause can also name a word, as in `say "Watch them rise." as climb | "Both reach [eight](landing) together."`. A word and its enclosing clause can have different cues, each with a distinct name. The single-string form with inline marks uses the same word clock. Changing the first clause moves later cues.

## Comparisons and continuity

Append `match scale` to a layout of individual subjects for one common scale in their local coordinates. `keep rim fixed except angle and rise` protects the other independent controls for a turn. A bound output remains free to follow its inputs. On a live movie or child, use a cut or an untimed `return to` for a framing change. On native subjects the return can move continuously.

```
layout pair = column(rim, inside) gap 14%

turn establish
  say "Watch the red dots."
  look at pair fill 98%
  keep rim.pin fixed
  change rim.angle and inside.angle to 360deg over 4.2s linear

turn detail
  say "One arm lifts the pen." | "The other brings it down." as drop
  look at rim over 900ms
  change rim.rise and rim.fall to 1 over 550ms stagger 600ms

turn compare
  say "The other pen never drops quite as far."
  return to establish over 1s ease smooth
```

- `row` matches heights and `column` matches widths, preserving aspect ratios. `grid` fits each member into an equal square cell and centers each row. Gap defaults to 8% of the shared dimension. Each member may be a flat subject or a previously declared layout. Each can have at most one parent. A single look can frame the group or a member. A switch between layouts cuts. T15 rejects repeated membership, missing subjects and solid objects in these layouts. Frame solids with `look at … from …`.
- Grouped changes have one destination and curve. Every channel must accept the units and range. Give `over` for a shared duration, or omit it to use each channel’s own timing. Stagger offsets each start from the first by its index times the interval, rounded to frames. The last motion can extend the turn. The default `ease smooth` uses quintic easing, `ease in` and `ease out` use cubic curves, and `linear` and `ease linear` give constant speed. Camera moves accept the same curves. Recording clocks stay linear.
- `reveals` links a turn or whole insert to an earlier question. When the question has an `until` channel, the reveal must make the first actual change to that channel after the pause. A repeated destination cannot discharge it. A question can have only one explicit reveal.
- `keep … fixed` protects a channel throughout a turn, including motion started early by a later cue. `return to` restores the last authored framing in an earlier turn and leaves the cast at its current values. T16 reports broken links, missing views and violated holds.

See [the complete comparison](examples/two-pens.pulse) and [the reusable measurement](templates/wheels.pulse).

## What can stop a render

Pulse rejects missing targets, wrong units, invalid ranges and overlapping writes to the same property. It also checks measured word ranges and caption fit using the renderer's typeface. Separate short captions with ` | ` inside a line. The delimiter never reaches the voice, and the next caption starts at its first word. An instant change takes effect at its named frame. Add `linear` to a timed change for constant speed.

```
turn through
  say "The pen is [right in the middle.](middle)"
  expect wheel.pen inside box(-0.002, -0.002, 0.004, 0.004) during middle
  review center at middle above 0.7 "Is the red pen clearly away from the center of the large ring?"
```

An `expect` statement asserts a fact. The compiler evaluates every frame from the phrase start up to, but excluding, its end. The example constrains the pen to within 0.002 ring radii of the center on each axis. T12 identifies the first violating frame and coordinates. This checks geometry, independently of camera position or occlusion.

## Review a lesson

An optional `audience` describes what the viewer already knows. A `goal` describes what they should be able to explain or predict by the end. Each can appear once in the film header. They guide review and never appear in the narration.

```
film "Who leaves first?"
  frame 1080x1440 at 30
  voice studio-narrator at 1.5x
  audience "Someone who has waited in a line and has never programmed."
  goal "Predict which message leaves a first-in, first-out buffer next."
```

`pulse plan FILM` writes a `pulse.plan/1` document for tools. It includes the audience, goal, cast, initial channel values and ordered turns. Each turn has its spoken line, caption and phrase times, prediction pause, camera directions, changes and scheduled checks. A move belongs to the interval where it starts, even when a later turn schedules it with `before`. The plan excludes take paths, media bytes and source excerpts. The compiler resolves all timing and checks locally.

### Three kinds of review

```
turn bet
  ask "What shape will the pen draw this time?"
  think 1.8s until wheel.angle
  review story giveaway above 0.7 "Does the preceding narration already state the answer?"
  review frame guide above 0.65 "Is a horizontal guide visible across the empty left half of the ring?"
  review cut pause above 0.8 "Does the wheel start drawing before the viewer gets a chance to predict?"
```

- **Story** reads the complete script and planned presentation before rendering. It checks prerequisites, unnecessary repetition, too many new ideas at once, contradictions between speech and planned movement, early answers and whether the ending fulfills the goal. When an early answer is likely, Gemini can choose an actual earlier caption. Pulse translates that choice into a source line and caption start. Estimated times can change once narration arrives.
- **Frame** examines an exact frame and its active caption. Omitting the stage means `frame`. The sample falls halfway through the thinking pause or, for a statement, halfway through the turn. Use `at phrase` before `above` to sample a phrase midpoint. This is useful for tiny clues, such as a line that hints at an answer.
- **Cut** sends the continuous film and script together. It checks legibility, continuity, early reveals and picture–speech agreement when audio is present. A movie can show a problem between the chosen frame samples. A video model may sample internally and miss a brief defect.

Every question should describe a problem that can be answered yes or no. Names must be unique within a turn. Each threshold is strictly between 0 and 1. Built-in checks use 0.75 and names beginning with `@`. A score strictly above the threshold issues a warning. The review command succeeds even with warnings. Only a failed compile, missing input or failed review operation causes a nonzero exit.

Each result carries the check line, spoken line and zero-based frame. For story and cut checks the frame is a navigation point in the reviewed interval, which covers a whole turn or an explicitly marked phrase. JSON uses an exclusive end frame. Only a frame check identifies a specific sampled image. A caption location identifies the start of its text. Neither identifies the first bad pixel in a movie.

### Running Gemini Decision

Without `--gemini`, the command validates local inputs and prints a plan. `--json` includes every check, the compiled document hash and any movie or sampled image hashes. `--only TURN.RULE` limits the questions. A story or cut request still provides the whole context. A frame request shares only its selected image, caption and questions.

Each story or cut pass uses one [Gemini Decision](https://aistudio.google.com/docs/decisions-api) request. A frame pass groups questions by frame. The default whole-film copy is at most 540 pixels wide and retains the frame count, frame rate and first audio track when present. Use `--original` with `--whole` to send the original MP4 including its metadata. Pulse rejects oversized requests and passes above 1,000 questions. It never silently substitutes selected stills for the film.

Review the cut you just rendered. Pulse compares size, frame rate and duration with the compiled plan, but a stale movie can match those values. A clear review cannot prove that someone learned the lesson.

## Rolling circles

`wheel = rolling_circle(ratio = 3, pin = 1)` creates a wheel rolling inside a fixed ring of radius 1. The origin is the ring center, x increases rightward and y upward. For `expect`, choose `wheel.pen`, `wheel.hub` or `wheel.contact`. A box uses its minimum x and y followed by positive width and height. Camera targets are the full wheel and the fixed detail views `wheel.contact` (right side) and `wheel.arms` (upper right).

- `ratio` is the ring radius divided by the wheel radius, a whole number from 2 to 8. `pin` ranges from 0 at the hub to 1 at the rim. `angle` and `offset` take degrees, and `pens` takes an integer from 1 to 12.
- Fade the mechanism and its construction with values from 0 to 1 for `body`, `hub`, `orbit`, `arms`, `rise`, `fall`, `side`, `touch`, `speed`, `ghost`, `marks`, `dim` and `guide`. The guide is a stationary half-radius ruler. `speed` illustrates the opposing velocities for counterclockwise travel.
- `trail` draws up to one revolution for the current configuration. `tracks` draws straight diameters and requires ratio 2 and pin 1 whenever visible.

For ring radius 1, wheel radius r and orbit angle a, the hub sits at (1 − r) times (cos a, sin a). Add a second arm of length r × pin at angle offset − (1/r − 1)a. When r = ½, pin = 1 and offset = 0, the vertical terms cancel and x = cos a. See the [hypocycloid equations](https://mathworld.wolfram.com/Hypocycloid.html).
