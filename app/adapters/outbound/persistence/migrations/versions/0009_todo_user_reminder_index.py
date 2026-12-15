"""사용자별 알림 목록 인덱스 (KAN-55 spec 5.5·8.1, `AC26-6`).

`GET /v1/reminders`가 사용자 할 일 전체 대신 알림 상태가 있는 행만 읽는다. 데이터 옮기기 없음.
지금은 사용자가 없어 일반 CREATE INDEX로 충분하다(spec 14장).

Revision ID: 0009_todo_user_reminder_index
Revises: 0008_calls
"""

from __future__ import annotations

from alembic import op

revision = "0009_todo_user_reminder_index"
down_revision = "0008_calls"
branch_labels = None
depends_on = None

INDEX = "ix_todos_user_reminder"


def upgrade() -> None:
    op.create_index(INDEX, "todos", ["user_id", "reminder_state"])


def downgrade() -> None:
    op.drop_index(INDEX, table_name="todos")
