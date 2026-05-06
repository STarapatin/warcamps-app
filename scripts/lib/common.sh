#!/usr/bin/env bash
# Общие пути и обёртки docker compose для скриптов WarCamps.
# Использование: задайте REPO_ROOT и подключите: source ".../scripts/lib/common.sh"

: "${REPO_ROOT:?REPO_ROOT must be set before sourcing common.sh}"

compose_dev() {
  (cd "$REPO_ROOT" && docker compose -f "$REPO_ROOT/compose.yaml" -f "$REPO_ROOT/compose.dev.yaml" "$@")
}

compose_prod() {
  (cd "$REPO_ROOT" && docker compose -f "$REPO_ROOT/compose.yaml" -f "$REPO_ROOT/compose.prod.yaml" "$@")
}

compose_base() {
  (cd "$REPO_ROOT" && docker compose -f "$REPO_ROOT/compose.yaml" "$@")
}
