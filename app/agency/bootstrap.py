"""Wires the agency into the product API without ever being able to break it.

    install(app)        at import time: the /agency/api router and the dashboard files
    on_startup(sched)   in the lifespan: tables, the Feelivate row, the brief, the backfill, the cron jobs

Both swallow their own errors and log them.
"""
from pathlib import Path

from loguru import logger

STATIC_DIR = Path(__file__).with_name("static")


def install(app) -> None:
    try:
        from .api import router
        app.include_router(router)
        if STATIC_DIR.exists():
            from fastapi.staticfiles import StaticFiles
            app.mount("/agency", StaticFiles(directory=str(STATIC_DIR), html=True), name="agency-dashboard")
        else:
            logger.warning(f"[Agency] dashboard not built ({STATIC_DIR} missing) — API only")
        logger.info("[Agency] installed at /agency")
    except Exception as e:
        logger.error(f"[Agency] install failed: {e}")


def on_startup(scheduler) -> None:
    try:
        from ..database import Base, SessionLocal, engine
        from . import attribution, brief, models  # noqa: F401  (registers the mk_ tables)
        from .settings import ensure_app
        from .scheduler import register

        mk_tables = [t for name, t in Base.metadata.tables.items() if name.startswith("mk_")]
        Base.metadata.create_all(bind=engine, tables=mk_tables)
        db = SessionLocal()
        try:
            app_row = ensure_app(db)
            if brief.seed(db):
                logger.info("[Agency] app brief seeded (v1, awaiting approval)")
            n = attribution.backfill(db)
            if n:
                logger.info(f"[Agency] sign-up rows backfilled: {n}")
            tz = app_row.time_zone or "Asia/Kolkata"
        finally:
            db.close()
        register(scheduler, tz)
    except Exception as e:
        logger.error(f"[Agency] startup failed: {e}")
