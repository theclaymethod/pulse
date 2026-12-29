# Choose the speech path

Use only approved providers and text cleared for upload. Online services receive the script, including free services. Load credentials from the environment without printing or committing them. Confirm authorization for paid synthesis before running it.

Use full Gemini Flash TTS for public explainers. For internal drafts rotate Gemini Flash Lite, Edge and OpenAI speech (marin, cedar or coral). Aim for at least 1.5× internally. For a normal-speed take in an internal video, prepend `atempo=1.5,` to the fade filter below before measuring. Use VoxCPM2 when offline. Honor explicit voice choices.

## Native Pulse voices

Add `say` to the cards that need speech. Run `uv run bin/pulse check out/pickup.pulse` after edits. Choose one render command.

- **xAI** uses `XAI_API_KEY` or `GROK_API_KEY`. Run `uv run bin/pulse render out/pickup.pulse --voice grok:eve -o out/spoken.mp4`. Use the explicit voice on Linux even if doctor passed with an xAI key.
- **Offline VoxCPM2** uses the default `studio-narrator` on Apple silicon. Follow the local paths printed by doctor to install MLX Audio, soundfile and numpy in the expected Python environment, provision an authorized voice-pack manifest and matching reference WAV, and cache `mlx-community/VoxCPM2-8bit` while connected. These assets ship separately. Once ready, run `HF_HUB_OFFLINE=1 uv run --offline bin/pulse render out/pickup.pulse --voice studio-narrator -o out/spoken.mp4`. Inspect the reported voice for fallback. Use `--internal` only when the Studio Narrator preset and its 1.5× speech floor are wanted.

## External speech

This revision has no native Edge, Gemini or OpenAI voice selector or CLI switch to import a narration WAV. Keep the Pulse deck silent. Make a take per card, measure each take and adjust holds or wording **before** locking the picture. Use the manifest’s `measured` starts in seconds. External audio supplies no word alignment to Pulse.

- **Free online [Edge TTS](https://github.com/rany2/edge-tts)** needs no API key. Run `uvx edge-tts --voice en-US-AndrewMultilingualNeural --text "Catch errors early." --write-media out/take.mp3`. Alternatives include `en-US-AvaMultilingualNeural` and `en-GB-RyanNeural`. Check availability with `uvx edge-tts --list-voices`. Decode with `ffmpeg -i out/take.mp3 out/take.wav`.
- **[OpenAI speech](https://developers.openai.com/api/docs/guides/text-to-speech/)** uses `OPENAI_API_KEY`. With the OpenAI Python SDK, call `OpenAI().audio.speech.create(model="gpt-4o-mini-tts", voice="marin", input="Catch errors early.", response_format="wav").write_to_file("out/take.wav")` after `from openai import OpenAI`. The gpt-realtime-2.1-mini model named by doctor uses a separate interface.
- **[Gemini speech](https://ai.google.dev/gemini-api/docs/speech-generation)** uses `GEMINI_API_KEY` or `GOOGLE_API_KEY`. Use the Google Gen AI SDK with `gemini-3.8-flash-tts` or `gemini-3.8-flash-lite-tts`. Request audio only and decode the returned WAV once. It already has a RIFF header. For a streaming or older client returning raw PCM, wrap it according to the returned sample format before using it.

```sh
uv run --with google-genai python - <<'PY'
import base64
from pathlib import Path
from google import genai

result = genai.Client(http_options={"api_version": "v1beta"}).interactions.create(
    model="gemini-3.8-flash-tts",
    input="Catch errors early.",
    response_format={"type": "audio", "mime_type": "audio/wav", "sample_rate": 24000},
    generation_config={"speech_config": [{"voice": "Kore"}]},
)
wav = base64.b64decode(result.output_audio.data)
if wav[:4] != b"RIFF" or wav[8:12] != b"WAVE":
    raise ValueError("Expected a complete WAV. Check the response format.")
Path("out/take.wav").write_bytes(wav)
PY
```

## Fit and mix the take

Listen for spoken instructions or extra words before mixing. Apply a 35 ms fade at each end to avoid clicks. Check the duration against the first 1.5 s slot. If it fits, the following mix voices just the opening card and pads the remaining picture with silence.

```sh
ffmpeg -i out/take.wav -map 0:a:0 -vn -af 'afade=t=in:d=0.035,areverse,afade=t=in:d=0.035,areverse' -ar 48000 -ac 1 -c:a pcm_s16le out/line.wav
ffprobe -v error -show_entries format=duration -of csv=p=0 out/line.wav
ffmpeg -i out/line.wav -af 'apad=whole_dur=6' out/padded.wav
uv run python -c 'from pathlib import Path; from pulse_deck.audio import normalize; normalize(Path("out/padded.wav"), Path("out/mix.wav"))'
ffmpeg -i out/pickup.mp4 -i out/mix.wav -map 0:v:0 -map 1:a:0 -c:v copy -c:a aac -shortest out/spoken.mp4
```

Set `whole_dur` to the actual film length in seconds. For more cards, delay each take to its measured start (`adelay=1500:all=1` for 1.5 s), combine with `amix` and normalize the combined track. Check the last syllable fits before using `-shortest`. Remeasure the encoded audio and adjust gain if needed. Follow the [final checks](../SKILL.md#verify-the-delivered-mp4) on the new MP4.
