"""
The emails that leave the product.

The morning note replies to last night's voice journal in the person's own
words, then gives today's task — no stock tips, no stock encouragement.
One evening note (20:30) when the day's journal is missing, carrying the
streak warning when there is one. And "your review is in" the evening a
week's review becomes readable, announced once per week.
"""

import json
import os
from datetime import date, datetime, timedelta

import pytest
import pytz


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    workdir = tmp_path_factory.mktemp("feelivate-emails-db")
    os.environ["APP_ENV"] = "development"
    os.environ["JWT_SECRET_KEY"] = "test-only-secret-not-used-anywhere-real"
    os.environ["DATABASE_URL"] = ""
    os.environ.pop("QDRANT_URL", None)
    os.environ.pop("QDRANT_API_KEY", None)

    cwd = os.getcwd()
    os.chdir(workdir)
    try:
        from fastapi.testclient import TestClient

        from app.database import init_db
        from app.main import app
        from app.ratelimit import LIMITERS, SlidingWindowLimiter

        for bucket in ("signup", "login", "chat"):
            LIMITERS[bucket] = SlidingWindowLimiter(1000, 3600)

        init_db()
        yield TestClient(app)
    finally:
        os.chdir(cwd)


@pytest.fixture(autouse=True)
def quiet_side_channels(client, monkeypatch):
    import app.llm as llm
    import app.main as main
    from app import guardrail

    monkeypatch.setattr(llm, "create_embedding", lambda *_a, **_k: None)
    monkeypatch.setattr(main, "_generate_and_save_title", lambda *_a, **_k: None)
    monkeypatch.setattr(guardrail, "screen", lambda *_a, **_k: guardrail.ALLOWED)


def register(client, email):
    body = client.get("/legal/consents").json()
    consents = {i["key"]: True for i in body["catalogue"] if i["required"]}
    resp = client.post("/signup", json={"email": email, "password": "correct-horse-battery", "name": "Priya Dev", "consents": consents})
    assert resp.status_code == 200, resp.text
    b = resp.json()
    return {"Authorization": f"Bearer {b['access_token']}"}, b["user_id"]


def monday_of(d: date) -> date:
    return d - timedelta(days=d.weekday())


TRANSCRIPT = ("Okay so the five-finger exercise was clumsy, my ring finger kept collapsing, "
              "but I did the full ten minutes and by the end it was smoother. "
              "Tomorrow I want to try it with the metronome at sixty.")


# ─── the morning note ────────────────────────────────────────────────────────

def test_morning_note_quotes_their_words_and_drops_the_filler():
    from app.email_service import build_daily_email

    yesterday = {"date": "2026-10-20", "weekday_label": "Tuesday", "transcript": TRANSCRIPT,
                 "emotion_label": "focused", "emotion_score": 6, "one_liner": "Clumsy but complete.", "checkin": "done"}
    mentor = {"their_line": "Tomorrow I want to try it with the metronome at sixty.",
              "read": "Your ring finger collapsing is a hand-position thing, not a talent thing: keep the wrist level and it stops. Sixty on the metronome is the right call. Today's four bars are the same exercise with a tune on top.",
              "hook": "About your ring finger, Priya"}
    subject, preheader, rows = build_daily_email(
        user_name="Priya Dev", day_label="Wednesday", task_title="Learn the first four bars of Twinkle, right hand only.",
        task_description="Slow is fine.", week_number=1, today_str="Wednesday, 21 October", week_theme="First Keys",
        day_index=3, day_count=7, week_dots=[("M", "done"), ("T", "done"), ("W", "today"), ("T", "upcoming"), ("F", "upcoming"), ("S", "upcoming"), ("S", "upcoming")],
        streak=2, yesterday=yesterday, mentor=mentor, checkin_url="https://api.example/checkin?token=x",
        rating_urls=("https://api.example/up", "https://api.example/down"), reply_to="info@example.com",
    )
    # The notification line is the mentor's hook from their note; the preview
    # under it is the mentor's first sentence — both about them, neither a calendar line.
    assert subject == "About your ring finger, Priya"
    assert not subject.startswith("Week 1")
    assert preheader == "Your ring finger collapsing is a hand-position thing, not a talent thing: keep the wrist level and it stops."

    # Without a hook, the subject is their own sentence (cut at a word for phone inboxes).
    subject2, pre2, _ = build_daily_email(
        user_name="Priya Dev", day_label="Wednesday", task_title="Learn the first four bars of Twinkle, right hand only.",
        task_description="", week_number=1, day_index=3, day_count=7, streak=2, yesterday=yesterday,
        mentor={"their_line": mentor["their_line"], "read": mentor["read"], "hook": None},
    )
    assert subject2 == "“Tomorrow I want to try it with the metronome at…” — day 3 is up"
    # In their words, with the stored read of the night.
    assert "Last night, in your words" in rows
    assert "Tomorrow I want to try it with the metronome at sixty." in rows
    assert "Tuesday &middot; focused &middot; 6/10" in rows
    assert "What your mentor read" in rows and "keep the wrist level" in rows
    # Today's task, the week strip, and the door into the app.
    assert "Learn the first four bars of Twinkle" in rows
    assert "Day 3 of 7" in rows and "Your week so far" in rows
    assert "Open today" in rows and "/app" in rows
    assert "Mark today done" in rows and "token=x" in rows
    assert "2 in a row, Priya." in rows
    # The stock blocks are gone.
    for gone in ("How to do it well", "Avoid today", "For you,", "Good morning", "Daily brief"):
        assert gone not in rows, gone
    # Still one tap to say whether the task was clear, and a person to reply to.
    assert "Was today" in rows and "reply to this email" in rows


def test_first_day_of_a_week_has_no_last_night_and_a_plain_subject():
    from app.email_service import build_daily_email

    subject, _pre, rows = build_daily_email(
        user_name="Priya", day_label="Monday", task_title="Sit at the piano, play middle C.", task_description="",
        week_number=1, day_index=1, day_count=7, streak=0, yesterday=None, mentor=None,
    )
    assert subject == "Day 1 of 7, Priya — today's one thing"
    assert "Last night" not in rows and "What your mentor read" not in rows
    assert "Day 1 of 7, Priya." in rows


def test_a_ticked_day_without_a_note_is_named_not_invented():
    from app.email_service import build_daily_email

    yesterday = {"date": "2026-10-20", "weekday_label": "Tuesday", "transcript": "", "emotion_label": None,
                 "emotion_score": None, "one_liner": None, "checkin": "done"}
    subject, _pre, rows = build_daily_email(
        user_name="Priya", day_label="Wednesday", task_title="Four bars.", task_description="",
        week_number=1, day_index=3, day_count=7, streak=1, yesterday=yesterday, mentor=None,
    )
    assert "No note last night" in rows and "Tuesday got ticked" in rows
    assert "What your mentor read" not in rows
    assert subject == "Day 3 of 7, Priya — today's one thing"


def test_mentor_read_sends_the_whole_note_and_keeps_only_verbatim_lines(monkeypatch):
    import app.llm as llm
    from app.email_service import _mentor_read

    seen = {}

    def fake_llm(prompt, **kw):
        seen["prompt"] = prompt
        return json.dumps({"their_line": "my ring finger kept giving way",  # a paraphrase — not what they said
                           "read": "Your ring finger collapsing is a wrist-height problem; keep the wrist level today. Sixty on the metronome is the right call. Today's four bars are the same motion with a tune.",
                           "hook": "The metronome idea — yes, today"})

    monkeypatch.setattr(llm, "call_llm", fake_llm)
    journal = {"transcript": TRANSCRIPT, "emotion_label": "focused", "emotion_score": 6, "one_liner": "Clumsy but complete."}
    out = _mentor_read("Priya Dev", "learn the piano", journal, "Four bars of Twinkle", "right hand only", "Wednesday")
    assert "metronome at sixty" in seen["prompt"], "the complete transcript went to the model"
    assert out["read"].startswith("Your ring finger collapsing")
    assert out["their_line"] in TRANSCRIPT, "a paraphrase is replaced by a sentence they actually said"
    assert out["hook"] == "The metronome idea — yes, today", "a hook that names something from the note is kept"


def test_a_subject_hook_that_could_be_sent_to_anyone_is_dropped(monkeypatch):
    import app.llm as llm
    from app.email_service import _hook_ok, _mentor_read

    journal = {"transcript": TRANSCRIPT, "emotion_label": "focused", "emotion_score": 6, "one_liner": "Clumsy but complete."}
    for generic in ("Let's go, Priya!", "Your morning note is here", "Good morning Priya", "A new day, a new task"):
        monkeypatch.setattr(llm, "call_llm", lambda *a, **k: json.dumps({
            "their_line": "I did the full ten minutes and by the end it was smoother.",
            "read": "Your ring finger collapsing is a wrist-height problem; keep the wrist level today. Sixty on the metronome is the right call. Today's four bars are the same motion with a tune.",
            "hook": generic}))
        out = _mentor_read("Priya", "learn the piano", journal, "Four bars", "", "Wednesday")
        assert out["hook"] is None, generic
    assert _hook_ok("About your ring finger, Priya", TRANSCRIPT, "Priya")
    assert _hook_ok("Sixty on the metronome. Today.", TRANSCRIPT, "Priya")
    assert not _hook_ok("About your ring finger and the metronome and everything else you said", TRANSCRIPT, "Priya"), "too long for a notification"


def test_mentor_read_filler_is_thrown_away(monkeypatch):
    import app.llm as llm
    from app.email_service import _mentor_read

    monkeypatch.setattr(llm, "call_llm", lambda *a, **k: json.dumps({
        "their_line": "I did the full ten minutes and by the end it was smoother.",
        "read": "You've got this, Priya! Every small step counts. Keep going and crush today's task!"}))
    journal = {"transcript": TRANSCRIPT, "emotion_label": "focused", "emotion_score": 6, "one_liner": "Clumsy but complete."}
    out = _mentor_read("Priya", "learn the piano", journal, "Four bars", "", "Wednesday")
    assert "got this" not in out["read"] and "crush" not in out["read"]
    assert out["read"].startswith("Last night read focused at 6/10.")
    assert out["their_line"] == "I did the full ten minutes and by the end it was smoother."


def test_mentor_read_when_the_model_is_down(monkeypatch):
    import app.llm as llm
    from app.email_service import _mentor_read

    monkeypatch.setattr(llm, "call_llm", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("offline")))
    journal = {"transcript": TRANSCRIPT, "emotion_label": "focused", "emotion_score": 6, "one_liner": "Clumsy but complete."}
    out = _mentor_read("Priya", "learn the piano", journal, "Four bars", "", "Wednesday")
    assert out["read"] == "Last night read focused at 6/10. Clumsy but complete. Today picks up from there: Four bars."
    assert out["their_line"] in TRANSCRIPT


# ─── the evening note ────────────────────────────────────────────────────────

def test_evening_note_is_one_email_with_the_streak_inside_it():
    from app.email_service import build_evening_email

    e = build_evening_email("Priya Dev", "Four bars of Twinkle", streak=4, streak_at_risk=True)
    assert e["subject"] == "4 days in a row — one minute keeps it"
    assert e["heading"] == "Priya, how did today actually go?"
    assert any("Four bars of Twinkle" in line for line in e["body_lines"])
    assert any("4 days in a row" in line for line in e["body_lines"])
    assert "nothing is lost" in e["footer_note"]

    quiet = build_evening_email("Priya", "Four bars", streak=0, streak_at_risk=False)
    assert quiet["subject"] == "How did today go, Priya?"
    assert not any("in a row" in line for line in quiet["body_lines"]) and quiet["footer_note"] == ""
    for gone in ("empty", "hasn't been logged", "ends at midnight"):
        assert gone not in " ".join(quiet["body_lines"]) + quiet["subject"], gone


def test_evening_note_goes_once_at_2030_only_when_the_journal_is_missing(client, monkeypatch):
    import app.email_service as es
    from app.database import SessionLocal
    from app.models import DailyCheckin, Session as UserSession, User, UserStreak, VoiceJournal

    headers, uid = register(client, "evening@example.com")
    start = monday_of(date.today())
    end = start + timedelta(days=6)
    days = [(start + timedelta(days=i)).strftime("%b %d (%a)") for i in range(7)]
    plan = {"week_number": 1, "theme": "First Keys", "start_date": start.isoformat(), "days": [{"day": d, "action": f"Piano ({d})"} for d in days]}
    db = SessionLocal()
    u = db.query(User).filter(User.id == uid).first()
    u.email_notifications_enabled = 1
    u.preferred_notification_timezone = "UTC"
    db.add(UserSession(id="s-evening", user_id=uid, focus="learn the piano", phase="active", current_week=1,
                       plan_start_date=start.isoformat(), week_plan_json=json.dumps(plan), result_json=json.dumps([plan])))
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    db.add(DailyCheckin(user_id=uid, session_id="s-evening", date=yesterday, status="done"))
    db.add(UserStreak(user_id=uid, current_streak=3, longest_streak=3, last_checkin=yesterday, total_done=3))
    db.commit()
    db.close()

    sent = []
    monkeypatch.setattr(es, "send_evening_email", lambda to, name, task, streak=0, streak_at_risk=False, copy=None: sent.append((to, task, streak, streak_at_risk, copy)) or True)

    at_2031 = datetime.combine(date.today(), datetime.min.time(), tzinfo=pytz.utc).replace(hour=20, minute=31)
    es.run_evening_reminders(now_utc=at_2031.replace(hour=19))   # too early
    assert sent == []
    es.run_evening_reminders(now_utc=at_2031)
    assert len(sent) == 1
    to, task, streak, at_risk, copy = sent[0]
    assert to == "evening@example.com" and task.startswith("Piano") and streak == 3 and at_risk is True
    # A UTC user gets the English streak line, with their number in it, and the pick is remembered.
    # On the week's last day (the test week runs Monday→Sunday, so: when the
    # suite runs on a Sunday) the "last note of the week" line outranks it.
    if date.today() == end:
        assert copy["sit"] == "sunday_last" and ".en." in copy["id"]
    else:
        assert copy["sit"] == "streak_risk" and copy["id"].endswith(".en.1") and "3" in copy["subject"]
    db = SessionLocal()
    assert json.loads(db.query(User).filter(User.id == uid).first().email_copy_recent)[0]["id"] == copy["id"]
    db.close()
    es.run_evening_reminders(now_utc=at_2031.replace(minute=35))  # same evening: once only
    assert len(sent) == 1

    # Tomorrow, with the journal already in: nothing to say.
    db = SessionLocal()
    db.add(VoiceJournal(user_id=uid, session_id="s-evening", date=(date.today() + timedelta(days=1)).isoformat(), transcript="done", emotion_label="calm", emotion_score=7))
    db.commit()
    db.close()
    es.run_evening_reminders(now_utc=at_2031 + timedelta(days=1))
    assert len(sent) == 1


# ─── your review is in ───────────────────────────────────────────────────────

REPORT = {
    "week_number": 1, "consistency_score": 57, "days_done": 4, "days_missed": 3, "past_days_count": 7,
    "entry_count": 4, "avg_score": 6.2, "momentum_score": 58, "momentum_label": "Building",
    "week_badge": {"name": "Sunday Sprint", "reason": "cleared the missed line"},
    "best_quote": "It actually sounded like music for a second.",
    "hidden_insight": "Your motivation jumps the moment the notes turn into a tune.",
    "days": [
        {"date": "2026-10-12", "has_journal": True, "score": 7}, {"date": "2026-10-13", "has_journal": True, "score": 6},
        {"date": "2026-10-15", "has_journal": True, "score": 8}, {"date": "2026-10-18", "has_journal": True, "score": 4},
    ],
}


def test_review_note_is_a_teaser_with_the_door_to_the_archive():
    from app.email_service import build_review_email

    subject, preheader, rows = build_review_email("Priya Dev", REPORT, 1, "2026-10-12", "2026-10-18", has_next_plan=False)
    assert subject == "Priya, your week had a pattern · Sunday Sprint"
    assert preheader == "4 of 7 days. Thursday was the high point."
    # No insight → the badge carries the subject; neither → plain.
    no_insight = dict(REPORT, hidden_insight="")
    assert build_review_email("Priya", no_insight, 1, "2026-10-12", "2026-10-18")[0] == "Week 1: Sunday Sprint. Here's why."
    bare = dict(REPORT, hidden_insight="", week_badge={})
    assert build_review_email("Priya", bare, 1, "2026-10-12", "2026-10-18")[0] == "Your Week 1 review is in"
    assert "4 of 7 days. Thursday was the high point." in rows
    assert "Sunday Sprint" in rows
    assert "57%" in rows and "4/7" in rows and "6.2/10" in rows
    assert "It actually sounded like music for a second." in rows and "You, this week" in rows
    assert "one pattern you probably haven" in rows
    assert "/app?open=archive" in rows and "Read your Week 1 review" in rows
    assert "Week 2 gets built from this review" in rows
    # The review itself stays in the app.
    assert "Your motivation jumps" not in rows

    quiet = dict(REPORT, quiet_week=True, days_done=0, entry_count=0, best_quote="", hidden_insight="")
    subject, _p, rows = build_review_email("Priya", quiet, 2, "2026-10-19", "2026-10-25", has_next_plan=True)
    assert subject == "Week 2 went quiet — your review is in"
    assert "This week went quiet." in rows and "not a verdict" in rows
    assert "gets built from this review" not in rows


def test_review_note_goes_once_the_week_is_over_and_only_once(client, monkeypatch):
    import app.email_service as es
    from app.database import SessionLocal
    from app.models import Session as UserSession, User, VoiceJournal, WeeklyReport

    headers, uid = register(client, "review@example.com")
    start = monday_of(date.today()) - timedelta(days=7)      # last week, ended Sunday
    end = start + timedelta(days=6)
    days = [(start + timedelta(days=i)).strftime("%b %d (%a)") for i in range(7)]
    plan = {"week_number": 1, "theme": "First Keys", "start_date": start.isoformat(), "days": [{"day": d, "action": f"Piano ({d})"} for d in days]}
    db = SessionLocal()
    u = db.query(User).filter(User.id == uid).first()
    u.email_notifications_enabled = 1
    u.preferred_notification_timezone = "UTC"
    db.add(UserSession(id="s-review", user_id=uid, focus="learn the piano", phase="active", current_week=1,
                       plan_start_date=start.isoformat(), week_plan_json=json.dumps(plan), result_json=json.dumps([plan])))
    db.add(VoiceJournal(user_id=uid, session_id="s-review", date=end.isoformat(), transcript="Did the whole line. Tired.", emotion_label="drained", emotion_score=4))
    # The review already exists and is valid for one journal — no model call needed.
    cached = dict(REPORT, week_number=1, days_done=1, entry_count=1, past_days_count=7, week_start=start.isoformat(), week_end=end.isoformat())
    db.add(WeeklyReport(user_id=uid, session_id="s-review", week_number=1, week_start=start.isoformat(), week_end=end.isoformat(), report_json=json.dumps(cached)))
    db.commit()
    db.close()

    sent = []
    monkeypatch.setattr(es, "send_week_review_email", lambda to, name, report, wk, ws, we, has_next_plan=False, copy=None: sent.append((to, wk, ws, has_next_plan)) or True)
    # "Last Sunday" is up to six days ago depending on the weekday this runs on.
    monkeypatch.setattr(es, "REVIEW_EMAIL_MAX_AGE_DAYS", 7)

    at_2131 = datetime.combine(date.today(), datetime.min.time(), tzinfo=pytz.utc).replace(hour=21, minute=31)
    es.run_week_review_emails(now_utc=at_2131.replace(hour=20))   # not the hour
    assert sent == []
    es.run_week_review_emails(now_utc=at_2131)
    assert sent == [("review@example.com", 1, start.isoformat(), False)]
    es.run_week_review_emails(now_utc=at_2131.replace(minute=36))  # once per week, not per tick
    assert len(sent) == 1

    db = SessionLocal()
    u = db.query(User).filter(User.id == uid).first()
    assert u.last_review_email_key == f"s-review:{start.isoformat()}"
    db.close()


def test_review_note_waits_for_a_week_that_is_still_running(client, monkeypatch):
    import app.email_service as es
    from app.database import SessionLocal
    from app.models import Session as UserSession, User

    headers, uid = register(client, "review-running@example.com")
    start = monday_of(date.today())                             # this week, still on
    days = [(start + timedelta(days=i)).strftime("%b %d (%a)") for i in range(7)]
    plan = {"week_number": 1, "theme": "First Keys", "start_date": start.isoformat(), "days": [{"day": d, "action": f"Piano ({d})"} for d in days]}
    db = SessionLocal()
    u = db.query(User).filter(User.id == uid).first()
    u.email_notifications_enabled = 1
    u.preferred_notification_timezone = "UTC"
    db.add(UserSession(id="s-review-running", user_id=uid, focus="learn the piano", phase="active", current_week=1,
                       plan_start_date=start.isoformat(), week_plan_json=json.dumps(plan), result_json=json.dumps([plan])))
    db.commit()
    db.close()

    monkeypatch.setattr(es, "send_week_review_email", lambda *a, **k: (_ for _ in ()).throw(AssertionError("nothing to announce yet")))
    at_2131 = datetime.combine(date.today(), datetime.min.time(), tzinfo=pytz.utc).replace(hour=21, minute=31)
    if date.today().weekday() == 6:
        pytest.skip("on a Sunday this week's end is today; the running-week case needs another day")
    es.run_week_review_emails(now_utc=at_2131)


# ─── the voice: lines picked by the data, never repeated, Hinglish in India ─

def test_english_everywhere_until_hinglish_is_switched_on():
    import app.email_copy as ec
    from app.email_copy import lang_for, pick_morning

    # The user wants every email in English; the Hinglish lines wait behind a switch.
    assert lang_for("Asia/Kolkata") == "en" and lang_for("Europe/Berlin") == "en" and lang_for(None) == "en"
    assert ec.HINGLISH is False
    ctx = {"name": "Shubham Mishra", "task_title": "After breakfast — warm-up with a C-major scale (5 min), then two bars of Twinkle.", "idx": 1, "total": 7, "week": 2, "day": "Monday"}
    en = pick_morning(ctx, lang_for("Asia/Kolkata"), [], "2026-10-26")
    assert en["sit"] == "first_day"
    assert en["subject"] == "Day 1, Shubham. Big plans. Show me day two."
    assert en["headline"] == "Everyone's great at day one."
    # The task is shortened to its first clause, stage direction dropped.
    assert "Warm-up with a C-major scale" in en["line"] and "After breakfast" not in en["line"]
    assert len(en["subject"]) <= 48
    # Every English subject fits a phone notification.
    for lib in (ec.MORNING, ec.RECOVERY, ec.EVENING, ec.REVIEW):
        for e in lib:
            if e["lang"] == "en":
                assert len(e["s"]) <= 52, e["s"]


def test_the_hook_follows_the_data_and_rotates():
    from app.email_copy import pick_morning, remember

    base = {"name": "Priya", "task_title": "Four bars of Twinkle", "total": 7, "week": 1, "done": 2, "past": 3}
    # A rough night outranks a running streak; a good night quotes their words.
    low = pick_morning(dict(base, idx=4, day="Thursday", streak=3, noted=True, score=3, emotion="drained"), "en", [], "2026-10-29")
    assert low["sit"] == "after_low" and "3/10" in low["subject"]
    high = pick_morning(dict(base, idx=4, day="Thursday", streak=3, noted=True, score=8, emotion="motivated", their_words="it actually sounded like music"), "en", [], "2026-10-29")
    assert high["sit"] == "after_high" and "it actually sounded like music" in high["line"]
    # Day 7 of a streak is a milestone; a Wednesday with nothing else is the midweek check.
    assert pick_morning(dict(base, idx=7, day="Sunday", streak=7), "hi", [], "2026-11-01")["sit"] == "milestone"
    wed = pick_morning(dict(base, idx=3, day="Wednesday", streak=0), "hi", [], "2026-10-28")
    assert wed["sit"] == "wednesday" and "2/3" in wed["subject"] and "tum aage ho" in wed["headline"]

    # The same hook never lands two mornings running, and a line is not repeated within two weeks.
    class U: email_copy_recent = None
    u = U()
    first = pick_morning(dict(base, idx=3, day="Thursday", streak=3), "en", [], "2026-10-29")
    assert first["sit"] == "streak" and first["subject"] == "3 days in. Don't you dare stop now, Priya."
    remember(u, first, "2026-10-29")
    recent = json.loads(u.email_copy_recent)
    second = pick_morning(dict(base, idx=4, day="Friday", streak=4), "en", recent, "2026-10-30")
    assert second["sit"] == "friday", "yesterday was the streak hook, so today another hook speaks"
    remember(u, second, "2026-10-30")
    third = pick_morning(dict(base, idx=5, day="Saturday", streak=5), "en", json.loads(u.email_copy_recent), "2026-10-31")
    assert third["sit"] == "streak" and third["id"] != first["id"], "back to the streak, but a different line"


def test_library_lines_render_into_the_emails():
    from app.email_copy import pick_evening, pick_recovery, pick_review
    from app.email_service import build_daily_email, build_evening_email, build_recovery_copy_preview, build_review_email

    copy = {"id": "x", "sit": "streak", "subject": "3 din ho gaye. Aaj rukne ka mann? Nahi na.", "headline": "3 in a row. Chain mat todo.", "line": "Aaj: Four bars. Kal se chhota lagega, promise.", "cta": "Chain jaari rakho"}
    subject, preheader, rows = build_daily_email(user_name="Shubham", day_label="Thursday", task_title="Four bars of Twinkle", task_description="", week_number=1, day_index=4, day_count=7, streak=3, copy=copy)
    assert subject == copy["subject"] and preheader == copy["line"]
    assert "3 in a row. Chain mat todo." in rows and "Chain jaari rakho" in rows and "Kal se chhota lagega" in rows

    ev = pick_evening({"name": "Shubham", "task_title": "Four bars", "streak": 5}, "hi", [], "2026-10-29")
    e = build_evening_email("Shubham", "Four bars", streak=5, streak_at_risk=True, copy=ev)
    assert e["subject"] == "5 din ki streak, 11:59 pe gayab." and e["heading"] == "1 minute mein bacha lo."
    assert not any("in a row" in b for b in e["body_lines"]), "the streak is said once, by the library line"

    rv = pick_review({"name": "Shubham", "week": 1, "done": 4, "total": 7, "badge": "Sunday Sprint", "headline": "4 of 7 days.", "teaser": "Thursday hero, Friday zero. Poora scene app mein."}, "hi", [], "2026-10-25")
    assert rv["subject"].startswith("Report card aa gaya")
    subject, _p, rows = build_review_email("Shubham", REPORT, 1, "2026-10-12", "2026-10-18", copy=rv)
    assert subject == rv["subject"] and "4/7. Sunday Sprint." in rows and "Thursday hero, Friday zero" in rows and "Report card dekho" in rows

    rc = pick_recovery({"name": "Shubham", "task_title": "Four bars"}, "en", [], "2026-10-29")
    assert rc["sit"] == "missed" and rc["subject"] == "I'd have bet on you skipping. I was right."
    assert build_recovery_copy_preview(rc) == ("I'd have bet on you skipping. I was right.", "Prove me wrong today.")


def test_a_slip_gets_the_strict_mentor_whatever_the_mood():
    """The kick lands on behaviour — a miss, a skipped note, a streak left to die, a weak week — not on the person."""
    from app.email_copy import pick_evening, pick_morning, pick_recovery, pick_review

    # Two misses already this week → the morning stops being witty, even after a good night.
    slipping = pick_morning({"name": "Shubham", "task_title": "Four bars", "idx": 5, "total": 7, "done": 2, "past": 4, "day": "Friday",
                             "week": 1, "streak": 1, "noted": True, "score": 8, "emotion": "motivated"}, "en", [], "2026-10-30")
    assert slipping["sit"] == "after_high", "a good night is still answered first"
    slipping2 = pick_morning({"name": "Shubham", "task_title": "Four bars", "idx": 5, "total": 7, "done": 2, "past": 4, "day": "Friday",
                              "week": 1, "streak": 1, "noted": True, "score": 5, "emotion": "neutral"}, "en", [], "2026-10-30")
    assert slipping2["sit"] == "slipping" and slipping2["subject"] == "2 skips. At this point it's a hobby."
    assert slipping2["headline"] == "The hobby of not doing it."
    # A single miss is not "slipping"; Day 1 never is.
    assert pick_morning({"name": "S", "task_title": "x", "idx": 3, "total": 7, "done": 1, "past": 2, "day": "Wednesday", "week": 1}, "en", [], "2026-10-28")["sit"] != "slipping"
    assert pick_morning({"name": "S", "task_title": "x", "idx": 1, "total": 7, "done": 0, "past": 2, "day": "Monday", "week": 2}, "en", [], "2026-10-26")["sit"] == "first_day"

    # The miss itself: no "that's fine", a kick and the small version of today.
    rc = pick_recovery({"name": "Shubham", "task_title": "Four bars"}, "en", [], "2026-10-29")
    assert "bet on you skipping" in rc["subject"] and rc["headline"] == "Prove me wrong today." and "Four bars" in rc["line"]
    # A low mood does not switch the kick off: the recovery pick never reads the score.
    assert pick_recovery({"name": "Shubham", "task_title": "Four bars", "score": 3, "emotion": "drained"}, "en", [], "2026-10-29")["sit"] == "missed"

    # The evening: silence is called what it is.
    ev = pick_evening({"name": "Shubham", "task_title": "Four bars", "streak": 0}, "en", [], "2026-10-29")
    assert ev["subject"] == "Another day you'd rather not talk about?" and ev["headline"] == "Silence. So it didn't happen."
    risk = pick_evening({"name": "Shubham", "task_title": "Four bars", "streak": 6}, "en", [], "2026-10-29")
    assert risk["subject"] == "6 days, and tonight you let it die." and risk["headline"] == "Not lose it. Let it."

    # The review: under half the days done → "we need to talk"; a silent week is called a choice.
    weak = pick_review({"name": "Shubham", "week": 1, "done": 2, "total": 7, "badge": "Grit Mode", "headline": "2 of 7 days.", "teaser": "t"}, "en", [], "2026-10-25")
    assert weak["sit"] == "weak" and weak["subject"] == "2 of 7. The plan showed up. You didn't."
    fine = pick_review({"name": "Shubham", "week": 1, "done": 5, "total": 7, "badge": "Iron Week", "headline": "5 of 7 days.", "teaser": "t"}, "en", [], "2026-10-25")
    assert fine["sit"] == "review"
    quiet = pick_review({"name": "Shubham", "week": 1, "done": 0, "total": 7, "quiet": True, "headline": "", "teaser": ""}, "en", [], "2026-10-25")
    assert quiet["subject"] == "Seven days of nothing. Not even an excuse."


# ─── Day 1 is never a "miss": the gap before a week is nobody's fault ───────

def _lock_week_from(uid, sid, start: date, focus="learn the piano"):
    """A week locked from `start` (today or yesterday) through its Sunday."""
    from app.database import SessionLocal
    from app.models import Session as UserSession

    end = start + timedelta(days=6 - start.weekday())
    days = [(start + timedelta(days=i)).strftime("%b %d (%a)") for i in range((end - start).days + 1)]
    plan = {"week_number": 2, "theme": "Consistent Growth", "start_date": start.isoformat(),
            "days": [{"day": d, "action": f"Ten minutes at the piano ({d})"} for d in days]}
    db = SessionLocal()
    db.add(UserSession(id=sid, user_id=uid, focus=focus, phase="active", current_week=2, plan_start_date=start.isoformat(),
                       plan_starts_on=start.isoformat(), week_plan_json=json.dumps(plan), result_json=json.dumps([plan]), commitment_why="I LOVE"))
    db.commit()
    db.close()


def _morning_user(client, email):
    """An alerts-on UTC user whose morning email is due at 08:00, with a done day from an older goal."""
    from app.database import SessionLocal
    from app.models import DailyCheckin, User

    headers, uid = register(client, email)
    db = SessionLocal()
    u = db.query(User).filter(User.id == uid).first()
    u.email_notifications_enabled = 1
    u.preferred_notification_timezone = "UTC"
    u.preferred_notification_time = "08:00"
    # Done check-ins exist from an earlier goal — which is what used to make
    # the gap before a new week look like a miss.
    db.add(DailyCheckin(user_id=uid, session_id="old-goal", date=(date.today() - timedelta(days=12)).isoformat(), status="done"))
    db.commit()
    db.close()
    return uid


def _run_morning(monkeypatch, email):
    """Run one 08:03 UTC scheduler tick; return what went to `email` and whether a shield was tried for them."""
    import app.email_service as es
    import app.streaks as streaks

    sent = {"daily": [], "recovery": []}
    monkeypatch.setattr(es, "send_daily_task_email", lambda **kw: sent["daily"].append(kw) or True)
    monkeypatch.setattr(es, "send_recovery_email", lambda **kw: sent["recovery"].append(kw) or True)
    monkeypatch.setattr(es, "_mentor_read", lambda *a, **k: None)
    shield_tries = []
    real_shield = streaks.apply_streak_shield
    monkeypatch.setattr(streaks, "apply_streak_shield", lambda db, user, today: shield_tries.append(user.email) or real_shield(db, user, today))
    at_0803 = datetime.combine(date.today(), datetime.min.time(), tzinfo=pytz.utc).replace(hour=8, minute=3)
    es.run_daily_email_scheduler(now_utc=at_0803)
    # Other alerts-on users from earlier tests share this database; keep only ours.
    mine = {k: [kw for kw in v if kw["to_email"] == email] for k, v in sent.items()}
    return mine, email in shield_tries


def test_day_one_of_a_week_locked_today_gets_the_day_one_email_not_recovery(client, monkeypatch):
    uid = _morning_user(client, "day-one@example.com")
    _lock_week_from(uid, "s-day-one", date.today())          # locked today; yesterday was the gap between weeks

    sent, shield_tried = _run_morning(monkeypatch, "day-one@example.com")

    assert sent["recovery"] == [], "yesterday was not a plan day — nothing to recover from"
    assert shield_tried is True, "the streak shield still runs across the gap — the streak counts calendar days"
    assert len(sent["daily"]) == 1
    kw = sent["daily"][0]
    assert kw["day_index"] == 1 and kw["copy"]["sit"] == "first_day"


def test_a_real_miss_inside_the_week_still_earns_the_recovery_email(client, monkeypatch):
    if date.today().weekday() == 0:
        pytest.skip("on a Monday 'yesterday' is a different week; the in-week miss case needs another day")
    uid = _morning_user(client, "day-two@example.com")
    _lock_week_from(uid, "s-day-two", date.today() - timedelta(days=1))   # Day 1 was yesterday, and nothing was done

    sent, _tried = _run_morning(monkeypatch, "day-two@example.com")

    assert sent["daily"] == []
    assert len(sent["recovery"]) == 1
    assert sent["recovery"][0]["copy"]["sit"] == "missed" and sent["recovery"][0]["commitment_why"] == "I LOVE"


# ─── the next-week prompt still reads the whole review (unchanged contract) ─

def test_deep_link_param_is_documented_in_the_frontend():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    src = open(os.path.join(root, "frontend", "src", "pages", "WorkspacePage.tsx"), encoding="utf-8").read()
    assert "open === 'archive'" in src, "the review email's /app?open=archive link must land on the archive"


# ─── the same alerts, on a phone ─────────────────────────────────────────────
def test_a_phone_only_user_gets_the_evening_alert_as_a_push(client, monkeypatch):
    """No email subscription, one registered phone: the evening note arrives as
    a push, once, honouring the user's own switches — and the email path is
    never touched for them."""
    import app.email_service as es
    import app.push_service as ps
    from app.database import SessionLocal
    from app.models import DailyCheckin, DeviceToken, Session as UserSession, User, UserStreak

    headers, uid = register(client, "phone-only@example.com")
    start = monday_of(date.today())
    days = [(start + timedelta(days=i)).strftime("%b %d (%a)") for i in range(7)]
    plan = {"week_number": 1, "theme": "First Keys", "start_date": start.isoformat(), "days": [{"day": d, "action": f"Piano ({d})"} for d in days]}
    db = SessionLocal()
    u = db.query(User).filter(User.id == uid).first()
    u.email_notifications_enabled = 0          # never subscribed to email
    u.preferred_notification_timezone = "UTC"
    db.add(UserSession(id="s-phone", user_id=uid, focus="learn the piano", phase="active", current_week=1,
                       plan_start_date=start.isoformat(), week_plan_json=json.dumps(plan), result_json=json.dumps([plan])))
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    db.add(DailyCheckin(user_id=uid, session_id="s-phone", date=yesterday, status="done"))
    db.add(UserStreak(user_id=uid, current_streak=3, longest_streak=3, last_checkin=yesterday, total_done=3))
    db.add(DeviceToken(user_id=uid, token="fcm-token-" + "x" * 40, platform="android"))
    db.commit()
    db.close()

    # Other tests' subscribers share this database, so everything is read per user.
    all_pushed, all_mailed = [], []
    monkeypatch.setattr(ps, "push_enabled", lambda db=None: True)
    monkeypatch.setattr(ps, "send_to_user", lambda db, user_id, title, body, data=None, channel="feelivate_default": all_pushed.append((user_id, title, body, data, channel)) or 1)
    monkeypatch.setattr(es, "send_evening_email", lambda to, *a, **k: all_mailed.append(to) or True)
    pushed = lambda: [p for p in all_pushed if p[0] == uid]

    at_2031 = datetime.combine(date.today(), datetime.min.time(), tzinfo=pytz.utc).replace(hour=20, minute=31)
    es.run_evening_reminders(now_utc=at_2031)
    assert "phone-only@example.com" not in all_mailed
    assert len(pushed()) == 1
    user_id, title, body, data, channel = pushed()[0]
    assert "3-day streak" in title and data == {"view": "journey"} and channel == "feelivate_evening"
    es.run_evening_reminders(now_utc=at_2031.replace(minute=35))   # once an evening, like the email
    assert len(pushed()) == 1

    # The switch for this kind, off: nothing goes, and nothing is marked sent.
    db = SessionLocal()
    u = db.query(User).filter(User.id == uid).first()
    u.push_prefs = json.dumps({"enabled": True, "evening": False})
    u.last_journal_reminder_date = None
    u.last_journal_push_date = None
    db.commit()
    db.close()
    es.run_evening_reminders(now_utc=at_2031)
    assert len(pushed()) == 1
    db = SessionLocal()
    marks = db.query(User).filter(User.id == uid).first()
    assert marks.last_journal_reminder_date is None and marks.last_journal_push_date is None
    db.close()


def test_push_preferences_api_round_trips(client):
    headers, uid = register(client, "prefs@example.com")
    status = client.get("/notifications/push/status", headers=headers).json()
    assert status["enabled"] is True and status["prefs"] == {k: True for k in ("morning", "evening", "review", "recovery", "countdown")}
    assert status["has_device"] is False
    out = client.put("/notifications/push/preferences", headers=headers, json={"prefs": {"review": False, "bogus": False}}).json()
    assert out["prefs"]["review"] is False and out["prefs"]["morning"] is True and "bogus" not in out["prefs"]
    out = client.put("/notifications/push/preferences", headers=headers, json={"enabled": False}).json()
    assert out["enabled"] is False and out["prefs"]["review"] is False   # partial: the earlier switch survives
    client.post("/notifications/device", headers=headers, json={"token": "fcm-token-" + "y" * 40})
    assert client.get("/notifications/push/status", headers=headers).json()["has_device"] is True


# ─── the relayed FCM token ───────────────────────────────────────────────────
def test_relayed_fcm_token_is_kept_only_when_fcm_vouches_for_it(client, monkeypatch):
    import app.push_service as ps
    headers, uid = register(client, "relay@example.com")
    assert client.get("/notifications/push/status", headers=headers).json()["configured"] is False

    monkeypatch.setattr(ps, "verify_fcm_capability", lambda token: False)
    r = client.put("/internal/fcm-token", json={"access_token": "ya29." + "a" * 80, "expires_in": 3600})
    assert r.status_code == 403
    assert ps.push_enabled() is False

    monkeypatch.setattr(ps, "verify_fcm_capability", lambda token: True)
    r = client.put("/internal/fcm-token", json={"access_token": "ya29." + "b" * 80, "expires_in": 3600})
    assert r.status_code == 200 and r.json()["ok"] is True
    assert ps.push_enabled() is True
    assert client.get("/notifications/push/status", headers=headers).json()["configured"] is True

    # the relayed token is what sends go out with, to the configured project
    seen = {}
    monkeypatch.setattr(ps, "_send_one", lambda tok, proj, dev, title, body, data, channel: seen.update(tok=tok, proj=proj) or (True, ""))
    client.post("/notifications/device", headers=headers, json={"token": "fcm-token-" + "z" * 40})
    out = client.post("/notifications/push/test", headers=headers).json()
    assert out == {"sent": 1, "devices": 1, "configured": True, "errors": []}
    assert seen["tok"] == "ya29." + "b" * 80 and seen["proj"] == ps.FCM_PROJECT_ID

    # an expired relay is as good as none
    ps._relay["expires_at"] = 0
    assert ps.push_enabled() is False


def test_the_test_push_says_why_it_failed(client, monkeypatch):
    """
    A test notification that quietly does nothing is worse than none: the app
    shows what comes back here, so each failure has to name itself — no phone
    on record, or whatever FCM said about the one that is.
    """
    import app.push_service as ps
    headers, uid = register(client, "whytest@example.com")
    monkeypatch.setattr(ps, "verify_fcm_capability", lambda token: True)
    client.put("/internal/fcm-token", json={"access_token": "ya29." + "c" * 80, "expires_in": 3600})

    # No phone registered at all.
    out = client.post("/notifications/push/test", headers=headers).json()
    assert out["sent"] == 0 and out["devices"] == 0 and out["configured"] is True

    # A phone whose token FCM has retired: the reason is readable, and the
    # dead token is dropped so the next launch registers a fresh one.
    client.post("/notifications/device", headers=headers, json={"token": "stale-" + "y" * 40})
    monkeypatch.setattr(
        ps, "_send_one",
        lambda tok, proj, dev, title, body, data, channel: (False, '404 {"error":{"status":"UNREGISTERED"}}'),
    )
    out = client.post("/notifications/push/test", headers=headers).json()
    assert out["sent"] == 0 and out["devices"] == 1
    assert out["errors"] and "no longer valid" in out["errors"][0]
    assert client.get("/notifications/push/status", headers=headers).json()["has_device"] is False


def test_web_alerts_and_phone_alerts_are_separate_systems(client, monkeypatch):
    """Alerts switched on in the website go by email, alerts switched on in the
    app go to the phone; both on means both arrive, and each keeps its own
    once-a-day mark so one failing never silences the other."""
    import app.email_service as es
    import app.push_service as ps
    from app.database import SessionLocal
    from app.models import DailyCheckin, DeviceToken, Session as UserSession, User, UserStreak

    headers, uid = register(client, "both-channels@example.com")
    start = monday_of(date.today())
    days = [(start + timedelta(days=i)).strftime("%b %d (%a)") for i in range(7)]
    plan = {"week_number": 1, "theme": "First Keys", "start_date": start.isoformat(), "days": [{"day": d, "action": f"Piano ({d})"} for d in days]}
    db = SessionLocal()
    u = db.query(User).filter(User.id == uid).first()
    u.email_notifications_enabled = 1
    u.notification_email = "both-channels@example.com"
    u.preferred_notification_timezone = "UTC"
    db.add(UserSession(id="s-both", user_id=uid, focus="learn the piano", phase="active", current_week=1,
                       plan_start_date=start.isoformat(), week_plan_json=json.dumps(plan), result_json=json.dumps([plan])))
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    db.add(DailyCheckin(user_id=uid, session_id="s-both", date=yesterday, status="done"))
    db.add(UserStreak(user_id=uid, current_streak=2, longest_streak=2, last_checkin=yesterday, total_done=2))
    db.add(DeviceToken(user_id=uid, token="fcm-token-" + "w" * 40, platform="android"))
    db.commit()
    db.close()

    mailed, pushed = [], []
    outcome = {"push": 1, "mail": True}
    monkeypatch.setattr(ps, "push_enabled", lambda db=None: True)
    monkeypatch.setattr(ps, "send_to_user", lambda db, user_id, *a, **k: (pushed.append(user_id) or outcome["push"]) if user_id == uid else 0)
    monkeypatch.setattr(es, "send_evening_email", lambda to, *a, **k: (mailed.append(to) or outcome["mail"]) if to == "both-channels@example.com" else True)
    at_2031 = datetime.combine(date.today(), datetime.min.time(), tzinfo=pytz.utc).replace(hour=20, minute=31)

    es.run_evening_reminders(now_utc=at_2031)
    assert mailed.count("both-channels@example.com") == 1 and pushed.count(uid) == 1   # both on → both arrive
    es.run_evening_reminders(now_utc=at_2031.replace(minute=35))
    assert mailed.count("both-channels@example.com") == 1 and pushed.count(uid) == 1   # once each

    # Next evening the mail provider is down: the push still goes, and only
    # the mail is retried on the following minute.
    db = SessionLocal()
    u = db.query(User).filter(User.id == uid).first()
    u.last_journal_reminder_date = None; u.last_journal_push_date = None
    db.commit(); db.close()
    outcome["mail"] = False
    es.run_evening_reminders(now_utc=at_2031)
    assert pushed.count(uid) == 2 and mailed.count("both-channels@example.com") == 2
    outcome["mail"] = True
    es.run_evening_reminders(now_utc=at_2031.replace(minute=35))
    assert pushed.count(uid) == 2 and mailed.count("both-channels@example.com") == 3


# ─── "Continue with Google" from the app, through the browser ────────────────
def test_google_mobile_browser_flow_hands_the_session_back_as_a_deep_link(client, monkeypatch):
    import app.main as main
    from urllib.parse import parse_qs, urlparse
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "76659115539-test.apps.googleusercontent.com")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "not-a-real-secret")

    r = client.get("/auth/google/mobile/start", follow_redirects=False)
    assert r.status_code == 302
    url = urlparse(r.headers["location"]); q = parse_qs(url.query)
    assert url.netloc == "accounts.google.com"
    assert q["redirect_uri"] == [main.GOOGLE_MOBILE_REDIRECT] and q["prompt"] == ["select_account"]
    assert "feelivate" in main.GOOGLE_MOBILE_REDIRECT     # the site's page, which forwards to the API
    state = q["state"][0]
    assert state.startswith("m.")                          # the marker the site's page looks for

    # a stale or forged state never reaches Google
    r = client.get("/auth/google/mobile/callback", params={"code": "x", "state": "forged"}, follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"].startswith("feelivate://auth#error=")

    monkeypatch.setattr(main, "_google_mobile_exchange", lambda code: {"email": "Browser.Login@Example.com", "name": "Browser Login", "email_verified": True})
    r = client.get("/auth/google/mobile/callback", params={"code": "4/good", "state": state}, follow_redirects=False)
    assert r.status_code == 302
    frag = parse_qs(urlparse(r.headers["location"]).fragment)
    assert frag["is_new_user"] == ["1"] and frag["name"] == ["Browser Login"] and frag["access_token"][0]
    # the token is a real session: the API accepts it
    me = client.get("/notifications/push/status", headers={"Authorization": "Bearer " + frag["access_token"][0]})
    assert me.status_code == 200
    # the same person again is not "new"
    r = client.get("/auth/google/mobile/callback", params={"code": "4/again", "state": state}, follow_redirects=False)
    assert parse_qs(urlparse(r.headers["location"]).fragment)["is_new_user"] == ["0"]


# ─── your week is waiting ────────────────────────────────────────────────────

def test_plan_waiting_note_goes_once_the_morning_after_a_plan_was_left_unlocked(client, monkeypatch):
    import app.email_service as es
    from app.database import SessionLocal
    from app.models import Session as UserSession, User

    headers, uid = register(client, "waiting@example.com")
    start = monday_of(date.today())
    days = [(start + timedelta(days=i)).strftime("%b %d (%a)") for i in range(7)]
    plan = {"week_number": 1, "theme": "First Keys", "days": [{"day": d, "action": f"Piano ({d})\nBare minimum: 5 min"} for d in days]}
    t = date.today()
    at_0903 = datetime(t.year, t.month, t.day, 9, 3, tzinfo=pytz.utc)
    built = (at_0903 - timedelta(hours=13)).replace(tzinfo=None)   # last evening
    fresh = (at_0903 - timedelta(hours=2)).replace(tzinfo=None)    # this morning, too soon
    db = SessionLocal()
    u = db.query(User).filter(User.id == uid).first()
    u.preferred_notification_timezone = "UTC"          # alerts stay OFF: this note does not need them
    db.add(UserSession(id="s-waiting", user_id=uid, focus="learn the piano", phase="planning", current_week=1,
                       week_plan_json=json.dumps(plan), created_at=built, updated_at=built))
    db.add(UserSession(id="s-fresh", user_id=uid, focus="just built", phase="planning", current_week=1,
                       week_plan_json=json.dumps(plan), created_at=fresh, updated_at=fresh))
    db.add(UserSession(id="s-locked", user_id=uid, focus="already going", phase="active", current_week=1,
                       plan_start_date=start.isoformat(), week_plan_json=json.dumps(plan), created_at=built, updated_at=built))
    db.commit()
    db.close()

    sent = []
    monkeypatch.setattr(es, "send_plan_waiting_email", lambda to, name, plan, wk: sent.append((to, name, plan, wk)) or True)

    es.run_plan_nudges(now_utc=at_0903.replace(hour=8, minute=30))   # not nine yet
    assert sent == []
    es.run_plan_nudges(now_utc=at_0903)
    assert [s[0] for s in sent] == ["waiting@example.com"]
    assert sent[0][2]["theme"] == "First Keys" and sent[0][3] == 1
    es.run_plan_nudges(now_utc=at_0903.replace(minute=7))             # same morning: once
    assert len(sent) == 1
    es.run_plan_nudges(now_utc=at_0903 + timedelta(days=1))           # tomorrow: the fresh one is due, the first is not repeated
    assert len(sent) == 2
    db = SessionLocal()
    rows = {s.id: s.plan_nudge_sent_at for s in db.query(UserSession).filter(UserSession.user_id == uid).all()}
    db.close()
    assert rows["s-waiting"] == at_0903.replace(tzinfo=None)
    assert rows["s-fresh"] is not None
    assert rows["s-locked"] is None


def test_plan_waiting_note_names_their_week_and_first_real_day(monkeypatch):
    import app.email_service as es
    got = {}
    monkeypatch.setattr(es, "_reminder_email", lambda **kw: got.update(kw) or True)
    plan = {"theme": "Build the running habit", "days": [
        {"day": "Dec 06 (Sun)", "action": "Rest day — recover.\nBare minimum: breathe."},
        {"day": "Dec 07 (Mon)", "action": "Morning — 20-minute walk, 5 of it jogging.\nBare minimum: 10 minutes."},
    ]}
    assert es.send_plan_waiting_email("k@example.com", "Krishna Sahu", plan, 1) is True
    assert got["subject"] == "Your Week 1 is built — it just needs a start"
    body = " ".join(got["body_lines"])
    assert "Krishna" in body and "Build the running habit" in body
    assert "Day 1: Morning — 20-minute walk, 5 of it jogging." in body   # the first REAL day, first line only
    assert "Rest day" not in body and "Dec 07" not in body               # no stale dates in a note that may land days later
    assert "Let's go" in body and got["cta_label"] == "Open your plan"


# ─── "I start today" means today ─────────────────────────────────────────────

def test_i_start_today_means_today_even_on_a_saturday():
    from types import SimpleNamespace
    from app.main import _resolve_start_date

    sat = "2026-11-21"                                               # the Saturday a real user signed up on
    first = SimpleNamespace(current_week=1, plan_start_date=None)
    assert _resolve_start_date(first, sat, sat) == sat               # the short Week 0 they asked for, not Monday
    assert _resolve_start_date(first, sat, "2026-11-28") == "2026-11-30"   # a picked Saturday still rolls (the picker shows it)
    later = SimpleNamespace(current_week=1, plan_start_date="2026-11-09")
    assert _resolve_start_date(later, sat, sat) == "2026-11-23"      # a later week locked on a Saturday starts Monday
