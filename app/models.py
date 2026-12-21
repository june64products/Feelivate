from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Text, ForeignKey, BigInteger, Boolean
from sqlalchemy.orm import relationship
from .database import Base

class User(Base):
    __tablename__ = "users"

    id = Column(String, primary_key=True, index=True) # UUID
    email = Column(String, unique=True, index=True)
    password = Column(String) # Storing Argon2 hash here now
    name = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    sessions = relationship("Session", back_populates="user")
    feedbacks = relationship("Feedback", back_populates="user")
    emotional_states = relationship("EmotionalState", back_populates="user")
    
    # Google Calendar integration
    google_refresh_token = Column(String, nullable=True)
    calendar_sync_enabled = Column(Integer, default=0) # 0: disabled, 1: enabled

    # Email Notifications integration
    notification_email = Column(String, nullable=True)
    email_notifications_enabled = Column(Integer, default=0) # 0: disabled, 1: enabled
    email_otp_code = Column(String, nullable=True)
    email_otp_expiry = Column(DateTime, nullable=True)
    preferred_notification_time = Column(String, default="08:00")        # HH:MM in user's local timezone
    preferred_notification_timezone = Column(String, default="UTC")  # IANA timezone string (set from the user's browser on subscribe)
    push_prefs = Column(Text, nullable=True)  # JSON {"enabled", "morning", "evening", "review", "recovery", "countdown"}; absent = all on
    last_daily_push_date = Column(String, nullable=True)     # the phone's own marks: email and push are separate systems
    last_journal_push_date = Column(String, nullable=True)
    last_review_push_key = Column(String, nullable=True)
    last_daily_email_date = Column(String, nullable=True)  # ISO date of last sent email
    # Evening nudges. Each stores the user's LOCAL date so a reminder goes out
    # at most once per their day, whatever the server's date happens to be.
    last_journal_reminder_date = Column(String, nullable=True)  # 20:00 local — journal not logged
    last_streak_reminder_date  = Column(String, nullable=True)  # 21:00 local — streak about to break

    # Automatic streak insurance — EARNED model (see streaks.py):
    # every user starts with 1 shield banked (endowed progress), earns another
    # at each 7-day run of their current streak, capped at 2 in the bank.
    # Shields apply silently when a miss would break the chain.
    shield_stock = Column(Integer, default=1)          # protected days banked (cap 2)
    shield_run_milestone = Column(Integer, default=0)  # streak//7 last rewarded in the current run
    # Recovery flow: local date the last "don't miss twice" email went out,
    # so a missed day triggers at most one recovery email.
    last_recovery_email_date = Column(String, nullable=True)
    # "Your review is in": `<session_id>:<week_start>` of the last weekly
    # review that was emailed, so each finished week is announced once.
    last_review_email_key = Column(String, nullable=True)
    # Which email lines went out recently (JSON, newest first), so no line
    # repeats within two weeks and no hook is used two mornings running.
    email_copy_recent = Column(Text, nullable=True)

    # Try-before-signup. A visitor who types a goal on the landing page gets a
    # temporary account so the real mentor builds a real plan; creating an
    # account claims it (the sessions move across and this row is deleted).
    # Guests never receive email, and unclaimed ones are swept after a week.
    is_guest = Column(Integer, default=0)       # 1 = landing-page guest
    guest_ip = Column(String, nullable=True)    # for the per-device daily quota

class UserConsent(Base):
    """
    Append-only consent ledger.

    GDPR Art 7(1) puts the burden of proof on us: we must be able to demonstrate
    that a user consented, to what, and when. So every grant and every withdrawal
    is a new row — nothing is ever updated in place. The most recent row for a
    (user_id, consent_type) pair is the current state.

    `policy_version` matters because consent is only valid for what was actually
    shown. When the policy materially changes the version bumps and consent is
    re-collected rather than assumed to carry over.
    """
    __tablename__ = "user_consents"

    id             = Column(Integer, primary_key=True, index=True)
    user_id        = Column(String, ForeignKey("users.id"), nullable=False, index=True)
    consent_type   = Column(String, nullable=False, index=True)  # see privacy.REQUIRED_CONSENTS
    granted        = Column(Integer, nullable=False, default=1)  # 1 = given, 0 = withdrawn
    policy_version = Column(String, nullable=False)
    ip_address     = Column(String, nullable=True)   # evidence of when/where consent was given
    user_agent     = Column(String, nullable=True)
    created_at     = Column(DateTime, default=datetime.utcnow, index=True)

    user = relationship("User")


class Session(Base):
    __tablename__ = "sessions"

    id = Column(String, primary_key=True, index=True) # UUID
    user_id = Column(String, ForeignKey("users.id"))
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # AI-generated short title for the sidebar (set once, after the first exchange)
    title = Column(String, nullable=True)

    # Store the core inputs for this session
    focus = Column(Text, nullable=True)
    history = Column(Text, nullable=True)
    vision = Column(Text, nullable=True)
    
    # Store the AI result as JSON string (roadmap content)
    result_json = Column(Text, nullable=True) 
    
    # Weekly adaptive flow
    current_week = Column(Integer, default=0)          # 0 = no plan yet, 1+ = active week number
    phase = Column(String, default="chat")             # chat | planning | active | review | completed
    week_plan_json = Column(Text, nullable=True)       # current approved week plan
    week_review_json = Column(Text, nullable=True)     # user's end-of-week feedback per week

    # Plan lifecycle
    plan_start_date = Column(String, nullable=True)    # ISO date when first plan was approved
    plan_starts_on = Column(String, nullable=True)     # ISO date the CURRENT locked week begins (may be in the future)
    countdown_json = Column(Text, nullable=True)       # build-up email notes for the days before plan_starts_on
    plan_nudge_sent_at = Column(DateTime, nullable=True)  # the one "your week is waiting" note, sent once per unlocked plan
    is_completed = Column(Integer, default=0)          # 0 = active, 1 = user stopped the session
    session_report_json = Column(Text, nullable=True)  # final aggregated session report

    # The user's own "why" — their commitment in their own words, captured once
    # during goal discovery. Quoted back (sparingly) at slips and weak moments.
    commitment_why = Column(Text, nullable=True)
    
    user = relationship("User", back_populates="sessions")
    messages = relationship("ChatMessage", back_populates="session", cascade="all, delete-orphan")
    tasks = relationship("RoadmapTask", back_populates="session", cascade="all, delete-orphan")

class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String, ForeignKey("sessions.id"))
    role = Column(String)  # 'user' or 'assistant'
    content = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

    session = relationship("Session", back_populates="messages")

class RoadmapTask(Base):
    __tablename__ = "roadmap_tasks"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String, ForeignKey("sessions.id"))
    month = Column(Integer)
    week = Column(Integer)
    title = Column(String)
    description = Column(Text, nullable=True)
    is_completed = Column(Integer, default=0) # 0: pending, 1: done
    created_at = Column(DateTime, default=datetime.utcnow)

    session = relationship("Session", back_populates="tasks")

class EmotionalState(Base):
    __tablename__ = "emotional_states"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String, ForeignKey("users.id"))
    session_id = Column(String, ForeignKey("sessions.id"), nullable=True)
    sentiment_score = Column(Integer)  # Scale 1-100 or -1 to 1
    dominant_emotion = Column(String, nullable=True)
    timestamp = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="emotional_states")

class Feedback(Base):
    __tablename__ = "feedbacks"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String, ForeignKey("users.id"))
    session_id = Column(String, ForeignKey("sessions.id"), nullable=True)
    rating = Column(Integer)
    comments = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="feedbacks")


class UserFeedback(Base):
    """A product-feedback form submission (the popup and the side tab).

    Distinct from `Feedback`, which rates a session. One row per submission;
    `sequence_no` counts submissions per user so a first impression can be told
    apart from a second thought, and `trigger` records which moment asked.
    Anonymous site visitors may submit too, so `user_id` is nullable.
    """
    __tablename__ = "user_feedback"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=True, index=True)
    sequence_no = Column(Integer, nullable=True)        # 1 = this user's first feedback
    # Which form was answered. Each moment asks its own few questions:
    #   full        the side-tab / weekly form (upset-if-gone, liked most, confusing, quit, broke)
    #   plan_fit    right after a plan is built: too hard / about right / too easy
    #   task_day    after the evening voice note: how was today's task
    #   tweaks      after the second tweak of a draft: why isn't it landing
    #   task_email  👍/👎 from the morning email
    kind = Column(String, nullable=False, default="full", index=True)
    rating = Column(Integer, nullable=True)             # legacy 1–5 stars (older rows); null for the new forms
    # The form's answers as JSON. Keys per kind, e.g. full: {upset, upset_reason,
    # liked_most, confusing[], confusing_notes{}, quit_reason, broke}; plan_fit:
    # {fit}; task_day: {quality, clarity, time}; tweaks: {reason, tweak_count};
    # task_email: {clear}.
    answers = Column(Text, nullable=True)
    liked = Column(Text, nullable=True)                 # legacy JSON list of chips
    confusing = Column(Text, nullable=True)             # legacy JSON list of chips
    comment = Column(Text, nullable=True)
    contact_ok = Column(Boolean, default=False)
    email = Column(String, nullable=True)               # anonymous visitors who want a reply
    trigger = Column(String, nullable=False)            # the moment that asked (see FEEDBACK_TRIGGERS)
    page = Column(String, nullable=True)                # route the form was opened from
    device = Column(String, nullable=True)              # trimmed user agent
    account_age_days = Column(Integer, nullable=True)   # days since sign-up at submission
    # Captured at submission so a note like "the plan felt off" has a where:
    session_id = Column(String, nullable=True)          # the goal they were on
    goal = Column(String, nullable=True)                # its focus, trimmed
    week_number = Column(Integer, nullable=True)        # current locked week
    plan_day = Column(String, nullable=True)            # today's plan day label, e.g. "Oct 06 (Mon)"
    current_streak = Column(Integer, nullable=True)
    days_active = Column(Integer, nullable=True)        # distinct days with a check-in or journal
    created_at = Column(DateTime, default=datetime.utcnow)


class TaskHowTo(Base):
    """A step-by-step guide for one plan day, generated once and kept.

    Keyed by the session and a hash of the day's action text, so an edited
    plan gets a fresh guide while an unchanged day never pays for a second
    model call. Not personal data in itself; erased with the session.
    """
    __tablename__ = "task_howtos"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String, ForeignKey("sessions.id"), nullable=False, index=True)
    action_hash = Column(String, nullable=False, index=True)
    day_label = Column(String, nullable=True)
    content_json = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class BlogPost(Base):
    """An article written from the unlisted blog admin page.

    Markdown is the source of truth (`body_md`); the HTML is rendered once on
    save so the public page is a plain read. `slug` is the public URL segment
    and never changes on its own once set.
    """
    __tablename__ = "blog_posts"

    id = Column(Integer, primary_key=True, index=True)
    slug = Column(String, unique=True, index=True, nullable=False)
    title = Column(String, nullable=False)
    seo_title = Column(String, nullable=True)           # optional <title> override
    category = Column(String, nullable=False, default="Goal Setting")
    excerpt = Column(Text, nullable=True)               # meta description + card text
    cover_image_url = Column(String, nullable=True)
    cover_alt = Column(String, nullable=True)
    tags = Column(Text, nullable=True)                  # JSON list
    author = Column(String, nullable=False, default="Feelivate Team")
    body_md = Column(Text, nullable=False, default="")
    body_html = Column(Text, nullable=False, default="")
    reading_minutes = Column(Integer, nullable=False, default=1)
    status = Column(String, nullable=False, default="draft", index=True)  # draft | published
    published_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


# ============================================================
# NEW TABLES — USP Features
# ============================================================

class DailyCheckin(Base):
    """
    One row per user per day. Tracks whether they completed their plan task today.
    Unique constraint on (user_id, date) prevents double-logging.
    """
    __tablename__ = "daily_checkins"

    id         = Column(Integer, primary_key=True, index=True)
    user_id    = Column(String, ForeignKey("users.id"), nullable=False, index=True)
    session_id = Column(String, ForeignKey("sessions.id"), nullable=True)
    date       = Column(String, nullable=False)   # ISO date string: "2026-05-29"
    status     = Column(String, default="pending") # pending | done | skipped
    note       = Column(Text, nullable=True)       # optional user note on checkin
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User")


class UserStreak(Base):
    """
    One row per user. Denormalized for fast reads. Updated on every checkin.
    """
    __tablename__ = "user_streaks"

    user_id        = Column(String, ForeignKey("users.id"), primary_key=True)
    current_streak = Column(Integer, default=0)
    longest_streak = Column(Integer, default=0)
    last_checkin   = Column(String, nullable=True)  # ISO date of last 'done' checkin
    total_done     = Column(Integer, default=0)      # lifetime done count
    updated_at     = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User")


class VoiceJournal(Base):
    """
    One row per voice journal entry. Stores transcript + AI-detected emotion.
    Session-scoped: each entry belongs to the session that was active when recorded.
    """
    __tablename__ = "voice_journals"

    id            = Column(Integer, primary_key=True, index=True)
    user_id       = Column(String, ForeignKey("users.id"), nullable=False, index=True)
    session_id    = Column(String, ForeignKey("sessions.id"), nullable=True, index=True)  # NEW
    date          = Column(String, nullable=False)    # ISO date: "2026-05-29"
    transcript    = Column(Text, nullable=False)       # Groq Whisper output
    emotion_label = Column(String, nullable=True)      # e.g. "motivated", "stressed"
    emotion_score = Column(Integer, nullable=True)     # 1–10
    one_liner     = Column(Text, nullable=True)        # AI 1-sentence summary
    created_at    = Column(DateTime, default=datetime.utcnow)

    user = relationship("User")


class WeeklyReport(Base):
    """
    One generated report per session per week.
    Keyed by (user_id, session_id, week_number) for session-scoped journey.
    """
    __tablename__ = "weekly_reports"

    id           = Column(Integer, primary_key=True, index=True)
    user_id      = Column(String, ForeignKey("users.id"), nullable=False, index=True)
    session_id   = Column(String, ForeignKey("sessions.id"), nullable=True, index=True)  # NEW
    week_number  = Column(Integer, nullable=True, default=1)                              # NEW
    week_start   = Column(String, nullable=False)  # plan_start (Week1) or Monday (Week2+)
    week_end     = Column(String, nullable=False)  # Sunday of that week
    report_json  = Column(Text, nullable=False)    # Full report as JSON string
    created_at   = Column(DateTime, default=datetime.utcnow)

    user = relationship("User")


class DeviceToken(Base):
    """
    One row per phone that asked to be notified. Keyed by the FCM token rather
    than the user, because a shared phone moves between accounts and only the
    account that signed in last should hear from us on it.
    """
    __tablename__ = "device_tokens"

    id           = Column(Integer, primary_key=True, index=True)
    user_id      = Column(String, ForeignKey("users.id"), nullable=False, index=True)
    token        = Column(String, nullable=False, unique=True, index=True)
    platform     = Column(String, default="android")   # android | ios
    created_at   = Column(DateTime, default=datetime.utcnow)
    last_seen_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User")


class KvSetting(Base):
    """
    Small runtime settings the server learns while running — the relayed FCM
    token, for one — kept in the database so a restart doesn't lose them.
    """
    __tablename__ = "kv_settings"

    key        = Column(String, primary_key=True)
    value      = Column(Text, nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
