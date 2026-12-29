# Narration

For public work use full `gemini-3.8-flash-tts`. Save each dry take as a WAV and time the picture to the actual recording. Keep provider keys outside scripts and source control.

For internal updates rotate `gemini-3.8-flash-lite-tts`, Microsoft Edge Andrew Multilingual, Ava Multilingual or Ryan, and OpenAI Marin, Cedar or Coral. Default to at least 1.5× for internal speech. Use local VoxCPM2 when offline.

Check the mix with `ffmpeg -i film.mp4 -af ebur128=peak=true -f null -`. Verify the first and last words, code changes and the timing of the result against the finished picture.
