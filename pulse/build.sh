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
# Blood 0.0.27/0.0.28 reject spreading a borrowed collision record back into its
# own vector. Own that record in the disposable SDK copy, keeping the pin intact.
if "$BLOOD_BIN" --version | grep -qE '^blood 0\.0\.(2[78]|30) '; then
  export BLOOD_TOOLCHAIN=local
  file="$tmp/src/verify/visual_text.blood"
  sed 's/let h = hits\[hi\]$/let h = hits[hi].clone()/' "$file" > "$file.new"
  mv "$file.new" "$file"
  (cd "$tmp/src" && "$BLOOD_BIN" pkg add blas >/dev/null)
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
# A linked film can lock Blood's own packages. The SDK already carries its own `color`, so the
# rest join its workspace as members instead of as dependencies that would claim that name twice.
if [ "${1:-}" = --link ] && [ -f "$2/packages/package.lock" ]; then
  "$BLOOD_BIN" --version | grep -qE '^blood 0\.0\.(2[78]|30) ' || { echo "The locked packages need Blood 0.0.27, 0.0.28, or 0.0.30. Set BLOOD_BIN to it." >&2; exit 1; }
  (cd "$2/packages" && env -u BLOOD_CACHE_DIR "$BLOOD_BIN" pkg fetch)
  store="${BLOOD_PKG_CACHE:-$HOME/.cache/blood/v1/pkgs}"
  members=
  deps=
  if [ -f "$2/particles/package.blood" ]; then
    mkdir "$tmp/pkg/particles"
    cp "$2/particles/"*.blood "$tmp/pkg/particles/"
    members='        "pkg/particles",\n'
    deps='        Dep { name: "particles" }\n'
  fi
  for pair in $(awk -F'"' '/^ *name:/ { name=$2 } /^ *hash:/ { sub("blake3:","",$2); print name "=" $2 }' "$2/packages/package.lock"); do
    name=${pair%%=*}
    [ "$name" != color ] || continue
    from="$store/${pair#*=}"
    [ -f "$from/package.blood" ] || { echo "Package $name is not in $store. Run blood pkg fetch in $2/packages" >&2; exit 1; }
    cp -R "$from" "$tmp/pkg/cards.$name"
    chmod -R u+w "$tmp/pkg/cards.$name"
    find "$tmp/pkg/cards.$name" -name '*_tests.blood' -delete
    sed '/test_deps:/d' "$from/package.blood" > "$tmp/pkg/cards.$name/package.blood"
    members="$members        \"pkg/cards.$name\",\n"
    case $name in
      xml) ;;
      diff) deps="$deps        Dep { name: \"diff\", allow_ffi: true }\n" ;;
      *) deps="$deps        Dep { name: \"$name\" }\n" ;;
    esac
  done
  awk -v add="$members" '/^ *"src",/ { printf "%s", add } { print }' "$tmp/workspace.blood" > "$tmp/workspace.new"
  mv "$tmp/workspace.new" "$tmp/workspace.blood"
  awk -v add="$deps" '{ print } /Dep { name: "motion" }/ { printf "%s", add }' "$tmp/src/package.blood" > "$tmp/package.new"
  mv "$tmp/package.new" "$tmp/src/package.blood"
fi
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
