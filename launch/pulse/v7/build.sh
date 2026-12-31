#!/bin/sh
# Scores the trailer with Bloodsynth, renders its beats through pulsegpu on Metal and cuts the master.
# usage: build.sh [beat ...]   with no arguments every beat is rendered, three at a time. Beats are named in ORDER below.
# ONLY=1 renders beats and skips the cut. CUT=1 cuts what is already rendered.
# The first line of a beat's shader gives its seconds, text layers, word list, and film frame size when it plays film.
set -eu
cd "$(dirname "$0")"
root=$(cd ../../.. && pwd)
b=$root/.scratch/v7/build
o=$root/out/pulse/v7
mkdir -p "$b" "$o"
ORDER="hook title themes cast stack bearing sound wheelbeat race stats close"
. ../shared/atlas.sh
# The score comes first, because the sound beat plays films that were rendered against it. clips.sh remakes them when it changes.
if [ -z "${DRAWN:-}" ]; then
    if [ ! -s "$b/score.wav" ] || [ score.sh -nt "$b/score.wav" ]; then ./score.sh "$b/score.wav"; fi
    if [ ! -s clips/sound-ink.mp4 ] || [ "$b/score.wav" -nt clips/sound-ink.mp4 ] || [ -n "$(find evidence clips.sh -name 'cast-*.pulse' -newer clips/sound-ink.mp4 -o -name 'sound-*.pulse' -newer clips/sound-ink.mp4 -o -name clips.sh -newer clips/sound-ink.mp4)" ]; then ./clips.sh; fi
fi
. ../shared/render.sh

inputs=""; pads=""; i=0
for n in $ORDER; do inputs="$inputs -i $b/$n.mp4"; pads="$pads[$i:v]"; i=$((i + 1)); done
# shellcheck disable=SC2086
ffmpeg -v error -nostdin -y $inputs -filter_complex "${pads}concat=n=$i:v=1:a=0,format=yuv420p[v]" \
    -map '[v]' -r 30 -c:v libx264 -preset slow -crf "${MASTER_CRF:-20}" -profile:v high -pix_fmt yuv420p \
    -colorspace bt709 -color_primaries bt709 -color_trc bt709 "$b/picture.mp4"
ffmpeg -v error -nostdin -y -i "$b/picture.mp4" -i "$b/score.wav" -map 0:v -map 1:a -t 48.4 -c:v copy -c:a aac -b:a 256k -ar 48000 \
    -movflags +faststart "$o/Pulse-v7.mp4"
cp "$b/score.wav" "$o/Pulse-v7-score.wav"
"$root/bin/pulse" verify "$o/Pulse-v7.mp4" --frames 1452 --width 1920 --height 1080 --audio

# The contact sheet: one settled frame from every beat, in film order.
sheet=""
for f in 36 80 100 140 174 187 206 222 246 268 288 306 330 355 372 400 430 470 498 519 564 599 614 644 674 700 744 790 815 850 890 915 948 978 1008 1038 1088 1110 1138 1160 1178 1230 1298 1398; do sheet="$sheet+eq(n,$f)"; done
ffmpeg -v error -y -i "$o/Pulse-v7.mp4" -vf "select='${sheet#+}',scale=960:-1:flags=lanczos,tile=4x11" \
    -fps_mode passthrough -frames:v 1 -q:v 2 "$o/frames.jpg"
