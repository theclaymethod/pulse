# One drawing, two directors

**Keep the teaching decisions in Pulse. Share the geometry in Blood.** An author can ask for the grid to appear as a narrator says “rasterizer”. A filmmaker can use the same drawing on a four-second Bloodshot timeline without loading the lesson, its score or any narration.

[Read the lesson](lesson.pulse) · [Edit the layouts](layout.bleed) · [Read the placement primitive](placement/layout.blood) · [See the Bloodshot director](standalone.blood)

## Who owns a change?

| Change | Edit | Contract |
|---|---|---|
| Make a different visual argument | [Pulse lesson](lesson.pulse) | Speech, order, what stays fixed, what must be true and when |
| Move a label or change the spacing | [Bleed poses](layout.bleed) | Column and Row frames share four named slots. The compiler derives both the layout and the tracked Shape anchor from their centers. |
| Change the treatment of a stage | [Blood](blood.bleed), [Welch](welch.bleed) or [sketch](xkcd.bleed) | Each design supplies four instances of one component. Roles stay stable when text changes. |
| Place a part between two poses | [Blood package](placement/layout.blood) | The same key and progress always give the same point, including when seeking backward. |
| Change what a pixel means | [Diagram](diagram.blood.in) | An original A outline and an 8 × 8 coverage sample per cell of a 12 × 12 grid |
| Time the diagram to speech | [Adapter](adapter.blood.in) | Five bounded channels and one moving anchor. Pulse checks and schedules them. |
| Change the camera or edit the film independently | BloodGrip or Bloodshot | The director owns the camera take and local frame numbers. Pulse can map spoken cues to named frames. |

The dependency direction matters. The package has no capabilities and imports neither host. The diagram consumes it and the Bloodshot drawing API. Two thin callers supply the clock. The [importer](pack.blood) reads design documents at build time through the Bleed CLI. Neither player opens a Bleed file. Bloodshot's existing motion, timeline and camera libraries already handle easing, springs, keyframes and camera poses. BloodGrip's Shot and Take interfaces describe a camera performance. This 2D study uses no camera simulation.

Select `style "blood"` in the lesson or pass `--blood` first to the standalone film for the crimson pulse marker.

## What was tested

The study began on Pulse 6e060a9a623b546f3962d1f05bcba518dd4dd277 plus the working compiler, templates and bridge now versioned beside this study. The [toolchain lock](../../stack.lock.json) names the verified SDK, CLI, Bleed, BloodGrip and compiler pins. Measurements below are local Apple Silicon runs from 2026-12-29.

1. The [existing graphic](../../films/graphics/type.pulse) exposes progress and opacity. Reimporting two fixed Bleed designs retained five controls. One edit to the shared component changed the height of all four bars from 10 to 32. The fixed importer flattened instances on output.
2. The layout study reads named rectangles from two editable Bleed frames. Shifting the row down by 32 moved the Shape endpoint from (380, 92) to (380, 124). Renaming only one required slot stopped generation. With both layouts restored, the anchors, graphics and controls regenerate together.
3. Build the same calculation inline, then as a separate Blood package. In each variant render Welch, sketch and the silent standalone film once, in that order. Compare every decoded frame within each matching pair using FFmpeg framemd5. All 330 + 330 + 120 frames matched. The two 11-second lessons also have identical scores, five channel traces and narration bytes across themes. One run per path cannot establish a performance winner.
4. The first Welch render failed verification with 96 type-size jumps and 10 strobe risks. Holding the type size fixed and using 1.4 seconds after the first phrase for reflow cleared both. Both styles pass all 330 frames with the default verifier.
5. Insert the separate four-second film at frame 243 and resume the narrated sketch at frame 363. The editable parent passed preflight and the composite rendered all 450 frames with sound. A separate revision probe drove an editable elevator child with two different recorded sentences. The following insert moved 22 frames. An artist's independent marker remained at frame 42. A cue-relative edit needs an explicit binding.

## Try it from the repository root

Use a configured Bloodshot SDK and a Bleed CLI. See [Pulse setup](../../README.md). The output directory is generated. Keep edits in the source designs, templates and lesson.

`pack` runs [pack.blood](pack.blood) with the pinned Blood toolchain. `pack OUTPUT` writes the lessons, `pipeline.blood`, `parts.json`, `steps.pin`, the takes and the standalone player sources. `--sdk SDK` stages the separate package, `--cli BLEED` or `BLEED_CLI` picks another Bleed, and `--replay OUTPUT` writes `replay.pulse` and `demo.pin` for an existing `OUTPUT/direct.mp4`. It needs the compiler from `./pulse/build.sh`, or set `PULSE_COMPILER`.

```sh
./pulse/build.sh
B=./pulse/pulse
P=pulse/prototypes/reflow
D="$PWD/.scratch/reflow"
"$P/pack" "$D"
"$B" parts "$D/pipeline.blood"
"$B" check "$D/welch.pulse" --native
for style in welch xkcd; do
  "$B" render "$D/$style.pulse" --lint
  "$B" render "$D/$style.pulse" --backend ffmpeg -o "$D/$style.mp4"
done
./pulse/build.sh --link "$D/native"
"$D/native/program" --backend ffmpeg -o "$D/direct.mp4"
"$P/pack" --replay "$D"
"$B" project "$D/replay.pulse" -o "$D/edit" --movie
```

The review copy uses the measured gain for these four recorded lines. Recheck loudness after changing takes. The picture and the 450-frame timeline stay intact.

```sh
ffmpeg -i "$D/edit/cut.mp4" -c:v copy -af volume=2.1dB -c:a aac -b:a 192k -movflags +faststart "$D/lesson.mp4"
video-eval "$D/lesson.mp4"
```

The gain brought the mix from −16.1 to −14.0 LUFS. The delivery score rose from 76 to 88. The evaluator flags the requested 3:4 format because it only recognizes square, 9:16 and 16:9. It also flags the long interval between large picture changes. Review that pacing with a viewer.

To exercise the separate package, use a new output directory. The packer stages a private SDK copy and adds one dependency to its workspace. The original SDK stays untouched.

```sh
P=pulse/prototypes/reflow
D="$PWD/.scratch/reflow-package"
"$P/pack" --sdk "$(echo "$PWD"/pulse/.build/stack/*/sdk)" "$D"
(
  export BLOODSHOT_SDK="$D/sdk"
  ./pulse/build.sh --link "$D/native"
  "$D/native/program" --backend ffmpeg -o "$D/direct.mp4"
  ./pulse/pulse render "$D/welch.pulse" --backend ffmpeg -o "$D/welch.mp4"
  ./pulse/pulse render "$D/xkcd.pulse" --backend ffmpeg -o "$D/xkcd.mp4"
)
```

## What to promote

Promote the small keyed placement API once a second diagram uses it. Keep one source for layout endpoints. A named pose can expose author-selected anchors while the theme changes its artwork. A teaching template should only depend on the public roles. Require a useful error if a role disappears. For a bespoke shot, let the artist implement the roles directly or provide an independent scene with markers.

This prototype accepts four evenly spaced slots per pose. The adapter extracts label text, face class, colors, bar dimensions and joint radius. The diagram controls alignment, stroke behavior and glyph drawing. Arbitrary vectors, automatic layout, handwritten lettering and the full Welch 3D treatment remain outside this adapter. The old renderers remain the visual references. Compare style fidelity and viewer comprehension before replacing them. Passing frame checks establishes timing and rendering behavior only.
