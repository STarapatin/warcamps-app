#!/usr/bin/env bash
# Поднять локальный стек с hot reload (db, redis, api, web).
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=lib/common.sh
source "$REPO_ROOT/scripts/lib/common.sh"

echo "→ WarCamps dev: compose up --build (корень: $REPO_ROOT)"
compose_dev up --build "$@"
