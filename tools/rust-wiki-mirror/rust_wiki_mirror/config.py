from __future__ import annotations

import os
from pathlib import Path

# Хосты вики
HOST_EN = "wiki.rustclash.com"
HOST_RU = "ru-wiki.rustclash.com"

SEED_URLS: tuple[str, ...] = (
    f"https://{HOST_RU}/group=itemlist",
    f"https://{HOST_RU}/group=environment",
    f"https://{HOST_EN}/group=itemlist",
    f"https://{HOST_EN}/group=environment",
)

UA = os.environ.get(
    "RUST_WIKI_UA",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
)

# Иконки зеркала (CDN items180): каталог рядом с legacy ``icons/``, не внутри него —
# иначе ``publish`` ломается, если ``icons/`` создан под root (Docker).
WIKI_ITEMS180_PUBLIC_PREFIX = "/data/rust-wiki/wiki-items180"
WIKI_ITEMS180_DIRNAME = "wiki-items180"


def tool_root() -> Path:
    return Path(__file__).resolve().parents[1]


def default_cache_dir() -> Path:
    return tool_root() / ".cache"


def default_storage_state() -> Path:
    raw = os.environ.get("RUST_WIKI_STORAGE_STATE", "").strip()
    if raw:
        return Path(raw).expanduser().resolve()
    return default_cache_dir() / "storage-state.json"


def default_out_dir() -> Path:
    raw = os.environ.get("RUST_WIKI_OUT_DIR", "").strip()
    if raw:
        return Path(raw).expanduser().resolve()
    return tool_root() / "out"


def repo_root_from_env() -> Path:
    raw = os.environ.get("WARCAMPS_REPO_ROOT", "").strip()
    if raw:
        return Path(raw).expanduser().resolve()
    # монорепо: tools/rust-wiki-mirror → родитель дважды
    return tool_root().parents[1]


def default_publish_paths(rr: Path | None = None) -> dict[str, Path]:
    rr = rr or repo_root_from_env()
    base = rr / "web" / "public" / "data" / "rust-wiki"
    scraped = base / "source" / "scraped"
    return {
        "catalog": base / "items.catalog.json",
        "wiki_categories": base / "wiki-categories.json",
        "details_dir": scraped / "details",
        "entities_dir": scraped / "entities",
        "buildings_dir": scraped / "buildings",
        "entities_index": scraped / "entities-index.json",
        "buildings_index": scraped / "buildings-index.json",
        "icons_dir": base / WIKI_ITEMS180_DIRNAME,
        "media_dir": base / "media",
    }
