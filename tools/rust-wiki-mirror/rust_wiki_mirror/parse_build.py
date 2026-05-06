"""Из скачанного HTML: slug-карта, details/*.json, entities, граф связей, items.catalog.json."""

from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

from .config import HOST_EN, HOST_RU, WIKI_ITEMS180_PUBLIC_PREFIX, default_out_dir, repo_root_from_env
from .extract import (
    collect_edges_from_locale,
    extract_rustclash_item_page,
    parse_environment_group_sections,
    parse_group_h2_labels_in_order,
    parse_itemlist_group_sections,
    rust_id_slug_map_from_group_html,
    structured_to_readable_text,
    tier_slugs_from_locale_tabs,
)
def _read_html_for_url(out_dir: Path, url: str) -> str | None:
    p = urlparse(url)
    host = (p.netloc or "").lower()
    rel = (p.path or "/").strip("/")
    if p.query:
        rel = f"{rel}?{p.query}"
    # `_item_url` и т.п. кодируют slug через `quote(safe='')` (`'` → `%27`, `&` → `%26`),
    # но fetch сохраняет файлы с литеральным slug-ом (см. fetch_crawl._html_path).
    # Поэтому сегменты декодируем перед поиском файла.
    segments = [unquote(s).replace("?", "_Q_") for s in rel.split("/") if s]
    if not segments:
        segments = ["index"]
    fname = segments[-1]
    if not fname.endswith(".html"):
        fname += ".html"
    segments[-1] = fname
    fpath: Path = out_dir / "raw_html" / host
    for seg in segments:
        fpath = fpath / seg
    if not fpath.is_file():
        return None
    return fpath.read_text(encoding="utf8", errors="replace")


def _item_url(host: str, slug: str) -> str:
    return f"https://{host}/item/{quote(slug, safe='')}"


def _entity_url(host: str, slug: str) -> str:
    return f"https://{host}/entity/{quote(slug, safe='')}"


def _building_url(host: str, slug: str) -> str:
    return f"https://{host}/building/{quote(slug, safe='')}"


def _parse_only_sets() -> tuple[set[str] | None, set[str] | None, set[str] | None]:
    """RUST_WIKI_PARSE_ONLY=item:slug1,slug2;entity:bear;building:armored-doorway"""
    raw = os.environ.get("RUST_WIKI_PARSE_ONLY", "").strip()
    if not raw:
        return None, None, None
    items_wiki: set[str] = set()
    entities: set[str] = set()
    buildings: set[str] = set()
    for part in raw.split(";"):
        part = part.strip()
        if not part or ":" not in part:
            continue
        kind, rest = part.split(":", 1)
        kind_l = kind.strip().lower()
        for seg in rest.split(","):
            s = seg.strip()
            if not s:
                continue
            if kind_l == "item":
                items_wiki.add(s)
            elif kind_l == "entity":
                entities.add(s)
            elif kind_l == "building":
                buildings.add(s)
    return (
        items_wiki if items_wiki else None,
        entities if entities else None,
        buildings if buildings else None,
    )


def _build_wiki_categories_doc(
    out_dir: Path,
) -> tuple[dict[str, object], dict[str, str], dict[str, str]]:
    """wiki-categories.json + карты wikiSlug→категория предмета и entitySlug→категория окружения."""
    wiki_slug_to_cat: dict[str, str] = {}
    entity_slug_to_cat: dict[str, str] = {}
    categories: list[dict[str, object]] = []

    item_en = _read_html_for_url(out_dir, f"https://{HOST_EN}/group=itemlist")
    item_ru = _read_html_for_url(out_dir, f"https://{HOST_RU}/group=itemlist")
    if item_en:
        sections_en = parse_itemlist_group_sections(item_en)
        labels_ru = parse_group_h2_labels_in_order(item_ru) if item_ru else []
        for i, (slug, label_en, item_slugs) in enumerate(sections_en):
            label_ru = labels_ru[i] if i < len(labels_ru) else label_en
            categories.append(
                {
                    "slug": slug,
                    "labelEn": label_en,
                    "labelRu": label_ru,
                    "group": "item",
                    "sortOrder": len(categories),
                    "itemSlugs": item_slugs,
                },
            )
            for s in item_slugs:
                wiki_slug_to_cat[s] = slug

    env_en = _read_html_for_url(out_dir, f"https://{HOST_EN}/group=environment")
    env_ru = _read_html_for_url(out_dir, f"https://{HOST_RU}/group=environment")
    base_order = len(categories)
    if env_en:
        sections_en = parse_environment_group_sections(env_en)
        labels_ru = parse_group_h2_labels_in_order(env_ru) if env_ru else []
        for i, (slug, label_en, ent_slugs) in enumerate(sections_en):
            label_ru = labels_ru[i] if i < len(labels_ru) else label_en
            categories.append(
                {
                    "slug": slug,
                    "labelEn": label_en,
                    "labelRu": label_ru,
                    "group": "environment",
                    "sortOrder": base_order + i,
                    "entitySlugs": ent_slugs,
                },
            )
            for s in ent_slugs:
                entity_slug_to_cat[s] = slug

    doc: dict[str, object] = {
        "schema": 1,
        "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "categories": categories,
    }
    out_path = out_dir / "wiki-categories.json"
    out_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(f"OK wiki categories: {len(categories)} → {out_path}", flush=True)
    return doc, wiki_slug_to_cat, entity_slug_to_cat


def _load_slug_overrides(rr: Path) -> dict[str, str]:
    p = rr / "web/public/data/rust-wiki/source/scraped/rustclash-slug-overrides.json"
    if not p.is_file():
        return {}
    try:
        raw = json.loads(p.read_text(encoding="utf8"))
    except json.JSONDecodeError:
        return {}
    if not isinstance(raw, dict):
        return {}
    out: dict[str, str] = {}
    for k, v in raw.items():
        if not isinstance(k, str) or not isinstance(v, str):
            continue
        ks, vs = k.strip(), v.strip()
        if ks and not ks.startswith("_") and vs:
            out[ks] = vs
    return out


def _merge_slug_map(out_dir: Path, rr: Path) -> dict[str, object]:
    merged: dict[str, str] = {}
    collisions: list[dict[str, str]] = []
    sources: list[str] = []

    for seed_host, group in (
        (HOST_RU, "group=itemlist"),
        (HOST_RU, "group=environment"),
        (HOST_EN, "group=itemlist"),
        (HOST_EN, "group=environment"),
    ):
        url = f"https://{seed_host}/{group}"
        html = _read_html_for_url(out_dir, url)
        if not html:
            print(f"[warn] нет HTML для {url} — пропуск", flush=True)
            continue
        m, col = rust_id_slug_map_from_group_html(html)
        collisions.extend(col)
        for rid, slug in m.items():
            if rid not in merged:
                merged[rid] = slug
        sources.append(f"raw_html/{seed_host}/{group}.html")

    for rid, slug in _load_slug_overrides(rr).items():
        merged[rid] = slug

    rust_id_to_slug = dict(sorted(merged.items(), key=lambda x: x[0]))
    meta = {
        "schema": 1,
        "extractedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "sources": sources,
        "count": len(rust_id_to_slug),
        "collisions": collisions,
        "rustIdToSlug": rust_id_to_slug,
    }
    slug_path = out_dir / "rustclash-rust-id-to-slug.json"
    slug_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(f"OK slug map: {len(rust_id_to_slug)} → {slug_path}", flush=True)
    return meta


def _digest_locale(structured: dict[str, object] | None, ok: bool) -> str | None:
    if not ok or not structured:
        return None
    rich = structured_to_readable_text(structured)
    if rich and len(rich) > 80:
        return rich
    bits: list[str] = []
    d = structured.get("description")
    if isinstance(d, str) and d.strip():
        bits.append(d.strip())
    tabs = structured.get("tabs")
    if isinstance(tabs, dict):
        for name in ("loot", "craft", "blueprint", "recycle", "mod-for"):
            t = tabs.get(name)
            if isinstance(t, dict):
                rows = t.get("rows")
                n = len(rows) if isinstance(rows, list) else 0
                if n:
                    bits.append(f"{name}:{n}")
    s = " · ".join(bits)
    return s if s else None


def parse_items_and_entities(out_dir: Path | None = None, rr: Path | None = None) -> None:
    out_dir = out_dir or default_out_dir()
    rr = rr or repo_root_from_env()
    meta = _merge_slug_map(out_dir, rr)
    rust_id_to_slug: dict[str, str] = meta["rustIdToSlug"]  # type: ignore[assignment]
    if not rust_id_to_slug:
        raise SystemExit(
            "Пустая карта rustId→slug: сначала сохраните HTML четырёх групп (run.sh fetch) "
            "или добавьте web/public/data/rust-wiki/source/scraped/rustclash-slug-overrides.json",
        )

    _, wiki_slug_to_cat, entity_slug_to_cat = _build_wiki_categories_doc(out_dir)

    filt_items, filt_entities, filt_buildings = _parse_only_sets()

    details_dir = out_dir / "scraped" / "details"
    entities_dir = out_dir / "scraped" / "entities"
    buildings_dir = out_dir / "scraped" / "buildings"
    details_dir.mkdir(parents=True, exist_ok=True)
    entities_dir.mkdir(parents=True, exist_ok=True)
    buildings_dir.mkdir(parents=True, exist_ok=True)

    graph_edges: list[dict[str, object]] = []

    for rust_id, wiki_slug in rust_id_to_slug.items():
        if filt_items is not None and wiki_slug not in filt_items:
            continue
        en_url = _item_url(HOST_EN, wiki_slug)
        ru_url = _item_url(HOST_RU, wiki_slug)
        html_en = _read_html_for_url(out_dir, en_url)
        html_ru = _read_html_for_url(out_dir, ru_url)
        st_en = extract_rustclash_item_page(html_en) if html_en else None
        st_ru = extract_rustclash_item_page(html_ru) if html_ru else None
        ok_en = bool(html_en and st_en and (st_en.get("title") or st_en.get("tabs")))
        ok_ru = bool(html_ru and st_ru and (st_ru.get("title") or st_ru.get("tabs")))

        if not ok_en and not ok_ru:
            continue

        record = {
            "schema": 2,
            "rustId": rust_id,
            "wikiSlug": wiki_slug,
            "urls": {"en": en_url, "ru": ru_url},
            "titles": {
                "en": (st_en or {}).get("title") if st_en else None,
                "ru": (st_ru or {}).get("title") if st_ru else None,
            },
            "text": {
                "en": _digest_locale(st_en, ok_en),
                "ru": _digest_locale(st_ru, ok_ru),
            },
            "locales": {"en": st_en if ok_en else None, "ru": st_ru if ok_ru else None},
            "scrapeMeta": {
                "enOk": ok_en,
                "ruOk": ok_ru,
                "slugResolved": wiki_slug,
                "source": "rust-wiki-mirror",
            },
            "scrapedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
        (details_dir / f"{rust_id}.json").write_text(
            json.dumps(record, ensure_ascii=False, indent=2) + "\n",
            encoding="utf8",
        )

        for loc_key, loc in (("en", st_en), ("ru", st_ru)):
            if not loc or not isinstance(loc, dict):
                continue
            for e in collect_edges_from_locale(loc):
                graph_edges.append(
                    {
                        "from": {"kind": "item", "rustId": rust_id, "wikiSlug": wiki_slug},
                        "to": e,
                        "locale": loc_key,
                    },
                )

    # entities: все slug, для которых есть html в raw_html/*/entity/
    entity_slugs: set[str] = set()
    for host in (HOST_EN, HOST_RU):
        ed = out_dir / "raw_html" / host / "entity"
        if not ed.is_dir():
            continue
        for f in ed.glob("*.html"):
            entity_slugs.add(f.stem)

    for eslug in sorted(entity_slugs):
        if filt_entities is not None and eslug not in filt_entities:
            continue
        en_url = _entity_url(HOST_EN, eslug)
        ru_url = _entity_url(HOST_RU, eslug)
        html_en = _read_html_for_url(out_dir, en_url)
        html_ru = _read_html_for_url(out_dir, ru_url)
        st_en = extract_rustclash_item_page(html_en) if html_en else None
        st_ru = extract_rustclash_item_page(html_ru) if html_ru else None
        ok_en = bool(html_en and st_en and (st_en.get("title") or st_en.get("tabs")))
        ok_ru = bool(html_ru and st_ru and (st_ru.get("title") or st_ru.get("tabs")))
        if not ok_en and not ok_ru:
            continue
        env_cat = entity_slug_to_cat.get(eslug)
        rec = {
            "schema": 2,
            "kind": "entity",
            "entitySlug": eslug,
            "urls": {"en": en_url, "ru": ru_url},
            "titles": {
                "en": (st_en or {}).get("title") if st_en else None,
                "ru": (st_ru or {}).get("title") if st_ru else None,
            },
            "envCategorySlug": env_cat,
            "locales": {"en": st_en if ok_en else None, "ru": st_ru if ok_ru else None},
            "scrapedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "scrapeMeta": {"enOk": ok_en, "ruOk": ok_ru, "source": "rust-wiki-mirror"},
        }
        (entities_dir / f"{eslug}.json").write_text(
            json.dumps(rec, ensure_ascii=False, indent=2) + "\n",
            encoding="utf8",
        )
        for loc_key, loc in (("en", st_en), ("ru", st_ru)):
            if not loc or not isinstance(loc, dict):
                continue
            for e in collect_edges_from_locale(loc):
                graph_edges.append(
                    {
                        "from": {"kind": "entity", "slug": eslug},
                        "to": e,
                        "locale": loc_key,
                    },
                )

    # buildings: raw_html/*/building/*.html
    building_slugs: set[str] = set()
    for host in (HOST_EN, HOST_RU):
        bd = out_dir / "raw_html" / host / "building"
        if not bd.is_dir():
            continue
        for f in bd.glob("*.html"):
            building_slugs.add(f.stem)

    for bslug in sorted(building_slugs):
        if filt_buildings is not None and bslug not in filt_buildings:
            continue
        en_url = _building_url(HOST_EN, bslug)
        ru_url = _building_url(HOST_RU, bslug)
        html_en = _read_html_for_url(out_dir, en_url)
        html_ru = _read_html_for_url(out_dir, ru_url)
        st_en = extract_rustclash_item_page(html_en) if html_en else None
        st_ru = extract_rustclash_item_page(html_ru) if html_ru else None
        ok_en = bool(html_en and st_en and (st_en.get("title") or st_en.get("tabs")))
        ok_ru = bool(html_ru and st_ru and (st_ru.get("title") or st_ru.get("tabs")))
        if not ok_en and not ok_ru:
            continue
        tier_src = st_en if ok_en else st_ru
        tier_group = tier_slugs_from_locale_tabs(tier_src) if isinstance(tier_src, dict) else []
        brec = {
            "schema": 2,
            "kind": "building",
            "wikiSlug": bslug,
            "urls": {"en": en_url, "ru": ru_url},
            "titles": {
                "en": (st_en or {}).get("title") if st_en else None,
                "ru": (st_ru or {}).get("title") if st_ru else None,
            },
            "text": {
                "en": _digest_locale(st_en, ok_en),
                "ru": _digest_locale(st_ru, ok_ru),
            },
            "tierGroupSlugs": tier_group,
            "locales": {"en": st_en if ok_en else None, "ru": st_ru if ok_ru else None},
            "scrapedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "scrapeMeta": {"enOk": ok_en, "ruOk": ok_ru, "source": "rust-wiki-mirror"},
        }
        (buildings_dir / f"{bslug}.json").write_text(
            json.dumps(brec, ensure_ascii=False, indent=2) + "\n",
            encoding="utf8",
        )
        for loc_key, loc in (("en", st_en), ("ru", st_ru)):
            if not loc or not isinstance(loc, dict):
                continue
            for e in collect_edges_from_locale(loc):
                graph_edges.append(
                    {
                        "from": {"kind": "building", "slug": bslug},
                        "to": e,
                        "locale": loc_key,
                    },
                )

    # entities-index: из details + файлы entities
    idx_slugs_clean: set[str] = set(entity_slugs)
    for p in details_dir.glob("*.json"):
        if ".raw." in p.name:
            continue
        try:
            raw = json.loads(p.read_text(encoding="utf8"))
        except json.JSONDecodeError:
            continue
        locs = raw.get("locales") if isinstance(raw.get("locales"), dict) else {}
        for loc in locs.values():
            if not isinstance(loc, dict):
                continue
            tabs = loc.get("tabs") if isinstance(loc.get("tabs"), dict) else {}
            for table in tabs.values():
                if not isinstance(table, dict):
                    continue
                for row in table.get("rows") or []:
                    if not isinstance(row, dict):
                        continue
                    for cell in row.get("cells") or []:
                        if not isinstance(cell, dict):
                            continue
                        for ln in cell.get("links") or []:
                            if not isinstance(ln, dict):
                                continue
                            es = ln.get("entitySlug")
                            if isinstance(es, str) and es.strip():
                                idx_slugs_clean.add(es.strip())
                            href = ln.get("href")
                            if isinstance(href, str):
                                m = re.search(r"/entity/([^/?#]+)", href)
                                if m:
                                    idx_slugs_clean.add(unquote(m.group(1)))

    idx_doc = {
        "schema": 1,
        "extractedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "count": len(idx_slugs_clean),
        "slugs": sorted(idx_slugs_clean),
    }
    (out_dir / "scraped" / "entities-index.json").parent.mkdir(parents=True, exist_ok=True)
    (out_dir / "scraped" / "entities-index.json").write_text(
        json.dumps(idx_doc, ensure_ascii=False, indent=2) + "\n",
        encoding="utf8",
    )

    graph_path = out_dir / "scraped" / "relationships.json"
    graph_path.write_text(
        json.dumps(
            {"schema": 1, "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "edges": graph_edges},
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf8",
    )

    scraped_building_slugs = sorted(p.stem for p in buildings_dir.glob("*.json"))
    idx_buildings_doc = {
        "schema": 1,
        "extractedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "count": len(scraped_building_slugs),
        "slugs": scraped_building_slugs,
    }
    (out_dir / "scraped" / "buildings-index.json").write_text(
        json.dumps(idx_buildings_doc, ensure_ascii=False, indent=2) + "\n",
        encoding="utf8",
    )

    # items.catalog.json
    icon_prefix = WIKI_ITEMS180_PUBLIC_PREFIX
    catalog_items: list[dict[str, str]] = []
    for rust_id, wiki_slug in rust_id_to_slug.items():
        det_path = details_dir / f"{rust_id}.json"
        name_en = rust_id
        name_ru: str | None = None
        if det_path.is_file():
            try:
                d = json.loads(det_path.read_text(encoding="utf8"))
                t = d.get("titles") if isinstance(d.get("titles"), dict) else {}
                te = t.get("en") if isinstance(t.get("en"), str) else None
                tr = t.get("ru") if isinstance(t.get("ru"), str) else None
                if te and te.strip():
                    name_en = te.strip()
                if tr and tr.strip():
                    name_ru = tr.strip()
            except json.JSONDecodeError:
                pass
        wiki_cat = wiki_slug_to_cat.get(wiki_slug) or "misc"
        row: dict[str, str] = {
            "id": rust_id,
            "wikiSlug": wiki_slug,
            "wikiCategorySlug": wiki_cat,
            "nameEn": name_en,
            "iconUrl": f"{icon_prefix}/{rust_id}.png",
        }
        if name_ru:
            row["nameRu"] = name_ru
        catalog_items.append(row)

    catalog_items.sort(key=lambda r: (r["nameEn"].lower(), r["id"]))

    catalog = {
        "schema": 1,
        "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "source": "tools/rust-wiki-mirror (RustClash wiki mirror)",
        "iconBase": icon_prefix,
        "itemCount": len(catalog_items),
        "items": catalog_items,
    }
    (out_dir / "items.catalog.json").write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf8")

    print(
        f"OK parse: details={len(list(details_dir.glob('*.json')))} "
        f"entities={len(list(entities_dir.glob('*.json')))} "
        f"buildings={len(list(buildings_dir.glob('*.json')))}",
        flush=True,
    )