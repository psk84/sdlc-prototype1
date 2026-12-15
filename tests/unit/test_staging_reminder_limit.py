"""적용 단계 알림 한도 다시 세기 (KAN-55 spec 5.3.2·5.3.3, `AC26-4`). SQLite."""

from __future__ import annotations

from datetime import UTC, datetime

from app.application.harness.staging import StagedTodos

NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)


class _NoDb:
    """불리면 실패하는 팩토리. 잠금이 DB를 열지 않음을 본다."""

    def __call__(self, write: bool = False):
        raise AssertionError("StagedTodos.lock_reminder_quota must not open a unit of work")


def test_ac26_4_staged_lock_does_nothing():
    staged = StagedTodos(_NoDb())  # type: ignore[arg-type]
    assert staged.lock_reminder_quota("alice") is None
    assert staged.groups == []
