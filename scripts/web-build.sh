#!/usr/bin/env bash
# Production-сборка Next.js на хосте.
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

cd "$REPO_ROOT/web"
echo "→ npm run build (web)"
npm run build
