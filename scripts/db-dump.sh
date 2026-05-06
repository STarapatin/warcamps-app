#!/usr/bin/env bash
# Дамп Postgres из контейнера db в SQL-файл.
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=lib/common.sh
source "$REPO_ROOT/scripts/lib/common.sh"

DB_USER="${POSTGRES_USER:-warcamps}"
DB_NAME="${POSTGRES_DB:-warcamps}"
STAMP="$(date +"%Y%m%d-%H%M%S")"
OUT_FILE="${1:-$REPO_ROOT/backups/db-$STAMP.sql}"
OUT_DIR="$(dirname "$OUT_FILE")"

mkdir -p "$OUT_DIR"

echo "→ Экспорт БД '$DB_NAME' в $OUT_FILE"
compose_dev exec -T db pg_dump -U "$DB_USER" -d "$DB_NAME" > "$OUT_FILE"
echo "✓ Готово: $OUT_FILE"
