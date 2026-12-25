"""Where a sign-up came from — the product's only link to the marketing agents.

The agents are a separate service (repo folder `agents/`, branch `agents`) that
reads this one table. The product writes two facts at the only moments it knows
them: the ad/UTM labels the browser kept when the account was created, and the
first time that account locked a week. Nothing personal is stored here — an ad
id, the UTM labels, timestamps — against the user id.

Both functions are no-ops on any error: marketing bookkeeping must never break
sign-up or a plan lock.
"""
import os
from datetime import datetime
from typing import Any, Dict, Optional

from loguru import logger
from sqlalchemy import Column, DateTime, Integer, String, UniqueConstraint, create_engine
from sqlalchemy.orm import Session as DBSession, sessionmaker

from .database import Base, engine

_UTM_KEYS = ("utm_source", "utm_medium", "utm_campaign", "utm_content", "landing_path")


def _agents_url() -> str:
    """The agents' own database (MK_DATABASE_URL, e.g. Supabase). Empty = the product's."""
    url = (os.getenv("MK_DATABASE_URL") or "").strip()
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    if url.startswith("postgresql") and "sslmode=" not in url:
        url += ("&" if "?" in url else "?") + "sslmode=require"
    return url


_agents_engine = None
_AgentsSession = None
_agents_broken = False       # MK_DATABASE_URL set but unusable: record nothing rather than write into the product's DB
if _agents_url():
    try:
        _u = _agents_url()
        _agents_engine = create_engine(_u, pool_pre_ping=True, **({} if _u.startswith("sqlite") else
                                       {"pool_size": 1, "max_overflow": 2, "pool_recycle": 900, "connect_args": {"connect_timeout": 5}}),
                                       **({"connect_args": {"check_same_thread": False}} if _u.startswith("sqlite") else {}))
        _AgentsSession = sessionmaker(autocommit=False, autoflush=False, bind=_agents_engine)
    except Exception as _e:
        _agents_broken = True
        logger.warning(f"[MarketingSource] MK_DATABASE_URL is not a usable database URL; sign-up sources will not be recorded: {_e}")


class SignupSource(Base):
    """Mirrors the agents' mk_signups table (agents/models.py); keep the columns in step."""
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
    if _agents_broken:
        raise RuntimeError("MK_DATABASE_URL is set but unusable")
    if not _ready:
        Base.metadata.create_all(bind=_agents_engine or engine, tables=[SignupSource.__table__])
        _ready = True


def _session(db: DBSession) -> DBSession:
    """The product's session, or a short one on the agents' database when that is separate."""
    return _AgentsSession() if _AgentsSession else db


def _done(s: DBSession, db: DBSession) -> None:
    if s is not db:
        s.close()


def _ad_id_from(attr: Dict[str, Any]) -> Optional[str]:
    """Meta fills {{ad.id}} with a long number; anything else in utm_content is a label."""
    for k in ("ad_id", "utm_content"):
        v = str(attr.get(k) or "").strip()
        if v.isdigit() and len(v) >= 10:
            return v
    return None


def record_signup(db: DBSession, user_id: str, attribution: Optional[Dict[str, Any]], method: str) -> None:
    s = db
    try:
        _ensure_table()
        s = _session(db)
        if s.query(SignupSource).filter(SignupSource.user_id == user_id).first():
            return
        attr = {k: (str(v)[:200] if v is not None else None) for k, v in (attribution or {}).items() if k in _UTM_KEYS or k == "ad_id"}
        s.add(SignupSource(user_id=user_id, method=method, ad_id=_ad_id_from(attr),
                           utm_source=attr.get("utm_source"), utm_medium=attr.get("utm_medium"),
                           utm_campaign=attr.get("utm_campaign"), utm_content=attr.get("utm_content"),
                           landing_path=attr.get("landing_path")))
        s.commit()
    except Exception as e:
        try:
            s.rollback()
        except Exception:
            pass
        logger.warning(f"[MarketingSource] sign-up source not recorded: {e}")
    finally:
        _done(s, db)


def mark_first_plan(db: DBSession, user_id: str) -> None:
    s = db
    try:
        _ensure_table()
        s = _session(db)
        row = s.query(SignupSource).filter(SignupSource.user_id == user_id).first()
        if row and not row.first_plan_at:
            row.first_plan_at = datetime.utcnow()
            s.commit()
    except Exception as e:
        try:
            s.rollback()
        except Exception:
            pass
        logger.warning(f"[MarketingSource] first plan not recorded: {e}")
    finally:
        _done(s, db)
