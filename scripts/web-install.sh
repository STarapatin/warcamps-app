#!/usr/bin/env bash
# Установка зависимостей фронта на хосте (перед первым docker compose dev или для IDE).
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

cd "$REPO_ROOT/web"
echo "→ npm ci (web)"
npm ci
