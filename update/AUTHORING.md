# Writing a Pulse explainer or update

`pulse update --help` prints the whole format on one screen. This page says how to use it well. The checked scene is described in [CONTRACT.md](CONTRACT.md).

```sh
bin/pulse update FILE --check
bin/pulse update FILE -o FILM.mp4 --voice edge:en-US-AvaMultilingualNeural --rate +60%
```

A script is plain text with one cue per line and no frame numbers. Write the picture, then the line spoken over it. The narration sets the timing, captions are drawn for every voiced film, and the film ends after the last line.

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

Start from a template in [templates](templates): [article](templates/article.pulse) for a piece someone else wrote, [handoffs](templates/handoffs.pulse) for a system whose parts pass work along, and [report](templates/report.pulse) for work someone has to accept. Three finished explainers are in [explainers](explainers).

## Write for someone who has never seen the project

- One idea on screen at a time. Each card fills the screen and clears the one before it.
- Use words a child would follow. Say what a thing does, not what it is called inside the project.
- No file names, paths, ticket or milestone codes, or code names, on screen or in speech. The check refuses them. A file belongs in `proof FILE LINE`, which shows the cited line as evidence.
- Two or three points. Cut the rest.
- Keep it to about 15 to 25 seconds, with a new picture every few seconds. Use `--rate +60%` to `+75%` for internal briefings.
- A number goes on screen only when the story needs it. Prefer a big line, a struck-out old way, or steps.

## Choosing the picture

Cards are the default. Each one is set large in the middle of the screen.

| Cue | Use it for |
| --- | --- |
| `hook TEXT` | The claim. Stars around words stress them. |
| `stat VALUE \| LABEL` | The one number that makes the claim real. It counts up. |
| `versus OLD \| NEW` | A change of mind. The old way is struck out. |
| `steps A \| B \| C` | Two to four things that happen in order. |
| `quote TEXT \| WHO` | Someone's exact words. |
| `stamp TEXT` | The takeaway. End on one. |

A page is a picture with structure. Writing its cue cuts to it. Use one only when the story has that shape.

| Cue | Page | Use it when |
| --- | --- | --- |
| `flow A B` | map | Parts hand work to each other. Never for a list. |
| `step KEY TEXT` | trace | Events happened in an order and each has a result. |
| `delta LABEL \| BEFORE \| AFTER` | compare | One measure changed. Numbers get bars. |
| `choice CHOSEN \| INSTEAD OF \| WHY` | choices | Someone could overrule a call you made. |
| `code FILE N`, `before`, `after` | diff | The change is a line of code. |
| `rig PATH` | rig | A still or clip from the project shows it best. `loupe`, `hud` and `wire` point into a still. |

A page opens under the last hook or statement. `headline TEXT` retitles it.

## What the check refuses

`--check` fails with the line to change, before anything is rendered.

- Three cards of one kind in a row.
- More than five seconds in which nothing on screen changes. Give the line another picture, or split it.
- A page that draws nothing.
- Project shorthand on screen or in speech.
- For `update`: a missing goal, change, criterion, proof, limit or decision, and a proof line that is not in its file.

Text longer than its place reads best at is set smaller, with a note. Twice the length is refused.

## Themes

`--theme DESIGN.bleed#MODE` restyles every screen from a [Bleed](../pulse/BLEED.md) design without touching the script or its timing. [themes/update.bleed](themes/update.bleed) holds two modes, Paper and Signal. A design supplies up to 13 tokens in one collection: colors `page`, `ink`, `accent`, `good`, `bad` and `warn`; `headline_font` and `body_font` (`sans`, `serif`, `rounded` or `mono`); `headline_weight`; `radius`; `stroke`; `bounce`; and `focus` (`bar` or `wash`). Ink must hold 7 to 1 against the page, and each hue 3.1 to 1 while it fades in. `theme MODE` switches mode part-way through a film.

## Setting frames by hand

Open every cue with its frame at 30 fps and close with `end FRAME`. A timed script cuts between pages with `FRAME layout NAME` and refuses a body cue on the wrong page. `--no-captions` leaves the captions off.
