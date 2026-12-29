# Bloodwork testing demo

[Bloodwork](../../tests/README.md) records the session and replays the test. [Pulse](../../README.md) renders the illustration. The [Pulse launch narration](../pulse/pulse-voice.txt) belongs to a separate film.

A missing word reverses a safety warning. Pulse can still build the page. A recorded check of the rendered text catches the change.

Run `launch/bloodwork/prove.sh` from a built checkout to record, replay, mutate and restore a scratch copy of [the warning](../../examples/door.pulse). The assertion searches the generated HTML for the complete phrase. It does not count words or inspect pixels. The door and eye visualize the consequence.

## Door sequence

The source is a clock-driven WebGPU pass. Place the seven Charon WAV takes from [voice.txt](voice.txt) in out/bloodwork as 0.wav through 6.wav, generated with gemini-3.8-flash-tts. The mix creates the original drone and effects at export.

```sh
mkdir -p out/bloodwork
bin/pulse webgpu launch/bloodwork/door.wgsl --fps 30 -o out/bloodwork/picture.mp4
launch/bloodwork/mix.sh
bin/pulse verify out/bloodwork/Bloodwork.mp4 --frames 870 --audio
```
