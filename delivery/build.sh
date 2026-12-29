#!/bin/sh
set -eu
cd "$(dirname "$0")"
for compiler in "${BLOOD_BIN:-}" ../pulse/.build/stack/*/sdk/.toolchain/*/bin/blood; do
    [ -x "$compiler" ] && exec "$compiler" build delivery.main -o "$PWD/program"
done
echo 'Set BLOOD_BIN to the pinned Blood compiler' >&2
exit 1
