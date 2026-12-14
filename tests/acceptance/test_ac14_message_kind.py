"""KAN-42 인수 테스트: S14 AI 사용 고지 `AC14-5`(API 메시지의 종류 구분).

기대값: docs/planning/01-requirements.md S14 `AC14-5`, 정책서 POL-40·POL-44,
docs/specs/KAN-42/spec.md 3.1(`role`은 user·assistant·notice, `ai_generated`는 assistant일 때만
true, `GET …/messages`·`POST …/messages` 응답·승인 결정의 `notice_message`가 같은 모양), 8장 매핑.

하네스: 공개 HTTP API와 CLAUDE.md 7장 "가짜 어댑터 사용법"(할 일 직접 넣기, 승인 요청 만들기,
승인 결정)만 쓴다. QA는 애플리케이션 코드를 읽지 않았다.
"""

from __future__ import annotations

from tests.acceptance.approval_helpers import decide, seed_todo
from tests.acceptance.helpers import (
    chat_with_tool,
    create_conversation,
    history,
    send,
    tool_call,
)

KINDS = {"user": False, "assistant": True, "notice": False}  # spec 3.1


def _assert_kind(message: dict, role: str) -> None:
    assert message["role"] == role, message
    assert message["ai_generated"] is KINDS[role], message


def _conversation_with_three_kinds(client, fake_llm, container, clock, choice: str):
    """사용자 메시지, 비서 답변, 승인 결정으로 생긴 알림이 있는 대화를 만든다."""
    todo = seed_todo(client, container, clock, "보고서")
    conv_id = create_conversation(client)
    fake_llm.queue("안녕하세요")
    post = send(client, conv_id, "안녕")
    assert post.status_code == 201, post.text
    _, result = chat_with_tool(
        client,
        fake_llm,
        conv_id,
        tool_call("delete_todo", todo_id=todo["id"]),
        final_text="지우려면 승인이 필요해요.",
        content="보고서 지워줘",
    )
    clock.advance(minutes=1)
    decision = decide(client, result["approval_id"], choice)
    assert decision.status_code == 200, decision.text
    return conv_id, post.json(), decision.json()["notice_message"]


def test_ac14_5_messages_api_tells_user_assistant_and_notice_apart(
    client, fake_llm, container, clock
):
    # Given 사용자 메시지, 비서 답변, 승인 결정("한 번 허용")으로 생긴 서비스 알림이 있는 대화
    conv_id, _, notice = _conversation_with_three_kinds(client, fake_llm, container, clock, "ONCE")

    # When API로 대화 메시지를 조회하면
    items = history(client, conv_id)

    # Then 각 메시지에서 AI 답변 / 사용자 메시지 / 서비스 알림을 알 수 있다
    assert [m["role"] for m in items] == ["user", "assistant", "user", "assistant", "notice"]
    for m in items:
        assert m["role"] in KINDS, m
        _assert_kind(m, m["role"])
    assert items[0]["content"] == "안녕"
    assert items[1]["content"] == "안녕하세요"
    assert items[-1]["id"] == notice["id"]


def test_ac14_5_post_and_decision_responses_use_same_kind_fields(
    client, fake_llm, container, clock
):
    # Given 메시지 전송 응답과 승인 결정("거부") 응답 (spec 3.1: 같은 모양)
    conv_id, post_body, notice = _conversation_with_three_kinds(
        client, fake_llm, container, clock, "DENY"
    )

    # Then 전송 응답의 사용자·비서 메시지와 결정 응답의 알림도 종류를 알 수 있다
    _assert_kind(post_body["user_message"], "user")
    _assert_kind(post_body["assistant_message"], "assistant")
    _assert_kind(notice, "notice")

    # 조회 결과와 같은 값이다
    by_id = {m["id"]: m for m in history(client, conv_id)}
    for m in (post_body["user_message"], post_body["assistant_message"], notice):
        stored = by_id[m["id"]]
        assert (stored["role"], stored["ai_generated"]) == (m["role"], m["ai_generated"])
