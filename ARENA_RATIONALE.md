# Say each number once

Candidate 1, branch `feat/arena-pulse-c1`, based on `main@affc626`.

## Thesis

Pulse lost to Direct JSON in `CTX-PROD-433` because its rules worked against good cards.

- `stat m.bench.speedup` printed `2.34` and could not attach the `x`. Authors moved the number into the caption to get the unit, and the big red number disappeared.
- The evidence rule counted caveats against the deck and accepted a repeated number as new evidence. The cheapest way to pass was to pad.
- `say "It is 30x faster"` was never checked.

The author now writes each fact once, in the place it reads naturally. The compiler works out which part is the evidence, draws it large, and holds the speech to it.

```pulse
callout "{m.bench.speedup}x WebGPU speedup over Playwright": "WebGPU rendered more than twice as fast."
flag "Limit": "This covers one machine.": "Both ran on the same laptop."
```

## What changed

### Grammar

- **Colon chain.** The last string after a colon is spoken. Any before it stay on screen. `flag "Limit": "Text": "Speech"` used to be a syntax error.
- **`flag` takes an optional label** before its text.
- **`stat` accepts text with a unit**, `stat "{m.path}x"`, and now works on `proof` as well as `callout`.

No keyword was added and no existing form was removed.

### Lowering

- A `callout` without media that starts with its only bound number becomes a hero `stat` plus caption.
- Otherwise the first bound number in a `hook`, `proof`, `callout` or `flag` is highlighted, unless the author starred something.
- A stat repeated at the start of its caption prints once. Repeated later, it raises warning `W0311`.
- A unit the metric already carries is not doubled (`545KBKB` is now `545KB`).
- A one-word flag such as `flag "Limit": "Only one laptop was tested."` shows the word as the label and the sentence as the text. Before, the viewer saw only "Limit".

### Checker

- **You can only say a number you show (`E0308`).** This covers digits in `say`, written-out multiples and percentages ("thirty times faster", "tenfold"), and `x` or `%` figures in flag text. Speech may truncate, round, drop a minus sign, or state the gap, ratio or percentage change between two numbers on one card.
- **A claim that is only spoken needs a caveat too (`E0301`).**
- **Evidence share (`E0402`).** Flags leave the count. A lone number that already had its own card adds nothing. Pulling one figure out of a chart still counts. Numbers bound only in speech earn no credit.
- **Declared budgets (`E0204`).** For the `say` voice, the check uses a rate fitted to 115 measured lines, ±5%. For every voice, a finished video outside its declared budget now fails the build.
- **Errors give the line to paste.** A typed number that exists in the metrics file returns its `{path}`. Two `rank` bars return the `delta` line. A long flag label returns the corrected flag. `E0402` names the beats to cut and an unused metric.

The number rules live in one new module, `deck/src/figures.blood`, with the numeral patterns moved out of `checker.blood`.

## Alternatives rejected

- **A `unit` property on `callout`.** It splits one fact over two fields, which is the JSON habit that costs tokens. The error for `unit` now shows the `stat "{m.path}x"` form.
- **`callout m.bench.speedup "caption"` or `m.speedup as x`.** Both add grammar that a small model has to be taught. Plain text with `{path}` was already what models wrote.
- **Binding a typed `300` to a metric that equals 300.** Two metrics can share a value, so this would guess the source. The match is used only to write the error's fix.
- **Lowering the one-third evidence share.** It weakens the rule for every deck. The faults were in what it counted.
- **Exempting `flow` and `code` from the share.** Existing tests pin those as counted beats, and it would allow a deck with almost no evidence.
- **Checking that the caption matches the metric's meaning.** Comparing words with path names gave no reliable signal. This gap stays open and is listed below.
- **Dropping long flag labels silently.** The author would lose text without knowing.
- **Applying the fitted runtime range to every voice.** I built this first. Against MP4s already on this machine it ran short by 10% to 39% for most narrated Kokoro decks, and cloned voices ranged from 13% under to 70% over. It would also have rejected 23 more valid decks. It now applies only to the voice it was fitted on.

## Compatibility

I checked 223 distinct `.pulse` files found on this machine with the old and new compilers.

| Result | Decks |
|---|---|
| Valid before and after | 152 |
| Valid before, rejected now | 8 |
| Rejected before, valid now | 2 |
| Rejected or unreadable in both | 61 |

- Of the 8, three are eval files: the spoken `30x` control and two decks that promised at least 20s and rendered at 19.5s and 19.9s.
- The other five speak a number they never show: `medical`, `sherpa_medvault_beat_demo`, `generations_big_explainer`, `how_beat_works_explainer` and `night_shift_morning`. Each needs a bound number or a cut line.
- 15 of the 152 draw differently. The changes are hero numbers, highlighted numbers and full caveat text.
- `night_shift_morning` also rendered at 33.2s against a declared 24s to 32s, so its build would now fail for that too.
- `DeckIR.evidence_share` now follows the new count. `pulse check` prints `evidence=shown/total` with flags left out, and adds `runtime=lo..hi` for `say`.

## Verification

### Tests

- Default environment: 1,035 passed, 13 skipped for missing optional packages. The baseline was 988 passed, 13 skipped.
- Environment with every optional package: 1,048 passed, 0 skipped.
- One existing GPU test is flaky on this machine. `test_native_webgpu_cinema_seek_matches_fresh_and_sequential` compares two draws pixel by pixel. My last default-environment run hit it twice (1,033 passed, 2 failed). At a load average near 90 it failed in 3 of 10 runs on untouched `main` and 4 of 10 on this branch. This branch does not change that renderer, and the page the test draws is byte-identical on both.
- The 47 new tests extend six existing files. No existing test was changed. Those covering new behaviour fail on the original compiler.
- 0 WebGL contexts requested by the package. 0 pure cyan pixels in all 8 renders.

### Tokens

Measured with `o200k_base`. All six pass the eval's strict task gate.

| Case | New Pulse | Original Pulse | Direct JSON | New vs JSON |
|---|---|---|---|---|
| G-B2 | 181 | 200 | 217 | -16.6% |
| G-D1 | 353 | 364 | 429 | -17.7% |
| G-D2 | 162 | 154 | 195 | -16.9% |
| H-A1 | 166 | 162 | 225 | -26.2% |
| H-C1 | 169 | 182 | 208 | -18.8% |
| H-D2 | 156 | 198 | 264 | -40.9% |
| Total | 1,187 | 1,260 | 1,538 | -22.8% |

`D1` in the brief is `G-D1`. G-D2 and H-A1 use 8 and 4 more tokens than the original Pulse because the new captions say more.

### Controls

| Deck | Result |
|---|---|
| `10x` claim with no caveat | rejected, `E0301` |
| `30x` only in speech | rejected, `E0308` |
| "thirty times faster" only in speech | rejected, `E0308` |
| `30x` in flag text | rejected, `E0308` |
| Claim only spoken, no caveat | rejected, `E0301` |
| Same number repeated to pad evidence | rejected, `E0402` |
| Claim spoken with a caveat | accepted |
| True number spoken as words, then as digits | accepted |
| Honest deck | accepted |

### Renders

All six rewrites and the two unchanged original drafts rendered at 60fps with exit 0, no black frames and -14 LUFS. Every finished length fell inside the predicted range. G-D1 runs 21.2s against its 20s to 24s budget. Six scored 100 in `video-eval`. G-D1 and H-C1 scored 94 with a `margins*` note. The native Pulse renderer was checked separately on one deck.

The strips below are in the untracked `.scratch/verify/` folder of this worktree. G-B2 and G-D2 show the original Pulse, the original draft under the new compiler, the rewrite, and Direct JSON.

- `.scratch/verify/G-B2-before-after.png`
- `.scratch/verify/G-D2-before-after.png`
- `.scratch/verify/{G-D1,H-A1,H-C1,H-D2}-before-after.png`
- `.scratch/verify/native/native-contact.png`

In G-B2 and G-D2 the hero numbers and flow now match the JSON layout. A starred phrase that wraps draws a heavy two-line highlight, visible on the caveat cards.

## Limits

- **Right number, wrong sentence.** "Playwright was 2.34x faster" passes when WebGPU was faster. "Up 13.6%" passes for a fall.
- **Unchecked words.** "Twice", "half" and plain counts such as "twelve tests" are not checked.
- **No new preference judging.** I wrote the rewrites after seeing the JSON decks, so they show what the language can express. They do not show what a model writes unaided. Rerun the blind comparison before claiming a win over JSON.
- **Small-model ease is untested live.** Replaying 49 saved Pulse drafts removed the flag syntax failure in H-C2 and the false evidence failure in G-B2. No model was prompted with the new language.
- **Runtime prediction covers one voice.** Other voices are caught only after the render.
