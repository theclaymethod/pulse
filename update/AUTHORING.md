# Writing a Pulse explainer or update

`pulse update --help` prints the whole format on one screen. This page says how to use it well. The checked scene is described in [CONTRACT.md](CONTRACT.md).

```sh
bin/pulse update FILE --check
bin/pulse update FILE --check -o FILM.mp4 --voice edge:en-US-AvaMultilingualNeural --rate +60%
bin/pulse update FILE -o FILM.mp4 --voice edge:en-US-AvaMultilingualNeural --rate +60%
```

A script is plain text with one cue per line and no frame numbers. Write the picture, then the line spoken over it. The narration sets the timing, and the film ends after the last line. A voiced film is captioned and gets a quiet tick as each card lands, with a short rise into the stamp. `--no-captions` and `--no-sfx` turn those off. Pass `--aspect 3:4|16:9|9:16|1:1` (or write `aspect 16:9` in the header) for `1080×1440` portrait (default), `1920×1080` landscape, `1080×1920` reel, or `1080×1080` square.

```
explain Why agents need tickets
source @hwchase17 on X
hook Tickets sound *boring.*
say Tickets sound boring. But for AI agents, they fix the hardest problem: talking to each other.
stat 3 | hard problems, one old tool
say One old tool solves three hard problems.
stamp Give agents a *ticket.*
say So give them a ticket.
```

Start from a template in [templates](templates).

| Template | Use it for |
| --- | --- |
| [article](templates/article.pulse) | A short piece someone else wrote, in 2 or 3 points. |
| [longform](templates/longform.pulse) | A one minute explainer of a long article. |
| [benchmark](templates/benchmark.pulse) | A measured result: the test, the scores, the mistakes, the cost. |
| [mechanism](templates/mechanism.pulse) | How something works inside: its parts, what repeats, why it was built that way. |
| [timeline](templates/timeline.pulse) | How something unfolded: moments in order, the turn, the lesson. |
| [handoffs](templates/handoffs.pulse) | A system whose parts pass work along. |
| [report](templates/report.pulse) | Work someone has to accept. |

Finished explainers are in [explainers](explainers).

## Check the timing and place sounds

Use `--voice gemini:Kore` for Gemini 3.8 Flash Lite TTS or `--voice gemini-full:Kore` for Flash TTS. Pulse looks for `GEMINI_API_KEY` in the environment, then `~/.config/gemini/api_key`, then the macOS keychain service `GEMINI_API_KEY`. It sends each spoken cue to Gemini using curl 8.3 or newer. FFmpeg adjusts the tempo before Pulse measures the take. Gemini supports `--rate` from `-50%` to `+100%`. Edge voices still use the rate set on the service.

With `--voice`, the check asks the selected voice to read the script and measures each line. It prints the exact frame count at 30 fps and the duration rounded to milliseconds. Give the check and render the same `-o` path to reuse the take in `FILM.mp4.voice`. Without `-o`, the check caches it beside the script in `FILE.voice`. Changing the spoken text, voice or rate requests a new take. Without a voice, the check estimates untimed speech and prints the word count.

```
explain The shorter cut
music bed.wav -22
sfx rise
bars First draft 5 min | Final cut* 2 min
say We cut three minutes. How many shots did we keep?
pause 0.4s
sfx chime
tally 122 of 340 | shots in the final cut
say We kept a hundred and twenty two.
```

- Put `sfx KIND` immediately before the picture it belongs to. In a timed script, `45 sfx hit` starts at sample 72,000. Choose `tick`, `hit`, `rise`, `chime`, `buzz`, `pop`, `click` or `whoosh`. Writing effects replaces the automatic ticks and stamp sounds. `--no-sfx` silences both kinds.
- Put `pause 0.4s` or `pause 350ms` after a `say` in an untimed script. The pause adds to the usual space between lines. Pulse rounds to the nearest frame, with a minimum of one.
- Put `music PATH [DB]` once before the first cue. The file can be relative to the script or absolute. The level defaults to −22 dB. Pulse loops or trims the track to length, lowers it under speech and effects, and masters the stereo mix to −14 LUFS. Both music and written effects work without `--voice`.

## Write for someone who has never seen the project

- One idea on screen at a time. A new card replaces the previous one unless you pin it with `keep`.
- Use words a child would follow. Say what a thing does, not what it is called inside the project.
- No file names, paths, ticket or milestone codes, or code names, on screen or in speech. The check refuses them. A file belongs in `proof FILE LINE`, which shows the cited line as evidence.
- Two or three points. Cut the rest.
- A short piece runs 15 to 25 seconds and a long article about a minute, with a new picture every few seconds. At `--rate +60%` a voice speaks about 4.7 words a second, so a minute is about 280 words over 16 to 20 pictures. One picture holds for at most 5 seconds, about 20 spoken words. A check without a voice estimates list pauses at commas, semicolons and colons. With a voice, Pulse uses measured audio for both the check and the render.
- A number goes on screen only when the story needs it. Prefer a big line, a struck-out old way, or steps.

## Choosing the picture

Cards are the default. Each one is set large in the middle of the screen.

| Cue | Use it for |
| --- | --- |
| `hook TEXT` | The claim. Stars around words stress them. |
| `stat VALUE \| LABEL` | The one number that makes the claim real. It counts up. |
| `versus OLD \| NEW` | A change of mind. The old way is struck out. |
| `myth MYTH \| TRUTH` | A wrong belief. It is crossed out and the truth lands under it. |
| `steps A \| B \| C` | Two to four things that happen in order. |
| `pipeline A \| B \| C` | Two to four stages that work passes through. |
| `loop A \| B \| C \| x8 passes` | Something that repeats. A dot circles the stops and the laps are counted. |
| `pchart ring \| Store: 42 \| Web: 84` | [Particle charts](#particle-charts) keep the same data as the picture changes. |
| `chart X1..X4 \| A: 10,25,45,80 \| B: 10,18,22,26 \| Gap label` | Two lines on shared axes. The band shows their difference. |
| `waterfall Gross 100 \| Fee -15 \| Tax -20 \| Net =65` | Additions and deductions with a running balance. |
| `lanes Agent A: 0-40, 45-85 \| Agent B: 0-60 \| Agent C: 10-75` | Parallel jobs, a shared clock and a finish line. |
| `stack A \| B x2 \| C` | Layers, top first. A star lights one, `x2` marks one that runs twice. |
| `fork QUESTION \| PATH \| PATH*` | A choice between two ways. The starred one is taken. |
| `timeline WHEN WHAT \| WHEN WHAT` | Moments in order, with a marker that travels between them. |
| `plane x, y \| vec v: 3,2* \| curve sin` | Animate a vector and a function on the same axes. |
| `equation TERM: MEANING \| TERM: MEANING` | A formula, explained one term at a time. |
| `bars LABEL VALUE \| LABEL VALUE` | Compare two to five numbers. Commas and units work, as in `1,500 min`. |
| `tally N of M \| LABEL` | Light N dots in a grid of up to 600. |
| `matrix HEAD, HEAD \| ROW: CELL, CELL` | A small grid of outcomes, such as right and wrong against yes and no. |
| `passage TEXT \| SOURCE` | A quoted passage with its starred words highlighted. |
| `redact TEXT \| SOURCE` | A quoted passage with everything but its starred words blacked out. |
| `quote TEXT \| WHO` | Someone's exact words. |
| `tex "LATEX" [CAPTION]` | A formula, written sign by sign. |
| `mermaid "DIAGRAM" [CAPTION]` | A flowchart or a conversation between parts, drawn link by link. |
| `code FILE [A..B] [highlight 3,5..6]` | Real code, with the light moving from one highlight to the next. |
| `diff OLD NEW [highlight N]` | What changed in a file. Old lines turn red and new ones open in green. |
| `stamp TEXT` | The takeaway. End on one. |
| `outro [TEXT]` | The sign-off. A cardiac monitor sweep writes heartbeats under *Made with Pulse.* or your own words. See [Sign off with a heartbeat](#sign-off-with-a-heartbeat). |

`surface ink` or `surface accent` on the line before a card flips the page under that one card. Use it once or twice in a film.

Pulse handles entrances and exits. Big lines arrive a different way each time: word by word, letter by letter, rising through a mask, spreading out, or sliding in from both sides. Stressed words are underlined as they land, the camera pushes in slowly on hooks, figures and quotes, and each card leaves through a short focus pull.

### Formulas, diagrams and code

```text
tex "\sum_{n=1}^{\infty} \frac{1}{n^2} = \textcolor{accent}{\frac{\pi^2}{6}}"
mermaid "flowchart TD; A[Write]-->B{Works?}; B-->|yes|C([Ship]); B-->|no|A" The loop
code totals.py 10..18 highlight 12,14..15
code "const greet = (name) => {\n  return name;\n};" js
diff before.py after.py
```

- **tex** takes LaTeX between double quotes. Color a part with `\textcolor{accent}{x}`, or `good`, `bad`, `warn` or `muted`, so every theme paints it in its own ink. Raw colors are refused. Break a long formula with `\\` inside `\begin{aligned}`. The check names an unknown command or an open brace. It needs macOS's STIX Two Math font.
- **mermaid** takes a diagram between double quotes, with `;` or `\n` between statements, or a `.mmd` file beside the script. Flowcharts hold 2 to 14 boxes and 18 links. Sequences hold 2 to 6 participants and 12 messages or notes, with loops, alternatives and activation. Other kinds are refused. A flowchart turns on its side when that makes it clearly larger. Its lines run square and turn on rounded corners, a fork leaves its box as one stem, and a link that loops back or skips ahead goes around the outside. A link label sits on its own line, which parts around it, so keep labels to a word or two. A flowchart with a `subgraph` keeps the looser layout that draws its groups.
- **code** shows up to 24 lines. `highlight` counts by the file's own line numbers. For a snippet, quote it and name its language. `code FILE N` with one line number is still the [diff page](#pages).
- **diff** compares two files or reads one unified `.patch` of one file. Its highlights count lines of the new file.

## Acting, dialogue, and geometry

```text
explain Why Friday Deploys Break
hook Friday at *4:55 PM*
actor stick celebrate at left | Ready to ship!
actor ponytail shrug at right | On a Friday?
say Two characters trade dialogue right on stage.
```

Write one or two `actor RIG POSE [at TARGET] [| BUBBLE]` lines directly after a kinetic card, before its `say`. In a timed script, give the card and its actors the same frame. Two actors default to `left` and `right` facing each other below the card, with non-overlapping fused speech bubbles. All themes start character-free.

- Pick `stick`, `ponytail`, `hat`, `bird`, `bird2`, `pi` or `pi2`. Direct each to `point`, `push`, `lift`, `shrug`, `think`, `react` (also `surprised`), `celebrate`, `walk` or `listen`.
- Place a single actor at `left`, `right`, `bottom`, `center` or `top` (defaults to `left` on a plane, `bottom` otherwise). Two actors default to opposite sides (`left` and `right`). A bubble holds up to 32 characters (`think` uses thought dots). Leave a listener's bubble blank so the speaker holds focus, then swap turns on the next beat.
- Start with `plane X, Y` (axis labels up to 10 characters). Each tick is one unit. Add up to three `| vec NAME: X,Y` arrows from the origin. Use distinct names up to eight characters and coordinates from −4 to 4 with up to two decimal places. Both coordinates cannot be zero. A trailing `*` highlights one vector.
- Add one optional `| curve NAME`. Choose `sin` or `cos` in radians, `parabola` for x², `exp` for eˣ or `line` for y = x. Curves draw from left to right within the grid.

See the [three-character script](../launch/pulse/character-acting/proof.pulse) and the [two-character dialogue script](../launch/pulse/dialogue/proof.pulse).

## Keep the scene behind the text

```text
explain Follow the light
aspect 9:16
bpm 120
score pulse
0 backdrop orbit.mp4
0 overlay stat "120 FPS" "Sunspire Citadel · 1080p"
15 overlay title top "25 KB that follows the sun"
30 overlay diagram center Sun | Water | Reflection
90 overlay clear
105 fullbleed pool.jpg drift
105 overlay step "Follow the ripples"
150 overlay tag "Underwater"
end 195
```

`backdrop PATH [drift]` (also `fullbleed`) center-crops a PNG, JPEG or looping MP4 to fill the canvas. Add `drift` for a gentle push over the shot. The clip plays silently from the cut. Replacing or clearing the overlay never resets playback. Another backdrop, rig or layout ends the shot.

Use `top`, `center` or `bottom` after the overlay kind. Tags default to the top and everything else to the bottom. The shade follows the text. Stat, title and step accept a second quoted caption or ` | LABEL` with optional `\n` breaks. A diagram connects two to four labels, one per beat.

For automatic timing, omit the frame numbers and `end`, then put `say TEXT` after each picture. With `score pulse`, a backdrop and its first overlay can share a beat. Scene cues snap to the closest beat (rounded to a 30 fps frame), along with narration and effects at the same frame. Allow a separate beat for each change. Keep the generated `FILM.mp4.cues` beside the video for `bin/pulse verify FILM.mp4 --width 1080 --height 1920 --audio --cues SCRIPT`. This checks the recorded schedule against the script, master and audio hits. Without a score, explicit frames stay exact.

## Replay evidence and walk through a capture

```text
explain Find a setting
replay checks.log 1..3
highlight 2
say The second check passed.
rig settings.png Search settings
highlight 0.25 0.02 0.5 0.08
click 0.28 0.06
type 0.28 0.06 font size
say Click the search field and type font size.
rig result.mp4
zoom 0.6 0.85 1.8
say Here is the matching setting.
```

`replay FILE` reads a log, a JSON object or array of objects, or one object per line in a JSONL file. Paths start beside the script. Blank lines do not count. Give a maximum row count or an inclusive range starting at one. `highlight N` counts from the first selected row. Each page holds six rows. A long record ends with an ellipsis after 67 characters. Missing files, empty selections and malformed JSON fail the check.

Walkthrough coordinates run from zero to one within the fitted image, measured from its top left. A highlight starts at X and Y and extends by W and H. A click lands halfway through its cue or after 16 frames, whichever comes first. `--no-sfx` silences the click. A zoom clears the previous overlay, keeps the point in view, stops at the image edge and accepts scales from 1 to 16. Use scale 1 to pull back. These cues annotate a capture. Show the next screenshot or clip to demonstrate an actual change in the app.

## Keep an object on stage

```text
explain The middle runs twice
0 stack First 26 | Middle 28 x2 | Last 24
0 keep model
30 focus model 1
30 accumulate model 26 passes
60 move model top
75 hook First trip
75 focus model Middle 28
75 accumulate model +28
120 hook Second trip
120 accumulate model +28
165 focus model 3
165 accumulate model 106
165 stat 24 | final layers
220 move model clear
220 stamp Same stack. More work.
end 285
```

- Write `keep ID` after a kinetic card. It takes no extra beat in an untimed script. Pin up to two cards, with room for a new picture. A new card followed by the same ID replaces the old one. Other layouts have their own stage. Pins return when you cut back to cards.
- To move a pin as a new card appears, put `move`, `focus` or `accumulate` above that card on the same `say` beat. They start together. A beat containing only pin commands still plays them in sequence.
- `move ID top`, `bottom`, `left`, `right`, `center` or `corner` shifts the entire object. The next card takes the other side. A centered object moves up to make space. With two pins and a third picture, the pins share the top row. `move ID clear` releases one.
- `focus ID TARGET` takes a one-based index or the printed name of a stack layer, bar, step, pipeline stage, table row, loop stop, chart series, waterfall step or lane. Use `focus ID all` to restore the group.
- On a pinned `mermaid` card, `focus ID TARGET` takes a box, person or message by its label, its Mermaid id or its number, and several with commas. On a pinned `code` or `diff` card it takes line numbers, such as `3,5..6`. The parts you name become `active`, the ones that had the light become `done`, and the rest go `idle`. A line that leads into the active box lights with it. Add `as idle`, `as active` or `as done` to change only the parts you name.
- `accumulate ID 54 passes` sets the count. `accumulate ID +28` adds 28 and keeps the label. A minus sign subtracts. A numeric stat or tally changes in place. Other cards get a counter above the picture. Tally counts must stay within the grid.

## Show a changing quantity

Use numbers up to 999999 in magnitude with up to two decimal places. Write units in labels.

- **Chart** takes the first and last x labels separated by `..`, two named series with 2 to 24 equally spaced samples each, and an optional description of the gap. Both series need the same number of samples.
- **Waterfall** takes 2 to 6 steps. Start with the opening amount. Positive steps add and negative steps subtract. Prefix a subtotal or final balance with `=` to draw it from zero. Pulse checks the arithmetic.
- **Lanes** takes 2 to 6 jobs. Use one time unit throughout. Each job has up to eight non-overlapping intervals in order, starting at or after zero. The latest end sets the elapsed time. The sum of busy intervals gives the time in sequence.
- **Loop** keeps its existing `x8 passes` form. Try `loop Read | Gate* | Middle x2 | Output | carry 26 -> 54 -> 82 -> 106 passes | branch Repeat the middle`. Each arrow advances the center count at the end of a lap. Use up to 12 arrows. With two endpoints, `x3 | carry 26 -> 106 passes` spreads the change across three laps. `accumulate` also works in place of `carry`. The optional branch note sits above the ring and a star marks the gate.

## Pages

A page is a picture with structure. Writing its cue cuts to it. Use one only when the story has that shape.

| Cue | Page | Use it when |
| --- | --- | --- |
| `flow A B` | map | Parts hand work to each other. Never for a list. |
| `step KEY TEXT` | trace | Events happened in an order and each has a result. |
| `delta LABEL \| BEFORE \| AFTER` | compare | One measure changed. Numbers get bars. |
| `choice CHOSEN \| INSTEAD OF \| WHY` | choices | Someone could overrule a call you made. |
| `code FILE N`, `before`, `after` | diff | The change is a line of code. |
| `rig PATH` | rig | A still or clip from the project shows it best. `loupe`, `hud` and `wire` point into it. A clip freezes on the frame where its first walkthrough cue, loupe or wire lands. |

A page opens under the last hook or statement. `headline TEXT` retitles it.

## What the check refuses

`--check` checks the script, then runs Bloodshot’s picture verifier on the scheduled scene without encoding video. A script error points to the line. A picture failure reports the frame and finding, including motion, clipping, overflow, contrast or missing fonts.

- Three cards of one kind in a row.
- More than five seconds in which nothing on screen changes. One U4 message lists each long hold with its line and duration. Give the line another picture, or split it.
- A page that draws nothing.
- A missing music file or an unknown sound.
- With `--voice`, narration that runs past the end or leaves less than three frames before the next spoken cue. The U2 message gives the earliest frame that works.
- Project shorthand on screen or in speech, and words that sell instead of telling, such as "seamless".
- For `update`: a missing goal, change, criterion, proof, limit or decision, and a proof line that is not in its file.

Text longer than its place reads best at is set smaller, with a note. Twice the length is refused.

## Themes

`--theme DESIGN.bleed#MODE` restyles every screen from a [Bleed](../pulse/BLEED.md) design without touching the script or its timing. [themes/update.bleed](themes/update.bleed) holds 16 modes. Four are Pulse's own: Paper (light, serif), Signal (dark, monospaced headlines), Blueprint (deep blue with yellow) and Poster (yellow with blue, rounded). Eleven follow the Pulse styles: `xkcd`, `welch`, `kurzgesagt`, `mustard`, `wendover`, `vox`, `3b1b`, `fireship`, `riso`, `blood` and `codingtrain`. `knit` is black wool with bone and crimson yarn, made for the [`knit` shader](#knitting).

A design supplies up to 50 tokens in one collection. Set only the ones you care about, and Pulse derives the rest.

- Set `page`, `ink`, `accent`, `good`, `bad` and `warn` as colors.
- Use `muted` for labels and credits, `panel` for boxes and cells, and `rule` for outlines, rails and rings. When `muted` equals `ink` and `panel` equals `page`, Pulse derives those colors from ink and page.
- Choose `sans`, `serif`, `rounded` or `mono` for `headline_font` and `body_font`. Set the title weight with `headline_weight`.
- Use `radius`, `stroke` and `bounce` for shape and motion. Set `focus` to `bar` or `wash`.

Ink must hold 7 to 1 against the page, `muted` 4.5 to 1, and each hue 3.1 to 1 while it fades in. `theme MODE` switches mode part-way through a film.

### Diagram and code states

Four states run every `mermaid`, `code`, `diff` and `tex` card: `enter` as a part arrives, `active` while it has the light, `done` once it has settled, and `idle` when the light is elsewhere. The reveal, `focus` and `theme` all read the same tokens, so a diagram keeps its state when the theme changes. When `focus` moves the light to a box, the light first runs down the line into it, and the box takes it as the line lands. Name a token by its state and part, such as `active_fill`.

| Token | Sets | Range | If left out |
| --- | --- | --- | --- |
| `*_fill` | inside of a box | color | `done`: `panel`. `active`: `done_fill` with a fifth of `accent` |
| `*_stroke` | outline of a box, and the bar beside a lit code line | color | `done`: `rule`. `active`: `accent` |
| `*_edge` | lines, arrows and their labels, and formula signs as they land | color | `done`: softened `ink`. `active`: `accent` |
| `*_label` | words in a box | color | `ink`, or `page` where that reads better on the fill |
| `*_width` | line weight, times `stroke` | 0.5 to 3 | `done` 1, `active` 1.5 |
| `*_scale` | size of a box | 0.9 to 1.1, `enter` 0.5 to 1.2 | `done` 1, `active` 1.03, `enter` 0.88 |
| `*_opacity` | strength | `idle` 0.3 to 0.8, `enter` 0 to 1, the others 1 | `idle` 0.45, `enter` 0 |
| `state_frames` | frames from one state to the next | 4 to 14 | 8 |
| `code_add`, `code_remove`, `code_focus` | band behind a new, old or lit line | color | `done_fill` tinted with `good`, `bad` or `active_stroke` |

`idle` starts from `done`, and `enter` starts from `active`. Setting `active_fill` alone is enough to restyle every diagram. Labels must hold 4.5 to 1 on their fill, lines 3.1 to 1 against the page, and ink 4.5 to 1 on each code band. The check names the token that falls short.

```text
mermaid "flowchart TD; A[Plan]:::done-->B[Build]:::active; B-->C[Test]:::idle; C-->D[Ship]:::idle"
say Planning is done and the build is under way.
keep plan
focus plan Build as done
say The build is finished.
focus plan Test, Ship
say Testing and shipping start together.
```

`:::idle`, `:::active` and `:::done` set the state a box rests in before the first `focus`. Other Mermaid classes and raw colors are left out with a note, so the theme stays in charge.

### Card states

`steps`, `pipeline`, `matrix`, `bars` and `chart` read the same state tokens, so they match the diagrams beside them in every mode.

- **Steps and pipeline** light one part at a time. The light runs down the line into the next part, which takes it as the line lands. The part it left settles to `done`, and parts still to come wait `idle`. `focus` moves the light the same way.
- **Matrix** is a ruled table. A starred cell stands on an `active` box. `focus ID ROW` lights a row with the `code_focus` band and sends the other rows `idle`.
- **Bars** share one track and set their values in a column on the right. The starred bar is `active`, or the first when none is starred. `focus` lights another and the rest go `idle`.
- **Chart** draws its first series in the `active` line color and its second in the `done` one. `focus` runs the light along the series you name.

Numbers in these cards sit in equal-width columns and count up without shifting. Serif modes set them in the sans face, whose figures all stand on the line.

The optional `idiom` token sets the line work and background. The legacy `mascot` token still parses for compatibility. Only an explicit `actor` cue draws a character.

| Mode | `idiom` | `mascot` |
| --- | --- | --- |
| Default | `clean` | `none` |
| `kurzgesagt` | `vector` | `bird` |
| `xkcd` | `wobbly` | `stick` |
| `mustard` | `drafting` | `compass` |

See the [three-style example](../launch/pulse/mascots-and-styles/proof.pulse) for a pinned pipeline that changes focus as the theme switches.

## Sign off with a heartbeat

```text
explain Why agents need tickets
hook Tickets sound *boring.*
say Tickets sound boring. But for AI agents, they fix the hardest problem.
stamp Give agents a *ticket.*
say So give them a ticket.
outro
```

Write `outro` as the last cue. A bare `outro` signs *Made with Pulse.*, and `outro TEXT` signs your own words, up to 32 characters. The last word is set in the headline face and a closing period takes the accent.

- **The mark is a cardiac monitor.** A bright write head runs left to right under the words and draws one heartbeat at a time: flat baseline, a small P wave, one sharp R spike in the middle, a rounded T wave and flat baseline again. The fresh trace behind the head glows hot and fades along the sweep, and a short dark gap just ahead of the head wipes the last heartbeat as the next one is written. No two heartbeats are the same: with each breath the spike lands a little early or late and grows or shrinks, the baseline rises and falls a couple of pixels, and the P and T waves vary a little, the way a healthy heart's do. Each R peak flares, sends a faint ring outward, and brightens the lead words a little.
- **It keeps time with `bpm`.** Every R peak sits within a few hundredths of a second of a beat on the film's grid, and its thump moves with it. One heartbeat spans the whole number of beats closest to 72 a minute: two beats at `bpm 120`, so one heartbeat a second. Without `bpm` the grid is 120. An outro can use `bpm` without `score pulse`.
- **It is heard.** Each R peak plays a soft sub-bass thump with a quiet monitor tone on top, and the mixer masters the film to −14 LUFS as usual. `--no-sfx` silences it. A thump needs half a second before the film ends, so the last heartbeat comes no later than that.
- **It follows the theme.** The trace is drawn in the theme's `accent`. On a dark page it is light, with a soft phosphor glow, grain in the glow, and a slight color split as each R peak flares. On a light page it is printed ink that fades along the sweep. No new tokens.
- **Timing.** In an untimed script the outro holds for about three heartbeats after the last line. In a timed script, give it about 4 seconds, for example `0 outro` and `end 120` at `bpm 120`. The check counts the outro as moving, so it never reports it as a long hold.

[explainers/made-with-pulse.pulse](explainers/made-with-pulse.pulse) is the 4-second bumper on its own.

## Shaders that follow the sound

`shader NAME...` runs Metal shaders from the next picture on. They read the finished soundtrack, so they move with this film's own voice, music and effects. Each `shader` line replaces the one before, and `shader none` stops them all. A change fades over a third of a second.

```text
explain Sound you can see
music bed.m4a -16

shader field ribbon
hook Every shape here is *listening.*
say The ribbon opens with each syllable, and the light behind it rings on every kick.
shader ink
versus Drawn once | Drawn *by hand*
say This one prints the frame as ink on paper.
```

- `field` lights the page behind the card. Hairline orbits carry beads that run faster while the sound is loud, soft orbs swell with the bass, and every beat sends one ring out from the centre. On a dark page the light is added. On a light page it is a wash of the accent.
- `ribbon` draws the spectrum of the soundtrack above the captions: low pitch in the middle, high pitch at the tips, three sheets that each listen a little later than the one in front.
- `beat` draws a rule above the captions. Every beat runs a spark along it from left to right. A written `sfx hit` also sends one soft band of the accent across the frame.
- `ink` prints the frame as ink on paper: every edge wobbles and is redrawn every fourth frame and on each beat, solid ink thins where the paper shows through, the page takes grain and fibre, and the accent is printed as its own plate, slightly out of register. A theme with more `bounce` wobbles more.
- `knit` makes the frame a piece of knitting. [Knitting](#knitting) says how it treats a card.

Beats are the kicks in the music and every `sfx` cue. A film with neither takes each card as a beat. The second color in the field and the ribbon is the theme's `warn`. The shaders rest while a `rig` fills the frame. `--check` has no soundtrack to read, so it stands the cards in for the beats and reports the same picture checks as the render. [examples/shaders/shaders.pulse](examples/shaders/shaders.pulse) shows the first four, after `examples/shaders/bed.sh` has written its music.

### Knitting

```sh
bin/pulse update FILE -o FILM.mp4 --theme update/themes/update.bleed#knit --voice edge:en-US-AvaMultilingualNeural
```

```text
shader knit
hook Dyed *into the wool*
say Every word is dyed into the wool, stitch by stitch.
surface ink
versus Printed on top | *Knitted in*
say The next picture can use any color of wool.
```

Put `shader knit` before the first card. The picture becomes one piece of stockinette, 36 stitches wide, lying on the page with the end of its yarn pulled out of the corner. Captions and the credit stay on the plain page below it.

- **Type and shapes are dye.** Large figures and bars end on whole stitches. Headlines keep their own outline, and labels are drawn flatter, so small type stays readable.
- **A cut pulls the thread.** The piece comes undone from the top over twelve frames and the next card is knitted in from the bottom over fourteen. Give each card at least two seconds. Cards held with `keep` stay knitted.
- **A beat ripples the wool.** Each kick or `sfx` sends a ripple through the cloth. The loose end of the yarn lies still until the next cut.
- **The wool takes the page color.** `surface ink` knits a card in the ink color. A stamp is knitted in the accent. Any other theme works too.

The camera push, tilt and blur of a card are left out while it is knitted, so the type stays in line with its stitches. `knit` and `ink` each remake the whole frame and cannot run together. `field`, `ribbon` and `beat` can join either. A render takes about five times as long as a plain one. [examples/shaders/knit.pulse](examples/shaders/knit.pulse) is a short film in this style.

## Setting frames by hand

Open every cue with its frame at 30 fps and close with `end FRAME`. A timed script cuts between pages with `FRAME layout NAME` and refuses a body cue on the wrong page. `--no-captions` leaves the captions off.

### Particle charts

Declare the data once. Each cue changes one part of the current chart. In this example, the web slice comes forward on beat two. Two beats later it becomes a bar drawn with hexagons.

```text
explain Orders by source
bpm 120
score pulse
b0 pchart ring | Orders | Store: 42 | Web: 84 | App: 63
b2 focus Web
b4 morph bars
b4 glyph hex
b6 palette blood
b8 focus all
b8 morph flow
end 165
```

- Write `pchart SHAPE [GLYPH] [PALETTE] | Optional title | Name: 12,8 | Other: 6,10`. The defaults are `dots` and `theme`. Give 2 to 6 distinct names and 1 to 8 samples per name, with equal row lengths. Use numbers between 0 and 999999 and at least one positive sample. The legend shows row totals.
- `morph ring` and `morph pie` divide the total clockwise from the top. `morph bars` compares row totals against the largest. `morph flow` takes rows from input order on the left to largest first on the right. Ties keep their input order. `morph heatmap` puts the first row at the top and the first sample on the left. Intensity follows the sample relative to the largest cell.
- `glyph dots`, `slots`, `ascii`, `diamonds`, `crosses` or `hex` changes the marks.
- Choose `palette emerald`, `blood`, `amber`, `slate`, `blueprint`, `paper` or `vox` for Tally's ground, ink and accent ramp. The typefaces still come from Bleed. Pinned charts keep their own ground. Use `palette theme` to return to the film's colors.
- Neural lighting starts on. Write `ao off` on the chart's opening beat for flat marks, then `ao on` to restore the shadows and rim light. These switches also accept a pin, such as `ao sales off`. Pulse evaluates Tally's 368-byte radiance and 384-byte occlusion models in Metal at each covered mark. The lighting changes neither the data nor the glyph mask.
- A new `morph`, `glyph`, `palette` or `focus` cue redirects a critically damped spring. The chart keeps moving through an interruption. Sampling a frame directly gives the same result as playing up to it.
- `focus Web`, `focus 2` and `focus all` move or release the light. To address a pinned chart, write `keep sales` after it and include the ID, as in `glyph sales slots` or `focus sales Web`.
- `b0` starts at frame zero. Each `bN` cue rounds independently to the nearest frame on the score grid, so fractional beat lengths never accumulate drift. You can mix beat addresses and frames in order. End with `end FRAME`. In a narration-timed script omit all addresses and `end`, as usual.

[The Tally showcase](explainers/tally.pulse) switches the lighting on during the first ring and visits all seven palettes in 15 seconds. [The original showcase](explainers/particle-charts.pulse) uses one week of example orders and all six glyphs. Run `bin/pulse update update/explainers/particle-charts.pulse --theme update/themes/update.bleed#Signal -o out/orders.mp4` to render it.

#### From Blood

The [particles package](particles/chart.blood) has no renderer dependencies. Add `update/particles` as a workspace member and `Dep { name: "particles" }` to your package. The builder accepts totals directly or a matrix with `Chart.rows` or `Chart.heatmap`. Blood indices start at zero. Use `.all()` to clear focus.

```blood
let chart=particles.Chart.pie([42.0,84.0,63.0]).glyph(.Hex).palette(.Blood).focus(1)
let layout=chart.morph(.Flow).layout()?
```

`layout()` validates the input and can fail with `particles.Invalid`. It returns the chosen shape, glyph, palette and selection alongside the normalized bands Pulse draws. Each band supplies its total, start and share, relative height, flow destination and heat samples.

### Live terminal, score and color

Build with Blood 0.0.27 and run through `bin/pulse update`. This six-second example prints colored text through a pseudo-terminal and then reads the Mac's OS version.

```text
explain A live terminal
bpm 120
score pulse
lut kodak2383
0 term "printf \\033[96mStarting\\033[0m\\nReady"
90 term "sw_vers"
end 180
```

The live list is exactly `sw_vers`, `uname -srm` and `printf TEXT`. Pulse passes TEXT as one argument to a fixed format. There is no shell expansion. For other commands write `term "make build" | build.ansi` to display an existing UTF-8 capture (up to 64 KiB) relative to the script. The capture always takes precedence. During `--check` or with `PULSE_OFFLINE=1`, printf previews support `\\033`, `\\r` and `\\n`. System commands show a placeholder without a capture. VT resolves cursor movement and foreground colors on a 36-column, 32-row screen. Pulse reveals the final screen by row.

`score pulse` replaces the music bed and automatic card accents. Each bass hit and key tap starts on the absolute beat grid. Use an integer `bpm` from 30 to 300 (default 120). The score runs up to 1250 seconds. Speech and separately authored effects retain their cue times. The existing mixer masters the combined track to −14 LUFS.

Choose `lut noir` for monochrome, `lut bleach` for reduced saturation or `lut kodak2383` for an original warm print look. A script-relative `lut film.cube` accepts 3D grids through 65 per side. The renderer saves the parsed cube beside the output and applies tetrahedral interpolation after compositing. Rescoring leaves the picture untouched.
