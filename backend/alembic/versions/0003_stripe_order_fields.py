"""stripe checkout session id + processed webhook events

Revision ID: 0003
Revises: 0002
Create Date: 2026-03-28

"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: Union[str, Sequence[str], None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "orders",
        sa.Column("stripe_checkout_session_id", sa.Text(), nullable=True),
    )
    op.create_index(
        "orders_stripe_checkout_session_id_key",
        "orders",
        ["stripe_checkout_session_id"],
        unique=True,
    )

    op.create_table(
        "processed_stripe_events",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("processed_stripe_events")
    op.drop_index("orders_stripe_checkout_session_id_key", table_name="orders")
    op.drop_column("orders", "stripe_checkout_session_id")
