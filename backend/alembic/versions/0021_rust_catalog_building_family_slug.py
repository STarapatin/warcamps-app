"""family_slug для фильтра каталога строений.

Revision ID: 0021
Revises: 0020
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0021"
down_revision: Union[str, Sequence[str], None] = "0020"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "rust_catalog_buildings",
        sa.Column("family_slug", sa.String(length=160), nullable=False, server_default="unknown"),
    )
    op.create_index(
        "rust_catalog_buildings_family_slug_idx",
        "rust_catalog_buildings",
        ["family_slug"],
    )


def downgrade() -> None:
    op.drop_index("rust_catalog_buildings_family_slug_idx", table_name="rust_catalog_buildings")
    op.drop_column("rust_catalog_buildings", "family_slug")
