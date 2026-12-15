"""S19 해볼 만한 일 제안 인수 테스트 (KAN-47 PR 4, 서버): AC19-1, AC19-2, AC19-4.

기대값: docs/specs/KAN-47/spec.md 5.4(`GET /v1/ideas` 응답, 언제나 3개), 5.5(401),
7.1(입력 정의), 7.2(고르는 순서, 조건 표, 예), 7.3(한도·기록), 7.4(문장 표, 고정),
10장(KST 날짜 넘김), 12장(로그에 제목 없음), 14장 매핑, 16장 W-14·W-15,
정책서 POL-53, 기획서 AC19-1·AC19-2·AC19-4.

하네스: 공개 HTTP API, FixedClock, CLAUDE.md "가짜 어댑터 사용법"의 "할 일 직접 넣기",
"알림 있는 할 일 직접 넣기 (KAN-49)", "반복 할 일 직접 넣기"(`complete`), "해볼 만한 일 준비
(KAN-47)"만 쓴다. 문장 표는 앱 코드에서 가져오지 않고 spec 7.4 글자를 그대로 옮겼다.
애플리케이션 코드는 읽지 않았다. AC19-3(화면)은 KAN-48 화면 PR 몫이다.

시계는 FixedClock 기본값 2026-12-12 12:00 KST(03:00Z), 그래서 오늘은 2026-12-12.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.domain.models import ReminderState
from app.main import create_app
from tests.acceptance.helpers import assert_error, create_conversation, h, send

# spec 7.4 문장 표 (고정). id → (title, prompt)
TABLE: dict[str, tuple[str, str]] = {
    "overdue": ("기한 지난 일 정리하기", "기한이 지난 할 일을 보여 주고 정리하는 걸 도와줘"),
    "today": ("오늘 브리핑 받기", "오늘 뭐 해야 해?"),
    "soon": ("이번 주 다가오는 일 보기", "이번 주에 마감인 거 뭐 있어?"),
    "remind": ("알림 정하기", "가장 급한 할 일에 내일 오전 9시 알림을 정해줘"),
    "set_due": ("기한 정하기", "기한이 없는 할 일을 보여 주고 기한을 정하게 도와줘"),
    "review": ("남은 할 일 보기", "남은 할 일 뭐 있어?"),
    "add_todo": ("할 일 추가하기", "내일까지 견적서 보내기 추가해줘"),
    "add_repeat": ("반복 할 일 만들기", "매주 월요일 주간 보고 추가해줘"),
    "first_reminder": ("알림 정하기", "운동하기 할 일을 만들고 내일 오전 7시에 알려줘"),
}
STARTER = ["add_todo", "add_repeat", "first_reminder"]  # spec 7.2 순서 1

TODAY = "2026-12-12"  # FixedClock 기본값의 KST 날짜
YESTERDAY = "2026-12-11"
OVERDUE = "2026-12-10"  # spec 14장 AC19-1 준비
TOMORROW = "2026-12-13"
PLUS_6 = "2026-12-18"  # soon 경계 안 (today + 6일)
PLUS_7 = "2026-12-19"  # soon 밖
REMIND_AT = "2026-12-13T09:00:00+09:00"  # 지금보다 늦은 분 단위 시각


# --- 도우미 -----------------------------------------------------------------


def ideas(client: TestClient, user: str = "alice", params: dict[str, str] | None = None) -> Any:
    resp = client.get("/v1/ideas", headers=h(user), params=params or {})
    assert resp.status_code == 200, resp.text
    return resp.json()


def idea_ids(client: TestClient, user: str = "alice") -> list[str]:
    return [item["id"] for item in ideas(client, user)["items"]]


def assert_items_follow_table(body: Any, expected_ids: list[str]) -> None:
    """5.4: items는 정확히 3개, 7장 순서, title·prompt는 7.4 표 글자 그대로."""
    assert set(body) == {"items"}, body
    items = body["items"]
    assert len(items) == 3, items
    assert [item["id"] for item in items] == expected_ids
    for item in items:
        assert set(item) == {"id", "title", "prompt"}, item
        assert (item["title"], item["prompt"]) == TABLE[item["id"]], item


def seed(
    container,
    title: str,
    due: str | None = None,
    user: str = "alice",
    remind_at: str | None = None,
) -> str:
    with container.uow_factory() as uow:
        kwargs: dict[str, Any] = {}
        if remind_at is not None:
            kwargs["remind_at"] = remind_at
        todo = container.todo_service.add(uow, user, title, due, **kwargs)
        uow.commit()
        return todo.id


def complete(container, todo_id: str, user: str = "alice") -> None:
    with container.uow_factory() as uow:
        container.todo_service.complete(uow, user, todo_id)
        uow.commit()


def mark_sent(container, clock, todo_id: str, user: str = "alice") -> None:
    """`SENT` 알림 만들기 (CLAUDE.md "알림 있는 할 일 직접 넣기", PR 3b 전 방식)."""
    with container.uow_factory(write=True) as uow:
        todo = uow.todos.get(todo_id, user)
        todo.reminder_state = ReminderState.SENT
        todo.reminder_fired_at = clock.now()
        uow.todos.save(todo)
        uow.commit()


# --- 공통: 응답 모양 (5.4, 5.5) ----------------------------------------------


def test_ac19_1_response_is_items_of_exactly_three_with_table_sentences(client, container):
    seed(container, "보고서", OVERDUE)
    seed(container, "책 읽기")

    body = ideas(client)

    assert_items_follow_table(body, ["overdue", "remind", "set_due"])


def test_ac19_1_requires_user_id(client):
    resp = client.get("/v1/ideas")
    assert_error(resp, 401, "UNAUTHORIZED")


def test_ac19_1_unknown_query_is_ignored(client, container):
    seed(container, "보고서", OVERDUE)
    seed(container, "책 읽기")

    with_query = ideas(client, params={"limit": "1", "foo": "bar"})

    assert with_query == ideas(client)
    assert_items_follow_table(with_query, ["overdue", "remind", "set_due"])


# --- AC19-1: 기한 지난 일이 있으면 3개, 첫째는 overdue ------------------------


def test_ac19_1_spec_mapping_overdue_and_no_due(client, container):
    """spec 14장 행 그대로: OPEN 기한 12-10 1개, 기한 없음 1개 → [overdue, remind, set_due]."""
    seed(container, "보고서", OVERDUE)
    seed(container, "책 읽기")

    assert_items_follow_table(ideas(client), ["overdue", "remind", "set_due"])


@pytest.mark.parametrize(
    ("todos", "expected"),
    [
        # (기한, 알림 시각) 목록 → 7.2 조건 표를 위에서부터 담고, 모자라면 [add_todo, add_repeat]
        pytest.param([(OVERDUE, None)], ["overdue", "remind", "review"], id="overdue-only"),
        pytest.param(
            [(YESTERDAY, None), (TODAY, None), (TOMORROW, None)],
            ["overdue", "today", "soon"],
            id="overdue-today-soon",
        ),
        pytest.param(
            [(OVERDUE, REMIND_AT)], ["overdue", "review", "add_todo"], id="overdue-with-reminder"
        ),
        pytest.param(
            [(OVERDUE, REMIND_AT), (None, None)],
            ["overdue", "set_due", "review"],
            id="overdue-reminder-no-due",
        ),
        pytest.param(
            [(OVERDUE, None), (PLUS_6, None), (None, None)],
            ["overdue", "soon", "remind"],
            id="overdue-soon-no-reminder",
        ),
        pytest.param(
            [(OVERDUE, None), (TODAY, None), (PLUS_6, None), (None, None)],
            ["overdue", "today", "soon"],
            id="all-conditions-true",
        ),
    ],
)
def test_ac19_1_overdue_always_first_and_three_items(client, container, todos, expected):
    for i, (due, remind_at) in enumerate(todos):
        seed(container, f"할 일 {i}", due, remind_at=remind_at)

    body = ideas(client)

    assert body["items"][0]["id"] == "overdue"
    assert_items_follow_table(body, expected)


@pytest.mark.parametrize(
    ("todos", "expected"),
    [
        # spec 7.2 "예"의 둘째: 오늘 마감 1개, 알림 1개
        pytest.param([(TODAY, REMIND_AT)], ["today", "review", "add_todo"], id="spec-example-2"),
        pytest.param([(TODAY, None)], ["today", "remind", "review"], id="today-no-reminder"),
        pytest.param([(TOMORROW, REMIND_AT)], ["soon", "review", "add_todo"], id="soon-reminder"),
        pytest.param([(None, None)], ["remind", "set_due", "review"], id="no-due-no-reminder"),
        pytest.param([(None, REMIND_AT)], ["set_due", "review", "add_todo"], id="no-due-reminder"),
        pytest.param(
            [(PLUS_7, REMIND_AT)], ["review", "add_todo", "add_repeat"], id="far-due-reminder"
        ),
        pytest.param(
            [(TODAY, None), (TOMORROW, None), (None, None)],
            ["today", "soon", "remind"],
            id="today-soon-remind",
        ),
    ],
)
def test_ac19_1_without_overdue_follows_rank_table(client, container, todos, expected):
    """기한 지난 일이 없으면 overdue가 없고 나머지는 7.2 순위·채움 그대로."""
    for i, (due, remind_at) in enumerate(todos):
        seed(container, f"할 일 {i}", due, remind_at=remind_at)

    assert_items_follow_table(ideas(client), expected)


@pytest.mark.parametrize(
    ("due", "expected_first"),
    [
        pytest.param(YESTERDAY, "overdue", id="yesterday-is-overdue"),
        pytest.param(TODAY, "today", id="today-is-not-overdue-nor-soon"),
        pytest.param(TOMORROW, "soon", id="tomorrow-is-soon"),
        pytest.param(PLUS_6, "soon", id="plus-6-days-is-soon"),
        pytest.param(PLUS_7, "review", id="plus-7-days-is-not-soon"),
    ],
)
def test_ac19_1_date_boundaries_of_7_1(client, container, due, expected_first):
    """7.1: overdue < today, due_today == today, today < soon <= today + 6일. 알림이 있어
    remind는 빠진다."""
    seed(container, "경계", due, remind_at=REMIND_AT)

    ids = idea_ids(client)

    assert ids[0] == expected_first
    assert len(ids) == 3
    if expected_first != "overdue":
        assert "overdue" not in ids
    if expected_first != "soon":
        assert "soon" not in ids


def test_ac19_1_today_is_kst_date_and_rolls_over(client, container, clock):
    """10장: 2026-12-12T15:30Z(KST 12-13 00:30)에서 today는 12-13. 어제 오늘이던 일은
    기한 지남, 어제 내일이던 일은 오늘이 된다."""
    seed(container, "어제 오늘 마감", TODAY, remind_at=REMIND_AT)
    assert idea_ids(client) == ["today", "review", "add_todo"]

    clock.set(datetime(2026, 12, 12, 15, 30, tzinfo=UTC))

    assert idea_ids(client) == ["overdue", "review", "add_todo"]


def test_ac19_1_tomorrow_becomes_today_after_kst_midnight(client, container, clock):
    seed(container, "내일 마감", TOMORROW, remind_at=REMIND_AT)
    # 14:59Z는 아직 KST 12-12 23:59
    clock.set(datetime(2026, 12, 12, 14, 59, tzinfo=UTC))
    assert idea_ids(client) == ["soon", "review", "add_todo"]

    clock.set(datetime(2026, 12, 12, 15, 0, tzinfo=UTC))  # KST 12-13 00:00

    assert idea_ids(client) == ["today", "review", "add_todo"]


def test_ac19_1_done_todos_are_not_counted(client, container):
    """7.1: OPEN 할 일만 본다. 완료한 기한 지난 일은 overdue가 아니다."""
    done_id = seed(container, "끝난 일", OVERDUE)
    complete(container, done_id)
    seed(container, "남은 일", PLUS_7, remind_at=REMIND_AT)

    assert_items_follow_table(ideas(client), ["review", "add_todo", "add_repeat"])


def test_ac19_1_completing_overdue_todo_removes_overdue(client, container):
    overdue_id = seed(container, "기한 지난 일", OVERDUE)
    seed(container, "남은 일", None)
    assert idea_ids(client)[0] == "overdue"

    complete(container, overdue_id)

    assert idea_ids(client) == ["remind", "set_due", "review"]


def test_ac19_1_deleted_overdue_todo_is_not_counted(client, container):
    overdue_id = seed(container, "기한 지난 일", OVERDUE)
    seed(container, "남은 일", None)

    resp = client.delete(f"/v1/todos/{overdue_id}", headers=h())
    assert resp.status_code == 204, resp.text

    assert idea_ids(client) == ["remind", "set_due", "review"]


def test_ac19_1_only_scheduled_reminder_counts(client, container, clock):
    """7.1 scheduled는 `SCHEDULED`만. 보낸(`SENT`) 알림뿐이면 remind가 나온다."""
    todo_id = seed(container, "알림 보낸 일", PLUS_7, remind_at=REMIND_AT)
    assert idea_ids(client) == ["review", "add_todo", "add_repeat"]

    mark_sent(container, clock, todo_id)

    assert idea_ids(client) == ["remind", "review", "add_todo"]


def test_ac19_1_turning_reminder_off_via_api_brings_remind_back(client, container):
    todo_id = seed(container, "기한 지난 일", OVERDUE, remind_at=REMIND_AT)
    assert idea_ids(client) == ["overdue", "review", "add_todo"]

    resp = client.patch(f"/v1/todos/{todo_id}", json={"remind_at": None}, headers=h())
    assert resp.status_code == 200, resp.text

    assert idea_ids(client) == ["overdue", "remind", "review"]


def test_ac19_1_other_users_todos_are_not_seen(client, container):
    seed(container, "밥의 기한 지난 일", OVERDUE, user="bob")
    seed(container, "앨리스의 먼 일", PLUS_7, remind_at=REMIND_AT)

    assert idea_ids(client, "alice") == ["review", "add_todo", "add_repeat"]
    assert idea_ids(client, "bob") == ["overdue", "remind", "review"]
    assert idea_ids(client, "carol") == STARTER


def test_ac19_1_same_state_same_date_gives_same_result(client, container, clock):
    """7.2: 무작위·시각 없음. 같은 날 안에서 시각이 바뀌어도 결과가 같다."""
    seed(container, "a", OVERDUE)
    seed(container, "b", TODAY)
    seed(container, "c", None)
    first = ideas(client)

    for _ in range(3):
        assert ideas(client) == first
    clock.set(datetime(2026, 12, 12, 14, 59, tzinfo=UTC))  # 같은 KST 날짜 23:59
    assert ideas(client) == first


def test_ac19_1_many_overdue_todos_still_three_items(client, container):
    for i in range(10):
        seed(container, f"밀린 일 {i}", OVERDUE)

    assert_items_follow_table(ideas(client), ["overdue", "remind", "review"])


# --- AC19-2: 할 일이 하나도 없으면 시작 예시 3개 -------------------------------


def test_ac19_2_no_todos_gives_starter_bundle(client):
    assert_items_follow_table(ideas(client), STARTER)


def test_ac19_2_only_done_todo_gives_starter_bundle(client, container):
    """spec 14장 둘째 준비와 W-14: DONE만 1개여도 시작 묶음."""
    todo_id = seed(container, "끝난 일", OVERDUE)
    complete(container, todo_id)

    assert_items_follow_table(ideas(client), STARTER)


def test_ac19_2_only_done_todos_with_reminder_gives_starter_bundle(client, container):
    for i, due in enumerate([OVERDUE, TODAY, TOMORROW, None]):
        todo_id = seed(container, f"끝난 일 {i}", due, remind_at=REMIND_AT)
        complete(container, todo_id)

    assert_items_follow_table(ideas(client), STARTER)


def test_ac19_2_all_todos_deleted_gives_starter_bundle(client, container):
    todo_id = seed(container, "지울 일", OVERDUE)
    assert idea_ids(client)[0] == "overdue"

    resp = client.delete(f"/v1/todos/{todo_id}", headers=h())
    assert resp.status_code == 204, resp.text

    assert_items_follow_table(ideas(client), STARTER)


def test_ac19_2_starter_bundle_titles_match_requirement(client):
    """기획서 AC19-2: 할 일 추가, 반복 할 일 만들기, 알림 정하기."""
    titles = [item["title"] for item in ideas(client)["items"]]

    assert titles == ["할 일 추가하기", "반복 할 일 만들기", "알림 정하기"]


# --- AC19-4: 한도를 다 써도 조회되고 한도는 줄지 않으며 제목이 없다 ---------------

SECRET = "비밀 프로젝트 칠"
LIMIT = 2


@pytest.fixture
def limited_client(fake_llm, clock, monotonic) -> Iterator[tuple[TestClient, Any]]:
    """하루 한도 2 (PR #45 "QA에 넘길 것": 100개 대신 `daily_message_limit=2`)."""
    settings = Settings(
        _env_file=None, database_url="sqlite://", llm_provider="fake", daily_message_limit=LIMIT
    )
    application = create_app(settings=settings, llm=fake_llm, clock=clock, monotonic=monotonic)
    with TestClient(application, raise_server_exceptions=False) as c:
        yield c, application.state.container
    application.state.container.engine.dispose()


def test_ac19_4_ideas_work_when_daily_limit_is_used_up(limited_client, fake_llm):
    """spec 14장: 한도를 다 쓴 사용자, OPEN 할 일 "비밀 프로젝트 칠" → GET 2번 200, 다음 전송은
    여전히 429, 어느 문장에도 제목 없음, 모든 문장이 7.4 표 안."""
    client, container = limited_client
    seed(container, SECRET, OVERDUE)
    conv_id = create_conversation(client)
    for i in range(LIMIT):
        assert send(client, conv_id, f"메시지 {i}").status_code == 201
    assert_error(send(client, conv_id, "한도 넘음"), 429, "DAILY_LIMIT_EXCEEDED")
    llm_calls = len(fake_llm.calls)

    first = client.get("/v1/ideas", headers=h())
    second = client.get("/v1/ideas", headers=h())

    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    assert first.json() == second.json()
    assert_items_follow_table(first.json(), ["overdue", "remind", "review"])
    assert_error(send(client, conv_id, "아직 한도 넘음"), 429, "DAILY_LIMIT_EXCEEDED")
    assert len(fake_llm.calls) == llm_calls  # LLM을 부르지 않는다
    for item in first.json()["items"]:
        assert SECRET not in item["title"] and SECRET not in item["prompt"]
        assert (item["title"], item["prompt"]) in TABLE.values()


def test_ac19_4_ideas_do_not_use_up_daily_limit(limited_client):
    """7.3: 조회는 하루 한도에 세지 않는다. 여러 번 조회해도 남은 한도가 그대로다."""
    client, container = limited_client
    seed(container, SECRET, OVERDUE)
    conv_id = create_conversation(client)
    assert send(client, conv_id, "첫 메시지").status_code == 201

    for _ in range(5):
        assert client.get("/v1/ideas", headers=h()).status_code == 200

    assert send(client, conv_id, "둘째 메시지").status_code == 201
    assert_error(send(client, conv_id, "셋째 메시지"), 429, "DAILY_LIMIT_EXCEEDED")


def test_ac19_4_no_todo_title_date_or_count_in_any_sentence(client, container):
    """POL-53, 7.4: 사용자의 할 일 제목·개수·날짜는 어느 문장에도 없다. 모든 조건을 참으로
    만든 여러 상태에서 응답 전체를 본다."""
    titles = [SECRET, "주간 보고서 초안", "치과 예약", "엄마 생신 선물"]
    seed(container, titles[0], OVERDUE)
    seed(container, titles[1], TODAY)
    seed(container, titles[2], PLUS_6)
    seed(container, titles[3], None)

    responses = [ideas(client)]
    for user, title in [("bob", "밥의 비밀 계획"), ("carol", "캐럴의 비밀 일")]:
        seed(container, title, TOMORROW, user=user, remind_at=REMIND_AT)
        titles.append(title)
        responses.append(ideas(client, user))

    for body in responses:
        assert len(body["items"]) == 3
        for item in body["items"]:
            assert (item["title"], item["prompt"]) == TABLE[item["id"]]
            text = item["title"] + " " + item["prompt"]
            for title in titles:
                assert title not in text
            for value in ("2026", "12-", "12월", "4개", "4 개"):
                assert value not in text


def test_ac19_4_ideas_change_no_todos_messages_or_activities(client, container, fake_llm):
    """7.3: 할 일·메시지를 바꾸지 않고 활동 기록을 남기지 않는다."""
    seed(container, SECRET, OVERDUE)
    seed(container, "기한 없는 일", None, remind_at=REMIND_AT)
    conv_id = create_conversation(client)
    assert send(client, conv_id, "안녕").status_code == 201

    def snapshot() -> tuple[Any, ...]:
        return tuple(
            client.get(path, headers=h()).json()
            for path in (
                "/v1/todos",
                "/v1/conversations",
                f"/v1/conversations/{conv_id}/messages",
                "/v1/activities",
            )
        )

    before = snapshot()
    llm_calls = len(fake_llm.calls)

    for _ in range(3):
        ideas(client)

    assert snapshot() == before
    assert len(fake_llm.calls) == llm_calls


def test_ac19_4_logs_have_no_todo_title(client, container, caplog):
    """12장(POL-17): 제목은 로그에 남지 않는다. 새 경로는 기존 요청 로그만."""
    seed(container, SECRET, OVERDUE)
    caplog.set_level(logging.DEBUG)

    ideas(client)
    ideas(client, "bob")

    logged = "\n".join(r.getMessage() for r in caplog.records)
    assert SECRET not in logged
    assert "/v1/ideas" in logged
