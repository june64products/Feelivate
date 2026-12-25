"""Manager — order, conflicts, the report, and the change requests that need a yes.

Plain code decides the order of steps and every number. The AI is used for one
thing: turning the numbers into one page of simple English. Without a working
model the same page is written from a template, so the report always goes out.

The daily report, always in this order:
  Money · Results · Ads · Done · Needs a yes
"""
import json
import os
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from loguru import logger
from sqlalchemy import func
from sqlalchemy.orm import Session as DBSession

from . import llm
from .analyst import ad_stats
from .checker import latest as latest_check
from .clock import day_bounds_utc, month_start, today, yesterday
from .events import run
from .models import MkAd, MkAdDaily, MkProposal, MkReport, MkSignup
from .settings import APP_ID, ensure_app, get_all, report_emails

DASHBOARD_URL = os.getenv("MK_DASHBOARD_URL", "https://p01--emotion-time-travel--gtj4tlnzj5vy.code.run/agency/")


# ── numbers (code) ──────────────────────────────────────────────────────────

def _spend_between(db: DBSession, d0, d1) -> float:
    v = db.query(func.coalesce(func.sum(MkAdDaily.spend), 0.0)).filter(MkAdDaily.date >= d0.isoformat(), MkAdDaily.date <= d1.isoformat()).scalar()
    return float(v or 0.0)


def _signups_between(db: DBSession, d0, d1, ads_only: bool = False):
    lo, _ = day_bounds_utc(db, d0)
    _, hi = day_bounds_utc(db, d1)
    q = db.query(MkSignup).filter(MkSignup.created_at >= lo, MkSignup.created_at < hi)
    if ads_only:
        q = q.filter(MkSignup.ad_id.isnot(None))
    total = q.count()
    plans = q.filter(MkSignup.first_plan_at.isnot(None)).count()
    return total, plans


def numbers(db: DBSession) -> Dict[str, Any]:
    app = ensure_app(db)
    s = get_all(db)
    t, y = today(db), yesterday(db)
    wk0 = y - timedelta(days=6)
    m0 = month_start(y)
    spend_y = _spend_between(db, y, y)
    spend_w = _spend_between(db, wk0, y)
    spend_m = _spend_between(db, m0, y)
    su_y, pl_y = _signups_between(db, y, y)
    su_w, pl_w = _signups_between(db, wk0, y)
    su_m, pl_m = _signups_between(db, m0, y)
    ad_y, _ = _signups_between(db, y, y, ads_only=True)
    ad_w, adpl_w = _signups_between(db, wk0, y, ads_only=True)
    check = latest_check(db)
    stats = ad_stats(db, 7)
    done = db.query(MkProposal).filter(MkProposal.app_id == APP_ID, MkProposal.status.in_(("done", "simulated", "failed", "blocked")),
                                       MkProposal.executed_at >= datetime.utcnow() - timedelta(hours=24)).all()
    open_props = db.query(MkProposal).filter(MkProposal.app_id == APP_ID, MkProposal.status == "proposed").all()
    return {
        "date": y.isoformat(), "today": t.isoformat(), "currency": app.currency,
        "money": {"spent_yesterday": round(spend_y, 2), "spent_week": round(spend_w, 2), "spent_month": round(spend_m, 2),
                  "daily_cap": app.daily_cap, "monthly_cap": app.monthly_cap, "kill_switch": bool(app.kill_switch)},
        "results": {"signups_yesterday": su_y, "signups_week": su_w, "signups_month": su_m,
                    "from_ads_yesterday": ad_y, "from_ads_week": ad_w,
                    "first_plans_yesterday": pl_y, "first_plans_week": pl_w, "first_plans_from_ads_week": adpl_w,
                    "cost_per_signup_week": round(spend_w / ad_w, 2) if ad_w else None,
                    "cost_per_plan_week": round(spend_w / adpl_w, 2) if adpl_w else None,
                    "target_cost": app.target_cost},
        "tracking": {"result": check.result if check else "none", "note": check.note if check else "No check yet.",
                     "meta": check.meta_count if check else 0, "app": check.app_count if check else 0,
                     "date": check.date if check else None},
        "ads": stats,
        "done": [{"id": p.id, "type": p.type, "status": p.status, "reason": p.reason, "decided_by": p.decided_by,
                  "executed_at": p.executed_at.isoformat() if p.executed_at else None} for p in done],
        "needs_yes": [{"id": p.id, "type": p.type, "reason": p.reason, "expires_at": p.expires_at.isoformat()} for p in open_props],
        "meta_configured": bool(os.getenv("META_READ_TOKEN")),
        "llm": llm.available(),
    }


# ── proposals (code) ────────────────────────────────────────────────────────

def _propose(db: DBSession, *, type_: str, unique_key: str, reason: str, payload: Dict[str, Any],
             ad_id: Optional[str], adset_id: Optional[str], ttl_hours: int, r) -> Optional[MkProposal]:
    if db.query(MkProposal).filter(MkProposal.unique_key == unique_key).first():
        return None
    p = MkProposal(app_id=APP_ID, type=type_, target_meta_ad_id=ad_id, target_meta_adset_id=adset_id,
                   payload=json.dumps(payload, default=str), reason=reason, unique_key=unique_key,
                   expires_at=datetime.utcnow() + timedelta(hours=ttl_hours), proposed_by="manager")
    db.add(p)
    db.commit()
    r.decision(f"Needs a yes: {type_} — {reason}", {"proposal_id": p.id})
    return p


def make_proposals(db: DBSession, n: Dict[str, Any], r) -> int:
    s = get_all(db)
    ttl = int(s["proposal_ttl_hours"])
    if n["money"]["kill_switch"]:
        r.warn("Stop switch is on: no new change requests today")
        return 0
    if n["tracking"]["result"] in ("broken", "no_token"):
        r.warn(f"Tracking {n['tracking']['result']}: no advice and no change requests today")
        return 0
    week = yesterday(db).isocalendar()[1]
    made = 0
    y = n["date"]
    for ad in n["ads"]:
        if ad["verdict"] == "not_working" and (ad["status"] or "").upper() in ("ACTIVE", "UNKNOWN"):
            p = _propose(db, type_="pause_ad", unique_key=f"pause:{ad['meta_ad_id']}:w{week}",
                         reason=f"{ad['name']}: {ad['verdict_reason']}",
                         payload={"target": {"meta_ad_id": ad["meta_ad_id"]}, "before": {"status": ad["status"]},
                                  "after": {"status": "PAUSED"},
                                  "evidence": {"to": y, "days": 7, "spend": ad["spend"], "signups": ad["signups"], "meta_signups": ad["meta_signups"]}},
                         ad_id=ad["meta_ad_id"], adset_id=ad["adset_id"], ttl_hours=ttl, r=r)
            made += bool(p)
        if ad["verdict"] == "working" and ad["signups"] >= int(s["winner_min_signups"]) and ad["daily_budget"] and ad["adset_id"]:
            # raise the winner's set by the step, once in 7 days, inside the caps
            recent = db.query(MkProposal).filter(MkProposal.type == "change_budget", MkProposal.target_meta_adset_id == ad["adset_id"],
                                                 MkProposal.created_at >= datetime.utcnow() - timedelta(days=7)).first()
            new_budget = round(ad["daily_budget"] * (1 + float(s["raise_step"])), 0)
            if not recent and new_budget <= float(n["money"]["daily_cap"]):
                p = _propose(db, type_="change_budget", unique_key=f"raise:{ad['adset_id']}:w{week}",
                             reason=f"{ad['name']} is working ({ad['signups']} sign-ups at {ad['cost_per_signup']:.0f}). Raise its set from {ad['daily_budget']:.0f} to {new_budget:.0f} a day ({int(float(s['raise_step']) * 100)}%, the maximum step).",
                             payload={"target": {"meta_adset_id": ad["adset_id"], "meta_ad_id": ad["meta_ad_id"]},
                                      "before": {"daily_budget": ad["daily_budget"]}, "after": {"daily_budget": new_budget},
                                      "evidence": {"to": y, "days": 7, "spend": ad["spend"], "signups": ad["signups"]}},
                             ad_id=ad["meta_ad_id"], adset_id=ad["adset_id"], ttl_hours=ttl, r=r)
                made += bool(p)
    return made


def expire_proposals(db: DBSession) -> int:
    now = datetime.utcnow()
    rows = db.query(MkProposal).filter(MkProposal.status == "proposed", MkProposal.expires_at < now).all()
    for p in rows:
        p.status = "expired"
    if rows:
        db.commit()
    return len(rows)


# ── the page (AI explains, code is the source) ───────────────────────────────

def _template_report(n: Dict[str, Any]) -> str:
    c = n["currency"]
    m, res, tr = n["money"], n["results"], n["tracking"]
    lines = [f"Marketing report for {n['date']}", ""]
    lines += ["MONEY",
              f"Spent {c} {m['spent_yesterday']:.0f} yesterday, {m['spent_week']:.0f} this week, {m['spent_month']:.0f} this month. "
              f"Limits: {m['daily_cap']:.0f} a day, {m['monthly_cap']:.0f} a month." + (" STOP SWITCH IS ON." if m["kill_switch"] else ""), ""]
    cps = f"{c} {res['cost_per_signup_week']:.0f}" if res["cost_per_signup_week"] is not None else "n/a"
    lines += ["RESULTS",
              f"Real sign-ups: {res['signups_yesterday']} yesterday, {res['signups_week']} this week ({res['from_ads_week']} from ads). "
              f"Cost per ad sign-up this week: {cps} (target {res['target_cost']:.0f}). "
              f"First plans locked this week: {res['first_plans_week']} ({res['first_plans_from_ads_week']} from ads). "
              "Cheap sign-ups who never lock a week are not a win.", ""]
    lines += ["TRACKING", f"{tr['result'].upper()} — {tr['note']}", ""]
    lines += ["ADS"]
    if not n["ads"]:
        lines.append("No ad results in memory" + ("" if n["meta_configured"] else " — the Meta read token is not set yet") + ".")
    for a in n["ads"][:12]:
        cost = f", {a['cost_per_signup']:.0f} each" if a["cost_per_signup"] else ""
        lines.append(f"- {a['name']}: spent {a['spend']:.0f}, {a['signups']} sign-ups{cost} → {(a['verdict'] or 'too_early').replace('_', ' ')}. {a['verdict_reason'] or ''}")
    lines.append("")
    lines += ["DONE"]
    lines += [f"- {d['type']} → {d['status']} ({d['decided_by'] or 'auto'}): {d['reason']}" for d in n["done"]] or ["- Nothing changed since the last report."]
    lines.append("")
    lines += ["NEEDS A YES"]
    lines += [f"- #{p['id']} {p['type']}: {p['reason']}" for p in n["needs_yes"]] or ["- Nothing waiting."]
    return "\n".join(lines)


def write_report(db: DBSession, n: Dict[str, Any], r) -> str:
    s = get_all(db)
    res = llm.ask(
        "Write today's marketing report for a founder in simple English, under one page, as plain text with these "
        "five headings in this order: MONEY, RESULTS, ADS, DONE, NEEDS A YES. Use ONLY the numbers in the JSON; do "
        "not invent, round only to whole numbers, and keep every ad's label exactly. If tracking is broken or no_token, "
        "say plainly that there is no advice today. Reply as JSON {\"report\": \"...\"}.\n" + json.dumps(n, default=str)[:12000],
        model=str(s["llm_model"]), max_output_tokens=1200, temperature=0.2,
    )
    r.usage(res)
    text = res.get("report") if res and isinstance(res.get("report"), str) else None
    if not text or len(text) < 80:
        text = _template_report(n)
        r.log("Report written from the template (model unavailable or reply unusable)")
    else:
        r.log("Report written by the model from code-computed numbers")
    return text


def send_email(db: DBSession, subject: str, text: str, r) -> Optional[str]:
    to = report_emails(db)
    if not to:
        r.warn("No report_emails set — report saved to the dashboard only")
        return None
    try:
        import resend
        resend.api_key = os.getenv("RESEND_API_KEY", "")
        if not resend.api_key:
            r.warn("RESEND_API_KEY not set — report saved to the dashboard only")
            return None
        from_email = os.getenv("FROM_EMAIL", "onboarding@resend.dev")
        html = ("<pre style='font:14px/1.5 -apple-system,Segoe UI,Helvetica,Arial,sans-serif;white-space:pre-wrap;color:#111'>"
                + text.replace("&", "&amp;").replace("<", "&lt;") + "</pre>"
                + f"<p style='font-family:sans-serif;font-size:13px'><a href='{DASHBOARD_URL}'>Open the dashboard</a> to approve or reject.</p>")
        resend.Emails.send({"from": f"Feelivate marketing agents <{from_email}>", "to": to, "subject": subject, "html": html})
        r.log(f"Report emailed to {len(to)} address(es)")
        return ",".join(to)
    except Exception as e:
        r.error(f"Email failed: {type(e).__name__}: {e}")
        return None


def manage(db: DBSession, trigger: str = "schedule", kind: str = "daily") -> Dict[str, Any]:
    with run(db, "manager", trigger) as r:
        expired = expire_proposals(db)
        if expired:
            r.log(f"Expired {expired} unanswered request(s)")
        n = numbers(db)
        date = n["date"]
        existing = db.query(MkReport).filter(MkReport.app_id == APP_ID, MkReport.date == date, MkReport.kind == kind).first()
        if existing and trigger == "schedule":
            r.skip(f"Report for {date} already exists — a second run makes no second report")
            return {"report_id": existing.id, "skipped": True}
        made = make_proposals(db, n, r)
        n = numbers(db)   # include the fresh requests under "needs a yes"
        text = write_report(db, n, r)
        subject = f"Feelivate ads · {date}: {n['results']['signups_yesterday']} sign-ups, {n['currency']} {n['money']['spent_yesterday']:.0f} spent, tracking {n['tracking']['result']}"
        if existing:
            existing.numbers, existing.text = json.dumps(n, default=str), text
            rep = existing
        else:
            rep = MkReport(app_id=APP_ID, date=date, kind=kind, numbers=json.dumps(n, default=str), text=text)
            db.add(rep)
        db.commit()
        sent = send_email(db, subject, text, r)
        if sent:
            rep.sent_to, rep.sent_at = sent, datetime.utcnow()
            db.commit()
        r.summary = f"Report {date}: {made} new request(s), {len(n['needs_yes'])} waiting; emailed: {'yes' if sent else 'no'}"
        return {"report_id": rep.id, "proposals": made, "emailed": bool(sent)}
    return {"report_id": None}
