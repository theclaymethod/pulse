#!/bin/sh
# Compiles pulse/art/graphics with the pinned Blood toolchain. BLOOD overrides it.
set -eu
cd "$(dirname "$0")"
for blood in "${BLOOD:-}" ../.build/stack/*/sdk/.toolchain/*/bin/blood; do
  [ -x "$blood" ] && exec "$blood" build art.main -o graphics
done
echo 'No pinned Blood toolchain. Set BLOOD to its blood binary.' >&2
exit 1
