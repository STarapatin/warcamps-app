"""Копирование out/ → web/public/data/rust-wiki/ (JSON + scraped)."""

from __future__ import annotations

import errno
import json
import shutil
import sys
from pathlib import Path

from .config import (
    WIKI_ITEMS180_PUBLIC_PREFIX,
    default_out_dir,
    default_publish_paths,
    repo_root_from_env,
)

# Старый префикс в items.catalog.json до переноса каталога (см. config.WIKI_ITEMS180_*).
_LEGACY_ICON_PREFIX = "/data/rust-wiki/icons/items180"


def _migrate_catalog_icon_prefix_if_needed(catalog_path: Path) -> None:
    """Обновить iconBase/iconUrl в опубликованном каталоге (старый путь → wiki-items180)."""
    try:
        raw = catalog_path.read_text(encoding="utf8")
    except OSError:
        return
    if _LEGACY_ICON_PREFIX not in raw:
        return
    data = json.loads(raw)
    changed = False
    if data.get("iconBase") == _LEGACY_ICON_PREFIX:
        data["iconBase"] = WIKI_ITEMS180_PUBLIC_PREFIX
        changed = True
    items = data.get("items")
    if isinstance(items, list):
        prefix_slash = _LEGACY_ICON_PREFIX + "/"
        for item in items:
            if not isinstance(item, dict):
                continue
            url = item.get("iconUrl")
            if isinstance(url, str) and url.startswith(prefix_slash):
                item["iconUrl"] = WIKI_ITEMS180_PUBLIC_PREFIX + url[len(_LEGACY_ICON_PREFIX) :]
                changed = True
    if changed:
        catalog_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf8")


def _is_access_denied(exc: BaseException) -> bool:
    if isinstance(exc, PermissionError):
        return True
    return isinstance(exc, OSError) and getattr(exc, "errno", None) in (errno.EACCES, errno.EPERM)


def publish_mirror(*, out_dir: Path | None = None, rr: Path | None = None) -> None:
    out_dir = (out_dir or default_out_dir()).resolve()
    rr = (rr or repo_root_from_env()).resolve()
    pub = default_publish_paths(rr)

    src_details = out_dir / "scraped" / "details"
    src_entities = out_dir / "scraped" / "entities"
    src_cat = out_dir / "items.catalog.json"
    src_idx = out_dir / "scraped" / "entities-index.json"
    src_slug = out_dir / "rustclash-rust-id-to-slug.json"
    src_rel = out_dir / "scraped" / "relationships.json"
    src_icons = out_dir / "icons" / "items180"
    src_wc = out_dir / "wiki-categories.json"
    src_buildings = out_dir / "scraped" / "buildings"
    src_bidx = out_dir / "scraped" / "buildings-index.json"
    src_media = out_dir / "media"

    if not src_cat.is_file():
        raise SystemExit(f"Нет {src_cat} — сначала parse")

    pub["details_dir"].parent.mkdir(parents=True, exist_ok=True)
    pub["entities_dir"].mkdir(parents=True, exist_ok=True)
    pub["buildings_dir"].mkdir(parents=True, exist_ok=True)

    if src_details.is_dir():
        shutil.rmtree(pub["details_dir"], ignore_errors=True)
        shutil.copytree(src_details, pub["details_dir"])
    if src_entities.is_dir():
        shutil.rmtree(pub["entities_dir"], ignore_errors=True)
        shutil.copytree(src_entities, pub["entities_dir"])
    if src_buildings.is_dir():
        shutil.rmtree(pub["buildings_dir"], ignore_errors=True)
        shutil.copytree(src_buildings, pub["buildings_dir"])

    scraped_root = pub["details_dir"].parent

    shutil.copy2(src_cat, pub["catalog"])
    _migrate_catalog_icon_prefix_if_needed(pub["catalog"])
    if src_idx.is_file():
        shutil.copy2(src_idx, pub["entities_index"])
    if src_slug.is_file():
        shutil.copy2(src_slug, scraped_root / "rustclash-rust-id-to-slug.json")
    if src_rel.is_file():
        shutil.copy2(src_rel, scraped_root / "relationships.json")
    if src_wc.is_file():
        shutil.copy2(src_wc, pub["wiki_categories"])
    if src_bidx.is_file():
        shutil.copy2(src_bidx, pub["buildings_index"])

    if src_media.is_dir():
        try:
            pub["media_dir"].parent.mkdir(parents=True, exist_ok=True)
            if pub["media_dir"].exists():
                shutil.rmtree(pub["media_dir"], ignore_errors=True)
            shutil.copytree(src_media, pub["media_dir"])
        except OSError as exc:
            if not _is_access_denied(exc):
                raise
            print(
                f"\n[warn] Нет прав на media: {pub['media_dir']}\n",
                file=sys.stderr,
            )

    if src_icons.is_dir():
        try:
            pub["icons_dir"].parent.mkdir(parents=True, exist_ok=True)
            if pub["icons_dir"].exists():
                shutil.rmtree(pub["icons_dir"], ignore_errors=True)
            shutil.copytree(src_icons, pub["icons_dir"])
        except OSError as exc:
            if not _is_access_denied(exc):
                raise
            base = pub["catalog"].parent
            print(
                "\n[error] Нет прав записи в каталог иконок сайта:\n"
                f"  {pub['icons_dir']}\n"
                "Каталог и JSON уже скопированы; исправьте владельца каталога web/public и повторите publish:\n"
                f'  sudo chown -R "$USER:$USER" "{base}"\n'
                "Ожидаемый путь иконок зеркала (не внутри legacy icons/):\n"
                f'  {pub["icons_dir"]}\n',
                file=sys.stderr,
            )
            raise SystemExit(1) from exc

    print(f"OK publish → {pub['catalog'].parent}", flush=True)
