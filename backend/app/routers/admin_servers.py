from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps_admin import require_admin_api_secret
from app.models import GameServer

router = APIRouter(
    prefix="/v1/admin/servers",
    tags=["admin-servers"],
    dependencies=[Depends(require_admin_api_secret)],
)


class ServerAdminBody(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str = Field(min_length=1, max_length=200)
    label: str = Field(min_length=1, max_length=500)
    is_active: bool = Field(default=True, alias="isActive")
    sort_order: int = Field(default=0, alias="sortOrder")
    connect_host: str | None = Field(default=None, alias="connectHost", max_length=500)
    connect_port: int | None = Field(default=None, alias="connectPort", ge=1, le=65535)
    rcon_host: str | None = Field(default=None, alias="rconHost", max_length=500)
    rcon_port: int | None = Field(default=None, alias="rconPort", ge=1, le=65535)
    rcon_password: str | None = Field(default=None, alias="rconPassword", max_length=500)


def _server_to_dict(s: GameServer) -> dict:
    return {
        "id": s.id,
        "label": s.label,
        "isActive": s.is_active,
        "sortOrder": s.sort_order,
        "connectHost": s.connect_host,
        "connectPort": s.connect_port,
        "rconHost": s.rcon_host,
        "rconPort": s.rcon_port,
        "rconPassword": s.rcon_password,
    }


@router.get("")
def list_servers_admin(db: Session = Depends(get_db)) -> dict:
    rows = list(
        db.scalars(
            select(GameServer).order_by(GameServer.sort_order.asc(), GameServer.id.asc()),
        ).all(),
    )
    return {"servers": [_server_to_dict(s) for s in rows]}


@router.post("")
def create_server(body: ServerAdminBody, db: Session = Depends(get_db)) -> dict:
    sid = body.id.strip()
    if db.get(GameServer, sid):
        raise HTTPException(status_code=409, detail="id_exists")
    srv = GameServer(
        id=sid,
        label=body.label.strip(),
        is_active=body.is_active,
        sort_order=body.sort_order,
        connect_host=body.connect_host.strip() if body.connect_host else None,
        connect_port=body.connect_port,
        rcon_host=body.rcon_host.strip() if body.rcon_host else None,
        rcon_port=body.rcon_port,
        rcon_password=body.rcon_password.strip() if body.rcon_password else None,
    )
    db.add(srv)
    try:
        db.commit()
    except IntegrityError as err:
        db.rollback()
        raise HTTPException(status_code=409, detail="id_exists") from err
    db.refresh(srv)
    return _server_to_dict(srv)


@router.put("/{server_id}")
def update_server(server_id: str, body: ServerAdminBody, db: Session = Depends(get_db)) -> dict:
    srv = db.get(GameServer, server_id)
    if not srv:
        raise HTTPException(status_code=404, detail="not_found")
    if body.id.strip() != server_id:
        raise HTTPException(status_code=400, detail="id_mismatch")
    srv.label = body.label.strip()
    srv.is_active = body.is_active
    srv.sort_order = body.sort_order
    srv.connect_host = body.connect_host.strip() if body.connect_host else None
    srv.connect_port = body.connect_port
    srv.rcon_host = body.rcon_host.strip() if body.rcon_host else None
    srv.rcon_port = body.rcon_port
    srv.rcon_password = body.rcon_password.strip() if body.rcon_password else None
    db.add(srv)
    db.commit()
    db.refresh(srv)
    return _server_to_dict(srv)


@router.delete("/{server_id}")
def delete_server(server_id: str, db: Session = Depends(get_db)) -> dict:
    srv = db.get(GameServer, server_id)
    if not srv:
        raise HTTPException(status_code=404, detail="not_found")
    db.delete(srv)
    db.commit()
    return {"ok": True}
