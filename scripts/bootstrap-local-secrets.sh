#!/usr/bin/env bash
# Генерирует backend/.env, корневой .env и web/.env.local с ADMIN_API_SECRET + JWT_SECRET +
# ADMIN_PASSWORD + NEXT_PUBLIC_ADMIN_PATH.
# Не добавляет Steam-ключ: его переносите в БД: см. backend/scripts/upsert_steam_secret.py
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO"

ADMIN="$(python3 -c "import secrets; print(secrets.token_urlsafe(40))")"
JWT="$(python3 -c "import secrets; print(secrets.token_urlsafe(48))")"
ADMIN_PASSWORD="$(python3 -c "import secrets; print(secrets.token_urlsafe(24))")"
ADMIN_PATH="$(python3 -c "import secrets; print('/admin-' + secrets.token_hex(6))")"

BE="$REPO/backend/.env"
WE="$REPO/web/.env.local"
ROOT_ENV="$REPO/.env"

write_backend() {
  cat >"$BE" <<EOF
PORT=4000
HOST=0.0.0.0
NODE_ENV=development
DATABASE_URL=postgresql://warcamps:warcamps@127.0.0.1:5432/warcamps
REDIS_URL=redis://127.0.0.1:6379
API_PUBLIC_URL=http://localhost:4000
WEB_APP_ORIGIN=http://localhost:3000
CORS_ORIGINS=http://localhost:3000,http://127.0.0.1:3000,http://[::1]:3000
JWT_SECRET=${JWT}
ADMIN_API_SECRET=${ADMIN}
LOG_LEVEL=info
EOF
}

write_web() {
  cat >"$WE" <<EOF
# Браузер → API (чекаут, /v1/me). Серверный прокси админки сам подставит http://api:… в Docker.
NEXT_PUBLIC_API_URL=http://localhost:4000
NEXT_PUBLIC_ADMIN_PATH=${ADMIN_PATH}
ADMIN_PASSWORD=${ADMIN_PASSWORD}
ADMIN_API_SECRET=${ADMIN}
EOF
}

write_root() {
  cat >"$ROOT_ENV" <<EOF
# Для docker compose: не задавайте API_URL=http://localhost — web в контейнере не достучится до API.
NEXT_PUBLIC_API_URL=http://localhost:4000
NEXT_PUBLIC_ADMIN_PATH=${ADMIN_PATH}
ADMIN_PASSWORD=${ADMIN_PASSWORD}
ADMIN_API_SECRET=${ADMIN}
EOF
}

write_backend
write_web
write_root

echo "→ Записаны: backend/.env, web/.env.local, .env (корень)"
echo "→ Админка: путь ${ADMIN_PATH}"
echo "→ Админка: пароль ${ADMIN_PASSWORD}"
echo "→ Steam: STEAM_WEB_API_KEY=... python3 backend/scripts/upsert_steam_secret.py"
echo "   или один раз: python3 backend/scripts/upsert_steam_secret.py '<ключ>'"
