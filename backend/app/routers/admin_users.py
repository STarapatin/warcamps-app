from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps_admin import require_admin_api_secret
from app.models import User
from app.session_util import delete_all_sessions_for_user

router = APIRouter(
    prefix="/v1/admin/users",
    tags=["admin-users"],
    dependencies=[Depends(require_admin_api_secret)],
)


class UserBanBody(BaseModel):
    banned: bool = Field(..., description="True — забанить и сбросить сессии")


@router.patch("/{user_id}/ban")
def set_user_banned(
    user_id: UUID,
    body: UserBanBody,
    db: Session = Depends(get_db),
) -> dict:
    row = db.get(User, user_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Not found")
    row.is_banned = body.banned
    if body.banned:
        delete_all_sessions_for_user(db, row.id)
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": str(row.id), "banned": row.is_banned}
