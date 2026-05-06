from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalog_i18n import kit_display_name, price_display_usd
from app.db import get_db
from app.models import Kit
from app.site_settings_store import is_shop_enabled

router = APIRouter(prefix="/v1", tags=["kits"])

Tone = Literal["gold", "accent", "cyan", "muted"]


class KitPerkOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    icon: str
    title: str
    body: str


class KitOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    slug: str
    name: str
    price: str
    old: str
    tone: Tone
    tags: list[str] = Field(default_factory=list)
    card_image_url: str | None = Field(default=None, alias="cardImageUrl")
    description: str = ""
    perks: list[KitPerkOut] = Field(default_factory=list)


def _kit_tags(kit: Kit) -> list[str]:
    t = kit.tags
    if isinstance(t, list):
        return [str(x) for x in t if isinstance(x, str) and x.strip()]
    return []


def _perks_for_locale(raw: object, *, locale: str) -> list[KitPerkOut]:
    if not isinstance(raw, list):
        return []
    loc = "ru" if locale.lower().startswith("ru") else "en"
    out: list[KitPerkOut] = []
    for p in raw[:50]:
        if not isinstance(p, dict):
            continue
        icon = str(p.get("icon") or "generic").strip()[:32] or "generic"
        if loc == "ru":
            title = str(p.get("titleRu") or "")
            body = str(p.get("bodyRu") or "")
        else:
            title = str(p.get("titleEn") or "")
            body = str(p.get("bodyEn") or "")
        out.append(KitPerkOut(icon=icon, title=title, body=body))
    return out


def _kit_description(kit: Kit, *, locale: str) -> str:
    loc = "ru" if locale.lower().startswith("ru") else "en"
    if loc == "ru":
        s = kit.description_ru
    else:
        s = kit.description_en
    return (s or "").strip()


def _serialize_kit(kit: Kit, *, locale: str) -> KitOut:
    name = kit_display_name(kit.titles, locale)
    if not name:
        name = kit.slug
    old = kit.old_price_usd
    old_s = price_display_usd(old) if old is not None else ""
    tone = kit.tone if kit.tone in ("gold", "accent", "cyan", "muted") else "muted"
    img = (kit.card_image_url or "").strip() or None
    return KitOut(
        slug=kit.slug,
        name=name,
        price=price_display_usd(kit.price_usd),
        old=old_s,
        tone=tone,  # type: ignore[arg-type]
        tags=_kit_tags(kit),
        cardImageUrl=img,
        description=_kit_description(kit, locale=locale),
        perks=_perks_for_locale(kit.perks, locale=locale),
    )


@router.get("/kits")
def list_kits(
    locale: str = "ru",
    db: Session = Depends(get_db),
) -> dict:
    if not is_shop_enabled(db):
        raise HTTPException(status_code=403, detail={"code": "shop_disabled"})
    stmt = (
        select(Kit)
        .where(Kit.is_visible.is_(True))
        .order_by(Kit.sort_order.asc(), Kit.slug.asc())
    )
    rows = list(db.scalars(stmt).all())
    kits = [
        _serialize_kit(k, locale=locale).model_dump(by_alias=True) for k in rows
    ]
    return {"kits": kits}


@router.get("/kits/{slug}")
def get_kit(
    slug: str,
    locale: str = "ru",
    db: Session = Depends(get_db),
) -> dict:
    if not is_shop_enabled(db):
        raise HTTPException(status_code=403, detail={"code": "shop_disabled"})
    kit = db.get(Kit, slug)
    if not kit or not kit.is_visible:
        raise HTTPException(status_code=404, detail="not_found")
    return {
        "kit": _serialize_kit(kit, locale=locale).model_dump(by_alias=True)
    }
