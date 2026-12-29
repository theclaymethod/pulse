# Bloodwork

Bloodwork is the end-to-end testing library written in Blood. It records a working CLI session as executable Blood code and replays the assertions after a change. Pulse uses it to test the compiler and rendered outputs.

Run from the Pulse checkout. The [e2e package](e2e/src/suite.blood) needs only Blood 0.0.23. Set `BLOOD_BIN` to the absolute compiler path to try it without Pulse or a Bloodshot installation.

```sh
tests/run smoke
tests/run fail   # deliberately exits 1
```

The first scenario compiles and runs a [greeter](greeter/src/main.blood) with a space in its argument. The second tries to compile a mistyped program, verifies the diagnostic and absence of an executable, repairs it, then checks the program's usage error. In failure mode the first scenario greets Bob while expecting Ada Lovelace. The second still runs.

## Run Pulse end to end

On a Mac with Metal, configure the [Bloodshot SDK](../pulse/README.md) with its pinned Blood toolchain. Install Chrome, FFmpeg (including ffprobe), jq and Poppler (pdftotext). Set `BLOODSHOT_SDK` to the absolute SDK directory to override the pinned checkout under `pulse/.build/stack` or its fallback `$HOME/dev/bloodshot`. The build and linker need the SDK even when `BLOOD_BIN` is set.

```sh
tests/run          # independent smoke and all Pulse journeys
tests/run pulse    # Pulse journeys only
```

The tests run in Blood. The runner selects the Blood version and revision from [the lockfile](../pulse/stack.lock.json) unless you set `BLOOD_BIN`. It passes the same compiler to the build, native linker and replay subprocesses. The runner rebuilds Pulse and disables the owner ledger. Every invocation prints a fresh `.scratch/e2e.*` directory. Scenario directories contain the actual projects, reports, movies and generated tests. Remove a run directory when finished inspecting it. Inputs under examples and pulse/films are read-only references. Run one compiler rebuild per checkout at a time.

The [film scenarios](journeys/src/films.blood) link native painters, sample the exact boundaries of an insert, render the answer using checked-in takes and measure decoded video and sound. The [deck scenarios](journeys/src/decks.blood) check edits, evidence, timing, diagnostics, HTML, PDF and timed export. The [GPU scenarios](journeys/src/gpu.blood) decode both sides of a cut and verify invalid scenes leave no shader. The suite requires working backends. It makes no synthesis or paid API calls.

## Turn a working session into code

```sh
mkdir -p .scratch
tests/run record tests/capture/essay.actions > .scratch/essay.blood
cat .scratch/essay.blood
tests/run replay .scratch/essay.blood
```

For a live session, run `tests/run record > .scratch/my-flow.blood`. Enter one line at a time, then `done` or EOF. Each command runs immediately. Each expectation checks the last action without repeating it. The terminal shows the result and each passing Blood line. Only a successful session emits a complete program on stdout. A failed check exits 1. Invalid input exits 2.

```text
check minimal.pulse
expect out beats=4
build minimal.pulse --target essay -o guide.html
expect file guide.manifest.json
expect text guide.html This capture is real compiler output.
reject bad_claim.pulse
expect err E0301
done
```

The [Pulse adapter](capture/src/main.blood) accepts check, trace, reject (check expecting exit 1), and build with an essay or sheet target. Use simple filenames from examples. Use only public inputs and assertion text. The adapter restricts options and rejects common credential markers. It cannot recognize every sensitive literal. Generated code contains the approved arguments and explicit checks. Child output goes to the terminal. Review code before replay because it runs with local process and file access.

To try a regression, change a sentence in an isolated copy. Both builds succeed. The second step fails when the generated test reads the new essay.

```sh
changed=$(mktemp -d "$PWD/.scratch/changed.XXXXXXXX")
cp -R examples/evidence examples/bad_claim.pulse "$changed/"
sed 's/This capture is real compiler output./This capture shows another result./' examples/minimal.pulse > "$changed/minimal.pulse"
tests/run replay .scratch/essay.blood "$changed"  # deliberately exits 1
```

[The round trip](journeys/src/recording.blood) runs in the default suite. It also tries a false assertion and a credential flag and requires empty generated output.

## Use the library in another Blood workspace

Copy the e2e directory into the workspace, list it in workspace.blood and add `Dep { name: "e2e" }` to the calling package. See [smoke](smoke/src/main.blood) for a complete caller. Supply a writable root and absolute program paths or command names on PATH. Each test runs in its own directory with the parent environment. This isolates files, without sandboxing processes.

```blood
let suite = e2e.Suite { root: work.clone() }
let flow = suite.test("missing argument shows usage")?
flow.step(app, [], 2, [.Err("usage: greeter NAME")])?
suite.record(flow)?
suite.finish()?
```

Use `write` for text fixtures. Steps compare the exit code and support Out, Exact, Err, NoErr, File, Absent and Text checks. Save writes stdout for a subsequent tool such as jq. After the first mismatch, dependent steps stop. Empty or incomplete suites fail. The three-minute budget applies to each process. [Recorder](e2e/src/record.blood) takes a program and fixture directory. Its act, verify and test_lines methods keep successful actions and assertions in order. Prefix a fixture argument with @ to relocate it on replay.

The design draws on [e2e 0.26.1](https://www.npmjs.com/package/e2e/v/0.26.1), in particular its test registry, plain-value matchers and [MCP test_lines](https://github.com/e2e-inc/e2e/blob/main/packages/e2e/docs/reference/mcp.mdx#test_lines). Blood owns execution, matching, recording and failure aggregation. The shell locates the toolchain, creates workspaces and launches binaries. The scope is local CLI sessions. It excludes browser locators, phone drivers and agent inference.

## What the journeys verify

- [Browser capture and 3D](journeys/src/browser.blood) opens a local notebook in Chromium, clicks through to reveal the input, types, scrolls, and records high-resolution footage. The journey checks the exported essay, renders the walkthrough, then damages a screenshot and expects a diagnostic. A second project renders a particle scene with motion blur. Both contact sheets must decode. Both videos must decode at 1080×1440 and 60 fps with zero WebGL contexts.
- [Delivery](journeys/src/delivery.blood) samples decoded pixels from square and reel videos before and after a signal changes. It also exercises preview repair, dry-run publishing, route styling, portable projects, the shader atlas and a full WebGPU sequence.
- [History](journeys/src/history.blood) verifies retry metrics and privacy after a repair, races four processes against an isolated ledger and links a review to the rendered forecast. No owner data is needed.

The input decks under [journeys/inputs](journeys/inputs) are ordinary author files. The runner uses local CLI tools for JSON, media, PDF and file inspection. There are no optional test backends or conditional skips. Missing dependencies fail a run.

## Migration inventory

The full run still exercises features the Blood backends reject, including fframes export, route maps, CSV tables in deck sources, extended templates and some narrated 3D scenes. Those failures remain visible and make the run exit 1. The independent smoke suite exercises Bloodwork itself.

This suite checks complete public workflows. It does not reproduce every old parameter combination, private seek and layout probe, service double, installed-wheel check, watch daemon event, dialogue mixing and ASR case, model-dependent narration, live upload or external video-eval score. It checks the native film's existing audio and runs the other video projects silently. The ledger checks exercise the public reporting commands with disposable data.
