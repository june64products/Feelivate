"""Where a sign-up came from — the product's only link to the marketing agents.

The agents are a separate service (repo folder `agency/`, branch `agents`) that
reads this one table. The product writes two facts at the only moments it knows
them: the ad/UTM labels the browser kept when the account was created, and the
first time that account locked a week. Nothing personal is stored here — an ad
id, the UTM labels, timestamps — against the user id.

Both functions are no-ops on any error: marketing bookkeeping must never break
sign-up or a plan lock.
"""
from datetime import datetime
from typing import Any, Dict, Optional

from loguru import logger
from sqlalchemy import Column, DateTime, Integer, String, UniqueConstraint
from sqlalchemy.orm import Session as DBSession

from .database import Base, engine

_UTM_KEYS = ("utm_source", "utm_medium", "utm_campaign", "utm_content", "landing_path")


class SignupSource(Base):
    """Mirrors the agents' mk_signups table (agency/agents/models.py); keep the columns in step."""
    __tablename__ = "mk_signups"
    __table_args__ = (UniqueConstraint("user_id", name="uq_mk_signups_user"), {"extend_existing": True})
    id = Column(Integer, primary_key=True)
    app_id = Column(String, index=True, nullable=False, default="feelivate")
    user_id = Column(String, index=True, nullable=False)
    ad_id = Column(String, nullable=True, index=True)
    utm_source = Column(String, nullable=True)
    utm_medium = Column(String, nullable=True)
    utm_campaign = Column(String, nullable=True)
    utm_content = Column(String, nullable=True)
    landing_path = Column(String, nullable=True)
    country = Column(String, nullable=True)
    method = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    first_plan_at = Column(DateTime, nullable=True)


_ready = False


def _ensure_table() -> None:
    global _ready
    if not _ready:
        Base.metadata.create_all(bind=engine, tables=[SignupSource.__table__])
        _ready = True


def _ad_id_from(attr: Dict[str, Any]) -> Optional[str]:
    """Meta fills {{ad.id}} with a long number; anything else in utm_content is a label."""
    for k in ("ad_id", "utm_content"):
        v = str(attr.get(k) or "").strip()
        if v.isdigit() and len(v) >= 10:
            return v
    return None


def record_signup(db: DBSession, user_id: str, attribution: Optional[Dict[str, Any]], method: str) -> None:
    try:
        _ensure_table()
        if db.query(SignupSource).filter(SignupSource.user_id == user_id).first():
            return
        attr = {k: (str(v)[:200] if v is not None else None) for k, v in (attribution or {}).items() if k in _UTM_KEYS or k == "ad_id"}
        db.add(SignupSource(user_id=user_id, method=method, ad_id=_ad_id_from(attr),
                            utm_source=attr.get("utm_source"), utm_medium=attr.get("utm_medium"),
                            utm_campaign=attr.get("utm_campaign"), utm_content=attr.get("utm_content"),
                            landing_path=attr.get("landing_path")))
        db.commit()
    except Exception as e:
        db.rollback()
        logger.warning(f"[MarketingSource] sign-up source not recorded: {e}")


def mark_first_plan(db: DBSession, user_id: str) -> None:
    try:
        _ensure_table()
        row = db.query(SignupSource).filter(SignupSource.user_id == user_id).first()
        if row and not row.first_plan_at:
            row.first_plan_at = datetime.utcnow()
            db.commit()
    except Exception as e:
        db.rollback()
        logger.warning(f"[MarketingSource] first plan not recorded: {e}")
