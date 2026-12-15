"""푸시 등록 테이블 (KAN-54 spec 9.1·9.2, POL-66, DS-5).

번호는 브랜치를 자를 때 main의 다음 빈 번호다(spec 9.2, SQ-1, I-37). 새 테이블만 만들고 기존 행은
바꾸지 않는다. `ux_push_endpoint`는 브라우저 주소를 모든 사용자에서 하나로 막는 유일 인덱스다(W-2).

Revision ID: 0010_push_subscriptions
Revises: 0009_todo_user_reminder_index
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0010_push_subscriptions"
down_revision = "0009_todo_user_reminder_index"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "push_subscriptions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(64), nullable=False),
        sa.Column("endpoint", sa.String(2048), nullable=False),
        sa.Column("p256dh", sa.String(100), nullable=False),
        sa.Column("auth", sa.String(40), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ux_push_endpoint", "push_subscriptions", ["endpoint"], unique=True)
    op.create_index("ix_push_user_created", "push_subscriptions", ["user_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_push_user_created", table_name="push_subscriptions")
    op.drop_index("ux_push_endpoint", table_name="push_subscriptions")
    op.drop_table("push_subscriptions")
