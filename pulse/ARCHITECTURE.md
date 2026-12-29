# Pulse v1, Blood and Bloodshot

For agents, the first decision is what the viewer should understand and what would demonstrate it. Use a .pulse script to express that decision. Treat the score as the contract between authoring tools and playback. Resolve quantities, cues and controls before drawing a frame. Adding a new lesson should usually mean composing templates and supplying data.

The unit of extension is a subject in a shot. A custom diagram can sit between two built-in shots, come back later and retain its state. Its author owns the drawing. Pulse owns when the viewer sees it, what values it receives and which words it needs to support.

```text
.pulse + templates + measured speech
         │
         ▼
  Pulse compiler (Blood) ──► plan, evidence, diagnostics, traces
         │
         ├──► scene.json = pulse.score/1 + cast and media references ─┐
         │                                                          │
         └──► module bytes + typed controls ─► Blood compiler ─► player
                                                                    │
                                                         Bloodshot frames + sound
```

## One clock across editable sources

Read [the directing guide](SCENES.md) for examples. The compiler owns the clock even when a project compositor renders the last frame.

1. [Source discovery](host/src/media.blood) probes local movies, cue sheets, a separate mix and one level of Bloodshot media. [The Blood interface](src/media.blood) checks pins, capabilities, keys and start state. Native timelines have a declarative [motion header](MOTION.md) and a separate check against the linked sequence.
2. [Direction](src/direct.blood) writes typed control changes or a named local frame interval. Temporary inserts own no cast state. [Placement](src/placements.blood) resolves visibility, fit and rational rates after the camera is known. A cover can split a hold. It cannot hide a drive. [Chapters](src/chapters.blood) materialize entry and exit state, including unresolved questions. [Discovery](src/discovery.blood) explains the displayed sample and its writer.
3. [Playback](src/stage.blood) renders native subjects and the spoken track. Native sequences and graphic inserts receive their resolved local samples. [The editor](host/src/editor.blood) writes live compositions, recordings and selected source audio into a parent document. It asks the linked player and `bloodshot project sample` to report the pictures they actually select, and compares every visible sample with the compiler’s map. Native layers alone cannot play the external sources.
4. [The archive](host/src/archive.blood) copies selected takes and sources, rebases the expanded script and compiles it again to check semantic equivalence. The native build key uses exact player and painter bytes. A separate layer key allows camera, cue, voice or style changes to invalidate footage without recompiling unrelated painters. Changes confined to a child’s artwork can reuse the host layer.
5. [Finishing](host/src/finish.blood) previews a selected passage or verifies a complete local delivery. [Revision](host/src/editor.blood) compares artist edits with the last generated baseline and a fresh score. [Director proposals](host/src/director.blood) instead place only owned IDs on a pre-existing timeline, verify the parent revision, and sample the candidate at the new offset. Both leave the previous project in place.

The lower-level `export FILM --to bloodshot` emits a Pulse player document. `project FILM -o DIR` or `export FILM --to project -o DIR` creates an editable Bloodshot project. The [parent](native/PARENT.md) and its [native layer](native/README.md) have different entry points.

## Walk through a revision

In [the floor lesson](films/squares/double.pulse), change `let side = 3` to `4`. The opening grid changes from nine to sixteen tiles. The final count changes from 36 to 64. The spoken lines and expected values change with it. A take is reused only when text, direction, pronunciation, voice, requested model and rate match. Record the changed lines before delivery. The alternate can be previewed with estimated timings.

1. [Quantities](src/quantities.blood) resolve before [template expansion](src/templates.blood). The compiler checks units, names, cast controls and directed changes. It uses measured speech or marked estimates to place phrases and camera moves on an integer frame clock.
2. Once timings are known, `bind` samples derived channels at every presentation frame. When the moving edge is halfway through a tile, both the count and the equation read the same rounded rows and columns. [Claims](src/evidence.blood) check that value throughout its named phrase. They also check that the subject is in the selected view. A passing claim cannot certify the pixels of an arbitrary drawing or prove that a viewer understood it.
3. [The linker](host/src/player.blood) generates one Blood struct per module and calls a typed paint function. The host handles files, compiling and caching. The language, inspector, shot code and frame sampling run in Blood. The compiler can render built-ins itself. For a custom shot it hands the scene to a separate playback program built from [these sources](native/main.blood). The key includes the player, build script, SDK path setting, module bytes and control signature. Timing and ordinary number edits reuse it. Rebuild and invalidate the linked cache after replacing the SDK in place.
4. [Stage](src/stage.blood) samples camera and subject state, paints, lays down captions and mixes the takes. Ordinary moves can interpolate inside the shutter. Derived values hold for one presentation frame. The price of dispensing with an expression interpreter is one numeric sample per derived control per frame.

## The motion graphics library

[Graphic declarations](src/graphics.blood) resolve at compile time. [The adapter](host/src/graphics.blood) checks an inline drawing or selects one from a checked deck. It returns dimensions, duration, style and a content key. [The composer](src/score.blood) places the drawings in nested layouts and keeps camera and channel targets addressable by name. Only rendering and export require a deck graphics adapter, named by `PULSE_DECK_GRAPHICS`. Blood painters that borrow a style palette need none. The player samples silent layers in Bloodshot.

This preserves the original drawing code. The player controls the whole layer. For independent cues inside a drawing, the [motion declaration](MOTION.md) expands a native painter into ordinary Blood. Its parts become checked channels. The linker uses the resulting struct directly. The player never parses the declaration.

## Ways to extend a film

| When the need is… | Edit | What survives the next Pulse compile |
|---|---|---|
| A library illustration or chart | [Graphics](GRAPHICS.md) | Drawing arguments, styling, grouping and cue times |
| A recurring prediction, diagram layout or camera move | A typed [Pulse template](templates/teaching.pulse) | The entire teaching pattern |
| An original diagram inside a lesson | A [pinned Blood painter](films/squares/squares.blood) with bounded controls | The drawing and its contract. Pulse can still retime and reframe it. |
| A bespoke render pipeline, new 3D rig or offline simulation | A [standalone export](native/README.md) | An independent copy. Edits there do not flow back. |

Declare control ranges once in the painter header, or in the script for an unannotated painter. The generated struct enforces field names and numeric representation. Dimensions are checked by Pulse, then passed to Blood as numbers. `check` verifies the declaration and digest. `render --lint` also builds the painter and asks Bloodshot to verify the frames. A pin detects changed bytes. **Only build trusted Blood code.** A custom module can execute native code.

## Tools beside the compiler

The [study](inspector/README.md) shares its pure timeline inspector with the compiler. A foreign film can supply cuts and measured fills directly. No script is needed. `pulse diag` also includes Pulse's own compilation faults and editorial warnings. A candidate edit must clear its finding in memory without introducing or moving another one. This check covers the submitted timeline. Rerun the full compiler and renderer after changing a film.

[Review](review) reads the plan for story and whole-cut checks. A full-cut pass also reads the continuous movie and its sound. Gemini Decision is optional and never runs inside playback. A model warning has a line and a navigation frame or interval. It cannot reject a render or manufacture a verified repair.

See [the expressiveness audit](EXPRESSIVENESS.md) for what still takes custom code.
