"""subscriptions/payments/top3 extensions

Revision ID: 0010
Revises: 0009
Create Date: 2026-03-30
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0010"
down_revision: Union[str, Sequence[str], None] = "0009"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("kits", sa.Column("revoke_command", sa.Text(), nullable=True))

    op.add_column(
        "subscriptions",
        sa.Column("source", sa.String(length=32), nullable=False, server_default="purchase"),
    )
    op.add_column("subscriptions", sa.Column("expired_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("subscriptions", sa.Column("note", sa.Text(), nullable=True))
    op.add_column("subscriptions", sa.Column("managed_by", sa.Text(), nullable=True))
    op.alter_column("subscriptions", "source", server_default=None)

    op.create_table(
        "processed_yookassa_events",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "top3_bonus_runs",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("period_key", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="draft"),
        sa.Column("reward_kit_id", sa.Text(), nullable=False),
        sa.Column("reward_server_id", sa.Text(), nullable=False),
        sa.Column("reward_term_days", sa.Integer(), nullable=False, server_default="30"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("top3_bonus_runs_period_idx", "top3_bonus_runs", ["period_key"], unique=True)
    op.create_index("top3_bonus_runs_status_idx", "top3_bonus_runs", ["status"], unique=False)

    op.create_table(
        "top3_bonus_winners",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("steam_id", sa.String(length=32), nullable=False),
        sa.Column("nickname_snapshot", sa.Text(), nullable=True),
        sa.Column("metrics_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("subscription_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["run_id"], ["top3_bonus_runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["subscription_id"], ["subscriptions.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "top3_bonus_winners_run_rank_idx",
        "top3_bonus_winners",
        ["run_id", "rank"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("top3_bonus_winners_run_rank_idx", table_name="top3_bonus_winners")
    op.drop_table("top3_bonus_winners")
    op.drop_index("top3_bonus_runs_status_idx", table_name="top3_bonus_runs")
    op.drop_index("top3_bonus_runs_period_idx", table_name="top3_bonus_runs")
    op.drop_table("top3_bonus_runs")
    op.drop_table("processed_yookassa_events")
    op.drop_column("subscriptions", "managed_by")
    op.drop_column("subscriptions", "note")
    op.drop_column("subscriptions", "expired_at")
    op.drop_column("subscriptions", "source")
    op.drop_column("kits", "revoke_command")
