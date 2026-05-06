from __future__ import annotations

import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Order, ProcessedYookassaEvent
from app.order_fulfillment import mark_order_paid_and_deliver
from app.payment_secrets_store import get_yookassa_webhook_secret

router = APIRouter(prefix="/v1/webhooks", tags=["yookassa"])
log = logging.getLogger(__name__)


@router.post("/yookassa")
async def yookassa_webhook(request: Request, db: Session = Depends(get_db)) -> dict:
    secret = get_yookassa_webhook_secret(db)
    if secret:
        token = request.headers.get("x-yookassa-webhook-token")
        if token != secret:
            raise HTTPException(status_code=400, detail="invalid_webhook_token")

    body = await request.json()
    event = str(body.get("event") or "")
    if event != "payment.succeeded":
        return {"received": True, "ignored": event}

    obj = body.get("object") if isinstance(body, dict) else None
    if not isinstance(obj, dict):
        return {"received": True, "skipped": "bad_object"}
    payment_id = str(obj.get("id") or "")
    metadata = obj.get("metadata") if isinstance(obj.get("metadata"), dict) else {}
    order_id_raw = str(metadata.get("order_id") or "")
    user_id_raw = str(metadata.get("user_id") or "")
    if not payment_id or not order_id_raw or not user_id_raw:
        return {"received": True, "skipped": "metadata"}
    try:
        order_id = UUID(order_id_raw)
        user_id = UUID(user_id_raw)
    except ValueError:
        return {"received": True, "skipped": "bad_uuid"}

    db.add(ProcessedYookassaEvent(id=payment_id))
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        return {"received": True, "duplicate": True}

    order = db.get(Order, order_id)
    if not order or order.user_id != user_id:
        return {"received": True, "skipped": "order"}
    if order.status == "paid":
        return {"received": True, "idempotent": "already_paid"}
    await mark_order_paid_and_deliver(db, order)
    db.commit()
    log.info("yookassa paid order=%s", order.id)
    return {"received": True, "paid": str(order.id)}
