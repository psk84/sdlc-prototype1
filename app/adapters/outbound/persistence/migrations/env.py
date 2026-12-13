"""Alembic 환경. 연결은 `migrate.run_migrations`가 `config.attributes["connection"]`로 넘긴다."""

from __future__ import annotations

from alembic import context

from app.adapters.outbound.persistence.orm import Base

connection = context.config.attributes["connection"]
context.configure(connection=connection, target_metadata=Base.metadata, render_as_batch=True)

with context.begin_transaction():
    context.run_migrations()
