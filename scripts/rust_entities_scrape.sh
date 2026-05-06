#!/usr/bin/env bash
# Ранее: отдельный Node-прогон entities-scrape. Сущности /entity/… теперь подтягиваются
# обходом ссылок в Python-зеркале (те же сессия Playwright и HTML, что и для предметов).
#
# Из корня репозитория:
#   pip install -r tools/rust-wiki-mirror/requirements.txt
#   playwright install chromium
#   ./tools/rust-wiki-mirror/run.sh login
#   ./tools/rust-wiki-mirror/run.sh all --repo "$(pwd)"
#   ./scripts/rust_wiki_data_refresh.sh   # derived JSON + Postgres
#
# Только JSON в репо без полного fetch: ./tools/rust-wiki-mirror/run.sh parse && ./tools/rust-wiki-mirror/run.sh publish

set -euo pipefail
echo "Скрипт заменён пайплайном tools/rust-wiki-mirror/ (см. комментарии внутри файла)." >&2
exit 1
