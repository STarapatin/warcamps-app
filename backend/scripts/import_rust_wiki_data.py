#!/usr/bin/env python3
"""Импорт локальных JSON Rust Wiki в Postgres (таблицы rust_catalog_*).

Ожидается дерево как после `python -m rust_wiki_mirror publish`:
  web/public/data/rust-wiki/items.catalog.json
  web/public/data/rust-wiki/source/scraped/details/*.json
  web/public/data/rust-wiki/source/scraped/entities-index.json (опционально)
  web/public/data/rust-wiki/source/scraped/entities/*.json (опционально)

  cd backend && PYTHONPATH=. python3 scripts/import_rust_wiki_data.py

То же, что enrich + sync_rust_catalog, но явное имя для пайплайна зеркала.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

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
