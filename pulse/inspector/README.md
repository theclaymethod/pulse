# Pulse for native Bloodshot films

Copy this directory to `src/examples/studies/pulsecheck` in a configured Bloodshot checkout. The SDK discovers `namespace pulsecheck` without an import. The standard-library-only [inspector](src/inspect.blood) and [advice](src/advice.blood) are also used by the Pulse v1 compiler. The [bridge](bloodshot/bridge.blood) reads the actual scene frame rate, duration and cut times. Supply one subject fill per shot, including the opening shot.

```blood
let report = pulsecheck.inspect(pulsecheck.from_scene(scene, [0.66, 0.74]))
std.sys.Stdio.eprintln(std.json.encode(report))
if report.failed() { return 1u8 }
```

The same function accepts a `pulsecheck.Timeline` built from scratch. Include speech intervals to check pace. Scrubber markers are independent of cuts. Missing or extra fill measurements are an error. The bridge does not estimate subject size from pixels.

From the Bloodshot checkout, run the [odd-number rehearsal](main.blood).

```sh
./scripts/bloodshot build pulsecheck
./target/pulsecheck --set move=grow --set style=ink --set cut=match --backend ffmpeg -o target/squares.mp4
```

Choose `grow` or `slide`, `ink` or `paper`, and `match`, `wide` or `rush`. The rushed opening cuts at frame six. The checker proposes moving the cut to frame 15 after replaying the change. It still renders the original choice.

## Inspect an external edit

Run the following from the Pulse repository. Frame positions are zero-based and intervals exclude the end. The first shot starts at zero. Fill is a fraction of the available extent. Optional `line` fields identify the original source.

```sh
echo '{"fps":30,"frames":120,"shots":[{"start":0,"fill":0.66},{"start":6,"fill":0.74}],"speech":[{"start":0,"end":90,"words":9}]}' | ./pulse/pulse inspect -
```

A `FAULT` reports an invalid clock, shot sequence, subject fill or speech interval. A `LOOK` flags a view shorter than half a second, subject fill under 20% or speech faster than five words a second. These are editorial defaults. A warning leaves the exit status at zero.

A non-null `advice` names a field and zero-based index. Set the indicated field to its integer `frame` or fractional `fill`. Each edit is verified against the original input independently. Apply one, then inspect again. Trial work is limited to the first 32 findings. Every finding is reported. No edit is proposed for an unsupported repair, a failed trial or a model's opinion.
