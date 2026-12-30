# Pulse v7

A 48.4-second trailer without narration, cut from v6 on Pulse v2.2.0. v2 to v6 are untouched.

What changed from v6:

- The race and the closing card lead with tokens: 278 for the Pulse script against 2,470 for the HTML arm, counted with `tiktoken` `o200k_base`.
- The cast beat shows two characters trading lines on one card, the magenta duck and its blue partner, and the pi creature on a plane.
- The sound beat has a fifth shader, `knit`, where the card is knitted wool that unravels at the cut.
- The two films in the script beat no longer overlap during a wipe. Each wipe swaps the whole sheet under a two-frame flash, so two lines of text are never on top of each other.
- The score is exactly as long as the picture, and the glass pad sits an octave lower and darker.
- The master is encoded with x264 `-preset slow -crf 20` and comes to 30.5 MB, against 75 MB for v6. `MASTER_CRF` changes the figure.

From a checkout where `gpu/pulsegpu` and `bin/pulse` are built, and with Bloodsynth at `~/os/p/bloodsynth/target/bloodsynth` or named by `BLOODSYNTH`:

```sh
launch/pulse/v7/build.sh          # out/pulse/v7/Pulse-v7.mp4, frames.jpg and Pulse-v7-score.wav
launch/pulse/v7/build.sh stats    # one beat, then the cut
```

It ends with `bin/pulse verify`. Intermediates go to `.scratch/v7`. The first build path-traces the brain, which takes several minutes on an M1 Max; later builds reuse it until brain.swift changes.

## The score

[score.sh](score.sh) holds every note and effect as a time in film seconds, writes a Bloodsynth score, foley sheet and mix, and prints them as 48 kHz PCM24 at −14 LUFS, 2,323,200 samples, the length of the picture. The mix keeps no reverb tail past the last frame, and the last quarter second fades to silence. The heartbeat speeds up from the hook to the race, stops for the freeze, and the mix drops to silence for 0.15 s before the crimson card and again before the close. Move a beat in `ORDER` in build.sh and the times in score.sh move with it by hand.

Against v6, the glass pad plays its top notes an octave down with less brightness and level, the bell and the metal effects are darker and 1 to 2 dB quieter, and the reverb is damped more. Between 3 and 6 kHz the pad is 5.8 dB quieter and the whole master 2.0 dB quieter. Below 120 Hz the master is within 0.2 dB of v6, and the heartbeat, drone, silences and cut effects play at the times they did.

## The sound beat

The five shader films are rendered with the score itself as their music, from the second their beat starts (`SOUND_AT` in [clips.sh](clips.sh)). build.sh prints the score first and runs clips.sh again whenever the score is newer than those films, so the rings and sparks on screen are the ones heard. The knit film has two cards, so its wool unravels and knits again 2.4 s into the beat, on a heartbeat.

## The closing card

[stats.tsv](stats.tsv) holds the three figures as `number|unit|caption`. Edit a row and run `build.sh stats`. Every figure must appear in [BENCHMARK.md](BENCHMARK.md). The race beat also uses that file's 278 and 2,470 tokens, 8.9×, 0 retries, 2.5 s, 21 s and 182 fps, in race.wgsl, films.tsv and film.tsv. The 182 fps is an average over three other explainers, and the line on screen says so.

## What is real

| Beat | On screen |
|---|---|
| hook | Patches from this repository's history, written by [diffs.sh](evidence/diffs.sh). [diffs.log](evidence/diffs.log) has the line count, 28,839 in two days |
| themes | The whole of [story.pulse](evidence/story.pulse), and the films `bin/pulse update` made from it in `update.bleed#Paper` and `#Signal`. Cut to five moments. Both films have the same 317 frames. A laser crosses the sheet at each change of theme and the whole sheet changes under a flash. The last laser stops halfway and holds both |
| cast | Three films `bin/pulse update` v2.2.0 made, one card each: [cast-xkcd.pulse](evidence/cast-xkcd.pulse) in `#xkcd`, [cast-duck.pulse](evidence/cast-duck.pulse) in `#kurzgesagt` and [cast-pi.pulse](evidence/cast-pi.pulse) in `#3b1b`. The two lines under each sheet are lines of that script |
| stack | `update/explainers/tickets.pulse` in Paper and Signal, a Bloodshot 3D render, the output of a native Blood program, and the brain |
| bearing | A thrust bearing rendered by Bloodshot |
| sound | Five films `bin/pulse update` made with `shader field`, `ribbon`, `beat`, `ink` and `knit`, each with 4.8 s of this trailer's score as its music. The heartbeat there is one every 0.6 s, the 100 a minute on the first sheet. The trace under the sheets is drawn in WGSL on the same clock |
| wheelbeat | `pulse check` reports T12 at frame 698 when `films/orbits/straight.pulse` changes the ratio to 3. The wheel is redrawn in WGSL |
| race | Both benchmark films, revealed at their measured render times, beside the source each agent wrote and its token count |

## The brain

[brain.swift](brain.swift) reads the two meshes the website shows, `brain-decimated.glb` for the faceted shell and `brain-model.glb` for the smooth core, and path-traces them with Metal ray tracing. The shell's 4,040 facets float apart as they do on the site, then lock on as obsidian when the veins land. [brain.sh](brain.sh) runs it. `BRAIN_MODELS` names the folder with the meshes when it is not the website's own checkout.

## Remaking the clips

`clips.sh` makes the eight cast and sound films. The rest are made by hand:

```sh
bin/pulse update launch/pulse/v7/evidence/story.pulse -o launch/pulse/v7/clips/story-Paper.mp4 \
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
