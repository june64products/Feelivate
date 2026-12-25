"""The marketing agents' shared memory: every table is prefixed mk_.

Private data stays in Feelivate's own tables. mk_signups holds an ad id and a
timestamp per sign-up — no name, email or goal text — so the agents can count
without ever reading a person.
"""
from datetime import datetime

from sqlalchemy import Column, DateTime, Float, Integer, LargeBinary, String, Text, Boolean, UniqueConstraint, Index

from .db import Base


def _now():
    return datetime.utcnow()


class MkApp(Base):
    """One product the agents market. Feelivate today; the app_id keeps the door open."""
    __tablename__ = "mk_apps"
    id = Column(String, primary_key=True)              # "feelivate"
    name = Column(String, nullable=False)
    url = Column(String, nullable=False)
    country = Column(String, default="IN")             # the first market
    currency = Column(String, default="INR")
    time_zone = Column(String, default="Asia/Kolkata")  # the AD ACCOUNT's zone decides "yesterday"
    target_cost = Column(Float, default=140.0)         # per sign-up, in `currency`
    daily_cap = Column(Float, default=1000.0)
    monthly_cap = Column(Float, default=30000.0)
    kill_switch = Column(Boolean, default=False)       # STOP ALL ADS: only pauses are allowed while on
    meta_ad_account_id = Column(String, nullable=True)  # "act_123…"
    meta_pixel_id = Column(String, nullable=True)
    meta_page_id = Column(String, nullable=True)
    handover_done = Column(Boolean, default=False)     # the outside agency has stopped editing ads
    created_at = Column(DateTime, default=_now)


class MkAppBrief(Base):
    """What the agents may say about the product. Written once, approved by a person."""
    __tablename__ = "mk_app_briefs"
    id = Column(Integer, primary_key=True)
    app_id = Column(String, index=True, nullable=False)
    version = Column(Integer, default=1)
    audience = Column(Text)            # who it is for
    features = Column(Text)            # what it does, as seen by a new user
    allowed_claims = Column(Text)      # JSON list — only these may appear in ad text
    banned_claims = Column(Text)       # JSON list
    notes = Column(Text)               # what worked / what was confusing, from the walk-through
    body = Column(Text)                # the full brief in markdown
    approved_by = Column(String, nullable=True)
    approved_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=_now)


class MkSignup(Base):
    """One row per sign-up: the ad it came from and when. Never who."""
    __tablename__ = "mk_signups"
    id = Column(Integer, primary_key=True)
    app_id = Column(String, index=True, nullable=False, default="feelivate")
    user_id = Column(String, index=True, nullable=False)   # Feelivate user id, to update first_plan_at
    ad_id = Column(String, nullable=True, index=True)      # from utm_content={{ad.id}}
    utm_source = Column(String, nullable=True)
    utm_medium = Column(String, nullable=True)
    utm_campaign = Column(String, nullable=True)
    utm_content = Column(String, nullable=True)
    landing_path = Column(String, nullable=True)
    country = Column(String, nullable=True)
    method = Column(String, nullable=True)                 # email | google | guest-claim
    created_at = Column(DateTime, default=_now, index=True)
    first_plan_at = Column(DateTime, nullable=True)        # the week they locked, if ever
    __table_args__ = (UniqueConstraint("user_id", name="uq_mk_signups_user"),)


class MkCreative(Base):
    __tablename__ = "mk_creatives"
    id = Column(Integer, primary_key=True)
    app_id = Column(String, index=True, nullable=False)
    name = Column(String, nullable=False)
    file_url = Column(String, nullable=True)       # where the rendered file lives (cloud folder / URL)
    sha256 = Column(String, nullable=True)
    type = Column(String, default="video")         # video | image
    length_sec = Column(Float, nullable=True)
    hook = Column(Text, nullable=True)             # the first three seconds, in words
    angle = Column(String, nullable=True)          # e.g. "locked plan", "daily email", "streak"
    audience = Column(String, nullable=True)       # students | pro | fitness | skills | founders | habits | exam
    rights_ok = Column(Boolean, default=False)     # we may use it in ads
    meta_media_id = Column(String, nullable=True)
    status = Column(String, default="brief")       # brief | rendering | ready | in_use | retired
    brief_json = Column(Text, nullable=True)       # the config the video pipeline renders from
    created_by = Column(String, default="planner")
    created_at = Column(DateTime, default=_now)


class MkExperiment(Base):
    """One test changes one thing. The verdict and the lesson are what we keep."""
    __tablename__ = "mk_experiments"
    id = Column(Integer, primary_key=True)
    app_id = Column(String, index=True, nullable=False)
    idea = Column(Text, nullable=False)
    thing_changed = Column(String, nullable=False)   # creative | audience | landing | budget | hook
    hypothesis = Column(Text, nullable=True)
    start_date = Column(String, nullable=True)       # YYYY-MM-DD
    end_date = Column(String, nullable=True)
    status = Column(String, default="proposed")      # proposed | running | done | cancelled
    verdict = Column(String, nullable=True)          # winner | loser | inconclusive
    lesson = Column(Text, nullable=True)
    created_at = Column(DateTime, default=_now)


class MkAd(Base):
    __tablename__ = "mk_ads"
    id = Column(Integer, primary_key=True)
    app_id = Column(String, index=True, nullable=False, default="feelivate")
    experiment_id = Column(Integer, nullable=True, index=True)
    creative_id = Column(Integer, nullable=True)
    name = Column(String, nullable=True)
    ad_text = Column(Text, nullable=True)
    meta_campaign_id = Column(String, nullable=True)
    meta_adset_id = Column(String, nullable=True)
    meta_ad_id = Column(String, nullable=True, unique=True, index=True)
    status = Column(String, nullable=True)           # Meta's effective status, as last seen
    daily_budget = Column(Float, nullable=True)      # the ad set's, as last seen
    first_seen = Column(DateTime, default=_now)
    last_seen = Column(DateTime, default=_now)
    verdict = Column(String, nullable=True)          # working | not_working | too_early (analyst, latest)
    verdict_reason = Column(Text, nullable=True)
    verdict_at = Column(DateTime, nullable=True)


class MkAdDaily(Base):
    """Seven days are pulled every run and REPLACED: Meta restates old numbers."""
    __tablename__ = "mk_ad_daily"
    id = Column(Integer, primary_key=True)
    app_id = Column(String, index=True, nullable=False, default="feelivate")
    meta_ad_id = Column(String, nullable=False, index=True)
    date = Column(String, nullable=False)            # YYYY-MM-DD in the ad account's zone
    spend = Column(Float, default=0.0)
    impressions = Column(Integer, default=0)
    reach = Column(Integer, default=0)
    clicks = Column(Integer, default=0)
    link_clicks = Column(Integer, default=0)
    meta_signups = Column(Integer, default=0)        # CompleteRegistration as Meta counts it
    pulled_at = Column(DateTime, default=_now)
    __table_args__ = (UniqueConstraint("meta_ad_id", "date", name="uq_mk_ad_daily"),)


class MkProposal(Base):
    """Life of one change request: proposed → approved → checking → running → done
    (or rejected / expired / blocked / failed). Never retried by itself."""
    __tablename__ = "mk_proposals"
    id = Column(Integer, primary_key=True)
    app_id = Column(String, index=True, nullable=False, default="feelivate")
    type = Column(String, nullable=False)            # pause_ad | resume_ad | start_test | change_budget
    target_meta_ad_id = Column(String, nullable=True)
    target_meta_adset_id = Column(String, nullable=True)
    payload = Column(Text, nullable=False)           # JSON: before / after / evidence
    reason = Column(Text, nullable=False)
    status = Column(String, default="proposed", index=True)
    unique_key = Column(String, unique=True, nullable=False)   # idempotency: one change per key
    expires_at = Column(DateTime, nullable=False)
    proposed_by = Column(String, default="manager")
    decided_by = Column(String, nullable=True)
    decided_at = Column(DateTime, nullable=True)
    executed_at = Column(DateTime, nullable=True)
    meta_reply = Column(Text, nullable=True)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime, default=_now)


class MkTrendIdea(Base):
    __tablename__ = "mk_trend_ideas"
    id = Column(Integer, primary_key=True)
    app_id = Column(String, index=True, nullable=False, default="feelivate")
    source_url = Column(String, nullable=False)       # always with a source
    source_title = Column(String, nullable=True)
    seen_at = Column(DateTime, default=_now)
    pattern = Column(Text, nullable=False)            # what they do
    how_we_use_it = Column(Text, nullable=True)       # what we would test
    status = Column(String, default="new")            # new | picked | dismissed


class MkTrackingCheck(Base):
    __tablename__ = "mk_tracking_checks"
    id = Column(Integer, primary_key=True)
    app_id = Column(String, index=True, nullable=False, default="feelivate")
    date = Column(String, nullable=False)             # the day checked (account zone)
    window_days = Column(Integer, default=1)          # 1, or 3 when sign-ups are few
    meta_count = Column(Integer, default=0)
    app_count = Column(Integer, default=0)
    result = Column(String, nullable=False)           # ok | warning | broken | no_data | no_token
    note = Column(Text, nullable=True)
    created_at = Column(DateTime, default=_now)
    __table_args__ = (UniqueConstraint("app_id", "date", name="uq_mk_tracking_day"),)


class MkReport(Base):
    __tablename__ = "mk_reports"
    id = Column(Integer, primary_key=True)
    app_id = Column(String, index=True, nullable=False, default="feelivate")
    date = Column(String, nullable=False)
    kind = Column(String, default="daily")            # daily | weekly
    numbers = Column(Text, nullable=False)            # JSON, computed by code
    text = Column(Text, nullable=False)               # the one page, in simple English
    sent_to = Column(Text, nullable=True)
    sent_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=_now)
    __table_args__ = (UniqueConstraint("app_id", "date", "kind", name="uq_mk_report_day"),)


class MkAgentRun(Base):
    """One row per agent execution — the dashboard's "who is doing what" view."""
    __tablename__ = "mk_agent_runs"
    id = Column(Integer, primary_key=True)
    app_id = Column(String, index=True, nullable=False, default="feelivate")
    agent = Column(String, nullable=False, index=True)   # collector | checker | analyst | manager | scout | planner | runner
    trigger = Column(String, default="schedule")         # schedule | manual | proposal
    started_at = Column(DateTime, default=_now, index=True)
    ended_at = Column(DateTime, nullable=True)
    status = Column(String, default="running")           # running | ok | failed | skipped
    summary = Column(Text, nullable=True)
    model = Column(String, nullable=True)
    tokens_in = Column(Integer, default=0)
    tokens_out = Column(Integer, default=0)
    cost = Column(Float, default=0.0)
    error = Column(Text, nullable=True)


class MkAgentEvent(Base):
    """Step-by-step log lines inside a run, shown live on the Agents screen."""
    __tablename__ = "mk_agent_events"
    id = Column(Integer, primary_key=True)
    run_id = Column(Integer, index=True, nullable=False)
    agent = Column(String, nullable=False)
    ts = Column(DateTime, default=_now, index=True)
    level = Column(String, default="info")               # info | warn | error | decision
    message = Column(Text, nullable=False)
    data = Column(Text, nullable=True)                   # JSON, small


class MkPost(Base):
    """Posting department: one organic post per video per platform.

    drafted → rendered (video ready, waiting for a yes) → approved → publishing →
    published | failed | rejected. The person sees the video on the dashboard
    before saying yes; nothing is posted without that yes (or the auto_publish
    setting, which only an approver can switch on).
    """
    __tablename__ = "mk_posts"
    id = Column(Integer, primary_key=True)
    app_id = Column(String, index=True, nullable=False, default="feelivate")
    creative_id = Column(Integer, index=True, nullable=False)
    date = Column(String, nullable=False, index=True)        # the day it was made for (account zone)
    platform = Column(String, nullable=False)                # instagram | facebook
    format = Column(String, default="auto")                  # auto | reel | video | image | carousel | story
    caption = Column(Text, nullable=False)
    hashtags = Column(Text, nullable=True)
    status = Column(String, default="drafted", index=True)
    approved_by = Column(String, nullable=True)
    approved_at = Column(DateTime, nullable=True)
    scheduled_at = Column(DateTime, nullable=True, index=True)  # UTC; the publisher posts it at this time
    meta_container_id = Column(String, nullable=True)        # Instagram: the media container while it processes
    meta_post_id = Column(String, nullable=True)
    permalink = Column(String, nullable=True)
    published_at = Column(DateTime, nullable=True)
    error = Column(Text, nullable=True)
    meta_reply = Column(Text, nullable=True)
    created_at = Column(DateTime, default=_now)
    __table_args__ = (UniqueConstraint("creative_id", "platform", name="uq_mk_post_creative_platform"),)


class MkMedia(Base):
    """A video the owner dropped on the dashboard, kept in the database so no extra storage
    account is needed. Served publicly at /api/media/<id>.mp4 (an unguessable id) because
    Meta fetches the file from a URL when it posts."""
    __tablename__ = "mk_media"
    id = Column(String, primary_key=True)                    # uuid4 hex
    app_id = Column(String, index=True, nullable=False, default="feelivate")
    filename = Column(String, nullable=False)
    mime = Column(String, default="video/mp4")
    size = Column(Integer, default=0)
    sha256 = Column(String, nullable=True)
    data = Column(LargeBinary, nullable=False)              # empty when the file lives in storage
    url = Column(String, nullable=True)                     # public URL in Supabase Storage, when used
    created_by = Column(String, nullable=True)
    created_at = Column(DateTime, default=_now)


class MkSetting(Base):
    """Rules and limits that may change without new code."""
    __tablename__ = "mk_settings"
    key = Column(String, primary_key=True)
    value = Column(Text, nullable=False)
    updated_by = Column(String, nullable=True)
    updated_at = Column(DateTime, default=_now)


Index("ix_mk_ad_daily_app_date", MkAdDaily.app_id, MkAdDaily.date)
