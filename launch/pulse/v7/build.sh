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
gpu=$root/gpu/pulsegpu
if [ ! -x "$b/atlas" ] || [ atlas.swift -nt "$b/atlas" ]; then swiftc -O atlas.swift -o "$b/atlas"; fi

# words LIST WIDTH: rasterises a word list when it changed. The closing card's figures join text.tsv from stats.tsv.
words() {
    cp "$1.tsv" "$b/$1.now"
    if [ "$1" = text ]; then
        sed '/^#/d' stats.tsv | awk -F'|' '{printf "M%dN|BodoniSvtyTwoITCTT-Bold|400|0.70|0|2.0|28|%s\nM%dU|BodoniSvtyTwoITCTT-Bold|112|0.72|2|2.0|12|%s\nM%dC|Menlo-Regular|30|1|0|0|0|%s\n",NR,$1,NR,$2,NR,$3}' >> "$b/$1.now"
    fi
    if ! cmp -s "$b/$1.now" "$b/$1.drawn" || [ "$b/atlas" -nt "$b/$1.size" ] || [ -n "$(find evidence -name '*.txt' -newer "$b/$1.size")" ]; then
        "$b/atlas" "$b/$1.now" "$b/$1" "$2" > "$b/$1.size"
        cp "$b/$1.now" "$b/$1.drawn"
    fi
}
[ -n "${DRAWN:-}" ] || { words text 4096; words hook 8192; words film 8192; }
# The score comes first, because the sound beat plays films that were rendered against it. clips.sh remakes them when it changes.
if [ -z "${DRAWN:-}" ]; then
    if [ ! -s "$b/score.wav" ] || [ score.sh -nt "$b/score.wav" ]; then ./score.sh "$b/score.wav"; fi
    if [ ! -s clips/sound-ink.mp4 ] || [ "$b/score.wav" -nt clips/sound-ink.mp4 ] || [ -n "$(find evidence clips.sh -name 'cast-*.pulse' -newer clips/sound-ink.mp4 -o -name 'sound-*.pulse' -newer clips/sound-ink.mp4 -o -name clips.sh -newer clips/sound-ink.mp4)" ]; then ./clips.sh; fi
fi
json() { printf '{"width":1920,"height":1080,"seconds":%s,"atlas_size":[%s,%s],"particles":0,"text_layers":%s,"post":true}\n' "$1" "$2" "$3" "$4"; }
head_of() { sed -n "1s|.* $2 \([0-9a-z.]*\).*|\1|p" "$1.wgsl"; }

# A beat drawn entirely in WGSL.
flat() {
    list=$(head_of "$1" atlas)
    extra=
    if grep -q '^// uses wheel' "$1.wgsl"; then extra=wheel.wgsl; fi
    { echo 'const T0=0.;'; cat "$b/$list.wgsl" flat.wgsl common.wgsl $extra "$1.wgsl"; } > "$b/beat.$1.wgsl"
    read -r w h < "$b/$list.size"
    ln -sf "$list.r8" "$b/beat.$1.r8"
    json "$(head_of "$1" seconds)" "$w" "$h" "$(head_of "$1" layers)" > "$b/beat.$1.json"
    "$gpu" "$b/beat.$1.wgsl" --fps 30 --crf "${CRF:-8}" -o "$b/$1.mp4"
}

# A beat that plays film. The atlas holds the words and as many film frames as fit in 8192 rows, so it renders in chunks.
film() {
    size=$(sed -n '1s|.* film \([0-9]*x[0-9]*\)$|\1|p' "$1.wgsl"); fw=${size%x*}; fh=${size#*x}
    frames=$(echo "$(head_of "$1" seconds) * 30 / 1" | bc)
    slots=$(grep -c "^$1|" films.tsv)
    read -r tw th < "$b/film.size"
    if [ "$1" = stack ]; then ./brain.sh "$frames" "$(sed -n "s|^const HOME=\(.*\);|\1|p" stack.wgsl)"; fi
    grep "^$1|" films.tsv | while IFS='|' read -r _ slot clip filter; do
        from=""
        for c in $(echo "$clip" | tr + " "); do if [ -s "clips/$c.mp4" ]; then from="$from -i clips/$c.mp4"; else from="$from -i $b/$c.mkv"; fi; done
        # shellcheck disable=SC2086
        ffmpeg -v error -nostdin -y $from -filter_complex "[0:v]$filter,format=yuv420p[v]" -map '[v]' -frames:v "$frames" -r 30 -c:v ffv1 "$b/$1.$slot.mkv"
        got=$(ffprobe -v error -count_packets -show_entries stream=nb_read_packets -of csv=p=0 "$b/$1.$slot.mkv")
        [ "$got" -ge "$frames" ] || { echo "$1 slot $slot has $got of $frames frames" >&2; exit 1; }
    done
    cols=$((8192 / fw))
    per=$frames
    while :; do
        n=$((per * slots)); ry=$(((n + cols - 1) / cols)); rc=$(((n + 2 * cols - 1) / (2 * cols)))
        [ $((th + ry * fh + rc * fh)) -gt 8192 ] || break
        per=$((per - 1))
    done
    : > "$b/$1.list"
    at=0; part=0
    while [ "$at" -lt "$frames" ]; do
        n=$((frames - at)); if [ "$n" -gt "$per" ]; then n=$per; fi
        all=$((n * slots)); ry=$(((all + cols - 1) / cols)); rc=$(((all + 2 * cols - 1) / (2 * cols)))
        p=$b/beat.$1.$part
        ins=""; cut=""; pads=""; s=0
        while [ "$s" -lt "$slots" ]; do
            ins="$ins -i $b/$1.$s.mkv"; pads="$pads[s$s]"
            cut="$cut[$s:v]trim=start_frame=$at:end_frame=$((at + n)),setpts=N/30/TB[s$s];"
            s=$((s + 1))
        done
        # shellcheck disable=SC2086
        ffmpeg -v error -nostdin -y $ins -filter_complex "$cut${pads}concat=n=$slots:v=1:a=0,extractplanes=y+u+v[y][u][v];
            [y]tile=${cols}x$ry,pad=8192:ih:0:0[yo];[u]tile=$((2 * cols))x$rc,pad=8192:ih:0:0[uo];[v]tile=$((2 * cols))x$rc,pad=8192:ih:0:0[vo]" \
            -map '[yo]' -frames:v 1 -f rawvideo "$p.y" -map '[uo]' -frames:v 1 -f rawvideo "$p.u" -map '[vo]' -frames:v 1 -f rawvideo "$p.v"
        cat "$b/film.r8" "$p.y" "$p.u" "$p.v" > "$p.r8"
        rm "$p.y" "$p.u" "$p.v"
        {
            printf 'const T0=f32(%d)/30.;const FW=f32(%d);const FH=f32(%d);const FN=f32(%d);const FCOLS=f32(%d);\n' $at "$fw" "$fh" $n $cols
            printf 'const FY=f32(%d);const FU=f32(%d);const FV=f32(%d);\n' "$th" $((th + ry * fh)) $((th + ry * fh + rc * fh / 2))
            cat "$b/film.wgsl" common.wgsl "$1.wgsl"
        } > "$p.wgsl"
        json "$(echo "$n" | awk '{printf "%.6f", $1/30}')" "$tw" $((th + ry * fh + rc * fh)) "$(head_of "$1" layers)" > "$p.json"
        "$gpu" "$p.wgsl" --fps 30 --crf "${CRF:-8}" -o "$p.mp4"
        rm "$p.r8"
        echo "file '$p.mp4'" >> "$b/$1.list"
        at=$((at + n)); part=$((part + 1))
    done
    ffmpeg -v error -y -f concat -safe 0 -i "$b/$1.list" -c copy "$b/$1.mp4"
}

[ $# -gt 0 ] || [ -n "${CUT:-}" ] || set -- $ORDER
if [ $# -gt 1 ]; then
    printf "%s\n" "$@" | DRAWN=1 ONLY=1 xargs -P 3 -n 1 ./build.sh
elif [ $# = 1 ]; then
    if grep -q "^$1|" films.tsv; then film "$1"; else flat "$1"; fi
fi
[ -z "${ONLY:-}" ] || exit 0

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
