from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime

from sqlalchemy import select

from app.db import get_session_local
from app.kit_delivery import revoke_subscription_webrcon
from app.models import Subscription

log = logging.getLogger(__name__)


async def run_subscription_expirer(poll_interval_sec: float = 30.0) -> None:
    """Фоновая задача: помечает истекшие подписки и шлет revoke_command."""
    interval = max(10.0, float(poll_interval_sec))
    while True:
        try:
            now = datetime.now(UTC)
            SessionLocal = get_session_local()
            with SessionLocal() as db:
                rows = list(
                    db.scalars(
                        select(Subscription).where(
                            Subscription.status == "active",
                            Subscription.ends_at.is_not(None),
                            Subscription.ends_at < now,
                        ),
                    ).all(),
                )
                for sub in rows:
                    sub.status = "expired"
                    sub.expired_at = now
                    db.add(sub)
                    await revoke_subscription_webrcon(db, sub)
                if rows:
                    db.commit()
                    log.info("subscription expirer: expired=%s", len(rows))
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("subscription expirer loop failed")
        await asyncio.sleep(interval)
