#!/bin/sh
# Path-traces the brain for the stack beat, colour and coverage, as two lossless films in .scratch/v5/build.
# The meshes come from claymethod's website. BRAIN_MODELS names another folder that holds them.
# usage: brain.sh FRAMES LANDING    LANDING is the second the veins land, HOME in stack.wgsl
set -eu
cd "$(dirname "$0")"
b=$(cd ../../.. && pwd)/.scratch/v5/build
m=${BRAIN_MODELS:-$HOME/dev/clayton-portfolio-artifacture-editorial/public/models}
mkdir -p "$b"
want="$1 $2 ${SPP:-96}"
if [ -s "$b/brain.done" ] && [ "$(cat "$b/brain.done")" = "$want" ] && [ ! brain.swift -nt "$b/brain.done" ]; then exit 0; fi
rm -f "$b/brain.done" "$b/brain.failed"
swiftc -O brain.swift -o "$b/brain"
{ "$b/brain" "$m/brain-decimated.glb" "$m/brain-model.glb" 1320 960 "$1" "$2" "${SPP:-96}" || touch "$b/brain.failed"; } |
    ffmpeg -v error -y -f rawvideo -pix_fmt rgba -s 1320x960 -r 30 -i - -filter_complex \
    "[0]split[c][a];[c]format=rgb0,scale=out_color_matrix=bt709:out_range=tv,format=yuv420p[c1];[a]alphaextract,scale=out_range=tv,format=yuv420p[a1]" \
    -map '[c1]' -c:v ffv1 "$b/brain.mkv" -map '[a1]' -c:v ffv1 "$b/alpha.mkv"
if [ -e "$b/brain.failed" ]; then echo "brain: the renderer failed" >&2; exit 1; fi
echo "$want" > "$b/brain.done"
