#!/bin/zsh
# One audience film from its four generated parts:
#   <n>-io.html (intro 0–12.6, outro 12.6–20.3), <n>-flow.html (0.3–22.6), <n>-report.html (6.6–10.4, 13.4–19.0) → 52.0 s
#   make_aud.sh <name>
set -e
cd "$(dirname "$0")"
export PATH="/usr/local/bin:$PATH"
N=$1; [ -n "$N" ] || { echo "usage: make_aud.sh <name>"; exit 1; }
FF=$(sv/bin/python -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())")
DUR=52.0
# Chrome on this Mac sometimes dies mid-run and render.js still exits 0: count the frames, retry up to three times.
render(){ local page=$1 out=$2 from=$3 to=$4 evf=$5; local need; need=$((to-from)); for i in 1 2 3; do
  local c=$(ls "$out" 2>/dev/null | wc -l | tr -d ' '); if [ "$c" -ge "$need" ] && [ -f "$evf" ]; then return 0; fi
  rm -rf "$out"; node render.js --page "$page" --w 1080 --h 1920 --out "$out" --fps 30 --from $from --to $to --events "$evf" 2>&1 | grep -vE "^frame [0-9]+ " | tail -2; done
  c=$(ls "$out" 2>/dev/null | wc -l | tr -d ' '); [ "$c" -ge "$need" ] || { echo "render failed: $page ($c/$need)"; exit 2; }; }
render "$N-io.html"     "${N}_io" 0   609 "${N}_io.json"
render "$N-flow.html"   "${N}_fl" 0   678 "${N}_fl.json"
render "$N-report.html" "${N}_rp" 198 570 "${N}_rp.json"
sv/bin/python - "$N" <<'PY'
import json, sys
n=sys.argv[1]
a=json.load(open(f'{n}_io.json')); b=json.load(open(f'{n}_fl.json')); c=json.load(open(f'{n}_rp.json')); out=[]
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
json.dump(out,open(f'{n}_all.json','w')); print('events', len(a), len(b), len(c), '->', len(out))
PY
A3_START=12.6 A3_BUILD=16.6 A3_DROP=25.85 A3_END=47.0 A3_LOCKUP=48.8 sv/bin/python audio3.py "${N}_all.json" $DUR "${N}_bed.wav"
# VO=0 renders without voice-over (no ElevenLabs key needed): the bed is the whole track.
if [ "${VO:-1}" = "0" ]; then cp "${N}_bed.wav" "${N}_audio.wav"; else sv/bin/python vo_mix.py "${N}_vo.json" "${N}_bed.wav" "${N}_audio.wav"; fi
"$FF" -y -loglevel error \
  -framerate 30 -start_number 0   -i "${N}_io/f_%04d.png" \
  -framerate 30 -start_number 9   -i "${N}_fl/f_%04d.png" \
  -framerate 30 -start_number 198 -i "${N}_rp/f_%04d.png" \
  -framerate 30 -start_number 402 -i "${N}_rp/f_%04d.png" \
  -framerate 30 -start_number 378 -i "${N}_io/f_%04d.png" \
  -i "${N}_audio.wav" \
  -filter_complex "[0:v]trim=end_frame=378,setpts=PTS-STARTPTS[s0];[1:v]trim=end_frame=669,setpts=PTS-STARTPTS,fade=t=in:st=0:d=0.25[s1];[2:v]trim=end_frame=114,setpts=PTS-STARTPTS,fade=t=in:st=0:d=0.25[s2];[3:v]trim=end_frame=168,setpts=PTS-STARTPTS[s3];[4:v]trim=end_frame=231,setpts=PTS-STARTPTS,fade=t=in:st=0:d=0.2[s4];[s0][s1][s2][s3][s4]concat=n=5:v=1:a=0,format=yuv420p[v]" \
  -map "[v]" -map 5:a -c:v libx264 -preset slow -crf 17 -profile:v high -level 4.1 -movflags +faststart -c:a aac -b:a 192k -shortest -r 30 \
  "feelivate-${N}-9x16.mp4"
"$FF" -hide_banner -i "feelivate-${N}-9x16.mp4" 2>&1 | grep Duration
OUTDIR="${OUTDIR:-$HOME/Downloads}"; mkdir -p "$OUTDIR"; cp "feelivate-${N}-9x16.mp4" "$OUTDIR/" && echo "delivered $OUTDIR/feelivate-${N}-9x16.mp4"
