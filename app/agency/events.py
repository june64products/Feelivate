"""agent_runs and agent_events: the trail every step leaves, and what the
dashboard's Agents screen shows live. Use as a context manager:

    with run(db, "analyst", trigger="schedule") as r:
        r.log("Labelled 4 ads")
        r.decision("Voice note clip → not working", {"spend": 500})
        r.usage(result)         # records model tokens/cost from llm.ask()
        r.summary = "4 ads labelled"
"""
import json
from datetime import datetime
from typing import Any, Dict, Optional

from loguru import logger
from sqlalchemy.orm import Session as DBSession

from .models import MkAgentEvent, MkAgentRun
from .settings import APP_ID


class Run:
    def __init__(self, db: DBSession, agent: str, trigger: str = "schedule"):
        self.db = db
        self.agent = agent
        self.row = MkAgentRun(app_id=APP_ID, agent=agent, trigger=trigger, status="running")
        db.add(self.row)
        db.commit()
        self.id = self.row.id
        self.summary: Optional[str] = None
        self.status = "ok"

    # ── logging ──
    def _ev(self, level: str, message: str, data: Optional[Dict[str, Any]] = None):
        try:
            self.db.add(MkAgentEvent(run_id=self.id, agent=self.agent, level=level, message=message[:2000],
                                     data=json.dumps(data, default=str)[:4000] if data else None))
            self.db.commit()
        except Exception as e:  # a log line must never break a run
            self.db.rollback()
            logger.debug(f"[Agency] event not saved: {e}")
        logger.info(f"[Agency:{self.agent}] {message}")

    def log(self, message: str, data: Optional[Dict[str, Any]] = None):
        self._ev("info", message, data)

    def warn(self, message: str, data: Optional[Dict[str, Any]] = None):
        self._ev("warn", message, data)

    def error(self, message: str, data: Optional[Dict[str, Any]] = None):
        self._ev("error", message, data)

    def decision(self, message: str, data: Optional[Dict[str, Any]] = None):
        self._ev("decision", message, data)

    def skip(self, reason: str):
        self.status = "skipped"
        self.summary = reason
        self._ev("warn", f"Skipped: {reason}")

    def usage(self, result):
        """Add the tokens and cost of one llm.ask() result to this run."""
        if not result or "_usage" not in result:
            return
        u = result["_usage"]
        self.row.model = u.get("model")
        self.row.tokens_in = (self.row.tokens_in or 0) + int(u.get("tokens_in", 0))
        self.row.tokens_out = (self.row.tokens_out or 0) + int(u.get("tokens_out", 0))
        self.row.cost = round((self.row.cost or 0.0) + float(u.get("cost", 0.0)), 6)
        self.db.commit()

    # ── context manager ──
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.row.ended_at = datetime.utcnow()
        if exc is not None:
            self.row.status = "failed"
            self.row.error = f"{exc_type.__name__}: {exc}"[:2000]
            self._ev("error", f"Failed: {exc_type.__name__}: {exc}")
        else:
            self.row.status = self.status
        self.row.summary = (self.summary or "")[:1000] or None
        try:
            self.db.commit()
        except Exception:
            self.db.rollback()
        # swallow: an agent failure is recorded, never propagated into the product
        return True


def run(db: DBSession, agent: str, trigger: str = "schedule") -> Run:
    return Run(db, agent, trigger)
