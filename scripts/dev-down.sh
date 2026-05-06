#!/usr/bin/env bash
# Остановить и убрать контейнеры dev-стека (данные в volume сохраняются).
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=lib/common.sh
source "$REPO_ROOT/scripts/lib/common.sh"

echo "→ WarCamps dev: compose down"
compose_dev down "$@"
