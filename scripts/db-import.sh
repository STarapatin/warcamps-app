#!/usr/bin/env bash
# Импорт SQL-дампа в Postgres контейнер db.
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=lib/common.sh
source "$REPO_ROOT/scripts/lib/common.sh"

if [[ $# -lt 1 ]]; then
  echo "Использование: $0 <dump.sql|dump.sql.gz>"
  exit 1
fi

IN_FILE="$1"
if [[ ! -f "$IN_FILE" ]]; then
  echo "Файл не найден: $IN_FILE"
  exit 1
fi

DB_USER="${POSTGRES_USER:-warcamps}"
DB_NAME="${POSTGRES_DB:-warcamps}"

echo "→ Импорт '$IN_FILE' в БД '$DB_NAME'"
if [[ "$IN_FILE" == *.gz ]]; then
  gunzip -c "$IN_FILE" | compose_dev exec -T db psql -v ON_ERROR_STOP=1 -U "$DB_USER" -d "$DB_NAME"
else
  compose_dev exec -T db psql -v ON_ERROR_STOP=1 -U "$DB_USER" -d "$DB_NAME" < "$IN_FILE"
fi
echo "✓ Импорт завершён"
