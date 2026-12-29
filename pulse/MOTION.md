# Motion inside a drawing

In [How far did you go?](films/lift/distance.pulse) an elevator goes up eight floors and back down five. The viewer has time to predict the total. The arrow marks the change in position. Two colored numbers show why the distance is thirteen.

## The interface an agent uses

The lesson names two values and calls a [typed template](templates/journey.pulse). The template binds the floor readout and running distance to the same motion. Each turn can direct one part of the picture.

```text
turn end_point
  say "You ended up {stop} floors higher." | "That's your displacement." as net
  point lift.arrow
  enter lift.note 200ms after lift.arrow
  claim net from lift.floor equals @stop
```

At 30 fps the note starts six frames after the arrow lands. Change just the delay and the car, pointer and other cues keep their own times. A longer move can still extend its enclosing turn, shifting later turns. A reference to a move must follow its definition in that turn. The most recent move wins. Spoken cues use simple names.

## The interface a library author supplies

The [journey painter](films/lift/journey.blood) starts with a declaration between the namespace and the drawing code. A smaller example follows.

```blood
namespace bloodshot.pulse
@motion {
    styles "welch", "xkcd"
    inputs(top = control(1, 12, 8))
    draw up over 1.4s ease smooth
    point arrow over 500ms ease out
    enter note over 300ms ease out
}
```

The [expander](src/motion.blood) is implemented in Blood. This is a Pulse build step. Stock Blood takes the expanded file. The declaration generates a native `Controls_NAME` struct and a matching list of channels. The expansion preserves drawing line numbers. A pin covers the original module including its declaration. The compiler reads that source once and the linker uses the checked copy.

- `inputs` accepts the same bounded controls as a Blood subject. The caller can provide initial numbers, including quantities, or leave the defaults. An input can instead be computed with `bind`.
- A part has a verb, an initial value of zero, a target of one, a duration and an optional curve. Supported verbs are `draw`, `enter`, `point`, `travel`, `grow`, `count` and `transform`. A verb expresses the painter's contract. The Blood code decides which pixels change. The compiler cannot infer an illustration from a verb.
- `styles` is optional. The first name supplies the default. For a declared style the player passes the selected name and ink color in `ShotFrame` and uses the matching paper when the entire layout agrees. The painter owns any additional styling. The example varies color and line treatment, with no claim to reproduce a creator's full visual style.

## Check, render and leave Pulse

From the repository root with a built Pulse v1 and the Bloodshot SDK installed, run

```sh
B=./pulse/pulse
F=pulse/films/lift/distance.pulse
$B parts pulse/films/lift/journey.blood
$B expand pulse/films/lift/journey.blood
$B check "$F"
$B plan "$F"
$B trace "$F" lift.floor lift.distance lift.up lift.down
$B check "$F" --native
$B render "$F" --lint
$B render "$F" --backend ffmpeg -o distance.mp4
./pulse/export "$F" distance-bloodshot
```

Only compile and render trusted modules. Plain checking verifies the interface and the score. The native check builds the player and type-checks the painter. A successful check does not imply that all voice takes exist. Inspect `timing` on the planned turns before a release. The standalone project includes the expanded painter and a locally editable score. It contains no Pulse macro processor. The elevator drawing uses no baked video layers.

## Expose a pose and a point

The [graduated strip](templates/interval.blood) supplies a local drawing rectangle, a fixed point, a moving point and reusable poses. The [trail lesson](films/halfway/trails.pulse) uses this interface twice.

```text
@motion {
    bounds box(12, 242, 976, 506)
    travel position over 1.4s ease smooth
    anchor zero = point(98, 500)
    anchor cursor = track(position, 98, 500, 902, 500)
    pose start = (position = 0)
    pose halfway = (position = 0.5)
}
```

`track` interpolates between two drawing coordinates with a normalized control. A label uses the resulting point in the solved view. `expect` checks it in local units. The artist must draw the mark at the declared position. Pulse checks the declaration, its motion and the projected label. It cannot recover a hidden geometric constraint from arbitrary pixels.

## Expose an authored timeline

The [offset scene](films/intercut/offset.blood) illustrates a different contract. It names only the moments a writer can drive. The artist owns the intermediate keys, easing and holds.

```text
@motion {
    styles "welch"
    timeline 46f at 30
    mark origin at 0f
    mark higher at 30f
}
```

Implement `sequence_offset() -> bloodshot.Seq` with matching `seq.beat("origin")` and `seq.beat("higher")` calls. Use a final seek for the entire declared duration, including trailing holds. The timed `paint_offset` takes an additional last argument of type `bloodshot.CompiledTimeline`. Sample it at `frame.ns()`. The supplied `ShotFrame` already has the local picture index. Do not derive it again from the host frame.

`parts` reads the public declaration and pin without executing the sequence. `check FILM --native` links the actual code and verifies each public mark exactly once, the duration within one nanosecond, and the absence of implicit sequence audio. Extra private keys are fine. A timed sequence exposes one `frame` clock. Use a separate painter for independently controlled parts. See [the rule for mapping frames](SCENES.md#land-on-a-word).

## What still needs a viewer

A useful evaluation gives viewers an unfamiliar trip immediately after the lesson. Ask for distance and displacement, then ask them to explain the difference. Compare that result, viewing time and preference across complete narrated cuts. The compiler can verify arithmetic and cue order. It cannot certify understanding.
