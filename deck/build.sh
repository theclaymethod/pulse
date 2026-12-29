#!/bin/sh
# Builds deck/pulsedeck with the pinned Blood toolchain. BLOOD_BIN overrides the compiler.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
root=$(dirname "$here")
if [ -z "${BLOOD_BIN:-}" ]; then
    for candidate in "$root"/pulse/.build/stack/*/sdk/.toolchain/blood-0.0.23-*/bin/blood; do
        [ -x "$candidate" ] && BLOOD_BIN=$candidate
    done
fi
[ -x "${BLOOD_BIN:-}" ] || { echo 'Set BLOOD_BIN to Blood 0.0.23' >&2; exit 2; }
work="$root/.scratch/deck/build"
mkdir -p "$work"
rm -rf "$work/deck"
mkdir "$work/deck"
cp -R "$here/package.blood" "$here/src" "$work/deck/"
(cd "$work/deck" && "$BLOOD_BIN" build deck.main -o "$work/pulsedeck") >&2
mv -f "$work/pulsedeck" "$here/pulsedeck"
