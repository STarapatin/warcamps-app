#!/usr/bin/env bash
# Логи dev-стека. По умолчанию — follow всех сервисов.
# Пример: ./scripts/dev-logs.sh api
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=lib/common.sh
source "$REPO_ROOT/scripts/lib/common.sh"

if [[ $# -eq 0 ]]; then
  compose_dev logs -f
else
  compose_dev logs -f "$@"
fi
