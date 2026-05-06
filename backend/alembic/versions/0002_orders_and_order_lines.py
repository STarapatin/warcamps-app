"""orders and order_lines

Revision ID: 0002
Revises: 0001
Create Date: 2026-03-28

"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: Union[str, Sequence[str], None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "orders",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("total_usd", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("orders_user_id_idx", "orders", ["user_id"], unique=False)
    op.create_index("orders_created_at_idx", "orders", ["created_at"], unique=False)
    op.create_index("orders_status_idx", "orders", ["status"], unique=False)

    op.create_table(
        "order_lines",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("cart_line_id", sa.Text(), nullable=False),
        sa.Column("kit_id", sa.Text(), nullable=False),
        sa.Column("server_id", sa.Text(), nullable=False),
        sa.Column("server_label", sa.Text(), nullable=False),
        sa.Column("kit_name", sa.Text(), nullable=False),
        sa.Column("unit_price_usd", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "order_lines_order_id_idx",
        "order_lines",
        ["order_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("order_lines_order_id_idx", table_name="order_lines")
    op.drop_table("order_lines")
    op.drop_index("orders_status_idx", table_name="orders")
    op.drop_index("orders_created_at_idx", table_name="orders")
    op.drop_index("orders_user_id_idx", table_name="orders")
    op.drop_table("orders")
