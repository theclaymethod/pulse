# Grok Quickstart for Beat (`beat` + Bloodshot)

One-page setup to check a kinetic `.beat` deck, synthesize xAI Grok speech (`grok:<voice>`), and export a `1080×1440` portrait Bloodshot project at `-14 LUFS` with zero WebGL.

## 1. Install

```bash
# Python >=3.11, uv, ffmpeg/ffprobe, and Chrome/Chromium (macOS Homebrew)
brew install python@3.12 ffmpeg
brew install --cask google-chrome
curl -LsSf https://astral.sh/uv/install.sh | sh

# Bloodshot 0.1.1-dev.c069a6e (or compatible 0.1.1.x) on PATH (e.g. ~/.local/bin/bloodshot)
bloodshot --version

# Optional: local word alignment for `beat export`
uv tool install mlx-whisper

# Optional: offline $0 VoxCPM2 fallback (if running without XAI_API_KEY)
uv venv ~/.venvs/mlx-audio --python 3.12
uv pip install --python ~/.venvs/mlx-audio/bin/python mlx-audio soundfile numpy
```

## 2. Configure Speech Key & Run `beat doctor`

```bash
export XAI_API_KEY="<your-xai-key>"   # or GROK_API_KEY from console.x.ai
# Do NOT use GROQ_API_KEY (Groq != xAI/Grok).

bin/beat doctor
```

Verified xAI TTS contract ([official docs](https://docs.grok.com/developers/model-capabilities/audio/text-to-speech)):
- Endpoint: `POST https://api.grok.com/v1/tts`
- Auth: `Authorization: Bearer $XAI_API_KEY` (or `$GROK_API_KEY`; secrets are never printed)
- JSON body: `{"text": "...", "voice_id": "eve", "language": "en"}` (no `model` field)
- Response: binary MP3, trimmed and resampled by `ffmpeg` to 48 kHz mono PCM16 WAV at `-14 LUFS`
- Built-in voices: `ara`, `eve` (default), `leo`, `rex`, `sal` (custom voice IDs also accepted after `grok:`)

`bin/beat doctor` checks Python/uv, `ffmpeg`, Chromium, Bloodshot `0.1.1-dev.c069a6e` (or compatible), xAI (`XAI_API_KEY`/`GROK_API_KEY` vs `GROQ_API_KEY`), Gemini 3.8 Flash TTS (`GEMINI_API_KEY`/`GOOGLE_API_KEY`, key check only), OpenAI speech (`OPENAI_API_KEY`, `gpt-realtime-2.1-mini`, key check only), offline VoxCPM2, and `mlx-whisper`. Add `--json` for machine-readable output.

## 3. Kinetic Portrait Template

Included at [examples/grok_kinetic_template.beat](examples/grok_kinetic_template.beat) (uses bundled [examples/evidence/kinetic_timing.json](examples/evidence/kinetic_timing.json)):

```beat
deck "Grok kinetic portrait template" {
  voice "grok:eve" @ 1.00x
  emit portrait
  use timing = metrics("evidence/kinetic_timing.json")

  hook "One line. *Full motion.*" {
    motion: word_slam enter stagger(90ms)
    motion: camera_dolly(1.04, 0, -10) duration=1.2s
    say "One line starts the whole cut."
  }
  callout "fps portrait" {
    surface: ink
    transition: cut
    stat timing.fps
    motion: morph_num duration=0.9s
    motion: mask_rise enter stagger(60ms)
    say "Rendered at sixty frames per second."
  }
  callout "*Steady* rhythm." {
    surface: accent
    transition: cut
    motion: track_expand ease=gentle duration=1.0s
    say "Steady rhythm carries every beat."
  }
  flag "Ship it." {
    transition: cut
    choices "Bloodshot" "MP4"
    chosen "Bloodshot"
    motion: mask_rise enter stagger(70ms)
    say "Validate, render, and ship."
  }
}
```

## 4. Check, Export to Bloodshot Portrait, and Render

```bash
# Typecheck
bin/beat check examples/grok_kinetic_template.beat --style swiss

# Export portrait (1080x1440) Bloodshot project using grok:eve
# Add `--voice studio-narrator` to render offline with VoxCPM2 instead
bin/beat export examples/grok_kinetic_template.beat \
  --to bloodshot --target portrait --style swiss -o out/grok_kinetic

# Validate and render on Metal
bloodshot project validate out/grok_kinetic/bloodshot.json
bloodshot project render out/grok_kinetic/bloodshot.json --engine metal -o out/grok_kinetic.mp4
```

## 5. Verify Portrait (`1080×1440`), Loudness (`-14 LUFS`), and Zero WebGL

```bash
# Portrait geometry (expect 1080x1440, 60 fps)
ffprobe -v error -select_streams v:0 \
  -show_entries stream=width,height,r_frame_rate -of default=nw=1 out/grok_kinetic.mp4

# Loudness (expect ~ -14.0 LUFS, peak <= 0 dBFS)
ffmpeg -hide_banner -nostats -i out/grok_kinetic.mp4 -map 0:a \
  -af ebur128=peak=true -f null - 2>&1 | tail -n 12

# Bloodshot loudness summary
bloodshot project loudness out/grok_kinetic/bloodshot.json --target -14 --ceiling -1

# Zero WebGL verification: Beat renders with `--disable-webgl` and aborts on any
# WebGL context request (`WEBGL_AUDIT`), recording `"webgl_contexts": 0` in build receipts.
bin/beat build examples/grok_kinetic_template.beat --target portrait --style swiss --voice studio-narrator -o out/grok_kinetic_check.mp4
rg -n '"webgl_contexts": 0' out/grok_kinetic_check.manifest.json
```
