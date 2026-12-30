"""The dashboard's API, under /api.

Login: one passphrase (env MK_DASHBOARD_PASSPHRASE) plus a name. Only names in
the approvers setting may approve, reject, stop, or change settings; anyone
with the passphrase may read. No passphrase set = the dashboard stays locked.

Nothing here talks to Meta directly except through runner.execute(), which is
started in a background thread after a saved yes.
"""
import hmac
import json
import mimetypes
import os
import re
import threading
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import hashlib
import uuid

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Request, UploadFile
from loguru import logger
from fastapi.responses import RedirectResponse, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session as DBSession

from .db import get_db
from . import analyst, brief as brief_mod, checker, llm, manager, meta_api, pipeline, producer, publisher, runner, scheduler, settings as cfg, storage
from .db import db_target
from .clock import today, yesterday
from .models import (MkAd, MkAgentEvent, MkAgentRun, MkCreative, MkExperiment, MkMedia, MkPost, MkProposal, MkReport, MkSignup,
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

_checks: Dict[str, Any] = {"at": 0.0, "data": None}
_checks_lock = threading.Lock()


_META_WHEN = re.compile(r"(?:\w+day,\s*)?(?P<d>\d{1,2}-[A-Za-z]{3}-\d{2})\s+(?P<t>\d{1,2}:\d{2}:\d{2})\s+(?P<z>PST|PDT)")
_META_HINTS = (
    ("session has expired", "the Page token came from a short-lived token — extend the user token first, then read me/accounts with the extended one"),
    ("cannot parse access token", "the saved value is not a token — copy the whole string, no quotes and no line break"),
    ("session has been invalidated", "the Facebook password changed — generate both tokens again"),
    ("malformed access token", "the saved value is cut off — copy the whole token"),
)


def _meta_reason(e: Exception) -> str:
    """Meta's own words on one line. Meta stamps its token errors in US Pacific time,
    which reads as a foreign clock here, so show them in IST and add the usual fix."""
    msg = " ".join(str(e).split())

    def _ist(m: "re.Match") -> str:
        try:
            t = datetime.strptime(f"{m.group('d')} {m.group('t')}", "%d-%b-%y %H:%M:%S")
        except ValueError:
            return m.group(0)
        return (t + timedelta(hours=13 if m.group("z") == "PST" else 12, minutes=30)).strftime("%d %b %Y, %H:%M IST")

    msg = _META_WHEN.sub(_ist, msg)
    low = msg.lower()
    for needle, hint in _META_HINTS:
        if needle in low:
            return f"{msg[:200]} — {hint}"
    return msg[:200]


def _self_checks(db: DBSession) -> Dict[str, Any]:
    """Does the model answer, does the Page token work — public names only, no
    secrets, refreshed at most every 10 minutes so /health stays cheap."""
    import time as _t
    with _checks_lock:
        if _checks["data"] is not None and _t.time() - _checks["at"] < 600:
            return _checks["data"]
    out: Dict[str, Any] = {"llm": None, "page": None, "ads": None}
    try:
        s = cfg.get_all(db)
        if meta_api.read_configured():
            try:
                app = ensure_app(db)
                acc = meta_api.read_client(app.meta_ad_account_id).account()
                out["ads"] = {"ok": True, "account": acc.get("name"), "currency": acc.get("currency"),
                              "status": acc.get("account_status")}
            except Exception as e:
                out["ads"] = {"ok": False, "reason": _meta_reason(e)}
        if llm.available():
            st = llm.status(str(s.get("llm_model") or llm.DEFAULT_MODEL), str(s.get("llm_model_pro") or llm.DEFAULT_MODEL))
            out["llm"] = {"ok": bool(st.get("ok")), "model": st.get("model"), "reason": (st.get("reason") or "")[:120] or None,
                          "available": st.get("available")}
        if meta_api.page_configured():
            try:
                app = ensure_app(db)
                me = meta_api.page_client(app.meta_page_id, os.getenv("META_IG_USER_ID")).me()
                out["page"] = {"ok": True, "page": (me.get("page") or {}).get("name"),
                               "instagram": (me.get("instagram") or {}).get("username")}
            except Exception as e:
                out["page"] = {"ok": False, "reason": _meta_reason(e)}
    except Exception as e:
        out["error"] = str(e)[:120]
    with _checks_lock:
        _checks["at"], _checks["data"] = _t.time(), out
    return out


def _frames_available() -> bool:
    try:
        from . import frames
        return frames.available()
    except Exception:
        return False


def _safe_err(e: Exception) -> str:
    """An error message with no secret in it: strip anything that looks like a password or key."""
    import re
    msg = str(e).split("\n")[0]
    msg = re.sub(r"://([^:/@\s]+):([^@\s]+)@", r"://\1:***@", msg)
    msg = re.sub(r"(sk-ant-|sb_secret_|EAA)[A-Za-z0-9_\-]+", r"\1***", msg)
    # an unencoded '@' in the password makes the tail of the password show up as the "host name"
    msg = re.sub(r'"[^"\s]*@([^"\s]+)"', r'"***@\1" (a character in the password, such as @, must be percent-encoded)', msg)
    return msg[:300]


@router.get("/health")
def health(db: DBSession = Depends(get_db)):
    base = {"runner_mode": runner.mode(), "publish_mode": publisher.mode(),
            "meta_read": meta_api.read_configured(), "meta_write": meta_api.write_configured(), "meta_page": meta_api.page_configured(),
            "llm_key": llm.available(), "dashboard_locked": not bool(_passphrase()),
            "db": db_target(), "storage": storage.configured(), "covers": _frames_available()}
    try:
        app = ensure_app(db)
    except Exception as e:
        # the agents' database is not reachable: say so instead of a bare 500
        db.rollback()
        return {**base, "ok": False, "db_error": _safe_err(e)}
    return {
        **base, "ok": True, "app": app.name, "handover_done": bool(app.handover_done), "kill_switch": bool(app.kill_switch),
        "account": app.meta_ad_account_id, "time_zone": app.time_zone, "today": today(db).isoformat(),
        "checks": _self_checks(db),
    }


@router.get("/llm-status")
def llm_status(_: str = Depends(viewer), db: DBSession = Depends(get_db)):
    s = cfg.get_all(db)
    return llm.status(str(s.get("llm_model") or llm.DEFAULT_MODEL), str(s.get("llm_model_pro") or llm.DEFAULT_MODEL))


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
    "producer": {"dept": "posting", "title": "Video producer", "does": "OFF — you supply the videos (Posting → Upload). Can write a daily brief for the Mac to render when switched back on.", "when": "Off"},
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
    if name == "refresh":
        _bg("refresh", pipeline.refresh, f"manual:{who}")
        return {"started": "refresh"}
    if name == "digest":
        return pipeline.post_digest(f"manual:{who}")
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
            "format": publisher.format_of(p, c), "hashtags": p.hashtags, "status": p.status, "approved_by": p.approved_by,
            "scheduled_at": p.scheduled_at.isoformat() + "Z" if p.scheduled_at else None,
            "approved_at": p.approved_at.isoformat() if p.approved_at else None,
            "published_at": p.published_at.isoformat() if p.published_at else None,
            "permalink": p.permalink, "meta_post_id": p.meta_post_id, "error": p.error,
            "meta_reply": json.loads(p.meta_reply) if p.meta_reply else None,
            "creative": {"id": c.id, "name": c.name, "type": c.type, "status": c.status, "file_url": c.file_url, "hook": c.hook,
                         "audience": c.audience, "length_sec": c.length_sec, "items": publisher.items_of(c), "brief": brief} if c else None}


@router.get("/posts")
def posts(_: str = Depends(viewer), db: DBSession = Depends(get_db)):
    rows = db.query(MkPost).filter(MkPost.app_id == APP_ID).order_by(MkPost.id.desc()).limit(120).all()
    cr = {c.id: c for c in db.query(MkCreative).filter(MkCreative.id.in_([p.creative_id for p in rows] or [0])).all()}
    return {"posts": [_post_dict(p, cr.get(p.creative_id)) for p in rows], "publish_mode": publisher.mode(),
            "page_configured": meta_api.page_configured(), "auto_publish": bool(cfg.get(db, "auto_publish"))}


class PostIn(BaseModel):
    caption: Optional[str] = None
    hashtags: Optional[str] = None          # the keyword line under the caption
    scheduled_at: Optional[str] = None      # ISO 8601 (UTC "…Z" or with offset); empty = post now


def _parse_when(v: Optional[str]) -> Optional[datetime]:
    if not v:
        return None
    try:
        d = datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(status_code=400, detail="scheduled_at must be an ISO date-time")
    if d.tzinfo is not None:
        d = d.astimezone(timezone.utc).replace(tzinfo=None)
    return d


def _publish(pid: int):
    from .db import SessionLocal
    db = SessionLocal()
    try:
        publisher.publish(db, pid)
    finally:
        db.close()


@router.post("/posts/{pid}/approve")
def post_approve(pid: int, body: PostIn, who: str = Depends(approver), db: DBSession = Depends(get_db)):
    """A yes. With scheduled_at the post waits for that time (the 5-minute job posts it); without, it goes now."""
    try:
        p = publisher.approve(db, pid, who, body.caption, _parse_when(body.scheduled_at), body.hashtags)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))
    if p.status == "approved":
        _bg(f"publisher:{pid}", _publish, pid)
    return {"ok": True, "status": p.status, "scheduled_at": p.scheduled_at.isoformat() + "Z" if p.scheduled_at else None, "publish_mode": publisher.mode()}


@router.post("/posts/publish-all")
def publish_all(who: str = Depends(approver), db: DBSession = Depends(get_db)):
    """One button: everything scheduled goes out now (in slot order)."""
    rows = db.query(MkPost).filter(MkPost.app_id == APP_ID, MkPost.status == "scheduled").order_by(MkPost.scheduled_at.asc(), MkPost.id.asc()).all()
    ids = []
    for p in rows:
        p.status, p.scheduled_at, p.approved_by, p.approved_at = "approved", None, who, datetime.utcnow()
        ids.append(p.id)
    db.commit()
    for pid in ids:
        try:
            _bg(f"publisher:{pid}", _publish, pid)
        except HTTPException:
            pass
    return {"ok": True, "publishing": ids, "publish_mode": publisher.mode()}


@router.post("/creatives/{cid}/unpublish")
def creative_unpublish(cid: int, who: str = Depends(approver), db: DBSession = Depends(get_db)):
    """One button to take a video/image back everywhere: cancels what is waiting or scheduled,
    deletes what we posted on Facebook, and lists the Instagram posts to delete by hand."""
    out = publisher.unpublish(db, cid, who)
    if not out.get("ok"):
        raise HTTPException(status_code=404, detail=out.get("reason", "not found"))
    return out


class BulkScheduleIn(BaseModel):
    start: str                     # ISO date-time of the first slot
    every_hours: int = 24
    platforms_together: bool = True   # both platforms at the same slot per video


@router.post("/posts/bulk-schedule")
def bulk_schedule(body: BulkScheduleIn, who: str = Depends(approver), db: DBSession = Depends(get_db)):
    """Schedule every waiting post (drafted/rendered), one video per slot, in upload order."""
    start = _parse_when(body.start)
    if not start:
        raise HTTPException(status_code=400, detail="start is required")
    rows = db.query(MkPost).filter(MkPost.app_id == APP_ID, MkPost.status.in_(("drafted", "rendered"))).order_by(MkPost.creative_id.asc(), MkPost.id.asc()).all()
    slot_of: Dict[int, datetime] = {}
    out = []
    for p in rows:
        if p.creative_id not in slot_of:
            slot_of[p.creative_id] = start + timedelta(hours=body.every_hours * len(slot_of))
        when = slot_of[p.creative_id]
        publisher.approve(db, p.id, who, None, when if when > datetime.utcnow() else None)
        if p.status == "approved":
            _bg(f"publisher:{p.id}", _publish, p.id)
        out.append({"id": p.id, "platform": p.platform, "scheduled_at": p.scheduled_at.isoformat() + "Z" if p.scheduled_at else "now"})
    return {"ok": True, "scheduled": out}


# ── media: videos the owner drops on the dashboard ──────────────────────────

MAX_UPLOAD = int(os.getenv("MK_MAX_UPLOAD_MB", "200")) * 1024 * 1024
IMG_MAX_BYTES = 8 * 1024 * 1024          # Instagram's limit for an image


def _put_media(db: DBSession, name: str, data: bytes, mime: str, ext: str, who: str, base: str) -> Tuple[str, str]:
    """Store one file (Supabase Storage when configured, else the database) and return
    (media id, public URL). Raises RuntimeError when Storage refuses."""
    mid = uuid.uuid4().hex
    public = f"{base}{router.prefix}/media/{mid}.{ext}"
    blob = data
    if storage.configured():
        public = storage.upload(f"{mid}.{ext}", data, mime)      # RuntimeError on failure
        blob = b""
    db.add(MkMedia(id=mid, app_id=APP_ID, filename=name, mime=mime, size=len(data),
                   sha256=hashlib.sha256(data).hexdigest(), data=blob, url=(public if not blob else None), created_by=who))
    db.flush()
    return mid, public


def _prep_image(data: bytes, mime: str, kind: str) -> Tuple[bytes, str]:
    """Make an image Meta accepts: JPEG, upright, inside the ratio limits (feed 4:5 … 1.91:1,
    story 9:16 — padded on a dark canvas, never cropped), at most 1440 px wide and 8 MB.
    Without Pillow the file is stored as it came."""
    try:
        import io
        from PIL import Image, ImageOps
    except Exception:
        return data, mime
    try:
        im = Image.open(io.BytesIO(data))
        im = ImageOps.exif_transpose(im)
        if im.mode != "RGB":
            if im.mode in ("RGBA", "LA", "P"):
                rgba = im.convert("RGBA")
                bg = Image.new("RGB", rgba.size, (255, 255, 255))
                bg.paste(rgba, mask=rgba.split()[-1])
                im = bg
            else:
                im = im.convert("RGB")
        w, h = im.size
        ratio = w / h
        lo, hi = (9 / 16, 9 / 16) if kind == "story" else (0.8, 1.91)
        if ratio < lo * 0.995 or ratio > hi * 1.005:
            target = lo if ratio < lo else hi
            W, H = (int(round(h * target)), h) if ratio < target else (w, int(round(w / target)))
            canvas = Image.new("RGB", (W, H), (17, 17, 17))
            canvas.paste(im, ((W - w) // 2, (H - h) // 2))
            im = canvas
        if im.size[0] > 1440:
            im = im.resize((1440, int(round(im.size[1] * 1440 / im.size[0]))), Image.LANCZOS)
        q = 90
        while True:
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=q, optimize=True)
            out = buf.getvalue()
            if len(out) <= IMG_MAX_BYTES or q <= 50:
                return out, "image/jpeg"
            q -= 10
    except Exception:
        return data, mime


def _slot_plan(db: DBSession, per_day: int, start: Optional[datetime], count: int) -> List[datetime]:
    """`count` posting moments (UTC naive), `per_day` a day at the slot times from settings,
    beginning on the start day (account time) — only moments at least 10 minutes away, and
    never within 30 minutes of something already on the calendar (so a later upload fills
    the free slots around what is scheduled instead of doubling up)."""
    from .clock import account_tz
    tz = account_tz(db)
    now_local = datetime.now(tz)
    first_day = (start.replace(tzinfo=timezone.utc).astimezone(tz) if start else now_local).date()
    times = cfg.slot_times(db, per_day)
    taken = [r[0] for r in db.query(MkPost.scheduled_at).filter(MkPost.app_id == APP_ID, MkPost.status.in_(("scheduled", "drafted", "rendered")),
                                                                 MkPost.scheduled_at.isnot(None)).all()]
    out: List[datetime] = []
    day = first_day
    for _ in range(400):
        for hh, mm in times:
            local = datetime.combine(day, datetime.min.time(), tzinfo=tz).replace(hour=hh, minute=mm)
            if start and local < start.replace(tzinfo=timezone.utc).astimezone(tz):
                continue
            if local < now_local + timedelta(minutes=10):
                continue
            utc = local.astimezone(timezone.utc).replace(tzinfo=None)
            if any(abs((utc - t).total_seconds()) < 1800 for t in taken + out):
                continue
            out.append(utc)
            if len(out) >= count:
                return out
        day += timedelta(days=1)
    return out


class ScheduleIn(BaseModel):
    scheduled_at: Optional[str] = None   # ISO; empty = post now


@router.post("/creatives/{cid}/schedule")
def creative_schedule(cid: int, body: ScheduleIn, who: str = Depends(approver), db: DBSession = Depends(get_db)):
    """Move a video/image on the calendar (both platforms together), or post it now."""
    when = _parse_when(body.scheduled_at)
    rows = db.query(MkPost).filter(MkPost.creative_id == cid,
                                   MkPost.status.in_(("drafted", "rendered", "rejected", "scheduled", "failed", "blocked", "simulated"))).all()
    if not rows:
        raise HTTPException(status_code=409, detail="nothing on this creative can be moved (already published or publishing)")
    out = []
    for p in rows:
        publisher.approve(db, p.id, who, None, when)
        if p.status == "approved":
            try:
                _bg(f"publisher:{p.id}", _publish, p.id)
            except HTTPException:
                pass
        out.append({"id": p.id, "platform": p.platform, "status": p.status})
    return {"ok": True, "posts": out, "scheduled_at": when.isoformat() + "Z" if when else None, "publish_mode": publisher.mode()}


@router.post("/media")
async def media_upload(request: Request, files: List[UploadFile] = File(...), note: str = Form(""), audience: str = Form("habits"),
                       kind: str = Form("feed"), carousel: str = Form("auto"), platforms: str = Form(""),
                       per_day: int = Form(0), start: str = Form(""), at: str = Form(""), now: int = Form(0),
                       who: str = Depends(approver), db: DBSession = Depends(get_db)):
    """Upload videos and/or images. Feed: a video → Reel (Instagram) + video post (Facebook); one
    image → image post; 2–10 images in one drop → one carousel (or separate posts). Story: every
    file → a story on both platforms. Each becomes a ready creative (rights ok — you own it) with a
    drafted post per platform and a caption + keyword line to review. `platforms` narrows the
    targets (instagram / facebook / both); `per_day` > 0 schedules everything straight away, that
    many posts a day at the slot times, from `start` (ISO) or now. Files go to Supabase Storage
    (or the database) and are served at public, unguessable URLs that Meta fetches."""
    kind = "story" if (kind or "").lower() == "story" else "feed"
    s = cfg.get_all(db)
    allowed_platforms = [x.strip() for x in str(s["post_platforms"]).split(",") if x.strip()]
    chosen = [x.strip().lower() for x in (platforms or "").split(",") if x.strip()]
    platforms_list = [p for p in chosen if p in ("instagram", "facebook")] or allowed_platforms
    platforms = platforms_list
    # Public base of THIS app: scheme + host + the mount prefix. request.base_url drops the
    # prefix for a mounted sub-app (it uses the outer app's root), so build it from root_path.
    host = request.url.netloc
    local = host.split(":")[0] in ("localhost", "127.0.0.1", "0.0.0.0", "testserver")
    scheme = request.url.scheme if local else "https"     # the platform always serves https publicly; Meta needs https
    base = os.getenv("MK_PUBLIC_URL", "").rstrip("/") or f"{scheme}://{host}{request.scope.get('root_path', '')}"
    stored: List[Dict[str, Any]] = []
    for f in files:
        data = await f.read()
        if not data:
            continue
        if len(data) > MAX_UPLOAD:
            raise HTTPException(status_code=413, detail=f"{f.filename} is over {MAX_UPLOAD // (1024 * 1024)} MB")
        name = f.filename or "file"
        mime = (f.content_type or "").lower() or (mimetypes.guess_type(name)[0] or "")
        if mime.startswith("video/"):
            fkind, ext = "video", "mp4"
        elif mime.startswith("image/"):
            data, mime = _prep_image(data, mime, kind)
            if len(data) > IMG_MAX_BYTES:
                raise HTTPException(status_code=413, detail=f"{name}: an image must be under 8 MB")
            fkind, ext = "image", ("jpg" if mime == "image/jpeg" else (mime.split("/")[-1] or "img"))
        else:
            raise HTTPException(status_code=400, detail=f"{name}: only video or image files")
        try:
            mid, public = _put_media(db, name, data, mime, ext, who, base)
        except RuntimeError as e:
            raise HTTPException(status_code=502, detail=f"{name}: {e}")
        stored.append({"media_id": mid, "url": public, "kind": fkind, "mime": mime, "name": name, "bytes": data})
    if not stored:
        raise HTTPException(status_code=400, detail="no files")

    def title_of(x: Dict[str, Any]) -> str:
        return (x["name"].rsplit(".", 1)[0].replace("_", " ").replace("-", " ").strip() or x["kind"])[:120]

    images = [x for x in stored if x["kind"] == "image"]
    videos = [x for x in stored if x["kind"] == "video"]
    groups: List[Tuple[str, str, List[Dict[str, Any]], str]] = []      # creative type, post format, files, title
    if kind == "story":
        for x in stored:
            groups.append((x["kind"], "story", [x], title_of(x)))
    else:
        for v in videos:
            groups.append(("video", "auto", [v], title_of(v)))
        one = (carousel or "auto").lower() in ("auto", "1", "true", "yes", "carousel")
        if images and one and len(images) > 10:
            raise HTTPException(status_code=400, detail="a carousel takes at most 10 images — select fewer, or choose separate posts")
        if len(images) >= 2 and one:
            groups.append(("carousel", "carousel", images, f"{title_of(images[0])} (+{len(images) - 1})"[:120]))
        else:
            for im in images:
                groups.append(("image", "image", [im], title_of(im)))

    # when should it go: now (no time given) / at one moment / a plan (N a day) / no proposal.
    # Nothing is posted or scheduled here — the posts are PREPARED (caption, keywords, cover,
    # proposed time) and wait for one "Looks good" on the dashboard.
    at_when = _parse_when(at) if at else None
    if now:
        plan_mode = "now"
    elif at_when:
        plan_mode = "at" if at_when > datetime.utcnow() + timedelta(seconds=30) else "now"
    elif per_day and per_day > 0:
        plan_mode = "plan"
    else:
        plan_mode = "draft"
    plan = {"mode": plan_mode, "at": at_when.isoformat() + "Z" if at_when else None, "per_day": int(per_day or 0), "start": start or None}
    made = []
    cids: List[int] = []
    for ctype, fmt, items, title in groups:
        c = MkCreative(app_id=APP_ID, name=title, type=ctype, audience=audience, angle="owner upload", hook=note[:300] or None,
                       file_url=items[0]["url"], sha256=None, rights_ok=True, status="ready", created_by=who,
                       brief_json=json.dumps({"source": "upload", "kind": kind, "note": note[:1000], "preparing": True, "plan": plan,
                                              "media_id": items[0]["media_id"], "media_ids": [i["media_id"] for i in items],
                                              "items": [{"url": i["url"], "kind": i["kind"], "mime": i["mime"], "media_id": i["media_id"]} for i in items],
                                              "ad": {"primary_text": "", "headline": "Build my first week free", "cta": "SIGN_UP"}}))
        db.add(c)
        db.flush()
        post_ids = []
        for pl in platforms:
            p = MkPost(app_id=APP_ID, creative_id=c.id, date=today(db).isoformat(), platform=pl, format=fmt, caption="", hashtags="", status="drafted")
            db.add(p)
            db.flush()
            post_ids.append(p.id)
        cids.append(c.id)
        made.append({"creative_id": c.id, "name": c.name, "type": ctype, "format": fmt, "files": len(items), "url": c.file_url,
                     "platforms": platforms, "post_ids": post_ids, "status": "preparing"})
    db.commit()
    payload = {c_id: {"title": title, "fmt": fmt, "ctype": ctype, "video": next((i.get("bytes") for i in items if i["kind"] == "video"), b"") or b"",
                      "images": [i.get("bytes") or b"" for i in items if i["kind"] == "image"][:4],
                      "media_id": items[0]["media_id"]} for c_id, (ctype, fmt, items, title) in zip(cids, groups)}
    link = f"{base}/"
    if os.getenv("MK_PREPARE_SYNC", "0") == "1":
        _prepare_batch(cids, payload, who, base, link, note, audience)
    else:
        threading.Thread(target=_prepare_batch, args=(cids, payload, who, base, link, note, audience), daemon=True, name="agents-prepare").start()
    return {"ok": True, "uploaded": made, "mode": plan_mode, "preparing": os.getenv("MK_PREPARE_SYNC", "0") != "1", "publish_mode": publisher.mode()}


def _prepare_batch(cids: List[int], payload: Dict[int, Dict[str, Any]], who: str, base: str, link: str, note: str, audience: str) -> None:
    """After an upload: cover frames for each video (rule pick, then the model's pick), a caption
    and a keyword line per post, and a proposed moment from the plan. Then one mail: 'ready for
    your OK'. Runs in the background; the dashboard shows 'preparing…' until it is done."""
    from .db import SessionLocal
    from . import frames
    from .events import run as _run
    db = SessionLocal()
    try:
        with _run(db, "producer", f"prepare:{who}") as r:
            s = cfg.get_all(db)
            first = db.query(MkCreative).filter(MkCreative.id == cids[0]).first() if cids else None
            plan = (json.loads(first.brief_json or "{}").get("plan") or {}) if first else {}
            mode = plan.get("mode") or "draft"
            slots: List[datetime] = []
            if mode == "plan":
                slots = _slot_plan(db, int(plan.get("per_day") or 1), _parse_when(plan.get("start")) if plan.get("start") else None, len(cids))
            at_when = _parse_when(plan.get("at")) if plan.get("at") else None
            for n, cid in enumerate(cids):
                c = db.query(MkCreative).filter(MkCreative.id == cid).first()
                if not c:
                    continue
                brief = json.loads(c.brief_json or "{}")
                info = payload.get(cid, {})
                # what the model will LOOK at when writing the caption: the image(s), or the video's stills
                look: List[bytes] = [frames.shrink(b) for b in (info.get("images") or []) if b]
                # 1. covers for a video
                if info.get("video") and info.get("fmt") != "story":
                    try:
                        stills, dur = frames.extract(info["video"])
                        look = [frames.shrink(j) for _, j in stills]
                        if dur:
                            c.length_sec = float(dur)
                        covers = []
                        for i, (t, jpg) in enumerate(stills):
                            mid, url = _put_media(db, f"cover-{info.get('media_id', cid)}-{i}.jpg", jpg, "image/jpeg", "jpg", who, base)
                            covers.append({"t": t, "url": url, "media_id": mid, **frames.score(jpg)})
                        if covers:
                            pick = frames.rule_pick(covers)
                            by, why = "rule", "sharpest, well-lit frame"
                            mi, mwhy = frames.model_pick([j for _, j in stills], f"Title: {info.get('title')}. What it shows: {note or '—'}.", str(s["llm_model"]))
                            if mi is not None:
                                pick, by, why = mi, "model", mwhy
                            brief.update({"covers": covers, "cover_url": covers[pick]["url"], "cover_index": pick, "cover_by": by, "cover_why": why})
                            r.log(f"#{cid} {c.name}: {len(covers)} cover frames, picked #{pick} by {by}" + (f" — {why}" if why else ""))
                        else:
                            r.log(f"#{cid} {c.name}: no cover frames (ffmpeg missing or video unreadable)")
                    except Exception as e:
                        r.warn(f"#{cid} covers skipped: {type(e).__name__}: {str(e)[:120]}")
                # 2. caption + keywords
                caps = producer.captions_for(db, c.name, note, audience, r=r, media=("story" if info.get("fmt") == "story" else (info.get("ctype") or c.type or "video")),
                                             images=look)
                if caps.get("seen"):
                    brief["seen"] = caps["seen"]
                    r.log(f"#{cid} the model saw: {caps['seen'][:140]}")
                if caps.get("audience") and (c.audience or "auto") in ("auto", "", "general"):
                    c.audience = caps["audience"]          # the model decided who the file speaks to
                # 3. the proposed moment
                when = slots[n] if (mode == "plan" and n < len(slots)) else (at_when if mode == "at" else None)
                for p in db.query(MkPost).filter(MkPost.creative_id == cid).all():
                    if p.status == "drafted":
                        p.caption = caps.get(p.platform) or caps.get("facebook") or ""
                        p.hashtags = "" if p.format == "story" else (caps.get("keywords") or s["post_hashtags"])
                        p.scheduled_at = when
                brief["preparing"] = False
                c.brief_json = json.dumps(brief, ensure_ascii=False)
                db.commit()
            txt = publisher.review_text(db, cids, link)
            r.decision(f"{len(cids)} post(s) prepared for review ({mode})", {"creatives": cids})
            r.summary = f"{len(cids)} prepared → waiting for OK"
            try:
                from . import manager
                manager.send_email(db, f"{txt['count']} post{'s' if txt['count'] != 1 else ''} ready for your OK", txt["text"], r)
            except Exception as e:
                r.warn(f"review mail: {e}")
    except Exception as e:
        logger.warning(f"[Agents] prepare failed: {e}")
        try:
            for cid in cids:
                c = db.query(MkCreative).filter(MkCreative.id == cid).first()
                if c:
                    b = json.loads(c.brief_json or "{}")
                    b["preparing"] = False
                    b["prepare_error"] = str(e)[:200]
                    c.brief_json = json.dumps(b)
            db.commit()
        except Exception:
            pass
    finally:
        db.close()


class ConfirmIn(BaseModel):
    creative_ids: Optional[List[int]] = None   # empty = everything that is waiting


@router.post("/posts/confirm")
def posts_confirm(body: ConfirmIn, who: str = Depends(approver), db: DBSession = Depends(get_db)):
    """The one 'Looks good': every prepared post goes where its proposed time says — a future
    moment → scheduled (calendar), none or past → posted now."""
    q = db.query(MkPost).filter(MkPost.app_id == APP_ID, MkPost.status.in_(("drafted", "rendered")))
    if body.creative_ids:
        q = q.filter(MkPost.creative_id.in_(body.creative_ids))
    rows = q.order_by(MkPost.scheduled_at.asc().nullsfirst(), MkPost.id.asc()).all()
    cr = {c.id: c for c in db.query(MkCreative).filter(MkCreative.id.in_([p.creative_id for p in rows] or [0])).all()}
    out = {"scheduled": [], "publishing": [], "skipped": []}
    for p in rows:
        c = cr.get(p.creative_id)
        try:
            brief = json.loads(c.brief_json or "{}") if c else {}
        except Exception:
            brief = {}
        if brief.get("preparing"):
            out["skipped"].append({"id": p.id, "why": "still preparing"})
            continue
        if len((p.caption or "").strip()) < 10 and publisher.format_of(p, c) != "story":
            out["skipped"].append({"id": p.id, "why": "caption empty"})
            continue
        when = p.scheduled_at if (p.scheduled_at and p.scheduled_at > datetime.utcnow() + timedelta(seconds=30)) else None
        publisher.approve(db, p.id, who, None, when)
        if p.status == "approved":
            try:
                _bg(f"publisher:{p.id}", _publish, p.id)
            except HTTPException:
                pass
            out["publishing"].append(p.id)
        else:
            out["scheduled"].append(p.id)
    return {"ok": True, **out, "publish_mode": publisher.mode()}


class ProposeIn(BaseModel):
    scheduled_at: Optional[str] = None   # empty = "as soon as I say yes"


@router.post("/creatives/{cid}/propose")
def creative_propose(cid: int, body: ProposeIn, who: str = Depends(approver), db: DBSession = Depends(get_db)):
    """Change the proposed moment of a prepared post before saying yes (both platforms together)."""
    when = _parse_when(body.scheduled_at)
    rows = db.query(MkPost).filter(MkPost.creative_id == cid, MkPost.status.in_(("drafted", "rendered"))).all()
    if not rows:
        raise HTTPException(status_code=409, detail="nothing waiting on this creative")
    for p in rows:
        p.scheduled_at = when
    c = db.query(MkCreative).filter(MkCreative.id == cid).first()
    if c:
        b = json.loads(c.brief_json or "{}")
        b.setdefault("plan", {})["mode"] = "at" if when else "now"
        c.brief_json = json.dumps(b, ensure_ascii=False)
    db.commit()
    return {"ok": True, "scheduled_at": when.isoformat() + "Z" if when else None}


class CoverIn(BaseModel):
    url: str


@router.post("/creatives/{cid}/cover")
def creative_cover(cid: int, body: CoverIn, who: str = Depends(approver), db: DBSession = Depends(get_db)):
    """The owner taps another frame as the reel's cover."""
    c = db.query(MkCreative).filter(MkCreative.id == cid).first()
    if not c:
        raise HTTPException(status_code=404, detail="Not found")
    b = json.loads(c.brief_json or "{}")
    urls = [x.get("url") for x in b.get("covers") or []]
    if body.url not in urls:
        raise HTTPException(status_code=400, detail="not one of this video's frames")
    b.update({"cover_url": body.url, "cover_index": urls.index(body.url), "cover_by": "owner", "cover_why": f"chosen by {who}"})
    c.brief_json = json.dumps(b, ensure_ascii=False)
    db.commit()
    return {"ok": True, "cover_url": body.url}


@router.get("/media/{name}", include_in_schema=False)
def media_get(name: str, request: Request, db: DBSession = Depends(get_db)):
    """Public by design (Meta fetches it); the id is unguessable. Supports Range for the player.
    The extension in the URL is cosmetic (…/<id>.mp4, …/<id>.jpg); the stored mime type is served."""
    mid = name.split(".", 1)[0]
    m = db.query(MkMedia).filter(MkMedia.id == mid).first()
    if not m:
        raise HTTPException(status_code=404, detail="Not found")
    if m.url and not m.data:
        return RedirectResponse(m.url, status_code=307)
    data = m.data
    total = len(data)
    headers = {"Accept-Ranges": "bytes", "Cache-Control": "public, max-age=31536000, immutable", "Content-Disposition": f'inline; filename="{m.filename}"'}
    rng = request.headers.get("range")
    if rng and rng.startswith("bytes="):
        try:
            a, b = rng[6:].split("-", 1)
            start = int(a) if a else max(0, total - int(b))
            end = int(b) if (b and a) else total - 1
            end = min(end, total - 1)
            if start > end or start >= total:
                return Response(status_code=416, headers={"Content-Range": f"bytes */{total}"})
            chunk = data[start:end + 1]
            headers.update({"Content-Range": f"bytes {start}-{end}/{total}", "Content-Length": str(len(chunk))})
            return Response(content=chunk, status_code=206, media_type=m.mime, headers=headers)
        except ValueError:
            pass
    headers["Content-Length"] = str(total)
    return Response(content=data, media_type=m.mime, headers=headers)


@router.delete("/media/{mid}")
def media_delete(mid: str, who: str = Depends(approver), db: DBSession = Depends(get_db)):
    m = db.query(MkMedia).filter(MkMedia.id == mid).first()
    gone = {mid}
    # every creative built on this file (a carousel lists all its files) is retired with its waiting posts
    # (also when the file itself is already gone — pressing Delete twice must not say "Not found")
    for c in db.query(MkCreative).filter((MkCreative.brief_json.like(f"%{mid}%")) | (MkCreative.file_url.like(f"%/media/{mid}.%"))).all():
        for p in db.query(MkPost).filter(MkPost.creative_id == c.id, MkPost.status.in_(("drafted", "rendered", "scheduled"))).all():
            p.status = "rejected"
        c.status = "retired"
        try:
            gone.update(json.loads(c.brief_json or "{}").get("media_ids") or [])
        except Exception:
            pass
    for g in gone:
        row = db.query(MkMedia).filter(MkMedia.id == g).first()
        if row:
            path = storage.path_of(row.url or "")
            if path:
                storage.delete(path)
            db.delete(row)
    db.commit()
    return {"ok": True, "deleted": len(gone)}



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
    if body.hashtags is not None:
        p.hashtags = body.hashtags.strip()[:600]
    db.commit()
    return {"ok": True}


_channels: Dict[str, Any] = {"at": 0.0, "data": None}


@router.get("/channels")
def channels(fresh: int = 0, _: str = Depends(viewer), db: DBSession = Depends(get_db)):
    """The Page and the Instagram account as Meta sees them right now: followers and the
    latest posts with their likes. Cached ten minutes; ?fresh=1 asks Meta again."""
    import time as _t
    if not fresh and _channels["data"] is not None and _t.time() - _channels["at"] < 600:
        return _channels["data"]
    if not meta_api.page_configured():
        return {"ok": False, "reason": "META_PAGE_TOKEN and META_PAGE_ID / META_IG_USER_ID not set"}
    app = ensure_app(db)
    client = meta_api.page_client(app.meta_page_id, os.getenv("META_IG_USER_ID"))
    out: Dict[str, Any] = {"ok": True, "fetched_at": datetime.utcnow().isoformat() + "Z"}
    try:
        out["page"] = client.page_overview()
        out["instagram"] = client.instagram_overview()
    except Exception as e:
        return {"ok": False, "reason": str(e)[:300]}
    for key, fn in (("instagram_recent", client.instagram_recent), ("facebook_recent", client.facebook_recent)):
        try:
            out[key] = fn()
        except Exception as e:
            out[key] = []
            out[key + "_error"] = str(e)[:200]
    _channels["at"], _channels["data"] = _t.time(), out
    return out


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
                    "META_PAGE_TOKEN": meta_api.page_configured(), "ANTHROPIC_API_KEY": llm.available(),
                    "RESEND_API_KEY": bool(os.getenv("RESEND_API_KEY")),
                    "MK_DATABASE_URL": db_target()["kind"] if db_target()["separate_from_product"] else False,
                    "SUPABASE_STORAGE": storage.configured(),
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
