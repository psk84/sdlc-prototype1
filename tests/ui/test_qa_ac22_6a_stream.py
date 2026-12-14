"""QA 인수 테스트: KAN-48 PR 6a 화면 쪽 스트리밍 (S22, KAN-50 경로 사용).

기준: 기획서 `AC22-3`(화면), `AC22-4`, `AC22-5`, `AC22-6`, `AC6-4`, `AC20-4`.
정책서 POL-49와 8장 화면 문구. spec `docs/specs/KAN-48/spec.md` 5장(5.1 보내기 흐름,
5.2 이벤트별 화면, 5.3 읽기 규칙, 5.4, 5.5, 5.6 끊김, 5.7), 9장, 10.2 (라),
W-5, W-6, W-7(6a 몫), W-8, W-9, W-22, W-23.
`docs/specs/KAN-46/spec.md` 6장(이벤트, `seq`, 순서 규칙, `error` 뜻).
애플리케이션 코드와 Dev 화면 테스트는 읽지 않았다. 선택자는 spec 12장과
PR #44 "QA 메모" 것만 쓴다. CI `ui` 작업으로 판정한다.

스트림 준비는 셋이다.
- 실제 서버(가짜 LLM). 끝 전에 막을 때는 `HeldDeltas`나 `FakeStep(wait=)`.
- 몸통을 한 번에 주는 `page.route` + `fulfill`.
- 몸통을 조금씩 흘리는 `FETCH_STUB`(도우미 머리말). 시간은 `page.clock`.
"""

from __future__ import annotations

import threading
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

import httpx
import pytest
from playwright.sync_api import Page, expect

from app.adapters.outbound.llm.fake import FakeStep
from app.application.ports import LlmDelta, LlmResponse, ToolCall
from tests.ui.ac6_helpers import (
    USER_ID,
    api_conversations,
    api_create_conversation,
    api_messages,
    enter_user_id,
    id_dialog,
    start_new_conversation,
)
from tests.ui.kan42_helpers import seed_todo, send_via_api
from tests.ui.qa_kan42_helpers import approval_area, approval_rows, change_user, wait_until
from tests.ui.qa_kan48_stream_helpers import (
    APPROVAL_LIST,
    CONVERSATION_LIST,
    FETCH_STUB,
    READ_RAW,
    RECORD_RAW,
    STREAM_PATH,
    SYNC_SEND_PATH,
    TEXT,
    TEXT_AI_BADGE,
    TEXT_TYPING,
    TODO_BRIEFING,
    TODO_LIST,
    HeldStream,
    Requests,
    active_id,
    assistant_draft,
    avatar,
    avatar_status,
    done,
    drafts,
    error,
    fulfill_body,
    fulfill_json_error,
    input_box,
    input_read_only,
    messages_path,
    notice,
    select_conversation,
    send_btn,
    squeeze,
    status,
    stored_messages,
    text,
    typing,
    user_draft,
)
from tests.ui.stream_helpers import HeldDeltas

pytestmark = pytest.mark.ui

STREAM_GLOB = "**/v1/conversations/*/messages/stream"
T0 = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)
T_PAUSE = T0 + timedelta(minutes=10)


class Gate(threading.Event):
    """가짜 LLM이 이 Event에서 기다리기 시작하면 reached를 켠다 (CLAUDE.md 가짜 어댑터 표)."""

    def __init__(self) -> None:
        super().__init__()
        self.reached = threading.Event()

    def wait(self, timeout=None):
        self.reached.set()
        return super().wait(timeout)


# ---- 준비 ----


def _open(page: Page, live_server, *, stub: bool = False, clock: bool = False, new: bool = True):
    if stub:
        page.add_init_script(FETCH_STUB)
    if clock:
        page.clock.install(time=T0)
    enter_user_id(page, live_server.url)
    if new:
        start_new_conversation(page)


def _send(page: Page, content: str) -> None:
    input_box(page).fill(content)
    send_btn(page).click()


def _send_held(page: Page, s: HeldStream, content: str, *, clock: bool = False) -> None:
    _send(page, content)
    for _ in range(100):
        if s.opened():
            return
        if clock:
            page.clock.run_for(20)
        page.wait_for_timeout(20)
    raise AssertionError("화면이 스트림 경로를 부르지 않았다")


def _settle(page: Page, clock: bool = False) -> None:
    """흘린 바이트가 화면에 그려질 시간을 준다(실제 시간). 시계를 멈췄으면 1ms만 움직인다."""
    page.wait_for_timeout(60)
    if clock:
        page.clock.run_for(1)


def _expect_idle_after_end(page: Page, focus: bool = True) -> None:
    expect(drafts(page)).to_have_count(0)
    expect(avatar(page)).to_have_attribute("data-state", "idle")
    expect(avatar_status(page)).to_have_text("준비됐어요")
    expect(typing(page)).to_be_hidden()
    assert not input_read_only(page)
    if focus:  # 보내기 버튼이나 입력창에서 보낸 경우(대화 줄을 누른 뒤는 보지 않음, 보고서 SQ-6a-2)
        wait_until(lambda: active_id(page) == "message-input", page, what="입력창 초점(5.1-7)")
    # 보내기 버튼은 빈 입력에서 잠긴다(기존 AC6-4 테스트와 같음). 글자가 있으면 다시 눌린다
    kept = input_box(page).input_value()
    if not kept:
        input_box(page).fill("다음 문장")
    expect(send_btn(page)).to_be_enabled()
    if not kept:
        input_box(page).fill("")


def _expect_checking(page: Page) -> None:
    expect(avatar(page)).to_have_attribute("data-state", "checking")
    expect(avatar_status(page)).to_have_text("답을 확인하는 중")
    expect(drafts(page)).to_have_count(0)
    expect(typing(page)).to_be_visible()
    expect(send_btn(page)).to_be_disabled()
    assert input_read_only(page)


def _stream_index(reqs: Requests) -> int:
    for i, (m, u) in enumerate(reqs.items):
        if m == "POST" and STREAM_PATH.search(u):
            return i
    raise AssertionError("스트림 요청이 없다")


def _expect_lists_reread(page: Page, reqs: Requests, since: int) -> None:
    # spec 5.2 done, 5.6-4, 10.1, W-7: 대화 목록, 할 일 목록과 오늘 요약, 승인 목록.
    # 다가오는 알림은 6b 몫이다.
    for name, pat in (
        ("대화 목록", CONVERSATION_LIST),
        ("할 일 목록", TODO_LIST),
        ("오늘 요약", TODO_BRIEFING),
        ("승인 목록", APPROVAL_LIST),
    ):
        wait_until(lambda p=pat: reqs.count(p, since=since) >= 1, page, what=f"{name} 다시 읽기")


def _no_reread(page: Page, reqs: Requests, since: int) -> None:
    page.wait_for_timeout(700)
    for pat in (CONVERSATION_LIST, TODO_LIST, TODO_BRIEFING, APPROVAL_LIST):
        assert reqs.count(pat, since=since) == 0, (pat.pattern, reqs.since(since))


class Finished:
    """끝난(성공·실패) 요청을 센다. 끊긴 뒤 확인 읽기가 끝났는지 볼 때 쓴다."""

    def __init__(self, page: Page) -> None:
        self.items: list[tuple[str, str]] = []
        page.on("requestfinished", lambda r: self.items.append((r.method, r.url)))
        page.on("requestfailed", lambda r: self.items.append((r.method, r.url)))

    def count(self, pat) -> int:
        return sum(1 for m, u in self.items if m == "GET" and pat.search(u))


def _tick(page: Page, reqs: Requests, fin: Finished, pat, ms: int, since: int, want: int) -> None:
    """가짜 시계를 ms만큼 움직이고, 확인 읽기 수가 want가 되고 모두 끝날 때까지 기다린다."""
    page.clock.run_for(ms)
    wait_until(lambda: reqs.count(pat, since=since) == want, page, what=f"확인 읽기 {want}번")
    wait_until(lambda: fin.count(pat) >= reqs.count(pat), page, what="확인 읽기 끝남")
    page.wait_for_timeout(100)


# ---- AC22-6 / AC6-4 / W-5: 실제 서버 ----


def test_ac22_6_real_stream_shows_user_draft_status_and_text_then_saved_answer(
    page: Page, live_server
):
    gate = threading.Event()
    live_server.fake_llm.extend(
        [
            FakeStep(
                response=LlmResponse(text="저장된 답이에요"),
                deltas=HeldDeltas([LlmDelta("text", "흘려 받은 "), LlmDelta("text", "글자")], gate),
            )
        ]
    )
    _open(page, live_server)
    page.evaluate(RECORD_RAW)
    try:
        _send(page, "오늘 할 일 알려줘")
        # W-5 보내자마자 내 초안, 5.2 text는 비서 초안에 이어 붙음, 상태는 마지막 phase
        expect(user_draft(page)).to_have_text("오늘 할 일 알려줘")
        expect(assistant_draft(page)).to_have_text("흘려 받은 글자")
        expect(avatar(page)).to_have_attribute("data-state", "answering")
        expect(avatar_status(page)).to_have_text("답 쓰는 중")
        # 초안은 .message가 아니다(5.2), 저장된 메시지는 아직 없음
        expect(page.locator("#stream-list li.message")).to_have_count(0)
        expect(stored_messages(page)).to_have_count(0)
    finally:
        gate.set()
    expect(stored_messages(page)).to_have_count(2)
    expect(stored_messages(page).nth(0).locator(".message-text")).to_have_text("오늘 할 일 알려줘")
    answer = stored_messages(page).nth(1)
    expect(answer.locator(".message-text")).to_have_text("저장된 답이에요")
    expect(answer.locator("[data-testid=ai-badge]")).to_have_text(TEXT_AI_BADGE)
    # 6.5 규칙 5: 흘려 받은 글자가 아니라 저장된 것만 보인다
    expect(page.get_by_text("흘려 받은 글자")).to_have_count(0)
    expect(input_box(page)).to_have_value("")
    _expect_idle_after_end(page)
    rec = page.evaluate(READ_RAW)
    assert squeeze(rec["states"]) == ["idle", "thinking", "answering", "idle"], rec


def test_ac6_4_locked_while_streaming_and_enter_does_not_send_again(page: Page, live_server):
    _open(page, live_server, stub=True)
    s = HeldStream(page)
    _send_held(page, s, "잠금 확인")
    s.push(status(1, "thinking"))
    expect(typing(page)).to_be_visible()
    expect(typing(page)).to_contain_text(TEXT_TYPING)
    expect(send_btn(page)).to_be_disabled()
    assert input_read_only(page)
    input_box(page).focus()
    page.keyboard.press("Enter")
    page.wait_for_timeout(300)
    assert s.calls == 1
    expect(input_box(page)).to_have_value("잠금 확인")
    s.push(done(2, "잠금 확인", "끝났어요"))
    expect(stored_messages(page)).to_have_count(2)
    _expect_idle_after_end(page)


def test_spec_1_send_uses_stream_route_not_sync_route(page: Page, live_server):
    # spec 1장 "보내기: 스트리밍 경로로 바꾼다", 5.1-5.
    # PR 질문 2(동기 경로를 남김)는 화면이 부르지 않음만 본다.
    live_server.fake_llm.queue("스트림으로 온 답")
    _open(page, live_server)
    reqs = Requests(page)
    _send(page, "경로 확인")
    expect(stored_messages(page)).to_have_count(2)
    assert reqs.count(STREAM_PATH, method="POST") == 1
    assert reqs.count(SYNC_SEND_PATH, method="POST") == 0, reqs.items
    i = _stream_index(reqs)
    assert reqs.items[i][1].startswith(live_server.url), reqs.items[i]


def test_ac20_4_streaming_send_makes_only_same_origin_requests(page: Page, live_server):
    live_server.fake_llm.queue("같은 출처 답")
    reqs = Requests(page)
    _open(page, live_server)
    _send(page, "출처 확인")
    expect(stored_messages(page)).to_have_count(2)
    origin = urlsplit(live_server.url)
    for _, url in reqs.items:
        u = urlsplit(url)
        if u.path.endswith("/favicon.ico"):
            continue
        assert (u.scheme, u.netloc) == (origin.scheme, origin.netloc), url


def test_w6_status_clears_assistant_draft_in_tool_round(page: Page, live_server):
    # KAN-46 6.5 규칙 4, W-6: 도구 앞 짧은 말은 다음 status에서 지워지고 마지막 호출 글자만 남는다
    gate = threading.Event()
    live_server.fake_llm.extend(
        [
            FakeStep(
                response=LlmResponse(
                    text="확인해 볼게요",
                    tool_calls=[
                        ToolCall(id="call-1", name="add_todo", arguments={"title": "우유 사기"})
                    ],
                ),
                deltas=[LlmDelta("text", "확인해 볼게요")],
            ),
            FakeStep(
                response=LlmResponse(text="추가했어요"),
                deltas=HeldDeltas([LlmDelta("text", "추가했어요")], gate),
            ),
        ]
    )
    _open(page, live_server)
    page.evaluate(RECORD_RAW)
    try:
        _send(page, "우유 사기 추가해줘")
        expect(assistant_draft(page)).to_have_text("추가했어요")
        expect(avatar(page)).to_have_attribute("data-state", "answering")
        rec = page.evaluate(READ_RAW)
        assert squeeze(rec["states"]) == [
            "idle",
            "thinking",
            "answering",
            "writing",
            "thinking",
            "answering",
        ], rec
    finally:
        gate.set()
    expect(stored_messages(page)).to_have_count(2)
    expect(page.get_by_text("확인해 볼게요")).to_have_count(0)


def test_spec_5_2_status_before_text_makes_no_assistant_draft(page: Page, live_server):
    gate = Gate()
    live_server.fake_llm.extend([FakeStep(wait=gate, response=LlmResponse(text="기다린 답"))])
    _open(page, live_server)
    try:
        _send(page, "생각만 하는 중")
        assert gate.reached.wait(10)
        expect(avatar(page)).to_have_attribute("data-state", "thinking")
        expect(avatar_status(page)).to_have_text("생각하는 중")
        expect(user_draft(page)).to_have_text("생각만 하는 중")
        page.wait_for_timeout(300)
        expect(assistant_draft(page)).to_have_count(0)
    finally:
        gate.set()
    expect(stored_messages(page)).to_have_count(2)
    _expect_idle_after_end(page)


# ---- AC22-6 done (가짜 SSE) ----


def test_ac22_6_done_shows_saved_text_and_rereads_lists_always(page: Page, live_server):
    _open(page, live_server)
    reqs = Requests(page)
    page.route(
        STREAM_GLOB,
        fulfill_body(
            status(1, "thinking")
            + status(2, "answering")
            + text(3, "임시")
            + done(4, "보낸 문장", "저장본")
        ),
    )
    _send(page, "보낸 문장")
    expect(stored_messages(page)).to_have_count(2)
    expect(stored_messages(page).nth(1).locator(".message-text")).to_have_text("저장본")
    expect(page.get_by_text("임시", exact=True)).to_have_count(0)
    expect(input_box(page)).to_have_value("")
    _expect_idle_after_end(page)
    # todos_changed=false, approvals_created=0이어도 늘 다시 읽는다(W-7)
    _expect_lists_reread(page, reqs, _stream_index(reqs) + 1)


def test_spec_5_3_events_after_done_in_same_body_are_ignored(page: Page, live_server):
    _open(page, live_server)
    page.route(
        STREAM_GLOB,
        fulfill_body(
            status(1, "thinking")
            + done(2, "끝 뒤 확인", "끝난 답")
            + text(3, "뒤에 온 글자")
            + error(4, "LLM_UNAVAILABLE")
        ),
    )
    _send(page, "끝 뒤 확인")
    expect(stored_messages(page)).to_have_count(2)
    expect(stored_messages(page).nth(1).locator(".message-text")).to_have_text("끝난 답")
    page.wait_for_timeout(300)
    expect(page.get_by_text("뒤에 온 글자")).to_have_count(0)
    expect(notice(page)).to_be_hidden()
    _expect_idle_after_end(page)


# ---- AC22-4 error ----


@pytest.mark.parametrize(
    ("code", "shown"),
    [
        ("LLM_UNAVAILABLE", "LLM_UNAVAILABLE"),
        ("DAILY_LIMIT_EXCEEDED", "DAILY_LIMIT_EXCEEDED"),
        ("INTERNAL_ERROR", "INTERNAL_ERROR"),
        ("SOMETHING_NEW", "INTERNAL_ERROR"),  # 모르는 코드는 INTERNAL_ERROR 문구(5.2)
    ],
)
def test_ac22_4_error_event_clears_drafts_keeps_input_and_rereads_nothing(
    page: Page, live_server, code, shown
):
    conv = api_create_conversation(live_server.url)
    send_via_api(live_server, conv, "먼저 답", content="먼저 질문")
    _open(page, live_server, new=False)
    select_conversation(page, conv)
    expect(stored_messages(page)).to_have_count(2)
    reqs = Requests(page)
    page.route(
        STREAM_GLOB,
        fulfill_body(
            status(1, "thinking") + status(2, "answering") + text(3, "반쯤") + error(4, code)
        ),
    )
    _send(page, "남길 문장")
    expect(notice(page)).to_have_text(TEXT[shown])
    expect(input_box(page)).to_have_value("남길 문장")
    expect(stored_messages(page)).to_have_count(2)
    expect(page.get_by_text("반쯤")).to_have_count(0)
    _expect_idle_after_end(page)
    _no_reread(page, reqs, _stream_index(reqs) + 1)


def test_ac22_4_real_llm_failure_after_tool_round_keeps_input_and_saves_nothing(
    page: Page, live_server
):
    live_server.fake_llm.extend(
        [
            FakeStep(
                response=LlmResponse(
                    text="볼게요",
                    tool_calls=[
                        ToolCall(id="call-1", name="add_todo", arguments={"title": "보고서"})
                    ],
                ),
                deltas=[LlmDelta("text", "볼게요")],
            ),
            FakeStep(error=TimeoutError()),
        ]
    )
    _open(page, live_server)
    _send(page, "보고서 추가해줘")
    expect(notice(page)).to_have_text(TEXT["LLM_UNAVAILABLE"])
    expect(input_box(page)).to_have_value("보고서 추가해줘")
    expect(stored_messages(page)).to_have_count(0)
    expect(page.get_by_text("볼게요")).to_have_count(0)
    _expect_idle_after_end(page)
    [conv] = api_conversations(live_server.url)
    assert api_messages(live_server.url, conv["id"]) == []


# ---- AC22-3(화면) / 5.5 스트림 전 오류 ----


@pytest.mark.parametrize(
    ("status_code", "code"),
    [
        (400, "INVALID_REQUEST"),
        (409, "SEND_IN_PROGRESS"),
        (429, "DAILY_LIMIT_EXCEEDED"),
        (500, "INTERNAL_ERROR"),
    ],
)
def test_ac22_3_pre_stream_json_error_shows_policy_text_and_keeps_input(
    page: Page, live_server, status_code, code
):
    _open(page, live_server)
    reqs = Requests(page)
    page.route(STREAM_GLOB, fulfill_json_error(status_code, code))
    _send(page, "그대로 둘 문장")
    expect(notice(page)).to_have_text(TEXT[code])
    expect(input_box(page)).to_have_value("그대로 둘 문장")
    _expect_idle_after_end(page)
    page.wait_for_timeout(500)
    assert reqs.count(STREAM_PATH, method="POST") == 1  # 다시 시도하지 않음(5.7)
    _no_reread(page, reqs, _stream_index(reqs) + 1)


def test_ac22_3_pre_stream_401_returns_to_id_dialog(page: Page, live_server):
    _open(page, live_server)
    page.route(STREAM_GLOB, fulfill_json_error(401, "UNAUTHORIZED"))
    _send(page, "아이디 확인")
    expect(id_dialog(page)).to_be_visible()
    expect(drafts(page)).to_have_count(0)


def test_ac22_3_real_409_while_another_send_holds_the_user(page: Page, live_server):
    conv = api_create_conversation(live_server.url)
    gate = Gate()
    live_server.fake_llm.extend([FakeStep(wait=gate, response=LlmResponse(text="다른 탭 답"))])
    result: dict = {}

    def other_tab() -> None:
        with httpx.Client(
            base_url=live_server.url, headers={"X-User-Id": USER_ID}, timeout=20
        ) as c:
            result["r"] = c.post(f"/v1/conversations/{conv}/messages", json={"content": "다른 탭"})

    worker = threading.Thread(target=other_tab)
    worker.start()
    try:
        assert gate.reached.wait(10)
        _open(page, live_server)
        reqs = Requests(page)
        _send(page, "두 번째 문장")
        expect(notice(page)).to_have_text(TEXT["SEND_IN_PROGRESS"])
        expect(input_box(page)).to_have_value("두 번째 문장")
        _expect_idle_after_end(page)
    finally:
        gate.set()
        worker.join(15)
    assert result["r"].status_code == 201
    page.wait_for_timeout(1000)
    assert reqs.count(STREAM_PATH, method="POST") == 1


def test_spec_5_3_200_without_event_stream_type_is_internal_error_not_disconnect(
    page: Page, live_server
):
    _open(page, live_server)
    reqs = Requests(page)
    page.route(STREAM_GLOB, fulfill_body(done(1, "형식 확인", "보이면 안 됨"), "application/json"))
    _send(page, "형식 확인")
    expect(notice(page)).to_have_text(TEXT["INTERNAL_ERROR"])
    expect(input_box(page)).to_have_value("형식 확인")
    expect(page.get_by_text("보이면 안 됨")).to_have_count(0)
    _expect_idle_after_end(page)
    # 끊김(5.6)이 아니므로 2초 뒤 메시지 목록 확인 읽기가 없다
    since = _stream_index(reqs) + 1
    page.wait_for_timeout(2600)
    conv = api_conversations(live_server.url)[0]["id"]
    assert reqs.count(messages_path(conv), since=since) == 0, reqs.since(since)


# ---- 5.3 읽기 규칙 (테스트가 쥔 스트림) ----


def test_spec_5_3_parser_rules_crlf_comments_split_bytes_seq_unknown_and_close(
    page: Page, live_server
):
    _open(page, live_server, stub=True)
    s = HeldStream(page)
    _send_held(page, s, "규칙 확인")
    # keepalive, \r\n 줄끝, 묶음 안의 주석 줄, \r 줄끝
    s.push(": keepalive\r\n\r\n")
    s.push('event: status\r\n: 주석 줄\r\ndata: {"seq":1,"phase":"reading"}\r\n\r\n')
    expect(avatar(page)).to_have_attribute("data-state", "reading")
    # 조각 끝의 \r은 다음 \n을 기다릴 수 있으니 \r 묶음 뒤에 바이트를 더 붙여 보낸다
    s.push('event: status\rdata: {"seq":2,"phase":"answering"}\r\r: keepalive\n\n')
    expect(avatar(page)).to_have_attribute("data-state", "answering")
    # 한글을 바이트 중간에서 자름
    raw = text(3, "안녕하세요").encode("utf-8")
    cut = raw.index("녕".encode()) + 1
    s.push_bytes(raw[:cut])
    _settle(page)
    s.push_bytes(raw[cut:])
    expect(assistant_draft(page)).to_have_text("안녕하세요")
    # 같은 seq, 더 작은 seq는 버림. 모르는 이벤트 무시. JSON이 아닌 묶음 버림
    s.push(text(3, "안녕하세요"))
    s.push(text(2, "옛 글자"))
    s.push('event: mystery\ndata: {"seq":4,"delta":"모름"}\n\n')
    s.push("event: text\ndata: {not json\n\n")
    # data 줄 여럿은 \n으로 이어 JSON, 묶음이 조각 경계에 걸침
    s.push('event: text\ndata: {"seq": 5,\ndata: "delta": " 반가워요"}\n\n')
    block = text(6, "!")
    s.push(block[:9])
    _settle(page)
    s.push(block[9:])
    expect(assistant_draft(page)).to_have_text("안녕하세요 반가워요!")
    shown = assistant_draft(page).text_content() or ""
    assert "�" not in shown and "옛" not in shown and "모름" not in shown, shown
    expect(avatar(page)).to_have_attribute("data-state", "answering")
    # done이면 읽기를 닫는다(5.3-6)
    s.push(done(7, "규칙 확인", "저장본"))
    expect(stored_messages(page)).to_have_count(2)
    expect(stored_messages(page).nth(1).locator(".message-text")).to_have_text("저장본")
    wait_until(lambda: s.flag("cancelled") or s.flag("aborted"), page, what="읽기 닫음")
    _expect_idle_after_end(page)


def test_w9_no_bytes_for_45_seconds_is_disconnect_and_keepalive_resets_it(page: Page, live_server):
    _open(page, live_server, stub=True, clock=True)
    page.clock.pause_at(T_PAUSE)
    s = HeldStream(page)
    _send_held(page, s, "감시 확인", clock=True)
    s.push(status(1, "thinking"))
    _settle(page, clock=True)
    expect(avatar(page)).to_have_attribute("data-state", "thinking")
    page.clock.run_for(44_000)
    page.wait_for_timeout(200)
    expect(avatar(page)).to_have_attribute("data-state", "thinking")
    s.push(": keepalive\n\n")  # 바이트가 오면 감시 시계를 다시 잰다(5.2 keepalive, W-9)
    _settle(page, clock=True)
    page.clock.run_for(44_000)
    page.wait_for_timeout(200)
    expect(avatar(page)).to_have_attribute("data-state", "thinking")
    page.clock.run_for(5_000)  # 49초 안에는 끊김으로 본다(감시 간격 여유)
    _expect_checking(page)


# ---- AC22-5 / 5.6 끊김 ----


def test_ac22_5_real_server_disconnect_then_saved_answer_appears(page: Page, live_server):
    # spec 14장 방법: 실제 응답을 받고 첫 묶음만 넘김. 서버는 끝까지 만들어 저장한다
    live_server.fake_llm.queue("끊겨도 저장된 답")

    def first_event_only(route) -> None:
        resp = route.fetch()
        body = resp.body().decode("utf-8")
        first = body.split("\n\n", 1)[0] + "\n\n"
        route.fulfill(
            status=200, headers={"Content-Type": "text/event-stream; charset=utf-8"}, body=first
        )

    _open(page, live_server)
    page.route(STREAM_GLOB, first_event_only)
    reqs = Requests(page)
    _send(page, "끊김 확인")
    _expect_checking(page)
    expect(stored_messages(page)).to_have_count(2, timeout=10_000)
    answer = stored_messages(page).nth(1)
    expect(answer.locator(".message-text")).to_have_text("끊겨도 저장된 답")
    expect(answer.locator("[data-testid=ai-badge]")).to_have_text(TEXT_AI_BADGE)
    expect(input_box(page)).to_have_value("")
    _expect_idle_after_end(page)
    expect(notice(page)).to_be_hidden()
    _expect_lists_reread(page, reqs, _stream_index(reqs) + 1)


def test_w8_recheck_schedule_skips_overlap_and_gives_up_after_65_seconds(page: Page, live_server):
    _open(page, live_server, stub=True, clock=True)
    page.clock.pause_at(T_PAUSE)
    s = HeldStream(page)
    reqs = Requests(page)
    fin = Finished(page)
    _send_held(page, s, "저장 안 될 문장", clock=True)
    s.push(status(1, "thinking") + status(2, "answering") + text(3, "중간"))
    _settle(page, clock=True)
    s.close()  # done도 error도 없이 몸통이 끝남(5.3-7)
    _settle(page, clock=True)
    _expect_checking(page)
    pat = messages_path(s.conversation_id)
    m = reqs.mark()

    page.clock.run_for(1_900)  # 1.9초
    page.wait_for_timeout(300)
    assert reqs.count(pat, since=m) == 0
    _tick(page, reqs, fin, pat, 200, m, 1)  # 2.1초

    held: list = []
    hold = {"on": True}
    page.route(pat, lambda r: held.append(r) if hold["on"] else r.continue_())
    page.clock.run_for(5_000)  # 7.1초: 둘째 읽기, 응답을 붙잡아 둠
    wait_until(lambda: len(held) == 1, page, what="둘째 읽기")
    page.clock.run_for(5_000)  # 12.1초: 앞 요청이 안 끝나 건너뜀
    page.wait_for_timeout(300)
    assert reqs.count(pat, since=m) == 2
    hold["on"] = False
    held[0].continue_()
    wait_until(lambda: fin.count(pat) >= reqs.count(pat), page, what="둘째 읽기 끝남")
    page.wait_for_timeout(100)

    want = 2
    for _ in range(9):  # 17.1초부터 57.1초까지
        want += 1
        _tick(page, reqs, fin, pat, 5_000, m, want)
    assert want == 11
    page.clock.run_for(4_800)  # 61.9초: 아직 포기하지 않음
    page.wait_for_timeout(200)
    expect(notice(page)).to_be_hidden()
    expect(avatar(page)).to_have_attribute("data-state", "checking")
    _tick(page, reqs, fin, pat, 200, m, 12)  # 62.1초: 마지막 읽기
    page.clock.run_for(3_000)  # 65.1초
    expect(notice(page)).to_have_text(TEXT["LLM_UNAVAILABLE"])
    expect(input_box(page)).to_have_value("저장 안 될 문장")
    _expect_idle_after_end(page)
    page.clock.run_for(10_000)
    page.wait_for_timeout(300)
    assert reqs.count(pat, since=m) == 12


def test_ac22_5_read_failure_then_recheck_finds_saved_answer_trimmed_and_failed_read_retried(
    page: Page, live_server
):
    _open(page, live_server, stub=True, clock=True)
    page.clock.pause_at(T_PAUSE)
    s = HeldStream(page)
    reqs = Requests(page)
    fin = Finished(page)
    _send_held(page, s, "  우유 사기 추가해줘  ", clock=True)
    s.push(status(1, "thinking"))
    _settle(page, clock=True)
    s.fail()  # reader.read() 실패(5.3-8)
    _settle(page, clock=True)
    _expect_checking(page)
    cid = s.conversation_id
    pat = messages_path(cid)
    m = reqs.mark()
    first = {"done": False}

    def fail_first(route) -> None:
        if not first["done"]:
            first["done"] = True
            fulfill_json_error(500, "INTERNAL_ERROR")(route)
        else:
            route.continue_()

    page.route(pat, fail_first)
    _tick(page, reqs, fin, pat, 2_100, m, 1)  # 첫 읽기 500: 다음 회차에 다시(5.6-6)
    expect(notice(page)).to_be_hidden()
    expect(avatar(page)).to_have_attribute("data-state", "checking")
    # 서버가 답을 저장함(공개 API로 같은 문장, 앞뒤 공백 없이)
    send_via_api(live_server, cid, "저장된 답", content="우유 사기 추가해줘")
    since = reqs.mark()
    _tick(page, reqs, fin, pat, 5_000, m, 2)
    expect(stored_messages(page)).to_have_count(2)
    answer = stored_messages(page).nth(1)
    expect(answer.locator(".message-text")).to_have_text("저장된 답")
    expect(answer.locator("[data-testid=ai-badge]")).to_have_text(TEXT_AI_BADGE)
    expect(input_box(page)).to_have_value("")
    expect(notice(page)).to_be_hidden()
    _expect_idle_after_end(page)
    _expect_lists_reread(page, reqs, since)


def test_ac22_5_recheck_ignores_known_message_and_other_text_then_gives_up(page: Page, live_server):
    # 5.6-3: knownIds에 없는 user 메시지이고 글자가 같고 뒤에 assistant가 있어야 저장 확인
    conv = api_create_conversation(live_server.url)
    send_via_api(live_server, conv, "예전 답", content="같은 문장")
    _open(page, live_server, stub=True, clock=True, new=False)
    select_conversation(page, conv)
    expect(stored_messages(page)).to_have_count(2)
    page.clock.pause_at(T_PAUSE)
    s = HeldStream(page)
    reqs = Requests(page)
    fin = Finished(page)
    _send_held(page, s, "같은 문장", clock=True)
    s.push(status(1, "thinking"))
    _settle(page, clock=True)
    s.close()
    _settle(page, clock=True)
    _expect_checking(page)
    send_via_api(live_server, conv, "다른 답", content="다른 문장")  # 새 메시지지만 글자가 다름
    pat = messages_path(conv)
    m = reqs.mark()
    _tick(page, reqs, fin, pat, 2_100, m, 1)
    for want in range(2, 14):  # 7.1초부터 62.1초까지
        _tick(page, reqs, fin, pat, 5_000, m, want)
    expect(avatar(page)).to_have_attribute("data-state", "checking")
    page.clock.run_for(3_000)  # 65.1초
    expect(notice(page)).to_have_text(TEXT["LLM_UNAVAILABLE"])
    expect(input_box(page)).to_have_value("같은 문장")
    _expect_idle_after_end(page)


def test_ac22_5_recheck_works_when_conversation_is_created_by_this_send(page: Page, live_server):
    # PR 질문 6: 대화를 이 보내기에서 만들면 knownIds가 비어 있다(5.1-2·3)
    _open(page, live_server, stub=True, clock=True, new=False)
    page.clock.pause_at(T_PAUSE)
    s = HeldStream(page)
    reqs = Requests(page)
    fin = Finished(page)
    _send_held(page, s, "첫 대화 문장", clock=True)
    s.close()
    _settle(page, clock=True)
    _expect_checking(page)
    cid = s.conversation_id
    assert [c["id"] for c in api_conversations(live_server.url)] == [cid]
    send_via_api(live_server, cid, "첫 답", content="첫 대화 문장")
    pat = messages_path(cid)
    m = reqs.mark()
    _tick(page, reqs, fin, pat, 2_100, m, 1)
    expect(stored_messages(page)).to_have_count(2)
    expect(stored_messages(page).nth(1).locator(".message-text")).to_have_text("첫 답")
    expect(input_box(page)).to_have_value("")
    _expect_idle_after_end(page)


def test_ac22_5_locked_while_checking(page: Page, live_server):
    _open(page, live_server, stub=True)
    s = HeldStream(page)
    _send_held(page, s, "확인 중 잠금")
    s.close()
    _expect_checking(page)
    input_box(page).focus()
    page.keyboard.press("Enter")
    page.keyboard.type("더")
    page.wait_for_timeout(300)
    assert s.calls == 1
    expect(input_box(page)).to_have_value("확인 중 잠금")
    _expect_checking(page)


def test_spec_5_6_401_while_checking_returns_to_id_dialog(page: Page, live_server):
    _open(page, live_server, stub=True)
    s = HeldStream(page)
    _send_held(page, s, "확인 중 401")
    s.close()
    _expect_checking(page)
    page.route(messages_path(s.conversation_id), fulfill_json_error(401, "UNAUTHORIZED"))
    expect(id_dialog(page)).to_be_visible(timeout=8_000)


def test_spec_5_6_user_change_stops_checking(page: Page, live_server):
    _open(page, live_server, stub=True, clock=True)
    s = HeldStream(page)
    reqs = Requests(page)
    _send_held(page, s, "바꾸기 전 문장")
    s.close()
    _expect_checking(page)
    pat = messages_path(s.conversation_id)
    change_user(page, "bob")
    expect(page.locator("#user-id-label")).to_contain_text("bob")
    m = reqs.mark()
    page.clock.pause_at(T_PAUSE)
    for _ in range(15):
        page.clock.run_for(5_000)
        page.wait_for_timeout(80)
    assert reqs.count(pat, since=m) == 0, reqs.since(m)
    expect(notice(page)).to_be_hidden()
    expect(avatar(page)).to_have_attribute("data-state", "idle")
    expect(typing(page)).to_be_hidden()


def test_spec_5_3_10_user_change_aborts_stream_and_draws_nothing(page: Page, live_server):
    _open(page, live_server, stub=True)
    s = HeldStream(page)
    reqs = Requests(page)
    _send_held(page, s, "앨리스 문장")
    s.push(status(1, "thinking") + status(2, "answering") + text(3, "앨리스 초안"))
    expect(assistant_draft(page)).to_have_text("앨리스 초안")
    pat = messages_path(s.conversation_id)
    change_user(page, "bob")
    expect(page.locator("#user-id-label")).to_contain_text("bob")
    wait_until(lambda: s.flag("aborted"), page, what="스트림 끊음(AbortController)")
    m = reqs.mark()
    page.wait_for_timeout(3000)  # 끊김 확인(2초)으로 넘어가지 않는다
    expect(drafts(page)).to_have_count(0)
    expect(page.get_by_text("앨리스 초안")).to_have_count(0)
    expect(page.get_by_text("앨리스 문장")).to_have_count(0)
    expect(notice(page)).to_be_hidden()
    expect(avatar(page)).to_have_attribute("data-state", "idle")
    expect(typing(page)).to_be_hidden()
    assert reqs.count(pat, since=m) == 0


# ---- W-22 / 10.2 (라) 초안은 보낸 대화에 묶임 ----


def _two_conversations_with_held_send(
    page: Page, live_server, gate: threading.Event
) -> tuple[str, str]:
    conv_b = api_create_conversation(live_server.url, "B 대화")
    send_via_api(live_server, conv_b, "B 답", content="B 질문")
    live_server.fake_llm.extend(
        [
            FakeStep(
                response=LlmResponse(text="A 답"),
                deltas=HeldDeltas([LlmDelta("text", "A 초안")], gate),
            )
        ]
    )
    _open(page, live_server)
    current = page.locator('#conversation-list li.conversation[aria-current="true"]')
    expect(current).not_to_have_attribute("data-id", conv_b)
    conv_a = current.get_attribute("data-id")
    assert conv_a and conv_a != conv_b
    _send(page, "A 질문")
    expect(assistant_draft(page)).to_have_text("A 초안")
    return conv_a, conv_b


def test_w22_drafts_stay_with_their_conversation(page: Page, live_server):
    gate = threading.Event()
    try:
        conv_a, conv_b = _two_conversations_with_held_send(page, live_server, gate)
        select_conversation(page, conv_b)
        expect(stored_messages(page)).to_have_count(2)
        expect(stored_messages(page).nth(1).locator(".message-text")).to_have_text("B 답")
        expect(user_draft(page)).to_be_hidden()
        expect(assistant_draft(page)).to_be_hidden()
        select_conversation(page, conv_a)
        expect(user_draft(page)).to_be_visible()
        expect(user_draft(page)).to_have_text("A 질문")
        expect(assistant_draft(page)).to_be_visible()
        expect(assistant_draft(page)).to_have_text("A 초안")
    finally:
        gate.set()
    expect(stored_messages(page)).to_have_count(2)
    expect(stored_messages(page).nth(1).locator(".message-text")).to_have_text("A 답")
    _expect_idle_after_end(page, focus=False)


def test_race_d_done_after_switch_is_not_appended_but_lists_reread(page: Page, live_server):
    gate = threading.Event()
    reqs = Requests(page)
    try:
        conv_a, conv_b = _two_conversations_with_held_send(page, live_server, gate)
        select_conversation(page, conv_b)
        expect(stored_messages(page)).to_have_count(2)
        m = reqs.mark()
    finally:
        gate.set()
    expect(avatar(page)).to_have_attribute("data-state", "idle")
    _expect_lists_reread(page, reqs, m)
    page.wait_for_timeout(300)
    expect(stored_messages(page)).to_have_count(2)
    expect(stored_messages(page).nth(0).locator(".message-text")).to_have_text("B 질문")
    expect(stored_messages(page).nth(1).locator(".message-text")).to_have_text("B 답")
    expect(page.get_by_text("A 답")).to_have_count(0)
    expect(drafts(page)).to_have_count(0)
    select_conversation(page, conv_a)
    expect(stored_messages(page)).to_have_count(2)
    expect(stored_messages(page).nth(1).locator(".message-text")).to_have_text("A 답")


# ---- 5.2 따라 내려가기 (PR 질문 3) ----

SCROLLERS = """() => {
  const out = [];
  let e = document.getElementById('message-list');
  while (e && e !== document.body) {
    const cs = getComputedStyle(e);
    if (/(auto|scroll)/.test(cs.overflowY) && e.scrollHeight > e.clientHeight) out.push(e);
    e = e.parentElement;
  }
  const d = document.scrollingElement;
  if (!out.length && d && d.scrollHeight > d.clientHeight) out.push(d);
  return out;
}"""

# 초안 끝이 자기를 감싼 스크롤 칸들 안에 보이는가(창 전체 스크롤은 배치 몫이라 보지 않음)
DRAFT_END_SHOWN = """() => {
  const d = document.querySelector('#stream-list li.draft.draft-assistant');
  if (!d) return 'no draft';
  const r = d.getBoundingClientRect();
  let e = d.parentElement;
  while (e && e !== document.body) {
    const cs = getComputedStyle(e);
    if (/(auto|scroll|hidden)/.test(cs.overflowY)) {
      const b = e.getBoundingClientRect().bottom;
      if (r.bottom > b + 2) return 'below ' + (e.id || e.className) + ' ' + r.bottom + ' > ' + b;
    }
    e = e.parentElement;
  }
  return 'ok';
}"""


LAYOUT = """() => {
  const box = (sel) => {
    const e = document.querySelector(sel);
    if (!e) return null;
    const r = e.getBoundingClientRect(); const cs = getComputedStyle(e);
    return { top: Math.round(r.top), bottom: Math.round(r.bottom), oy: cs.overflowY,
             st: Math.round(e.scrollTop), sh: e.scrollHeight, ch: e.clientHeight };
  };
  return { win: [window.innerHeight, Math.round(window.scrollY),
                 document.scrollingElement.scrollHeight],
           list: box('#message-list'), stream: box('#stream-list'),
           draft: box('#stream-list li.draft.draft-assistant'), composer: box('#composer') };
}"""


def test_spec_5_2_draft_follows_only_when_at_bottom(page: Page, live_server):
    page.set_viewport_size({"width": 1280, "height": 900})
    conv = api_create_conversation(live_server.url)
    for i in range(12):
        send_via_api(
            live_server, conv, f"답 {i} " + "길게 " * 40, content=f"질문 {i} " + "길게 " * 40
        )
    _open(page, live_server, stub=True, new=False)
    select_conversation(page, conv)
    expect(stored_messages(page)).to_have_count(24)
    page.evaluate(
        f"() => {{ for (const e of ({SCROLLERS})()) e.scrollTop = e.scrollHeight;"
        " window.scrollTo(0, document.body.scrollHeight); }"
    )
    s = HeldStream(page)
    _send_held(page, s, "길게 답해줘")
    s.push(status(1, "thinking") + status(2, "answering"))
    seq = 3
    for _ in range(12):
        s.push(text(seq, "한 줄 더 길게 쓰는 답의 조각이에요. " * 3 + "\n"))
        seq += 1
        _settle(page)
    page.wait_for_timeout(300)
    assert page.evaluate(DRAFT_END_SHOWN) == "ok", page.evaluate(LAYOUT)
    # 메시지 목록을 위로 올려 읽는 중이면 초안이 자라도 끌어내리지 않는다
    tops = page.evaluate(
        f"() => {{ const xs = ({SCROLLERS})(); for (const e of xs) e.scrollTop = 0;"
        " return xs.map((e) => e.scrollTop); }"
    )
    assert tops, "메시지 목록이 스크롤되지 않는다(준비 부족)"
    for _ in range(6):
        s.push(text(seq, "위로 올린 뒤 온 조각이에요. " * 3 + "\n"))
        seq += 1
        _settle(page)
    page.wait_for_timeout(300)
    after = page.evaluate(f"() => ({SCROLLERS})().map((e) => e.scrollTop)")
    assert after == tops, (tops, after, page.evaluate(LAYOUT))
    s.push(done(seq, "길게 답해줘", "저장된 긴 답"))
    expect(stored_messages(page)).to_have_count(26)


# ---- W-7 승인 다시 읽기, W-23 승인 상태는 그 동안만 ----


def test_w7_w23_approval_phase_then_idle_and_approval_area_reread(page: Page, live_server):
    todo_id = seed_todo(live_server, "보고서")
    live_server.fake_llm.queue(
        LlmResponse(
            text=None,
            tool_calls=[ToolCall(id="call-1", name="delete_todo", arguments={"todo_id": todo_id})],
        ),
        "지우려면 승인이 필요해요.",
    )
    _open(page, live_server)
    expect(approval_area(page)).to_be_hidden()
    page.evaluate(RECORD_RAW)
    _send(page, "보고서 지워줘")
    expect(stored_messages(page)).to_have_count(2)
    expect(avatar(page)).to_have_attribute("data-state", "idle")
    rec = page.evaluate(READ_RAW)
    states = squeeze(rec["states"])
    assert "approval" in states and states[-1] == "idle", rec
    expect(approval_area(page)).to_be_visible()
    expect(approval_rows(page)).to_have_count(1)
