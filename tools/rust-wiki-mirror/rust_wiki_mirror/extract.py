"""Разбор HTML страниц предмета/сущности RustClash (логика как в legacy item-html.mjs)."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import unquote

from bs4 import BeautifulSoup, Tag

READABLE_MAX = 28_000


def squash(s: str | None) -> str:
    if not s:
        return ""
    return " ".join(s.split()).strip()


def rust_id_from_itemlist_img_src(src: str | None) -> str | None:
    if not src or not isinstance(src, str):
        return None
    path = src.split("?")[0].strip()

    for pattern in (
        r"/items(?:40|180)/([^/?#]+\.png)\s*$",
        r"/img/items\d+/([^/?#]+\.png)\s*$",
        r"/items/\d+/([^/?#]+\.png)\s*$",
        r"/items/([^/?#]+\.png)\s*$",
        r"/(?:icons/items|img/items)/([^/?#]+\.png)\s*$",
    ):
        m = re.search(pattern, path, re.I)
        if m:
            return unquote(m.group(1)).replace(".png", "").replace(".PNG", "")
    return None


def _parse_images_in_cell(td: Tag) -> list[dict[str, Any]]:
    images: list[dict[str, Any]] = []
    for img in td.select("img[src]"):
        src = (img.get("src") or "").strip()
        if not src:
            continue
        alt = (img.get("alt") or "").strip() or None
        rid = rust_id_from_itemlist_img_src(src.split("?")[0])
        images.append({"src": src, "alt": alt, "rustIconId": rid})
    return images


def _parse_links_in_cell(td: Tag) -> list[dict[str, Any]]:
    links: list[dict[str, Any]] = []
    for a in td.select("a[href]"):
        href = (a.get("href") or "").strip()
        im = re.search(r"/item/([^/?#]+)", href)
        em = re.search(r"/entity/([^/?#]+)", href)
        bm = re.search(r"/building/([^/?#]+)", href)
        tip = a.select_one(".text-in-icon")
        qty_hint = squash(tip.get_text()) if tip else ""
        links.append(
            {
                "href": href,
                "itemSlug": unquote(im.group(1)) if im else None,
                "entitySlug": unquote(em.group(1)) if em else None,
                "buildingSlug": unquote(bm.group(1)) if bm else None,
                "label": squash(a.get_text()),
                "qtyHint": qty_hint or None,
            },
        )
    return links


def parse_table_cell(td: Tag) -> dict[str, Any]:
    images = _parse_images_in_cell(td)
    out: dict[str, Any] = {
        "dataValue": (td.get("data-value") or "").strip() or None,
        "text": squash(td.get_text()),
        "links": _parse_links_in_cell(td),
    }
    if images:
        out["images"] = images
    return out


def _th_colspan(th: Tag) -> int:
    raw = (th.get("colspan") or "1").strip() if isinstance(th, Tag) else "1"
    try:
        n = int(raw)
    except ValueError:
        return 1
    return max(1, min(n, 16))


def parse_data_table_table(table: Tag) -> dict[str, Any]:
    """`headers` развёрнуты по `colspan` так, чтобы их длина совпадала с числом `<td>` в строке.

    На вики RustClash первый `<th>` часто имеет `colspan=2` (иконка + название),
    из-за чего `headers` короче `td`-ячеек. Без выравнивания фронт при index-zip
    рендерит «Чертеж» над иконкой, «Ингредиенты» над текстом и т. д. — все колонки
    смещены на одну. Здесь повторяем подпись только в первой ячейке, а в остальных
    спанне-ячейках кладём пустую строку.
    """

    headers: list[str] = []
    thead = table.select_one("thead tr")
    if thead:
        for th in thead.select("th"):
            label = squash(th.get_text())
            span = _th_colspan(th)
            headers.append(label)
            for _ in range(span - 1):
                headers.append("")

    rows: list[dict[str, Any]] = []
    for tr in table.select("tbody tr"):
        cells: list[dict[str, Any]] = []
        for td in tr.select("td"):
            cells.append(parse_table_cell(td))
        if cells:
            row_obj: dict[str, Any] = {"cells": cells}
            dg = (tr.get("data-group") or "").strip()
            if dg:
                row_obj["dataGroup"] = dg
            dg2 = (tr.get("data-group2") or "").strip()
            if dg2:
                row_obj["dataGroup2"] = dg2
            rows.append(row_obj)
    return {"headers": headers, "rows": rows}


def parse_tab_tables(soup: BeautifulSoup) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for div in soup.select("body .tab-block .tab-page.tab-table[data-name]"):
        name = (div.get("data-name") or "").strip()
        if not name:
            continue
        table = div.select_one("table.table")
        if not table:
            out[name] = None
        else:
            out[name] = parse_data_table_table(table)
    return out


def parse_stats_table(soup: BeautifulSoup) -> dict[str, str]:
    stats: dict[str, str] = {}
    for tr in soup.select("#right-column .stats-table tbody tr, .sub-info-block .stats-table tbody tr"):
        tds = tr.select("td")
        if len(tds) < 2:
            continue
        k, v = squash(tds[0].get_text()), squash(tds[1].get_text())
        if k:
            stats[k] = v
    return stats


def parse_info_kv(soup: BeautifulSoup) -> dict[str, str]:
    kv: dict[str, str] = {}
    for tr in soup.select(".info-table tbody tr"):
        tds = tr.select("td")
        if len(tds) < 2:
            continue
        k, v = squash(tds[0].get_text()), squash(tds[1].get_text())
        if k:
            kv[k] = v
    return kv


def parse_deployable_stats(soup: BeautifulSoup) -> dict[str, str]:
    """Таблица HP и др. у entity/building (`.deployable-stats-table`)."""
    stats: dict[str, str] = {}
    for tr in soup.select("table.deployable-stats-table tbody tr"):
        tds = tr.select("td")
        if len(tds) < 2:
            continue
        k, v = squash(tds[0].get_text()), squash(tds[1].get_text())
        if k:
            stats[k] = v
    return stats


def h2_label_to_category_slug(label: str) -> str:
    """Slug только из латиницы/цифр (заголовки EN); кириллица вырезается."""
    t = label.strip()
    if t.startswith(">"):
        t = t.lstrip("> ").strip()
    ascii_part = re.sub(r"[^a-zA-Z0-9\s\-]", "", t)
    s = ascii_part.lower().strip()
    s = re.sub(r"[^a-z0-9]+", "_", s)
    return s.strip("_")


def parse_itemlist_group_sections(html: str) -> list[tuple[str, str, list[str]]]:
    """Секции каталога предметов: [(category_slug, h2_label, [wiki_item_slug]), ...]."""
    soup = BeautifulSoup(html, "lxml")
    block = soup.select_one("div.info-block.group")
    if not block:
        return []
    sections: list[tuple[str, str, list[str]]] = []
    cur_slug: str | None = None
    cur_label = ""
    cur_items: list[str] = []
    for child in block.children:
        nm = getattr(child, "name", None)
        if nm == "h2":
            if cur_slug is not None:
                sections.append((cur_slug, cur_label, cur_items))
            cur_label = squash(child.get_text())
            cur_slug = h2_label_to_category_slug(cur_label)
            cur_items = []
        elif nm == "a" and cur_slug:
            href = (child.get("href") or "").strip()
            m = re.search(r"/item/([^/?#]+)", href)
            if m:
                cur_items.append(unquote(m.group(1)))
    if cur_slug is not None:
        sections.append((cur_slug, cur_label, cur_items))
    return sections


def parse_group_h2_labels_in_order(html: str) -> list[str]:
    """Порядок заголовков h2 в блоке каталога (для подписей RU без slug)."""
    soup = BeautifulSoup(html, "lxml")
    block = soup.select_one("div.info-block.group")
    if not block:
        return []
    return [squash(h.get_text()) for h in block.select(":scope > h2")]


def parse_environment_group_sections(html: str) -> list[tuple[str, str, list[str]]]:
    """Секции окружения: [(category_slug, h2_label, [entity_slug]), ...]."""
    soup = BeautifulSoup(html, "lxml")
    block = soup.select_one("div.info-block.group")
    if not block:
        return []
    sections: list[tuple[str, str, list[str]]] = []
    cur_slug: str | None = None
    cur_label = ""
    cur_entities: list[str] = []
    for child in block.children:
        nm = getattr(child, "name", None)
        if nm == "h2":
            if cur_slug is not None:
                sections.append((cur_slug, cur_label, cur_entities))
            cur_label = squash(child.get_text())
            cur_slug = h2_label_to_category_slug(cur_label)
            cur_entities = []
        elif nm == "table" and cur_slug:
            for a in child.select('a[href^="/entity/"]'):
                href = (a.get("href") or "").strip()
                m = re.search(r"/entity/([^/?#]+)", href)
                if m:
                    cur_entities.append(unquote(m.group(1)))
    if cur_slug is not None:
        sections.append((cur_slug, cur_label, cur_entities))
    return sections


def tier_slugs_from_locale_tabs(loc: dict[str, Any] | None) -> list[str]:
    """Из вкладки `tiers` собирает slug-и других построек семейства."""
    if not isinstance(loc, dict):
        return []
    tabs = loc.get("tabs") if isinstance(loc.get("tabs"), dict) else {}
    tt = tabs.get("tiers")
    if not isinstance(tt, dict):
        return []
    found: set[str] = set()
    for row in tt.get("rows") or []:
        if not isinstance(row, dict):
            continue
        for cell in row.get("cells") or []:
            if not isinstance(cell, dict):
                continue
            for ln in cell.get("links") or []:
                if not isinstance(ln, dict):
                    continue
                bs = ln.get("buildingSlug")
                if isinstance(bs, str) and bs.strip():
                    found.add(bs.strip())
    return sorted(found)


def structured_to_readable_text(structured: dict[str, Any], max_len: int = READABLE_MAX) -> str:
    """Плоский текст без советов (tips не включаются)."""
    lines: list[str] = []

    desc = structured.get("description")
    if isinstance(desc, str) and desc.strip():
        lines.append(desc.strip())

    props = structured.get("properties")
    if isinstance(props, dict):
        for k, v in props.items():
            ks, vs = str(k).strip(), str(v).strip()
            if ks and vs:
                lines.append(f"{ks}: {vs}")

    stats = structured.get("sidebarStats")
    if isinstance(stats, dict):
        for k, v in stats.items():
            ks, vs = str(k).strip(), str(v).strip()
            if ks and vs:
                lines.append(f"{ks}: {vs}")

    dep = structured.get("deployableStats")
    if isinstance(dep, dict):
        for k, v in dep.items():
            ks, vs = str(k).strip(), str(v).strip()
            if ks and vs:
                lines.append(f"{ks}: {vs}")

    tabs = structured.get("tabs")
    if isinstance(tabs, dict):
        for tab_name, table in tabs.items():
            if not table or not isinstance(table, dict):
                continue
            headers = [h for h in (table.get("headers") or []) if isinstance(h, str) and h]
            row_list = table.get("rows") if isinstance(table.get("rows"), list) else []
            if not row_list and not headers:
                continue
            lines.append("")
            lines.append(f"── {tab_name} ──")
            if headers:
                lines.append(" | ".join(headers))
            cap = min(len(row_list), 220)
            for i in range(cap):
                row = row_list[i]
                cells = row.get("cells") if isinstance(row, dict) else None
                if not isinstance(cells, list):
                    continue
                bits: list[str] = []
                for c in cells:
                    if not isinstance(c, dict):
                        continue
                    t = (c.get("text") or "").strip()
                    link_labels: list[str] = []
                    for ln in c.get("links") or []:
                        if isinstance(ln, dict) and ln.get("label"):
                            link_labels.append(str(ln["label"]).strip())
                    links_s = ", ".join(link_labels)
                    if t and links_s:
                        bits.append(f"{t} ({links_s})")
                    else:
                        bits.append(t or links_s)
                line = " | ".join(x for x in bits if x)
                if line:
                    lines.append(line)
            if len(row_list) > cap:
                lines.append(f"… ещё строк: {len(row_list) - cap}")

    out = "\n".join(lines).strip()
    if len(out) > max_len:
        out = out[: max_len - 1] + "…"
    return out


def extract_rustclash_item_page(html: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "lxml")
    root = soup.select_one("#left-column") or soup.body
    if not root:
        root = soup

    h1_el = root.select_one(".info-block h1") or soup.select_one("h1")
    h1 = squash(h1_el.get_text()) if h1_el else ""

    desc_el = root.select_one("p.description")
    description = squash(desc_el.get_text()) if desc_el else None

    main_img = root.select_one("img.main-icon")
    if not main_img:
        main_img = root.select_one("img#screenshot")
    if not main_img:
        ic_col = root.select_one(".icon-column img[src]")
        if ic_col:
            main_img = ic_col
    main_src = (main_img.get("src") or "").strip() if main_img else None
    if not main_src:
        og = soup.select_one('meta[property="og:image"][content]')
        if og:
            main_src = (og.get("content") or "").strip() or None
    icon_short: str | None = None
    if main_src and re.search(r"([^/]+\.png)$", main_src, re.I):
        low_ms = main_src.lower()
        # Скрины сущностей (/screenshots/) не являются short_name предмета Rust.
        if "/items" in low_ms or "items40" in low_ms or "items180" in low_ms:
            basename = unquote(re.search(r"([^/]+\.png)$", main_src, re.I).group(1))
            icon_short = basename.replace(".png", "").replace(".PNG", "")

    tabs = parse_tab_tables(soup)
    sidebar_stats = parse_stats_table(soup)
    properties = parse_info_kv(soup)
    deployable_stats = parse_deployable_stats(soup)

    out: dict[str, Any] = {
        "title": h1 or None,
        "description": description or None,
        "iconPath": main_src,
        "inferredRustIconId": icon_short,
        "properties": properties,
        "sidebarStats": sidebar_stats,
        "tabs": tabs,
    }
    if deployable_stats:
        out["deployableStats"] = deployable_stats
    return out


def rust_id_slug_map_from_group_html(html: str) -> tuple[dict[str, str], list[dict[str, str]]]:
    soup = BeautifulSoup(html, "lxml")
    m: dict[str, str] = {}
    collisions: list[dict[str, str]] = []
    for a in soup.select("a[href]"):
        href = (a.get("href") or "").strip()
        im = re.search(r"/item/([^/?#]+)", href)
        if not im:
            continue
        slug = unquote(im.group(1))
        img = a.select('img[src*="items"]')
        src = (img[0].get("src") or "").strip() if img else ""
        rust_id = rust_id_from_itemlist_img_src(src.split("?")[0]) if src else None
        if not rust_id or len(rust_id) < 2 or not re.match(r"^[a-zA-Z0-9._\-]+$", rust_id):
            continue
        prev = m.get(rust_id)
        if prev is None:
            m[rust_id] = slug
        elif prev != slug:
            collisions.append({"rustId": rust_id, "a": prev, "b": slug})
    return m, collisions


def collect_edges_from_locale(loc: dict[str, Any]) -> list[dict[str, Any]]:
    edges: list[dict[str, Any]] = []
    tabs = loc.get("tabs") if isinstance(loc.get("tabs"), dict) else {}
    for tab_name, table in tabs.items():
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
                    if ln.get("itemSlug"):
                        edges.append(
                            {
                                "rel": "item",
                                "tab": tab_name,
                                "slug": ln.get("itemSlug"),
                                "label": ln.get("label"),
                            },
                        )
                    if ln.get("entitySlug"):
                        edges.append(
                            {
                                "rel": "entity",
                                "tab": tab_name,
                                "slug": ln.get("entitySlug"),
                                "label": ln.get("label"),
                            },
                        )
                    if ln.get("buildingSlug"):
                        edges.append(
                            {
                                "rel": "building",
                                "tab": tab_name,
                                "slug": ln.get("buildingSlug"),
                                "label": ln.get("label"),
                            },
                        )
    return edges
