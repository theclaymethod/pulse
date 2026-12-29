#!/bin/bash
# Build the film with Pulse, then cut the full-resolution artwork before guide captions.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$PWD/.venv/bin:$PATH"
out="$PWD/out/pulse-v1/themes"
mkdir -p "$out"
pulse/pulse score launch/themes.pulse > "$out/score.json"
pulse/pulse render launch/themes.pulse --backend ffmpeg -o "$out/proof.mp4"
pulse/pulse graphics | jq -r '.styles[]' | sort > "$out/catalog.txt"
jq -r '.sources[].name | sub("^look_";"")' "$out/score.json" > "$out/order.txt"
diff -u "$out/catalog.txt" <(sort "$out/order.txt")
inputs=()
filters=""
parts=""
n=0
while read -r key; do
  inputs+=(-threads 1 -i "pulse/.build/graphics/$key.mp4")
  length=7
  start=46
  if [ "$n" = 0 ]; then
    length=18
    start=8
    first="$key"
  fi
  filters+="[${n}:v]trim=start_frame=$start:end_frame=$((start+length*2)),setpts=PTS-STARTPTS,fps=30,setsar=1[v$n];"
  parts+="[v$n]"
  n=$((n+1))
done < <(jq -r '.sources[].media.digest' "$out/score.json")
inputs+=(-threads 1 -i "pulse/.build/graphics/$first.mp4")
filters+="[${n}:v]trim=start_frame=34:end_frame=90,setpts=PTS-STARTPTS,fps=30,setsar=1[last];"
filters+="${parts}[last]concat=n=$((n+1)):v=1:a=0[cut]"
ffmpeg -v error -y "${inputs[@]}" -filter_complex "$filters" -map '[cut]' -an -c:v libx264 -pix_fmt yuv420p -crf 15 -movflags +faststart "$out/keep-up.mp4"
