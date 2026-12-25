"""
Marketing agents for Feelivate — the "developer plan" of 23 December 2026, built.

A small team that watches the Meta/Instagram ads every day, checks that the
numbers can be trusted, labels each ad, writes a one-page report, and proposes
changes. Nothing changes in Meta without a saved yes from a named person, and
even then only the Ads runner (plain code, the only part that may hold the
write token) touches live ads.

Three rules that must never break, in code and not in prompts:
  1. AI agents only read and suggest. They never see the Meta write token.
  2. Every ad change is one row in mk_proposals and needs a saved yes.
  3. Spending limits live in the database and in Meta, never in a prompt.

Layout
  models.py     the mk_* tables (shared memory for all agents)
  settings.py   limits and rules, stored in the DB with env defaults
  llm.py        Claude (Anthropic SDK), with a plain-text fallback when no key works
  meta_api.py   Meta Marketing API: a read client and a write client
  events.py     agent_runs / agent_events — what the dashboard shows live
  collector.py  (code) pulls 7 days of ad results + app sign-ups
  checker.py    (code + AI explains) can the numbers be trusted today?
  analyst.py    labels each ad working / not working / too early
  manager.py    the daily report, proposals that need a yes, the email
  scout.py      weekly: what do others do? ideas with a source link
  planner.py    weekly: one test to run next + a brief for the next video
  runner.py     (code) performs approved proposals, with every check
  pipeline.py   the daily and weekly runs, idempotent per day
  api.py        the dashboard API
  scheduler.py  cron registration on this service's APScheduler

A standalone service: dashboard at /, API at /api (see main.py). Reads the product database; writes only mk_* tables.
Everything here is wrapped so that a failure in the agency can never take the
product down with it.
"""
