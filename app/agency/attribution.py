"""Sign-up tracking: the ad a sign-up came from, and whether they ever locked a week.

The browser keeps the first-touch UTM values (lib/attribution.ts) and sends
them with sign-up, Google sign-in and guest claim. We store the ad id and the
UTM labels against the user id — nothing else. `first_plan_at` is stamped the
first time that user locks a week: cheap sign-ups who never lock are not a win.
"""
from datetime import datetime
from typing import Any, Dict, Optional

from loguru import logger
from sqlalchemy.orm import Session as DBSession

from .models import MkSignup
from .settings import APP_ID

_UTM_KEYS = ("utm_source", "utm_medium", "utm_campaign", "utm_content", "landing_path")


def _ad_id_from(attr: Dict[str, Any]) -> Optional[str]:
    """Meta fills {{ad.id}} with a long number; anything else in utm_content is a label, not an ad."""
    for k in ("ad_id", "utm_content"):
        v = str(attr.get(k) or "").strip()
        if v.isdigit() and len(v) >= 10:
            return v
    return None


def record_signup(db: DBSession, user_id: str, attribution: Optional[Dict[str, Any]], method: str,
                  created_at: Optional[datetime] = None) -> None:
    """Idempotent per user. Never raises — tracking must not break sign-up."""
    try:
        if db.query(MkSignup).filter(MkSignup.user_id == user_id).first():
            return
        attr = {k: (str(v)[:200] if v is not None else None) for k, v in (attribution or {}).items() if k in _UTM_KEYS or k == "ad_id"}
        row = MkSignup(app_id=APP_ID, user_id=user_id, method=method, ad_id=_ad_id_from(attr),
                       utm_source=attr.get("utm_source"), utm_medium=attr.get("utm_medium"),
                       utm_campaign=attr.get("utm_campaign"), utm_content=attr.get("utm_content"),
                       landing_path=attr.get("landing_path"))
        if created_at:
            row.created_at = created_at
        db.add(row)
        db.commit()
    except Exception as e:
        db.rollback()
        logger.warning(f"[Agency] sign-up attribution not recorded: {e}")


def mark_first_plan(db: DBSession, user_id: str, when: Optional[datetime] = None) -> None:
    try:
        row = db.query(MkSignup).filter(MkSignup.user_id == user_id).first()
        if row and not row.first_plan_at:
            row.first_plan_at = when or datetime.utcnow()
            db.commit()
    except Exception as e:
        db.rollback()
        logger.warning(f"[Agency] first plan not recorded: {e}")


def backfill(db: DBSession) -> int:
    """One row per existing real account, so the counts are whole from day one."""
    from ..models import Session as Sess, User
    from sqlalchemy import or_
    n = 0
    try:
        have = {r.user_id for r in db.query(MkSignup.user_id).all()}
        users = db.query(User).filter(or_(User.is_guest.is_(None), User.is_guest == 0)).all()
        for u in users:
            if u.id in have:
                continue
            first = (db.query(Sess).filter(Sess.user_id == u.id, Sess.plan_start_date.isnot(None))
                     .order_by(Sess.plan_start_date.asc()).first())
            when = None
            if first and first.plan_start_date:
                try:
                    when = datetime.fromisoformat(str(first.plan_start_date)[:10])
                except Exception:
                    when = first.updated_at
            db.add(MkSignup(app_id=APP_ID, user_id=u.id, method="backfill", created_at=u.created_at or datetime.utcnow(),
                            first_plan_at=when))
            n += 1
        if n:
            db.commit()
    except Exception as e:
        db.rollback()
        logger.warning(f"[Agency] backfill skipped: {e}")
    return n
