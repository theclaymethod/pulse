# Where Pulse authoring costs retries

Narration timing was the most common warning in the archived scripts. The 26 decks contained 232 scenes, all with an explicit `say`. Eleven decks produced 42 warnings about speech exceeding a scene budget. A shorter syntax can remove repetition. It still has to preserve what the checker knows about speech, evidence and timing.

## What we observed

On 26 December 2026 at 07:51 Pacific, the checker at `15ddb91` replayed each local `exports/**/*.pulse` file against its own evidence directory. Twenty-five passed, some with warnings. One failed. These are saved revisions and the archive is live. Two morning-blitz decks were edited during later checks. There was no earlier local CLI trace ledger. These data cannot tell us how many attempts a person or agent needed to write a deck.

| Friction | Evidence and consequence | First repair |
|---|---|---|
| Narration and cadence | 42 W0608 warnings across 11 decks, six W0607 deck-rate warnings and one W0606 cadence warning. The first pitch deck had a cached 2.78 s line against 2.6 s. | Shorten the line and compare the recorded take with the next cut. For Qwen3, try `--auto-tempo`. |
| Time limits | `household-menu-proof/household_home_menu_beat.pulse` hit E0202 at line 16 (2.1 s hook against 2 s) and E0204 at line 2 (24.4 s against 24 s). | Trim the hook first, then recheck the deck duration. An undersized deck needs a longer hold or more content. |
| Claims and legibility | The same deck hit E0308 twice at lines 39 and 46 for an unbound numeral, and E0201 at lines 60 and 73 for overlong bar and stamp labels. | Bind a measured value or caveat a named claim. Keep the label short and put the rest in narration. |
| Missing proof | The intentionally broken example `bad_claim.pulse` fails at lines 8, 14 and 19 with E0302 (absent screenshot), E0201 (seven-word headline, cap five) and E0301 (uncaveated speedup). The other five examples compile. | Restore the file, trim the label and add one caveat. A bare path or literal cannot satisfy a proof slot. |
| Repetition | The six examples have 61 scenes, 40 explicit narration lines, 21 holds, 60 rows and 34 motion declarations. The educational deck repeats the same 2.5 s hold 20 times. | Set a default where repetition begins, group labels and shorten the shared metric prefix. |

For a local replay with the same archive layout, run this from the Pulse checkout. It skips the CLI ledger and uses the local voice cache when present.

```sh
python3 - <<'PY'
from collections import Counter
from pathlib import Path
from pulse_deck.cli import PulseError, check
from pulse_deck.parser import parse
from pulse_deck.syntax import Pulse
root = Path.home() / "dev/exports"
totals, per_deck, counts = Counter(), Counter(), Counter()
for path in sorted(root.rglob("*.pulse")):
    if path.is_symlink():
        continue
    source = path.read_text()
    counts["decks"] += 1
    try:
        counts["scenes"] += sum(isinstance(b, Pulse) for b in parse(source).deck.stmts)
        _, findings = check(source, path.parent)
        counts["passed"] += 1
    except PulseError as error:
        findings = error.diagnostics
    totals.update(d.code for d in findings)
    per_deck.update({d.code for d in findings})
print(counts, totals, per_deck)
PY
```

### Failure modes reproduced with controlled edits

These probes establish compiler behavior. Their frequency in historical authoring sessions is unknown.

| Input | What broke | What an agent can do now |
|---|---|---|
| Missing closing brace, single quotes or an unfinished string | E0002 stops parsing at the first syntax problem. | Follow the closing-delimiter or straight-quote hint. Use a colon for a one-line scene. |
| `hok`, `calout`, `soruce` | E0101 previously used the first scene sharing an initial. E0103 listed all allowed fields. | Use the nearest legal name at the caret. For example, `soruce` on a callout suggests `source`. |
| `word_slma`, `ease=snppy`, `curve=gentle` | E0701 used to point at the primitive even for invalid options. | Replace the indicated name with `word_slam`, `snappy` or `ease`. Suggestions preserve the arguments. |
| `at` beyond the cut, missing spoken cue, excessive stagger | E0701 rejects the timing or cue even if the primitive is spelled correctly. | Fit the final element into the beat or anchor the motion to an actual spoken word. |
| Unknown opener | A single `hok` mutation also produced E0401 and E0204 after the checker dropped the unknown scene. | Repair the earliest unknown name and run again before adjusting story or duration. |

### After compilation

The read-only video-forge audit at `docs/AUDIT.md` counted 102 MP4s with media errors among 220 encodes across 44 directories. This includes duplicate and working encodes. It covers multiple production pipelines. It is not a Pulse-only failure rate. The portrait Doom cut had one near-black frame, the Night Shift cut eight. The former also had twelve short timeline gaps, the smallest 0.16 s. A dark cut can be intentional.

The companion `docs/TRACE_LESSONS.md` records a 1.1342x tempo in the portrait voice manifest and a TypeMan timeline that still describes the 29.98 s take when v3 lasts about 32.18 s. Never infer which render was reviewed from a directory alone. Compare actual speech onsets and scene boundaries, inspect the video review warnings and match the scored bytes. The compiler cannot determine whether a hook lands or a pause sounds natural.

## Measure the next attempt

```sh
bin/pulse check examples/minimal.pulse
bin/pulse eval report
bin/pulse eval score --video clip.mp4 --scores 4/5/5/4/5 --note "tighter cut on scene 3" --pulse examples/minimal.pulse
bin/pulse eval meta
```

Use the score command only for a real review. The example numbers illustrate the format. Each axis takes an integer from 1 to 5 in the order **Hook / Type&Motion / Voice / Pacing / Visuals**. A successful MP4 build prints this reminder on stderr. A single-line note and `--pulse`, `--commit`, `--voice` and `--backend` are optional. Explicit fields take priority. By default the commit comes from Git HEAD in the source or video directory at scoring time. Supply the actual render commit if it differs.

- **Storage.** Each check, build, render or video eval appends one JSON object to `~/.pulse/evals/traces.jsonl`. A multi-target command is one observation. Report, score and meta invocations are tagged separately and excluded from authoring statistics. Help and library calls are excluded. All three review commands support `--json`.
- **Isolation.** Set `PULSE_EVAL_LOG` to a JSONL file to isolate a run. Explicit reviews go in the sibling `owner_scores.jsonl`. The Blood suite disables logging by default and uses disposable ledgers for history and review scenarios. Set the variable to `off` to disable automatic logging outside tests. Explicit scores can still be saved in the default owner ledger. No upload or paid service is involved.
- **Privacy.** Each trace stores UTC time, command, SHA-256 source and path fingerprints, status, elapsed milliseconds, diagnostic codes and messages, warnings, scene count, vocabulary, failing scene names, backend and attempt index. Rendered MP4 fingerprints include target and reported voice. Messages are capped at 240 characters and can include names or paths. Full source and review notes are excluded. The separate owner ledger stores the submitted note and resolved paths. Keep both logs private.
- **Retries.** A failure keeps the same command and resolved path open across source edits. Build and render share one history. Success closes it. A new path starts at one. Ordering is ledger append order under a file lock. Parallel writers to the same path are one stream. A new task that reuses an unresolved path can look like a retry. CLI usage errors without a path count as standalone failures. The ledger cannot distinguish an agent from a human.
- **Report.** First-try rate divides successful first attempts by all first attempts, including unresolved ones. Mean retries averages `attempt_index - 1` over successful attempts, including zeros. Empty denominators return null. Rules count once per failing invocation. Failing constructs refer to scenes at diagnostic locations. The matrix counts pass/fail co-occurrence once per invocation for each of 37 scene kinds and eight motions. An unparseable deck has no reliable vocabulary.
- **Meta.** Retry counts charge each distinct rule and message on a failed attempt only when another attempt follows. Multiple diagnostics can precede one retry. Each review joins the successful trace for its exact source hash once, regardless of how often that source was checked. A video hash can recover the source, backend and voice from a logged render after a rename. An explicit `--pulse` identifies the revision to score, even for a video reference that is offline. Otherwise unmatched reviews stay unlinked. Compare 5/5 visuals and pacing at or below 3 against the number of linked reviews containing that primitive. Low hook, motion and voice scores suggest separate experiments. Co-occurrence alone cannot isolate the effect of one primitive.

## Reproduce the ergonomics benchmark

Run `python3 evals/agent_ergonomics_bench.py`. Use `--show examples/minimal.pulse` to inspect an abbreviated script. The rewrite is a benchmark for these examples, not a general formatter. It keeps wide lines only when the original used them. It checks manifests, output targets and warning codes, or the full rejected diagnostic codes and messages. The intentional negative example remains negative.

| Measure across six examples | Original | Compact | Reduction |
|---|---:|---:|---:|
| Pulse tokens excluding strings and numbers | 1,612 | 1,119 | 30.58% |
| All Pulse tokens | 2,044 | 1,521 | 25.59% |
| Lines containing code | 368 | 257 | 30.16% |

The lexer counts identifiers and punctuation in the first row. Both token counts omit newlines, EOF, whitespace and comments. They measure Pulse grammar, not a model's tokenizer. Totals are weighted by script size. The already compact minimal deck stays at eight code lines. The educational example drops from 152 to 71.

Each of 40 synthetic mutations must report the expected replacement, underline exactly the bad spelling and recover the clean manifest when that span alone is replaced. All 40 recovered. This is deterministic repair coverage, not an observed agent success rate.

## Explaining a model to a new viewer

Assume no prior context and one quick watch: focus on 2-3 ideas spoken like
you're talking to a friend, and save punchy lines for a few big moments.

Keep the technical name and show what it means in the same beat or the next one.
For example, “Quantization stores each number in fewer bits.” Follow that
with a concrete consequence, such as “That lets the model fit on a phone.”
The advisory W_JARGON check recognizes a small vocabulary and nearby wording.
It can miss paraphrases. Review the script aloud in context.

Use the owner's exact words when they give feedback without scores.
`beat eval score --video clip.mp4 --beat clip.pulse --note "…"` saves a
qualitative entry. `beat eval meta` shows it separately from numeric reviews.
The five scores remain optional as a group. Never infer missing ratings.

For shorthand comparisons, the benchmark measures the deck body. Capture
scripts are preserved verbatim. Timed GPU scenes use a separate grammar and
are checked and reported under `gpu_decks`.
