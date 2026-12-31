# Bleed Themes, Character Acting & Math Geometry

## 16 Bleed Themes (`update/themes/update.bleed`)

Inspect tokens with `bin/pulse bleed tokens update/themes/update.bleed --mode Signal` (`./bleed/build.sh` builds the `.bleed` compiler).

- **Base:** `Paper`, `Signal`, `Blueprint`, `Poster`.
- **Creator:** `kurzgesagt`, `xkcd`, `mustard`, `vox`, `3b1b`, `wendover`, `welch`, `fireship`, `riso`, `blood`, `codingtrain`.
- **Knit:** `knit` (black wool, bone type, crimson yarn). Pair with `shader knit` before the first card; hold cards >= 2 s; MP4s over 9.5 MB auto-compact under 10 MB.

- **Diagram and code states:** `idle|enter|active|done` × `_fill|_stroke|_edge|_label|_width|_scale|_opacity`, plus `state_frames` and `code_add|code_remove|code_focus`. All optional; `active_fill` alone restyles every diagram. Defaults and ranges: `update/AUTHORING.md` → Diagram and code states.

## Stage-Integrated Acting & Two-Character Dialogue

```text
explain Why Friday Deploys Break
hook Friday at *4:55 PM*
actor stick celebrate at left | Ready to ship!
actor ponytail shrug at right | On a Friday?
say Two characters trade dialogue right on stage.
```

Write 1 or 2 `actor RIG POSE [at TARGET] [| BUBBLE]` lines right after a kinetic card, before `say`. Two actors default to `left` and `right` facing each other below the card (or flanking a diagram on `16:9` widescreen) with non-overlapping fused bubbles and auto-suppressed bottom captions.

- **Rigs:** `stick`, `ponytail`, `hat` (XKCD), `bird`, `bird2` (Kurzgesagt Bauhaus duck), `pi`, `pi2` (3B1B).
- **Poses:** `point`, `push`, `lift`, `shrug`, `think`, `react` (`surprised`), `celebrate`, `walk`, `listen`.
- **Bubbles:** up to 32 chars (`think` uses thought dots); omit a listener's bubble to keep focus on the active speaker.

## Coordinate Planes & Curves (3B1B Style)

- `plane X, Y` (axis labels <= 10 chars)
- Up to 3 vectors: `| vec NAME: X,Y` (coords −4..4, trailing `*` highlights)
- Optional curve with live animated tangent: `| curve sin|cos|parabola|exp|line`
