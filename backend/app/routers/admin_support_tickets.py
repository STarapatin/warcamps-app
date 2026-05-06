from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps_admin import require_admin_api_secret
from app.models import SupportTicket, User
from app.support_ticket_util import support_ticket_admin_dict
from app.support_tickets_hub import (
    get_support_tickets_hub,
    issue_support_ws_ticket,
)
from app.ticket_webpush_notify import notify_ticket_status_background

router = APIRouter(
    prefix="/v1/admin/support-tickets",
    tags=["admin-support-tickets"],
    dependencies=[Depends(require_admin_api_secret)],
)

ALLOWED_STATUSES = frozenset({"open", "in_progress", "closed"})


class SupportTicketPatch(BaseModel):
    status: str = Field(..., min_length=2, max_length=24)


def _ticket_admin_with_ban(db: Session, row: SupportTicket) -> dict:
    d = support_ticket_admin_dict(row)
    banned: bool | None = None
    if row.user_id is not None:
        u = db.get(User, row.user_id)
        banned = bool(u.is_banned) if u is not None else None
    d["userBanned"] = banned
    return d


@router.get("")
def list_support_tickets(
    db: Session = Depends(get_db),
    limit: int = Query(default=100, ge=1, le=400),
) -> dict:
    stmt = select(SupportTicket).order_by(SupportTicket.created_at.desc()).limit(limit)
    rows = list(db.scalars(stmt).all())
    uids = {r.user_id for r in rows if r.user_id is not None}
    ban_map: dict[UUID, bool] = {}
    if uids:
        for u in db.scalars(select(User).where(User.id.in_(uids))):
            ban_map[u.id] = u.is_banned
    out: list[dict] = []
    for r in rows:
        d = support_ticket_admin_dict(r)
        if r.user_id is not None:
            d["userBanned"] = ban_map.get(r.user_id)
        else:
            d["userBanned"] = None
        out.append(d)
    return {"tickets": out}


@router.post("/ws-handshake")
async def support_tickets_ws_handshake() -> dict:
    ticket = await issue_support_ws_ticket()
    return {"ticket": ticket, "expiresInSec": 120}


@router.patch("/{ticket_id}")
async def patch_support_ticket(
    ticket_id: UUID,
    body: SupportTicketPatch,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> dict:
    normalized = body.status.strip().lower()
    if normalized not in ALLOWED_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid status")

    row = db.get(SupportTicket, ticket_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Not found")

    row.status = normalized
    db.add(row)
    db.commit()
    db.refresh(row)

    payload = _ticket_admin_with_ban(db, row)
    hub = get_support_tickets_hub()
    await hub.broadcast(
        {
            "type": "supportTickets",
            "event": "updated",
            "ticket": payload,
        }
    )
    background_tasks.add_task(notify_ticket_status_background, str(row.id))
    return payload


@router.delete("/{ticket_id}")
async def delete_support_ticket(ticket_id: UUID, db: Session = Depends(get_db)) -> dict:
    row = db.get(SupportTicket, ticket_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Not found")
    tid = str(row.id)
    db.delete(row)
    db.commit()
    hub = get_support_tickets_hub()
    await hub.broadcast(
        {
            "type": "supportTickets",
            "event": "deleted",
            "ticket": {"id": tid},
        }
    )
    return {"ok": True, "id": tid}
