# Editing this film

Open `project.json` in Bloodshot. The timeline markers name turns, spoken phrases and key landings. Each entry in `sources/` is either an editable child project or a copy of a recording, with its cue sheet or mix where supplied. Source audio lives on the parent.

Edit `pulse/film.pulse` to change the direction. It is the expanded, portable script with the selected takes. Run `pulse check pulse/film.pulse --native` in this directory. The original and packaged child pins are in `pulse/locations.json`. The archived `original.pulse` in a delivery retains its original project-relative paths.

```sh
bloodshot project validate project.json --preflight
bloodshot project still project.json --at f30 -o frame.png
bloodshot project render project.json -o edited.mp4
```

`native/` contains the Pulse layer, its renderer, local takes and the checked score. It draws the captions and the native subjects. External placements are intentionally empty in that layer. Render the parent for the complete picture.

For a new script or a retake, keep this folder and run `pulse project FILM.pulse --revise THIS_FOLDER -o NEW_FOLDER --movie`. Changes to a child’s artwork and new independent parent layers carry over. A changed source clock, changed generated timing or competing edits require an explicit choice. Adopt a changed source in the cast and check its pin, or export a fresh cut separately.

`conform.json` records the samples checked at export. `generated.json` is the baseline for the next revision. `revision.json` in a revised export shows changed placements against the previous parent. A later hand edit requires a fresh preflight.
