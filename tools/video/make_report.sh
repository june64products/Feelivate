#!/bin/zsh
# "The weekly report" reel: 1080x1920, 30fps, 15.0s → frames → foley+music → H.264
set -e
cd "$(dirname "$0")"
export PATH="/usr/local/bin:$PATH"
FF=$(sv/bin/python -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())")
DUR=28.0; N=840
rm -rf rframes
node render.js --page report.html --w 1080 --h 1920 --out rframes --fps 30 --from 0 --to $N --events revents.json
A3_BUILD=2.0 A3_DROP=6.6 A3_END=22.4 A3_LOCKUP=25.4 sv/bin/python audio3.py revents.json $DUR report_bed.wav
sv/bin/python vo_mix.py report_vo.json report_bed.wav report_audio.wav
"$FF" -y -loglevel error -framerate 30 -i rframes/f_%04d.png -i report_audio.wav \
  -c:v libx264 -preset slow -crf 17 -pix_fmt yuv420p -profile:v high -level 4.1 -movflags +faststart \
  -c:a aac -b:a 192k -shortest -r 30 feelivate-weekly-report-9x16.mp4
ls -la feelivate-weekly-report-9x16.mp4
