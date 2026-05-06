from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

import stripe
from sqlalchemy.orm import Session

from app.payment_secrets_store import get_stripe_secret_key


def configure_stripe(db: Session | None = None) -> bool:
    key = get_stripe_secret_key(db)
    if not key:
        return False
    stripe.api_key = key
    return True


def usd_to_cents(amount: Decimal) -> int:
    return int((amount * Decimal(100)).to_integral_value(rounding=ROUND_HALF_UP))
