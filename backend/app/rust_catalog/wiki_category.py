"""Категория предмета: опционально из JSON вики, затем из item-category-overrides.json, иначе infer."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

from app.rust_catalog.infer import CATEGORY_SLUGS, infer_category_slug

_CATEGORY_KEYS = frozenset({"category", "категория"})

# Подписи из вики (EN/RU) → slug как в wiki-categories.json / group=itemlist.
_WIKI_LABEL_TO_SLUG: dict[str, str] = {
    "ammunition": "ammo",
    "ammo": "ammo",
    "weapon": "weapons",
    "weapons": "weapons",
    "ranged weapon": "weapons",
    "ranged weapons": "weapons",
    "gun": "weapons",
    "guns": "weapons",
    "tool": "tools",
    "tools": "tools",
    "melee": "tools",
    "explosive": "items",
    "explosives": "items",
    "attachment": "items",
    "attachments": "items",
    "electrical": "electrical",
    "electric": "electrical",
    "construction": "construction",
    "building": "construction",
    "items": "items",
    "item": "items",
    "misc": "misc",
    "miscellaneous": "misc",
    "food": "food",
    "food water": "food",
    "medical": "medical",
    "clothing": "attire",
    "attire": "attire",
    "armor": "attire",
    "farming": "items",
    "fishing": "items",
    "vehicle": "items",
    "vehicles": "items",
    "resource": "resources",
    "resources": "resources",
    "component": "components",
    "components": "components",
    "decoration": "fun",
    "decor": "fun",
    "fun": "fun",
    "traps": "traps",
    "trap": "traps",
    "defense": "traps",
    "defences": "traps",
    "storage": "construction",
    "боеприпасы": "ammo",
    "оружие": "weapons",
    "стрелковое": "weapons",
    "инструмент": "tools",
    "инструменты": "tools",
    "ближний бой": "tools",
    "взрывчатка": "items",
    "обвес": "items",
    "электрика": "electrical",
    "электрические": "electrical",
    "стройка": "construction",
    "строительство": "construction",
    "еда": "food",
    "пища": "food",
    "медицина": "medical",
    "одежда": "attire",
    "броня": "attire",
    "ферма": "items",
    "рыбалка": "items",
    "транспорт": "items",
    "ресурсы": "resources",
    "детали": "components",
    "декор": "fun",
    "ловушки": "traps",
    "защита": "traps",
    "хранение": "construction",
}

_allowed = frozenset(CATEGORY_SLUGS)
for _k, _v in _WIKI_LABEL_TO_SLUG.items():
    if _v not in _allowed:
        raise RuntimeError(f"Bad wiki category map {_k!r} -> {_v!r}")


_BERRY_TAIL = re.compile(r"\.(berry|berries|raspberries)(\.|$)", re.I)


def _norm_label(s: str) -> str:
    return " ".join(s.strip().lower().split())


def wiki_category_label_to_slug(label: str) -> str | None:
    if not label or not label.strip():
        return None
    key = _norm_label(label)
    if not key:
        return None
    return _WIKI_LABEL_TO_SLUG.get(key)


def _kv_category_from_locale(loc: dict[str, Any]) -> str | None:
    props = loc.get("properties")
    if isinstance(props, dict):
        for pk, pv in props.items():
            if not isinstance(pk, str) or not isinstance(pv, str):
                continue
            if pk.strip().lower() in _CATEGORY_KEYS:
                return wiki_category_label_to_slug(pv)
    stats = loc.get("sidebarStats")
    if isinstance(stats, dict):
        for sk, sv in stats.items():
            if not isinstance(sk, str) or not isinstance(sv, str):
                continue
            if sk.strip().lower() in _CATEGORY_KEYS:
                return wiki_category_label_to_slug(sv)
    return None


def wiki_category_from_detail_blob(detail: dict[str, Any] | None) -> str | None:
    if not isinstance(detail, dict):
        return None
    locales = detail.get("locales")
    if not isinstance(locales, dict):
        return None
    for loc_key in ("en", "ru"):
        loc = locales.get(loc_key)
        if isinstance(loc, dict):
            hit = _kv_category_from_locale(loc)
            if hit:
                return hit
    return None


def load_category_overrides(rr: Path) -> dict[str, str]:
    path = rr / "web/public/data/rust-wiki/item-category-overrides.json"
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf8"))
    except json.JSONDecodeError:
        print(f"[warn] невалидный item-category-overrides.json: {path}", file=sys.stderr)
        return {}
    ov = raw.get("overrides")
    if not isinstance(ov, dict):
        return {}
    out: dict[str, str] = {}
    for k, v in ov.items():
        if not isinstance(k, str) or not isinstance(v, str):
            continue
        ks, vs = k.strip(), v.strip()
        if not ks or not vs:
            continue
        if vs not in _allowed:
            print(f"[warn] пропуск override: неизвестный slug {vs!r} для {ks!r}", file=sys.stderr)
            continue
        out[ks] = vs
    return out


def resolve_item_category_slug(short_name: str, detail_blob: dict | None, overrides: dict[str, str]) -> str:
    sid = short_name.strip()
    low = sid.lower()
    if sid in overrides:
        return overrides[sid]
    if isinstance(detail_blob, dict):
        from_wiki = wiki_category_from_detail_blob(detail_blob)
        if from_wiki:
            return from_wiki
    if "." in low:
        if _BERRY_TAIL.search(low) and not low.startswith("clone.") and not low.startswith("seed."):
            return "food"
    return infer_category_slug(sid)
