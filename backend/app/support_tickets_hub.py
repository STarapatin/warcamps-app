from __future__ import annotations

import asyncio
import secrets
import time
from typing import Any

from fastapi import WebSocket

_hub: SupportTicketsHub | None = None

_ws_lock = asyncio.Lock()
_ws_tickets: dict[str, float] = {}


def get_support_tickets_hub() -> SupportTicketsHub:
    global _hub
    if _hub is None:
        _hub = SupportTicketsHub()
    return _hub


def _cleanup_expired_ws_tickets_locked(now: float) -> None:
    dead = [k for k, exp in _ws_tickets.items() if exp < now]
    for k in dead:
        _ws_tickets.pop(k, None)


async def issue_support_ws_ticket() -> str:
    async with _ws_lock:
        now = time.monotonic()
        _cleanup_expired_ws_tickets_locked(now)
        raw = secrets.token_urlsafe(24)
        _ws_tickets[raw] = now + 120.0
        return raw


async def consume_support_ws_ticket(raw: str | None) -> bool:
    if not raw:
        return False
    async with _ws_lock:
        now = time.monotonic()
        _cleanup_expired_ws_tickets_locked(now)
        exp = _ws_tickets.pop(raw, None)
        return exp is not None and now <= exp


class SupportTicketsHub:
    """Рассылка событий тикетов админским WebSocket-клиентам."""

    def __init__(self) -> None:
        self._clients: set[WebSocket] = set()

    def register(self, ws: WebSocket) -> None:
        self._clients.add(ws)

    def unregister(self, ws: WebSocket) -> None:
        self._clients.discard(ws)

    async def broadcast(self, payload: dict[str, Any]) -> None:
        dead: list[WebSocket] = []
        for ws in list(self._clients):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.unregister(ws)
