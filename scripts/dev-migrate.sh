#!/usr/bin/env bash
# Alembic upgrade head внутри контейнера api (контейнеры должны быть запущены).
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=lib/common.sh
source "$REPO_ROOT/scripts/lib/common.sh"

echo "→ alembic upgrade head (service: api)"
compose_dev exec -T api alembic upgrade head
