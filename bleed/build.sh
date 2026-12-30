#!/bin/sh
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd -P)"
BLOOD="${BLOOD_BIN:-$(command -v blood || true)}"
[ -n "$BLOOD" ] || { echo "blood compiler not found on PATH (set BLOOD_BIN)" >&2; exit 1; }
cd "$ROOT/bleed"
exec "$BLOOD" build --out "$ROOT/bleed/bleed-blood"
