from __future__ import annotations

from collections.abc import Generator

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings
from app.models import Base

_engine = None
_SessionLocal: sessionmaker[Session] | None = None


def init_engine() -> None:
    global _engine, _SessionLocal
    if _engine is not None:
        return
    settings = get_settings()
    url = settings.sqlalchemy_url
    if not url:
        return
    _engine = create_engine(url, pool_pre_ping=True)
    _SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=_engine)


def get_engine():
    if _engine is None:
        init_engine()
    return _engine


def get_session_local() -> sessionmaker[Session]:
    settings = get_settings()
    if not settings.database_url:
        raise RuntimeError("DATABASE_URL is not set")
    if _SessionLocal is None:
        init_engine()
    if _SessionLocal is None:
        raise RuntimeError("database engine failed to initialize")
    return _SessionLocal


def get_db() -> Generator[Session, None, None]:
    settings = get_settings()
    if not settings.database_url:
        raise HTTPException(status_code=503, detail="database not configured")
    SessionLocal = get_session_local()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def create_all_metadata() -> None:
    eng = get_engine()
    if eng is None:
        return
    Base.metadata.create_all(bind=eng)
