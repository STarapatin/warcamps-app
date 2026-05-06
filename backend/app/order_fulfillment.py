from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.kit_delivery import deliver_order_lines_webrcon
from app.models import Order, OrderLine, Subscription

log = logging.getLogger(__name__)
SUBSCRIPTION_TERM_DAYS = 30


def activate_subscriptions_from_order(db: Session, order: Order) -> None:
    lines = list(
        db.scalars(
            select(OrderLine).where(OrderLine.order_id == order.id),
        ).all(),
    )
    if not lines:
        return

    now = datetime.now(UTC)
    term = timedelta(days=SUBSCRIPTION_TERM_DAYS)
    for line in lines:
        existing = db.scalar(
            select(Subscription)
            .where(
                Subscription.user_id == order.user_id,
                Subscription.kit_id == line.kit_id,
                Subscription.server_id == line.server_id,
                Subscription.status == "active",
            )
            .order_by(Subscription.ends_at.desc().nulls_last()),
        )
        if existing:
            anchor = existing.ends_at if existing.ends_at and existing.ends_at > now else now
            existing.ends_at = anchor + term
            existing.order_id = order.id
            existing.status = "active"
            existing.source = "purchase"
            db.add(existing)
            continue

        db.add(
            Subscription(
                user_id=order.user_id,
                order_id=order.id,
                kit_id=line.kit_id,
                server_id=line.server_id,
                status="active",
                source="purchase",
                starts_at=now,
                ends_at=now + term,
            ),
        )


async def mark_order_paid_and_deliver(
    db: Session,
    order: Order,
    *,
    checkout_session_id: str | None = None,
) -> None:
    order.status = "paid"
    order.fulfillment_status = "pending"
    if checkout_session_id and not order.stripe_checkout_session_id:
        order.stripe_checkout_session_id = checkout_session_id
    db.add(order)
    activate_subscriptions_from_order(db, order)
    try:
        await deliver_order_lines_webrcon(db, order)
    except Exception:
        log.exception("kit webrcon delivery batch failed order=%s", order.id)
