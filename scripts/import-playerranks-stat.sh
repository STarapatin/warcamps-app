#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

SERVICE_NAME="playerranks-mysql"
MYSQL_USER="warcamps_user"
MYSQL_PASSWORD="hk3yz75pljk9"
MYSQL_DB="warcamps"
MYSQL_TABLE="playerranksdb"
STAT_SQL="/home/ghost/stat.sql"

MAX_WAIT_SEC=180
SLEEP_SEC=3

echo "→ Waiting for MySQL to be reachable (up to ${MAX_WAIT_SEC}s)…"
deadline=$((SECONDS + MAX_WAIT_SEC))
while :; do
  set +e
  docker compose -f compose.yaml -f compose.dev.yaml exec -T "${SERVICE_NAME}" \
    mariadb -u"${MYSQL_USER}" -p"${MYSQL_PASSWORD}" "${MYSQL_DB}" \
    -e "SELECT 1;" >/dev/null 2>&1
  ok=$?
  set -e
  if [ "${ok}" -eq 0 ]; then
    break
  fi

  if [ "${SECONDS}" -ge "${deadline}" ]; then
    echo "× Timeout: MySQL not reachable."
    exit 1
  fi

  sleep "${SLEEP_SEC}"
done

echo "→ Importing ${REPO_ROOT}/stat.sql into ${MYSQL_DB}.${MYSQL_TABLE}…"
if [ ! -f "${STAT_SQL}" ]; then
  echo "× Missing stat.sql at: ${STAT_SQL}"
  exit 1
fi

echo "→ Ensuring table exists (may create schema from INSERT columns)…"
set +e
docker compose -f compose.yaml -f compose.dev.yaml exec -T "${SERVICE_NAME}" \
  mariadb -u"${MYSQL_USER}" -p"${MYSQL_PASSWORD}" "${MYSQL_DB}" \
  -e "SELECT COUNT(*) AS c FROM information_schema.tables WHERE table_schema='${MYSQL_DB}' AND table_name='${MYSQL_TABLE}';" \
  >/tmp/playerranks_table_check.txt 2>/dev/null
set -e

TABLE_COUNT="$(
  awk 'END{gsub(/[[:space:]]/,""); print ($1 || 0)}' /tmp/playerranks_table_check.txt 2>/dev/null
)"
if [ "${TABLE_COUNT}" != "0" ]; then
  echo "✓ Table ${MYSQL_DB}.${MYSQL_TABLE} already exists."
else
  echo "→ Creating ${MYSQL_DB}.${MYSQL_TABLE} schema from ${STAT_SQL} column list…"
  CREATE_SQL="$(
    python3 - <<'PY'
import re
from pathlib import Path

stat_sql = Path("/home/ghost/stat.sql")
txt = stat_sql.read_text(encoding="utf-8", errors="ignore")
start = txt.lower().find("insert into")
if start < 0:
    raise SystemExit("Could not find INSERT INTO in stat.sql")
open_idx = txt.find("(", start)
if open_idx < 0:
    raise SystemExit("Could not find opening '(' in stat.sql")
close_marker = ") VALUES"
close_idx = txt.upper().find(close_marker, open_idx)
if close_idx < 0:
    raise SystemExit("Could not find ') VALUES' in stat.sql")
cols_raw = txt[open_idx + 1 : close_idx]
cols = [c.strip() for c in cols_raw.split(",") if c.strip()]

def col_type(name: str) -> str:
    n = name.strip()
    if n in ("Name", "Status", "Clan", "TimePlayed"):
        return "VARCHAR(255)"
    if n == "UserID":
        return "BIGINT UNSIGNED"
    if n in ("ActiveDate",):
        return "DATETIME"
    if n in ("KDR", "SDR"):
        return "DOUBLE"
    if "Distance" in n:
        return "DOUBLE"
    # Everything else in this dump is integer-like in uMod
    return "BIGINT"

parts = []
for c in cols:
    parts.append(f"`{c}` {col_type(c)}")

# No strict PK assumption (uMod might not use it); keep it simple for compatibility.
sql = "CREATE TABLE IF NOT EXISTS `%(db)s`.`%(table)s` (%(cols)s) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;" % {
    "db": "warcamps",
    "table": "playerranksdb",
    "cols": ", ".join(parts),
}
print(sql)
PY
  )"

  docker compose -f compose.yaml -f compose.dev.yaml exec -T "${SERVICE_NAME}" \
    mariadb -u"${MYSQL_USER}" -p"${MYSQL_PASSWORD}" "${MYSQL_DB}" -e "${CREATE_SQL}"
  echo "✓ Schema created."
fi

echo "→ Importing ${STAT_SQL} into ${MYSQL_DB}.${MYSQL_TABLE}…"
docker compose -f compose.yaml -f compose.dev.yaml exec -T "${SERVICE_NAME}" \
  mariadb -u"${MYSQL_USER}" -p"${MYSQL_PASSWORD}" "${MYSQL_DB}" < "${STAT_SQL}"

echo "✓ Import finished."

