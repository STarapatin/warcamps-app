from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import and_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps_admin import require_admin_api_secret
from app.models import ContentPost, ContentPostLocale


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


def _tags_from_post(post: ContentPost) -> list[str]:
    t = post.tags
    if isinstance(t, list):
        return [str(x) for x in t if isinstance(x, str) and x.strip()]
    return []

Locale = Literal["ru", "en"]

router = APIRouter(prefix="/v1", tags=["content"])
admin_router = APIRouter(
    prefix="/v1/admin/content",
    tags=["admin-content"],
    dependencies=[Depends(require_admin_api_secret)],
)


class ContentLocaleBody(BaseModel):
    locale: Locale
    title: str = Field(min_length=1, max_length=300)
    excerpt: str | None = Field(default=None, max_length=2000)
    body: str = Field(min_length=1)
    cover_url: str | None = Field(default=None, alias="coverUrl", max_length=2048)

    model_config = ConfigDict(populate_by_name=True)


class ContentPostBody(BaseModel):
    slug: str = Field(min_length=1, max_length=200)
    status: Literal["draft", "published"] = "draft"
    published_at: datetime | None = Field(default=None, alias="publishedAt")
    tags: list[str] = Field(default_factory=list)
    locales: list[ContentLocaleBody] = Field(min_length=1, max_length=2)

    model_config = ConfigDict(populate_by_name=True)

    @field_validator("tags", mode="before")
    @classmethod
    def coerce_tags(cls, v: object) -> list[str]:
        if v is None:
            return []
        if isinstance(v, list):
            return [str(x) for x in v]
        return []


def _serialize_post(post: ContentPost, locale: ContentPostLocale) -> dict:
    return {
        "id": str(post.id),
        "slug": post.slug,
        "status": post.status,
        "publishedAt": post.published_at.isoformat() if post.published_at else None,
        "tags": _tags_from_post(post),
        "locale": locale.locale,
        "title": locale.title,
        "excerpt": locale.excerpt,
        "body": locale.body,
        "coverUrl": locale.cover_url,
        "updatedAt": post.updated_at.isoformat() if post.updated_at else None,
    }


def _save_locales(db: Session, post_id: UUID, locales: list[ContentLocaleBody]) -> None:
    seen: set[str] = set()
    db.query(ContentPostLocale).filter(ContentPostLocale.post_id == post_id).delete()
    for item in locales:
        if item.locale in seen:
            raise HTTPException(status_code=422, detail=f"duplicate locale: {item.locale}")
        seen.add(item.locale)
        db.add(
            ContentPostLocale(
                post_id=post_id,
                locale=item.locale,
                title=item.title.strip(),
                excerpt=item.excerpt.strip() if item.excerpt else None,
                body=item.body,
                cover_url=item.cover_url.strip() if item.cover_url else None,
            ),
        )


@router.get("/blog")
def list_blog_posts(
    locale: Locale = Query(default="ru"),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict:
    stmt = (
        select(ContentPost, ContentPostLocale)
        .join(ContentPostLocale, ContentPostLocale.post_id == ContentPost.id)
        .where(
            and_(
                ContentPost.status == "published",
                ContentPostLocale.locale == locale,
            ),
        )
        .order_by(ContentPost.published_at.desc(), ContentPost.created_at.desc())
        .limit(limit)
    )
    rows = db.execute(stmt).all()
    data = [_serialize_post(post, localized) for post, localized in rows]
    return {"posts": data}


@router.get("/blog/{slug}")
def get_blog_post(slug: str, locale: Locale = Query(default="ru"), db: Session = Depends(get_db)) -> dict:
    stmt = (
        select(ContentPost, ContentPostLocale)
        .join(ContentPostLocale, ContentPostLocale.post_id == ContentPost.id)
        .where(
            and_(
                ContentPost.slug == slug,
                ContentPost.status == "published",
                ContentPostLocale.locale == locale,
            ),
        )
    )
    row = db.execute(stmt).first()
    if not row:
        raise HTTPException(status_code=404, detail="not_found")
    post, localized = row
    return {"post": _serialize_post(post, localized)}


@admin_router.post("/posts")
def create_content_post(body: ContentPostBody, db: Session = Depends(get_db)) -> dict:
    post = ContentPost(
        slug=body.slug.strip(),
        status=body.status,
        published_at=body.published_at or (datetime.now(UTC) if body.status == "published" else None),
        tags=_normalize_tags(body.tags),
    )
    try:
        db.add(post)
        db.flush()
        _save_locales(db, post.id, body.locales)
        db.commit()
    except IntegrityError as err:
        db.rollback()
        raise HTTPException(status_code=409, detail="slug_exists") from err
    db.refresh(post)
    return {"id": str(post.id), "slug": post.slug, "status": post.status}


@admin_router.put("/posts/{post_id}")
def update_content_post(post_id: UUID, body: ContentPostBody, db: Session = Depends(get_db)) -> dict:
    post = db.get(ContentPost, post_id)
    if not post:
        raise HTTPException(status_code=404, detail="not_found")
    post.slug = body.slug.strip()
    post.status = body.status
    post.tags = _normalize_tags(body.tags)
    if body.status == "published":
        post.published_at = body.published_at or post.published_at or datetime.now(UTC)
    else:
        post.published_at = body.published_at
    _save_locales(db, post.id, body.locales)
    try:
        db.commit()
    except IntegrityError as err:
        db.rollback()
        raise HTTPException(status_code=409, detail="slug_exists") from err
    return {"id": str(post.id), "slug": post.slug, "status": post.status}


@admin_router.get("/posts")
def admin_list_posts(db: Session = Depends(get_db)) -> dict:
    posts = list(
        db.scalars(select(ContentPost).order_by(ContentPost.updated_at.desc())).all(),
    )
    out: list[dict] = []
    for p in posts:
        locs = list(
            db.scalars(
                select(ContentPostLocale).where(ContentPostLocale.post_id == p.id),
            ).all(),
        )
        title_preview = ""
        for loc in locs:
            if loc.locale == "ru":
                title_preview = loc.title
                break
        if not title_preview and locs:
            title_preview = locs[0].title
        out.append(
            {
                "id": str(p.id),
                "slug": p.slug,
                "status": p.status,
                "publishedAt": p.published_at.isoformat() if p.published_at else None,
                "tags": _tags_from_post(p),
                "titlePreview": title_preview,
                "updatedAt": p.updated_at.isoformat() if p.updated_at else None,
            },
        )
    return {"posts": out}


@admin_router.get("/posts/{post_id}")
def admin_get_post(post_id: UUID, db: Session = Depends(get_db)) -> dict:
    post = db.get(ContentPost, post_id)
    if not post:
        raise HTTPException(status_code=404, detail="not_found")
    locs = list(
        db.scalars(
            select(ContentPostLocale)
            .where(ContentPostLocale.post_id == post_id)
            .order_by(ContentPostLocale.locale.asc()),
        ).all(),
    )
    return {
        "id": str(post.id),
        "slug": post.slug,
        "status": post.status,
        "publishedAt": post.published_at.isoformat() if post.published_at else None,
        "tags": _tags_from_post(post),
        "locales": [
            {
                "locale": loc.locale,
                "title": loc.title,
                "excerpt": loc.excerpt,
                "body": loc.body,
                "coverUrl": loc.cover_url,
            }
            for loc in locs
        ],
    }


@admin_router.delete("/posts/{post_id}")
def admin_delete_post(post_id: UUID, db: Session = Depends(get_db)) -> dict:
    post = db.get(ContentPost, post_id)
    if not post:
        raise HTTPException(status_code=404, detail="not_found")
    db.delete(post)
    db.commit()
    return {"ok": True}
