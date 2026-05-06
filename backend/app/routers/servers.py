from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import GameServer

router = APIRouter(prefix="/v1", tags=["servers"])


class GameServerOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    label: str
    connect_host: str | None = Field(default=None, alias="connectHost")
    connect_port: int | None = Field(default=None, alias="connectPort")
    rcon_host: str | None = Field(default=None, alias="rconHost")
    rcon_port: int | None = Field(default=None, alias="rconPort")


@router.get("/servers")
def list_servers(db: Session = Depends(get_db)) -> dict:
    stmt = (
        select(GameServer)
        .where(GameServer.is_active.is_(True))
        .order_by(GameServer.sort_order.asc(), GameServer.id.asc())
    )
    rows = list(db.scalars(stmt).all())
    return {
        "servers": [
            GameServerOut(
                id=s.id,
                label=s.label,
                connect_host=s.connect_host,
                connect_port=s.connect_port,
                rcon_host=s.rcon_host,
                rcon_port=s.rcon_port,
            ).model_dump(by_alias=True)
            for s in rows
        ],
    }
