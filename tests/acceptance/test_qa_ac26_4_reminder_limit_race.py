"""KAN-55 PR 3 인수 테스트 (QA): `AC26-4` 51개 알림 한도 경합.

AC26-4 (docs/planning/01-requirements.md S26): Given 보내기 전 알림이 49개인 사용자,
When API와 대화가 동시에 알림을 정하면, Then 보내기 전 알림은 50개를 넘지 않는다.

기대값은 KAN-55 spec 3.1(불변식, 세 경로), 3.2(`REMINDER_LIMIT`·`FAILED`), 4장(API 400, 대화 201,
스트림 `done`·`todos_changed`), 5.3(경합 꼴 A·B·C, 한도 잠금, 적용 단계 다시 세기, W-1 묶음 전체
건너뛰기, 반복 이어받기는 알림만 뺌), 8.2 경합 표, 12장 로그, 13장(다른 사용자·알림 없는 수정은
영향 없음), 14장, KAN-47 spec 3.4·3.5·5.2(상한, 이어받기, API 400 `INVALID_REQUEST`),
KAN-42 spec 3.2·3.3(`ActivityOut`, `outcome`)에서 가져온다.
쓰는 것: 공개 HTTP API(`PATCH /v1/todos/{id}`, `GET /v1/todos`, `GET /v1/reminders`,
`GET /v1/activities`, 메시지 전송과 스트림 전송), 하네스(FakeLlm `FakeStep(wait=...)`, FixedClock,
`db`·`pg_admin` fixture, `tests.pg.wait_for_lock_wait`·`hold_message_insert`), CLAUDE.md
"가짜 어댑터 사용법"의 할 일·알림·반복 할 일 직접 넣기와 알림 보내기(`run_due`).
PostgreSQL 한도 잠금 키(`pg_advisory_xact_lock(260004, hashtext(user_id))`)는 spec 5.3.2와 PR 본문
"After"에 적힌 값이다. 애플리케이션 코드와 Dev의 테스트(`test_ac26_reminder_limit_race.py` 등)는
읽지 않았다.

`[sqlite]`는 기본 실행(`test` 잡), `[pg]`와 `pg` 표시 테스트는 CI `pg` 잡에서 돈다.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text

from app.adapters.outbound.llm.fake import FakeStep
from app.application.ports import LlmResponse
from app.config import Settings
from app.main import create_app
from tests import sse
from tests.acceptance.approval_helpers import seed_todo
from tests.acceptance.helpers import (
    create_conversation,
    h,
    send,
    todos,
    tool_call,
    tool_response,
    tool_results,
)
from tests.pg import database_name, hold_message_insert, wait_for_lock_wait

# POL-50, KAN-47 spec 3.4: 사용자당 보내기 전 알림 50개(설정 기본값)
LIMIT = 50
# spec 5.3.4: 장벽 동시 요청 20회
BARRIER_ROUNDS = 20
# spec 3.2, 12장
RESULT_LIMIT = "REMINDER_LIMIT"
SKIP_LINE = "tool group skipped reason=reminder_limit tool={tool}"
# spec 5.3.2 / PR 본문 After: 한도 잠금 키
QUOTA_LOCK_SQL = "SELECT pg_advisory_xact_lock(260004, hashtext(:u))"
# spec 13장 "다른 사용자·알림 없는 수정은 영향 없음": 잠금을 기다리지 않는다
NOT_BLOCKED_S = 2.0
JOIN_S = 15

REMIND_A = "2026-12-13T09:00:00+09:00"
REMIND_B = "2026-12-13T10:00:00+09:00"
REMIND_A_UTC = "2026-12-13T00:00:00Z"


@pytest.fixture
def settings(db: str) -> Settings:
    """CLAUDE.md "PostgreSQL에서도 (KAN-55)": `[sqlite]`는 임시 파일, `[pg]`는 새 데이터베이스."""
    return Settings(_env_file=None, database_url=db, llm_provider="fake")


# ---------------------------------------------------------------- 도우미


class Gate(threading.Event):
    """CLAUDE.md "LLM에서 막아 두기": 가짜 LLM이 기다리기 시작하면 `reached`가 켜진다."""

    def __init__(self) -> None:
        super().__init__()
        self.reached = threading.Event()

    def wait(self, timeout: float | None = None) -> bool:
        self.reached.set()
        return super().wait(timeout)


class Call(threading.Thread):
    def __init__(self, fn: Callable[[], Any], barrier: threading.Barrier | None = None):
        super().__init__(daemon=True)
        self._fn = fn
        self._barrier = barrier
        self.resp: Any = None
        self.error: BaseException | None = None
        self.elapsed: float | None = None

    def run(self) -> None:
        try:
            if self._barrier is not None:
                self._barrier.wait(10)
            started_at = time.monotonic()
            self.resp = self._fn()
            self.elapsed = time.monotonic() - started_at
        except BaseException as exc:  # noqa: BLE001 - 테스트가 원인을 보여 준다
            self.error = exc

    def result(self) -> Any:
        self.join(JOIN_S)
        assert not self.is_alive(), "요청이 끝나지 않았다"
        assert self.error is None, repr(self.error)
        return self.resp


def started(fn: Callable[[], Any], barrier: threading.Barrier | None = None) -> Call:
    call = Call(fn, barrier)
    call.start()
    return call


def seed_scheduled(container, user: str, n: int, prefix: str = "예정") -> None:
    """CLAUDE.md "알림 있는 할 일 직접 넣기": 보내기 전(`SCHEDULED`) 알림 n개(12-20부터)."""
    with container.uow_factory(write=True) as uow:
        for i in range(n):
            container.todo_service.add(
                uow,
                user,
                f"{prefix} {i}",
                None,
                remind_at=f"2026-12-20T{9 + i // 60:02d}:{i % 60:02d}:00+09:00",
            )
        uow.commit()


def patch_remind(client, todo_id: str, remind_at: str | None, user: str = "alice"):
    return client.patch(f"/v1/todos/{todo_id}", json={"remind_at": remind_at}, headers=h(user))


def todo_by_id(client, todo_id: str, user: str = "alice") -> dict[str, Any] | None:
    found = [t for t in todos(client, user) if t["id"] == todo_id]
    return found[0] if found else None


def scheduled_count(client, user: str = "alice") -> int:
    """보내기 전 알림 수: 공개 API 두 곳(할 일 목록의 `reminder_state`, 알림 목록의 `upcoming`)."""
    from_todos = sum(
        1
        for t in todos(client, user)
        if t["status"] == "OPEN" and t["reminder_state"] == "SCHEDULED"
    )
    resp = client.get("/v1/reminders", headers=h(user))
    assert resp.status_code == 200, resp.text
    upcoming = resp.json()["upcoming"]
    assert all(r["state"] == "SCHEDULED" for r in upcoming)
    assert len(upcoming) == from_todos, (len(upcoming), from_todos)
    return from_todos


def activities(client, user: str = "alice", tool: str | None = None) -> list[dict[str, Any]]:
    resp = client.get("/v1/activities", params={"limit": 50}, headers=h(user))
    assert resp.status_code == 200, resp.text
    items = resp.json()["items"]
    return [a for a in items if tool is None or a["tool_name"] == tool]


def assert_limit_error(resp) -> None:
    """KAN-47 spec 5.2 "SCHEDULED가 50개" → 400 `INVALID_REQUEST`(KAN-55 spec 4장 "그대로")."""
    assert resp.status_code == 400, resp.text
    assert resp.json()["error"]["code"] == "INVALID_REQUEST", resp.text


def assert_skipped_by_limit(client, tool: str, user: str = "alice") -> None:
    """spec 3.2: 그 도구의 활동 기록 결과 `REMINDER_LIMIT`, `outcome = FAILED`."""
    (record,) = activities(client, user, tool)
    assert record["result_code"] == RESULT_LIMIT, record
    assert record["outcome"] == "FAILED", record


def skip_lines(caplog: pytest.LogCaptureFixture, tool: str) -> list[logging.LogRecord]:
    want = SKIP_LINE.format(tool=tool)
    return [r for r in caplog.records if r.getMessage() == want]


def gated_tool_send(fake_llm, call) -> Gate:
    """도구 호출 뒤 두 번째 LLM 호출에서 멈추는 각본. 루프는 이미 그 도구를 실행했다(5.3.1 A)."""
    gate = Gate()
    fake_llm.queue(tool_response(call), FakeStep(wait=gate, response=LlmResponse(text="정했어요.")))
    return gate


@contextmanager
def held_quota_lock(url: str, user: str) -> Iterator[Callable[[], None]]:
    """spec 5.3.2의 한도 잠금을 다른 연결에서 쥔다. 돌려준 함수를 부르면(또는 나가면) 놓는다."""
    engine: Engine = create_engine(url)
    conn = engine.connect()
    tx = conn.begin()
    conn.execute(text(QUOTA_LOCK_SQL), {"u": user})
    released = False

    def release() -> None:
        nonlocal released
        if not released:
            tx.commit()
            released = True

    try:
        yield release
    finally:
        release()
        conn.close()
        engine.dispose()


def no_server_errors(caplog: pytest.LogCaptureFixture) -> None:
    assert "INTERNAL_ERROR" not in caplog.text
    assert "database is locked" not in caplog.text


# ---------------------------------------------------------------- 꼴 A: 대화 루프가 49를 보고 정함


def test_ac26_4_chat_decided_at_49_api_takes_50th_then_chat_apply_skips_group(
    client, fake_llm, container, clock, caplog
):
    """spec 5.3.4 1행: 대화가 A에 알림(루프에서는 49라 성공) → 그사이 API로 B 200 → 문 열기.
    대화 201, A 알림 없음, 활동 기록 `REMINDER_LIMIT`·`FAILED`, 보내기 전 알림 50개.
    로그는 도구 이름만(12장, POL-17)."""
    caplog.set_level(logging.INFO)
    seed_scheduled(container, "alice", 49)
    a = seed_todo(client, container, clock, "치과 예약 전화")
    b = seed_todo(client, container, clock, "보험 서류")
    conv = create_conversation(client)
    call = tool_call("update_todo", todo_id=a["id"], remind_at=REMIND_A)
    gate = gated_tool_send(fake_llm, call)

    chat = started(lambda: send(client, conv, "치과 전화 알림 정해 줘"))
    assert gate.reached.wait(10)
    # 루프 안 도구 실행은 49개를 보고 성공했다(5.3.1 A의 전제)
    assert "todo" in tool_results(fake_llm, -1)[call.id], tool_results(fake_llm, -1)

    api = patch_remind(client, b["id"], REMIND_B)
    assert api.status_code == 200, api.text
    gate.set()
    resp = chat.result()

    assert resp.status_code == 201, resp.text
    assert todo_by_id(client, a["id"])["remind_at"] is None
    assert todo_by_id(client, a["id"])["reminder_state"] is None
    assert todo_by_id(client, b["id"])["reminder_state"] == "SCHEDULED"
    assert scheduled_count(client) == LIMIT
    assert_skipped_by_limit(client, "update_todo")
    lines = skip_lines(caplog, "update_todo")
    assert len(lines) == 1 and lines[0].levelno == logging.INFO
    for r in caplog.records:
        msg = r.getMessage()
        assert "치과 예약 전화" not in msg and a["id"] not in msg, msg
    no_server_errors(caplog)


def test_ac26_4_chat_add_todo_with_reminder_is_skipped_whole_at_apply(
    client, fake_llm, container, clock
):
    """W-1: 적용 단계에서 한도가 차면 `add_todo` 묶음 전체를 건너뛴다(할 일도 안 생김)."""
    seed_scheduled(container, "alice", 49)
    b = seed_todo(client, container, clock, "보험 서류")
    conv = create_conversation(client)
    gate = gated_tool_send(fake_llm, tool_call("add_todo", title="새 약속", remind_at=REMIND_A))

    chat = started(lambda: send(client, conv, "새 약속 알림까지 넣어 줘"))
    assert gate.reached.wait(10)
    assert patch_remind(client, b["id"], REMIND_B).status_code == 200
    gate.set()

    assert chat.result().status_code == 201
    assert [t for t in todos(client) if t["title"] == "새 약속"] == []
    assert scheduled_count(client) == LIMIT
    assert_skipped_by_limit(client, "add_todo")


def test_ac26_4_stream_send_skipped_group_ends_done_without_todos_changed(
    client, fake_llm, container, clock
):
    """spec 4장: 스트림 전송도 적용 단계에서 한도가 차면 그 묶음만 빠지고 `done`.
    `todos_changed`는 빠진 묶음을 세지 않는다(KAN-46 spec)."""
    seed_scheduled(container, "alice", 49)
    a = seed_todo(client, container, clock, "치과 예약 전화")
    b = seed_todo(client, container, clock, "보험 서류")
    conv = create_conversation(client)
    gate = gated_tool_send(fake_llm, tool_call("update_todo", todo_id=a["id"], remind_at=REMIND_A))

    stream = started(lambda: sse.stream_events(client, conv, "치과 알림"))
    assert gate.reached.wait(10)
    assert patch_remind(client, b["id"], REMIND_B).status_code == 200
    gate.set()
    events = stream.result()

    assert sse.names(events)[-1] == "done", sse.names(events)
    assert events[-1].data["todos_changed"] is False, events[-1].data
    assert sse.order_problems(events) == []
    assert todo_by_id(client, a["id"])["reminder_state"] is None
    assert scheduled_count(client) == LIMIT
    assert_skipped_by_limit(client, "update_todo")


def test_ac26_4_api_takes_50th_before_chat_loop_then_tool_reports_limit(
    client, fake_llm, container, clock
):
    """차례대로(경합 아님): API가 먼저 50번째를 커밋하면 대화 루프가 50을 보고 도구 오류
    `REMINDER_LIMIT`(KAN-47 4.3). 같은 결과 코드, A는 알림 없음, 50개."""
    seed_scheduled(container, "alice", 49)
    a = seed_todo(client, container, clock, "치과 예약 전화")
    b = seed_todo(client, container, clock, "보험 서류")
    conv = create_conversation(client)
    assert patch_remind(client, b["id"], REMIND_B).status_code == 200

    call = tool_call("update_todo", todo_id=a["id"], remind_at=REMIND_A)
    fake_llm.queue(tool_response(call), "알림이 꽉 찼어요.")
    assert send(client, conv, "치과 알림").status_code == 201

    result = tool_results(fake_llm, -1)[call.id]
    assert result.get("error") == RESULT_LIMIT, result
    assert todo_by_id(client, a["id"])["reminder_state"] is None
    assert scheduled_count(client) == LIMIT
    assert_skipped_by_limit(client, "update_todo")


def test_ac26_4_slot_freed_during_llm_wait_lets_chat_apply_take_it(
    client, fake_llm, container, clock
):
    """적용 단계는 지금 수를 다시 센다(5.3.3 2): LLM 대기 중 API가 B를 정하고(50) C를 끄면(49)
    대화의 A는 적용된다. 막기만 하지 않고 정확히 50까지 채운다."""
    seed_scheduled(container, "alice", 48)
    c = seed_todo(client, container, clock, "끌 알림")
    assert patch_remind(client, c["id"], "2026-12-21T09:00:00+09:00").status_code == 200
    a = seed_todo(client, container, clock, "치과 예약 전화")
    b = seed_todo(client, container, clock, "보험 서류")
    conv = create_conversation(client)
    gate = gated_tool_send(fake_llm, tool_call("update_todo", todo_id=a["id"], remind_at=REMIND_A))

    chat = started(lambda: send(client, conv, "치과 알림"))
    assert gate.reached.wait(10)
    assert patch_remind(client, b["id"], REMIND_B).status_code == 200
    assert_limit_error(
        patch_remind(client, seed_todo(client, container, clock, "넘침")["id"], REMIND_B)
    )
    assert patch_remind(client, c["id"], None).status_code == 200
    gate.set()

    assert chat.result().status_code == 201
    assert todo_by_id(client, a["id"])["remind_at"] == REMIND_A_UTC
    assert todo_by_id(client, a["id"])["reminder_state"] == "SCHEDULED"
    assert scheduled_count(client) == LIMIT
    (record,) = activities(client, tool="update_todo")
    assert record["outcome"] == "DONE", record


def test_ac26_4_time_change_of_scheduled_reminder_at_full_is_applied(
    client, fake_llm, container, clock
):
    """spec 5.3.4 5행, 5.3.3 1: 50개가 꽉 찬 채 이미 `SCHEDULED`인 할 일의 시각만 바꾸면 수가
    늘지 않으므로 대화(적용 단계)와 API 모두 적용된다."""
    seed_scheduled(container, "alice", LIMIT - 2)
    x = seed_todo(client, container, clock, "시각 바꿀 일")
    y = seed_todo(client, container, clock, "API로 바꿀 일")
    assert patch_remind(client, x["id"], "2026-12-21T09:00:00+09:00").status_code == 200
    assert patch_remind(client, y["id"], "2026-12-21T10:00:00+09:00").status_code == 200
    assert scheduled_count(client) == LIMIT
    conv = create_conversation(client)
    gate = gated_tool_send(fake_llm, tool_call("update_todo", todo_id=x["id"], remind_at=REMIND_A))

    chat = started(lambda: send(client, conv, "시각 바꿔 줘"))
    assert gate.reached.wait(10)
    assert patch_remind(client, y["id"], REMIND_B).status_code == 200
    gate.set()

    assert chat.result().status_code == 201
    assert todo_by_id(client, x["id"])["remind_at"] == REMIND_A_UTC
    assert todo_by_id(client, y["id"])["remind_at"] == "2026-12-13T01:00:00Z"
    assert scheduled_count(client) == LIMIT
    (record,) = activities(client, tool="update_todo")
    assert record["outcome"] == "DONE", record


# ---------------------------------------------------------------- 꼴 B·C: 동시에


def test_ac26_4_two_api_patches_at_once_never_exceed_limit(client, container, clock, caplog):
    """spec 5.3.4 3행: 49개 사용자로 `Barrier(2)` A·B PATCH, 20회(회마다 새 사용자).
    회마다 200 하나와 400 `INVALID_REQUEST` 하나, 50개."""
    caplog.set_level(logging.INFO)
    for i in range(BARRIER_ROUNDS):
        user = f"api{i}"
        seed_scheduled(container, user, 49)
        a = seed_todo(client, container, clock, "A", user=user)
        b = seed_todo(client, container, clock, "B", user=user)
        barrier = threading.Barrier(2)
        calls = [
            started(lambda t=t, u=user: patch_remind(client, t["id"], REMIND_A, user=u), barrier)
            for t in (a, b)
        ]
        statuses = sorted(c.result().status_code for c in calls)
        assert statuses == [200, 400], (i, statuses)
        assert_limit_error(next(c.resp for c in calls if c.resp.status_code == 400))
        assert scheduled_count(client, user) == LIMIT, i
    no_server_errors(caplog)


def test_ac26_4_api_patch_and_chat_apply_released_together_never_exceed_limit(
    client, fake_llm, container, clock, caplog
):
    """꼴 C(14장 READ COMMITTED에서만 생기는 꼴): 대화가 루프에서 A를 정한 채(49) 기다리다가
    API PATCH B와 장벽에 맞춰 함께 풀린다. 10회(회마다 새 사용자). 회마다 둘 중 정확히 하나만
    알림을 얻고 50개. 진 쪽은 API면 400, 대화면 그 묶음 `REMINDER_LIMIT`."""
    caplog.set_level(logging.INFO)
    for i in range(10):
        user = f"mix{i}"
        seed_scheduled(container, user, 49)
        a = seed_todo(client, container, clock, "A", user=user)
        b = seed_todo(client, container, clock, "B", user=user)
        conv = create_conversation(client, user)
        gate = gated_tool_send(
            fake_llm, tool_call("update_todo", todo_id=a["id"], remind_at=REMIND_A)
        )
        chat = started(lambda c=conv, u=user: send(client, c, "A 알림", user=u))
        assert gate.reached.wait(10)
        barrier = threading.Barrier(2)
        opener = started(gate.set, barrier)
        api = started(lambda t=b, u=user: patch_remind(client, t["id"], REMIND_B, user=u), barrier)

        api_resp = api.result()
        opener.result()
        assert chat.result().status_code == 201
        chat_won = todo_by_id(client, a["id"], user)["reminder_state"] == "SCHEDULED"
        api_won = api_resp.status_code == 200
        assert chat_won != api_won, (i, chat_won, api_resp.status_code, api_resp.text)
        if chat_won:
            assert_limit_error(api_resp)
        else:
            assert_skipped_by_limit(client, "update_todo", user)
        assert scheduled_count(client, user) == LIMIT, i
    no_server_errors(caplog)


def test_ac26_4_two_app_instances_patch_at_once_never_exceed_limit(
    client, container, clock, settings, fake_llm, caplog
):
    """14장 "여러 파드: 권고 잠금은 DB 하나에서 걸리므로 파드 수와 무관": 같은 DB를 쓰는 앱 둘
    (각자 엔진·연결 풀)에 `Barrier(2)`로 PATCH, 10회. 회마다 200 하나와 400 하나, 50개."""
    caplog.set_level(logging.INFO)
    other = create_app(settings=settings, llm=fake_llm, clock=clock)
    try:
        with TestClient(other, raise_server_exceptions=False) as client2:
            for i in range(10):
                user = f"pod{i}"
                seed_scheduled(container, user, 49)
                a = seed_todo(client, container, clock, "A", user=user)
                b = seed_todo(client, container, clock, "B", user=user)
                barrier = threading.Barrier(2)
                calls = [
                    started(lambda c=c, t=t, u=user: patch_remind(c, t["id"], REMIND_A, u), barrier)
                    for c, t in ((client, a), (client2, b))
                ]
                statuses = sorted(c.result().status_code for c in calls)
                assert statuses == [200, 400], (i, statuses)
                assert scheduled_count(client2, user) == LIMIT, i
    finally:
        other.state.container.engine.dispose()
    no_server_errors(caplog)


# ---------------------------------------------------------------- 반복 이어받기 (3.1 셋째 경로)


def seed_daily_with_fired_reminder(client, container, clock, user: str = "alice") -> dict[str, Any]:
    """CLAUDE.md "반복 할 일 직접 넣기"·"알림 보내기": 매일 반복, 오늘(12-12) 기한, 12:30 KST 알림을
    보내 `SENT`로 둔다(그래야 이 회차는 보내기 전 수에 들지 않는다, KAN-47 3.4).
    다음 회차 이어받기 알림은 12-13 12:30 KST(`2026-12-13T03:30:00Z`, KAN-47 3.5)."""
    with container.uow_factory(write=True) as uow:
        container.todo_service.add(
            uow,
            user,
            "매일 운동",
            "2026-12-12",
            {"kind": "DAILY"},
            remind_at="2026-12-12T12:30:00+09:00",
        )
        uow.commit()
    clock.set(datetime(2026, 12, 12, 3, 31, tzinfo=UTC))
    container.reminders.run_due()
    (r,) = [t for t in todos(client, user) if t["title"] == "매일 운동"]
    assert r["reminder_state"] == "SENT", r
    return r


def next_occurrence(client, user: str = "alice") -> dict[str, Any]:
    (nxt,) = [
        t
        for t in todos(client, user, "OPEN")
        if t["title"] == "매일 운동" and t["due_date"] == "2026-12-13"
    ]
    return nxt


def test_ac26_4_control_repeat_carry_keeps_reminder_when_there_is_room(
    client, fake_llm, container, clock
):
    """대조: 경합 없이 49개에서 대화로 반복 할 일을 끝내면 다음 회차가 알림을 이어받아 50개."""
    r = seed_daily_with_fired_reminder(client, container, clock)
    seed_scheduled(container, "alice", 49)
    conv = create_conversation(client)
    fake_llm.queue(tool_response(tool_call("complete_todo", todo_id=r["id"])), "끝냈어요.")
    assert send(client, conv, "운동 끝").status_code == 201

    nxt = next_occurrence(client)
    assert nxt["reminder_state"] == "SCHEDULED" and nxt["remind_at"] == "2026-12-13T03:30:00Z"
    assert scheduled_count(client) == LIMIT


def test_ac26_4_chat_repeat_carry_drops_reminder_when_api_takes_50th(
    client, fake_llm, container, clock, caplog
):
    """spec 5.3.4 6행, 5.3.3 3: 대화로 반복 할 일을 끝내는 동안(루프는 49를 보고 이어받기 알림을
    정함) API로 50번째 → 적용 단계에서 다음 회차는 생기고 알림만 빠진다. 50개.
    묶음은 건너뛰지 않으므로 완료는 적용되고 활동 기록은 `DONE`."""
    caplog.set_level(logging.INFO)
    r = seed_daily_with_fired_reminder(client, container, clock)
    seed_scheduled(container, "alice", 49)
    b = seed_todo(client, container, clock, "보험 서류")
    conv = create_conversation(client)
    gate = gated_tool_send(fake_llm, tool_call("complete_todo", todo_id=r["id"]))

    chat = started(lambda: send(client, conv, "운동 끝"))
    assert gate.reached.wait(10)
    assert patch_remind(client, b["id"], REMIND_B).status_code == 200
    gate.set()

    assert chat.result().status_code == 201
    assert todo_by_id(client, r["id"])["status"] == "DONE"
    nxt = next_occurrence(client)
    assert nxt["remind_at"] is None and nxt["reminder_state"] is None, nxt
    assert scheduled_count(client) == LIMIT
    (record,) = activities(client, tool="complete_todo")
    assert record["outcome"] == "DONE", record
    assert skip_lines(caplog, "complete_todo") == []
    no_server_errors(caplog)


def test_ac26_4_service_repeat_carry_takes_50th_while_chat_waits_then_chat_skips(
    client, fake_llm, container, clock
):
    """3.1 셋째 경로가 50번째를 쓰는 쪽: 대화가 A를 정한 채 기다리는 동안 반복 할 일을
    `TodoService.complete`(CLAUDE.md "반복 할 일 직접 넣기")로 끝내 다음 회차가 알림을 이어받음(50)
    → 대화 적용은 A 묶음을 건너뛴다. 50개."""
    r = seed_daily_with_fired_reminder(client, container, clock)
    seed_scheduled(container, "alice", 49)
    a = seed_todo(client, container, clock, "치과 예약 전화")
    conv = create_conversation(client)
    gate = gated_tool_send(fake_llm, tool_call("update_todo", todo_id=a["id"], remind_at=REMIND_A))

    chat = started(lambda: send(client, conv, "치과 알림"))
    assert gate.reached.wait(10)
    with container.uow_factory(write=True) as uow:
        container.todo_service.complete(uow, "alice", r["id"])
        uow.commit()
    assert next_occurrence(client)["reminder_state"] == "SCHEDULED"
    gate.set()

    assert chat.result().status_code == 201
    assert todo_by_id(client, a["id"])["reminder_state"] is None
    assert scheduled_count(client) == LIMIT
    assert_skipped_by_limit(client, "update_todo")


# ---------------------------------------------------------------- PostgreSQL: 한도 잠금 (5.3.2)


@pytest.mark.pg
@pytest.mark.parametrize("db", ["pg"], indirect=True)
def test_ac26_4_api_and_chat_apply_both_wait_on_quota_lock_then_one_wins(
    client, fake_llm, container, clock, db, pg_admin, caplog
):
    """spec 5.3.2·8.2: 같은 사용자의 한도 잠금을 다른 연결이 쥐면 API PATCH(세기 전)와 대화 적용
    (`apply_groups` 전) 둘 다 그 잠금에서 기다린다. 놓으면 하나만 이기고 50개(5.3.4 4행의 꼴)."""
    caplog.set_level(logging.INFO)
    seed_scheduled(container, "alice", 49)
    a = seed_todo(client, container, clock, "치과 예약 전화")
    b = seed_todo(client, container, clock, "보험 서류")
    conv = create_conversation(client)
    fake_llm.queue(
        tool_response(tool_call("update_todo", todo_id=a["id"], remind_at=REMIND_A)), "정했어요."
    )

    with held_quota_lock(db, "alice") as release:
        chat = started(lambda: send(client, conv, "치과 알림"))
        api = started(lambda: patch_remind(client, b["id"], REMIND_B))
        wait_for_lock_wait(pg_admin, database_name(db), timeout=10, count=2)
        assert chat.is_alive() and api.is_alive()
        release()
        api_resp = api.result()
        chat_resp = chat.result()

    assert chat_resp.status_code == 201, chat_resp.text
    chat_won = todo_by_id(client, a["id"])["reminder_state"] == "SCHEDULED"
    assert chat_won != (api_resp.status_code == 200), (chat_won, api_resp.text)
    if chat_won:
        assert_limit_error(api_resp)
    else:
        assert_skipped_by_limit(client, "update_todo")
    assert scheduled_count(client) == LIMIT
    no_server_errors(caplog)


@pytest.mark.pg
@pytest.mark.parametrize("db", ["pg"], indirect=True)
def test_ac26_4_quota_lock_does_not_block_other_users_or_non_increasing_changes(
    client, fake_llm, container, clock, db
):
    """spec 3.1 끝 문단·13장: 알림을 끄기·완료·삭제, 알림 없는 수정, 다른 사용자의 알림 정하기는
    alice의 한도 잠금을 기다리지 않는다(각각 2초 안)."""
    seed_scheduled(container, "alice", 3)
    alice_todos = {t["title"]: t for t in todos(client, "alice")}
    plain = seed_todo(client, container, clock, "제목 바꿀 일")
    gone = seed_todo(client, container, clock, "지울 일")
    bob_todo = seed_todo(client, container, clock, "bob 일", user="bob")
    conv = create_conversation(client)
    fake_llm.queue(
        tool_response(tool_call("complete_todo", todo_id=alice_todos["예정 2"]["id"])), "끝냈어요."
    )

    def timed(fn: Callable[[], Any]) -> Any:
        call = started(fn)
        call.join(NOT_BLOCKED_S)
        assert not call.is_alive(), "한도 잠금을 기다렸다"
        return call.result()

    with held_quota_lock(db, "alice"):
        assert (
            timed(lambda: patch_remind(client, bob_todo["id"], REMIND_A, user="bob")).status_code
            == 200
        )
        title = timed(
            lambda: client.patch(f"/v1/todos/{plain['id']}", json={"title": "새 제목"}, headers=h())
        )
        assert title.status_code == 200, title.text
        off = timed(lambda: patch_remind(client, alice_todos["예정 0"]["id"], None))
        assert off.status_code == 200, off.text
        deleted = timed(lambda: client.delete(f"/v1/todos/{gone['id']}", headers=h()))
        assert deleted.status_code in (200, 204), deleted.text
        assert timed(lambda: send(client, conv, "예정 2 끝")).status_code == 201

    assert todo_by_id(client, alice_todos["예정 2"]["id"])["status"] == "DONE"
    assert todo_by_id(client, alice_todos["예정 2"]["id"])["reminder_state"] == "CANCELLED"
    assert scheduled_count(client) == 1


@pytest.mark.pg
@pytest.mark.parametrize("db", ["pg"], indirect=True)
def test_ac26_4_chat_apply_retry_after_seq_conflict_recounts_limit(
    client, fake_llm, container, clock, db, pg_admin, caplog
):
    """적용 트랜잭션이 순번 충돌로 한 번 다시 할 때(KAN-23 4.4, spec 5.2)도 한도를 다시 센다:
    대화 적용이 순번에서 막힌 동안 API가 50번째를 노리고, 잡은 쪽이 커밋해 대화가 다시 한다.
    어느 차례든 둘 중 하나만 이기고 50개, 500 없음."""
    caplog.set_level(logging.INFO)
    seed_scheduled(container, "alice", 49)
    a = seed_todo(client, container, clock, "치과 예약 전화")
    b = seed_todo(client, container, clock, "보험 서류")
    conv = create_conversation(client)
    fake_llm.queue(
        tool_response(tool_call("update_todo", todo_id=a["id"], remind_at=REMIND_A)), "정했어요."
    )

    with hold_message_insert(container.engine, conv, "alice") as held:
        chat = started(lambda: send(client, conv, "치과 알림"))
        wait_for_lock_wait(pg_admin, database_name(db), timeout=10)
        api = started(lambda: patch_remind(client, b["id"], REMIND_B))
        time.sleep(0.3)  # API가 잠금에서 기다리든 먼저 커밋하든 결과 불변식은 같다
        held.commit()
        api_resp = api.result()
        chat_resp = chat.result()

    assert chat_resp.status_code == 201, chat_resp.text
    chat_won = todo_by_id(client, a["id"])["reminder_state"] == "SCHEDULED"
    assert chat_won != (api_resp.status_code == 200), (chat_won, api_resp.text)
    if not chat_won:
        assert_skipped_by_limit(client, "update_todo")
    assert scheduled_count(client) == LIMIT
    no_server_errors(caplog)
