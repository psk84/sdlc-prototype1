"""QA `AC31-1`: `DIALING` 중 순서 고정·각 동작 따로·늦은 알림 실패 (KAN-62 spec 3.2·3.4).

기준: spec 3.4 #12 "포트 알림은 이긴 쪽 동작으로 최대 1번", KAN-56 5.5(받은 통화도 끊을 수
있음 → `ENDED`), SQ-D1(늦은 알림 실패 → 200, 상태 유지, WARNING 한 줄, 번호·표식 없음).
하네스는 Dev 인수 테스트와 같은 공개 도구(`container.telephony`, 요청 → 한 번 허용)를 쓴다.
"""

from __future__ import annotations

import logging

import pytest

from app.application.ports import TelephonyError
from app.config import Settings
from tests.acceptance.test_ac27_call_control import TAKEOVER_LINE, hangup, takeover
from tests.acceptance.test_ac27_call_request import call_row
from tests.acceptance.test_ac27_call_run import said, summaries
from tests.acceptance.test_ac31_call_dialing_race import (
    control_calls,
    dialing,
    finish_place,
    hold_after_first_read,
)
from tests.acceptance.test_h_harness_concurrency import Background

PRESS = {"hang_up": hangup, "take_over": takeover}
ENDS = {"hang_up": "ENDED", "take_over": "TAKEN_OVER"}


@pytest.fixture
def settings(db) -> Settings:
    return Settings(_env_file=None, database_url=db, llm_provider="fake", calling_enabled=True)


def system_lines(container, call_id) -> list[str]:
    return [t for s, t in said(container, call_id) if s == "SYSTEM"]


# --- 1. #12 순서 고정 ---------------------------------------------------------------------


def test_qa_ac31_12_takeover_then_hangup_while_placing(client, fake_llm, container, monkeypatch):
    # 받기 먼저(걸기는 아직 포트 안, 표식 없음) → 끊기 → 걸기 커밋
    conv_id, call_id, placing, decided = dialing(client, fake_llm, container, monkeypatch)
    first = takeover(client, call_id)
    assert (first.status_code, first.json()["status"]) == (200, "TAKEN_OVER"), first.text
    assert call_row(container, call_id)["status"] == "TAKEN_OVER"
    second = hangup(client, call_id)  # 받은 통화도 끊을 수 있다 (KAN-56 5.5)
    assert (second.status_code, second.json()["status"]) == (200, "ENDED"), second.text
    assert control_calls(container) == []  # 표식이 없어 둘 다 알리지 못함
    finish_place(placing, decided)

    row = call_row(container, call_id)
    assert (row["status"], row["end_reason"]) == ("ENDED", "HUNG_UP"), row
    # 걸기 쪽이 마무리 상태(ENDED)의 동작 hang_up을 1번 알린다. take_over는 포트에 가지 않는다
    assert control_calls(container) == [("hang_up", row["provider_ref"])]
    assert len(summaries(client, conv_id)) == 1
    assert system_lines(container, call_id).count(TAKEOVER_LINE) == 1


def test_qa_ac31_12_hangup_then_takeover_while_placing(client, fake_llm, container, monkeypatch):
    # 끊기 먼저 → 받기는 409 CALL_ALREADY_ENDED
    conv_id, call_id, placing, decided = dialing(client, fake_llm, container, monkeypatch)
    first = hangup(client, call_id)
    assert (first.status_code, first.json()["status"]) == (200, "ENDED"), first.text
    second = takeover(client, call_id)
    assert second.status_code == 409, second.text
    assert second.json()["error"]["code"] == "CALL_ALREADY_ENDED", second.text
    finish_place(placing, decided)

    row = call_row(container, call_id)
    assert (row["status"], row["end_reason"]) == ("ENDED", "HUNG_UP"), row
    assert control_calls(container) == [("hang_up", row["provider_ref"])]
    assert len(summaries(client, conv_id)) == 1
    assert system_lines(container, call_id) == []


def test_qa_ac31_12_takeover_then_hangup_after_placed_commit(
    client, fake_llm, container, monkeypatch
):
    # 받기 먼저, 걸기가 커밋돼 표식이 생긴 뒤 끊기: 포트에 take_over(걸기 쪽)·hang_up(끊기) 각 1번
    conv_id, call_id, placing, decided = dialing(client, fake_llm, container, monkeypatch)
    first = takeover(client, call_id)
    assert (first.status_code, first.json()["status"]) == (200, "TAKEN_OVER"), first.text
    finish_place(placing, decided)
    row = call_row(container, call_id)
    assert row["status"] == "TAKEN_OVER" and row["provider_ref"], row
    assert control_calls(container) == [("take_over", row["provider_ref"])]

    second = hangup(client, call_id)
    assert (second.status_code, second.json()["status"]) == (200, "ENDED"), second.text
    row = call_row(container, call_id)
    assert (row["status"], row["end_reason"]) == ("ENDED", "HUNG_UP"), row
    assert control_calls(container) == [
        ("take_over", row["provider_ref"]),
        ("hang_up", row["provider_ref"]),
    ]
    assert len(summaries(client, conv_id)) == 1
    assert system_lines(container, call_id).count(TAKEOVER_LINE) == 1


def test_qa_ac31_12_hangup_then_takeover_after_placed_commit(
    client, fake_llm, container, monkeypatch
):
    conv_id, call_id, placing, decided = dialing(client, fake_llm, container, monkeypatch)
    assert hangup(client, call_id).status_code == 200
    finish_place(placing, decided)
    second = takeover(client, call_id)
    assert second.status_code == 409, second.text
    assert second.json()["error"]["code"] == "CALL_ALREADY_ENDED", second.text
    row = call_row(container, call_id)
    assert control_calls(container) == [("hang_up", row["provider_ref"])]
    assert len(summaries(client, conv_id)) == 1
    assert system_lines(container, call_id) == []


# --- 2. 각 동작 따로: 표식이 없으면 알리지 않고 걸기 쪽이 한 번 알린다 ---------------------------


@pytest.mark.parametrize("action", ["hang_up", "take_over"])
def test_qa_ac31_no_ref_after_write_does_not_notify(
    client, fake_llm, container, monkeypatch, action
):
    conv_id, call_id, placing, decided = dialing(client, fake_llm, container, monkeypatch)
    resp = PRESS[action](client, call_id)
    assert (resp.status_code, resp.json()["status"]) == (200, ENDS[action]), resp.text
    assert call_row(container, call_id)["provider_ref"] is None
    assert control_calls(container) == []  # 쓰기 뒤에도 표식 없음 → 알리지 않음

    finish_place(placing, decided)
    row = call_row(container, call_id)
    assert row["status"] == ENDS[action], row
    assert control_calls(container) == [(action, row["provider_ref"])]  # 걸기 쪽이 1번


# --- 3. 늦은 알림 실패 (SQ-D1) ---------------------------------------------------------------


@pytest.mark.parametrize("action", ["hang_up", "take_over"])
def test_qa_ac31_late_notify_failure_is_200_keeps_state_one_warning(
    client, fake_llm, container, monkeypatch, caplog, action
):
    conv_id, call_id, placing, decided = dialing(client, fake_llm, container, monkeypatch)
    read = hold_after_first_read(monkeypatch, container)
    pressed = Background(lambda: PRESS[action](client, call_id))
    assert read.entered.wait(10)
    finish_place(placing, decided)
    ref = call_row(container, call_id)["provider_ref"]
    assert ref

    def fail(*_args, **_kwargs):
        raise TelephonyError("boom")

    monkeypatch.setattr(container.telephony, action, fail)
    with caplog.at_level(logging.WARNING):
        read.release.set()
        resp = pressed.join()

    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == ENDS[action], resp.text
    assert call_row(container, call_id)["status"] == ENDS[action]
    warned = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert warned == [f"call port notify failed action={action} type=TelephonyError"], warned
    assert ref not in caplog.text
    assert "01012345678" not in caplog.text


# --- 3.4 #12, 리뷰 R-2: 둘 다 DIALING을 읽음 → 걸기 커밋 → 받기 쓰기 → 끊기 쓰기 -----------------


def test_qa_ac31_12_both_read_dialing_then_placed_then_takeover_then_hangup(
    client, fake_llm, container, monkeypatch
):
    import threading

    conv_id, call_id, placing, decided = dialing(client, fake_llm, container, monkeypatch)
    original = container.calls._placed
    seen: set[int] = set()
    arrivals: list[threading.Event] = [threading.Event(), threading.Event()]
    releases: list[threading.Event] = [threading.Event(), threading.Event()]
    lock = threading.Lock()

    def wrapped(user_id, call_id_):
        call = original(user_id, call_id_)
        me = threading.get_ident()
        with lock:
            first = me not in seen
            seen.add(me)
            slot = len(seen) - 1
        if first:  # 각 스레드의 첫 읽기 뒤에만 멈춘다
            arrivals[slot].set()
            assert releases[slot].wait(20)
        return call

    monkeypatch.setattr(container.calls, "_placed", wrapped)
    taking = Background(lambda: takeover(client, call_id))
    assert arrivals[0].wait(10)
    hanging = Background(lambda: hangup(client, call_id))
    assert arrivals[1].wait(10)  # 둘 다 표식 없는 DIALING을 읽었다
    finish_place(placing, decided)
    row = call_row(container, call_id)
    assert row["status"] == "IN_PROGRESS" and row["provider_ref"], row

    releases[0].set()  # 받기 쓰기 커밋
    took = taking.join()
    assert (took.status_code, took.json()["status"]) == (200, "TAKEN_OVER"), took.text
    releases[1].set()  # 끊기 쓰기 커밋
    hung = hanging.join()
    assert (hung.status_code, hung.json()["status"]) == (200, "ENDED"), hung.text

    row = call_row(container, call_id)
    assert (row["status"], row["end_reason"]) == ("ENDED", "HUNG_UP"), row
    # 도착 순서는 보지 않는다(spec 3.4 #12): 동작마다 정확히 1번
    assert sorted(control_calls(container)) == [
        ("hang_up", row["provider_ref"]),
        ("take_over", row["provider_ref"]),
    ]
    assert len(summaries(client, conv_id)) == 1
    assert system_lines(container, call_id) == [TAKEOVER_LINE]
