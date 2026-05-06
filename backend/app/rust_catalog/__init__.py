"""Категории и эвристики для Rust-предметного каталога (EN/RU имена в БД)."""

from app.rust_catalog.infer import CATEGORY_SLUGS, infer_category_slug

__all__ = ["infer_category_slug", "CATEGORY_SLUGS"]
