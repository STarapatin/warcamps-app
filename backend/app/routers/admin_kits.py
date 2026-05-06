from __future__ import annotations

from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps_admin import require_admin_api_secret
from app.models import Kit
from app.routers.kits import _kit_tags


def _normalize_perks(raw: object) -> list[dict[str, str]]:
    if not isinstance(raw, list):
        return []
    out: list[dict[str, str]] = []
    for p in raw[:50]:
        if not isinstance(p, dict):
            continue
        icon = str(p.get("icon") or "generic").strip()[:32] or "generic"
        out.append(
            {
                "icon": icon,
                "titleRu": str(p.get("titleRu") or "")[:2000],
                "titleEn": str(p.get("titleEn") or "")[:2000],
                "bodyRu": str(p.get("bodyRu") or "")[:4000],
                "bodyEn": str(p.get("bodyEn") or "")[:4000],
            },
        )
    return out


def _normalize_tags(raw: list[str] | None) -> list[str]:
    if not raw:
        return []
    out: list[str] = []
    seen: set[str] = set()
    for item in raw:
        s = str(item).strip()
        if not s or len(s) > 64:
            continue
        if s not in seen:
            seen.add(s)
            out.append(s)
        if len(out) >= 24:
            break
    return out

router = APIRouter(
    prefix="/v1/admin/kits",
    tags=["admin-kits"],
    dependencies=[Depends(require_admin_api_secret)],
)


class KitAdminBody(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    slug: str = Field(min_length=1, max_length=200)
    titles: dict[str, str]
    price_usd: Decimal = Field(alias="priceUsd", ge=Decimal("0"))
    old_price_usd: Decimal | None = Field(default=None, alias="oldPriceUsd")
    tone: str = Field(max_length=16)
    is_visible: bool = Field(default=True, alias="isVisible")
    sort_order: int = Field(default=0, alias="sortOrder")
    tags: list[str] = Field(default_factory=list)
    card_image_url: str | None = Field(default=None, alias="cardImageUrl")
    description_ru: str | None = Field(default=None, alias="descriptionRu")
    description_en: str | None = Field(default=None, alias="descriptionEn")
    perks: list[dict[str, str]] = Field(default_factory=list)
    delivery_command: str | None = Field(default=None, alias="deliveryCommand")
    revoke_command: str | None = Field(default=None, alias="revokeCommand")

    @field_validator("tags", mode="before")
    @classmethod
    def coerce_tags(cls, v: object) -> list[str]:
        if v is None:
            return []
        if isinstance(v, list):
            return [str(x) for x in v]
        return []

    @field_validator("perks", mode="before")
    @classmethod
    def coerce_perks(cls, v: object) -> list[dict[str, str]]:
        if v is None:
            return []
        if isinstance(v, list):
            return [x for x in v if isinstance(x, dict)]
        return []


def _kit_to_dict(k: Kit) -> dict[str, Any]:
    perks = k.perks
    if not isinstance(perks, list):
        perks = []
    return {
        "slug": k.slug,
        "titles": k.titles,
        "priceUsd": str(k.price_usd.quantize(Decimal("0.01"))),
        "oldPriceUsd": str(k.old_price_usd.quantize(Decimal("0.01")))
        if k.old_price_usd is not None
        else None,
        "tone": k.tone,
        "isVisible": k.is_visible,
        "sortOrder": k.sort_order,
        "tags": _kit_tags(k),
        "cardImageUrl": k.card_image_url,
        "descriptionRu": k.description_ru,
        "descriptionEn": k.description_en,
        "perks": perks,
        "deliveryCommand": k.delivery_command,
        "revokeCommand": k.revoke_command,
    }


@router.get("")
def list_kits_admin(db: Session = Depends(get_db)) -> dict:
    rows = list(
        db.scalars(select(Kit).order_by(Kit.sort_order.asc(), Kit.slug.asc())).all(),
    )
    return {"kits": [_kit_to_dict(k) for k in rows]}


@router.post("")
def create_kit(body: KitAdminBody, db: Session = Depends(get_db)) -> dict:
    slug = body.slug.strip()
    if db.get(Kit, slug):
        raise HTTPException(status_code=409, detail="slug_exists")
    kit = Kit(
        slug=slug,
        titles=dict(body.titles),
        tags=_normalize_tags(body.tags),
        price_usd=body.price_usd.quantize(Decimal("0.01")),
        old_price_usd=body.old_price_usd.quantize(Decimal("0.01"))
        if body.old_price_usd is not None
        else None,
        tone=body.tone.strip()[:16],
        is_visible=body.is_visible,
        sort_order=body.sort_order,
        card_image_url=(body.card_image_url or "").strip() or None,
        description_ru=(body.description_ru or "").strip() or None,
        description_en=(body.description_en or "").strip() or None,
        perks=_normalize_perks(body.perks),
        delivery_command=(body.delivery_command or "").strip() or None,
        revoke_command=(body.revoke_command or "").strip() or None,
    )
    db.add(kit)
    try:
        db.commit()
    except IntegrityError as err:
        db.rollback()
        raise HTTPException(status_code=409, detail="slug_exists") from err
    db.refresh(kit)
    return _kit_to_dict(kit)


@router.put("/{slug}")
def update_kit(slug: str, body: KitAdminBody, db: Session = Depends(get_db)) -> dict:
    kit = db.get(Kit, slug)
    if not kit:
        raise HTTPException(status_code=404, detail="not_found")
    if body.slug.strip() != slug:
        raise HTTPException(status_code=400, detail="slug_mismatch")
    kit.titles = dict(body.titles)
    kit.price_usd = body.price_usd.quantize(Decimal("0.01"))
    kit.old_price_usd = (
        body.old_price_usd.quantize(Decimal("0.01"))
        if body.old_price_usd is not None
        else None
    )
    kit.tone = body.tone.strip()[:16]
    kit.tags = _normalize_tags(body.tags)
    kit.is_visible = body.is_visible
    kit.sort_order = body.sort_order
    kit.card_image_url = (body.card_image_url or "").strip() or None
    kit.description_ru = (body.description_ru or "").strip() or None
    kit.description_en = (body.description_en or "").strip() or None
    kit.perks = _normalize_perks(body.perks)
    kit.delivery_command = (body.delivery_command or "").strip() or None
    kit.revoke_command = (body.revoke_command or "").strip() or None
    db.add(kit)
    try:
        db.commit()
    except IntegrityError as err:
        db.rollback()
        raise HTTPException(status_code=409, detail="slug_exists") from err
    db.refresh(kit)
    return _kit_to_dict(kit)


@router.delete("/{slug}")
def delete_kit(slug: str, db: Session = Depends(get_db)) -> dict:
    kit = db.get(Kit, slug)
    if not kit:
        raise HTTPException(status_code=404, detail="not_found")
    db.delete(kit)
    db.commit()
    return {"ok": True}
