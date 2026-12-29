#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
d=out/pulse-v1/swarm
mkdir -p "$d"
bin/pulse webgpu launch/shaders/titles.wgsl --fps 30 -o "$d/titles.mp4"
bin/pulse update launch/swarm/replay.pulse --backend ffmpeg -o "$d/replay.mp4"
cd "$d"
ffmpeg -y -v error -i titles.mp4 -i open.mp4 -i tour.mp4 -i register.mp4 -i ../row.mp4 -i ../themes/keep-up.mp4 \
 -i 0.wav -i 1.wav -i 2.wav -i 3.wav -i 4.wav -i ../shaders/music.wav -i replay.mp4 \
 -filter_complex '
[0:v]split=4[t1][t2][t3][t4];
[5:v]split=2[m1][m2];
[1:v]fps=30,trim=start_frame=12:end_frame=60,setsar=1,setpts=PTS-STARTPTS[a];
[2:v]fps=30,trim=start_frame=36:end_frame=72,setsar=1,setpts=PTS-STARTPTS[b];
[3:v]fps=30,trim=start_frame=25:end_frame=61,setsar=1,setpts=PTS-STARTPTS[c];
[12:v]trim=end_frame=390,setsar=1,setpts=PTS-STARTPTS[d];
[t1]trim=start_frame=300:end_frame=390,setpts=PTS-STARTPTS,setsar=1[e];
[4:v]trim=start_frame=42:end_frame=102,setpts=PTS-STARTPTS,setsar=1[h];
[t2]trim=start_frame=127:end_frame=135,setpts=PTS-STARTPTS,setsar=1[i];
[m1]trim=start_frame=18:end_frame=123,setpts=PTS-STARTPTS,setsar=1[j];
[t3]trim=start_frame=43:end_frame=50,setpts=PTS-STARTPTS,setsar=1[k];
[m2]trim=start_frame=130:end_frame=137,setpts=PTS-STARTPTS,setsar=1[l];
[t4]trim=start_frame=187:end_frame=300,setpts=PTS-STARTPTS,setsar=1[m];
[a][b][c][d][e][h][i][j][k][l][m]concat=n=11:v=1:a=0,fps=30[v];
[6:a]aresample=48000,adelay=40:all=1[v0];
[7:a]aresample=48000,adelay=4050:all=1[v1];
[8:a]aresample=48000,adelay=10250:all=1[v2];
[9:a]aresample=48000,adelay=17550:all=1[v3];
[10:a]aresample=48000,adelay=26650:all=1[v4];
[v0][v1][v2][v3][v4]amix=inputs=5:normalize=0,loudnorm=I=-16:TP=-3:LRA=8,aresample=48000,pan=stereo|c0=c0|c1=c0[voice];
[11:a]loudnorm=I=-24:TP=-5:LRA=7,aresample=48000,afade=t=out:st=29:d=1[bed];
[voice][bed]amix=inputs=2:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=9,aresample=48000,atrim=end=30[mix]' \
 -map '[v]' -map '[mix]' -c:v libx264 -crf 16 -pix_fmt yuv420p -c:a aac -b:a 224k -movflags +faststart launch.mp4
