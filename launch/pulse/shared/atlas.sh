# Build version-local atlases from the calling trailer directory.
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
