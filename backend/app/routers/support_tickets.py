from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user
from app.models import SupportTicket, User
from app.support_ticket_util import (
    support_ticket_admin_dict,
    support_ticket_public_created,
)
from app.support_tickets_hub import get_support_tickets_hub
from app.telegram_support import notify_support_ticket_created

router = APIRouter(prefix="/v1/support", tags=["support"])

OPEN = "open"


class SupportTicketCreate(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    subject: str = Field(..., min_length=2, max_length=220)
    message: str = Field(..., min_length=8, max_length=8000)
    contact: str | None = Field(default=None, max_length=500)
    locale: str = Field(default="ru", min_length=2, max_length=16)
    website_url: str | None = Field(default=None, max_length=320, alias="websiteUrl")


@router.post("/tickets")
async def create_support_ticket(
    payload: SupportTicketCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if payload.website_url and payload.website_url.strip():
        raise HTTPException(status_code=400, detail="Invalid request")

    raw_loc = "".join(
        ch for ch in payload.locale.strip().lower() if ch.isalnum() or ch in "-_"
    )[:12]
    if not raw_loc:
        raw_loc = "ru"

    row = SupportTicket(
        user_id=user.id,
        subject=payload.subject.strip(),
        message=payload.message.strip(),
        contact=(payload.contact.strip() if payload.contact else None) or None,
        locale=raw_loc[:8],
        steam_id=user.steam_id,
        status=OPEN,
    )
    db.add(row)
    db.commit()
    db.refresh(row)

    created_payload = support_ticket_admin_dict(row)
    created_payload["userBanned"] = bool(user.is_banned)

    hub = get_support_tickets_hub()
    await hub.broadcast(
        {
            "type": "supportTickets",
            "event": "created",
            "ticket": created_payload,
        }
    )
    await notify_support_ticket_created(row)

    return support_ticket_public_created(row)
