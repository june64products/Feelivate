#!/bin/zsh
# "The first week" reel: 1080x1920, 30fps, 25.0s → frames → foley+music → H.264
set -e
cd "$(dirname "$0")"
export PATH="/usr/local/bin:$PATH"
FF=$(sv/bin/python -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())")
DUR=25.0; N=750
rm -rf fframes
node render.js --page flow.html --w 1080 --h 1920 --out fframes --fps 30 --from 0 --to $N --events fevents.json
sv/bin/python audio3.py fevents.json $DUR flow_audio.wav
"$FF" -y -loglevel error -framerate 30 -i fframes/f_%04d.png -i flow_audio.wav \
  -c:v libx264 -preset slow -crf 17 -pix_fmt yuv420p -profile:v high -level 4.1 -movflags +faststart \
  -c:a aac -b:a 192k -shortest -r 30 feelivate-first-week-9x16.mp4
ls -la feelivate-first-week-9x16.mp4
