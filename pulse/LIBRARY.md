# Direct a lesson with the Pulse standard library

Start with the change you want the viewer to see. In [Can two blocks balance three?](films/library/lever.pulse), the first beam stays still. The narrator asks the viewer to slide a weight on a second beam. The script names the one control allowed to move. The painter draws the blocks and the equations.

```pulse
import "std:experiment"
import "std:directing"

film "How far out?"
  frame 1080x1440 at 30
  style "xkcd"

use balance as before
  beam = original
  left = 3
  right = 2
  released = 1
  show = 1

use balance as after
  beam = trial
  left = 3
  right = 2
  released = 1
  show = 1

pose trial.level = (rightarm = 3)

use controlled_pair as test
  panel = beams
  reference = original
  trial = trial
  variable = rightarm
  finish = level
  line = "On the lower beam, move the two blocks one mark farther out."

turn result
  cut to trial fill 96%
  say "Both sides now have the same turning effect."
```

Change the pose to set both arms. Pulse reports the first frame where the second change breaks the experiment. The two moments can still change because the library derives them from the loads and distances. The slope indicates imbalance. It does not simulate a free fall.

## Find a pattern

Run these commands from the repository root after [building Pulse](README.md).

```sh
B=./pulse/pulse
$B catalog --kind template
$B catalog controlled_pair --details
$B catalog triangular_array --preview stairs.mp4
$B templates std:math
$B parts std:staircase.blood
$B expand pulse/films/library/stairs.pulse --map
$B check pulse/films/library/lever.pulse --native
$B deliver pulse/films/library/lever.pulse -o lever
```

Each catalog entry for a template includes its import, typed inputs, a call taken from the example and the turn to preview. A call can refer to names defined elsewhere in that film. Inspect the full script for its quantities, poses and sources.

| When you want to… | Import | Call | See it in a film |
|---|---|---|---|
| Leave time to predict, then reveal a value or pose | `std:teaching` | `predict`, `demonstrate`, `predict_pose` | [Reveal the next border](films/odd/borders.pulse) |
| Compare simultaneous motion or hold a control still | `std:directing` | `compare_motion`, `controlled_pair` | [Move one stack](films/library/lever.pulse) |
| Insert a separate scene or reach a key on a line | `std:directing` | `predict_and_watch`, `play_to` | [Watch a test](films/intercut/twins.pulse), [scrub a take](films/studio/scrub.pulse) |
| Pair triangular arrangements to make a rectangle | `std:math` | `triangular_array` | [Rotate a copy](films/library/stairs.pulse) |
| Show how a load travels or hold a mechanism open | `std:engineering` | `thrust_path`, `teardown` | [Inspect a bearing](films/library/bearing.pulse), [separate the halves](films/library/stairs.pulse) |
| Compare weight times distance about a pivot | `std:experiment` | `balance` | [Balance two loads](films/library/lever.pulse) |
| Show why the shortest route can be slower | `std:geography` | `canal_routes` | [Count the wait](films/library/canal.pulse) |
| Arrange and introduce a pair of graphics | `std:graphics` | `spread`, `introduce` | [Build a spread](films/graphics/type.pulse) |
| Measure a fraction on a marked line | `std:interval` | `graduated_strip` | [Compare trails](films/halfway/trails.pulse) |
| Double one dimension at a time | `std:area` | `tile_floor` | [Price the floor](films/squares/estimate.pulse) |
| Compare position with distance traveled | `std:journey` | `round_trip` | [Ride an elevator](films/lift/distance.pulse) |
| Follow a point on a rolling wheel | `std:wheels` | `measure` | [Compare two pens](examples/two-pens.pulse) |

## What stays editable

- **Story.** A template can contain turns and call other templates. `use predict_pose as first` gives you `first.viewer.guess` and `first.show`. Choose the question, pause and reveal. Pulse checks the channel you name. It cannot tell whether another part of the picture gives away the answer.
- **Motion and layout.** The template leaves a named subject in the cast. Use `drive`, `keep`, `label` and `claim` on it in later turns. Use `parts FILM.pulse` to inspect poses, bounds and tracked points.
- **Data.** In the staircase film, change `let rows = 6` to an integer from 2 through 12. One value drives the geometry and the prose. The claim checks the result at the spoken phrase. The route example uses [fictional travel times](films/library/passage.json) and a schematic map. Its line about time saved assumes the canal plus the wait takes longer. If that changes, rewrite the conclusion. Use `record` to update changed lines before delivery.
- **Drawing.** Author a [Blood motion module](MOTION.md) or import a [Bloodshot scene](SCENES.md). The [diagram helpers](src/diagram.blood) draw dots, segments and centered text in the shot's coordinates. The compiler expands the directions before rendering. It never needs a model to pick an animation.

The launcher resolves `std:` against its own installation. Standard painters use the digest beside the installed Blood source. A local painter uses the film's own subject pin. Delivery copies the checked sources and pins and writes an expanded `pulse/film.pulse`. Keep that package when you need a reproducible cut after a library upgrade.

## Design a counter diagram in Bleed

The optional Bleed adapter takes a snapshot of a saved design. `pulse bleed` isn't ported to Blood yet, so the checked-in painters can be rendered but not regenerated. [The example](films/odd/squares.bleed) has a square frame called `Squares`. Four circles named `base` stay visible. Five named `rim` and seven named `edge` appear on separate cues in [the lesson](films/odd/borders.pulse).

```sh
B=./pulse/pulse
$B bleed pulse/films/odd/squares.bleed --frame Squares --subject dots
$B parts pulse/films/odd/dots.blood
$B check pulse/films/odd/borders.pulse --native
$B deliver pulse/films/odd/borders.pulse -o borders
```

Only the first step needs the [local Bleed CLI](https://github.com/R44VC0RP/bleed#command-line). Set `BLEED_CLI` or pass `--cli /path/to/blood-design` if it is outside PATH. Rendering the checked-in example needs only Pulse and Bloodshot.

Use a top-level square frame on the active page. Place solid circles directly in the frame and give related circles the same lowercase name. The adapter reads local positions, radii and resolved color tokens through the CLI. The frame supplies coordinates. Pulse owns the background. Each name besides `base` becomes a growth channel and a pose such as `show_rim`. Use `dots = blood("dots.blood")` in the cast. Edit the design and run the command again to update the painter and its pin. If a local painter has changed since it was generated, choose a fresh subject.

For component instances, named variables, text, paths and the mesh gradient, see [Direct a Bleed design in Pulse](BLEED.md). The [two-worker lesson](films/parallel/work.pulse) changes a shared component while preserving the narration.
