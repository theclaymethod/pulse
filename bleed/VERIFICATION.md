# Native verification

## Responsive layout and diff

The Phase 2 release on 2026-12-29 used the same Apple M1 Max and Blood
0.0.23 pin described below. Check and lint passed with zero findings.
The 865,656-byte binary linked only /usr/lib/libSystem.B.dylib.

All 11 archives below passed with the original dimensions and with
1080 × 1440, 1080 × 1920 and 1920 × 1080. The 17 frame occurrences produced
68 painter/pin pairs. Every pair matched across two output directories,
and Pulse accepted every module with the correct aspect ratio. The original
size also matched the pre-upgrade binary for all painters, pins, inspections
and token exports. Repeated inspections, self-diffs and emissions returned
byte-identical JSON. Self-diffs had empty change arrays. The host check
compared each scaled node, font, stroke, radius and path point with the
centered uniform fit calculated from the original inspection.

Four regenerated painters passed native compilation of the 638-frame
parallel film at each target size. Frame 519 rendered twice per size with
byte-identical PNGs. These are still checks, not full movie renders.

| Frame size | Frame 519 PNG SHA-256 |
|---|---|
| 1080 × 1440 | `b9693deb8b32de45300dc45f1a0c245e11dd033e471b0a6299bab2d587a3fd5c` |
| 1080 × 1920 | `54277d2248a47b78abfd61e5e3fa1fe00dc60110dd676444b9eb62c854fa5ae9` |
| 1920 × 1080 | `aaf2aafee6880ccbe5e9d327ad716a228fddce273988fd6775708ecec052a6f6` |

Both mode exports matched all 13 source values. The Paper to Signal diff
returned exactly the 11 changed tokens. Ink on page measured 15.87:1 and
16.32:1. Comparing original.bleed to work.bleed found one token change
(`Production.work`) and three changed nodes, including two radius changes.
In-memory archive edits checked text and position changes, token addition
and removal, and low-contrast warnings at 1:1, 2.32:1 (large text) and
3.98:1 (normal text with 50% opacity). The layout checks used in-memory
edits for nested rows and columns, asymmetric padding, token spacing,
alignment, hug and fill sizing, absolute positioning, stretch and scale
constraints. Invalid size syntax, grid and wrap were rejected.

Each row uses five warmups and 100 fresh processes with PATH disabled
and stdout discarded. Emission writes a fresh pair each time.

| Operation | Median | 95th percentile |
|---|---:|---:|
| Paper tokens | 3.805 ms | 4.306 ms |
| Signal tokens | 3.597 ms | 4.000 ms |
| Inspect work.bleed | 4.516 ms | 8.701 ms |
| Inspect work.bleed at 1080 × 1920 | 4.323 ms | 7.511 ms |
| Emit Work at 1080 × 1440 | 4.578 ms | 6.220 ms |
| Diff Paper and Signal | 3.692 ms | 4.063 ms |
| Diff original and work at 1920 × 1080 | 4.555 ms | 4.985 ms |

## Original release

The 2026-12-29 run used an Apple M1 Max on macOS arm64 and Blood 0.0.23 (SDK pin `f3fc22cb0`). Its banner was `blood 0.0.23 (#d1b78d0b, store vintage #ce5d0f30)`.

`blood check` passed. `blood lint` reported zero findings. The release Mach-O executable was 816,008 bytes. `otool -L` listed only `/usr/lib/libSystem.B.dylib`. CLI checks ran with `PATH=/nonexistent`. No Bleed executable, unzip command, browser, Python or Node is needed to build or run the compiler. An independent host-side harness compared outputs, supplied malformed ZIP inputs through stdin, and measured process wall time.

## Real inputs

The run covered eight Pulse archives and three local copies. Two separate output directories produced identical painter and pin bytes for all 17 frame occurrences. Repeated inspection, token export and in-place regeneration returned identical JSON. Pulse accepted all 17 modules with `pulse parts`.

| Pulse archive or local copy | Frames | Resolved nodes |
|---|---:|---:|
| update/themes/update.bleed | 0 | 0 |
| pulse/films/parallel/original.bleed | 3 | 39 |
| pulse/films/parallel/work.bleed | 3 | 39 |
| pulse/films/odd/squares.bleed | 1 | 17 |
| pulse/prototypes/reflow/blood.bleed | 1 | 20 |
| pulse/prototypes/reflow/layout.bleed | 2 | 10 |
| pulse/prototypes/reflow/welch.bleed | 1 | 20 |
| pulse/prototypes/reflow/xkcd.bleed | 1 | 24 |
| Local copy of layout.bleed | 1 | 6 |
| Local copy of original.bleed | 3 | 39 |
| Local copy of squares.bleed | 1 | 17 |

Paper and Signal each matched all 13 values in the original mode tables. The default matched Paper. Each of the three parallel documents reported one advisory Closing overlap between `n_1:46` and `n_1:47`. Their boxes intersect by one design unit. The remaining archives had no warnings.

The generated `live`, `prior` and `dots` modules and pins exactly matched the checked-in files. The Opening and Closing modules each retained one occurrence of “Beat” from the source instead of the checked-in “Pulse”. The local layout copy matched its older painter apart from the generator label and namespace.

An isolated copy of Pulse with `BLEED_CLI=/nonexistent` compiled and linked all four regenerated parallel painters. `pulse check work.pulse --native` passed for 638 frames. `pulse render work.pulse --stills DIR --at f519` rendered the 1080 × 1440 frame twice with the same PNG SHA-256, `4cc23519cd7d5b26593929d888a5b24c7c0b31e87f068f35153e2f0abb0a11c5`. This was a still check. Other frames were not rendered.

## Failure checks

Both inspection and emission rejected all 12 in-memory scene mutations with exit 1 and matching diagnostics. No output pair was created. Cases covered a custom preset, raw WGSL, missing kind, image node, missing vector points, missing parent, unbound variable, negative width, missing master, invalid hex, rotation and duplicate ID.

Additional rejections covered truncated ZIP, corrupt CRC, alias cycles, unknown mode, unknown frame and emission from a theme-only archive. A modified painter, changed pin, missing pin and missing painter each stopped regeneration and preserved the existing bytes. A 1:1 text/background pair triggered a contrast warning. Reversed JSONL order with one instance's children omitted still expanded the second row at the correct position. Composite typography and pixel spacing references resolved to the bound value.

## Timing

Each measurement launches a fresh release process with stdout discarded. Times include process startup. Five warmups precede 100 measured runs per command. Each emission writes a new painter and pin. Output removal is outside the timer.

| Operation | Median | 95th percentile |
|---|---:|---:|
| Signal tokens | 3.622 ms | 4.165 ms |
| Inspect work.bleed, all three frames | 4.247 ms | 4.906 ms |
| Emit Work frame and pin | 4.549 ms | 5.353 ms |
