"""KAN-38 인수 테스트: R-6(적용 전 전송 표시 소유 확인), R-5(실패 처리에서 표시를 먼저 풀기).

기대값: docs/specs/KAN-36/spec.md 6장(6.1 R-5, 6.2 R-6), 8장 R-5·R-6 행,
정책서 POL-8(실패하면 도구 변경 반영 안 됨, 503 `LLM_UNAVAILABLE`), POL-39(같은 사용자 409),
docs/specs/KAN-23/spec.md(전송 표시 만료 60초).

하네스: CLAUDE.md "가짜 어댑터 사용법"과 PR #28 본문 "QA에 넘길 것"에 적힌 방법만 쓴다.
- 파일 SQLite: `settings` 픽스처를 덮는다(메모리 SQLite는 동시 요청을 재현하지 못한다).
- LLM에서 막아 두기: `FakeStep(wait=threading.Event(), response=...)`. 모든 대기에 시간 제한.
- 전송 표시·활동 기록 읽기: `SendLeaseRow`, `ActivityRecordRow`를 `container.uow_factory()`로.
- R-5의 "활동 기록 저장 실패"는 문서에 적힌 `ActivityRecordRow`의 테이블을 잠시 지워 만든다
  (애플리케이션 코드는 보지 않는다).
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from typing import Any

import pytest

from app.adapters.outbound.llm.fake import FakeStep
from app.adapters.outbound.persistence.orm import ActivityRecordRow, SendLeaseRow
from app.application.ports import LlmResponse
from app.config import Settings
from tests.acceptance.helpers import (
    assert_error,
    create_conversation,
    history,
    send,
    todos,
    tool_call,
    tool_response,
)

WAIT_S = 5.0  # 스레드·조건 대기 상한. FakeStep 자체 상한(10초)보다 짧다.
LEASE_EXPIRED_S = 91  # 전송 표시 만료 90초(KAN-46 spec 8장 Q-24, SEND_LEASE_SECONDS 기본값) + 1


@pytest.fixture
def settings(db) -> Settings:
    # KAN-55 spec 5.1.4: 같은 테스트를 [sqlite](파일 SQLite, 이전과 같음)·[pg]로 돈다
    # spec 8장 R-6 "파일 SQLite"
    return Settings(_env_file=None, database_url=db, llm_provider="fake")


class Background:
    """요청 하나를 다른 스레드에서 보낸다. join은 시간 제한이 있다."""

    def __init__(self, fn: Callable[[], Any]) -> None:
        self.result: Any = None
        self.error: BaseException | None = None

        def run() -> None:
            try:
                self.result = fn()
            except BaseException as exc:  # pragma: no cover - 실패 진단용
                self.error = exc

        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()

    def join(self) -> Any:
        self.thread.join(WAIT_S)
        assert not self.thread.is_alive(), "백그라운드 요청이 시간 안에 끝나지 않았다"
        if self.error is not None:
            raise self.error
        return self.result


def wait_until(cond: Callable[[], bool], what: str) -> None:
    deadline = time.monotonic() + WAIT_S
    while time.monotonic() < deadline:
        if cond():
            return
        time.sleep(0.01)
    raise AssertionError(f"시간 안에 조건이 채워지지 않았다: {what}")


def wait_llm_calls(fake_llm, n: int) -> None:
    wait_until(lambda: len(fake_llm.calls) >= n, f"LLM 호출 {n}번")


def lease_count(container, user: str = "alice") -> int:
    with container.uow_factory() as uow:
        return uow.session.query(SendLeaseRow).filter_by(user_id=user).count()


def activity_rows(container, user: str = "alice") -> list[dict[str, Any]]:
    """CLAUDE.md "활동 기록 읽기"."""
    with container.uow_factory() as uow:
        rows = (
            uow.session.query(ActivityRecordRow)
            .filter(ActivityRecordRow.user_id == user)
            .order_by(ActivityRecordRow.attempted_at, ActivityRecordRow.seq)
            .all()
        )
        out = [
            {c.name: getattr(r, c.name) for c in ActivityRecordRow.__table__.columns} for r in rows
        ]
        uow.session.expunge_all()
    return out


def records_by_request(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        groups.setdefault(r["request_id"], []).append(r)
    return groups


def user_messages(client, conv_id: str, user: str = "alice") -> list[str]:
    return [m["content"] for m in history(client, conv_id, user) if m["role"] == "user"]


def _start_first_blocked_after_add_todo(client, fake_llm, conv_id: str):
    """첫 요청: 각본 add_todo("우유 사기") → (두 번째 LLM 호출에서 막힘) → 텍스트."""
    gate = threading.Event()
    calls_before = len(fake_llm.calls)
    fake_llm.queue(tool_response(tool_call("add_todo", title="우유 사기")))
    fake_llm.extend([FakeStep(wait=gate, response=LlmResponse(text="우유를 추가했어요."))])
    first = Background(lambda: send(client, conv_id, "우유 사기 추가해줘"))
    wait_llm_calls(fake_llm, calls_before + 2)  # 도구 실행 뒤 두 번째 LLM 호출에서 대기 중
    return gate, first


# --- R-6 (spec 6.2, 8장 R-6 행) ---------------------------------------------


def test_r6_first_request_that_lost_its_lease_saves_nothing_and_returns_503(
    client, fake_llm, clock, container, caplog
):
    """첫 요청이 LLM에서 기다리는 동안 표시가 만료되고 두 번째 요청이 표시를 잡는다.
    첫 요청을 놓으면 503, 첫 요청의 할 일·메시지 없음, 활동 기록 CANCELLED, 두 번째 201 그대로."""
    caplog.set_level(logging.INFO)
    conv_id = create_conversation(client)
    gate, first = _start_first_blocked_after_add_todo(client, fake_llm, conv_id)
    try:
        assert first.thread.is_alive(), "첫 요청은 아직 LLM에서 기다리고 있어야 한다"
        clock.advance(seconds=LEASE_EXPIRED_S)

        # 두 번째 요청: 만료된 표시를 잡고 add_todo("빵 사기") → 텍스트로 끝난다
        fake_llm.queue(tool_response(tool_call("add_todo", title="빵 사기")), "빵을 추가했어요.")
        second = send(client, conv_id, "빵 사기 추가해줘")
        assert second.status_code == 201, second.text
        assert first.thread.is_alive(), "두 번째 요청이 끝날 때까지 첫 요청은 기다리는 중이다"
    finally:
        gate.set()

    first_resp = first.join()
    assert_error(first_resp, 503, "LLM_UNAVAILABLE")

    # 첫 요청의 도구 변경은 반영되지 않고, 두 번째 결과는 그대로다 (POL-8)
    assert [t["title"] for t in todos(client)] == ["빵 사기"]
    assert user_messages(client, conv_id) == ["빵 사기 추가해줘"], "첫 요청 메시지는 저장 안 됨"
    assistant = [m["content"] for m in history(client, conv_id) if m["role"] == "assistant"]
    assert assistant == ["빵을 추가했어요."]

    # 활동 기록: 첫 요청은 CANCELLED, 두 번째는 APPLIED
    groups = records_by_request(activity_rows(container))
    assert len(groups) == 2, groups
    by_title = {g[0]["target_title"]: g for g in groups.values()}
    (milk,) = by_title["우유 사기"]
    (bread,) = by_title["빵 사기"]
    assert milk["tool_name"] == "add_todo"
    assert milk["state"] == "CANCELLED"
    assert bread["tool_name"] == "add_todo"
    assert bread["state"] == "APPLIED"
    assert bread["target_todo_id"] == todos(client)[0]["id"]

    # 로그 (spec 6.2)
    messages = [r.getMessage() for r in caplog.records]
    assert "apply aborted reason=lease_lost" in messages

    # 첫 요청의 실패 처리는 두 번째 요청이 풀어 둔 상태를 바꾸지 않는다
    assert lease_count(container) == 0
    again = send(client, conv_id, "다시")
    assert again.status_code == 201, again.text


def test_r6_failed_first_request_does_not_release_the_second_requests_lease(
    client, fake_llm, clock, container
):
    """spec 6.2 "표시 풀기는 lease_id가 다르면 아무것도 지우지 않는다".
    두 번째 요청이 아직 표시를 잡고 기다리는 중에 첫 요청이 503으로 끝나도, 세 번째 요청은 409."""
    conv_id = create_conversation(client)
    gate1, first = _start_first_blocked_after_add_todo(client, fake_llm, conv_id)
    gate2 = threading.Event()
    try:
        clock.advance(seconds=LEASE_EXPIRED_S)
        calls_before = len(fake_llm.calls)
        fake_llm.queue(tool_response(tool_call("add_todo", title="빵 사기")))
        fake_llm.extend([FakeStep(wait=gate2, response=LlmResponse(text="빵을 추가했어요."))])
        second = Background(lambda: send(client, conv_id, "빵 사기 추가해줘"))
        wait_llm_calls(fake_llm, calls_before + 2)  # 두 번째 요청도 LLM에서 대기 중

        gate1.set()
        assert_error(first.join(), 503, "LLM_UNAVAILABLE")
        assert second.thread.is_alive()

        # 두 번째 요청의 표시는 남아 있다 (POL-39)
        assert lease_count(container) == 1
        third = send(client, conv_id, "세 번째")
        assert_error(third, 409, "SEND_IN_PROGRESS")
    finally:
        gate1.set()
        gate2.set()

    assert second.join().status_code == 201
    assert [t["title"] for t in todos(client)] == ["빵 사기"]
    assert user_messages(client, conv_id) == ["빵 사기 추가해줘"]
    assert lease_count(container) == 0


def test_r6_request_whose_lease_expired_without_takeover_also_returns_503(
    client, fake_llm, clock, container
):
    """spec 6.2 `holds`: 행이 있고 lease_id가 같고 `expires_at > now`일 때만 소유.
    아무도 가져가지 않았어도 만료된 표시는 소유가 아니므로 적용하지 않고 503."""
    conv_id = create_conversation(client)
    gate, first = _start_first_blocked_after_add_todo(client, fake_llm, conv_id)
    try:
        clock.advance(seconds=LEASE_EXPIRED_S)
    finally:
        gate.set()

    assert_error(first.join(), 503, "LLM_UNAVAILABLE")
    assert todos(client) == []
    assert history(client, conv_id) == []
    (row,) = activity_rows(container)
    assert row["state"] == "CANCELLED"
    assert lease_count(container) == 0
    assert send(client, conv_id, "다시").status_code == 201


# --- R-5 (spec 6.1, 8장 R-5 행) ---------------------------------------------


def test_r5_activity_save_failure_still_releases_lease_so_next_send_is_201(
    client, fake_llm, container, caplog
):
    """LLM 실패 + 활동 기록 저장 실패 → 503, 바로 다음 전송이 409가 아니라 201 (spec 8장 R-5).

    활동 기록 저장 실패는 첫 요청이 LLM에서 기다리는 동안 활동 기록 테이블을 지워서 만든다.
    503 뒤 테이블을 다시 만들고 다음 전송을 보낸다(시계는 움직이지 않는다)."""
    caplog.set_level(logging.WARNING)
    conv_id = create_conversation(client)
    gate = threading.Event()
    fake_llm.queue(tool_response(tool_call("add_todo", title="우유 사기")))
    fake_llm.extend([FakeStep(wait=gate, error=TimeoutError())])
    table = ActivityRecordRow.__table__
    engine = container.engine
    first = Background(lambda: send(client, conv_id, "우유 사기 추가해줘"))
    try:
        wait_llm_calls(fake_llm, 2)
        table.drop(engine)
    finally:
        gate.set()

    try:
        resp = first.join()
    finally:
        table.create(engine, checkfirst=True)

    assert_error(resp, 503, "LLM_UNAVAILABLE")
    messages = [r.getMessage() for r in caplog.records]
    assert "activity save failed" in messages, "활동 기록 저장이 실제로 실패해야 R-5 조건이다"
    assert lease_count(container) == 0, "전송 표시는 먼저 풀려 있어야 한다"
    assert todos(client) == []

    again = send(client, conv_id, "다시")
    assert again.status_code == 201, again.text
