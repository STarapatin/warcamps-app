"""Заливка `rust_catalog_item_attributes` из scraped/details, scraped/entities, scraped/buildings.

Поведение:
  - очищает таблицу для owner_kind ∈ {item,entity,building};
  - читает `locales.en/ru` каждого JSON-а; для каждой пары (локаль, источник, ключ, значение)
    кладёт строку (если такой `(owner_kind, owner_key, key_norm, locale)` ещё нет — иначе пропускает,
    т.к. на одну страницу один и тот же ключ может встретиться 1 раз).
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

from sqlalchemy import delete

from app.models import RustCatalogItemAttribute
from app.rust_catalog.attribute_parse import iter_attributes_from_locale


def _iter_records(
    *,
    rr: Path,
    sub: str,
    owner_kind: str,
    owner_key_field: str,
):
    """Все JSON-и из web/public/data/rust-wiki/source/scraped/<sub>."""

    d = rr / "web" / "public" / "data" / "rust-wiki" / "source" / "scraped" / sub
    if not d.is_dir():
        return
    for p in sorted(d.glob("*.json")):
        try:
            raw = json.loads(p.read_text(encoding="utf8"))
        except json.JSONDecodeError:
            print(f"[warn] невалидный JSON: {p}", file=sys.stderr)
            continue
        if not isinstance(raw, dict):
            continue
        owner_key = raw.get(owner_key_field)
        if isinstance(owner_key, str) and owner_key.strip():
            yield owner_kind, owner_key.strip(), raw


def _attrs_from_record(owner_kind: str, owner_key: str, raw: dict) -> list[dict]:
    locs = raw.get("locales") if isinstance(raw.get("locales"), dict) else {}
    rows: list[dict] = []
    seen: set[tuple[str, str]] = set()  # (key_norm, locale) — одна запись на ключ в локали.
    for loc_key in ("en", "ru"):
        loc = locs.get(loc_key)
        if not isinstance(loc, dict):
            continue
        for source, key_en, key_norm, value_text, value_num, unit in iter_attributes_from_locale(
            loc, loc_key,
        ):
            sig = (key_norm, loc_key)
            if sig in seen:
                continue
            seen.add(sig)
            rows.append(
                {
                    "owner_kind": owner_kind,
                    "owner_key": owner_key,
                    "source": source,
                    "key_en": key_en,
                    "key_norm": key_norm,
                    "value_text": value_text,
                    "value_num": value_num,
                    "unit": unit,
                    "locale": loc_key,
                },
            )
    return rows


def sync_rust_attributes_to_db(rr: Path, db, now: datetime) -> int:
    """Перезаписывает все строки `rust_catalog_item_attributes` из локального scraped JSON."""

    db.execute(delete(RustCatalogItemAttribute))
    db.commit()

    batch: list[dict] = []

    for owner_kind, owner_key, raw in _iter_records(
        rr=rr,
        sub="details",
        owner_kind="item",
        owner_key_field="rustId",
    ):
        for r in _attrs_from_record(owner_kind, owner_key, raw):
            r["synced_at"] = now
            batch.append(r)

    for owner_kind, owner_key, raw in _iter_records(
        rr=rr,
        sub="entities",
        owner_kind="entity",
        owner_key_field="entitySlug",
    ):
        for r in _attrs_from_record(owner_kind, owner_key, raw):
            r["synced_at"] = now
            batch.append(r)

    for owner_kind, owner_key, raw in _iter_records(
        rr=rr,
        sub="buildings",
        owner_kind="building",
        owner_key_field="wikiSlug",
    ):
        for r in _attrs_from_record(owner_kind, owner_key, raw):
            r["synced_at"] = now
            batch.append(r)

    chunk = 1000
    for i in range(0, len(batch), chunk):
        db.bulk_insert_mappings(RustCatalogItemAttribute, batch[i : i + chunk])
    db.commit()
    print(f"OK rust_catalog_item_attributes={len(batch)}", file=sys.stderr)
    return len(batch)
