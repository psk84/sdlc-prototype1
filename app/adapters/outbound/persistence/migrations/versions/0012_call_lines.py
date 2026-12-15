"""통화 받아쓰기 줄 테이블 (KAN-56 spec 10.1·10.2, PR 10a).

번호는 미리 정한 0012다(리드 배정). PR을 올릴 때 main의 head가 0009라 down_revision을 0009로 둔다.
0010·0011이 먼저 merge되면 리드가 merge 때 사슬을 고친다.

Revision ID: 0012_call_lines
Revises: 0009_todo_user_reminder_index
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0012_call_lines"
down_revision = "0009_todo_user_reminder_index"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "call_lines",
        sa.Column(
            "call_id",
            sa.String(36),
            sa.ForeignKey("calls.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("seq", sa.Integer, primary_key=True),
        sa.Column("speaker", sa.String(8), nullable=False),
        sa.Column("text", sa.String(500), nullable=False),
        sa.Column("at", sa.DateTime(), nullable=False),
        sa.Column("needs_user_check", sa.String(200), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("call_lines")
