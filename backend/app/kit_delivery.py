"""Одноразовая отправка команды WebRCON после оплаты (выдача набора)."""

from __future__ import annotations

import logging
from typing import Any

import websockets
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import GameServer, Kit, Order, OrderLine, Subscription, User
from app.rust_webrcon import recv_until_identifier, send_webrcon_command, webrcon_uri

log = logging.getLogger(__name__)


def _webrcon_connect_kwargs(settings: Any) -> dict[str, Any]:
    recv_to = float(settings.server_live_rcon_timeout_sec)
    ping_iv = float(settings.server_live_webrcon_ping_interval_sec)
    out: dict[str, Any] = {"open_timeout": min(recv_to, 15.0)}
    if ping_iv > 0:
        out["ping_interval"] = ping_iv
        out["ping_timeout"] = float(settings.server_live_webrcon_ping_timeout_sec)
    else:
        out["ping_interval"] = None
    return out


async def _run_command_on_server(
    *,
    host: str,
    port: int,
    password: str,
    command: str,
) -> None:
    settings = get_settings()
    uri = webrcon_uri(host, port, password)
    recv_to = float(settings.server_live_rcon_timeout_sec)
    kw = _webrcon_connect_kwargs(settings)
    async with websockets.connect(uri, **kw) as ws:
        cid = 1
        await send_webrcon_command(ws, command, cid)
        await recv_until_identifier(ws, cid, timeout=recv_to)


async def deliver_order_lines_webrcon(db: Session, order: Order) -> None:
    """Для каждой строки заказа: если у набора задана команда — отправить на WebRCON выбранного сервера."""
    user = db.get(User, order.user_id)
    if not user or not (user.steam_id or "").strip():
        log.warning("kit delivery: user %s has no steam_id", order.user_id)
        return

    steam = user.steam_id.strip()
    lines = list(
        db.scalars(select(OrderLine).where(OrderLine.order_id == order.id)).all(),
    )
    settings = get_settings()
    for line in lines:
        kit = db.get(Kit, line.kit_id)
        if not kit:
            continue
        cmd_tpl = (kit.delivery_command or "").strip()
        if not cmd_tpl:
            continue

        server = db.get(GameServer, line.server_id)
        if not server or not server.is_active:
            log.warning(
                "kit delivery: no active game_server for line server_id=%s",
                line.server_id,
            )
            continue
        pwd = (server.rcon_password or "").strip()
        host = (server.rcon_host or server.connect_host or "").strip()
        port = server.rcon_port or server.connect_port
        if not pwd or not host or not port:
            log.warning(
                "kit delivery: incomplete rcon for server %s",
                line.server_id,
            )
            continue

        command = cmd_tpl.replace("{steam_id}", steam).replace("{STEAM_ID}", steam)
        try:
            await _run_command_on_server(
                host=host,
                port=int(port),
                password=pwd,
                command=command,
            )
            log.info(
                "kit delivery ok order=%s kit=%s server=%s",
                order.id,
                line.kit_id,
                line.server_id,
            )
        except Exception:
            log.exception(
                "kit delivery failed order=%s kit=%s server=%s",
                order.id,
                line.kit_id,
                line.server_id,
            )


async def revoke_subscription_webrcon(db: Session, subscription: Subscription) -> bool:
    """Отправка revoke_command при истечении подписки."""
    user = db.get(User, subscription.user_id)
    if not user or not (user.steam_id or "").strip():
        return False
    kit = db.get(Kit, subscription.kit_id)
    if not kit:
        return False
    cmd_tpl = (kit.revoke_command or "").strip()
    if not cmd_tpl:
        return False
    server = db.get(GameServer, subscription.server_id)
    if not server or not server.is_active:
        return False
    pwd = (server.rcon_password or "").strip()
    host = (server.rcon_host or server.connect_host or "").strip()
    port = server.rcon_port or server.connect_port
    if not pwd or not host or not port:
        return False
    steam = user.steam_id.strip()
    command = cmd_tpl.replace("{steam_id}", steam).replace("{STEAM_ID}", steam)
    try:
        await _run_command_on_server(
            host=host,
            port=int(port),
            password=pwd,
            command=command,
        )
        return True
    except Exception:
        log.exception(
            "kit revoke failed sub=%s kit=%s server=%s",
            subscription.id,
            subscription.kit_id,
            subscription.server_id,
        )
        return False
