"""아침 브리핑 설정 테이블 (KAN-54 spec 9.1·9.2, POL-67, DS-5, PR 8a).

번호는 리드가 정했다: 0010(7a) → 0011(KAN-56 10a) 뒤 0012. KAN-56 10b가 0013을 쓴다.
새 테이블만 만들고 기존 행은 바꾸지 않는다. `ix_morning_brief_due`는 확인 작업의 후보 질의용이다.

Revision ID: 0012_morning_brief_settings
Revises: 0011_call_lines
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0012_morning_brief_settings"
down_revision = "0011_call_lines"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "morning_brief_settings",
        sa.Column("user_id", sa.String(64), primary_key=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("minute", sa.Integer(), nullable=False, server_default="480"),
        sa.Column("last_date", sa.Date(), nullable=True),
        sa.Column("last_result", sa.String(10), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_morning_brief_due", "morning_brief_settings", ["enabled", "minute"])


def downgrade() -> None:
    op.drop_index("ix_morning_brief_due", table_name="morning_brief_settings")
    op.drop_table("morning_brief_settings")
