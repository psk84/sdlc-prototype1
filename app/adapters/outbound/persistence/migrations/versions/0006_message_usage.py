"""답변별 사용량 칼럼 (KAN-46 spec 3.2, POL-48, DS-5).

비서 답변만 값이 있다. 기존 행·사용자 메시지·알림은 NULL. 데이터 옮기기 없음, 인덱스 없음.

Revision ID: 0006_message_usage
Revises: 0005_approval_requests
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0006_message_usage"
down_revision = "0005_approval_requests"
branch_labels = None
depends_on = None

COLUMNS = (
    "usage_input_tokens",
    "usage_output_tokens",
    "usage_cache_read_tokens",
    "usage_cache_write_tokens",
)


def upgrade() -> None:
    for name in COLUMNS:
        op.add_column("messages", sa.Column(name, sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("messages") as batch:
        for name in COLUMNS:
            batch.drop_column(name)
