"""Read-only view of the two product tables the agents need, reflected from the
shared database at runtime (no copy of the product's models here).

  users:    id, created_at, is_guest            — who is a real account
  sessions: user_id, plan_start_date, updated_at — when they first locked a week

Used only by attribution.backfill(); everything else the agents count comes
from their own mk_signups table, which the product writes at sign-up.
"""
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from loguru import logger
from sqlalchemy import MetaData, Table, inspect, select

from .db import product_engine as engine

_meta = MetaData()
_users: Optional[Table] = None
_sessions: Optional[Table] = None


def _load() -> bool:
    global _users, _sessions
    if _users is not None and _sessions is not None:
        return True
    try:
        names = set(inspect(engine).get_table_names())
        if "users" not in names or "sessions" not in names:
            return False
        _users = Table("users", _meta, autoload_with=engine)
        _sessions = Table("sessions", _meta, autoload_with=engine)
        return True
    except Exception as e:
        logger.debug(f"[Agents] product tables not available: {e}")
        return False


def real_accounts() -> List[Tuple[str, Optional[datetime]]]:
    """(user_id, created_at) for every non-guest account."""
    if not _load():
        return []
    cols = _users.c
    q = select(cols.id, cols.created_at)
    if "is_guest" in cols:
        q = q.where((cols.is_guest.is_(None)) | (cols.is_guest == 0))
    with engine.connect() as con:
        return [(r[0], r[1]) for r in con.execute(q).fetchall()]


def first_plan_dates() -> Dict[str, Optional[datetime]]:
    """user_id → earliest plan_start_date (as a datetime), for accounts that ever locked a week."""
    if not _load():
        return {}
    cols = _sessions.c
    if "plan_start_date" not in cols:
        return {}
    out: Dict[str, Optional[datetime]] = {}
    with engine.connect() as con:
        for uid, psd, upd in con.execute(select(cols.user_id, cols.plan_start_date, cols.updated_at).where(cols.plan_start_date.isnot(None))).fetchall():
            when = None
            try:
                when = datetime.fromisoformat(str(psd)[:10])
            except Exception:
                when = upd
            if uid not in out or (when and out[uid] and when < out[uid]):
                out[uid] = when
    return out
