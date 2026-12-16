"""QA 인수 테스트: KAN-56 PR 12b 통화 기록 화면 (`AC27-7` 화면 부분).

기준: spec `docs/specs/KAN-56/spec.md` 9.3(통화 기록), 9.4(상태 문구), 9.6(경합 꼴),
9.7(선택자), 9.8(문구), 5.3·5.4(목록·한 건 응답, 열람 기록), 6.6(30일 지우기), 16장 12b 행.
기획서 `AC27-7`("통화 기록은 본인만 볼 수 있고, 볼 때마다 열람 기록이 남는다", 30일 뒤
받아쓰기·요약 지움), 정책서 POL-62, 8장 화면 문구. 리드 결정 D-12 ①: 기록 창은 5.4 상세
응답에 있는 다섯 칸(phone, callee, purpose, share, caller)만 보인다.

선택자는 spec 9.7 표와 PR #72 "QA에 넘길 것"의 선택자 표만 쓴다. 준비는 공개 API·FakeLlm·연습
어댑터, 진행은 `container.calls.run_due()`, 지우기는 `container.calls.purge()`. 애플리케이션
코드와 Dev 화면 테스트는 읽지 않았다. CI `ui` 작업으로 판정한다.
"""

from __future__ import annotations

import contextlib
import re

import pytest
from playwright.sync_api import Page, Route, expect

from tests.ui.ac6_helpers import api, open_with_stored_id, show_view
from tests.ui.kan48_6b_helpers import open_records
from tests.ui.qa_kan42_helpers import change_user
from tests.ui.qa_kan56_12a_helpers import (
    SPEAKERS,
    TEXT_CALLER_EMPTY,
    TEXT_PRACTICE_BADGE,
    TEXT_SHARE_NONE,
    Gate,
    Traffic,
    ask,
    call_path,
    decide,
    error_body,
    fulfill,
    list_item,
    run_calls,
    start_call,
    wait_until,
)
from tests.ui.qa_kan56_12b_helpers import (
    DETAIL_URL,
    DIALOG_FIELDS,
    DIALOG_NAMES,
    LABEL_CLOSE_DIALOG,
    TEXT_CALL_NOT_FOUND,
    TEXT_CONTENT_DELETED,
    TEXT_INTERNAL_ERROR,
    TEXT_MORE,
    TEXT_RECORDS_DESC,
    TEXT_RECORDS_EMPTY,
    TEXT_RECORDS_TITLE,
    access_logs,
    blank_or_hidden,
    call_section,
    close_dialog,
    content_deleted,
    dialog,
    dialog_field,
    dialog_line_items,
    dialog_lines,
    dialog_summary,
    dialog_title,
    empty,
    is_records_list,
    more,
    numbers_outside_phone_field,
    open_button,
    phone_field_count,
    query,
    records_notice,
    repo_call,
    row,
    row_ids,
    row_text,
    rows,
    status_text,
)

pytestmark = pytest.mark.ui

TIME_NOON = "12월 12일 오후 12:00"  # spec 9.3 예시 꼴, FixedClock 12:00 KST에 건 통화


def _ended_call(live_server, user: str = "alice", **overrides) -> tuple[str, str]:
    """요청 → API 허용 → 각본 `answer` 11초 → `ENDED`·`COMPLETED`. (대화 id, 통화 id)."""
    conversation_id, call_id = start_call(live_server, user, **overrides)
    run_calls(live_server, 11)
    call, _ = repo_call(live_server, call_id, user)
    assert getattr(call.status, "value", call.status) == "ENDED", call
    return conversation_id, call_id


def _open(page: Page, live_server, user: str = "alice") -> Traffic:
    traffic = Traffic(page)
    open_with_stored_id(page, live_server.url, user)
    return traffic


def _records_gets(traffic: Traffic, since: int = 0) -> list[tuple[str, str | None]]:
    return [(u, h) for m, u, h in traffic.items[since:] if m == "GET" and is_records_list(u)]


def _detail_gets(traffic: Traffic, call_id: str, since: int = 0) -> list[str]:
    path = call_path(call_id)
    return [u for m, u, _ in traffic.items[since:] if m == "GET" and path.search(u)]


def _open_records_and_wait(page: Page, traffic: Traffic) -> None:
    mark = traffic.mark()
    open_records(page)
    wait_until(lambda: len(_records_gets(traffic, mark)) >= 1, page, what="기록 목록 GET")
    page.wait_for_timeout(300)


def _release(gate: Gate, payload: dict | None = None) -> None:
    """붙잡은 첫 요청을 놓는다. 화면이 그 요청을 이미 끊었으면 놓을 것이 없다."""
    with contextlib.suppress(Exception):
        gate.release(0, payload)


def _open_dialog(page: Page, call_id: str) -> None:
    open_button(page, call_id).click()
    expect(dialog(page)).to_be_visible()


def _expect_dialog_matches_server(page: Page, live_server, call_id: str, user="alice") -> None:
    call, lines = repo_call(live_server, call_id, user)
    assert lines, "서버 줄이 없다"
    expect(dialog_lines(page)).to_have_count(len(lines))
    items = dialog_line_items(page)
    for (speaker, text), (_, want_speaker, want_text) in zip(items, lines, strict=True):
        assert speaker == want_speaker, items
        assert SPEAKERS[want_speaker] in text and want_text in text, (text, want_text)
    assert call.summary
    expect(dialog_summary(page)).to_have_text(call.summary)
    expect(content_deleted(page)).to_be_hidden()


# ---- 9.3 절 자리·제목·설명·빈 목록 ----


def test_ac27_7_section_after_reminders_with_title_and_description(page: Page, live_server_calling):
    """9.3: 기록 보기(`#view-records`) 안 `#call-section`이 리마인더 절(`#reminder-section`) 바로
    다음 절. 제목 "통화 기록"(`#call-records-title`), 설명 문장, `#call-records-notice`는
    `role="alert"`."""
    traffic = _open(page, live_server_calling)
    _open_records_and_wait(page, traffic)
    section = call_section(page)
    expect(section).to_be_visible()
    ids = page.evaluate(
        """() => Array.from(document.querySelectorAll('#view-records section[id]'))
            .filter(s => !s.parentElement.closest('#view-records section'))
            .map(s => s.id)"""
    )
    assert "reminder-section" in ids and "call-section" in ids, ids
    assert ids.index("call-section") == ids.index("reminder-section") + 1, ids
    expect(page.locator("#call-records-title")).to_have_text(TEXT_RECORDS_TITLE)
    expect(section.get_by_text(TEXT_RECORDS_DESC, exact=True)).to_be_visible()
    expect(records_notice(page)).to_have_attribute("role", "alert")


def test_ac27_7_no_calls_shows_empty_text_and_no_more(page: Page, live_server_calling):
    """9.3: 통화가 없으면 `#call-empty` "아직 건 통화가 없어요.", 줄 없음, "더 보기" 숨김."""
    traffic = _open(page, live_server_calling)
    _open_records_and_wait(page, traffic)
    expect(empty(page)).to_be_visible()
    expect(empty(page)).to_have_text(TEXT_RECORDS_EMPTY)
    expect(rows(page)).to_have_count(0)
    expect(more(page)).to_be_hidden()


def test_ac27_7_request_never_placed_is_not_listed(page: Page, live_server_calling):
    """5.3: 걸기 시작한 통화만 목록에 있다. 거부한 요청(`DENIED`, `placed_at` 없음)은 줄이 없다."""
    _, approval = ask(live_server_calling)
    decide(live_server_calling, approval["id"], "DENY")
    traffic = _open(page, live_server_calling)
    _open_records_and_wait(page, traffic)
    expect(rows(page)).to_have_count(0)
    expect(empty(page)).to_have_text(TEXT_RECORDS_EMPTY)


# ---- 9.3 줄 ----


def test_ac27_7_row_shows_badge_text_kst_time_and_no_number(page: Page, live_server_calling):
    """9.3·POL-62: 끝난 통화 한 줄 — `data-call-id` = 통화 id, "연습 통화" 배지,
    "정비소 · 문의 · 끝남 · 통화를 마쳤어요.", 시각 "12월 12일 오후 12:00"(한국 시간).
    목록 줄과 기록 보기 어디에도 번호 꼴이 없고, 목록을 읽어도 열람 기록은 0줄(5.3)."""
    _, call_id = _ended_call(live_server_calling)
    traffic = _open(page, live_server_calling)
    _open_records_and_wait(page, traffic)
    gets = _records_gets(traffic)
    assert gets and all(h == "alice" for _, h in gets), gets

    expect(rows(page)).to_have_count(1)
    r = row(page, call_id)
    expect(r).to_have_count(1)
    expect(r.locator(".call-practice-badge")).to_have_text(TEXT_PRACTICE_BADGE)
    expect(r.locator(".call-what")).to_have_text(
        row_text("정비소", "INQUIRY", "ENDED", "COMPLETED")
    )
    expect(r.locator(".call-time")).to_have_text(TIME_NOON)
    expect(open_button(page, call_id)).to_contain_text("정비소 · 문의 · 끝남 · 통화를 마쳤어요.")
    expect(empty(page)).to_be_hidden()
    expect(more(page)).to_be_hidden()

    assert numbers_outside_phone_field(page) == []
    assert phone_field_count(page, "010-1234-5678") == 0  # 창을 열기 전에는 번호가 화면에 없다
    assert _detail_gets(traffic, call_id) == []
    assert access_logs(live_server_calling, call_id) == 0


def test_ac27_7_row_status_text_per_state_and_purpose(page: Page, live_server_calling):
    """9.3 "{상대 이름} · {용건 이름} · {상태 문구}": 상태 문구는 9.4 표(진행 셋, 끝남은 9.8 끝난
    까닭 아홉), 용건 이름은 9.8 표. 줄 순서는 응답 순서 그대로. 시각은 한국 시간(UTC 16:00 →
    다음 날 오전 1시, 09:30 → 오후 6시 30분). 응답은 `route.fulfill`로 정했다."""
    states = [("DIALING", None), ("IN_PROGRESS", None), ("TAKEN_OVER", None)] + [
        ("ENDED", r)
        for r in [
            "COMPLETED",
            "CALLEE_DECLINED_AI",
            "TIME_LIMIT",
            "HUNG_UP",
            "PLACE_FAILED",
            "DIAL_TIMEOUT",
            "POLICY_STOP",
            "DISABLED",
            "ADAPTER_ERROR",
        ]
    ]
    purposes = ["INQUIRY", "RESERVATION", "CONFIRMATION"]
    items = []
    for i, (st, reason) in enumerate(states):
        items.append(
            list_item(
                f"qa-row-{i}",
                st,
                callee=f"QA상대{i}",
                purpose=purposes[i % 3],
                end_reason=reason,
                ended_at="2026-12-12T03:00:11Z" if st == "ENDED" else None,
            )
        )
    items.append(list_item("qa-row-kst-1", "ENDED", callee="QA새벽", end_reason="COMPLETED"))
    items[-1]["placed_at"] = "2026-12-11T16:00:00Z"
    items.append(list_item("qa-row-kst-2", "ENDED", callee="QA저녁", end_reason="COMPLETED"))
    items[-1]["placed_at"] = "2026-12-12T09:30:00Z"

    def handler(route: Route) -> None:
        fulfill(route, {"items": items, "next_cursor": None})

    page.route(is_records_list, handler)
    traffic = _open(page, live_server_calling)
    _open_records_and_wait(page, traffic)

    assert row_ids(page) == [x["id"] for x in items]
    for i, (st, reason) in enumerate(states):
        r = row(page, f"qa-row-{i}")
        expect(r.locator(".call-what")).to_have_text(
            row_text(f"QA상대{i}", purposes[i % 3], st, reason)
        )
        expect(r.locator(".call-practice-badge")).to_have_text(TEXT_PRACTICE_BADGE)
        expect(r.locator(".call-time")).to_have_text(TIME_NOON)
    expect(row(page, "qa-row-kst-1").locator(".call-time")).to_have_text(
        re.compile(r"^12월 12일 오전 0?1:00$")
    )
    expect(row(page, "qa-row-kst-2").locator(".call-time")).to_have_text(
        re.compile(r"^12월 12일 오후 0?6:30$")
    )
    assert status_text("TAKEN_OVER") in row(page, "qa-row-2").inner_text()


def test_ac27_7_rows_newest_first_and_reread_on_each_open(page: Page, live_server_calling):
    """9.3 "기록 보기를 열 때 목록을 다시 읽는다", 5.3 `placed_at` 내림차순: 첫 통화(정비소)만
    있을 때 열고, 대화 보기로 갔다가 둘째 통화(치과)가 끝난 뒤 다시 열면 목록을 다시 읽어 치과가
    맨 위. 열 때마다 목록 GET이 처음부터(커서 없음)."""
    _, first = _ended_call(live_server_calling)
    traffic = _open(page, live_server_calling)
    _open_records_and_wait(page, traffic)
    assert row_ids(page) == [first]

    show_view(page, "대화")
    _, second = _ended_call(
        live_server_calling, callee_name="치과", purpose="RESERVATION", task="진료 예약"
    )
    mark = traffic.mark()
    _open_records_and_wait(page, traffic)
    gets = _records_gets(traffic, mark)
    assert len(gets) == 1, gets
    assert "cursor" not in query(gets[0][0]), gets
    wait_until(lambda: row_ids(page) == [second, first], page, what="새 통화가 맨 위")
    expect(row(page, second).locator(".call-what")).to_have_text(
        row_text("치과", "RESERVATION", "ENDED", "COMPLETED")
    )


def test_ac27_7_more_appends_next_page_and_reopen_starts_over(page: Page, live_server_calling):
    """9.3 `#call-more` "더 보기"(`next_cursor`가 있을 때): 누르면 그 커서로 다음 쪽을 읽어 줄 뒤에
    붙이고, 커서가 없으면 숨는다. 기록 보기를 다시 열면 처음부터 읽는다. 응답은 `route.fulfill`."""
    page1 = [
        list_item(f"qa-p1-{i}", "ENDED", callee=f"QA첫쪽{i}", end_reason="COMPLETED")
        for i in range(20)
    ]
    page2 = [
        list_item(f"qa-p2-{i}", "ENDED", callee=f"QA둘째{i}", end_reason="HUNG_UP")
        for i in range(2)
    ]
    gate = Gate(page, is_records_list)
    gate.fulfill_next({"items": page1, "next_cursor": "QA-CURSOR-1"})
    gate.fulfill_next({"items": page2, "next_cursor": None})
    gate.fulfill_next({"items": page1, "next_cursor": "QA-CURSOR-1"})

    traffic = _open(page, live_server_calling)
    _open_records_and_wait(page, traffic)
    expect(rows(page)).to_have_count(20)
    expect(more(page)).to_be_visible()
    expect(more(page)).to_have_text(TEXT_MORE)
    assert "cursor" not in query(gate.requests[0]), gate.requests

    more(page).click()
    expect(rows(page)).to_have_count(22)
    assert query(gate.requests[1]).get("cursor") == ["QA-CURSOR-1"], gate.requests
    assert row_ids(page) == [x["id"] for x in page1 + page2]
    expect(more(page)).to_be_hidden()

    show_view(page, "대화")
    _open_records_and_wait(page, traffic)
    assert "cursor" not in query(gate.requests[2]), gate.requests
    wait_until(lambda: rows(page).count() == 20, page, what="처음 쪽만 다시")
    assert row_ids(page) == [x["id"] for x in page1]
    expect(more(page)).to_be_visible()


# ---- 9.3 기록 창 ----


def test_ac27_7_dialog_shows_five_fields_lines_and_summary(page: Page, live_server_calling):
    """9.3·D-12 ①: 줄을 누르면 `dialog#call-dialog`, 제목 "정비소 통화", `dl.call-card`는 5.4 응답에
    있는 다섯 칸(번호·상대·용건·정보·내 이름, 9.1 순서와 dt 이름)만, 받아쓰기 줄 = 서버 줄(말한 이·
    글자, 순서), 요약 = 서버 요약, 지운 안내 없음. 상세 GET은 한 번, 열람 기록 +1."""
    _, call_id = _ended_call(live_server_calling)
    traffic = _open(page, live_server_calling)
    _open_records_and_wait(page, traffic)
    assert access_logs(live_server_calling, call_id) == 0

    mark = traffic.mark()
    _open_dialog(page, call_id)
    expect(page.locator("#call-dialog-title")).to_have_text(dialog_title("정비소"))
    dl = page.locator("#call-dialog dl.call-card")
    expect(dl).to_have_count(1)
    fields = dl.locator("dd").evaluate_all("els => els.map(e => e.dataset.field)")
    assert fields == DIALOG_FIELDS, fields
    assert [t.strip() for t in dl.locator("dt").all_inner_texts()] == DIALOG_NAMES
    expect(dialog_field(page, "phone")).to_have_text("010-1234-5678")
    expect(dialog_field(page, "callee")).to_have_text("정비소")
    expect(dialog_field(page, "purpose")).to_have_text("문의 · 수리 끝났는지 묻기")
    expect(dialog_field(page, "share")).to_have_text("차량 번호: 12가3456")
    expect(dialog_field(page, "caller")).to_have_text(TEXT_CALLER_EMPTY)
    _expect_dialog_matches_server(page, live_server_calling, call_id)

    page.wait_for_timeout(500)
    gets = _detail_gets(traffic, call_id, mark)
    assert len(gets) == 1, gets
    assert access_logs(live_server_calling, call_id) == 1


def test_ac27_7_dialog_taken_over_call_with_caller_and_no_share(page: Page, live_server_calling):
    """9.3: 내가 받은 뒤 끊은 통화 — 줄 "치과 · 예약 · 끝남 · 사용자가 끊었어요.", 창의 칸은 내 이름
    "홍길동", 정보 없음 "없음", 서울 번호 표시 형식, 받아쓰기에 안내(`SYSTEM`) 줄, 요약 = 서버."""
    _, call_id = start_call(
        live_server_calling,
        phone_number="0212345678",
        callee_name="치과",
        purpose="RESERVATION",
        task="진료 예약",
        share=None,
        caller_name="홍길동",
    )
    with api(live_server_calling.url) as c:
        assert c.post(f"/v1/calls/{call_id}/takeover").status_code == 200
        live_server_calling.clock.advance(seconds=2)
        assert c.post(f"/v1/calls/{call_id}/hangup").status_code == 200
    traffic = _open(page, live_server_calling)
    _open_records_and_wait(page, traffic)
    expect(row(page, call_id).locator(".call-what")).to_have_text(
        row_text("치과", "RESERVATION", "ENDED", "HUNG_UP")
    )
    _open_dialog(page, call_id)
    expect(page.locator("#call-dialog-title")).to_have_text(dialog_title("치과"))
    expect(dialog_field(page, "phone")).to_have_text("02-1234-5678")
    expect(dialog_field(page, "purpose")).to_have_text("예약 · 진료 예약")
    expect(dialog_field(page, "share")).to_have_text(TEXT_SHARE_NONE)
    expect(dialog_field(page, "caller")).to_have_text("홍길동")
    _expect_dialog_matches_server(page, live_server_calling, call_id)
    assert any(sp == "SYSTEM" for sp, _ in dialog_line_items(page))


def test_ac27_7_phone_number_only_in_dialog_phone_field(page: Page, live_server_calling):
    """POL-62·리드 확인: 번호는 기록 창의 `dd[data-field=phone]` 한 곳에만 보인다. 목록 줄·창 제목·
    받아쓰기·요약 어디에도 번호 꼴(표시 형식·숫자만)이 없다."""
    _, call_id = _ended_call(live_server_calling)
    traffic = _open(page, live_server_calling)
    _open_records_and_wait(page, traffic)
    assert numbers_outside_phone_field(page) == []
    _open_dialog(page, call_id)
    expect(dialog_field(page, "phone")).to_have_text("010-1234-5678")
    assert phone_field_count(page, "010-1234-5678") == 1
    assert numbers_outside_phone_field(page) == []
    assert "01012345678" not in page.locator("#view-records").inner_text()
    assert "010-1234-5678" not in rows(page).first.inner_text()


def test_ac27_7_every_open_reads_once_and_logs_once_list_logs_none(page: Page, live_server_calling):
    """5.4·9.3 "창은 GET /v1/calls/{id}를 한 번 부른다(열람 기록 한 줄)", 5.3 목록은 열람 기록 없음:
    창 열기 두 번 → 상세 GET 두 번, 열람 기록 2줄. 기록 보기를 두 번 다시 열어 목록을 읽어도 +0."""
    _, call_id = _ended_call(live_server_calling)
    traffic = _open(page, live_server_calling)
    _open_records_and_wait(page, traffic)
    mark = traffic.mark()

    _open_dialog(page, call_id)
    close_dialog(page).click()
    expect(dialog(page)).to_be_hidden()
    _open_dialog(page, call_id)
    page.wait_for_timeout(500)
    assert len(_detail_gets(traffic, call_id, mark)) == 2
    assert access_logs(live_server_calling, call_id) == 2

    for _ in range(2):
        show_view(page, "대화")
        _open_records_and_wait(page, traffic)
    assert access_logs(live_server_calling, call_id) == 2


def test_ac27_7_close_button_and_escape_close_dialog(page: Page, live_server_calling):
    """9.3 `#close-call-dialog`(`aria-label="통화 기록 닫기"`)로 닫힌다. 기존 `side-dialog` 꼴
    (KAN-42 spec: `show()`로 연 대화 상자는 화면이 Esc를 받아 닫음)대로 Esc로도 닫힌다."""
    _, call_id = _ended_call(live_server_calling)
    traffic = _open(page, live_server_calling)
    _open_records_and_wait(page, traffic)
    _open_dialog(page, call_id)
    expect(close_dialog(page)).to_have_attribute("aria-label", LABEL_CLOSE_DIALOG)
    page.get_by_role("button", name=LABEL_CLOSE_DIALOG, exact=True).click()
    expect(dialog(page)).to_be_hidden()

    _open_dialog(page, call_id)
    page.keyboard.press("Escape")
    expect(dialog(page)).to_be_hidden()


def test_ac27_7_dialog_closes_when_leaving_records_view(page: Page, live_server_calling):
    """리드 확인(9.3 해석): 창을 연 채 대화 보기로 가면 닫히고, 기록 보기로 돌아와도 닫힌 채."""
    _, call_id = _ended_call(live_server_calling)
    traffic = _open(page, live_server_calling)
    _open_records_and_wait(page, traffic)
    _open_dialog(page, call_id)
    show_view(page, "대화")
    expect(dialog(page)).to_be_hidden()
    _open_records_and_wait(page, traffic)
    expect(dialog(page)).to_be_hidden()


def test_ac27_7_other_user_sees_only_own_rows_and_switch_closes_dialog(
    page: Page, live_server_calling
):
    """`AC27-7` "본인만 볼 수 있다"·9.5 사용자 바꿈: alice는 alice 통화만, 창을 연 채 bob으로 바꾸면
    창이 닫히고(KAN-48 W-4 대화 보기로), bob 기록 보기에는 bob 통화(치과)만 있다. alice 줄은
    DOM에도 남지 않는다."""
    _, bob_call = _ended_call(
        live_server_calling, "bob", phone_number="0212345678", callee_name="치과"
    )
    _, alice_call = _ended_call(live_server_calling)
    traffic = _open(page, live_server_calling)
    _open_records_and_wait(page, traffic)
    assert row_ids(page) == [alice_call]
    _open_dialog(page, alice_call)

    change_user(page, "bob")
    expect(dialog(page)).to_be_hidden()
    mark = traffic.mark()
    _open_records_and_wait(page, traffic)
    gets = _records_gets(traffic, mark)
    assert gets and all(h == "bob" for _, h in gets), gets
    wait_until(lambda: row_ids(page) == [bob_call], page, what="bob 줄만")
    expect(row(page, alice_call)).to_have_count(0)
    _open_dialog(page, bob_call)
    expect(dialog_field(page, "phone")).to_have_text("02-1234-5678")
    assert "010-1234-5678" not in page.locator("#call-dialog").inner_text()
    assert access_logs(live_server_calling, alice_call) == 1
    assert access_logs(live_server_calling, bob_call) == 1


@pytest.mark.parametrize(
    ("code", "status", "text"),
    [("CALL_NOT_FOUND", 404, TEXT_CALL_NOT_FOUND), ("INTERNAL_ERROR", 500, TEXT_INTERNAL_ERROR)],
)
def test_ac27_7_detail_failure_shows_notice_and_no_dialog(
    page: Page, live_server_calling, code: str, status: int, text: str
):
    """리드 확인(9.3 해석): 상세 GET이 실패하면 `#call-records-notice`(`role="alert"`)에 정책서 8장
    문구를 보이고 창은 열지 않는다. 서버에 닿지 않았으니 열람 기록 0."""
    _, call_id = _ended_call(live_server_calling)

    def handler(route: Route) -> None:
        if route.request.method == "GET":
            fulfill(route, error_body(code), status)
        else:
            route.continue_()

    page.route(DETAIL_URL, handler)
    traffic = _open(page, live_server_calling)
    _open_records_and_wait(page, traffic)
    open_button(page, call_id).click()
    expect(records_notice(page)).to_have_text(text)
    page.wait_for_timeout(300)
    expect(dialog(page)).to_be_hidden()
    assert access_logs(live_server_calling, call_id) == 0


# ---- 30일 지우기 (6.6, 5.4) ----


def test_ac27_7_purged_call_stays_listed_dialog_shows_deleted_notice(
    page: Page, live_server_calling
):
    """6.6·5.4·9.3: 끝난 지 30일 + 1분 뒤 지우기 → 목록 줄은 그대로(번호·상대·용건·상태·시각은
    남김, 6.6의 3), 창에는 `[data-testid=call-content-deleted]` "받아쓰기와 요약은 30일이 지나
    지웠어요.", 받아쓰기 줄 0개, 요약 없음, 정보는 비워져 "없음", 번호 칸은 남음."""
    _, call_id = _ended_call(live_server_calling)
    live_server_calling.clock.advance(days=30, minutes=1)
    live_server_calling.app.state.container.calls.purge(live_server_calling.clock.now())
    call, lines = repo_call(live_server_calling, call_id)
    assert lines == [] and not call.summary

    traffic = _open(page, live_server_calling)
    _open_records_and_wait(page, traffic)
    expect(row(page, call_id).locator(".call-what")).to_have_text(
        row_text("정비소", "INQUIRY", "ENDED", "COMPLETED")
    )
    expect(row(page, call_id).locator(".call-time")).to_have_text(TIME_NOON)
    _open_dialog(page, call_id)
    expect(content_deleted(page)).to_be_visible()
    expect(content_deleted(page)).to_have_text(TEXT_CONTENT_DELETED)
    expect(dialog_lines(page)).to_have_count(0)
    assert blank_or_hidden(dialog_summary(page))
    expect(dialog_field(page, "phone")).to_have_text("010-1234-5678")
    expect(dialog_field(page, "share")).to_have_text(TEXT_SHARE_NONE)
    assert numbers_outside_phone_field(page) == []
    assert access_logs(live_server_calling, call_id) == 1


def test_ac27_7_call_29_days_old_still_shows_lines_and_summary(page: Page, live_server_calling):
    """16장 `AC27-7` "+29일은 그대로": 29일 뒤 지우기를 돌려도 창에 받아쓰기·요약이 보이고 지운
    안내는 없다."""
    _, call_id = _ended_call(live_server_calling)
    live_server_calling.clock.advance(days=29)
    live_server_calling.app.state.container.calls.purge(live_server_calling.clock.now())
    traffic = _open(page, live_server_calling)
    _open_records_and_wait(page, traffic)
    _open_dialog(page, call_id)
    _expect_dialog_matches_server(page, live_server_calling, call_id)


# ---- 9.6 경합 꼴 ----


def test_race_ga_older_list_response_after_newer_is_dropped(page: Page, live_server_calling):
    """(가) 같은 목록 요청 둘의 응답 역순: 첫 목록 GET을 붙잡은 채 보기를 떠났다 다시 열어 둘째
    목록(실제 서버, 정비소 줄)을 받은 뒤, 첫 응답이 빈 목록으로 늦게 와도 줄은 그대로다."""
    _, call_id = _ended_call(live_server_calling)
    gate = Gate(page, is_records_list)
    gate.hold_next()
    traffic = _open(page, live_server_calling)
    open_records(page)
    wait_until(lambda: len(gate.held) == 1, page, what="첫 목록 붙잡음")
    show_view(page, "대화")
    _open_records_and_wait(page, traffic)
    wait_until(lambda: row_ids(page) == [call_id], page, what="둘째 목록")
    _release(gate, {"items": [], "next_cursor": None})
    page.wait_for_timeout(500)
    assert row_ids(page) == [call_id]
    expect(empty(page)).to_be_hidden()


def test_race_ga_older_detail_response_after_newer_row_is_dropped(page: Page, live_server_calling):
    """(가) 상세: 정비소 줄을 누른 상세 GET을 붙잡은 채 치과 줄을 눌러 치과 창이 열린 뒤, 정비소
    응답이 늦게 와도 창은 치과 그대로(마지막 요청의 응답만)."""
    _, first = _ended_call(live_server_calling)
    _, second = _ended_call(
        live_server_calling, callee_name="치과", purpose="RESERVATION", task="진료 예약"
    )
    traffic = _open(page, live_server_calling)
    _open_records_and_wait(page, traffic)
    gate = Gate(page, call_path(first))
    gate.hold_next()
    open_button(page, first).click()
    wait_until(lambda: len(gate.held) == 1, page, what="정비소 상세 붙잡음")
    open_button(page, second).click()
    expect(dialog(page)).to_be_visible()
    expect(page.locator("#call-dialog-title")).to_have_text(dialog_title("치과"))
    gate.release(0)
    page.wait_for_timeout(700)
    expect(page.locator("#call-dialog-title")).to_have_text(dialog_title("치과"))
    expect(dialog_field(page, "callee")).to_have_text("치과")
    _expect_dialog_matches_server(page, live_server_calling, second)


def test_race_ra_late_detail_after_view_leave_does_not_open(page: Page, live_server_calling):
    """(라) 보기 전환 직후: 상세 GET을 붙잡은 채 대화 보기로 간 뒤 응답이 와도 창은 열리지
    않는다."""
    _, call_id = _ended_call(live_server_calling)
    traffic = _open(page, live_server_calling)
    _open_records_and_wait(page, traffic)
    gate = Gate(page, call_path(call_id))
    gate.hold_next()
    open_button(page, call_id).click()
    wait_until(lambda: len(gate.held) == 1, page, what="상세 붙잡음")
    show_view(page, "대화")
    _release(gate)
    page.wait_for_timeout(700)
    expect(dialog(page)).to_be_hidden()
    _open_records_and_wait(page, traffic)
    expect(dialog(page)).to_be_hidden()


def test_race_ra_late_detail_after_user_switch_is_dropped(page: Page, live_server_calling):
    """(라) 사용자 바꿈 중 응답: alice 상세 GET을 붙잡은 채 bob으로 바꾼 뒤 응답이 와도 창은 열리지
    않고 alice 번호·상대는 화면에 없다."""
    _, call_id = _ended_call(live_server_calling)
    traffic = _open(page, live_server_calling)
    _open_records_and_wait(page, traffic)
    gate = Gate(page, call_path(call_id))
    gate.hold_next()
    open_button(page, call_id).click()
    wait_until(lambda: len(gate.held) == 1, page, what="상세 붙잡음")
    change_user(page, "bob")
    _release(gate)
    page.wait_for_timeout(700)
    expect(dialog(page)).to_be_hidden()
    assert "010-1234-5678" not in page.locator("body").inner_text()


def test_race_ra_late_list_after_user_switch_is_dropped(page: Page, live_server_calling):
    """(라) 사용자 바꿈 중 목록 응답: alice 목록 GET을 붙잡은 채 bob으로 바꾼 뒤 alice 응답이 와도
    alice 줄은 DOM에 그려지지 않고, bob 기록 보기는 빈 목록."""
    _, call_id = _ended_call(live_server_calling)
    gate = Gate(page, is_records_list)
    gate.hold_next()
    traffic = _open(page, live_server_calling)
    open_records(page)
    wait_until(lambda: len(gate.held) == 1, page, what="alice 목록 붙잡음")
    change_user(page, "bob")
    _release(gate)
    page.wait_for_timeout(700)
    expect(row(page, call_id)).to_have_count(0)
    mark = traffic.mark()
    _open_records_and_wait(page, traffic)
    assert all(h == "bob" for _, h in _records_gets(traffic, mark))
    expect(rows(page)).to_have_count(0)
    expect(empty(page)).to_have_text(TEXT_RECORDS_EMPTY)
