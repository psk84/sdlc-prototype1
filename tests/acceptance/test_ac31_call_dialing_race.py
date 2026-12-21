"""KAN-62 PR D1 인수 테스트: `DIALING` 중 끊기·내가 받기 (`AC31-1`, KAN-58, review-10b R-1).

기준: spec `docs/specs/KAN-62/spec.md` 3.2(늦은 알림), 3.4 경합 표 #9~#12, 6장 `AC31-1` 줄,
SQ-D1. KAN-56 10.4 #6(걸기 중 끊기가 먼저 커밋)은 `test_ac27_call_control.py::test_race6_*`가 본다.

하네스: CLAUDE.md "가짜 어댑터 사용법"의 9c·10b 줄. 요청 → "한 번 허용"(공개 API)이 승인 커밋 뒤
`place`를 부르고, 연습 어댑터 `container.telephony`의 `calls`로 포트 호출을 센다. 순서는 운영 코드에
갈고리를 두지 않고 테스트에서 감싸 고정한다(spec 3.4 끝): 포트 `place` 안에서 멈춤(통화는
`DIALING`, 표식 없음), 끊기·받기의 첫 읽기(`container.calls._placed`) 뒤 멈춤, #11은 저장소
`end` UPDATE 뒤(트랜잭션 안) 멈춤. `[sqlite]`(파일)·`[pg]` 둘로 돌고, #11은 PostgreSQL만
(SQLite는 쓰기 잠금이 하나라 이 겹침이 생기지 않는다).
"""

from __future__ import annotations

import threading
from typing import Any

import pytest

from app.adapters.outbound.persistence.repositories import SqlCallRepository
from app.config import Settings
from tests.acceptance.approval_helpers import decide
from tests.acceptance.test_ac27_call_control import TAKEOVER_LINE, hangup, take_overs, takeover
from tests.acceptance.test_ac27_call_races import Gate
from tests.acceptance.test_ac27_call_request import call_row, requested_call
from tests.acceptance.test_ac27_call_run import assert_ended, hang_ups, said, summaries
from tests.acceptance.test_h_harness_concurrency import Background
from tests.pg import database_name, wait_for_lock_wait

pg_only = pytest.mark.parametrize("db", [pytest.param("pg", marks=pytest.mark.pg)], indirect=True)
PRESS = {"hang_up": hangup, "take_over": takeover}


@pytest.fixture
def settings(db) -> Settings:
    return Settings(_env_file=None, database_url=db, llm_provider="fake", calling_enabled=True)


def hold_place(monkeypatch, container) -> Gate:
    """포트 `place`에 들어오면 멈춘다. 그동안 통화는 `DIALING`이고 표식이 없다."""
    gate = Gate()
    original = container.telephony.place

    def wrapped(brief, now):
        gate.hold()
        return original(brief, now)

    monkeypatch.setattr(container.telephony, "place", wrapped)
    return gate


def hold_after_first_read(monkeypatch, container) -> Gate:
    """끊기·받기의 첫 읽기(`_placed`) 뒤 처음 한 번 멈춘다."""
    gate = Gate()
    original = container.calls._placed

    def wrapped(user_id, call_id):
        call = original(user_id, call_id)
        gate.hold()
        return call

    monkeypatch.setattr(container.calls, "_placed", wrapped)
    return gate


def dialing(client, fake_llm, container, monkeypatch) -> tuple[str, str, Gate, Background]:
    """요청 → "한 번 허용". 걸기가 포트 `place` 안에서 멈춘 상태로 돌려준다."""
    conv_id, approval_id, call_id = requested_call(client, fake_llm, container)
    placing = hold_place(monkeypatch, container)
    decided = Background(lambda: decide(client, approval_id, "ONCE"))
    assert placing.entered.wait(10)
    row = call_row(container, call_id)
    assert (row["status"], row["provider_ref"]) == ("DIALING", None), row
    return conv_id, call_id, placing, decided


def finish_place(placing: Gate, decided: Background) -> None:
    placing.release.set()
    resp = decided.join()
    assert resp.status_code == 200, resp.text
    assert resp.json()["approval"]["result_code"] == "OK", resp.text


def control_calls(container) -> list[tuple[str, str]]:
    return [c for c in container.telephony.calls if c[0] in ("hang_up", "take_over")]


# --- #9·#10 첫 읽기 뒤 set_placed 커밋 → 늦은 알림 -------------------------------------------


def test_ac31_1_hangup_after_placed_commit_notifies_port_once(
    client, fake_llm, container, monkeypatch
):
    # 3.4 #9: 끊기가 DIALING을 읽음 → 걸기 커밋(IN_PROGRESS, 걸기는 알리지 않음) → 끊기 쓰기
    conv_id, call_id, placing, decided = dialing(client, fake_llm, container, monkeypatch)
    read = hold_after_first_read(monkeypatch, container)
    pressed = Background(lambda: hangup(client, call_id))
    assert read.entered.wait(10)
    finish_place(placing, decided)
    row = call_row(container, call_id)
    assert row["status"] == "IN_PROGRESS" and row["provider_ref"], row
    assert control_calls(container) == []  # 걸기 쪽은 알리지 않았다

    read.release.set()
    resp = pressed.join()

    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "ENDED", resp.text
    row = assert_ended(container, call_id, "HUNG_UP")
    assert hang_ups(container) == [row["provider_ref"]]
    assert control_calls(container) == [("hang_up", row["provider_ref"])]
    assert len(summaries(client, conv_id)) == 1


def test_ac31_1_takeover_after_placed_commit_notifies_port_once(
    client, fake_llm, container, monkeypatch
):
    # 3.4 #10: 받기가 DIALING을 읽음 → 걸기 커밋 → 받기 쓰기. SYSTEM 줄 1개, 포트 take_over 1번
    conv_id, call_id, placing, decided = dialing(client, fake_llm, container, monkeypatch)
    read = hold_after_first_read(monkeypatch, container)
    pressed = Background(lambda: takeover(client, call_id))
    assert read.entered.wait(10)
    finish_place(placing, decided)
    assert call_row(container, call_id)["status"] == "IN_PROGRESS"

    read.release.set()
    resp = pressed.join()

    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "TAKEN_OVER", resp.text
    row = call_row(container, call_id)
    assert row["status"] == "TAKEN_OVER", row
    assert take_overs(container) == [row["provider_ref"]]
    assert control_calls(container) == [("take_over", row["provider_ref"])]
    assert [t for s, t in said(container, call_id) if s == "SYSTEM"] == [TAKEOVER_LINE]
    assert summaries(client, conv_id) == []


# --- #11 끊기의 end UPDATE가 행을 잡은 채 set_placed가 기다림 (PostgreSQL만) ---------------------


@pg_only
def test_ac31_1_hangup_holding_row_lets_place_notify(
    client, fake_llm, container, monkeypatch, db, pg_admin
):
    # 끊기 트랜잭션의 다시 읽기는 표식 없음(알리지 않음), set_placed는 잠금 뒤 ENDED를 보고(case)
    # 걸기 쪽이 포트 hang_up을 1번 부른다
    conv_id, call_id, placing, decided = dialing(client, fake_llm, container, monkeypatch)
    holding = Gate()
    original = SqlCallRepository.end

    def end(self, *args, **kwargs):
        won = original(self, *args, **kwargs)
        holding.hold()  # 커밋 전, 행 잠금을 쥔 채
        return won

    monkeypatch.setattr(SqlCallRepository, "end", end)
    pressed = Background(lambda: hangup(client, call_id))
    assert holding.entered.wait(10)
    placing.release.set()  # set_placed가 행 잠금에서 기다린다
    wait_for_lock_wait(pg_admin, database_name(db))
    assert control_calls(container) == []

    holding.release.set()
    resp = pressed.join()
    decision = decided.join()

    assert resp.status_code == 200, resp.text
    assert decision.status_code == 200, decision.text
    row = assert_ended(container, call_id, "HUNG_UP")
    assert row["provider_ref"], row
    assert control_calls(container) == [("hang_up", row["provider_ref"])]
    assert len(summaries(client, conv_id)) == 1


# --- #12 DIALING 중 끊기와 받기가 동시 (두 스레드) -------------------------------------------


def test_ac31_1_hangup_and_takeover_together_change_state_once(
    client, fake_llm, container, monkeypatch
):
    # 각 조건부 UPDATE는 한 번만 적용된다: 마무리 상태는 ENDED·HUNG_UP 또는 TAKEN_OVER,
    # 진 쪽은 200 또는 409 CALL_ALREADY_ENDED, 요약·SYSTEM 줄은 많아야 1개,
    # 포트 알림은 마무리 상태의 동작으로 많아야 1번(표식은 멈춰 둔 걸기가 커밋해야 생긴다)
    conv_id, call_id, placing, decided = dialing(client, fake_llm, container, monkeypatch)
    barrier = threading.Barrier(2)

    def press(name: str) -> Any:
        barrier.wait(5)
        return PRESS[name](client, call_id)

    workers = {name: Background(lambda n=name: press(n)) for name in PRESS}
    results = {name: w.join() for name, w in workers.items()}
    finish_place(placing, decided)

    for name, resp in results.items():
        if resp.status_code != 200:
            assert resp.status_code == 409, (name, resp.text)
            assert resp.json()["error"]["code"] == "CALL_ALREADY_ENDED", (name, resp.text)
    assert any(r.status_code == 200 for r in results.values()), results
    row = call_row(container, call_id)
    assert row["status"] in ("ENDED", "TAKEN_OVER"), row
    system = [t for s, t in said(container, call_id) if s == "SYSTEM"]
    assert system.count(TAKEOVER_LINE) <= 1, system
    expected = {"ENDED": "hang_up", "TAKEN_OVER": "take_over"}[row["status"]]
    assert control_calls(container) == [(expected, row["provider_ref"])]
    if row["status"] == "ENDED":
        assert row["end_reason"] == "HUNG_UP", row
        assert len(summaries(client, conv_id)) == 1
    else:
        assert summaries(client, conv_id) == []
