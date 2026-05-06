from __future__ import annotations

from fastapi import APIRouter, Response
from sqlalchemy import text

from app.config import get_settings
from app.db import get_engine, init_engine

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
def ready(response: Response) -> dict[str, str]:
    settings = get_settings()
    if not settings.database_url:
        response.status_code = 503
        return {"status": "not_ready", "reason": "no_database"}
    init_engine()
    eng = get_engine()
    if eng is None:
        response.status_code = 503
        return {"status": "not_ready", "reason": "database_unavailable"}
    try:
        with eng.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        response.status_code = 503
        return {"status": "not_ready", "reason": "database_unreachable"}
    return {"status": "ready"}
