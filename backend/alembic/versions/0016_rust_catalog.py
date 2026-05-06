"""rust_catalog_categories + rust_catalog_items (EN/RU, категория)

Revision ID: 0016
Revises: 0015
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0016"
down_revision: Union[str, Sequence[str], None] = "0015"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "rust_catalog_categories",
        sa.Column("slug", sa.String(48), primary_key=True),
        sa.Column("label_en", sa.Text(), nullable=False),
        sa.Column("label_ru", sa.Text(), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_table(
        "rust_catalog_items",
        sa.Column("short_name", sa.String(220), primary_key=True),
        sa.Column("category_slug", sa.String(48), nullable=False),
        sa.Column("name_en", sa.Text(), nullable=False),
        sa.Column("name_ru", sa.Text(), nullable=True),
        sa.Column("icon_url", sa.Text(), nullable=False),
        sa.Column(
            "synced_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.ForeignKeyConstraint(
            ["category_slug"],
            ["rust_catalog_categories.slug"],
            ondelete="RESTRICT",
        ),
    )
    op.create_index(
        "rust_catalog_items_category_slug_idx",
        "rust_catalog_items",
        ["category_slug"],
    )


def downgrade() -> None:
    op.drop_index("rust_catalog_items_category_slug_idx", table_name="rust_catalog_items")
    op.drop_table("rust_catalog_items")
    op.drop_table("rust_catalog_categories")
