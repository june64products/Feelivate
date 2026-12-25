"""Supabase Storage for the files the owner drops (videos, images).

Configured with SUPABASE_URL + SUPABASE_SERVICE_KEY (the service_role / secret key;
never shipped to the dashboard). Files go into one PUBLIC bucket (MK_MEDIA_BUCKET,
default agents-media) so Meta can fetch them and the dashboard can play them;
the object names are unguessable uuids. Without these variables the files stay
in the database as before.
"""
import os
from typing import Optional

import requests
from loguru import logger

TIMEOUT = 120


def url() -> str:
    return (os.getenv("SUPABASE_URL") or "").rstrip("/")


def key() -> str:
    return os.getenv("SUPABASE_SERVICE_KEY") or os.getenv("SUPABASE_SERVICE_ROLE_KEY") or ""


def bucket() -> str:
    return os.getenv("MK_MEDIA_BUCKET") or "agents-media"


def configured() -> bool:
    return bool(url()) and bool(key())


def _headers(extra: Optional[dict] = None) -> dict:
    h = {"apikey": key(), "Authorization": f"Bearer {key()}"}
    if extra:
        h.update(extra)
    return h


def public_url(path: str) -> str:
    return f"{url()}/storage/v1/object/public/{bucket()}/{path}"


def path_of(public: str) -> Optional[str]:
    marker = f"/storage/v1/object/public/{bucket()}/"
    return public.split(marker, 1)[1] if marker in (public or "") else None


def ensure_bucket() -> bool:
    """Create the public bucket once; fine when it already exists. Never raises."""
    if not configured():
        return False
    try:
        r = requests.post(f"{url()}/storage/v1/bucket", json={"id": bucket(), "name": bucket(), "public": True},
                          headers=_headers(), timeout=30)
        if r.status_code in (200, 201):
            logger.info(f"[Agents] storage bucket '{bucket()}' created")
            return True
        if r.status_code in (400, 409) and "exist" in r.text.lower():
            return True
        logger.warning(f"[Agents] storage bucket check: HTTP {r.status_code} {r.text[:160]}")
        return r.status_code < 500
    except Exception as e:
        logger.warning(f"[Agents] storage bucket check failed: {e}")
        return False


def upload(path: str, data: bytes, mime: str) -> str:
    """Put one object (overwriting) and return its public URL. Raises on failure."""
    r = requests.post(f"{url()}/storage/v1/object/{bucket()}/{path}", data=data,
                      headers=_headers({"Content-Type": mime or "application/octet-stream", "x-upsert": "true",
                                        "Cache-Control": "public, max-age=31536000, immutable"}),
                      timeout=TIMEOUT)
    if r.status_code >= 400:
        raise RuntimeError(f"storage upload failed: HTTP {r.status_code} {r.text[:200]}")
    return public_url(path)


def delete(path: str) -> bool:
    try:
        r = requests.delete(f"{url()}/storage/v1/object/{bucket()}/{path}", headers=_headers(), timeout=30)
        return r.status_code < 400 or r.status_code == 404
    except Exception as e:
        logger.warning(f"[Agents] storage delete failed: {e}")
        return False
