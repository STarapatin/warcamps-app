from __future__ import annotations

from decimal import Decimal
from typing import Literal
from uuid import UUID

import stripe
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalog_i18n import kit_display_name
from app.config import get_settings
from app.db import get_db
from app.deps import get_current_user
from app.models import GameServer, Kit, Order, OrderLine, User
from app.site_settings_store import is_shop_enabled
from app.payment_secrets_store import is_stripe_enabled, is_yookassa_enabled
from app.stripe_util import configure_stripe, usd_to_cents
from app.yookassa_util import configure_yookassa, create_yookassa_payment

router = APIRouter(prefix="/v1", tags=["orders"])

MAX_LINES = 50
MAX_STR = 512


class OrderLineIn(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    line_id: str = Field(alias="lineId", max_length=MAX_STR)
    kit_id: str = Field(alias="kitId", max_length=MAX_STR)
    server_id: str = Field(alias="serverId", max_length=MAX_STR)
    server_label: str = Field(alias="serverLabel", max_length=MAX_STR)
    kit_name: str = Field(alias="kitName", max_length=MAX_STR)
    price: Decimal = Field(ge=Decimal("0.01"), le=Decimal("999999.99"))

    @field_validator("price", mode="before")
    @classmethod
    def coerce_decimal(cls, v: object) -> Decimal:
        if isinstance(v, Decimal):
            return v
        if isinstance(v, (int, float)):
            return Decimal(str(v))
        if isinstance(v, str):
            return Decimal(v)
        raise TypeError("price must be numeric")


class CreateOrderBody(BaseModel):
    lines: list[OrderLineIn] = Field(min_length=1, max_length=MAX_LINES)


class StripeSessionBody(BaseModel):
    locale: Literal["en", "ru"] = "en"


def _serialize_line(line: OrderLine) -> dict:
    return {
        "id": str(line.id),
        "lineId": line.cart_line_id,
        "kitId": line.kit_id,
        "serverId": line.server_id,
        "serverLabel": line.server_label,
        "kitName": line.kit_name,
        "unitPriceUsd": str(line.unit_price_usd),
    }


def _serialize_order(order: Order, *, lines: list[OrderLine]) -> dict:
    return {
        "id": str(order.id),
        "status": order.status,
        "totalUsd": str(order.total_usd),
        "currency": order.currency,
        "createdAt": order.created_at.isoformat() if order.created_at else None,
        "fulfillmentStatus": order.fulfillment_status,
        "lines": [_serialize_line(ln) for ln in lines],
    }


def _validate_order_lines(
    db: Session,
    body: CreateOrderBody,
) -> list[tuple[OrderLineIn, Kit, GameServer]]:
    kits = {
        k.slug: k
        for k in db.scalars(select(Kit).where(Kit.is_visible.is_(True))).all()
    }
    servers = {
        s.id: s
        for s in db.scalars(
            select(GameServer).where(GameServer.is_active.is_(True)),
        ).all()
    }
    out: list[tuple[OrderLineIn, Kit, GameServer]] = []
    for ln in body.lines:
        kit = kits.get(ln.kit_id)
        if not kit:
            raise HTTPException(
                status_code=422,
                detail={"code": "unknown_kit", "kitId": ln.kit_id},
            )
        exp = kit.price_usd.quantize(Decimal("0.01"))
        got = ln.price.quantize(Decimal("0.01"))
        if exp != got:
            raise HTTPException(
                status_code=422,
                detail={
                    "code": "price_mismatch",
                    "kitId": ln.kit_id,
                    "expected": str(exp),
                    "got": str(got),
                },
            )
        srv = servers.get(ln.server_id)
        if not srv:
            raise HTTPException(
                status_code=422,
                detail={"code": "unknown_server", "serverId": ln.server_id},
            )
        out.append((ln, kit, srv))
    return out


@router.get("/payments/providers")
def payments_providers(db: Session = Depends(get_db)) -> dict:
    stripe_configured = bool(configure_stripe(db))
    yookassa_configured = configure_yookassa(db) is not None
    if not is_shop_enabled(db):
        return {
            "stripe": {"enabled": False, "configured": stripe_configured},
            "yookassa": {"enabled": False, "configured": yookassa_configured},
        }
    stripe_enabled = is_stripe_enabled(db)
    yookassa_enabled = is_yookassa_enabled(db)
    return {
        "stripe": {"enabled": stripe_enabled, "configured": stripe_configured},
        "yookassa": {"enabled": yookassa_enabled, "configured": yookassa_configured},
    }


@router.post("/orders")
def create_order(
    body: CreateOrderBody,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if not is_shop_enabled(db):
        raise HTTPException(status_code=403, detail={"code": "shop_disabled"})
    validated = _validate_order_lines(db, body)
    total = sum((ln.price for ln in body.lines), Decimal("0"))
    if total <= 0:
        raise HTTPException(status_code=422, detail="invalid_total")

    order = Order(
        user_id=user.id,
        status="pending",
        total_usd=total.quantize(Decimal("0.01")),
        currency="USD",
        fulfillment_status="none",
    )
    db.add(order)
    db.flush()

    for ln, kit, srv in validated:
        display = kit_display_name(kit.titles, "ru") or kit.slug
        db.add(
            OrderLine(
                order_id=order.id,
                cart_line_id=ln.line_id[:MAX_STR],
                kit_id=ln.kit_id[:MAX_STR],
                server_id=ln.server_id[:MAX_STR],
                server_label=srv.label[:MAX_STR],
                kit_name=display[:MAX_STR],
                unit_price_usd=ln.price.quantize(Decimal("0.01")),
            ),
        )

    db.commit()
    db.refresh(order)
    lines = list(
        db.scalars(
            select(OrderLine).where(OrderLine.order_id == order.id),
        ).all(),
    )
    return _serialize_order(order, lines=lines)


@router.get("/me/orders")
def list_my_orders(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    limit: int = Query(default=20, ge=1, le=100),
) -> dict:
    stmt = (
        select(Order)
        .where(Order.user_id == user.id)
        .order_by(Order.created_at.desc())
        .limit(limit)
    )
    orders = list(db.scalars(stmt).all())
    out: list[dict] = []
    for o in orders:
        lines = list(
            db.scalars(select(OrderLine).where(OrderLine.order_id == o.id)).all(),
        )
        out.append(_serialize_order(o, lines=lines))
    return {"orders": out}


@router.get("/orders/checkout-status")
def order_checkout_status(
    session_id: str = Query(..., alias="sessionId"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if not configure_stripe(db):
        raise HTTPException(status_code=503, detail="stripe_not_configured")
    try:
        cs = stripe.checkout.Session.retrieve(session_id)
    except stripe.error.StripeError:
        raise HTTPException(status_code=404, detail="session_not_found") from None

    meta = cs.metadata or {}
    if meta.get("user_id") != str(user.id):
        raise HTTPException(status_code=404, detail="not_found")
    oid = meta.get("order_id")
    if not oid:
        raise HTTPException(status_code=404, detail="not_found")
    try:
        ouid = UUID(oid)
    except ValueError:
        raise HTTPException(status_code=404, detail="not_found")

    order = db.get(Order, ouid)
    if not order:
        raise HTTPException(status_code=404, detail="not_found")

    olines = list(
        db.scalars(select(OrderLine).where(OrderLine.order_id == order.id)).all(),
    )
    return {
        "order": _serialize_order(order, lines=olines),
        "stripePaymentStatus": cs.payment_status,
    }


@router.get("/orders/{order_id}")
def get_order(
    order_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    order = db.get(Order, order_id)
    if not order or order.user_id != user.id:
        raise HTTPException(status_code=404, detail="not_found")
    lines = list(
        db.scalars(select(OrderLine).where(OrderLine.order_id == order.id)).all(),
    )
    return _serialize_order(order, lines=lines)


@router.post("/orders/{order_id}/stripe-session")
def create_stripe_checkout_session(
    order_id: UUID,
    body: StripeSessionBody,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if not is_shop_enabled(db):
        raise HTTPException(status_code=403, detail={"code": "shop_disabled"})
    order = db.get(Order, order_id)
    if not order or order.user_id != user.id:
        raise HTTPException(status_code=404, detail="not_found")
    if order.status == "paid":
        raise HTTPException(status_code=409, detail="already_paid")
    if order.status not in ("pending", "awaiting_payment"):
        raise HTTPException(status_code=409, detail="invalid_status")

    lines = list(
        db.scalars(select(OrderLine).where(OrderLine.order_id == order.id)).all(),
    )
    if not lines:
        raise HTTPException(status_code=422, detail="no_lines")

    settings = get_settings()
    origin = settings.resolved_web_app_origin().rstrip("/")
    loc = body.locale
    default_loc = (settings.web_app_default_locale or "ru").lower()
    if loc.lower() == default_loc:
        success_url = f"{origin}/checkout/success?session_id={{CHECKOUT_SESSION_ID}}"
        cancel_url = f"{origin}/checkout?payment=cancelled"
    else:
        success_url = f"{origin}/{loc}/checkout/success?session_id={{CHECKOUT_SESSION_ID}}"
        cancel_url = f"{origin}/{loc}/checkout?payment=cancelled"
    if not is_stripe_enabled(db):
        raise HTTPException(status_code=503, detail="stripe_disabled")
    if not configure_stripe(db):
        raise HTTPException(status_code=503, detail="stripe_not_configured")

    line_items: list[dict] = []
    for ln in lines:
        cents = usd_to_cents(ln.unit_price_usd)
        line_items.append(
            {
                "price_data": {
                    "currency": "usd",
                    "product_data": {
                        "name": f"{ln.kit_name} · {ln.server_label}",
                    },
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
            metadata={
                "order_id": str(order.id),
                "user_id": str(user.id),
            },
        )
    except stripe.error.StripeError as e:
        raise HTTPException(status_code=502, detail="stripe_error") from e

    order.stripe_checkout_session_id = session.id
    order.status = "awaiting_payment"
    db.add(order)
    db.commit()
    return {"url": session.url}


@router.post("/orders/{order_id}/yookassa-session")
async def create_yookassa_checkout_session(
    order_id: UUID,
    body: StripeSessionBody,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if not is_shop_enabled(db):
        raise HTTPException(status_code=403, detail={"code": "shop_disabled"})
    order = db.get(Order, order_id)
    if not order or order.user_id != user.id:
        raise HTTPException(status_code=404, detail="not_found")
    if order.status == "paid":
        raise HTTPException(status_code=409, detail="already_paid")
    if order.status not in ("pending", "awaiting_payment"):
        raise HTTPException(status_code=409, detail="invalid_status")

    lines = list(
        db.scalars(select(OrderLine).where(OrderLine.order_id == order.id)).all(),
    )
    if not lines:
        raise HTTPException(status_code=422, detail="no_lines")
    settings = get_settings()
    origin = settings.resolved_web_app_origin().rstrip("/")
    loc = body.locale
    default_loc = (settings.web_app_default_locale or "ru").lower()
    if loc.lower() == default_loc:
        return_url = f"{origin}/checkout/success"
    else:
        return_url = f"{origin}/{loc}/checkout/success"
    if not is_yookassa_enabled(db):
        raise HTTPException(status_code=503, detail="yookassa_disabled")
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
                "user_id": str(user.id),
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
