#!/usr/bin/env bash
# Сборка web/public/data/rust-wiki/items.catalog.json из source/*.json
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
exec node "$ROOT/scripts/build-rust-wiki-catalog.mjs"
