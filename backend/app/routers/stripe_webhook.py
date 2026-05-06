from __future__ import annotations

import logging
from uuid import UUID

import stripe
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.exc import IntegrityError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import Order, ProcessedStripeEvent
from app.order_fulfillment import mark_order_paid_and_deliver
from app.payment_secrets_store import get_stripe_webhook_secret
from app.stripe_util import configure_stripe, usd_to_cents

router = APIRouter(prefix="/v1", tags=["stripe"])
log = logging.getLogger(__name__)


@router.post("/webhooks/stripe")
async def stripe_webhook(request: Request, db: Session = Depends(get_db)) -> dict:
    settings = get_settings()
    wh_secret = get_stripe_webhook_secret(db) or settings.stripe_webhook_secret
    if not wh_secret:
        raise HTTPException(status_code=503, detail="stripe_webhook_not_configured")
    if not configure_stripe(db):
        raise HTTPException(status_code=503, detail="stripe_not_configured")

    payload = await request.body()
    sig = request.headers.get("stripe-signature")
    if not sig:
        raise HTTPException(status_code=400, detail="missing_signature")

    try:
        event = stripe.Webhook.construct_event(
            payload=payload,
            sig_header=sig,
            secret=wh_secret,
        )
    except ValueError:
        raise HTTPException(status_code=400, detail="invalid_payload") from None
    except stripe.error.SignatureVerificationError:
        raise HTTPException(status_code=400, detail="invalid_signature") from None

    if event["type"] != "checkout.session.completed":
        return {"received": True, "ignored": event["type"]}

    obj = event["data"]["object"]
    session_id = obj.get("id")
    meta = obj.get("metadata") or {}
    order_id_raw = meta.get("order_id")
    user_id_raw = meta.get("user_id")

    if not session_id or not order_id_raw or not user_id_raw:
        log.warning("stripe webhook missing metadata: %s", session_id)
        return {"received": True, "skipped": "metadata"}

    try:
        order_uuid = UUID(order_id_raw)
        user_uuid = UUID(user_id_raw)
    except ValueError:
        log.warning("stripe webhook bad uuid in metadata")
        return {"received": True, "skipped": "bad_uuid"}

    order = db.get(Order, order_uuid)
    if not order or order.user_id != user_uuid:
        log.warning("stripe webhook order mismatch %s", order_id_raw)
        return {"received": True, "skipped": "order"}

    if order.status == "paid":
        return {"received": True, "idempotent": "already_paid"}

    if obj.get("payment_status") != "paid":
        log.info(
            "stripe session %s not paid: %s",
            session_id,
            obj.get("payment_status"),
        )
        return {"received": True, "skipped": "not_paid"}

    try:
        full = stripe.checkout.Session.retrieve(session_id)
    except stripe.error.StripeError as e:
        log.exception("stripe retrieve session failed: %s", e)
        raise HTTPException(status_code=502, detail="stripe_error") from e

    expected_cents = usd_to_cents(order.total_usd)
    if full.amount_total is not None and full.amount_total != expected_cents:
        log.error(
            "stripe amount mismatch order=%s expected_cents=%s got=%s",
            order.id,
            expected_cents,
            full.amount_total,
        )
        return {"received": True, "skipped": "amount_mismatch"}

    event_id = event["id"]
    db.add(ProcessedStripeEvent(id=event_id))
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        return {"received": True, "duplicate": True}

    await mark_order_paid_and_deliver(db, order, checkout_session_id=session_id)
    db.commit()
    return {"received": True, "paid": str(order.id)}
