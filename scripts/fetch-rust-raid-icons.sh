#!/usr/bin/env bash
# Скачать иконки калькулятора рейда (см. web/public/data/raid-item-icons.manifest.json).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
exec node "$ROOT/scripts/fetch-rust-raid-icons.mjs"
