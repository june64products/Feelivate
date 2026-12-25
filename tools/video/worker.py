#!/usr/bin/env python3
"""Render worker — the Posting department's hands, on a Mac.

Every few minutes: ask the dashboard API for creatives in `brief` state, render each
with render_brief.py (Chrome + ffmpeg), upload the .mp4 to the storage bucket so it has
a public https URL, and report back. The dashboard then shows the video and waits for a
yes. The worker never holds a Meta token.

    python3 tools/video/worker.py            # loop forever (launchd keeps it alive)
    python3 tools/video/worker.py --once     # one pass

Environment (put them in tools/video/.worker.env, never in git):
    AGENCY_API=https://p01--emotion-time-travel--gtj4tlnzj5vy.code.run/agency/api
    AGENCY_KEY=<the dashboard passphrase>
    STORAGE_URL=https://<project>.supabase.co          # Supabase Storage (free tier is enough)
    STORAGE_BUCKET=videos                                # a PUBLIC bucket
    STORAGE_KEY=<service role key>                       # or an anon key with an insert policy
    VO=0|1                                               # voice-over needs .elevenlabs_key
Without STORAGE_* the file stays in OUTDIR and the worker prints the path; mark it
rendered by hand on the Creatives screen with any public URL you host it at.
"""
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
ENV_FILE = HERE / ".worker.env"


def load_env():
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"'))


def api(path, method="GET", **kw):
    base = os.environ["AGENCY_API"].rstrip("/")
    headers = {"X-Agency-Key": os.environ["AGENCY_KEY"], "X-Agency-Name": "render-worker", "Content-Type": "application/json"}
    r = requests.request(method, base + path, headers=headers, timeout=60, **kw)
    r.raise_for_status()
    return r.json()


def upload(mp4: Path) -> str:
    url, bucket, key = os.getenv("STORAGE_URL"), os.getenv("STORAGE_BUCKET", "videos"), os.getenv("STORAGE_KEY")
    if not (url and key):
        return ""
    name = f"{int(time.time())}-{mp4.name}"
    with open(mp4, "rb") as fh:
        r = requests.post(f"{url.rstrip('/')}/storage/v1/object/{bucket}/{name}",
                          headers={"Authorization": f"Bearer {key}", "apikey": key, "Content-Type": "video/mp4", "x-upsert": "true"},
                          data=fh, timeout=600)
    r.raise_for_status()
    return f"{url.rstrip('/')}/storage/v1/object/public/{bucket}/{name}"


def length_sec(mp4: Path):
    try:
        ff = subprocess.run([str(HERE / "sv/bin/python"), "-c", "import imageio_ffmpeg;print(imageio_ffmpeg.get_ffmpeg_exe())"], capture_output=True, text=True).stdout.strip()
        out = subprocess.run([ff, "-i", str(mp4)], capture_output=True, text=True).stderr
        h, m, s = out.split("Duration: ")[1].split(",")[0].split(":")
        return round(int(h) * 3600 + int(m) * 60 + float(s), 1)
    except Exception:
        return None


def render_one(c: dict) -> bool:
    cid, brief = c["id"], c.get("brief") or {}
    if brief.get("base") not in ("skills", "founders", "habits", "exam"):
        print(f"#{cid}: base {brief.get('base')!r} is a hand-made film; skipping (render by hand)")
        return False
    bpath = HERE / f"brief-{cid}.json"
    bpath.write_text(json.dumps(brief, ensure_ascii=False, indent=1))
    print(f"#{cid}: rendering {c['name']} …")
    env = dict(os.environ)
    env.setdefault("OUTDIR", str(HERE / "out"))
    r = subprocess.run([sys.executable, str(HERE / "render_brief.py"), str(bpath)], env=env)
    if r.returncode != 0:
        print(f"#{cid}: render failed ({r.returncode})")
        return False
    outs = sorted((HERE / "out").glob("feelivate-*-9x16.mp4"), key=lambda p: p.stat().st_mtime)
    if not outs:
        print(f"#{cid}: no output file found")
        return False
    mp4 = outs[-1]
    sha = hashlib.sha256(mp4.read_bytes()).hexdigest()
    url = upload(mp4)
    if not url:
        print(f"#{cid}: rendered to {mp4} — no storage configured; mark it rendered on the dashboard with a public URL")
        return True
    api(f"/creatives/{cid}/rendered", "POST", json={"file_url": url, "length_sec": length_sec(mp4), "sha256": sha})
    print(f"#{cid}: uploaded → {url}")
    return True


def one_pass():
    briefs = api("/creatives?status=brief")["creatives"]
    todo = [c for c in briefs if c.get("brief") and (c.get("created_by") in ("producer", "planner"))]
    if not todo:
        print(time.strftime("%H:%M"), "nothing to render")
        return
    for c in sorted(todo, key=lambda x: x["id"]):
        try:
            render_one(c)
        except Exception as e:
            print(f"#{c['id']}: {type(e).__name__}: {e}")


if __name__ == "__main__":
    load_env()
    for k in ("AGENCY_API", "AGENCY_KEY"):
        if not os.getenv(k):
            sys.exit(f"{k} missing — put it in {ENV_FILE}")
    if "--once" in sys.argv:
        one_pass()
    else:
        while True:
            try:
                one_pass()
            except Exception as e:
                print("pass failed:", type(e).__name__, e)
            time.sleep(int(os.getenv("WORKER_INTERVAL", "600")))
