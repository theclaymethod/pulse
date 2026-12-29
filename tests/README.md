# Test a CLI with Blood

Run from the Pulse checkout. The [e2e package](e2e/src/suite.blood) needs only Blood 0.0.23. Set `BLOOD_BIN` to the absolute compiler path to try it without Pulse or a Bloodshot installation.

```sh
tests/run smoke
tests/run fail   # deliberately exits 1
```

The first scenario compiles and runs a [greeter](greeter/src/main.blood) with a space in its argument. The second tries to compile a mistyped program, verifies the diagnostic and absence of an executable, repairs it, then checks the program's usage error. In failure mode the first scenario greets Bob while expecting Ada Lovelace. The second still runs.

## Run Pulse end to end

On a Mac with Metal, configure the [Bloodshot SDK](../pulse/README.md) with its pinned Blood toolchain. Install Chrome, FFmpeg (including ffprobe), jq, Poppler (pdftotext) and uv. Set `BLOODSHOT_SDK` to the absolute SDK directory if outside the default installation. The build and linker need the SDK even when `BLOOD_BIN` is set.

```sh
uv sync --all-extras
tests/run          # independent smoke and all Pulse journeys
tests/run pulse    # Pulse journeys only
```

The runner rebuilds Pulse, uses `.venv/bin/python` unless `PULSE_PYTHON` is set, and disables the owner ledger. Every invocation prints a fresh `.scratch/e2e.*` directory. Scenario directories contain the actual projects, reports, movies and generated tests. Remove a run directory when finished inspecting it. Inputs under examples and pulse/films are read-only references. Run one compiler rebuild per checkout at a time.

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

## Retained integrations and coverage changes

```sh
uv pip install pytest
.venv/bin/playwright install chromium
mkdir -p .scratch/pytest
TMPDIR="$PWD/.scratch/pytest" .venv/bin/python -m pytest -q -ra
```

Use `-ra` to see every dependency skip. Some integrations require fast-explainer, local speech assets and video-eval. The install check builds this checkout in a disposable virtual environment with uv.

The inventory at `ba07e85` contained 487 Python test functions across 24 modules. 179 remain across 18 modules, including parameterized cases. These exercise connected components such as the compiler and output handlers, real browser capture and seeking, GPU readback, FFmpeg, file-backed ledgers, and CLI workflows with doubles at service boundaries. The six fully retired modules covered parsing, budgets, narrative, provenance, timing and motion.

The Blood scenarios sample those contracts through public results. This changes coverage. They do not enumerate every parser span, unit conversion, chart bound, legacy timing estimate, voice alias, ASR normalization, geometry identity, easing formula or internal renderer table. The retired timing corpus is no longer a test dependency. Historical counts in example evidence describe past runs.
