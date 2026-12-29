# Keep up with your agents

Render the shader reel from the repo root with `bin/pulse webgpu launch/shaders/titles.wgsl --fps 30 -o out/titles.mp4`. The first three seconds are Welch, the next three are Blood, then the Pulse wordmark and a code cue. The empty r8 sidecar satisfies the Pulse loader. The shader only binds a clock. It draws the letters, grid, waveform, highlights and code in WGSL.

For the 30-second edit, first build the [source films](../README.md) with the storyboard renderer. Keep the three dry Charon takes from gemini-3.8-flash-tts as voice0.wav through voice2.wav and the original instrumental as music.wav in out/pulse-v1/shaders. The recordings are local build inputs. Run `launch/shaders/cut.sh` with the Pulse WebGPU dependencies installed. The edit points use these particular recordings. Retiming is needed after a new read.

The edit replaces the Blood and Welch title cards with the shader versions. Other illustrated themes use the original Pulse artwork. The sketch and crimson diagrams share Bleed poses and run in Bloodshot.
