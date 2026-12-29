#!/bin/sh
# Synthesises the score and foley with ffmpeg alone and mixes them on the picture's clock.
# No voice. Every cue time below is a picture event in seconds from the first frame.
# usage: audio.sh OUT.wav
set -eu
cd "$(dirname "$0")"
root=$(cd ../../.. && pwd)
a=$root/.scratch/v5/build/audio
out=$1
mkdir -p "$a"
ff() { ffmpeg -v error -y "$@"; }

# name seconds expression [filters]
gen() { ff -f lavfi -i "aevalsrc='$3':s=48000:d=$2" -af "${4:-anull}" -ac 1 -c:a pcm_s24le "$a/$1.wav"; }
# name seconds seed filters, from pink noise
air() { ff -f lavfi -i "anoisesrc=color=pink:duration=$2:sample_rate=48000:seed=$3:amplitude=1" -af "$4" -ac 1 -c:a pcm_s24le "$a/$1.wav"; }
# Phase of a sine falling from f0 to f1 at rate k.
drop() { echo "2*PI*($2*t+($1-$2)*(1-exp(-$3*t))/$3)"; }
saw() { echo "(2*mod($1*t+$2,1)-1)"; }

gen lub 0.5 "0.9*exp(-13*t)*sin($(drop 95 48 28))+0.15*exp(-90*t)*sin(2*PI*190*t)"
gen dub 0.6 "1.0*exp(-10*t)*sin($(drop 120 56 26))+0.12*exp(-80*t)*sin(2*PI*230*t)"
gen boom 2.4 "exp(-2.4*t)*sin($(drop 150 38 18))+0.5*exp(-38*t)*(random(0)-0.5)" "lowpass=f=900"
gen deep 2.6 "0.9*exp(-1.5*t)*sin($(drop 70 33 9))" "lowpass=f=300"
gen taiko 1.7 "exp(-3.1*t)*sin($(drop 118 43 15))+0.75*exp(-30*t)*(random(0)-0.5)+0.3*exp(-9*t)*sin(2*PI*86*t)" "lowpass=f=700"
gen kick 0.45 "exp(-9*t)*sin($(drop 135 46 32))+0.2*exp(-200*t)*(random(0)-0.5)" "lowpass=f=1600"
gen hat 0.09 "exp(-130*t)*(random(0)-0.5)" "highpass=f=6500"
gen tick 0.25 "0.8*exp(-30*t)*sin($(drop 96 62 30))+0.28*exp(-90*t)*sin(2*PI*880*t)"
gen key 0.07 "exp(-260*t)*(random(0)-0.5)+0.5*exp(-120*t)*sin(2*PI*210*t)" "highpass=f=150,lowpass=f=7000"
gen enter 0.2 "exp(-110*t)*(random(0)-0.5)+0.9*exp(-55*t)*sin(2*PI*138*t)+0.2*exp(-70*t)*sin(2*PI*1240*t)" "lowpass=f=6000"
gen laser 0.8 "exp(-7*t)*(1-exp(-400*t))*(0.7*sin($(drop 5200 260 9))+0.3*sin($(drop 7800 390 9)))+0.22*exp(-10*t)*(random(0)-0.5)" "highpass=f=180,flanger=delay=2:depth=3:speed=1.4"
gen wipe 0.42 "exp(-9*t)*(1-exp(-500*t))*(0.6*sin($(drop 4200 420 11))+0.3*sin($(drop 6400 610 11)))+0.3*exp(-14*t)*(random(0)-0.5)" "highpass=f=240,flanger=delay=2:depth=2:speed=1.8"
# Glass landing on glass: pings at 38 a second, each at its own pitch, thinning out.
gen shards 1.15 "(1-exp(-60*t))*exp(-2.4*t)*(0.55+0.45*sin(floor(t*38)*78.233))*(0.5*exp(-70*mod(t,1/38))*sin(2*PI*(2100+1500*sin(floor(t*38)*12.9898))*mod(t,1/38))+0.35*exp(-110*mod(t,1/38))*sin(2*PI*(4600+1900*sin(floor(t*38)*4.1414))*mod(t,1/38))+0.18*exp(-160*mod(t,1/38))*(random(0)-0.5))" "highpass=f=500"
gen buzzer 0.62 "(1-exp(-300*t))*exp(-30*max(t-0.44,0))*(0.5*sgn(sin(2*PI*58*t))+0.35*sgn(sin(2*PI*87.3*t))+0.2*sgn(sin(2*PI*116.5*t)))*(0.55+0.45*sgn(sin(2*PI*31*t)))" "acrusher=bits=6:mix=0.6,lowpass=f=3800,highpass=f=40"
gen crack 0.9 "0.9*exp(-70*t)*(random(0)-0.5)+0.3*exp(-35*t)*sin(2*PI*3120*t)+0.2*exp(-45*t)*sin(2*PI*4730*t)+0.25*exp(-28*t)*sin(2*PI*1870*t)+0.9*exp(-14*t)*sin($(drop 110 52 20))+0.25*exp(-6*t)*(random(1)-0.5)*gt(random(2),0.985)"
gen lock 1.9 "0.6*exp(-150*t)*(random(0)-0.5)+0.16*exp(-9*t)*sin(2*PI*1180*t)+0.12*exp(-12*t)*sin(2*PI*1773*t)+0.08*exp(-16*t)*sin(2*PI*2954*t)+exp(-2.6*t)*(0.24*sin(2*PI*293.66*t)+0.2*sin(2*PI*440*t)+0.15*sin(2*PI*739.99*t)+0.1*sin(2*PI*587.33*t))"
gen clunk 0.9 "0.8*exp(-120*t)*(random(0)-0.5)+0.9*exp(-18*t)*sin($(drop 180 74 30))+0.2*exp(-14*t)*sin(2*PI*1320*t)+0.14*exp(-18*t)*sin(2*PI*2210*t)" "lowpass=f=6000"
gen whirr 2.2 "(0.30*sin(2*PI*62*t)+0.2*sin(2*PI*124*t+0.6*sin(2*PI*31*t))+0.12*sin(2*PI*186*t)+0.06*sin(2*PI*496*t))*(0.72+0.28*sin(2*PI*12*t))" "lowpass=f=1400,afade=t=in:d=0.08,afade=t=out:st=2.08:d=0.12"
gen whirrup 0.42 "(0.34*sin(2*PI*(62*t+95*t*t))+0.22*sin(2*PI*(124*t+190*t*t))+0.12*sin(2*PI*(186*t+285*t*t)))*(0.72+0.28*sin(2*PI*(12*t+30*t*t)))*(1+1.2*t)" "lowpass=f=2600"
gen tense 1.25 "0.10*sin(2*PI*1975*t)+0.10*sin(2*PI*1990*t)+0.5*sin(2*PI*39*t)*(0.6+0.4*sin(2*PI*3.1*t))" "afade=t=in:d=0.25,afade=t=out:st=1.0:d=0.25"
gen swarm 2.6 "0.05*sin(2*PI*1830*t)*(0.5+0.5*sin(2*PI*7.1*t))+0.05*sin(2*PI*2240*t)*(0.5+0.5*sin(2*PI*9.3*t))+0.04*sin(2*PI*2710*t)*(0.5+0.5*sin(2*PI*11.7*t))+0.04*sin(2*PI*3180*t)*(0.5+0.5*sin(2*PI*13.9*t))+0.03*sin(2*PI*3620*t)*(0.5+0.5*sin(2*PI*17.3*t))+0.05*(random(0)-0.5)" "bandpass=f=2600:width_type=h:w=2600,afade=t=in:d=2.0:curve=qsin"
gen glide 0.56 "0.5*(t/0.56)*(t/0.56)*(sin(2*PI*(110*t+98*t*t))+0.4*sin(2*PI*(220*t+196*t*t)))" "afade=t=out:st=0.5:d=0.06"
gen drone 40 "0.5*sin(2*PI*36.71*t+1.2*sin(2*PI*0.13*t))+0.34*sin(2*PI*73.42*t+0.9*sin(0.7*t))+0.16*sin(2*PI*110*t+0.7*sin(1.1*t))*(0.6+0.4*sin(0.53*t))+0.1*sin(2*PI*146.83*t)*(0.5+0.5*sin(0.9*t))+0.05*sin(2*PI*220.3*t)*sin(2*PI*0.31*t)" "lowpass=f=600"

air whoosh 0.5 11 "bandpass=f=1100:width_type=h:w=1500,aphaser=speed=2,volume='pow(sin(PI*t/0.5),2)':eval=frame"
air zip 0.3 12 "bandpass=f=3200:width_type=h:w=3000,volume='pow(sin(PI*t/0.3),2)':eval=frame"
air push 1.5 13 "bandpass=f=700:width_type=h:w=900,aphaser=speed=0.6,volume='pow(t/1.5,2)*(1-pow(t/1.5,12))':eval=frame"
air riser 1.0 14 "highpass=f=500,volume='pow(t/1.0,2.5)':eval=frame"
air rise6 0.6 15 "highpass=f=700,volume='pow(t/0.6,2.5)':eval=frame"
air surge 0.62 16 "bandpass=f=2800:width_type=h:w=2600,volume='pow(t/0.62,1.5)*(0.5+0.5*gt(sin(2*PI*53*t),0))':eval=frame"

# name seconds frequency
tom() { gen "$1" 0.6 "exp(-8*t)*sin($(drop "$(echo "$3*1.7" | bc -l)" "$3" 30))+0.2*exp(-160*t)*(random(0)-0.5)" "lowpass=f=2400"; }
tom tom1 0.6 98; tom tom2 0.6 110; tom tom3 0.6 123.47; tom tom4 0.6 146.83
tom tom5 0.6 146.83; tom tom6 0.6 164.81; tom tom7 0.6 196; tom tom8 0.6 220

# A short plucked bass: two saws an octave apart through a closing filter.
bass() { gen "$1" 0.38 "(1-exp(-300*t))*exp(-7*t)*(0.5*$(saw "$2" 0)+0.35*$(saw "$(echo "$2*2.006" | bc -l)" 0.3)+0.7*sin(2*PI*$2*t))" "lowpass=f=620,lowpass=f=900"; }
bass bassd 73.42; bass bassf 87.31; bass bassg 98; bass bassa 110; bass bassb 58.27
gen fall 0.95 "0.6*(1-exp(-30*t))*exp(-0.6*t)*(sin($(drop 880 70 3.2))+0.35*sin($(drop 1327 105 3.2)))" "afade=t=out:st=0.8:d=0.15,lowpass=f=3000"

# Typing: a burst of clicks about 21 a second for the given time.
keys() {
    gen "$1" "$2" "(0.6+0.4*abs(sin(floor(t/0.047)*12.9898)))*(exp(-240*mod(t,0.047))*(random(0)-0.5)+0.5*exp(-110*mod(t,0.047))*sin(2*PI*(190+60*abs(sin(floor(t/0.047)*7.1)))*mod(t,0.047)))" "highpass=f=150,lowpass=f=7000"
}
keys keys1 0.5; keys keys2 0.92; keys keys3 0.55; keys keys4 0.54; keys keys5 0.53; keys keys6 0.51; keys keysfast 0.32

# Voices: two detuned saws each with vibrato, summed, then shaped by vowel formants.
voices() {
    e=""; i=0
    for f in "$@"; do
        v=$(echo "$f*0.000145" | bc -l)
        e="$e+$(saw "$f" "$v*sin(34.5*t+$i)")+$(saw "$f*1.004" "$v*sin(31.1*t+$i+1)")"
        i=$((i + 2))
    done
    echo "(${e#+})"
}
# name seconds decay frequencies...
choir() {
    name=$1; dur=$2; decay=$3; shift 3
    gen "$name" "$dur" "0.1*(1-exp(-9*t))*exp(-$decay*t)*$(voices "$@")" \
        "asplit=4[p][q][r][s];[p]bandpass=f=700:width_type=h:w=170[p1];[q]bandpass=f=1150:width_type=h:w=210[q1];[r]bandpass=f=2700:width_type=h:w=420[r1];[s]lowpass=f=420[s1];[p1][q1][r1][s1]amix=inputs=4:normalize=0:weights='1 0.7 0.4 0.45',lowpass=f=5200"
}
# name seconds decay frequencies...
brass() {
    name=$1; dur=$2; decay=$3; shift 3
    gen "$name" "$dur" "0.12*(1-exp(-60*t))*exp(-$decay*t)*(1+0.08*sin(2*PI*27*t))*$(voices "$@")" "lowpass=f=1900,lowpass=f=2600,highpass=f=50"
}
choir choir_dm 3.2 1.1 146.83 174.61 220 293.66 349.23 440
choir choir_bb 3.2 1.1 116.54 146.83 174.61 233.08 293.66 349.23
choir choir_f 3.0 1.3 174.61 220 261.63 349.23 440 523.25
choir choir_gm 3.0 1.3 196 233.08 293.66 392 466.16 587.33
choir choir_a 3.4 1.0 220 277.18 329.63 440 554.37 659.25
choir choir_d 2.6 1.2 146.83 185 220 293.66 369.99 440
choir choir_end 4.4 0.6 73.42 110 146.83 220 293.66 349.23
brass brass_d 2.4 1.9 73.42 110 146.83 174.61 220
brass brass_bb 2.4 1.9 58.27 116.54 146.83 174.61 233.08
brass brass_a 2.6 1.6 55 110 164.81 220 277.18

# Reverb impulse: decaying stereo noise.
ff -f lavfi -i "anoisesrc=color=white:duration=2.6:sample_rate=48000:seed=71" -f lavfi -i "anoisesrc=color=white:duration=2.6:sample_rate=48000:seed=72" \
   -filter_complex "[0][1]join=inputs=2:channel_layout=stereo,highpass=f=220,lowpass=f=5200,volume='exp(-2.5*t)':eval=frame,afade=t=in:d=0.012" -c:a pcm_s24le "$a/ir.wav"

dry=$a/dry.list; wet=$a/wet.list; end=$a/end.list
: > "$dry"; : > "$wet"; : > "$end"
# file seconds gain [reverb send]
put() { echo "$1 $2 $3" >> "$dry"; if [ $# -gt 3 ]; then echo "$1 $2 $4" >> "$wet"; fi; }
fin() { echo "$1 $2 $3" >> "$end"; }

# 1. Hook, 0 s: heartbeat, the diffs swarming, laser.
put lub 0.00 0.75; put dub 0.28 0.8; put lub 0.80 0.85; put dub 1.08 0.9
put lub 1.60 0.95; put dub 1.88 1.0; put lub 2.40 1.05; put dub 2.68 1.1
put enter 0.50 0.4; put deep 1.70 0.5
put swarm 0.50 0.9; put riser 2.20 0.5; put laser 2.80 0.85 0.5
# 2. Title, 3.2 s.
put boom 3.20 1.0; put brass_d 3.20 0.9 0.6; put choir_dm 3.20 0.8 0.9
put deep 3.60 0.8; put tick 3.60 0.7; put tick 4.40 0.7; put rise6 4.60 0.6
# 3. The script and its film, 5.2 to 12.0 s. A tom and a key press on every card, a laser on every change of theme.
for t in 5.2 5.6 6.0 6.4 6.8 7.2 7.6 8.0 8.4 8.8 9.2 9.6 10.0 10.4 10.8 11.2 11.6; do put kick "$t" 0.72; done
for t in 5.4 5.8 6.2 6.6 7.0 7.4 7.8 8.2 8.6 9.0 9.4 9.8 10.2 10.6 11.0 11.4 11.8; do put hat "$t" 0.34; done
put bassd 5.2 0.55; put bassd 5.6 0.4; put bassf 5.8 0.4; put bassd 6.0 0.55; put bassf 6.4 0.5; put bassf 6.8 0.4; put bassf 7.0 0.4; put bassb 7.2 0.6
put bassb 7.6 0.55; put bassb 8.0 0.4; put bassd 8.2 0.4; put bassd 8.4 0.45; put bassd 8.8 0.55; put bassg 9.2 0.5; put bassg 9.6 0.4; put bassa 9.8 0.4
put bassa 10.0 0.55; put bassd 10.4 0.6; put bassd 10.8 0.45; put bassf 11.0 0.4; put bassa 11.2 0.55; put bassa 11.6 0.5
put boom 5.20 0.55; put zip 5.20 0.6; put tom1 5.20 0.7 0.2; put keys3 5.22 0.6; put enter 5.92 0.8
put tom2 6.40 0.8 0.2; put enter 6.41 0.7; put tom3 7.60 0.8 0.2; put enter 7.61 0.7
put tom4 9.20 0.8 0.2; put enter 9.21 0.7; put tom5 10.40 0.9 0.3; put clunk 10.42 0.6 0.3; put boom 10.40 0.4
for t in 6.0 7.2 8.8 10.0; do put wipe "$t" 0.55 0.3; done
put wipe 11.20 0.75 0.5; put lock 11.46 0.55 0.5; put whoosh 8.42 0.4; put clunk 8.64 0.4 0.2; put choir_bb 10.40 0.35 0.6; put rise6 11.40 0.6
# 4. The stack, 12.0 s. A tom for each agent and a drum for each layer. The camera leaves at 14.5 and the veins land at 15.6.
put boom 12.00 0.9; put dub 12.00 0.9; put choir_dm 12.00 0.4 0.6
for t in 12.0 12.4 12.8 13.2 13.6 14.0 14.4 14.8 15.2 15.6 16.0 16.4 16.8 17.2 17.6 18.0 18.4; do put kick "$t" 0.72; done
for t in 12.2 12.6 13.0 13.4 13.8 14.2 14.6 15.0 15.4 15.8 16.2 16.6 17.0 17.4 17.8 18.2 18.6; do put hat "$t" 0.3; done
put tom1 12.42 0.6 0.2; put tom2 12.50 0.6 0.2; put tom3 12.58 0.6 0.2; put tom4 12.66 0.6 0.2
put taiko 12.80 0.75 0.3; put zip 12.65 0.5; put bassd 12.8 0.6; put tom5 12.80 0.6 0.2
put taiko 13.20 0.8 0.3; put zip 13.05 0.5; put bassf 13.2 0.6; put tom6 13.20 0.6 0.2
put taiko 13.60 0.9 0.3; put zip 13.45 0.5; put bassg 13.6 0.6; put tom7 13.60 0.6 0.2; put keysfast 13.66 0.5
put bassa 14.0 0.5; put bassb 14.4 0.5; put bassb 14.8 0.5; put bassa 15.2 0.5; put push 14.10 0.9; put surge 14.98 0.7; put rise6 15.02 0.6; put riser 14.60 0.4
put boom 15.60 1.0; put choir_d 15.60 0.9 1.0; put lub 15.60 0.9; put dub 15.88 0.9; put shards 15.50 0.9 0.7; put taiko 15.60 0.8 0.4; put surge 15.80 0.35
put bassd 16.0 0.5; put bassd 16.4 0.45; put lub 16.40 0.85; put dub 16.68 0.9; put bassf 16.8 0.45; put choir_f 16.80 0.5 0.8
put bassg 17.2 0.5; put lub 17.20 0.85; put dub 17.48 0.9; put bassa 17.6 0.5; put choir_gm 17.60 0.4 0.8; put lub 18.00 0.8; put dub 18.28 0.85; put bassa 18.0 0.5; put bassa 18.4 0.5; put rise6 18.20 0.6
# 5. The 3D rig, 18.8 s.
for t in 18.8 19.2 19.6 20.0 20.4 20.8; do put kick "$t" 0.75; done
for t in 19.0 19.4 19.8 20.2 20.6 21.0; do put hat "$t" 0.36; done
put bassg 18.8 0.6; put bassg 19.2 0.4; put bassg 19.6 0.5; put bassf 20.0 0.4; put bassf 20.4 0.5; put bassa 20.8 0.5
put boom 18.80 0.8; put keysfast 18.82 0.5; put enter 19.20 0.8; put whirr 18.80 0.45; put choir_gm 19.20 0.55 0.8; put surge 19.10 0.45; put rise6 20.60 0.6
# 6. The check, 21.2 s: run, break, freeze, fix.
put boom 21.20 1.0; put brass_bb 21.20 0.9 0.6; put choir_bb 21.20 0.8 0.9
put whirr 21.60 0.5; put keys5 22.00 0.55; put enter 22.58 0.7; put whirrup 22.60 0.7
put buzzer 23.00 0.9 0.25; put deep 23.00 0.7; put tense 23.00 0.5
put enter 24.20 0.55; put key 24.40 0.9
put clunk 24.60 0.9 0.4; put whirr 24.62 0.4; put lock 25.00 0.7 0.7; put choir_d 25.00 0.8 0.9; put rise6 25.40 0.6
# 7. The race, 26.0 s. Both start at 26.3 and Pulse finishes at 28.8.
for t in 26.0 26.4 26.8 27.2 27.6 28.0 28.4 28.8 29.2; do put kick "$t" 0.78; done
for t in 26.2 26.4 26.6 26.8 27.0 27.2 27.4 27.6 27.8 28.0 28.2 28.4 28.6 28.7 28.8; do put hat "$t" 0.36; done
put bassd 26.0 0.55; put bassd 26.4 0.5; put bassd 26.8 0.5; put bassf 27.2 0.5; put bassf 27.6 0.5; put bassg 28.0 0.5; put bassa 28.4 0.55
put boom 26.00 0.7; put zip 26.00 0.6; put enter 26.30 0.8; put whirrup 26.32 0.4; put push 27.30 0.8
put lock 28.80 1.0 0.8; put clunk 28.80 0.6 0.3; put choir_d 28.80 0.6 0.8; put boom 28.80 0.5; put rise6 29.00 0.7
# 8. The three figures, 29.6 s, the chord climbing.
put boom 29.60 1.0; put brass_d 29.60 0.9 0.6; put choir_dm 29.60 0.7 0.9
put taiko 30.00 1.1 0.3; put boom 30.00 0.6; put choir_dm 30.00 0.65 0.9
put taiko 30.80 1.1 0.3; put boom 30.80 0.6; put choir_gm 30.80 0.75 0.9
put taiko 31.60 1.25 0.35; put boom 31.60 0.7; put choir_a 31.60 0.9 1.0; put brass_a 31.60 0.8 0.6
put lub 32.80 0.6; put dub 33.08 0.6
# 9. After the silence, 34.0 s: the line, the wordmark, one slow heartbeat.
fin glide 34.26 0.5
fin choir_end 34.80 1.0; fin deep 34.80 0.9; fin lub 34.80 0.9; fin dub 35.08 1.0
fin lub 36.20 0.55; fin dub 36.50 0.6; fin lub 37.60 0.35; fin dub 37.90 0.4

# list out.wav [reverb gain]: sums a cue list, with its reverb when a gain is given.
mixdown() {
    inputs=""; graph=""; pads=""; n=0
    while read -r file at gain; do
        inputs="$inputs -i $a/$file.wav"
        ms=$(printf '%.0f' "$(echo "$at*1000" | bc -l)")
        graph="$graph[$n:a]adelay=$ms:all=1,volume=$gain[c$n];"
        pads="$pads[c$n]"
        n=$((n + 1))
    done < "$1"
    # shellcheck disable=SC2086
    ff $inputs -filter_complex "$graph${pads}amix=inputs=$n:normalize=0:duration=longest,apad=whole_dur=38.8,atrim=0:38.8" -c:a pcm_s24le "$2"
}
mixdown "$dry" "$a/dry.wav"
mixdown "$wet" "$a/send.wav"
mixdown "$end" "$a/close.wav"

# The bed runs from the title to the silence and thins out for the freeze.
bed="volume='0.14*min(1,max(0,(t-3.6)/0.4))*(1-0.75*between(t,23.0,24.6))*lt(t,34)':eval=frame"
ff -i "$a/dry.wav" -i "$a/send.wav" -i "$a/ir.wav" -i "$a/drone.wav" -i "$a/close.wav" -filter_complex "
[0:a]pan=stereo|c0=c0|c1=c0[d];
[1:a]pan=stereo|c0=c0|c1=c0[s];[s][2:a]afir=dry=0:wet=10,volume=0.5[w];
[3:a]$bed,pan=stereo|c0=c0|c1=c0[b];
[d][w][b]amix=inputs=3:normalize=0,afade=t=out:st=33.97:d=0.03,volume=0:enable='gte(t,34)'[body];
[4:a]pan=stereo|c0=c0|c1=c0,asplit[e][es];[es][2:a]afir=dry=0:wet=10,volume=0.6[ew];
[e][ew]amix=inputs=2:normalize=0,afade=t=out:st=37.6:d=1.1[tail];
[body][tail]amix=inputs=2:normalize=0,highpass=f=26,acompressor=threshold=0.3:ratio=3:attack=4:release=140,atrim=0:38.8[mix]" \
   -map '[mix]' -c:a pcm_s24le "$a/premaster.wav"

# Set the programme loudness, limit, and check where it landed.
loud() { ffmpeg -hide_banner -nostats -i "$1" -af ebur128=peak=true -f null - 2>&1 | awk '/Integrated loudness:/{f=1} f&&/I:/{print $2; exit}'; }
target=${LUFS:--14.5}
gain=$(echo "$target - ($(loud "$a/premaster.wav"))" | bc -l)
ff -i "$a/premaster.wav" -af "volume=${gain}dB,alimiter=limit=0.8:level=false:attack=3:release=80" -c:a pcm_s24le "$a/pass1.wav"
trim=$(echo "$target - ($(loud "$a/pass1.wav"))" | bc -l)
ff -i "$a/pass1.wav" -af "volume=${trim}dB,alimiter=limit=0.8:level=false:attack=3:release=80" -ar 48000 -c:a pcm_s24le "$out"
