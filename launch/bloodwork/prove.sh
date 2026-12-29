#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
mkdir -p .scratch
d=$(mktemp -d "$PWD/.scratch/door.XXXXXXXX")
echo "$d"
tests/run record launch/bloodwork/door.actions >"$d/recording.blood"
tests/run replay "$d/recording.blood"
ln -s "$PWD/examples/evidence" "$d/evidence"
sed 's/DO NOT ENTER/DO ENTER/' examples/door.pulse >"$d/door.pulse"
bin/pulse build "$d/door.pulse" --target essay -o "$d/door.html"
grep -q 'DO ENTER' "$d/door.html"
if tests/run replay "$d/recording.blood" "$d" >"$d/failure" 2>&1; then exit 1; fi
grep -F 'step 2: expected door.html to contain' "$d/failure"
cp examples/door.pulse "$d/door.pulse"
tests/run replay "$d/recording.blood" "$d"
