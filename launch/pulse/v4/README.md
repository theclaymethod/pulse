# Pulse v4

A 38.8-second trailer without narration. It keeps v3's crimson engine and adds the stack, the benchmark's own films and a header line on every beat. v2 and v3 are untouched.

From a checkout where `gpu/pulsegpu` and `bin/pulse` are built:

```sh
launch/pulse/v4/build.sh          # out/pulse/v4/Pulse-v4.mp4 and frames.jpg
launch/pulse/v4/build.sh stats    # one beat, then the cut
```

It ends with `bin/pulse verify`. Intermediates go to `.scratch/v4`.

## The closing card

[stats.tsv](stats.tsv) holds the three figures as `number|unit|caption`. Edit a row and run `build.sh stats`. Every figure must appear in [BENCHMARK.md](BENCHMARK.md). The race beat also uses that file's 2.5 s, 21 s, 30 lines and 158 lines, in race.wgsl, films.tsv and film.tsv.

## What is real

| Beat | On screen |
|---|---|
| hook | Patches from this repository's history, written by [diffs.sh](evidence/diffs.sh). [diffs.log](evidence/diffs.log) has the line count |
| run | The benchmark's Pulse arm: its whole 30-line script and the film it rendered, cut to five moments |
| pixel | The contour shader before and after `ed8cbaa`, run at its own pixel centres |
| stack | A Bleed layout drawn by Bloodshot, a Bloodshot 3D render, and the output of a native Blood program |
| bearing | A thrust bearing rendered by Bloodshot |
| wheelbeat | `pulse check` reports T12 at frame 698 when `films/orbits/straight.pulse` changes the ratio to 3. The wheel is redrawn in WGSL |
| race | Both benchmark films, revealed at their measured render times |

## Files

| File | Holds |
|---|---|
| [text.tsv](text.tsv), [hook.tsv](hook.tsv), [film.tsv](film.tsv) | Every string on screen, and code files drawn as pages |
| [films.tsv](films.tsv) | The clip each beat plays and how it is cut |
| hook, title, run, pixel, stack, bearing, wheelbeat, race, stats, close `.wgsl` | One beat each. The first line gives length, layer count and word list |
| [common.wgsl](common.wgsl) | What every beat shares |
| [audio.sh](audio.sh) | Instruments and the cue list in film seconds |
