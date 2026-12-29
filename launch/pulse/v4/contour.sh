#!/bin/sh
# Writes the contour deck's shader, before and after ed8cbaa, as px_deck(pixel, seconds, fixed) for the pixel beat.
# usage: contour.sh OUT.wgsl
set -eu
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
s=$root/.scratch/v4/contour; mkdir -p "$s"
deck=$here/evidence/contour.pulse
"$root/gpu/pulsegpu" "$deck" --width 960 --height 960 -o "$s/new.wgsl" >/dev/null
git -C "$root" show ed8cbaa^:pulse_deck/webgpu.wgsl > "$s/old.tmpl"
PULSEGPU_TEMPLATE=$s/old.tmpl "$root/gpu/pulsegpu" "$deck" --width 960 --height 960 -o "$s/old.wgsl" >/dev/null
body() { awk -v head="fn $2(" 'index($0,head)==1{on=1; print; if($0 ~ /}$/) exit; next} on{print} on&&/^}/{exit}' "$1"; }
{
    for f in rotate ring grid smooth_union paint; do body "$s/new.wgsl" $f; done
    body "$s/old.wgsl" paint | sed 's/^fn paint(/fn paint_old(/'
    sed -n '/^@fragment fn backdrop/,/^}/p' "$s/new.wgsl" | sed \
        -e 's/^@fragment fn backdrop.*{/fn deck(pixel: vec4f, time: f32, fixed: bool) -> vec4f {/' -e '/let time = /d' \
        -e 's/rgb = paint(\(.*\));$/if fixed { rgb = paint(\1); } else { rgb = paint_old(\1); }/'
} | sed -E 's/(^|[^a-zA-Z_.])(rotate|ring|grid|smooth_union|paint|paint_old|deck)\(/\1px_\2(/g' > "$1"
