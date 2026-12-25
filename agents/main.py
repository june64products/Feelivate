"""Feelivate marketing agents — a standalone service.

    uvicorn agents.main:app --host 0.0.0.0 --port 8000   (from the repo root)

Dashboard at /, API at /api. Reads the product's database (DATABASE_URL) and
writes only its own mk_* tables. Scheduling runs here on APScheduler; nothing
in the product process knows these agents exist.
"""
import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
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


@asynccontextmanager
async def lifespan(app: FastAPI):
    from concurrent.futures import ThreadPoolExecutor
    asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor(max_workers=8, thread_name_prefix="agents"))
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
        if _scheduler and os.getenv("MK_SCHEDULER", "1") != "0":
            _scheduler.start()
            logger.info("[Agents] scheduler started")
    except Exception as e:
        logger.error(f"[Agents] startup problem: {e}")
    yield
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)


app = FastAPI(title="Feelivate marketing agents", version="1.0.0", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json")
app.include_router(router)


@app.get("/agency", include_in_schema=False)
@app.get("/agency/", include_in_schema=False)
def _old_path():
    return RedirectResponse("/", status_code=307)


if STATIC.exists():
    app.mount("/", StaticFiles(directory=str(STATIC), html=True), name="dashboard")
else:  # pragma: no cover
    logger.warning(f"[Agents] dashboard not built ({STATIC} missing) — API only")
