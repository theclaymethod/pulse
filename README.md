# explainer-dsl (Beat v1.0)

Beat is a typed language for fast visual explanation. A `.beat` deck is typechecked (budget refinements, metric/media/string-numeral provenance, narrative typestate), lowered to effect operations, and handed to a handler: `square` (1080x1080), `reel` (1080x1920), `landscape` (1920x1080), `essay` (static interactive HTML), `sheet` (contact-sheet PDF), or `publish` (real drop uploader), all from one source.

Design and research: [LANGUAGE_SPEC.md](LANGUAGE_SPEC.md). v1.0 proof: `beat_v1_proof.png`.

```
beat check   examples/beat_ships.beat
beat check   examples/bad_claim.beat                 # type errors, exit 1
beat trace   examples/minimal.beat                   # flat effect program
beat build   examples/beat_ships.beat --target square|reel|landscape|essay|sheet|all
beat watch   examples/beat_ships.beat                # auto-recheck & rebuild essay on save
beat publish examples/beat_ships.beat --drop-url URL # dry-run by default; add --execute to upload
beat targets
```

Tests and proof build:

```
.venv/bin/python -m pytest -q
.venv/bin/python tools/build_v1_proof.py
```

Installed CLI wrapper: `~/.local/bin/beat`. Needs `python3` 3.11 or newer. Video targets need `~/.local/bin/fast-explainer`; the sheet target and proof builds need Google Chrome and `ffmpeg`.
