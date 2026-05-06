#!/usr/bin/env bash
# Полный цикл Rust-каталога: community ingest → иконки → items.catalog.json → Postgres.
#
# Полный дамп вики (HTML→JSON) — локально: tools/rust-wiki-mirror/run.sh
#
# Запуск из корня монорепо:
#   ./scripts/rust_catalog_full_pipeline.sh

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

DC=(docker compose -f compose.yaml -f compose.dev.yaml)

echo "== 1/2 ingest: community JSON, PNG, items.catalog.json =="
"${DC[@]}" exec api python3 /workspace/scripts/rust_items_ingest/ingest.py --no-sync-db

echo "== 2/2 синк rust_catalog_* в Postgres (pickup scraped/details если лежат в дереве сайта) =="
"${DC[@]}" exec api python3 /workspace/scripts/rust_items_ingest/ingest.py --sync-only

echo "OK rust_catalog_full_pipeline"
