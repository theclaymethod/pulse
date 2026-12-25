# explainer-dsl (Beat v1.1)

Beat is a typed language for fast visual explanation. A `.beat` deck is typechecked (budget refinements, JSON/CSV metric & media & numeral provenance, narrative typestate, and pre-render craft checks for safe margins, holds, contrast, and font floors), lowered to effect operations, and handed to a handler: `square` (1080x1080), `reel` (1080x1920), `landscape` (1920x1080), `essay` (static interactive HTML), `sheet` (contact-sheet PDF), or `publish` (real drop uploader), all from one source.

Beat v1.1 adds 5 typed, aspect-independent Swiss-editorial data-visualization primitives (`bar_compare`, `pareto_scatter`, `spark_trend`, `waterfall_delta`, `matrix_heatmap`) with strict JSON/CSV provenance (`E0308` / `E0309`), static pre-render craft checks (`E0601`-`E0605`), and closed-loop `beat eval` / `beat render --eval --strict` integration with `~/.local/bin/video-eval`.

Design and research: [LANGUAGE_SPEC.md](LANGUAGE_SPEC.md). v1.1 proof: `beat_v11_dataviz_hillclimb_proof.png`.

```
beat check   examples/font_computers_v11.beat
beat check   examples/bad_claim.beat                 # type errors, exit 1
beat trace   examples/minimal.beat                   # flat effect program
beat render  examples/font_computers_v11.beat --target square|reel|landscape|all --eval --strict
beat eval    out/font_computers_v11.reel.mp4 --strict
beat watch   examples/beat_ships.beat                # auto-recheck & rebuild essay on save
beat publish examples/beat_ships.beat --drop-url URL # dry-run by default; add --execute to upload
beat targets
```

Tests and proof build:

```
PYTHONPATH=. .venv/bin/pytest -q
.venv/bin/python tools/build_v11_proof.py
```

Installed CLI wrapper: `~/.local/bin/beat`. Needs `python3` 3.11 or newer. Video targets need `~/.local/bin/fast-explainer` or Google Chrome + `ffmpeg`; `beat eval` uses `~/.local/bin/video-eval`.
