# Beat v3

Beat v3 checks a story, its evidence and its narration before emitting an editable Bloodshot project or a Chrome player. The CLI, parser, checker, score and emitters are Blood. The existing Python CLI and its source files remain separate.

## Build and check

Use Blood 0.0.23 with its matching std-store and a native C toolchain. Run these commands from the repository root. The executable needs no interpreter. Only the movie command needs Bloodshot on PATH and a Mac with Metal.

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

## Current limits

The timeline uses explicit spans or estimated narration lengths at 60 fps. Exports are silent. Cue declarations retain phrase boundaries and references. There is no speech synthesis, measured word alignment, audio QA or guessed animation timing for cues. Both backends draw the checked static layers and time-based wipes. Loupe, word slam and explode remain in the score. Stage continuity checks prior view and model identity without computing a 3D pose. Stage3D export fails closed. The Chrome target is an HTML player for stills and generated layers, with CPU text rasterization and WebGPU presentation. It does not encode a movie. Chart and tensor rows use the bar layout. The CLI does not publish, generate essays or produce a PDF.
