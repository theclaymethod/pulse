#!/bin/sh
# Renders the films the cast and sound beats play, one card each, into clips/.
# The five shader films take the trailer's own score from the second their beat starts, so what they draw is what is heard there.
# usage: clips.sh      after score.sh has written .scratch/v7/build/score.wav. Change SOUND_AT with the cut in build.sh.
set -eu
cd "$(dirname "$0")"
root=$(cd ../../.. && pwd)
b=$root/.scratch/v7/build
w=$b/clips
SOUND_AT=26.0
[ -s "$b/score.wav" ] || ./score.sh "$b/score.wav"
rm -rf "$w"
mkdir -p "$w" clips
ffmpeg -v error -nostdin -y -ss "$SOUND_AT" -t 4.8 -i "$b/score.wav" -c:a pcm_s24le "$w/bed.wav"
# film NAME MODE
film() {
    cp "evidence/$1.pulse" "$w/$1.pulse"
    "$root/bin/pulse" update "$w/$1.pulse" -o "$w/$1.mp4" --theme "$root/update/themes/update.bleed#$2" --no-captions
    cp "$w/$1.mp4" "clips/$1.mp4"
}
film cast-xkcd xkcd
film cast-duck kurzgesagt
film cast-pi 3b1b
film sound-field kurzgesagt
film sound-ribbon 3b1b
film sound-beat blood
film sound-ink riso
film sound-knit knit
