#!/usr/bin/env python3
"""Сохранить Steam Web API key в app_secrets. Не печатает ключ.

  STEAM_WEB_API_KEY=... python3 scripts/upsert_steam_secret.py
  python3 scripts/upsert_steam_secret.py '<ключ>'

Переменные из backend/.env: DATABASE_URL и т.д.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv(path: Path) -> None:
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


def main() -> int:
    os.chdir(BACKEND_ROOT)
    _load_dotenv(BACKEND_ROOT / ".env")

    key = (sys.argv[1].strip() if len(sys.argv) >= 2 else "").strip()
    if not key:
        key = os.environ.get("STEAM_WEB_API_KEY", "").strip()
    if len(key) < 8:
        print(
            "Укажите ключ: аргументом или STEAM_WEB_API_KEY в окружении / .env",
            file=sys.stderr,
        )
        return 1

    if BACKEND_ROOT not in sys.path:
        sys.path.insert(0, str(BACKEND_ROOT))

    from app.db import get_session_local
    from app.steam_key_store import set_steam_web_api_key

    SessionLocal = get_session_local()
    db = SessionLocal()
    try:
        set_steam_web_api_key(db, plain_key=key)
    finally:
        db.close()

    print("OK: ключ Steam сохранён в БД.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
