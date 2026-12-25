#!/bin/zsh
# The fitness film: fit.html intro (0–12) + fitness.html (0.3–10.3, 12.1–22.6) + fit.html outro (12–27.0) → 47.5 s
set -e
cd "$(dirname "$0")"
export PATH="/usr/local/bin:$PATH"
FF=$(sv/bin/python -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())")
DUR=47.5
if [ ! -d fitframes ] || [ "$(ls fitframes | wc -l | tr -d ' ')" -lt 810 ]; then
  rm -rf fitframes; node render.js --page fit.html --w 1080 --h 1920 --out fitframes --fps 30 --from 0 --to 810 --events fitevents.json
fi
if [ ! -d fnframes ] || [ "$(ls fnframes | wc -l | tr -d ' ')" -lt 678 ]; then
  rm -rf fnframes; node render.js --page fitness.html --w 1080 --h 1920 --out fnframes --fps 30 --from 0 --to 678 --events fnevents.json
fi
sv/bin/python - <<'PY'
import json
a=json.load(open('fitevents.json')); b=json.load(open('fnevents.json')); out=[]
for e in a:
    t=e['t']
    if t<12.0: out.append(dict(e, t=round(t,4)))
    elif t<26.5: out.append(dict(e, t=round(t+20.5,4)))
for e in b:
    t=e['t']
    if 0.3<=t<10.3: out.append(dict(e, t=round(t+11.7,4)))
    elif 12.1<=t<22.6: out.append(dict(e, t=round(t+9.9,4)))
json.dump(out,open('fitall.json','w')); print('events', len(out))
PY
A3_START=12.0 A3_BUILD=16.3 A3_DROP=23.45 A3_END=42.0 A3_LOCKUP=43.8 sv/bin/python audio3.py fitall.json $DUR fit_bed.wav
sv/bin/python vo_mix.py fit_vo.json fit_bed.wav fit_audio.wav
"$FF" -y -loglevel error \
  -framerate 30 -start_number 0   -i fitframes/f_%04d.png \
  -framerate 30 -start_number 9   -i fnframes/f_%04d.png \
  -framerate 30 -start_number 363 -i fnframes/f_%04d.png \
  -framerate 30 -start_number 360 -i fitframes/f_%04d.png \
  -i fit_audio.wav \
  -filter_complex "[0:v]trim=end_frame=360,setpts=PTS-STARTPTS[s0];[1:v]trim=end_frame=300,setpts=PTS-STARTPTS,fade=t=in:st=0:d=0.25[s1];[2:v]trim=end_frame=315,setpts=PTS-STARTPTS[s2];[3:v]trim=end_frame=450,setpts=PTS-STARTPTS,fade=t=in:st=0:d=0.25[s3];[s0][s1][s2][s3]concat=n=4:v=1:a=0,format=yuv420p[v]" \
  -map "[v]" -map 4:a -c:v libx264 -preset slow -crf 17 -profile:v high -level 4.1 -movflags +faststart -c:a aac -b:a 192k -shortest -r 30 \
  feelivate-fitness-9x16.mp4
ls -la feelivate-fitness-9x16.mp4
