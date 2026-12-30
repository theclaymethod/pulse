---
name: pulse
description: Author, check, render, and verify Pulse explainer videos and agent updates with `bin/pulse` (pure Blood + Metal/Bloodshot + Bleed themes). Use when making short explainers, agent update briefings, UI walkthroughs, or diagnosing Pulse checks, themes, and narration.
---

# Pulse

Storytelling DSL compiled to native Blood + Metal/Bloodshot video (`1080×1440` portrait by default, `30 fps`, zero Python, zero WebGL; **278 tokens** vs. **2,470** for equivalent HTML — **8.9× fewer tokens**, `tiktoken o200k_base`).

- **Before writing:** run `bin/pulse update --help` (prints the entire format on one screen) and start from `update/templates/` (`article`, `longform`, `benchmark`, `mechanism`, `timeline`, `handoffs`, `report`).
- **Inner loop:** write plain text (one cue per line, no frame numbers), run `bin/pulse update FILE --check` (catches `U1`–`U4` + Bloodshot preflight motion/overflow/contrast before rendering).
- **Exact voice preflight:** pass `--check --voice ... -o FILM.mp4` so `--check` measures/caches the real take and reports exact frames and all `U4` (>5 s hold) violations in one pass.
- **Finish gate:** render with `-o FILM.mp4`, then run `bin/pulse verify FILM.mp4 --width 1080 --height 1440 --audio`.

## Quickstart

```sh
# 1. Build native Blood binaries (once per checkout)
./cli/build.sh && ./update/build.sh && ./delivery/build.sh

# 2. Voice-timed check (exact frames + Bloodshot preflight, zero video encoded)
bin/pulse update my.pulse --check \
  --theme update/themes/update.bleed#kurzgesagt \
  --voice gemini:Kore --rate +60% -o out/my.mp4

# 3. Render (reuses cached take) and verify
bin/pulse update my.pulse \
  --theme update/themes/update.bleed#kurzgesagt \
  --voice gemini:Kore --rate +60% -o out/my.mp4
bin/pulse verify out/my.mp4 --width 1080 --height 1440 --audio
```

Other CLI verbs:
- `bin/pulse update FILE --still OUT.png --at 2.0s` — render one frame for fast visual QA.
- `bin/pulse bleed tokens update/themes/update.bleed --mode Signal` — inspect Bleed theme tokens (`./bleed/build.sh` builds the native `.bleed` compiler).
- `bin/pulse speak` / `bin/pulse align` — standalone speech synthesis & alignment utilities.

## Write this

| Write | Not |
|---|---|
| `explain TITLE` (general explainer) or `update TITLE` (work report) | raw HTML/CSS or hand-keyframed timelines |
| Picture cue, then `say TEXT` on the next line | frame numbers on every line (only needed for manual timing) |
| Plain English a first-time viewer follows | file paths, ticket IDs, internal code names, or hype ("seamless") |
| `<= 20` spoken words per picture at `+60%` (`<= 5 s` hold) | 40-word paragraphs over one static card (`U4` error) |
| `keep ID` + `move ID top` + `focus ID ...` + `hook ...` on one `say` beat | wiping and redrawing the same diagram 4 times |
| `proof FILE LINE` citing a real line from a local log/file | invented metrics or unverified claims |

## Cards & Directives

**Header cues (before first beat):**
- `explain TITLE` | `update TITLE` — film kind (`update` requires `goal`, `change`, `criterion`, `proof`, `limit`, `decision`).
- `source @WHO` — subtle credit at foot (fades out cleanly before `rig`).
- `music PATH [DB]` — looping background track (default `-22 dB`, works even without `--voice`).
- `node KEY LABEL` — declare nodes for `map` (`flow A B`).

**Kinetic cards (centered, auto-choreographed):**
| Cue | Syntax |
|---|---|
| Headline / takeaway | `hook TEXT` (`*stress*`) · `stamp TEXT` (accent flood close) |
| Numbers & comparisons | `stat VALUE \| LABEL` · `bars LABEL VAL \| ...` (supports commas & units, `*` highlights) · `tally N of M \| LABEL` (`M <= 600`) |
| Contrast & logic | `versus OLD \| NEW` · `myth MYTH \| TRUTH` · `fork QUESTION \| PATH \| PATH*` · `matrix H1, H2 \| ROW: A, B*` |
| Process & systems | `steps A \| B \| C` · `pipeline A \| B \| C` · `stack A \| B* \| C` (`x2` for repeat) · `timeline WHEN WHAT \| ...` · `equation TERM: MEANING \| ...` |
| Stateful & data | `loop A \| B* \| C \| carry 26 -> 54 -> 82 passes` · `chart X1..X4 \| A: 10,25,45,80 \| B: 10,18,22,26 \| Gap` · `waterfall Gross 100 \| Fee -15 \| Net =65` · `lanes A: 0-40, 45-85 \| B: 0-60` |
| Text & evidence | `quote TEXT \| WHO` · `passage TEXT \| SOURCE` · `redact TEXT \| SOURCE` · `replay FILE [START..END]` (`highlight N`) |
| Surface flip | `surface ink` or `surface accent` on the line before a card |

**Persistent stage (keep objects evolving across cuts):**
- `keep ID` — pin the preceding card across cuts (up to 2 pins).
- `move ID top|bottom|left|right|center|corner|clear` — animate pin position (`clear` releases).
- `focus ID TARGET` — highlight a row, layer, stop, bar, series, or lane by name or 1-based index (`all` resets).
- `accumulate ID VALUE [LABEL]` — set or adjust (`+N`/`-N`) a kept counter/stat/tally in place.
*(When `move`/`focus` and a content card share a `say` beat, pin transitions fire at beat start so the stage is never blank.)*

**Structured pages & UI walkthroughs:**
- `flow A B [+W]` / `unflow A B` / `state KEY passed|failed|running` (`map`) · `step KEY TEXT` (`trace`) · `delta LABEL \| BEFORE \| AFTER` (`compare`) · `choice CHOSEN \| INSTEAD OF \| WHY` (`choices`) · `code FILE N`, `before`, `after` (`diff`).
- `rig PATH [CAPTION]` — still (`.png`/`.jpg`) or clip (`.mp4`/`.mov`/`.webm`) with declarative overlays (normalized `0..1` coords from top-left):
  - `highlight X Y W H [LABEL]` · `click X Y [LABEL]` (pointer glide + ripple + click SFX) · `type X Y TEXT` · `zoom X Y SCALE` (`1` resets) · `loupe X Y W H [LABEL]` (%) · `hud A \| B*` · `wire LABEL X Y`.

**Sound, shaders & timing:**
- `say TEXT` — spoken narration for the cues above it (auto-captioned; `--no-captions` hides).
- `pause 0.4s` / `pause 350ms` — breathing room after a `say` cue.
- `sfx KIND` — `tick`, `hit`, `rise`, `chime`, `buzz`, `pop`, `click`, `whoosh` (replaces automatic card ticks; `--no-sfx` mutes effects).
- `shader NAME...` — sound-driven Metal shaders that read the finished soundtrack (`field`, `ribbon`, `beat`, `ink`, `knit`, or `none`; combinable on one line like `shader field ribbon`, cross-fading over 1/3 s and resting cleanly during `rig`).
- `theme MODE` — switch Bleed mode mid-film.

## 16 Bleed Themes (`update/themes/update.bleed`)

Pass `--theme update/themes/update.bleed#MODE`. All 16 modes enforce `>= 7:1` ink contrast and `>= 3.1:1` fading hue contrast:

- **4 Base:** `Paper` (light serif), `Signal` (dark mono), `Blueprint` (deep blue/yellow), `Poster` (yellow/blue rounded).
- **11 Creator:** `kurzgesagt`, `xkcd`, `mustard`, `vox`, `3b1b`, `wendover`, `welch`, `fireship`, `riso`, `blood`, `codingtrain`.
- **Knit:** `knit` (black wool, bone type, crimson yarn). Pair it with `shader knit` before the first card: type and charts are dyed into real stitches, each cut pulls the thread until the piece comes undone and knits the next card in, and beats ripple the cloth while the loose yarn lies still. `surface ink` gives light wool and `stamp` crimson. Hold cards for 2 s or more. Not combinable with `shader ink`.
- The `idiom` token selects clean lines, vector stars and rings, wobbly ink or a drafting grid. Legacy `mascot` values are accepted and draw nothing.

## Acting, dialogue, and geometry

```text
explain Should we ship on Friday?
hook Friday deploy?
actor stick point at left | All tests pass!
actor ponytail shrug at right | On your laptop?
say Two characters can trade dialogue right on stage.
```

Write one or two `actor RIG POSE [at TARGET] [| BUBBLE]` lines directly after a kinetic card, before its `say`. In a timed script, give the card and its actors the same frame. Two actors default to `left` and `right` facing each other below the card, with non-overlapping fused speech bubbles. All themes start character-free.

- **Rigs:** `stick`, `ponytail` (XKCD Ponytail), `hat` (XKCD Black Hat), `bird` (Kurzgesagt magenta duck), `bird2` (cerulean duck), `pi` (3B1B π), `pi2` (secondary warm gold π).
- **Poses:** `point`, `push`, `lift`, `shrug`, `think`, `react` (or `surprised`), `celebrate`, `walk`, `listen`.
- **Placement & speech:** `left`, `right`, `bottom`, `center`, or `top` (single actor defaults to `left` on `plane`, `bottom` elsewhere; two actors default to `left` and `right`). Bubbles hold up to 32 characters (`think` uses thought dots). Leave a listener's bubble blank so the active speaker holds focus, then swap turns on the next beat.
- **Geometry (`plane`):** Start with `plane X, Y` (axis labels up to 10 characters). Add up to three `| vec NAME: X,Y` arrows (names up to 8 chars, coordinates −4 to 4, trailing `*` highlights) and one optional `| curve NAME` (`sin`, `cos`, `parabola`, `exp`, `line`).

## Voices & Pacing

| Voice flag | Engine | Notes |
|---|---|---|
| `--voice gemini:Kore` (or `Charon`, `Puck`, `Aoede`) | Gemini 3.8 Flash Lite TTS | Fast internal default; reads `GEMINI_API_KEY`, `~/.config/gemini/api_key`, or Keychain |
| `--voice gemini-full:Kore` | Gemini 3.8 Flash TTS | Public / external launch quality |
| `--voice edge:en-US-AndrewMultilingualNeural` | Microsoft Edge TTS (free) | Also `en-US-AvaMultilingualNeural`, `en-GB-RyanNeural` |
| Offline (`oath` / `tts_blood`) | Local offline TTS | Zero network; pair with `pulse speak` / `pulse align` |

- Default `--rate` is `+50%` (`1.5×`); use `+60%` (`1.6×`) for brisk internal explainers (~4.7 words/s).
- Takes are cached in `FILM.mp4.voice` (or `FILE.voice`); pass the same `-o`, `--voice`, and `--rate` to `--check` and render to synthesize once.

## Trailer Format vs. Explainer Format

Do **not** default a **launch trailer** request to an upbeat SaaS explainer. Pick the format from the goal:

| | Explainer / Update (`update.pulse`) | Launch Trailer (Blood / Horror House Style) |
|---|---|---|
| **Palette & theme** | `Paper`, `Signal`, `kurzgesagt`, `xkcd`, `mustard`, `3b1b`, etc. | `update.bleed#blood` — stark crimson (`#CC1111`) on deep obsidian, zero pastel chrome |
| **Voice & copy** | Brisk plain-English narration (`+50%`–`+60%`, 2–3 key points) | **Silent title cards** or **sparse deadpan `Charon`**; minimal 3–5 word ominous punchlines + tiny honest provenance captions |
| **Sound design** | Clear narration + subtle `sfx` / light `music` bed | Heavy Bloodsynth low drone, heartbeat pulse, hard cut slams (`sfx hit`), tension buzzer on glitches, and **true silence** before the final title slam |
| **Pacing & motion** | Steady teaching beats (`15–35 s`, `1080×1440` portrait) | Hard rhythmic cuts (`30–40 s`, `1920×1080` widescreen or `1080×1440`), `shader beat` / `shader field`, real product footage filling ~90% of the frame, isolated single-object rhythm breaks |
| **References** | `update/examples/`, `update/explainers/` | `launch/pulse/v5`, `launch/pulse/trailer` |

## Top Pitfalls

- **`U4` (>5 s hold):** Any card held >5 s fails `--check`. All `U4` lines are reported together in one pass — split long `say` lines or add a second visual cue above `say`.
- **3 same-kind cards in a row:** Refused by `--check`; vary card types (`hook` → `stat` → `versus` → `steps` → `stamp`).
- **Jargon / hype lint:** Internal paths, ticket codes, or marketing fluff ("seamless") fail `--check` outside `proof`/`code`/`replay`.
- **Hardware encoder default:** Omit `--backend ffmpeg` unless needed — the default macOS hardware encoder runs ~340 fps at ~60 MB peak RSS (vs ~400 MB for software ffmpeg).
