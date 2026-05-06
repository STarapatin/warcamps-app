"""app_secrets: plaintext value вместо Fernet (ciphertext)

Revision ID: 0006
Revises: 0005
Create Date: 2026-03-28

"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: Union[str, Sequence[str], None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(sa.text("DELETE FROM app_secrets"))
    op.drop_column("app_secrets", "ciphertext")
    op.add_column("app_secrets", sa.Column("value", sa.Text(), nullable=False))


def downgrade() -> None:
    op.execute(sa.text("DELETE FROM app_secrets"))
    op.drop_column("app_secrets", "value")
    op.add_column("app_secrets", sa.Column("ciphertext", sa.LargeBinary(), nullable=False))
