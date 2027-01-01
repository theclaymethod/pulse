The earlier [launch film](swarm/README.md) follows a recorded test from a working session to a failed replay. The earlier storyboard studies follow below.

# Pulse v1 launch storyboards

The lead cut is **Keep up with your agents**. The first storyboard contains the 30-second voiceover. The other three are earlier studies. Open on three finished clips, pick the layout update, then carry the same four labels through the edit. The closing decision is spoken by the reviewer.

At 10 seconds, highlight only `transform steps.reflow after key over 1.4s`. This one-line cue uses an existing component. Token savings refer to reusing that motion instead of generating its implementation each time. No measured ratio or generation speed is claimed.

At 15 seconds, cut from the [Blood compiler](../pulse/src/main.blood) to the Column and Row frames in [Bleed](../pulse/prototypes/reflow/layout.bleed). Match the same label positions in [Blood placement code](../pulse/prototypes/reflow/placement/layout.blood) and the [Bloodshot director](../pulse/prototypes/reflow/standalone.blood). The crimson clip is the standalone Bloodshot render with the Blood theme. The directors share geometry and can use different timing. Replace guide captions and record the public voiceover with full Gemini Flash TTS.

At 24 seconds, [the theme cut](themes.pulse) holds the words “Keep up.” across all 18 looks. `launch/themes.sh` checks the film against the live theme catalog, uses Pulse’s uncaptioned graphic layers for the quick cuts, and returns to Blood before the final wordmark. The theme names in the long proof are editing guides only.


These are proposed edits. The frame grabs retain the example films’ captions. Script excerpts come directly from the checked sources. The narration, cuts and final title treatment are proposals for review.

- **The impossible line** opens with the [eight moving dots](../pulse/films/orbits/straight.pulse). The red dot moves in a straight line even though the group appears to rotate. The second row shows a real diagnostic. Changing the wheel ratio from 2 to 3 at the swap violates the line 43 constraint at frame 698. The board shortens the message for legibility. This is the strongest introduction for a viewer who has never written code.
- **One word, two drawings** holds the [same sentence](../pulse/prototypes/reflow/lesson.pulse) across two Bleed treatments. A cut on “covers” makes the timing audible.
- **The elevator edit** follows a [Bloodshot scene](../pulse/films/intercut/ride.pulse) through a named cue, an independent insert and an animated graph. This is the strongest demonstration for an existing Bloodshot user.

The [saved animation-library launch](https://x.com/dwhitedesign/status/2102014506192851303) suggested demonstrating the product with its own output. [Blood](https://blood-lang.org/) puts executable examples near the promise. [Bloodshot](https://github.com/anomalyco/bloodshot) shows how the scene is directed. The end card borrows the single ink mark from the Monograph Studio concept. The outline and gold treatment come from the existing design studies.


## What changed after playback

Helium watched both original launch reels and the two letter treatments and elevator film with audio. The originals introduce a new visual idea about every two seconds. The supplied lessons spend longer teaching one idea. The storyboard now cuts the claim about joining two letters from the single-letter demonstration, uses the actual drop in place of the static elevator question, and goes directly from the inserted tally to the moving graph. The native lesson sources retain their full duration. These proposed edits still need a finished spoken launch cut for a fair launch-to-launch comparison.

## Revising a saved launch

Run `node launch/preflight.mjs tally v6` or `node launch/preflight.mjs relic v10` before touching a cut. The command verifies the rig, audio and past films against the SHA-256 values in each project's `MANIFEST.yaml` (JSON-compatible YAML). It lists the reference, the required shots and a new output directory. Recover any missing files from the original workstation. A checksum cannot restore a missing asset.

Tally v5 keeps the v3 portrait master and mix, adds the Dolly transfer close-up and replays the recorded gesture. Relic v3 uses the v1 master, replaces seconds 6–20 with Wet Asphalt and corrects the benchmark and port credits. The revision scripts record the exact edits. Treat historical FFmpeg scripts as references only. Recreate cuts, overlays and transitions in Pulse or Bloodshot and run preflight before rendering a fresh version. After review, append the new file and script hashes and advance `latest`. Keep older entries intact.

Relic v5 reshoots *The Relay* at frames 280–319 and 2460–2639. Keep the license and credits alongside the movie. The archived v2 matches the Bloodshot v6 cut from `launch/relic/polish.mjs`. The caption-only fix is preserved in `out/relic/v2/launch.before-v6.mp4`. The original is preserved as `out/relic/v2/launch.original.mp4`. Start the next cut with `node launch/preflight.mjs relic v10`.

For a fresh capture, run `node launch/relic/relay.mjs .scratch/relic/v5/scene 0` on the machine holding the frozen scene. Pass the printed URL to `node launch/relic/capture.mjs relay URL EMPTY_DIRECTORY`. Stop the scene server when capture finishes.

### Capture a Relic winner

Relic's `autoresearch` completion hook serves a frozen copy of the winning field and calls `launch/relic/capture.mjs` with the `winner` preset. Each completed search gets a new `capture-*/relic.mp4` under the run directory. The 180-frame clip shows the shader under a controlled input sweep. The scene presets `relay` and `asphalt` expect their own animated local WebGPU pages. They record the visible viewport including any controls. All three use a fixed 60 Hz clock, with no model calls.

To retry a saved winner, run `node capture.mjs RUN_DIR` from the Relic checkout. To use a preset with an already running loopback scene, pass `node launch/relic/capture.mjs PRESET URL EMPTY_DIRECTORY` from Pulse. Set `PULSE_BIN` to override the executable. Treat a nonzero exit as failure. Only consume the new movie after the script succeeds and publishes `capture.json` with its SHA-256. The capture path is independent of the archived launch assets.

Relic v7 uses the v6 comparison scenes and score. The first 32 seconds follow a prism, a wet road, wheels, city streets and flight into a tunnel. The camera widens as edge blur increases. The moss shot shifts focus to the water. Run `node launch/relic/cinema.mjs` from Pulse to regenerate `.scratch/relic/v7/project.json` on the source workstation. Use Bloodshot project render with Metal and h264_videotoolbox at 30 Mbps in a fresh output directory. Run both `bin/pulse verify` and `bloodshot qa --video` on the encoded master.

Relic v8 starts with Arrow over Black Sand, then follows the water into Tide and the wet streets of Slop City. Run `node launch/relic/showcase.mjs` to build the Bloodshot project from v7 and the pinned WebGPU shots. Keep ARROW-LICENSE.txt, LICENSE and CREDITS.md with the film.

Relic v9 restores the six-second title montage and removes the garden. Generate the Bloodshot project with `node launch/relic/overture.mjs`. Keep shots.html, shots.png and launch.mp4 together for the shot index. Regenerate the index with `node launch/relic/shotlist.mjs`.
