from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalog_i18n import kit_display_name
from app.db import get_db
from app.deps import get_current_user
from app.models import GameServer, Kit, Subscription, User

router = APIRouter(prefix="/v1", tags=["subscriptions"])


def _serialize_subscription(
    subscription: Subscription,
    *,
    locale: str,
    kits_by_slug: dict[str, Kit],
    servers_by_id: dict[str, GameServer],
) -> dict:
    kit = kits_by_slug.get(subscription.kit_id)
    server = servers_by_id.get(subscription.server_id)
    kit_name = kit_display_name(kit.titles, locale) if kit else ""
    if not kit_name:
        kit_name = subscription.kit_id
    server_label = server.label if server else subscription.server_id
    return {
        "id": str(subscription.id),
        "orderId": str(subscription.order_id) if subscription.order_id else None,
        "kitId": subscription.kit_id,
        "kitName": kit_name,
        "serverId": subscription.server_id,
        "serverLabel": server_label,
        "status": subscription.status,
        "startsAt": subscription.starts_at.isoformat() if subscription.starts_at else None,
        "endsAt": subscription.ends_at.isoformat() if subscription.ends_at else None,
        "createdAt": subscription.created_at.isoformat() if subscription.created_at else None,
    }


@router.get("/me/subscriptions")
def list_my_subscriptions(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    limit: int = Query(default=50, ge=1, le=200),
    locale: str = Query(default="ru"),
) -> dict:
    stmt = (
        select(Subscription)
        .where(Subscription.user_id == user.id)
        .order_by(Subscription.created_at.desc())
        .limit(limit)
    )
    items = list(db.scalars(stmt).all())
    kits = list(db.scalars(select(Kit)).all())
    servers = list(db.scalars(select(GameServer)).all())
    kits_by_slug = {kit.slug: kit for kit in kits}
    servers_by_id = {server.id: server for server in servers}
    return {
        "subscriptions": [
            _serialize_subscription(
                item,
                locale=locale,
                kits_by_slug=kits_by_slug,
                servers_by_id=servers_by_id,
            )
            for item in items
        ],
    }
