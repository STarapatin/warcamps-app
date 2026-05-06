"""Регресс-тесты на 3 эталонные страницы вики RustClash.

Эталоны фиксируют инвариант парсера: `extract.extract_rustclash_item_page`
+ `parse_build._read_html_for_url`, `tier_slugs_from_locale_tabs`,
`collect_edges_from_locale`, `parse_itemlist_group_sections` и
`parse_environment_group_sections`.

Используется уже скачанный локальный HTML (`out/raw_html/...`) — сеть не нужна.
Эталоны:
  - item:     assault-rifle  (rust_id=rifle.ak)
  - entity:   bear
  - building: armored-doorway
Дополнительно: regression на slug со спецсимволом — `captain's-log`,
покрывающий баг URL-encoding в `_read_html_for_url` (см. fetch_crawl/parse_build).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from rust_wiki_mirror.config import HOST_EN, HOST_RU, default_out_dir
from rust_wiki_mirror.extract import (
    collect_edges_from_locale,
    extract_rustclash_item_page,
    parse_environment_group_sections,
    parse_itemlist_group_sections,
    rust_id_slug_map_from_group_html,
    tier_slugs_from_locale_tabs,
)
from rust_wiki_mirror.parse_build import (
    _building_url,
    _entity_url,
    _item_url,
    _read_html_for_url,
)


@pytest.fixture(scope="session")
def out_dir() -> Path:
    p = default_out_dir()
    if not (p / "raw_html").is_dir():
        pytest.skip(f"нет {p}/raw_html — сначала ./run.sh fetch")
    return p


# ---------- item: assault-rifle ----------------------------------------


def _read_item_pair(out_dir: Path, slug: str):
    html_en = _read_html_for_url(out_dir, _item_url(HOST_EN, slug))
    html_ru = _read_html_for_url(out_dir, _item_url(HOST_RU, slug))
    return html_en, html_ru


def test_item_assault_rifle_titles(out_dir: Path) -> None:
    html_en, html_ru = _read_item_pair(out_dir, "assault-rifle")
    assert html_en, "нет EN HTML для assault-rifle"
    assert html_ru, "нет RU HTML для assault-rifle"
    st_en = extract_rustclash_item_page(html_en)
    st_ru = extract_rustclash_item_page(html_ru)
    assert st_en["title"] == "Assault Rifle"
    assert st_ru["title"] == "Штурмовая винтовка"
    assert st_en["inferredRustIconId"] == "rifle.ak"
    assert st_en["iconPath"] == "/img/items180/rifle.ak.png"


def test_item_assault_rifle_properties_and_stats(out_dir: Path) -> None:
    html_en, _ = _read_item_pair(out_dir, "assault-rifle")
    st = extract_rustclash_item_page(html_en)
    props = st["properties"]
    assert props.get("Damage") == "50"
    assert props.get("Capacity") == "30"
    assert "Rate of Fire" in props
    assert "Reload" in props
    sidebar = st["sidebarStats"]
    assert sidebar.get("Identifier") == "1545779598"
    assert sidebar.get("Stack Size") == "×1"


def test_item_assault_rifle_tabs(out_dir: Path) -> None:
    html_en, _ = _read_item_pair(out_dir, "assault-rifle")
    st = extract_rustclash_item_page(html_en)
    tabs = st["tabs"]
    for required in ("loot", "craft", "recycle", "damage", "mods", "blueprint", "repair"):
        assert required in tabs, f"вкладка {required} отсутствует"
        assert isinstance(tabs[required].get("rows"), list)
        assert tabs[required]["rows"], f"вкладка {required} пуста"


def test_item_assault_rifle_relationships(out_dir: Path) -> None:
    html_en, _ = _read_item_pair(out_dir, "assault-rifle")
    st = extract_rustclash_item_page(html_en)
    edges = collect_edges_from_locale(st)
    rels = {e["rel"] for e in edges}
    assert {"item", "entity"} <= rels, f"ожидались rel item+entity, получено {rels}"
    # mods → конкретные предметы (8x-zoom-scope, holosight, ...)
    mod_targets = {e["slug"] for e in edges if e["tab"] == "mods" and e["rel"] == "item"}
    assert "8x-zoom-scope" in mod_targets
    assert "holosight" in mod_targets


# ---------- entity: bear -----------------------------------------------


def _read_entity_pair(out_dir: Path, slug: str):
    html_en = _read_html_for_url(out_dir, _entity_url(HOST_EN, slug))
    html_ru = _read_html_for_url(out_dir, _entity_url(HOST_RU, slug))
    return html_en, html_ru


def test_entity_bear_titles_and_icon(out_dir: Path) -> None:
    html_en, html_ru = _read_entity_pair(out_dir, "bear")
    assert html_en and html_ru
    st_en = extract_rustclash_item_page(html_en)
    st_ru = extract_rustclash_item_page(html_ru)
    assert st_en["title"] == "Bear"
    assert st_ru["title"] == "Медведь"
    # Скрин превью — это не предмет; rustIconId не выводим.
    assert st_en["iconPath"] == "/img/screenshots/bear.png"
    assert st_en["inferredRustIconId"] is None


def test_entity_bear_deployable_stats(out_dir: Path) -> None:
    html_en, html_ru = _read_entity_pair(out_dir, "bear")
    st_en = extract_rustclash_item_page(html_en)
    st_ru = extract_rustclash_item_page(html_ru)
    assert st_en.get("deployableStats", {}).get("HP") == "325"
    assert st_ru.get("deployableStats", {}).get("ХП") == "325"


def test_entity_bear_tabs_have_missions(out_dir: Path) -> None:
    html_en, _ = _read_entity_pair(out_dir, "bear")
    st = extract_rustclash_item_page(html_en)
    tabs = st["tabs"]
    assert "missions" in tabs
    assert tabs["missions"]["rows"]


# ---------- building: armored-doorway ----------------------------------


def _read_building_pair(out_dir: Path, slug: str):
    html_en = _read_html_for_url(out_dir, _building_url(HOST_EN, slug))
    html_ru = _read_html_for_url(out_dir, _building_url(HOST_RU, slug))
    return html_en, html_ru


def test_building_armored_doorway_ru_present(out_dir: Path) -> None:
    _, html_ru = _read_building_pair(out_dir, "armored-doorway")
    assert html_ru, "нет RU HTML armored-doorway — нужен полный fetch"
    st_ru = extract_rustclash_item_page(html_ru)
    assert st_ru["title"] == "Дверной проём из броне-металла"
    assert st_ru.get("deployableStats", {}).get("ХП") == "2000"


def test_building_armored_doorway_tier_group(out_dir: Path) -> None:
    _, html_ru = _read_building_pair(out_dir, "armored-doorway")
    assert html_ru
    st_ru = extract_rustclash_item_page(html_ru)
    tiers = set(tier_slugs_from_locale_tabs(st_ru))
    expected = {"twig-doorway", "wooden-doorway", "stone-doorway", "metal-doorway", "armored-doorway"}
    assert expected <= tiers, f"в tierGroupSlugs не хватает: {expected - tiers}"


# ---------- regression: URL-encoded slug --------------------------------


@pytest.mark.parametrize(
    "slug",
    [
        "captain's-log",
        "fluid-switch-&-pump",
        "garry's-mod-tool-gun",
        "smoke-rocket-wip!!!!",
    ],
)
def test_special_char_slug_resolves(out_dir: Path, slug: str) -> None:
    """`_item_url` кодирует апостроф/амперсанд через `quote(safe='')`,
    но fetch сохраняет файл с литеральным slug-ом.
    `_read_html_for_url` обязан декодировать сегменты пути."""
    html = _read_html_for_url(out_dir, _item_url(HOST_RU, slug))
    assert html, f"не найден локальный HTML для {slug}"
    st = extract_rustclash_item_page(html)
    assert st["title"], f"empty title для {slug}"


# ---------- категории сайта ---------------------------------------------


def _read_group(out_dir: Path, host: str, group: str) -> str | None:
    return _read_html_for_url(out_dir, f"https://{host}/group={group}")


def test_categories_itemlist_en(out_dir: Path) -> None:
    html = _read_group(out_dir, HOST_EN, "itemlist")
    assert html, "нет HTML group=itemlist EN"
    sections = parse_itemlist_group_sections(html)
    slugs = {s for s, _, _ in sections}
    # На сайте 14 верхних категорий предметов.
    assert {"weapons", "construction", "ammo", "tools", "attire", "medical", "food", "fun"} <= slugs
    weapons_section = next((it for it in sections if it[0] == "weapons"), None)
    assert weapons_section is not None
    _, _, weapon_items = weapons_section
    assert "assault-rifle" in weapon_items


def test_categories_environment_en(out_dir: Path) -> None:
    html = _read_group(out_dir, HOST_EN, "environment")
    assert html, "нет HTML group=environment EN"
    sections = parse_environment_group_sections(html)
    slugs = {s for s, _, _ in sections}
    assert {"animals", "loot_containers", "trees", "ores"} <= slugs
    animals = next((it for it in sections if it[0] == "animals"), None)
    assert animals and "bear" in animals[2]


def test_rust_id_slug_map_includes_assault_rifle(out_dir: Path) -> None:
    html = _read_group(out_dir, HOST_EN, "itemlist")
    assert html
    m, collisions = rust_id_slug_map_from_group_html(html)
    # Маркер: rust_id=rifle.ak ↔ slug=assault-rifle.
    assert m.get("rifle.ak") == "assault-rifle"
    # Коллизий конкретно по rifle.ak быть не должно.
    assert not [c for c in collisions if c.get("rustId") == "rifle.ak"]


# ---------- regression: headers length == cells length (colspan) --------


def _all_tabs(loc: dict | None):
    if not isinstance(loc, dict):
        return
    tabs = loc.get("tabs") if isinstance(loc.get("tabs"), dict) else {}
    for name, table in tabs.items():
        if isinstance(table, dict):
            yield name, table


@pytest.mark.parametrize(
    "kind,slug",
    [("item", "assault-rifle"), ("entity", "bear"), ("building", "armored-doorway")],
)
def test_table_headers_match_cells(out_dir: Path, kind: str, slug: str) -> None:
    """Каждая `<th>` с `colspan` развёрнута: headers и cells одинаковой длины.

    Без этого фронт рендерит подписи со сдвигом (см. craft tab у `bed`: «Чертеж» над иконкой,
    «Ингредиенты» над названием — баг видимый на скриншоте).
    """
    if kind == "item":
        html_en, html_ru = _read_item_pair(out_dir, slug)
    elif kind == "entity":
        html_en, html_ru = _read_entity_pair(out_dir, slug)
    else:
        html_en, html_ru = _read_building_pair(out_dir, slug)

    for html, label in ((html_en, "en"), (html_ru, "ru")):
        if not html:
            continue
        st = extract_rustclash_item_page(html)
        for tab_name, table in _all_tabs(st):
            headers = table.get("headers") or []
            for ri, row in enumerate(table.get("rows") or []):
                cells = row.get("cells") or []
                if not cells:
                    continue
                assert len(headers) == len(cells), (
                    f"{kind}:{slug}/{label}/{tab_name} row#{ri}: "
                    f"headers={len(headers)} != cells={len(cells)}"
                )


def test_bed_craft_columns_aligned(out_dir: Path) -> None:
    """`bed` craft: первая `<th>` с `colspan=2` → 5 заголовков (с пустым после «Чертеж»)."""

    html_ru = _read_html_for_url(out_dir, _item_url(HOST_RU, "bed"))
    assert html_ru, "нет RU HTML bed"
    st = extract_rustclash_item_page(html_ru)
    craft = (st.get("tabs") or {}).get("craft")
    assert craft, "нет вкладки craft у bed"
    headers = craft["headers"]
    assert headers[0] == "Чертеж"
    assert headers[1] == ""
    assert headers[2:] == ["Ингредиенты", "Время", "Уровень верстака"]
    rows = craft["rows"]
    assert rows
    cells = rows[0]["cells"]
    assert len(cells) == len(headers)
    # cell[0]=иконка (links/text пусты, image есть), cell[1]=название («Кровать чертеж»).
    assert (cells[0].get("text") or "") == ""
    assert "Кровать" in (cells[1].get("text") or cells[1].get("dataValue") or "")
