# Sound, Pre-Render Stills, Verification & Pitfalls

## Pre-Render Stills (`--stills`)

- `bin/pulse update FILE --stills sheet.png` — renders 1 settled Metal keyframe per visual beat into a contact sheet before any TTS or video encoding (`0.17–0.48 s` on vector/dialogue scripts; `0` black frames).
- `bin/pulse update FILE --stills DIR --at f30,f120` — writes individual full-resolution PNG frames into `DIR`.

## Voices & Pacing

| Flag | Engine | Notes |
|---|---|---|
| `--voice gemini:Kore` (`Charon`, `Puck`, `Aoede`) | Gemini 3.8 Flash Lite TTS | Internal default (`GEMINI_API_KEY` or `~/.config/gemini/api_key`) |
| `--voice gemini-full:Kore` | Gemini 3.8 Flash TTS | Public launch quality |
| `--voice edge:en-US-AndrewMultilingualNeural` | Edge TTS (free) | Also `en-US-AvaMultilingualNeural`, `en-GB-RyanNeural` |
| Offline (`oath` / `tts_blood`) | Local offline TTS | Zero network; pair with `pulse speak` / `pulse align` |

Default `--rate` is `+50%` (`1.5×`); use `+60%` for brisk internal explainers. Takes cache in `FILM.mp4.voice`.

## Sound Cues & Stream-Copy Re-Scoring (`pulse sound`)

- `pause 0.4s` / `pause 350ms` · `sfx tick|hit|rise|chime|buzz|pop|click|whoosh` (`--no-sfx` mutes).
- Sound discipline warnings run automatically during `--check` and render:
  - `one-moment-one-sound`: warns if two explicit `sfx` cues are `< 60 ms` apart.
  - `no-sound-on-a-cut`: warns if an explicit `sfx` cue lands `< 100 ms` from a `layout`/`rig` cut.
- **Stream-copy rescore (`<1 s`):** swap SFX, music, or voice without re-encoding video (byte-identical video stream SHA-256):
  ```sh
  bin/pulse sound my.pulse --in out/v1.mp4 -o out/v2.mp4 [--voice ...] [--no-sfx]
  ```

## Verification (`pulse verify`)

```sh
bin/pulse verify out/my.mp4 --width 1080 --height 1440 --audio
bin/pulse verify out/my.mp4 --width 1080 --height 1440 --audio --cues my.pulse
```

- Pass matching `--width`/`--height` for non-default aspects (`1920`/`1080` for `16:9`, `1080`/`1920` for `9:16`, `1080`/`1080` for `1:1`).
- `--cues SCRIPT` decodes the final MP4 audio to 48 kHz PCM and verifies every explicit `FRAME sfx` cue peaks within `±33 ms` (1 frame @ 30 fps) and that silent cuts stay quiet (`< -40 dBFS`).

## Top Pitfalls

- **`U4` (>5 s hold):** All violations print in one pass — split `say` or add a visual cue.
- **3 identical cards in a row:** Refused by `--check`; vary card types.
- **Jargon / hype lint:** Internal paths, ticket codes, or fluff fail outside `proof`/`code`/`replay`.
- **Hardware encoder default:** Omit `--backend ffmpeg` — macOS hardware encoding runs ~182–340 fps at ~60–97 MB peak RSS.
