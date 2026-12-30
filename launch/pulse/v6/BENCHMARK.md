# Controlled Head-to-Head Benchmark: Pulse vs. HTML/Chrome

- **Date:** 2026-12-29
- **Model:** `claude-sonnet-5-6` (`medium`), fresh isolated worktrees, identical prompt (15–20 s vertical 1080×1440 @ 30 fps narrated explainer of the real `atan2(0,0)` NaN pixel fix in `pulse_deck/webgpu.wgsl`).
- **Verification:** Both outputs passed `bin/pulse verify --width 1080 --height 1440 --audio`.

| Metric | Pulse (`bin/pulse update`) | HTML + Chrome (`playwright-core` + `ffmpeg`) | Delta |
|---|---:|---:|---|
| **Authored source** | **30 lines** (`1,174 B`) | 158 lines (`7,572 B`: `template.html` + `render.mjs`) | **6.4× less code** |
| **Agent output tokens** | **8,625** *(includes cold Blood build in empty worktree)* | 9,623 | **10% fewer even with cold build** |
| **Authoring / render retries** | **0** (passed `--check` & rendered first try) | **5** (1 failed render + 4 Edge TTS retries) | **Zero retries** |
| **Video render time (excl. Edge TTS)** | **2.5 s** (`5.73 s` wall cached; `1.32 s` silent) | ~21 s | **8.4× faster** |
| **Peak RSS (`/usr/bin/time -l`)** | **96.6 MB** (`59.9 MB` silent) | 554.7 MB (~1,380 MB Chrome process tree) | **5.7×–14× less RAM** |
| **Output length** | 19.5 s (585 frames) | 18.87 s (566 frames) | Matched |

## Notes on honesty & methodology
- Both arms ran in fresh worktrees where `bin/pulse` binaries were not pre-built; Arm A spent ~6 turns compiling `cli`, `update`, and `delivery` from scratch (15 turns total, `62,266` new tokens vs Arm B's 11 turns, `61,359` new tokens). With `pulse` pre-installed, Arm A's turn/token count drops dramatically further while Arm B still installs/drives headless Chrome and writes 158 lines of HTML/JS.
- Both arms experienced ~5.5–6.5 min Edge TTS network stalls on cold narration; render times above isolate video rendering (and cached wall time for Pulse).
- Peak RSS is reported from macOS `/usr/bin/time -l` (largest single process) for apples-to-apples comparison; Chrome's full process tree peaked at ~1,380 MB.
