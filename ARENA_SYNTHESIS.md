# Pulse language arena: synthesis

`CTX-PROD-436`, branch `feat/arena-pulse-v3-synthesized`, based on `feat/arena-pulse-c1` at `960705a`. `ARENA_RATIONALE.md` is Candidate 1's own note from before this synthesis. Where the two differ, this file is current.

## Base and why

**Candidate 1, 18/25.** It has one idea that covers every change: write each number once where it reads naturally, and let the compiler find the evidence, draw it large and hold the speech to it. It adds no keyword, and its number rules live in one module, `figures.blood`.

## Cross-judge verdict

| Candidate | Score | Outcome |
|---|---|---|
| C1 | 18/25 | Base, with five fixes |
| C2 | 17/25 | Three grafts |
| C3 | 9/25 | Rejected |

Scores and the bug list come from the arena brief. I did not rescore the candidates. All three finished, and all three missed the unchecked flag label.

## Fixes to the base

1. **Speech matches units.** A spoken multiple or percentage needs a figure shown as one, or a ratio or percentage worked out from two figures on one card. `300 frames` no longer backs "300x faster" or "300 percent". The unit can be in the metric, beside the number, or the next words on the card.
2. **Narrow budgets.** The middle of the ±5% runtime range decides. Outside the budget is `E0204`. Inside, with an edge over the line, is warning `W0204`.
3. **Unit words stay attached.** `"{m.speedup} times faster"` prints as one highlighted line, never `2.34` above "times faster". An explicit `stat` still draws a bare number large.
4. **One-word block flags.** A one-word flag with its own `label` keeps both and raises no `E0102`.
5. **Flag labels are checked.** `flag "30x": ...` is `E0308` in every spelling. Flag choices had the same hole, so they are checked too.

## Grafts from Candidate 2

1. **Two-phrase flags.** `flag "Local test": "Only this setup": "Speech"` shows "Local test: Only this setup" within the ten-word cap. C1's one-word label stays. The last place can also be a hold, as in C2.
2. **Runtime check before capture.** `check_runtime` in `the timing pass` runs on the locked speech before any frame is captured. It replaces C1's separate check after the render, which now covers only external renderers.
3. **Highlights in `flow` labels and `delta` captions.** Captions are also escaped once. Decks with starred flow labels go to the native renderer, because fast-explainer prints the stars.

## Rejected

| Idea | Source | Why |
|---|---|---|
| Hold undeclared decks to 6s to 32s after rendering | C2 | The author never promised a length |
| Ban all digits in speech | C2 | Rejects true, shown numbers |
| Free `unit` property | C2 | `stat m.bench.frames` with `unit "x"` prints `300x` |
| Caption scrubbing | C3 | Corrupted `*48 steps*` |
| Dropping extra colon strings | C3 | The author loses text without knowing |
| Fixed 320 wpm clock, space-separated flows, `stat x unit` | C3 | Unmeasured, ambiguous, and a second way to write units |

I also built and removed one check of my own. It rejected `"{m.mobile_pct} percent"` in speech when the card showed a bare `72.9`, which blocked an honest deck.

## Verification

### Tests

1,093 collected, none skipped. In the last full run 1,092 passed and one failed: `test_native_webgpu_cinema_seek_matches_fresh_and_sequential`, which compares GPU pixels. It was already flaky:

- Alone, it failed in 1 of 5 runs here and 1 of 5 on untouched `main`, at a load average near 90.
- Its three-file group failed on it again in both reruns. Its own file then passed in 3 of 5 runs here.
- This branch does not change that renderer.

An earlier full run passed that test. Its one failure was a new test with a wrong expected length, since corrected. New coverage extends four existing files. One C1 test was replaced, because graft 1 changes what a long flag label does.

### Saved `CTX-PROD-433` decks

| | main | C1 | C2 | Synthesis |
|---|---|---|---|---|
| All saved, of 36 | 27 | 28 | 32 | **31** |
| First submissions, of 24 | 18 | 18 | 21 | **20** |

- Recovered from main: G-B2, H-C2 (two attempts), H-D2 (third attempt) and H-E2.
- C2 scores one higher because it accepts G-D1, which rendered at 19.5s against a 20s minimum. We reject it.
- Still rejected: H-B1 (two-item stamp), H-B3 (two-bar rank) and H-D2's first two attempts (both, plus typed numbers).
- H-D1 passes the checker with `W0204`. Rendered natively, it locked at 19.50s and stopped with `E0204` before capture.

### Controls

| | main | C1 | Synthesis |
|---|---|---|---|
| Bad decks rejected, of 22 | 5 | 10 | **22** |
| Honest decks accepted, of 13 | 13 | 13 | **13** |

I wrote most of these around the judge's findings, so they show the holes are closed. They are not an independent sample. Two of main's five rejections are only because it lacks the flag syntax.

- **Rejected:** uncaveated `10x`; spoken `30x` and "thirty times faster"; "It is 300x faster" and "Errors fell by 300 percent" beside `300 frames`; `30x` in flag text, label and choices; a lone number repeated as evidence; G-D1.
- **Accepted:** "down 13.6%", rounded and spelled-out true figures, "300 times per second", honest decks, and `*48 steps*` unchanged.

### Local decks

223 distinct `.pulse` files, the same list C1 used. One cannot be read by any version.

| | main | C1 | Synthesis |
|---|---|---|---|
| Valid | 160 | 154 | 155 |

Against main, 151 stay valid, 9 are newly rejected and 4 are newly accepted. Two of the nine are eval files, G-D1 and the spoken `30x` control. The other seven say a number their cards do not show, or show without its unit, and need an edit before their next build:

- `fontgpt_launch` and `doom_grotesk_trailer` say "percent" over a bare number. C1 accepted these two.
- `medical`, `sherpa_medvault_beat_demo`, `generations_big_explainer`, `how_beat_works_explainer` and `night_shift_morning` were already rejected by C1.

### Renders

G-B2 and G-D2, both the original source and the rewrite, scored 100 in `video-eval` with 0 black frames, 0 cyan and -14 LUFS. Native renders of both rewrites made 0 WebGL attempts across 11 cards. A native deck with a starred flow, a starred delta and a two-phrase flag scored 94 with a `trailing` audio note.

The rewrites use 180 and 161 tokens against 217 and 195 for direct JSON. I edited C1's versions, using `stat` for the 300 because "frames" is now a unit word.

Strips and logs are in the untracked `.scratch/verify/`.

## Limits

- **A bound number can still carry the wrong unit.** `"{m.bench.frames}x faster"` passes on a card or in speech, because the author bound it. The compiler does not know that 300 is a count.
- **Right number, wrong sentence.** "Playwright was 2.34x faster" still passes.
- **Unchecked words.** "Twice", "half" and "hundreds of times" are not read as numbers.
- **`pulse ship` keeps its existing default budget.** It already held undeclared decks to 6s to 32s on `main`, and that is unchanged.
- **No model has written the new language yet.** The replay shows compatibility. A win over direct JSON needs a fresh blind comparison.
