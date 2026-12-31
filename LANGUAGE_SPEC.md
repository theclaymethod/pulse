# Pulse: a typed language for visual explanation

Research memo and language spec for `CTX-PROD-236`. Written Dec 24, 2026, alongside a working prototype in this folder.

**The idea in one line:** an explainer video has no compiler, so bad ones ship. Pulse gives it one. A deck with an ungrounded number, an overlong headline, a voice line that overruns its card, or no ending is a compile error with a line number, not a bad video.

**What exists today:** a parser, a static typechecker with 25 diagnostic codes, an effect-handler runtime, and five handlers. One `.pulse` file compiles to a `fast-explainer` v2 deck and renders a real 1080x1080 Kokoro video (`ok=1`), a 9:16 reel, a static interactive essay and a contact-sheet PDF. 77 tests pass. Proof: `pulse_deck_proof.png`.

---

## 1. Research: what to steal, and from where

### 1.1 Your bookmarks

I searched the local X bookmark snapshot in `~/dev/bookmarks/.local-real/snapshot/d1` (3,682 saved posts and links). The video and language threads you saved point the same way:

| Saved | What it says | What Pulse takes |
|---|---|---|
| [fframes recreation post](https://x.com/neogoose_btw/status/2107587250481717336), Oct 6 | A video is a Rust function from frame to SVG tree | A deck is a program, and the host type system should do work |
| [heygen-com/hyperframes](https://github.com/heygen-com/hyperframes), Apr 16, plus two HyperFrames how-to articles | HTML with `data-start`, `data-duration`, linted before render | Declarative timeline, and a lint step that fails before pixels |
| [Raea post](https://x.com/shinyobjectz_/status/2118157793635225739), Nov | "HTML and Playwright is a dumb long term solution for video rendering" | Do not marry one renderer. Keep the backend swappable |
| [Loop Engineering and The Missing Compiler](https://x.com/i/article/2068806007963123712) | A compiler pushes back, cannot be argued with, and gives a public repeatable verdict. Most work has none | This is the thesis. Explainers are work with no compiler |
| [Structural Backpressure Beats Smarter Agents](https://reubenbrooks.dev/blog/structural-backpressure-beats-smarter-agents/) | Put the invariant in the structure, not in the prompt | The `fast-explainer` writing rules move from SKILL.md prose into types |
| [Ship Your Interpreter](https://www.basis.ai/blog/ship-your-interpreters/), [Don't Vibe, Prove](https://ngrislain.github.io/projects/2026-3-12-dont-vibe--prove/), [quint](https://github.com/quint-co/quint) | Small languages with checkable semantics are how you trust agent output | A small language an agent writes and a checker it cannot sweet-talk |
| [The best structure for product demo videos](https://x.com/Nexaabyraj/status/2066861747806650811) | Hook, demo, end result, call to action | The narrative typestate: cold open, evidence, resolution |
| [/show-me](https://x.com/i/article/2087315210667429888) | Agents should converse visually, not in walls of prose | The audience: agents explaining their own work to you |
| manim in Rust, [manimgx](https://github.com/academa-labs/manimgx), Remotion packs | Animation engines keep getting faster and more agent-friendly | Engines are plentiful. A checker for what is said is the gap |

Blood is not in the snapshot (its newest entry is Nov 11), so that part comes from the live web.

### 1.2 fframes

[fframes](https://github.com/dmtrKovalenko/fframes) is a Rust framework: implement a `Video` trait with `FPS`, `WIDTH`, `HEIGHT`, `duration()`, and a `render_frame(frame, ctx)` that returns an SVG tree built with the `svgr!` macro. Motion comes from `frame.animate(timeline!(at 0., animate A => B, Easing::Linear, ...))`. Its README claims rendering over 30x faster than Remotion and targets agent iteration with a native preview.

Steal:
- **A frame is a pure function of time.** Pulse keeps this: a deck lowers to a flat, deterministic program with no hidden state.
- **A `timeline!` sublanguage** that is declarative inside an imperative host.
- **The host type system catches mistakes before render.** fframes gets Rust's types for free but they are about pixels (a transform is a transform). Pulse's types are about the explanation.

Leave: frame-level control. An explainer at 2.5x has no use for per-frame SVG. Pulse's unit is the beat, 1.2 to 2.8 seconds, not the frame.

### 1.3 HyperFrames

[HyperFrames](https://github.com/heygen-com/hyperframes) ("Write HTML. Render video. Built for agents.") authors a composition as an HTML page. Elements carry `data-start`, `data-duration`, `data-track-index`; one paused GSAP timeline per composition is registered on `window.__timelines`; a headless browser seeks and captures frame by frame. Compositions take variables through `data-composition-variables`. A lint step catches a missing `data-duration`, audio that overruns the composition, and timeline ids the renderer cannot find.

Steal:
- **Declarative timing as data**, readable by an agent without running anything.
- **Lint before render.** HyperFrames lints structure. Pulse extends the same move to meaning: evidence, claims, story shape.
- **Parameterized compositions.** Pulse's `use` and `let` are typed versions of composition variables.

Leave: HTML as the source language. HTML can say anything, so it can promise nothing. `fast-explainer` already uses HTML as a render target, which is the right place for it.

### 1.4 Blood

[Blood](https://github.com/jkindrix/blood) is a one-person research compiler, self-hosting (103K lines), that asks what happens when five ideas share one systems language. The README is candid about status, which I have mirrored in section 9.

| Blood idea | Origin | Status in Blood | What Pulse does with it |
|---|---|---|---|
| Algebraic effects: `effect Counter { op tick() -> i32 }`, `perform`, `with H handle { ... }` | Koka | Partial, no multi-shot resume | The core of Pulse. A deck performs `Voice`, `Camera`, `Render`, `Publish`. A handler decides if that means an MP4, a web page or a PDF |
| Undeclared effect is a compile error | Koka | Working | `emit target` is rejected when the target's handler leaves an effect unhandled (`E0501`) |
| Linear and affine types | | Working | A claim is a linear resource: used, then discharged by exactly one caveat. The deck itself is a typestate that is consumed from open to closed |
| Generational references: stale reference detected | Vale | Partial | Evidence pins: `file("x.png", sha "ab12")` fails when the artifact changed after the proof was written (`E0304`) |
| Content-addressed definitions | Unison | Partial | Every evidence file is hashed, every beat gets an id derived from its content and its evidence bytes |
| Multiple dispatch | Julia | Partial, compile time only | Card drawing dispatches on (beat kind, handler) |

The name fits too. Blood is named after regulations "written in blood", rules that exist because something failed. Every Pulse type below is a rule from the `fast-explainer` skill that exists because a bad explainer shipped.

### 1.5 The synthesis

fframes and HyperFrames answer "how do I make frames from code". Neither can tell you the video is wrong. Blood shows how to split what a program does from how the world answers it. Put together:

> **An explanation is a typed, effectful program. The types say what must be true of it. The effects say what it does. The handler says what that looks like.**

---

## 2. The language at a glance

```pulse
deck "Pulse ships" : Explainer<1:1, 12s..30s> {
  voice af_heart @ 1.65x
  emit square, reel, essay, sheet

  use diag     = file("evidence/diagnostics.png")
  use m        = metrics("evidence/metrics.json")
  let speedup  = claim(3x)

  hook "Explainers that *typecheck*" { kicker "Pulse v1"; say "Explainers now fail at compile time." }
  proof diag "Bad claims *fail to compile*" { badge "Real"; loupe (0.50, 0.74) -> (0.66, 0.34) zoom 2 size 0.52; say "Here the compiler rejects an unverified claim." }
  callout "Bad decks caught *before render*" { stat m.bad_programs.caught; say "Every bad deck was caught before rendering." }
  callout "Authoring feels *faster*" { stat speedup; say "Writing decks feels about three times faster." }
  flag "Speedup is a *guess*, not measured." { caveat speedup; say "Honest caveat, that speedup is a guess." }
  stamp "Shipped Dec 24" { item "Parser" DONE; item "Typechecker" DONE; item "Four handlers" DONE; say "Parser, typechecker and four handlers shipped." }

  publish "CTX-PROD-236"
}
```

The full version is `examples/pulse_ships.pulse`, 24 lines. Delete the `flag` line and the deck stops compiling.

### Visual styles

Write `style "xkcd"`, `style "vox"` or any other name accepted by `--style` inside the deck.
The README describes each style.
`theme` is an alias for a visual style except
for the studio directive `theme "welch3d"`, which can coexist with a style. Declaring two
visual styles is an error. A command-line override takes precedence. The receipt records the style.
`real_engineering` also changes voice and timing defaults. Its `exploded_layers`
is a `flow` with two or three nodes. Direct JSON may use `layers` for those labels.
Its `spec_sheet` is a `stamp` with quoted label and value pairs (JSON `text` and `value`).
A sheet with no timing or narration holds for 3.2 seconds.
Styled decks also accept `Explainer<3:4>` (portrait) and `Explainer<4:5>` (feed).

`xkcd`, `3b1b`, `welch`, `kurzgesagt`, `mustard`, `branch`, `codingtrain` and `fireship` illustrate a scene from its kind and data. The optional `motif`
property adjusts one scene. At deck level it applies to the scenes after it, and a scene's own
`motif` wins. These styles cut between scenes unless a scene names a `transition`. Options for another style have no effect, so a deck can carry them through a switch.

| Form | Effect |
| --- | --- |
| `motif off` | Plain layout with no drawing or annotation. |
| `motif note="..."` | Replace the drawn note. Six words at most, and no bare numerals. |
| `motif pose="shrug"` | `xkcd` pose: `stand`, `explain`, `point`, `shrug`, `think`, `cheer`, `check`, `listen` or `sit`. |
| `motif figure="ponytail"` | `xkcd` speaker: `cueball`, `megan`, `ponytail` or `blackhat`. |
| `motif brace="none"` | Leave out the `3b1b` chart brace. |
| `motif pin="none"` | Leave out the `welch` chart pin. |
| `motif bird="coral"` | `kurzgesagt` bird: `blue`, `coral`, `teal`, `sun`, `pink` or `violet`. |
| `motif mood="cheer"` | `kurzgesagt` mood: `stand`, `point`, `cheer` or `drift`. |
| `motif craft="delta"` | `mustard` aircraft: `airliner` or `delta`. |

### Offline route maps

`map` and `route_map` share the same checked fields and 2.0 to 3.4 second hold range.
A regional map can use an empty route list. The deck supplies `use m = metrics("evidence/pacific.json")`.

```pulse
route_map "The *shortest* crossing" {
  region pacific
  hub hnd "Tokyo" (35.549678, 139.786958) highlight
  hub sfo "San Francisco" (37.619806, -122.374821)
  route hnd -> sfo value=m.direct style=primary
  focus hnd -> sfo
  callout "The shortest crossing curves north."
  for 3s
}
```

The corresponding Direct JSON card uses deck evidence `{"m":"evidence/pacific.json"}`.

```json
{
  "type": "route_map", "title": "The *shortest* crossing", "seconds": 3,
  "region": "pacific", "unit": "km",
  "hubs": [
    {"id":"hnd", "label":"Tokyo", "lat":35.549678, "lon":139.786958, "highlight":true},
    {"id":"sfo", "label":"San Francisco", "lat":37.619806, "lon":-122.374821}
  ],
  "routes": [{"from":"hnd", "to":"sfo", "value":8285, "style":"primary"}],
  "focus": ["hnd", "sfo"], "callout": "The shortest crossing curves north."
}
```

- Use `world`, `europe`, `east_asia`, `north_america`, `pacific` or `[west, south, east, north]`.
  West must precede east and south must precede north. Use `pacific` to center the date line.
- Every hub needs a unique nonempty ID and a label. Hub coordinates are **latitude first**.
  Latitude runs from -90 to 90 and longitude from -180 to 180, inclusive.
  Coordinates are geometry and accept plain degrees or numeric references.
- Both route endpoints must name declared hubs. Optional named fields are `label="Direct"`,
  `value=m.direct` and `style=primary` or `style=secondary`. A shared `unit` formats route values.
  Focus names an existing directed pair, highlights its hubs and relegates other routes to the secondary color.
- A visible numeric label or route value requires evidence. Use `{m.direct}` inside Pulse strings.
  Direct JSON uses literal readings matched to attached measurements. `callout` and `source` are optional text.
- The equirectangular view clips at its geographic bounds. Routes interpolate on the sphere,
  with continuous longitude across the date line. The bundled public-domain
  [Natural Earth 1:110m land polygons](https://github.com/nvkelso/natural-earth-vector/blob/master/geojson/ne_110m_land.geojson)
  retain the original rings with coordinates rounded to three decimal places.

### Grammar

```
program   := (effect | capture)* deck?
capture   := "capture" String "{" step* "}"
effect    := "effect" Name "{" (op "(" (name ":" Type),* ")" ("->" Type)?)* "}"
deck      := "deck" String (dur ".." dur | ":" "Explainer" "<" aspect ("," dur ".." dur)? ">")? "{" stmt* "}"
stmt      := "voice" name ("@" Number)?
           | ("style" | "theme") String
           | "welch_stage" "{" dolly? "}"
           | "emit" ("all" | name ("," name)*)
           | "hold" dur | "transition" name | "motif" item*
           | "use" name (String | "=" ("file" | "metrics" | "table" | "capture") "(" String ("," "sha" String)? ")")
           | "let" name "=" expr
           | "publish" String
           | beat
beat      := kind item* (":" inline)? ("{" prop (";" | newline) ... "}")?
inline    := (String (":" String)* (":" dur)? | dur | prop) ("," prop)*
prop      := name ":"? item* | motion | dolly | "from" name ("." name)*
dolly     := "camera_dolly" "(" Number "," Number "," Number ")"
item      := expr | "->"
expr      := expr ("+" | "-" | "*" | "/") expr | Number unit? | String | "."? name ("." name)*
           | "claim" "(" expr ")" | "round" "(" expr ("," expr)? ")" | "(" expr ("," expr)* ")"
```

One statement per line or `;` between. `//` starts a comment. `*stars*` highlight a phrase. `{name}` interpolates a value into text.

The original twelve Pulse kinds are the `fast-explainer` cards: `hook delta proof split rank flow code timeline callout matrix flag stamp`.

### Compact scenes

The following form compiles to the same deck as [minimal.pulse](examples/minimal.pulse) when saved beside it.

```pulse
deck "Smallest honest deck" {
  use diag "evidence/diagnostics.png"
  use m "evidence/metrics.json"
  hook "Typed explainers *work*": "This deck passed the typechecker."
  proof diag "Real compiler *output*": "This capture is real compiler output.", badge "Real"
  callout "Tests *passing*": "Every test in the suite passes.", stat m.tests.passed, source "Blood E2E"
  stamp "Compiled": "Parsed, checked and rendered.", done "Parsed" "Checked", live "Rendered"
}
```

The parser expands these forms before checking evidence, scene lengths and narrative order.

| Short form | Meaning |
|---|---|
| `deck "Title" 12s..30s {` | Use the default 1:1 aspect with a custom deck budget. Keep the typed header for other aspects. |
| `use m "results.json"` | Infer metrics for JSON and CSV, or media for other paths. Use the long constructor to pin a digest. |
| `emit all` | Declare square, reel, landscape, essay and sheet in that order. As with an explicit list, select `--target all` to build all five. |
| `hook "Title": "Spoken line."` | Expand a string after the colon to `say`. A duration such as `: 1.5s` expands to `for`. Follow it with comma-separated properties or a block. |
| `flag "Limit": "On screen": "Spoken."` | Speak only the last string. Earlier strings stay on the card. A hold such as `: 1.8s` can take the last place. |
| `flag "Local test": "Only this setup": "Spoken."` | A first phrase of one word is the label. A longer one opens the text, so this shows "Local test: Only this setup" under the shared ten-word cap. |
| `hold 2.5s` | Apply a silent duration to following beats without `for` or `say`. Each kind still checks its own budget. Without a default, missing timing is still E0104. |
| `transition cut` at deck level | Set the transition for following scenes. A local `transition` or `enter` wins. Like `hold`, this lasts until the next setting or end of deck. |
| `rows "A" "B"` or `lines "A" "B"` | Expand into one row or code line per value. Use separate `row` fields for multi-column data. |
| `done "A" "B", live "C"` | Expand to three stamp items with explicit DONE or LIVE states. |
| `from m.latency` inside a scene | Resolve `.fast` as `m.latency.fast` in subsequent property expressions in this scene. Absolute paths and string interpolation keep their normal meaning. |
| `word_slam snappy 0.4s` | Equivalent to `motion: word_slam ease=snappy duration=0.4s`. An explicit duration still changes how a named spring runs. |

For example, the following fragment uses a shared path and a silent hold. The first dot in each row selects a field in the JSON object named by `from`.

```pulse
hold 2.5s
bar_compare "Shaping latency" {
  from m.latency
  row "HabitCounter" .habit
  row "MiniMaze" .minimaze
  winner min
}
```

### Say each number once

Write the number where it reads naturally. Pulse decides how to draw it.

```pulse
deck "Render check" {
  use m "evidence/metrics.json"
  hook "Did the checker *work*?": "Did the checker do its job?"
  callout "{m.bad_programs.caught} bad decks rejected": "Every bad deck was rejected."
  callout "The suite ran {m.tests.passed} tests": "All of the tests passed."
  flag "Limit": "This covers one test suite.": "Honest caveat, this is one test suite."
  stamp "Ready": "Parsed, checked and rendered.", done "Parsed" "Checked", live "Rendered"
}
```

| You write | The card shows |
|---|---|
| `callout "{m.speedup}x faster than Playwright"` | `2.34x` as the hero number, captioned "faster than Playwright" |
| `callout "WebGPU ran {m.speedup}x as fast"` | One line with `2.34x` highlighted |
| `callout "{m.speedup} times faster"` | One line. A number is never split from its unit word |
| `callout "Faster renders", stat "{m.speedup}x"` | The same hero number, with the caption written separately |
| `proof shot "frames match", stat m.frames` | The headline "**300** frames match" over the media |

The hero form applies to a `callout` without media whose text starts with its only number, unless the next word is a unit such as "times", "percent", "ms" or "frames". Write `stat` when you want the bare number large anyway. In a `hook`, `proof`, `callout` or `flag`, the first number is highlighted unless you star a phrase yourself. Stars also highlight words in `flow` labels and `delta` captions. A stat repeated at the start of its caption prints once. Repeated later in the caption, it raises `W0311`. A unit the metric already carries is not doubled.

`flag "Limit": "The spoken caveat."` has no separate card text, so Pulse uses the single word as the label and shows the spoken sentence under it.

### Kinetic type and motion

A repeatable `motion` property belongs to a beat. The checker resolves the pulse's text, evidence and voice line before checking its motions. Video handlers receive the checked declarations with `Render.show`. Print and essay handlers retain the final text and values.

```pulse
hook "One *second.*" {
  motion: word_slam enter ease=weighty stagger(120ms, from=start)
  motion: camera_dolly(1.05, 0, -12) duration=1.35s
  motion: mask_rise exit
  say "How long is one second?"
}
callout "Bounce." {
  motion: char_cascade stagger(23, from=center) ease=spring(600, 44, 1)
  motion: path_draw(0.6s) on=word("spring")
  say "Watch it spring back into place."
}
```

```text
motion    := ("motion" ":"?)? primitive option*
primitive := "word_slam" | "mask_rise" | "track_expand" | "char_cascade"
           | "split_reveal" | "morph_num"
           | "camera_dolly" "(" scale "," pan_x "," pan_y ")"
           | "path_draw" "(" time ("," String)? ")"
option    := "enter" | "exit" | "at" "=" time | "on" "=" "word" "(" String ")"
           | "duration" "=" time | "ease" "=" (preset | "linear" | "cubic" | "sine" | "expo" | spring)
           | time | preset | "linear" | "cubic" | "sine" | "expo" | spring | ("stagger" "=")? stagger
preset    := "editorial" | "snappy" | "weighty" | "whip" | "gentle" | "quint" | "glide" | "roll"
spring    := "spring" "(" stiffness "," damping "," mass ")"
stagger   := "stagger" "(" step_ms ("," "from" "=" ("start" | "center" | "end"))? ")"
time      := Number ("s" | "ms")
```

| Primitive | What moves |
| --- | --- |
| `word_slam` | Each word drops 0.38 em and settles from 1.06 to 1.00 scale. It is fully opaque after 30% of the travel. |
| `mask_rise` | Each word rises through an edge that stays fixed on the page, just below the descenders. Tracking opens by 0.025 em as it lands. |
| `track_expand` | Letters spread outward from each word's center with a 0.12 em lift, fading in from the middle. Line breaks never change. |
| `char_cascade` | Grapheme clusters rise 0.5 em and turn 6 degrees into place as one overlapping wave. |
| `split_reveal` | A hairline draws from the center, then divides and rides both edges of an opening that starts 60 ms later. |
| `morph_num` | A tabular counter interpolates a callout stat from zero, a delta from its before value, or a stat odometer from its baseline. HTML digits roll in fixed tabular columns, so units never shift, and each figure dwells before it snaps to the next. The reading never passes the checked value. Units and the final display string come from the checked card. |
| `camera_dolly(scale, pan_x, pan_y)` | The stage moves to an absolute scale and offset about its center. Scale is 0.1 to 10. Signed pan values are pixels, optionally suffixed with `px`, up to 4096 in either direction. |
| `path_draw(duration)` | A normalized dash reveals stroked SVG paths or draws an underline on a card without one. An optional second argument supplies an SVG path in a 1080 by 1440 viewBox, e.g. `path_draw(0.4s, "M80 970 Q540 890 990 940")`. Use absolute M, L, Q, C and Z with one coordinate set per command. |

The first five primitives target the headline or title, including educational SVG titles. Text-only hooks, callouts and flags use a fitted poster layout for type and counter motions. A headline, counter or path may have one entrance and one exit. Camera moves can retarget a moving camera. Each new move takes the position and velocity of the previous move at the cue. A timed move absorbs that velocity over its own duration.

**Timing.** Choose one cue per motion. `enter` is the default at beat time zero. The existing beat property `enter cut` or `enter wipe` still controls the cut between cards. `at` is an offset within the beat. `exit` starts early enough for the duration and final stagger delay to finish on the last frame before the cut. Exiting type, counters and paths reverse their reveal. An exiting dolly moves toward its specified destination.

`on=word("spring")` matches the first whole word in the pulse's `say` line, ignoring case and surrounding punctuation. A renderer may supply pulse-relative alignment entries in `card["_word_timings"]`, such as `[{"word":"spring","start":0.42}]`. Without a matching alignment Pulse uses the zero-based word index divided by the word count, multiplied by measured speech duration. A preview without recorded speech uses the beat duration.

**Curves.** Each primitive has a default, so most motions need no `ease`. Presets are named for how they feel.

| Preset | Spring `(k, c, m)` | Overshoot | Settles | Bezier when `duration` is set | Default for |
| --- | --- | --- | --- | --- | --- |
| `editorial` | 324, 36, 1 | none | 0.41s | 0.17, 0.09, 0.13, 1.02 | `split_reveal` |
| `snappy` | 625, 50, 1 | none | 0.30s | 0.17, 0.09, 0.13, 1.02 | `char_cascade` |
| `weighty` | 720, 48, 1.5 | 3.5% | 0.32s | 0.21, 0.06, 0.12, 1.26 | `word_slam` |
| `whip` | 920, 39, 0.8 | 3.9% | 0.21s | 0.22, 0.04, 0.1, 1.26 | |
| `gentle` | 121, 22, 1 | none | 0.68s | 0.17, 0.09, 0.13, 1.02 | `track_expand` |
| `quint` | | none | 0.60s | 0.16, 1, 0.3, 1 | `mask_rise` |
| `glide` | | none | 0.90s | 0.45, 0, 0.2, 1 | `camera_dolly`, `path_draw` |
| `roll` | | none | 0.90s | 0.3, 0, 0.1, 1 | `morph_num` |

A preset with a spring runs on its physical clock. Adding `duration` swaps in the bezier fitted to that spring, stretched to the requested time. `linear`, `cubic`, `sine` and `expo` remain available and default to 0.5 seconds.

**Exits.** Without a `duration`, an exit takes 65% of the entrance time. Preset exits accelerate away on `cubic-bezier(0.3, 0, 0.8, 0.15)` and the preset only sets the pace. An exiting camera keeps its own curve because it is not leaving. An explicit `duration`, timed ease or `spring(...)` is used as written.

**Delay.** A path takes its duration in the call. `stagger(80ms)` and `stagger(80)` both average 80 milliseconds between adjacent words or letters. Gaps shrink by up to 20% either side of that average along the wave, and the first-to-last span is exact. `char_cascade` defaults to 23 ms, or less when the beat is short. The allowed range is 0 to 1000 ms, subject to the beat budget. The default origin is start. Center begins with the middle letter or pair and proceeds outward. End reverses the order.

`spring(k, c, m)` solves `m x'' + c x' + k (x - goal) = 0` in seconds. Each parameter must be finite and between 0.0001 and 1000000. The solver handles underdamped, critical and overdamped motion. A spring evolves on its physical clock until interrupted or cut, and comes to rest within 0.01% of its travel. Duration reserves scheduling time for exits and staggers. It does not rescale a spring. The checker reports invalid parameters, missing targets, unknown primitives, conflicting cues and invalid stagger ranges as `E0701`.

**Capture.** After `window.ready`, call `await window.seek(frame / 60)` in any order. The first frame on a motion card is time zero. The renderer evaluates position and velocity directly, sets existing template animations to the requested time, and waits for any moving media plate to decode.

Render the [showcase](examples/kinetic_type_showcase.pulse) with `bin/pulse render examples/kinetic_type_showcase.pulse -o .scratch/beat_kinetic_type_showcase.mp4`. Its `emit portrait` target selects 1080 by 1440 at 60 fps. Voice packs in `VOICE_ROTATION` accept native `@ 1.00x` narration. For legacy renders using the default voice, `PULSE_NATIVE_VOICE=kinetic-creator` selects that pack at native speed. `PULSE_VOICE_CACHE` sets the local speech cache directory.

### Welch 3D studio

Create a complete deck with `pulse new --template welch3d storage.pulse`. This opening uses the generated measurements.

```pulse
deck "Packed weights" : Explainer<3:4, 3s..8s> {
  theme "welch3d"
  welch_stage { camera_dolly(1.04, 12, 2) }
  use m = metrics("storage.metrics.json")
  emit portrait

  tensor_cube "Same weights," {
    subtitle "less memory"
    cube "Original" m.before cobalt
    cube "Packed" m.after emerald
    takeaway "Volume shows storage."
    for 4s
  }
}
```

The four kinds share a stage with a perspective camera, an obsidian floor grid, glass shaders and projected labels. A deck with any of these scenes defaults to `theme "welch3d"` and `3:4`. The studio uses a browser video target. Other video shapes fit the portrait composition inside the available space.

| Scene | Repeat this property | Count | What changes |
| --- | --- | --- | --- |
| `tensor_cube` | `cube "Packed" m.after emerald` | 2 | Edge length follows the cube root of the measurement. The callout divides the first value by the second. Use `ratio off` to hide it. |
| `exploded_stack` | `layer "Output" "Prediction" amber wave` | 2–6 | Layers separate on a damped spring. Light moves from the first layer to the last. |
| `pipeline_flow` | `stage "Pack" "Store codes" cobalt matrix` | 2–5 | Packets travel on curved rails in declaration order. |
| `bar_risers` | `bar "Baseline" round(m.error, 2) cobalt` | 2–4 | Heights rise from zero in proportion to the values. Labels show the target values, including explicit decimal places. |

Choose `ivory`, `cobalt`, `emerald`, `vermilion` or `amber`. Layer and stage faces optionally take `matrix`, `wave`, `bell`, `sliders` or `route`. For memory and display diagrams, use `banks` (8×8 addresses), `bits` (a sample byte), `quad` (its four two-bit shades), `swatches`, `atlas` (all 256 quad patterns) or `raster` (an abstract 160×144 image). For example, `layer "Output" "Prediction" color=amber face=wave` is the named form.

Give cubes and bars positive finite measurements from evidence. Use the same units or compatible scales. For example, JSON values `{"value":16,"unit":"GB"}` and `{"value":545,"unit":"KB"}` use powers of 1000. KiB, MiB and GiB use powers of 1024. Counts can use K and M, or a shared noun as in `M tokens` and `K tokens`. Pulse keeps the supplied units on the labels. Studio text preserves small fractions and groups thousands. Use `round` on a measurement or bind a rounded expression before interpolating it. It rejects a comparison if a linear dimension falls below 0.6% of the largest, so the smaller object remains visible without exaggerating its size.

Use one `welch_stage` per deck to set the default orbit. A scene can override it with `camera_dolly(zoom=1.03, yaw=-12, pitch=3)`. Zoom is a factor from 0.90 to 1.08. Yaw and pitch are angle changes in degrees within ±18 and ±6. The defaults are `(1.035, 12, 2)`. Pose, light, packet position and annotations are evaluated directly from local time. After `window.ready`, `window.seek(frame / 60)` accepts forward and backward seeks.

Each scene needs a quoted title and either `say` or `for` (1.2–8 seconds). The first scene requires a distinct `subtitle` and a cut. Its objects and type start fully visible, including expanded layers or full-height bars. A final 3D scene closes the deck with `takeaway`. Add `detail` for a second explanatory line. The usual evidence checks still apply.

#### Animated surfaces and camera moves

Each `layer` or `stage` accepts either a static `face` or a `subframe` call. The renderer uploads each animated surface at 1536×1024 to a WebGPU texture array. It stays on the slab as the camera moves. The studio needs native WebGPU in Chromium. If the browser lacks a usable hardware adapter, the page displays “WebGPU required” and capture stops.

```pulse
exploded_stack "Inside a lookup" {
  subtitle "A bank stores one section of data."
  layer "ROMC" "Bank reads" color=cobalt subframe=memory_banks(banks=64, rate=3)
  layer "GSUB" "Inspect a bank" amber code_trace(["Read command", "Match bank", "Draw diagram"])
  layer "COLR" "Paint a tile" emerald glyph_tiles(assemble, 27)
  focus_slab "ROMC"
  camera_orbit(yaw=38, pitch=5)
  takeaway "The diagram identifies the selected bank."
  for 5s
}
```

`focus_slab` selects one unique label. With no second argument, the camera moves from the full assembly to the selected surface, holds, and pulls back out. Use `arrive` to end close, `stay` to keep the camera close for a whole shot, or `depart` to start close and finish wide. A target can be any layer or pipeline stage, including a static face.

Set `camera_orbit(yaw, pitch)` in a scene or in `welch_stage`. Yaw is bounded to ±60° and optional pitch to ±10°. It replaces the dolly angles and keeps the zoom. Wide sweeps over 18° center on the studio view. Add `cutaway: true` to a `tensor_cube` to expose the layers inside both cubes. The default opens and closes over the shot. `slice_plane(0.5 - 0.5 * cos(u * 6.283))` sets an explicit cut and implies `cutaway: true`. Zero leaves the cube intact and one gives the deepest cut.

| Call | Surface and controls |
| --- | --- |
| `matrix_mul(size=4)` | Highlight a row and column and the corresponding dot product. Square size 2–12. |
| `tensor_slice(size=4)` | Step through signed eight-bit channel products for R, G, B and A. Same size bounds. |
| `memory_banks(banks=64, bank_bytes=16384)` | Select a bank, follow its read arc and count the offset in bytes. Supports 1–256 banks and 1–16,777,216 bytes per bank. |
| `glyph_tiles(mode=pack, tile=27)` | Follow the same byte (0–255) through `patch`, `pack`, `atlas`, `assemble`, `palette`, `scan` or `frame`. Default mode is `scan`. |
| `bitstream(header="SFNT")`, `hex_stream(header="COLR")` | Scroll synthetic bytes in binary or hex. Highlight the header (1–8 characters) and show the sum modulo 256. |
| `shader_graph(passes=["Input", "Filter", "Output"])` | Show a wave passing through 2–4 stages. Each pass name can have up to 16 characters. |
| `code_trace(lines=["Read", "Match", "Emit"])` | Highlight 2–7 lines in order. Each line can have up to 32 characters. Lines are display text. |
| `spark_telemetry(metric=wave)` | Animate an illustrative `wave`, `latency` histogram or `tokens` gauge. |
| `custom_canvas(grid=8, bars=[0.6, 0.5 + 0.4 * sin(t)], nodes=[(0,0.2), (u,0.8)])` | Draw an optional 2–32 division grid with 1–32 bars, 1–24 connected points, or both. Coordinates run from zero to one with the origin at bottom left. |

The table lists positional options in order. For instance, `subframe=glyph_tiles(mode=atlas, tile=27)` and the positional surface `glyph_tiles(atlas, 27)` are equivalent. Numeric parameters can refer to unitless evidence such as `banks=m.font.banks`. Surface examples use illustrative activity. Use measured evidence in labels for performance claims.

All calls also accept named `rate` (0.05–32, default 2) and `phase` (0–1, default 0). At the default rate, a stepper advances twice per second, a glyph sequence spans one shot, and custom expressions see elapsed seconds as `t`. Changing the rate scales those clocks, and phase adds an initial offset. The adjacent bus lanes use the sending and receiving clocks. By default `u` measures shot progress from zero to one.

Custom coordinates and slice planes accept numbers, bindings, `t`, `u`, arithmetic, and the functions `sin`, `cos`, `abs` and `fract`. Divide only by a nonzero constant. Pulse checks the expression tree before rendering and clamps the resulting coordinates to 0–1. Scripts cannot run arbitrary JavaScript. See the [full walkthrough](examples/welch3d_cartridgeboy_v2_subframes.pulse) for a four-shade patch packed in reading order into the byte `00 01 10 11`, selecting glyph 27.

#### Cinema optics, particle fields and shutter exposure

Add these calls to `welch_stage` for deck defaults or to any of the four Welch scene kinds for shot overrides. Options accept positional values in the order shown or named values. The calls affect the WebGPU scene. Titles, labels and annotations are composited afterward at the output time.

```pulse
welch_stage {
  cinema_post(
    motion_blur(0.7),
    dof(focus=rack_focus(from=24, to=20.5, start=0.1, end=0.85),
        aperture=0.3, anamorphic=1.4),
    bloom(threshold=0.52, intensity=0.78),
    halation(0.7),
    grain(0.016),
  )
  particle_field(count=150000, mode=data_flow, seed=305, size=0.01, intensity=0.6)
  sim_clock(geometry=0.12x, particles=2.5x)
}
```

| Call | Controls |
| --- | --- |
| `motion_blur(amount=0.5)` | A 0–2 exposure factor. It gathers along each surface's screen velocity, using eye depth and velocity to separate independently moving surfaces. |
| `dof(focus=20, aperture=0.45, anamorphic=1)` | Set focus distance in camera-space world units (0.1–1000) and aperture radius (0–2). Golden-angle taps gather according to the circle of confusion. Anamorphic stretch of 0.25–4 affects the horizontal bokeh. |
| `bloom(threshold=0.65, intensity=0.45)` | Threshold of 0–16 in linear light and strength of 0–4. Bright pixels spread through a pyramid of up to five mip levels. |
| `halation(amount=0.3)` | A 0–2 strength for the warm halo around highlights. It uses the bloom threshold even if the bloom intensity is zero. |
| `grain(amount=0.025)` | A 0–0.2 grain strength after the ACES filmic curve and sRGB transfer. The pixel coordinates and the local output frame seed the grain. |

Only the listed effects run. `cinema_post()` uses the filmic curve alone. Bare `motion_blur` and `halation` use their defaults. A shot-level `cinema_post` replaces the full inherited optics block. Use `cinema_post(off)` to use the ungraded scene. The `focus` argument also accepts the same closed arithmetic as slice planes, with `t` in presentation seconds and `u` in normalized presentation progress. Use `rack_focus(from, to, start=0, end=1)` for a smooth focus pull between two distances over the specified portion of the shot.

### Welch particle optics

The browser renderer supports this subset on `pipeline_flow` and `tensor_cube`.
Place the controls in `welch_stage` or override them inside an individual card.

```pulse
welch_stage {
  camera_dolly(zoom=1.08, yaw=-18, pitch=6)
  cinema_post(
    motion_blur(amount=0.5),
    dof(focus=rack_focus(from=2.79, to=3.21, start=0.1, end=0.9),
        aperture=0.26, anamorphic=1.15),
    bloom(threshold=0.48, intensity=0.9)
  )
}
```

```sh
bin/pulse build forecast.pulse --target stage --shutter-preset cinematic -o preview.html
bin/pulse render forecast.pulse --shutter-preset cinematic -o forecast.mp4
```

The standalone preview accepts decks composed entirely of these two card
types. It starts paused. Scrub or play in a WebGPU browser, or await
`window.seek(seconds)` after `window.ready`. The frame slider uses the same
60 fps timeline and viewport as the default film target.

- The camera starts three units from the particle origin. Focus distances
  refer to that starting camera. The focal plane follows the dolly. Use
  `dof(focus=3, aperture=0.2)` to hold the center, or use named rack endpoints
  and a normalized interval with `0 <= start < end <= 1` per shot.
- Each particle spreads light according to its projected depth. Bloom adds
  a bounded glow to bright emitters. This is an additive point renderer
  without opaque geometry, depth gathering or a full-frame bloom pyramid.
  Titles, labels and controls stay outside the optical pass.
- [Shutter presets](pulse/README.md#set-the-shutter) override authored blur.
  Without a CLI angle, a positive `motion_blur(amount=...)` requests four
  uniform samples over that fraction of a frame, capped at one frame.
  Without either, a single sample is used unless a sample count is requested,
  in which case the default angle is 180°. Welch accepts 1–32 samples.
- `cinema_post(off)` clears inherited effects. Unsupported effects such as
  halation and grain fail compilation on this path.

`particle_field` supports `chalk_wake`, `data_flow` and `dust_drift`. The field is evaluated from seed and simulation time in a WGSL compute pass and drawn as depth-tested billboard instances. The wake disperses and falls, data particles curl around three streams, and dust follows a rotating wind. A local density term attenuates the self-shadowed core and the sprites catch rim light. Count is an integer from 1 to 150,000 (default 24,000). Seed is an unsigned 32-bit integer (default 1). Size is a world-space radius from 0.001 to 0.15 (default 0.017), and intensity is 0–4 (default 0.8). The default mode is `dust_drift`. Use `particle_field(off)` to remove an inherited field.

`sim_clock(geometry, particles)` sets independently inherited clock multipliers from 0× to 32× and both default to 1×. Use a named argument to set just one multiplier. Write a multiplier as `0.12x` or `0.12`. Geometry and camera use the first clock, capped at the end of the shot. The second clock drives the particle field, the data rail packets and animated slab surfaces. Animated surfaces receive that clock's seconds and progress, which can advance beyond one at rates above 1×. `dust_clock(3x)` sets just the particle multiplier and takes precedence over `sim_clock(..., particles=...)` in the same scope. Lens focus uses presentation time regardless of either clock. Invalid options, bounds or directions produce checker diagnostics.

```sh
pulse render deck.pulse --shutter-samples 3 -o cinema.mp4
```

`--shutter-samples N` accepts 1–32 for a Welch browser video. The default of one evaluates at the output timestamp. Multiple samples divide a centered 180° shutter interval into equal parts and evaluate the camera and particle clocks at each midpoint, clamping at shot boundaries. Pulse averages the subframes in linear light before bloom, tone mapping and grain. There is no history buffer between output frames. On the same renderer and GPU, direct `window.seek(f / 60)` and sequential capture evaluate the same pixels.

The optical passes and subframe exposure take inspiration from [Relate Studio's Arrow Over Black Sand](https://github.com/arsrelate/arrow-over-black-sand). Pulse implements those techniques in native WebGPU and WGSL.

### Product demos

A product demo has two halves in one file. A `capture` block says how to drive a live page. `demo_stage` beats film what was recorded. [The Font Lab demo](examples/font_lab_demo.pulse) holds both.

```
pulse demo capture examples/font_lab_demo.pulse    # drive the page, write captures/<name>/
pulse demo inspect examples/captures/font-lab     # list recorded states and targets
pulse render examples/font_lab_demo.pulse -o out/font_lab_demo.mp4
```

No primitive takes a pixel position. A deck names a target, and its place comes from the box the browser reported at that step.

**Capture.** Run `bin/build` with the [configured SDK](pulse/README.md). The Blood capture client drives Chrome or Chromium directly. Set `PULSE_CHROME` to its executable if installed outside the standard locations.

```pulse
capture "site" {
  url "https://example.com"
  viewport desktop                 // desktop is 1440x900 @2x, mobile is 390x844 @3x, or (width, height)
  deviceScaleFactor 2
  js_enabled false
  select search "#q"

  goto                             // or goto("pricing"), relative to url
  click(search)
  type(search, "fonts", 60)        // text, milliseconds per key
  scroll(600)                      // to y, recorded at 60 fps
  snapshot("results")
}
```

The other steps are `wait(ms)`, `hover(target)` and `key("Enter")`. A targeted step also accepts a CSS selector in quotes. Optional settings include `device`, `deviceScaleFactor` (also `scale`) and `color_scheme`. Set `cmd` to an argument list or a quoted command and `url` to a loopback page to run a server during capture. The command runs from the deck or script directory. The same settings work in YAML and JSON, with `selectors` and `steps` mappings or a top-level `captures` list. Blocks that share a name become devices of one capture.

**End-to-end capture.** Run `pulse capture --from-e2e tour.e2e.yaml` or `pulse ship --from-e2e tour.e2e.yaml` with a narrated `tour.pulse` beside it. Both run the steps again and require the deck's demo stages to use the freshly recorded captures. An explicit deck path overrides the naming convention. The script owns the server working directory. The deck owns the `captures/` directory and output paths.

Use `expect_visible(target)` to wait for a control and `expect_value(target, "text")` to check a form field. A failed check stops the recording before it replaces existing evidence. Use `snapshot(name, target)` to frame that element on the proof card. The video keeps the full screenshot. Without a target, the card fits the entire viewport. With more than three demo beats, the card uses the first, middle and last.

Explicit `key("w")`, `key("Backspace")` and `key("Cmd+K")` steps show up in a short history of at most four keys. Use `type` for prose without key labels. The capture manifest stores explicit keys and pointer coordinates. Use sample data suitable for sharing in the recorded page.

Recording writes PNG states, a 60 fps MP4 plate for each device and a `selectors.json` manifest (`pulse.capture/1`). A click records the hover state and the result. Typing records every key. Each state holds the box `{x, y, w, h, visible}` of every selector present, the URL, the scroll position and the SHA-256 of its image. The browser disables WebGL and WebGL2. A WebGL request or a target that is missing, covered or outside the viewport stops the capture. Render and ship reuse verified plate and state files when the capture declaration matches. Use `pulse ship --refresh-capture` after changes to a live app.

**Proof cover.** Give the first `hook` a `request` string and three to five `proves` strings. Each numbered claim corresponds to one body beat. Pulse holds the cover for three seconds. Keep the optional `say` line within that limit or move it to the first demonstration. A final `callout` may close a deck with this cover. Ship derives the other voiced holds from the synthesized clips and writes the exact frame starts and lengths in its render manifest.

**Stage.** `demo_stage` is a beat. Its budget is 1.6 to 3.4 seconds and its title holds 5 words on one line.

```pulse
use site = capture("captures/site")

demo_stage(capture=site, frame=browser, tilt_x=9, tilt_y=-13) "Find *anything*" {
  zoom_focus(target="search", scale=2.2) on=word("find")
  cursor_path(to="search")
  click_ripple(at="search")
  play()
  spotlight_mask(target="search")
  callout_pin(target="search", label="Live search", side=bottom)
  say "Find anything by typing a word."
}
```

| Primitive | What it does |
| --- | --- |
| `demo_stage(capture, frame, tilt_x, tilt_y, shadow, device, state)` | Sets a recorded device on a stage. `frame` is `browser`, `macbook`, `iphone` or `frameless`. Tilt is up to 20 degrees and flattens as the camera closes in. `shadow` is `soft`, `deep` or `none`. |
| `zoom_focus(target, scale=1.8, curve=glide)` | Moves the camera to a target. Scale is 1 to 4 times the fitted device. The whole target stays inside the safe area, so a scale too large for it is held lower and reported. `target="page"` pulls back out. |
| `cursor_path(to, from, curve=snappy)` | Carries the pointer along an arc and ends just off the label's center. It always starts where the pointer is. `from` only confirms that position. |
| `click_ripple(at, style=ring)` | Clicks on arrival and moves the page to the recorded result. `press` also dips the control. A mobile page shows a fingertip and needs no cursor. |
| `play(to)` | Plays the next typing, key or scroll step, or everything up to a snapshot. Recorded hovers and clicks carry a spring-driven halo. |
| `spotlight_mask(target, dim=0.55, radius=12)` | Dims everything but the target and follows it through zooms and scrolls. |
| `callout_pin(target, label, side=bottom)` | Pins a label of up to 5 words with a leader. The words use the `mask_rise` curve. |
| `device_switch(from, to, state, curve=editorial)` | Narrows one device into another while the page reflows. The second opens on the snapshot of the same name unless `state` says otherwise. One switch per shot. |

**One shot.** Neighboring `demo_stage` beats with the same stage arguments and a cut between them are one continuous take. Camera, cursor and page carry on across the cut, so a new beat is a new line of narration and not a new scene. Spotlights and pins leave with their beat.

**Timing.** Each action takes `at=0.4s`, `on=word("find")` or neither, plus an optional `duration=`. Without a cue, actions follow each other: a click lands 0.1 seconds after the cursor, `play` follows the click, and a spotlight or pin waits until the camera has mostly landed. The renderer resolves the shot again against the recorded voice. Clicks and keys add quiet sound cues.

The checker walks every shot at every size the deck emits.

| Code | Rule |
| --- | --- |
| `E0801` | A declaration is malformed or impossible: a bad argument, a click before the cursor arrives, a page that would run backwards, typing that cannot fit |
| `E0802` | The capture is missing, or an image changed since it was recorded |
| `E0803` | The target, snapshot or device was not recorded, or is not on screen at that moment |
| `E0804` | Zoom scale is outside 1 to 4 |
| `E0805` | A callout has no room on that side, or overlaps another |
| `W0805` | A callout is up for under a second |
| `W0806` | A zoom is held below its requested scale |
| `W0807` | A ripple has no recorded click, or a click skips recorded frames |
| `W0808` | A zoom enlarges the recording past its pixels. Raise `scale` in the capture |

`essay` and `sheet` print the page as each beat leaves it, with the pinned target boxed.

### Educational SVG cards

[The showcase deck](examples/templates_20_showcase.pulse) runs all twenty forms. Each takes a quoted title of up to six words and 36 characters, plus `say` or `for` with a 2.0 to 3.4 second budget. The same source drives square, portrait, landscape, essay and print output.

| Kind | Fields | Repeated row arguments |
| --- | --- | --- |
| `active_evidence` | source, active | 2 to 5 excerpt lines |
| `doc_redaction` | source, active | 3 to 5 lines (reveal is visual only) |
| `equation_morph` | active | 2 to 4 symbol and meaning pairs |
| `split_before_after` | before, after | None |
| `timeline_scrubber` | active | 3 to 5 date and event pairs |
| `mechanism_explode` | active | 3 to 5 component names, top first |
| `step_pipeline` | active | 3 to 5 stage names |
| `myth_vs_reality` | myth, reality | None |
| `quote_evidence` | quote, speaker, date, source | None |
| `stat_odometer` | baseline, stat, goal | None |
| `code_spotlight` | active, note | 2 to 6 code lines |
| `decision_tree` | yes, no, chosen | None |
| `funnel_flow` | None | 3 to 5 label and value pairs |
| `spectrum_gauge` | left, right | 1 to 3 label and percentage pairs |
| `layer_stack` | active | 3 to 5 layer names, top first |
| `node_network` | active | 4 to 6 node names and target index |
| `versus_matrix` | cols (2 or 3 names) | 3 capability labels and marks |
| `map_callout` | origin, destination, distance, bearing | None |
| `citation_strip` | source | 2 to 4 label and metric pairs |
| `takeaway_stamp` | verdict | 3 proof lines (closes the deck) |

### Dual-host VoxCPM2-8bit dialogue

Any beat may set `speaker "british-editorial"` (or any voice/alias in the 7-voice VoxCPM2-8bit `VOICE_ROTATION`: `studio-narrator`, `british-editorial`, `science-female`, `cinematic-trailer`, `founder-engineer`, `warm-female-host`, `kinetic-creator`). Dialogue mode loads `mlx-community/VoxCPM2-8bit` once, trims the edges of each take and places turns sequentially on a single narration track mastered to −14 LUFS. See the [export contract](README.md#hand-off-a-film) for plate and word timing.

---

## 3. The type system

Three families. Each one turns a prose rule into a check.

### 3.1 Budget types (refinements)

| Type | Meaning | Code |
|---|---|---|
| `Text<Words <= n>` | On-card text is a label. Caps per field: hook 6, headline 5, callout 8, flag 10, and so on | `E0201` |
| `Text<Chars <= 30>` | A code line fits the card | `E0201` |
| `Pulse<Sec in lo..hi>` | Each kind has a time budget. The voice line is clocked statically. Documentary cards extend to fit measured narration plus a pause | `E0202` |
| `WPM<220..310>` | Speech rate implied by `voice ... @ tempo`. Documentary decks default to Studio Narrator at native speed | `E0203` |
| `Explainer<Sec in lo..hi>` | Whole-deck budget from the header. Checked before the render, then again once the speech is locked | `E0204` |
| `Aspect<1:1 \| 9:16 \| 16:9>` | | `E0205` |
| `List<lo..hi>` | Rank takes 3 to 4 bars, stamp 3 to 5 items | `E0206` |

Interpolated values count toward word caps after expansion. The lexer rejects an em dash and the banned cyan anywhere in the file, comments included (`E0001`).

Two clocks, kept apart on purpose. `Pulse<Sec>` uses the renderer's own conservative pace (255 wpm at 1.75x), so Pulse never accepts a deck the renderer would reject. `WPM` uses the measured rate from real receipts (289 wpm at 1.65x, 316 at 1.75x). Retired voices retain text-only timing estimates for archived decks and cannot render. After a render the video handler compares the measured wpm with the range and warns if it drifted.

The renderer's pace reads slow, so a whole deck can finish shorter than planned. For the macOS `say` voice, `pulse check` prints an expected `runtime=lo..hi` and holds a declared deck budget to it. A budget that misses the middle of the range is an error, and one that only cuts across an edge is warning `W0204`. The rate is fitted to 115 measured Samantha lines. Predicting each brief from the others, the ±5% range covered 19 of 20 finished videos. Other voices have no whole-deck fit yet, so they keep the planning clock. For every voice, a declared budget is checked again on the locked speech and a miss fails the build with `E0204`. The native renderer does this before it captures a frame. An external renderer reports its timing only after encoding. A deck with no declared budget is not held to one at render time, except by `pulse ship`, which has always applied the default 6s to 32s.

### 3.2 Provenance types

Every number has one of three provenances:

```
Number<Literal>      a constant typed into the source
Number<Verified>     read from metrics("file.json") at compile time
Claim<Unverified>    wrapped in claim(...)
```

Join rule for arithmetic: `Unverified` wins, then `Verified`, then `Literal`. So `m.css.before - m.css.after` is `Verified`, and anything computed from a claim is a claim. Units ride along: `KB - ms` is `E0305`.

Media has one type, `Evidence<Image | Video>`, and one constructor, `file("path")`, which must resolve to a real file at compile time. The file is hashed with SHA-256.

**Evidence slots** (`proof` media, `split` sides, `delta` before and after, `rank` bar values, `callout` and `proof` stat, and any `{interpolation}`) accept only:

1. `Evidence<Verified>` or `Number<Verified>`, or
2. a `Claim<Unverified>` that is discharged by a `flag` with `caveat name`.

In ordinary card text and narration, format names such as `3:4`, `4:5`, `2D` and `3D` need no evidence. In `"3D rendering is 37% faster"`, the percentage still needs a source. Map fields with strict digit checks retain their evidence requirements.

Everything else is a type error:

| Mistake | Code |
|---|---|
| Bare literal in an evidence slot: `delta 29.3 -> 25.5` | `E0301` |
| Digits typed into card text: `callout "30x faster"` | `E0308` |
| A number in speech, or a multiple or percentage in a flag's text, label or choices, that the deck never shows | `E0308` |
| Claim with no caveat | `E0301` |
| A path string where evidence is required: `proof "shot.png"` | `E0301` |
| Evidence file missing, or not an image or clip | `E0302` |
| Metric path missing, or not a number | `E0303` |
| Evidence bytes changed since the pin | `E0304` |
| Caveat twice, or caveat of a non-claim | `E0307` |
| Evidence declared and never shown | `W0306` |

Claims are **linear**: one `let x = claim(...)`, any number of uses, exactly one discharge. A beat that shows a caveated claim does not count as evidence.

**You can only say a number you show.** Every digit in `say` must match a number the deck binds, or the gap, ratio or percentage change between two numbers on one card. Written-out multiples and percentages count too, such as "thirty times faster", "tenfold" and "ninety nine percent". A multiple or percentage must also be shown as one: a card reading "300 frames" does not back "300x faster" or "300 percent". The unit can be in the metric, beside the number (`{m.speedup}x`) or the next words on the card ("times faster"). Speech may cut a number short or round it, so 2.34 can be "2.3 times". It may drop a minus sign, as in "down 13.6%". If the only match is a claim, that claim needs its caveat. When a typed number already sits in a declared metrics file, the error gives the exact `{path}` to paste.

The check covers the number, not the sentence around it. "Playwright was 2.34x faster" passes when WebGPU was the faster one, and "up 13.6%" passes for a fall. Writing `{m.frames}x` yourself, on a card or in speech, passes too, since you bound the number. "Twice", "half" and plain counts such as "twelve tests" are not checked.

### 3.3 Narrative types (typestate)

The deck is a value that moves through three states and must end in the last one:

```
Deck<Open>  --hook-->  Deck<Body>  --stamp | takeaway_stamp | flag with chosen-->  Deck<Closed>
```

| Rule | Code |
|---|---|
| The first beat is a `hook`, the cold open, at `t = 0.0s` | `E0401` |
| At least one third of beats show verified evidence. Flags are left out of the count, and a lone number that already had its own card adds nothing | `E0402` |
| The deck ends in a resolution: `stamp`, `takeaway_stamp` or a decided `flag` | `E0403` |
| No second cold open, no beat after the resolution | `E0404` |

---

## 4. Effects and handlers

The prelude is written in Pulse and parsed by the same parser (`pulse_deck/prelude.pulse`):

```pulse
effect Voice   { speak(text: Spoken) -> Duration }
effect Camera  { cut()  wipe()  loupe(origin: Point, at: Point, zoom: Number, size: Number)
                 pan(to: Point, side: Side)  box(rect: Rect, label: Text) }
effect Render  { target(aspect: Aspect) -> Aspect   show(card: Card) }
effect Publish { drop(card_id: Text) }
```

A checked deck lowers to a flat effect program. `pulse trace file.pulse` prints it:

```
  0.0s  Render.target(aspect='1:1')
  0.0s  Camera.cut()
  0.0s  Render.show(card=<card>)
  0.0s  Voice.speak(text='This deck passed the typechecker.')
  1.4s  Camera.cut()
  ...
```

The card passed to `show` holds content only. Camera moves and speech are separate operations, which is what lets a handler reinterpret them:

| Handler | `Voice.speak` | `Camera.loupe` | `Camera.wipe` | Output |
|---|---|---|---|---|
| `square` | Kokoro voice line, sets card length | animated loupe | wipe transition | 1080x1080 MP4 |
| `reel` | same | same | same | 1080x1920 MP4 |
| `wide` | same | same | same | 1920x1080 MP4 |
| `essay` | a paragraph of prose | a lens you steer with the pointer | a chapter rule | static interactive HTML |
| `sheet` | a caption | a boxed detail region | nothing | contact-sheet PDF |
| `dry` | resumes with an estimated duration | no-op | no-op | effect trace |

Rules, all enforced:
- Each operation call is checked against the prelude signature when it is built.
- A handler that claims an effect must implement every operation of it, or registration fails.
- `emit target` with an effect the target does not handle is `E0501`. Running such a handler raises before any output.
- A deck that fails the typechecker never reaches a handler.

**Multiple dispatch.** Card drawing is one multimethod keyed on (beat kind, handler class), most specific handler first. `essay` and `sheet` share ten of twelve methods; `(proof, Sheet)` overrides `(proof, Page)` because print has no hover.

**Content addressing.** Each beat id is a hash of its kind, its operations and the SHA-256 of its evidence, with paths left out. Moving a file keeps the id. Changing one pixel changes it. `out/*.manifest.json` records the ids, evidence hashes, discharged claims and the render receipt.

---

## 5. Diagnostics

Every error has a code, a line and column, a caret under the offending text, the expected type, and a fix.

```
error[E0301]: unverified claim `speedup` used as stat with no caveat
  --> bad_claim.pulse:19:45
   |
19 | ... eels *faster*" { stat speedup; say "Writing decks feels about three times faster." }
   |                           ^^^^^^^ Claim<Unverified>, expected Number<Verified>
   = help: measure it and read it from metrics(...), or add `flag "..." { caveat speedup }`
```

A failed `use` poisons its name so one missing file produces one error, not one per use.

Unknown beat kinds, fields, motion primitives, options and easings suggest a legal spelling using contextual aliases and Levenshtein distance. For example, `motion: word_slam ease=snppy` underlines `snppy` and asks “Did you mean `snappy`?” The author chooses whether to apply the fix.

### Local authoring feedback

`pulse check`, `build`, `render` and `eval` append local JSONL observations to `~/.pulse/evals/traces.jsonl`. Set `PULSE_EVAL_LOG` to a custom path or `off`. Run `pulse eval report` to inspect first attempts, retries, failing rules, warnings and primitive coverage. Record owner feedback with `pulse eval score --video clip.mp4 --scores 4/5/5/4/5 --pulse story.pulse`. Score in the order Hook / Type&Motion / Voice / Pacing / Visuals. Each axis ranges from 1 to 5. Run `pulse eval meta` to compare the scores with successful source revisions and inspect which errors preceded retries.

See [the evidence and measurement rules](docs/AGENT_USABILITY_EVAL.md) for sample limits, rubric metadata, opt-out behavior and a reproducible benchmark.

---

## 6. The prototype

```
cli/src/          command router and review ledger
deck/src/         deck parsing, checking, essays and sheets
pulse/src/        film compiler and Bloodshot scene
update/src/       checked project updates and animated diagrams
gpu/src/          shader compilation and WebGPU commands
capture/src/      browser capture
tests/            Blood end-to-end scenarios and CLI recorder
```

See the [test guide](tests/README.md) for the compiler, browser and media prerequisites.

```
bin/pulse check  examples/pulse_ships.pulse
bin/pulse trace  examples/minimal.pulse
bin/pulse build  examples/pulse_ships.pulse --target square -o out/ships.mp4
bin/pulse build  examples/pulse_ships.pulse --target essay
bin/pulse targets
tests/run
```

### Verified results, Dec 24

| Check | Result |
|---|---|
| Test suite | 77 passed |
| Bad programs rejected by tests | 36 (budget and syntax 17, provenance 11, narrative 6, effects 2) |
| `pulse_ships.pulse` to square | `ok=1`, 1080x1080 at 60, 16.7 s, 10 cards, Kokoro `af_heart`, -14.0 LUFS, 301 wpm, decode 0, black 0 |
| Same file to reel | `ok=1`, 1080x1920 at 60, 16.7 s |
| Same file to essay | one self-contained HTML file |
| Same file to sheet | PDF printed by Chrome |
| `bad_claim.pulse` | rejected with exactly `E0302`, `E0201`, `E0301` at lines 8, 14, 19 |
| Lowered JSON | accepted by `fast-explainer validate` |
| Budget table | the original suite compared it with `render_deck.TEMPLATES` |

---

## 7. What is real and what is not

Following Blood's example, a status table instead of a pitch.

| Feature | Status | Detail |
|---|---|---|
| Parser, line and column diagnostics | Working | Only the first syntax error is reported |
| Budget types | Working | All seven |
| Provenance types | Working | Three-point lattice, units, pins, linear claims |
| Narrative typestate | Working | Fixed shape. The share is 1/3 and not yet configurable |
| Effects | Partial | Declared in the prelude and checked. One-shot effects only. |
| Multiple dispatch | Partial | Used for card drawing in the page handlers only |
| Content addressing | Partial | Ids and manifest exist. Nothing caches on them yet; the renderer's own voice cache is keyed by text |
| Compute language | Small | Arithmetic, units, `round`, interpolation. No functions, loops or conditionals |
| `Publish.drop` | Recorded only | Handlers write the drop target to the manifest. Nothing is sent |
| Numerals inside strings | Working | Card text must bind them. Speech must match a number the deck shows. The meaning of the sentence is not checked |
| Runtime prediction | One voice | Fitted for macOS `say`. Other voices are checked against the finished video |
| Camera coordinates | Leaky | Loupe points are fractions of the framed media, and framing differs by aspect, so a loupe tuned for 1:1 lands elsewhere at 9:16 |
| Clip crops | Stills only | `crop` on a video proof is not lowered correctly |
| "Verified" | Means bound, not true | The checker proves a number came from a file that exists. It cannot prove the file is honest |

That last row is the important limit. Pulse makes fabrication a deliberate act (you would have to forge a metrics file) instead of an accident (typing a number that felt right). It does not make it impossible.

---

## 8. Where this goes

In rough order of value:

1. **Evidence with a recipe.** `use m = metrics("m.json") from run("tests/run")` so the compiler can re-derive the number and `Verified` starts to mean reproduced. This is the Unison idea taken seriously.
2. **Media-relative camera.** Loupe and box in media coordinates, with each handler reprojecting, so one source really is aspect-proof.
3. **Handlers in Pulse.** `handler Essay for Voice, Camera { speak(text) { emit paragraph(text); resume(0s) } }`. This needs functions and resumable continuations, and it is the step that makes Pulse a language and not a checked config format.
4. **Motifs.** `motif before_after(a: Evidence, b: Evidence) -> Pulse*` for reusable two or three beat patterns, typed by the narrative states they consume and produce.
5. **A real fframes or Raea backend.** The effect boundary is already the right seam. A handler that emits a Rust `Video` impl would test whether it holds.
6. **Agent loop.** Use the local attempt ledger to compare changes in recovery over time. A controlled study would still be needed to attribute a change to the checker.

## 9. Open questions for you

- **Name.** I used Pulse because the unit of the language is the beat and every budget is about time. Prism and Scribe are free if you prefer.
- **How strict should `E0402` be?** One third is the skill's rule. Metric-backed callouts count toward it today, which the skill's wording ("proof or split with real media") does not strictly allow.
- **Is the essay a first-class target or a demo?** If first-class, prose needs its own budget types, since `say` lines tuned for 2.5x speech read as terse on a page.

## Sources

- fframes: https://github.com/dmtrKovalenko/fframes
- HyperFrames: https://github.com/heygen-com/hyperframes and https://www.heygen.com/docs/hyperframes-overview
- Blood: https://github.com/jkindrix/blood
- Bookmarks cited in 1.1, from the local snapshot
