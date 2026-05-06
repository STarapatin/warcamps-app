#!/usr/bin/env bash
# Интерактивная оболочка в контейнере web.
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=lib/common.sh
source "$REPO_ROOT/scripts/lib/common.sh"

compose_dev exec web sh
