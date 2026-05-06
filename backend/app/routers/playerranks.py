from __future__ import annotations

from typing import Any


import httpx
import pymysql
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_session_local
from app.steam_key_store import get_steam_web_api_key

router = APIRouter(prefix="/v1/playerranks", tags=["playerranks"])


class PvpRowOut(BaseModel):
    rank: int
    name: str
    steamId: str
    avatarUrl: str | None = None
    kills: int
    deaths: int
    kd: str
    npcKills: int | None = None
    sleepersKills: int | None = None
    headshots: int | None = None
    respawns: int | None = None
    sdr: str | None = None


class PvpLeaderboardOut(BaseModel):
    rows: list[PvpRowOut]


class PvpMetricsOut(BaseModel):
    uniquePlayers: int
    totalPvpKills: int


def _require_playerranks_mysql(settings: Any) -> None:
    if (
        not settings.playerranks_mysql_host
        or not settings.playerranks_mysql_user
        or not settings.playerranks_mysql_password
    ):
        raise HTTPException(
            status_code=503,
            detail="playerranks mysql is not configured",
        )


def _as_int(v: Any) -> int:
    try:
        return int(v)
    except Exception:  # noqa: BLE001
        return 0


def _bad_words(settings: Any) -> list[str]:
    raw = getattr(settings, "nick_bad_words", None)
    if not raw:
        return []
    if isinstance(raw, str):
        return [w.strip().lower() for w in raw.split(",") if w.strip()]
    if isinstance(raw, list):
        return [str(w).strip().lower() for w in raw if str(w).strip()]
    return []


def _is_bad_nick(name: str, bad: list[str]) -> bool:
    n = (name or "").strip().lower()
    if not n or not bad:
        return False

    # Быстрый safe-проверщик: просто substring-матч по списку слов.
    return any(w in n for w in bad)


def _resolve_steam_api_key() -> str | None:
    db: Session | None = None
    try:
        SessionLocal = get_session_local()
        db = SessionLocal()
    except Exception:
        db = None
    try:
        return get_steam_web_api_key(db)
    finally:
        if db is not None:
            db.close()


def _fetch_steam_avatars(_settings: Any, steam_ids: list[str]) -> dict[str, str]:
    api_key = _resolve_steam_api_key()
    if not api_key or not steam_ids:
        return {}
    out: dict[str, str] = {}
    # API Steam принимает список ids через запятую; идем чанками, чтобы не раздувать URL.
    chunk_size = 100
    try:
        with httpx.Client(timeout=8.0) as client:
            for i in range(0, len(steam_ids), chunk_size):
                batch = [s for s in steam_ids[i : i + chunk_size] if s]
                if not batch:
                    continue
                url = (
                    "https://api.steampowered.com/ISteamUser/GetPlayerSummaries/v0002/"
                    f"?key={api_key}&steamids={','.join(batch)}"
                )
                r = client.get(url)
                r.raise_for_status()
                data = r.json()
                players = (
                    data.get("response", {}).get("players")
                    if isinstance(data, dict)
                    else None
                )
                if not isinstance(players, list):
                    continue
                for p in players:
                    if not isinstance(p, dict):
                        continue
                    sid = str(p.get("steamid") or "").strip()
                    avatar = str(p.get("avatarfull") or p.get("avatar") or "").strip()
                    if sid and avatar:
                        out[sid] = avatar
    except Exception:
        return {}
    return out


@router.get("/pvp-leaderboard", response_model=PvpLeaderboardOut)
def pvp_leaderboard(
    limit: int = Query(default=30, ge=1, le=1000),
) -> PvpLeaderboardOut:
    settings = get_settings()
    _require_playerranks_mysql(settings)
    bad = _bad_words(settings)

    conn = pymysql.connect(
        host=settings.playerranks_mysql_host,
        port=int(settings.playerranks_mysql_port),
        user=settings.playerranks_mysql_user,
        password=settings.playerranks_mysql_password,
        database=settings.playerranks_mysql_database,
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
    )
    try:
        table = settings.playerranks_mysql_table
        # Берем больше, чтобы после фильтра “плохих” ников хватило до limit.
        fetch_limit = min(max(limit * 5, limit + 200), 5000)
        q = f"""
            SELECT
              UserID,
              Name,
              PVPKills,
              NPCKills,
              SleepersKilled,
              HeadShots,
              Deaths,
              Suicides,
              KDR,
              SDR,
              OptOut
            FROM `{table}`
            WHERE OptOut = 0
            ORDER BY PVPKills DESC, Deaths ASC
            LIMIT %s
        """
        with conn.cursor() as cur:
            cur.execute(q, (fetch_limit,))
            rows_raw = cur.fetchall() or []

        out: list[PvpRowOut] = []
        for r in rows_raw:
            name = str(r.get("Name") or "")
            steam_id = str(r.get("UserID") or "")
            if _is_bad_nick(name, bad):
                continue

            kills = _as_int(r.get("PVPKills"))
            deaths = _as_int(r.get("Deaths"))
            if deaths > 0:
                kd_val = kills / deaths
            else:
                kd_val = float(kills)

            npc_k = _as_int(r.get("NPCKills"))
            sleepers_k = _as_int(r.get("SleepersKilled"))
            headshots = _as_int(r.get("HeadShots"))
            respawns = _as_int(r.get("Suicides"))

            # KDR/SDR в таблице часто уже есть, но если пришло пусто — вычислим простым делением.
            kdr_raw = r.get("KDR")
            sdr_raw = r.get("SDR")
            kdr = str(kdr_raw) if kdr_raw is not None else None
            sdr = str(sdr_raw) if sdr_raw is not None else None

            kd_s = kdr.strip() if kdr and kdr.strip() else f"{kd_val:.2f}"
            if sdr and sdr.strip():
                sdr_s = sdr
            else:
                sdr_s = f"{(respawns / deaths) if deaths > 0 else float(respawns):.2f}"

            out.append(
                PvpRowOut(
                    rank=len(out) + 1,
                    name=name,
                    steamId=steam_id,
                    kills=kills,
                    deaths=deaths,
                    kd=kd_s,
                    npcKills=npc_k,
                    sleepersKills=sleepers_k,
                    headshots=headshots,
                    respawns=respawns,
                    sdr=sdr_s,
                ),
            )
            if len(out) >= limit:
                break
        avatars = _fetch_steam_avatars(
            settings,
            [row.steamId for row in out if row.steamId],
        )
        if avatars:
            for row in out:
                row.avatarUrl = avatars.get(row.steamId)
        return PvpLeaderboardOut(rows=out)
    except pymysql.MySQLError as e:
        raise HTTPException(
            status_code=500,
            detail=f"playerranks mysql error: {str(e)[:240]}",
        )
    finally:
        conn.close()


@router.get("/metrics", response_model=PvpMetricsOut)
def pvp_metrics() -> PvpMetricsOut:
    settings = get_settings()
    _require_playerranks_mysql(settings)

    conn = pymysql.connect(
        host=settings.playerranks_mysql_host,
        port=int(settings.playerranks_mysql_port),
        user=settings.playerranks_mysql_user,
        password=settings.playerranks_mysql_password,
        database=settings.playerranks_mysql_database,
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
    )
    try:
        table = settings.playerranks_mysql_table
        q = f"""
            SELECT
              COUNT(*) AS unique_players,
              COALESCE(SUM(PVPKills), 0) AS total_pvp_kills
            FROM `{table}`
        """
        with conn.cursor() as cur:
            cur.execute(q)
            row = cur.fetchone() or {}

        return PvpMetricsOut(
            uniquePlayers=_as_int(row.get("unique_players")),
            totalPvpKills=_as_int(row.get("total_pvp_kills")),
        )
    except pymysql.MySQLError as e:
        raise HTTPException(
            status_code=500,
            detail=f"playerranks mysql error: {str(e)[:240]}",
        )
    finally:
        conn.close()

