"""Analyst — what works and why. Labels each ad working / not_working / too_early.

The label comes from rules in code against the last 7 days; the AI writes the
one-line reason a person reads. Cost per sign-up is computed on the APP's
count (the true one); Meta's count is shown beside it.

The analyst must be allowed to say "too early to say". Most days it will.
"""
import json
from datetime import datetime, timedelta
from typing import Any, Dict, List

from sqlalchemy import func
from sqlalchemy.orm import Session as DBSession

from . import llm
from .clock import yesterday
from .events import run
from .models import MkAd, MkAdDaily, MkSignup
from .settings import APP_ID, get_all


def ad_stats(db: DBSession, days: int = 7) -> List[Dict[str, Any]]:
    """Per ad: spend, clicks, Meta sign-ups and app sign-ups over the window, plus the current verdict."""
    y = yesterday(db)
    ds = [(y - timedelta(days=i)).isoformat() for i in range(days)]
    agg = {
        r.meta_ad_id: r for r in db.query(
            MkAdDaily.meta_ad_id,
            func.coalesce(func.sum(MkAdDaily.spend), 0.0).label("spend"),
            func.coalesce(func.sum(MkAdDaily.clicks), 0).label("clicks"),
            func.coalesce(func.sum(MkAdDaily.link_clicks), 0).label("link_clicks"),
            func.coalesce(func.sum(MkAdDaily.impressions), 0).label("impressions"),
            func.coalesce(func.sum(MkAdDaily.meta_signups), 0).label("meta_signups"),
        ).filter(MkAdDaily.date.in_(ds)).group_by(MkAdDaily.meta_ad_id).all()
    }
    since = datetime.utcnow() - timedelta(days=days)
    app_counts = dict(
        db.query(MkSignup.ad_id, func.count(MkSignup.id)).filter(MkSignup.created_at >= since, MkSignup.ad_id.isnot(None)).group_by(MkSignup.ad_id).all()
    )
    app_plans = dict(
        db.query(MkSignup.ad_id, func.count(MkSignup.id)).filter(MkSignup.created_at >= since, MkSignup.ad_id.isnot(None), MkSignup.first_plan_at.isnot(None)).group_by(MkSignup.ad_id).all()
    )
    out = []
    for ad in db.query(MkAd).filter(MkAd.app_id == APP_ID).order_by(MkAd.first_seen.desc()).all():
        a = agg.get(ad.meta_ad_id)
        spend = float(a.spend) if a else 0.0
        signups = int(app_counts.get(ad.meta_ad_id, 0))
        out.append({
            "id": ad.id, "meta_ad_id": ad.meta_ad_id, "name": ad.name or ad.meta_ad_id, "status": ad.status,
            "daily_budget": ad.daily_budget, "adset_id": ad.meta_adset_id, "campaign_id": ad.meta_campaign_id,
            "spend": round(spend, 2), "clicks": int(a.clicks) if a else 0, "link_clicks": int(a.link_clicks) if a else 0,
            "impressions": int(a.impressions) if a else 0,
            "meta_signups": int(a.meta_signups) if a else 0, "signups": signups,
            "first_plans": int(app_plans.get(ad.meta_ad_id, 0)),
            "cost_per_signup": round(spend / signups, 2) if signups else None,
            "verdict": ad.verdict, "verdict_reason": ad.verdict_reason,
            "verdict_at": ad.verdict_at.isoformat() if ad.verdict_at else None,
        })
    return out


def _rule_verdict(st: Dict[str, Any], s: Dict[str, Any], others_avg_cost):
    spend, signups, cost = st["spend"], st["signups"], st["cost_per_signup"]
    target = float(s["target_cost"])
    pause_at = float(s["pause_multiple"]) * target
    if spend < float(s["min_spend_for_verdict"]):
        return "too_early", f"Nothing spent yet in the last 7 days."
    if signups == 0:
        if spend >= pause_at:
            return "not_working", f"Spent {spend:.0f} with no sign-ups. Rule: {s['pause_multiple']:.0f} × target {target:.0f} = {pause_at:.0f}."
        return "too_early", f"Spent {spend:.0f}, no sign-ups yet; the pause line is {pause_at:.0f}."
    if signups >= int(s["winner_min_signups"]) and others_avg_cost and cost <= others_avg_cost * (1 - float(s["winner_cost_margin"])):
        return "working", f"{signups} sign-ups at {cost:.0f} each, {((1 - cost / others_avg_cost) * 100):.0f}% below the other ads. Test it again before trusting it."
    if cost <= target:
        return "working", f"{signups} sign-ups at {cost:.0f} each, under the {target:.0f} target."
    if cost > 2 * target and spend >= pause_at:
        return "not_working", f"{signups} sign-ups at {cost:.0f} each, more than twice the {target:.0f} target."
    return "too_early", f"{signups} sign-ups at {cost:.0f} each; too few to call against a {target:.0f} target."


def analyse(db: DBSession, trigger: str = "schedule", weekly: bool = False) -> Dict[str, Any]:
    with run(db, "analyst", trigger) as r:
        s = get_all(db)
        stats = ad_stats(db, 7)
        if not stats:
            r.skip("No ads in memory yet (collector found none, or no Meta token)")
            return {"labelled": 0}
        with_cost = [x["cost_per_signup"] for x in stats if x["cost_per_signup"]]
        avg_cost = (sum(with_cost) / len(with_cost)) if with_cost else None
        labelled: List[Dict[str, Any]] = []
        for st in stats:
            others = [c for x in stats for c in [x["cost_per_signup"]] if c and x["meta_ad_id"] != st["meta_ad_id"]]
            others_avg = (sum(others) / len(others)) if others else avg_cost
            verdict, reason = _rule_verdict(st, s, others_avg)
            labelled.append({**st, "verdict": verdict, "reason": reason})

        # One call for the human-readable reasons; the labels are already decided.
        res = llm.ask(
            "You are the analyst for a small ad account. For each ad below the label is already decided by rules; "
            "write ONE plain-English sentence (max 18 words) a founder would understand, using only the numbers given. "
            "Never change a label. Reply as JSON {\"reasons\": {\"<meta_ad_id>\": \"sentence\"}}.\n"
            + json.dumps([{k: x[k] for k in ("meta_ad_id", "name", "spend", "signups", "meta_signups", "cost_per_signup", "verdict", "reason")} for x in labelled]),
            model=str(s["llm_model"]), max_output_tokens=900,
        )
        r.usage(res)
        reasons = (res or {}).get("reasons") if isinstance((res or {}).get("reasons"), dict) else {}

        now = datetime.utcnow()
        counts = {"working": 0, "not_working": 0, "too_early": 0}
        for x in labelled:
            ad = db.query(MkAd).filter(MkAd.meta_ad_id == x["meta_ad_id"]).first()
            if not ad:
                continue
            text = reasons.get(x["meta_ad_id"]) if isinstance(reasons.get(x["meta_ad_id"]), str) else None
            ad.verdict = x["verdict"]
            ad.verdict_reason = (text or x["reason"])[:500]
            ad.verdict_at = now
            counts[x["verdict"]] += 1
            r.decision(f"{x['name']}: {x['verdict'].replace('_', ' ')} — {ad.verdict_reason}",
                       {"spend": x["spend"], "signups": x["signups"], "meta_signups": x["meta_signups"]})
        db.commit()
        r.summary = f"{len(labelled)} ads: {counts['working']} working, {counts['not_working']} not working, {counts['too_early']} too early"
        return {"labelled": len(labelled), **counts}
    return {"labelled": 0}
