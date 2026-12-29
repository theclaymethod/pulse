#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
if [ -z "${BLOODSHOT_SDK:-}" ]; then
  pin=$(jq -r '.bloodshot.revision[:7]+"-"+.bleed.revision[:7]' pulse/stack.lock.json)
  export BLOODSHOT_SDK="$PWD/pulse/.build/stack/$pin/sdk"
fi
exec ./pulse/build.sh --link "$PWD/update"
