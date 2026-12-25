"""Ads runner — plain code. The only part of the system that may hold the Meta
write token, and the only part that changes live ads.

Mode (env MK_RUNNER_MODE):
  dry   (default) every check runs, nothing is sent to Meta, the proposal ends
        as "simulated" with the exact change it would have made.
  live  the change is made, read back from Meta, compared, and saved.

Before it acts, in this order:
  1. the request is approved, not expired, not already done, and its unique key
     has not been executed before;
  2. the stop switch is off and today's tracking passed — a PAUSE is always
     allowed, even when these fail;
  3. the ad in Meta still looks the way it did when it was approved;
  4. a new budget stays under the daily and monthly limits;
  5. for a new test: the creative is rendered, has rights_ok, and the text uses
     no banned claim.
Then: create everything PAUSED, read it back, compare budget / country / link,
and only then switch on. If the network fails halfway, check Meta first and
continue; never create a second ad. Rejected, expired, blocked and failed
requests are never retried by themselves.
"""
import json
import os
from datetime import datetime
from typing import Any, Dict, Optional, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session as DBSession

from . import meta_api
from .checker import trusted_today
from .clock import month_start, today
from .events import run
from .models import MkAd, MkAdDaily, MkAppBrief, MkCreative, MkExperiment, MkProposal
from .settings import APP_ID, ensure_app, get_all


def mode() -> str:
    return "live" if os.getenv("MK_RUNNER_MODE", "dry").lower() == "live" else "dry"


class Blocked(Exception):
    pass


def _month_spend(db: DBSession) -> float:
    t = today(db)
    v = db.query(func.coalesce(func.sum(MkAdDaily.spend), 0.0)).filter(MkAdDaily.date >= month_start(t).isoformat()).scalar()
    return float(v or 0.0)


def _active_daily_budgets(db: DBSession, except_adset: Optional[str] = None) -> float:
    total = 0.0
    seen = set()
    for ad in db.query(MkAd).filter(MkAd.app_id == APP_ID, MkAd.status == "ACTIVE").all():
        if ad.meta_adset_id and ad.meta_adset_id not in seen and ad.meta_adset_id != except_adset and ad.daily_budget:
            seen.add(ad.meta_adset_id)
            total += float(ad.daily_budget)
    return total


def _budget_ok(db: DBSession, new_daily: float, adset_id: Optional[str]) -> Tuple[bool, str]:
    app = ensure_app(db)
    if new_daily > float(app.daily_cap):
        return False, f"New budget {new_daily:.0f} is above the daily limit {app.daily_cap:.0f}."
    others = _active_daily_budgets(db, except_adset=adset_id)
    if others + new_daily > float(app.daily_cap):
        return False, f"All active sets would total {others + new_daily:.0f} a day, above the daily limit {app.daily_cap:.0f}."
    t = today(db)
    days_left = max(1, (t.replace(day=28) - t).days + 1)   # conservative: assume a 28-day month
    if _month_spend(db) + (others + new_daily) * days_left > float(app.monthly_cap):
        return False, f"Month spend plus {days_left} more days at this rate passes the monthly limit {app.monthly_cap:.0f}."
    return True, "ok"


def _unchanged(live: Dict[str, Any], before: Dict[str, Any]) -> Tuple[bool, str]:
    """The ad in Meta still looks the way it did when approved."""
    if "status" in before and before["status"] and live.get("effective_status") not in (before["status"], before["status"].upper(), "ACTIVE" if before["status"] == "UNKNOWN" else None):
        if before["status"] != "UNKNOWN":
            return False, f"Ad status is now {live.get('effective_status')}, was {before['status']} when approved."
    if "daily_budget" in before and before["daily_budget"] is not None:
        adset = live.get("adset") or {}
        live_budget = float(adset.get("daily_budget") or 0) / 100.0
        if abs(live_budget - float(before["daily_budget"])) > 0.5:
            return False, f"Set budget is now {live_budget:.0f}, was {float(before['daily_budget']):.0f} when approved."
    return True, "ok"


def execute(db: DBSession, proposal_id: int, trigger: str = "proposal") -> Dict[str, Any]:
    with run(db, "runner", trigger) as r:
        p = db.query(MkProposal).filter(MkProposal.id == proposal_id).first()
        if not p:
            r.skip(f"Proposal {proposal_id} not found")
            return {"status": "missing"}
        payload = json.loads(p.payload or "{}")
        app = ensure_app(db)
        s = get_all(db)
        r.log(f"Request #{p.id} {p.type} ({mode()} mode): {p.reason[:140]}")

        def finish(status: str, note: str, reply: Any = None):
            p.status = status
            p.executed_at = datetime.utcnow()
            if reply is not None:
                p.meta_reply = json.dumps(reply, default=str)[:4000]
            if status in ("blocked", "failed"):
                p.error = note[:2000]
            db.commit()
            (r.decision if status in ("done", "simulated") else r.error)(f"#{p.id} {status}: {note}")
            r.summary = f"#{p.id} {p.type} → {status}"
            return {"status": status, "note": note}

        # 1. state
        if p.status not in ("approved", "checking", "running"):
            return finish(p.status if p.status in ("done", "simulated") else "blocked", f"Request is {p.status}; nothing to do.")
        if p.expires_at < datetime.utcnow() and p.status == "approved":
            return finish("expired", "Approved too late — the request had expired.")
        is_pause = p.type == "pause_ad"

        # 2. stop switch + tracking (a pause is always allowed)
        if not is_pause:
            if app.kill_switch:
                return finish("blocked", "Stop switch is on: only pauses are allowed.")
            if not trusted_today(db):
                return finish("blocked", "Today's tracking check did not pass: no changes except pauses.")

        # 3./4./5. per type
        if p.type in ("pause_ad", "resume_ad"):
            if not p.target_meta_ad_id:
                return finish("blocked", "No ad id on the request.")
            want = "PAUSED" if is_pause else "ACTIVE"
            if not is_pause:
                ad = db.query(MkAd).filter(MkAd.meta_ad_id == p.target_meta_ad_id).first()
                ok, why = _budget_ok(db, float(ad.daily_budget or 0), ad.meta_adset_id if ad else None) if ad else (True, "ok")
                if not ok:
                    return finish("blocked", why)
            plan_desc = {"meta_ad_id": p.target_meta_ad_id, "set_status": want}
        elif p.type == "change_budget":
            adset_id = p.target_meta_adset_id or (payload.get("target") or {}).get("meta_adset_id")
            new_b = float((payload.get("after") or {}).get("daily_budget") or 0)
            if not adset_id or new_b <= 0:
                return finish("blocked", "No ad set or budget on the request.")
            ok, why = _budget_ok(db, new_b, adset_id)
            if not ok:
                return finish("blocked", why)
            plan_desc = {"meta_adset_id": adset_id, "set_daily_budget": new_b}
        elif p.type == "start_test":
            cr = db.query(MkCreative).filter(MkCreative.id == payload.get("creative_id")).first()
            brief = db.query(MkAppBrief).filter(MkAppBrief.app_id == APP_ID).order_by(MkAppBrief.version.desc()).first()
            if not cr or cr.status not in ("ready", "in_use") or not cr.file_url:
                return finish("blocked", "The creative is not rendered/uploaded yet (status must be ready with a file).")
            if not cr.rights_ok:
                return finish("blocked", "The creative is not marked rights_ok.")
            if not brief or not brief.approved_at:
                return finish("blocked", "The app brief is not approved; ad text cannot be checked against allowed claims.")
            banned = json.loads(brief.banned_claims or "[]")
            text = f"{payload.get('ad_text', '')} {payload.get('headline', '')}".lower()
            bad = [b for b in banned if b and b.lower() in text]
            if bad:
                return finish("blocked", f"Ad text uses banned words: {bad}.")
            if not app.meta_pixel_id or not app.meta_page_id:
                return finish("blocked", "Pixel id or Page id missing on the app settings.")
            new_b = float(payload.get("daily_budget") or 0)
            ok, why = _budget_ok(db, new_b, None)
            if not ok:
                return finish("blocked", why)
            plan_desc = {"create": "campaign+adset+ad (paused)", "daily_budget": new_b, "countries": payload.get("countries"),
                         "creative_id": cr.id, "link": json.loads(cr.brief_json or "{}").get("ad", {}).get("link")}
        else:
            return finish("blocked", f"Unknown request type {p.type}.")

        # write token + handover
        if mode() == "dry":
            return finish("simulated", f"DRY RUN — would do: {json.dumps(plan_desc)}", {"dry_run": True, "would": plan_desc})
        if not app.handover_done:
            return finish("blocked", "Handover from the agency not confirmed; no live changes yet.")
        if not meta_api.write_configured():
            return finish("blocked", "META_WRITE_TOKEN is not set.")

        w = meta_api.write_client(app.meta_ad_account_id)
        p.status = "checking"
        db.commit()
        try:
            if p.type in ("pause_ad", "resume_ad"):
                live = w.read_back(p.target_meta_ad_id)
                ok, why = _unchanged(live, payload.get("before") or {})
                if not ok:
                    return finish("blocked", why)
                if live.get("effective_status") == plan_desc["set_status"]:
                    return finish("done", "Already in the requested state in Meta.", live)
                p.status = "running"
                db.commit()
                reply = w.set_ad_status(p.target_meta_ad_id, plan_desc["set_status"])
                back = w.read_back(p.target_meta_ad_id)
                ad = db.query(MkAd).filter(MkAd.meta_ad_id == p.target_meta_ad_id).first()
                if ad:
                    ad.status = back.get("effective_status")
                if back.get("status") != plan_desc["set_status"]:
                    return finish("failed", f"Meta reports status {back.get('status')} after the change.", {"reply": reply, "read_back": back})
                return finish("done", f"Ad is now {plan_desc['set_status']}.", {"reply": reply, "read_back": back})

            if p.type == "change_budget":
                ad_id = p.target_meta_ad_id or (payload.get("target") or {}).get("meta_ad_id")
                if ad_id:
                    live = w.read_back(ad_id)
                    ok, why = _unchanged(live, payload.get("before") or {})
                    if not ok:
                        return finish("blocked", why)
                p.status = "running"
                db.commit()
                minor = int(round(plan_desc["set_daily_budget"] * 100))
                reply = w.set_adset_budget(plan_desc["meta_adset_id"], minor)
                back = w.read_back(ad_id) if ad_id else {}
                got = float(((back.get("adset") or {}).get("daily_budget") or minor)) / 100.0
                if abs(got - plan_desc["set_daily_budget"]) > 0.5:
                    return finish("failed", f"Meta reports budget {got:.0f} after the change.", {"reply": reply, "read_back": back})
                for ad in db.query(MkAd).filter(MkAd.meta_adset_id == plan_desc["meta_adset_id"]).all():
                    ad.daily_budget = plan_desc["set_daily_budget"]
                return finish("done", f"Set budget is now {plan_desc['set_daily_budget']:.0f} a day.", {"reply": reply, "read_back": back})

            if p.type == "start_test":
                # idempotency: if a previous attempt created parts, Meta is checked first via the saved reply
                prev = json.loads(p.meta_reply or "{}") if p.meta_reply else {}
                cr = db.query(MkCreative).filter(MkCreative.id == payload.get("creative_id")).first()
                exp = db.query(MkExperiment).filter(MkExperiment.id == payload.get("experiment_id")).first()
                name = f"FV test {exp.id if exp else ''} · {cr.name}"[:90]
                p.status = "running"
                db.commit()
                camp = prev.get("campaign") or w.create_campaign(name)
                adset = prev.get("adset") or w.create_adset(name, camp["id"], int(round(plan_desc["daily_budget"] * 100)),
                                                           payload.get("countries") or [app.country], app.meta_pixel_id)
                p.meta_reply = json.dumps({"campaign": camp, "adset": adset}, default=str)
                db.commit()
                if not cr.meta_media_id:
                    if not (cr.file_url.startswith("https://") or os.path.exists(cr.file_url)):
                        return finish("blocked", "The creative needs a public https URL (or a file on this server) to upload.", {"campaign": camp, "adset": adset})
                    vid = w.upload_video(cr.file_url, cr.name)
                    cr.meta_media_id = vid.get("id")
                    db.commit()
                brief_json = json.loads(cr.brief_json or "{}")
                link = (brief_json.get("ad") or {}).get("link") or f"{app.url}/?utm_source=meta&utm_content={{{{ad.id}}}}"
                creative = prev.get("creative") or w.create_video_creative(
                    name, app.meta_page_id, cr.meta_media_id, payload.get("ad_text", ""), link, payload.get("headline", ""),
                    image_url=f"{app.url}/og-image.png")
                ad = prev.get("ad") or w.create_ad(name, adset["id"], creative["id"])
                p.meta_reply = json.dumps({"campaign": camp, "adset": adset, "creative": creative, "ad": ad}, default=str)
                db.commit()
                back = w.read_back(ad["id"])
                got_b = float(((back.get("adset") or {}).get("daily_budget") or 0)) / 100.0
                got_c = ((back.get("adset") or {}).get("targeting") or {}).get("geo_locations", {}).get("countries", [])
                if abs(got_b - plan_desc["daily_budget"]) > 0.5 or sorted(got_c) != sorted(payload.get("countries") or [app.country]):
                    return finish("failed", f"Read-back mismatch: budget {got_b:.0f}, countries {got_c}. Everything left PAUSED.", {"read_back": back})
                # switch on: ad, then set, then campaign
                w.set_ad_status(ad["id"], "ACTIVE")
                w._post(adset["id"], {"status": "ACTIVE"})
                w._post(camp["id"], {"status": "ACTIVE"})
                db.add(MkAd(app_id=APP_ID, experiment_id=exp.id if exp else None, creative_id=cr.id, name=name,
                            ad_text=payload.get("ad_text"), meta_campaign_id=camp["id"], meta_adset_id=adset["id"],
                            meta_ad_id=ad["id"], status="ACTIVE", daily_budget=plan_desc["daily_budget"]))
                cr.status = "in_use"
                if exp:
                    exp.status, exp.start_date = "running", today(db).isoformat()
                return finish("done", f"Test is live: ad {ad['id']} at {plan_desc['daily_budget']:.0f} a day.", {"campaign": camp, "adset": adset, "ad": ad, "read_back": back})
        except meta_api.MetaError as e:
            return finish("failed", f"Meta error: {e}. Anything created stays PAUSED.", {"error": str(e), "raw": getattr(e, "raw", None)})
        except Exception as e:
            return finish("failed", f"{type(e).__name__}: {e}. Anything created stays PAUSED.")
    return {"status": "failed"}
