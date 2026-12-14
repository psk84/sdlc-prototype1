"""AC13: 화면에서 오늘 요약·다가오는 일·반복 보기 (S13, KAN-32, KAN-28 PR 3).

기대값: 기획서 `docs/planning/01-requirements.md` S13 AC13-1 ~ AC13-5, spec
`docs/specs/KAN-28/spec.md` 6장(6.1 요약, 6.2 다가오는 일, 6.3 반복 표시, 6.4 새로 고침,
6.5 선택자), 10장 매핑(AC13-n 행, 데이터는 AC10-1·AC11-1 행), 12장 W-4·W-6·W-8·W-9,
정책서 POL-22·POL-30·POL-36과 8장 "화면 문구". 줄·고치기·지우기 선택자는 KAN-13 spec 6.4.
선택자는 spec 6.5와 PR #24 "QA에 넘길 것"만 쓴다. QA는 화면 구현(HTML·JS)과 `app/`을 읽지 않았다.

오늘은 spec 10장 기본값 2026-12-13(일) 10:00 KST(= 01:00 UTC). 12-14 월, 12-15 화, 12-17 목.
할 일은 CLAUDE.md "가짜 어댑터 사용법"의 "할 일 직접 넣기"·"반복 할 일 직접 넣기"로 넣고,
만든 순서가 분명하도록 넣을 때마다 시계를 1초 옮긴다(QA HR-5).
"""

from __future__ import annotations

import re
from datetime import UTC, datetime

import pytest
from playwright.sync_api import Locator, Page, Request, expect

from tests.ui.ac6_helpers import (
    USER_ID,
    api,
    api_todos,
    enter_user_id,
    messages,
    notice,
    show_view,
    start_new_conversation,
    todos,
    tool_call,
    type_and_send,
)

pytestmark = pytest.mark.ui

# spec 10장: 별도 표시가 없으면 FixedClock 2026-12-13 10:00 KST
TODAY_NOW = datetime(2026, 12, 13, 1, 0, tzinfo=UTC)

WEEKLY_MON_THU = {"kind": "WEEKLY", "weekdays": ["MON", "THU"]}
DAILY = {"kind": "DAILY"}

# spec 6.3 반복 표시 문자열 ("반복 · {label}", 가운뎃점 U+00B7)
LABEL_WEEKLY_MON_THU = "반복 · 매주 월·목"
LABEL_DAILY = "반복 · 매일"

# spec 6.2 빈 목록 문구
TEXT_EMPTY_UPCOMING = "7일 안에 마감인 할 일이 없어요."
TEXT_EMPTY_OTHER = "할 일이 없어요."

# 정책서 8장 "화면 문구 (POL-23)"
TEXT_INVALID_REQUEST = (
    "입력을 확인해 주세요. 메시지는 4,000자, 할 일 제목은 200자까지 쓸 수 있어요."
)
TEXT_TODO_NOT_FOUND = "할 일을 찾을 수 없어요. 목록을 새로 고쳤어요."
TEXT_INTERNAL_ERROR = "문제가 생겼어요. 잠시 뒤 다시 시도해 주세요."

# spec 6.1: 기한 지남이 1 이상이면 그 칸에 class="alert"
ALERT = re.compile(r"(^|\s)alert(\s|$)")
# spec 6.2: 기한이 오늘보다 이른 줄에 class="overdue"
OVERDUE = re.compile(r"(^|\s)overdue(\s|$)")


# ---- 준비 ----


def _set_today(live_server, now: datetime = TODAY_NOW) -> None:
    live_server.clock.set(now)


def _seed(
    live_server,
    title: str,
    due: str | None,
    *,
    repeat: dict | None = None,
    done: bool = False,
    user: str = USER_ID,
) -> str:
    """할 일 하나를 직접 넣고 id를 돌려준다. 넣은 뒤 시계를 1초 옮긴다."""
    container = live_server.app.state.container
    with container.uow_factory() as uow:
        todo = container.todo_service.add(uow, user, title, due, repeat)
        if done:
            container.todo_service.complete(uow, user, todo.id)
        uow.commit()
    live_server.clock.advance(seconds=1)
    return todo.id


def _seed_ac10_1(live_server) -> dict[str, str]:
    """spec 10장 AC10-1 데이터: OPEN 12-12 1개, 12-13 2개, 12-20 1개, 없음 1개 + DONE(12-13) 1개."""
    return {
        "d20": _seed(live_server, "다음 주 발표", "2026-12-20"),
        "d13a": _seed(live_server, "오늘 낼 서류", "2026-12-13"),
        "none": _seed(live_server, "언젠가 읽을 책", None),
        "d12": _seed(live_server, "어제 보낼 메일", "2026-12-12"),
        "done": _seed(live_server, "끝낸 정리", "2026-12-13", done=True),
        "d13b": _seed(live_server, "오늘 할 통화", "2026-12-13"),
    }


def _seed_ac11_1(live_server) -> dict[str, str]:
    """spec 10장 AC11-1 데이터: OPEN 12-10, 12-13, 12-19, 12-20, 없음 + DONE(12-14).

    만든 순서는 기한과 섞는다.
    """
    return {
        "d19": _seed(live_server, "주말 장보기", "2026-12-19"),
        "d20": _seed(live_server, "7일 밖 일정", "2026-12-20"),
        "none": _seed(live_server, "기한 없는 일", None),
        "d13": _seed(live_server, "오늘 마감 일", "2026-12-13"),
        "done": _seed(live_server, "끝낸 일", "2026-12-14", done=True),
        "d10": _seed(live_server, "지난 일", "2026-12-10"),
    }


def _api_upcoming_ids(base_url: str) -> list[str]:
    with api(base_url) as c:
        r = c.get("/v1/todos/upcoming")
    assert r.status_code == 200, r.text
    return [t["id"] for t in r.json()["items"]]


def _delete_via_api(base_url: str, todo_id: str) -> None:
    with api(base_url) as c:
        r = c.delete(f"/v1/todos/{todo_id}")
    assert r.status_code == 204, r.text


# ---- 화면 요소 (spec 6.5, KAN-13 spec 6.4) ----


def _summary(page: Page) -> Locator:
    return page.locator("#todo-summary")


def _group(page: Page, group: str) -> Locator:
    return page.locator(f'#todo-summary [data-group="{group}"]')


def _count(page: Page, group: str) -> Locator:
    return page.locator(f'#todo-summary [data-group="{group}"] strong')


def _expect_summary(page: Page, overdue: int, due_today: int, rest: int) -> None:
    expect(_count(page, "overdue")).to_have_text(str(overdue))
    expect(_count(page, "due_today")).to_have_text(str(due_today))
    expect(_count(page, "rest")).to_have_text(str(rest))


def _upcoming_tab(page: Page) -> Locator:
    return page.locator('.tabs [role=tab][data-status="UPCOMING"]')


def _tab(page: Page, name: str) -> Locator:
    return page.get_by_role("tab", name=name, exact=True)


def _row(page: Page, todo_id: str) -> Locator:
    return page.locator(f'#todo-list li.todo[data-id="{todo_id}"]')


def _overdue_rows(page: Page) -> Locator:
    return page.locator("#todo-list li.todo.overdue")


def _repeat_marks(page: Page) -> Locator:
    return page.locator("#todo-list li.todo .repeat")


def _empty(page: Page) -> Locator:
    return page.locator("#todo-empty")


def _todo_notice(page: Page) -> Locator:
    return page.locator("#todo-notice")


def _row_ids(page: Page) -> list[str]:
    return todos(page).evaluate_all("els => els.map(e => e.getAttribute('data-id'))")


def _is_todo_patch(request: Request) -> bool:
    return request.method == "PATCH" and "/v1/todos/" in request.url


# ---- AC13-1 ----


def test_ac13_1_summary_shows_counts_of_ac10_1_data_with_alert(page: Page, live_server):
    _set_today(live_server)
    _seed_ac10_1(live_server)

    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)

    # 6.1: 요약 영역과 접근성 이름, 세 칸의 이름
    expect(_summary(page)).to_be_visible()
    expect(_summary(page)).to_have_attribute("aria-label", "오늘 요약")
    expect(_group(page, "overdue")).to_contain_text("기한 지남")
    expect(_group(page, "due_today")).to_contain_text("오늘 마감")
    expect(_group(page, "rest")).to_contain_text("남은 일")

    # AC10-1과 같은 기준: 기한 지남 1, 오늘 마감 2, 남은 일 2 (DONE은 세지 않음)
    _expect_summary(page, 1, 2, 2)

    # 기한 지남이 1 이상이면 그 칸만 alert
    expect(_group(page, "overdue")).to_have_class(ALERT)
    expect(_group(page, "due_today")).not_to_have_class(ALERT)
    expect(_group(page, "rest")).not_to_have_class(ALERT)

    # 6.1: 탭 위(목록 위)에 있다
    summary_box = _summary(page).bounding_box()
    tab_box = _upcoming_tab(page).bounding_box()
    assert summary_box is not None and tab_box is not None
    assert summary_box["y"] + summary_box["height"] <= tab_box["y"] + 1


def test_ac13_1_no_alert_when_nothing_overdue_and_done_is_not_counted(page: Page, live_server):
    _set_today(live_server)
    _seed(live_server, "오늘 낼 서류", "2026-12-13")
    # 기한이 지난 DONE 할 일은 기한 지남이 아니다(POL-30, spec 3.1 대상은 OPEN만)
    _seed(live_server, "지난주에 끝낸 일", "2026-12-10", done=True)

    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)

    _expect_summary(page, 0, 1, 0)
    expect(_group(page, "overdue")).not_to_have_class(ALERT)
    expect(_group(page, "overdue")).to_contain_text("기한 지남")


# ---- AC13-2 ----


def test_ac13_2_upcoming_tab_shows_same_todos_in_same_order_as_ac11_1(page: Page, live_server):
    _set_today(live_server)
    ids = _seed_ac11_1(live_server)

    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    expect(todos(page)).to_have_count(5)  # OPEN 탭 (DONE 제외)

    expect(_upcoming_tab(page)).to_have_text("다가오는 일")
    _upcoming_tab(page).click()

    # AC11-1: 기한 [12-10, 12-13, 12-19]. 12-20, 기한 없음, DONE은 없다
    expect(todos(page)).to_have_count(3)
    expect(todos(page)).to_contain_text(["지난 일", "오늘 마감 일", "주말 장보기"])
    expect(todos(page).nth(0)).to_contain_text("2026-12-10")
    expect(todos(page).nth(1)).to_contain_text("2026-12-13")
    expect(todos(page).nth(2)).to_contain_text("2026-12-19")
    assert _row_ids(page) == [ids["d10"], ids["d13"], ids["d19"]]
    # 서버 순서 그대로 (GET /v1/todos/upcoming)
    assert _row_ids(page) == _api_upcoming_ids(live_server.url)
    for key in ("d20", "none", "done"):
        expect(_row(page, ids[key])).to_have_count(0)
    expect(_empty(page)).to_be_hidden()


def test_ac13_2_same_due_date_rows_follow_server_order(page: Page, live_server):
    _set_today(live_server)
    first = _seed(live_server, "먼저 만든 일", "2026-12-16")
    second = _seed(live_server, "나중에 만든 일", "2026-12-16")
    earlier = _seed(live_server, "더 이른 기한", "2026-12-15")

    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    _upcoming_tab(page).click()

    expect(todos(page)).to_have_count(3)
    expect(todos(page)).to_contain_text(["더 이른 기한", "먼저 만든 일", "나중에 만든 일"])
    assert _row_ids(page) == [earlier, first, second]
    assert _row_ids(page) == _api_upcoming_ids(live_server.url)


def test_spec6_2_tabs_order_open_upcoming_done_all(page: Page, live_server):
    # W-9: 탭 순서 OPEN, 다가오는 일, DONE, 전체
    _set_today(live_server)
    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)

    tabs = page.locator(".tabs [role=tab]")
    expect(tabs).to_have_count(4)
    expect(tabs).to_contain_text(["OPEN", "다가오는 일", "DONE", "전체"])
    expect(tabs.nth(1)).to_have_attribute("data-status", "UPCOMING")


def test_spec6_2_overdue_class_on_open_rows_with_past_due_in_every_tab(page: Page, live_server):
    # 6.2·W-8: 기한이 오늘보다 이른 줄에 class="overdue". 오늘 마감·미래·기한 없음은 아님
    _set_today(live_server)
    ids = _seed_ac10_1(live_server)

    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)

    # OPEN 탭
    expect(todos(page)).to_have_count(5)
    expect(_overdue_rows(page)).to_have_count(1)
    expect(_row(page, ids["d12"])).to_have_class(OVERDUE)
    for key in ("d13a", "d13b", "d20", "none"):
        expect(_row(page, ids[key])).not_to_have_class(OVERDUE)

    # 다가오는 일 탭
    _upcoming_tab(page).click()
    expect(todos(page)).to_have_count(3)
    expect(_overdue_rows(page)).to_have_count(1)
    expect(_overdue_rows(page)).to_have_attribute("data-id", ids["d12"])

    # 전체 탭 (DONE 줄은 기한 12-13이라 기한 지남이 아님)
    _tab(page, "전체").click()
    expect(todos(page)).to_have_count(6)
    expect(_overdue_rows(page)).to_have_count(1)
    expect(_overdue_rows(page)).to_have_attribute("data-id", ids["d12"])


# ---- AC13-3 ----


def test_ac13_3_weekly_repeat_row_shows_label_and_edit_form_has_no_repeat_field(
    page: Page, live_server
):
    _set_today(live_server)
    # 요일을 거꾸로 줘도 월→일 순서로 저장·표시된다(spec 3.2, 6.3)
    repeat_id = _seed(
        live_server, "주간 보고", None, repeat={"kind": "WEEKLY", "weekdays": ["THU", "MON"]}
    )
    plain_id = _seed(live_server, "보통 할 일", "2026-12-15")

    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)

    row = _row(page, repeat_id)
    expect(row).to_contain_text("주간 보고")
    expect(row).to_contain_text("2026-12-14")  # 기한 없이 만들면 오늘 이후 첫 월요일
    expect(row.locator(".repeat")).to_have_text(LABEL_WEEKLY_MON_THU)
    expect(_row(page, plain_id).locator(".repeat")).to_have_count(0)
    expect(_repeat_marks(page)).to_have_count(1)

    # 고치기 폼: 입력은 제목·기한 두 개뿐, 반복 칸 없음(POL-36)
    row.locator('button[data-action="edit"]').click()
    expect(row.locator('input[name="title"]')).to_be_visible()
    expect(row.locator('input[name="title"]')).to_have_value("주간 보고")
    expect(row.locator('input[name="due_date"]')).to_have_value("2026-12-14")
    expect(row.locator("input")).to_have_count(2)
    expect(row.locator("select, textarea")).to_have_count(0)


def test_ac13_3_daily_repeat_row_shows_every_day_label(page: Page, live_server):
    _set_today(live_server)
    daily_id = _seed(live_server, "물 마시기", None, repeat=DAILY)

    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)

    row = _row(page, daily_id)
    expect(row).to_contain_text("2026-12-13")  # 매일: 오늘 포함 첫 맞는 날
    expect(row.locator(".repeat")).to_have_text(LABEL_DAILY)

    # 다가오는 일 탭에서도 같은 줄 모양
    _upcoming_tab(page).click()
    expect(_row(page, daily_id).locator(".repeat")).to_have_text(LABEL_DAILY)


def test_spec12_w4_done_occurrence_still_shows_repeat_label(page: Page, live_server):
    # W-4: 완료한 지난 회차도 반복 표시를 보여준다(DONE 탭)
    _set_today(live_server)
    done_id = _seed(live_server, "주간 보고", "2026-12-10", repeat=WEEKLY_MON_THU, done=True)

    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    _tab(page, "DONE").click()

    row = _row(page, done_id)
    expect(row).to_have_count(1)
    expect(row).to_have_attribute("data-status", "DONE")
    expect(row.locator(".repeat")).to_have_text(LABEL_WEEKLY_MON_THU)


def test_spec6_3_clearing_due_of_repeat_todo_shows_invalid_request_without_patch(
    page: Page, live_server
):
    _set_today(live_server)
    repeat_id = _seed(live_server, "주간 보고", "2026-12-14", repeat=WEEKLY_MON_THU)

    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    patches: list[Request] = []
    page.on("request", lambda r: patches.append(r) if _is_todo_patch(r) else None)

    row = _row(page, repeat_id)
    row.locator('button[data-action="edit"]').click()
    row.locator('input[name="due_date"]').fill("")
    row.locator('button[data-action="save"]').click()

    expect(_todo_notice(page)).to_be_visible()
    expect(_todo_notice(page)).to_have_text(TEXT_INVALID_REQUEST)
    page.wait_for_timeout(300)
    assert patches == []  # 요청 없이 문구
    [saved] = api_todos(live_server.url)
    assert saved["due_date"] == "2026-12-14"
    assert saved["repeat"] == WEEKLY_MON_THU


def test_spec6_3_w6_due_not_matching_rule_shows_invalid_request(page: Page, live_server):
    # W-6: 규칙에 안 맞는 날(화요일)로 바꾸면 서버 400, 화면은 기존 INVALID_REQUEST 문구
    _set_today(live_server)
    repeat_id = _seed(live_server, "주간 보고", "2026-12-14", repeat=WEEKLY_MON_THU)

    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    row = _row(page, repeat_id)
    row.locator('button[data-action="edit"]').click()
    row.locator('input[name="due_date"]').fill("2026-12-15")
    row.locator('button[data-action="save"]').click()

    expect(_todo_notice(page)).to_be_visible()
    expect(_todo_notice(page)).to_have_text(TEXT_INVALID_REQUEST)
    [saved] = api_todos(live_server.url)
    assert saved["due_date"] == "2026-12-14"
    assert saved["repeat"] == WEEKLY_MON_THU


# ---- AC13-4 ----


def test_ac13_4_edit_refreshes_summary_and_list(page: Page, live_server):
    _set_today(live_server)
    late_id = _seed(live_server, "늦은 보고서", "2026-12-12")
    _seed(live_server, "오늘 회의 준비", "2026-12-13")

    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    _expect_summary(page, 1, 1, 0)
    expect(_group(page, "overdue")).to_have_class(ALERT)
    row = _row(page, late_id)
    expect(_overdue_rows(page)).to_have_attribute("data-id", late_id)

    row.locator('button[data-action="edit"]').click()
    row.locator('input[name="due_date"]').fill("2026-12-13")
    row.locator('button[data-action="save"]').click()

    # 요약과 목록이 함께 바뀐다
    expect(row.locator('input[name="due_date"]')).to_have_count(0)
    expect(row).to_contain_text("2026-12-13")
    expect(row).not_to_contain_text("2026-12-12")
    _expect_summary(page, 0, 2, 0)
    expect(_group(page, "overdue")).not_to_have_class(ALERT)
    expect(_overdue_rows(page)).to_have_count(0)


def test_ac13_4_delete_refreshes_summary(page: Page, live_server):
    _set_today(live_server)
    today_id = _seed(live_server, "오늘 낼 서류", "2026-12-13")
    _seed(live_server, "언젠가 읽을 책", None)
    _seed(live_server, "다음 주 발표", "2026-12-20")

    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    _expect_summary(page, 0, 1, 2)

    row = _row(page, today_id)
    row.locator('button[data-action="delete"]').click()
    row.locator('button[data-action="confirm-delete"]').click()

    expect(row).to_have_count(0)
    expect(todos(page)).to_have_count(2)
    _expect_summary(page, 0, 0, 2)


def test_ac13_4_delete_in_upcoming_tab_refreshes_summary_and_upcoming_list(page: Page, live_server):
    _set_today(live_server)
    soon_id = _seed(live_server, "치과 예약", "2026-12-15")
    _seed(live_server, "7일 밖 일정", "2026-12-20")

    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    _expect_summary(page, 0, 0, 2)
    _upcoming_tab(page).click()
    expect(todos(page)).to_have_count(1)

    row = _row(page, soon_id)
    row.locator('button[data-action="delete"]').click()
    row.locator('button[data-action="confirm-delete"]').click()

    # 지금 보기(다가오는 일)가 새로 고쳐진다. OPEN 목록으로 바뀌지 않는다
    expect(row).to_have_count(0)
    expect(todos(page)).to_have_count(0)
    expect(_empty(page)).to_have_text(TEXT_EMPTY_UPCOMING)
    _expect_summary(page, 0, 0, 1)


def test_ac13_4_assistant_completes_repeat_todo_shows_next_occurrence_and_new_summary(
    page: Page, live_server
):
    _set_today(live_server)
    # 지난 목요일 회차: 기한 지남 1
    old_id = _seed(live_server, "주간 보고", "2026-12-10", repeat=WEEKLY_MON_THU)

    enter_user_id(page, live_server.url)
    start_new_conversation(page)
    _expect_summary(page, 1, 0, 0)
    expect(_group(page, "overdue")).to_have_class(ALERT)
    expect(_row(page, old_id)).to_have_class(OVERDUE)

    live_server.fake_llm.queue(
        tool_call("complete_todo", {"todo_id": old_id}),
        "주간 보고를 완료했어요. 다음 마감은 12월 14일이에요.",
    )
    type_and_send(page, "주간 보고 끝냈어")
    expect(messages(page)).to_have_count(2)

    # OPEN 탭: 끝낸 회차는 빠지고 새 회차(다음 맞는 날 12-14, POL-34)가 보인다
    expect(_row(page, old_id)).to_have_count(0)
    expect(todos(page)).to_have_count(1)
    new_row = todos(page).first
    expect(new_row).to_contain_text("주간 보고")
    expect(new_row).to_contain_text("2026-12-14")
    expect(new_row.locator(".repeat")).to_have_text(LABEL_WEEKLY_MON_THU)
    expect(_overdue_rows(page)).to_have_count(0)
    [next_todo] = api_todos(live_server.url, "OPEN")
    assert next_todo["id"] != old_id
    expect(new_row).to_have_attribute("data-id", next_todo["id"])

    # 요약도 함께 바뀐다
    _expect_summary(page, 0, 0, 1)
    expect(_group(page, "overdue")).not_to_have_class(ALERT)


def test_ac13_4_assistant_adds_todo_refreshes_summary_and_current_upcoming_view(
    page: Page, live_server
):
    _set_today(live_server)
    enter_user_id(page, live_server.url)
    start_new_conversation(page)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    _upcoming_tab(page).click()
    expect(_empty(page)).to_have_text(TEXT_EMPTY_UPCOMING)
    _expect_summary(page, 0, 0, 0)
    show_view(page, "대화")

    live_server.fake_llm.queue(
        tool_call("add_todo", {"title": "치과 예약", "due_date": "2026-12-15"}),
        "치과 예약을 추가했어요.",
    )
    type_and_send(page, "화요일에 치과 예약 추가해줘")
    expect(messages(page)).to_have_count(2)

    # 지금 보기(다가오는 일)에 새 할 일이 보이고 요약도 바뀐다
    expect(todos(page)).to_have_count(1)
    expect(todos(page).first).to_contain_text("치과 예약")
    expect(todos(page).first).to_contain_text("2026-12-15")
    expect(_empty(page)).to_be_hidden()
    _expect_summary(page, 0, 0, 1)


def test_spec6_4_todo_not_found_refreshes_summary(page: Page, live_server):
    # 6.4: TODO_NOT_FOUND 뒤에도 요약과 목록을 다시 읽는다
    _set_today(live_server)
    gone_id = _seed(live_server, "다른 곳에서 지울 일", "2026-12-13")
    _seed(live_server, "남는 일", None)

    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    _expect_summary(page, 0, 1, 1)

    _delete_via_api(live_server.url, gone_id)

    row = _row(page, gone_id)
    row.locator('button[data-action="edit"]').click()
    row.locator('input[name="title"]').fill("고친 제목")
    row.locator('button[data-action="save"]').click()

    expect(_todo_notice(page)).to_have_text(TEXT_TODO_NOT_FOUND)
    expect(row).to_have_count(0)
    expect(todos(page)).to_have_count(1)
    _expect_summary(page, 0, 0, 1)


def test_spec6_4_overdue_row_uses_briefing_today_at_kst_boundary(page: Page, live_server):
    # 6.4: 줄의 overdue 판단은 브리핑 응답의 today. 2026-12-13T15:30Z = KST 12-14 00:30
    _set_today(live_server, datetime(2026, 12, 13, 15, 30, tzinfo=UTC))
    yesterday_id = _seed(live_server, "어제가 된 마감", "2026-12-13")
    today_id = _seed(live_server, "오늘이 된 마감", "2026-12-14")

    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)

    _expect_summary(page, 1, 1, 0)
    expect(_overdue_rows(page)).to_have_count(1)
    expect(_overdue_rows(page)).to_have_attribute("data-id", yesterday_id)
    expect(_row(page, today_id)).to_have_count(1)


def test_spec6_4_summary_load_failure_shows_code_text_in_todo_notice(page: Page, live_server):
    # 6.4: 요약 조회 실패는 #todo-notice에 그 코드 문구. 메시지 알림 줄(#notice)은 대화 오류만
    _set_today(live_server)
    _seed(live_server, "오늘 낼 서류", "2026-12-13")
    page.route(
        re.compile(r"/v1/todos/briefing(\?|$)"),
        lambda route: route.fulfill(
            status=500,
            json={"error": {"code": "INTERNAL_ERROR", "message": "서버 오류"}},
        ),
    )

    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)

    expect(_todo_notice(page)).to_be_visible()
    expect(_todo_notice(page)).to_have_text(TEXT_INTERNAL_ERROR)
    expect(notice(page)).to_be_hidden()


# ---- AC13-5 ----


def test_ac13_5_no_todos_summary_zero_and_upcoming_empty_text(page: Page, live_server):
    _set_today(live_server)
    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)

    # 요약은 할 일이 없어도 보이고 모두 0 (Q-14)
    expect(_summary(page)).to_be_visible()
    _expect_summary(page, 0, 0, 0)
    expect(_group(page, "overdue")).not_to_have_class(ALERT)

    # 다른 탭은 기존 문구
    expect(todos(page)).to_have_count(0)
    expect(_empty(page)).to_have_text(TEXT_EMPTY_OTHER)

    _upcoming_tab(page).click()
    expect(todos(page)).to_have_count(0)
    expect(_empty(page)).to_be_visible()
    expect(_empty(page)).to_have_text(TEXT_EMPTY_UPCOMING)
