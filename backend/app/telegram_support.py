from __future__ import annotations

import html
import logging

import httpx

from app.config import get_settings
from app.models import SupportTicket

logger = logging.getLogger(__name__)


def _esc(text: str) -> str:
    return html.escape(text, quote=True)


async def notify_support_ticket_created(ticket: SupportTicket) -> None:
    settings = get_settings()
    token = (settings.telegram_bot_token or "").strip()
    chat_ids = settings.telegram_admin_chat_ids
    if not token or not chat_ids:
        return
    chunk = ticket.message.strip()
    if len(chunk) > 3500:
        chunk = chunk[:3497] + "…"
    text = (
        "<b>New support ticket</b>\n"
        f"id: <code>{ticket.id}</code>\n"
        f"locale: {_esc(ticket.locale)}\n"
        f"subject: {_esc(ticket.subject[:220])}\n"
        f"contact: {_esc((ticket.contact or '—')[:220])}\n\n"
        f"{_esc(chunk)}"
    )
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            for cid in chat_ids:
                r = await client.post(
                    url,
                    json={
                        "chat_id": cid,
                        "text": text,
                        "parse_mode": "HTML",
                        "disable_web_page_preview": True,
                    },
                )
                if r.status_code >= 400:
                    logger.warning(
                        "telegram sendMessage failed status=%s body=%s",
                        r.status_code,
                        r.text[:400],
                    )
    except Exception as e:
        logger.warning("telegram sendMessage error: %s", e)
