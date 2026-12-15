"""S22 스트리밍 표시 화면 (KAN-50, 화면은 KAN-48 PR 6a). Dev가 쓴 화면 테스트, CI `ui`에서만 돈다.

spec `docs/specs/KAN-48/spec.md` 5장(보내기 흐름, 이벤트별 화면, SSE 읽기, 스트림 전 오류, 끊김),
14장 `AC22-4`·`AC22-5`·`AC22-6`·`AC22-3`(화면)·`AC6-4`·5.3 행.

가짜 SSE와 done 전에 멈춘 스트림을 만드는 방법은 `tests/ui/stream_helpers.py` 머리 주석.
"""

from __future__ import annotations

import json
import re
import threading

import pytest
from playwright.sync_api import Page, expect

from app.adapters.outbound.llm.fake import FakeStep
from app.application.ports import LlmDelta, LlmResponse
from tests.ui.ac6_helpers import (
    TEXT_LLM_UNAVAILABLE,
    message_input,
    messages,
    notice,
    open_with_stored_id,
    send_button,
    start_new_conversation,
    tool_call,
    type_and_send,
    waiting_indicator,
)
from tests.ui.stream_helpers import (
    READ_AVATAR,
    RECORD_AVATAR,
    STREAM_URL,
    HeldDeltas,
    done,
    fulfill_sse,
    sse,
)

pytestmark = pytest.mark.ui

TEXT_SEND_IN_PROGRESS = "앞 메시지에 답하는 중이에요. 답이 온 뒤 다시 보내 주세요."


def drafts(page: Page):
    return page.locator("#stream-list li.draft")


def assistant_draft(page: Page):
    return page.locator("#stream-list li.draft.draft-assistant")


def hold_after_tool_and_text(live_server, gate: threading.Event) -> None:
    """text "확인해 볼게요" → 도구(status) → text "끝" 뒤에 멈춤 (14장 status 행)."""
    live_server.fake_llm.extend(
        [
            FakeStep(
                response=tool_call("add_todo", {"title": "우유 사기"}),
                deltas=[LlmDelta("text", "확인해 볼게요")],
            ),
            FakeStep(
                response=LlmResponse(text="끝"), deltas=HeldDeltas([LlmDelta("text", "끝")], gate)
            ),
        ]
    )


def open_chat(page: Page, live_server) -> None:
    open_with_stored_id(page, live_server.url)
    start_new_conversation(page)


# ---- AC22-4: error 이벤트 ----


def test_ac22_4_error_clears_draft_keeps_input(page: Page, live_server):
    open_chat(page, live_server)
    page.route(
        STREAM_URL,
        fulfill_sse(
            sse(
                ("status", {"seq": 1, "phase": "thinking"}),
                ("status", {"seq": 2, "phase": "answering"}),
                ("text", {"seq": 3, "delta": "반쯤"}),
                ("error", {"seq": 4, "error": {"code": "LLM_UNAVAILABLE", "message": "x"}}),
            )
        ),
    )
    type_and_send(page, "실패할 문장")

    expect(notice(page)).to_have_text(TEXT_LLM_UNAVAILABLE)
    expect(drafts(page)).to_have_count(0)
    expect(page.locator("#stream-list")).to_be_hidden()
    expect(message_input(page)).to_have_value("실패할 문장")
    expect(messages(page)).to_have_count(0)
    expect(send_button(page)).to_be_enabled()
    expect(page.locator("#avatar")).to_have_attribute("data-state", "idle")
    expect(page.locator("#avatar-status")).to_have_text("준비됐어요")


# ---- AC22-6: 상태를 거쳐 저장된 답 ----


def test_ac22_6_status_then_saved_answer(page: Page, live_server):
    live_server.fake_llm.queue("저장된 답이에요")
    open_chat(page, live_server)
    page.evaluate(RECORD_AVATAR)
    type_and_send(page, "안녕")

    expect(messages(page)).to_have_count(2)
    expect(page.locator(".message.assistant [data-testid=ai-badge]")).to_have_count(1)
    expect(messages(page).last).to_contain_text("저장된 답이에요")
    expect(drafts(page)).to_have_count(0)
    expect(message_input(page)).to_have_value("")
    expect(page.locator("#avatar")).to_have_attribute("data-state", "idle")
    states = page.evaluate(READ_AVATAR)["states"]
    assert states[0] == "idle" and states[-1] == "idle", states
    assert {"thinking", "answering"} <= set(states), states


def test_ac22_6_done_replaces_streamed_text(page: Page, live_server):
    open_chat(page, live_server)
    page.route(
        STREAM_URL,
        fulfill_sse(
            sse(
                ("status", {"seq": 1, "phase": "answering"}),
                ("text", {"seq": 2, "delta": "임시"}),
                done(3, "바꿔 줘", "저장본"),
            )
        ),
    )
    type_and_send(page, "바꿔 줘")

    expect(messages(page)).to_have_count(2)
    expect(messages(page).last.locator(".message-text")).to_have_text("저장본")
    expect(page.locator("#message-list")).not_to_contain_text("임시")
    expect(drafts(page)).to_have_count(0)
    expect(message_input(page)).to_have_value("")
    expect(message_input(page)).to_be_focused()  # 5.1-7 끝나면 입력창에 초점


def test_status_clears_draft_text(page: Page, live_server):
    gate = threading.Event()
    hold_after_tool_and_text(live_server, gate)
    open_chat(page, live_server)
    try:
        type_and_send(page, "우유 사기 추가해 줘")
        expect(assistant_draft(page)).to_have_text("끝")
        expect(page.locator("#stream-list li.draft.draft-user")).to_have_text("우유 사기 추가해 줘")
        expect(messages(page)).to_have_count(0)  # 초안은 .message가 아니다
        expect(page.locator("#avatar")).to_have_attribute("data-state", "answering")
        expect(page.locator("#avatar-status")).to_have_text("답 쓰는 중")
    finally:
        gate.set()
    expect(messages(page)).to_have_count(2)
    expect(messages(page).last.locator(".message-text")).to_have_text("끝")
    expect(drafts(page)).to_have_count(0)


# ---- AC22-3(화면): 스트림 전 409 ----


def test_pre_stream_409_text(page: Page, live_server):
    open_chat(page, live_server)
    body = json.dumps({"error": {"code": "SEND_IN_PROGRESS", "message": "server text"}})
    page.route(
        STREAM_URL,
        lambda route: route.fulfill(status=409, content_type="application/json", body=body),
    )
    type_and_send(page, "기다릴 문장")

    expect(notice(page)).to_have_text(TEXT_SEND_IN_PROGRESS)
    expect(message_input(page)).to_have_value("기다릴 문장")
    expect(drafts(page)).to_have_count(0)
    expect(messages(page)).to_have_count(0)
    expect(send_button(page)).to_be_enabled()
    expect(page.locator("#avatar")).to_have_attribute("data-state", "idle")


# ---- AC6-4: 스트림 중 잠금 ----


def test_ac6_4_locked_while_streaming(page: Page, live_server):
    gate = threading.Event()
    hold_after_tool_and_text(live_server, gate)
    open_chat(page, live_server)
    try:
        type_and_send(page, "잠기는지 볼 문장")
        expect(assistant_draft(page)).to_have_text("끝")
        expect(send_button(page)).to_be_disabled()
        expect(message_input(page)).not_to_be_editable()
        expect(waiting_indicator(page)).to_be_visible()
        message_input(page).press("Enter")  # Enter 보내기도 막힘
        expect(page.locator("#stream-list li.draft.draft-user")).to_have_count(1)
    finally:
        gate.set()
    expect(messages(page)).to_have_count(2)
    expect(send_button(page)).to_be_disabled()  # 입력창이 비어서
    expect(message_input(page)).to_be_editable()
    expect(waiting_indicator(page)).to_be_hidden()


# ---- 5.3 읽기 규칙 ----


def test_parser_rules(page: Page, live_server):
    open_chat(page, live_server)
    body = (
        ": keepalive\r\n\r\n"
        + sse(("status", {"seq": 1, "phase": "answering"}), line_end="\r\n")
        + sse(("text", {"seq": 2, "delta": "한글 "}), ("text", {"seq": 2, "delta": "한글 "}))
        + sse(("future", {"seq": 3}), ("text", {"seq": 3, "delta": "옛 순번"}))
        + "event: text\ndata: {not json}\n\n"
        + sse(done(4, "규칙", "저장본 하나"))
    )
    page.route(STREAM_URL, fulfill_sse(body))
    type_and_send(page, "규칙")

    expect(messages(page)).to_have_count(2)
    expect(page.locator(".message.assistant .message-text")).to_have_text(["저장본 하나"])
    expect(drafts(page)).to_have_count(0)
    expect(notice(page)).to_be_hidden()


# ---- AC22-5: 끊김 뒤 다시 읽기 (5.6) ----

MESSAGES_LIST = re.compile(r"/v1/conversations/[^/?]+/messages$")


def first_event_only(route) -> None:
    """실제 응답을 끝까지 받은 뒤(답이 저장됨) 첫 이벤트만 준다: done 없이 몸통이 끝남."""
    response = route.fetch()
    body = response.body()
    route.fulfill(response=response, body=body[: body.index(b"\n\n") + 2])


def cut_stream(route) -> None:
    route.fulfill(
        status=200,
        headers={"Content-Type": "text/event-stream; charset=utf-8"},
        body=sse(("status", {"seq": 1, "phase": "thinking"})).encode("utf-8"),
    )


def empty_messages(route) -> None:
    route.fulfill(status=200, content_type="application/json", body='{"items": []}')


def test_ac22_5_disconnect_rereads_saved_answer(page: Page, live_server):
    live_server.fake_llm.queue("끊겨도 저장된 답")
    open_chat(page, live_server)
    page.evaluate(RECORD_AVATAR)
    page.route(STREAM_URL, first_event_only)
    type_and_send(page, "끊길 문장")

    expect(page.locator(".message.assistant [data-testid=ai-badge]")).to_have_count(1)
    expect(messages(page)).to_have_count(2)
    expect(messages(page).last.locator(".message-text")).to_have_text("끊겨도 저장된 답")
    expect(drafts(page)).to_have_count(0)
    expect(message_input(page)).to_have_value("")
    expect(page.locator("#avatar")).to_have_attribute("data-state", "idle")
    assert "checking" in page.evaluate(READ_AVATAR)["states"]


def test_ac22_5_disconnect_without_answer(page: Page, live_server):
    page.clock.install()
    open_chat(page, live_server)
    page.route(STREAM_URL, cut_stream)
    page.route(MESSAGES_LIST, empty_messages)
    type_and_send(page, "답이 안 올 문장")

    expect(page.locator("#avatar")).to_have_attribute("data-state", "checking")
    expect(page.locator("#avatar-status")).to_have_text("답을 확인하는 중")
    page.clock.run_for(64_000)
    expect(notice(page)).to_be_hidden()  # 65초 전에는 아직 확인 중
    expect(send_button(page)).to_be_disabled()
    page.clock.run_for(2_000)

    expect(notice(page)).to_have_text(TEXT_LLM_UNAVAILABLE)
    expect(message_input(page)).to_have_value("답이 안 올 문장")
    expect(send_button(page)).to_be_enabled()
    expect(messages(page)).to_have_count(0)
    expect(page.locator("#avatar")).to_have_attribute("data-state", "idle")


def test_ac22_5_locked_while_checking(page: Page, live_server):
    page.clock.install()
    open_chat(page, live_server)
    page.route(STREAM_URL, cut_stream)
    page.route(MESSAGES_LIST, empty_messages)
    type_and_send(page, "확인 중 잠김")

    expect(page.locator("#avatar")).to_have_attribute("data-state", "checking")
    expect(drafts(page)).to_have_count(0)
    expect(waiting_indicator(page)).to_be_visible()
    expect(send_button(page)).to_be_disabled()
    expect(message_input(page)).not_to_be_editable()
    message_input(page).press("Enter")
    expect(notice(page)).to_be_hidden()
