#!/bin/sh
# Scores the trailer with Bloodsynth alone: a score, a foley sheet and a mix, printed as 48 kHz PCM24.
# The print is exactly as long as the picture and its last quarter second fades to silence.
# No voice. Every time below is a picture event in seconds from the first frame.
# usage: score.sh OUT.wav      BLOODSYNTH names the program when it is not in ~/os/p/bloodsynth/target.
set -eu
cd "$(dirname "$0")"
root=$(cd ../../.. && pwd)
a=$root/.scratch/v7/build/audio
synth=${BLOODSYNTH:-$HOME/os/p/bloodsynth/target/bloodsynth}
out=$1
END=48.4
[ -x "$synth" ] || { echo "score.sh: set BLOODSYNTH to the Bloodsynth program" >&2; exit 2; }
rm -rf "$a"
mkdir -p "$a"
rows=$a/score.rows; cues=$a/foley.rows
: > "$rows"; : > "$cues"

# track NAME INSTRUMENT LEVEL_DB PAN SEND TIGHT BRIGHT WARM GRIT PUNCH
track() { echo "T|$1|$2|$3|$4|$5|$6|$7|$8|$9|${10}" >> "$rows"; }
# n AT SECONDS MIDI VELOCITY [CREST SLIDE_ST DIVE_OCT], on the track above
n() { echo "N|$1|$2|$3|$4|${5:-0.3}|${6:-0}|${7:-0}" >> "$rows"; }
# au AT GAIN [SEND], a point on the track's gain curve
au() { echo "A|$1|$2|${3:-0.5}" >> "$rows"; }
# cue AT SOUND SECONDS GAIN_DB [COLOR FORCE PITCH PAN ROOM]
cue() { echo "$1|$2|$3|$4|${5:-0.5}|${6:-0.8}|${7:-0.5}|${8:-0}|${9:-0.35}" >> "$cues"; }
# The three sounds of a cut: stinger AT GAIN_DB. The gong rings only under the loud ones.
stinger() {
    cue "$1" "Sub drop" 2.2 "$2" 0.38 0.95 0.22
    cue "$1" Impact 1.6 "$2" 0.74 0.95 0.28 0 0.45
    if [ "$(echo "$2 > -3" | bc)" = 1 ]; then cue "$1" Gong 3.4 "$(echo "$2 - 5" | bc)" 0.56 0.9 0.32 -0.2 0.7; fi
}

# The heart. It speeds up from the hook to the race, stops for the freeze and the two silences, and slows for the close.
# beats FROM TO PERIOD GAP VELOCITY: a lub every PERIOD seconds and its dub GAP later.
: > "$a/lub"; : > "$a/dub"
beats() {
    t=$1
    while [ "$(echo "$t < $2 - 0.001" | bc)" = 1 ]; do
        echo "N|$t|0.26|34|$(echo "$5 * 0.92" | bc)|0.45|-4|0.35" >> "$a/lub"
        echo "N|$(echo "$t + $4" | bc)|0.38|38|$5|0.55|-3|0.25" >> "$a/dub"
        t=$(echo "$t + $3" | bc)
    done
}
beats 0.0 3.2 0.8 0.28 0.66
beats 3.6 5.2 0.8 0.28 0.78
beats 5.2 12.0 0.8 0.28 0.80
beats 12.0 16.8 0.8 0.27 0.78
beats 16.8 20.4 0.8 0.26 0.84
beats 20.4 23.6 0.8 0.26 0.94
beats 23.6 26.0 0.6 0.24 0.86
beats 26.0 30.8 0.6 0.24 0.92
beats 30.8 32.6 0.6 0.22 0.92
beats 34.6 35.6 0.5 0.20 0.90
beats 35.6 38.8 0.4 0.18 0.84
beats 42.4 42.5 0.8 0.28 0.62
beats 44.4 44.5 1.4 0.30 0.90
beats 45.8 45.9 1.4 0.30 0.58
beats 47.2 47.3 1.4 0.30 0.36

track "Drone" shadow_bloom -5.5 0 0.45 0.5 0.22 0.9 0.42 0.5
n 0.0 3.15 26 0.66 0.25
n 3.2 8.75 26 0.82 0.3
n 12.0 4.75 26 0.74 0.3
n 16.8 9.15 26 0.86 0.35
n 19.2 1.15 27 0.5 0.3
n 26.0 6.55 26 0.84 0.3
n 32.6 1.95 27 0.6 0.3
n 34.6 4.45 26 0.9 0.35
n 36.8 2.25 27 0.5 0.3
n 39.2 4.35 26 0.94 0.4
n 44.4 3.8 26 0.8 0.25
au 0.0 0.2
au 1.2 0.85
au 12.0 0.85
au 12.1 0.7
au 16.7 0.7
au 16.8 1.0
au 25.9 1.0
au 26.0 0.8
au 30.7 0.8
au 30.8 1.0
au 32.55 1.0
au 32.62 0.35
au 34.55 0.35
au 34.6 1.0
au 39.02 1.0
au 39.07 0.0 0
au 39.19 0.0 0
au 39.2 1.0 0.6
au 43.55 0.9 0.6
au 43.62 0.0 0
au 44.38 0.0 0
au 44.4 1.0 0.7
au 48.2 0.0 0.4

track "Sub grind" dune_bass -8 0 0.2 0.5 0.18 0.95 0.55 0.5
n 3.6 1.55 26 0.76 0.4
n 16.8 3.5 26 0.78 0.45
n 20.4 3.1 26 0.86 0.5
n 30.8 1.75 26 0.8 0.45
n 35.6 3.42 26 0.88 0.5
n 39.2 4.3 26 0.92 0.5
n 44.4 3.4 26 0.8 0.35

track "Heart lub" studio_kick -2.5 -0.05 0.22 0.72 0.12 0.95 0.2 0.88
cat "$a/lub" >> "$rows"
track "Heart dub" taiko -2 0.05 0.28 0.65 0.12 0.95 0.25 0.9
cat "$a/dub" >> "$rows"

# Seconds and tritones that never resolve until the close. Kept under the octave where the pad rings at 3 to 6 kHz.
track "Glass" glass_garden -13 -0.25 0.75 0.5 0.46 0.4 0.3 0.5
n 0.5 2.65 74 0.42 0.2
n 1.7 1.45 75 0.42 0.2
n 5.2 6.75 80 0.46 0.25
n 9.2 2.75 81 0.5 0.25
n 12.0 4.75 74 0.36 0.2
n 16.8 6.75 75 0.52 0.3
n 20.4 3.15 80 0.6 0.35
n 26.0 4.75 81 0.5 0.25
n 26.0 4.75 82 0.44 0.25
n 32.6 1.95 75 0.66 0.35
n 32.6 1.95 76 0.6 0.35
n 35.6 3.42 80 0.68 0.4 1
n 39.2 4.3 75 0.68 0.35
n 44.4 3.8 74 0.52 0.2
au 0.0 1.0 0.8
au 39.02 1.0 0.8
au 39.07 0.0 0
au 39.19 0.0 0
au 39.2 1.0 0.8
au 43.55 1.0 0.8
au 43.62 0.0 0
au 44.38 0.0 0
au 44.4 1.0 0.8
au 48.2 0.0 0.5

track "Bowed" bowed -9.5 0.28 0.65 0.5 0.62 0.5 0.55 0.5
n 1.7 1.45 62 0.46 0.3 0.5
n 5.2 1.5 63 0.5 0.35 -0.5
n 10.4 1.55 50 0.55 0.35
n 16.8 2.3 50 0.6 0.4 1
n 19.2 1.15 63 0.72 0.45 2
n 23.6 2.3 38 0.62 0.35
n 30.8 1.75 51 0.62 0.4
n 32.6 1.9 63 0.6 0.4 -1
n 37.2 1.82 63 0.78 0.45 2
n 39.2 4.2 38 0.82 0.4
n 44.4 3.8 38 0.7 0.3

track "Brass" cinema_brass -6.5 0 0.55 0.5 0.45 0.8 0.45 0.5
n 3.2 0.4 38 0.8 0.5
n 3.6 1.55 38 0.9 0.55
n 3.6 1.55 45 0.7 0.5
n 3.6 1.55 50 0.6 0.45
n 12.0 1.5 38 0.6 0.45
n 16.8 1.8 38 0.72 0.5
n 20.4 2.6 38 0.9 0.6
n 20.4 2.6 45 0.72 0.5
n 20.4 2.6 53 0.6 0.45
n 26.0 1.6 38 0.7 0.5
n 30.8 1.6 34 0.8 0.5
n 34.6 0.95 38 0.7 0.5
n 34.6 0.95 45 0.55 0.45
n 35.6 1.5 38 0.76 0.5
n 39.2 0.4 38 0.96 0.65
n 39.2 0.4 45 0.75 0.55
n 39.2 0.4 51 0.62 0.5
n 39.6 0.78 38 0.86 0.55
n 39.6 0.78 41 0.66 0.5
n 40.4 0.78 43 0.88 0.55
n 40.4 0.78 46 0.68 0.5
n 41.2 2.3 45 0.95 0.6
n 41.2 2.3 49 0.72 0.55
n 41.2 2.3 52 0.62 0.5
n 44.4 3.8 38 0.95 0.6
n 44.4 3.8 45 0.78 0.5
n 44.4 3.8 50 0.7 0.45

track "Bell" cathedral_bell -9 -0.15 0.8 0.5 0.4 0.75 0.25 0.5
n 3.6 1.6 50 0.7 0.4
n 20.4 3.0 50 0.78 0.45
n 39.2 3.5 50 0.82 0.45
n 44.4 3.9 38 0.9 0.5

# 1. Hook, 0 s: the diffs scroll from 0.5, the second line lands at 1.7 and the laser cuts at 2.8.
cue 0.0 "Sub drop" 1.8 -8 0.3 0.7 0.25 0 0.5
cue 0.05 Metal 2.2 -14 0.4 0.5 0.32 -0.35 0.6
cue 0.5 Key 0.5 -15 0.6 0.5 0.55 -0.3 0.2
cue 1.7 Metal 1.2 -12 0.5 0.7 0.46 0.25 0.45
cue 1.72 Riser 1.06 -8 0.75 0.86 0.55 0 0.3
cue 2.8 Sweep 0.42 -7 0.8 0.85 0.7 0 0.3
cue 2.8 Metal 0.4 -11 0.6 0.85 0.6 0.2 0.3
# 2. Title, 3.2 s: the crimson card, then the wordmark at 3.6 with a pulse every 0.8 s.
stinger 3.2 -2
cue 3.6 Impact 1.4 -4 0.7 0.9 0.3 0 0.45
cue 3.6 Tick 0.25 -13 0.6 0.6 0.5
cue 4.4 Tick 0.25 -13 0.6 0.6 0.5
cue 4.5 Riser 0.68 -9 0.72 0.8 0.55 0 0.3
# 3. The script and its film, 5.2 to 12.0 s. A stamp on every card and a laser on every change of theme.
cue 5.2 Impact 1.3 -6 0.68 0.85 0.34 0 0.4
for t in 5.2 6.4 7.6 9.2 10.4; do cue "$t" Stamp 0.5 -9 0.5 0.75 0.42 0.4 0.3; cue "$(echo "$t + 0.02" | bc)" Key 0.45 -15 0.6 0.5 0.55 -0.4 0.2; done
for t in 6.0 7.2 8.8 10.0; do cue "$t" Sweep 0.42 -11 0.8 0.75 0.68 0.35 0.3; done
cue 11.2 Sweep 0.5 -8 0.82 0.85 0.7 0.3 0.4
cue 11.46 Latch 0.6 -9 0.6 0.8 0.45 0.3 0.4
cue 11.3 Riser 0.68 -9 0.72 0.8 0.55 0 0.3
# 4. The cast, 12.0 s: one sheet lands on each of the first three beats.
stinger 12.0 -4.5
for t in 12.0 12.8 13.6; do cue "$t" Whoosh 0.45 -13 0.6 0.6 0.5 0 0.3; cue "$(echo "$t + 0.16" | bc)" Thunk 0.5 -10 0.5 0.75 0.4 0 0.35; done
cue 16.0 Riser 0.78 -8 0.74 0.84 0.55 0 0.3
# 5. The stack, 16.8 s: a tick for each agent, a drum for each layer, the camera leaves at 19.3 and the veins land at 20.4.
stinger 16.8 -4
for t in 17.22 17.30 17.38 17.46; do cue "$t" Tick 0.2 -13 0.6 0.6 0.5 -0.3 0.2; done
cue 17.6 Drum 0.9 -6 0.5 0.8 0.36 0 0.4
cue 18.0 Drum 0.9 -5.5 0.5 0.84 0.4 0 0.4
cue 18.4 Drum 0.9 -5 0.5 0.88 0.44 0 0.4
cue 18.9 Swell 1.45 -9 0.6 0.8 0.45 0 0.4
cue 19.3 Riser 1.08 -6 0.82 0.92 0.6 0 0.3
stinger 20.4 -1.5
cue 20.38 Shatter 1.2 -12 0.55 0.8 0.5 0.3 0.6
cue 20.4 Metal 2.0 -11 0.58 0.86 0.42 0.28 0.55
cue 23.0 Riser 0.58 -10 0.7 0.78 0.55 0 0.3
# 6. The 3D rig, 23.6 s.
stinger 23.6 -4.5
cue 23.6 Mechanism 2.2 -12 0.5 0.6 0.4 0 0.35
cue 23.62 Key 0.36 -14 0.6 0.5 0.55 -0.4 0.2
cue 24.0 Latch 0.5 -10 0.6 0.8 0.45 -0.3 0.35
cue 25.2 Riser 0.78 -8 0.76 0.85 0.58 0 0.3
# 7. The five shaders, 26.0 s. Little but the heart, so the picture is seen to follow it.
stinger 26.0 -3.5
for t in 26.0 26.3 26.6 26.9; do cue "$t" Tick 0.2 -12 0.6 0.65 0.5 0 0.25; done
cue 30.0 Riser 0.78 -7 0.78 0.88 0.6 0 0.3
# 8. The check, 30.8 s: run, break and freeze at 32.6, fix, and the lock at 34.6.
stinger 30.8 -3.5
cue 31.2 Mechanism 1.4 -12 0.5 0.6 0.42 0 0.35
cue 31.6 Key 0.5 -13 0.6 0.5 0.55 -0.3 0.2
cue 32.18 Latch 0.4 -11 0.6 0.8 0.45 -0.3 0.3
cue 32.6 "Sub drop" 1.6 -4 0.35 0.9 0.2
cue 32.6 "Stress crack" 1.2 -7 0.75 0.9 0.5 0.2 0.5
cue 32.6 Metal 1.8 -10 0.6 0.9 0.58 -0.25 0.55
cue 33.8 Latch 0.4 -12 0.6 0.75 0.45 -0.3 0.3
cue 34.0 Key 0.3 -12 0.6 0.6 0.55 -0.3 0.2
cue 34.2 Thunk 0.6 -8 0.5 0.8 0.38 0 0.35
cue 34.6 Latch 0.7 -6 0.6 0.9 0.42 0 0.45
cue 34.6 Bell 1.6 -12 0.42 0.75 0.44 -0.15 0.6
cue 34.6 Impact 1.2 -6 0.7 0.85 0.32 0 0.4
cue 35.0 Riser 0.58 -9 0.74 0.82 0.56 0 0.3
# 9. The race, 35.6 s. Both start at 35.9 and Pulse finishes at 38.4. Then everything stops for 0.15 s.
stinger 35.6 -4
cue 35.9 Click 0.2 -10 0.6 0.7 0.5 0 0.2
cue 38.4 Latch 0.7 -6 0.6 0.9 0.42 -0.4 0.45
cue 38.4 Bell 0.62 -11.5 0.42 0.8 0.46 -0.4 0.5
cue 37.5 Riser 1.53 -5 0.88 0.98 0.68 0 0.35
# 10. The three figures, 39.2 s: the crimson card, then a figure at 39.6, 40.4 and 41.2.
stinger 39.2 -1.5
cue 39.2 Metal 2.2 -10 0.58 0.9 0.42 0.28 0.55
cue 39.6 Impact 1.3 -3.5 0.72 0.9 0.3 -0.3 0.45
cue 39.6 Drum 1.1 -5 0.5 0.88 0.36 -0.3 0.4
cue 40.4 Impact 1.3 -3 0.74 0.93 0.32 0 0.45
cue 40.4 Drum 1.1 -4.5 0.5 0.92 0.4 0 0.4
cue 41.2 Impact 1.6 -2.5 0.76 0.96 0.34 0.3 0.5
cue 41.2 Drum 1.2 -4 0.5 0.96 0.44 0.3 0.4
cue 41.2 "Sub drop" 2.0 -3 0.36 0.95 0.2
# 11. After the silence, 43.6 s: the line crosses at 43.85 and the wordmark blooms at 44.4.
cue 43.85 Glide 0.55 -13 0.6 0.6 0.55 0 0.4
cue 44.4 "Sub drop" 3.0 -1.5 0.32 1 0.18 0 0.5
cue 44.4 Impact 2.0 -1.5 0.75 1 0.24 0 0.55
cue 44.4 Gong 4.0 -6 0.52 0.95 0.3 0 0.75
cue 44.4 Metal 2.6 -10.5 0.56 0.88 0.4 -0.24 0.6

frames=$(echo "$END * 48000 / 1" | bc)
awk -F'|' -v frames="$frames" '
function f(s) { return int(s * 48000 + 0.5) }
function shut() { if (open) printf "\n],\"grid\":\"\",\"first_step\":0,\"repeats\":1,\"automation\":[%s]}", curve }
BEGIN { printf "{\"schema\":1,\"frames\":%d,\"tail\":48000,\"bpm\":150.0,\"swing\":50.0,\"humanize_ms\":0.0,\"seed\":666,\"gain_db\":-3.0,\"hall_s\":3.2,\"hall_db\":-9.0,\"tracks\":[", frames }
$1 == "T" {
    shut(); if (open) printf ","
    open = 1; notes = 0; curve = ""
    printf "\n{\"name\":\"%s\",\"instrument\":\"%s\",\"level_db\":%s,\"pan\":%s,\"send\":%s,\"mute\":false,\"solo\":false,\"tight\":%s,\"bright\":%s,\"warm\":%s,\"grit\":%s,\"punch\":%s,", $2, $3, $4 + 0, $5 + 0, $6 + 0, $7 + 0, $8 + 0, $9 + 0, $10 + 0, $11 + 0
    printf "\"articulation\":\"natural\",\"round_robin\":false,\"dynamics\":0.2,\"vowel\":\"O\",\"to\":\"A\",\"part\":\"auto\",\"notes\":["
    pan = $5 + 0
}
$1 == "N" {
    printf "%s\n{\"at\":%d,\"frames\":%d,\"midi\":%.1f,\"velocity\":%.3f,\"crest\":%.2f,\"slide_st\":%.1f,\"interval\":0.0,\"glide_ms\":0.0,\"dive_oct\":%.2f}", (notes++ ? "," : ""), f($2), f($3), $4, $5, $6, $7, $8
}
$1 == "A" { curve = curve (curve == "" ? "" : ",") sprintf("{\"at\":%d,\"gain\":%.2f,\"pan\":%.2f,\"send\":%.2f}", f($2), $3, pan, $4) }
END { shut(); print "\n]}" }' "$rows" > "$a/music.score.json"

awk -F'|' -v frames="$frames" '
BEGIN { printf "{\"schema\":1,\"start\":0,\"frames\":%d,\"cues\":[", frames }
{
    printf "%s\n{\"id\":\"c%d\",\"at\":{\"ticks\":%d,\"scale\":1000},\"sound\":\"%s\",\"length\":%d,\"color\":%s,\"force\":%s,\"pitch\":%s,\"pan\":%s,\"gain_db\":%s,\"seed\":%d,", (NR > 1 ? "," : ""), NR, int($1 * 1000 + 0.5), $2, int($3 * 48000 + 0.5), $5 + 0, $6 + 0, $7 + 0, $8 + 0, $4 + 0, 100 + NR
    printf "\"body\":\"\",\"edge\":\"\",\"distance_m\":1.2,\"obstruction\":0.0,\"room\":%s,\"blend\":0.5,\"surface\":0,\"interaction\":0,\"scale\":0.65,\"roughness\":0.6,\"wetness\":0.0,\"environment\":0,\"travel\":0.0,\"evolution\":0.2,\"fade_in\":0,\"fade_out\":0}", $9 + 0
}
END { print "\n]}" }' "$cues" > "$a/foley.json"

"$synth" score check "$a/music.score.json" > "$a/score.check.json"
"$synth" score bounce "$a/music.score.json" "$a/music.wav" > "$a/score.bounce.json"
"$synth" foley check "$a/foley.json" > "$a/foley.check.json"
"$synth" foley print "$a/foley.json" "$a/foley.wav" > "$a/foley.print.json"

# The two silences are cut in the mix as well, so no reverb rings through them: before the crimson card and before the close.
at() { echo "$1 * 48000 / 1" | bc; }
hush="{\"at\":0,\"db\":0.0},{\"at\":$(at 39.03),\"db\":0.0},{\"at\":$(at 39.07),\"db\":-70.0},{\"at\":$(at 39.19),\"db\":-70.0},{\"at\":$(at 39.2),\"db\":0.0},{\"at\":$(at 43.56),\"db\":0.0},{\"at\":$(at 43.64),\"db\":-70.0},{\"at\":$(at 43.8),\"db\":-70.0},{\"at\":$(at 43.84),\"db\":0.0}"
cat > "$a/mix.json" <<EOF
{"schema":1,"start":0,"length":$frames,
"clips":[
{"file":"$a/music.wav","bus":"music","at":0,"first":0,"length":$frames,"gain_db":0.0,"fade_in_ms":20.0,"fade_out_ms":600.0},
{"file":"$a/foley.wav","bus":"foley","at":0,"first":0,"length":$frames,"gain_db":7.0,"fade_in_ms":5.0,"fade_out_ms":600.0}],
"level_voice":false,"voice_gain":[],"music_gain":[$hush],"foley_gain":[$hush],
"music_duck":{"depth_db":0.0,"lookahead_ms":8.0,"attack_ms":6.0,"release_ms":130.0,"thresh_db":-34.0},
"foley_duck":{"depth_db":0.0,"lookahead_ms":8.0,"attack_ms":6.0,"release_ms":130.0,"thresh_db":-34.0},
"voice_send":0.0,"music_send":0.12,"foley_send":0.30,
"reverb":{"decay_s":2.8,"predelay_ms":28.0,"damp":0.6,"size":1.0,"early_level":0.28,"input_hpf_hz":70.0,"lf_ratio":1.1,"lf_xover_hz":240.0,"mod_depth":-1.0,"return_db":-2.0,"tail_s":0.0,"flush_tail":false},
"impulse":"","early_reflections":0.0,"target_lufs":-14.0,"ceiling_dbtp":-1.6}
EOF
"$synth" mix check "$a/mix.json" > "$a/mix.check.json"
"$synth" mix print "$a/mix.json" "$a/mix" > "$a/mix.print.json"
ffmpeg -v error -nostdin -y -i "$a/mix/master-24.wav" -af "afade=t=out:st=$(echo "$END - 0.25" | bc):d=0.25" -c:a pcm_s24le "$out"
"$synth" mix meter "$out"
