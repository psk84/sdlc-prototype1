"""KAN-55 PR 2 인수 테스트 (QA): `AC26-2`·`AC26-3` 분석 리포트 높음 2건과 승인 결정 순번 충돌.

AC26-2 (docs/planning/01-requirements.md S26): Given 한 사용자가 답을 기다리는 동안(LLM 대기 중),
When 다른 사용자가 할 일을 바꾸거나 메시지를 보내면, Then 기다리지 않고 처리되며
`database is locked`나 500이 없다.
AC26-3: Given 하루 한도가 1개 남은 사용자, When 거의 동시에 두 번 보내면(같은 대화·다른 대화),
Then 하루 100개를 넘지 않고, 메시지 차례 번호 중복으로 500이 나지 않는다. 넘는 쪽은
`SEND_IN_PROGRESS`(409)나 `DAILY_LIMIT_EXCEEDED`(429)다.

기대값은 KAN-55 spec 5.2(5.2.1·5.2.2·5.2.3), 8.2 경합 표, 12장 로그, 14장(READ COMMITTED),
KAN-23 spec 4.2·4.4(3단계, 한도 다시 세기, 순번 충돌 한 번 다시), KAN-36 spec 4.5·4.7·5.2
(승인 결정 3단계, 알림 문구, 활동 기록 1개)에서 가져온다.
쓰는 것: 공개 HTTP API, 하네스(FakeLlm `FakeStep(wait=...)`, FixedClock, `db`·`pg_url`·`pg_admin`
fixture, `tests.pg`의 `hold_message_insert`·`wait_for_lock_wait`), CLAUDE.md "가짜 어댑터 사용법"의
할 일·승인 요청·알림 직접 넣기, `tests/pg.py`에 적힌 `messages` 칼럼을 쓰는 SQL 읽기·넣기.
애플리케이션 코드와 Dev의 테스트(`test_ac26_analysis_high.py`, `test_approval_service_retry.py`)는
읽지 않았다.

`[sqlite]`는 기본 실행(`test` 잡), `[pg]`와 `pg` 표시 테스트는 CI `pg` 잡에서 돈다.
"""

from __future__ import annotations

import logging
import threading
import time
import uuid
from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import DateTime, bindparam, text

from app.adapters.outbound.llm.fake import FakeStep
from app.application.ports import LlmResponse
from app.config import Settings
from tests.acceptance.approval_helpers import (
    NOTICE_DELETED,
    NOTICE_DENIED,
    activity_rows,
    approval_row,
    decide,
    seed_approval,
    seed_todo,
)
from tests.acceptance.helpers import (
    assert_error,
    create_conversation,
    h,
    history,
    send,
    todos,
    tool_call,
    tool_response,
)
from tests.pg import database_name, hold_message_insert, wait_for_lock_wait

# 정책서 POL-8·KAN-4 spec: 하루 사용자 메시지 100개 (KST 하루)
DAILY_LIMIT = 100
# spec 5.2.1 3: 다른 사용자의 요청은 각각 2초 안에
NOT_BLOCKED_S = 2.0
# spec 5.2.2 표: 장벽 동시 전송 20회
BARRIER_ROUNDS = 20
# spec 12장, KAN-23 spec 4.4: 순번 충돌 다시 하기 로그 문장
RETRY_LINE = "apply retry reason=seq_conflict"
JOIN_S = 15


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
    """요청 하나를 스레드로 보내고 응답과 걸린 시간을 담는다."""

    def __init__(self, fn: Callable[[], Any], start_barrier: threading.Barrier | None = None):
        super().__init__(daemon=True)
        self._fn = fn
        self._barrier = start_barrier
        self.resp: Any = None
        self.error: BaseException | None = None
        self.elapsed: float | None = None

    def run(self) -> None:
        try:
            if self._barrier is not None:
                self._barrier.wait(10)
            started = time.monotonic()
            self.resp = self._fn()
            self.elapsed = time.monotonic() - started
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


def seed_user_messages(client, container, clock, user: str, n: int) -> None:
    """spec 5.2.2 준비: 오늘 사용자 메시지 n개를 저장소에 직접 넣는다(공개 API로 만든 별도 대화,
    순번 1..n). 칼럼은 `tests/pg.py` `hold_message_insert`와 같다.
    시각은 FixedClock의 지금(KST 오늘).
    """
    conv_id = create_conversation(client, user, title="한도 준비")
    with container.engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO messages (id, conversation_id, user_id, role, content, seq, "
                "created_at) VALUES (:id, :c, :u, 'user', :content, :seq, :at)"
            ).bindparams(bindparam("at", type_=DateTime())),  # ORM과 같은 저장 형식
            [
                {
                    "id": str(uuid.uuid4()),
                    "c": conv_id,
                    "u": user,
                    "content": f"준비 {i}",
                    "seq": i,
                    "at": clock.now(),
                }
                for i in range(1, n + 1)
            ],
        )


def user_message_count(container, user: str) -> int:
    """하루 한도가 세는 것: 그 사용자의 `role = user` 메시지(모두 오늘)."""
    with container.engine.connect() as conn:
        return conn.execute(
            text("SELECT count(*) FROM messages WHERE user_id = :u AND role = 'user'"),
            {"u": user},
        ).scalar_one()


def seqs(container, conv_id: str) -> list[int]:
    with container.engine.connect() as conn:
        return list(
            conn.execute(
                text("SELECT seq FROM messages WHERE conversation_id = :c ORDER BY seq"),
                {"c": conv_id},
            ).scalars()
        )


def message_seq(container, message_id: str) -> int:
    with container.engine.connect() as conn:
        return conn.execute(
            text("SELECT seq FROM messages WHERE id = :id"), {"id": message_id}
        ).scalar_one()


def retry_lines(caplog: pytest.LogCaptureFixture) -> int:
    return sum(1 for r in caplog.records if r.getMessage() == RETRY_LINE)


def no_server_errors(caplog: pytest.LogCaptureFixture) -> None:
    assert "database is locked" not in caplog.text
    assert "INTERNAL_ERROR" not in caplog.text


# ---------------------------------------------------------------- AC26-2


def test_ac26_2_other_user_patch_and_send_not_blocked_while_llm_waits(
    client, fake_llm, container, clock, caplog
):
    """spec 5.2.1: alice가 LLM에서 기다리는 동안 bob의 PATCH·메시지가 각각 2초 안에 200·201."""
    caplog.set_level(logging.INFO)
    bob_todo = seed_todo(client, container, clock, "bob 보고서", user="bob")
    alice_conv = create_conversation(client, "alice")
    bob_conv = create_conversation(client, "bob")
    gate = Gate()
    fake_llm.extend([FakeStep(wait=gate, response=LlmResponse(text="alice 답"))])

    alice = started(lambda: send(client, alice_conv, "느린 질문", user="alice"))
    try:
        assert gate.reached.wait(10), "alice 요청이 LLM 단계에 닿지 않았다"
        fake_llm.queue("bob 답")
        patch = started(
            lambda: client.patch(
                f"/v1/todos/{bob_todo['id']}", json={"title": "bob 보고서 v2"}, headers=h("bob")
            )
        )
        patched = patch.result()
        msg = started(lambda: send(client, bob_conv, "안녕", user="bob"))
        sent = msg.result()
    finally:
        gate.set()
    alice_resp = alice.result()

    assert patched.status_code == 200, patched.text
    assert patch.elapsed < NOT_BLOCKED_S, patch.elapsed
    assert sent.status_code == 201, sent.text
    assert msg.elapsed < NOT_BLOCKED_S, msg.elapsed
    assert alice_resp.status_code == 201, alice_resp.text
    # 저장 결과: bob의 변경과 메시지, alice의 답이 모두 남는다
    assert [t["title"] for t in todos(client, "bob")] == ["bob 보고서 v2"]
    assert [m["content"] for m in history(client, bob_conv, "bob")] == ["안녕", "bob 답"]
    assert [m["content"] for m in history(client, alice_conv, "alice")] == ["느린 질문", "alice 답"]
    no_server_errors(caplog)


def test_ac26_2_other_user_not_blocked_while_llm_waits_after_a_tool_round(
    client, fake_llm, container, clock, caplog
):
    """KAN-23 4.3: alice의 도구(add_todo)가 이미 실행된 뒤 두 번째 LLM 호출에서 기다려도
    쓰기 트랜잭션을 쥐지 않는다. bob의 PATCH·도구 메시지가 2초 안에 끝나고 둘 다 저장된다."""
    caplog.set_level(logging.INFO)
    bob_todo = seed_todo(client, container, clock, "bob 할 일", user="bob")
    alice_conv = create_conversation(client, "alice")
    bob_conv = create_conversation(client, "bob")
    gate = Gate()
    fake_llm.queue(tool_response(tool_call("add_todo", title="alice 우유")))
    fake_llm.extend([FakeStep(wait=gate, response=LlmResponse(text="추가했어요"))])

    alice = started(lambda: send(client, alice_conv, "우유 추가해 줘", user="alice"))
    try:
        assert gate.reached.wait(10), "alice 요청이 두 번째 LLM 호출에 닿지 않았다"
        patch = started(
            lambda: client.patch(
                f"/v1/todos/{bob_todo['id']}", json={"title": "bob 할 일 수정"}, headers=h("bob")
            )
        )
        patched = patch.result()
        fake_llm.queue(tool_response(tool_call("add_todo", title="bob 빵")), "bob 추가")
        msg = started(lambda: send(client, bob_conv, "빵 추가해 줘", user="bob"))
        sent = msg.result()
    finally:
        gate.set()
    alice_resp = alice.result()

    assert (patched.status_code, sent.status_code) == (200, 201), (patched.text, sent.text)
    assert patch.elapsed < NOT_BLOCKED_S and msg.elapsed < NOT_BLOCKED_S
    assert alice_resp.status_code == 201, alice_resp.text
    assert sorted(t["title"] for t in todos(client, "bob")) == ["bob 빵", "bob 할 일 수정"]
    assert [t["title"] for t in todos(client, "alice")] == ["alice 우유"]
    no_server_errors(caplog)


# ---------------------------------------------------------------- AC26-3 (전송, db 둘)


@pytest.mark.parametrize("second_target", ["same", "other"])
def test_ac26_3_last_slot_second_send_while_first_waits(
    client, fake_llm, container, clock, caplog, second_target
):
    """spec 5.2.2: 남은 1개. 첫 전송이 LLM에서 기다리는 동안 두 번째(같은·다른 대화)는 409,
    첫 전송 201, 세 번째는 429. 오늘 사용자 메시지는 정확히 100개."""
    caplog.set_level(logging.INFO)
    seed_user_messages(client, container, clock, "alice", DAILY_LIMIT - 1)
    conv = create_conversation(client, "alice")
    other = create_conversation(client, "alice")
    target = conv if second_target == "same" else other
    gate = Gate()
    fake_llm.extend([FakeStep(wait=gate, response=LlmResponse(text="마지막 답"))])

    first = started(lambda: send(client, conv, "마지막 한 개"))
    try:
        assert gate.reached.wait(10), "첫 전송이 LLM 단계에 닿지 않았다"
        second = send(client, target, "동시에 두 번째")
    finally:
        gate.set()
    first_resp = first.result()
    third = send(client, other, "세 번째")

    assert_error(second, 409, "SEND_IN_PROGRESS")
    assert first_resp.status_code == 201, first_resp.text
    assert_error(third, 429, "DAILY_LIMIT_EXCEEDED")
    assert user_message_count(container, "alice") == DAILY_LIMIT
    # 넘친 쪽은 아무것도 저장하지 않는다
    assert [m["content"] for m in history(client, conv)] == ["마지막 한 개", "마지막 답"]
    assert history(client, other) == []
    no_server_errors(caplog)


def test_ac26_3_barrier_rounds_never_exceed_daily_limit(client, container, clock, caplog):
    """spec 5.2.2: 남은 1개인 사용자가 장벽에 맞춰 두 번 보낸다(문 없음), 20회(회마다 새 사용자,
    짝수 회는 같은 대화, 홀수 회는 다른 대화). 회마다 201 정확히 하나, 다른 쪽은 409·429, 500 없음,
    사용자마다 100개."""
    caplog.set_level(logging.INFO)
    for i in range(BARRIER_ROUNDS):
        user = f"user{i:02d}"
        seed_user_messages(client, container, clock, user, DAILY_LIMIT - 1)
        a = create_conversation(client, user)
        b = a if i % 2 == 0 else create_conversation(client, user)
        barrier = threading.Barrier(2)
        calls = [
            started(lambda c=c, u=user: send(client, c, "동시에", user=u), barrier) for c in (a, b)
        ]
        resps = [c.result() for c in calls]

        codes = sorted(r.status_code for r in resps)
        assert codes.count(201) == 1, (i, [r.text for r in resps])
        (loser,) = [r for r in resps if r.status_code != 201]
        assert (loser.status_code, loser.json()["error"]["code"]) in {
            (409, "SEND_IN_PROGRESS"),
            (429, "DAILY_LIMIT_EXCEEDED"),
        }, (i, loser.text)
        assert user_message_count(container, user) == DAILY_LIMIT, i
    no_server_errors(caplog)


# ---------------------------------------------------------------- AC26-3 (순번 충돌, pg만)


def _assert_contiguous(values: list[int]) -> None:
    assert values == list(range(1, len(values) + 1)), values


@pytest.mark.pg
@pytest.mark.parametrize("db", ["pg"], indirect=True)
def test_ac26_3_send_apply_retries_when_seq_held_before_send(
    client, fake_llm, container, pg_admin, db, caplog
):
    """spec 5.2.2 `held_seq`: 그 대화의 다음 순번을 다른 트랜잭션이 잡아 둔 채 전송 → 잡은 쪽 커밋.
    전송은 201, 순번은 겹치지 않고 연속, 다시 하기 로그 한 줄."""
    caplog.set_level(logging.INFO)
    conv = create_conversation(client, "alice")
    fake_llm.queue("답")
    with hold_message_insert(container.engine, conv, "alice") as held:
        call = started(lambda: send(client, conv, "보낸 말"))
        wait_for_lock_wait(pg_admin, database_name(db))
        held.commit()
    resp = call.result()

    assert resp.status_code == 201, resp.text
    _assert_contiguous(seqs(container, conv))
    assert [m["content"] for m in history(client, conv)] == ["다른 알림", "보낸 말", "답"]
    assert retry_lines(caplog) == 1
    assert user_message_count(container, "alice") == 1


@pytest.mark.pg
@pytest.mark.parametrize("db", ["pg"], indirect=True)
def test_ac26_3_send_apply_retries_when_notice_lands_during_llm_wait(
    client, fake_llm, container, pg_admin, db, caplog
):
    """14장 READ COMMITTED: LLM 대기 중에 같은 대화에 다른 알림이 들어와 같은 순번을 잡는다
    (리마인더 확인 작업 꼴). 적용 단계가 그 순번에서 기다리다 충돌 → 한 번 다시 → 201."""
    caplog.set_level(logging.INFO)
    conv = create_conversation(client, "alice")
    send(client, conv, "처음")  # 순번 1·2
    gate = Gate()
    fake_llm.extend([FakeStep(wait=gate, response=LlmResponse(text="두 번째 답"))])
    call = started(lambda: send(client, conv, "두 번째"))
    try:
        assert gate.reached.wait(10)
        with hold_message_insert(container.engine, conv, "alice") as held:
            gate.set()
            wait_for_lock_wait(pg_admin, database_name(db))
            held.commit()
    finally:
        gate.set()
    resp = call.result()

    assert resp.status_code == 201, resp.text
    assert held.seq == 3
    _assert_contiguous(seqs(container, conv))
    assert [m["content"] for m in history(client, conv)][2:] == [
        "다른 알림",
        "두 번째",
        "두 번째 답",
    ]
    assert retry_lines(caplog) == 1


# ---------------------------------------------------------------- AC26-3 (승인 결정, pg만, 5.2.3)


def _approval(client, container, clock, title: str = "보고서") -> tuple[str, str, str]:
    """할 일 하나와 그 삭제 승인 요청(CLAUDE.md "승인 요청 만들기" 직접 넣기)."""
    todo = seed_todo(client, container, clock, title)
    conv = create_conversation(client, "alice")
    send(client, conv, "처음")  # 대화에 순번 1·2가 있게
    approval_id = seed_approval(container, clock, conv, todo["id"], title)
    return conv, todo["id"], approval_id


@pytest.mark.pg
@pytest.mark.parametrize("db", ["pg"], indirect=True)
@pytest.mark.parametrize("choice", ["ONCE", "DENY"])
def test_ac26_3_decision_retries_when_seq_held(
    client, container, clock, pg_admin, db, caplog, choice
):
    """spec 5.2.3: 승인 요청 → 그 대화 다음 순번을 잡음 → 다른 스레드에서 결정 → 잡은 쪽 커밋.
    결정 200, 알림 순번 = 잡은 순번 + 1, 상태 하나, 활동 기록은 두 번 쓰지 않는다
    (KAN-36 4.5: 허용은 `APPROVED` 1개, 거부는 쓰지 않음). 다시 하기 로그 한 줄. 표시도 풀린다."""
    caplog.set_level(logging.INFO)
    conv, todo_id, approval_id = _approval(client, container, clock)
    records_before = len(activity_rows(container))

    with hold_message_insert(container.engine, conv, "alice") as held:
        call = started(lambda: decide(client, approval_id, choice))
        wait_for_lock_wait(pg_admin, database_name(db))
        held.commit()
    resp = call.result()

    assert resp.status_code == 200, resp.text
    body = resp.json()
    expected_status = "ALLOWED" if choice == "ONCE" else "DENIED"
    expected_notice = (NOTICE_DELETED if choice == "ONCE" else NOTICE_DENIED).format(title="보고서")
    assert body["approval"]["status"] == expected_status
    assert body["notice_message"]["role"] == "notice"
    assert body["notice_message"]["content"] == expected_notice
    assert message_seq(container, body["notice_message"]["id"]) == held.seq + 1
    _assert_contiguous(seqs(container, conv))
    notices = [m for m in history(client, conv) if m["content"] == expected_notice]
    assert len(notices) == 1, notices
    assert approval_row(container, approval_id)["status"] == expected_status
    # spec 12장: 승인 결정의 다시 하기 줄은 INFO, 칸 없음(내용·제목 없음)
    assert [r.levelname for r in caplog.records if r.getMessage() == RETRY_LINE] == ["INFO"]

    records = activity_rows(container)
    if choice == "ONCE":
        assert todos(client) == []
        assert len(records) == records_before + 1
        new = [r for r in records if r["request_id"] == approval_id]
        assert [(r["decision"], r["seq"], r["state"]) for r in new] == [("APPROVED", 1, "APPLIED")]
    else:
        assert [t["id"] for t in todos(client)] == [todo_id]
        assert len(records) == records_before
    # 전송 표시가 풀려 바로 보낼 수 있다
    assert send(client, conv, "다음").status_code == 201
    assert "INTERNAL_ERROR" not in caplog.text


@pytest.mark.pg
@pytest.mark.parametrize("db", ["pg"], indirect=True)
def test_ac26_3_decision_without_conflict_takes_the_freed_seq_and_does_not_retry(
    client, container, clock, pg_admin, db, caplog
):
    """대조: 잡은 쪽이 되돌리면(충돌 없음) 결정은 기다렸다가 그 순번을 쓰고, 다시 하지 않는다."""
    caplog.set_level(logging.INFO)
    conv, _, approval_id = _approval(client, container, clock)

    with hold_message_insert(container.engine, conv, "alice") as held:
        call = started(lambda: decide(client, approval_id, "ONCE"))
        wait_for_lock_wait(pg_admin, database_name(db))
        held.rollback()
    resp = call.result()

    assert resp.status_code == 200, resp.text
    assert message_seq(container, resp.json()["notice_message"]["id"]) == held.seq
    _assert_contiguous(seqs(container, conv))
    assert retry_lines(caplog) == 0
    assert len([r for r in activity_rows(container) if r["request_id"] == approval_id]) == 1


@pytest.mark.pg
@pytest.mark.parametrize("db", ["pg"], indirect=True)
def test_ac26_3_decisions_racing_reminder_notices_never_500(client, container, clock, caplog):
    """spec 5.2 표 "(같은 뿌리) 승인 결정의 알림 저장": 같은 대화에서 승인 결정과 리마인더 확인
    작업(전송 표시를 잡지 않음)을 장벽에 맞춰 함께 돌린다(10회). 겹치는지는 회마다 다르지만
    결정은 늘 200, 확인 작업은 예외 없음, 대화 순번은 겹치지 않고 연속, 결정 알림은 회마다 하나."""
    caplog.set_level(logging.INFO)
    conv = create_conversation(client, "alice")
    send(client, conv, "처음")
    for i in range(10):
        title = f"지울 것 {i}"
        todo = seed_todo(client, container, clock, title)
        approval_id = seed_approval(container, clock, conv, todo["id"], title)
        now = clock.now()
        remind_at = (now + timedelta(minutes=2)).replace(second=0, microsecond=0)
        with container.uow_factory() as uow:
            container.todo_service.add(
                uow,
                "alice",
                f"알림 {i}",
                None,
                remind_at=remind_at.isoformat(),
                reminder_conversation_id=conv,
            )
            uow.commit()
        clock.set(remind_at + timedelta(seconds=5))

        barrier = threading.Barrier(2)
        d = started(lambda a=approval_id: decide(client, a, "ONCE"), barrier)
        r = started(container.reminders.run_due, barrier)
        assert d.result().status_code == 200, (i, d.resp.text)
        r.result()
        clock.advance(seconds=30)

    container.reminders.run_due()  # 미뤄진 알림이 있으면 보낸다
    _assert_contiguous(seqs(container, conv))
    contents = [m["content"] for m in history(client, conv)]
    for i in range(10):
        assert contents.count(NOTICE_DELETED.format(title=f"지울 것 {i}")) == 1, i
    assert "INTERNAL_ERROR" not in caplog.text
