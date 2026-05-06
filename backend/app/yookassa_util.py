from __future__ import annotations

import uuid
from decimal import Decimal

import httpx
from sqlalchemy.orm import Session

from app.payment_secrets_store import get_yookassa_secret_key, get_yookassa_shop_id

YOOKASSA_API_BASE = "https://api.yookassa.ru/v3"


def configure_yookassa(db: Session | None) -> tuple[str, str] | None:
    shop_id = get_yookassa_shop_id(db)
    secret = get_yookassa_secret_key(db)
    if not shop_id or not secret:
        return None
    return shop_id, secret


async def create_yookassa_payment(
    *,
    shop_id: str,
    secret_key: str,
    amount_rub: Decimal,
    description: str,
    return_url: str,
    metadata: dict[str, str],
) -> dict:
    idem_key = str(uuid.uuid4())
    payload = {
        "amount": {"value": f"{amount_rub:.2f}", "currency": "RUB"},
        "capture": True,
        "confirmation": {"type": "redirect", "return_url": return_url},
        "description": description[:128],
        "metadata": metadata,
    }
    async with httpx.AsyncClient(timeout=20.0) as client:
        r = await client.post(
            f"{YOOKASSA_API_BASE}/payments",
            json=payload,
            auth=(shop_id, secret_key),
            headers={"Idempotence-Key": idem_key},
        )
    r.raise_for_status()
    return r.json()
