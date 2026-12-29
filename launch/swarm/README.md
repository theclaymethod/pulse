# Keep up with your agents

A meeting ends. Three agents have finished. One has recorded a working session as a test. Both versions of the page build, but only one contains the expected sentence. Replay catches the change at step two. Keep the test and hold the page.

The [Pulse script](replay.pulse) reads two commands from the [recording](../../tests/capture/essay.actions). The [Blood journey](../../tests/journeys/src/recording.blood) changes the sentence. The [evidence](replay.log) is an excerpt from the native Blood replay with the local working directory removed. The checker matches complete lines. Re-run the journey to establish current behavior.

Build with the pinned Bloodshot SDK and the native WebGPU host.

```sh
cli/build.sh
update/build.sh
bin/pulse update launch/swarm/replay.pulse --check
bin/pulse update launch/swarm/replay.pulse --backend ffmpeg -o out/replay.mp4
launch/swarm/cut.sh
```

The full edit needs local media under out/pulse-v1. Put the three source clips open.mp4, tour.mp4 and register.mp4 in swarm/ along with 0.wav through 4.wav, the five Charon takes from [the script](voice.txt) using gemini-3.8-flash-tts. It also uses the existing row.mp4, themes/keep-up.mp4 and shaders/music.wav. The edit renders fresh Bloodshot diagrams and WGSL titles before encoding swarm/launch.mp4. Cut points follow these recordings at 30 fps. Recheck sync if replacing them.
