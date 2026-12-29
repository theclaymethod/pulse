# Authoring Pulse Updates

Pulse updates are plain-text scene files checked by [story.blood](src/story.blood) and rendered at 30 fps on a 1080×1440 canvas (see [CONTRACT.md](CONTRACT.md)).

## File structure

- Blank lines and `#` comments are ignored.
- Separate tokens with a single ASCII space; consecutive spaces fail validation.
- Open with `update <TITLE>` and close with `end <FRAME>` (exclusive, `1..108000`, strictly greater than the last cue frame). Nothing may follow `end`.
- Cues must be in non-decreasing frame order (`0..107999`). Presentation order breaks ties on identical frames.

## Animated diagram API

Declare nodes with stable keys before referencing them. Coordinates are pixel centers inside the safe area `x: 150..930`, `y: 370..1180`.

| Statement | Syntax | Checked rules |
|---|---|---|
| Node | `node KEY X Y LABEL` | Unique `KEY`; `X` in `150..930`; `Y` in `370..1180`; `LABEL` ≤ 16 bytes. |
| Flow | `FRAME flow FROM TO` | Both keys declared; `FROM != TO`. Endpoint tracks `move`. |
| Move | `FRAME move KEY X Y` | `KEY` declared; `X` in `150..930`; `Y` in `370..1180`. |
| State | `FRAME state KEY STATE` | `KEY` declared; `STATE` is `ready`, `running`, `failed`, or `passed`. |

## Narrative & evidence cues

All narrative cues except `proof` and `code` must be ≤ 38 bytes:

- **Required:** `goal`, `change`, `criterion` (before `proof`), `proof` (before `decision`), `limit`, `decision`.
- **Optional:** paired `before` and `after`, `mechanism`, and `code`.
- **Proof syntax:** `FRAME proof RELATIVE_PATH EXACT_LINE` — resolves `RELATIVE_PATH` against the story file's directory and checks that `EXACT_LINE` matches an entire line verbatim. It confirms citation, not experiment validity.

## Example

See [wgsl-titles.update](examples/wgsl-titles.update) for a 12-second (`end 360`) update covering all four node states, `flow`, `move`, `before`/`after`, `mechanism`, `limit`, and a live `proof` line from [titles.wgsl](../launch/shaders/titles.wgsl).

Check or render with:

```sh
update/program update/examples/wgsl-titles.update --check
update/program update/examples/wgsl-titles.update --backend ffmpeg -o out/wgsl-titles.mp4
```

## Interface feedback

1. **No edge teardown on `flow`:** There is no `unflow` or flow duration, so an old dependency edge (`flow atlas shader`) remains drawn even after the retired node is moved aside during a refactor.
2. **Proof cannot cite indented or multi-space lines:** `row.split(" ")` rejects empty tokens (`w.contains("")`), which prevents citing indented code, pretty-printed JSON, or padded tables. Preserving the remainder of a `proof` line after `RELATIVE_PATH` would fix this.
3. **Asymmetric length bounds:** Narrative cues cap at 38 bytes and node labels at 16 bytes, while `update TITLE` and `proof` lines are uncapped and can overflow the 1080px frame without renderer wrapping.
4. **No `move` duration or overlap check:** `move KEY X Y` cannot distinguish a snap from a timed glide, and the checker does not warn when two nodes land on identical coordinates.

## Show the actual actions

Use `FRAME code RELATIVE_PATH LINE` to display a nonempty source line, numbered from one. The compiler reads the file beside the script at build time. The [replay example](../launch/swarm/replay.pulse) cuts from the recorded build command to its assertion, then replaces the code with a comparison. The matched proof text wraps separately below it.

Keep the graph in the upper half when using code or comparisons. The renderer reserves the lower area for those lines. Check the rendered result for collisions after moving nodes.
