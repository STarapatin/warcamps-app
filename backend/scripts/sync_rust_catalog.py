#!/usr/bin/env python3
"""Обновить Postgres из `items.catalog.json` (+ имена из `scraped/details`, если есть).

Полный цикл (derived JSON + Postgres): **`scripts/rust_wiki_data_refresh.sh`**. Заливка зеркала в БД: **`scripts/import_rust_wiki_data.py`**.
Только community ingest + синк: **`scripts/rust_catalog_full_pipeline.sh`** или **`scripts/rust_items_ingest/ingest.py`**.

  docker compose -f compose.yaml -f compose.dev.yaml exec api \\
    bash -lc \"cd /app && PYTHONPATH=/app python3 scripts/sync_rust_catalog.py\"
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# scripts/ лежит в backend/
_APP_ROOT = Path(__file__).resolve().parents[1]
if str(_APP_ROOT) not in sys.path:
    sys.path.insert(0, str(_APP_ROOT))

from app.rust_catalog.sync_from_catalog import (  # noqa: E402
    enrich_catalog_json_from_scraped_details,
    sync_rust_catalog_to_db,
)


def _repo_root() -> Path:
    raw = os.environ.get("WARCAMPS_REPO_ROOT") or os.environ.get("RUST_WIKI_WORKSPACE_ROOT")
    if raw and raw.strip():
        return Path(raw.strip()).resolve()
    if Path("/workspace").is_dir():
        return Path("/workspace").resolve()
    return Path.cwd().resolve()


def main() -> int:
    rr = _repo_root()
    enrich_catalog_json_from_scraped_details(rr)
    return sync_rust_catalog_to_db(rr)


if __name__ == "__main__":
    raise SystemExit(main())
