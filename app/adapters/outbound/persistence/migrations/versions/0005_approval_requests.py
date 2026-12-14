"""승인 요청 테이블 (KAN-36 spec 3.2, POL-42·43).

Revision ID: 0005_approval_requests
Revises: 0004_todo_repeat_rule
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0005_approval_requests"
down_revision = "0004_todo_repeat_rule"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "approval_requests",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(64), nullable=False),
        sa.Column("conversation_id", sa.String(36), nullable=False),
        sa.Column("activity_id", sa.String(36), nullable=False),
        sa.Column("tool_name", sa.String(64), nullable=False),
        sa.Column("tool_input", sa.Text(), nullable=False),
        sa.Column("target_todo_id", sa.String(36), nullable=True),
        sa.Column("target_title", sa.String(200), nullable=True),
        sa.Column("status", sa.String(8), nullable=False),
        sa.Column("scope", sa.String(16), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("decided_at", sa.DateTime(), nullable=True),
        sa.Column("result_code", sa.String(32), nullable=True),
    )
    op.create_index(
        "ix_approvals_user_status_created",
        "approval_requests",
        ["user_id", "status", "created_at"],
    )
    op.create_index(
        "ix_approvals_user_conv_tool",
        "approval_requests",
        ["user_id", "conversation_id", "tool_name"],
    )
    op.create_index("ux_approvals_activity", "approval_requests", ["activity_id"], unique=True)


def downgrade() -> None:
    op.drop_index("ux_approvals_activity", table_name="approval_requests")
    op.drop_index("ix_approvals_user_conv_tool", table_name="approval_requests")
    op.drop_index("ix_approvals_user_status_created", table_name="approval_requests")
    op.drop_table("approval_requests")
