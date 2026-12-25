"""Publisher — Posting department. Plain code. Posts an approved video to the
Facebook Page and Instagram (Reels). The only holder of the Page token.

Order of checks before a post goes out:
  1. the post is approved (a named yes, or auto_publish switched on by an approver);
  2. the video is rendered: the creative is `ready`/`in_use` with a public https URL
     (Meta fetches the file itself);
  3. the caption has no banned word (checked again here, in code);
  4. the stop switch is off.
Instagram: create a container, poll until FINISHED, publish. If the token or
ids are missing, or MK_PUBLISH_MODE=dry (default), the post ends as
`simulated` with what would have been sent. A failed post is never retried by
itself; the dashboard shows the error and a person decides.
"""
import json
import os
import time
from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session as DBSession

from . import meta_api
from .brief import latest as latest_brief
from .events import run
from .models import MkCreative, MkPost
from .settings import APP_ID, ensure_app, get_all


def mode() -> str:
    return "live" if os.getenv("MK_PUBLISH_MODE", "dry").lower() == "live" else "dry"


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
        if not cr or cr.status not in ("ready", "in_use") or not (cr.file_url or "").startswith("https://"):
            return _finish(db, p, "blocked", "video not rendered to a public https URL yet", r)
        brief = latest_brief(db)
        banned = json.loads(brief.banned_claims or "[]") if brief else []
        caption = (p.caption or "").strip()
        if p.hashtags and p.hashtags not in caption:
            caption = f"{caption}\n\n{p.hashtags}".strip()
        hit = [b for b in banned if b and b.lower() in caption.lower()]
        if hit:
            return _finish(db, p, "blocked", f"caption uses banned words: {hit}", r)
        if len(caption) < 10:
            return _finish(db, p, "blocked", "caption is empty", r)

        would = {"platform": p.platform, "video_url": cr.file_url, "caption": caption[:140] + ("…" if len(caption) > 140 else "")}
        if mode() == "dry":
            return _finish(db, p, "simulated", f"DRY RUN — would post: {json.dumps(would)}", r, {"dry_run": True, "would": would})
        if not meta_api.page_configured():
            return _finish(db, p, "blocked", "META_PAGE_TOKEN / META_PAGE_ID / META_IG_USER_ID not set", r)

        client = meta_api.page_client(app.meta_page_id, os.getenv("META_IG_USER_ID"))
        p.status = "publishing"
        db.commit()
        try:
            if p.platform == "facebook":
                reply = client.facebook_video_post(cr.file_url, caption, cr.name)
                p.meta_post_id = reply.get("id")
                p.permalink = client.facebook_post_permalink(p.meta_post_id) if p.meta_post_id else None
                cr.status = "in_use"
                return _finish(db, p, "published", f"Facebook video {p.meta_post_id}", r, reply)
            if p.platform == "instagram":
                if not p.meta_container_id:
                    c = client.instagram_create_reel(cr.file_url, caption)
                    p.meta_container_id = c.get("id")
                    db.commit()
                    r.log(f"Instagram container {p.meta_container_id} created; waiting for processing")
                # poll up to ~4 minutes; the hourly job finishes longer ones
                for _ in range(24):
                    st = client.instagram_container_status(p.meta_container_id)
                    code = st.get("status_code")
                    if code == "FINISHED":
                        break
                    if code in ("ERROR", "EXPIRED"):
                        return _finish(db, p, "failed", f"Instagram container {code}: {st.get('status')}", r, st)
                    time.sleep(10)
                else:
                    r.warn("Instagram still processing; the hourly job will publish it")
                    return {"status": "publishing"}
                reply = client.instagram_publish(p.meta_container_id)
                p.meta_post_id = reply.get("id")
                p.permalink = client.instagram_permalink(p.meta_post_id) if p.meta_post_id else None
                cr.status = "in_use"
                return _finish(db, p, "published", f"Instagram reel {p.meta_post_id}", r, reply)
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
