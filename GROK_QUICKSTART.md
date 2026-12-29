# Render a narrated portrait with Pulse and Grok

## Linux · native Chrome + ffmpeg

From the checkout with uv, ffmpeg and Chrome or Chromium installed, run:

```bash
uv sync --extra demo
export XAI_API_KEY='<your-xai-key>'
uv run bin/pulse doctor
uv run bin/pulse render examples/grok_kinetic_template.pulse --target portrait --style swiss --voice grok:eve -o grok.mp4
uv run bin/pulse eval grok.mp4 --aspect 3:4 --strict
```

Use a secret manager for the key in automation. Rendering calls Grok and incurs speech charges. The native renderer supports the 44 kinetic templates and 17 styles at 1080×1440, 60 fps with WebGL disabled. Leave the backend unset. Word cues use each recorded take’s duration, excluding the pause after it. These timings are estimates. Linux needs neither Metal nor MLX. Skip the Apple setup and Bloodshot export below.

## macOS · Bloodshot

Start in the supplied Pulse checkout on Apple Silicon with Homebrew and Xcode command line tools. Run these blocks in one shell. Skip the Bloodshot build if a compatible CLI and Metal helper are installed.

```bash
brew install uv ffmpeg
brew install --cask google-chrome
uv venv --python 3.12
source .venv/bin/activate
uv pip install -e '.[demo]' mlx-whisper huggingface_hub
hf download mlx-community/whisper-small-mlx

export PULSE_BLOODSHOT_SDK="$HOME/dev/bloodshot-c069a6e"
git clone https://github.com/anomalyco/bloodshot.git "$PULSE_BLOODSHOT_SDK"
(
  set -e
  cd "$PULSE_BLOODSHOT_SDK"
  git checkout --detach c069a6e1f83fccc6dd977fb33c9e1021c00d46cf
  ./scripts/bloodshot setup
  bash scripts/package-cli.sh --target macos-arm64 --version 0.1.1-dev.c069a6e --channel dev --out "$PWD/target/bloodshot"
  ./scripts/bloodshot _project-render --build-only
)
export PATH="$PULSE_BLOODSHOT_SDK/target:$PATH"
export BLOODSHOT_PROJECT_RENDER="$PULSE_BLOODSHOT_SDK/target/project_render"
```

Supply `XAI_API_KEY` or `GROK_API_KEY` through your secret manager. Groq is a separate provider. [Grok speech](https://docs.grok.com/developers/model-capabilities/audio/text-to-speech) takes text, voice ID and language at `POST https://api.grok.com/v1/tts` without a model field. Doctor checks key presence. Confirm xai-tts passes even if offline speech makes the overall check green. Gemini and OpenAI checks only report credentials.

Use the included `examples/grok_kinetic_template.pulse` or save this beside it so the evidence path resolves.

```pulse
deck "Grok kinetic portrait template" {
  voice "grok:eve" @ 1.50x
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

Export makes billable speech calls. Whisper aligns the words locally. Choose a fresh output directory for each run.

```bash
bin/pulse doctor
deck=examples/grok_kinetic_template.pulse
bin/pulse check "$deck" --style swiss
bin/pulse export "$deck" --to bloodshot --target portrait --style swiss -o out/grok
bloodshot project validate out/grok/bloodshot.json
bloodshot project render out/grok/bloodshot.json --engine metal -o out/grok.mp4
bin/pulse eval out/grok.mp4 --aspect 3:4 --strict
ffprobe -v error -select_streams v:0 -show_entries stream=width,height,r_frame_rate out/grok.mp4
python -c 'import json; assert json.load(open("out/grok/motion-receipt.json"))["webgl_contexts"] == 0'
```

Expect 1080×1440 at 60 fps, loudness near −14.0 LUFS, zero black or undecodable frames and zero WebGL contexts.
