"""content_posts.tags, kits.tags, game_servers connect + rcon

Revision ID: 0008
Revises: 0007
Create Date: 2026-03-29

"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0008"
down_revision: Union[str, Sequence[str], None] = "0007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "content_posts",
        sa.Column(
            "tags",
            JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(
        "kits",
        sa.Column(
            "tags",
            JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column("game_servers", sa.Column("connect_host", sa.Text(), nullable=True))
    op.add_column("game_servers", sa.Column("connect_port", sa.Integer(), nullable=True))
    op.add_column("game_servers", sa.Column("rcon_host", sa.Text(), nullable=True))
    op.add_column("game_servers", sa.Column("rcon_port", sa.Integer(), nullable=True))
    op.add_column("game_servers", sa.Column("rcon_password", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("game_servers", "rcon_password")
    op.drop_column("game_servers", "rcon_port")
    op.drop_column("game_servers", "rcon_host")
    op.drop_column("game_servers", "connect_port")
    op.drop_column("game_servers", "connect_host")
    op.drop_column("kits", "tags")
    op.drop_column("content_posts", "tags")
