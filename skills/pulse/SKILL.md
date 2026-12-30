---
name: pulse
description: Author, check, render, and verify Pulse explainer videos and agent updates with `bin/pulse` (Blood + Metal/Bloodshot + Bleed themes). Use when making short explainers, agent briefings, UI walkthroughs, or diagnosing Pulse checks, themes, and narration.
---

# Pulse

Plain-text storytelling DSL compiled to native Blood + Metal/Bloodshot video (`1080×1440` portrait by default, `30 fps`, zero Python, zero WebGL; **278 tokens** vs. **2,470** for equivalent HTML — **8.9× fewer**, `tiktoken o200k_base`).

- **Start:** run `bin/pulse update --help` (full grammar on one screen) or copy from `update/templates/` (`article`, `longform`, `benchmark`, `mechanism`, `timeline`, `handoffs`, `report`).
- **Preflight:** run `bin/pulse update FILE --check --voice ... -o FILM.mp4` to measure/cache narration, check `U1`–`U4` (all >5 s holds reported together), and run Bloodshot motion/overflow/contrast checks before encoding.
- **Finish:** render with `-o FILM.mp4`, then run `bin/pulse verify FILM.mp4 --width 1080 --height 1440 --audio`.

## Quickstart

```sh
./cli/build.sh && ./update/build.sh && ./delivery/build.sh

bin/pulse update my.pulse --check \
  --theme update/themes/update.bleed#kurzgesagt \
  --voice gemini:Kore --rate +60% -o out/my.mp4

bin/pulse update my.pulse \
  --theme update/themes/update.bleed#kurzgesagt \
  --voice gemini:Kore --rate +60% -o out/my.mp4
bin/pulse verify out/my.mp4 --width 1080 --height 1440 --audio
```

Other verbs:
- `bin/pulse update FILE --still OUT.png --at 2.0s` — single-frame visual QA.
- `--aspect 3:4|16:9|9:16|1:1` (`portrait`, `landscape`, `reel`, `square`) — `1080×1440`, `1920×1080`, `1080×1920`, or `1080×1080` (pass matching `--width`/`--height` to `bin/pulse verify`).
- `bin/pulse bleed tokens update/themes/update.bleed --mode Signal` — inspect Bleed tokens (`./bleed/build.sh` builds the `.bleed` compiler).
- `bin/pulse speak` / `bin/pulse align` — standalone speech & alignment utilities.

## Rules of Thumb

| Write | Avoid |
|---|---|
| `explain TITLE` or `update TITLE` | raw HTML/CSS or hand-keyframed timelines |
| Picture cue, then `say TEXT` | frame numbers on every line (only for manual timing) |
| Plain English for a zero-context viewer (2–3 key points) | file paths, ticket IDs, code names, or filler ("seamless") |
| `<= 20` spoken words per picture at `+60%` (`<= 5 s`) | 40-word paragraphs over one static card (`U4`) |
| `keep ID` + `move` / `focus` / `accumulate` | wiping and redrawing the same diagram |
| `proof FILE LINE` citing a real local line | invented numbers |

## Cards & Directives

**Header (before first beat):**
- `explain TITLE` | `update TITLE` (`update` requires `goal`, `change`, `criterion`, `proof`, `limit`, `decision`).
- `aspect 3:4|16:9|9:16|1:1` (or `portrait|landscape|reel|square`; default `3:4` `1080×1440`; CLI `--aspect` overrides).
- `source @WHO` (credit at foot; `Request:` provenance shows on the opening beat only).
- `music PATH [DB]` (default `-22 dB`, works without `--voice`) · `node KEY LABEL` (for `map`).

**Kinetic cards:**
| Family | Syntax |
|---|---|
| Headline / close | `hook TEXT` (`*stress*`) · `stamp TEXT` (accent flood) |
| Numbers | `stat VALUE \| LABEL` · `bars LABEL VAL \| ...` (commas/units, `*` highlights) · `tally N of M \| LABEL` (`M <= 600`; hollow rings for unlit) |
| Contrast | `versus OLD \| NEW` · `myth MYTH \| TRUTH` · `fork Q \| A \| B*` · `matrix H1, H2 \| ROW: A, B*` |
| Process | `steps A \| B \| C` · `pipeline A \| B \| C` · `stack A \| B* \| C` (`x2`) · `timeline WHEN WHAT \| ...` · `equation TERM: MEANING \| ...` |
| Data & state | `loop A \| B* \| C \| carry 26 -> 54 -> 82 passes` · `chart X1..X4 \| A: 10,25,45,80 \| B: 10,18,22,26 \| Gap` · `waterfall Gross 100 \| Fee -15 \| Net =65` · `lanes A: 0-40, 45-85 \| B: 0-60` |
| Evidence | `quote TEXT \| WHO` · `passage TEXT \| SOURCE` · `redact TEXT \| SOURCE` · `replay FILE [START..END]` (`highlight N`) |
| Surface | `surface ink` or `surface accent` on the line before a card |

**Persistent stage:** `keep ID` (up to 2 pins) · `move ID top|bottom|left|right|center|corner|clear` · `focus ID TARGET` (`all` resets) · `accumulate ID VALUE [LABEL]` (`+N`/`-N`).

**Structured pages & UI rigs:**
- `flow A B [+W]` / `unflow A B` / `state KEY passed|failed|running` (`map`) · `step KEY TEXT` (`trace`) · `delta LABEL \| BEFORE \| AFTER` (`compare`) · `choice CHOSEN \| INSTEAD OF \| WHY` (`choices`) · `code FILE N`, `before`, `after` (`diff`).
- `rig PATH [CAPTION]` (`.png`/`.jpg`/`.mp4`/`.mov`/`.webm`) with `highlight X Y W H [LABEL]`, `click X Y [LABEL]`, `type X Y TEXT`, `zoom X Y SCALE`, `loupe X Y W H [LABEL]`, `hud A \| B*`, `wire LABEL X Y`.

**Sound, shaders & timing:**
- `say TEXT` (auto-captioned; `--no-captions` hides; auto-suppressed when two actors speak in bubbles).
- `pause 0.4s` / `pause 350ms` · `sfx tick|hit|rise|chime|buzz|pop|click|whoosh` (`--no-sfx` mutes).
- `shader NAME...` — `field`, `ribbon`, `beat`, `ink`, `knit`, or `none` (audio-reactive Metal; `ink` and `knit` are mutually exclusive; rests during `rig`).
- `theme MODE` — switch Bleed mode mid-film (hard cut across light↔dark polarity).

## 16 Bleed Themes (`update/themes/update.bleed`)

- **Base:** `Paper`, `Signal`, `Blueprint`, `Poster`.
- **Creator:** `kurzgesagt`, `xkcd`, `mustard`, `vox`, `3b1b`, `wendover`, `welch`, `fireship`, `riso`, `blood`, `codingtrain`.
- **Knit:** `knit` (black wool, bone type, crimson yarn). Pair with `shader knit` before the first card; hold cards >= 2 s; MP4s over 9.5 MB auto-compact under 10 MB.

## Acting, Dialogue & Geometry

```text
explain Why Friday Deploys Break
hook Friday at *4:55 PM*
actor stick celebrate at left | Ready to ship!
actor ponytail shrug at right | On a Friday?
say Two characters trade dialogue right on stage.
```

Write 1 or 2 `actor RIG POSE [at TARGET] [| BUBBLE]` lines right after a kinetic card, before `say`. Two actors default to `left` and `right` facing each other below the card with non-overlapping fused bubbles and auto-suppressed bottom captions.

- **Rigs:** `stick`, `ponytail`, `hat` (XKCD), `bird`, `bird2` (Kurzgesagt), `pi`, `pi2` (3B1B).
- **Poses:** `point`, `push`, `lift`, `shrug`, `think`, `react` (`surprised`), `celebrate`, `walk`, `listen`.
- **Bubbles:** up to 32 chars (`think` uses thought dots); omit a listener's bubble to keep focus on the speaker.
- **Planes:** `plane X, Y` (axis labels <= 10 chars), up to 3 `| vec NAME: X,Y` (coords −4..4, `*` highlights), and 1 `| curve sin|cos|parabola|exp|line` (with live animated tangent).

## Voices & Pacing

| Flag | Engine | Notes |
|---|---|---|
| `--voice gemini:Kore` (`Charon`, `Puck`, `Aoede`) | Gemini 3.8 Flash Lite TTS | Internal default (`GEMINI_API_KEY` or `~/.config/gemini/api_key`) |
| `--voice gemini-full:Kore` | Gemini 3.8 Flash TTS | Public launch quality |
| `--voice edge:en-US-AndrewMultilingualNeural` | Edge TTS (free) | Also `en-US-AvaMultilingualNeural`, `en-GB-RyanNeural` |
| Offline (`oath` / `tts_blood`) | Local offline TTS | Zero network; pair with `pulse speak` / `pulse align` |

Default `--rate` is `+50%` (`1.5×`); use `+60%` for brisk internal explainers. Takes cache in `FILM.mp4.voice`.

## Trailer Format vs. Explainer Format

Do **not** default a launch trailer to an upbeat explainer.

| | Explainer / Update | Launch Trailer (Blood / Horror House Style) |
|---|---|---|
| **Theme** | `Paper`, `Signal`, `kurzgesagt`, `xkcd`, `3b1b`, `knit` | `update.bleed#blood` — `#CC1111` crimson on deep obsidian |
| **Voice & copy** | Plain-English narration (`+50%`–`+60%`, 2–3 points) | Silent title cards or sparse deadpan `Charon`; 3–5 word punchlines + tiny provenance captions |
| **Sound** | Clear narration + light `sfx`/`music` | Bloodsynth low drone, heartbeat, hard cut slams (`sfx hit`), true silence before final title |
| **Pacing** | `15–35 s`, `1080×1440` portrait | Hard rhythmic cuts (`30–40 s`, `1920×1080`), `shader beat`/`field`, real footage ~90% of frame |
| **Refs** | `update/examples/`, `update/explainers/` | `launch/pulse/v7`, `launch/pulse/v5` |

## Top Pitfalls

- **`U4` (>5 s hold):** All violations print in one pass — split `say` or add a visual cue.
- **3 identical cards in a row:** Refused by `--check`; vary card types.
- **Jargon / hype lint:** Internal paths, ticket codes, or fluff fail outside `proof`/`code`/`replay`.
- **Hardware encoder default:** Omit `--backend ffmpeg` — macOS hardware encoding runs ~182–340 fps at ~60–97 MB peak RSS.
