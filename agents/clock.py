"""Dates in the ad account's time zone. "Yesterday" is decided there, not on the server."""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session as DBSession

from .settings import ensure_app


def account_tz(db: DBSession) -> ZoneInfo:
    try:
        return ZoneInfo(ensure_app(db).time_zone or "Asia/Kolkata")
    except Exception:
        return ZoneInfo("Asia/Kolkata")


def today(db: DBSession) -> date:
    return datetime.now(account_tz(db)).date()


def yesterday(db: DBSession) -> date:
    return today(db) - timedelta(days=1)


def day_bounds_utc(db: DBSession, d: date):
    """UTC-naive [start, end) for a local calendar day — mk_signups.created_at is UTC-naive."""
    tz = account_tz(db)
    start = datetime(d.year, d.month, d.day, tzinfo=tz).astimezone(timezone.utc).replace(tzinfo=None)
    return start, start + timedelta(days=1)


def month_start(d: date) -> date:
    return d.replace(day=1)


def week_start(d: date) -> date:
    return d - timedelta(days=6)   # a rolling seven days, including d
