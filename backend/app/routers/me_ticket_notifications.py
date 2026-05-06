from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.deps import get_current_user
from app.models import TicketWebPushSubscription, User

router = APIRouter(prefix="/v1/me/ticket-notifications", tags=["me"])


class PushKeysIn(BaseModel):
    p256dh: str = Field(..., min_length=1)
    auth: str = Field(..., min_length=1)


class PushSubscribeIn(BaseModel):
    endpoint: str = Field(..., min_length=8, max_length=4096)
    keys: PushKeysIn


class PushUnsubscribeIn(BaseModel):
    endpoint: str = Field(..., min_length=8, max_length=4096)


@router.get("/config")
def ticket_notifications_config(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    s = get_settings()
    pub = (s.web_push_vapid_public_key or "").strip()
    priv = (s.web_push_vapid_private_key or "").strip()
    push_configured = bool(pub and priv)
    cnt = (
        db.scalar(
            select(func.count())
            .select_from(TicketWebPushSubscription)
            .where(TicketWebPushSubscription.user_id == user.id)
        )
        or 0
    )
    subscribed = cnt > 0
    return {
        "pushConfigured": push_configured,
        "publicKey": pub if push_configured else None,
        "subscribed": subscribed,
    }


@router.post("/subscribe")
def subscribe_ticket_notifications(
    body: PushSubscribeIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    s = get_settings()
    if not (
        (s.web_push_vapid_public_key or "").strip()
        and (s.web_push_vapid_private_key or "").strip()
    ):
        raise HTTPException(
            status_code=503,
            detail="Web Push не настроен на сервере",
        )
    ep = body.endpoint.strip()
    existing = db.scalar(
        select(TicketWebPushSubscription).where(
            TicketWebPushSubscription.endpoint == ep
        )
    )
    if existing is not None:
        if existing.user_id != user.id:
            db.delete(existing)
            db.flush()
        else:
            return {"ok": True, "subscribed": True}
    row = TicketWebPushSubscription(
        user_id=user.id,
        endpoint=ep,
        p256dh=body.keys.p256dh.strip(),
        auth=body.keys.auth.strip(),
    )
    db.add(row)
    db.commit()
    return {"ok": True, "subscribed": True}


@router.delete("/subscribe")
def unsubscribe_ticket_notifications(
    body: PushUnsubscribeIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    ep = body.endpoint.strip()
    r = db.execute(
        delete(TicketWebPushSubscription).where(
            TicketWebPushSubscription.user_id == user.id,
            TicketWebPushSubscription.endpoint == ep,
        )
    )
    db.commit()
    return {"ok": True, "removed": bool(r.rowcount)}
