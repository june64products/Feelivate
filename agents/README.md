# Feelivate marketing agents

A separate service: folder `agents/`, branch `agents`, one name everywhere. It reads the
product's Postgres and writes only its own `mk_*` tables. The product knows nothing
about it except one small module (`app/marketing_source.py`) that records where a
sign-up came from.

Built from the "Marketing agents: developer plan" (v1, 23 Dec 2026).

## Two departments, one team

**Ads** — spends money only after a yes.
- Collector (code): pulls 7 days of Meta results and the app's sign-ups. 06:30.
- Tracking checker: are the numbers true? Meta's count vs the app's. 06:45.
- Analyst: labels each ad working / not working / too early, by rules; the model writes the reason. 07:00.
- Manager: the one-page report (MONEY · RESULTS · ADS · DONE · NEEDS A YES), emailed; change requests. 07:20.
- Ads runner (code): does approved work in Meta. The only holder of the write token.

**Posting** — one new video a day, posted after a yes.
- Video producer: a new opening, voice-over lines and captions for one of the generable films. 05:30.
- Render worker (`tools/video/worker.py`, on a Mac): renders the brief, uploads it, reports the URL.
- Publisher (code): Facebook Page video + Instagram Reel. The only holder of the Page token.

**Shared** — Trend scout (ideas with a source link) and Creative planner (one ad test a week), Mondays.

Three rules in code, never in prompts: agents only read and suggest; every change is one
row in `mk_proposals` / `mk_posts` with a saved yes from a named approver; limits live in
the database and in Meta. `MK_RUNNER_MODE` and `MK_PUBLISH_MODE` default to `dry`.

## Run

```
pip install -r agents/requirements.txt
(cd agents/dashboard && npm install && npm run build)        # → agents/static/
DATABASE_URL=… MK_DASHBOARD_PASSPHRASE=… uvicorn agents.main:app --port 8012   # from the repo root
```
Dashboard at `/`, API at `/api`, docs at `/api/docs`.

## Deploy (Northflank, a second service)

Branch `agents` · Dockerfile `agents/Dockerfile` · build context `agents` · port 8000.
Environment: `MK_DATABASE_URL` (the agents' own Postgres — Supabase, session pooler URI; all `mk_*`
tables live there and the product writes `mk_signups` into it too), `DATABASE_URL` (the product's, read
only for the one-time backfill; without `MK_DATABASE_URL` the agents share it), `SUPABASE_URL` +
`SUPABASE_SERVICE_KEY` (+ `MK_MEDIA_BUCKET`, default `agents-media`: dropped videos/images go to that
public bucket instead of the database), `MK_DASHBOARD_PASSPHRASE`, `MK_APPROVERS=Aman,Shubham`,
`MK_REPORT_EMAILS`, `RESEND_API_KEY`, `FROM_EMAIL`, `MK_ANTHROPIC_API_KEY` (Claude; the model is
`claude-opus-5` for every agent, `MK_LLM_MODEL` / `MK_LLM_MODEL_PRO` change it),
`META_READ_TOKEN`, `META_AD_ACCOUNT_ID`, `META_PIXEL_ID`, `META_PAGE_ID`; later `META_PAGE_TOKEN`,
`META_IG_USER_ID`, `MK_PUBLISH_MODE=live`; after the agency handover `META_WRITE_TOKEN`, `MK_RUNNER_MODE=live`.
`MK_DASHBOARD_URL` = the service's own URL, for the link in the emailed report.

## Tests

`agents_e2e.py` in the session notes drives the whole thing on SQLite with no tokens:
sign-up attribution, the daily cycle, proposals, dry-run execution, STOP ALL ADS, the weekly
cycle, the producer, the render report, approving a post, dry-run publishing.
