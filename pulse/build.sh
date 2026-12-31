#!/bin/sh
set -eu
CDPATH= cd "$(dirname "$0")"
if [ -z "${BLOODSHOT_SDK:-}" ]; then
  pin=$(jq -er '.bloodshot.revision[:7]+"-"+.bleed.revision[:7]' stack.lock.json)
  BLOODSHOT_SDK="$PWD/.build/stack/$pin/sdk"
fi
sdk=$BLOODSHOT_SDK
[ -x "$sdk/scripts/bloodshot" ] || { echo 'Set BLOODSHOT_SDK to a configured Bloodshot SDK' >&2; exit 1; }
if [ -z "${BLOOD_BIN:-}" ]; then
  version=$(jq -er '.bloodshot.blood + "-" + .bloodshot.bloodRevision[:9]' stack.lock.json)
  BLOOD_BIN="$sdk/.toolchain/blood-$version/bin/blood"
fi
[ -f "$BLOOD_BIN" ] && [ -x "$BLOOD_BIN" ] || { echo "No executable at $BLOOD_BIN. Set BLOOD_BIN to the pinned Blood compiler." >&2; exit 1; }
# Keep the SDK wrapper and host on the same compiler, even with other versions on PATH.
export BLOOD_BIN
mkdir -p .build
export BLOOD_CACHE_DIR="${PULSE_BUILD_CACHE:-$PWD/.build/cache}"
mkdir -p "$BLOOD_CACHE_DIR"
tmp=$(mktemp -d "$PWD/.build/sdk.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
git init -q "$tmp"
for item in src pkg scripts tools workspace.blood; do cp -R "$sdk/$item" "$tmp/"; done
# Blood 0.0.27 rejects spreading a borrowed collision record back into its
# own vector. Own that record in the disposable SDK copy, keeping the pin intact.
if "$BLOOD_BIN" --version | grep -q '^blood 0\.0\.27 '; then
  export BLOOD_TOOLCHAIN=local
  file="$tmp/src/verify/visual_text.blood"
  sed 's/let h = hits\[hi\]$/let h = hits[hi].clone()/' "$file" > "$file.new"
  mv "$file.new" "$file"
fi
ln -s "$(cd "$sdk" && pwd)/.toolchain" "$tmp/.toolchain"
mkdir -p "$tmp/src/examples/studies"
# Replace any SDK copy instead of nesting our sources under an existing study.
rm -rf "$tmp/src/examples/studies/pulse"
source_dir=src
output=film
if [ "${1:-}" = --link ]; then
  source_dir="$2/src"
  if [ -f "$source_dir/grade.blood" ]; then
    sed '/^    deps: \[/a\
        Dep { name: "color" }
' "$tmp/src/package.blood" > "$tmp/src/package.new"
    mv "$tmp/src/package.new" "$tmp/src/package.blood"
  fi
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
if [ "$output" = .build/pulsec ]; then
  mkdir "$tmp/host"
  cp -R host/package.blood host/src "$tmp/host/"
  rm "$tmp/workspace.blood"
  (cd "$tmp/host" && "$BLOOD_BIN" build host.main -o "$tmp/host.bin")
fi
# Leave both installed binaries alone if either compilation failed.
mv -f "$tmp/target/pulse" "$output"
if [ "$output" = .build/pulsec ]; then
  mv -f "$tmp/host.bin" ./pulse
fi
