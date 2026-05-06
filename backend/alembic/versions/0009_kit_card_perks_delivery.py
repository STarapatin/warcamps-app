"""kits: card image, descriptions, perks, delivery_command

Revision ID: 0009
Revises: 0008
Create Date: 2026-03-29

"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0009"
down_revision: Union[str, Sequence[str], None] = "0008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("kits", sa.Column("card_image_url", sa.Text(), nullable=True))
    op.add_column("kits", sa.Column("description_ru", sa.Text(), nullable=True))
    op.add_column("kits", sa.Column("description_en", sa.Text(), nullable=True))
    op.add_column(
        "kits",
        sa.Column(
            "perks",
            JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column("kits", sa.Column("delivery_command", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("kits", "delivery_command")
    op.drop_column("kits", "perks")
    op.drop_column("kits", "description_en")
    op.drop_column("kits", "description_ru")
    op.drop_column("kits", "card_image_url")
