#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ -z "${BLOODSHOT_SDK:-}" ] && [ -f stack.py ]; then
  BLOODSHOT_SDK=$(python3 stack.py --sdk)
fi
sdk=${BLOODSHOT_SDK:-"$HOME/.local/lib/bloodshot-0.1.1-dev.c069a6e/sdk"}
[ -x "$sdk/scripts/bloodshot" ] || { echo 'Set BLOODSHOT_SDK to a configured Bloodshot SDK' >&2; exit 1; }
mkdir -p .build
export BLOOD_CACHE_DIR="${BEAT_BUILD_CACHE:-$PWD/.build/cache}"
mkdir -p "$BLOOD_CACHE_DIR"
tmp=$(mktemp -d "$PWD/.build/sdk.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
git init -q "$tmp"
for item in src pkg scripts tools workspace.blood; do cp -R "$sdk/$item" "$tmp/"; done
ln -s "$(cd "$sdk" && pwd)/.toolchain" "$tmp/.toolchain"
mkdir -p "$tmp/src/examples/studies"
source_dir=src
output=film
if [ "${1:-}" = --link ]; then
  source_dir="$2/src"
  output="$2/program"
elif [ -f src/syntax.blood ]; then
  output=.build/beat3c
  # Use the project's own checker, even if the SDK has an older study installed.
  rm -rf "$tmp/src/examples/studies/beat"
  mkdir -p "$tmp/src/examples/studies/beat"
  cp -R beat/src "$tmp/src/examples/studies/beat/"
fi
cp -R "$source_dir" "$tmp/src/examples/studies/beat3"
(cd "$tmp" && scripts/bloodshot build beat3)
mv -f "$tmp/target/beat3" "$output"
if [ "$output" = .build/beat3c ]; then
  install -m 755 linker.py "$tmp/beat3"
  mv -f "$tmp/beat3" ./beat3
fi
