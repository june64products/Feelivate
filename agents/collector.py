"""Collector — plain code, no AI. Copies the last 7 days of ad results and the
app's own sign-up counts into the shared memory.

Pulls 7 days every time and REPLACES the rows: Meta restates old numbers for
a day or two after the fact. Safe to run twice.
"""
from datetime import datetime, timedelta
from typing import Any, Dict

from sqlalchemy.orm import Session as DBSession

from . import meta_api
from .clock import today, yesterday
from .events import run
from .models import MkAd, MkAdDaily, MkSignup
from .settings import APP_ID, ensure_app


def collect(db: DBSession, trigger: str = "schedule") -> Dict[str, Any]:
    with run(db, "collector", trigger) as r:
        app = ensure_app(db)
        t = today(db)
        y = yesterday(db)
        since = t - timedelta(days=7)
        r.log(f"Window {since} → {y} (account zone {app.time_zone})")

        # App sign-ups are always available; count them for the window.
        app_total = db.query(MkSignup).filter(MkSignup.created_at >= datetime.combine(since, datetime.min.time())).count()
        app_from_ads = db.query(MkSignup).filter(
            MkSignup.created_at >= datetime.combine(since, datetime.min.time()),
            MkSignup.ad_id.isnot(None),
        ).count()
        r.log(f"App sign-ups in window: {app_total} total, {app_from_ads} from ads")

        if not meta_api.read_configured():
            r.skip("Meta read token or ad account id not set — ad results not pulled")
            return {"status": "no_token", "app_total": app_total, "app_from_ads": app_from_ads}

        client = meta_api.read_client(app.meta_ad_account_id)

        # 1. the ads themselves
        try:
            ads = client.ads()
        except meta_api.MetaError as e:
            r.error(f"Meta refused the ads list: {e}")
            return {"status": "failed", "error": str(e)}
        seen = 0
        for a in ads:
            adset = a.get("adset") or {}
            budget = adset.get("daily_budget")
            row = db.query(MkAd).filter(MkAd.meta_ad_id == a["id"]).first()
            if not row:
                row = MkAd(app_id=APP_ID, meta_ad_id=a["id"])
                db.add(row)
            row.name = a.get("name")
            row.meta_adset_id = a.get("adset_id") or adset.get("id")
            row.meta_campaign_id = a.get("campaign_id") or (a.get("campaign") or {}).get("id")
            row.status = a.get("effective_status") or a.get("status")
            row.daily_budget = (float(budget) / 100.0) if budget else None   # minor units → major
            creative = a.get("creative") or {}
            row.ad_text = (creative.get("body") or creative.get("title") or None)
            row.last_seen = datetime.utcnow()
            seen += 1
        db.commit()
        r.log(f"Ads in account: {seen}")

        # 2. seven days of results, replaced
        try:
            rows = client.insights(since, y)
        except meta_api.MetaError as e:
            r.error(f"Meta refused insights: {e}")
            return {"status": "failed", "error": str(e), "ads": seen}
        written = 0
        for d in rows:
            if not d.get("meta_ad_id") or not d.get("date"):
                continue
            row = db.query(MkAdDaily).filter(MkAdDaily.meta_ad_id == d["meta_ad_id"], MkAdDaily.date == d["date"]).first()
            if not row:
                row = MkAdDaily(app_id=APP_ID, meta_ad_id=d["meta_ad_id"], date=d["date"])
                db.add(row)
            row.spend = float(d.get("spend") or 0)
            row.impressions = int(d.get("impressions") or 0)
            row.reach = int(d.get("reach") or 0)
            row.clicks = int(d.get("clicks") or 0)
            row.link_clicks = int(d.get("link_clicks") or 0)
            row.meta_signups = int(d.get("meta_signups") or 0)
            row.pulled_at = datetime.utcnow()
            written += 1
            # an ad that has results but was not in the list (deleted/archived) still gets a row
            if not db.query(MkAd).filter(MkAd.meta_ad_id == d["meta_ad_id"]).first():
                db.add(MkAd(app_id=APP_ID, meta_ad_id=d["meta_ad_id"], name=d.get("ad_name"),
                            meta_adset_id=d.get("adset_id"), meta_campaign_id=d.get("campaign_id"), status="UNKNOWN"))
        db.commit()
        spend = round(sum(float(x.get("spend") or 0) for x in rows), 2)
        r.log(f"Daily rows written: {written} · spend in window {app.currency} {spend}")
        r.summary = f"{seen} ads, {written} day-rows, {app.currency} {spend} in 7 days; app sign-ups {app_total} ({app_from_ads} from ads)"
        return {"status": "ok", "ads": seen, "rows": written, "spend": spend,
                "app_total": app_total, "app_from_ads": app_from_ads}
    return {"status": "failed"}
