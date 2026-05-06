"""Публичный каталог Rust-предметов из БД (после sync_rust_catalog)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, load_only

from app.db import get_db
from app.models import (
    RustCatalogBuilding,
    RustCatalogBuildingTier,
    RustCatalogCategory,
    RustCatalogEntity,
    RustCatalogItem,
    RustCatalogItemAttribute,
    RustCatalogRelation,
)

router = APIRouter(prefix="/v1/rust-catalog", tags=["rust-catalog"])

# Вики RustClash даёт ~80 типов вкладок. На сайте режем только декоративные:
# `skins` (внутриигровые скины — нерелевантны калькуляторам/выживанию) и `tips` (свободный пользовательский текст).
# Всё остальное — пропускаем как есть; UI отрисовывает любую вкладку с table-структурой.
EXCLUDED_WIKI_TAB_KEYS = frozenset({"skins", "tips"})

# Сохраняем имена для обратной совместимости (читали другие модули) — теперь это «всё, кроме исключённых».
ALLOWED_WIKI_TAB_KEYS: frozenset[str] = frozenset()
ENTITY_ALLOWED_WIKI_TAB_KEYS: frozenset[str] = frozenset()
BUILDING_ALLOWED_WIKI_TAB_KEYS: frozenset[str] = frozenset()


class CategoryOut(BaseModel):
    slug: str
    label_en: str = Field(serialization_alias="labelEn")
    label_ru: str = Field(serialization_alias="labelRu")
    sort_order: int = Field(serialization_alias="sortOrder")
    wiki_group: str = Field(serialization_alias="wikiGroup")

    model_config = {"populate_by_name": True}


class ItemSummaryOut(BaseModel):
    """Список карточек — без больших текстов описания."""

    id: str
    category_slug: str = Field(serialization_alias="categorySlug")
    name_en: str = Field(serialization_alias="nameEn")
    name_ru: str | None = Field(default=None, serialization_alias="nameRu")
    icon_url: str = Field(serialization_alias="iconUrl")

    model_config = {"populate_by_name": True}


class ItemDetailOut(ItemSummaryOut):
    description_en: str | None = Field(default=None, serialization_alias="descriptionEn")
    description_ru: str | None = Field(default=None, serialization_alias="descriptionRu")
    """`en` / `ru` → ключ вкладки из вики → объект таблицы `{ headers, rows }`."""
    wiki_tabs: dict[str, dict[str, Any]] | None = Field(default=None, serialization_alias="wikiTabs")

    model_config = {"populate_by_name": True}


class ItemPageOut(BaseModel):
    items: list[ItemSummaryOut]
    total: int
    offset: int
    limit: int
    has_more: bool = Field(serialization_alias="hasMore")

    model_config = {"populate_by_name": True}


class EntitySummaryOut(BaseModel):
    """Карточка сущности вики (slug страницы = id)."""

    id: str
    category_slug: str = Field(serialization_alias="categorySlug")
    name_en: str = Field(serialization_alias="nameEn")
    name_ru: str | None = Field(default=None, serialization_alias="nameRu")
    icon_url: str = Field(serialization_alias="iconUrl")

    model_config = {"populate_by_name": True}


class EntityPageOut(BaseModel):
    items: list[EntitySummaryOut]
    total: int
    offset: int
    limit: int
    has_more: bool = Field(serialization_alias="hasMore")

    model_config = {"populate_by_name": True}


class EntityDetailOut(EntitySummaryOut):
    description_en: str | None = Field(default=None, serialization_alias="descriptionEn")
    description_ru: str | None = Field(default=None, serialization_alias="descriptionRu")
    wiki_tabs: dict[str, dict[str, Any]] | None = Field(default=None, serialization_alias="wikiTabs")
    urls: dict[str, str] | None = Field(default=None, description="en / ru страницы на RustClash")
    deployable_stats: dict[str, str] | None = Field(default=None, serialization_alias="deployableStats")

    model_config = {"populate_by_name": True}


class BuildingTierVariantOut(BaseModel):
    wiki_slug: str = Field(serialization_alias="wikiSlug")
    label_en: str | None = Field(default=None, serialization_alias="labelEn")
    hp: int | None = None
    sort_order: int = Field(serialization_alias="sortOrder")
    current: bool = False


class BuildingSummaryOut(BaseModel):
    id: str
    name_en: str = Field(serialization_alias="nameEn")
    name_ru: str | None = Field(default=None, serialization_alias="nameRu")
    icon_url: str = Field(serialization_alias="iconUrl")
    hp: int | None = None
    tier_group_key: str | None = Field(default=None, serialization_alias="tierGroupKey")
    family_slug: str = Field(serialization_alias="familySlug")

    model_config = {"populate_by_name": True}


class BuildingFamilyCountOut(BaseModel):
    family_slug: str = Field(serialization_alias="familySlug")
    total: int

    model_config = {"populate_by_name": True}


class BuildingPageOut(BaseModel):
    items: list[BuildingSummaryOut]
    total: int
    offset: int
    limit: int
    has_more: bool = Field(serialization_alias="hasMore")

    model_config = {"populate_by_name": True}


class BuildingDetailOut(BuildingSummaryOut):
    description_en: str | None = Field(default=None, serialization_alias="descriptionEn")
    description_ru: str | None = Field(default=None, serialization_alias="descriptionRu")
    wiki_tabs: dict[str, dict[str, Any]] | None = Field(default=None, serialization_alias="wikiTabs")
    urls: dict[str, str] | None = None
    tier_variants: list[BuildingTierVariantOut] = Field(default_factory=list, serialization_alias="tierVariants")

    model_config = {"populate_by_name": True}


class AttributeOut(BaseModel):
    """Машиночитаемый атрибут (из properties / sidebarStats / deployableStats)."""

    key_en: str = Field(serialization_alias="keyEn")
    key_norm: str = Field(serialization_alias="keyNorm")
    value_text: str = Field(serialization_alias="valueText")
    value_num: float | None = Field(default=None, serialization_alias="valueNum")
    unit: str | None = None
    source: str
    locale: str

    model_config = {"populate_by_name": True}


class AttributesResponse(BaseModel):
    """Атрибуты одного владельца (item / entity / building) в выбранной локали."""

    owner_kind: str = Field(serialization_alias="ownerKind")
    owner_key: str = Field(serialization_alias="ownerKey")
    locale: str = Field(description="Запрошенная локаль (en / ru); fallback применён при необходимости")
    attributes: list[AttributeOut]

    model_config = {"populate_by_name": True}


class RelationOut(BaseModel):
    """Одно ребро вики: tab=loot|craft|recycle|...|destroyed-by|tiers."""

    src_kind: str = Field(serialization_alias="srcKind")
    src_key: str = Field(serialization_alias="srcKey")
    dst_kind: str = Field(serialization_alias="dstKind")
    dst_key: str = Field(serialization_alias="dstKey")
    tab: str
    locale: str
    qty_min: float | None = Field(default=None, serialization_alias="qtyMin")
    qty_max: float | None = Field(default=None, serialization_alias="qtyMax")
    chance_pct: float | None = Field(default=None, serialization_alias="chancePct")
    label: str | None = None

    model_config = {"populate_by_name": True}


class RelationsPageOut(BaseModel):
    """Постраничный список рёбер (исходящих/входящих)."""

    owner_kind: str = Field(serialization_alias="ownerKind")
    owner_key: str = Field(serialization_alias="ownerKey")
    direction: str = Field(description="'out' (исходящие) | 'in' (входящие)")
    locale: str
    items: list[RelationOut]
    total: int
    offset: int
    limit: int
    has_more: bool = Field(serialization_alias="hasMore")

    model_config = {"populate_by_name": True}


_RESOURCE_KIND_ITEM = "item"
_RESOURCE_KIND_ENTITY = "entity"
_RESOURCE_KIND_BUILDING = "building"
_ALLOWED_KIND = frozenset({_RESOURCE_KIND_ITEM, _RESOURCE_KIND_ENTITY, _RESOURCE_KIND_BUILDING})
_ALLOWED_LOCALE = frozenset({"en", "ru"})


def _resolve_locale(locale: str | None) -> str:
    """Нормализуем locale: пустое/None → 'ru'. Любая ошибка валидации → 422 у FastAPI выше."""
    s = (locale or "").strip().lower()
    if s in _ALLOWED_LOCALE:
        return s
    return "ru"


def _ensure_resource_exists(db: Session, kind: str, key: str) -> None:
    """404, если предмет/сущность/постройка с таким ключом отсутствует."""
    if kind == _RESOURCE_KIND_ITEM:
        if db.get(RustCatalogItem, key) is None:
            raise HTTPException(status_code=404, detail="Item not found")
    elif kind == _RESOURCE_KIND_ENTITY:
        if db.get(RustCatalogEntity, key) is None:
            raise HTTPException(status_code=404, detail="Entity not found")
    elif kind == _RESOURCE_KIND_BUILDING:
        if db.get(RustCatalogBuilding, key) is None:
            raise HTTPException(status_code=404, detail="Building not found")
    else:  # защита от опечатки в роутере
        raise HTTPException(status_code=400, detail=f"Unsupported owner kind: {kind!r}")


def _attributes_for(
    db: Session,
    *,
    owner_kind: str,
    owner_key: str,
    locale: str,
    source: str | None,
    key_norm: str | None,
) -> list[AttributeOut]:
    """Атрибуты `owner` в `locale`. Если запись по ключу есть только в другой локали — берём её (fallback)."""

    stmt = select(RustCatalogItemAttribute).where(
        RustCatalogItemAttribute.owner_kind == owner_kind,
        RustCatalogItemAttribute.owner_key == owner_key,
    )
    if source and source.strip().lower() in ("properties", "sidebar", "deployable"):
        stmt = stmt.where(RustCatalogItemAttribute.source == source.strip().lower())
    if key_norm and key_norm.strip():
        stmt = stmt.where(RustCatalogItemAttribute.key_norm == key_norm.strip().lower())
    rows = db.scalars(stmt).all()

    by_key: dict[tuple[str, str], RustCatalogItemAttribute] = {}
    fallback_locale = "en" if locale == "ru" else "ru"
    for r in rows:
        sig = (r.source, r.key_norm)
        prev = by_key.get(sig)
        if prev is None:
            by_key[sig] = r
            continue
        # Предпочитаем нужную локаль; иначе оставляем то, что было.
        if r.locale == locale and prev.locale != locale:
            by_key[sig] = r
        elif r.locale == fallback_locale and prev.locale not in (locale, fallback_locale):
            by_key[sig] = r

    out: list[AttributeOut] = []
    for r in sorted(by_key.values(), key=lambda x: (x.source, x.key_norm)):
        out.append(
            AttributeOut(
                key_en=r.key_en,
                key_norm=r.key_norm,
                value_text=r.value_text,
                value_num=float(r.value_num) if r.value_num is not None else None,
                unit=r.unit,
                source=r.source,
                locale=r.locale,
            ),
        )
    return out


def _relations_page(
    db: Session,
    *,
    direction: str,
    owner_kind: str,
    owner_key: str,
    locale: str,
    tab: str | None,
    other_kind: str | None,
    qty_min: float | None,
    qty_max: float | None,
    offset: int,
    limit: int,
) -> RelationsPageOut:
    """`direction='out'` → owner — это `src_*`. `direction='in'` → owner — это `dst_*`."""

    if direction == "out":
        anchor_kind_col = RustCatalogRelation.src_kind
        anchor_key_col = RustCatalogRelation.src_key
        other_kind_col = RustCatalogRelation.dst_kind
    else:
        anchor_kind_col = RustCatalogRelation.dst_kind
        anchor_key_col = RustCatalogRelation.dst_key
        other_kind_col = RustCatalogRelation.src_kind

    base_where: list = [
        anchor_kind_col == owner_kind,
        anchor_key_col == owner_key,
        RustCatalogRelation.locale == locale,
    ]
    if tab and tab.strip():
        base_where.append(RustCatalogRelation.tab == tab.strip().lower())
    if other_kind and other_kind.strip().lower() in _ALLOWED_KIND:
        base_where.append(other_kind_col == other_kind.strip().lower())
    if qty_min is not None:
        base_where.append(RustCatalogRelation.qty_min >= qty_min)
    if qty_max is not None:
        base_where.append(RustCatalogRelation.qty_max <= qty_max)

    count_stmt = select(func.count()).select_from(RustCatalogRelation).where(*base_where)
    total = int(db.scalar(count_stmt) or 0)

    fallback_used = locale
    if total == 0:
        # Fallback: если в выбранной локали нет ни одного ребра — пробуем вторую.
        other_loc = "en" if locale == "ru" else "ru"
        base_where[2] = RustCatalogRelation.locale == other_loc
        total_alt = int(db.scalar(select(func.count()).select_from(RustCatalogRelation).where(*base_where)) or 0)
        if total_alt > 0:
            total = total_alt
            fallback_used = other_loc

    stmt = (
        select(RustCatalogRelation)
        .where(*base_where)
        .order_by(
            RustCatalogRelation.tab.asc(),
            RustCatalogRelation.dst_kind.asc(),
            RustCatalogRelation.dst_key.asc(),
            RustCatalogRelation.id.asc(),
        )
        .offset(offset)
        .limit(limit)
    )
    rows = db.scalars(stmt).all()
    items = [
        RelationOut(
            src_kind=r.src_kind,
            src_key=r.src_key,
            dst_kind=r.dst_kind,
            dst_key=r.dst_key,
            tab=r.tab,
            locale=r.locale,
            qty_min=float(r.qty_min) if r.qty_min is not None else None,
            qty_max=float(r.qty_max) if r.qty_max is not None else None,
            chance_pct=float(r.chance_pct) if r.chance_pct is not None else None,
            label=r.label,
        )
        for r in rows
    ]
    has_more = offset + len(items) < total
    return RelationsPageOut(
        owner_kind=owner_kind,
        owner_key=owner_key,
        direction=direction,
        locale=fallback_used,
        items=items,
        total=total,
        offset=offset,
        limit=limit,
        has_more=has_more,
    )


def _wiki_tabs_filtered_from_blob(
    blob: object | None,
    *,
    allowed: frozenset[str] | None = None,
) -> dict[str, dict[str, Any]] | None:
    """Возвращает все вкладки кроме `EXCLUDED_WIKI_TAB_KEYS`.

    Параметр `allowed` оставлен для обратной совместимости (исторически передавался
    жёсткий whitelist), но больше не используется — фильтрация идёт по чёрному списку.
    """
    _ = allowed
    if not isinstance(blob, dict):
        return None
    locales = blob.get("locales")
    if not isinstance(locales, dict):
        return None
    out: dict[str, dict[str, Any]] = {}
    for loc in ("en", "ru"):
        loc_data = locales.get(loc)
        if not isinstance(loc_data, dict):
            continue
        tabs = loc_data.get("tabs")
        if not isinstance(tabs, dict):
            continue
        filtered: dict[str, Any] = {}
        for key, val in tabs.items():
            if not isinstance(key, str) or not key.strip():
                continue
            if key in EXCLUDED_WIKI_TAB_KEYS or val is None:
                continue
            if isinstance(val, dict):
                rows = val.get("rows")
                if isinstance(rows, list) and rows:
                    filtered[key] = val
        if filtered:
            out[loc] = filtered
    return out or None


def _entity_urls_from_blob(blob: object | None) -> dict[str, str] | None:
    if not isinstance(blob, dict):
        return None
    raw = blob.get("urls")
    if not isinstance(raw, dict):
        return None
    out: dict[str, str] = {}
    for k in ("en", "ru"):
        v = raw.get(k)
        if isinstance(v, str) and v.strip():
            out[k] = v.strip()
    return out or None


def _entity_descriptions_from_blob(blob: object | None) -> tuple[str | None, str | None]:
    if not isinstance(blob, dict):
        return None, None
    locales = blob.get("locales")
    if not isinstance(locales, dict):
        return None, None
    de = dr = None
    lo_en = locales.get("en") if isinstance(locales.get("en"), dict) else {}
    lo_ru = locales.get("ru") if isinstance(locales.get("ru"), dict) else {}
    if isinstance(lo_en.get("description"), str) and lo_en["description"].strip():
        de = " ".join(lo_en["description"].strip().split())
    if isinstance(lo_ru.get("description"), str) and lo_ru["description"].strip():
        dr = " ".join(lo_ru["description"].strip().split())
    return de, dr


def _deployable_stats_from_scrape_blob(blob: object | None) -> dict[str, str] | None:
    """deployableStats из locales.en/ru (entity или building JSON)."""
    if not isinstance(blob, dict):
        return None
    locales = blob.get("locales")
    if not isinstance(locales, dict):
        return None
    for loc in ("en", "ru"):
        lo = locales.get(loc)
        if not isinstance(lo, dict):
            continue
        dep = lo.get("deployableStats")
        if isinstance(dep, dict) and dep:
            out: dict[str, str] = {}
            for k, v in dep.items():
                if k is None or v is None:
                    continue
                ks, vs = str(k).strip(), str(v).strip()
                if ks and vs:
                    out[ks] = vs
            if out:
                return out
    return None


def _building_descriptions_from_blob(blob: object | None) -> tuple[str | None, str | None]:
    """Текст.description из корня JSON постройки."""
    if not isinstance(blob, dict):
        return None, None
    text_root = blob.get("text")
    if not isinstance(text_root, dict):
        return None, None
    te = text_root.get("en") if isinstance(text_root.get("en"), str) else None
    tr = text_root.get("ru") if isinstance(text_root.get("ru"), str) else None
    de = " ".join(te.strip().split()) if te and te.strip() else None
    dr = " ".join(tr.strip().split()) if tr and tr.strip() else None
    return de, dr


def _item_list_filters(
    category: str | None,
    q: str | None,
) -> list:
    wheres: list = []
    if category and category.strip():
        wheres.append(RustCatalogItem.category_slug == category.strip())
    if q and q.strip():
        term = f"%{q.strip().lower()}%"
        wheres.append(
            or_(
                RustCatalogItem.short_name.ilike(term),
                RustCatalogItem.name_en.ilike(term),
                func.coalesce(RustCatalogItem.name_ru, "").ilike(term),
            ),
        )
    return wheres


@router.get("/categories", response_model=list[CategoryOut])
def list_categories(
    db: Annotated[Session, Depends(get_db)],
    group: str | None = Query(
        None,
        description="Фильтр: item | environment (wiki_group)",
    ),
) -> list[CategoryOut]:
    stmt = select(RustCatalogCategory).order_by(
        RustCatalogCategory.sort_order.asc(),
        RustCatalogCategory.slug.asc(),
    )
    if group and group.strip():
        g = group.strip().lower()
        if g == "item":
            stmt = stmt.where(RustCatalogCategory.wiki_group == "item")
        elif g in ("environment", "env"):
            stmt = stmt.where(RustCatalogCategory.wiki_group == "environment")
    rows = db.scalars(stmt).all()
    return [
        CategoryOut(
            slug=r.slug,
            label_en=r.label_en,
            label_ru=r.label_ru,
            sort_order=r.sort_order,
            wiki_group=r.wiki_group,
        )
        for r in rows
    ]


@router.get("/items/{short_name}", response_model=ItemDetailOut)
def get_item(db: Annotated[Session, Depends(get_db)], short_name: str) -> ItemDetailOut:
    row = db.get(RustCatalogItem, short_name.strip())
    if row is None:
        raise HTTPException(status_code=404, detail="Item not found")
    return ItemDetailOut(
        id=row.short_name,
        category_slug=row.category_slug,
        name_en=row.name_en,
        name_ru=row.name_ru,
        icon_url=row.icon_url,
        description_en=row.description_en,
        description_ru=row.description_ru,
        wiki_tabs=_wiki_tabs_filtered_from_blob(row.scraped_detail_json, allowed=ALLOWED_WIKI_TAB_KEYS),
    )


@router.get("/item-ids", response_model=list[str])
def list_item_short_names(db: Annotated[Session, Depends(get_db)]) -> list[str]:
    """Все short_name по имени EN — для SSG и служебных сценариев (список короткий по сети)."""

    rows = db.scalars(select(RustCatalogItem.short_name).order_by(RustCatalogItem.name_en.asc())).all()
    return list(rows)


@router.get("/items", response_model=ItemPageOut)
def list_items(
    db: Annotated[Session, Depends(get_db)],
    category: str | None = Query(None, description="Фильтр по slug категории"),
    q: str | None = Query(None, min_length=1, max_length=200, description="Поиск по id / nameEn / nameRu"),
    offset: int = Query(0, ge=0, le=500_000),
    limit: int = Query(48, ge=1, le=200),
) -> ItemPageOut:
    wheres = _item_list_filters(category, q)
    count_stmt = select(func.count()).select_from(RustCatalogItem)
    for w in wheres:
        count_stmt = count_stmt.where(w)
    total = int(db.scalar(count_stmt) or 0)

    stmt = select(RustCatalogItem).options(
        load_only(
            RustCatalogItem.short_name,
            RustCatalogItem.category_slug,
            RustCatalogItem.name_en,
            RustCatalogItem.name_ru,
            RustCatalogItem.icon_url,
        ),
    )
    for w in wheres:
        stmt = stmt.where(w)
    stmt = stmt.order_by(RustCatalogItem.name_en.asc()).offset(offset).limit(limit)
    rows = db.scalars(stmt).all()
    items = [
        ItemSummaryOut(
            id=r.short_name,
            category_slug=r.category_slug,
            name_en=r.name_en,
            name_ru=r.name_ru,
            icon_url=r.icon_url,
        )
        for r in rows
    ]
    has_more = offset + len(items) < total
    return ItemPageOut(items=items, total=total, offset=offset, limit=limit, has_more=has_more)


def _entity_list_filters(category: str | None, q: str | None) -> list:
    wheres: list = []
    if category and category.strip():
        wheres.append(RustCatalogEntity.category_slug == category.strip())
    if q and q.strip():
        term = f"%{q.strip().lower()}%"
        wheres.append(
            or_(
                RustCatalogEntity.wiki_slug.ilike(term),
                RustCatalogEntity.name_en.ilike(term),
                func.coalesce(RustCatalogEntity.name_ru, "").ilike(term),
            ),
        )
    return wheres


@router.get("/entities", response_model=EntityPageOut)
def list_entities(
    db: Annotated[Session, Depends(get_db)],
    category: str | None = Query(None, description="Фильтр по slug категории окружения"),
    q: str | None = Query(None, min_length=1, max_length=200, description="Поиск по slug / nameEn / nameRu"),
    offset: int = Query(0, ge=0, le=500_000),
    limit: int = Query(48, ge=1, le=200),
) -> EntityPageOut:
    wheres = _entity_list_filters(category, q)
    count_stmt = select(func.count()).select_from(RustCatalogEntity)
    for w in wheres:
        count_stmt = count_stmt.where(w)
    total = int(db.scalar(count_stmt) or 0)

    stmt = select(RustCatalogEntity).options(
        load_only(
            RustCatalogEntity.wiki_slug,
            RustCatalogEntity.category_slug,
            RustCatalogEntity.name_en,
            RustCatalogEntity.name_ru,
            RustCatalogEntity.icon_url,
        ),
    )
    for w in wheres:
        stmt = stmt.where(w)
    stmt = stmt.order_by(RustCatalogEntity.name_en.asc(), RustCatalogEntity.wiki_slug.asc()).offset(offset).limit(limit)
    rows = db.scalars(stmt).all()
    items = [
        EntitySummaryOut(
            id=r.wiki_slug,
            category_slug=r.category_slug,
            name_en=r.name_en,
            name_ru=r.name_ru,
            icon_url=r.icon_url,
        )
        for r in rows
    ]
    has_more = offset + len(items) < total
    return EntityPageOut(items=items, total=total, offset=offset, limit=limit, has_more=has_more)


@router.get("/entities/{wiki_slug}", response_model=EntityDetailOut)
def get_entity(db: Annotated[Session, Depends(get_db)], wiki_slug: str) -> EntityDetailOut:
    slug = wiki_slug.strip()
    if not slug:
        raise HTTPException(status_code=404, detail="Entity not found")
    row = db.get(RustCatalogEntity, slug)
    if row is None:
        raise HTTPException(status_code=404, detail="Entity not found")
    blob = row.scraped_detail_json if isinstance(row.scraped_detail_json, dict) else None
    de, dr = _entity_descriptions_from_blob(blob)
    dep = _deployable_stats_from_scrape_blob(blob)
    return EntityDetailOut(
        id=row.wiki_slug,
        category_slug=row.category_slug,
        name_en=row.name_en,
        name_ru=row.name_ru,
        icon_url=row.icon_url,
        description_en=de,
        description_ru=dr,
        wiki_tabs=_wiki_tabs_filtered_from_blob(blob, allowed=ENTITY_ALLOWED_WIKI_TAB_KEYS),
        urls=_entity_urls_from_blob(blob),
        deployable_stats=dep,
    )


def _building_list_filters(q: str | None, family: str | None) -> list:
    wheres: list = []
    if q and q.strip():
        term = f"%{q.strip().lower()}%"
        wheres.append(
            or_(
                RustCatalogBuilding.wiki_slug.ilike(term),
                RustCatalogBuilding.name_en.ilike(term),
                func.coalesce(RustCatalogBuilding.name_ru, "").ilike(term),
            ),
        )
    if family and family.strip():
        wheres.append(RustCatalogBuilding.family_slug == family.strip().lower())
    return wheres


@router.get("/buildings/families", response_model=list[BuildingFamilyCountOut])
def list_building_families(db: Annotated[Session, Depends(get_db)]) -> list[BuildingFamilyCountOut]:
    stmt = (
        select(RustCatalogBuilding.family_slug, func.count())
        .group_by(RustCatalogBuilding.family_slug)
        .order_by(RustCatalogBuilding.family_slug.asc())
    )
    rows = db.execute(stmt).all()
    return [
        BuildingFamilyCountOut(family_slug=str(r[0]), total=int(r[1] or 0))
        for r in rows
        if r[0] is not None
    ]


@router.get("/buildings", response_model=BuildingPageOut)
def list_buildings(
    db: Annotated[Session, Depends(get_db)],
    q: str | None = Query(None, min_length=1, max_length=200),
    family: str | None = Query(None, min_length=1, max_length=160, description="building family slug (тип блока)"),
    offset: int = Query(0, ge=0, le=500_000),
    limit: int = Query(48, ge=1, le=200),
) -> BuildingPageOut:
    wheres = _building_list_filters(q, family)
    count_stmt = select(func.count()).select_from(RustCatalogBuilding)
    for w in wheres:
        count_stmt = count_stmt.where(w)
    total = int(db.scalar(count_stmt) or 0)

    stmt = select(RustCatalogBuilding).options(
        load_only(
            RustCatalogBuilding.wiki_slug,
            RustCatalogBuilding.name_en,
            RustCatalogBuilding.name_ru,
            RustCatalogBuilding.icon_url,
            RustCatalogBuilding.hp,
            RustCatalogBuilding.tier_group_key,
            RustCatalogBuilding.family_slug,
        ),
    )
    for w in wheres:
        stmt = stmt.where(w)
    stmt = stmt.order_by(RustCatalogBuilding.name_en.asc(), RustCatalogBuilding.wiki_slug.asc()).offset(offset).limit(limit)
    rows = db.scalars(stmt).all()
    items = [
        BuildingSummaryOut(
            id=r.wiki_slug,
            name_en=r.name_en,
            name_ru=r.name_ru,
            icon_url=r.icon_url,
            hp=r.hp,
            tier_group_key=r.tier_group_key,
            family_slug=r.family_slug,
        )
        for r in rows
    ]
    has_more = offset + len(items) < total
    return BuildingPageOut(items=items, total=total, offset=offset, limit=limit, has_more=has_more)


@router.get("/buildings/{wiki_slug}", response_model=BuildingDetailOut)
def get_building(db: Annotated[Session, Depends(get_db)], wiki_slug: str) -> BuildingDetailOut:
    slug = wiki_slug.strip()
    if not slug:
        raise HTTPException(status_code=404, detail="Building not found")
    row = db.get(RustCatalogBuilding, slug)
    if row is None:
        raise HTTPException(status_code=404, detail="Building not found")
    blob = row.scraped_detail_json if isinstance(row.scraped_detail_json, dict) else None
    de, dr = _building_descriptions_from_blob(blob)
    if not de and not dr:
        de, dr = _entity_descriptions_from_blob(blob)
    tier_rows = db.scalars(
        select(RustCatalogBuildingTier)
        .where(RustCatalogBuildingTier.tier_group_key == row.tier_group_key)
        .order_by(RustCatalogBuildingTier.sort_order.asc(), RustCatalogBuildingTier.wiki_slug.asc()),
    ).all()
    variants = [
        BuildingTierVariantOut(
            wiki_slug=t.wiki_slug,
            label_en=t.label_en,
            hp=t.hp,
            sort_order=t.sort_order,
            current=t.wiki_slug == slug,
        )
        for t in tier_rows
    ]
    return BuildingDetailOut(
        id=row.wiki_slug,
        name_en=row.name_en,
        name_ru=row.name_ru,
        icon_url=row.icon_url,
        hp=row.hp,
        tier_group_key=row.tier_group_key,
        family_slug=row.family_slug,
        description_en=de,
        description_ru=dr,
        wiki_tabs=_wiki_tabs_filtered_from_blob(blob, allowed=BUILDING_ALLOWED_WIKI_TAB_KEYS),
        urls=_entity_urls_from_blob(blob),
        tier_variants=variants,
    )


# ----- атрибуты и связи: items / entities / buildings -------------------


def _attributes_endpoint(
    db: Session,
    *,
    owner_kind: str,
    owner_key: str,
    locale: str | None,
    source: str | None,
    key_norm: str | None,
) -> AttributesResponse:
    key = owner_key.strip()
    if not key:
        raise HTTPException(status_code=404, detail=f"{owner_kind.title()} not found")
    _ensure_resource_exists(db, owner_kind, key)
    loc = _resolve_locale(locale)
    attrs = _attributes_for(
        db,
        owner_kind=owner_kind,
        owner_key=key,
        locale=loc,
        source=source,
        key_norm=key_norm,
    )
    return AttributesResponse(
        owner_kind=owner_kind,
        owner_key=key,
        locale=loc,
        attributes=attrs,
    )


def _relations_endpoint(
    db: Session,
    *,
    direction: str,
    owner_kind: str,
    owner_key: str,
    locale: str | None,
    tab: str | None,
    other_kind: str | None,
    qty_min: float | None,
    qty_max: float | None,
    offset: int,
    limit: int,
) -> RelationsPageOut:
    key = owner_key.strip()
    if not key:
        raise HTTPException(status_code=404, detail=f"{owner_kind.title()} not found")
    _ensure_resource_exists(db, owner_kind, key)
    loc = _resolve_locale(locale)
    return _relations_page(
        db,
        direction=direction,
        owner_kind=owner_kind,
        owner_key=key,
        locale=loc,
        tab=tab,
        other_kind=other_kind,
        qty_min=qty_min,
        qty_max=qty_max,
        offset=offset,
        limit=limit,
    )


# ---------- items --------------------------------------------------------


@router.get("/items/{short_name}/attributes", response_model=AttributesResponse)
def get_item_attributes(
    db: Annotated[Session, Depends(get_db)],
    short_name: str,
    locale: str | None = Query(None, description="ru | en (по умолчанию ru)"),
    source: str | None = Query(None, description="properties | sidebar | deployable"),
    key_norm: str | None = Query(None, description="`damage` / `hp` / ..."),
) -> AttributesResponse:
    return _attributes_endpoint(
        db,
        owner_kind=_RESOURCE_KIND_ITEM,
        owner_key=short_name,
        locale=locale,
        source=source,
        key_norm=key_norm,
    )


@router.get("/items/{short_name}/relations", response_model=RelationsPageOut)
def get_item_relations(
    db: Annotated[Session, Depends(get_db)],
    short_name: str,
    locale: str | None = Query(None),
    tab: str | None = Query(None, description="loot | craft | recycle | mods | damage | ..."),
    dst_kind: str | None = Query(None, description="item | entity | building"),
    qty_min: float | None = Query(None, ge=0),
    qty_max: float | None = Query(None, ge=0),
    offset: int = Query(0, ge=0, le=500_000),
    limit: int = Query(48, ge=1, le=500),
) -> RelationsPageOut:
    return _relations_endpoint(
        db,
        direction="out",
        owner_kind=_RESOURCE_KIND_ITEM,
        owner_key=short_name,
        locale=locale,
        tab=tab,
        other_kind=dst_kind,
        qty_min=qty_min,
        qty_max=qty_max,
        offset=offset,
        limit=limit,
    )


@router.get("/items/{short_name}/used-in", response_model=RelationsPageOut)
def get_item_used_in(
    db: Annotated[Session, Depends(get_db)],
    short_name: str,
    locale: str | None = Query(None),
    tab: str | None = Query(None),
    src_kind: str | None = Query(None, description="item | entity | building"),
    qty_min: float | None = Query(None, ge=0),
    qty_max: float | None = Query(None, ge=0),
    offset: int = Query(0, ge=0, le=500_000),
    limit: int = Query(48, ge=1, le=500),
) -> RelationsPageOut:
    return _relations_endpoint(
        db,
        direction="in",
        owner_kind=_RESOURCE_KIND_ITEM,
        owner_key=short_name,
        locale=locale,
        tab=tab,
        other_kind=src_kind,
        qty_min=qty_min,
        qty_max=qty_max,
        offset=offset,
        limit=limit,
    )


# ---------- entities -----------------------------------------------------


@router.get("/entities/{wiki_slug}/attributes", response_model=AttributesResponse)
def get_entity_attributes(
    db: Annotated[Session, Depends(get_db)],
    wiki_slug: str,
    locale: str | None = Query(None),
    source: str | None = Query(None),
    key_norm: str | None = Query(None),
) -> AttributesResponse:
    return _attributes_endpoint(
        db,
        owner_kind=_RESOURCE_KIND_ENTITY,
        owner_key=wiki_slug,
        locale=locale,
        source=source,
        key_norm=key_norm,
    )


@router.get("/entities/{wiki_slug}/relations", response_model=RelationsPageOut)
def get_entity_relations(
    db: Annotated[Session, Depends(get_db)],
    wiki_slug: str,
    locale: str | None = Query(None),
    tab: str | None = Query(None),
    dst_kind: str | None = Query(None),
    qty_min: float | None = Query(None, ge=0),
    qty_max: float | None = Query(None, ge=0),
    offset: int = Query(0, ge=0, le=500_000),
    limit: int = Query(48, ge=1, le=500),
) -> RelationsPageOut:
    return _relations_endpoint(
        db,
        direction="out",
        owner_kind=_RESOURCE_KIND_ENTITY,
        owner_key=wiki_slug,
        locale=locale,
        tab=tab,
        other_kind=dst_kind,
        qty_min=qty_min,
        qty_max=qty_max,
        offset=offset,
        limit=limit,
    )


@router.get("/entities/{wiki_slug}/used-in", response_model=RelationsPageOut)
def get_entity_used_in(
    db: Annotated[Session, Depends(get_db)],
    wiki_slug: str,
    locale: str | None = Query(None),
    tab: str | None = Query(None),
    src_kind: str | None = Query(None),
    qty_min: float | None = Query(None, ge=0),
    qty_max: float | None = Query(None, ge=0),
    offset: int = Query(0, ge=0, le=500_000),
    limit: int = Query(48, ge=1, le=500),
) -> RelationsPageOut:
    return _relations_endpoint(
        db,
        direction="in",
        owner_kind=_RESOURCE_KIND_ENTITY,
        owner_key=wiki_slug,
        locale=locale,
        tab=tab,
        other_kind=src_kind,
        qty_min=qty_min,
        qty_max=qty_max,
        offset=offset,
        limit=limit,
    )


# ---------- buildings ----------------------------------------------------


@router.get("/buildings/{wiki_slug}/attributes", response_model=AttributesResponse)
def get_building_attributes(
    db: Annotated[Session, Depends(get_db)],
    wiki_slug: str,
    locale: str | None = Query(None),
    source: str | None = Query(None),
    key_norm: str | None = Query(None),
) -> AttributesResponse:
    return _attributes_endpoint(
        db,
        owner_kind=_RESOURCE_KIND_BUILDING,
        owner_key=wiki_slug,
        locale=locale,
        source=source,
        key_norm=key_norm,
    )


@router.get("/buildings/{wiki_slug}/relations", response_model=RelationsPageOut)
def get_building_relations(
    db: Annotated[Session, Depends(get_db)],
    wiki_slug: str,
    locale: str | None = Query(None),
    tab: str | None = Query(None),
    dst_kind: str | None = Query(None),
    qty_min: float | None = Query(None, ge=0),
    qty_max: float | None = Query(None, ge=0),
    offset: int = Query(0, ge=0, le=500_000),
    limit: int = Query(48, ge=1, le=500),
) -> RelationsPageOut:
    return _relations_endpoint(
        db,
        direction="out",
        owner_kind=_RESOURCE_KIND_BUILDING,
        owner_key=wiki_slug,
        locale=locale,
        tab=tab,
        other_kind=dst_kind,
        qty_min=qty_min,
        qty_max=qty_max,
        offset=offset,
        limit=limit,
    )


@router.get("/buildings/{wiki_slug}/used-in", response_model=RelationsPageOut)
def get_building_used_in(
    db: Annotated[Session, Depends(get_db)],
    wiki_slug: str,
    locale: str | None = Query(None),
    tab: str | None = Query(None),
    src_kind: str | None = Query(None),
    qty_min: float | None = Query(None, ge=0),
    qty_max: float | None = Query(None, ge=0),
    offset: int = Query(0, ge=0, le=500_000),
    limit: int = Query(48, ge=1, le=500),
) -> RelationsPageOut:
    return _relations_endpoint(
        db,
        direction="in",
        owner_kind=_RESOURCE_KIND_BUILDING,
        owner_key=wiki_slug,
        locale=locale,
        tab=tab,
        other_kind=src_kind,
        qty_min=qty_min,
        qty_max=qty_max,
        offset=offset,
        limit=limit,
    )
