"""사용자별 전송 표시 테이블 (KAN-23 spec 4.2, POL-39).

Revision ID: 0002_send_leases
Revises: 0001_initial
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002_send_leases"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "send_leases",
        sa.Column("user_id", sa.String(64), primary_key=True),
        sa.Column("lease_id", sa.String(36), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("send_leases")
