#!/bin/sh
set -eu
cd "$(dirname "$0")"
sdk=${BLOODSHOT_SDK:-"$HOME/.local/lib/bloodshot-0.1.1-dev.c069a6e/sdk"}
[ -x "$sdk/scripts/bloodshot" ] || { echo 'Set BLOODSHOT_SDK to a configured Bloodshot SDK' >&2; exit 1; }
mkdir -p .build/cache
export BLOOD_CACHE_DIR="$PWD/.build/cache"
tmp=$(mktemp -d "$PWD/.build/sdk.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
git init -q "$tmp"
for item in src pkg scripts tools workspace.blood; do cp -R "$sdk/$item" "$tmp/"; done
ln -s "$(cd "$sdk" && pwd)/.toolchain" "$tmp/.toolchain"
mkdir -p "$tmp/src/examples/studies"
cp -R src "$tmp/src/examples/studies/beat3"
(cd "$tmp" && scripts/bloodshot build beat3)
mv -f "$tmp/target/beat3" ./beat3
