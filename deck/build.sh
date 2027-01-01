#!/bin/sh
# Builds deck/pulsedeck with the pinned Blood toolchain. BLOOD_BIN overrides the compiler.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
root=$(dirname "$here")
if [ -z "${BLOOD_BIN:-}" ]; then
    lock="$here/../pulse/stack.lock.json"
    stack=$(jq -er '.bloodshot.revision[:7] + "-" + .bleed.revision[:7]' "$lock")
    sdk=${BLOODSHOT_SDK:-"$(dirname "$lock")/.build/stack/$stack/sdk"}
    compiler=$(jq -er '.bloodshot.blood + "-" + .bloodshot.bloodRevision[:9]' "$lock")
    BLOOD_BIN="$sdk/.toolchain/blood-$compiler/bin/blood"
fi
[ -x "$BLOOD_BIN" ] || { echo "Missing $BLOOD_BIN. Install the pinned SDK toolchain or set BLOOD_BIN." >&2; exit 2; }
work="$root/.scratch/deck/build"
mkdir -p "$work"
rm -rf "$work/deck"
mkdir "$work/deck"
cp -R "$here/package.blood" "$here/src" "$work/deck/"
(cd "$work/deck" && "$BLOOD_BIN" build deck.main -o "$work/pulsedeck") >&2
mv -f "$work/pulsedeck" "$here/pulsedeck"
