"""The dashboard's API, under /api.

Login: one passphrase (env MK_DASHBOARD_PASSPHRASE) plus a name. Only names in
the approvers setting may approve, reject, stop, or change settings; anyone
with the passphrase may read. No passphrase set = the dashboard stays locked.

Nothing here talks to Meta directly except through runner.execute(), which is
started in a background thread after a saved yes.
"""
import hmac
import json
import os
import threading
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session as DBSession

from .db import get_db
from . import analyst, brief as brief_mod, checker, llm, manager, meta_api, pipeline, publisher, runner, scheduler, settings as cfg
from .clock import today, yesterday
from .models import (MkAd, MkAgentEvent, MkAgentRun, MkCreative, MkExperiment, MkPost, MkProposal, MkReport, MkSignup,
                     MkTrendIdea)
from .settings import APP_ID, ensure_app

router = APIRouter(prefix="/api", tags=["agents"])

_running: Dict[str, bool] = {}


# ── auth ────────────────────────────────────────────────────────────────────

def _passphrase() -> str:
    return os.getenv("MK_DASHBOARD_PASSPHRASE", "")


def _same(given: Optional[str], expected: str) -> bool:
    """Constant-time compare on bytes: compare_digest raises on non-ASCII str, and a
    passphrase pasted with a stray space or newline around it should still work."""
    a = (given or "").strip().encode("utf-8")
    b = (expected or "").strip().encode("utf-8")
    return bool(b) and hmac.compare_digest(a, b)


def viewer(x_agents_key: str = Header(default=""), x_agents_name: str = Header(default="")) -> str:
    pw = _passphrase()
    if not pw:
        raise HTTPException(status_code=503, detail="Dashboard locked: MK_DASHBOARD_PASSPHRASE is not set on the server.")
    if not _same(x_agents_key, pw):
        raise HTTPException(status_code=401, detail="Wrong passphrase.")
    return (x_agents_name or "viewer").strip()[:60]


def approver(name: str = Depends(viewer), db: DBSession = Depends(get_db)) -> str:
    if name.lower() not in [a.lower() for a in cfg.approvers(db)]:
        raise HTTPException(status_code=403, detail=f"Only {', '.join(cfg.approvers(db))} can do this. You are signed in as {name}.")
    return name


class LoginIn(BaseModel):
    passphrase: str
    name: str


@router.post("/login")
def login(body: LoginIn, db: DBSession = Depends(get_db)):
    pw = _passphrase()
    if not pw:
        raise HTTPException(status_code=503, detail="Dashboard locked: MK_DASHBOARD_PASSPHRASE is not set on the server.")
    if not _same(body.passphrase, pw):
        raise HTTPException(status_code=401, detail="Wrong passphrase.")
    name = body.name.strip()[:60] or "viewer"
    return {"ok": True, "name": name, "approver": name.lower() in [a.lower() for a in cfg.approvers(db)]}


# ── status ──────────────────────────────────────────────────────────────────

@router.get("/health")
def health(db: DBSession = Depends(get_db)):
    app = ensure_app(db)
    return {
        "ok": True, "app": app.name, "runner_mode": runner.mode(), "publish_mode": publisher.mode(),
        "meta_read": meta_api.read_configured(), "meta_write": meta_api.write_configured(), "meta_page": meta_api.page_configured(),
        "llm_key": llm.available(), "handover_done": bool(app.handover_done), "kill_switch": bool(app.kill_switch),
        "account": app.meta_ad_account_id, "time_zone": app.time_zone, "today": today(db).isoformat(),
        "dashboard_locked": not bool(_passphrase()),
    }


@router.get("/llm-status")
def llm_status(_: str = Depends(viewer)):
    return llm.status()


@router.get("/meta-status")
def meta_status(_: str = Depends(viewer), db: DBSession = Depends(get_db)):
    app = ensure_app(db)
    if not meta_api.read_configured():
        return {"ok": False, "reason": "META_READ_TOKEN or META_AD_ACCOUNT_ID not set"}
    try:
        acc = meta_api.read_client(app.meta_ad_account_id).account()
        return {"ok": True, "account": acc}
    except Exception as e:
        return {"ok": False, "reason": str(e)[:300]}


# ── today / activity / agents ───────────────────────────────────────────────

@router.get("/today")
def today_view(_: str = Depends(viewer), db: DBSession = Depends(get_db)):
    n = manager.numbers(db)
    n["sources"] = signup_sources(db)
    n["next_runs"] = scheduler.next_runs()
    return n


def signup_sources(db: DBSession, days: int = 14) -> List[Dict[str, Any]]:
    since = datetime.utcnow() - timedelta(days=days)
    rows = db.query(MkSignup).filter(MkSignup.created_at >= since).all()
    agg: Dict[str, Dict[str, int]] = {}
    for r in rows:
        key = (r.utm_source or ("ads" if r.ad_id else "direct")) + (f" · {r.utm_content}" if r.utm_content and not r.ad_id else "")
        a = agg.setdefault(key, {"signups": 0, "first_plans": 0})
        a["signups"] += 1
        a["first_plans"] += 1 if r.first_plan_at else 0
    return [{"source": k, **v} for k, v in sorted(agg.items(), key=lambda kv: -kv[1]["signups"])]


@router.get("/activity")
def activity(since_id: int = 0, limit: int = 200, _: str = Depends(viewer), db: DBSession = Depends(get_db)):
    q = db.query(MkAgentEvent).filter(MkAgentEvent.id > since_id).order_by(MkAgentEvent.id.desc()).limit(min(limit, 500))
    events = [{"id": e.id, "run_id": e.run_id, "agent": e.agent, "ts": e.ts.isoformat(), "level": e.level,
               "message": e.message, "data": json.loads(e.data) if e.data else None} for e in q.all()][::-1]
    runs = db.query(MkAgentRun).order_by(MkAgentRun.id.desc()).limit(60).all()
    return {"events": events, "runs": [_run_dict(r) for r in runs][::-1], "running": [k for k, v in _running.items() if v]}


def _run_dict(r: MkAgentRun) -> Dict[str, Any]:
    return {"id": r.id, "agent": r.agent, "trigger": r.trigger, "status": r.status, "summary": r.summary,
            "started_at": r.started_at.isoformat() if r.started_at else None,
            "ended_at": r.ended_at.isoformat() if r.ended_at else None,
            "model": r.model, "tokens_in": r.tokens_in, "tokens_out": r.tokens_out, "cost": r.cost, "error": r.error}


AGENT_INFO = {
    "collector": {"dept": "ads", "title": "Collector", "does": "Pulls 7 days of ad results and the app's sign-ups. Code only.", "when": "Daily 06:30"},
    "checker": {"dept": "ads", "title": "Tracking checker", "does": "Are the numbers true? Compares Meta's sign-ups with the app's.", "when": "Daily 06:45"},
    "analyst": {"dept": "ads", "title": "Analyst", "does": "Labels each ad: working, not working, too early — with a reason.", "when": "Daily 07:00 · weekly"},
    "manager": {"dept": "ads", "title": "Manager", "does": "Writes the one-page report and lists the ad changes that need a yes.", "when": "Daily 07:20"},
    "runner": {"dept": "ads", "title": "Ads runner", "does": "Does approved ad work in Meta. Code only; the only part that can spend.", "when": "After a yes"},
    "producer": {"dept": "posting", "title": "Video producer", "does": "Writes today's new video: a fresh opening, voice-over lines and captions. The Mac renders it.", "when": "Daily 05:30"},
    "publisher": {"dept": "posting", "title": "Publisher", "does": "Posts the approved video to the Facebook Page and Instagram. Code only.", "when": "After a yes"},
    "scout": {"dept": "shared", "title": "Trend scout", "does": "What do others do? Ideas, always with a source link.", "when": "Mondays"},
    "planner": {"dept": "shared", "title": "Creative planner", "does": "Picks one ad test for the week and writes its video brief.", "when": "Mondays"},
}


@router.get("/agents")
def agents(_: str = Depends(viewer), db: DBSession = Depends(get_db)):
    out = []
    for name, info in AGENT_INFO.items():
        last = db.query(MkAgentRun).filter(MkAgentRun.agent == name).order_by(MkAgentRun.id.desc()).first()
        out.append({"name": name, **info, "running": bool(_running.get(name)), "last": _run_dict(last) if last else None})
    return {"agents": out, "departments": pipeline.DEPARTMENTS, "next_runs": scheduler.next_runs(),
            "runner_mode": runner.mode(), "publish_mode": publisher.mode()}


def _bg(name: str, fn, *args):
    if _running.get(name):
        raise HTTPException(status_code=409, detail=f"{name} is already running.")

    def go():
        _running[name] = True
        try:
            fn(*args)
        finally:
            _running[name] = False
    threading.Thread(target=go, daemon=True, name=f"agents-{name}").start()


@router.post("/agents/{name}/run")
def run_agent(name: str, who: str = Depends(approver)):
    if name == "daily":
        _bg("daily", pipeline.daily, "manual")
        return {"started": "daily"}
    if name == "weekly":
        _bg("weekly", pipeline.weekly, "manual")
        return {"started": "weekly"}
    if name == "producer":
        _bg("producer", pipeline.run_agent, "producer", f"manual:{who}")
        return {"started": "producer"}
    if name not in pipeline.AGENTS:
        raise HTTPException(status_code=404, detail="Unknown agent")
    _bg(name, pipeline.run_agent, name, f"manual:{who}")
    return {"started": name}


# ── proposals ───────────────────────────────────────────────────────────────

def _prop(p: MkProposal) -> Dict[str, Any]:
    return {"id": p.id, "type": p.type, "status": p.status, "reason": p.reason, "payload": json.loads(p.payload or "{}"),
            "target_meta_ad_id": p.target_meta_ad_id, "target_meta_adset_id": p.target_meta_adset_id,
            "proposed_by": p.proposed_by, "decided_by": p.decided_by,
            "decided_at": p.decided_at.isoformat() if p.decided_at else None,
            "executed_at": p.executed_at.isoformat() if p.executed_at else None,
            "expires_at": p.expires_at.isoformat(), "created_at": p.created_at.isoformat(),
            "meta_reply": json.loads(p.meta_reply) if p.meta_reply else None, "error": p.error}


@router.get("/proposals")
def proposals(status: Optional[str] = None, _: str = Depends(viewer), db: DBSession = Depends(get_db)):
    manager.expire_proposals(db)
    q = db.query(MkProposal).filter(MkProposal.app_id == APP_ID)
    if status:
        q = q.filter(MkProposal.status == status)
    return {"proposals": [_prop(p) for p in q.order_by(MkProposal.id.desc()).limit(200).all()]}


class Decision(BaseModel):
    note: Optional[str] = None


@router.post("/proposals/{pid}/approve")
def approve(pid: int, body: Decision, who: str = Depends(approver), db: DBSession = Depends(get_db)):
    p = db.query(MkProposal).filter(MkProposal.id == pid).first()
    if not p:
        raise HTTPException(status_code=404, detail="Not found")
    if p.status != "proposed":
        raise HTTPException(status_code=409, detail=f"Request is already {p.status}.")
    if p.expires_at < datetime.utcnow():
        p.status = "expired"
        db.commit()
        raise HTTPException(status_code=409, detail="Request expired; a new one is needed.")
    p.status, p.decided_by, p.decided_at = "approved", who, datetime.utcnow()
    db.commit()
    _bg(f"runner:{pid}", _exec, pid)
    return {"ok": True, "status": "approved", "runner_mode": runner.mode()}


def _exec(pid: int):
    from .db import SessionLocal
    db = SessionLocal()
    try:
        runner.execute(db, pid)
    finally:
        db.close()


@router.post("/proposals/{pid}/reject")
def reject(pid: int, body: Decision, who: str = Depends(approver), db: DBSession = Depends(get_db)):
    p = db.query(MkProposal).filter(MkProposal.id == pid).first()
    if not p:
        raise HTTPException(status_code=404, detail="Not found")
    if p.status != "proposed":
        raise HTTPException(status_code=409, detail=f"Request is already {p.status}.")
    p.status, p.decided_by, p.decided_at = "rejected", who, datetime.utcnow()
    if body.note:
        p.error = f"rejected: {body.note[:500]}"
    db.commit()
    return {"ok": True, "status": "rejected"}


# ── stop all ads ────────────────────────────────────────────────────────────

class StopIn(BaseModel):
    confirm: bool = False


@router.post("/stop")
def stop_all(body: StopIn, who: str = Depends(approver), db: DBSession = Depends(get_db)):
    """The red button: counts as the approver's yes to pause everything. Needs confirm=true (the second click)."""
    if not body.confirm:
        raise HTTPException(status_code=400, detail="Confirm the stop with a second click.")
    app = ensure_app(db)
    app.kill_switch = True
    db.commit()
    made = []
    for ad in db.query(MkAd).filter(MkAd.app_id == APP_ID, MkAd.status == "ACTIVE").all():
        key = f"stop:{ad.meta_ad_id}:{datetime.utcnow():%Y%m%d%H}"
        if db.query(MkProposal).filter(MkProposal.unique_key == key).first():
            continue
        p = MkProposal(app_id=APP_ID, type="pause_ad", target_meta_ad_id=ad.meta_ad_id, target_meta_adset_id=ad.meta_adset_id,
                       payload=json.dumps({"target": {"meta_ad_id": ad.meta_ad_id}, "before": {"status": ad.status}, "after": {"status": "PAUSED"}}),
                       reason=f"STOP ALL ADS pressed by {who}", unique_key=key, expires_at=datetime.utcnow() + timedelta(hours=2),
                       proposed_by="stop-button", status="approved", decided_by=who, decided_at=datetime.utcnow())
        db.add(p)
        db.commit()
        made.append(p.id)
    for pid in made:
        _bg(f"runner:{pid}", _exec, pid)
    return {"ok": True, "kill_switch": True, "pauses": made, "runner_mode": runner.mode()}


@router.post("/stop/clear")
def stop_clear(who: str = Depends(approver), db: DBSession = Depends(get_db)):
    app = ensure_app(db)
    app.kill_switch = False
    db.commit()
    return {"ok": True, "kill_switch": False}


# ── ads / tests / ideas / creatives / reports ───────────────────────────────

@router.get("/ads")
def ads(_: str = Depends(viewer), db: DBSession = Depends(get_db)):
    return {"ads": analyst.ad_stats(db, 7), "tracking": _check_dict(checker.latest(db))}


def _check_dict(c):
    return None if not c else {"date": c.date, "result": c.result, "note": c.note, "meta": c.meta_count, "app": c.app_count, "days": c.window_days}


@router.get("/experiments")
def experiments(_: str = Depends(viewer), db: DBSession = Depends(get_db)):
    rows = db.query(MkExperiment).filter(MkExperiment.app_id == APP_ID).order_by(MkExperiment.id.desc()).all()
    return {"experiments": [{"id": e.id, "idea": e.idea, "thing_changed": e.thing_changed, "hypothesis": e.hypothesis,
                             "status": e.status, "verdict": e.verdict, "lesson": e.lesson, "start_date": e.start_date,
                             "end_date": e.end_date, "created_at": e.created_at.isoformat()} for e in rows]}


class ExperimentIn(BaseModel):
    status: Optional[str] = None
    verdict: Optional[str] = None
    lesson: Optional[str] = None


@router.post("/experiments/{eid}")
def experiment_update(eid: int, body: ExperimentIn, who: str = Depends(approver), db: DBSession = Depends(get_db)):
    e = db.query(MkExperiment).filter(MkExperiment.id == eid).first()
    if not e:
        raise HTTPException(status_code=404, detail="Not found")
    if body.status in ("proposed", "running", "done", "cancelled"):
        e.status = body.status
        if body.status == "done":
            e.end_date = today(db).isoformat()
    if body.verdict in ("winner", "loser", "inconclusive"):
        e.verdict = body.verdict
    if body.lesson is not None:
        e.lesson = body.lesson[:1000]
    db.commit()
    return {"ok": True}


@router.get("/ideas")
def ideas(_: str = Depends(viewer), db: DBSession = Depends(get_db)):
    rows = db.query(MkTrendIdea).filter(MkTrendIdea.app_id == APP_ID).order_by(MkTrendIdea.id.desc()).limit(200).all()
    return {"ideas": [{"id": i.id, "source_url": i.source_url, "source_title": i.source_title, "pattern": i.pattern,
                       "how_we_use_it": i.how_we_use_it, "status": i.status, "seen_at": i.seen_at.isoformat()} for i in rows]}


class IdeaIn(BaseModel):
    status: str


@router.post("/ideas/{iid}")
def idea_update(iid: int, body: IdeaIn, who: str = Depends(approver), db: DBSession = Depends(get_db)):
    i = db.query(MkTrendIdea).filter(MkTrendIdea.id == iid).first()
    if not i or body.status not in ("new", "picked", "dismissed"):
        raise HTTPException(status_code=400, detail="Bad request")
    i.status = body.status
    db.commit()
    return {"ok": True}


def _creative(c: MkCreative) -> Dict[str, Any]:
    return {"id": c.id, "name": c.name, "type": c.type, "audience": c.audience, "angle": c.angle, "hook": c.hook,
            "status": c.status, "rights_ok": bool(c.rights_ok), "file_url": c.file_url, "length_sec": c.length_sec,
            "meta_media_id": c.meta_media_id, "created_by": c.created_by, "created_at": c.created_at.isoformat(),
            "brief": json.loads(c.brief_json) if c.brief_json else None}


@router.get("/creatives")
def creatives(status: Optional[str] = None, _: str = Depends(viewer), db: DBSession = Depends(get_db)):
    q = db.query(MkCreative).filter(MkCreative.app_id == APP_ID)
    if status:
        q = q.filter(MkCreative.status == status)
    rows = q.order_by(MkCreative.id.desc()).all()
    return {"creatives": [_creative(c) for c in rows]}


class RenderedIn(BaseModel):
    file_url: str
    length_sec: Optional[float] = None
    sha256: Optional[str] = None


@router.post("/creatives/{cid}/rendered")
def creative_rendered(cid: int, body: RenderedIn, who: str = Depends(viewer), db: DBSession = Depends(get_db)):
    """The render worker reports a finished file (passphrase only, no approver needed)."""
    c = db.query(MkCreative).filter(MkCreative.id == cid).first()
    if not c:
        raise HTTPException(status_code=404, detail="Not found")
    c.file_url = body.file_url.strip()
    c.length_sec = body.length_sec
    c.sha256 = body.sha256
    c.status = "ready"
    db.commit()
    n = publisher.on_rendered(db, cid)
    # auto_publish: go now
    for p in db.query(MkPost).filter(MkPost.creative_id == cid, MkPost.status == "approved").all():
        _bg(f"publisher:{p.id}", _publish, p.id)
    return {"ok": True, "posts_waiting": n, "status": c.status}


# ── posting department ──────────────────────────────────────────────────────

def _post_dict(p: MkPost, c: Optional[MkCreative]) -> Dict[str, Any]:
    brief = json.loads(c.brief_json) if c and c.brief_json else {}
    return {"id": p.id, "creative_id": p.creative_id, "date": p.date, "platform": p.platform, "caption": p.caption,
            "hashtags": p.hashtags, "status": p.status, "approved_by": p.approved_by,
            "approved_at": p.approved_at.isoformat() if p.approved_at else None,
            "published_at": p.published_at.isoformat() if p.published_at else None,
            "permalink": p.permalink, "meta_post_id": p.meta_post_id, "error": p.error,
            "meta_reply": json.loads(p.meta_reply) if p.meta_reply else None,
            "creative": {"id": c.id, "name": c.name, "status": c.status, "file_url": c.file_url, "hook": c.hook,
                         "audience": c.audience, "length_sec": c.length_sec, "brief": brief} if c else None}


@router.get("/posts")
def posts(_: str = Depends(viewer), db: DBSession = Depends(get_db)):
    rows = db.query(MkPost).filter(MkPost.app_id == APP_ID).order_by(MkPost.id.desc()).limit(120).all()
    cr = {c.id: c for c in db.query(MkCreative).filter(MkCreative.id.in_([p.creative_id for p in rows] or [0])).all()}
    return {"posts": [_post_dict(p, cr.get(p.creative_id)) for p in rows], "publish_mode": publisher.mode(),
            "page_configured": meta_api.page_configured(), "auto_publish": bool(cfg.get(db, "auto_publish"))}


class PostIn(BaseModel):
    caption: Optional[str] = None


def _publish(pid: int):
    from .db import SessionLocal
    db = SessionLocal()
    try:
        publisher.publish(db, pid)
    finally:
        db.close()


@router.post("/posts/{pid}/approve")
def post_approve(pid: int, body: PostIn, who: str = Depends(approver), db: DBSession = Depends(get_db)):
    try:
        p = publisher.approve(db, pid, who, body.caption)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))
    _bg(f"publisher:{pid}", _publish, pid)
    return {"ok": True, "status": p.status, "publish_mode": publisher.mode()}


@router.post("/posts/{pid}/reject")
def post_reject(pid: int, body: PostIn, who: str = Depends(approver), db: DBSession = Depends(get_db)):
    p = db.query(MkPost).filter(MkPost.id == pid).first()
    if not p:
        raise HTTPException(status_code=404, detail="Not found")
    if p.status not in ("drafted", "rendered", "approved"):
        raise HTTPException(status_code=409, detail=f"post is {p.status}")
    p.status, p.approved_by, p.approved_at = "rejected", who, datetime.utcnow()
    if body.caption:
        p.error = f"rejected: {body.caption[:300]}"
    db.commit()
    return {"ok": True, "status": "rejected"}


@router.post("/posts/{pid}")
def post_edit(pid: int, body: PostIn, who: str = Depends(approver), db: DBSession = Depends(get_db)):
    p = db.query(MkPost).filter(MkPost.id == pid).first()
    if not p:
        raise HTTPException(status_code=404, detail="Not found")
    if body.caption is not None:
        p.caption = body.caption.strip()[:2000]
    db.commit()
    return {"ok": True}


@router.get("/page-status")
def page_status(_: str = Depends(viewer), db: DBSession = Depends(get_db)):
    app = ensure_app(db)
    if not meta_api.page_configured():
        return {"ok": False, "reason": "META_PAGE_TOKEN and META_PAGE_ID / META_IG_USER_ID not set"}
    try:
        return {"ok": True, **meta_api.page_client(app.meta_page_id, os.getenv("META_IG_USER_ID")).me()}
    except Exception as e:
        return {"ok": False, "reason": str(e)[:300]}


class CreativeIn(BaseModel):
    name: Optional[str] = None
    status: Optional[str] = None
    file_url: Optional[str] = None
    rights_ok: Optional[bool] = None
    length_sec: Optional[float] = None
    audience: Optional[str] = None
    angle: Optional[str] = None
    hook: Optional[str] = None


@router.post("/creatives")
def creative_add(body: CreativeIn, who: str = Depends(approver), db: DBSession = Depends(get_db)):
    """Register an existing video (the seven audience films, for instance) so the planner and runner know it."""
    c = MkCreative(app_id=APP_ID, name=(body.name or "untitled")[:120], type="video", audience=body.audience, angle=body.angle,
                   hook=body.hook, file_url=body.file_url, rights_ok=bool(body.rights_ok), length_sec=body.length_sec,
                   status=body.status or ("ready" if body.file_url else "brief"), created_by=who)
    db.add(c)
    db.commit()
    return _creative(c)


@router.post("/creatives/{cid}")
def creative_update(cid: int, body: CreativeIn, who: str = Depends(approver), db: DBSession = Depends(get_db)):
    c = db.query(MkCreative).filter(MkCreative.id == cid).first()
    if not c:
        raise HTTPException(status_code=404, detail="Not found")
    for k in ("name", "file_url", "length_sec", "audience", "angle", "hook"):
        v = getattr(body, k)
        if v is not None:
            setattr(c, k, v)
    if body.rights_ok is not None:
        c.rights_ok = body.rights_ok
    if body.status in ("brief", "rendering", "ready", "in_use", "retired"):
        c.status = body.status
    db.commit()
    return _creative(c)


@router.get("/creatives/{cid}/brief")
def creative_brief(cid: int, _: str = Depends(viewer), db: DBSession = Depends(get_db)):
    c = db.query(MkCreative).filter(MkCreative.id == cid).first()
    if not c:
        raise HTTPException(status_code=404, detail="Not found")
    return json.loads(c.brief_json or "{}")


@router.get("/reports")
def reports(_: str = Depends(viewer), db: DBSession = Depends(get_db)):
    rows = db.query(MkReport).filter(MkReport.app_id == APP_ID).order_by(MkReport.id.desc()).limit(60).all()
    return {"reports": [{"id": r.id, "date": r.date, "kind": r.kind, "text": r.text, "sent_to": r.sent_to,
                         "sent_at": r.sent_at.isoformat() if r.sent_at else None, "created_at": r.created_at.isoformat()} for r in rows]}


# ── settings / app / brief ──────────────────────────────────────────────────

@router.get("/settings")
def settings_get(_: str = Depends(viewer), db: DBSession = Depends(get_db)):
    app = ensure_app(db)
    return {"settings": cfg.get_all(db), "editable": list(cfg.EDITABLE.keys()),
            "app": {"id": app.id, "name": app.name, "url": app.url, "country": app.country, "currency": app.currency,
                    "time_zone": app.time_zone, "meta_ad_account_id": app.meta_ad_account_id, "meta_pixel_id": app.meta_pixel_id,
                    "meta_page_id": app.meta_page_id, "handover_done": bool(app.handover_done), "kill_switch": bool(app.kill_switch)},
            "env": {"META_READ_TOKEN": meta_api.read_configured(), "META_WRITE_TOKEN": meta_api.write_configured(),
                    "META_PAGE_TOKEN": meta_api.page_configured(), "GEMINI_API_KEY": llm.available(),
                    "RESEND_API_KEY": bool(os.getenv("RESEND_API_KEY")),
                    "MK_RUNNER_MODE": runner.mode(), "MK_PUBLISH_MODE": publisher.mode()}}


class SettingIn(BaseModel):
    key: str
    value: Any


@router.post("/settings")
def settings_set(body: SettingIn, who: str = Depends(approver), db: DBSession = Depends(get_db)):
    try:
        v = cfg.set_value(db, body.key, body.value, who)
    except (ValueError, TypeError) as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"ok": True, "key": body.key, "value": v}


class AppIn(BaseModel):
    meta_ad_account_id: Optional[str] = None
    meta_pixel_id: Optional[str] = None
    meta_page_id: Optional[str] = None
    time_zone: Optional[str] = None
    country: Optional[str] = None
    currency: Optional[str] = None
    url: Optional[str] = None
    handover_done: Optional[bool] = None


@router.post("/app")
def app_set(body: AppIn, who: str = Depends(approver), db: DBSession = Depends(get_db)):
    app = ensure_app(db)
    for k in ("meta_ad_account_id", "meta_pixel_id", "meta_page_id", "time_zone", "country", "currency", "url"):
        v = getattr(body, k)
        if v is not None:
            setattr(app, k, v.strip() or None)
    if body.handover_done is not None:
        app.handover_done = body.handover_done
    db.commit()
    return {"ok": True}


@router.get("/brief")
def brief_get(_: str = Depends(viewer), db: DBSession = Depends(get_db)):
    b = brief_mod.latest(db) or brief_mod.seed(db)
    if not b:
        return {"brief": None}
    return {"brief": {"version": b.version, "body": b.body, "allowed_claims": json.loads(b.allowed_claims or "[]"),
                      "banned_claims": json.loads(b.banned_claims or "[]"), "approved_by": b.approved_by,
                      "approved_at": b.approved_at.isoformat() if b.approved_at else None}}


class BriefIn(BaseModel):
    body: str
    allowed_claims: List[str]
    banned_claims: List[str]


@router.post("/brief")
def brief_edit(body: BriefIn, who: str = Depends(approver), db: DBSession = Depends(get_db)):
    b = brief_mod.new_version(db, body.body, body.allowed_claims, body.banned_claims, who)
    return {"ok": True, "version": b.version}


@router.post("/brief/approve")
def brief_approve(who: str = Depends(approver), db: DBSession = Depends(get_db)):
    b = brief_mod.approve(db, who)
    return {"ok": True, "version": b.version, "approved_by": b.approved_by}
