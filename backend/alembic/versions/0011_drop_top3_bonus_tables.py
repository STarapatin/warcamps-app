"""remove top3 bonus tables

Revision ID: 0011
Revises: 0010
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0011"
down_revision: Union[str, Sequence[str], None] = "0010"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("DELETE FROM app_secrets WHERE key = 'top3_bonus_auto_enabled'")
    op.drop_index("top3_bonus_winners_run_rank_idx", table_name="top3_bonus_winners")
    op.drop_table("top3_bonus_winners")
    op.drop_index("top3_bonus_runs_status_idx", table_name="top3_bonus_runs")
    op.drop_index("top3_bonus_runs_period_idx", table_name="top3_bonus_runs")
    op.drop_table("top3_bonus_runs")


def downgrade() -> None:
    # Намеренно без отката: таблицы и фича TOP-3 бонусов удалены из кода.
    pass
