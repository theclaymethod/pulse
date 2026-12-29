#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
d=out/pulse-v1/shaders
bin/pulse webgpu launch/shaders/titles.wgsl --fps 30 -o "$d/titles.mp4"
out/pulse-v1/crimson/native/program --sketch --backend ffmpeg -o "$d/sketch.mp4"
cd out/pulse-v1
# 900 frames. Reuse the native Bloodshot geometry, then substitute the two WGSL shots in the theme run.
ffmpeg -y -v error -i shaders/titles.mp4 -i dots.mp4 -i trace.mp4 -i type.mp4 -i row.mp4 -i themes/keep-up.mp4 \
 -i shaders/voice0.wav -i shaders/voice1.wav -i shaders/voice2.wav -i shaders/music.wav -i shaders/sketch.mp4 \
 -filter_complex '
[0:v]split=6[t1][t2][t3][t4][t5][t6];

[5:v]split=2[m1][m2];
[1:v]trim=end_frame=42,crop=1080:1216:0:0,scale=1280:1440,crop=1080:1440,setsar=1,setpts=PTS-STARTPTS[a];
[2:v]trim=end_frame=36,crop=1080:1216:0:0,scale=1280:1440,crop=1080:1440,setsar=1,setpts=PTS-STARTPTS[b];
[3:v]trim=end_frame=42,crop=1080:1216:0:0,scale=1280:1440,crop=1080:1440,setsar=1,setpts=PTS-STARTPTS[c];
[10:v]trim=end_frame=120,setpts=PTS-STARTPTS,setsar=1[d];
[t1]trim=start_frame=300:end_frame=390,setpts=PTS-STARTPTS,setsar=1[e];
[t2]trim=end_frame=90,setpts=PTS-STARTPTS,setsar=1[f];
[t3]trim=start_frame=90:end_frame=180,settb=1/90000,setpts=(PTS-STARTPTS)*4/3,fps=30,setsar=1[g];
[4:v]trim=end_frame=120,setpts=PTS-STARTPTS,setsar=1[h];
[t4]trim=start_frame=127:end_frame=135,setpts=PTS-STARTPTS,setsar=1[i];
[m1]trim=start_frame=18:end_frame=123,setpts=PTS-STARTPTS,setsar=1[j];
[t5]trim=start_frame=43:end_frame=50,setpts=PTS-STARTPTS,setsar=1[k];
[m2]trim=start_frame=130:end_frame=137,setpts=PTS-STARTPTS,setsar=1[l];
[t6]trim=start_frame=187:end_frame=300,setpts=PTS-STARTPTS,setsar=1[m];
[a][b][c][d][e][f][g][h][i][j][k][l][m]concat=n=13:v=1:a=0,fps=30[v];
[6:a]aresample=48000,adelay=110:all=1[v0];
[7:a]aresample=48000,adelay=8200:all=1[v1];
[8:a]aresample=48000,asplit=3[x][y][z];
[x]atrim=end=3.52,adelay=17950:all=1[v2];
[y]atrim=start=3.52:end=5.45,asetpts=PTS-STARTPTS,adelay=21800:all=1[v3];
[z]atrim=start=5.45,asetpts=PTS-STARTPTS,adelay=25800:all=1[v4];
[v0][v1][v2][v3][v4]amix=inputs=5:normalize=0,loudnorm=I=-16:TP=-3:LRA=8,aresample=48000,pan=stereo|c0=c0|c1=c0[voice];
[9:a]loudnorm=I=-24:TP=-5:LRA=7,aresample=48000,afade=t=out:st=29:d=1[bed];
[voice][bed]amix=inputs=2:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=9,aresample=48000,atrim=end=30[mix]' \
 -map '[v]' -map '[mix]' -c:v libx264 -crf 16 -pix_fmt yuv420p -c:a aac -b:a 224k -movflags +faststart shaders/launch.mp4
