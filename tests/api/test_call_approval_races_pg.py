"""통화 승인 경합, 깊은 길 (KAN-56 spec 10.4 #1~#3, 6.1 3-3·3-4). PostgreSQL만.

첫 결정을 3단계 트랜잭션 안(다시 검사 뒤)에서 세우고 시계를 표시 만료 뒤로 옮겨 두 번째가 표시를
잡게 한다. 그러면 조건부 UPDATE(#1)와 한 통 색인(#2·#3)만 남는다. SQLite는 쓰기 트랜잭션이
하나뿐이라 이 길을 만들 수 없다.
"""

from __future__ import annotations

import pytest

from app.config import Settings
from app.domain.models import CallStatus
from tests.api.call_helpers import call_rows, decide
from tests.api.test_call_approval_races import (  # noqa: F401 - _release_pauses는 autouse fixture
    WAIT_S,
    Background,
    _placed_today,
    _release_pauses,
    _seed_placed_today,
    active_calls,
    code,
    expire_lease,
    new_call_approval,
    pause_after_recheck,
    placed,
)
from tests.pg import database_name, wait_for_lock_wait
from tests.unit.test_call_repository import make_call

pytestmark = pytest.mark.pg


@pytest.fixture
def db(pg_url) -> str:
    return pg_url


@pytest.fixture
def settings(db) -> Settings:
    return Settings(_env_file=None, database_url=db, llm_provider="fake", calling_enabled=True)


def test_race1_pg_claim_lets_only_one_decision_win(
    client, fake_llm, container, clock, monkeypatch, db
):
    approval_id = new_call_approval(client, fake_llm)
    pause = pause_after_recheck(container, monkeypatch)
    first = Background(lambda: decide(client, approval_id, "ONCE"))
    assert pause.reached.wait(WAIT_S)

    expire_lease(container, clock)  # 두 번째가 표시를 잡아 3단계까지 간다
    second = decide(client, approval_id, "ONCE")
    assert second.status_code == 200, second.text

    pause.release()
    resp = first.join()
    assert (resp.status_code, code(resp)) == (409, "APPROVAL_ALREADY_DECIDED")
    (call,) = call_rows(container)
    assert call.status == "IN_PROGRESS"
    assert placed(container) == [call.id]


def test_race2_pg_active_index_keeps_one_call(client, fake_llm, container, clock, monkeypatch):
    first_id = new_call_approval(client, fake_llm)
    second_id = new_call_approval(client, fake_llm, callee_name="세탁소", task="옷 찾을 날")
    pause = pause_after_recheck(container, monkeypatch)
    first = Background(lambda: decide(client, first_id, "ONCE"))
    assert pause.reached.wait(WAIT_S)

    expire_lease(container, clock)
    resp = decide(client, second_id, "ONCE")
    assert resp.status_code == 200 and resp.json()["approval"]["result_code"] == "OK"

    pause.release()
    late = first.join()
    # 첫 결정은 한 통 색인에 걸려 한 번 더 하다가 표시를 잃었음을 안다(503, 모두 롤백)
    assert late.status_code in (200, 503), late.text
    if late.status_code == 200:
        assert late.json()["approval"]["result_code"] == "CALL_IN_PROGRESS"
    assert len(active_calls(container)) == 1 and len(placed(container)) == 1


def test_race3_pg_no_sixth_call(client, fake_llm, container, clock, monkeypatch):
    _seed_placed_today(container, clock, 4)
    first_id = new_call_approval(client, fake_llm)
    second_id = new_call_approval(client, fake_llm, callee_name="세탁소", task="옷 찾을 날")
    pause = pause_after_recheck(container, monkeypatch)
    first = Background(lambda: decide(client, first_id, "ONCE"))
    assert pause.reached.wait(WAIT_S)
    expire_lease(container, clock)
    assert decide(client, second_id, "ONCE").json()["approval"]["result_code"] == "OK"
    pause.release()
    assert first.join().status_code in (200, 503)
    assert _placed_today(container, clock) == 5
    assert len(placed(container)) == 1


def test_pg_active_index_conflict_restarts_and_blocks(
    client, fake_llm, container, clock, caplog, db, pg_admin
):
    approval_id = new_call_approval(client, fake_llm)
    other = container.uow_factory(write=True)
    uow = other.__enter__()
    try:
        # 다른 세션이 진행 중 통화를 넣고 아직 커밋하지 않았다 (다시 검사에는 안 보임)
        uow.calls.add(make_call(9, status=CallStatus.DIALING, placed_at=clock.now()))
        pending_decision = Background(lambda: decide(client, approval_id, "ONCE"))
        wait_for_lock_wait(pg_admin, database_name(db))
        uow.commit()
    finally:
        other.__exit__(None, None, None)
    resp = pending_decision.join()

    assert resp.status_code == 200, resp.text
    body = resp.json()["approval"]
    assert (body["result_code"], body["call"]["status"]) == ("CALL_IN_PROGRESS", "BLOCKED")
    assert "call claim retry reason=active_call" in caplog.text
    assert placed(container) == []
