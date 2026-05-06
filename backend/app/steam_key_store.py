"""Steam Web API key: в БД (таблица app_secrets) или STEAM_WEB_API_KEY в окружении."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import AppSecret

STEAM_SECRET_KEY = "steam_web_api_key"


def _key_hint(value: str | None) -> str | None:
    if not value:
        return None
    v = value.strip()
    if len(v) <= 4:
        return "****"
    return f"…{v[-4:]}"


def get_steam_web_api_key(db: Session | None) -> str | None:
    """Сначала значение из БД, иначе переменная окружения."""
    if db is not None:
        row = db.get(AppSecret, STEAM_SECRET_KEY)
        if row is not None and row.value and row.value.strip():
            return row.value.strip()
    env = get_settings().steam_web_api_key
    return env.strip() if env else None


def steam_key_status(db: Session) -> dict:
    """Метаданные для админки (полный ключ не отдаём)."""
    row = db.get(AppSecret, STEAM_SECRET_KEY)
    has_db_row = row is not None and bool(row.value and row.value.strip())
    effective = get_steam_web_api_key(db)
    if has_db_row:
        source = "database"
    elif effective:
        source = "environment"
    else:
        source = "none"

    return {
        "configured": effective is not None,
        "source": source,
        "keyHint": _key_hint(effective),
        "hasDatabaseRow": has_db_row,
    }


def set_steam_web_api_key(db: Session, *, plain_key: str | None) -> None:
    """Сохранить ключ в БД или удалить строку."""
    row = db.get(AppSecret, STEAM_SECRET_KEY)
    if not plain_key or not plain_key.strip():
        if row is not None:
            db.delete(row)
        db.commit()
        return
    v = plain_key.strip()
    if row is None:
        row = AppSecret(key=STEAM_SECRET_KEY, value=v)
        db.add(row)
    else:
        row.value = v
    db.commit()
