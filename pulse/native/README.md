# Editing a Bloodshot film

If this directory is the `native/` layer of a parent project, render the whole
film with `bloodshot project render ../project.json -o movie.mp4`. Its editable
children and sound live on separate tracks. To rebuild only the native layer,
run `./build.sh` followed by `./film --layer -o pulse.mp4` here. A revision will
flag hand edits to this generated layer. Make lasting painter changes in the
packaged Pulse sources or the original project.

Run these commands from this directory with a configured Bloodshot SDK and ffmpeg.
The accompanying `stack.lock.json` identifies the source revisions used for compatibility checks. Set `BLOODSHOT_SDK` to the absolute directory of the matching configured SDK before rebuilding.

```sh
./build.sh
./film --lint
./film -o movie.mp4
```

Change shot aims, durations, channel moves and captions directly in `scene.json`. Times are zero-based frames. Re-run the film after a data edit. Change `src/stage.blood` for composition or `src/roulette.blood` and `src/things.blood` for drawing, then rebuild.

For custom subjects, edit `src/shot_NAME.blood`. The generated `src/ports.blood` maps the ordered controls into each painter's typed arguments. Rebuild after a source edit. Values in `score.signals` are already sampled. Editing the formula string will leave the samples unchanged.

Template graphics are silent clips under `media/`. Their `progress` control selects a frame and `opacity` controls the layer. Edit `desk_x`, `desk_y` and `desk_scale` on the subject to reposition it. Edit the original graphic in Pulse and export again to change its internal drawing, or replace the layer with a Blood painter here.

This is an independent copy. It reads no Turn script and runs no Pulse authoring checks. Keep the channel order, counts and clock consistent. Bloodshot still verifies the render. Take files and recording plates are local. Text excerpts are embedded.
