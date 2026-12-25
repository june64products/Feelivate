# tools/video — the ad film pipeline

Deterministic HTML/JS timelines rendered frame by frame in headless Chrome, a synthesised
bed + foley, optional ElevenLabs voice-over, cut with ffmpeg. Everything the marketing
agents' Creative planner proposes is rendered here, on a Mac.

- `gen.py` — builds one audience film (intro/outro, product flow, Sunday report, VO lines) from a config.
  `python gen.py skills founders habits exam`, or `python gen.py --cfg brief-12.json` for a planner brief.
- `render_brief.py` — one command from a dashboard brief to a finished `feelivate-<name>-9x16.mp4`.
- `make_aud.sh <name>` — render + audio + concat (`VO=0` to skip voice-over, `OUTDIR=` to choose the folder).
- `flow.html` / `report-clean.html` / `aud-template.html` — the three templates; `fonts/`, `assets/` — what they load.
- `stu.html`, `student.html`, `report-student.html`, `make_stu.sh` (students); `pro*.html`, `make_pro.sh` (professionals);
  `fit.html`, `fitness.html`, `make_fit.sh` (fitness) — hand-made films; edit the html to change their hooks.
- `*_vo.json` — the voice-over lines and anchors of each delivered film.

Setup once: `python3 -m venv sv && sv/bin/pip install imageio-ffmpeg pillow numpy requests` and `npm i puppeteer-core@24`.
Voice-over needs an ElevenLabs key in `.elevenlabs_key` (ignored by git). Frame folders are ~1 GB each; the
scripts delete them after the cut.

## Daily video (Posting department)
`worker.py` is the Mac side of the daily post: every 10 minutes it asks the dashboard for new
briefs (the producer writes one at 05:30), renders them, uploads the .mp4 to the storage bucket
and reports the public URL back; the dashboard then shows the video and waits for a yes.
Config in `.worker.env` (see the top of `worker.py`); keep it alive with the launchd plist.
