"""진행 상태 콜백 (KAN-50 spec 3.3, 5.3)."""

from __future__ import annotations

from app.application.ports import LlmDelta, ProgressPhase


def test_progress_phases_are_the_five_contract_values():
    # 스트림 이벤트 status.phase에 그대로 나간다 (spec 6.4)
    assert [p.value for p in ProgressPhase] == [
        "thinking",
        "reading",
        "writing",
        "approval",
        "answering",
    ]


def test_delta_defaults_to_empty_text():
    assert LlmDelta("restart") == LlmDelta("restart", "")
    assert LlmDelta("text", "가나").text == "가나"
