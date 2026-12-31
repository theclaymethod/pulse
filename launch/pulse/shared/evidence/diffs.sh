#!/bin/sh
# Writes the hook's three columns of real patch text and the line count behind "10,000 lines", from this repository's history.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
cd "$(git -C "$here" rev-parse --show-toplevel)"
n=1
for c in 652acdb:update/src/draw.blood abd3946:update/src/draw.blood 652acdb:update/src/story.blood; do
    git show --format= "${c%%:*}" -- "${c#*:}" | grep -v -e '^+++' -e '^---' -e '^index' -e '^diff' | tr '\t' ' ' |
        cut -c1-92 | grep -v '^.\{0,3\}$' | sed -n '1,180p' > "$here/diff-$n.txt"
    n=$((n + 1))
done
git log --since=2026-12-28T00:00 --until=2026-12-30T00:00 --numstat --format= -- '*.blood' '*.wgsl' '*.sh' '*.swift' '*.pulse' '*.update' |
    awk '$1!="-"{a+=$1}END{print a " code lines added, 2026-12-28 to 2026-12-29"}' > "$here/diffs.log"
