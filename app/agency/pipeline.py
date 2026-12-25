"""The daily and weekly runs, in the order of the plan, idempotent per day.

  06:30 collect → 06:45 tracking check → 07:00 analyst → 07:20 manager → 07:30 report sent
  (account time; one scheduler job at 01:00 UTC covers an IST account)

If tracking is broken the run still sends a report, but the manager gives no
advice and proposes no change. If a step fails, the next ones still run and
the report says what is missing. A second run on the same day makes no second
report or request (the manager checks before writing).
"""
from datetime import datetime
from typing import Any, Dict

from loguru import logger

from ..database import SessionLocal
from . import analyst, checker, collector, manager, planner, runner, scout
from .events import run as _run
from .models import MkProposal

AGENTS = ("collector", "checker", "analyst", "manager", "scout", "planner", "runner")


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
    """Expire unanswered requests; pick up approved ones that were not executed (a crash mid-run)."""
    db = SessionLocal()
    try:
        expired = manager.expire_proposals(db)
        pending = db.query(MkProposal).filter(MkProposal.status.in_(("checking", "running"))).all()
        resumed = 0
        for p in pending:
            runner.execute(db, p.id, trigger="resume")
            resumed += 1
        return {"expired": expired, "resumed": resumed}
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
        if name == "runner":
            with _run(db, "runner", trigger) as r:
                r.skip("The runner only acts on an approved request — approve one on the Approvals screen.")
            return {"status": "skipped"}
    finally:
        db.close()
    return {}
