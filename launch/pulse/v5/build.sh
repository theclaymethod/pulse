#!/bin/sh
# Renders the trailer's beats through pulsegpu on Metal, scores them and cuts the master.
# usage: build.sh [beat ...]   with no arguments every beat is rendered, three at a time. Beats are named in ORDER below.
# ONLY=1 renders beats and skips the cut. CUT=1 cuts what is already rendered.
# The first line of a beat's shader gives its seconds, text layers, word list, and film frame size when it plays film.
set -eu
cd "$(dirname "$0")"
root=$(cd ../../.. && pwd)
b=$root/.scratch/v5/build
o=$root/out/pulse/v5
mkdir -p "$b" "$o"
ORDER="hook title themes stack bearing wheelbeat race stats close"
. ../shared/atlas.sh
. ../shared/render.sh

# Scoring takes about as long as encoding, so they run together. The score is only remade when audio.sh is newer.
scored=
if [ ! -s "$b/score.wav" ] || [ audio.sh -nt "$b/score.wav" ]; then ./audio.sh "$b/score.wav" & scored=$!; fi
inputs=""; pads=""; i=0
for n in $ORDER; do inputs="$inputs -i $b/$n.mp4"; pads="$pads[$i:v]"; i=$((i + 1)); done
# shellcheck disable=SC2086
ffmpeg -v error -nostdin -y $inputs -filter_complex "${pads}concat=n=$i:v=1:a=0,format=yuv420p[v]" \
    -map '[v]' -r 30 -c:v libx264 -preset slow -crf 17 -maxrate 16M -bufsize 32M -profile:v high -pix_fmt yuv420p \
    -colorspace bt709 -color_primaries bt709 -color_trc bt709 "$b/picture.mp4"
[ -z "$scored" ] || wait "$scored"
ffmpeg -v error -nostdin -y -i "$b/picture.mp4" -i "$b/score.wav" -map 0:v -map 1:a -c:v copy -c:a aac -b:a 256k -ar 48000 \
    -movflags +faststart "$o/Pulse-v5.mp4"
"$root/bin/pulse" verify "$o/Pulse-v5.mp4" --frames 1164 --width 1920 --height 1080 --audio

# The contact sheet: one settled frame from every beat, in film order.
sheet=""
for f in 36 80 100 140 174 187 206 222 246 268 288 306 330 355 375 420 455 470 500 530 556 600 660 690 720 750 800 850 872 890 1010 1110; do sheet="$sheet+eq(n,$f)"; done
ffmpeg -v error -y -i "$o/Pulse-v5.mp4" -vf "select='${sheet#+}',scale=960:-1:flags=lanczos,tile=4x8" \
    -fps_mode passthrough -frames:v 1 -q:v 2 "$o/frames.jpg"
