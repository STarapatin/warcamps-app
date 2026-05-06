#!/usr/bin/env bash
# Прод-стек в фоне (нужен .env в корне с JWT_SECRET, CORS_ORIGINS, API_PUBLIC_URL, WEB_APP_ORIGIN).
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=lib/common.sh
source "$REPO_ROOT/scripts/lib/common.sh"

if [[ ! -f "$REPO_ROOT/.env" ]]; then
  echo "Ошибка: создайте $REPO_ROOT/.env (см. .env.example и compose.prod.yaml)." >&2
  exit 1
fi

echo "→ WarCamps prod: compose up -d --build"
compose_prod up -d --build "$@"
