# Pulse v5

A 38.8-second trailer without narration. It keeps v4's film and changes two beats: an untimed script now plays beside its film in two Bleed themes, and the stack ends in the real 3D brain from claymethod's website. v2, v3 and v4 are untouched.

From a checkout where `gpu/pulsegpu` and `bin/pulse` are built:

```sh
launch/pulse/v5/build.sh          # out/pulse/v5/Pulse-v5.mp4 and frames.jpg
launch/pulse/v5/build.sh stats    # one beat, then the cut
```

It ends with `bin/pulse verify`. Intermediates go to `.scratch/v5`. The first build path-traces the brain, which takes several minutes on an M1 Max; later builds reuse it until brain.swift changes.

## The closing card

[stats.tsv](stats.tsv) holds the three figures as `number|unit|caption`. Edit a row and run `build.sh stats`. Every figure must appear in [BENCHMARK.md](BENCHMARK.md). The race beat also uses that file's 2.5 s, 21 s, 30 lines and 158 lines, in race.wgsl, films.tsv and film.tsv.

## What is real

| Beat | On screen |
|---|---|
| hook | Patches from this repository's history, written by [diffs.sh](evidence/diffs.sh). [diffs.log](evidence/diffs.log) has the line count, 28,839 in two days |
| themes | The whole of [story.pulse](evidence/story.pulse), and the films `bin/pulse update` made from it in `update.bleed#Paper` and `#Signal`. Cut to five moments. Both films have the same 317 frames |
| stack | `update/explainers/tickets.pulse` in Paper and Signal, a Bloodshot 3D render, the output of a native Blood program, and the brain |
| bearing | A thrust bearing rendered by Bloodshot |
| wheelbeat | `pulse check` reports T12 at frame 698 when `films/orbits/straight.pulse` changes the ratio to 3. The wheel is redrawn in WGSL |
| race | Both benchmark films, revealed at their measured render times |

## The brain

[brain.swift](brain.swift) reads the two meshes the website shows, `brain-decimated.glb` for the faceted shell and `brain-model.glb` for the smooth core, and path-traces them with Metal ray tracing. The shell's 4,040 facets float apart as they do on the site, then lock on as obsidian when the veins land. [brain.sh](brain.sh) runs it. `BRAIN_MODELS` names the folder with the meshes when it is not the website's own checkout.

## Remaking the themed clips

```sh
bin/pulse update launch/pulse/v5/evidence/story.pulse -o launch/pulse/v5/clips/story-Paper.mp4 \
    --voice edge:en-US-AvaMultilingualNeural --rate +55% --theme update/themes/update.bleed#Paper
```

Make Paper and Signal one after the other, and check that both have the same frame count: each fetches its own narration, and its length can differ by a few frames. The tickets clips use `--rate +60%`. The frames each beat takes are in [films.tsv](films.tsv).

## Files

| File | Holds |
|---|---|
| [text.tsv](text.tsv), [hook.tsv](hook.tsv), [film.tsv](film.tsv) | Every string on screen, and code files drawn as pages |
| [films.tsv](films.tsv) | The clip each beat plays and how it is cut |
| hook, title, themes, stack, bearing, wheelbeat, race, stats, close `.wgsl` | One beat each. The first line gives length, layer count and word list |
| [common.wgsl](common.wgsl) | What every beat shares |
| [audio.sh](audio.sh) | Instruments and the cue list in film seconds |
