"""The scheduled runs, in the order of the plan, idempotent per day.

Ads department (account time):
  06:30 collect → 06:45 tracking check → 07:00 analyst → 07:20 manager → 07:30 report sent
  (one scheduler job at the local 06:30)
Posting department:
  05:30 producer writes today's video brief; the render worker on the Mac picks it up;
  once rendered the post waits for a yes (or goes out on its own with auto_publish).
Shared, Mondays 07:45: scout → analyst (weekly) → planner.
Hourly: expire unanswered requests, resume interrupted runs, finish Instagram containers.

If tracking is broken the daily run still sends a report, but the manager gives no advice
and proposes no change. If a step fails, the next ones still run. A second run on the
same day makes no second report, request or video.
"""
from datetime import datetime
from typing import Any, Dict

from loguru import logger

from ..database import SessionLocal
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
    logger.info(f"[Agency] daily run finished: {out}")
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
    logger.info(f"[Agency] weekly run finished: {out}")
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
        return {"expired": expired, "resumed": resumed, "posts": posts}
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
