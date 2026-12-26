"""Video producer — Posting department. Every day, one new video brief.

Takes one of the films the pipeline can generate, gives it a new opening
(hook lines on screen, the first voice-over lines, the goal typed in the demo)
and a caption for each platform. The brief goes to mk_creatives as `brief`;
the render worker on the Mac picks it up (tools/video/worker.py), renders,
uploads, and marks it `ready`. Then the post waits on the dashboard, video
visible, for a yes.

The model writes the hook and the caption inside the approved brief's allowed
claims; without a model the producer rotates a bank of lines that are known
to be true to the product. Either way the banned-word check runs in code.
"""
import json
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session as DBSession

from . import llm
from .brief import latest as latest_brief
from .clock import today
from .events import run
from .models import MkCreative, MkPost
from .settings import APP_ID, ensure_app, get_all

BASES = ["skills", "founders", "habits", "exam"]

# Known-true openings per base: (l1, l2, kick, vo_open[], goal_typed)
BANK: Dict[str, List[Dict[str, Any]]] = {
    "skills": [
        {"l1": "Two years.", "l2": "on the wall.", "kick": "guitar · camera · spanish · keyboard",
         "vo": ["The guitar on the wall. Two years.", "You bought it. You started. You never kept it.", "Talent was never the problem.", "You need twenty minutes tonight. And someone who asks."],
         "goal": "I've had a guitar on my wall for two years and never learned it. I can give 20 minutes every evening."},
        {"l1": "Lesson 3.", "l2": "since March.", "kick": "the app streak says 0",
         "vo": ["Lesson three. Since March.", "The app reminded you. You swiped it away.", "Reminders don't work. A partner who asks does.", "Twenty minutes tonight. Then tomorrow."],
         "goal": "I keep starting Spanish on an app and dropping it after a week. I can do 20 minutes after dinner."},
    ],
    "founders": [
        {"l1": "Ship it", "l2": "this week.", "kick": "— week eleven.",
         "vo": ["Ship it this week. You've said that for eleven weeks.", "Clients get deadlines. Your own thing gets someday.", "Invoices went out on time, though.", "You can ship for others. For yourself, there's no Friday."],
         "goal": "I want to launch my template store but client work eats every day. I can give one hour each morning."},
        {"l1": "Draft #7.", "l2": "Unposted.", "kick": "launch post · demo · pricing page",
         "vo": ["Draft number seven. Still unposted.", "You rewrite the launch post instead of launching.", "Thirty minutes a morning, one shipping task.", "By Saturday, something is live."],
         "goal": "I've rewritten my launch post seven times and never posted it. I can give 30 minutes before client calls."},
    ],
    "habits": [
        {"l1": "Tomorrow", "l2": "at six.", "kick": "said it last night · snoozed it this morning",
         "vo": ["Tomorrow at six. You said it last night.", "You snoozed it this morning. Again.", "The alarm was never the problem.", "One week, locked. Someone checks."],
         "goal": "I want to wake at 6 and read 20 pages before work. I set the alarm every night and snooze it every morning."},
        {"l1": "In bed", "l2": "by eleven.", "kick": "phone · one more episode · 1:40 am",
         "vo": ["In bed by eleven. That was the plan.", "One more episode. One forty.", "Willpower at midnight loses every time.", "A week with a plan. And a voice note each night."],
         "goal": "I want to be in bed by 11 every night. Right now it's 1:30 most nights because of my phone."},
    ],
    "exam": [
        {"l1": "Four hours", "l2": "a day.", "kick": "said it in January · it's March",
         "vo": ["Four hours a day. You said it in January.", "It's March. The syllabus hasn't moved.", "A timetable on day one, gone by day three.", "One week, locked. One task a day."],
         "goal": "My exam is in 9 weeks. I plan 4 hours a day and manage it twice a week. I need to be consistent."},
        {"l1": "Mock test", "l2": "every Sunday.", "kick": "last one: five Sundays ago",
         "vo": ["A mock test every Sunday. Last one, five Sundays ago.", "You revise what you like. You skip what scares you.", "A week that names the scary chapter first.", "Sunday, an honest report."],
         "goal": "I keep skipping the subjects I'm weak at. Exam in 10 weeks, I can study 3 hours a day."},
    ],
}

CAPTION_BANK = {
    "skills": "Two years of walking past it. One week with a plan, twenty minutes a night, and someone who asks. Try it free on feelivate.com — type the goal, see your week before you sign up.",
    "founders": "Clients get deadlines. Your own thing gets someday. One goal, a locked 7-day plan, one shipping task a morning. Free in early access on feelivate.com.",
    "habits": "The alarm was never the problem. A week you can't quietly soften, one task a day, a 60-second voice note at night. Free on feelivate.com.",
    "exam": "A timetable on day one, gone by Wednesday. Feelivate locks the week and asks every night how it went. Honest report on Sunday. Free on feelivate.com.",
}


def _pick_base(db: DBSession, d) -> str:
    """Rotate through the generable films, least recently used first."""
    recent = db.query(MkCreative).filter(MkCreative.app_id == APP_ID, MkCreative.created_by == "producer").order_by(MkCreative.id.desc()).limit(8).all()
    used = [c.audience for c in recent]
    for b in sorted(BASES, key=lambda x: (used.index(x) if x in used else -1)):
        if b not in used:
            return b
    # all used recently: the one used longest ago
    return sorted(BASES, key=lambda x: used.index(x) if x in used else -1, reverse=True)[0]


def _banned_hit(text: str, banned: List[str]) -> List[str]:
    low = (text or "").lower()
    return [b for b in banned if b and b.lower() in low]


def produce(db: DBSession, trigger: str = "schedule") -> Dict[str, Any]:
    with run(db, "producer", trigger) as r:
        s = get_all(db)
        app = ensure_app(db)
        d = today(db)
        date = d.isoformat()
        existing = db.query(MkCreative).filter(MkCreative.app_id == APP_ID, MkCreative.created_by == "producer", MkCreative.name.like(f"{date} ·%")).first()
        if existing and trigger == "schedule":
            r.skip(f"Today's video ({date}) already exists: #{existing.id} {existing.status}")
            return {"creative_id": existing.id, "skipped": True}

        brief = latest_brief(db)
        allowed = json.loads(brief.allowed_claims) if brief and brief.allowed_claims else []
        banned = json.loads(brief.banned_claims) if brief and brief.banned_claims else []
        base = _pick_base(db, d)
        n_prev = db.query(MkCreative).filter(MkCreative.created_by == "producer", MkCreative.audience == base).count()
        fallback = BANK[base][n_prev % len(BANK[base])]
        r.log(f"Base film: {base} (variant {n_prev + 1})")

        res = llm.ask(
            "You write today's short vertical ad film opening for Feelivate (AI accountability partner: one goal, a locked 7-day plan, "
            "one task a day by email, a 60-second voice note at night, an honest Sunday report; free in early access). The film's body is "
            "fixed; you write only the opening and the caption, for the audience given. Plain, direct, short. Use only the allowed claims; "
            "never the banned words; never imply anything about the viewer's mental health; no guarantees. Reply as JSON: "
            '{"hook": {"l1": "≤3 words", "l2": "≤4 words", "kick": "≤8 words, lowercase, dots between items"}, '
            '"vo_open": ["4 short voice-over lines, ≤9 words each, the 4th ends on the need for a partner who asks"], '
            '"goal_typed": "the goal typed in the demo, first person, ≤30 words", '
            '"caption_instagram": "≤ 300 chars, ends with: Free on feelivate.com", "caption_facebook": "≤ 400 chars, ends with: Free on feelivate.com"}\n'
            + json.dumps({"audience": base, "example_opening": fallback, "allowed_claims": allowed, "banned": banned,
                          "recent_openings": [c.hook for c in db.query(MkCreative).filter(MkCreative.created_by == "producer").order_by(MkCreative.id.desc()).limit(6).all()]}),
            model=str(s["llm_model"]), max_output_tokens=700, temperature=0.8,
        )
        r.usage(res)
        hook, vo, goal, cap_ig, cap_fb = None, None, None, None, None
        if res and isinstance(res.get("hook"), dict) and isinstance(res.get("vo_open"), list):
            h = res["hook"]
            hook = {"l1": str(h.get("l1", ""))[:30], "l2": str(h.get("l2", ""))[:40], "kick": str(h.get("kick", ""))[:70]}
            vo = [str(x)[:90] for x in res["vo_open"][:4] if x]
            goal = str(res.get("goal_typed") or "")[:300]
            cap_ig = str(res.get("caption_instagram") or "")[:600]
            cap_fb = str(res.get("caption_facebook") or "")[:800]
            text = " ".join([hook["l1"], hook["l2"], hook["kick"], *vo, goal, cap_ig, cap_fb])
            hit = _banned_hit(text, banned)
            if hit or not hook["l1"] or len(vo) < 3 or len(cap_ig) < 40:
                r.warn(f"Model opening rejected ({'banned: ' + ', '.join(hit) if hit else 'incomplete'}); using the bank")
                hook = None
            else:
                r.log("Opening and captions written by the model inside the allowed claims")
        if hook is None:
            hook = {"l1": fallback["l1"], "l2": fallback["l2"], "kick": fallback["kick"]}
            vo, goal = fallback["vo"], fallback["goal"]
            cap_ig = cap_fb = CAPTION_BANK[base]
            r.log("Opening and caption from the bank (model unavailable or rejected)")

        name = f"{date} · {base} · {hook['l1']} {hook['l2']}".strip()
        creative = MkCreative(
            app_id=APP_ID, name=name[:120], type="video", audience=base, angle="daily post", status="brief", rights_ok=True,
            created_by="producer", hook=f"{hook['l1']} {hook['l2']} — {hook['kick']}",
            brief_json=json.dumps({
                "base": base, "name": f"{date}-{base}", "date": date,
                "overrides": {"io.hook": hook, "flow.prompt": goal, "vo_open": vo},
                "post": {"instagram": cap_ig, "facebook": cap_fb, "hashtags": s["post_hashtags"]},
                "ad": {"primary_text": cap_fb[:125] if cap_fb else "", "headline": "Build my first week free", "cta": "SIGN_UP",
                       "link": f"{app.url}/?utm_source=meta&utm_medium=organic&utm_campaign=daily-{date}"},
                "allowed_claims": allowed,
            }, ensure_ascii=False),
        )
        db.add(creative)
        db.flush()
        platforms = [p.strip() for p in str(s["post_platforms"]).split(",") if p.strip()]
        for p in platforms:
            cap = cap_ig if p == "instagram" else cap_fb
            db.add(MkPost(app_id=APP_ID, creative_id=creative.id, date=date, platform=p, caption=cap or "", hashtags=s["post_hashtags"], status="drafted"))
        db.commit()
        r.decision(f"Today's video #{creative.id}: {name} — brief ready for the render worker; posts drafted for {', '.join(platforms)}",
                   {"creative_id": creative.id, "hook": hook, "vo_open": vo})
        r.summary = f"#{creative.id} {name} → waiting for render"
        return {"creative_id": creative.id, "base": base, "platforms": platforms}
    return {"creative_id": None}


_MEDIA_WORDS = {"video": "a short vertical video (posted as a Reel)", "image": "a single image post", "carousel": "a swipeable carousel of images",
                "story": "a 24-hour story"}

_style: Dict[str, Any] = {"at": 0.0, "caps": []}


def recent_captions(limit: int = 4) -> List[str]:
    """The account's own latest Instagram captions, as style examples for the model
    (so new captions read like the ones already on the page). Cached an hour; empty
    when the Page token is not set or Meta does not answer."""
    import time as _t
    if _t.time() - _style["at"] < 3600:
        return list(_style["caps"])[:limit]
    caps: List[str] = []
    try:
        from . import meta_api
        if meta_api.page_configured():
            for m in meta_api.page_client().instagram_recent(limit=8):
                c = (m.get("caption") or "").strip()
                if len(c) > 40:
                    caps.append(c[:700])
    except Exception:
        caps = []
    _style["at"], _style["caps"] = _t.time(), caps
    return caps[:limit]


STYLE_EXAMPLE = (
    '"After work." You\'ve said it every evening since January.\n'
    "Standup. Reviews. A client call. The commute.\n"
    "8:30 pm. Nothing left.\n"
    "At work, someone checks. For your goal, nobody.\n"
    "Feelivate changes that.\n"
    "Say what you want. It builds a week that fits your real calendar, 45 minutes a night, and locks it. "
    "One task a night. A voice note before bed. On Sunday, the honest report, and next week built from it.\n"
    "After work. Not someday. Tonight.\n"
    "Free in early access. No credit card. Link in bio. #careergrowth #systemdesign #upskilling #softwareengineer #worklifebalance"
)
STYLE_EXAMPLE_KEYWORDS = "[ software engineer career growth, upskilling after work, tech job switch prep, system design routine, working professionals India, time management for developers, productivity app, daily accountability, evening routine ]"
DEFAULT_KEYWORDS = "[ accountability app, daily goals, 7 day plan, build a habit, stay consistent, productivity app India, one task a day, honest weekly report, feelivate ]"
CLOSE_IG = "Free in early access. No credit card. Link in bio."
CLOSE_FB = "Free in early access. No credit card. feelivate.com"


def _clean_phrases(raw: Any, banned: List[str], limit: int = 12) -> str:
    """The search-keyword block under the caption: '[ phrase, phrase, … ]' — plain words,
    no hashtags, de-duplicated, no banned words, 12 at most."""
    items: List[str] = []
    if isinstance(raw, str):
        raw = raw.strip().strip("[]").split(",")
    for k in raw or []:
        t = " ".join(str(k).replace("#", " ").split()).strip(" ,.;").lower()
        if 2 < len(t) <= 60 and t not in items and not _banned_hit(t, banned):
            items.append(t)
        if len(items) >= limit:
            break
    return f"[ {', '.join(items)} ]" if items else ""


def _with_close(caption: str, close: str, tags: str) -> str:
    """Make sure the caption ends with the closing line and the inline hashtags, once."""
    body = (caption or "").strip()
    lines = [ln.rstrip() for ln in body.split("\n")]
    # drop a closing line the model already wrote (any variant) and any trailing hashtag-only lines
    while lines and (lines[-1].lower().startswith("free in early access") or lines[-1].lower().startswith("free on feelivate")
                     or (lines[-1].strip() and all(w.startswith("#") for w in lines[-1].split()))):
        lines.pop()
    last = f"{close} {tags}".strip()
    return ("\n".join(lines).strip() + "\n" + last).strip()


def _clean_keywords(raw: Any, banned: List[str], limit: int = 15) -> str:
    """A tidy hashtag line: lowercase, unique, no banned words, 15 at most."""
    items: List[str] = []
    if isinstance(raw, str):
        raw = raw.replace(",", " ").split()
    for k in raw or []:
        t = str(k).strip().lstrip("#").lower().replace(" ", "")
        t = "".join(ch for ch in t if ch.isalnum() or ch == "_")
        if 2 < len(t) <= 40 and t not in items and not _banned_hit(t, banned):
            items.append(t)
        if len(items) >= limit:
            break
    return " ".join("#" + t for t in items)


def captions_for(db: DBSession, title: str, note: str, audience: str, r=None, media: str = "video",
                 images: Optional[List[bytes]] = None) -> Dict[str, str]:
    """Caption + keyword line for a file the owner supplied (video, image, carousel). The model
    LOOKS at the file first — the image(s), or stills taken through the video — says what it
    sees, and writes from that, inside the allowed claims and in the voice of the page's own
    recent posts. The title/note only add context. Without a model (or on a banned word) the
    audience bank is used. Keywords are the hashtags under the caption — broad-reach plus
    niche — for the owner to review. Stories carry no caption, so they get an empty one."""
    s = get_all(db)
    if media == "story":
        return {"instagram": "", "facebook": "", "keywords": "", "seen": ""}
    brief = latest_brief(db)
    allowed = json.loads(brief.allowed_claims) if brief and brief.allowed_claims else []
    banned = json.loads(brief.banned_claims) if brief and brief.banned_claims else []
    base = audience if audience in CAPTION_BANK else "habits"
    fallback = CAPTION_BANK[base]
    default_tags = str(s.get("post_hashtags") or "")
    what = _MEDIA_WORDS.get(media, _MEDIA_WORDS["video"])
    examples = recent_captions()
    images = [b for b in (images or []) if b][:6]
    if images:
        looking = (f"Attached: {len(images)} stills from the video, in order (first = opening)." if media == "video"
                   else f"Attached: the image{'s' if len(images) > 1 else ''} that will be posted" + (" (carousel, in order)." if len(images) > 1 else "."))
        looking += (" LOOK FIRST. Describe to yourself what is literally there — the person, the room, the phone or laptop screen, "
                    "any words on screen, the mood — and write the caption from THAT. Never describe something that is not visible. "
                    "The file name and note below are only hints; if they disagree with what you see, trust what you see.")
    else:
        looking = "No picture is attached; write from the title and note."
    res = llm.ask(
        f"You write social captions for Feelivate's own Instagram and Facebook Page. This one is for {what}. {looking}\n"
        "Feelivate: an AI accountability partner — you type one goal, it builds a 7-day plan that fits your real calendar and "
        "locks it, sends one task a day by email, asks for a 60-second voice note at night, and writes an honest report on Sunday "
        "with next week built from it. Free in early access, no credit card.\n"
        "THE FORMAT that gets reach on this page (follow it exactly):\n"
        "  1. The body: 6–9 very short lines, each its own line. A true, specific moment taken from what you SEE opens it "
        "(a quoted phrase the viewer would say works well). Two or three lines of the situation, concrete nouns, times of day. "
        "Then the turn: 'At work, someone checks. For your goal, nobody.' style — someone checks / nobody checks. Then "
        "'Feelivate changes that.' and 2–3 lines on what it does (the week, one task a night, the voice note, the Sunday report). "
        "A last short punch line ('After work. Not someday. Tonight.').\n"
        "  2. Do NOT write the closing line or the hashtags — the code adds 'Free in early access. No credit card. Link in bio.' "
        "plus your hashtags after the body.\n"
        "Plain words, short sentences, no emojis, no exclamation marks, no guarantees, nothing about the viewer's mental health, "
        "only the allowed claims, never the banned words. Match the voice of the example and of the page's recent captions.\n"
        "Example of the exact voice and shape (a different video — do not copy its lines):\n" + STYLE_EXAMPLE + "\n" + STYLE_EXAMPLE_KEYWORDS + "\n"
        "hashtags: 4–6 for reach — mostly the audience's own big tags (career, study, fitness, habits…) plus one or two specific "
        "to the scene; lowercase, no spaces, no banned words. NOT 'feelivate'.\n"
        "keywords: 8–12 SEARCH PHRASES (2–5 plain words each, not hashtags) that this audience would type — the goal, the job or "
        "stage of life, the routine, the place (India when it fits), 'productivity app', 'daily accountability' — these go in "
        "square brackets under the caption.\n"
        "Reply as JSON {\"what_i_see\": \"one plain sentence on what is literally in the picture(s)\", "
        "\"audience\": \"one of students | pro | fitness | skills | founders | habits | exam | general\", "
        "\"caption_instagram\": \"the body only, lines separated by \\n, ≤600 chars\", "
        "\"caption_facebook\": \"same body, may be a little fuller, ≤700 chars\", "
        "\"hashtags\": [\"careergrowth\", \"...\"], \"keywords\": [\"software engineer career growth\", \"...\"]}\n"
        + json.dumps({"file_name": title, "owner_note": note, "media": media,
                      "audience": (audience if audience and audience != "auto" else "decide from the picture"),
                      "allowed_claims": allowed, "banned": banned, "recent_captions_for_voice": examples}, ensure_ascii=False),
        model=str(s["llm_model"]), max_output_tokens=1000, temperature=0.7, images=images or None,
    )
    if r:
        r.usage(res)
    ig = str((res or {}).get("caption_instagram") or "")[:900]
    fb = str((res or {}).get("caption_facebook") or "")[:1000]
    seen = str((res or {}).get("what_i_see") or "")[:300]
    aud = str((res or {}).get("audience") or "").strip().lower()
    aud = aud if aud in ("students", "pro", "fitness", "skills", "founders", "habits", "exam", "general") else ""
    tags = _clean_keywords((res or {}).get("hashtags"), banned, limit=6)
    if len(tags.split()) < 3:
        tags = _clean_keywords(default_tags, banned, limit=6) or default_tags
    block = _clean_phrases((res or {}).get("keywords"), banned)
    if len(block.split(",")) < 4:
        block = DEFAULT_KEYWORDS
    if len(ig) < 40 or len(fb) < 40 or _banned_hit(ig + " " + fb + " " + block, banned):
        ig = fb = (note.strip()[:300] + ("\n\n" if note.strip() else "") + fallback) if note and len(note.strip()) > 20 else fallback
        block = DEFAULT_KEYWORDS
        seen = seen or ""
    ig = _with_close(ig, CLOSE_IG, tags)
    fb = _with_close(fb, CLOSE_FB, tags)
    return {"instagram": ig, "facebook": fb, "keywords": block, "seen": seen, "audience": aud}
