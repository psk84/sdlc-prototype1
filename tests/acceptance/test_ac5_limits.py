"""S5 사용량 제한과 장애 처리 (KAN-9): AC5-1 ~ AC5-3. (AC5-4 로그는 test_ac5_4_logs.py)"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.adapters.outbound.llm.fake import FakeStep
from app.application.ports import LlmResponse
from tests.acceptance.helpers import (
    add_todo_via_chat,
    assert_error,
    create_conversation,
    history,
    send,
    todos,
    tool_call,
    tool_response,
)

LIMIT = 100  # POL-16


def _send_ok(client, conv_id, n, prefix="메시지"):
    for i in range(n):
        resp = send(client, conv_id, f"{prefix} {i}")
        assert resp.status_code == 201, (i, resp.text)


def test_ac5_1_101st_message_today_is_rejected_and_not_saved(client, fake_llm):
    # Given 오늘(한국 시간) 이미 메시지 100개를 보낸 사용자 (spec 5장: 모든 대화 합계)
    conv_a = create_conversation(client)
    conv_b = create_conversation(client)
    _send_ok(client, conv_a, 60)
    _send_ok(client, conv_b, 40)
    calls_before = len(fake_llm.calls)

    # When 101번째를 보내면
    resp = send(client, conv_a, "101번째")

    # Then DAILY_LIMIT_EXCEEDED(429)이고 아무것도 저장되지 않는다
    assert_error(resp, 429, "DAILY_LIMIT_EXCEEDED")
    assert len(history(client, conv_a)) == 120
    assert len(history(client, conv_b)) == 80
    assert "101번째" not in [m["content"] for m in history(client, conv_a)]
    assert len(fake_llm.calls) == calls_before

    # 다른 사용자는 영향을 받지 않는다 (한도는 사용자당)
    bob_conv = create_conversation(client, "bob")
    assert send(client, bob_conv, "안녕", user="bob").status_code == 201


def test_ac5_2_after_kst_midnight_user_can_send_again(client, clock):
    # 한도를 채운 날: 2026-12-12 12:00 KST (03:00Z)
    conv_id = create_conversation(client)
    _send_ok(client, conv_id, LIMIT)

    # 자정 직전(23:59:59 KST = 14:59:59Z)까지는 여전히 한도 초과
    clock.set(datetime(2026, 12, 12, 14, 59, 59, tzinfo=UTC))
    assert_error(send(client, conv_id, "아직 오늘"), 429, "DAILY_LIMIT_EXCEEDED")

    # Given 한국 시간 자정이 지남 (2026-12-13 00:00 KST = 2026-12-12 15:00Z, UTC로는 같은 날)
    clock.set(datetime(2026, 12, 12, 15, 0, tzinfo=UTC))

    # When 메시지를 보내면, Then 다시 보낼 수 있다
    resp = send(client, conv_id, "새 날 첫 메시지")
    assert resp.status_code == 201, resp.text
    assert history(client, conv_id)[-2]["content"] == "새 날 첫 메시지"


def test_ac5_2_kst_day_includes_early_morning_that_is_previous_utc_day(client, clock):
    # 2026-12-12 00:30 KST = 2026-12-11 15:30Z. UTC 날짜로는 전날이지만 한국 시간으로는 오늘이다.
    clock.set(datetime(2026, 12, 11, 15, 30, tzinfo=UTC))
    conv_id = create_conversation(client)
    _send_ok(client, conv_id, LIMIT)

    # 같은 한국 날짜 2026-12-12 10:00 KST (01:00Z) → 한도 초과여야 한다
    clock.set(datetime(2026, 12, 12, 1, 0, tzinfo=UTC))
    assert_error(send(client, conv_id, "같은 날"), 429, "DAILY_LIMIT_EXCEEDED")


@pytest.mark.parametrize(
    "step",
    [
        FakeStep(error=TimeoutError()),
        FakeStep(delay_s=61.0),
        FakeStep(error=RuntimeError("upstream 500")),
    ],
    ids=["timeout-exception", "no-answer-within-60s", "llm-error"],
)
def test_ac5_3_llm_timeout_returns_503_and_saves_nothing(client, fake_llm, step):
    conv_id = create_conversation(client)
    fake_llm.extend([step])

    # Given LLM이 60초 안에 답하지 않음, When 메시지를 보내면
    resp = send(client, conv_id, "답해줘")

    # Then LLM_UNAVAILABLE(503)이고 사용자 메시지는 저장되지 않는다
    assert_error(resp, 503, "LLM_UNAVAILABLE")
    assert history(client, conv_id) == []
    # spec 5장: 마감 60초(KAN-46 Q-24), 호출에 남은 시간을 넘긴다
    assert 0 < fake_llm.calls[0].timeout_s <= 60

    # POL-8: 같은 메시지를 그대로 다시 보낼 수 있다
    fake_llm.queue("이제 답해요")
    retry = send(client, conv_id, "답해줘")
    assert retry.status_code == 201, retry.text
    assert [m["content"] for m in history(client, conv_id)] == ["답해줘", "이제 답해요"]


def test_ac5_3_failed_request_does_not_count_toward_daily_usage(client, fake_llm):
    conv_id = create_conversation(client)
    _send_ok(client, conv_id, LIMIT - 1)

    # 100번째 시도가 LLM 실패 → 503
    fake_llm.extend([FakeStep(error=TimeoutError())])
    assert_error(send(client, conv_id, "실패할 메시지"), 503, "LLM_UNAVAILABLE")

    # 사용량도 늘지 않는다: 다시 보낸 100번째는 성공하고, 101번째부터 429
    assert send(client, conv_id, "100번째").status_code == 201
    assert_error(send(client, conv_id, "101번째"), 429, "DAILY_LIMIT_EXCEEDED")
    assert len(history(client, conv_id)) == LIMIT * 2


def test_ac5_3_failure_after_add_todo_tool_rolls_back_todo(client, fake_llm):
    # spec 10장: 도구 실행 후 실패하면 할 일도 롤백
    conv_id = create_conversation(client)
    fake_llm.queue(tool_response(tool_call("add_todo", title="롤백될 할 일")))
    fake_llm.extend([FakeStep(error=TimeoutError())])

    resp = send(client, conv_id, "할 일 추가해줘")

    assert_error(resp, 503, "LLM_UNAVAILABLE")
    assert todos(client) == []
    assert history(client, conv_id) == []


def test_ac5_3_failure_after_complete_todo_tool_rolls_back_status(client, fake_llm):
    conv_id = create_conversation(client)
    todo = add_todo_via_chat(client, fake_llm, conv_id, "끝낼 할 일")
    before = history(client, conv_id)

    fake_llm.queue(tool_response(tool_call("complete_todo", todo_id=todo["id"])))
    fake_llm.extend([FakeStep(error=TimeoutError())])
    assert_error(send(client, conv_id, "끝냈어"), 503, "LLM_UNAVAILABLE")

    stored = todos(client)
    assert stored[0]["status"] == "OPEN"
    assert stored[0]["completed_at"] is None
    assert history(client, conv_id) == before


def test_ac5_3_endless_tool_rounds_fail_with_503_and_roll_back(client, fake_llm):
    # spec 5장: 도구 왕복 최대 5회, 넘으면 LlmUnavailableError → 503
    conv_id = create_conversation(client)
    fake_llm.queue(
        *[tool_response(tool_call("add_todo", title=f"반복 {i}")) for i in range(10)],
        "끝",
    )

    resp = send(client, conv_id, "계속 추가해줘")

    assert_error(resp, 503, "LLM_UNAVAILABLE")
    assert todos(client) == []
    assert history(client, conv_id) == []
    assert len(fake_llm.calls) <= 6


@pytest.mark.parametrize(
    "empty", [LlmResponse(text=None), LlmResponse(text="")], ids=["none", "empty-string"]
)
def test_ac5_3_empty_llm_response_is_503(client, fake_llm, empty):
    # spec 5장: 빈 응답도 LlmUnavailableError → 503
    conv_id = create_conversation(client)
    fake_llm.queue(empty)
    assert_error(send(client, conv_id, "안녕"), 503, "LLM_UNAVAILABLE")
    assert history(client, conv_id) == []
