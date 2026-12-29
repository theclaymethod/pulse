# Pulse v1 launch storyboards

The lead cut is **Keep up with your agents**. The first storyboard contains the 30-second voiceover. The other three are earlier studies. Open on three finished clips, pick the layout update, then carry the same four labels through the edit. The closing decision is spoken by the reviewer.

At 10 seconds, highlight only `transform steps.reflow after key over 1.4s`. This one-line cue uses an existing component. Token savings refer to reusing that motion instead of generating its implementation each time. No measured ratio or generation speed is claimed.

At 15 seconds, cut from the [Blood compiler](../pulse/src/main.blood) to the Column and Row frames in [Bleed](../pulse/prototypes/reflow/layout.bleed). Match the same label positions in [Blood placement code](../pulse/prototypes/reflow/placement/layout.blood) and the [Bloodshot director](../pulse/prototypes/reflow/standalone.blood). The crimson clip is the standalone Bloodshot render with the Blood theme. The directors share geometry and can use different timing. Replace guide captions and record the public voiceover with full Gemini Flash TTS.

At 24 seconds, [the theme cut](themes.pulse) holds the words “Keep up.” across all 18 looks. `launch/themes.sh` checks the film against the live theme catalog, uses Pulse’s uncaptioned graphic layers for the quick cuts, and returns to Blood before the final wordmark. The theme names in the long proof are editing guides only.

Run `python3 launch/boards.py --render` from a built checkout with a fresh `out/pulse-v1` directory, a configured Bloodshot SDK, Bleed and FFmpeg. Open `out/pulse-v1/storyboards.html`. The page embeds stills and silent motion excerpts. Play motion starts the visible loops. To revise copy without rendering again, run `python3 launch/boards.py`.

These are proposed edits. The frame grabs retain the example films’ captions. Script excerpts come directly from the checked sources. The narration, cuts and final title treatment are proposals for review.

- **The impossible line** opens with the [eight moving dots](../pulse/films/orbits/straight.pulse). The red dot moves in a straight line even though the group appears to rotate. The second row shows a real diagnostic. Changing the wheel ratio from 2 to 3 at the swap violates the line 43 constraint at frame 698. The board shortens the message for legibility. This is the strongest introduction for a viewer who has never written code.
- **One word, two drawings** holds the [same sentence](../pulse/prototypes/reflow/lesson.pulse) across two Bleed treatments. A cut on “covers” makes the timing audible.
- **The elevator edit** follows a [Bloodshot scene](../pulse/films/intercut/ride.pulse) through a named cue, an independent insert and an animated graph. This is the strongest demonstration for an existing Bloodshot user.

The [saved animation-library launch](https://x.com/dwhitedesign/status/2102014506192851303) suggested demonstrating the product with its own output. [Blood](https://blood-lang.org/) puts executable examples near the promise. [Bloodshot](https://github.com/anomalyco/bloodshot) shows how the scene is directed. The end card borrows the single ink mark from the Monograph Studio concept. The outline and gold treatment come from the existing design studies.


## What changed after playback

Helium watched both original launch reels and the two letter treatments and elevator film with audio. The originals introduce a new visual idea about every two seconds. The supplied lessons spend longer teaching one idea. The storyboard now cuts the claim about joining two letters from the single-letter demonstration, uses the actual drop in place of the static elevator question, and goes directly from the inserted tally to the moving graph. The native lesson sources retain their full duration. These proposed edits still need a finished spoken launch cut for a fair launch-to-launch comparison.
