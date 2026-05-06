"""Заливка `rust_catalog_relations` из scraped JSON предметов/сущностей/построек.

Алгоритм: для каждого записанного locale (en/ru) и каждой вкладки `tabs[<tab>]`
проходим по строкам; в каждой строке:
  * собираем все link-ячейки (это связи: itemSlug | entitySlug | buildingSlug);
  * в «количественных» вкладках (loot/craft/recycle/blueprint/repair/destroyed-by/tiers)
    параллельно вытаскиваем qty (×N | N–M | dataValue) и chance (% в тексте) — общие для строки;
  * во вкладках damage/mods qty/chance не выводим (там — числовые сравнения статов).

Прежний `relationships.json` поддерживался для совместимости, но он плоский (без qty/chance).
Здесь читаем оригинальные scraped JSON-ы — там вся информация.
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Iterable

from sqlalchemy import delete

from app.models import RustCatalogRelation
from app.rust_catalog.attribute_parse import parse_chance_pct, parse_qty_range

# Вкладки, где имеет смысл считать qty/chance (loot/craft и т.п.).
_QUANT_TABS = frozenset(
    {"loot", "craft", "blueprint", "recycle", "repair", "destroyed-by", "tiers", "drops", "missions"},
)

# По заголовкам колонок определяем индексы «количество» и «шанс» (EN+RU).
_QTY_HEADER_RE = re.compile(
    r"^(amount|count|quantity|qty|количество|сколько)$",
    re.I,
)
_CHANCE_HEADER_RE = re.compile(
    r"^(chance|drop\s*chance|вероятность|шанс)$",
    re.I,
)


def _header_indices(headers: list) -> tuple[int | None, int | None]:
    """(qty_idx, chance_idx) или None для отсутствующих."""

    qty_idx: int | None = None
    chance_idx: int | None = None
    for i, h in enumerate(headers or []):
        if not isinstance(h, str):
            continue
        s = h.strip()
        if not s:
            continue
        if qty_idx is None and _QTY_HEADER_RE.match(s):
            qty_idx = i
        if chance_idx is None and _CHANCE_HEADER_RE.match(s):
            chance_idx = i
    return qty_idx, chance_idx


def _cell_text_dv(cell: dict) -> tuple[str, str]:
    text = (cell.get("text") or "").strip() if isinstance(cell, dict) else ""
    dv_raw = cell.get("dataValue") if isinstance(cell, dict) else None
    dv = dv_raw.strip() if isinstance(dv_raw, str) else ""
    return text, dv


def _row_quantities(
    row: dict,
    qty_idx: int | None,
    chance_idx: int | None,
) -> tuple[Decimal | None, Decimal | None, Decimal | None]:
    """`qty_min/qty_max/chance_pct` из row по индексам колонок (см. headers таблицы).

    Если индекс не определён — поле остаётся None. Это безопаснее, чем «первый % в строке»:
    столбец Condition в loot-вкладке тоже содержит проценты (условие сохранности предмета).
    """

    cells = row.get("cells") or []
    qty_min: Decimal | None = None
    qty_max: Decimal | None = None
    chance: Decimal | None = None

    if isinstance(qty_idx, int) and 0 <= qty_idx < len(cells):
        cell = cells[qty_idx]
        if isinstance(cell, dict):
            text, dv = _cell_text_dv(cell)
            lo, hi = parse_qty_range(text)
            if lo is None and dv:
                lo, hi = parse_qty_range(dv)
            if lo is not None and hi is not None:
                qty_min, qty_max = lo, hi

    if isinstance(chance_idx, int) and 0 <= chance_idx < len(cells):
        cell = cells[chance_idx]
        if isinstance(cell, dict):
            text, _ = _cell_text_dv(cell)
            if "%" in text:
                chance = parse_chance_pct(text)

    return qty_min, qty_max, chance


def _iter_relations_from_record(
    *,
    src_kind: str,
    src_key: str,
    raw: dict,
) -> Iterable[dict]:
    locs = raw.get("locales") if isinstance(raw.get("locales"), dict) else {}
    for loc_key in ("en", "ru"):
        loc = locs.get(loc_key)
        if not isinstance(loc, dict):
            continue
        tabs = loc.get("tabs") if isinstance(loc.get("tabs"), dict) else {}
        for tab_name, table in tabs.items():
            if not isinstance(table, dict):
                continue
            qty_idx, chance_idx = _header_indices(table.get("headers") or [])
            for row in table.get("rows") or []:
                if not isinstance(row, dict):
                    continue
                qty_min: Decimal | None = None
                qty_max: Decimal | None = None
                chance: Decimal | None = None
                if tab_name in _QUANT_TABS:
                    qty_min, qty_max, chance = _row_quantities(row, qty_idx, chance_idx)
                for cell in row.get("cells") or []:
                    if not isinstance(cell, dict):
                        continue
                    for ln in cell.get("links") or []:
                        if not isinstance(ln, dict):
                            continue
                        dst_kind: str | None = None
                        dst_key: str | None = None
                        if ln.get("itemSlug"):
                            dst_kind, dst_key = "item", str(ln["itemSlug"]).strip()
                        elif ln.get("entitySlug"):
                            dst_kind, dst_key = "entity", str(ln["entitySlug"]).strip()
                        elif ln.get("buildingSlug"):
                            dst_kind, dst_key = "building", str(ln["buildingSlug"]).strip()
                        if not dst_kind or not dst_key:
                            continue
                        # qtyHint в ссылке точнее общего по строке.
                        link_qty = ln.get("qtyHint")
                        edge_qty_min = qty_min
                        edge_qty_max = qty_max
                        if isinstance(link_qty, str) and link_qty.strip():
                            lo, hi = parse_qty_range(link_qty)
                            if lo is not None and hi is not None:
                                edge_qty_min, edge_qty_max = lo, hi
                        label_raw = ln.get("label")
                        label_clean: str | None = None
                        if isinstance(label_raw, str):
                            ls = label_raw.strip()
                            if ls:
                                label_clean = ls[:512]
                        yield {
                            "src_kind": src_kind,
                            "src_key": src_key,
                            "dst_kind": dst_kind,
                            "dst_key": dst_key,
                            "tab": (str(tab_name).strip()[:48] or "other"),
                            "locale": loc_key,
                            "qty_min": edge_qty_min,
                            "qty_max": edge_qty_max,
                            "chance_pct": chance,
                            "label": label_clean,
                            "meta": None,
                        }


def _walk_scraped(
    rr: Path,
    sub: str,
    owner_field: str,
    src_kind: str,
):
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
        src_key = raw.get(owner_field)
        if not isinstance(src_key, str) or not src_key.strip():
            continue
        yield from _iter_relations_from_record(
            src_kind=src_kind,
            src_key=src_key.strip(),
            raw=raw,
        )


def sync_rust_relations_to_db(rr: Path, db, now: datetime) -> int:
    """Очищает rust_catalog_relations и заполняет из scraped/{details,entities,buildings}/*.json."""

    db.execute(delete(RustCatalogRelation))
    db.commit()

    batch: list[dict] = []
    for r in _walk_scraped(rr, "details", "rustId", "item"):
        r["synced_at"] = now
        batch.append(r)
    for r in _walk_scraped(rr, "entities", "entitySlug", "entity"):
        r["synced_at"] = now
        batch.append(r)
    for r in _walk_scraped(rr, "buildings", "wikiSlug", "building"):
        r["synced_at"] = now
        batch.append(r)

    chunk = 1000
    for i in range(0, len(batch), chunk):
        db.bulk_insert_mappings(RustCatalogRelation, batch[i : i + chunk])
    db.commit()
    print(f"OK rust_catalog_relations={len(batch)}", file=sys.stderr)
    return len(batch)
