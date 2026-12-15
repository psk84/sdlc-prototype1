"""통화 알림 문장 (KAN-56 spec 6.7, 고정)."""

from __future__ import annotations

import pytest

from app.application import notices


def test_placed_and_denied():
    assert notices.call_placed("정비소") == "연습 통화를 걸었어요: 정비소"
    assert notices.call_denied("정비소") == "통화 요청을 거부했어요: 정비소"


@pytest.mark.parametrize(
    ("code", "text"),
    [
        ("CALLING_DISABLED", "지금은 통화 기능이 꺼져 있어 걸지 않았어요: 정비소"),
        ("CALL_IN_PROGRESS", "진행 중인 통화가 있어 걸지 않았어요: 정비소"),
        ("CALL_DAILY_LIMIT", "오늘 통화 5통을 모두 써서 걸지 않았어요: 정비소"),
        (
            "CALL_OUTSIDE_HOURS",
            "통화 가능 시간(오전 9시~오후 8시)이 아니라 걸지 않았어요: 정비소",
        ),
        ("CALL_INVALID_NUMBER", "걸 수 없는 통화라 걸지 않았어요: 정비소"),
        ("CALL_EMERGENCY_NUMBER", "걸 수 없는 통화라 걸지 않았어요: 정비소"),
        ("CALL_FORBIDDEN_PURPOSE", "걸 수 없는 통화라 걸지 않았어요: 정비소"),
    ],
)
def test_blocked_by_code(code, text):
    assert notices.call_blocked(code, "정비소") == text
