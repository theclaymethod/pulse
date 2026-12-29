#!/bin/sh
set -eu
CDPATH= cd "$(dirname "$0")"
if [ -z "${BLOOD_BIN:-}" ]; then
  lock=../pulse/stack.lock.json
  if [ -z "${BLOODSHOT_SDK:-}" ]; then
    stack=$(jq -er '.bloodshot.revision[:7] + "-" + .bleed.revision[:7]' "$lock")
    BLOODSHOT_SDK="$PWD/../pulse/.build/stack/$stack/sdk"
  fi
  version=$(jq -er '.bloodshot.blood + "-" + .bloodshot.bloodRevision[:9]' "$lock")
  BLOOD_BIN="$BLOODSHOT_SDK/.toolchain/blood-$version/bin/blood"
fi
[ -f "$BLOOD_BIN" ] && [ -x "$BLOOD_BIN" ] || { echo "No executable at $BLOOD_BIN. Set BLOOD_BIN to the pinned Blood compiler." >&2; exit 1; }
exec "$BLOOD_BIN" build pulse_cli.main -o "$PWD/pulse"
