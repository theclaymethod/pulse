# explainer-dsl (Beat v2.1)

Beat is a typed language for fast visual explanation. A `.beat` deck is typechecked (budget refinements, JSON/CSV metric & media & numeral provenance, narrative typestate, and pre-render craft checks for safe margins, holds, contrast, and font floors), lowered to effect operations, and handed to a handler: `square` (1080x1080), `reel` (1080x1920), `landscape` (1920x1080), `essay` (static interactive HTML), `sheet` (contact-sheet PDF), or `publish` (real drop uploader), all from one source.

### Choose a visual style

```sh
bin/beat check examples/font_computers_v11.beat --style obsidian
bin/beat render examples/font_computers_v11.beat --target square --style riso --profile v11 --voice qwen3 --music m3 -o out/pitch.mp4
bin/beat build examples/minimal.beat --target essay --style hinoki -o out/pitch.html
```

Use `--style` on `check`, `build`, `render`, `watch`, or when building from source with `eval` or `publish --build`. Omit it to keep the original renderer selection. The same deck, evidence hashes and narration work across styles. The build manifest records the style in its receipt.

| Style | Treatment |
| --- | --- |
| `swiss` | Archival paper, vermilion, strong rules and bottom-aligned headlines |
| `obsidian` | Slate panels on black, brass accents and a vermilion light |
| `hinoki` | Cypress and cedar, centered serif type and persimmon italics |
| `braun` | Matte gray, instrument ticks, orange progress against graphite and olive controls |
| `glass` | Translucent cards with highlighted edges over warm stone |
| `riso` | Cobalt type, coral overprint and a fine halftone on newsprint |

Styled videos use Beat's native frame renderer. Inline `media:` and `clip:` use the same aspect-fit geometry across styles. Legacy structured cards use the print layout where a native animation is unavailable, including stills and boxed loupe details for named proofs. For legacy camera moves, leave off `--style` and use the original named proof syntax.

The style registry in `explainer_dsl/styles.py` separates signal colors, data marks and text. The checker requires at least 4.5:1 for normal text and 3:1 for large type and data marks. These checks cover the renderer's palette. Source images and clips retain their original pixels.

To compare a six-beat deck across all styles, run `python tools/build_style_sheet.py pitch.beat -o out/styles.png`. This captures 36 settled square frames with Chrome and FFmpeg and arranges them in a 1080 by 1350 PNG.

### Put screenshots and clips in the video

Use one local image or video on a `hook`, `proof`, or `callout`. Paths resolve from the deck and enter its evidence manifest by SHA-256.

```beat
proof "The full editor" { media: "shots/editor.png"; for 2.4s }
proof "Drag to reorder" { clip: "demo.mp4"; say "Drag a row to move it." }
```

Reuse one screenshot without repeating the frame. `crop` and `loupe` take fractions of the source media, 0 to 1, so they hold at any resolution and aspect:

```beat
hook  "Real sun on *living paper*" { media: "app.png"; say "..." }
proof "Scrub the *hours*" { media: "app.png"; crop: [0.25, 0.5, 0.5, 0.45]; loupe: [0.6, 0.9, 2]; say "..." }
```

`crop: [x, y, w, h]` fills the plate with that region. `loupe: [x, y, zoom]` fades in a lens over the point, magnified 1.2 to 6 times relative to the plate.

Without framing, Beat fits the whole plate inside the Swiss safe area. Images support PNG, JPEG and WebP. MP4, MOV and WebM clips start at zero, play muted under the deck soundtrack and hold their final frame if short. The first inline plate selects the Swiss renderer for the whole video. Use the original named `proof shot "Title"` syntax for the legacy camera renderer.

### Film a product demo of a live page

`beat demo capture` drives a URL in headless Chromium and records crisp states plus the box of every named selector. `demo_stage` beats then zoom, click, type, spotlight and label by selector name, never by pixel.

```
pip install 'explainer-dsl[demo]'
beat demo capture examples/font_lab_demo.beat
beat render examples/font_lab_demo.beat -o out/font_lab_demo.mp4
```

The primitives, script format and error codes are in [LANGUAGE_SPEC.md](LANGUAGE_SPEC.md#product-demos).

### Check timing before you render

Run `beat check pitch.beat --voice qwen3 --profile v11` with the same overrides as your build. Before audio exists, Beat predicts Qwen3 line lengths from syllables and stressed words, with numerals expanded and acronyms spelled out (`explainer_dsl/timing.py`). On the ten decks it was fitted to, mean absolute duration drift is 2.2%, down from 13.3% in v1.2. On 13 other Qwen3 decks it is 4.0%. Cached audio replaces the prediction when present. `wpm` is words over screen time. W0607 flags a deck outside 220 to 310 WPM. W0608 flags a line longer than its card budget and says when the narration will run into the next beat.

Add `--auto-tempo` to `check`, `build` or `render` to replace the deck's tempo with the one between 1.35x and 2.05x that keeps the deck in 220 to 245 WPM with the fewest W0608 lines. If a line is too long at every tempo in that band, W0608 still reports it, so shorten the line. The choice ignores the voice cache, so `check` and `build` always agree.

W0606 marks a predicted gap over six seconds between substantial visual changes. Repeating the same image under a new name or changing only text on a paper layout may leave the picture too similar. Switch plates, `crop` to a different region, or set `surface: ink` or `surface: accent` on a `callout`. This check estimates scene changes from the deck. Clip motion, low-contrast cuts and external edits can change the result. Use `beat build pitch.beat --voice qwen3 --profile v11 --eval --strict` to measure the encoded frames.

Beat v1.1 adds 5 typed, aspect-independent Swiss-editorial data-visualization primitives (`bar_compare`, `pareto_scatter`, `spark_trend`, `waterfall_delta`, `matrix_heatmap`) with strict JSON/CSV provenance (`E0308` / `E0309`), static pre-render craft checks (`E0601`-`E0605`), and closed-loop `beat eval` / `beat render --eval --strict` integration with `~/.local/bin/video-eval`.

Design and research: [LANGUAGE_SPEC.md](LANGUAGE_SPEC.md). v1.1 proof: `beat_v11_dataviz_hillclimb_proof.png`.

```
beat check   examples/font_computers_v11.beat
beat check   examples/bad_claim.beat                 # type errors, exit 1
beat trace   examples/minimal.beat                   # flat effect program
beat render  examples/font_computers_v11.beat --target square|reel|landscape|all --voice qwen3 --music m3 --eval --strict
beat eval    out/font_computers_v11.reel.mp4 --strict
beat watch   examples/beat_ships.beat                # auto-recheck & rebuild essay on save
beat publish examples/beat_ships.beat --drop-url URL # dry-run by default; add --execute to upload
beat targets
```

### Local `$0` Audio Stack (Ranked Defaults)

From the Audio Audition Reel (zero paid API calls):

- **Voices (`--voice` or `voice "qwen3"` / `voice qwen3` in `.beat`):**
  1. **`V3` `qwen3`** (ranked #1): `mlx-audio` `Qwen3-TTS-12Hz-0.6B-CustomVoice-8bit` via `~/.venvs/mlx-audio` (gracefully falls back to `kokoro` `am_michael` if the venv is absent, or macOS `say` if Kokoro is absent).
  2. **`V2` `am_michael` / `v2`** (ranked #2): Kokoro v1.0 ONNX.
  3. **`V1` `af_heart` / `v1`** (ranked #3): Kokoro v1.0 ONNX.
  4. **`V4` `chatterbox` / `v4`**: `mlx-audio` `chatterbox-turbo-4bit` via `~/.venvs/mlx-audio`.
- **Music beds (`--music` or `music "m3"` / `music m3` in `.beat`):**
  1. **`M3` `m3`** (ranked #1): `x-space` Bun/JS DSP + Schroeder room reverb (`explainer_dsl/dsp/m3_xspace.mjs`; gracefully falls back to `m1` if `bun` is absent).
  2. **`M1` `m1`** (ranked #2): `fast-explainer` pure-Python DSP pulse (150 BPM).
  3. **`M2` `m2`** (ranked #3): `handstand` `sound.py` pure-Python felt piano + warm pad (Dmaj9 / Bm9).
- **Mixing & mastering:** ffmpeg `sidechaincompress` ducks the music bed smoothly under speech and masters the mix to **`-14.0 LUFS`** integrated (with `-1.0 dBTP`-safe limiting).

Tests and proof build:

```
PYTHONPATH=. .venv/bin/pytest -q
.venv/bin/python tools/build_v11_proof.py
```

Installed CLI wrapper: `~/.local/bin/beat`. Needs `python3` 3.11 or newer. Video targets need `~/.local/bin/fast-explainer` or Google Chrome + `ffmpeg`; `beat eval` uses `~/.local/bin/video-eval`.
