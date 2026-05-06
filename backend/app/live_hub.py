from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger(__name__)

_hub: "ServerLiveHub | None" = None


def get_live_hub() -> "ServerLiveHub":
    global _hub
    if _hub is None:
        _hub = ServerLiveHub()
    return _hub


class ServerLiveHub:
    """Рассылка снимков server-live по WebSocket (источник — WebRCON-супервизор)."""

    def __init__(self) -> None:
        self._clients: set[WebSocket] = set()
        self.last_payload: dict[str, Any] = {
            "type": "serverLive",
            "servers": [],
            "updatedAt": None,
        }

    def register(self, ws: WebSocket) -> None:
        self._clients.add(ws)

    def unregister(self, ws: WebSocket) -> None:
        self._clients.discard(ws)

    async def broadcast(self, payload: dict[str, Any]) -> None:
        self.last_payload = payload
        dead: list[WebSocket] = []
        for ws in list(self._clients):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.unregister(ws)


def _iso_now() -> str:
    return datetime.now(tz=UTC).isoformat().replace("+00:00", "Z")


def build_server_live_snapshot(
    poll_interval_sec: float,
    _rcon_timeout: float,
) -> dict[str, Any]:
    """Снимок для HTTP GET (копия последнего broadcast)."""
    from app.db import get_session_local

    try:
        get_session_local()
    except RuntimeError:
        return {
            "type": "serverLive",
            "servers": [],
            "updatedAt": _iso_now(),
            "pollIntervalSec": poll_interval_sec,
            "error": "database_not_configured",
        }

    from app.webrcon_supervisor import build_live_payload

    return build_live_payload(poll_interval_sec)
