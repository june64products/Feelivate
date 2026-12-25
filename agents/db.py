"""The agents' own database connection. Same Postgres as the product (DATABASE_URL),
own engine, own metadata; the only product tables it touches are read through
product.py. SQLite when DATABASE_URL is unset, for local runs and tests."""
import os
from typing import Generator

from loguru import logger
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, declarative_base, sessionmaker

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass


def _clean(url: str) -> str:
    """Northflank/Heroku style fixes: postgres:// scheme, multi-host URLs, sslmode."""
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


DATABASE_URL = os.getenv("DATABASE_URL") or ""
if not DATABASE_URL:
    logger.warning("[Agents] DATABASE_URL not set — using local sqlite agents.db")
    DATABASE_URL = "sqlite:///./agents.db"
else:
    DATABASE_URL = _clean(DATABASE_URL)

_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, pool_pre_ping=True, connect_args=_args,
                       **({} if DATABASE_URL.startswith("sqlite") else {"pool_size": 3, "max_overflow": 4, "pool_recycle": 1800}))
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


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
    adds = [("mk_posts", "scheduled_at", "TIMESTAMP"), ("mk_posts", "format", "VARCHAR")]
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
