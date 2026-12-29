# Direct a Bleed design in Pulse

`pulse bleed` isn't ported to Blood yet. The checked-in painters still build and render. The import steps below describe the behavior to restore.

[Twice the workers, half the time?](films/parallel/work.pulse) uses one time bar component twice. The designer controls the geometry, the fonts and the palette. The script chooses what the viewer sees on each spoken cue. When the second worker joins, only the shared work shrinks. The orange setup interval stays fixed.

## Try the film

The [original artboard](films/parallel/original.bleed), [revised artboard](films/parallel/work.bleed), generated Blood modules, pins and measured voice takes live together. Build Pulse first. Rendering the saved film requires no Bleed install or network access.

```sh
B=./pulse/pulse
D=pulse/films/parallel
$B parts "$D/work.pulse"
$B check "$D/work.pulse" --native
$B deliver "$D/work.pulse" -o workers
```

To change the design, open the revised file in Bleed. Edit the shared color called `work` or the corners on the `Timing row` component. Save the design. Set `BLEED_CLI` to the [local CLI](https://github.com/R44VC0RP/bleed#command-line) if `bleed` is outside PATH.

```sh
$B bleed "$D/work.bleed" --frame Work --subject live
$B parts "$D/live.blood"
$B deliver "$D/work.pulse" --revise workers -o workers-revised
```

The first command snapshots the design, asks Bleed for the resolved instance children, reads `rules.get`, runs lint and generates `live.blood` and `live.pin`. Its JSON includes the supported channels, instance prefixes, mapped effects, rule defaults and lint results. Lint warnings remain advisory. A lint error or a layer that cannot be compiled stops the import. The checked painter supplies all data to the native player. The film never launches Bleed.

## Name the controls in the design

Place layers on a fixed square frame. Add a binding in brackets to the layer name. Give each instance a distinct lowercase name, such as `first` or `second`. Inside `second`, the layer `Work [width=share]` creates `second_share`. Reuse the same binding name and type to move related layers together.

| Bleed layer name | Design value | Pulse control |
|---|---|---|
| `Crew [text=crew]` | Put `One worker\|Two workers` in the text layer | Select a phrase by index starting at zero |
| `Seconds [number=total:120]` | Put `{} s` in the text layer | Print the rounded value from 0 to 120 |
| `Work [width=share]` | Rectangle at its maximum width | Scale its width from the left edge, 0 to 1 |
| `Work [color=tint:ready]` | Normal fill and a second named color token `ready` | Interpolate from the fill to the token, 0 to 1 |
| `Brace [visible=explain]` | A visible path or group in the source | Fade the layer and its children from 0 to 1 |

Multiple properties can share a layer. Text options and colors are finite design choices. Pulse passes numbers across that boundary. The index changes at the midpoint between successive choices. A claim about an index checks the selected number. A human should still read the resulting phrase. Use one label per line.

From the film, the following expression calculates the total on each frame. The second worker halves the variable part, leaving setup untouched.

```pulse
let setup = 4
let shared = 8
let workers = 2
let half = 1 / workers
let result = setup + shared / workers

cast
  prior = blood("prior.blood", first_total = 12)

bind prior.second_total = round(@setup + @shared * prior.second_share)

turn share
  look at prior fill 98%
  say "Only the shared work gets cut in half." as split
  change prior.second_share to @half during split

turn check
  say "That's {result} seconds in all." as sum
  claim sum from prior.second_total equals @result
```

## Supported artwork

| Layer | How Pulse draws it | Limits |
|---|---|---|
| Frames and components | Reads resolved children and local positions, including nested instances and overrides | Fixed geometry, normal blend, square root on the active page. No auto-layout, rotation, masks or filter effects |
| Rectangles and circles | Bloodshot triangles with solid fills, uniform corner radii and a border | One fill and stroke. Ellipses require equal axes. The [counter convention](LIBRARY.md#design-a-counter-diagram-in-bleed) remains available |
| Paths | Lines, quadratic and cubic strokes and closed contours | Filled paths require a single convex polygon. Split more complex fills in Bleed or use Blood |
| Type | Resolves size, family, weight, content and color tokens | Inter and system sans map to the native regular, medium, semibold and bold faces. Monospace maps to the native mono face. No font embedding, rich text or automatic wrapping |
| Shader fill | Maps Bleed’s built-in `mesh_gradient` to a moving 12 by 12 Bloodshot Metal mesh, including the four colors, speed, swirl, distortion and grain | This approximates the field in linear color. Grain is sampled at mesh vertices. Arbitrary WGSL and other presets fail explicitly |

The mesh implementation follows the [Bleed preset](https://github.com/R44VC0RP/bleed/blob/main/pkg/shaders/presets.blood) under its [MIT license](BLEED-LICENSE). The bridge uses local document commands and the native Metal player. No browser or WebGL fallback is involved.

## Revise without losing artist work

The design and the generated module have separate owners. Keep artistic edits in the design, or fork the painter under a different name. Import checks the existing module against its pin and rechecks its inputs before replacing either file. A changed file stops generation. Keep the existing Bloodshot package and pass it as `--revise` to a new destination. Pulse preserves independent markers and layers. Conflicting changes to managed assets stop the revision. See [the revision contract](SCENES.md#keep-an-artists-edits).

To reproduce the demonstration, first generate `live` from `original.bleed` in a copy of the film directory. Deliver the baseline. Regenerate only `live` from `work.bleed` and deliver again using the baseline as the revision source. The `prior` subject stays on the original design. Inspect frame 519 in each cut and compare both caption files and the decoded audio. The evidence digest for the revised drawing should change. Cue times should stay fixed.
