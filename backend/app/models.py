from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    __table_args__ = (Index("users_created_at_idx", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=func.gen_random_uuid(),
    )
    steam_id: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    display_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    is_banned: Mapped[bool] = mapped_column(default=False, nullable=False)

    sessions: Mapped[list["UserSession"]] = relationship(back_populates="user")
    orders: Mapped[list["Order"]] = relationship(back_populates="user")
    subscriptions: Mapped[list["Subscription"]] = relationship(back_populates="user")


class UserSession(Base):
    __tablename__ = "sessions"
    __table_args__ = (
        Index("sessions_user_id_idx", "user_id"),
        Index("sessions_expires_at_idx", "expires_at"),
        Index("sessions_token_hash_idx", "token_hash"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=func.gen_random_uuid(),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    token_hash: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    user: Mapped["User"] = relationship(back_populates="sessions")


class Kit(Base):
    __tablename__ = "kits"
    __table_args__ = (Index("kits_visible_sort_idx", "is_visible", "sort_order"),)

    slug: Mapped[str] = mapped_column(Text, primary_key=True)
    titles: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    tags: Mapped[list[Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'[]'::jsonb"),
    )
    price_usd: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    old_price_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    tone: Mapped[str] = mapped_column(String(16), nullable=False)
    is_visible: Mapped[bool] = mapped_column(default=True, nullable=False)
    sort_order: Mapped[int] = mapped_column(default=0, nullable=False)
    card_image_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    description_ru: Mapped[str | None] = mapped_column(Text, nullable=True)
    description_en: Mapped[str | None] = mapped_column(Text, nullable=True)
    perks: Mapped[list[Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'[]'::jsonb"),
    )
    delivery_command: Mapped[str | None] = mapped_column(Text, nullable=True)
    revoke_command: Mapped[str | None] = mapped_column(Text, nullable=True)


class GameServer(Base):
    __tablename__ = "game_servers"
    __table_args__ = (Index("game_servers_active_sort_idx", "is_active", "sort_order"),)

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    label: Mapped[str] = mapped_column(Text, nullable=False)
    connect_host: Mapped[str | None] = mapped_column(Text, nullable=True)
    connect_port: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rcon_host: Mapped[str | None] = mapped_column(Text, nullable=True)
    rcon_port: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rcon_password: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)
    sort_order: Mapped[int] = mapped_column(default=0, nullable=False)


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        Index("orders_user_id_idx", "user_id"),
        Index("orders_created_at_idx", "created_at"),
        Index("orders_status_idx", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=func.gen_random_uuid(),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    total_usd: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    stripe_checkout_session_id: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        unique=True,
    )
    fulfillment_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="none",
    )

    user: Mapped["User"] = relationship(back_populates="orders")
    lines: Mapped[list["OrderLine"]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
    )
    subscriptions: Mapped[list["Subscription"]] = relationship(back_populates="order")


class OrderLine(Base):
    __tablename__ = "order_lines"
    __table_args__ = (Index("order_lines_order_id_idx", "order_id"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=func.gen_random_uuid(),
    )
    order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
    )
    cart_line_id: Mapped[str] = mapped_column(Text, nullable=False)
    kit_id: Mapped[str] = mapped_column(Text, nullable=False)
    server_id: Mapped[str] = mapped_column(Text, nullable=False)
    server_label: Mapped[str] = mapped_column(Text, nullable=False)
    kit_name: Mapped[str] = mapped_column(Text, nullable=False)
    unit_price_usd: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    order: Mapped["Order"] = relationship(back_populates="lines")


class ProcessedStripeEvent(Base):
    """Идемпотентность Stripe webhook (evt_…)."""

    __tablename__ = "processed_stripe_events"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class Subscription(Base):
    __tablename__ = "subscriptions"
    __table_args__ = (
        Index("subscriptions_user_status_idx", "user_id", "status"),
        Index("subscriptions_ends_at_idx", "ends_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=func.gen_random_uuid(),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    order_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("orders.id", ondelete="SET NULL"),
        nullable=True,
    )
    kit_id: Mapped[str] = mapped_column(Text, nullable=False)
    server_id: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="purchase")
    starts_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    managed_by: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    user: Mapped["User"] = relationship(back_populates="subscriptions")
    order: Mapped["Order | None"] = relationship(back_populates="subscriptions")


class ContentPost(Base):
    __tablename__ = "content_posts"
    __table_args__ = (
        Index("content_posts_status_published_idx", "status", "published_at"),
        Index("content_posts_slug_idx", "slug"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=func.gen_random_uuid(),
    )
    slug: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    tags: Mapped[list[Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'[]'::jsonb"),
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    locales: Mapped[list["ContentPostLocale"]] = relationship(
        back_populates="post",
        cascade="all, delete-orphan",
    )


class ContentPostLocale(Base):
    __tablename__ = "content_post_locales"
    __table_args__ = (
        Index("content_post_locales_post_locale_idx", "post_id", "locale", unique=True),
        Index("content_post_locales_locale_idx", "locale"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=func.gen_random_uuid(),
    )
    post_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("content_posts.id", ondelete="CASCADE"),
        nullable=False,
    )
    locale: Mapped[str] = mapped_column(String(8), nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    cover_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    post: Mapped["ContentPost"] = relationship(back_populates="locales")


class AppSecret(Base):
    """Простые строковые секреты по ключу (например steam_web_api_key). Храните БД вне публичных бэкапов."""

    __tablename__ = "app_secrets"

    key: Mapped[str] = mapped_column(Text, primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class AuditLog(Base):
    __tablename__ = "audit_log"
    __table_args__ = (
        Index("audit_log_created_at_idx", "created_at"),
        Index("audit_log_entity_idx", "entity_type", "entity_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    action: Mapped[str] = mapped_column(Text, nullable=False)
    entity_type: Mapped[str] = mapped_column(Text, nullable=False)
    entity_id: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class SupportTicket(Base):
    __tablename__ = "support_tickets"
    __table_args__ = (
        Index("support_tickets_created_at_idx", "created_at"),
        Index("support_tickets_user_id_idx", "user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=func.gen_random_uuid(),
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    subject: Mapped[str] = mapped_column(Text, nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    contact: Mapped[str | None] = mapped_column(Text, nullable=True)
    locale: Mapped[str] = mapped_column(String(8), nullable=False, default="ru")
    steam_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="open")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class TicketWebPushSubscription(Base):
    __tablename__ = "ticket_web_push_subscriptions"
    __table_args__ = (Index("ticket_web_push_subscriptions_user_id_idx", "user_id"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=func.gen_random_uuid(),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    endpoint: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    p256dh: Mapped[str] = mapped_column(Text, nullable=False)
    auth: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class ProcessedYookassaEvent(Base):
    __tablename__ = "processed_yookassa_events"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class AdminRustWikiJob(Base):
    """Задача запуска `wiki-catalog` в контейнере web через compose (лог для админки)."""

    __tablename__ = "admin_rust_wiki_jobs"
    __table_args__ = (Index("admin_rust_wiki_jobs_created_idx", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=func.gen_random_uuid(),
    )
    step: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    log_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    error_hint: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class RustCatalogCategory(Base):
    """Группа предметов Rust (EN/RU подпись для сайта и API)."""

    __tablename__ = "rust_catalog_categories"

    slug: Mapped[str] = mapped_column(String(48), primary_key=True)
    label_en: Mapped[str] = mapped_column(Text, nullable=False)
    label_ru: Mapped[str] = mapped_column(Text, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    wiki_group: Mapped[str] = mapped_column(String(16), nullable=False, default="item")


class RustCatalogEntity(Base):
    """Сущность вики RustClash (/entity/…): slug страницы, имена, опционально JSON скрейпа."""

    __tablename__ = "rust_catalog_entities"
    __table_args__ = (
        Index("rust_catalog_entities_name_en_idx", "name_en"),
        Index("rust_catalog_entities_category_slug_idx", "category_slug"),
    )

    wiki_slug: Mapped[str] = mapped_column(String(220), primary_key=True)
    category_slug: Mapped[str] = mapped_column(
        String(48),
        ForeignKey("rust_catalog_categories.slug", ondelete="RESTRICT"),
        nullable=False,
    )
    name_en: Mapped[str] = mapped_column(Text, nullable=False)
    name_ru: Mapped[str | None] = mapped_column(Text, nullable=True)
    icon_url: Mapped[str] = mapped_column(Text, nullable=False)
    scraped_detail_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    synced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class RustCatalogBuilding(Base):
    """Страница /building/… (типы построек)."""

    __tablename__ = "rust_catalog_buildings"
    __table_args__ = (Index("rust_catalog_buildings_name_en_idx", "name_en"),)

    wiki_slug: Mapped[str] = mapped_column(String(220), primary_key=True)
    name_en: Mapped[str] = mapped_column(Text, nullable=False)
    name_ru: Mapped[str | None] = mapped_column(Text, nullable=True)
    icon_url: Mapped[str] = mapped_column(Text, nullable=False)
    description_en: Mapped[str | None] = mapped_column(Text, nullable=True)
    description_ru: Mapped[str | None] = mapped_column(Text, nullable=True)
    hp: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tier_group_key: Mapped[str | None] = mapped_column(String(480), nullable=True)
    family_slug: Mapped[str] = mapped_column(String(160), nullable=False)
    scraped_detail_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    synced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class RustCatalogBuildingTier(Base):
    """Строки вкладки tiers (варианты брони/материала в группе)."""

    __tablename__ = "rust_catalog_building_tiers"
    __table_args__ = (Index("rust_catalog_building_tiers_group_idx", "tier_group_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tier_group_key: Mapped[str] = mapped_column(String(480), nullable=False)
    wiki_slug: Mapped[str] = mapped_column(
        String(220),
        ForeignKey("rust_catalog_buildings.wiki_slug", ondelete="CASCADE"),
        nullable=False,
    )
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    hp: Mapped[int | None] = mapped_column(Integer, nullable=True)
    label_en: Mapped[str | None] = mapped_column(Text, nullable=True)


class RustCatalogItem(Base):
    """Предмет каталога: short_name, EN/RU имя, ссылка на иконку, категория."""

    __tablename__ = "rust_catalog_items"
    __table_args__ = (
        Index("rust_catalog_items_category_slug_idx", "category_slug"),
    )

    short_name: Mapped[str] = mapped_column(String(220), primary_key=True)
    category_slug: Mapped[str] = mapped_column(
        String(48),
        ForeignKey("rust_catalog_categories.slug", ondelete="RESTRICT"),
        nullable=False,
    )
    name_en: Mapped[str] = mapped_column(Text, nullable=False)
    name_ru: Mapped[str | None] = mapped_column(Text, nullable=True)
    icon_url: Mapped[str] = mapped_column(Text, nullable=False)
    description_en: Mapped[str | None] = mapped_column(Text, nullable=True)
    description_ru: Mapped[str | None] = mapped_column(Text, nullable=True)
    scraped_detail_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    synced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class RustCatalogItemAttribute(Base):
    """Машиночитаемые атрибуты (Damage, RPM, HP, Stack Size...) — owner=item|entity|building."""

    __tablename__ = "rust_catalog_item_attributes"
    __table_args__ = (
        Index("rust_catalog_item_attributes_owner_idx", "owner_kind", "owner_key"),
        Index("rust_catalog_item_attributes_key_idx", "owner_kind", "key_norm"),
        Index(
            "rust_catalog_item_attributes_uniq",
            "owner_kind",
            "owner_key",
            "key_norm",
            "locale",
            unique=True,
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    owner_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    owner_key: Mapped[str] = mapped_column(String(220), nullable=False)
    source: Mapped[str] = mapped_column(String(24), nullable=False)
    key_en: Mapped[str] = mapped_column(Text, nullable=False)
    key_norm: Mapped[str] = mapped_column(String(80), nullable=False)
    value_text: Mapped[str] = mapped_column(Text, nullable=False)
    value_num: Mapped[Decimal | None] = mapped_column(Numeric(20, 6), nullable=True)
    unit: Mapped[str | None] = mapped_column(String(24), nullable=True)
    locale: Mapped[str] = mapped_column(String(8), nullable=False)
    synced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class RustCatalogRelation(Base):
    """Нормализованное ребро вики: source → tab → destination (loot/craft/recycle/...)."""

    __tablename__ = "rust_catalog_relations"
    __table_args__ = (
        Index("rust_catalog_relations_src_idx", "src_kind", "src_key"),
        Index("rust_catalog_relations_dst_idx", "dst_kind", "dst_key"),
        Index("rust_catalog_relations_tab_idx", "tab"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    src_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    src_key: Mapped[str] = mapped_column(String(220), nullable=False)
    dst_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    dst_key: Mapped[str] = mapped_column(String(220), nullable=False)
    tab: Mapped[str] = mapped_column(String(48), nullable=False)
    locale: Mapped[str] = mapped_column(String(8), nullable=False)
    qty_min: Mapped[Decimal | None] = mapped_column(Numeric(20, 6), nullable=True)
    qty_max: Mapped[Decimal | None] = mapped_column(Numeric(20, 6), nullable=True)
    chance_pct: Mapped[Decimal | None] = mapped_column(Numeric(8, 4), nullable=True)
    label: Mapped[str | None] = mapped_column(Text, nullable=True)
    meta: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    synced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
