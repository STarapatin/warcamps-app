from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

import stripe
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.deps_admin import require_admin_api_secret
from app.models import GameServer, Kit, Order, OrderLine, Subscription, User
from app.order_fulfillment import activate_subscriptions_from_order
from app.stripe_util import configure_stripe, usd_to_cents
from app.kit_delivery import deliver_order_lines_webrcon
from app.yookassa_util import configure_yookassa, create_yookassa_payment

router = APIRouter(
    prefix="/v1/admin/orders",
    tags=["admin-orders"],
    dependencies=[Depends(require_admin_api_secret)],
)


@router.get("")
def list_orders(
    db: Session = Depends(get_db),
    limit: int = Query(default=100, ge=1, le=500),
    status: str | None = Query(default=None),
    fulfillment_status: str | None = Query(default=None, alias="fulfillmentStatus"),
    steam_id: str | None = Query(default=None, alias="steamId"),
    created_from: datetime | None = Query(default=None, alias="createdFrom"),
    created_to: datetime | None = Query(default=None, alias="createdTo"),
    min_total_usd: Decimal | None = Query(default=None, alias="minTotalUsd"),
    max_total_usd: Decimal | None = Query(default=None, alias="maxTotalUsd"),
) -> dict:
    stmt = select(Order).order_by(Order.created_at.desc())
    if status:
        stmt = stmt.where(Order.status == status)
    if fulfillment_status:
        stmt = stmt.where(Order.fulfillment_status == fulfillment_status)
    if created_from is not None:
        stmt = stmt.where(Order.created_at >= created_from)
    if created_to is not None:
        stmt = stmt.where(Order.created_at <= created_to)
    if min_total_usd is not None:
        stmt = stmt.where(Order.total_usd >= min_total_usd)
    if max_total_usd is not None:
        stmt = stmt.where(Order.total_usd <= max_total_usd)
    if steam_id:
        user = db.scalar(select(User).where(User.steam_id == steam_id.strip()))
        if not user:
            return {"orders": []}
        stmt = stmt.where(Order.user_id == user.id)
    orders = list(db.scalars(stmt.limit(limit)).all())
    user_ids = {o.user_id for o in orders}
    users = list(db.scalars(select(User).where(User.id.in_(user_ids))).all()) if user_ids else []
    users_by_id = {u.id: u for u in users}
    order_ids = [o.id for o in orders]
    lines = (
        list(db.scalars(select(OrderLine).where(OrderLine.order_id.in_(order_ids))).all())
        if order_ids
        else []
    )
    lines_by_order: dict = {}
    for ln in lines:
        lines_by_order.setdefault(ln.order_id, []).append(ln)
    out = []
    for o in orders:
        u = users_by_id.get(o.user_id)
        out.append(
            {
                "id": str(o.id),
                "steamId": u.steam_id if u else None,
                "status": o.status,
                "totalUsd": str(o.total_usd),
                "currency": o.currency,
                "fulfillmentStatus": o.fulfillment_status,
                "createdAt": o.created_at.isoformat() if o.created_at else None,
                "updatedAt": o.updated_at.isoformat() if o.updated_at else None,
                "lines": [
                    {
                        "id": str(ln.id),
                        "kitId": ln.kit_id,
                        "kitName": ln.kit_name,
                        "serverId": ln.server_id,
                        "serverLabel": ln.server_label,
                        "unitPriceUsd": str(ln.unit_price_usd),
                    }
                    for ln in lines_by_order.get(o.id, [])
                ],
            },
        )
    return {"orders": out}


class OrderPatchBody(BaseModel):
    status: str | None = None
    fulfillment_status: str | None = Field(default=None, alias="fulfillmentStatus")

    model_config = {"populate_by_name": True}


class RecreateSessionBody(BaseModel):
    provider: Literal["stripe", "yookassa"] = "stripe"
    locale: Literal["ru", "en"] = "ru"


class ManualOrderLineBody(BaseModel):
    kit_id: str = Field(alias="kitId", min_length=1, max_length=200)
    server_id: str = Field(alias="serverId", min_length=1, max_length=200)
    unit_price_usd: Decimal = Field(alias="unitPriceUsd", ge=Decimal("0.01"), le=Decimal("999999.99"))

    model_config = {"populate_by_name": True}


class ManualCreateOrderBody(BaseModel):
    steam_id: str = Field(alias="steamId", min_length=5, max_length=64)
    status: Literal["pending", "paid"] = "pending"
    fulfillment_status: str = Field(alias="fulfillmentStatus", default="none", max_length=32)
    total_usd: Decimal | None = Field(alias="totalUsd", default=None, ge=Decimal("0.01"), le=Decimal("99999999.99"))
    activate_subscription_now: bool = Field(alias="activateSubscriptionNow", default=False)
    lines: list[ManualOrderLineBody] = Field(min_length=1, max_length=50)

    model_config = {"populate_by_name": True}


@router.post("")
def create_manual_order(body: ManualCreateOrderBody, db: Session = Depends(get_db)) -> dict:
    steam_id = body.steam_id.strip()
    user = db.scalar(select(User).where(User.steam_id == steam_id))
    if user is None:
        user = User(steam_id=steam_id, display_name=None, avatar_url=None)
        db.add(user)
        db.flush()

    kits_map = {k.slug: k for k in db.scalars(select(Kit)).all()}
    servers_map = {s.id: s for s in db.scalars(select(GameServer)).all()}

    total_sum = Decimal("0")
    order = Order(
        user_id=user.id,
        status=body.status,
        total_usd=Decimal("0.00"),
        currency="USD",
        fulfillment_status=body.fulfillment_status.strip()[:32] or "none",
    )
    db.add(order)
    db.flush()

    for idx, ln in enumerate(body.lines, start=1):
        kit = kits_map.get(ln.kit_id)
        if not kit:
            raise HTTPException(status_code=422, detail=f"unknown_kit:{ln.kit_id}")
        srv = servers_map.get(ln.server_id)
        if not srv:
            raise HTTPException(status_code=422, detail=f"unknown_server:{ln.server_id}")
        price = ln.unit_price_usd.quantize(Decimal("0.01"))
        total_sum += price
        kit_name = (kit.titles or {}).get("ru") or (kit.titles or {}).get("en") or kit.slug
        db.add(
            OrderLine(
                order_id=order.id,
                cart_line_id=f"manual-{idx}",
                kit_id=kit.slug,
                server_id=srv.id,
                server_label=srv.label,
                kit_name=str(kit_name),
                unit_price_usd=price,
            ),
        )

    order.total_usd = (body.total_usd.quantize(Decimal("0.01")) if body.total_usd is not None else total_sum)
    db.add(order)
    if body.status == "paid" and body.activate_subscription_now:
        activate_subscriptions_from_order(db, order)
    db.commit()
    return {"ok": True, "orderId": str(order.id)}


@router.patch("/{order_id}")
def patch_order(order_id: UUID, body: OrderPatchBody, db: Session = Depends(get_db)) -> dict:
    order = db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="not_found")
    prev_status = order.status
    if body.status is not None:
        order.status = body.status.strip()[:32]
    # Manual admin transition to paid should activate subscription lines once.
    if prev_status != "paid" and order.status == "paid":
        activate_subscriptions_from_order(db, order)
    if body.fulfillment_status is not None:
        order.fulfillment_status = body.fulfillment_status.strip()[:32]
    db.add(order)
    db.commit()
    return {"ok": True}


@router.post("/{order_id}/redeliver")
async def redeliver_order(order_id: UUID, db: Session = Depends(get_db)) -> dict:
    order = db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="not_found")
    await deliver_order_lines_webrcon(db, order)
    order.fulfillment_status = "pending"
    db.add(order)
    db.commit()
    return {"ok": True}


@router.post("/{order_id}/activate-subscriptions")
def activate_order_subscriptions(order_id: UUID, db: Session = Depends(get_db)) -> dict:
    order = db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="not_found")
    if order.status != "paid":
        raise HTTPException(status_code=422, detail="order_not_paid")
    already = db.scalar(
        select(Subscription.id).where(Subscription.order_id == order.id).limit(1),
    )
    if already:
        return {"ok": True, "activated": False, "reason": "already_activated"}
    activate_subscriptions_from_order(db, order)
    db.add(order)
    db.commit()
    return {"ok": True, "activated": True}


@router.delete("/{order_id}")
def delete_order(order_id: UUID, db: Session = Depends(get_db)) -> dict:
    order = db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="not_found")
    db.delete(order)
    db.commit()
    return {"ok": True}


@router.post("/{order_id}/recreate-payment-session")
async def recreate_payment_session(
    order_id: UUID,
    body: RecreateSessionBody,
    db: Session = Depends(get_db),
) -> dict:
    order = db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="not_found")
    lines = list(db.scalars(select(OrderLine).where(OrderLine.order_id == order.id)).all())
    if not lines:
        raise HTTPException(status_code=422, detail="no_lines")

    settings = get_settings()
    origin = settings.resolved_web_app_origin().rstrip("/")
    loc = body.locale
    default_loc = (settings.web_app_default_locale or "ru").lower()
    if loc.lower() == default_loc:
        success_url = f"{origin}/checkout/success?session_id={{CHECKOUT_SESSION_ID}}"
        cancel_url = f"{origin}/checkout?payment=cancelled"
        return_url = f"{origin}/checkout/success"
    else:
        success_url = f"{origin}/{loc}/checkout/success?session_id={{CHECKOUT_SESSION_ID}}"
        cancel_url = f"{origin}/{loc}/checkout?payment=cancelled"
        return_url = f"{origin}/{loc}/checkout/success"

    if body.provider == "stripe":
        if not configure_stripe(db):
            raise HTTPException(status_code=503, detail="stripe_not_configured")
        line_items: list[dict] = []
        for ln in lines:
            cents = usd_to_cents(ln.unit_price_usd)
            line_items.append(
                {
                    "price_data": {
                        "currency": "usd",
                        "product_data": {"name": f"{ln.kit_name} · {ln.server_label}"},
                        "unit_amount": cents,
                    },
                    "quantity": 1,
                },
            )
        try:
            session = stripe.checkout.Session.create(
                mode="payment",
                line_items=line_items,
                success_url=success_url,
                cancel_url=cancel_url,
                client_reference_id=str(order.id),
                metadata={"order_id": str(order.id), "user_id": str(order.user_id)},
            )
        except stripe.error.StripeError as e:
            raise HTTPException(status_code=502, detail="stripe_error") from e
        order.stripe_checkout_session_id = session.id
        order.status = "awaiting_payment"
        db.add(order)
        db.commit()
        return {"url": session.url}

    yk = configure_yookassa(db)
    if not yk:
        raise HTTPException(status_code=503, detail="yookassa_not_configured")
    shop_id, secret_key = yk
    total_rub = (order.total_usd * Decimal(str(settings.yookassa_usd_to_rub_rate))).quantize(
        Decimal("0.01"),
    )
    try:
        payment = await create_yookassa_payment(
            shop_id=shop_id,
            secret_key=secret_key,
            amount_rub=total_rub,
            description=f"WarCamps order {order.id}",
            return_url=return_url,
            metadata={
                "order_id": str(order.id),
                "user_id": str(order.user_id),
                "provider": "yookassa",
            },
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"yookassa_error: {e}") from e
    order.status = "awaiting_payment"
    db.add(order)
    db.commit()
    confirmation = payment.get("confirmation") if isinstance(payment, dict) else {}
    redirect_url = confirmation.get("confirmation_url") if isinstance(confirmation, dict) else None
    if not redirect_url:
        raise HTTPException(status_code=502, detail="yookassa_confirmation_missing")
    return {"url": redirect_url}
