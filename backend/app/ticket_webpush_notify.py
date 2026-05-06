from __future__ import annotations

import json
import logging
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import SupportTicket, TicketWebPushSubscription

log = logging.getLogger(__name__)

_STATUS_RU = {"open": "Открыт", "in_progress": "В работе", "closed": "Закрыт"}
_STATUS_EN = {"open": "Open", "in_progress": "In progress", "closed": "Closed"}


def notify_ticket_status_background(ticket_id_str: str) -> None:
    """Фоновая задача FastAPI: отправить web push владельцу тикета после смены статуса."""
    settings = get_settings()
    if not settings.database_url:
        return
    pub = (settings.web_push_vapid_public_key or "").strip()
    priv = (settings.web_push_vapid_private_key or "").strip()
    contact = (settings.web_push_vapid_contact or "mailto:support@localhost").strip()
    if not pub or not priv:
        return

    try:
        from pywebpush import WebPushException, webpush
    except ImportError:
        log.warning("pywebpush не установлен — пропуск уведомления по тикету")
        return

    try:
        tid = UUID(ticket_id_str)
    except ValueError:
        return

    from app.db import get_session_local

    SessionLocal = get_session_local()
    with SessionLocal() as db:
        ticket = db.get(SupportTicket, tid)
        if ticket is None or ticket.user_id is None:
            return

        locale = (ticket.locale or "ru").lower().strip()
        labels = _STATUS_EN if locale.startswith("en") else _STATUS_RU
        status_human = labels.get(ticket.status, ticket.status)

        origin = get_settings().resolved_web_app_origin().rstrip("/")
        title = (
            "Тикет поддержки"
            if not locale.startswith("en")
            else "Support ticket"
        )
        body = (
            f"«{ticket.subject[:120]}»: {status_human}"
            if not locale.startswith("en")
            else f"“{ticket.subject[:120]}”: {status_human}"
        )
        payload = json.dumps(
            {
                "title": title,
                "body": body,
                "url": f"{origin}/support",
                "tag": f"warcamps-ticket-{ticket.id}",
            },
            ensure_ascii=False,
        )

        stmt = select(TicketWebPushSubscription).where(
            TicketWebPushSubscription.user_id == ticket.user_id
        )
        subs = list(db.scalars(stmt).all())
        for sub in subs:
            subscription_info = {
                "endpoint": sub.endpoint,
                "keys": {"p256dh": sub.p256dh, "auth": sub.auth},
            }
            try:
                webpush(
                    subscription_info=subscription_info,
                    data=payload,
                    vapid_private_key=priv,
                    vapid_claims={"sub": contact},
                )
            except WebPushException as e:
                code = (
                    e.response.status_code
                    if e.response is not None
                    else None
                )
                if code in (404, 410):
                    db.execute(
                        delete(TicketWebPushSubscription).where(
                            TicketWebPushSubscription.id == sub.id
                        )
                    )
                    db.commit()
                else:
                    log.debug("WebPush ошибка для подписки %s: %s", sub.id, e)
            except Exception as e:
                log.debug("WebPush исключение: %s", e)
