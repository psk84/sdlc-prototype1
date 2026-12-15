"""통화 테이블 (KAN-56 spec 10.1, POL-55·62, DS-5).

번호는 PR을 올릴 때 main의 다음 빈 번호다(spec 10.2, I-37). 상대 번호는 이 테이블에만 둔다.
`ux_calls_user_active`는 진행 중 통화를 사용자마다 하나로 막는 유일 부분 색인이다(POL-55).

Revision ID: 0008_calls
Revises: 0007_todo_reminder
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0008_calls"
down_revision = "0007_todo_reminder"
branch_labels = None
depends_on = None

ACTIVE = sa.text("status IN ('DIALING', 'IN_PROGRESS', 'TAKEN_OVER')")


def upgrade() -> None:
    op.create_table(
        "calls",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(64), nullable=False),
        sa.Column("conversation_id", sa.String(36), nullable=False),
        sa.Column("approval_id", sa.String(36), nullable=False),
        sa.Column("mode", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("purpose", sa.String(16), nullable=False),
        sa.Column("callee_number", sa.String(20), nullable=False),
        sa.Column("callee_name", sa.String(50), nullable=False),
        sa.Column("task", sa.String(200), nullable=False),
        sa.Column("share", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("caller_name", sa.String(20), nullable=True),
        sa.Column("expected_minutes", sa.Integer(), nullable=False),
        sa.Column("provider_ref", sa.String(100), nullable=True),
        sa.Column("event_seq", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("placed_at", sa.DateTime(), nullable=True),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("taken_over_at", sa.DateTime(), nullable=True),
        sa.Column("ended_at", sa.DateTime(), nullable=True),
        sa.Column("content_deleted_at", sa.DateTime(), nullable=True),
        sa.Column("end_reason", sa.String(24), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("summary_message_id", sa.String(36), nullable=True),
    )
    op.create_index("ux_calls_approval", "calls", ["approval_id"], unique=True)
    op.create_index("ix_calls_user_placed", "calls", ["user_id", "placed_at"])
    op.create_index("ix_calls_status_ended", "calls", ["status", "ended_at"])
    op.create_index(
        "ux_calls_user_active",
        "calls",
        ["user_id"],
        unique=True,
        sqlite_where=ACTIVE,
        postgresql_where=ACTIVE,
    )


def downgrade() -> None:
    op.drop_index("ux_calls_user_active", table_name="calls")
    op.drop_index("ix_calls_status_ended", table_name="calls")
    op.drop_index("ix_calls_user_placed", table_name="calls")
    op.drop_index("ux_calls_approval", table_name="calls")
    op.drop_table("calls")
