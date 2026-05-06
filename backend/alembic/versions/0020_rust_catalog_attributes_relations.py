"""Атрибуты предметов/сущностей/построек и нормализованные связи.

Revision ID: 0020
Revises: 0019
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0020"
down_revision: Union[str, Sequence[str], None] = "0019"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "rust_catalog_item_attributes",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("owner_kind", sa.String(16), nullable=False),
        sa.Column("owner_key", sa.String(220), nullable=False),
        sa.Column("source", sa.String(24), nullable=False),
        sa.Column("key_en", sa.Text(), nullable=False),
        sa.Column("key_norm", sa.String(80), nullable=False),
        sa.Column("value_text", sa.Text(), nullable=False),
        sa.Column("value_num", sa.Numeric(20, 6), nullable=True),
        sa.Column("unit", sa.String(24), nullable=True),
        sa.Column("locale", sa.String(8), nullable=False),
        sa.Column(
            "synced_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.CheckConstraint(
            "owner_kind IN ('item','entity','building')",
            name="rust_catalog_item_attributes_owner_kind_chk",
        ),
        sa.CheckConstraint(
            "source IN ('properties','sidebar','deployable')",
            name="rust_catalog_item_attributes_source_chk",
        ),
        sa.CheckConstraint(
            "locale IN ('en','ru')",
            name="rust_catalog_item_attributes_locale_chk",
        ),
    )
    op.create_index(
        "rust_catalog_item_attributes_owner_idx",
        "rust_catalog_item_attributes",
        ["owner_kind", "owner_key"],
    )
    op.create_index(
        "rust_catalog_item_attributes_key_idx",
        "rust_catalog_item_attributes",
        ["owner_kind", "key_norm"],
    )
    op.create_index(
        "rust_catalog_item_attributes_uniq",
        "rust_catalog_item_attributes",
        ["owner_kind", "owner_key", "key_norm", "locale"],
        unique=True,
    )

    op.create_table(
        "rust_catalog_relations",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("src_kind", sa.String(16), nullable=False),
        sa.Column("src_key", sa.String(220), nullable=False),
        sa.Column("dst_kind", sa.String(16), nullable=False),
        sa.Column("dst_key", sa.String(220), nullable=False),
        sa.Column("tab", sa.String(48), nullable=False),
        sa.Column("locale", sa.String(8), nullable=False),
        sa.Column("qty_min", sa.Numeric(20, 6), nullable=True),
        sa.Column("qty_max", sa.Numeric(20, 6), nullable=True),
        sa.Column("chance_pct", sa.Numeric(8, 4), nullable=True),
        sa.Column("label", sa.Text(), nullable=True),
        sa.Column("meta", JSONB(), nullable=True),
        sa.Column(
            "synced_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.CheckConstraint(
            "src_kind IN ('item','entity','building')",
            name="rust_catalog_relations_src_kind_chk",
        ),
        sa.CheckConstraint(
            "dst_kind IN ('item','entity','building')",
            name="rust_catalog_relations_dst_kind_chk",
        ),
        sa.CheckConstraint(
            "locale IN ('en','ru')",
            name="rust_catalog_relations_locale_chk",
        ),
    )
    op.create_index(
        "rust_catalog_relations_src_idx",
        "rust_catalog_relations",
        ["src_kind", "src_key"],
    )
    op.create_index(
        "rust_catalog_relations_dst_idx",
        "rust_catalog_relations",
        ["dst_kind", "dst_key"],
    )
    op.create_index("rust_catalog_relations_tab_idx", "rust_catalog_relations", ["tab"])


def downgrade() -> None:
    op.drop_index("rust_catalog_relations_tab_idx", table_name="rust_catalog_relations")
    op.drop_index("rust_catalog_relations_dst_idx", table_name="rust_catalog_relations")
    op.drop_index("rust_catalog_relations_src_idx", table_name="rust_catalog_relations")
    op.drop_table("rust_catalog_relations")

    op.drop_index("rust_catalog_item_attributes_uniq", table_name="rust_catalog_item_attributes")
    op.drop_index("rust_catalog_item_attributes_key_idx", table_name="rust_catalog_item_attributes")
    op.drop_index("rust_catalog_item_attributes_owner_idx", table_name="rust_catalog_item_attributes")
    op.drop_table("rust_catalog_item_attributes")
