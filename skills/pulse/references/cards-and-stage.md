# Cards, Persistent Stage, UI Rigs & Shaders

## Header (Before First Beat)

- `explain TITLE` | `update TITLE` (`update` requires `goal`, `change`, `criterion`, `proof`, `limit`, `decision`).
- `aspect 3:4|16:9|9:16|1:1` (aliases: `portrait`, `landscape`, `reel`, `square`; default `3:4` `1080×1440`; CLI `--aspect` overrides). On `16:9` (`1920×1080`), Pulse reflows horizontally (left/right `versus`/`compare`/`fork`, wide reading measure, side-by-side actor + diagram, left-rail `keep` pins).
- `source @WHO` (credit at foot; `Request:` provenance shows on the opening beat only).
- `music PATH [DB]` (default `-22 dB`, works without `--voice`) · `node KEY LABEL` (for `map`).

## Kinetic Cards

| Family | Syntax |
|---|---|
| Headline / close | `hook TEXT` (`*stress*`) · `stamp TEXT` (accent flood) |
| Numbers | `stat VALUE \| LABEL` · `bars LABEL VAL \| ...` (commas/units, `*` highlights) · `tally N of M \| LABEL` (`M <= 600`; hollow rings for unlit) |
| Contrast | `versus OLD \| NEW` · `myth MYTH \| TRUTH` · `fork Q \| A \| B*` · `matrix H1, H2 \| ROW: A, B*` |
| Process | `steps A \| B \| C` · `pipeline A \| B \| C` · `stack A \| B* \| C` (`x2`) · `timeline WHEN WHAT \| ...` · `equation TERM: MEANING \| ...` |
| Data & state | `loop A \| B* \| C \| carry 26 -> 54 -> 82 passes` · `chart X1..X4 \| A: 10,25,45,80 \| B: 10,18,22,26 \| Gap` · `waterfall Gross 100 \| Fee -15 \| Net =65` · `lanes A: 0-40, 45-85 \| B: 0-60` |
| Evidence | `quote TEXT \| WHO` · `passage TEXT \| SOURCE` · `redact TEXT \| SOURCE` · `replay FILE [START..END]` (`highlight N`) |
| Formula | `tex "LATEX" [CAPTION]` (`\textcolor{accent\|good\|bad\|warn\|muted}{x}`; `\\` inside `aligned` breaks a line) |
| Diagram | `mermaid "flowchart TD; A[Write]-->B{Works?}" [CAPTION]` or `mermaid FILE.mmd` (flowchart ≤14 boxes, sequence ≤6 people and 12 messages) |
| Code | `code FILE [A..B] [highlight 3,5..6]` · `code "SNIPPET" LANG` · `diff OLD NEW` or `diff FILE.patch` (≤24 lines) |
| Surface | `surface ink` or `surface accent` on the line before a card |

## Persistent Stage

- `keep ID` (up to 2 pins) · `move ID top|bottom|left|right|center|corner|clear`
- On a kept `mermaid`: `focus ID Ship it, Test` · on `code`/`diff`: `focus ID 3,5..6`. Named → `active`, previous → `done`, rest → `idle`; add `as idle|active|done` to change only those. `B[Build]:::active` sets a box's resting state
- `focus ID TARGET` (`all` resets) · `accumulate ID VALUE [LABEL]` (`+N`/`-N`)

## Structured Pages

- `flow A B [+W]` / `unflow A B` / `state KEY passed|failed|running` (`map`)
- `step KEY TEXT` (`trace`) · `delta LABEL \| BEFORE \| AFTER` (`compare`)
- `choice CHOSEN \| INSTEAD OF \| WHY` (`choices`) · `code FILE N`, `before`, `after` (the `diff` page; one bare line number)

## UI Rigs & Focus Optics

- `rig PATH [CAPTION]` — full color by default (`.png`/`.jpg`/`.mp4`/`.mov`/`.webm`).
- `rig mono PATH [CAPTION]` (or `rig PATH mono [CAPTION]`) — optional linear-light monochrome treatment for UI captures when color is distraction.
- Walkthrough cues: `highlight X Y W H [LABEL]`, `click X Y [LABEL]`, `type X Y TEXT`, `zoom X Y SCALE`, `loupe X Y W H [LABEL]`, `hud A \| B*`, `wire LABEL X Y`.
- **Optical focus default (`dof8`):** `highlight` applies a 20-tap Metal Vogel-spiral radial depth-of-field blur (`8 px` sigma) + subtle ground haze outside the target rect with a crisp `2 pt` accent rim (`+0.42 ms/frame` with 78% dedup). Override via `--focus-mode flat|dim|dof4|dof8|dof14`.

## Shaders & Mid-Film Theme Cuts

- `shader NAME...` — `field`, `ribbon`, `beat`, `ink`, `knit`, or `none` (audio-reactive Metal; `ink` and `knit` are mutually exclusive; rests during `rig`).
- `theme MODE` — switch Bleed mode mid-film (hard cut across light↔dark polarity).
