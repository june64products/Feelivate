"""Feelivate marketing agents — a standalone service.

    uvicorn agents.main:app --host 0.0.0.0 --port 8000   (from the repo root)

Dashboard at /, API at /api. Reads the product's database (DATABASE_URL) and
writes only its own mk_* tables. Scheduling runs on APScheduler.

Two ways to run it: on its own (this file's lifespan), or mounted inside the
product API at /agency — the product calls startup()/shutdown() from its own
lifespan and mounts `app`. Same code, same dashboard, one container.
"""
import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from loguru import logger

from . import attribution, brief
from .api import router
from .db import SessionLocal, init_tables
from .scheduler import register
from .settings import ensure_app

STATIC = Path(__file__).with_name("static")

try:
    from apscheduler.schedulers.background import BackgroundScheduler
    _scheduler = BackgroundScheduler(timezone="UTC")
except Exception:  # pragma: no cover
    _scheduler = None


def startup() -> None:
    """Tables, the Feelivate row, the brief, the one-time backfill, the cron jobs. Safe to call
    from this service's own lifespan or from the product's when the agents run inside it."""
    from . import storage
    if storage.configured():
        import threading
        threading.Thread(target=storage.ensure_bucket, daemon=True, name="agents-storage-bucket").start()
    try:
        init_tables()
        db = SessionLocal()
        try:
            app_row = ensure_app(db)
            if brief.seed(db):
                logger.info("[Agents] app brief seeded (v1, awaiting approval)")
            n = attribution.backfill(db)
            if n:
                logger.info(f"[Agents] sign-up rows backfilled: {n}")
            tz = app_row.time_zone or "Asia/Kolkata"
        finally:
            db.close()
        register(_scheduler, tz)
        if _scheduler and os.getenv("MK_SCHEDULER", "1") != "0" and not _scheduler.running:
            _scheduler.start()
            logger.info("[Agents] scheduler started")
        _first_fetch()
    except Exception as e:
        logger.error(f"[Agents] startup problem: {str(e).splitlines()[0][:300]}")


def _first_fetch() -> None:
    """Nothing pulled from Meta yet but the read token is there: fetch now in the
    background instead of waiting for the 06:30 run, so the dashboard is not empty."""
    if os.getenv("MK_FIRST_FETCH", "1") == "0":
        return
    from . import meta_api, pipeline
    from .models import MkAd
    if not meta_api.read_configured():
        return
    db = SessionLocal()
    try:
        have = db.query(MkAd).count()
    finally:
        db.close()
    if have:
        return
    import threading
    threading.Thread(target=pipeline.refresh, args=("first-boot",), daemon=True, name="agents-first-fetch").start()
    logger.info("[Agents] first Meta fetch started (collector → checker → analyst)")


def shutdown() -> None:
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)


@asynccontextmanager
async def lifespan(app: FastAPI):
    from concurrent.futures import ThreadPoolExecutor
    asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor(max_workers=8, thread_name_prefix="agents"))
    startup()
    yield
    shutdown()


app = FastAPI(title="Feelivate marketing agents", version="1.0.0", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json")
app.include_router(router)


if STATIC.exists():
    app.mount("/", StaticFiles(directory=str(STATIC), html=True), name="dashboard")
else:  # pragma: no cover
    logger.warning(f"[Agents] dashboard not built ({STATIC} missing) — API only")
