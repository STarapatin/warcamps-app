from __future__ import annotations

import json
import re

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import AppSecret

TWITCH_CHANNEL_KEY = "twitch_channel"
TWITCH_CHANNELS_KEY = "twitch_channels"
TWITCH_DEFAULT_CHANNEL_KEY = "twitch_default_channel"
SITE_PUBLIC_SETTINGS_KEY = "site_public_settings_json"
_TWITCH_CHANNEL_RE = re.compile(r"^[A-Za-z0-9_]{3,25}$")


def _normalize_channel(channel: str) -> str:
    v = channel.strip().lower()
    if not _TWITCH_CHANNEL_RE.match(v):
        raise ValueError("invalid_twitch_channel")
    return v


def normalize_channels(channels: list[str]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for c in channels:
        n = _normalize_channel(c)
        if n not in seen:
            seen.add(n)
            out.append(n)
    return out


def _read_secret(db: Session, key: str) -> str | None:
    row = db.get(AppSecret, key)
    if row is None or not row.value or not row.value.strip():
        return None
    return row.value.strip()


def _write_secret(db: Session, key: str, value: str | None) -> None:
    row = db.get(AppSecret, key)
    if value is None or not value.strip():
        if row is not None:
            db.delete(row)
        return
    v = value.strip()
    if row is None:
        db.add(AppSecret(key=key, value=v))
    else:
        row.value = v


def get_twitch_channel(db: Session | None) -> str | None:
    channels = get_twitch_channels(db)
    return channels[0] if channels else None


def get_twitch_channels(db: Session | None) -> list[str]:
    if db is not None:
        raw_many = _read_secret(db, TWITCH_CHANNELS_KEY)
        if raw_many:
            parsed = [x.strip() for x in raw_many.split(",") if x.strip()]
            try:
                channels = normalize_channels(parsed)
            except ValueError:
                channels = []
            if channels:
                return channels

        raw_single = _read_secret(db, TWITCH_CHANNEL_KEY)
        if raw_single:
            try:
                return [_normalize_channel(raw_single)]
            except ValueError:
                pass

    env = get_settings().twitch_channel
    if not env:
        return []
    try:
        return [_normalize_channel(env)]
    except ValueError:
        return []


def get_twitch_default_channel(db: Session | None) -> str | None:
    channels = get_twitch_channels(db)
    if not channels:
        return None
    if db is not None:
        raw_default = _read_secret(db, TWITCH_DEFAULT_CHANNEL_KEY)
        if raw_default:
            try:
                d = _normalize_channel(raw_default)
                if d in channels:
                    return d
            except ValueError:
                pass
    return channels[0]


def set_twitch_channel(db: Session, *, channel: str | None) -> None:
    if not channel or not channel.strip():
        _write_secret(db, TWITCH_CHANNEL_KEY, None)
        _write_secret(db, TWITCH_CHANNELS_KEY, None)
        _write_secret(db, TWITCH_DEFAULT_CHANNEL_KEY, None)
        db.commit()
        return
    normalized = _normalize_channel(channel)
    _write_secret(db, TWITCH_CHANNEL_KEY, normalized)
    _write_secret(db, TWITCH_CHANNELS_KEY, normalized)
    _write_secret(db, TWITCH_DEFAULT_CHANNEL_KEY, normalized)
    db.commit()


def set_twitch_channels(
    db: Session,
    *,
    channels: list[str] | None,
    default_channel: str | None,
) -> None:
    if not channels:
        _write_secret(db, TWITCH_CHANNELS_KEY, None)
        _write_secret(db, TWITCH_DEFAULT_CHANNEL_KEY, None)
        _write_secret(db, TWITCH_CHANNEL_KEY, None)
        db.commit()
        return

    normalized = normalize_channels(channels)
    default_value = None
    if default_channel and default_channel.strip():
        d = _normalize_channel(default_channel)
        if d not in normalized:
            raise ValueError("default_not_in_list")
        default_value = d
    if default_value is None:
        default_value = normalized[0]

    _write_secret(db, TWITCH_CHANNELS_KEY, ",".join(normalized))
    _write_secret(db, TWITCH_DEFAULT_CHANNEL_KEY, default_value)
    _write_secret(db, TWITCH_CHANNEL_KEY, default_value)
    db.commit()


def get_site_public_settings(db: Session | None) -> dict:
    if db is None:
        return {}
    raw = _read_secret(db, SITE_PUBLIC_SETTINGS_KEY)
    if not raw:
        return {}
    try:
        obj = json.loads(raw)
    except Exception:
        return {}
    return obj if isinstance(obj, dict) else {}


def set_site_public_settings(db: Session, data: dict) -> None:
    payload = json.dumps(data, ensure_ascii=False)
    _write_secret(db, SITE_PUBLIC_SETTINGS_KEY, payload)
    db.commit()


def is_shop_enabled(db: Session | None) -> bool:
    """Если в site_public_settings задано shopEnabled: false — витрина и заказы недоступны."""
    if db is None:
        return True
    v = get_site_public_settings(db).get("shopEnabled")
    return v is not False

