# Beat v3

Beat v3 checks a story, its evidence and its narration before emitting an editable Bloodshot project or a Chrome player. The CLI, parser, checker, score and emitters are Blood. The existing Python CLI and its source files remain separate.

## Build and check

Use Blood 0.0.23 with its matching std-store and a native C toolchain. Run these commands from the repository root. The executable is native. Movie rendering needs Bloodshot on PATH and a Mac with Metal. Narration uses the external audio tools listed below.

```sh
mkdir -p .scratch
(cd beat3 && blood check && blood lint && blood build --release -o ../.scratch/beat3)
B=.scratch/beat3
F=beat3/examples/beat_ships.beat
$B check "$F" --format json
$B explain "$F" --json
$B score "$F" -o .scratch/score.json
$B export "$F" --engine bloodshot -o .scratch/bloodshot.json
bloodshot project validate .scratch/bloodshot.json --preflight
$B render "$F" --engine bloodshot -o .scratch/film.mp4
$B export "$F" --engine chrome -o .scratch/film.html
```

Use a fresh output name for each render. The movie and its adjacent `.bloodshot.json` project are a pair. The project uses absolute paths to the checked local media. Recheck and re-export after moving or changing those files. The standalone Chrome page embeds images, needs WebGPU and accepts `?frame=332` for inspection. Use `--target square`, `--target portrait` or `--target reel` to override the source aspect.

## Write a film

For an illustration without proof, start with this complete file.

```beat
film(
  mode = concept,
  aspect = ratio(w = 3, h = 4),
  story = [
    open(view = poster(title = "Start here"), time = hold(span = 1s)),
    close(view = poster(title = "Done"), time = hold(span = 700ms)),
  ],
)
```

For a proof film, omit `mode` or write `mode = proof`. Declare evidence in **bind**, a record whose keys become reference names. A prove beat must display a new source. The following example uses a real numeric leaf from the repository.

```beat
film(
  title = "Compiler checks",
  bind = { m = metrics(path = "examples/evidence/metrics.json", recipe = "pytest -q") },
  story = [
    open(view = poster(title = "What failed?"), time = hold(span = 1s)),
    prove(
      view = stat(title = "Bad decks caught", value = $m.bad_programs.caught),
      time = say(text = "The checker caught {$m.bad_programs.caught} bad decks."),
    ),
    close(view = poster(title = "Review the failures"), time = hold(span = 1s)),
  ],
)
```

Resolve evidence paths from the CLI working directory. Run `beat3 lock FILE` before the first check of a new project. It records full BLAKE3 hashes in a JSON object named `beat.lock` next to FILE. Use `--lock PATH` to select a different file. A lock describes one deck's evidence set. A changed set requires an explicit `lock FILE --update` after review. Recipes are provenance strings and never execute.

Read [the language reference](SPEC.md) for the complete call shapes. [Beat ships](examples/beat_ships.beat) includes claims, cue marks and comparison panels. [Kinetic 3D](examples/kinetic_3d.beat) requires a missing bearing.glb and its own evidence pins. It intentionally fails closed in this checkout.

## Inspect the result

The exit codes are 0 for success, 1 for a rejected story and 2 for incorrect arguments. `check --format json` returns a `beat.diag/3` report. Apply a suggested edit only to the exact reported revision, after reviewing its wording. The checker runs each candidate independently on a revised in-memory buffer. `errors_after` is the resulting count. A fix can leave other errors.

`explain --json` includes the report, the score, and source, asset and serialized score sizes in bytes. A failed explanation is for debugging only. `score`, `export` and `render` refuse invalid input. `bench FILE` prints 100 warm in-process durations in nanoseconds, including source and lock reads, evidence hashing, parsing, verification and report encoding. Measure process launch separately.

## Render a narrated movie

Install `edge-tts`, FFmpeg (including `ffprobe`) and, for marked phrases, `mlx_whisper` with the `mlx-community/whisper-large-v3-turbo` model on Apple silicon. The first alignment can download the model. Edge sends the expanded spoken text to Microsoft's online speech service. Whisper runs locally. The compiler and all timing, alignment checks and project generation run in Blood.

```sh
uv tool install edge-tts
uv tool install mlx-whisper
.scratch/beat3 render beat3/examples/voiced.beat --voice deck -o .scratch/voiced.mp4
bloodshot project validate .scratch/voiced.mp4.bloodshot.json --preflight
```

Use `--voice deck` to read an Edge speaker from the film, or override it with `--voice andrew`, `--voice ava` or `--voice ryan`. The corresponding IDs are `edge:en-US-AndrewMultilingualNeural`, `edge:en-US-AvaMultilingualNeural` and `edge:en-GB-RyanNeural`. With no flag, rendering stays silent and offline.

For metered speech, explicitly select `--voice gemini-lite:Kore` (or another supported Gemini voice). Check `ai-budget status` for active audio coverage and sufficient headroom first. Start your local API Budget Guard proxy on port 4000. Beat checks active status, previews each `gemini-api tts` request with `--dry-run`, then uses `gemini-3.8-flash-lite-tts` through `http://127.0.0.1:4000/gemini` with project `explainer-dsl`. A rejected request stops the render. Selecting a deck alone cannot trigger paid speech.

The [voiced example](examples/voiced.beat) uses the existing diagnostics image and lock. Its moving lens magnifies a photo along normalized canvas coordinates. In `[right on cue](again)`, the brackets select the second occurrence. `word_slam(at = again, over = again)` accents matching poster words at their individual measured onsets. Use one to eight space-separated words, optionally preceded by a heading and a newline. Set `stagger` for a fixed delay instead. The last word needs at least three animation frames. Mark whole words in English. A transcript mismatch, incomplete word, missing timestamp or out-of-range motion stops rendering with E0703.

The internal rate has a 1.5× floor. Each take is decoded as audio only to 48 kHz PCM WAV with a 35 ms tail fade. Without a span, the WAV sample count sets the beat length, rounded up to a frame. Explicit spans pad short speech and reject overruns. Beat rechecks the measured budget and masters the full timeline to −14 LUFS with a −1 dBTP ceiling. Keep the adjacent `.mp4.voice/` directory with the editable project. It contains the takes, word transcripts for cued beats, measured `score.json` (cue and motion frames relative to the beat), `loudness.json` and `master.wav`. Failed attempts retain their files for inspection. Choose a fresh output name to retry.

## Current limits

Standalone scores and silent exports use explicit spans or estimated narration at 60 fps. They preserve cue references and render timed wipes. Speech alignment, loupe and word slam require a voiced Bloodshot render. Stage continuity checks prior view and model identity without computing a 3D pose. Stage3D export fails closed. The Chrome target is an HTML player for stills and generated layers, with CPU text rasterization and WebGPU presentation. It does not encode a movie. Chart and tensor rows use the bar layout. The CLI does not publish, generate essays or produce a PDF.
