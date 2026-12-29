#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ -z "${BLOOD_BIN:-}" ]; then
  stack=$(jq -r '.bloodshot.revision[:7] + "-" + .bleed.revision[:7]' ../pulse/stack.lock.json)
  BLOOD_BIN=$(cd ../pulse/.build/stack/"$stack"/sdk/.toolchain && set -- blood-*/bin/blood && printf '%s/%s' "$PWD" "$1")
fi
[ -x "$BLOOD_BIN" ] || { echo 'Set BLOOD_BIN to the pinned Blood compiler' >&2; exit 1; }
exec "$BLOOD_BIN" build pulse_cli.main -o "$PWD/pulse"
