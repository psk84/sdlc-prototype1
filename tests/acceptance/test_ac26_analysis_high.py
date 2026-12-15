"""KAN-55 PR 2: 분석 리포트 높음 2건 재현 (`AC26-2`·`AC26-3`, Q-44 "먼저 재현").

기대값: docs/specs/KAN-55/spec.md 5.2(5.2.1 `AC26-2`, 5.2.2 `AC26-3`, 5.2.3 승인 결정 다시 하기),
8.2 경합 표, 12장 로그, 정책서 POL-16(하루 100개)·POL-39(`SEND_IN_PROGRESS`).

- `[sqlite]`·`[pg]` 둘로 도는 테스트는 `db` fixture(`tests/conftest.py`)를 쓴다.
- `held_seq` 테스트는 PostgreSQL에서만 생기는 꼴(READ COMMITTED에서 두 트랜잭션이 같은
  `max(seq)+1`을 읽음)이라 `[pg]`만 돈다. 두 세션 재현은 `tests.pg.hold_message_insert`와
  `wait_for_lock_wait`(sleep 없음).
- LLM에서 막아 두기는 `test_h_harness_concurrency.py`와 같은 `FakeStep(wait=Event)`.
"""

from __future__ import annotations

import logging
import threading
import time
import uuid
from datetime import datetime

import pytest
from sqlalchemy import text

from app.adapters.outbound.llm.fake import FakeStep
from app.application.ports import LlmResponse
from app.application.time_utils import kst_day_bounds_utc
from app.config import Settings
from app.domain.models import ApprovalStatus, Conversation, Message, Role
from tests.acceptance.approval_helpers import (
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
    send,
    todos,
    tool_call,
    tool_response,
)
from tests.acceptance.test_h_harness_concurrency import Background, lease_count, wait_llm_calls
from tests.pg import database_name, hold_message_insert, wait_for_lock_wait

LIMIT = 100  # POL-16 하루 한도(기본)
ROUNDS = 20  # spec 5.2.2 Barrier 회수
FAST_S = 2.0  # spec 5.2.1 "각각 2초 안에"
SEQ_RETRY_LOG = "apply retry reason=seq_conflict"

# `[pg]`만 도는 테스트: `db` fixture를 pg 하나로 덮는다(건너뜀 없이 기본 실행에서 빠진다)
pg_only = pytest.mark.parametrize("db", [pytest.param("pg", marks=pytest.mark.pg)], indirect=True)


@pytest.fixture
def settings(db) -> Settings:
    # KAN-55 spec 5.1.3: 준비는 그대로, DB만 [sqlite](파일)·[pg](테스트마다 새 데이터베이스)
    return Settings(_env_file=None, database_url=db, llm_provider="fake")


def _today_user_messages(container, user: str, now: datetime) -> int:
    start, end = kst_day_bounds_utc(now)
    with container.uow_factory() as uow:
        return uow.messages.count_user_messages(user, start, end)


def _seed_user_messages(container, clock, user: str, n: int) -> None:
    """오늘 사용자 메시지 n개를 저장소에 직접 넣는다(따로 둔 대화 하나에, spec 5.2.2 준비)."""
    now = clock.now()
    conv_id = str(uuid.uuid4())
    with container.uow_factory(write=True) as uow:
        uow.conversations.add(Conversation(conv_id, user, "채우기", now, now))
        for seq in range(1, n + 1):
            uow.messages.add(
                Message(str(uuid.uuid4()), conv_id, user, Role.USER, f"채움 {seq}", seq, now)
            )
        uow.commit()
    assert _today_user_messages(container, user, now) == n


def _seqs(container, conv_id: str) -> list[int]:
    with container.engine.connect() as conn:
        return list(
            conn.execute(
                text("SELECT seq FROM messages WHERE conversation_id = :c ORDER BY seq"),
                {"c": conv_id},
            ).scalars()
        )


def _retry_lines(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.getMessage() == SEQ_RETRY_LOG]


# --- AC26-2: LLM 대기 중 다른 사용자 요청 (분석 높음 1) ----------------------------------


def test_ac26_2_other_user_not_blocked_while_llm_waits(client, fake_llm, container, clock, caplog):
    """alice가 도구를 쓴 뒤 LLM에서 기다리는 동안 bob의 PATCH·전송이 각각 2초 안에 끝난다."""
    caplog.set_level(logging.INFO)
    bob_todo = seed_todo(client, container, clock, "보고서 쓰기", user="bob")
    bob_conv = create_conversation(client, user="bob")
    alice_conv = create_conversation(client)

    gate = threading.Event()
    fake_llm.queue(tool_response(tool_call("add_todo", title="우유 사기")))
    fake_llm.extend([FakeStep(wait=gate, response=LlmResponse(text="추가했어요."))])
    try:
        alice = Background(lambda: send(client, alice_conv, "우유 사기 추가해줘"))
        wait_llm_calls(fake_llm, 2)  # 도구 실행 뒤 두 번째 LLM 호출에서 기다리는 중

        started = time.monotonic()
        patch = client.patch(
            f"/v1/todos/{bob_todo['id']}", json={"title": "보고서 마감"}, headers=h("bob")
        )
        patch_s = time.monotonic() - started
        started = time.monotonic()
        message = send(client, bob_conv, "안녕", user="bob")  # 각본이 비어 도구 없이 답
        message_s = time.monotonic() - started

        assert patch.status_code == 200, patch.text
        assert message.status_code == 201, message.text
        assert patch_s < FAST_S and message_s < FAST_S, (patch_s, message_s)
        assert alice.thread.is_alive(), "alice는 아직 LLM에서 기다려야 한다"
    finally:
        gate.set()
    resp = alice.join()
    assert resp.status_code == 201, resp.text
    assert [t["title"] for t in todos(client)] == ["우유 사기"]
    assert "database is locked" not in caplog.text
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR]


# --- AC26-3: 마지막 한 개를 두고 동시 전송 (분석 높음 2-a) -----------------------------------


def _last_slot(client, fake_llm, container, clock, second_conversation: str) -> None:
    """남은 1개: 첫 전송이 기다리는 동안 두 번째는 409, 첫 201, 세 번째는 429. 정확히 100개."""
    _seed_user_messages(container, clock, "alice", LIMIT - 1)
    conv_id = create_conversation(client)
    other_id = conv_id if second_conversation == "same" else create_conversation(client)

    gate = threading.Event()
    fake_llm.extend([FakeStep(wait=gate, response=LlmResponse(text="네."))])
    try:
        first = Background(lambda: send(client, conv_id, "마지막 한 개"))
        wait_llm_calls(fake_llm, 1)
        assert_error(send(client, other_id, "두 번째"), 409, "SEND_IN_PROGRESS")
    finally:
        gate.set()
    assert first.join().status_code == 201
    assert_error(send(client, conv_id, "세 번째"), 429, "DAILY_LIMIT_EXCEEDED")
    assert _today_user_messages(container, "alice", clock.now()) == LIMIT


def test_ac26_3_last_slot_same_conversation(client, fake_llm, container, clock):
    _last_slot(client, fake_llm, container, clock, "same")


def test_ac26_3_last_slot_other_conversation(client, fake_llm, container, clock):
    _last_slot(client, fake_llm, container, clock, "other")


def _race_round(client, user: str) -> list[tuple[int, str | None]]:
    """두 대화로 같은 사용자의 전송 둘을 Barrier에 맞춰 보내고 (상태, 오류 코드)를 모은다."""
    convs = [create_conversation(client, user=user) for _ in range(2)]
    barrier = threading.Barrier(2)

    def go(conv_id: str) -> tuple[int, str | None]:
        barrier.wait(5)
        resp = send(client, conv_id, "동시에", user=user)
        code = resp.json()["error"]["code"] if resp.status_code >= 400 else None
        return resp.status_code, code

    workers = [Background(lambda c=c: go(c)) for c in convs]
    return [w.join() for w in workers]


def test_ac26_3_barrier_rounds_never_exceed_limit(client, container, clock):
    """남은 1개인 사용자의 두 전송을 Barrier로 동시에(문 없음) 20회. 회마다 201은 하나뿐."""
    for round_no in range(ROUNDS):
        user = f"user{round_no:02d}"  # 회마다 새 사용자
        _seed_user_messages(container, clock, user, LIMIT - 1)
        statuses = _race_round(client, user)
        assert [s for s, _ in statuses].count(201) == 1, (round_no, statuses)
        loser = next(s for s in statuses if s[0] != 201)
        assert loser in ((409, "SEND_IN_PROGRESS"), (429, "DAILY_LIMIT_EXCEEDED")), statuses
        assert _today_user_messages(container, user, clock.now()) == LIMIT


# --- AC26-3: 같은 대화 순번 (분석 높음 2-b, 전송 적용은 이미 한 번 다시 함) -------------------


@pg_only
def test_ac26_3_apply_retries_held_seq(client, container, db, pg_admin, caplog):
    """다른 세션이 다음 순번을 잡은 채 전송 → 적용이 기다렸다가 충돌 → 한 번 다시 해 201."""
    caplog.set_level(logging.INFO)
    conv_id = create_conversation(client)
    with hold_message_insert(container.engine, conv_id, "alice") as held:
        sending = Background(lambda: send(client, conv_id, "안녕"))
        wait_for_lock_wait(pg_admin, database_name(db))
        held.commit()
        resp = sending.join()
    assert resp.status_code == 201, resp.text
    assert _seqs(container, conv_id) == [held.seq, held.seq + 1, held.seq + 2]
    assert _retry_lines(caplog) == [SEQ_RETRY_LOG]


# --- 같은 뿌리: 승인 결정의 알림 저장 (spec 5.2.3, 남은 경로) ---------------------------------


def _decision_retries_held_seq(
    client, container, clock, db, pg_admin, caplog, choice: str, status: ApprovalStatus
) -> None:
    """승인 결정 3단계가 알림 순번 충돌을 한 번 다시 한다. 고치기 전 코드는 500이었다."""
    caplog.set_level(logging.INFO)
    todo = seed_todo(client, container, clock, "보고서")
    conv_id = create_conversation(client)
    approval_id = seed_approval(container, clock, conv_id, todo["id"], "보고서")
    records_before = len(activity_rows(container))

    with hold_message_insert(container.engine, conv_id, "alice") as held:
        deciding = Background(lambda: decide(client, approval_id, choice))
        wait_for_lock_wait(pg_admin, database_name(db))
        held.commit()
        resp = deciding.join()

    assert resp.status_code == 200, resp.text
    notice_id = resp.json()["notice_message"]["id"]
    with container.engine.connect() as conn:
        notice_seq = conn.execute(
            text("SELECT seq FROM messages WHERE id = :id"), {"id": notice_id}
        ).scalar_one()
    assert notice_seq == held.seq + 1  # 붙잡은 순번 다음
    assert _seqs(container, conv_id) == [held.seq, held.seq + 1]
    assert approval_row(container, approval_id)["status"] == status.value
    # 결정이 활동 기록을 두 번 쓰지 않는다: 허용은 하나, 거부는 쓰지 않는다(KAN-36 spec 4.5)
    assert len(activity_rows(container)) == records_before + (1 if choice == "ONCE" else 0)
    assert [t["title"] for t in todos(client)] == ([] if choice == "ONCE" else ["보고서"])
    assert _retry_lines(caplog) == [SEQ_RETRY_LOG]
    assert lease_count(container, "alice") == 0  # 표시가 풀렸다


@pg_only
def test_ac26_3_decision_retries_held_seq_allow(client, container, clock, db, pg_admin, caplog):
    _decision_retries_held_seq(
        client, container, clock, db, pg_admin, caplog, "ONCE", ApprovalStatus.ALLOWED
    )


@pg_only
def test_ac26_3_decision_retries_held_seq_deny(client, container, clock, db, pg_admin, caplog):
    _decision_retries_held_seq(
        client, container, clock, db, pg_admin, caplog, "DENY", ApprovalStatus.DENIED
    )
