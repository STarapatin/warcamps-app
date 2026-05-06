"""support_tickets.user_id — привязка к аккаунту Steam

Revision ID: 0013
Revises: 0012
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision: str = "0013"
down_revision: Union[str, Sequence[str], None] = "0012"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "support_tickets",
        sa.Column("user_id", UUID(as_uuid=True), nullable=True),
    )
    op.create_index("support_tickets_user_id_idx", "support_tickets", ["user_id"], unique=False)
    op.create_foreign_key(
        "support_tickets_user_id_fkey",
        "support_tickets",
        "users",
        ["user_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("support_tickets_user_id_fkey", "support_tickets", type_="foreignkey")
    op.drop_index("support_tickets_user_id_idx", table_name="support_tickets")
    op.drop_column("support_tickets", "user_id")
