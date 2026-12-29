# Directing motion graphics

[What does a screen actually draw?](films/graphics/type.pulse) uses one title and two diagrams. It opens on the title, shows the whole page, then moves into each diagram as the narrator talks about it. At the end the camera returns to the page. The drawings keep their final state.

Build Pulse v1 and set `PULSE_DECK_GRAPHICS` to an executable implementing the [deck graphics adapter protocol](README.md). The Blood host resolves style palettes on its own. Imported and inline drawings in this example require the adapter. The example includes its narration. Run from the repository root.

```sh
B=./pulse/pulse
F=pulse/films/graphics/type.pulse
$B graphics
$B graphics examples/templates_20_showcase.pulse
$B templates pulse/templates/graphics.pulse
$B plan "$F"
$B render "$F" -o letters.mp4
$B project "$F" -o letters-bloodshot
```

Change `style "swiss"` in the film to `style "xkcd"` or `style "welch"`. The same words, layout, cue times and camera moves carry across. An explicit `style = "…"` on a drawing wins. Without either setting, a source graphic keeps its original style and inline graphics default to Swiss. A style applies to library drawings. Native painters, captions and recordings retain their own appearance.

## Choose independent pieces

Here is an arrangement you can place after a film header.

```text
cast
  title = word_slam("Letters become *pixels.*", aspect = "16:9", stagger = 90ms)
  steps = step_pipeline("From text to pixels", "Decode", "Shape", "Rasterize", "Paint", active = 2)
  stack = layer_stack("The rendering stack", "Application", "Layout", "Rasterizer", "Display", active = 3)

layout diagrams = row(steps, stack) gap 7%
layout page = column(title, diagrams) gap 7%

turn open
  say "Press a key." | "Which part draws the letter?" as detail
  look at page fill 99%
  change title.progress to 1 over 1.2s
  change steps.progress and stack.progress to 1 at detail over 1.7s stagger 400ms

turn light
  say "The rasterizer works out how much of each pixel the outline covers."
  look at stack fill 100% over 1s
```

- `hook("…")` and `callout("…")` let the style stage its own illustration. A named entrance such as `word_slam` or `mask_rise` gives the text the frame. Explicit type motions also accept `ease` and `stagger`.
- `pulse graphics` lists the inline forms. After the title, repeat the positional columns for each row. Supply named fields such as `active` at the end. Rows count from one. The original template checker validates the content.
- To reuse a drawing backed by data, choose its kind from `pulse graphics FILE.pulse`. For example, `steps = step_pipeline(from = "../../../examples/templates_20_showcase.pulse")` works from the example film's directory. When a kind occurs more than once, add `take = 2` to select its second occurrence. Paths resolve from the film. The source file and its data still have to pass the original checker.
- Each graphic defaults to a square canvas. `aspect` changes its source proportions. Rows match heights and columns match widths. Use `grid` for equal cells. Group children first. A camera target may be the page, a nested group or a single member.
- Set `opacity = 0` and animate it to 1 to hide a drawing until its cue. `progress` selects a point in the original motion. A directed clock starts at zero and runs linearly by default. You can also hold or reverse it. With no clock direction the final frame is shown. An explicit starting value overrides these defaults.

The [spread and introduce templates](templates/graphics.pulse) separate placement from timing. Swap the left and right assignments to change the reading order. Change the delay to retime the second diagram. Keep the subjects' names and later close-ups will still find them.

## What the export contains

[From a keypress to a pixel](films/graphics/inside.pulse) uses `pose steps.complete = (progress = 1)` and `drive steps to complete during question`. A second graphic covers a phrase from a one-second offset. Later `insert steps as replay` plays the complete original layer while the active stack keeps its state. Match the layer’s own rate for inserts. This example runs at 60 fps. Use [a pinned movie cue sheet](SCENES.md#link-sound-and-marks) to name passages in an outside recording.

The Blood compiler expands templates, arranges subjects and resolves timing. During checking, [the graphics adapter](host/src/graphics.blood), named by `PULSE_DECK_GRAPHICS` and not yet ported to Blood, loads the original drawings without producing pixels. A render or export compiles each required animation into a silent layer and checks its frame count and graphics backend. Ordinary timing edits reuse cached layers. The standalone Bloodshot project contains the layers, local voice takes and a Blood player. It plays without this adapter or a browser.

A whole graphic has one motion clock. Stopping that clock also stops its internal animation. To retime an annotation independently today, author it as a separate subject or expose a control on a [Blood painter](ARCHITECTURE.md). The [motion declaration](MOTION.md) exposes parts of one native drawing to the script. An imported clip still needs a native implementation to gain those controls.
