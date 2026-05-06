"""admin_rust_wiki_jobs — задачи парсинга RU Wiki из админки

Revision ID: 0015
Revises: 0014
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision: str = "0015"
down_revision: Union[str, Sequence[str], None] = "0014"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "admin_rust_wiki_jobs",
        sa.Column(
            "id",
            UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("step", sa.String(24), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("log_text", sa.Text(), nullable=False, server_default=sa.text("''")),
        sa.Column("error_hint", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "admin_rust_wiki_jobs_created_idx",
        "admin_rust_wiki_jobs",
        ["created_at"],
    )


def downgrade() -> None:
    op.drop_index("admin_rust_wiki_jobs_created_idx", table_name="admin_rust_wiki_jobs")
    op.drop_table("admin_rust_wiki_jobs")
