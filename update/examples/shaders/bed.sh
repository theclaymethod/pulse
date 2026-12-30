#!/bin/sh
# Writes bed.m4a beside this script: 34 s at 120 beats a minute, so a beat is 15 frames and a kick lands every 30.
set -eu
cd "$(dirname "$0")"
T=34
R=48000
note() { echo "if(eq(mod(floor(t/4),4),0),$1,if(eq(mod(floor(t/4),4),1),$2,if(eq(mod(floor(t/4),4),2),$3,$4)))"; }
ROOT=$(note 110.00 87.31 130.81 98.00)
THIRD=$(note 261.63 220.00 329.63 246.94)
FIFTH=$(note 329.63 261.63 392.00 293.66)
TOP=$(note 392.00 349.23 493.88 392.00)
PICK="if(eq(mod(floor(t*4),4),0),$THIRD,if(eq(mod(floor(t*4),4),1),$FIFTH,if(eq(mod(floor(t*4),4),2),$TOP,$FIFTH)))"
ffmpeg -v error -y \
  -f lavfi -i "aevalsrc='0.9*sin(2*PI*(46*mod(t,1)+5.5*(1-exp(-26*mod(t,1)))))*exp(-6.5*mod(t,1))':d=$T:s=$R" \
  -f lavfi -i "aevalsrc='(0.30*sin(2*PI*($ROOT)*t)+0.16*sin(2*PI*($THIRD)*t)+0.14*sin(2*PI*($FIFTH)*t)+0.10*sin(2*PI*($TOP)*t))*(0.8+0.2*sin(2*PI*0.25*t))':d=$T:s=$R" \
  -f lavfi -i "aevalsrc='0.22*sin(2*PI*2*($PICK)*t)*exp(-11*mod(t,0.25))':d=$T:s=$R" \
  -f lavfi -i "anoisesrc=seed=7:d=$T:r=$R:color=white" \
  -filter_complex "[1:a]lowpass=f=1800,aecho=0.6:0.5:180:0.25[pad];[2:a]aecho=0.7:0.6:250|375:0.3|0.2[pick];[3:a]highpass=f=7000,volume='0.10*exp(-38*mod(t+0.25,0.5))':eval=frame[hat];[0:a][pad][pick][hat]amix=inputs=4:normalize=0,afade=t=in:d=0.4,afade=t=out:st=$((T-2)):d=2,alimiter=limit=0.89,aformat=channel_layouts=stereo[out]" \
  -map "[out]" -c:a aac -b:a 96k bed.m4a
