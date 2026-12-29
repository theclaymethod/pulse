# Pulse as a language for directing an explanation

**Pulse v1 implements `insert` and `drive`.** Start with the [complete elevator film](films/intercut/ride.pulse). It combines an editable Bloodshot project, an independent movie with sound, a Blood sequence and a reusable chart. The [directing guide](SCENES.md) covers the available commands and limits. The [language reference](SPEC.md) defines the syntax.

Compare the [single-chart version](films/lift/distance.pulse) with the intercut film, or read [The wheel that draws a straight line](films/orbits/straight.pulse) for a longer lesson. The [design review](ARENA-TOOLCHAIN.md) explains why the two directions are separate.

## A design sketch for a clutch lesson

The clutch assets, data binding and `workshop` style below are illustrative. The viewer sees one plate spin up while the other sits still. Let them make a bet before they hear the real machine. Then slow the action down until they can see what they missed.

```text
film "When do these two plates turn together?"
  audience "Someone who has ridden in a car but never seen a clutch."
  goal "Tell first contact from the end of slipping."
  style "workshop"

cast
  clutch = scene("clutch.json", start = rest)
  test = clip("bench.mov")
  rates = blood("speeds.blood", data = "run.csv")
  hand = clip("lever.mov")

turn setup
  look at clutch
  say "One plate [spins up](spin). The other is still."
  drive clutch to open during spin

turn bet
  ask "Do they spin together the instant they touch?"
  think 1.4s

insert test as experiment audio source reveals bet

turn contact
  say "Watch it in slow motion. The plates [come together](press)."
  drive clutch to touching during press

turn slip
  say "They're touching, but [one still slips](sliding)."
  drive clutch to slipping during sliding

turn measure
  cut to rates
  say "Each line is one shaft's speed. [See the gap?](gap)"
  draw rates.curves during gap

turn lock
  return to setup
  say "Only when their speeds match do they [lock.](hit)"
  drive clutch to locked before hit over 400ms

turn transfer
  say "If I [pull them apart](release), must the shafts still turn together?"
  insert hand during release

turn answer
  say "No. Each shaft is [free to change speed on its own.](free)"
  drive clutch to separated during free
```

## The two operations

A **shot** is a view of one or more named subjects. A **turn** is a sentence or question with directions tied to it. An **insert** borrows the screen. A **drive** changes the state of an existing subject. These choices separate what the viewer sees, what the speaker says and how far an animation has progressed.

| Direction | What the editor means | Duration and sound | State on return |
|---|---|---|---|
| `insert test as experiment audio source` | Cut away for one complete scene | Its native duration extends the film. Keep its mix. | Restore the previous camera and held subject states. |
| `insert hand during release` | Cover these words with footage | The line continues. Use the selected source at 1×, mute it and trim the tail. | Remove the cover on the first frame after the cue. |
| `drive clutch to touching during press` | Play the movement already authored from here to contact | Stretch this interval to the spoken phrase. The narrator owns the mix. | Hold the destination until the next direction. |
| `drive clutch to locked before hit over 400ms` | Land on the word | Back-time twelve frames at 30 fps from the word's onset. | The first sample of “lock” shows the locked state. |
| `return to setup` | Recover the original framing | This is a camera instruction. | The same clutch is still slipping. Its pose is independent of the framing. |

An insert creates a temporary playback instance, even if its source appears elsewhere in the cast. Play a Bloodshot project end to end with `insert clutch as replay`. The clutch in the ongoing explanation stays put. Use `insert hand from 2s during release` to pick a different in-point. A two-second clip covering 0.8 seconds contributes its first 0.8 seconds. A clip too short for those words is a diagnostic. No automatic looping, speed change or second voice.

A standalone insert plays the whole source once at its native rate. Make sound explicit with `audio source`, otherwise it is silent. A requested mix must exist. An external render can include dialogue, and a live Bloodshot child needs a separately linked mix on the parent. Bloodshot excludes child audio from a nested composition. For an inline insert, Pulse keeps the line's audio and captions, and rejects an overlapping source voice. A cutaway cannot hide a required demonstration or silently cut a move in half.

### What counts as a keyframe

Name the moments a writer will direct. A marker says *when* to sample an authored animation. An artist can place it directly on a keyframe or anywhere between keys. A pose says *which values* its controls should reach. Both have a name scoped to their instance. Only the shot author needs to know how they are stored.

| Created in | What the shot offers | What Pulse does |
|---|---|---|
| Bloodshot project | Named markers on an existing timeline | Sample the original passage, including its intermediate keys, camera and easing. |
| Blood scene | Named marks such as `Seq.pulse`, declared by its public interface | Link trusted code and sample the scene in local time. Verify the marks against the declaration when linking. |
| Blood painter or Pulse component | Poses, exposed channels and anchors | Interpolate just the declared control bundle. Leave unrelated controls alone. |
| Video from anywhere | A playable time range and optional sound | Play intact. Named passage playback requires a pinned cue sheet. Encoded images expose no editable objects. |

One possible spelling for a library pose is `pose wheel.half = (angle = 180deg)`, followed by `drive wheel to half during roll`. To move only the plates while a camera runs independently, the library must expose a separate `clutch.plates` control. Driving a whole scene moves every track on its local clock. Reject overlapping writes to the same property, including a whole-scene drive that would also own it. A still or a painter without an authored timeline needs a duration or a turn to be shown. A movie without keys cannot accept `drive movie to locked`.

### Grammar for the new directions

```text
item        ::= turn | "insert" source "as" id ["audio" "source"] ["reveals" id]
direction   ::= "insert" source ["from" duration] "during" cue
              | "drive" target ["from" key] "to" key timing
timing      ::= "during" cue
              | ("before" | "at" | "after") cue "over" duration
              | "over" duration
```

The fragment omits existing alternatives. In the example, `think 1.4s` opens a prediction. The named insert closes it with `reveals bet`. Use `think 1.4s until car.frame` to protect a specific channel until a later move. A reveal must start after the pause. A reviewer can still flag a hint in an earlier image.

Sources and targets are cast names or exported members. A written `from` on a drive is an assertion about the current key. It cannot teleport the subject. The compiler rejects a missing or ambiguous starting state. `at` starts at the first spoken frame, `after` starts at the exclusive end, and `before` finishes at the first spoken frame. An unanchored duration starts at the turn boundary. Reject a negative start, an unheard anchor at final conform, a zero-length interval, or a reveal outside its question's contract.

## What the library should make easy

Start with the change in what the viewer can explain. A sentence, a shot and a move do not have to be the same length. One camera setup can span six turns. One turn can show three things. An agent should usually choose the evidence and decide when to reveal it. It should rarely have to choose a pixel coordinate.

| The filmmaker wants to… | The library should make easy | What remains under the author's control |
|---|---|---|
| Make a viewer commit to an answer | Ask, leave thinking time, show the test, resolve the question | The misconception and the evidence that defeats it |
| Develop a mathematical intuition | Preserve object identity through construction, substitution, zoom and a return | Which quantity varies and what stays fixed |
| Open a mechanism | Isolate a part, cut away the housing, track one contact, return to the assembly | The model, camera path and the revealing angle |
| Make a fast coding explainer | Couple a source range, a real execution and a phrase. Highlight the changed expression. | Which lines and recording actually demonstrate the claim |
| Compare two experiments | Match scale, camera and time across two panels. Lock every control except the intervention. | The variable that could explain the result |
| Explain a system at two scales | Maintain the same IDs across map, route, table and chart. Move from overview to bottleneck and back. | Which data and which comparison earn the conclusion |

A library pack should ship **drawings with parts an agent can direct**. A hand-drawn arrow might wobble as it writes on, change weight near contact and land its tip on a moving tooth. An engineering leader might track the identical anchor with a crisp line and a dimension. Both satisfy the same target and timing contract. Replacing them rechecks text fit, contrast, tracked endpoints and collisions. The distinctive typography, stroke, camera staging, pace and transitions belong to the pack. A legacy rendered card advertises its whole-layer controls. It gains editable parts only when someone supplies them.

Expose a short ladder. Use a whole teaching template first. Open it and rearrange its named parts when the sequence matters. Supply a Blood implementation for a new object, a BloodGrip camera move, or a complete Bloodshot shot when the available parts run out. The Pulse script still says what the viewer should see and hear. Promote a drawing to the library when its controls work on a second, unrelated subject.

## The toolchain behind the script

**Author in Pulse. Extend in Blood. Compose and finish in Bloodshot.** A teaching template expands to ordinary Pulse turns and directions. A declaration such as `@motion` advertises what a native Blood drawing can do. The renderer owns the drawing, interpolation inside authored shots, lighting and compositing. Arbitrary macro execution would obscure what an agent can inspect before trusting or running code.

| Owner | What it can change | What the compiler consumes |
|---|---|---|
| Pulse source | Facts, evidence, narration, teaching order, camera intent, insertions, cue relationships | A typed lesson, with stable IDs from chapters down to individual actions |
| Native Blood or toolkit library | Drawings, layout policies, rigs, camera moves, style defaults | A versioned interface listing units, ranges, writable parts, poses, anchors, bounds and supported styles |
| Bloodshot artist | Source composition, layers, curves, keys and local camera | A pinned source, local rate, duration, markers, audio availability and editable dependencies |
| Take recorder | One voiced line or a replacement take | Voice, text, speed, aligned words, heard flags and duration |

A file identifies a source. A cast name identifies one instance. Cast the same project twice and each instance has its own playhead. Discover available markers from the pinned project revision so writers never need to copy a key list. A content pin detects changed inputs. Executing native code requires separate trust.

**Before recording**, expand typed templates with errors mapped to their call sites. Resolve source references and units. Read declarative interfaces without running user code. Check cue names, data bindings, conflicting writers and reveal links. Compile a rough cut with estimated timings. An optional tool can suggest a rewrite or supply an asset with a declared type, provenance and content digest. Store its accepted output as an input. Keep remote calls out of compilation and playback.

**After recording**, fit the cue graph to measured words. Build one score for preview and delivery. Preserve both the symbolic link and resolved span so an agent can ask, “Why does this move start here?” Every placement names a source, an instance, the visible film interval, the local range to sample, its sound policy and the authoring line. Re-check overlaps, source bounds, geometry, protected pauses and captions. Compile trusted Blood modules separately. Compilation verifies declared contracts. It cannot infer what an arbitrary painter depicts.

**On revision**, replace dependent outputs only. Changing speech reuses the drawing, re-aligns the affected take and shifts downstream placements. Changing a style recomputes layout and rendered frames but keeps the voice. Changing a source table invalidates every dependent derived number, spoken line, plotted mark and claim. Keep object identity across chapters. Carry the state required at each chapter boundary so scrubbing or revising one chapter does not depend on playing all earlier chapters. Rename or delete a referenced source key and compilation stops at the direction that used it.

**In the edit**, keep source projects separate from generated placements. Emit a Bloodshot parent that refers to editable children and a source-linked package for the native layers. Preserve independent hand-authored layers. If the artist and the script both change a generated interval, report the conflict and let the artist keep the change as a named source or restore the generated placement. Never silently overwrite the edit. A project can also originate in Bloodshot. Expose only the markers and controls the writer needs, then use it in the cast.

For a director-owned parent, propose a patch against the recorded revision, scoped to Pulse-managed clip IDs. Show both versions of a conflicting edit. Keep the original project available throughout. Put chapters on the parent timeline to reserve Bloodshot’s single nesting level for live scenes. A player that lacks the required live placement capability must reject the score before playback. Existing films should retain their `pulse.plan/1` and `pulse.score/1` behavior.

Key each recorded take by text, pronunciation, direction, voice, model version and rate. Include open questions, framing and held values in each chapter’s entry and exit state. A preview of a changed cut needs enough footage on either side to show the full transition.

### The precise timing rule

Measure in integer presentation frames and keep speed as a rational. At matching rates, a drive covering film frames `[a,b)` and local interval `i → j` runs at `(j-i)/(b-a)`. Start at `i`. At frame `b` show exactly `j` and hold until the next direction. The child supplies the easing. At 30 fps, a marker 36 frames ahead over a 24-frame phrase runs at 1.5×. A 36-frame retake plays at 1× and reaches the identical key twelve frames later. Splitting at every named stop allows several words to direct one scene.

Use matching whole frame rates, forward passages from 1/16× to 16× and zero for holds. The installed Bloodshot compositor supports one level of child compositions. It reserves up to four child canvases **across the film**, with a combined pixel budget of 3840 × 2160. Distinct projects can exhaust the budget even if their shots never overlap. To go deeper, explicitly render an intermediate and keep the editable source. A standalone Pulse score and a Bloodshot project document are different formats.


## How an agent works

1. **Discover.** Start with the viewer’s question and the one thing they should be able to do after watching. Search the catalog by the editing operation, such as “compare at equal scale” or “track a part”. See a rendered example, required data, type signature, default motion, style variants and supported overrides together.
2. **Draft and inspect.** Write the shortest script that can make the case. Inspect the expanded turns, the shots and each proposed claim. A table cell with units and a source revision can supply the narrator’s number, line label and evidence check. A line citation establishes provenance. It cannot establish truth.
3. **Rehearse.** Generate or record the voice, align words, preview the changed passage with sound and its surrounding cuts, then watch the whole film. Reuse the same script for a fast internal draft and a public master. For internal explainers, default to fast narration at 1.5×. For public masters, use full Gemini 3.8 Flash TTS or the approved recording, require measured takes and check source rights and delivery media. Every change of voice gets a fresh alignment.
4. **Repair.** Errors should offer local actions. A missing key lists the available names. A timing conflict identifies both writers, the two source lines and the first frame they overlap. An insert covering a required demonstration identifies the cue and offers a later cut. A style that lacks an anchor names the incompatible part.
5. **Review and deliver.** An optional Gemini Decision pass sees the ordered script, then the complete film with sound. Version its review patterns independently of language releases. A perceived spoiler is a warning with the line and best supported frame or interval. Valid footage can still render. Export a checked master, captions, citations and an editable source package. Publishing is a separate action.

### Who can revise what

The director can write `drive clutch to locked before hit over 400ms` without knowing the rig. A library author can replace the whole rig while preserving the named keys. An editor can replace the test film without changing the drive. Anyone should be able to ask why the clutch is locked at frame 174 and follow that decision back to the word, source line and source key.

### What you can verify

The [elevator walkthrough](films/intercut/README.md) shows how to change one take or edit the child’s acceleration. Inspect the landing with `./pulse/pulse why pulse/films/intercut/ride.pulse f174`. The measured word, the source line and the child’s held frame appear together. In the [one-word retake](SCENES.md#try-a-one-word-retake), compare how long the title takes to reach the same local frame.

For more examples, compare [a real recording](films/studio/scrub.pulse), [a painter with named poses](films/halfway/trails.pulse) and [two built-in subjects](films/rolling/path.pulse). The [compiler architecture](ARCHITECTURE.md) describes how the tools check source samples. The [motion header](MOTION.md) exposes individual parts. The [graphics library](GRAPHICS.md) also supports whole-layer animation.

Then compare complete cuts in a blind, order-balanced review. Use independent subagents to screen for confusing sequences and preference. With intended viewers, test whether they can explain a new case after one viewing. Compare time saved at similar understanding, and preference separately. Track how often the writing agent had to drop into custom code or repair timing by hand.
