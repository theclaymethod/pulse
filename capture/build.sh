#!/bin/sh
# Build capture/pulsecapture with the Blood toolchain, embedding the browser stage assets.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
blood=${BLOOD_BIN:-}
if [ -z "$blood" ]; then
    for candidate in "${BLOODSHOT_SDK:-/nonexistent}"/.toolchain/*/bin/blood "$here"/../pulse/.build/stack/*/sdk/.toolchain/*/bin/blood; do
        if [ -x "$candidate" ]; then blood=$candidate; break; fi
    done
fi
[ -x "$blood" ] || { echo 'Set BLOOD_BIN or BLOODSHOT_SDK (Blood 0.0.23)' >&2; exit 2; }
pkg="$here/.build/pkg"
rm -rf "$pkg"
mkdir -p "$pkg/src"
cp "$here/package.blood" "$pkg/"
cp "$here"/src/*.blood "$pkg/src/"
{
    echo 'namespace capture'
    for pair in STAGE_JS:stage.js STAGE_CSS:stage.css; do
        file="$here/assets/${pair#*:}"
        if grep -q '"#' "$file"; then echo "$file must not contain a double quote followed by #" >&2; exit 1; fi
        printf '\nconst %s: str = r#"' "${pair%%:*}"
        cat "$file"
        printf '"#\n'
    done
} > "$pkg/src/assets_gen.blood"
cd "$pkg"
"$blood" build capture.main -o "$here/pulsecapture"
