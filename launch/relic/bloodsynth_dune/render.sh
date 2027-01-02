#!/usr/bin/env bash
# Reproducible Bloodsynth Dune Chant score build & render recipe (68.000 s @ 48 kHz stereo).
# Synthesizes 15 tracks across 3 Bloodsynth sub-scores natively via `bloodsynth score bounce`,
# then combines & masters natively in Blood 0.0.30 (zero FFmpeg).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
DIR="$(cd "$(dirname "$0")" && pwd)"
WORK="$ROOT/.scratch/relic/v13/bloodsynth_stems"
OUT="${1:-$ROOT/out/relic/Relic-Trailer-score-bloodsynth.wav}"

BLOODSYNTH="${BLOODSYNTH:-$(command -v bloodsynth || echo /Users/clayton/dev/bloodsynth/target/bloodsynth)}"
BLOOD="${BLOOD:-$(command -v blood || echo /Users/clayton/dev/bloodshot/.toolchain/blood-0.0.30-c28f09053/bin/blood)}"

mkdir -p "$WORK" "$(dirname "$OUT")"

echo "=== 1. Generating Bloodsynth score JSONs ==="
node "$DIR/generate.mjs" "$WORK"

echo "=== 2. Checking & bouncing 3 Bloodsynth sub-scores (15 tracks total) ==="
for stem in 01_atmosphere_choir 02_brass_strings 03_percussion_fx; do
  "$BLOODSYNTH" score check "$WORK/${stem}.json"
  rm -f "$WORK/${stem}.wav"
  "$BLOODSYNTH" score bounce "$WORK/${stem}.json" "$WORK/${stem}.wav"
done

echo "=== 3. Compiling & running native Blood 0.0.30 mastering combiner ==="
(cd "$DIR/mix_master" && "$BLOOD" build mix_master.main --release -o "$WORK/mix_master")
"$WORK/mix_master" \
  "$WORK/01_atmosphere_choir.wav" \
  "$WORK/02_brass_strings.wav" \
  "$WORK/03_percussion_fx.wav" \
  "$OUT"

echo "=== Done: $OUT ==="
ls -lh "$OUT"
