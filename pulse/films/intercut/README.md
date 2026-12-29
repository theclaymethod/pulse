# How far did you go?

Start with [ride.pulse](ride.pulse). Play the elevator, leave it at the eighth floor while a chart explains the trip, then return and land on the word “three.” After a pause, an independent two-second film answers the question in its own voice.

The casts, pins, local takes and word alignments are included. Run these commands at the repository root after [building Pulse](../../README.md).

```sh
B=./pulse/pulse
S=pulse/films/intercut
F="$S/ride.pulse"
$B parts "$F"
$B check "$F" --native
$B deliver "$F" -o ride
$B why "$F" f174
$B preview "$F" --turn tally --revise ride -o answer.mp4
```

Watch `ride/cut.mp4`. With the supplied recordings the first climb occupies frames 36–76. The car holds the summit at 77, leaves the screen at 91 and returns at 149. The twelve-frame descent ends at 174. The car is at local frame 105 both before the independent movie at 311 and after it at 371. The second cutaway at 415 covers the narrator’s words without adding time.

| To change | Open | What to try |
|---|---|---|
| How the car moves | [elevator.json](elevator.json) | Inspect its three markers and the `cab` and `weight` groups. |
| What the independent film shows | [legs.pulse](legs.pulse) | Rebuild the [two-second movie](legs.mp4) separately. Its [local caption sheet](legs.cues.json) follows its own voice. |
| The graph | [journey.blood](../lift/journey.blood) | Direct the named parts exposed by [the template](../../templates/journey.pulse). |
| The displacement arrow | [offset.blood](offset.blood) | Read the short `@motion` interface, then inspect `sequence_offset`. The shot owns its whip curve. |

## Try a longer line

Save a copy of `ride.pulse` beside it as `longer.pulse`. Change the second caption of `ride` to `"The elevator climbs all the way to floor {top}." as climb`. The replacement is already in [the take index](takes/index.json) as [retake.wav](takes/retake.wav).

```sh
$B record "$S/longer.pulse" --turn ride
$B diff "$F" "$S/longer.pulse"
$B deliver "$S/longer.pulse" --revise ride -o longer
$B preview "$S/longer.pulse" --cue drop.arrival --handles 12f --revise longer -o later.mp4
```

The new climb uses frames 38–87. The descent lands at 185. The sum, the cutaways and the end all move eleven frames. Both versions reach exactly the same authored keys.

## Change the shot by hand

Work on a copy of the export. In `ride/sources/car/child/project.json` change the first `ease` in both `groups.cab.transform.ty` and `groups.weight.transform.ty` from `smooth` to `linear`. Keep the middle and final keys. A separate parent track can carry an artist’s mark.

```sh
$B deliver "$S/longer.pulse" --revise ride -o alternate
bloodshot project still longer/project.json --at f48 -o smooth.png
bloodshot project still alternate/project.json --at f48 -o linear.png
```

Both pictures sample child frame 12. The linear car is farther up the shaft. At frame 88 the two cars arrive at the same floor. Inspect `alternate/revision.json` for the placement changes. Edits to the child’s public keys or a competing edit to a generated clip need an explicit resolution.

## Play the same scene twice

[Twins](twins.pulse) casts two independent instances of [the same child](elevator.json). One descends. The other holds. A third temporary playback of the left car plays the entire source with [a linked mix](replay.wav) and [local captions](replay.cues.json). The mix uses [the two-leg narration](takes/4.wav), delayed by 32 frames and padded to the child’s 106-frame duration.

```sh
$B check "$S/twins.pulse" --native
$B why "$S/twins.pulse" f371
$B deliver "$S/twins.pulse" -o twins
```

At frame 371 the replay shows child frame 61. The persistent left and right playheads remain at 105 and 60. At frame 416 the pair returns with both values intact.

To rebuild `legs.mp4`, render `legs.pulse` to a new path. Check its duration, audio and captions with `parts MOVIE --cues FILE`, then replace the movie and update `legs.pin` only after reviewing the result. See [the directing guide](../../SCENES.md) for source limits, pose controls, patching and delivery.
