#!/usr/bin/env bash
# Единая точка входа: пересобрать derived JSON Rust Wiki и залить каталог в Postgres.
#
# Источник предметов/деталей — локальное зеркало (Python):
#   ./tools/rust-wiki-mirror/run.sh login
#   ./tools/rust-wiki-mirror/run.sh all --repo "$ROOT"
# → web/public/data/rust-wiki/items.catalog.json, wiki-categories.json, source/scraped/details|entities|buildings, media/, иконки.
#
# Шаги:
#   1) опционально: community-каталог (Node) — только WITH_COMMUNITY_CATALOG=1
#   2) wiki-calc-snapshot.json + wiki-calc-typed.json из details (Node)
#   3) enrich + sync rust_catalog_* в Postgres
#
# Из корня репозитория:
#   ./scripts/rust_wiki_data_refresh.sh
#   SKIP_DB=1 ./scripts/rust_wiki_data_refresh.sh
#   WITH_COMMUNITY_INGEST=1 ./scripts/rust_wiki_data_refresh.sh
#
# Синк в БД без Docker (если поднят Postgres и задан DATABASE_URL):
#   DATABASE_URL=postgresql://warcamps:warcamps@127.0.0.1:5432/warcamps ./scripts/rust_wiki_data_refresh.sh

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

DC=(docker compose -f "$ROOT/compose.yaml" -f "$ROOT/compose.dev.yaml")

if [[ "${WITH_COMMUNITY_CATALOG:-0}" == "1" ]]; then
  echo "== rust wiki: build-rust-wiki-catalog (community) =="
  node "$ROOT/scripts/build-rust-wiki-catalog.mjs"
else
  echo "== rust wiki: пропуск build-rust-wiki-catalog (задайте WITH_COMMUNITY_CATALOG=1 для community JSON) =="
fi

echo "== rust wiki: extract-wiki-calc-snapshot =="
node "$ROOT/scripts/extract-wiki-calc-snapshot.mjs"

echo "== rust wiki: build-wiki-calc-typed =="
node "$ROOT/scripts/build-wiki-calc-typed.mjs"

if [[ "${WITH_COMMUNITY_INGEST:-0}" == "1" ]]; then
  echo "== rust wiki: community ingest (icons + items.catalog) в api =="
  "${DC[@]}" exec api python3 /workspace/scripts/rust_items_ingest/ingest.py --no-sync-db
fi

if [[ "${SKIP_DB:-0}" == "1" ]]; then
  echo "SKIP_DB=1 — Postgres не трогаем."
  echo "OK rust_wiki_data_refresh (без БД)"
  exit 0
fi

_sync_db_docker() {
  echo "== rust wiki: sync rust_catalog_* в Postgres (docker api) =="
  "${DC[@]}" exec api bash -lc 'cd /app && PYTHONPATH=/app python3 scripts/sync_rust_catalog.py'
}

_sync_db_local() {
  echo "== rust wiki: sync rust_catalog_* в Postgres (локальный Python) =="
  export WARCAMPS_REPO_ROOT="$ROOT"
  (cd "$ROOT/backend" && PYTHONPATH=. python3 scripts/sync_rust_catalog.py)
}

if [[ -n $("${DC[@]}" ps --status running -q api 2>/dev/null) ]]; then
  _sync_db_docker
elif [[ -n "${DATABASE_URL:-}" ]]; then
  _sync_db_local
else
  echo "Предупреждение: сервис api не запущен в compose и DATABASE_URL не задан — шаг Postgres пропущен." >&2
  echo "Запустите стек и повторите, или: DATABASE_URL=... $0" >&2
  exit 1
fi

echo "OK rust_wiki_data_refresh"
