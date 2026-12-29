# Why Pulse separates a cutaway from a change of state

The [language design](TOOLCHAIN.md) keeps a small typed script compiled in Blood. A director can cut to an entire film with `insert` or move an existing subject to a named key with `drive`. After a cutaway, the subject is where the viewer left it. After a drive, the subject holds its new state. The [directing guide](SCENES.md) shows how to preserve that distinction across a retake, a camera cut and an edit in Bloodshot.

## How the three designs compared

Each cell gives the lead’s score followed by the independent reviewer’s score, each out of four. The reviewer read the proposals under letter names and checked their claims against the checkout. These are design judgments, not viewer preferences.

| Criterion | A · Fable | B · Astra | C · Neon |
|---|---:|---:|---:|
| Architecture and ownership | 4 / 4 | 4 / 3 | 3 / 3 |
| Teaching vocabulary and extension | 3 / 3 | 4 / 3 | 3 / 3 |
| Inserts, retiming and fidelity | 3 / 2 | 3 / 2 | 4 / 3 |
| Checks, repair and revision | 4 / 3 | 4 / 4 | 3 / 3 |
| Migration and evaluation | 3 / 3 | 4 / 3 | 3 / 2 |
| Total out of 20 | 17 / 15 | 19 / 15 | 16 / 14 |

Astra led my first pass on revision and evaluation. The reviewer tied Fable and Astra and chose Fable for its smaller maintenance cost. I agree with that choice of **Fable as the base**. An artist can start with a Bloodshot project and expose just its controls. Pulse can then patch the clips it owns. Supporting a second authoring path that reconstructs the script from arbitrary edits would make the meaning of a revision harder to establish.

- **Keep from Fable** the separation between the script, inspectable library declarations and native drawings. Compile-time guarantees stop at the declared interface. A named cue cannot establish what a viewer understood.
- **Take from Astra** precise take reuse, chapter boundary state, revision-aware edits, styles that shape motion and layout, and a transfer question after one viewing. Place chapters on the parent timeline, keep leaf projects editable, and ask for an explicit rendered intermediate if nesting would be too deep.
- **Take from Neon** the two verbs, persistent subject identity and the ability to hold a control fixed. Discover keys from the pinned source. Never infer permission to run native code from a matching digest.

None of the three specified all the timing and sound rules. A single `go` hides who owns the clock. An insert placed merely “at” a word leaves its duration and narration ambiguous. The combined design gives an independent scene its own time, lets a silent insert cover a measured phrase, and gives a word landing an explicit duration. Two names for one source must retain independent state. When intervals conflict, show both lines and the overlapping frames.

## What has been checked

The [elevator script](films/lift/distance.pulse) and [rolling wheel script](films/orbits/straight.pulse) passed the native checker. Their cuts span 596 and 4,400 frames at 30 fps. They exercise the existing syntax.

The first playback experiment used manually assembled Bloodshot projects. The compiler now produces the placements directly. Two separate examples illustrate what survives a retake.

- In the [intercut elevator lesson](films/intercut/README.md), adding “all the way” stretches the climb from 41 to 50 frames. The landing moves from frame 174 to 185. The original two-second insert occupies frames 311 through 370. On either side of that insert, the car holds child frame 105. The exported project also preserved an independent artist layer through a revision.
- In the [Studio example](SCENES.md#try-a-one-word-retake), adding “exactly” stretches a 24-frame phrase to 36 frames. The shot starts at film frame 150 in both readings. It reaches the same source frame 36 at film frame 174 or 186, respectively.

These observations establish timing and edit behavior. Viewer understanding and preference remain open. Compare the complete cuts with sound in both presentation orders. Ask viewers to use the explanation on a new case, then ask which edit they preferred.
