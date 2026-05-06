from __future__ import annotations

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.constants import SESSION_COOKIE
from app.db import get_db
from app.models import User
from app.session_util import get_user_by_session_token


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
) -> User:
    token = request.cookies.get(SESSION_COOKIE)
    user = get_user_by_session_token(db, token)
    if not user:
        raise HTTPException(status_code=401, detail="unauthorized")
    if user.is_banned:
        raise HTTPException(status_code=403, detail="account_banned")
    return user
