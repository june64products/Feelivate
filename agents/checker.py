"""Tracking checker — can the numbers be trusted today?

The maths is code. The AI is only asked to explain a problem in two lines.

Compares Meta's CompleteRegistration count with the app's own ad-attributed
sign-ups for yesterday (or the last three days together when sign-ups are
few). Rule of the plan: up to 20% apart → ok; 20–40% → warning; over 40%, or
Meta shows 0 while the app has ad sign-ups → broken, and the day's run gives
no advice and makes no change requests.

Known, expected gap: the Meta pixel on feelivate.com loads only after the
visitor allows it in the cookie bar, so Meta's count can run BELOW the app's
even when everything works. The checker says so instead of calling it broken
when the direction of the gap is that one.
"""
from datetime import timedelta
from typing import Any, Dict

from sqlalchemy import func
from sqlalchemy.orm import Session as DBSession

from . import llm, meta_api
from .clock import day_bounds_utc, yesterday
from .events import run
from .models import MkAdDaily, MkSignup, MkTrackingCheck
from .settings import APP_ID, get_all


def _app_count(db: DBSession, start_day, days: int) -> int:
    lo, _ = day_bounds_utc(db, start_day - timedelta(days=days - 1))
    _, hi = day_bounds_utc(db, start_day)
    return db.query(MkSignup).filter(MkSignup.created_at >= lo, MkSignup.created_at < hi,
                                     MkSignup.ad_id.isnot(None)).count()


def _meta_count(db: DBSession, start_day, days: int) -> int:
    ds = [(start_day - timedelta(days=i)).isoformat() for i in range(days)]
    v = db.query(func.coalesce(func.sum(MkAdDaily.meta_signups), 0)).filter(MkAdDaily.date.in_(ds)).scalar()
    return int(v or 0)


def _spend(db: DBSession, start_day, days: int) -> float:
    ds = [(start_day - timedelta(days=i)).isoformat() for i in range(days)]
    v = db.query(func.coalesce(func.sum(MkAdDaily.spend), 0.0)).filter(MkAdDaily.date.in_(ds)).scalar()
    return float(v or 0.0)


def check(db: DBSession, trigger: str = "schedule") -> Dict[str, Any]:
    with run(db, "checker", trigger) as r:
        s = get_all(db)
        y = yesterday(db)
        existing = db.query(MkTrackingCheck).filter(MkTrackingCheck.app_id == APP_ID, MkTrackingCheck.date == y.isoformat()).first()
        row = existing or MkTrackingCheck(app_id=APP_ID, date=y.isoformat())

        if not meta_api.read_configured():
            row.result, row.note, row.window_days = "no_token", "Meta read token not set; only the app's own counts exist today.", 1
            row.app_count = _app_count(db, y, 1)
            row.meta_count = 0
            if not existing:
                db.add(row)
            db.commit()
            r.skip(row.note)
            return {"result": row.result, "note": row.note}

        days = 1
        app_c = _app_count(db, y, 1)
        if app_c < int(s["tracking_low_volume"]):
            days = 3
        app_c = _app_count(db, y, days)
        meta_c = _meta_count(db, y, days)
        spend = _spend(db, y, days)
        r.log(f"Window {days} day(s) ending {y}: Meta {meta_c}, app {app_c}, spend {spend:.0f}")

        if app_c == 0 and meta_c == 0:
            result = "no_data"
            note = ("No ad sign-ups on either side" + (" while money was spent — watch the next days." if spend > 0 else "; nothing to compare yet."))
        elif meta_c == 0 and app_c > 0:
            result = "broken"
            note = f"Meta shows 0 sign-ups while the app recorded {app_c} from ads. Pixel or event not firing."
        else:
            diff = abs(meta_c - app_c) / max(app_c, 1) * 100.0
            if diff <= float(s["tracking_ok_pct"]):
                result, note = "ok", f"Within {diff:.0f}%."
            elif diff <= float(s["tracking_warn_pct"]):
                result, note = "warning", f"{diff:.0f}% apart."
            else:
                result, note = "broken", f"{diff:.0f}% apart."
            if meta_c < app_c and result != "ok":
                note += " Meta is lower: the pixel loads only after cookie consent, so some sign-ups are never reported to Meta. The app's count is the true one."
                # an under-count caused by consent is not a broken pipeline
                if result == "broken" and app_c >= 3 and meta_c > 0:
                    result = "warning"

        # The AI only explains a problem, never decides whether there is one.
        if result in ("warning", "broken"):
            res = llm.ask(
                "Two sign-up counts for the same days disagree. Explain in at most two short sentences, "
                "for a founder, the most likely cause and the one check to do first. Reply as JSON "
                '{"explanation": "..."}.\n'
                f"Meta CompleteRegistration: {meta_c}. App sign-ups attributed to ads: {app_c}. Days: {days}. "
                f"Spend: {spend:.0f}. Known: the pixel fires only after cookie consent on the site; "
                "sign-ups come from a landing page with utm_content=ad id.",
                model=str(s["llm_model"]), max_output_tokens=200,
            )
            r.usage(res)
            if res and isinstance(res.get("explanation"), str):
                note += " " + res["explanation"].strip()[:400]

        row.window_days, row.meta_count, row.app_count, row.result, row.note = days, meta_c, app_c, result, note
        if not existing:
            db.add(row)
        db.commit()
        r.decision(f"Tracking {result.upper()}: {note}", {"meta": meta_c, "app": app_c, "days": days})
        r.summary = f"{result}: Meta {meta_c} vs app {app_c} over {days} day(s)"
        return {"result": result, "note": note, "meta": meta_c, "app": app_c, "days": days}
    return {"result": "failed"}


def trusted_today(db: DBSession) -> bool:
    """ok and no_data allow advice and changes; warning allows advice only; broken/no_token allow neither
    (a pause is always allowed, see runner)."""
    y = yesterday(db)
    row = db.query(MkTrackingCheck).filter(MkTrackingCheck.app_id == APP_ID, MkTrackingCheck.date == y.isoformat()).first()
    return bool(row and row.result in ("ok", "no_data"))


def latest(db: DBSession):
    return db.query(MkTrackingCheck).filter(MkTrackingCheck.app_id == APP_ID).order_by(MkTrackingCheck.date.desc()).first()
