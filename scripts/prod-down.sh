#!/usr/bin/env bash
# Остановить прод-стек.
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=lib/common.sh
source "$REPO_ROOT/scripts/lib/common.sh"

echo "→ WarCamps prod: compose down"
compose_prod down "$@"
