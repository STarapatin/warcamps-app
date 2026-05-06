#!/usr/bin/env bash
# Обёртка: из корня монорепо или из этой папки.
#   ./tools/rust-wiki-mirror/run.sh login
#   ./tools/rust-wiki-mirror/run.sh all --repo "$(cd "$(dirname "$0")"/../.. && pwd)"
# Узкий fetch+parse (3 эталона): --only-slugs 'item:assault-rifle;entity:bear;building:armored-doorway'
# Из каталога tools/rust-wiki-mirror: --repo должен указывать на корень WarCamps, не на $(pwd):
#   ./run.sh all --repo "$(cd .. && cd .. && pwd)"
set -euo pipefail
MIRROR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PYTHONPATH="$MIRROR${PYTHONPATH:+:$PYTHONPATH}"
exec python3 -m rust_wiki_mirror "$@"
