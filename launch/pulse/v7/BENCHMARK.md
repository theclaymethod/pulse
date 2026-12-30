# Controlled Head-to-Head Benchmark: Pulse vs. HTML/Chrome

- **Date:** 2026-12-29, token counts added 2026-12-30
- **Model:** `claude-sonnet-5-6` (`medium`), fresh isolated worktrees, identical prompt (15–20 s vertical 1080×1440 @ 30 fps narrated explainer of the real `atan2(0,0)` NaN pixel fix in `pulse_deck/webgpu.wgsl`).
- **Verification:** Both outputs passed `bin/pulse verify --width 1080 --height 1440 --audio`.

| Metric | Pulse (`bin/pulse update`) | HTML + Chrome (`playwright-core` + `ffmpeg`) | Delta |
|---|---:|---:|---|
| **Authored source, tokens** (`tiktoken` `o200k_base`) | **278** | 2,470 | **8.9× fewer** |
| **Authored source, lines** | **30 lines** (`1,174 B`) | 158 lines (`7,572 B`: `template.html` + `render.mjs`) | **6.4× less code** |
| **Agent output tokens, whole session** | **8,625** *(includes cold Blood build in empty worktree)* | 9,623 | **10% fewer even with cold build** |
| **Authoring / render retries** | **0** (passed `--check` & rendered first try) | **5** (1 failed render + 4 Edge TTS retries) | **Zero retries** |
| **Video render time (excl. Edge TTS)** | **2.5 s** (`5.73 s` wall cached; `1.32 s` silent) | ~21 s | **8.4× faster** |
| **Peak RSS (`/usr/bin/time -l`)** | **96.6 MB** (`59.9 MB` silent) | 554.7 MB (~1,380 MB Chrome process tree) | **5.7×–14× less RAM** |
| **Output length** | 19.5 s (585 frames) | 18.87 s (566 frames) | Matched |

## Source tokens

What each agent had to write, counted with `tiktoken` `o200k_base`. The files are in [evidence](evidence).

| File | Arm | Lines | Bytes | Tokens |
|---|---|---:|---:|---:|
| [fix.update](evidence/fix.update) | Pulse, the whole source | 30 | 1,174 | **278** |
| [html-arm.txt](evidence/html-arm.txt) | HTML + Chrome, both files below | 158 | 7,572 | **2,470** |
| [template.html](evidence/template.html) | the page | 90 | 3,976 | 1,338 |
| [render.mjs](evidence/render.mjs) | the Playwright, Edge TTS and ffmpeg harness | 68 | 3,596 | 1,132 |

2,470 / 278 is 8.88. Against the page alone, with a renderer already installed, the gap is 1,338 / 278, or 4.8×. The trailer shows the first figure because the agent in that arm wrote both files.

The counts were first made in the HQ report `token-bench/REPORT.md` and were recounted on the copies in this folder on 2026-12-30, with the same result. To count again, outside the repository:

```sh
uv run --no-project --with tiktoken python3 -c '
import sys, tiktoken
enc = tiktoken.get_encoding("o200k_base")
for p in sys.argv[1:]: print(p, len(enc.encode(open(p).read())))
' launch/pulse/v7/evidence/fix.update launch/pulse/v7/evidence/html-arm.txt
```

## 182 fps

This figure is not from the controlled run above. It is the average over three real explainers of about 48 s each, rendered at 1080×1440 and 30 fps with `bin/pulse` already built and a silent audio track, and measured in the same HQ report:

| Explainer | Frames | Video render | Frames a second |
|---|---:|---:|---:|
| `mergecraft` | 1,447 | 8.33 s | 173.6 |
| `ai-sound-the-same` | 1,408 | 8.01 s | 175.7 |
| `software-factory` | 1,504 | 7.60 s | 197.8 |
| All three | 4,359 | 23.94 s | **182** |

The trailer says "182 fps across three 48 s explainers" for that reason. These three renders were not repeated for v7.

## Notes on honesty & methodology
- Both arms ran in fresh worktrees where `bin/pulse` binaries were not pre-built; Arm A spent ~6 turns compiling `cli`, `update`, and `delivery` from scratch (15 turns total, `62,266` new tokens vs Arm B's 11 turns, `61,359` new tokens). With `pulse` pre-installed, Arm A's turn/token count drops dramatically further while Arm B still installs/drives headless Chrome and writes 158 lines of HTML/JS.
- Both arms experienced ~5.5–6.5 min Edge TTS network stalls on cold narration; render times above isolate video rendering (and cached wall time for Pulse).
- Peak RSS is reported from macOS `/usr/bin/time -l` (largest single process) for apples-to-apples comparison; Chrome's full process tree peaked at ~1,380 MB.
- The HTML arm is plain HTML, CSS and SVG driven by Playwright in headless Chrome. It is not Hyperframes, so the trailer labels it "HTML + Chrome".
