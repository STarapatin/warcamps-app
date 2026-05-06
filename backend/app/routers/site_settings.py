from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.site_settings_store import (
    get_site_public_settings,
    get_twitch_channel,
    get_twitch_channels,
    get_twitch_default_channel,
)

router = APIRouter(prefix="/v1/settings", tags=["settings"])


@router.get("/public")
def public_settings(db: Session = Depends(get_db)) -> dict:
    return {
        "twitchChannel": get_twitch_channel(db),
        "twitchChannels": get_twitch_channels(db),
        "twitchDefaultChannel": get_twitch_default_channel(db),
        **get_site_public_settings(db),
    }

