"""users.is_banned, ticket_web_push_subscriptions для уведомлений по тикетам

Revision ID: 0014
Revises: 0013
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision: str = "0014"
down_revision: Union[str, Sequence[str], None] = "0013"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "is_banned",
            sa.Boolean(),
            nullable=False,
            server_default="false",
        ),
    )
    op.create_table(
        "ticket_web_push_subscriptions",
        sa.Column(
            "id",
            UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("user_id", UUID(as_uuid=True), nullable=False),
        sa.Column("endpoint", sa.Text(), nullable=False),
        sa.Column("p256dh", sa.Text(), nullable=False),
        sa.Column("auth", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            ondelete="CASCADE",
            name="ticket_web_push_subscriptions_user_id_fkey",
        ),
    )
    op.create_index(
        "ticket_web_push_subscriptions_user_id_idx",
        "ticket_web_push_subscriptions",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        "ticket_web_push_subscriptions_endpoint_key",
        "ticket_web_push_subscriptions",
        ["endpoint"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("ticket_web_push_subscriptions_endpoint_key", table_name="ticket_web_push_subscriptions")
    op.drop_index("ticket_web_push_subscriptions_user_id_idx", table_name="ticket_web_push_subscriptions")
    op.drop_table("ticket_web_push_subscriptions")
    op.drop_column("users", "is_banned")
