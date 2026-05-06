from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any
from urllib.parse import quote

logger = logging.getLogger(__name__)


def webrcon_uri(host: str, port: int, password: str) -> str:
    """Facepunch WebRCON: ws://host:port/{password} (пароль в path, URL-encoded)."""
    safe_host = host.strip()
    if "://" in safe_host:
        raise ValueError("host must be hostname or IP without scheme")
    return f"ws://{safe_host}:{int(port)}/{quote(password, safe='')}"


async def send_webrcon_command(ws: Any, command: str, identifier: int) -> None:
    payload = json.dumps(
        {"Message": command, "Identifier": identifier, "Name": "WebRcon"},
    )
    await ws.send(payload)


async def recv_until_identifier(
    ws: Any,
    want_id: int,
    *,
    timeout: float,
) -> str:
    """Читает сообщения, пока не придёт ответ с нужным Identifier (чат/console отбрасываются)."""
    deadline = time.monotonic() + max(timeout, 1.0)
    for _ in range(2000):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        raw = await asyncio.wait_for(ws.recv(), timeout=min(remaining, 30.0))
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        ident = data.get("Identifier")
        if ident == want_id:
            return str(data.get("Message") or "")
    raise TimeoutError(f"webrcon: no response for identifier {want_id}")
