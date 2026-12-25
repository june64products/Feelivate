"""The agents' own database connection.

  MK_DATABASE_URL  — the agents' database (Supabase Postgres). All mk_* tables live here.
  DATABASE_URL     — the product's database; read only through product.py (users, sessions)
                     for the one-time backfill. When MK_DATABASE_URL is unset the agents
                     share the product's database, as they did at first.
  neither          — SQLite, for local runs and tests.
"""
import os
from typing import Generator, Optional
from urllib.parse import urlsplit

from loguru import logger
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, declarative_base, sessionmaker

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass


def _clean(url: str) -> str:
    """Northflank/Heroku/Supabase style fixes: postgres:// scheme, multi-host URLs, sslmode."""
    url = (url or "").strip()
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    if "@" in url and "/" in url.split("@")[-1]:
        prefix, remainder = url.split("@", 1)
        address, path = remainder.split("/", 1)
        if "," in address:
            url = f"{prefix}@{address.split(',')[0]}/{path}"
    if url.startswith("postgresql") and "sslmode=" not in url:
        url += ("&" if "?" in url else "?") + "sslmode=require"
    return url


def _engine(url: str, size: int = 3) -> Engine:
    if url.startswith("sqlite"):
        return create_engine(url, pool_pre_ping=True, connect_args={"check_same_thread": False})
    return create_engine(url, pool_pre_ping=True, pool_size=size, max_overflow=4, pool_recycle=900,
                         connect_args={"connect_timeout": 10})


PRODUCT_DATABASE_URL = _clean(os.getenv("DATABASE_URL") or "")
DATABASE_URL = _clean(os.getenv("MK_DATABASE_URL") or "") or PRODUCT_DATABASE_URL
if not DATABASE_URL:
    logger.warning("[Agents] MK_DATABASE_URL / DATABASE_URL not set — using local sqlite agents.db")
    DATABASE_URL = "sqlite:///./agents.db"

engine = _engine(DATABASE_URL)
# the product's tables, when they live somewhere else
product_engine: Engine = engine if (not PRODUCT_DATABASE_URL or PRODUCT_DATABASE_URL == DATABASE_URL) else _engine(PRODUCT_DATABASE_URL, size=1)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def db_target() -> dict:
    """Where the agents' data lives, without secrets (for /health and the dashboard)."""
    host = urlsplit(DATABASE_URL).hostname or ""
    kind = "sqlite" if DATABASE_URL.startswith("sqlite") else ("supabase" if "supabase" in host else "postgres")
    return {"kind": kind, "host": host, "separate_from_product": product_engine is not engine}


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_tables() -> None:
    from . import models  # noqa: F401  — registers the mk_ tables
    Base.metadata.create_all(bind=engine)
    # create_all never alters an existing table; the few columns added later go here.
    from sqlalchemy import text
    adds = [("mk_posts", "scheduled_at", "TIMESTAMP"), ("mk_posts", "format", "VARCHAR"), ("mk_media", "url", "VARCHAR")]
    with engine.begin() as con:
        for table, col, typ in adds:
            try:
                if DATABASE_URL.startswith("sqlite"):
                    cols = [r[1] for r in con.execute(text(f"PRAGMA table_info({table})")).fetchall()]
                    if col not in cols:
                        con.execute(text(f"ALTER TABLE {table} ADD COLUMN {col} {typ}"))
                else:
                    con.execute(text(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {col} {typ}"))
            except Exception as e:
                logger.warning(f"[Agents] migration {table}.{col} skipped: {e}")
