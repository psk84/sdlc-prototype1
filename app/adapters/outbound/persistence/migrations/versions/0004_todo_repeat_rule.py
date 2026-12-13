"""할 일 반복 규칙 칼럼 (KAN-28 spec 7장, POL-33, DH-6).

기존 행은 NULL(보통 할 일)로 남는다. 데이터 옮기기 없음.

Revision ID: 0004_todo_repeat_rule
Revises: 0003_activity_records
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0004_todo_repeat_rule"
down_revision = "0003_activity_records"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("todos", sa.Column("repeat_rule", sa.String(40), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("todos") as batch:
        batch.drop_column("repeat_rule")
