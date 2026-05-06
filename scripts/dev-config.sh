#!/usr/bin/env bash
# Проверить, что compose.yaml + compose.dev.yaml валидны (без запуска).
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=lib/common.sh
source "$REPO_ROOT/scripts/lib/common.sh"

echo "→ compose config (dev overlay)"
compose_dev config "$@"
