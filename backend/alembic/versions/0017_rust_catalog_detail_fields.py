"""rust_catalog_items: описания EN/RU и сырой JSON со скрейпа страниц предмета

Revision ID: 0017
Revises: 0016
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0017"
down_revision: Union[str, Sequence[str], None] = "0016"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "rust_catalog_items",
        sa.Column("description_en", sa.Text(), nullable=True),
    )
    op.add_column(
        "rust_catalog_items",
        sa.Column("description_ru", sa.Text(), nullable=True),
    )
    op.add_column(
        "rust_catalog_items",
        sa.Column(
            "scraped_detail_json",
            JSONB(),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("rust_catalog_items", "scraped_detail_json")
    op.drop_column("rust_catalog_items", "description_ru")
    op.drop_column("rust_catalog_items", "description_en")
