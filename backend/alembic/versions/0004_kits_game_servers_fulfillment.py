"""kits, game_servers, orders.fulfillment_status

Revision ID: 0004
Revises: 0003
Create Date: 2026-03-29

"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0004"
down_revision: Union[str, Sequence[str], None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "kits",
        sa.Column("slug", sa.Text(), nullable=False),
        sa.Column("titles", JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("price_usd", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("old_price_usd", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("tone", sa.String(length=16), nullable=False),
        sa.Column("is_visible", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.PrimaryKeyConstraint("slug"),
    )
    op.create_index("kits_visible_sort_idx", "kits", ["is_visible", "sort_order"], unique=False)

    op.create_table(
        "game_servers",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("game_servers_active_sort_idx", "game_servers", ["is_active", "sort_order"], unique=False)

    op.add_column(
        "orders",
        sa.Column(
            "fulfillment_status",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'none'"),
        ),
    )

    op.execute(
        sa.text("""
            INSERT INTO kits (slug, titles, price_usd, old_price_usd, tone, is_visible, sort_order) VALUES
            ('kit-top', '{"ru": "TOP", "en": "TOP"}'::jsonb, 35.00, 45.00, 'gold', true, 0),
            ('kit-mvp', '{"ru": "MVP", "en": "MVP"}'::jsonb, 25.00, 35.00, 'accent', true, 1),
            ('kit-vip+', '{"ru": "VIP+", "en": "VIP+"}'::jsonb, 18.00, 24.00, 'cyan', true, 2),
            ('kit-vip', '{"ru": "VIP", "en": "VIP"}'::jsonb, 12.00, 16.00, 'muted', true, 3)
        """),
    )
    op.execute(
        sa.text("""
            INSERT INTO game_servers (id, label, is_active, sort_order) VALUES
            ('eu-main', 'EU Main 3×', true, 0),
            ('eu-aimtrain', 'EU Aimtrain', true, 1),
            ('eu-vanilla', 'EU Vanilla 2×', true, 2)
        """),
    )


def downgrade() -> None:
    op.drop_column("orders", "fulfillment_status")
    op.drop_index("game_servers_active_sort_idx", table_name="game_servers")
    op.drop_table("game_servers")
    op.drop_index("kits_visible_sort_idx", table_name="kits")
    op.drop_table("kits")
