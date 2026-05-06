from __future__ import annotations

import secrets
from urllib.parse import parse_qsl, quote, urlencode, urlparse, urlunparse

import httpx
from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import User
from app.steam_key_store import get_steam_web_api_key
from app.session_util import create_session_for_user, delete_session_by_token
from app.constants import NEXT_COOKIE, SESSION_COOKIE, STATE_COOKIE
from app.steam_openid import build_redirect_url, parse_steam_id_from_claimed, verify_steam_response

router = APIRouter(prefix="/v1/auth", tags=["auth"])


def _steam_openid_api_base(request: Request) -> str:
    """Realm/return_to для Steam OpenID.

    В development выравниваем под Host входящего запроса (localhost vs 127.0.0.1 — разные cookie).
    В production всегда публичный URL из конфига.
    """
    s = get_settings()
    if s.node_env == "production":
        return s.resolved_api_public_url().rstrip("/")
    forwarded = request.headers.get("x-forwarded-host")
    host = (forwarded or request.headers.get("host") or "").split(",")[0].strip()
    proto = (
        request.headers.get("x-forwarded-proto") or request.url.scheme or "http"
    ).split(",")[0].strip()
    if host:
        return f"{proto}://{host}".rstrip("/")
    return s.resolved_api_public_url().rstrip("/")


def _cookie_args(*, max_age: int | None = None) -> dict:
    s = get_settings()
    secure = s.node_env == "production"
    out: dict = {
        "httponly": True,
        "samesite": "lax",
        "secure": secure,
        "path": "/",
    }
    if max_age is not None:
        out["max_age"] = max_age
    return out


def _with_session_refresh_flag(next_path: str) -> str:
    """Добавить query-параметр, чтобы фронт сразу перезапросил /v1/me (актуальный аватар после повторного входа)."""
    if not next_path.startswith("/") or next_path.startswith("//"):
        return next_path
    base = urlparse("https://placeholder.invalid" + next_path)
    q = [(k, v) for k, v in parse_qsl(base.query, keep_blank_values=True) if k != "wc_session_refresh"]
    q.append(("wc_session_refresh", "1"))
    new_query = urlencode(q)
    return urlunparse(("", "", base.path, "", new_query, base.fragment))


def _fail_redirect(reason: str) -> Response:
    s = get_settings()
    origin = s.resolved_web_app_origin().rstrip("/")
    loc = f"{origin}/auth/steam?error={quote(reason)}"
    r = Response(status_code=302, headers={"Location": loc})
    r.delete_cookie(STATE_COOKIE, path="/")
    r.delete_cookie(NEXT_COOKIE, path="/")
    return r


async def _fetch_steam_profile(
    steam_id: str,
    db: Session,
) -> tuple[str | None, str | None]:
    api_key = get_steam_web_api_key(db)
    if not api_key:
        return None, None
    url = (
        "https://api.steampowered.com/ISteamUser/GetPlayerSummaries/v0002/"
        f"?key={api_key}&steamids={steam_id}"
    )
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            r = await client.get(url)
            r.raise_for_status()
            data = r.json()
    except Exception:
        return None, None
    players = (
        data.get("response", {}).get("players")
        if isinstance(data, dict)
        else None
    )
    if not players or not isinstance(players, list):
        return None, None
    p0 = players[0] if players else None
    if not isinstance(p0, dict):
        return None, None
    name = p0.get("personaname")
    avatar = p0.get("avatarfull") or p0.get("avatar")
    dn = str(name) if name else None
    av = str(avatar) if avatar else None
    return dn, av


@router.get("/steam")
async def steam_start(
    request: Request,
    next: str | None = Query(None, description="Path на сайте после входа"),
) -> Response:
    state = secrets.token_urlsafe(16)
    api_base = _steam_openid_api_base(request)
    return_to = f"{api_base}/v1/auth/steam/callback?state={quote(state, safe='')}"
    realm = api_base
    loc = build_redirect_url(realm=realm, return_to=return_to)
    r = Response(status_code=302, headers={"Location": loc})
    ca = _cookie_args(max_age=600)
    r.set_cookie(STATE_COOKIE, state, **ca)
    if next and next.startswith("/") and not next.startswith("//"):
        r.set_cookie(NEXT_COOKIE, next[:2048], **ca)
    return r


@router.get("/steam/callback")
async def steam_callback(request: Request, db: Session = Depends(get_db)) -> Response:
    s = get_settings()
    q = dict(request.query_params)
    state_q = q.get("state")
    state_c = request.cookies.get(STATE_COOKIE)
    if not state_q or not state_c or state_q != state_c:
        return _fail_redirect("state_mismatch")

    if not await verify_steam_response(q):
        return _fail_redirect("steam_verify_failed")

    claimed = q.get("openid.claimed_id")
    steam_id = parse_steam_id_from_claimed(claimed)
    if not steam_id:
        return _fail_redirect("steam_verify_failed")

    dn, av = await _fetch_steam_profile(steam_id, db)
    display_name = dn
    avatar_url = av

    try:
        user = db.scalar(select(User).where(User.steam_id == steam_id))
        if user:
            if display_name is not None:
                user.display_name = display_name
            if avatar_url is not None:
                user.avatar_url = avatar_url
        else:
            user = User(
                steam_id=steam_id,
                display_name=display_name,
                avatar_url=avatar_url,
            )
            db.add(user)
        db.commit()
        db.refresh(user)
    except Exception:
        db.rollback()
        return _fail_redirect("user_upsert_failed")

    if user.is_banned:
        return _fail_redirect("account_banned")

    raw_token, _expires = create_session_for_user(db, user_id=user.id)

    next_path = request.cookies.get(NEXT_COOKIE)
    if not next_path or not next_path.startswith("/") or next_path.startswith("//"):
        next_path = s.auth_success_path
    if not next_path.startswith("/"):
        next_path = s.auth_success_path

    next_path = _with_session_refresh_flag(next_path)

    origin = s.resolved_web_app_origin().rstrip("/")
    loc = f"{origin}{next_path}"

    r = Response(status_code=302, headers={"Location": loc})
    r.delete_cookie(STATE_COOKIE, path="/")
    r.delete_cookie(NEXT_COOKIE, path="/")
    session_days = 30
    r.set_cookie(
        SESSION_COOKIE,
        raw_token,
        **_cookie_args(max_age=session_days * 24 * 3600),
    )
    return r


@router.post("/logout")
def logout(request: Request, db: Session = Depends(get_db)) -> JSONResponse:
    token = request.cookies.get(SESSION_COOKIE)
    delete_session_by_token(db, token)
    r = JSONResponse({"ok": True})
    r.delete_cookie(SESSION_COOKIE, path="/")
    r.delete_cookie(STATE_COOKIE, path="/")
    r.delete_cookie(NEXT_COOKIE, path="/")
    return r
