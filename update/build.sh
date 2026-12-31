#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
if [ -z "${BLOODSHOT_SDK:-}" ]; then
  pin=$(jq -r '.bloodshot.revision[:7]+"-"+.bleed.revision[:7]' pulse/stack.lock.json)
  export BLOODSHOT_SDK="$PWD/pulse/.build/stack/$pin/sdk"
fi
packaged="$HOME/.blood/toolchains/v0.0.27/blood"
if [ -z "${BLOOD_BIN:-}" ] && [ -x "$packaged" ]; then export BLOOD_BIN="$packaged"; fi
exec ./pulse/build.sh --link "$PWD/update"
