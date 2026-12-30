# bleed-blood

**Turn a Bleed design into a Pulse painter.** Inspect frames, resolve design
tokens, compare designs or compile a frame to Blood source with a matching digest. The CLI
reads `.bleed` archives in memory using only the Blood standard library.
The generated painter uses Pulse’s art helpers and Bloodshot renderer.

## Build and use

Put [Blood 0.0.23](https://github.com/anomalyco/blood/tree/f3fc22cb0beab5bef698feaf274a7d472deb61af) on `PATH` or set `BLOOD_BIN` to the executable.
Run from this repo’s root.

```sh
"${BLOOD_BIN:-blood}" check
"${BLOOD_BIN:-blood}" build --release -o bleed-blood
```

Use your own `.bleed` file or try the theme and storyboard from a sibling
[Pulse](https://github.com/theclaymethod/pulse) checkout. Set `PULSE_DIR` if it lives elsewhere.

```sh
theme="${PULSE_DIR:-../pulse}/update/themes/update.bleed"
story="${PULSE_DIR:-../pulse}/pulse/films/parallel/work.bleed"
./bleed-blood tokens "$theme" --mode Signal --json
./bleed-blood inspect "$story" --json
mkdir -p .scratch
./bleed-blood emit-bloodshot "$story" --frame Work -o .scratch/live.blood
```

Expect 13 resolved tokens, three storyboard frames and two output files.
The sample’s Closing frame has a known text overlap warning.
`live.blood` contains the painter and `live.pin` protects local edits from
accidental replacement.

## Command reference

Use `./bleed-blood -h` for syntax. The `--json` flag is optional for `tokens`, `inspect` and `diff`. On inspection failure, read `diagnostics` even when both `frames` and `nodes` are empty.

All commands accept `--mode NAME`. The default comes from each collection's `defaultMode`. An explicit name must occur in at least one collection. Other collections retain their default. The CLI writes JSON on success. Invalid command syntax exits 2. Document and I/O errors exit 1. Inspection returns error diagnostics on stdout. The other commands report errors on stderr.

* **tokens** returns `mode`, `tokens` and `types` keyed by token name. Nested groups use dotted names. Ambiguous names include the collection. Colors retain their DTCG objects and alpha. Number, string, boolean and composite values retain their JSON types. References such as `{Pulse.accent}` resolve before export, including inside composite values.
* **inspect** returns frame summaries with bounds and channels, flattened visible nodes in drawing order, and diagnostics. Coordinates are relative to each frame. Follow `parent` to its root. A theme-only document has empty frames and nodes. Use `--frame NAME` or a frame ID to select one. Inspection uses the painter compiler to validate paths, controls, fonts and shaders.
* **emit-bloodshot** chooses the first visible top-level frame in document order unless given `--frame`. Use a lowercase Pulse identifier as the output stem. For example, `live.blood` declares `paint_live` and uses `Controls_live`. The sibling `live.pin` contains the BLAKE3 digest of the exact module bytes. The CLI refuses a missing half, a non-regular file or a digest mismatch. It rechecks the design and existing pair before writing. An identical import does no writes. Each file is replaced atomically, but the pair is not one filesystem transaction. Keep a single writer per subject. After an interrupted write, review both files or choose a fresh name.

For in-process use, `bleed.run(bleed.Options { command: "tokens", input: path, mode: "Paper" })?` returns the same JSON string and requires only `std.sys.Fs`. The package exposes `bleed.Fault`. Pulse's checkout and command routing remain independent.

## Responsive layout

```sh
./bleed-blood inspect "$story" --frame Work --size 1080x1440
./bleed-blood emit-bloodshot "$story" --frame Work --size 1080x1920 -o .scratch/reel.blood
./bleed-blood emit-bloodshot "$story" --frame Work --size 1920x1080 -o .scratch/wide.blood
```

Without `--size`, frames keep their design dimensions. With `--size WxH`, the
root background fills the requested integer viewport. The compiler scales
the artwork uniformly to fit, including text, stroke weights, corner radii
and path points. Free artwork without layout metadata stays centered.
Inspection and diff use target pixels. For targets larger than Pulse's
1000 × 1000 local canvas, the painter declares proportional motion bounds
and adjusts the camera scale once. Set the film's frame size separately.

A Bleed container can carry a layout such as
`"layout":{"mode":"vertical","pad":[24,32,24,32],"gap":12,"align_main":"center","align_cross":"stretch"}`.

* Horizontal and vertical stacks place visible children in document order.
  Padding accepts one number, four values in top/right/bottom/left order or
  named sides. Gap defaults to 8. Bind `gap` or uniform `pad` to numeric or
  pixel tokens. Both axes accept start, center and end. The main axis also
  accepts space-between, space-around and space-evenly. The cross axis
  accepts stretch.
* Use `sizing_w` and `sizing_h` for fixed, hug or fill. Hug measures nested
  stacks from their children. Fill shares remaining space equally on the
  main axis and occupies the available cross axis. Text uses saved boxes.
* Free children and children marked `abs_in_flow` use `constraint_h`
  (left, right, left-right, center, scale) and `constraint_v` (top, bottom,
  top-bottom, center, scale). Explicit layout objects default to left/top.
  Wrap, grid, baseline alignment, active min/max limits, reversed paint
  order and stroke-inclusive padding are unsupported.

## Compare archives or modes

```sh
./bleed-blood diff "$(dirname "$story")/original.bleed" "$story" --json
./bleed-blood diff "$theme" --from-mode Paper --to-mode Signal --json
```

Omit the second archive to compare modes in one file. The first mode
defaults to the document default. With two files, `--mode` selects both
unless `--to-mode` overrides the second. Optional `--frame` and `--size`
apply to both sides.

The JSON `tokens` array matches collection-qualified paths and preserves
resolved values and types. The `nodes` array matches visible expanded IDs
and returns complete before/after nodes, including bounds, text and paint.
Both use `added`, `removed` and `changed`, with null for a missing side.
A pure change in sibling order or an unreferenced component definition
does not produce a node delta. Unchanged inputs still receive audits.

Each side reports its mode, contrast checks (text, surface, ratio, minimum
and pass) and diagnostics. Color tokens named `ink`, `text` or `foreground`
are checked against opaque `page`, `surface` and `background` colors in
the same group. These role checks use 4.5:1. For actual text boxes the
threshold drops to 3:1 at 24 px or 14 pt bold. The compiler composites
text alpha in sRGB and compares unrounded ratios. A `low_contrast` warning
does not change the exit status.

## Supported documents

The reader accepts classic single-disk ZIP with stored or raw DEFLATE members, up to 64 MiB total advertised uncompressed size. It checks offsets, member names, lengths, and CRC32 of decoded data. It reads `blood-design` version 1 sRGB projects, DTCG tokens, and JSONL pages in memory. No archive members are extracted.

Artboards use positive integer output dimensions. Groups and instances accumulate offsets, visibility, opacity and instance control prefixes. Serialized instance children carry overrides. An instance with no saved children expands its master. Explicit unresolved overrides, rotations, masks, effects and non-normal blend modes are unsupported.

Solid rectangles support a uniform radius and border. Equal-axis ellipses become circles. A frame of named circles containing `base` and at least one other channel uses Pulse's growth convention. Vector verbs 0–4 map to move, line, quadratic, cubic and close. Filled contours must be single convex polygons. Text is single-line system sans, Inter or mono. The built-in `mesh_gradient` maps four colors, speed, swirl, distortion and grain to Pulse's mesh. Custom shaders fail closed.

Layer names can contain `[text=crew]`, `[number=total:120]`, `[width=share]`, `[visible=explain]` and `[color=tint:ready]`. Text choices use a vertical bar. Number labels use one `{}` placeholder. Instances named `first` and `second` produce independent `first_share` and `second_share` controls.

Text-box intersections and low contrast are advisory. Contrast compares the default text fill with a covering opaque solid background, using 4.5:1 for normal text and 3:1 for large text. This is a geometry and color check. It does not measure rendered glyphs, sample moving meshes or exhaust animated states.

See [verification results](VERIFICATION.md) for archive coverage and performance.

## Blood ecosystem

[Locust](https://github.com/theclaymethod/locust) coordinates the swarm.
[Bloodpact](https://github.com/theclaymethod/bloodpact) verifies the protocol with model checking and deterministic simulation testing (DST).
[Bloodwork](https://github.com/theclaymethod/bloodwork) replays counterexamples in end-to-end CLI tests.

To explain a failure, export the trace from Bloodpact to
[Pulse](https://github.com/theclaymethod/pulse), a storytelling DSL.
[bleed-blood](https://github.com/theclaymethod/bleed-blood) compiles the designs for Pulse.

## License

[MIT](LICENSE) © 2026 Clayton Kim
