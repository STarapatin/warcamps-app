from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import User, UserSession


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def create_session_for_user(
    db: Session,
    *,
    user_id: UUID,
    ttl_days: int = 30,
) -> tuple[str, datetime]:
    raw = new_session_token()
    token_hash = hash_token(raw)
    expires_at = datetime.now(UTC) + timedelta(days=ttl_days)
    row = UserSession(
        user_id=user_id,
        token_hash=token_hash,
        expires_at=expires_at,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return raw, expires_at


def get_user_by_session_token(db: Session, raw_token: str | None) -> User | None:
    if not raw_token:
        return None
    th = hash_token(raw_token)
    now = datetime.now(UTC)
    stmt = (
        select(UserSession, User)
        .join(User, UserSession.user_id == User.id)
        .where(UserSession.token_hash == th, UserSession.expires_at > now)
        .limit(1)
    )
    row = db.execute(stmt).first()
    if not row:
        return None
    return row[1]


def delete_session_by_token(db: Session, raw_token: str | None) -> None:
    if not raw_token:
        return
    th = hash_token(raw_token)
    db.execute(delete(UserSession).where(UserSession.token_hash == th))
    db.commit()


def delete_all_sessions_for_user(db: Session, user_id: UUID) -> None:
    """Сброс всех сессий пользователя (бан, модерация)."""
    db.execute(delete(UserSession).where(UserSession.user_id == user_id))
