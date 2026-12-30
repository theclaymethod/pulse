# Pulse v6

A 48.4-second trailer without narration. It keeps v5's film and adds two beats: three characters acting on their cards, and four shaders that follow the trailer's own soundtrack. The soundtrack is now made by Bloodsynth alone. v2, v3, v4 and v5 are untouched.

From a checkout where `gpu/pulsegpu` and `bin/pulse` are built, and with Bloodsynth at `~/os/p/bloodsynth/target/bloodsynth` or named by `BLOODSYNTH`:

```sh
launch/pulse/v6/build.sh          # out/pulse/v6/Pulse-v6.mp4 and frames.jpg
launch/pulse/v6/build.sh stats    # one beat, then the cut
```

It ends with `bin/pulse verify`. Intermediates go to `.scratch/v6`, and the printed score is `.scratch/v6/build/score.wav`. The first build path-traces the brain, which takes several minutes on an M1 Max; later builds reuse it until brain.swift changes.

## The score

[score.sh](score.sh) holds every note and effect as a time in film seconds, writes a Bloodsynth score, foley sheet and mix, and prints them as 48 kHz PCM24 at −14 LUFS. The heartbeat speeds up from the hook to the race, stops for the freeze, and the mix drops to silence for 0.15 s before the crimson card and again before the close. Move a beat in `ORDER` in build.sh and the times in score.sh move with it by hand.

## The sound beat

The four shader films are rendered with the score itself as their music, from the second their beat starts (`SOUND_AT` in [clips.sh](clips.sh)). build.sh prints the score first and runs clips.sh again whenever the score is newer than those films, so the rings and sparks on screen are the ones heard.

## The closing card

[stats.tsv](stats.tsv) holds the three figures as `number|unit|caption`. Edit a row and run `build.sh stats`. Every figure must appear in [BENCHMARK.md](BENCHMARK.md). The race beat also uses that file's 2.5 s, 21 s, 30 lines and 158 lines, in race.wgsl, films.tsv and film.tsv.

## What is real

| Beat | On screen |
|---|---|
| hook | Patches from this repository's history, written by [diffs.sh](evidence/diffs.sh). [diffs.log](evidence/diffs.log) has the line count, 28,839 in two days |
| themes | The whole of [story.pulse](evidence/story.pulse), and the films `bin/pulse update` made from it in `update.bleed#Paper` and `#Signal`. Cut to five moments. Both films have the same 317 frames |
| cast | Three films `bin/pulse update` made, one card each: [cast-stick.pulse](evidence/cast-stick.pulse) in `#xkcd`, [cast-bird.pulse](evidence/cast-bird.pulse) in `#kurzgesagt` and [cast-pi.pulse](evidence/cast-pi.pulse) in `#3b1b`. The line under each sheet is that script's `actor` line |
| stack | `update/explainers/tickets.pulse` in Paper and Signal, a Bloodshot 3D render, the output of a native Blood program, and the brain |
| bearing | A thrust bearing rendered by Bloodshot |
| sound | Four films `bin/pulse update` made with `shader field`, `ribbon`, `beat` and `ink`, each with 4.8 s of this trailer's score as its music. The heartbeat there is one every 0.6 s, the 100 a minute on the first sheet. The trace under the sheets is drawn in WGSL on the same clock |
| wheelbeat | `pulse check` reports T12 at frame 698 when `films/orbits/straight.pulse` changes the ratio to 3. The wheel is redrawn in WGSL |
| race | Both benchmark films, revealed at their measured render times |

## The brain

[brain.swift](brain.swift) reads the two meshes the website shows, `brain-decimated.glb` for the faceted shell and `brain-model.glb` for the smooth core, and path-traces them with Metal ray tracing. The shell's 4,040 facets float apart as they do on the site, then lock on as obsidian when the veins land. [brain.sh](brain.sh) runs it. `BRAIN_MODELS` names the folder with the meshes when it is not the website's own checkout.

## Remaking the clips

`clips.sh` makes the seven cast and sound films. The rest are made by hand:

```sh
bin/pulse update launch/pulse/v6/evidence/story.pulse -o launch/pulse/v6/clips/story-Paper.mp4 \
    --voice edge:en-US-AvaMultilingualNeural --rate +55% --theme update/themes/update.bleed#Paper
```

Make Paper and Signal one after the other, and check that both have the same frame count: each fetches its own narration, and its length can differ by a few frames. The tickets clips use `--rate +60%`. The frames each beat takes are in [films.tsv](films.tsv).

## Files

| File | Holds |
|---|---|
| [text.tsv](text.tsv), [hook.tsv](hook.tsv), [film.tsv](film.tsv) | Every string on screen, and code files drawn as pages |
| [films.tsv](films.tsv) | The clip each beat plays and how it is cut |
| hook, title, themes, cast, stack, bearing, sound, wheelbeat, race, stats, close `.wgsl` | One beat each. The first line gives length, layer count and word list |
| [common.wgsl](common.wgsl) | What every beat shares |
| [score.sh](score.sh) | Instruments, the heartbeat and the cue list in film seconds, for Bloodsynth |
| [clips.sh](clips.sh) | Renders the cast and sound films |
