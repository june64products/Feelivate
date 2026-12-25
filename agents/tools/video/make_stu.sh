#!/bin/zsh
# The students film: stu.html intro (0–11.5) + student.html (0.3–22.6) + report-student.html (6.6–10.4, 13.4–19.0) + stu.html outro (12.6–20.3) → 52.0 s
set -e
cd "$(dirname "$0")"
export PATH="/usr/local/bin:$PATH"
FF=$(sv/bin/python -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())")
DUR=52.0
if [ ! -d stuframes ] || [ "$(ls stuframes | wc -l | tr -d ' ')" -lt 609 ]; then
  rm -rf stuframes; node render.js --page stu.html --w 1080 --h 1920 --out stuframes --fps 30 --from 0 --to 609 --events stuevents.json
fi
if [ ! -d stframes ] || [ "$(ls stframes | wc -l | tr -d ' ')" -lt 678 ]; then
  rm -rf stframes; node render.js --page student.html --w 1080 --h 1920 --out stframes --fps 30 --from 0 --to 678 --events stevents.json
fi
if [ ! -d rsframes ] || [ "$(ls rsframes | wc -l | tr -d ' ')" -lt 372 ]; then
  rm -rf rsframes; node render.js --page report-student.html --w 1080 --h 1920 --out rsframes --fps 30 --from 198 --to 570 --events rsevents.json
fi
sv/bin/python - <<'PY'
import json
a=json.load(open('stuevents.json')); b=json.load(open('stevents.json')); c=json.load(open('rsevents.json')); out=[]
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
json.dump(out,open('stuall.json','w')); print('events', len(out))
PY
A3_START=12.6 A3_BUILD=16.6 A3_DROP=25.85 A3_END=47.0 A3_LOCKUP=48.8 sv/bin/python audio3.py stuall.json $DUR stu_bed.wav
sv/bin/python vo_mix.py stu_vo.json stu_bed.wav stu_audio.wav
"$FF" -y -loglevel error \
  -framerate 30 -start_number 0   -i stuframes/f_%04d.png \
  -framerate 30 -start_number 9   -i stframes/f_%04d.png \
  -framerate 30 -start_number 198 -i rsframes/f_%04d.png \
  -framerate 30 -start_number 402 -i rsframes/f_%04d.png \
  -framerate 30 -start_number 378 -i stuframes/f_%04d.png \
  -i stu_audio.wav \
  -filter_complex "[0:v]trim=end_frame=378,setpts=PTS-STARTPTS[s0];[1:v]trim=end_frame=669,setpts=PTS-STARTPTS,fade=t=in:st=0:d=0.25[s1];[2:v]trim=end_frame=114,setpts=PTS-STARTPTS,fade=t=in:st=0:d=0.25[s2];[3:v]trim=end_frame=168,setpts=PTS-STARTPTS[s3];[4:v]trim=end_frame=231,setpts=PTS-STARTPTS,fade=t=in:st=0:d=0.2[s4];[s0][s1][s2][s3][s4]concat=n=5:v=1:a=0,format=yuv420p[v]" \
  -map "[v]" -map 5:a -c:v libx264 -preset slow -crf 17 -profile:v high -level 4.1 -movflags +faststart -c:a aac -b:a 192k -shortest -r 30 \
  feelivate-students-9x16.mp4
ls -la feelivate-students-9x16.mp4
