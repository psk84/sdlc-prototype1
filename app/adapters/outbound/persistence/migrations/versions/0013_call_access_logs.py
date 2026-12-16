"""통화 기록 열람 기록 테이블 (KAN-56 spec 5.4·10.1·10.2, POL-62, PR 10b).

리드 배정 번호 0013. 8a(0012_morning_brief_settings)가 먼저 merge되어
리드가 merge 때 down_revision을 0012로 고쳤다.
통화 FK는 없다(통화 행이 지워져도 열람 기록은 남는다).

Revision ID: 0013_call_access_logs
Revises: 0012_morning_brief_settings
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0013_call_access_logs"
down_revision = "0012_morning_brief_settings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "call_access_logs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(64), nullable=False),
        sa.Column("call_id", sa.String(36), nullable=False),
        sa.Column("viewed_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_call_access_logs_call_viewed", "call_access_logs", ["call_id", "viewed_at"])


def downgrade() -> None:
    op.drop_index("ix_call_access_logs_call_viewed", table_name="call_access_logs")
    op.drop_table("call_access_logs")
