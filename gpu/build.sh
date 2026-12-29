#!/bin/sh
# Fetches the pinned wgpu-native and builds gpu/.build/pulsegpu with Pulse's pinned Blood.
set -eu
cd "$(dirname "$0")"
[ "$(uname -sm)" = "Darwin arm64" ] || { echo 'gpu/build.sh: macOS arm64 only' >&2; exit 2; }
version=v29.0.1.1
sha=a5797a37b1adf720bcd5dcffb291edbbd5b7b14be0a3874c28e6393a655a7a3e
vendor=.build/vendor
if [ "$(cat $vendor/version 2>/dev/null || true)" != "$version" ]; then
    mkdir -p $vendor
    zip=$vendor/wgpu-macos-aarch64-release.zip
    curl -fsSL -o $zip "https://github.com/gfx-rs/wgpu-native/releases/download/$version/wgpu-macos-aarch64-release.zip"
    echo "$sha  $zip" | shasum -a 256 -c - >&2
    rm -rf $vendor/wgpu
    unzip -q $zip -d $vendor/wgpu
    # Only the static library stays, so the program has no runtime library to find.
    rm $vendor/wgpu/lib/libwgpu_native.dylib
    echo $version > $vendor/version
fi
blood=${BLOOD_BIN:-}
if [ -z "$blood" ]; then
    stack=$(jq -r '.bloodshot.revision[:7] + "-" + .bleed.revision[:7]' ../pulse/stack.lock.json)
    sdk=${BLOODSHOT_SDK:-"../pulse/.build/stack/$stack/sdk"}
    [ -d "$sdk" ] || sdk=$HOME/dev/bloodshot
    blood=$sdk/.toolchain/blood-0.0.23-f3fc22cb0/bin/blood
fi
[ -x "$blood" ] || { echo 'gpu/build.sh: set BLOOD_BIN or BLOODSHOT_SDK (Blood 0.0.23)' >&2; exit 2; }
"$blood" build pulsegpu.main -o .build/pulsegpu >&2
