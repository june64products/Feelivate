"""Cover frames for a reel: a handful of stills from the video, a rule-based pick
(sharp, not too dark, not too bright), and the model's pick when a key is there.
The owner sees the strip on the dashboard and can tap another frame.

ffmpeg comes bundled with the `imageio-ffmpeg` wheel (no system package needed);
without it the video simply has no cover suggestions.
"""
import io
import os
import re
import shutil
import subprocess
import tempfile
from typing import Any, Dict, List, Optional, Tuple

from loguru import logger

POSITIONS = (0.08, 0.25, 0.40, 0.55, 0.70, 0.85)   # where in the video the stills are taken


def ffmpeg_exe() -> Optional[str]:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return shutil.which("ffmpeg")


def available() -> bool:
    return bool(ffmpeg_exe())


def duration_of(path: str, exe: str) -> Optional[float]:
    try:
        r = subprocess.run([exe, "-hide_banner", "-i", path], capture_output=True, text=True, timeout=30)
        m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", r.stderr or "")
        if m:
            return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    except Exception as e:
        logger.debug(f"[Agents frames] duration: {e}")
    return None


def extract(data: bytes, n: int = 6, width: int = 540) -> Tuple[List[Tuple[float, bytes]], Optional[float]]:
    """[(seconds, jpeg bytes), …] at fixed positions through the video, and its length."""
    exe = ffmpeg_exe()
    if not exe or not data:
        return [], None
    out: List[Tuple[float, bytes]] = []
    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, "in.mp4")
        with open(src, "wb") as f:
            f.write(data)
        dur = duration_of(src, exe)
        base = dur if dur and dur > 0.5 else 10.0
        for i, pos in enumerate(POSITIONS[:n]):
            t = max(0.0, min(base * pos, max(base - 0.3, 0.0)))
            dst = os.path.join(d, f"f{i}.jpg")
            try:
                subprocess.run([exe, "-hide_banner", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", src, "-frames:v", "1",
                                "-vf", f"scale={width}:-2", "-q:v", "3", "-y", dst], capture_output=True, timeout=40)
                if os.path.exists(dst) and os.path.getsize(dst) > 1000:
                    with open(dst, "rb") as f:
                        out.append((round(t, 2), f.read()))
            except Exception as e:
                logger.debug(f"[Agents frames] frame {i}: {e}")
    return out, dur


def shrink(data: bytes, box: Tuple[int, int] = (540, 960), quality: int = 80) -> bytes:
    """A small JPEG of an image for the model to look at (cheap in tokens). Falls back to the
    bytes as given when Pillow cannot read them."""
    try:
        from PIL import Image, ImageOps
        im = Image.open(io.BytesIO(data))
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail(box)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=quality)
        return buf.getvalue()
    except Exception:
        return data


def score(jpeg: bytes) -> Dict[str, float]:
    """Brightness, contrast and edge density — a cheap stand-in for 'clear and readable'."""
    try:
        from PIL import Image, ImageFilter, ImageStat
        im = Image.open(io.BytesIO(jpeg)).convert("L")
        im.thumbnail((320, 320))
        st = ImageStat.Stat(im)
        bright, contrast = st.mean[0], st.stddev[0]
        edges = ImageStat.Stat(im.filter(ImageFilter.FIND_EDGES)).mean[0]
        penalty = 1.0
        if bright < 35 or bright > 225:
            penalty = 0.3
        elif bright < 60 or bright > 200:
            penalty = 0.7
        return {"brightness": round(bright, 1), "contrast": round(contrast, 1), "edges": round(edges, 2),
                "score": round((edges * 2 + contrast / 4) * penalty, 2)}
    except Exception:
        return {"brightness": 0.0, "contrast": 0.0, "edges": 0.0, "score": 0.0}


def rule_pick(scores: List[Dict[str, float]]) -> int:
    if not scores:
        return 0
    return max(range(len(scores)), key=lambda i: scores[i].get("score", 0.0))


def model_pick(frames: List[bytes], context: str, model: str) -> Tuple[Optional[int], str]:
    """Ask the model which still makes the best cover. (index, why) — index None when it did not answer."""
    if not frames:
        return None, ""
    try:
        from . import llm
        if not llm.available():
            return None, ""
        small = []
        try:
            from PIL import Image
            for b in frames:
                im = Image.open(io.BytesIO(b)).convert("RGB")
                im.thumbnail((360, 640))
                buf = io.BytesIO()
                im.save(buf, "JPEG", quality=80)
                small.append(buf.getvalue())
        except Exception:
            small = frames
        res = llm.ask(
            f"These are {len(small)} stills from a short vertical video, in order (frame 0 first). {context}\n"
            "Pick the ONE that works best as the cover people see before they tap: a clear subject or readable on-screen "
            "text, in focus, not mid-transition, not mostly black or white, and true to what the video is about. "
            "Reply as JSON {\"index\": <0-based frame number>, \"why\": \"one short sentence\"}.",
            model=model, max_output_tokens=120, images=small,
        )
        if res and isinstance(res.get("index"), (int, float)):
            i = int(res["index"])
            if 0 <= i < len(frames):
                return i, str(res.get("why") or "")[:200]
    except Exception as e:
        logger.debug(f"[Agents frames] model pick: {e}")
    return None, ""
