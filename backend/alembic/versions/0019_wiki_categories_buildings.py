"""Wiki-категории (item+environment), постройки, category у entities

Revision ID: 0019
Revises: 0018
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import text
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0019"
down_revision: Union[str, Sequence[str], None] = "0018"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_WIKI_CATEGORIES: list[tuple[str, str, str, str, int]] = [
    ("weapons", "Weapons", "Оружие", "item", 10),
    ("construction", "Construction", "Постройки", "item", 20),
    ("items", "Items", "Предметы", "item", 30),
    ("resources", "Resources", "Ресурсы", "item", 40),
    ("attire", "Attire", "Одежда", "item", 50),
    ("tools", "Tools", "Инструменты", "item", 60),
    ("medical", "Medical", "Медикаменты", "item", 70),
    ("food", "Food", "Еда", "item", 80),
    ("ammo", "Ammo", "Боеприпасы", "item", 90),
    ("traps", "Traps", "Ловушки", "item", 100),
    ("misc", "Misc", "Разное", "item", 110),
    ("components", "Components", "Компоненты", "item", 120),
    ("electrical", "Electrical", "Электричество", "item", 130),
    ("fun", "Fun", "Развлечение", "item", 140),
    ("animals", "Animals", "Животные", "environment", 200),
    ("loot_containers", "Loot Containers", "Контейнеры с добычей", "environment", 210),
    ("collectible", "Collectible", "Собираемое", "environment", 220),
    ("trees", "Trees", "Деревья", "environment", 230),
    ("ores", "Ores", "Руды", "environment", 240),
    ("other", "Other", "Разное", "environment", 250),
]


def upgrade() -> None:
    op.add_column(
        "rust_catalog_categories",
        sa.Column("wiki_group", sa.String(16), nullable=False, server_default="item"),
    )

    op.execute(sa.text("DELETE FROM rust_catalog_items"))
    op.execute(sa.text("DELETE FROM rust_catalog_entities"))
    op.execute(sa.text("DELETE FROM rust_catalog_categories"))

    conn = op.get_bind()
    for slug, le, lr, wg, so in _WIKI_CATEGORIES:
        conn.execute(
            text(
                "INSERT INTO rust_catalog_categories (slug, label_en, label_ru, sort_order, wiki_group) "
                "VALUES (:slug, :le, :lr, :so, :wg)",
            ),
            {"slug": slug, "le": le, "lr": lr, "so": so, "wg": wg},
        )

    op.execute(sa.text("ALTER TABLE rust_catalog_categories ALTER COLUMN wiki_group DROP DEFAULT"))

    op.add_column(
        "rust_catalog_entities",
        sa.Column("category_slug", sa.String(48), nullable=False, server_default="other"),
    )
    op.create_foreign_key(
        "rust_catalog_entities_category_slug_fkey",
        "rust_catalog_entities",
        "rust_catalog_categories",
        ["category_slug"],
        ["slug"],
        ondelete="RESTRICT",
    )
    op.create_index("rust_catalog_entities_category_slug_idx", "rust_catalog_entities", ["category_slug"])
    op.execute(sa.text("ALTER TABLE rust_catalog_entities ALTER COLUMN category_slug DROP DEFAULT"))

    op.create_table(
        "rust_catalog_buildings",
        sa.Column("wiki_slug", sa.String(220), primary_key=True),
        sa.Column("name_en", sa.Text(), nullable=False),
        sa.Column("name_ru", sa.Text(), nullable=True),
        sa.Column("icon_url", sa.Text(), nullable=False),
        sa.Column("description_en", sa.Text(), nullable=True),
        sa.Column("description_ru", sa.Text(), nullable=True),
        sa.Column("hp", sa.Integer(), nullable=True),
        sa.Column("tier_group_key", sa.String(480), nullable=True),
        sa.Column("scraped_detail_json", JSONB(), nullable=True),
        sa.Column(
            "synced_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
    )
    op.create_index("rust_catalog_buildings_name_en_idx", "rust_catalog_buildings", ["name_en"])

    op.create_table(
        "rust_catalog_building_tiers",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("tier_group_key", sa.String(480), nullable=False),
        sa.Column("wiki_slug", sa.String(220), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("hp", sa.Integer(), nullable=True),
        sa.Column("label_en", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["wiki_slug"],
            ["rust_catalog_buildings.wiki_slug"],
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "rust_catalog_building_tiers_group_idx",
        "rust_catalog_building_tiers",
        ["tier_group_key"],
    )


def downgrade() -> None:
    op.drop_index("rust_catalog_building_tiers_group_idx", table_name="rust_catalog_building_tiers")
    op.drop_table("rust_catalog_building_tiers")
    op.drop_index("rust_catalog_buildings_name_en_idx", table_name="rust_catalog_buildings")
    op.drop_table("rust_catalog_buildings")

    op.drop_index("rust_catalog_entities_category_slug_idx", table_name="rust_catalog_entities")
    op.drop_constraint("rust_catalog_entities_category_slug_fkey", "rust_catalog_entities", type_="foreignkey")
    op.drop_column("rust_catalog_entities", "category_slug")

    op.drop_column("rust_catalog_categories", "wiki_group")
