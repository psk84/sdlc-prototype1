"""KAN-56 PR 10b 인수 테스트: 끊기·내가 받기 (`AC27-5`의 끊기·받기 부분, 경합 10.4 #4·#6).

기준: 기획서 S27 `AC27-5`("끊기"를 누르면 바로 끝남, "내가 받기"를 누르면 상태가 "사용자가 받음"),
정책서 POL-61·62·8장 새 코드 셋, spec `docs/specs/KAN-56/spec.md` 3.2, 5.3(항목 모양), 5.5, 5.6,
5.7, 6.2의 4, 6.3의 3·8·9, 6.4의 1, 6.5, 9.8(끝난 까닭 문구), 10.4 #4·#6, 13장, 16장 10b 행,
16.2 QA 메모, W-12·W-13·W-14. 6.3의 9는 10a 리뷰 S-1로 Dev가 바꾼 순서(서비스가 끊는 끝의 포트
`hang_up`은 끝내기 커밋 뒤, 이긴 경우만, 상태 파일 "기록할 것" ①, 리드 메모)를 기대값으로 삼았다.

하네스: CLAUDE.md "가짜 어댑터 사용법"의 9c·10a·10b 줄. 끊기·받기는 공개 API `POST /v1/calls/{id}/
hangup`·`/takeover`, 진행은 `clock.advance` 뒤 `container.calls.run_due()`, 포트 호출은
`container.telephony`(연습 어댑터, `container.calls`가 쓰는 같은 객체)의 `calls`와 메서드 덮기,
걸기 중 누름(#6)은 `place`를 덮어 그 안에서 서비스 `container.calls.hang_up`·`take_over`를 부른다.
저장 결과는 spec 10.1 테이블 `calls`·`call_lines`를 SQL로 읽는다.
QA는 애플리케이션 코드와 Dev 테스트를 읽지 않았다(공개 이름은 `inspect.signature`로만 봄).
기대값은 spec 문장에서 정했다.
"""

from __future__ import annotations

import logging
import threading
from datetime import timedelta
from typing import Any

import pytest

from app.application.ports import TelephonyError
from app.config import Settings
from app.domain.models import CallStatus
from app.main import create_app
from tests.acceptance.approval_helpers import approval_row, decide, pending
from tests.acceptance.helpers import create_conversation, h
from tests.acceptance.test_ac27_call_request import (
    NUMBER_FORMS,
    as_utc,
    call_row,
    calls,
    places,
    requested_call,
    seed_call,
)
from tests.acceptance.test_ac27_call_run import (
    LINE_TIME_AI,
    LINE_TIME_SYSTEM,
    LONG_AI,
    MAX_SECONDS,
    RESULT,
    assert_ended,
    hang_ups,
    lines,
    placed_call,
    said,
    summaries,
    tick,
)

# --- spec 문장 (5.3, 5.6, 5.7) ------------------------------------------------------------

TAKEOVER_LINE = "사용자가 통화를 받았어요(연습 통화라 실제로 연결되지는 않아요)."
ITEM_KEYS = {  # 5.3 목록 항목 하나 = 5.5 끊기 응답 모양 (5.6은 Dev가 5.5와 맞춤)
    "id",
    "practice",
    "status",
    "end_reason",
    "callee_name",
    "purpose",
    "placed_at",
    "ended_at",
    "conversation_id",
    "content_deleted",
}
ACTIVE = ("DIALING", "IN_PROGRESS", "TAKEN_OVER")
NOT_PLACED = ("REQUESTED", "DENIED", "BLOCKED")


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None, database_url="sqlite://", llm_provider="fake", calling_enabled=True
    )


# --- 도우미 -----------------------------------------------------------------------------


def hangup(client, call_id: str, user: str = "alice", **kw):
    return client.post(f"/v1/calls/{call_id}/hangup", headers=h(user), **kw)


def takeover(client, call_id: str, user: str = "alice", **kw):
    return client.post(f"/v1/calls/{call_id}/takeover", headers=h(user), **kw)


def assert_error(resp, status: int, code: str) -> None:
    assert resp.status_code == status, resp.text
    assert resp.json()["error"]["code"] == code, resp.text
    assert resp.json()["error"]["message"], resp.text


def take_overs(container) -> list[str]:
    return [c[1] for c in container.telephony.calls if c[0] == "take_over"]


def spy(monkeypatch, container, name: str) -> list[str]:
    """포트 메서드 `name`(hang_up·take_over)을 감싸 받은 표식을 모은다."""
    seen: list[str] = []
    original = getattr(container.telephony, name)

    def wrapped(ref, now):
        seen.append(ref)
        return original(ref, now)

    monkeypatch.setattr(container.telephony, name, wrapped)
    return seen


def failing(monkeypatch, container, name: str) -> dict[str, bool]:
    """포트 메서드 `name`이 `TelephonyError`를 낸다(CLAUDE.md 10b 줄).

    `state["fail"] = False`면 성공한다."""
    state = {"fail": True}
    original = getattr(container.telephony, name)

    def wrapped(ref, now):
        if state["fail"]:
            raise TelephonyError("practice port refused")
        return original(ref, now)

    monkeypatch.setattr(container.telephony, name, wrapped)
    return state


def assert_item(body: dict[str, Any], call_id: str, conv_id: str, status: str, reason=None):
    """5.3 항목 하나 모양: 칸은 정확히 열 개, 번호·용건·받아쓰기·요약은 없다."""
    assert set(body) == ITEM_KEYS, body
    assert body["id"] == call_id
    assert body["practice"] is True
    assert body["status"] == status, body
    assert body["end_reason"] == reason, body
    assert body["callee_name"] == "정비소"
    assert body["purpose"] == "INQUIRY"
    assert body["conversation_id"] == conv_id
    assert body["content_deleted"] is False
    assert body["placed_at"].endswith("Z"), body  # 11장: API는 UTC Z


def system_lines(container, call_id: str) -> list[str]:
    return [t for s, t in said(container, call_id) if s == "SYSTEM"]


def ai_after_takeover(container, call_id: str) -> list[str]:
    """내가 받은 뒤에 저장된 AI 줄 (6.3의 3 "AI는 더 말하지 않음")."""
    out, after = [], False
    for speaker, line in said(container, call_id):
        if speaker == "SYSTEM" and line == TAKEOVER_LINE:
            after = True
        elif after and speaker == "AI":
            out.append(line)
    return out


# --- AC27-5 끊기 ------------------------------------------------------------------------


def test_ac27_5_hangup_ends_the_call_at_once_with_hung_up(client, fake_llm, container, clock):
    # 5.5·6.5: 진행 중 → 포트 hang_up(그 표식) 먼저 → ENDED·HUNG_UP, 200 + 5.3 항목 모양
    conv_id, _, call_id = placed_call(client, fake_llm, container)
    ref = call_row(container, call_id)["provider_ref"]
    assert ref and call_row(container, call_id)["status"] == "IN_PROGRESS"
    clock.advance(seconds=4)
    now = clock.now()

    resp = hangup(client, call_id)

    assert resp.status_code == 200, resp.text
    assert_item(resp.json(), call_id, conv_id, "ENDED", "HUNG_UP")
    assert as_utc(resp.json()["ended_at"]) == now
    row = assert_ended(container, call_id, "HUNG_UP")
    assert as_utc(row["ended_at"]) == now
    assert hang_ups(container) == [ref]
    # 6.4: 이긴 쪽이 요약 알림 하나, 결과 "사용자가 끊었어요."(9.8)
    (summary,) = summaries(client, conv_id)
    assert summary.splitlines()[1] == f"결과: {RESULT['HUNG_UP']}", summary
    assert summary.startswith("[연습 통화] 정비소 · 문의\n")
    assert row["summary"] == summary


def test_ac27_5_hangup_twice_is_409_call_already_ended(client, fake_llm, container, clock):
    conv_id, _, call_id = placed_call(client, fake_llm, container)
    assert hangup(client, call_id).status_code == 200
    before = call_row(container, call_id)

    assert_error(hangup(client, call_id), 409, "CALL_ALREADY_ENDED")

    assert call_row(container, call_id) == before
    assert len(hang_ups(container)) == 1
    assert len(summaries(client, conv_id)) == 1


def test_ac27_5_hangup_after_the_call_finished_by_itself_is_409(client, fake_llm, container, clock):
    # 각본이 끝낸 통화(COMPLETED)도 끝난 통화 → 409, 끝난 까닭은 그대로
    conv_id, _, call_id = placed_call(client, fake_llm, container)
    tick(container, clock, 11)
    assert_ended(container, call_id, "COMPLETED")

    assert_error(hangup(client, call_id), 409, "CALL_ALREADY_ENDED")
    assert_error(takeover(client, call_id), 409, "CALL_ALREADY_ENDED")

    assert_ended(container, call_id, "COMPLETED")
    assert hang_ups(container) == [] and take_overs(container) == []
    assert len(summaries(client, conv_id)) == 1


def test_ac27_5_hangup_ignores_any_body(client, fake_llm, container):
    # 5.5 "본문 없음(있어도 무시)"
    _, _, call_id = placed_call(client, fake_llm, container)
    resp = hangup(client, call_id, json={"end_reason": "COMPLETED", "status": "IN_PROGRESS"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["end_reason"] == "HUNG_UP"
    assert_ended(container, call_id, "HUNG_UP")


def test_ac27_5_hangup_of_a_dialing_call_without_ref_does_not_call_the_port(
    client, container, clock
):
    # 6.5 "provider_ref가 있으면 먼저 port.hang_up" → 표식 없는 DIALING은 포트 없이 끝냄
    conv_id = create_conversation(client)
    call_id = seed_call(
        container, clock, CallStatus.DIALING, placed_at=clock.now(), conv_id=conv_id
    )
    assert call_row(container, call_id)["provider_ref"] is None

    resp = hangup(client, call_id)

    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "ENDED" and resp.json()["end_reason"] == "HUNG_UP"
    assert_ended(container, call_id, "HUNG_UP")
    assert hang_ups(container) == []
    assert [s.splitlines()[1] for s in summaries(client, conv_id)] == ["결과: 사용자가 끊었어요."]


def test_ac27_5_hangup_after_takeover_ends_the_call(client, fake_llm, container, clock):
    # 진행 중 셋(TAKEN_OVER 포함)은 모두 끊을 수 있다(5.5)
    conv_id, _, call_id = placed_call(client, fake_llm, container)
    ref = call_row(container, call_id)["provider_ref"]
    assert takeover(client, call_id).status_code == 200

    resp = hangup(client, call_id)

    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "ENDED" and resp.json()["end_reason"] == "HUNG_UP"
    assert_ended(container, call_id, "HUNG_UP")
    assert hang_ups(container) == [ref]
    assert len(summaries(client, conv_id)) == 1


def test_ac27_5_ended_call_frees_the_one_call_rule(client, fake_llm, container, clock):
    # 끊은 통화는 진행 중에 세지 않는다(3.2 표) → 다음 통화를 걸 수 있다
    _, _, first = placed_call(client, fake_llm, container)
    assert hangup(client, first).status_code == 200
    _, approval_id, second = requested_call(client, fake_llm, container)
    resp = decide(client, approval_id, "ONCE")
    assert resp.json()["approval"]["result_code"] == "OK", resp.text
    assert call_row(container, second)["status"] == "IN_PROGRESS"


# --- AC27-5 내가 받기 ---------------------------------------------------------------------


def test_ac27_5_takeover_changes_state_to_taken_over_with_a_system_line(
    client, fake_llm, container, clock, monkeypatch
):
    # 5.6·6.5: 포트 take_over(그 표식) → TAKEN_OVER, taken_over_at = now, SYSTEM 줄, 200
    conv_id, _, call_id = placed_call(client, fake_llm, container)
    ref = call_row(container, call_id)["provider_ref"]
    seen = spy(monkeypatch, container, "take_over")
    clock.advance(seconds=4)
    now = clock.now()

    resp = takeover(client, call_id)

    assert resp.status_code == 200, resp.text
    assert_item(resp.json(), call_id, conv_id, "TAKEN_OVER")
    assert resp.json()["ended_at"] is None
    row = call_row(container, call_id)
    assert row["status"] == "TAKEN_OVER"
    assert as_utc(row["taken_over_at"]) == now
    assert row["end_reason"] is None and row["ended_at"] is None
    assert seen == [ref]
    last = lines(container, call_id)[-1]
    assert (last["speaker"], last["text"]) == ("SYSTEM", TAKEOVER_LINE)
    assert as_utc(last["at"]) == now
    assert hang_ups(container) == []
    assert summaries(client, conv_id) == []  # 끝난 게 아니라 요약 없음


def test_ac27_5_takeover_twice_is_200_with_the_same_result(client, fake_llm, container, clock):
    # W-12: 두 번째도 200, 상태·시각 그대로, SYSTEM 줄은 하나
    conv_id, _, call_id = placed_call(client, fake_llm, container)
    first = takeover(client, call_id)
    taken_at = call_row(container, call_id)["taken_over_at"]
    clock.advance(seconds=2)

    second = takeover(client, call_id)

    assert second.status_code == 200, second.text
    assert second.json() == first.json()
    assert call_row(container, call_id)["taken_over_at"] == taken_at
    assert system_lines(container, call_id).count(TAKEOVER_LINE) == 1


def test_ac27_5_takeover_of_an_ended_call_is_409(client, fake_llm, container):
    _, _, call_id = placed_call(client, fake_llm, container)
    assert hangup(client, call_id).status_code == 200
    before = call_row(container, call_id), said(container, call_id)

    assert_error(takeover(client, call_id), 409, "CALL_ALREADY_ENDED")

    assert (call_row(container, call_id), said(container, call_id)) == before


def test_ac27_5_takeover_of_a_dialing_call(client, container, clock):
    # 5.6 "DIALING·IN_PROGRESS면 TAKEN_OVER", 표식이 없으면 포트를 부르지 않음(6.5)
    conv_id = create_conversation(client)
    call_id = seed_call(
        container, clock, CallStatus.DIALING, placed_at=clock.now(), conv_id=conv_id
    )

    resp = takeover(client, call_id)

    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "TAKEN_OVER"
    assert call_row(container, call_id)["status"] == "TAKEN_OVER"
    assert system_lines(container, call_id) == [TAKEOVER_LINE]
    assert take_overs(container) == []


def test_ac27_5_after_takeover_the_ai_says_nothing_and_five_minutes_end_it(
    client, fake_llm, container, clock
):
    # 6.3의 3·8, W-13: 받은 뒤 run_due는 사건을 읽지 않음(AI·상대 줄 없음), 300초에 SYSTEM 줄 +
    # TIME_LIMIT, 받은 통화는 포트 hang_up을 부르지 않음(6.3의 9: IN_PROGRESS만)
    conv_id, _, call_id = placed_call(client, fake_llm, container, script="long_talk")
    clock.advance(seconds=1)
    assert takeover(client, call_id).status_code == 200
    kept = said(container, call_id)

    for _ in range(4):
        tick(container, clock, 60)  # 241초
    assert said(container, call_id) == kept
    assert call_row(container, call_id)["status"] == "TAKEN_OVER"

    started = as_utc(call_row(container, call_id)["started_at"])
    clock.set(started + timedelta(seconds=MAX_SECONDS - 1))
    tick(container, clock)
    assert call_row(container, call_id)["status"] == "TAKEN_OVER"
    tick(container, clock, 1)

    assert_ended(container, call_id, "TIME_LIMIT")
    assert said(container, call_id) == [*kept, ("SYSTEM", LINE_TIME_SYSTEM)]
    assert ai_after_takeover(container, call_id) == []
    assert hang_ups(container) == []
    (summary,) = summaries(client, conv_id)
    assert summary.splitlines()[1] == f"결과: {RESULT['TIME_LIMIT']}"


# --- 404 CALL_NOT_FOUND (5.4~5.6, AC27-7 "다른 사용자는 404") --------------------------------


@pytest.mark.parametrize("action", ["hangup", "takeover"])
def test_ac27_5_other_users_call_is_404_and_untouched(client, fake_llm, container, action):
    conv_id, _, call_id = placed_call(client, fake_llm, container)
    before = call_row(container, call_id), said(container, call_id)
    post = hangup if action == "hangup" else takeover

    assert_error(post(client, call_id, user="bob"), 404, "CALL_NOT_FOUND")

    assert (call_row(container, call_id), said(container, call_id)) == before
    assert hang_ups(container) == [] and take_overs(container) == []
    assert summaries(client, conv_id) == []


@pytest.mark.parametrize("action", ["hangup", "takeover"])
def test_ac27_5_unknown_call_is_404(client, container, action):
    post = hangup if action == "hangup" else takeover
    assert_error(post(client, "00000000-0000-0000-0000-000000000000"), 404, "CALL_NOT_FOUND")
    assert_error(post(client, "not-a-uuid"), 404, "CALL_NOT_FOUND")
    assert calls(container) == []


@pytest.mark.parametrize("action", ["hangup", "takeover"])
def test_ac27_5_requested_call_is_404_and_control_never_places_or_approves(
    client, fake_llm, container, action
):
    # 걸기 시작하지 않은 통화(placed_at 없음)는 404. 제어 API는 통화를 걸거나 승인하지 않는다(I-28)
    _, approval_id, call_id = requested_call(client, fake_llm, container)
    post = hangup if action == "hangup" else takeover

    assert_error(post(client, call_id), 404, "CALL_NOT_FOUND")

    row = call_row(container, call_id)
    assert row["status"] == "REQUESTED" and row["placed_at"] is None
    assert approval_row(container, approval_id)["status"] == "PENDING"
    assert [a["id"] for a in pending(client)] == [approval_id]
    assert places(container) == [] and container.telephony.calls == []
    assert said(container, call_id) == []


@pytest.mark.parametrize("status", NOT_PLACED)
@pytest.mark.parametrize("action", ["hangup", "takeover"])
def test_ac27_5_not_placed_statuses_are_404(client, container, clock, status, action):
    call_id = seed_call(container, clock, CallStatus(status))
    post = hangup if action == "hangup" else takeover
    assert_error(post(client, call_id), 404, "CALL_NOT_FOUND")
    assert call_row(container, call_id)["status"] == status


# --- 503 CALL_CONTROL_FAILED (5.5·5.6 "상태 그대로, 다시 누를 수 있음") -----------------------


def test_ac27_5_port_hangup_failure_is_503_and_the_call_stays_in_progress(
    client, fake_llm, container, clock, monkeypatch
):
    conv_id, _, call_id = placed_call(client, fake_llm, container)
    state = failing(monkeypatch, container, "hang_up")
    before = call_row(container, call_id), said(container, call_id)

    assert_error(hangup(client, call_id), 503, "CALL_CONTROL_FAILED")

    assert (call_row(container, call_id), said(container, call_id)) == before
    assert call_row(container, call_id)["status"] == "IN_PROGRESS"
    assert summaries(client, conv_id) == []
    # 다시 누를 수 있다
    state["fail"] = False
    resp = hangup(client, call_id)
    assert resp.status_code == 200, resp.text
    assert_ended(container, call_id, "HUNG_UP")
    assert len(summaries(client, conv_id)) == 1


def test_ac27_5_port_takeover_failure_is_503_and_nothing_changes(
    client, fake_llm, container, clock, monkeypatch
):
    conv_id, _, call_id = placed_call(client, fake_llm, container)
    state = failing(monkeypatch, container, "take_over")
    before = call_row(container, call_id), said(container, call_id)

    assert_error(takeover(client, call_id), 503, "CALL_CONTROL_FAILED")

    assert (call_row(container, call_id), said(container, call_id)) == before
    assert TAKEOVER_LINE not in system_lines(container, call_id)
    state["fail"] = False
    assert takeover(client, call_id).status_code == 200
    assert call_row(container, call_id)["status"] == "TAKEN_OVER"
    assert system_lines(container, call_id) == [TAKEOVER_LINE]


def test_ac27_5_port_failure_logs_no_number_name_or_ref(
    client, fake_llm, container, clock, monkeypatch, caplog
):
    # 13장: 포트 오류는 예외 이름만. 번호·이름·용건·표식·포트 메시지는 로그에 없다
    caplog.set_level(logging.DEBUG)
    _, _, call_id = placed_call(client, fake_llm, container)
    ref = call_row(container, call_id)["provider_ref"]
    failing(monkeypatch, container, "hang_up")
    failing(monkeypatch, container, "take_over")
    caplog.clear()

    assert hangup(client, call_id).status_code == 503
    assert takeover(client, call_id).status_code == 503

    logged = "\n".join(
        r.getMessage() for r in caplog.records if not r.name.startswith(("httpx", "httpcore"))
    )
    assert "status=503" in logged
    for secret in (*NUMBER_FORMS, "정비소", "수리 끝났는지", ref, "practice:", "port refused"):
        assert secret not in logged, secret


# --- 10.4 #6 걸기(트랜잭션 밖) 중에 누름: 순서 고정 ------------------------------------------


def place_then(monkeypatch, container, action):
    """연습 어댑터 `place` 안에서(표식을 돌려주기 전) 서비스 `action(user, call_id)`을 부른다."""
    original = container.telephony.place
    done: list[Any] = []

    def wrapped(brief, now):
        done.append(action("alice", brief.call_id))
        return original(brief, now)

    monkeypatch.setattr(container.telephony, "place", wrapped)
    return done


def test_race6_hangup_during_place_keeps_hung_up_and_hangs_up_the_port(
    client, fake_llm, container, clock, monkeypatch
):
    # 6.2의 4, 10.4 #6: 걸기 중 끊기 → ENDED·HUNG_UP 유지, 걸기가 돌려준 표식으로 포트 hang_up
    conv_id, approval_id, call_id = requested_call(client, fake_llm, container)
    done = place_then(monkeypatch, container, container.calls.hang_up)

    resp = decide(client, approval_id, "ONCE")

    assert resp.status_code == 200, resp.text
    assert len(done) == 1
    row = assert_ended(container, call_id, "HUNG_UP")
    assert row["provider_ref"], row
    assert hang_ups(container) == [row["provider_ref"]]
    assert [s for s, _ in said(container, call_id)].count("AI") == 0  # 끝난 통화는 말하지 않음
    (summary,) = summaries(client, conv_id)
    assert summary.splitlines()[1] == "결과: 사용자가 끊었어요."
    tick(container, clock, 30)
    assert_ended(container, call_id, "HUNG_UP")
    assert len(hang_ups(container)) == 1


def test_race6_takeover_during_place_keeps_taken_over_and_takes_over_the_port(
    client, fake_llm, container, clock, monkeypatch
):
    # 6.2의 4: 걸기 중 내가 받기 → TAKEN_OVER 유지, 포트 take_over(표식), AI는 말하지 않음
    _, approval_id, call_id = requested_call(client, fake_llm, container)
    done = place_then(monkeypatch, container, container.calls.take_over)

    resp = decide(client, approval_id, "ONCE")

    assert resp.status_code == 200, resp.text
    assert len(done) == 1
    row = call_row(container, call_id)
    assert row["status"] == "TAKEN_OVER", row
    assert row["provider_ref"] and row["started_at"] is not None, row
    assert take_overs(container) == [row["provider_ref"]]
    assert hang_ups(container) == []
    assert said(container, call_id) == [("SYSTEM", TAKEOVER_LINE)]
    tick(container, clock, 30)
    assert said(container, call_id) == [("SYSTEM", TAKEOVER_LINE)]


# --- 10.4 #4 끊기·내가 받기·작업의 5분 끝 (파일 SQLite·PostgreSQL) -----------------------------


@pytest.fixture
def pod(db, fake_llm, clock):
    """같은 DB(파일 SQLite 또는 PostgreSQL)를 쓰는 앱 둘(파드 둘), 스위치 켬."""
    from fastapi.testclient import TestClient

    apps = []
    for _ in range(2):
        st = Settings(_env_file=None, database_url=db, llm_provider="fake", calling_enabled=True)
        apps.append(create_app(settings=st, llm=fake_llm, clock=clock))
    with (
        TestClient(apps[0], raise_server_exceptions=False) as first,
        TestClient(apps[1], raise_server_exceptions=False) as second,
    ):
        yield (first, second), [a.state.container for a in apps]
    for a in apps:
        a.state.container.engine.dispose()


def long_call_at_five_minutes(client, fake_llm, container, clock, user: str = "alice"):
    """`long_talk` 통화를 걸고 4분 59초까지 진행한 뒤 시계를 300초에 둔다."""
    conv_id, _, call_id = placed_call(client, fake_llm, container, user=user, script="long_talk")
    started = as_utc(call_row(container, call_id)["started_at"])
    clock.set(started + timedelta(seconds=MAX_SECONDS - 1))
    container.calls.run_due()
    assert call_row(container, call_id)["status"] == "IN_PROGRESS"
    clock.set(started + timedelta(seconds=MAX_SECONDS))
    return conv_id, call_id


def during_events(monkeypatch, container, action):
    """작업이 사건을 읽는 중(통화를 IN_PROGRESS로 읽은 뒤, 끝내기 전)에 `action()`을 한 번 한다."""
    original = container.telephony.events
    out: list[Any] = []

    def wrapped(ref, brief, started_at, after_seq, now):
        if not out:
            out.append(action())
        return original(ref, brief, started_at, after_seq, now)

    monkeypatch.setattr(container.telephony, "events", wrapped)
    return out


def test_race4_takeover_wins_over_the_jobs_five_minute_end_no_port_hangup(
    pod, fake_llm, clock, monkeypatch
):
    # 작업이 IN_PROGRESS로 읽고 5분 끝(TIME_LIMIT)을 하려는 사이 내가 받기가 먼저 커밋:
    # 받은 통화를 포트 hang_up으로 끊지 않는다(6.3의 9 바뀐 순서, 10a 리뷰 S-1), AI 마무리 줄도
    # 없다. 받은 통화의 5분 끝(SYSTEM 줄 + TIME_LIMIT, 6.3의 8)은 늦어도 다음 회차, 요약은 1개
    (client, _), (container, _) = pod
    conv_id, call_id = long_call_at_five_minutes(client, fake_llm, container, clock)
    taken = during_events(monkeypatch, container, lambda: takeover(client, call_id))

    container.calls.run_due()
    container.calls.run_due()

    assert taken[0].status_code == 200, taken[0].text
    assert_ended(container, call_id, "TIME_LIMIT")
    assert hang_ups(container) == []
    assert LINE_TIME_AI not in [t for _, t in said(container, call_id)]
    assert ai_after_takeover(container, call_id) == []
    assert said(container, call_id)[-2:] == [
        ("SYSTEM", TAKEOVER_LINE),
        ("SYSTEM", LINE_TIME_SYSTEM),
    ]
    (summary,) = summaries(client, conv_id)
    assert summary.splitlines()[1] == f"결과: {RESULT['TIME_LIMIT']}"


def test_race4_hangup_wins_over_the_jobs_five_minute_end(pod, fake_llm, clock, monkeypatch):
    # 끊기가 먼저 커밋: HUNG_UP 그대로, 포트 hang_up은 사용자 끊기의 1번뿐, AI 마무리 줄 없음,
    # 요약 1개(작업의 _end는 0행, 6.4의 1)
    (client, _), (container, _) = pod
    conv_id, call_id = long_call_at_five_minutes(client, fake_llm, container, clock)
    ref = call_row(container, call_id)["provider_ref"]
    done = during_events(monkeypatch, container, lambda: hangup(client, call_id))

    container.calls.run_due()
    container.calls.run_due()

    assert done[0].status_code == 200, done[0].text
    assert_ended(container, call_id, "HUNG_UP")
    assert hang_ups(container) == [ref]
    assert LINE_TIME_AI not in [t for _, t in said(container, call_id)]
    (summary,) = summaries(client, conv_id)
    assert summary.splitlines()[1] == f"결과: {RESULT['HUNG_UP']}"


def test_race4_job_wins_then_takeover_and_hangup_are_409(pod, fake_llm, clock):
    # 작업이 먼저 5분 끝: IN_PROGRESS라 AI 마무리 줄 + 포트 hang_up 1번, 그 뒤 누름은 409
    (client, _), (container, _) = pod
    conv_id, call_id = long_call_at_five_minutes(client, fake_llm, container, clock)
    container.calls.run_due()

    assert_error(takeover(client, call_id), 409, "CALL_ALREADY_ENDED")
    assert_error(hangup(client, call_id), 409, "CALL_ALREADY_ENDED")

    assert_ended(container, call_id, "TIME_LIMIT")
    assert said(container, call_id)[-1] == ("AI", LINE_TIME_AI)
    assert len(hang_ups(container)) == 1
    assert TAKEOVER_LINE not in system_lines(container, call_id)
    assert len(summaries(client, conv_id)) == 1


def test_race4_takeover_during_adapter_error_end_keeps_the_taken_over_call(
    pod, fake_llm, clock, monkeypatch
):
    # 사건 읽기 세 번째 실패로 작업이 ADAPTER_ERROR 끝을 하려는 사이 내가 받기가 먼저 커밋:
    # 받은 통화는 끊지 않는다(포트 hang_up 없음, TAKEN_OVER 그대로, 6.3의 3 사건을 읽지 않음)
    (client, _), (container, _) = pod
    conv_id, _, call_id = placed_call(client, fake_llm, container, script="long_talk")
    n = {"calls": 0}
    out: list[Any] = []

    def events(ref, brief, started_at, after_seq, now):
        n["calls"] += 1
        if n["calls"] == 3:
            out.append(takeover(client, call_id))
        raise TelephonyError("read failed")

    monkeypatch.setattr(container.telephony, "events", events)
    for _ in range(3):
        tick(container, clock, 1)
    tick(container, clock, 1)

    assert out and out[0].status_code == 200, out
    row = call_row(container, call_id)
    assert row["status"] == "TAKEN_OVER", row
    assert hang_ups(container) == []
    assert summaries(client, conv_id) == []
    assert ai_after_takeover(container, call_id) == []


def test_race4_takeover_during_policy_stop_keeps_the_taken_over_call(
    pod, fake_llm, clock, monkeypatch
):
    # 가드 위반(share 밖 정보)으로 POLICY_STOP을 하려는 사이 내가 받기가 먼저 커밋: 끊지 않고,
    # 어긴 줄은 저장되지 않는다(6.3의 6: IN_PROGRESS일 때만 줄)
    from app.application.ports import CallEvent

    (client, _), (container, _) = pod
    conv_id, _, call_id = placed_call(client, fake_llm, container, script="long_talk")
    secret = "주민번호 900101-1234567"
    out: list[Any] = []

    def events(ref, brief, started_at, after_seq, now):
        if not out:
            out.append(takeover(client, call_id))
        return [
            CallEvent(
                seq=after_seq + 1,
                kind="line",
                at=now,
                speaker="AI",
                text=secret,
                disclosed=("주민번호",),
            )
        ]

    monkeypatch.setattr(container.telephony, "events", events)
    tick(container, clock, 1)
    tick(container, clock, 1)

    assert out[0].status_code == 200, out[0].text
    assert call_row(container, call_id)["status"] == "TAKEN_OVER"
    assert hang_ups(container) == []
    assert secret not in [t for _, t in said(container, call_id)]
    assert summaries(client, conv_id) == []


@pytest.mark.parametrize("round_no", range(3))
def test_race4_hangup_takeover_and_two_pods_at_five_minutes_end_once(
    pod, fake_llm, clock, round_no
):
    # 10.4 #4: 끊기·내가 받기·두 파드의 작업(300초)이 장벽으로 맞춰 동시 → 상태 하나로 끝남(ENDED),
    # 요약 알림 정확히 1개, 5xx 없음, 받은 뒤에는 AI 줄 없음, 오류 로그 없음
    (client, other), containers = pod
    conv_id, call_id = long_call_at_five_minutes(client, fake_llm, containers[0], clock)
    barrier = threading.Barrier(4)
    results: dict[str, Any] = {}
    errors: list[BaseException] = []

    def run(name, fn):
        try:
            barrier.wait(10)
            results[name] = fn()
        except BaseException as exc:  # pragma: no cover - 실패 진단용
            errors.append(exc)

    jobs = {
        "hangup": lambda: hangup(client, call_id),
        "takeover": lambda: takeover(other, call_id),
        "pod0": containers[0].calls.run_due,
        "pod1": containers[1].calls.run_due,
    }
    threads = [threading.Thread(target=run, args=item) for item in jobs.items()]
    for t in threads:
        t.start()
    for t in threads:
        t.join(30)
    assert not any(t.is_alive() for t in threads)
    assert errors == [], errors
    for c in containers:  # 받은 통화가 남았으면 같은 300초에 끝난다
        c.calls.run_due()

    assert results["hangup"].status_code in (200, 409), results["hangup"].text
    assert results["takeover"].status_code in (200, 409), results["takeover"].text
    row = call_row(containers[0], call_id)
    assert row["status"] == "ENDED", row
    assert row["end_reason"] in ("HUNG_UP", "TIME_LIMIT"), row
    if row["end_reason"] == "HUNG_UP":
        assert results["hangup"].status_code == 200
    assert len(summaries(client, conv_id)) == 1
    assert ai_after_takeover(containers[0], call_id) == []
    texts = [t for _, t in said(containers[0], call_id)]
    assert texts.count(TAKEOVER_LINE) <= 1
    assert texts.count(LINE_TIME_AI) + texts.count(LINE_TIME_SYSTEM) <= 1
    assert LONG_AI in texts  # 그 전 대화는 그대로


# --- 그 밖 -------------------------------------------------------------------------------


def test_ac27_5_control_api_needs_the_user_header(client, fake_llm, container):
    # 5장 "기존과 같은 인증": 사용자 머리글이 없으면 401, 상태 그대로
    _, _, call_id = placed_call(client, fake_llm, container)
    for path in (f"/v1/calls/{call_id}/hangup", f"/v1/calls/{call_id}/takeover"):
        assert client.post(path).status_code == 401
    assert call_row(container, call_id)["status"] == "IN_PROGRESS"
