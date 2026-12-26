"""The scheduled runs, in the order of the plan, idempotent per day.

Ads department (account time):
  06:30 collect → 06:45 tracking check → 07:00 analyst → 07:20 manager → 07:30 report sent
  (one scheduler job at the local 06:30)
Posting department:
  the owner uploads videos on the dashboard, sets a time, says yes; every 5 minutes the
  due ones are posted. (The daily producer + render worker exist but are switched off.)
Shared, Mondays 07:45: scout → analyst (weekly) → planner.
Hourly: expire unanswered requests, resume interrupted runs, finish Instagram containers.

If tracking is broken the daily run still sends a report, but the manager gives no advice
and proposes no change. If a step fails, the next ones still run. A second run on the
same day makes no second report, request or video.
"""
from datetime import datetime
from typing import Any, Dict

from loguru import logger

from .db import SessionLocal
from . import analyst, checker, collector, manager, planner, producer, publisher, runner, scout
from .events import run as _run
from .models import MkPost, MkProposal

AGENTS = ("collector", "checker", "analyst", "manager", "scout", "planner", "runner", "producer", "publisher")

DEPARTMENTS = {
    "ads": ["collector", "checker", "analyst", "manager", "runner"],
    "posting": ["producer", "publisher"],
    "shared": ["scout", "planner"],
}


def daily(trigger: str = "schedule") -> Dict[str, Any]:
    db = SessionLocal()
    out: Dict[str, Any] = {"started": datetime.utcnow().isoformat()}
    try:
        out["collector"] = collector.collect(db, trigger)
        out["checker"] = checker.check(db, trigger)
        out["analyst"] = analyst.analyse(db, trigger)
        out["manager"] = manager.manage(db, trigger)
    finally:
        db.close()
    logger.info(f"[Agents] daily run finished: {out}")
    return out


def daily_post(trigger: str = "schedule") -> Dict[str, Any]:
    db = SessionLocal()
    try:
        return {"producer": producer.produce(db, trigger)}
    finally:
        db.close()


def weekly(trigger: str = "schedule") -> Dict[str, Any]:
    db = SessionLocal()
    out: Dict[str, Any] = {"started": datetime.utcnow().isoformat()}
    try:
        out["scout"] = scout.scout(db, trigger)
        out["analyst"] = analyst.analyse(db, trigger, weekly=True)
        out["planner"] = planner.plan(db, trigger)
    finally:
        db.close()
    logger.info(f"[Agents] weekly run finished: {out}")
    return out


def hourly() -> Dict[str, Any]:
    """Expire unanswered requests; pick up approved ones that were not executed (a crash
    mid-run); finish posts whose Instagram container was still processing."""
    db = SessionLocal()
    try:
        expired = manager.expire_proposals(db)
        resumed = 0
        for p in db.query(MkProposal).filter(MkProposal.status.in_(("checking", "running"))).all():
            runner.execute(db, p.id, trigger="resume")
            resumed += 1
        posts = 0
        for p in db.query(MkPost).filter(MkPost.status.in_(("approved", "publishing"))).all():
            publisher.publish(db, p.id, trigger="hourly")
            posts += 1
        try:
            reminded = publisher.review_reminders(db)
        except Exception as e:
            logger.warning(f"[Agents] review reminders: {e}")
            reminded = 0
        return {"expired": expired, "resumed": resumed, "posts": posts, "reminded": reminded}
    finally:
        db.close()


def post_digest(trigger: str = "schedule") -> Dict[str, Any]:
    """Every morning: one mail on what posted yesterday, what is scheduled today, what waits."""
    db = SessionLocal()
    try:
        with _run(db, "publisher", f"digest:{trigger}") as r:
            d = publisher.digest_text(db)
            r.log(d["text"])
            sent = manager.send_email(db, f"Feelivate posting · {d['date']}: {d['published']} posted, {d['today']} today", d["text"], r)
            r.summary = f"digest {d['date']} → {sent or 'dashboard only'}"
            return {**d, "sent_to": sent}
    finally:
        db.close()


def due_posts() -> Dict[str, Any]:
    """Every 5 minutes: post what the owner scheduled for now (or earlier)."""
    db = SessionLocal()
    try:
        now = datetime.utcnow()
        rows = db.query(MkPost).filter(MkPost.status == "scheduled", MkPost.scheduled_at <= now).order_by(MkPost.scheduled_at.asc()).all()
        out = []
        for p in rows:
            p.status = "approved"
            db.commit()
            out.append(publisher.publish(db, p.id, trigger="schedule"))
        return {"posted": len(out)}
    finally:
        db.close()


def refresh(trigger: str = "manual") -> Dict[str, Any]:
    """Pull from Meta now and work out the verdicts: collector → checker → analyst.
    No proposals, no email — the daily run does those. Used by the dashboard's
    "Refresh from Meta" and once at first boot when nothing has been fetched yet."""
    db = SessionLocal()
    try:
        out: Dict[str, Any] = {"collector": collector.collect(db, trigger)}
        out["checker"] = checker.check(db, trigger)
        out["analyst"] = analyst.analyse(db, trigger)
        return out
    finally:
        db.close()


def run_agent(name: str, trigger: str = "manual") -> Dict[str, Any]:
    """The dashboard's Run-now buttons."""
    if name not in AGENTS:
        raise ValueError(f"unknown agent {name}")
    db = SessionLocal()
    try:
        if name == "collector":
            return collector.collect(db, trigger)
        if name == "checker":
            return checker.check(db, trigger)
        if name == "analyst":
            return analyst.analyse(db, trigger)
        if name == "manager":
            return manager.manage(db, trigger)
        if name == "scout":
            return scout.scout(db, trigger)
        if name == "planner":
            return planner.plan(db, trigger)
        if name == "producer":
            return producer.produce(db, trigger)
        if name == "publisher":
            now = datetime.utcnow()
            for p in db.query(MkPost).filter(MkPost.status == "scheduled", MkPost.scheduled_at <= now).all():
                p.status = "approved"
            db.commit()
            pending = db.query(MkPost).filter(MkPost.status.in_(("approved", "publishing"))).all()
            if not pending:
                with _run(db, "publisher", trigger) as r:
                    r.skip("Nothing approved to post — say yes to a post on the Posting screen.")
                return {"status": "skipped"}
            return {"posts": [publisher.publish(db, p.id, trigger) for p in pending]}
        if name == "runner":
            with _run(db, "runner", trigger) as r:
                r.skip("The runner only acts on an approved request — approve one on the Approvals screen.")
            return {"status": "skipped"}
    finally:
        db.close()
    return {}
