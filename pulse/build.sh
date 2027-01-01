#!/bin/sh
# Bootstrap: compile the film compiler and its host, or (with --link DIR) one player.
set -eu
cd "$(dirname "$0")"
sdk=${BLOODSHOT_SDK:-}
if [ -z "$sdk" ] && [ -f stack.lock.json ]; then
  # A pinned checkout lives at .build/stack/<bloodshot>-<bleed>.
  set -- "$@" $(sed -n 's/^ *"revision": *"\([0-9a-f]\{7\}\).*/\1/p' stack.lock.json)
  if [ "$#" -ge 3 ]; then
    eval "bleed=\${$#}; shot=\${$(($# - 2))}"
    if [ -d ".build/stack/$shot-$bleed/sdk" ]; then sdk="$PWD/.build/stack/$shot-$bleed/sdk"; fi
  fi
fi
sdk=${sdk:-"$HOME/.local/lib/bloodshot-0.1.1-dev.c069a6e/sdk"}
[ -x "$sdk/scripts/bloodshot" ] || { echo 'Set BLOODSHOT_SDK to a configured Bloodshot SDK' >&2; exit 1; }
mkdir -p .build
export BLOOD_CACHE_DIR="${PULSE_BUILD_CACHE:-$PWD/.build/cache}"
mkdir -p "$BLOOD_CACHE_DIR"
tmp=$(mktemp -d "$PWD/.build/sdk.XXXXXX")
cleanup() { rm -rf "$tmp"; }
trap cleanup EXIT
trap 'cleanup; trap - EXIT INT; kill -INT $$' INT
trap 'cleanup; trap - EXIT TERM; kill -TERM $$' TERM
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
  output=.build/pulsec
  # Use the project's own checker, even if the SDK has an older study installed.
  rm -rf "$tmp/src/examples/studies/pulsecheck"
  mkdir -p "$tmp/src/examples/studies/pulsecheck"
  cp -R inspector/src "$tmp/src/examples/studies/pulsecheck/"
fi
cp -R "$source_dir" "$tmp/src/examples/studies/pulse"
(cd "$tmp" && scripts/bloodshot build pulse)
mv -f "$tmp/target/pulse" "$output"
if [ "$output" = .build/pulsec ]; then
  blood=${BLOOD_BIN:-"$tmp/.toolchain/blood-0.0.23-$(cut -c1-9 "$tmp/scripts/BLOOD_SHA")/bin/blood"}
  [ -x "$blood" ] || { echo 'Set BLOOD_BIN to Blood 0.0.23' >&2; exit 1; }
  mkdir "$tmp/host"
  cp -R host/package.blood host/src "$tmp/host/"
  rm "$tmp/workspace.blood"
  (cd "$tmp/host" && "$blood" build host.main -o "$tmp/host.bin")
  mv -f "$tmp/host.bin" ./pulse
fi
