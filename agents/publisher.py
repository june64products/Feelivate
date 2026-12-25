"""Publisher — Posting department. Plain code. Posts an approved file to the
Facebook Page and Instagram. The only holder of the Page token.

Formats (per post, `MkPost.format`; `auto` follows the creative's type):
  Facebook  — video (Page video), image (photo post), carousel (multi-photo post),
              story (photo or video story)
  Instagram — reel, image, carousel (2–10 images/videos), story (image or video)

Order of checks before a post goes out:
  1. the post is approved (a named yes, or auto_publish switched on by an approver);
  2. every file is at a public https URL (Meta fetches the files itself);
  3. the caption has no banned word (checked again here, in code); stories have none;
  4. the stop switch is off.
Instagram: create a container (children first for a carousel), poll until
FINISHED, publish. If the token or ids are missing, or MK_PUBLISH_MODE=dry,
the post ends as `simulated` with what would have been sent. A failed post is
never retried by itself; the dashboard shows the error and a person decides.
"""
import json
import os
import time
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session as DBSession

from . import meta_api
from .brief import latest as latest_brief
from .events import run
from .models import MkCreative, MkPost
from .settings import APP_ID, ensure_app, get_all

FORMATS = ("reel", "video", "image", "carousel", "story")


def mode() -> str:
    return "live" if os.getenv("MK_PUBLISH_MODE", "dry").lower() == "live" else "dry"


def format_of(p: MkPost, cr: Optional[MkCreative]) -> str:
    """The effective format: the post's own, or the creative type's natural one."""
    f = (p.format or "auto").lower()
    if f in FORMATS:
        return f
    t = (cr.type if cr else "video") or "video"
    if t == "carousel":
        return "carousel"
    if t == "image":
        return "image"
    return "reel" if p.platform == "instagram" else "video"


def items_of(cr: Optional[MkCreative]) -> List[Dict[str, str]]:
    """The files behind a creative as [{url, kind}] — several for a carousel."""
    if not cr:
        return []
    try:
        brief = json.loads(cr.brief_json or "{}")
    except Exception:
        brief = {}
    out = []
    for i in brief.get("items") or []:
        url = str(i.get("url") or "")
        if url:
            kind = "video" if (str(i.get("kind") or "") == "video" or str(i.get("mime") or "").startswith("video/")) else "image"
            out.append({"url": url, "kind": kind})
    if not out and cr.file_url:
        out = [{"url": cr.file_url, "kind": "image" if (cr.type or "video") == "image" else "video"}]
    return out


def _wait_instagram(client, container_id: str, tries: int = 24) -> Tuple[Optional[str], Dict[str, Any]]:
    """Poll a container every 10 s: FINISHED / ERROR / EXPIRED, or None when still processing."""
    st: Dict[str, Any] = {}
    for _ in range(tries):
        st = client.instagram_container_status(container_id)
        code = st.get("status_code")
        if code in ("FINISHED", "ERROR", "EXPIRED"):
            return code, st
        time.sleep(10)
    return None, st


def _finish(db: DBSession, p: MkPost, status: str, note: str, r, reply: Any = None):
    p.status = status
    if status == "published":
        p.published_at = datetime.utcnow()
    if status in ("failed", "blocked"):
        p.error = note[:2000]
    if reply is not None:
        p.meta_reply = json.dumps(reply, default=str)[:4000]
    db.commit()
    (r.decision if status in ("published", "simulated") else r.error)(f"post #{p.id} {p.platform} → {status}: {note}")
    return {"status": status, "note": note}


def publish(db: DBSession, post_id: int, trigger: str = "approval") -> Dict[str, Any]:
    with run(db, "publisher", trigger) as r:
        p = db.query(MkPost).filter(MkPost.id == post_id).first()
        if not p:
            r.skip(f"post {post_id} not found")
            return {"status": "missing"}
        app = ensure_app(db)
        s = get_all(db)
        cr = db.query(MkCreative).filter(MkCreative.id == p.creative_id).first()
        r.log(f"Post #{p.id} · {p.platform} · {mode()} mode · creative #{p.creative_id} {cr.name if cr else '?'}")

        if p.status not in ("approved", "publishing"):
            return _finish(db, p, p.status, f"post is {p.status}; nothing to do", r)
        if app.kill_switch:
            return _finish(db, p, "blocked", "stop switch is on", r)
        fmt = format_of(p, cr)
        items = items_of(cr)
        if not cr or cr.status not in ("ready", "in_use") or not items or not all(i["url"].startswith("https://") for i in items):
            return _finish(db, p, "blocked", "file not at a public https URL yet", r)
        if fmt not in FORMATS or (p.platform == "facebook" and fmt == "reel") or (p.platform == "instagram" and fmt == "video"):
            fmt = format_of(MkPost(platform=p.platform, format="auto"), cr)
        if fmt == "carousel" and not (2 <= len(items) <= 10):
            return _finish(db, p, "blocked", f"a carousel needs 2 to 10 files; this one has {len(items)}", r)
        if fmt == "carousel" and p.platform == "facebook" and any(i["kind"] == "video" for i in items):
            return _finish(db, p, "blocked", "a Facebook album takes images only", r)
        if fmt in ("reel", "video") and items[0]["kind"] != "video":
            return _finish(db, p, "blocked", f"{fmt} needs a video file", r)
        if fmt == "image" and items[0]["kind"] != "image":
            return _finish(db, p, "blocked", "an image post needs an image file", r)
        brief = latest_brief(db)
        banned = json.loads(brief.banned_claims or "[]") if brief else []
        caption = (p.caption or "").strip()
        if fmt == "story":
            caption = ""                                   # stories carry no text on either platform
        elif p.hashtags and p.hashtags not in caption:
            caption = f"{caption}\n\n{p.hashtags}".strip()
        hit = [b for b in banned if b and b.lower() in caption.lower()]
        if hit:
            return _finish(db, p, "blocked", f"caption uses banned words: {hit}", r)
        if fmt != "story" and len(caption) < 10:
            return _finish(db, p, "blocked", "caption is empty", r)

        would = {"platform": p.platform, "format": fmt, "files": [i["url"] for i in items],
                 "caption": caption[:140] + ("…" if len(caption) > 140 else "")}
        if mode() == "dry":
            return _finish(db, p, "simulated", f"DRY RUN — would post: {json.dumps(would)}", r, {"dry_run": True, "would": would})
        if not meta_api.page_configured():
            return _finish(db, p, "blocked", "META_PAGE_TOKEN / META_PAGE_ID / META_IG_USER_ID not set", r)

        client = meta_api.page_client(app.meta_page_id, os.getenv("META_IG_USER_ID"))
        p.status = "publishing"
        db.commit()
        first = items[0]
        try:
            if p.platform == "facebook":
                if fmt == "video":
                    reply = client.facebook_video_post(first["url"], caption, cr.name)
                    p.meta_post_id = reply.get("id")
                elif fmt == "image":
                    reply = client.facebook_photo_post(first["url"], caption)
                    p.meta_post_id = reply.get("post_id") or reply.get("id")
                elif fmt == "carousel":
                    reply = client.facebook_multi_photo_post([i["url"] for i in items], caption)
                    p.meta_post_id = reply.get("id")
                else:  # story
                    reply = client.facebook_video_story(first["url"]) if first["kind"] == "video" else client.facebook_photo_story(first["url"])
                    p.meta_post_id = str(reply.get("post_id") or reply.get("id") or "") or None
                p.permalink = client.facebook_post_permalink(p.meta_post_id) if (p.meta_post_id and fmt != "story") else None
                cr.status = "in_use"
                return _finish(db, p, "published", f"Facebook {fmt} {p.meta_post_id}", r, reply)
            if p.platform == "instagram":
                if not p.meta_container_id:
                    if fmt == "reel":
                        c = client.instagram_create_reel(first["url"], caption)
                    elif fmt == "image":
                        c = client.instagram_create_image(first["url"], caption)
                    elif fmt == "story":
                        c = client.instagram_create_story(first["url"], first["kind"] == "video")
                    else:  # carousel: every child must finish processing before the parent exists
                        kids: List[str] = []
                        for it in items:
                            kid = str(client.instagram_create_carousel_item(it["url"], it["kind"] == "video").get("id"))
                            code, st = _wait_instagram(client, kid, tries=12 if it["kind"] == "image" else 24)
                            if code != "FINISHED":
                                return _finish(db, p, "failed", f"Instagram carousel item {code or 'timed out'}: {st.get('status')}", r, st)
                            kids.append(kid)
                        c = client.instagram_create_carousel(kids, caption)
                    p.meta_container_id = c.get("id")
                    db.commit()
                    r.log(f"Instagram {fmt} container {p.meta_container_id} created; waiting for processing")
                # poll up to ~4 minutes; the hourly job finishes longer ones
                code, st = _wait_instagram(client, p.meta_container_id)
                if code in ("ERROR", "EXPIRED"):
                    return _finish(db, p, "failed", f"Instagram container {code}: {st.get('status')}", r, st)
                if code is None:
                    r.warn("Instagram still processing; the hourly job will publish it")
                    return {"status": "publishing"}
                reply = client.instagram_publish(p.meta_container_id)
                p.meta_post_id = reply.get("id")
                p.permalink = client.instagram_permalink(p.meta_post_id) if (p.meta_post_id and fmt != "story") else None
                cr.status = "in_use"
                return _finish(db, p, "published", f"Instagram {fmt} {p.meta_post_id}", r, reply)
            return _finish(db, p, "blocked", f"unknown platform {p.platform}", r)
        except meta_api.MetaNotConfigured as e:
            return _finish(db, p, "blocked", str(e), r)
        except meta_api.MetaError as e:
            return _finish(db, p, "failed", f"Meta error: {e}", r, {"error": str(e), "raw": getattr(e, "raw", None)})
        except Exception as e:
            return _finish(db, p, "failed", f"{type(e).__name__}: {e}", r)
    return {"status": "failed"}


def approve(db: DBSession, post_id: int, by: str, caption: Optional[str] = None,
            scheduled_at: Optional[datetime] = None) -> MkPost:
    """A yes. With `scheduled_at` (UTC) the post waits for that time; without, it goes now."""
    p = db.query(MkPost).filter(MkPost.id == post_id).first()
    if not p:
        raise ValueError("not found")
    if p.status not in ("drafted", "rendered", "rejected", "scheduled", "failed", "blocked", "simulated"):
        raise ValueError(f"post is {p.status}")
    if caption is not None and caption.strip():
        p.caption = caption.strip()[:2000]
    p.approved_by, p.approved_at = by, datetime.utcnow()
    p.error = None
    if scheduled_at and scheduled_at > datetime.utcnow():
        p.status, p.scheduled_at = "scheduled", scheduled_at
    else:
        p.status, p.scheduled_at = "approved", None
    db.commit()
    return p


def on_rendered(db: DBSession, creative_id: int) -> int:
    """Called when the worker marks a creative ready: its drafted posts become `rendered`
    (waiting on the dashboard), or `approved` when auto_publish is on."""
    s = get_all(db)
    n = 0
    for p in db.query(MkPost).filter(MkPost.creative_id == creative_id, MkPost.status == "drafted").all():
        if s.get("auto_publish"):
            p.status, p.approved_by, p.approved_at = "approved", "auto_publish", datetime.utcnow()
        else:
            p.status = "rendered"
        n += 1
    db.commit()
    return n
