# Source after preparing the atlas, soundtrack and any version-specific footage.
json() { printf '{"width":1920,"height":1080,"seconds":%s,"atlas_size":[%s,%s],"particles":0,"text_layers":%s,"post":true}\n' "$1" "$2" "$3" "$4"; }
head_of() { sed -n "1s|.* $2 \([0-9a-z.]*\).*|\1|p" "$1.wgsl"; }

# A beat drawn entirely in WGSL.
flat() {
    list=$(head_of "$1" atlas)
    extra=
    if grep -q '^// uses contour' "$1.wgsl"; then sh contour.sh "$b/contour.wgsl"; extra=$b/contour.wgsl; fi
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
    if [ "$1" = stack ] && [ -f brain.sh ]; then ./brain.sh "$frames" "$(sed -n "s|^const HOME=\(.*\);|\1|p" stack.wgsl)"; fi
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
