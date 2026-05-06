from __future__ import annotations

import asyncio
import logging
import threading
from datetime import UTC, datetime
from typing import Any

import websockets
from sqlalchemy import select
from websockets.exceptions import ConnectionClosed

from app.db import get_session_local
from app.live_hub import get_live_hub
from app.models import GameServer
from app.rust_status_parse import hostname_from_status, parse_rust_status_text
from app.rust_webrcon import recv_until_identifier, send_webrcon_command, webrcon_uri

logger = logging.getLogger(__name__)

_worker_tasks: dict[str, asyncio.Task[None]] = {}
_lock = threading.Lock()
_entries: dict[str, dict[str, Any]] = {}


def _iso_now() -> str:
    return datetime.now(tz=UTC).isoformat().replace("+00:00", "Z")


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


def _rcon_error_for_close(e: ConnectionClosed) -> str:
    r = (e.reason or "").lower()
    if "keepalive" in r or "ping timeout" in r:
        return "webrcon_keepalive"
    return "webrcon_disconnected"


def _base_entry(d: dict[str, Any]) -> dict[str, Any]:
    host = (d.get("rconHost") or d.get("connectHost") or "")
    if isinstance(host, str):
        host = host.strip()
    else:
        host = ""
    rcon_ok = bool(d.get("rconPassword") and d.get("rconPort") and host)
    return {
        "id": d["id"],
        "label": d["label"],
        "connectHost": d.get("connectHost"),
        "connectPort": d.get("connectPort"),
        "online": False,
        "players": None,
        "maxPlayers": None,
        "rconConfigured": rcon_ok,
        "webrconConnected": False,
        "hostname": None,
        "rconError": None if rcon_ok else "not_configured",
    }


def _load_server_rows() -> list[dict[str, Any]]:
    SessionLocal = get_session_local()
    with SessionLocal() as db:
        stmt = (
            select(GameServer)
            .where(GameServer.is_active.is_(True))
            .order_by(GameServer.sort_order.asc(), GameServer.id.asc())
        )
        rows = list(db.scalars(stmt).all())
        out: list[dict[str, Any]] = []
        for s in rows:
            out.append(
                {
                    "id": s.id,
                    "label": s.label,
                    "connectHost": s.connect_host,
                    "connectPort": s.connect_port,
                    "rconHost": s.rcon_host,
                    "rconPort": s.rcon_port,
                    "rconPassword": s.rcon_password,
                },
            )
        return out


def _merge_db_rows(rows: list[dict[str, Any]]) -> None:
    with _lock:
        seen: set[str] = set()
        for d in rows:
            seen.add(d["id"])
            if d["id"] not in _entries:
                _entries[d["id"]] = _base_entry(d)
            else:
                cur = _entries[d["id"]]
                cur["label"] = d["label"]
                cur["connectHost"] = d.get("connectHost")
                cur["connectPort"] = d.get("connectPort")
                host = (d.get("rconHost") or d.get("connectHost") or "")
                if isinstance(host, str):
                    host = host.strip()
                else:
                    host = ""
                rcon_ok = bool(d.get("rconPassword") and d.get("rconPort") and host)
                cur["rconConfigured"] = rcon_ok
                if not rcon_ok:
                    cur["online"] = False
                    cur["webrconConnected"] = False
                    cur["rconError"] = "not_configured"
        for sid in list(_entries.keys()):
            if sid not in seen:
                del _entries[sid]


def build_live_payload(poll_interval_sec: float) -> dict[str, Any]:
    with _lock:
        servers = [dict(e) for e in _entries.values()]
    return {
        "type": "serverLive",
        "servers": servers,
        "updatedAt": _iso_now(),
        "pollIntervalSec": poll_interval_sec,
        "transport": "webrcon",
    }


def _patch_entry(server_id: str, **patch: Any) -> None:
    with _lock:
        if server_id in _entries:
            _entries[server_id].update(patch)


async def _publish(settings: Any) -> None:
    hub = get_live_hub()
    payload = build_live_payload(settings.server_live_poll_interval_sec)
    await hub.broadcast(payload)


async def _one_server_worker(row: dict[str, Any], settings: Any) -> None:
    host = (row.get("rconHost") or row.get("connectHost") or "").strip()
    pwd = row.get("rconPassword")
    port = row.get("rconPort")
    sid = row["id"]
    if not pwd or not port or not host:
        return
    pwd = str(pwd).strip()
    port_i = int(port)
    uri = webrcon_uri(host, port_i, pwd)
    counter = 1
    interval = float(settings.server_live_poll_interval_sec)
    recv_to = float(settings.server_live_rcon_timeout_sec)
    base_reconnect = float(settings.server_live_webrcon_reconnect_sec)
    max_backoff = float(settings.server_live_webrcon_max_backoff_sec)
    backoff_sec = base_reconnect
    conn_kw = _webrcon_connect_kwargs(settings)

    while True:
        try:
            async with websockets.connect(uri, **conn_kw) as ws:
                backoff_sec = base_reconnect
                _patch_entry(
                    sid,
                    webrconConnected=True,
                    rconError=None,
                )
                logger.info("webrcon connected %s %s:%s", sid, host, port_i)
                await _publish(settings)
                while True:
                    cid = counter
                    counter += 1
                    if counter > 1_000_000:
                        counter = 1
                    await send_webrcon_command(ws, "status", cid)
                    text = await recv_until_identifier(ws, cid, timeout=recv_to)
                    players, max_p = parse_rust_status_text(text)
                    hn = hostname_from_status(text)
                    if players is not None and max_p is not None:
                        _patch_entry(
                            sid,
                            online=True,
                            players=players,
                            maxPlayers=max_p,
                            hostname=hn,
                            webrconConnected=True,
                            rconError=None,
                        )
                    else:
                        _patch_entry(
                            sid,
                            online=True,
                            players=None,
                            maxPlayers=None,
                            hostname=hn,
                            webrconConnected=True,
                            rconError="parse_status",
                        )
                    await _publish(settings)
                    await asyncio.sleep(interval)
        except asyncio.CancelledError:
            raise
        except ConnectionClosed as e:
            logger.warning(
                "webrcon session end %s: code=%s reason=%r",
                sid,
                e.code,
                e.reason,
            )
            _patch_entry(
                sid,
                online=False,
                webrconConnected=False,
                rconError=_rcon_error_for_close(e),
            )
            await _publish(settings)
        except OSError as e:
            logger.warning("webrcon connect fail %s: %s", sid, e)
            _patch_entry(
                sid,
                online=False,
                webrconConnected=False,
                rconError="webrcon_connect",
            )
            await _publish(settings)
        except Exception as e:  # noqa: BLE001
            logger.exception("webrcon worker %s", sid)
            _patch_entry(
                sid,
                online=False,
                webrconConnected=False,
                rconError=str(e)[:120],
            )
            await _publish(settings)
        sleep_for = min(backoff_sec, max_backoff)
        await asyncio.sleep(sleep_for)
        backoff_sec = min(backoff_sec * 2.0, max_backoff)


async def _supervisor(settings: Any) -> None:
    refresh = 60.0
    while True:
        try:
            rows = await asyncio.to_thread(_load_server_rows)
        except Exception:
            logger.exception("webrcon supervisor: db load")
            await asyncio.sleep(refresh)
            continue

        _merge_db_rows(rows)

        wanted: set[str] = set()
        for d in rows:
            host = (d.get("rconHost") or d.get("connectHost") or "").strip()
            if not d.get("rconPassword") or not d.get("rconPort") or not host:
                continue
            wanted.add(d["id"])
            if d["id"] not in _worker_tasks or _worker_tasks[d["id"]].done():
                t = asyncio.create_task(_one_server_worker(d, settings))
                _worker_tasks[d["id"]] = t

        for sid, task in list(_worker_tasks.items()):
            if sid not in wanted:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
                del _worker_tasks[sid]
                _patch_entry(
                    sid,
                    webrconConnected=False,
                    online=False,
                    rconError="removed",
                )

        await _publish(settings)
        await asyncio.sleep(refresh)


async def run_webrcon_supervisor(settings: Any) -> None:
    try:
        await _supervisor(settings)
    except asyncio.CancelledError:
        for t in list(_worker_tasks.values()):
            t.cancel()
        for t in list(_worker_tasks.values()):
            try:
                await t
            except asyncio.CancelledError:
                pass
        _worker_tasks.clear()
        raise
