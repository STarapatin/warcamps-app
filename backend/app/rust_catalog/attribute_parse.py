"""Разбор строковых значений вики в `(value_num, unit)`, `key_en` → `key_norm`,
а ячеек loot/craft-таблиц — в `(qty_min, qty_max, chance_pct)`.

Источник:
  - properties (`Damage`, `Rate of Fire`, `Capacity`, `Reload`, `Despawn time`, `Aim Cone`...)
  - sidebarStats (`Identifier`, `Stack Size`, `Despawn time`...)
  - deployableStats (`HP` / `ХП`)
  - cells.text/dataValue в таблицах (`32 %`, `1–2`, `×2`, `120`)
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Iterable

# Разделитель тысяч (US: запятая, RU/EN: пробел/тонкий пробел/точка ─).
_THOUSAND_SEP_RE = re.compile(r"[\u00a0\u202f, ](?=\d{3}\b)")
_NUMBER_RE = re.compile(r"-?\d+(?:[.,]\d+)?")
_PERCENT_RE = re.compile(r"\b(\d+(?:[.,]\d+)?)\s*%")
# Числовой диапазон: "1–2", "1-2", "1 – 2", и unicode minus.
_RANGE_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*[–\-—]\s*(\d+(?:[.,]\d+)?)")
_MULT_RE = re.compile(r"^×\s*(\d+(?:[.,]\d+)?)\s*$")

# Известные единицы — латиница и кириллица; остальное идёт как unit «как есть» (если короткое).
_UNITS_KNOWN = (
    "RPM",
    "rpm",
    "sec",
    "min",
    "ms",
    "%",
    "°",
    "hour",
    "hours",
    "day",
    "days",
    "м",
    "сек",
    "мин",
    "ВВМ",
    "час",
    "часа",
    "часов",
    "день",
    "дня",
    "дней",
)


def _to_decimal(s: str) -> Decimal | None:
    s = (s or "").strip().replace("\u00a0", "").replace("\u202f", "")
    if not s:
        return None
    s = _THOUSAND_SEP_RE.sub("", s)
    s = s.replace(",", ".")
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


def parse_value(raw: str) -> tuple[Decimal | None, str | None]:
    """Из «50», «450 RPM», «4.4 sec», «×1», «32 %», «0.2°» → (число, единица).

    Возвращает (None, None), если число не извлечь.
    """
    if not raw:
        return None, None
    s = raw.strip()
    if not s:
        return None, None
    # «×1» — отдельный случай (stack size).
    m = _MULT_RE.match(s)
    if m:
        return _to_decimal(m.group(1)), "×"
    # Процент.
    mp = _PERCENT_RE.search(s)
    if mp:
        return _to_decimal(mp.group(1)), "%"
    # Угол.
    if s.endswith("°"):
        return _to_decimal(s[:-1].strip()), "°"
    # Диапазон → берём верхнюю границу для value_num (для атрибутов это редкость).
    rm = _RANGE_RE.search(s)
    if rm:
        return _to_decimal(rm.group(2)), None
    # Перед поиском одного числа удаляем разделители тысяч ("1,234,567" → "1234567").
    s_norm = _THOUSAND_SEP_RE.sub("", s)
    nm = _NUMBER_RE.search(s_norm)
    if not nm:
        return None, None
    val = _to_decimal(nm.group(0))
    if val is None:
        return None, None
    rest = (s_norm[: nm.start()] + s_norm[nm.end() :]).strip()
    if not rest:
        return val, None
    for u in _UNITS_KNOWN:
        if u and u in rest:
            return val, u
    if 1 <= len(rest) <= 12:
        return val, rest
    return val, None


def parse_qty_range(raw: str) -> tuple[Decimal | None, Decimal | None]:
    """`"1–2"` / `"1-2"` / `"×30"` / `"120"` → (qty_min, qty_max). Если одно число — оба равны."""

    if not raw:
        return None, None
    s = raw.strip().replace("\u00a0", " ")
    if not s:
        return None, None
    rm = _RANGE_RE.search(s)
    if rm:
        a = _to_decimal(rm.group(1))
        b = _to_decimal(rm.group(2))
        if a is not None and b is not None:
            lo, hi = (a, b) if a <= b else (b, a)
            return lo, hi
    s2 = s.lstrip("×x").strip()
    nm = _NUMBER_RE.search(s2)
    if nm:
        v = _to_decimal(nm.group(0))
        if v is not None:
            return v, v
    return None, None


def parse_chance_pct(raw: str) -> Decimal | None:
    if not raw:
        return None
    m = _PERCENT_RE.search(raw)
    if m:
        return _to_decimal(m.group(1))
    return None


_KEY_NORM_RE = re.compile(r"[^a-z0-9]+")
_KEY_TRANS_TABLE = str.maketrans(
    {
        "Х": "h",
        "П": "p",
        "Г": "g",
        "Н": "n",
        "Й": "y",
        "Ц": "c",
        "У": "u",
        "К": "k",
        "Е": "e",
        "ё": "e",
    },
)

# Канонические ключи: RU/EN → snake_case латиницей.
_KEY_ALIAS: dict[str, str] = {
    # general
    "hp": "hp",
    "хп": "hp",
    "health": "hp",
    "damage": "damage",
    "урон": "damage",
    "rate of fire": "rate_of_fire",
    "скорострельность": "rate_of_fire",
    "aim cone": "aim_cone",
    "разброс": "aim_cone",
    "capacity": "capacity",
    "вместимость": "capacity",
    "reload": "reload",
    "перезарядка": "reload",
    "draw": "draw",
    "достать": "draw",
    "identifier": "identifier",
    "идентификатор": "identifier",
    "stack size": "stack_size",
    "размер стака": "stack_size",
    "despawn time": "despawn_time",
    "деспаун": "despawn_time",
    "decay": "decay",
    "гниет": "decay",
    "гниёт": "decay",
    "container": "container",
    "содержание": "container",
    "velocity": "velocity",
    "скорость полета": "velocity",
    "скорость полёта": "velocity",
    "headshot": "headshot",
    "в голову": "headshot",
    # crafting
    "ingredients": "ingredients",
    "ингредиенты": "ingredients",
    "time": "time",
    "время": "time",
    "workbench level": "workbench_level",
    "уровень верстака": "workbench_level",
}


def normalize_key(key_en: str, value_text: str) -> str:
    """`"HP"`/`"ХП"` → `"hp"`. EN-ключ имеет приоритет (см. _KEY_ALIAS)."""

    s = (key_en or "").strip().lower()
    if not s:
        # fallback: в RU редко value_text помогает, но для unit-key (HP=325 → key=325) пусто.
        return ""
    if s in _KEY_ALIAS:
        return _KEY_ALIAS[s]
    # ASCII slug.
    base = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    if base:
        return base
    # Нет латиницы — пробуем транслитом для очевидных RU.
    s2 = s.translate(_KEY_TRANS_TABLE)
    base = _KEY_NORM_RE.sub("_", s2).strip("_")
    return base or "attr"


def iter_attributes_from_locale(
    loc: dict | None,
    locale: str,
) -> Iterable[tuple[str, str, str, str, Decimal | None, str | None]]:
    """`(source, key_en, key_norm, value_text, value_num, unit)` из properties/sidebar/deployable."""

    if not isinstance(loc, dict):
        return
    for src_field, src_label in (
        ("properties", "properties"),
        ("sidebarStats", "sidebar"),
        ("deployableStats", "deployable"),
    ):
        block = loc.get(src_field)
        if not isinstance(block, dict):
            continue
        for k, v in block.items():
            if not isinstance(k, str) or not isinstance(v, str):
                continue
            key_en = k.strip()
            value_text = v.strip()
            if not key_en or not value_text:
                continue
            key_norm = normalize_key(key_en, value_text)
            if not key_norm:
                continue
            value_num, unit = parse_value(value_text)
            yield src_label, key_en, key_norm, value_text, value_num, unit
