# Три эталона разбора Rust Wiki

Чтобы парсер был стабильным, мы фиксируем инвариант на трёх «образцовых» страницах
по одной из каждой группы:

| Тип        | Slug              | Rust ID    | Покрывает                                             |
| ---------- | ----------------- | ---------- | ----------------------------------------------------- |
| `item`     | `assault-rifle`   | `rifle.ak` | оружие, properties, sidebarStats, 7 вкладок (loot, craft, blueprint, recycle, repair, damage, mods), edges на entity/item |
| `entity`   | `bear`            | —          | животное, deployableStats, missions, ссылки на items  |
| `building` | `armored-doorway` | —          | постройка, deployableStats (HP), вкладка `tiers`, tierGroupSlugs |

Тесты: `tools/rust-wiki-mirror/tests/test_three_refs.py` — запускаются на уже скачанном
HTML без сети (`out/raw_html/...`). Прогон:

```bash
cd tools/rust-wiki-mirror
source venv/bin/activate
python3 -m pytest tests -q
```

## Закономерности (что забираем со страницы)

`extract.extract_rustclash_item_page(html)` возвращает один и тот же словарь для
всех трёх типов. Различия видны только в наполнении:

```text
{
  "title":              "Assault Rifle"                      # .info-block h1 / h1
  "description":        "...текст-абзац под заголовком..."    # p.description
  "iconPath":           "/img/items180/rifle.ak.png"         # img.main-icon | img#screenshot | .icon-column img
  "inferredRustIconId": "rifle.ak"                           # вытаскивается из items40/180/<id>.png; для скринов entity/building → null
  "properties":         {"Damage":"50","Capacity":"30",...}  # .info-table
  "sidebarStats":       {"Identifier":"1545779598",...}      # .stats-table
  "deployableStats":    {"HP":"325" | "ХП":"325" | "ХП":"2000"} # .deployable-stats-table — только для entity/building
  "tabs": {
    "<data-name>": { "headers":[...], "rows":[ {cells:[...]}, ... ] }
    # data-name берётся из .tab-block .tab-page.tab-table[data-name]
  }
}
```

### Ячейки таблицы (`tabs[*].rows[*].cells[*]`)

```text
{
  "dataValue": "1.5",                     # td[data-value]
  "text":      "1–2",
  "links": [
    {
      "href":         "/entity/locked-crate",
      "itemSlug":     null,               # /item/<slug>
      "entitySlug":   "locked-crate",     # /entity/<slug>
      "buildingSlug": null,               # /building/<slug>
      "label":        "Locked Crate",
      "qtyHint":      "×30"               # tooltip ".text-in-icon"
    }
  ],
  "images": [                              # необязательно
    {"src":"/img/items40/wood.png","alt":"Wood","rustIconId":"wood"}
  ]
}
```

### Что отличает каждую группу

| Поле                   | item                                   | entity                            | building                                  |
| ---------------------- | -------------------------------------- | --------------------------------- | ----------------------------------------- |
| Иконка `iconPath`      | `/img/items180/<rust_id>.png`          | `/img/screenshots/<slug>.png`     | `/img/screenshots/<slug>.png`             |
| `inferredRustIconId`   | заполнен (rust_id предмета)            | `null`                            | `null` (превью — не предмет)              |
| `deployableStats`      | отсутствует                            | `HP`/`ХП`                          | `HP`/`ХП`                                  |
| Типичные `tabs`        | `loot`, `craft`, `blueprint`, `recycle`, `repair`, `damage`, `mods` | `loot`, `drops`, `missions`, `has-loot` | `tiers`, плюс `loot`/`craft`/`destroyed-by` (зависит от страницы) |
| `tierGroupSlugs`       | —                                       | —                                 | список slug-ов одной семьи (см. ниже)     |

### Tier-группа построек

`tier_slugs_from_locale_tabs(loc)` собирает `buildingSlug` из вкладки `tiers`:
для `armored-doorway` → `[twig-doorway, wooden-doorway, stone-doorway, metal-doorway, armored-doorway]`.
Так выявляются «варианты» одной постройки.

### Категории сайта (`group=itemlist` / `group=environment`)

Двухпроходный парс (`parse_itemlist_group_sections`, `parse_environment_group_sections`):

* в EN-HTML берём `slug` (через `h2_label_to_category_slug` — только латинский часть);
* в RU-HTML — RU-подпись по тому же индексу `h2`;
* сохраняем как `wiki-categories.json` со списком `itemSlugs`/`entitySlugs`.

| Slug            | EN              | RU                  | Group         |
| --------------- | --------------- | ------------------- | ------------- |
| weapons         | Weapons         | Оружие              | item          |
| construction    | Construction    | Постройки           | item          |
| items           | Items           | Предметы            | item          |
| resources       | Resources       | Ресурсы             | item          |
| attire          | Attire          | Одежда              | item          |
| tools           | Tools           | Инструменты         | item          |
| medical         | Medical         | Медикаменты         | item          |
| food            | Food            | Еда                 | item          |
| ammo            | Ammo            | Боеприпасы          | item          |
| traps           | Traps           | Ловушки             | item          |
| misc            | Misc            | Разное              | item          |
| components      | Components      | Компоненты          | item          |
| electrical      | Electrical      | Электричество       | item          |
| fun             | Fun             | Развлечение         | item          |
| animals         | Animals         | Животные            | environment   |
| loot_containers | Loot Containers | Контейнеры с добычей | environment  |
| collectible     | Collectible     | Собираемое          | environment   |
| trees           | Trees           | Деревья             | environment   |
| ores            | Ores            | Руды                | environment   |
| other           | Other           | Разное              | environment   |

## URL-encoding slug-ов (важная ловушка)

`_item_url`/`_entity_url`/`_building_url` собирают URL через `quote(slug, safe='')`,
кодируя апостроф/амперсанд/`:(`/`!`. Но `fetch_crawl._html_path` сохраняет файл
с **литеральным** slug-ом из `urlparse.path`. Поэтому в `parse_build._read_html_for_url`
сегменты пути перед поиском файла декодируем через `unquote`. Без этого терялись 8
страниц (см. `tests/test_three_refs.py::test_special_char_slug_resolves`):

* `captain's-log`, `coal-:(`, `fluid-switch-&-pump`, `garry's-mod-tool-gun`,
* `hab-repair`, `hitch-&-trough`, `mini-helicopter-repair`, `plumber's-trumpet`,
* `research-paper`, `scrap-transport-helicopter-repair`, `smoke-rocket-wip!!!!`,
* `survivor's-pie`.

## Связи (relationships)

`extract.collect_edges_from_locale(loc)` уже выдаёт «рёбра» в виде:

```json
{"rel": "item|entity|building", "tab": "loot|craft|recycle|...", "slug": "...", "label": "..."}
```

`parse_build` оборачивает их в направленные:

```json
{"from": {"kind": "...", "rustId|slug": "..."}, "to": {...}, "locale": "en|ru"}
```

→ собираются в `out/scraped/relationships.json` (схема 1).

## Что попадает в БД (`rust_catalog_*`)

`backend/app/rust_catalog/sync_from_catalog.py::sync_rust_catalog_to_db` пересоздаёт:

| Таблица | Источник | Содержит |
| --- | --- | --- |
| `rust_catalog_categories` | `wiki-categories.json` | 14 item + 6 environment категорий |
| `rust_catalog_items` | `items.catalog.json` + `scraped/details/*.json` | 983 предмета |
| `rust_catalog_entities` | `scraped/entities/*.json` | 181 сущность с категорией окружения |
| `rust_catalog_buildings` | `scraped/buildings/*.json` | 113 построек, HP, tier-группа |
| `rust_catalog_building_tiers` | вкладка `tiers` | варианты материала по HP |
| `rust_catalog_item_attributes` | `properties` / `sidebarStats` / `deployableStats` | ~10к атрибутов EN+RU c `value_num`/`unit` |
| `rust_catalog_relations` | вкладки `tabs[*]` каждого scraped JSON | ~310к рёбер с `qty_min/qty_max/chance_pct` |

Шансы дропа (`chance_pct`) и количество (`qty_min`/`qty_max`) определяются по индексам
колонок таблиц через заголовки `Amount/Chance/Количество/Вероятность`. Это устойчивее
эвристики «первый процент в строке», т.к. в loot-вкладке колонка `Condition` тоже
содержит проценты (условие сохранности предмета, не шанс).

## API

`/v1/rust-catalog/...` — см. `backend/app/routers/rust_catalog.py`:

- `GET /items|entities|buildings/{key}` — карточка
- `GET /items|entities|buildings/{key}/attributes?locale=ru&source=&key_norm=`
- `GET /items|entities|buildings/{key}/relations?locale=ru&tab=loot&dst_kind=&qty_min=&qty_max=&offset=&limit=`
- `GET /items|entities|buildings/{key}/used-in?locale=ru&tab=craft&src_kind=&qty_min=&qty_max=&offset=&limit=`

`locale` ∈ {ru, en}; при отсутствии записей в выбранной локали выполняется fallback.
