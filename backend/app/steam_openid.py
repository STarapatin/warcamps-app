from __future__ import annotations

import urllib.parse
from typing import Any

import httpx

STEAM_OPENID = "https://steamcommunity.com/openid/login"


def build_redirect_url(*, realm: str, return_to: str) -> str:
    params = {
        "openid.ns": "http://specs.openid.net/auth/2.0",
        "openid.mode": "checkid_setup",
        "openid.return_to": return_to,
        "openid.realm": realm,
        "openid.identity": "http://specs.openid.net/auth/2.0/identifier_select",
        "openid.claimed_id": "http://specs.openid.net/auth/2.0/identifier_select",
    }
    q = urllib.parse.urlencode(params)
    return f"{STEAM_OPENID}?{q}"


def parse_steam_id_from_claimed(claimed_id: str | None) -> str | None:
    if not claimed_id:
        return None
    prefix = "https://steamcommunity.com/openid/id/"
    if not claimed_id.startswith(prefix):
        return None
    return claimed_id.removeprefix(prefix) or None


async def verify_steam_response(query: dict[str, Any]) -> bool:
    body: dict[str, str] = {}
    for k, v in query.items():
        sk = str(k)
        if not sk.startswith("openid."):
            continue
        if isinstance(v, list):
            body[sk] = str(v[0]) if v else ""
        else:
            body[sk] = str(v) if v is not None else ""

    body["openid.mode"] = "check_authentication"
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.post(STEAM_OPENID, data=body)
        r.raise_for_status()
        text = r.text
    return "is_valid:true" in text
