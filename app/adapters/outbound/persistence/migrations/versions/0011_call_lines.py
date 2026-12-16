"""통화 받아쓰기 줄 테이블 (KAN-56 spec 10.1·10.2, PR 10a).

처음 배정은 0012였다. 7a(0010_push_subscriptions)가 먼저 merge되어 리드가 merge 때 0011로 바꾸고
0010 뒤에 이었다. 8a는 0012, 10b는 0013을 쓴다.

Revision ID: 0011_call_lines
Revises: 0010_push_subscriptions
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0011_call_lines"
down_revision = "0010_push_subscriptions"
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
