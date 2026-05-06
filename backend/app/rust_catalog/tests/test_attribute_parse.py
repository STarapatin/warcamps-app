"""Юнит-тесты на разбор значений атрибутов и количеств в строках/диапазонах."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.rust_catalog.attribute_parse import (
    iter_attributes_from_locale,
    normalize_key,
    parse_chance_pct,
    parse_qty_range,
    parse_value,
)


@pytest.mark.parametrize(
    "raw, expected_num, expected_unit",
    [
        ("50", Decimal("50"), None),
        ("450 RPM", Decimal("450"), "RPM"),
        ("4.4 sec", Decimal("4.4"), "sec"),
        ("0.2°", Decimal("0.2"), "°"),
        ("×1", Decimal("1"), "×"),
        ("32 %", Decimal("32"), "%"),
        ("1545779598", Decimal("1545779598"), None),
        ("1 hour", Decimal("1"), "hour"),
        ("1,234,567", Decimal("1234567"), None),
    ],
)
def test_parse_value_basic(raw: str, expected_num: Decimal | None, expected_unit: str | None) -> None:
    num, unit = parse_value(raw)
    assert num == expected_num
    assert unit == expected_unit


def test_parse_value_handles_empty() -> None:
    assert parse_value("") == (None, None)
    assert parse_value("   ") == (None, None)


@pytest.mark.parametrize(
    "raw, lo, hi",
    [
        ("1–2", Decimal("1"), Decimal("2")),
        ("1-2", Decimal("1"), Decimal("2")),
        ("×30", Decimal("30"), Decimal("30")),
        ("120", Decimal("120"), Decimal("120")),
        ("10–20 %", Decimal("10"), Decimal("20")),  # range overrides "%"
        ("", None, None),
    ],
)
def test_parse_qty_range(raw: str, lo: Decimal | None, hi: Decimal | None) -> None:
    a, b = parse_qty_range(raw)
    assert a == lo
    assert b == hi


def test_parse_chance_pct() -> None:
    assert parse_chance_pct("32 %") == Decimal("32")
    assert parse_chance_pct("4 %") == Decimal("4")
    assert parse_chance_pct("100%") == Decimal("100")
    assert parse_chance_pct("hp 325") is None


def test_normalize_key_aliases() -> None:
    assert normalize_key("HP", "325") == "hp"
    assert normalize_key("ХП", "325") == "hp"
    assert normalize_key("Damage", "50") == "damage"
    assert normalize_key("Урон", "50") == "damage"
    assert normalize_key("Rate of Fire", "450 RPM") == "rate_of_fire"
    assert normalize_key("Скорострельность", "450 ВВМ") == "rate_of_fire"
    assert normalize_key("Stack Size", "×1") == "stack_size"
    assert normalize_key("Размер стака", "×1") == "stack_size"


def test_iter_attributes_from_locale_assault_rifle() -> None:
    loc = {
        "title": "Assault Rifle",
        "properties": {"Damage": "50", "Capacity": "30", "Rate of Fire": "450 RPM"},
        "sidebarStats": {"Identifier": "1545779598", "Stack Size": "×1"},
        "deployableStats": {},
    }
    rows = list(iter_attributes_from_locale(loc, "en"))
    keys = {r[2] for r in rows}
    assert {"damage", "capacity", "rate_of_fire", "identifier", "stack_size"} <= keys
    by_key = {r[2]: r for r in rows}
    assert by_key["damage"][0] == "properties"
    assert by_key["damage"][3] == "50"
    assert by_key["damage"][4] == Decimal("50")
    assert by_key["rate_of_fire"][5] == "RPM"
    assert by_key["stack_size"][0] == "sidebar"


def test_iter_attributes_from_locale_bear() -> None:
    loc_en = {"deployableStats": {"HP": "325"}, "properties": {}, "sidebarStats": {}}
    loc_ru = {"deployableStats": {"ХП": "325"}, "properties": {}, "sidebarStats": {}}
    en = list(iter_attributes_from_locale(loc_en, "en"))
    ru = list(iter_attributes_from_locale(loc_ru, "ru"))
    assert en[0][2] == "hp"
    assert en[0][4] == Decimal("325")
    assert en[0][0] == "deployable"
    assert ru[0][2] == "hp"
    assert ru[0][4] == Decimal("325")
