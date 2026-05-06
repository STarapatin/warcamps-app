#!/usr/bin/env bash
# Интерактивная оболочка в контейнере api (bash или sh).
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=lib/common.sh
source "$REPO_ROOT/scripts/lib/common.sh"

# Образ slim: обычно есть только sh
compose_dev exec -it api sh
