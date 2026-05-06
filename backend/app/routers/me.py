from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user
from app.models import SupportTicket, User
from app.support_ticket_util import support_ticket_player_dict

router = APIRouter(prefix="/v1", tags=["me"])


@router.get("/me")
def me(user: User = Depends(get_current_user)) -> dict:
    return {
        "id": str(user.id),
        "steamId": user.steam_id,
        "displayName": user.display_name,
        "avatarUrl": user.avatar_url,
        "createdAt": user.created_at.isoformat() if user.created_at else None,
    }


@router.get("/me/support-tickets")
def list_my_support_tickets(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    limit: int = Query(default=50, ge=1, le=100),
) -> dict:
    stmt = (
        select(SupportTicket)
        .where(SupportTicket.user_id == user.id)
        .order_by(SupportTicket.created_at.desc())
        .limit(limit)
    )
    rows = list(db.scalars(stmt).all())
    return {"tickets": [support_ticket_player_dict(r) for r in rows]}
