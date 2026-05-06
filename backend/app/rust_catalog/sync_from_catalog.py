"""Заливка `web/public/data/rust-wiki/items.catalog.json` в Postgres (+ детали из scraped/details если есть)."""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote

from sqlalchemy import delete

from app.db import get_session_local, init_engine
from app.models import (
    RustCatalogBuilding,
    RustCatalogBuildingTier,
    RustCatalogCategory,
    RustCatalogEntity,
    RustCatalogItem,
)
from app.rust_catalog.infer import CATEGORY_DEFINITIONS, CATEGORY_SLUGS
from app.rust_catalog.sync_attributes import sync_rust_attributes_to_db
from app.rust_catalog.sync_relations import sync_rust_relations_to_db
from app.rust_catalog.wiki_category import load_category_overrides, resolve_item_category_slug
from app.rust_catalog.building_family import building_family_slug

_ALLOWED_CAT = frozenset(CATEGORY_SLUGS)
_ENV_SLUGS = frozenset({"animals", "loot_containers", "collectible", "trees", "ores", "other"})

_TITLE_MAX = 260


def _parse_hp_from_deployable(dep: object) -> int | None:
    if not isinstance(dep, dict):
        return None
    for k, v in dep.items():
        if str(k).strip().lower() not in ("hp", "health"):
            continue
        m = re.search(r"(\d+)", str(v))
        if m:
            return int(m.group(1))
    return None


def _hp_from_locale_blob(loc: object) -> int | None:
    if not isinstance(loc, dict):
        return None
    return _parse_hp_from_deployable(loc.get("deployableStats"))


def merge_rust_catalog_categories_from_wiki_json(rr: Path, db) -> int:
    """Подтягивает подписи и wiki_group из wiki-categories.json; иначе — CATEGORY_DEFINITIONS."""

    path = rr / "web/public/data/rust-wiki/wiki-categories.json"
    if path.is_file():
        try:
            doc = json.loads(path.read_text(encoding="utf8"))
        except json.JSONDecodeError:
            doc = None
        cats = doc.get("categories") if isinstance(doc, dict) else None
        if isinstance(cats, list) and cats:
            n = 0
            for c in cats:
                if not isinstance(c, dict):
                    continue
                slug_o = c.get("slug")
                if not isinstance(slug_o, str) or not slug_o.strip():
                    continue
                slug = slug_o.strip()
                le = c.get("labelEn")
                lr = c.get("labelRu")
                so_raw = c.get("sortOrder")
                grp = c.get("group")
                label_en = le.strip() if isinstance(le, str) and le.strip() else slug
                label_ru = lr.strip() if isinstance(lr, str) and lr.strip() else label_en
                sort_order = int(so_raw) if isinstance(so_raw, int) else 0
                wiki_group = "environment" if grp == "environment" else "item"
                db.merge(
                    RustCatalogCategory(
                        slug=slug,
                        label_en=label_en,
                        label_ru=label_ru,
                        sort_order=sort_order,
                        wiki_group=wiki_group,
                    ),
                )
                n += 1
            db.commit()
            return n

    for slug, le, lr, so in CATEGORY_DEFINITIONS:
        wg = "environment" if slug in _ENV_SLUGS else "item"
        db.merge(
            RustCatalogCategory(
                slug=slug,
                label_en=le,
                label_ru=lr,
                sort_order=so,
                wiki_group=wg,
            ),
        )
    db.commit()
    return len(CATEGORY_DEFINITIONS)


def _cleanup_wiki_title(s: str) -> str:
    t = " ".join(s.strip().split())
    for suf in (" | Rust Wiki", " | Rust", " — Rust Wiki", " - Rust Wiki"):
        if suf in t:
            t = t.split(suf, 1)[0].strip()
    return t[:_TITLE_MAX]


def enrich_catalog_json_from_scraped_details(rr: Path) -> int:
    """Обновляет `items.catalog.json`: nameEn/nameRu из ``source/scraped/details/*.json`` (после wiki-detail-scrape)."""

    rr = rr.resolve()
    catalog_path = rr / "web/public/data/rust-wiki/items.catalog.json"
    det_dir = rr / "web/public/data/rust-wiki/source/scraped/details"
    if not catalog_path.is_file():
        return 0
    if not det_dir.is_dir():
        return 0

    try:
        data = json.loads(catalog_path.read_text(encoding="utf8"))
    except json.JSONDecodeError:
        print(f"[warn] невалидный items.catalog.json: {catalog_path}", file=sys.stderr)
        return 0

    items = data.get("items")
    if not isinstance(items, list):
        return 0

    updated_rows = 0
    for row in items:
        if not isinstance(row, dict):
            continue
        sid = row.get("id")
        if not isinstance(sid, str) or not sid.strip():
            continue
        path = det_dir / f"{sid.strip()}.json"
        if not path.is_file():
            continue
        try:
            raw = json.loads(path.read_text(encoding="utf8"))
        except json.JSONDecodeError:
            print(f"[warn] detail JSON: {path}", file=sys.stderr)
            continue
        titles = raw.get("titles") if isinstance(raw.get("titles"), dict) else {}
        te_raw = titles.get("en") if isinstance(titles.get("en"), str) else None
        tr_raw = titles.get("ru") if isinstance(titles.get("ru"), str) else None
        locales = raw.get("locales") if isinstance(raw.get("locales"), dict) else {}
        lo_en = locales.get("en") if isinstance(locales.get("en"), dict) else {}
        lo_ru = locales.get("ru") if isinstance(locales.get("ru"), dict) else {}
        if not te_raw and isinstance(lo_en.get("title"), str):
            te_raw = lo_en.get("title")
        if not tr_raw and isinstance(lo_ru.get("title"), str):
            tr_raw = lo_ru.get("title")
        changed = False
        if te_raw and te_raw.strip():
            nt = _cleanup_wiki_title(te_raw)
            if nt and row.get("nameEn") != nt:
                row["nameEn"] = nt
                changed = True
        if tr_raw and tr_raw.strip():
            nru = _cleanup_wiki_title(tr_raw)
            if nru:
                row["nameRu"] = nru
                changed = True
        if changed:
            updated_rows += 1

    if updated_rows:
        data["generatedAt"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        catalog_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
        print(
            f"catalog: обновлены имена из вики для {updated_rows} предметов → {catalog_path}",
            file=sys.stderr,
        )
    return 0


def _load_scraped_detail(rr: Path, short_name: str) -> tuple[str | None, str | None, dict | None]:
    """Возвращает (description_en, description_ru, meta_json без полного текста страницы)."""

    path = rr / "web/public/data/rust-wiki/source/scraped/details" / f"{short_name}.json"
    if not path.is_file():
        return None, None, None
    try:
        raw = json.loads(path.read_text(encoding="utf8"))
    except json.JSONDecodeError:
        print(f"[warn] невалидный JSON детали: {path}", file=sys.stderr)
        return None, None, None

    texts = raw.get("text") if isinstance(raw.get("text"), dict) else {}
    ten = texts.get("en") if isinstance(texts.get("en"), str) else None
    tru = texts.get("ru") if isinstance(texts.get("ru"), str) else None
    de = ten.strip() if ten else None
    dr = tru.strip() if tru else None
    if de == "":
        de = None
    if dr == "":
        dr = None

    locales = raw.get("locales") if isinstance(raw.get("locales"), dict) else {}
    lo_en = locales.get("en") if isinstance(locales.get("en"), dict) else {}
    lo_ru = locales.get("ru") if isinstance(locales.get("ru"), dict) else {}
    desc_en_loc = lo_en.get("description") if isinstance(lo_en.get("description"), str) else None
    desc_ru_loc = lo_ru.get("description") if isinstance(lo_ru.get("description"), str) else None
    if not de and desc_en_loc and desc_en_loc.strip():
        de = " ".join(desc_en_loc.strip().split())
    if not dr and desc_ru_loc and desc_ru_loc.strip():
        dr = " ".join(desc_ru_loc.strip().split())

    urls = raw.get("urls") if isinstance(raw.get("urls"), dict) else {}
    titles = raw.get("titles") if isinstance(raw.get("titles"), dict) else {}
    meta = raw.get("scrapeMeta") if isinstance(raw.get("scrapeMeta"), dict) else {}
    scraped_at = raw.get("scrapedAt") if isinstance(raw.get("scrapedAt"), str) else None

    detail_json: dict[str, object] = {}
    if raw.get("schema") is not None:
        detail_json["schema"] = raw["schema"]
    if urls:
        detail_json["urls"] = urls
    if titles:
        detail_json["titles"] = titles
    if locales:
        detail_json["locales"] = locales
    if meta:
        detail_json["scrapeMeta"] = meta
    if scraped_at:
        detail_json["scrapedAt"] = scraped_at

    return de, dr, detail_json if detail_json else None


def _wiki_slug_to_title_en(slug: str) -> str:
    s = slug.strip().replace("_", "-")
    if not s:
        return slug
    parts = [p for p in s.split("-") if p]
    if not parts:
        return slug
    bits: list[str] = []
    for p in parts:
        if p.isdigit():
            bits.append(p)
        elif len(p) == 1:
            bits.append(p.upper())
        else:
            bits.append(p[:1].upper() + p[1:].lower())
    return " ".join(bits)


_ENTITY_ICON_PLACEHOLDER = "https://wiki.rustclash.com/img/logo.png"
_WIKI_IMG_ORIGIN = "https://wiki.rustclash.com"
# Локально зеркало items180 из tools/rust-wiki-mirror publish (совпадает с items.catalog.json).
_WIKI_ITEMS180_WEB_PREFIX = "/data/rust-wiki/wiki-items180"


def _abs_wiki_img_url(path: str) -> str:
    s = path.strip()
    if s.startswith("http://") or s.startswith("https://"):
        return s
    return _WIKI_IMG_ORIGIN + (s if s.startswith("/") else f"/{s}")


def _icon_url_from_locale_icon_path(icon_path: str) -> str | None:
    """Скриншот сущности → абсолютный URL wiki; PNG предмета (items40/180) → локальный зеркальный путь при возможности."""

    s = icon_path.strip()
    if not s:
        return None
    low = s.lower()
    if "scrap.png" in low:
        return None
    m = re.search(r"/items(?:40|180)/([^/?#]+\.png)\s*$", s, re.I)
    if m:
        rid = unquote(m.group(1)).replace(".png", "").replace(".PNG", "")
        if re.match(r"^[a-zA-Z0-9._-]+$", rid):
            return f"{_WIKI_ITEMS180_WEB_PREFIX}/{rid}.png"
    return _abs_wiki_img_url(s)


def _infer_entity_icon_url(detail: dict) -> str | None:
    """Иконка из превью страницы (iconPath / inferredRustIconId в скрейпе), не из таблиц лута."""

    locales = detail.get("locales") if isinstance(detail.get("locales"), dict) else {}
    for loc_key in ("en", "ru"):
        loc = locales.get(loc_key)
        if not isinstance(loc, dict):
            continue
        ip = loc.get("iconPath")
        if isinstance(ip, str):
            hit = _icon_url_from_locale_icon_path(ip)
            if hit:
                return hit
        rid = loc.get("inferredRustIconId")
        if isinstance(rid, str) and rid.strip() and re.match(r"^[a-zA-Z0-9._-]+$", rid.strip()):
            return f"{_WIKI_ITEMS180_WEB_PREFIX}/{rid.strip()}.png"
    return None


def _load_entity_scraped(rr: Path, wiki_slug: str) -> tuple[str | None, str | None, dict | None, str | None]:
    path = rr / "web/public/data/rust-wiki/source/scraped/entities" / f"{wiki_slug}.json"
    if not path.is_file():
        return None, None, None, None
    try:
        raw = json.loads(path.read_text(encoding="utf8"))
    except json.JSONDecodeError:
        print(f"[warn] entity JSON: {path}", file=sys.stderr)
        return None, None, None, None
    if not isinstance(raw, dict):
        return None, None, None, None
    env_cat = raw.get("envCategorySlug") if isinstance(raw.get("envCategorySlug"), str) else None
    titles = raw.get("titles") if isinstance(raw.get("titles"), dict) else {}
    te = titles.get("en") if isinstance(titles.get("en"), str) else None
    tr = titles.get("ru") if isinstance(titles.get("ru"), str) else None
    locales = raw.get("locales") if isinstance(raw.get("locales"), dict) else {}
    lo_en = locales.get("en") if isinstance(locales.get("en"), dict) else {}
    lo_ru = locales.get("ru") if isinstance(locales.get("ru"), dict) else {}
    if not te and isinstance(lo_en.get("title"), str):
        te = lo_en.get("title")
    if not tr and isinstance(lo_ru.get("title"), str):
        tr = lo_ru.get("title")
    ne = te.strip() if te and te.strip() else None
    nr = tr.strip() if tr and tr.strip() else None
    meta_blob: dict[str, object] = {}
    if raw.get("schema") is not None:
        meta_blob["schema"] = raw["schema"]
    urls = raw.get("urls")
    if isinstance(urls, dict):
        meta_blob["urls"] = urls
    tit = raw.get("titles")
    if isinstance(tit, dict):
        meta_blob["titles"] = tit
    if locales:
        meta_blob["locales"] = locales
    sm = raw.get("scrapeMeta")
    if isinstance(sm, dict):
        meta_blob["scrapeMeta"] = sm
    sa = raw.get("scrapedAt")
    if isinstance(sa, str):
        meta_blob["scrapedAt"] = sa
    env_norm = env_cat.strip() if isinstance(env_cat, str) and env_cat.strip() else None
    return ne, nr, meta_blob if meta_blob else None, env_norm


def _load_env_category_map_from_wiki_categories(rr: Path) -> dict[str, str]:
    """entitySlug -> environment category slug из web/public/data/rust-wiki/wiki-categories.json."""
    path = rr / "web/public/data/rust-wiki/wiki-categories.json"
    if not path.is_file():
        return {}
    try:
        doc = json.loads(path.read_text(encoding="utf8"))
    except json.JSONDecodeError:
        return {}
    cats = doc.get("categories") if isinstance(doc, dict) else None
    if not isinstance(cats, list):
        return {}
    out: dict[str, str] = {}
    for c in cats:
        if not isinstance(c, dict):
            continue
        grp = c.get("group")
        slug = c.get("slug")
        if grp != "environment" or not isinstance(slug, str) or not slug.strip():
            continue
        cat_slug = slug.strip()
        if cat_slug not in _ALLOWED_CAT:
            continue
        ent_slugs = c.get("entitySlugs")
        if not isinstance(ent_slugs, list):
            continue
        for es in ent_slugs:
            if isinstance(es, str) and es.strip():
                out[es.strip()] = cat_slug
    return out


def sync_rust_entities_to_db(rr: Path, db, now: datetime) -> int:
    """Читает `entities-index.json` и опционально `source/scraped/entities/*.json`; вставляет строки `rust_catalog_entities`.

    Ожидается, что вызывающий код уже очистил таблицу.
    """

    idx_path = rr / "web/public/data/rust-wiki/source/scraped/entities-index.json"
    if not idx_path.is_file():
        print(f"[warn] нет entities-index.json — сущности в БД не заливаем: {idx_path}", file=sys.stderr)
        return 0
    try:
        idx = json.loads(idx_path.read_text(encoding="utf8"))
    except json.JSONDecodeError:
        print(f"[warn] невалидный entities-index.json: {idx_path}", file=sys.stderr)
        return 0
    slugs = idx.get("slugs")
    if not isinstance(slugs, list):
        print("entities-index.json: нет массива slugs", file=sys.stderr)
        return 0

    env_map = _load_env_category_map_from_wiki_categories(rr)
    batch: list[dict] = []
    for raw_slug in slugs:
        if not isinstance(raw_slug, str):
            continue
        wiki_slug = raw_slug.strip()
        if not wiki_slug:
            continue
        ne_o, nr_o, blob, env_cat_o = _load_entity_scraped(rr, wiki_slug)
        ne = ne_o if ne_o else _wiki_slug_to_title_en(wiki_slug)
        nr = nr_o
        icon = _ENTITY_ICON_PLACEHOLDER
        if isinstance(blob, dict):
            inferred = _infer_entity_icon_url(blob)
            if inferred:
                icon = inferred
        cat_slug = env_cat_o if env_cat_o and env_cat_o in _ALLOWED_CAT else env_map.get(wiki_slug)
        if cat_slug not in _ALLOWED_CAT:
            cat_slug = "other"
        batch.append(
            {
                "wiki_slug": wiki_slug,
                "category_slug": cat_slug,
                "name_en": ne,
                "name_ru": nr,
                "icon_url": icon,
                "scraped_detail_json": blob,
                "synced_at": now,
            },
        )
    batch.sort(key=lambda r: (r["name_en"].lower(), r["wiki_slug"]))
    chunk = 200
    for i in range(0, len(batch), chunk):
        db.bulk_insert_mappings(RustCatalogEntity, batch[i : i + chunk])
    db.commit()
    print(f"OK rust_catalog_entities={len(batch)}", file=sys.stderr)
    return len(batch)


def sync_rust_buildings_to_db(rr: Path, db, now: datetime) -> int:
    """Читает buildings-index + scraped/buildings/*.json; заполняет rust_catalog_buildings и rust_catalog_building_tiers."""

    idx_path = rr / "web/public/data/rust-wiki/source/scraped/buildings-index.json"
    bdir = rr / "web/public/data/rust-wiki/source/scraped/buildings"
    if not idx_path.is_file():
        print(f"[warn] нет buildings-index.json — постройки пропускаем: {idx_path}", file=sys.stderr)
        return 0
    if not bdir.is_dir():
        return 0
    try:
        idx = json.loads(idx_path.read_text(encoding="utf8"))
    except json.JSONDecodeError:
        print(f"[warn] невалидный buildings-index.json: {idx_path}", file=sys.stderr)
        return 0
    slugs = idx.get("slugs")
    if not isinstance(slugs, list):
        return 0

    main_rows: list[dict[str, object]] = []
    tier_order_by_group: dict[str, list[str]] = {}

    for raw_slug in slugs:
        if not isinstance(raw_slug, str):
            continue
        wiki_slug = raw_slug.strip()
        if not wiki_slug:
            continue
        path = bdir / f"{wiki_slug}.json"
        if not path.is_file():
            continue
        try:
            raw = json.loads(path.read_text(encoding="utf8"))
        except json.JSONDecodeError:
            print(f"[warn] building JSON: {path}", file=sys.stderr)
            continue
        if not isinstance(raw, dict):
            continue

        locales = raw.get("locales") if isinstance(raw.get("locales"), dict) else {}
        lo_en = locales.get("en") if isinstance(locales.get("en"), dict) else {}
        lo_ru = locales.get("ru") if isinstance(locales.get("ru"), dict) else {}
        hp_main = _hp_from_locale_blob(lo_en) or _hp_from_locale_blob(lo_ru)

        titles = raw.get("titles") if isinstance(raw.get("titles"), dict) else {}
        te = titles.get("en") if isinstance(titles.get("en"), str) else None
        tr = titles.get("ru") if isinstance(titles.get("ru"), str) else None
        ne = te.strip() if te and te.strip() else _wiki_slug_to_title_en(wiki_slug)
        nr = tr.strip() if tr and tr.strip() else None

        icon = _ENTITY_ICON_PLACEHOLDER
        inferred = _infer_entity_icon_url(raw)
        if inferred:
            icon = inferred

        text_root = raw.get("text") if isinstance(raw.get("text"), dict) else {}
        te_d = text_root.get("en")
        tr_d = text_root.get("ru")
        de = te_d.strip() if isinstance(te_d, str) and te_d.strip() else None
        dr = tr_d.strip() if isinstance(tr_d, str) and tr_d.strip() else None

        tg = raw.get("tierGroupSlugs")
        tier_slugs_clean: list[str] = []
        if isinstance(tg, list):
            for s in tg:
                if isinstance(s, str) and s.strip():
                    tier_slugs_clean.append(s.strip())
        if not tier_slugs_clean:
            tier_slugs_clean = [wiki_slug]
        group_key = "|".join(tier_slugs_clean)
        if group_key not in tier_order_by_group:
            tier_order_by_group[group_key] = tier_slugs_clean

        main_rows.append(
            {
                "wiki_slug": wiki_slug,
                "name_en": ne,
                "name_ru": nr,
                "icon_url": icon,
                "description_en": de,
                "description_ru": dr,
                "hp": hp_main,
                "tier_group_key": group_key,
                "family_slug": building_family_slug(wiki_slug),
                "scraped_detail_json": raw,
                "synced_at": now,
            },
        )

    existing_building_slugs = {str(r["wiki_slug"]) for r in main_rows}
    tier_rows: list[dict[str, object]] = []
    for group_key, ordered_slugs in tier_order_by_group.items():
        for order, tslug in enumerate(ordered_slugs):
            tpath = bdir / f"{tslug}.json"
            hp_t = None
            label_en = _wiki_slug_to_title_en(tslug)
            if tpath.is_file():
                try:
                    tr = json.loads(tpath.read_text(encoding="utf8"))
                except json.JSONDecodeError:
                    tr = None
                if isinstance(tr, dict):
                    locs = tr.get("locales") if isinstance(tr.get("locales"), dict) else {}
                    loc_en_d = locs.get("en") if isinstance(locs.get("en"), dict) else {}
                    loc_ru_d = locs.get("ru") if isinstance(locs.get("ru"), dict) else {}
                    hp_t = _hp_from_locale_blob(loc_en_d) or _hp_from_locale_blob(loc_ru_d)
                    tt = tr.get("titles") if isinstance(tr.get("titles"), dict) else {}
                    tte = tt.get("en") if isinstance(tt.get("en"), str) else None
                    if tte and tte.strip():
                        label_en = tte.strip()
            if tslug not in existing_building_slugs:
                # В узких прогонах parse-only часть tier-ссылок может указывать на нескачанные страницы.
                # Не вставляем orphan-строку, иначе FK rust_catalog_building_tiers_wiki_slug_fkey падает.
                continue
            tier_rows.append(
                {
                    "tier_group_key": group_key,
                    "wiki_slug": tslug,
                    "sort_order": order,
                    "hp": hp_t,
                    "label_en": label_en,
                },
            )

    main_rows.sort(key=lambda r: (str(r["name_en"]).lower(), str(r["wiki_slug"])))
    chunk = 200
    for i in range(0, len(main_rows), chunk):
        db.bulk_insert_mappings(RustCatalogBuilding, main_rows[i : i + chunk])
    if tier_rows:
        for i in range(0, len(tier_rows), chunk):
            db.bulk_insert_mappings(RustCatalogBuildingTier, tier_rows[i : i + chunk])
    db.commit()
    print(f"OK rust_catalog_buildings={len(main_rows)} tiers={len(tier_rows)}", file=sys.stderr)
    return len(main_rows)


def sync_rust_catalog_to_db(rr: Path) -> int:
    """Читает `items.catalog.json` из корня монорепо `rr`; пересоздаёт строки `rust_catalog_*`."""

    init_engine()
    SessionLocal = get_session_local()

    rr = rr.resolve()
    overrides = load_category_overrides(rr)
    catalog_path = rr / "web/public/data/rust-wiki/items.catalog.json"
    if not catalog_path.is_file():
        print(f"Нет файла: {catalog_path}", file=sys.stderr)
        return 1

    data = json.loads(catalog_path.read_text(encoding="utf8"))
    items = data.get("items")
    if not isinstance(items, list):
        print("items.catalog.json: нет массива items", file=sys.stderr)
        return 1

    now = datetime.now(timezone.utc)
    db = SessionLocal()
    try:
        n_cat = merge_rust_catalog_categories_from_wiki_json(rr, db)

        db.execute(delete(RustCatalogBuildingTier))
        db.execute(delete(RustCatalogBuilding))
        db.execute(delete(RustCatalogItem))
        db.execute(delete(RustCatalogEntity))
        db.commit()

        batch: list[dict] = []
        for row in items:
            if not isinstance(row, dict):
                continue
            sid = row.get("id")
            ne = row.get("nameEn")
            iu = row.get("iconUrl")
            if not isinstance(sid, str) or not isinstance(ne, str) or not isinstance(iu, str):
                continue
            sid, ne, iu = sid.strip(), ne.strip(), iu.strip()
            if not sid or not ne or not iu:
                continue
            nr_raw = row.get("nameRu")
            nr = nr_raw.strip() if isinstance(nr_raw, str) and nr_raw.strip() else None
            descr_en: str | None
            descr_ru: str | None
            detail_blob: dict | None
            descr_en, descr_ru, detail_blob = _load_scraped_detail(rr, sid)
            wc_raw = row.get("wikiCategorySlug")
            wc = wc_raw.strip() if isinstance(wc_raw, str) and wc_raw.strip() else None
            if wc and wc in _ALLOWED_CAT:
                cat = wc
            else:
                cat = resolve_item_category_slug(sid, detail_blob if isinstance(detail_blob, dict) else None, overrides)
            tb = detail_blob if isinstance(detail_blob, dict) else {}
            tit_obj = tb.get("titles") if isinstance(tb.get("titles"), dict) else {}
            tit_en_raw = tit_obj.get("en") if isinstance(tit_obj.get("en"), str) else None
            tit_ru_raw = tit_obj.get("ru") if isinstance(tit_obj.get("ru"), str) else None
            loc_root = tb.get("locales") if isinstance(tb.get("locales"), dict) else {}
            loc_en = loc_root.get("en") if isinstance(loc_root.get("en"), dict) else {}
            loc_ru = loc_root.get("ru") if isinstance(loc_root.get("ru"), dict) else {}
            if not tit_en_raw and isinstance(loc_en.get("title"), str):
                tit_en_raw = loc_en.get("title")
            if not tit_ru_raw and isinstance(loc_ru.get("title"), str):
                tit_ru_raw = loc_ru.get("title")
            tit_en = _cleanup_wiki_title(tit_en_raw) if tit_en_raw and tit_en_raw.strip() else None
            tit_ru = _cleanup_wiki_title(tit_ru_raw) if tit_ru_raw and tit_ru_raw.strip() else None
            if tit_en:
                ne = tit_en
            if tit_ru:
                nr = tit_ru

            batch.append(
                {
                    "short_name": sid,
                    "category_slug": cat,
                    "name_en": ne,
                    "name_ru": nr,
                    "icon_url": iu,
                    "description_en": descr_en,
                    "description_ru": descr_ru,
                    "scraped_detail_json": detail_blob,
                    "synced_at": now,
                },
            )

        chunk = 250
        for i in range(0, len(batch), chunk):
            db.bulk_insert_mappings(RustCatalogItem, batch[i : i + chunk])
        db.commit()
        print(
            f"OK rust_catalog_items={len(batch)}, categories merged={n_cat}",
            file=sys.stderr,
        )
        sync_rust_entities_to_db(rr, db, now)
        sync_rust_buildings_to_db(rr, db, now)
        sync_rust_attributes_to_db(rr, db, now)
        sync_rust_relations_to_db(rr, db, now)
    finally:
        db.close()
    return 0
