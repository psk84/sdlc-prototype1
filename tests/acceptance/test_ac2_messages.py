"""S2 메시지 보내고 비서 답변 받기 (KAN-6): AC2-1 ~ AC2-5."""

from __future__ import annotations

import json

import pytest

from tests.acceptance.helpers import (
    assert_error,
    create_conversation,
    h,
    history,
    parse_utc,
    send,
)
from tests.conftest import DEFAULT_NOW


def test_ac2_1_send_message_returns_reply_and_history_in_order(client, fake_llm):
    conv_id = create_conversation(client)
    fake_llm.queue("안녕하세요")

    # When "안녕"을 보내면
    resp = send(client, conv_id, "안녕")

    # Then 비서 답변을 받는다
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["user_message"]["role"] == "user"
    assert body["user_message"]["content"] == "안녕"
    assert body["assistant_message"]["role"] == "assistant"
    assert body["assistant_message"]["content"] == "안녕하세요"
    for m in (body["user_message"], body["assistant_message"]):
        assert m["id"]
        assert parse_utc(m["created_at"]) == DEFAULT_NOW

    # 이력에 내 메시지와 비서 답변이 순서대로 저장된다
    items = history(client, conv_id)
    assert [(m["role"], m["content"]) for m in items] == [
        ("user", "안녕"),
        ("assistant", "안녕하세요"),
    ]
    assert [m["id"] for m in items] == [
        body["user_message"]["id"],
        body["assistant_message"]["id"],
    ]


@pytest.mark.parametrize(
    "content",
    ["", "   ", " \n\t ", "가" * 4001],
    ids=["empty", "spaces", "whitespace-mix", "4001-chars"],
)
def test_ac2_2_blank_or_4001_char_message_is_invalid_and_not_saved(client, fake_llm, content):
    conv_id = create_conversation(client)

    # When 공백만 있는 메시지 또는 4,001자 메시지를 보내면
    resp = send(client, conv_id, content)

    # Then INVALID_REQUEST(400)이고 아무것도 저장되지 않는다
    assert_error(resp, 400, "INVALID_REQUEST")
    assert history(client, conv_id) == []
    assert fake_llm.calls == []


def test_ac2_2_4000_chars_after_strip_is_accepted(client):
    # 경계값: POL-4 앞뒤 공백을 뺀 뒤 1~4,000자
    conv_id = create_conversation(client)
    resp = send(client, conv_id, "  " + "가" * 4000 + "  ")
    assert resp.status_code == 201, resp.text
    assert len(history(client, conv_id)) == 2


def test_ac2_3_context_is_last_20_messages(client, fake_llm):
    # Given 메시지 30개가 있는 대화 (사용자 15 + 비서 15, 공개 API로 저장)
    conv_id = create_conversation(client)
    for i in range(1, 16):
        fake_llm.queue(f"답변 {i}")
        assert send(client, conv_id, f"질문 {i}").status_code == 201
    stored = history(client, conv_id)
    assert len(stored) == 30

    # When 새 메시지를 보내면
    fake_llm.queue("새 답변")
    assert send(client, conv_id, "새 질문").status_code == 201

    # Then LLM에는 최근 메시지 20개까지만 맥락으로 넘어간다
    # spec 5장: 최근 19개(seq 오름차순) + 새 사용자 메시지 = 20개
    sent = fake_llm.calls[-1].messages
    assert len(sent) == 20
    assert (sent[-1].role, sent[-1].content) == ("user", "새 질문")
    expected_prior = [(m["role"], m["content"]) for m in stored[-19:]]
    assert [(m.role, m.content) for m in sent[:-1]] == expected_prior


def test_ac2_3_short_conversation_sends_all_messages(client, fake_llm):
    conv_id = create_conversation(client)
    fake_llm.queue("답1")
    send(client, conv_id, "질문1")
    fake_llm.queue("답2")
    send(client, conv_id, "질문2")
    sent = fake_llm.calls[-1].messages
    assert [(m.role, m.content) for m in sent] == [
        ("user", "질문1"),
        ("assistant", "답1"),
        ("user", "질문2"),
    ]


def test_ac2_4_other_users_conversation_is_not_found(client, fake_llm):
    # Given 다른 사용자(B)의 대화 ID
    b_conv = create_conversation(client, "bob")
    fake_llm.queue("B에게 답변")
    assert send(client, b_conv, "B의 메시지", user="bob").status_code == 201

    # When A가 메시지를 보내거나 이력을 조회하면, Then CONVERSATION_NOT_FOUND(404)
    assert_error(send(client, b_conv, "끼어들기", user="alice"), 404, "CONVERSATION_NOT_FOUND")
    assert_error(
        client.get(f"/v1/conversations/{b_conv}/messages", headers=h("alice")),
        404,
        "CONVERSATION_NOT_FOUND",
    )

    # B의 대화는 그대로이고, A의 요청으로 LLM이 불리지 않았다
    assert [m["content"] for m in history(client, b_conv, "bob")] == ["B의 메시지", "B에게 답변"]
    assert len(fake_llm.calls) == 1


def test_ac2_4_unknown_conversation_is_not_found(client):
    # POL-2: 존재 여부를 알리지 않는다. 없는 대화도 같은 404
    missing = "00000000-0000-4000-8000-000000000000"
    assert_error(send(client, missing, "안녕"), 404, "CONVERSATION_NOT_FOUND")
    assert_error(
        client.get(f"/v1/conversations/{missing}/messages", headers=h()),
        404,
        "CONVERSATION_NOT_FOUND",
    )


def test_ac2_5_history_has_no_system_role_or_system_prompt(client, fake_llm):
    conv_id = create_conversation(client)
    fake_llm.queue("반가워요")
    post = send(client, conv_id, "안녕")
    assert post.status_code == 201

    system_prompt = fake_llm.calls[0].system
    assert system_prompt.strip(), "FakeLlm이 비서 지시문을 받지 못했다"

    # When 메시지 이력을 조회하면
    resp = client.get(f"/v1/conversations/{conv_id}/messages", headers=h())
    assert resp.status_code == 200

    # Then 비서 지시문은 들어 있지 않다 (role system 없음, 지시문 문자열 없음)
    items = resp.json()["items"]
    assert {m["role"] for m in items} <= {"user", "assistant"}
    for payload in (resp.json(), post.json()):
        text = json.dumps(payload, ensure_ascii=False)
        assert system_prompt not in text
        # 지시문의 의미 있는 줄 하나도 새지 않는다
        for line in system_prompt.splitlines():
            line = line.strip()
            if len(line) >= 15:
                assert line not in text, line
