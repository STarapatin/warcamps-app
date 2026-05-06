from __future__ import annotations

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.config import get_settings
from app.live_hub import build_server_live_snapshot, get_live_hub

router = APIRouter(prefix="/v1", tags=["server-live"])


@router.get("/server-live")
def server_live_snapshot() -> dict:
    """Разовый снимок (тот же формат, что и по WebSocket)."""
    s = get_settings()
    return build_server_live_snapshot(
        s.server_live_poll_interval_sec,
        s.server_live_rcon_timeout_sec,
    )


@router.websocket("/ws/server-live")
async def server_live_ws(websocket: WebSocket) -> None:
    await websocket.accept()
    hub = get_live_hub()
    hub.register(websocket)
    try:
        await websocket.send_json(hub.last_payload)
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        hub.unregister(websocket)
