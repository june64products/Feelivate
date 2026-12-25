"""Sign-up attribution, agents' side.

The PRODUCT writes mk_signups at sign-up (app/marketing_source.py in the product
repo): the ad id and UTM labels the browser kept, and first_plan_at when that
account first locks a week. The agents only read it — and, once, backfill a row
for every account that existed before the table did, so the counts are whole.
"""
from datetime import datetime

from loguru import logger
from sqlalchemy.orm import Session as DBSession

from . import product
from .models import MkSignup
from .settings import APP_ID


def backfill(db: DBSession) -> int:
    n = 0
    try:
        have = {r.user_id for r in db.query(MkSignup.user_id).all()}
        plans = product.first_plan_dates()
        for uid, created in product.real_accounts():
            if uid in have:
                continue
            db.add(MkSignup(app_id=APP_ID, user_id=uid, method="backfill", created_at=created or datetime.utcnow(),
                            first_plan_at=plans.get(uid)))
            n += 1
        if n:
            db.commit()
    except Exception as e:
        db.rollback()
        logger.warning(f"[Agency] backfill skipped: {e}")
    return n
