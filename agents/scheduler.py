"""Cron registration on the product's APScheduler (UTC). Times follow the ad
account's zone: 06:30 local daily, Monday 07:45 local weekly, hourly upkeep."""
from datetime import datetime, time, timedelta
from typing import Any, Dict, Optional
from zoneinfo import ZoneInfo

from loguru import logger

from . import pipeline

_scheduler = None


def _digest_time():
    """HH:MM (account time) of the posting mail, from settings; 08:00 when unreadable."""
    try:
        from .db import SessionLocal
        from .settings import get
        db = SessionLocal()
        try:
            v = str(get(db, "post_digest_time") or "08:00")
        finally:
            db.close()
        hh, mm = v.split(":")[:2]
        return max(0, min(23, int(hh))), max(0, min(59, int(mm)))
    except Exception:
        return 8, 0


def _utc_hm(tz_name: str, hh: int, mm: int):
    tz = ZoneInfo(tz_name)
    local = datetime.combine(datetime.now(tz).date(), time(hh, mm), tzinfo=tz)
    u = local.astimezone(ZoneInfo("UTC"))
    return u.hour, u.minute


def register(scheduler, tz_name: str) -> None:
    global _scheduler
    _scheduler = scheduler
    if scheduler is None:
        logger.warning("[Agents] no scheduler available — runs are manual only")
        return
    try:
        h, m = _utc_hm(tz_name, 6, 30)
        scheduler.add_job(pipeline.daily, trigger="cron", hour=h, minute=m, id="mk_daily", replace_existing=True,
                          misfire_grace_time=3600, coalesce=True)
        wh, wm = _utc_hm(tz_name, 7, 45)
        scheduler.add_job(pipeline.weekly, trigger="cron", day_of_week="mon", hour=wh, minute=wm, id="mk_weekly",
                          replace_existing=True, misfire_grace_time=3600, coalesce=True)
        # The daily producer is OFF: the owner supplies the videos (Posting → Upload). Its code stays for later.
        scheduler.add_job(pipeline.due_posts, trigger="cron", minute="*/5", id="mk_due_posts", replace_existing=True, coalesce=True)
        scheduler.add_job(pipeline.hourly, trigger="cron", minute="7", id="mk_hourly", replace_existing=True, coalesce=True)
        dh, dm = _digest_time()
        uh, um = _utc_hm(tz_name, dh, dm)
        scheduler.add_job(pipeline.post_digest, trigger="cron", hour=uh, minute=um, id="mk_post_digest", replace_existing=True,
                          misfire_grace_time=3600, coalesce=True)
        logger.info(f"[Agents] jobs registered: daily {h:02d}:{m:02d} UTC, weekly Mon {wh:02d}:{wm:02d} UTC, due posts every 5 min, "
                    f"hourly :07, posting digest {uh:02d}:{um:02d} UTC")
    except Exception as e:
        logger.warning(f"[Agents] could not register jobs: {e}")


def next_runs() -> Dict[str, Optional[str]]:
    out: Dict[str, Optional[str]] = {"daily": None, "weekly": None, "hourly": None, "due_posts": None}
    if _scheduler is None:
        return out
    try:
        for job in _scheduler.get_jobs():
            if job.id in ("mk_daily", "mk_weekly", "mk_hourly", "mk_due_posts"):
                nrt = getattr(job, "next_run_time", None)
                out[job.id.replace("mk_", "")] = nrt.isoformat() if nrt else None
    except Exception:
        pass
    return out
