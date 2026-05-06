#!/usr/bin/env bash
# Быстрая проверка без Docker: валидность compose dev + сборка web.
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=lib/common.sh
source "$REPO_ROOT/scripts/lib/common.sh"

echo "→ compose config (dev)"
compose_dev config >/dev/null
echo "  OK"

echo "→ npm run build (web)"
(cd "$REPO_ROOT/web" && npm run build)
echo "→ verify-local: готово"
