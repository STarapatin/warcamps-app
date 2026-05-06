from __future__ import annotations

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.support_tickets_hub import (
    consume_support_ws_ticket,
    get_support_tickets_hub,
)

router = APIRouter(tags=["support-tickets-ws"])


@router.websocket("/v1/ws/admin/support-tickets")
async def admin_support_tickets_ws(websocket: WebSocket) -> None:
    """Доставка событий по созданию/обновлению тикетов подписчикам (список — через GET админки)."""
    await websocket.accept()
    qs_ticket = websocket.query_params.get("ticket") or ""
    if not await consume_support_ws_ticket(qs_ticket):
        await websocket.close(code=1008)
        return

    hub = get_support_tickets_hub()
    hub.register(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        hub.unregister(websocket)
