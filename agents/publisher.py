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
from datetime import datetime, timedelta, timezone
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


def cover_of(cr: Optional[MkCreative]) -> Optional[str]:
    """The cover frame chosen for a reel (model / rule / owner), if any."""
    try:
        return (json.loads(cr.brief_json or "{}").get("cover_url") or None) if cr else None
    except Exception:
        return None


def _cover_bytes(url: Optional[str]) -> Optional[bytes]:
    if not url:
        return None
    try:
        import requests
        r = requests.get(url, timeout=30)
        if r.status_code == 200 and len(r.content) > 500:
            return r.content
    except Exception:
        pass
    return None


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
            caption = f"{caption}\n{p.hashtags}".strip()     # the [ keyword ] block right under the caption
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
                    reply = client.facebook_video_post(first["url"], caption, cr.name, thumb=_cover_bytes(cover_of(cr)))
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
                        c = client.instagram_create_reel(first["url"], caption, cover_url=cover_of(cr))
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
            scheduled_at: Optional[datetime] = None, hashtags: Optional[str] = None) -> MkPost:
    """A yes. With `scheduled_at` (UTC) the post waits for that time; without, it goes now."""
    p = db.query(MkPost).filter(MkPost.id == post_id).first()
    if not p:
        raise ValueError("not found")
    if p.status not in ("drafted", "rendered", "rejected", "scheduled", "failed", "blocked", "simulated"):
        raise ValueError(f"post is {p.status}")
    if caption is not None and caption.strip():
        p.caption = caption.strip()[:2000]
    if hashtags is not None:
        p.hashtags = hashtags.strip()[:600]
    p.approved_by, p.approved_at = by, datetime.utcnow()
    p.error = None
    if scheduled_at and scheduled_at > datetime.utcnow():
        p.status, p.scheduled_at = "scheduled", scheduled_at
    else:
        p.status, p.scheduled_at = "approved", None
    db.commit()
    return p


def unpublish(db: DBSession, creative_id: int, by: str) -> Dict[str, Any]:
    """One button to take a creative back everywhere: waiting/scheduled posts are cancelled,
    Facebook posts we published are deleted through the API, Instagram posts are flagged
    for manual deletion (Meta's API cannot delete Instagram media). The creative is retired."""
    with run(db, "publisher", f"unpublish:{by}") as r:
        cr = db.query(MkCreative).filter(MkCreative.id == creative_id).first()
        if not cr:
            r.skip(f"creative {creative_id} not found")
            return {"ok": False, "reason": "not found"}
        app = ensure_app(db)
        out: Dict[str, Any] = {"cancelled": [], "deleted": [], "manual": [], "failed": []}
        client = None
        for p in db.query(MkPost).filter(MkPost.creative_id == creative_id).all():
            if p.status in ("drafted", "rendered", "scheduled", "approved", "simulated", "failed", "blocked"):
                p.status, p.scheduled_at = "rejected", None
                p.error = f"removed by {by}"
                out["cancelled"].append(p.id)
                continue
            if p.status in ("published", "publishing") and p.platform == "facebook" and p.meta_post_id:
                try:
                    if mode() == "live" and meta_api.page_configured():
                        client = client or meta_api.page_client(app.meta_page_id, os.getenv("META_IG_USER_ID"))
                        client.delete_object(p.meta_post_id)
                    p.status, p.error = "deleted", f"deleted from Facebook by {by}"
                    out["deleted"].append(p.id)
                except Exception as e:
                    p.error = f"Facebook delete failed: {str(e)[:200]}"
                    out["failed"].append({"id": p.id, "error": p.error})
                continue
            if p.status in ("published", "publishing") and p.platform == "instagram":
                p.error = "Instagram does not allow deleting through the API — open the post and delete it in the Instagram app"
                out["manual"].append({"id": p.id, "permalink": p.permalink})
        cr.status = "retired"
        db.commit()
        # nothing of it is left on Meta → the files go too (Storage + rows), so "Remove" really removes
        still_live = db.query(MkPost).filter(MkPost.creative_id == creative_id, MkPost.status.in_(("published", "publishing"))).count()
        out["files_deleted"] = 0
        if not still_live:
            try:
                from . import storage
                from .models import MkMedia
                ids = set(json.loads(cr.brief_json or "{}").get("media_ids") or [])
                ids.update(x.get("media_id") for x in (json.loads(cr.brief_json or "{}").get("covers") or []) if x.get("media_id"))
                for mid in ids:
                    row = db.query(MkMedia).filter(MkMedia.id == mid).first()
                    if row:
                        path = storage.path_of(row.url or "")
                        if path:
                            storage.delete(path)
                        db.delete(row)
                        out["files_deleted"] += 1
                db.commit()
            except Exception as e:
                r.warn(f"files not deleted: {e}")
        r.decision(f"creative #{creative_id} removed: {len(out['cancelled'])} cancelled, {len(out['deleted'])} deleted on Facebook, "
                   f"{len(out['manual'])} to delete by hand on Instagram, {len(out['failed'])} failed, {out['files_deleted']} file(s) deleted")
        out["ok"] = True
        return out
    return {"ok": False}


def digest_text(db: DBSession) -> Dict[str, Any]:
    """The daily posting mail: what went out yesterday (with links), what failed, what is
    scheduled today, what is still waiting for a yes."""
    from datetime import timedelta
    from .clock import account_tz, today as _today
    tz = account_tz(db)
    d = _today(db)
    y = d - timedelta(days=1)

    def local(dt: Optional[datetime]) -> str:
        if not dt:
            return "—"
        return dt.replace(tzinfo=timezone.utc).astimezone(tz).strftime("%a %d %b, %H:%M")

    def day_utc(day) -> Tuple[datetime, datetime]:
        start = datetime.combine(day, datetime.min.time(), tzinfo=tz).astimezone(timezone.utc).replace(tzinfo=None)
        return start, start + timedelta(days=1)

    cr = {c.id: c for c in db.query(MkCreative).filter(MkCreative.app_id == APP_ID).all()}
    ys, ye = day_utc(y)
    ts, te = day_utc(d)
    published = db.query(MkPost).filter(MkPost.status == "published", MkPost.published_at >= ys, MkPost.published_at < ye).order_by(MkPost.published_at).all()
    failed = db.query(MkPost).filter(MkPost.status.in_(("failed", "blocked")), MkPost.approved_at >= ys).order_by(MkPost.id).all()
    today_sched = db.query(MkPost).filter(MkPost.status == "scheduled", MkPost.scheduled_at >= ts, MkPost.scheduled_at < te).order_by(MkPost.scheduled_at).all()
    later = db.query(MkPost).filter(MkPost.status == "scheduled", MkPost.scheduled_at >= te).count()
    waiting_rows = db.query(MkPost).filter(MkPost.status.in_(("drafted", "rendered"))).order_by(MkPost.scheduled_at.asc().nullsfirst(), MkPost.id.asc()).all()
    waiting = len(waiting_rows)

    def line(p: MkPost, when: Optional[datetime]) -> str:
        c = cr.get(p.creative_id)
        name = c.name if c else f"#{p.creative_id}"
        return f"  • {local(when)} · {p.platform} {format_of(p, c)} · {name}" + (f" · {p.permalink}" if p.permalink else "")

    lines = [f"Feelivate posting — {d.strftime('%A %d %B %Y')}", ""]
    lines.append(f"Posted yesterday ({len(published)})" + (":" if published else ": nothing"))
    lines += [line(p, p.published_at) for p in published]
    if failed:
        lines += ["", f"Did not go out ({len(failed)}):"] + [line(p, p.approved_at) + f" — {(p.error or '')[:120]}" for p in failed]
    lines += ["", f"Scheduled today ({len(today_sched)})" + (":" if today_sched else ": nothing")]
    lines += [line(p, p.scheduled_at) for p in today_sched]
    if waiting_rows:
        seen = set()
        lines += ["", f"Needs your OK ({waiting}) — prepared, not yet confirmed:"]
        for p in waiting_rows:
            if p.creative_id in seen:
                continue
            seen.add(p.creative_id)
            c = cr.get(p.creative_id)
            lines.append(f"  • {c.name if c else p.creative_id} · {format_of(p, c)} · proposed {local(p.scheduled_at) if p.scheduled_at else 'as soon as you say yes'}")
    lines += ["", f"After today: {later} scheduled · {waiting} waiting for your OK on the dashboard."]
    return {"date": d.isoformat(), "text": "\n".join(lines), "published": len(published), "failed": len(failed),
            "today": len(today_sched), "later": later, "waiting": waiting}


def review_text(db: DBSession, creative_ids: List[int], link: str) -> Dict[str, Any]:
    """The 'come and look' mail after an upload is prepared: one line per post with the
    proposed moment, the format, the first caption line and whether a cover was chosen."""
    from .clock import account_tz
    tz = account_tz(db)
    rows = db.query(MkCreative).filter(MkCreative.id.in_(creative_ids or [0])).order_by(MkCreative.id).all()
    lines = [f"{len(rows)} post{'s are' if len(rows) != 1 else ' is'} ready for your OK.", ""]
    for c in rows:
        posts = db.query(MkPost).filter(MkPost.creative_id == c.id).all()
        if not posts:
            continue
        p = posts[0]
        when = p.scheduled_at.replace(tzinfo=timezone.utc).astimezone(tz).strftime("%a %d %b, %H:%M") if p.scheduled_at else "as soon as you say yes"
        try:
            brief = json.loads(c.brief_json or "{}")
        except Exception:
            brief = {}
        cover = "cover chosen" if brief.get("cover_url") else ("" if c.type != "video" else "no cover")
        first_line = (p.caption or "").strip().split("\n")[0][:90]
        lines.append(f"• {c.name} · {format_of(p, c)} · {'+'.join(x.platform for x in posts)} · {when}" + (f" · {cover}" if cover else ""))
        if first_line:
            lines.append(f"    “{first_line}”")
    lines += ["", "Nothing goes out until you press “Looks good” on the dashboard:", link]
    return {"count": len(rows), "text": "\n".join(lines)}


def review_reminders(db: DBSession, r=None) -> int:
    """Posts prepared with a proposed time inside the next 3 hours that nobody confirmed yet:
    one mail per post, once. Returns how many were mailed about."""
    from . import manager
    now = datetime.utcnow()
    rows = db.query(MkPost).filter(MkPost.status.in_(("drafted", "rendered")), MkPost.scheduled_at.isnot(None),
                                   MkPost.scheduled_at <= now + timedelta(hours=3), MkPost.scheduled_at >= now - timedelta(hours=12)).all()
    due = []
    for p in rows:
        try:
            meta = json.loads(p.meta_reply) if p.meta_reply else {}
        except Exception:
            meta = {}
        if meta.get("reminded"):
            continue
        due.append(p)
    if not due:
        return 0
    cr = {c.id: c for c in db.query(MkCreative).filter(MkCreative.id.in_([p.creative_id for p in due])).all()}
    from .clock import account_tz
    tz = account_tz(db)
    seen = set()
    lines = ["These are proposed for soon but you have not said OK yet — they will NOT go out until you do:", ""]
    for p in due:
        if p.creative_id in seen:
            continue
        seen.add(p.creative_id)
        c = cr.get(p.creative_id)
        lines.append(f"• {c.name if c else p.creative_id} · {format_of(p, c)} · {p.scheduled_at.replace(tzinfo=timezone.utc).astimezone(tz).strftime('%a %d %b, %H:%M')}")
    lines += ["", f"Open the dashboard and press “Looks good”: {manager.DASHBOARD_URL or ''}".rstrip()]

    class _R:  # a tiny stand-in when no run is open
        def warn(self, *a): pass
        def log(self, *a): pass
        def error(self, *a): pass
    manager.send_email(db, f"{len(seen)} post{'s' if len(seen) != 1 else ''} due soon — waiting for your OK", "\n".join(lines), r or _R())
    for p in due:
        p.meta_reply = json.dumps({"reminded": now.isoformat()})
    db.commit()
    return len(seen)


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
