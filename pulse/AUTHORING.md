# What should the viewer be able to predict?

Start there. For the wheel lesson, the test is whether someone can tell you what happens if the pen moves halfway toward the axle. Naming the curve is less useful than being able to explain why it opens up.

## Pick a teaching move

These are design ideas drawn from six educational channels. Each row names a decision the author can reuse across subjects.

| Inspiration | What the writer decides | How to direct it in Pulse |
|---|---|---|
| Veritasium | What plausible answer will the audience commit to? | Ask with [`predict`](templates/teaching.pulse). Reserve a pause and link the reveal to a real change. |
| 3Blue1Brown | Which object should the eye follow as the representation changes? | Keep one named subject alive. In [the queue](examples/dispatch.pulse), the people become messages and retain their identities. |
| Real Engineering | Which moving part explains the whole machine? | Start with the assembly. Track the [contact points](examples/bearing.pulse), then return to the original framing. |
| Fireship | What can the viewer verify in the time it takes to say one sentence? | Put a [source line and its recorded result](examples/studio.pulse) on the same spoken cue. Cut the setup if the result explains it. |
| Welch Labs | Which single change makes a surprising rule fail? | [Roll two wheels together](examples/two-pens.pulse). Keep both pen positions fixed through the run. Measure both lifts from the same angle. |
| Wendover | Where are we in the system, and what constraint explains the outcome? | Establish the whole layout, inspect one part and return to that view with the new state intact. |

## Give the writer a small decision

For a second demonstration, change the question, the answer and what the viewer sees. The library handles the pause, turn names and motion. Here `line` is the same queue after Ana has left.

```
use demonstrate as next
  question = "Who is at the front now?"
  answer = line.served
  outcome = 2
  pause = 1s
  reveal = "Ben. | He was second in, so he is second out."
```

The answer channel is a promise. Pulse rejects a change during the thinking pause. It also rejects a reveal that leaves the count where it was. The compiler cannot tell whether the question is interesting or the narrator has accidentally given away the answer.

When a pattern needs a new shot, use the smaller pieces. [The wheel film](examples/two-pens.pulse) uses only the question from the same library. Its reveal rolls both wheels together. The [measurement template](templates/wheels.pulse) handles two close-ups. Its writer supplies plain captions.

```
use measure as contrast
  wheel = inside
  setup = "The lower pen has a shorter red arm."
  comparison = "Same lift. Less drop."
```

The template names the second caption `lift` and starts the arrows there. Rewrite the setup and the arrows follow the new words. Use measured takes before signing off on timing.

## An AI author's edit loop

Start with `pulse catalog compare at equal scale` or `pulse catalog track a part`. Add `--details` for the example cast, or choose one named template and use `--preview passage.mp4` to render its example. [Directing templates](templates/directing.pulse) cover a prediction followed by an independent experiment, a matched comparison, and playback to a named key. [The directing guide](SCENES.md) shows how to inspect an unknown source before writing a line.

1. Write the audience, the question they can answer by the end and the observation that earns that answer. Make the first view useful even with the sound off.
2. Run `pulse templates` on each library. Fill the smallest pattern that works. Use a new turn when the explanation needs another idea. Use a phrase cue for a detail within the same idea.
3. Read `plan` in order. At each reveal, check what a first-time viewer has seen and what they still have to infer. Use `keep` for the control, `expect` for a measurable claim and a named camera return for comparison.
4. Render and watch the cut. Change one editorial decision at a time. Use `diff` to check what moved. Optional Gemini Decision review can flag confusing moments. Leave preference and comprehension to a separate comparison.

```sh
B=./pulse/pulse
F=pulse/examples/two-pens.pulse
$B templates pulse/templates/teaching.pulse
$B templates pulse/templates/wheels.pulse
$B check "$F"
$B plan "$F"
$B render "$F" --lint
$B render "$F" -o pens.mp4
./pulse/export "$F" my-pens
```

## Where Pulse ends

If another film could reuse the move, write a [template](SPEC.md#teaching-templates). For a new drawing, [give a Blood painter named inputs](films/squares/double.pulse). Keep the narration, timing and claims in Pulse. The floor lesson changes one number and reuses its drawing. The [studio film](examples/studio.pulse) cites a line of source and two intervals in a recording.

An artist with a prepared Bloodshot rig can expose its markers and cast it as a [live child](films/intercut/ride.pulse). Use `project --revise` to retain independent artwork through a retake. For a fully separate native implementation, export a [standalone player](native/README.md). The player preserves the camera, motion, captions and assets. Changes stay in that copy. See the [architecture](ARCHITECTURE.md) and [expressiveness audit](EXPRESSIVENESS.md).
