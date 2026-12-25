"""Limits and decision rules. Starting values from the developer plan; all of
them live in mk_settings so Aman can change them from the dashboard without a
deploy. Environment variables set the defaults on first boot only.
"""
import json
import os
from typing import Any, Dict

from sqlalchemy.orm import Session as DBSession

from .models import MkApp, MkSetting

APP_ID = "feelivate"

DEFAULTS: Dict[str, Any] = {
    # money
    "daily_cap": float(os.getenv("MK_DAILY_CAP", "1000")),
    "monthly_cap": float(os.getenv("MK_MONTHLY_CAP", "30000")),
    "target_cost": float(os.getenv("MK_TARGET_COST", "140")),
    "currency": os.getenv("MK_CURRENCY", "INR"),
    # decision rules
    "pause_multiple": 3.0,          # suggest a pause at spend ≥ 3 × target with zero sign-ups
    "winner_min_signups": 20,       # call a winner at 20 sign-ups and cost 20% below the others
    "winner_cost_margin": 0.20,
    "raise_step": 0.20,             # raise a budget 20% at most, once in 7 days
    "min_spend_for_verdict": 1.0,   # below this an ad is simply "too early"
    # tracking
    "tracking_ok_pct": 20,          # ≤20% difference → ok
    "tracking_warn_pct": 40,        # 20–40% → warning, above → broken
    "tracking_low_volume": 10,      # under 10 sign-ups a day, compare 3 days together
    # proposals
    "proposal_ttl_hours": 48,
    # people
    "approvers": os.getenv("MK_APPROVERS", "Aman,Shubham"),
    "report_emails": os.getenv("MK_REPORT_EMAILS", ""),
    # scout
    "competitors": os.getenv(
        "MK_COMPETITORS",
        "https://www.habitica.com,https://www.focusmate.com,https://www.coach.me,https://www.fabulous.co,https://www.stickk.com",
    ),
    # model: "auto-pro" = the newest Pro the key can use (owner's choice: the best model
    # for every agent); "auto" = the newest Flash (cheaper). A model name also works, and
    # falls back the same way when the key cannot use it. When Pro is over quota a run
    # finishes on Flash rather than without prose.
    # (only MK_LLM_MODEL pins it — the product's own GEMINI_MODEL is not inherited)
    "llm_model": os.getenv("MK_LLM_MODEL", "auto-pro"),
    "llm_model_pro": os.getenv("MK_LLM_MODEL_PRO", "auto-pro"),
    # posting department
    "post_platforms": os.getenv("MK_POST_PLATFORMS", "instagram,facebook"),
    "auto_publish": False,          # off: every post waits for a yes on the dashboard
    "post_hashtags": os.getenv("MK_POST_HASHTAGS", "#feelivate #accountability #goals #habits #consistency"),
    "post_time": os.getenv("MK_POST_TIME", "19:00"),   # default slot (account time) when auto-scheduling a batch
    "post_every_hours": 24,                            # one video per day by default
}

# Keys that may be edited from the dashboard, with their type.
EDITABLE = {
    "daily_cap": float, "monthly_cap": float, "target_cost": float,
    "pause_multiple": float, "winner_min_signups": int, "winner_cost_margin": float,
    "raise_step": float, "tracking_ok_pct": int, "tracking_warn_pct": int,
    "tracking_low_volume": int, "proposal_ttl_hours": int,
    "approvers": str, "report_emails": str, "competitors": str,
    "llm_model": str, "llm_model_pro": str,
    "post_platforms": str, "auto_publish": lambda v: str(v).lower() in ("1", "true", "yes", "on"), "post_hashtags": str,
    "post_time": str, "post_every_hours": int,
}


def ensure_app(db: DBSession) -> MkApp:
    """The Feelivate row, created on first use from the environment."""
    app = db.query(MkApp).filter(MkApp.id == APP_ID).first()
    if app:
        return app
    app = MkApp(
        id=APP_ID,
        name="Feelivate",
        url=os.getenv("MK_APP_URL", "https://feelivate.com"),
        country=os.getenv("MK_COUNTRY", "IN"),
        currency=DEFAULTS["currency"],
        time_zone=os.getenv("MK_AD_ACCOUNT_TZ", "Asia/Kolkata"),
        target_cost=DEFAULTS["target_cost"],
        daily_cap=DEFAULTS["daily_cap"],
        monthly_cap=DEFAULTS["monthly_cap"],
        meta_ad_account_id=os.getenv("META_AD_ACCOUNT_ID") or None,
        meta_pixel_id=os.getenv("META_PIXEL_ID") or None,
        meta_page_id=os.getenv("META_PAGE_ID") or None,
    )
    db.add(app)
    db.commit()
    return app


def get_all(db: DBSession) -> Dict[str, Any]:
    """Defaults overlaid with whatever was saved in mk_settings."""
    out = dict(DEFAULTS)
    for row in db.query(MkSetting).all():
        try:
            out[row.key] = json.loads(row.value)
        except Exception:
            out[row.key] = row.value
    # the money limits are authoritative on the app row (the runner reads them there too)
    app = ensure_app(db)
    out["daily_cap"] = app.daily_cap
    out["monthly_cap"] = app.monthly_cap
    out["target_cost"] = app.target_cost
    out["currency"] = app.currency
    return out


def get(db: DBSession, key: str) -> Any:
    return get_all(db).get(key)


def set_value(db: DBSession, key: str, value: Any, by: str) -> Any:
    if key not in EDITABLE:
        raise ValueError(f"{key} is not a setting that can be changed")
    typed = EDITABLE[key](value)
    if key in ("daily_cap", "monthly_cap", "target_cost"):
        app = ensure_app(db)
        setattr(app, key, typed)
    row = db.query(MkSetting).filter(MkSetting.key == key).first()
    if not row:
        row = MkSetting(key=key, value=json.dumps(typed))
        db.add(row)
    else:
        row.value = json.dumps(typed)
    row.updated_by = by
    from datetime import datetime
    row.updated_at = datetime.utcnow()
    db.commit()
    return typed


def approvers(db: DBSession):
    return [a.strip() for a in str(get(db, "approvers") or "").split(",") if a.strip()]


def report_emails(db: DBSession):
    return [a.strip() for a in str(get(db, "report_emails") or "").split(",") if a.strip()]
