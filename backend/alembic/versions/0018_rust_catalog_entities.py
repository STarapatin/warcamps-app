"""rust_catalog_entities — сущности вики (/entity/…) для каталога и API

Revision ID: 0018
Revises: 0017
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0018"
down_revision: Union[str, Sequence[str], None] = "0017"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "rust_catalog_entities",
        sa.Column("wiki_slug", sa.String(220), primary_key=True),
        sa.Column("name_en", sa.Text(), nullable=False),
        sa.Column("name_ru", sa.Text(), nullable=True),
        sa.Column("icon_url", sa.Text(), nullable=False),
        sa.Column("scraped_detail_json", JSONB(), nullable=True),
        sa.Column(
            "synced_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
    )
    op.create_index(
        "rust_catalog_entities_name_en_idx",
        "rust_catalog_entities",
        ["name_en"],
    )


def downgrade() -> None:
    op.drop_index("rust_catalog_entities_name_en_idx", table_name="rust_catalog_entities")
    op.drop_table("rust_catalog_entities")
