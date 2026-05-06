from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps_admin import require_admin_api_secret
from app.models import Subscription, User

router = APIRouter(
    prefix="/v1/admin/subscriptions",
    tags=["admin-subscriptions"],
    dependencies=[Depends(require_admin_api_secret)],
)


def _serialize(sub: Subscription, user: User | None) -> dict:
    return {
        "id": str(sub.id),
        "userId": str(sub.user_id),
        "steamId": user.steam_id if user else None,
        "orderId": str(sub.order_id) if sub.order_id else None,
        "kitId": sub.kit_id,
        "serverId": sub.server_id,
        "status": sub.status,
        "source": sub.source,
        "startsAt": sub.starts_at.isoformat() if sub.starts_at else None,
        "endsAt": sub.ends_at.isoformat() if sub.ends_at else None,
        "expiredAt": sub.expired_at.isoformat() if sub.expired_at else None,
        "note": sub.note,
        "managedBy": sub.managed_by,
        "createdAt": sub.created_at.isoformat() if sub.created_at else None,
    }


class SubscriptionCreateBody(BaseModel):
    steam_id: str = Field(alias="steamId", min_length=5, max_length=32)
    kit_id: str = Field(alias="kitId", min_length=1, max_length=200)
    server_id: str = Field(alias="serverId", min_length=1, max_length=200)
    status: str = Field(default="active", max_length=32)
    starts_at: datetime | None = Field(default=None, alias="startsAt")
    ends_at: datetime | None = Field(default=None, alias="endsAt")
    source: str = Field(default="manual", max_length=32)
    note: str | None = None
    managed_by: str | None = Field(default="admin", alias="managedBy")

    model_config = {"populate_by_name": True}


class SubscriptionPatchBody(BaseModel):
    kit_id: str | None = Field(default=None, alias="kitId")
    server_id: str | None = Field(default=None, alias="serverId")
    status: str | None = None
    starts_at: datetime | None = Field(default=None, alias="startsAt")
    ends_at: datetime | None = Field(default=None, alias="endsAt")
    note: str | None = None
    managed_by: str | None = Field(default=None, alias="managedBy")

    model_config = {"populate_by_name": True}


class ExtendBody(BaseModel):
    days: int = Field(default=30, ge=1, le=3650)
    managed_by: str | None = Field(default="admin", alias="managedBy")

    model_config = {"populate_by_name": True}


@router.get("")
def list_subscriptions(
    db: Session = Depends(get_db),
    limit: int = Query(default=100, ge=1, le=500),
    steam_id: str | None = Query(default=None, alias="steamId"),
    kit_id: str | None = Query(default=None, alias="kitId"),
    server_id: str | None = Query(default=None, alias="serverId"),
    status: str | None = Query(default=None),
) -> dict:
    stmt: Select[tuple[Subscription]] = select(Subscription).order_by(Subscription.created_at.desc())
    if kit_id:
        stmt = stmt.where(Subscription.kit_id == kit_id)
    if server_id:
        stmt = stmt.where(Subscription.server_id == server_id)
    if status:
        stmt = stmt.where(Subscription.status == status)
    if steam_id:
        user = db.scalar(select(User).where(User.steam_id == steam_id.strip()))
        if not user:
            return {"subscriptions": []}
        stmt = stmt.where(Subscription.user_id == user.id)
    rows = list(db.scalars(stmt.limit(limit)).all())
    user_ids = {s.user_id for s in rows}
    users = list(db.scalars(select(User).where(User.id.in_(user_ids))).all()) if user_ids else []
    users_by_id = {u.id: u for u in users}
    return {"subscriptions": [_serialize(s, users_by_id.get(s.user_id)) for s in rows]}


@router.post("")
def create_subscription(body: SubscriptionCreateBody, db: Session = Depends(get_db)) -> dict:
    user = db.scalar(select(User).where(User.steam_id == body.steam_id.strip()))
    if not user:
        raise HTTPException(status_code=404, detail="user_not_found")
    now = datetime.now(UTC)
    sub = Subscription(
        user_id=user.id,
        kit_id=body.kit_id.strip(),
        server_id=body.server_id.strip(),
        status=body.status.strip()[:32],
        source=body.source.strip()[:32],
        starts_at=body.starts_at or now,
        ends_at=body.ends_at,
        note=(body.note or "").strip() or None,
        managed_by=(body.managed_by or "").strip() or None,
    )
    db.add(sub)
    db.commit()
    db.refresh(sub)
    return _serialize(sub, user)


@router.patch("/{subscription_id}")
def patch_subscription(
    subscription_id: UUID,
    body: SubscriptionPatchBody,
    db: Session = Depends(get_db),
) -> dict:
    sub = db.get(Subscription, subscription_id)
    if not sub:
        raise HTTPException(status_code=404, detail="not_found")
    if body.kit_id is not None:
        sub.kit_id = body.kit_id.strip()
    if body.server_id is not None:
        sub.server_id = body.server_id.strip()
    if body.status is not None:
        sub.status = body.status.strip()[:32]
        if sub.status == "expired" and not sub.expired_at:
            sub.expired_at = datetime.now(UTC)
    if body.starts_at is not None:
        sub.starts_at = body.starts_at
    if body.ends_at is not None:
        sub.ends_at = body.ends_at
    if body.note is not None:
        sub.note = body.note.strip() or None
    if body.managed_by is not None:
        sub.managed_by = body.managed_by.strip() or None
    db.add(sub)
    db.commit()
    user = db.get(User, sub.user_id)
    return _serialize(sub, user)


@router.post("/{subscription_id}/extend")
def extend_subscription(
    subscription_id: UUID,
    body: ExtendBody,
    db: Session = Depends(get_db),
) -> dict:
    sub = db.get(Subscription, subscription_id)
    if not sub:
        raise HTTPException(status_code=404, detail="not_found")
    now = datetime.now(UTC)
    anchor = sub.ends_at if sub.ends_at and sub.ends_at > now else now
    sub.ends_at = anchor + timedelta(days=body.days)
    sub.status = "active"
    sub.expired_at = None
    sub.managed_by = (body.managed_by or "").strip() or "admin"
    db.add(sub)
    db.commit()
    user = db.get(User, sub.user_id)
    return _serialize(sub, user)


@router.post("/{subscription_id}/expire-now")
def expire_now(subscription_id: UUID, db: Session = Depends(get_db)) -> dict:
    sub = db.get(Subscription, subscription_id)
    if not sub:
        raise HTTPException(status_code=404, detail="not_found")
    now = datetime.now(UTC)
    sub.status = "expired"
    sub.ends_at = now
    sub.expired_at = now
    sub.managed_by = "admin"
    db.add(sub)
    db.commit()
    user = db.get(User, sub.user_id)
    return _serialize(sub, user)


@router.delete("/{subscription_id}")
def delete_subscription(subscription_id: UUID, db: Session = Depends(get_db)) -> dict:
    sub = db.get(Subscription, subscription_id)
    if not sub:
        raise HTTPException(status_code=404, detail="not_found")
    db.delete(sub)
    db.commit()
    return {"ok": True}
