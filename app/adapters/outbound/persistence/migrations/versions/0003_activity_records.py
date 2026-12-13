"""도구 활동 기록 테이블 (KAN-23 spec 5.3, POL-38, DH-5).

Revision ID: 0003_activity_records
Revises: 0002_send_leases
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0003_activity_records"
down_revision = "0002_send_leases"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "activity_records",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(64), nullable=False),
        sa.Column("conversation_id", sa.String(36), nullable=False),
        sa.Column("request_id", sa.String(36), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("tool_name", sa.String(64), nullable=False),
        sa.Column("risk", sa.String(16), nullable=True),
        sa.Column("decision", sa.String(8), nullable=False),
        sa.Column("target_todo_id", sa.String(36), nullable=True),
        sa.Column("target_title", sa.String(200), nullable=True),
        sa.Column("result_code", sa.String(32), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("attempted_at", sa.DateTime(), nullable=False),
        sa.Column("finalized_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_activity_user_attempted", "activity_records", ["user_id", "attempted_at"])


def downgrade() -> None:
    op.drop_index("ix_activity_user_attempted", table_name="activity_records")
    op.drop_table("activity_records")
