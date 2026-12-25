#!/usr/bin/env python3
"""Render a planner brief (downloaded from the dashboard's Creatives screen) into a 9:16 ad film.

    python tools/video/render_brief.py brief-12.json            # with voice-over (needs ElevenLabs key)
    VO=0 python tools/video/render_brief.py brief-12.json       # captions only, no key needed
    OUTDIR=~/Desktop/ads python tools/video/render_brief.py brief-12.json

Runs on a Mac with Google Chrome and ffmpeg (imageio-ffmpeg). One-time setup, in this folder:
    python3 -m venv sv && sv/bin/pip install imageio-ffmpeg pillow numpy requests
    npm i puppeteer-core@24
    # voice-over only: echo "<key>" > .elevenlabs_key     (never committed)
Then upload the .mp4 to the creatives folder, paste its URL on the Creatives screen ("Mark rendered"),
tick "We own the rights", and the start_test request can be approved.
"""
import json, os, shutil, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def need(cond, msg):
    if not cond:
        print("missing:", msg)
        sys.exit(2)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    brief = Path(sys.argv[1]).resolve()
    need(brief.exists(), f"{brief} not found")
    need((HERE / "sv" / "bin" / "python").exists(), "python venv: python3 -m venv sv && sv/bin/pip install imageio-ffmpeg pillow numpy requests")
    need((HERE / "node_modules" / "puppeteer-core").exists(), "npm i puppeteer-core@24 (in tools/video)")
    need(Path("/Applications/Google Chrome.app").exists(), "Google Chrome")
    b = json.load(open(brief, encoding="utf-8"))
    print(f"brief: base={b.get('base')} name={b.get('name')!r} overrides={list((b.get('overrides') or {}).keys())}")
    os.chdir(HERE)
    out = subprocess.run([sys.executable, "gen.py", "--cfg", str(brief)], capture_output=True, text=True)
    print(out.stdout.strip())
    if out.returncode != 0:
        print(out.stderr.strip())
        sys.exit(out.returncode)
    # gen.py prints "wrote <name>-io.html ..." — recover the name from the files it just wrote
    names = sorted(HERE.glob("*-io.html"), key=lambda p: p.stat().st_mtime)
    name = names[-1].name[: -len("-io.html")]
    env = dict(os.environ)
    if env.get("VO", "1") != "0":
        need((HERE / ".elevenlabs_key").exists() or env.get("ELEVENLABS_API_KEY"), "ElevenLabs key (.elevenlabs_key) — or run with VO=0")
    print(f"rendering {name} … (about 10–15 minutes; three Chrome passes + ffmpeg)")
    r = subprocess.run(["/bin/zsh", "make_aud.sh", name], env=env)
    if r.returncode != 0:
        sys.exit(r.returncode)
    mp4 = HERE / f"feelivate-{name}-9x16.mp4"
    print("done:", mp4 if mp4.exists() else "(see output above)")
    # clean the frame folders (≈1 GB each)
    for d in (f"{name}_io", f"{name}_fl", f"{name}_rp"):
        shutil.rmtree(HERE / d, ignore_errors=True)


if __name__ == "__main__":
    main()
