"""KAN-42 인수 테스트: S15 활동 기록 보기 `AC15-1`, `AC15-2`, `AC15-3`, `AC15-5`.

기대값: docs/planning/01-requirements.md S15, 정책서 POL-38·POL-41,
docs/specs/KAN-42/spec.md 3.2(`ActivityOut` 칸, 내부 칸 빼기), 3.3(`outcome` 계산),
4장(`GET /v1/activities`: 기본 20개·최대 100개, (`attempted_at`, `id`) 내림차순, 커서, 사용자 범위,
한도 안 셈), 8장 매핑. `AC15-4`(화면)는 마지막 화면 PR의 `tests/ui/test_ac15_activity_view.py`.

하네스: 공개 HTTP API와 CLAUDE.md 7장 "가짜 어댑터 사용법"(활동 기록 읽기·넣기 `ActivityRecordRow`,
할 일 직접 넣기, 승인 요청 만들기, FixedClock)만 쓴다. 기록 넣기의 칼럼은 KAN-23 QA 도우미
(`tests/acceptance/test_h_activity_records.py` `insert_record`)와 같다.
QA는 애플리케이션 코드를 읽지 않았다.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from app.adapters.outbound.persistence.orm import ActivityRecordRow
from tests.acceptance.approval_helpers import activity_rows, seed_todo
from tests.acceptance.helpers import (
    assert_error,
    create_conversation,
    h,
    parse_utc,
    send,
    tool_call,
    tool_response,
)

DEFAULT_LIMIT = 20  # POL-41, spec 4장
MAX_LIMIT = 100
DAILY_LIMIT = 100  # POL-16

# spec 3.2: 응답 칸. `state`, `request_id`, `seq`, `target_todo_id`는 넣지 않는다.
ACTIVITY_FIELDS = {
    "id",
    "conversation_id",
    "tool_name",
    "risk",
    "decision",
    "target_title",
    "result_code",
    "outcome",
    "attempted_at",
}
INTERNAL_FIELDS = {"state", "request_id", "seq", "target_todo_id", "user_id"}


@dataclass(frozen=True)
class Rec:
    id: str
    attempted_at: datetime
    tool_name: str = "add_todo"
    risk: str = "WRITE"
    decision: str = "ALLOW"
    target_title: str | None = "할 일"
    result_code: str = "OK"
    state: str = "APPLIED"


def insert(container, user: str, *recs: Rec) -> None:
    """CLAUDE.md "활동 기록 읽기·넣기": `ActivityRecordRow`를 `uow_factory(write=True)`로 넣는다."""
    with container.uow_factory(write=True) as uow:
        for r in recs:
            uow.session.add(
                ActivityRecordRow(
                    id=r.id,
                    user_id=user,
                    conversation_id="c-seed",
                    request_id=f"req-{r.id}",
                    seq=1,
                    tool_name=r.tool_name,
                    risk=r.risk,
                    decision=r.decision,
                    target_todo_id=None,
                    target_title=r.target_title,
                    result_code=r.result_code,
                    state=r.state,
                    attempted_at=r.attempted_at,
                    finalized_at=r.attempted_at,
                )
            )
        uow.commit()


def newest_first(recs: list[Rec]) -> list[Rec]:
    """spec 4장: `attempted_at` 내림차순, 같으면 `id` 내림차순."""
    return sorted(recs, key=lambda r: (r.attempted_at, r.id), reverse=True)


def get_activities(client, user: str = "alice", **params: Any):
    return client.get("/v1/activities", params=params, headers=h(user))


def page(client, user: str = "alice", **params: Any) -> dict[str, Any]:
    resp = get_activities(client, user, **params)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert set(body) >= {"items", "next_cursor"}, body
    return body


def ids(body: dict[str, Any]) -> list[str]:
    return [item["id"] for item in body["items"]]


# --- AC15-1 ----------------------------------------------------------------


def test_ac15_1_returns_only_my_records_newest_first_default_20_with_six_fields(
    client, fake_llm, container, clock
):
    base = clock.now()
    # Given alice의 오래된 기록 22개(도구 여러 개, 결과 여러 개)
    tools = [
        ("add_todo", "WRITE"),
        ("complete_todo", "WRITE"),
        ("update_todo", "WRITE"),
        ("list_todos", "READ"),
    ]
    old: list[Rec] = []
    for i in range(22):
        tool, risk = tools[i % len(tools)]
        old.append(
            Rec(
                id=f"a-{i:03d}",
                attempted_at=base - timedelta(minutes=22 - i),
                tool_name=tool,
                risk=risk,
                target_title=None if tool == "list_todos" else f"할 일 {i}",
                state="NOT_APPLICABLE" if tool == "list_todos" else "APPLIED",
            )
        )
    # 결과 칸이 실행됨 밖의 값도 갖도록 최근 넷을 바꾼다 (spec 3.3 표)
    variants = {
        21: ("delete_todo", "IRREVERSIBLE", "DENY", "막힌 일", "TOOL_DENIED", "NOT_APPLICABLE"),
        20: ("add_todo", "WRITE", "ALLOW", "취소된 일", "OK", "CANCELLED"),
        19: ("complete_todo", "WRITE", "ALLOW", "없는 일", "OK", "TARGET_MISSING"),
        18: ("update_todo", "WRITE", "ALLOW", "고칠 일", "TODO_NOT_FOUND", "NOT_APPLICABLE"),
    }
    for i, values in variants.items():
        old[i] = Rec(old[i].id, old[i].attempted_at, *values)
    insert(container, "alice", *old)
    # bob 기록 3개 (alice 기록 사이 시각)
    insert(
        container,
        "bob",
        *[
            Rec(f"b-{i}", base - timedelta(minutes=3, seconds=i), target_title="bob 일")
            for i in range(3)
        ],
    )

    # 그리고 비서가 실제로 도구를 쓴 기록 3개(추가, 목록, 삭제 → 승인 대기)
    todo = seed_todo(client, container, clock, "보고서")
    conv_id = create_conversation(client)
    clock.advance(minutes=1)
    chat_time = clock.now()
    fake_llm.queue(
        tool_response(
            tool_call("add_todo", title="우유 사기"),
            tool_call("list_todos"),
            tool_call("delete_todo", todo_id=todo["id"]),
        ),
        "처리했어요.",
    )
    assert send(client, conv_id, "우유 추가하고 목록 보고 보고서 지워줘").status_code == 201
    chat_rows = [r for r in activity_rows(container) if r["conversation_id"] == conv_id]
    assert len(chat_rows) == 3, chat_rows
    chat_ids_newest = sorted((r["id"] for r in chat_rows), reverse=True)  # 같은 시각 → id 내림차순

    # When alice가 활동 기록을 API로 조회하면
    body = page(client)

    # Then 내 기록만 최근 것부터 기본 20개가 온다
    expected = chat_ids_newest + [r.id for r in newest_first(old)][: DEFAULT_LIMIT - 3]
    assert ids(body) == expected
    assert len(body["items"]) == DEFAULT_LIMIT
    assert not any(i.startswith("b-") for i in ids(body))
    assert body["next_cursor"] is not None  # 25개 중 20개만 왔다

    # 각 항목에 도구 이름, 위험 등급, 판단, 대상 할 일 제목, 결과, 시각이 있다 (spec 3.2)
    for item in body["items"]:
        assert set(item) == ACTIVITY_FIELDS, item
        assert not (set(item) & INTERNAL_FIELDS), item
    times = [parse_utc(item["attempted_at"]) for item in body["items"]]
    assert times == sorted(times, reverse=True)

    by_tool = {item["tool_name"]: item for item in body["items"][:3]}
    assert set(by_tool) == {"add_todo", "list_todos", "delete_todo"}
    assert {parse_utc(item["attempted_at"]) for item in by_tool.values()} == {chat_time}
    assert {item["conversation_id"] for item in by_tool.values()} == {conv_id}
    add, lst, dele = by_tool["add_todo"], by_tool["list_todos"], by_tool["delete_todo"]
    assert (add["risk"], add["decision"], add["target_title"]) == ("WRITE", "ALLOW", "우유 사기")
    assert (add["result_code"], add["outcome"]) == ("OK", "DONE")
    assert (lst["risk"], lst["decision"], lst["target_title"]) == ("READ", "ALLOW", None)
    assert lst["outcome"] == "DONE"
    assert (dele["risk"], dele["decision"], dele["target_title"]) == (
        "IRREVERSIBLE",
        "ASK",
        "보고서",
    )
    assert (dele["result_code"], dele["outcome"]) == ("APPROVAL_PENDING", "APPROVAL_PENDING")

    # 결과(outcome) 칸은 spec 3.3 표를 따른다
    items = {item["id"]: item for item in body["items"]}
    assert items["a-021"]["outcome"] == "REFUSED"  # decision == DENY
    assert items["a-020"]["outcome"] == "CANCELLED"  # state == CANCELLED
    assert items["a-019"]["outcome"] == "TARGET_MISSING"  # state == TARGET_MISSING
    assert items["a-018"]["outcome"] == "FAILED"  # 도구 오류
    assert items["a-017"]["outcome"] == "DONE"  # result_code == OK
    assert parse_utc(items["a-017"]["attempted_at"]) == old[17].attempted_at
    assert items["a-017"]["target_title"] == "할 일 17"


def test_ac15_1_user_without_records_gets_empty_list(client):
    # Given 도구를 쓴 기록이 없는 사용자
    # When 조회하면 Then 빈 목록, 이어 볼 것 없음
    body = page(client, "carol")
    assert body["items"] == []
    assert body["next_cursor"] is None


# --- AC15-2 ----------------------------------------------------------------


def test_ac15_2_next_page_continues_without_overlap_or_gap_in_same_order(client, container, clock):
    base = clock.now()
    # Given 기록 25개 (세 개씩 같은 시각이라 20번째 경계가 같은 시각 묶음 안에 있다)
    recs = [Rec(f"r-{i:03d}", base - timedelta(minutes=i // 3)) for i in range(25)]
    insert(container, "alice", *recs)
    expected = [r.id for r in newest_first(recs)]

    # When 첫 쪽을 받고
    first = page(client)
    assert ids(first) == expected[:DEFAULT_LIMIT]
    assert first["next_cursor"]

    # 첫 쪽 뒤에 새 기록 1개가 생긴 다음
    clock.advance(minutes=1)
    insert(container, "alice", Rec("r-new", clock.now()))

    # 이어서 조회하면
    second = page(client, cursor=first["next_cursor"])

    # Then 앞에서 받지 않은 기록 5개가 같은 순서로 온다 (겹침·빠짐 없음, 새 기록은 끼어들지 않음)
    assert ids(second) == expected[DEFAULT_LIMIT:]
    assert ids(first) + ids(second) == expected
    assert not set(ids(first)) & set(ids(second))
    assert second["next_cursor"] is None

    # 한 번에 100개까지 받을 수 있다: limit=100이면 26개 모두
    everything = page(client, limit=MAX_LIMIT)
    assert ids(everything) == ["r-new", *expected]
    assert everything["next_cursor"] is None


def test_ac15_2_limit_100_returns_at_most_100_then_continues(client, container, clock):
    base = clock.now()
    # Given 기록 105개
    recs = [Rec(f"m-{i:03d}", base - timedelta(seconds=i)) for i in range(105)]
    insert(container, "alice", *recs)
    expected = [r.id for r in newest_first(recs)]

    # When limit=100으로 조회하면 Then 100개, 이어서 나머지 5개
    first = page(client, limit=MAX_LIMIT)
    assert ids(first) == expected[:MAX_LIMIT]
    assert first["next_cursor"]
    second = page(client, limit=MAX_LIMIT, cursor=first["next_cursor"])
    assert ids(second) == expected[MAX_LIMIT:]
    assert second["next_cursor"] is None

    # 100개를 넘게 달라고 하면 INVALID_REQUEST 400 (spec 4장 `limit` 1~100)
    assert_error(get_activities(client, limit=MAX_LIMIT + 1), 400, "INVALID_REQUEST")


# --- AC15-3 ----------------------------------------------------------------


def test_ac15_3_other_users_records_are_not_visible(client, fake_llm, container, clock):
    base = clock.now()
    # Given bob의 기록 (저장소로 넣은 것 + 비서가 도구를 쓴 것)
    insert(container, "bob", Rec("b-seed", base, target_title="bob 비밀 일"))
    bob_conv = create_conversation(client, "bob")
    clock.advance(minutes=1)
    fake_llm.queue(tool_response(tool_call("add_todo", title="bob 할 일")), "추가했어요.")
    assert send(client, bob_conv, "할 일 추가해줘", user="bob").status_code == 201
    bob_ids = {r["id"] for r in activity_rows(container, "bob")}
    assert len(bob_ids) == 2

    # When 기록이 없는 alice가 조회하면 Then bob 기록은 보이지 않는다
    empty = page(client, "alice", limit=MAX_LIMIT)
    assert empty["items"] == []
    assert empty["next_cursor"] is None

    # alice에게 기록이 생겨도 alice 기록만 보인다
    insert(container, "alice", Rec("a-own", base - timedelta(minutes=5), target_title="내 일"))
    mine = page(client, "alice", limit=MAX_LIMIT)
    assert ids(mine) == ["a-own"]
    assert all(item["target_title"] != "bob 비밀 일" for item in mine["items"])

    # bob은 자기 기록만 본다
    assert set(ids(page(client, "bob", limit=MAX_LIMIT))) == bob_ids


def test_ac15_3_imitating_other_users_cursor_shows_only_my_records(client, container, clock):
    base = clock.now()
    # Given bob 기록 25개, alice 기록 10개 (시각이 서로 엇갈림)
    bob = [Rec(f"b-{i:03d}", base - timedelta(minutes=i)) for i in range(25)]
    alice = [Rec(f"a-{i:03d}", base - timedelta(minutes=3 * i, seconds=30)) for i in range(10)]
    insert(container, "bob", *bob)
    insert(container, "alice", *alice)
    bob_cursor = page(client, "bob")["next_cursor"]
    assert bob_cursor
    cursor_time = newest_first(bob)[DEFAULT_LIMIT - 1].attempted_at

    # When alice가 bob의 커서를 흉내 내어 조회하면
    body = page(client, "alice", cursor=bob_cursor, limit=MAX_LIMIT)

    # Then bob 기록은 하나도 없고, 그 위치 뒤의 alice 기록만 온다 (spec 4장 범위)
    assert not any(i.startswith("b-") for i in ids(body))
    assert ids(body) == [r.id for r in newest_first(alice) if r.attempted_at < cursor_time]
    assert ids(body)  # 비어 있지 않은 경우를 확인한다


# --- AC15-5 ----------------------------------------------------------------


def _send_messages(client, fake_llm, conv_id: str, n: int) -> None:
    """오늘(KST) 메시지 n개. 첫 메시지는 도구를 써서 활동 기록 하나를 남긴다."""
    fake_llm.queue(tool_response(tool_call("add_todo", title="한도 날 할 일")), "추가했어요.")
    for i in range(n):
        assert send(client, conv_id, f"메시지 {i}").status_code == 201, i


def test_ac15_5_query_works_after_daily_limit_and_does_not_change_it(client, fake_llm):
    # Given 오늘 메시지 100개를 다 쓴 사용자
    conv_id = create_conversation(client)
    _send_messages(client, fake_llm, conv_id, DAILY_LIMIT)
    assert_error(send(client, conv_id, "101번째"), 429, "DAILY_LIMIT_EXCEEDED")

    # When 활동 기록을 두 번 조회하면 Then 조회는 된다
    for _ in range(2):
        body = page(client)
        assert [item["tool_name"] for item in body["items"]] == ["add_todo"]
        assert body["items"][0]["target_title"] == "한도 날 할 일"

    # 한도는 풀리지 않는다: 전송은 여전히 429
    assert_error(send(client, conv_id, "조회 뒤"), 429, "DAILY_LIMIT_EXCEEDED")


def test_ac15_5_query_does_not_consume_daily_limit(client, fake_llm):
    # Given 오늘 메시지 99개를 보낸 사용자
    conv_id = create_conversation(client)
    _send_messages(client, fake_llm, conv_id, DAILY_LIMIT - 1)

    # When 활동 기록을 두 번 조회한 뒤
    for _ in range(2):
        assert get_activities(client).status_code == 200

    # Then 100번째 메시지는 보낼 수 있고(조회가 한도를 쓰지 않음) 101번째부터 429
    assert send(client, conv_id, "100번째").status_code == 201
    assert_error(send(client, conv_id, "101번째"), 429, "DAILY_LIMIT_EXCEEDED")
