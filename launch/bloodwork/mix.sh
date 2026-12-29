#!/bin/sh
set -eu
cd "$(dirname "$0")/../../out/bloodwork"
# An original two-note drone, bowed metal, paired heart knocks and door impacts.
ffmpeg -v error -y -i picture.mp4 -i 0.wav -i 1.wav -i 2.wav -i 3.wav -i 4.wav -i 5.wav -i 6.wav \
 -f lavfi -i "aevalsrc='0.21*sin(2*PI*48*t+1.3*sin(1.3*t))+0.1*sin(2*PI*96.42*t)+0.09*sin(2*PI*72*t+0.8*sin(1.9*t))+0.045*sin(2*PI*145*t)*sin(0.51*t)+0.045*sin(2*PI*287.5*t+2*sin(2.1*t))*(0.4+0.6*sin(1.01*t))':s=48000:d=29" \
 -f lavfi -i "aevalsrc='0.58*sin(2*PI*66*t)*exp(-24*mod(t,0.96))+0.34*sin(2*PI*82*t)*exp(-28*mod(t+0.77,0.96))':s=48000:d=29" \
 -f lavfi -i 'anoisesrc=color=brown:amplitude=0.7:duration=29:sample_rate=48000:seed=632' \
 -f lavfi -i "aevalsrc='exp(-2.8*t)*(0.8*sin(2*PI*42*t-11*exp(-30*t))+0.3*sin(2*PI*97*t)+0.08*sin(2*PI*564*t))+0.28*exp(-24*t)*(random(0)-0.5)':s=48000:d=2" \
 -filter_complex '
[1:a]aresample=48000,adelay=200:all=1[a];
[2:a]aresample=48000,adelay=3770:all=1[b];
[3:a]aresample=48000,adelay=6600:all=1[c];
[4:a]aresample=48000,adelay=10900:all=1[d];
[5:a]aresample=48000,adelay=15500:all=1[e];
[6:a]aresample=48000,adelay=20400:all=1[f];
[7:a]aresample=48000,adelay=25300:all=1[g];
[a][b][c][d][e][f][g]amix=inputs=7:normalize=0,highpass=f=76,acompressor=threshold=0.09:ratio=2:attack=7:release=100,loudnorm=I=-16:TP=-3:LRA=7,aresample=48000,pan=stereo|c0=c0|c1=c0[voice];
[10:a]asplit=2[wind][steel];
[wind]lowpass=f=280,volume=0.52[air];
[steel]bandpass=f=830:w=65,afade=t=in:st=8:d=2.6,afade=t=out:st=11:d=2,volume=1.6[creak];
[11:a]asplit=4[k1][k2][k3][k4];
[k1]adelay=5510:all=1[l1];
[k2]adelay=9770:all=1[l2];
[k3]adelay=18300:all=1[l3];
[k4]adelay=25030:all=1[l4];
[8:a][9:a][air][creak][l1][l2][l3][l4]amix=inputs=8:normalize=0,aecho=0.74:0.7:89|231|471:0.31|0.21|0.16,loudnorm=I=-24:TP=-5:LRA=9,aresample=48000,pan=stereo|c0=c0|c1=c0,afade=t=in:d=0.23,afade=t=out:st=27.3:d=1.66[bed];
[voice][bed]amix=inputs=2:normalize=0,loudnorm=I=-15:TP=-1.8:LRA=9,aresample=48000,atrim=end=29[mix]' \
 -map 0:v -map '[mix]' -c:v copy -c:a aac -b:a 224k -movflags +faststart Bloodwork.mp4
