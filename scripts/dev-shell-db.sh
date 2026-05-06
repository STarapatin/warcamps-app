#!/usr/bin/env bash
# psql в контейнере Postgres (пользователь/БД по умолчанию из compose).
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=lib/common.sh
source "$REPO_ROOT/scripts/lib/common.sh"

compose_dev exec -it db psql -U warcamps -d warcamps "$@"
