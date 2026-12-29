# Authoring Pulse updates

A Pulse update is a plain-text file checked by [story.blood](src/story.blood) and rendered at 30 fps on a 1080×1440 canvas (see [CONTRACT.md](CONTRACT.md)).

## Storytelling and pacing

- **Assume zero prior context.** Introduce what a tool, repo, or concept is in one plain sentence before citing metrics or internals.
- **Focus on 2–3 key points.** Do not cram every technical fact into one update. Cut anything that does not serve the main takeaway or decision.
- **Keep it snappy (~15–22 s).** Cut briskly across multiple layouts (`brief`, `trace`, `diff`, `compare`, `choices`, `map`, `rig`) instead of lingering on one page, leave zero dead holds, and use `--rate +60%` to `+75%` for internal briefings.

## Pick the layout by the question the viewer is asking

Each layout does one job. Start in `brief`. Cut to another layout only for the part of the update that asks its question, then cut back.

| Layout | The viewer asks | Use when | Never use when |
|---|---|---|---|
| `brief` (default) | What do I need to know or decide? | Status, a decision, a tradeoff. The update is a statement. | You have a structure to show. Cut to the layout that fits it. |
| `diff` | What changed in the code? | You can point at the source line, or at one line that was replaced by another. | The change is a number or a behavior with no line to cite. |
| `compare` | What got better or worse? | The same measure exists before and after: counts, times, sizes, results. | There is only one side, or the two values measure different things. |
| `choices` | What did the agent decide that I did not ask for? | A call beyond the prompt that the owner may want to overrule. | The work was required, or nothing was rejected. |
| `map` | How do the parts connect? | A real pipeline, hierarchy, handoff or architecture. Every node feeds or is fed by another. | The items are a list, a team or a set of peers. A list is not a topology. |
| `trace` | What happened, in what order? | Causal steps, a replay, a debugging path. Order carries meaning. | The items could be shuffled without loss. |

One example of each is in [examples](examples): [brief](examples/brief.update), [diff](examples/diff.update), [compare](examples/compare.update), [choices](examples/choices.update), [map](examples/map.update), [trace](examples/trace.update).

`brief` is one page that fills in as it is told, so its last frame reads as the whole update. The other layouts put the current statement at the top, their structure in the middle and the evidence and the limit below.

## Focus

The newest cue on screen is lit at full strength with an accent rail or, on the map, a tinted box. Earlier cues dim to stay readable behind it, and about a second after the decision lands they come back up. Cue frames are how you steer the eye: give each beat its own frame, and put two cues on one frame only when both should be read together.

## File structure

- Blank lines and `#` comments are ignored. Separate words with a single space.
- Open with `update TITLE`, then an optional `layout NAME` and any `node` lines. Close with `end FRAME` (exclusive, `1..108000`, after the last cue).
- Cues are `FRAME kind text`, in non-decreasing frame order. Presentation order breaks ties.
- Length limits count characters, not bytes.

## Statements, in every layout

| Cue | Syntax | Rules |
|---|---|---|
| Goal, change, mechanism, limit, decision | `FRAME goal TEXT` | At most 38 characters. `goal`, `change`, `limit` and `decision` are required. |
| Criterion | `FRAME criterion TEXT` | Required, and before the first `proof`. |
| Proof | `FRAME proof FILE LINE` | Required, and before `decision`. `FILE` is relative to the update. `LINE` must be one whole line of it; indentation and repeated spaces are ignored. It confirms the citation, not the experiment. |
| Spoken line | `FRAME say TEXT` | At most 240 characters. Heard, not drawn. See narration below. |
| Cut | `FRAME layout NAME` | Switches the page. A body cue is refused unless its layout is on screen. |
| Project rig | `FRAME rig PATH [CAPTION]` | 1-line cutaway to a pre-created project rig (`.mp4`, `.mov`, `.webm`, `.png`, `.jpg`, `.jpeg`) relative to the update file. Verified at `--check` time; stays on screen until the next `FRAME layout NAME`, `FRAME rig`, or `end`. Optional caption up to 38 characters. |

## Body cues, each in its own layout

| Layout | Cue | Rules |
|---|---|---|
| `brief`, `diff` | `FRAME before TEXT` then `FRAME after TEXT` | At most 38 characters each. `brief` sets them as a sentence pair, `diff` as a removed and an added line. |
| `diff` | `FRAME code FILE N` | Shows line `N` of `FILE` with its number. The last four stay on screen. |
| `compare` | `FRAME delta LABEL \| BEFORE \| AFTER` | 1 to 3 rows. Label up to 30 characters, values up to 22. Values that open with a non-negative number get bars on one scale and a percentage. |
| `choices` | `FRAME choice CHOSEN \| INSTEAD OF \| WHY` | 1 to 3 choices, in the column order of an Assumptions Log row. Chosen and rejected up to 34 characters, the reason up to 64. All three parts are required. |
| `map` | `node KEY LABEL` before the first cue | Label up to 20 characters. No coordinates: each node sits one level below the deepest node that feeds it. At most 5 levels and 3 nodes side by side. A node with no flow is refused. |
| `map` | `FRAME flow A B`, `FRAME unflow A B` | Both nodes declared and different. A flow that closes a loop is drawn but moves nothing. |
| `trace` | `FRAME step KEY TEXT` | 2 to 6 steps, up to 34 characters each, numbered in order. |
| `map`, `trace` | `FRAME state KEY ready\|running\|failed\|passed` | `KEY` is a node or a step. |

## Narration

```sh
bin/pulse update FILE -o out/film.mp4 --voice edge:en-US-AndrewMultilingualNeural --rate +65%
```

`--voice edge:VOICE` speaks the `say` cues, or the statements when there are none, starting each line on its cue frame. `--rate` takes a percentage or a speed and defaults to `+50%` (`1.5x`). The mix is mastered to −14 LUFS and padded to the exact sample the last frame ends on. Dashes are spoken as pauses.

Pulse asks Edge once for the whole script and keeps the take beside the film in `FILM.mp4.voice`. A render with the same script, voice and rate reuses it. Delete the folder to speak again. Edge TTS runs through `PULSE_EDGE_TTS` if set, then `edge-tts`, then `uvx edge-tts`.

When a line runs past the next spoken cue, the render stops and names the frame to move it to:

```text
update.pulse:3 U2 Narration at +50% overruns its cues:
  line 3: the cue at frame 0 speaks until frame 71; move the next spoken cue from frame 72 to 74 or later
```

## Check and render

```sh
bin/pulse update update/examples/map.update --check
bin/pulse update update/examples/map.update -o out/map.mp4
bin/pulse verify out/map.mp4 --frames 500
```

A failed proof names what it looked for: `U1 No matching evidence line. Expected line "PASS 8 fixes + 5 MCP" in replay.log`.

## Limits

The checker cannot tell a true flow from an invented one. Draw a flow only where one part hands something to another. `code` cites a line by number, so recheck it after the file changes. `compare` reads only the number a value opens with.
