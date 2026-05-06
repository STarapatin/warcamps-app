#!/usr/bin/env bash
# ESLint для web на хосте.
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

cd "$REPO_ROOT/web"
echo "→ npm run lint (web)"
npm run lint
