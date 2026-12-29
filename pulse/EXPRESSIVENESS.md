# What can an educational filmmaker revise?

The practical question is whether a director can change one idea without reconstructing the rest of the film. These are editing tasks inspired by the six reference channels. They do not measure audience preference.

The [standard library](LIBRARY.md) now includes an editable [triangular proof](films/library/stairs.pulse), [lever experiment](films/library/lever.pulse), [schematic route comparison](films/library/canal.pulse) and [bearing cutaway](films/library/bearing.pulse). A fifth film [reveals successive borders](films/odd/borders.pulse) from a Bleed design. These cover specific constructions. A new coastline, a different mechanical rig or symbolic algebra still needs authored geometry.

| Reference | Revision exercised | What still needs work |
|---|---|---|
| Veritasium | Add 0.8 s to [the prediction](examples/queue.pause.pulse). The answer moves 24 frames at 30 fps with the same motion. | The compiler knows about a held answer channel. A picture can hint at a solution in other ways. That remains a review question. |
| 3Blue1Brown | Vary the side in [the floor lesson](films/squares/double.pulse) from one to eight. All 5,200 frame samples satisfy columns × rows = count. The [wheel](films/orbits/straight.pulse) holds a construction across 27 recorded turns. | New geometry, axes and symbolic equation transforms take a custom painter. Measured speech must be re-recorded when the line changes. |
| Real Engineering | Change two views in [the bearing](examples/bearing.orbit.pulse). All five mechanical moves retain times and endpoints. | The bearing is a built-in rig. General CAD, physical simulation and a custom lighting pipeline still need Bloodshot. |
| Fireship | Rewrite the [studio line](examples/studio.phrase.pulse). The play and stop cues shift 48 and 32 frames while keeping their source, region and clock targets. | Source and recording citations locate evidence. They cannot prove the claim is true. Five named type entrances work inline. Arbitrary glyph choreography needs a custom painter. |
| Welch Labs | [Two pens](examples/two-pens.pulse) reuses a prediction template and changes one variable while keeping the other fixed. [Four copies](films/squares/double.pulse) returns to the opening view with the final count intact. | More instruments, multi-step constructions and reusable annotations would reduce custom drawing. |
| Wendover | The queue can preserve identities across a change of representation. The studio example can cite a document and two time ranges. | Network diagrams work inline. Route maps and data series can be selected from a checked deck. Individual points are still inside the graphic. |

## Where to invest next

A pinned table with named columns, units and row references would let a chart, a spoken comparison and a claim use the same evidence. Build a chart and a route diagram on it. Test a change of source data and a change of framing independently. A route map, graph axes and equation transformations should have native painters until their repeated editing operations are clear.

## Reproduce the audit

Run from the repository root after building Pulse. The checks below exercise the camera, pause, narration and citation paths.

```sh
B=./pulse/pulse
for name in queue.pause bearing.orbit studio.phrase; do
  "$B" diff "pulse/examples/${name%.*}.pulse" "pulse/examples/$name.pulse"
done
"$B" evidence pulse/examples/studio.pulse
"$B" trace pulse/films/squares/double.pulse floor.columns floor.rows floor.count
"$B" timeline pulse/films/squares/double.pulse | "$B" inspect -
```

With the [graphics lesson](films/graphics/type.pulse), eleven films passed compilation and Bloodshot lint across 9,176 frames. The gallery audit exercised source selection for 44 visual kinds, 17 styles and eight motions, plus 21 direct declarations. This measures selection and checking. The rendered comparison covers three styles on the same four spoken turns. Each layer still has a single clock. The [native elevator example](MOTION.md) adds a twelfth film and exposes independent motion inside the diagram.

A cleaner edit is a hypothesis about comprehension. For a preference test, give independent reviewers the complete narrated cuts in counterbalanced order. Ask for a prediction, an explanation and the point at which attention slipped before collecting a preference. Separate that evidence from compiler findings.
