"""할 일 알림 칼럼 4개와 확인 작업 인덱스 (KAN-47 spec 9.1, POL-50·52, DS-5).

기존 행은 모두 NULL(알림 없음). 데이터 옮기기 없음.

Revision ID: 0007_todo_reminder
Revises: 0006_message_usage
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0007_todo_reminder"
down_revision = "0006_message_usage"
branch_labels = None
depends_on = None

INDEX = "ix_todos_reminder_due"


def upgrade() -> None:
    op.add_column("todos", sa.Column("remind_at", sa.DateTime(), nullable=True))
    op.add_column("todos", sa.Column("reminder_state", sa.String(10), nullable=True))
    op.add_column("todos", sa.Column("reminder_conversation_id", sa.String(36), nullable=True))
    op.add_column("todos", sa.Column("reminder_fired_at", sa.DateTime(), nullable=True))
    op.create_index(INDEX, "todos", ["reminder_state", "remind_at"])


def downgrade() -> None:
    op.drop_index(INDEX, table_name="todos")
    with op.batch_alter_table("todos") as batch:
        for name in (
            "reminder_fired_at",
            "reminder_conversation_id",
            "reminder_state",
            "remind_at",
        ):
            batch.drop_column(name)
