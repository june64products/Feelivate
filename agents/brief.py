"""The app brief in the shared memory: seeded from brief.md, approved by a person on the dashboard."""
import json
import re
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from sqlalchemy.orm import Session as DBSession

from .models import MkAppBrief
from .settings import APP_ID

_MD = Path(__file__).with_name("brief.md")


def _section(md: str, heading_prefix: str) -> str:
    m = re.search(rf"^## {re.escape(heading_prefix)}.*?$\n(.*?)(?=^## |\Z)", md, flags=re.S | re.M)
    return m.group(1).strip() if m else ""


def _bullets(text: str) -> List[str]:
    return [re.sub(r"^[-*]\s*", "", ln).strip() for ln in text.splitlines() if ln.strip().startswith(("-", "*"))]


def seed(db: DBSession) -> Optional[MkAppBrief]:
    if db.query(MkAppBrief).filter(MkAppBrief.app_id == APP_ID).first():
        return None
    if not _MD.exists():
        return None
    md = _MD.read_text(encoding="utf-8")
    allowed = _bullets(_section(md, "Allowed claims"))
    banned_lines = _bullets(_section(md, "Banned claims"))
    # banned WORDS for the text check: short tokens pulled from the banned section
    banned_words = ["mental health", "therapy", "therapist", "anxiety", "depression", "burnout", "heal", "cure",
                    "guaranteed", "guarantee", "proven", "lose kg", "pass the exam", "ai mentor", "coach",
                    "limited time", "only today", "countdown"]
    row = MkAppBrief(app_id=APP_ID, version=1,
                     audience=_section(md, "Who it is for"), features=_section(md, "What a new user actually sees"),
                     allowed_claims=json.dumps(allowed), banned_claims=json.dumps(banned_words),
                     notes="\n".join(banned_lines), body=md)
    db.add(row)
    db.commit()
    return row


def latest(db: DBSession) -> Optional[MkAppBrief]:
    return db.query(MkAppBrief).filter(MkAppBrief.app_id == APP_ID).order_by(MkAppBrief.version.desc()).first()


def approve(db: DBSession, by: str) -> MkAppBrief:
    b = latest(db)
    if not b:
        b = seed(db)
    b.approved_by, b.approved_at = by, datetime.utcnow()
    db.commit()
    return b


def new_version(db: DBSession, body: str, allowed: List[str], banned: List[str], by: str) -> MkAppBrief:
    prev = latest(db)
    row = MkAppBrief(app_id=APP_ID, version=(prev.version + 1) if prev else 1, body=body,
                     audience=_section(body, "Who it is for"), features=_section(body, "What a new user actually sees"),
                     allowed_claims=json.dumps(allowed), banned_claims=json.dumps(banned), notes=f"edited by {by}")
    db.add(row)
    db.commit()
    return row
