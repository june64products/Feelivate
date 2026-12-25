"""Creative planner — what to test next. Weekly. One test, one thing changed.

Reads the creatives list, the analyst's labels, the trend ideas and the app
brief, then produces:
  * one experiment (proposed) with a hypothesis;
  * a start_test proposal that needs a yes;
  * a brief for the next video, in the shape the video pipeline renders from
    (tools/video: a base audience film plus overrides — hook lines, voice-over
    lines, the goal typed in the demo). Rendering happens on a Mac with Chrome
    and ffmpeg via `tools/video/render_brief.py`; the finished file is uploaded
    and the creative marked ready + rights_ok before any ad can use it.

Ad text may only use claims from the approved app brief.
"""
import json
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session as DBSession

from . import llm
from .analyst import ad_stats
from .events import run
from .models import MkAppBrief, MkCreative, MkExperiment, MkProposal, MkTrendIdea
from .settings import APP_ID, ensure_app, get_all

AUDIENCES = ["students", "pro", "fitness", "skills", "founders", "habits", "exam"]
ANGLES = ["locked plan", "daily email", "streak", "voice note", "Sunday report", "try before signup"]

# Hooks that are known to be true to the product, used when no model is available.
_FALLBACK_HOOKS = {
    "students": ("Exams in 9 weeks.", "Plan on day one.", "Gone by Wednesday."),
    "pro": ("After work.", "You'll start after work.", "Eight thirty. Nothing left."),
    "fitness": ("Day one, every Monday.", "Day three, every Wednesday.", "Nobody checks."),
    "skills": ("Two years.", "On the wall.", "Twenty minutes tonight."),
    "founders": ("Ship it this week.", "Week eleven.", "Your thing gets someday."),
    "habits": ("Tomorrow at six.", "Said it last night.", "Snoozed it this morning."),
    "exam": ("Four hours a day.", "Said it in January.", "It's March."),
}


def _brief(db: DBSession) -> Optional[MkAppBrief]:
    return db.query(MkAppBrief).filter(MkAppBrief.app_id == APP_ID).order_by(MkAppBrief.version.desc()).first()


# Films the pipeline can generate from a config (tools/video/gen.py). The students,
# pro and fitness films are hand-made, so a brief for them needs a person to edit
# the html; the planner prefers a base it can render end to end.
GENERABLE = ["skills", "founders", "habits", "exam"]


def _pick_audience(stats: List[Dict[str, Any]], creatives: List[MkCreative]) -> str:
    """Least-tested audience first (generable films before hand-made ones); then the cheapest working."""
    tested = {c.audience for c in creatives if c.audience}
    for a in GENERABLE + [x for x in AUDIENCES if x not in GENERABLE]:
        if a not in tested:
            return a
    best = sorted([x for x in stats if x["cost_per_signup"]], key=lambda x: x["cost_per_signup"])
    return (best[0].get("audience") if best and best[0].get("audience") else AUDIENCES[0])


def plan(db: DBSession, trigger: str = "schedule") -> Dict[str, Any]:
    with run(db, "planner", trigger) as r:
        s = get_all(db)
        app = ensure_app(db)
        brief = _brief(db)
        if not brief or not brief.approved_at:
            r.warn("The app brief is not approved yet — the test will be proposed, but no ad text is final until it is")
        stats = ad_stats(db, 7)
        creatives = db.query(MkCreative).filter(MkCreative.app_id == APP_ID).all()
        ideas = db.query(MkTrendIdea).filter(MkTrendIdea.app_id == APP_ID, MkTrendIdea.status == "new").order_by(MkTrendIdea.seen_at.desc()).limit(6).all()
        running = db.query(MkExperiment).filter(MkExperiment.app_id == APP_ID, MkExperiment.status.in_(("proposed", "running"))).first()
        if running:
            r.skip(f"A test is already {running.status}: “{running.idea[:80]}”. One test at a time.")
            return {"experiment_id": running.id, "skipped": True}

        audience = _pick_audience(stats, creatives)
        allowed = json.loads(brief.allowed_claims) if brief and brief.allowed_claims else []
        banned = json.loads(brief.banned_claims) if brief and brief.banned_claims else []
        base_hook = _FALLBACK_HOOKS[audience]
        proposal_text: Dict[str, Any] = {}

        res = llm.ask(
            "You plan ONE ad test for Feelivate (AI accountability partner; free in early access). Choose what to change this "
            "week — exactly one of: hook, creative, audience, landing — and write the test. Use only the allowed claims; never "
            "the banned ones; never imply anything about the viewer's mental health. Reply as JSON: "
            '{"thing_changed": "hook|creative|audience|landing", "idea": "one sentence", "hypothesis": "we expect … because …", '
            '"hook": {"l1": "≤4 words", "l2": "≤5 words", "kick": "≤7 words"}, "goal_typed": "the goal the demo types, in the viewer\'s words", '
            '"vo_open": ["line1", "line2", "line3", "line4"], "ad_text": "primary text ≤ 125 chars", "headline": "≤ 40 chars"}\n'
            + json.dumps({"audience": audience, "allowed_claims": allowed, "banned_claims": banned,
                          "recent_ads": [{k: x[k] for k in ("name", "spend", "signups", "cost_per_signup", "verdict")} for x in stats[:10]],
                          "ideas": [{"pattern": i.pattern, "how_we_use_it": i.how_we_use_it, "source": i.source_url} for i in ideas],
                          "existing_creatives": [{"name": c.name, "audience": c.audience, "angle": c.angle, "hook": c.hook} for c in creatives[:20]]}),
            model=str(s["llm_model_pro"]) if llm.available() else str(s["llm_model"]), max_output_tokens=800, temperature=0.6,
        ) or llm.ask("Return {}", model=str(s["llm_model"]), max_output_tokens=10)
        r.usage(res)
        if res and isinstance(res.get("hook"), dict) and res.get("idea"):
            proposal_text = res
            hook = {"l1": str(res["hook"].get("l1", base_hook[0]))[:40], "l2": str(res["hook"].get("l2", base_hook[1]))[:50],
                    "kick": str(res["hook"].get("kick", base_hook[2]))[:70]}
            thing = res.get("thing_changed") if res.get("thing_changed") in ("hook", "creative", "audience", "landing") else "hook"
            idea = str(res["idea"])[:300]
            hyp = str(res.get("hypothesis", ""))[:400]
            r.log("Test written by the model from the brief, the labels and the ideas")
        else:
            hook = {"l1": base_hook[0], "l2": base_hook[1], "kick": base_hook[2]}
            thing, idea = "audience", f"Run the {audience} film to a {audience} audience; it has not been tested yet."
            hyp = "A film that names the viewer's own week beats a general one."
            proposal_text = {"ad_text": "One goal. A 7-day plan. One task a day. Free in early access.", "headline": "Build my first week free",
                             "goal_typed": "", "vo_open": []}
            r.log("Model unavailable — test built from the least-tested audience and a known hook")

        # text safety: banned claims never pass, whatever the model wrote
        ad_text = str(proposal_text.get("ad_text", ""))[:300]
        headline = str(proposal_text.get("headline", ""))[:60]
        low = (ad_text + " " + headline).lower()
        hit = [b for b in banned if b and b.lower() in low]
        if hit:
            r.warn(f"Ad text used banned words {hit}; replaced with the safe default")
            ad_text, headline = "One goal. A 7-day plan. One task a day. Free in early access.", "Build my first week free"

        exp = MkExperiment(app_id=APP_ID, idea=idea, thing_changed=thing, hypothesis=hyp, status="proposed")
        db.add(exp)
        db.flush()
        name = f"{audience} · {hook['l1']} {hook['l2']}".strip()
        creative = MkCreative(
            app_id=APP_ID, name=name[:120], type="video", audience=audience, angle=ANGLES[0] if thing != "hook" else "hook test",
            hook=f"{hook['l1']} {hook['l2']} — {hook['kick']}", status="brief", rights_ok=False, created_by="planner",
            brief_json=json.dumps({
                "base": audience, "name": name,
                "overrides": {"io.hook": hook, "flow.prompt": proposal_text.get("goal_typed") or None,
                              "vo_open": proposal_text.get("vo_open") or None},
                "ad": {"primary_text": ad_text, "headline": headline, "cta": "SIGN_UP",
                       "link": f"{app.url}/?utm_source=meta&utm_medium=paid&utm_campaign=test-{exp.id}&utm_content={{{{ad.id}}}}"},
                "experiment_id": exp.id, "allowed_claims": allowed,
            }, ensure_ascii=False),
        )
        db.add(creative)
        db.flush()
        for i in ideas[:2]:
            i.status = "picked"
        key = f"start_test:{exp.id}"
        if not db.query(MkProposal).filter(MkProposal.unique_key == key).first():
            db.add(MkProposal(
                app_id=APP_ID, type="start_test", unique_key=key, proposed_by="planner",
                reason=f"Start test #{exp.id}: {idea} Change: {thing}. Creative “{name}” must be rendered and marked rights-ok first.",
                payload=json.dumps({"experiment_id": exp.id, "creative_id": creative.id, "audience": audience,
                                    "countries": [app.country], "daily_budget": min(app.daily_cap, 500.0),
                                    "ad_text": ad_text, "headline": headline, "after": {"status": "ACTIVE"}}, default=str),
                expires_at=datetime.utcnow() + timedelta(hours=int(s["proposal_ttl_hours"]) * 3),
            ))
        db.commit()
        r.decision(f"Test #{exp.id} ({thing}): {idea}", {"creative_id": creative.id, "audience": audience, "hook": hook})
        r.summary = f"Test #{exp.id} proposed · {audience} · {thing} · creative brief #{creative.id}"
        return {"experiment_id": exp.id, "creative_id": creative.id, "audience": audience}
    return {"experiment_id": None}
