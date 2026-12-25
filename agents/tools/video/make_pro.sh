#!/bin/zsh
# The working-professionals film: pro.html intro (0–11.5) + professional.html (0.3–22.6) + report-professional.html (6.6–10.4, 13.4–19.0) + pro.html outro (12.6–20.3) → 52.0 s
set -e
cd "$(dirname "$0")"
export PATH="/usr/local/bin:$PATH"
FF=$(sv/bin/python -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())")
DUR=52.0
if [ ! -d proframes ] || [ "$(ls proframes | wc -l | tr -d ' ')" -lt 609 ]; then
  rm -rf proframes; node render.js --page pro.html --w 1080 --h 1920 --out proframes --fps 30 --from 0 --to 609 --events proevents.json
fi
if [ ! -d prframes ] || [ "$(ls prframes | wc -l | tr -d ' ')" -lt 678 ]; then
  rm -rf prframes; node render.js --page professional.html --w 1080 --h 1920 --out prframes --fps 30 --from 0 --to 678 --events prevents.json
fi
if [ ! -d rpframes ] || [ "$(ls rpframes | wc -l | tr -d ' ')" -lt 372 ]; then
  rm -rf rpframes; node render.js --page report-professional.html --w 1080 --h 1920 --out rpframes --fps 30 --from 198 --to 570 --events rpevents.json
fi
sv/bin/python - <<'PY'
import json
a=json.load(open('proevents.json')); b=json.load(open('prevents.json')); c=json.load(open('rpevents.json')); out=[]
for e in a:
    t=e['t']
    if t<12.6: out.append(dict(e, t=round(t,4)))
    elif t<20.3: out.append(dict(e, t=round(t+31.7,4)))
for e in b:
    t=e['t']
    if 0.3<=t<22.6: out.append(dict(e, t=round(t+12.3,4)))
for e in c:
    t=e['t']
    if 6.6<=t<10.4: out.append(dict(e, t=round(t+28.3,4)))
    elif 13.4<=t<19.0: out.append(dict(e, t=round(t+25.3,4)))
json.dump(out,open('proall.json','w')); print('events', len(out))
PY
A3_START=12.6 A3_BUILD=16.6 A3_DROP=25.85 A3_END=47.0 A3_LOCKUP=48.8 sv/bin/python audio3.py proall.json $DUR pro_bed.wav
sv/bin/python vo_mix.py pro_vo.json pro_bed.wav pro_audio.wav
"$FF" -y -loglevel error \
  -framerate 30 -start_number 0   -i proframes/f_%04d.png \
  -framerate 30 -start_number 9   -i prframes/f_%04d.png \
  -framerate 30 -start_number 198 -i rpframes/f_%04d.png \
  -framerate 30 -start_number 402 -i rpframes/f_%04d.png \
  -framerate 30 -start_number 378 -i proframes/f_%04d.png \
  -i pro_audio.wav \
  -filter_complex "[0:v]trim=end_frame=378,setpts=PTS-STARTPTS[s0];[1:v]trim=end_frame=669,setpts=PTS-STARTPTS,fade=t=in:st=0:d=0.25[s1];[2:v]trim=end_frame=114,setpts=PTS-STARTPTS,fade=t=in:st=0:d=0.25[s2];[3:v]trim=end_frame=168,setpts=PTS-STARTPTS[s3];[4:v]trim=end_frame=231,setpts=PTS-STARTPTS,fade=t=in:st=0:d=0.2[s4];[s0][s1][s2][s3][s4]concat=n=5:v=1:a=0,format=yuv420p[v]" \
  -map "[v]" -map 5:a -c:v libx264 -preset slow -crf 17 -profile:v high -level 4.1 -movflags +faststart -c:a aac -b:a 192k -shortest -r 30 \
  feelivate-professionals-9x16.mp4
ls -la feelivate-professionals-9x16.mp4
