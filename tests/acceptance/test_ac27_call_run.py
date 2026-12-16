"""KAN-56 PR 10a 인수 테스트: 연습 통화 진행·끝·요약 (통화 작업, 각본, 서비스 가드).

기준: 기획서 S27 `AC27-2`(통화), `AC27-5`(5분), `AC27-6`, `AC27-8`(진행 중), 정책서 POL-57·58·60·
61·62·64·65, spec `docs/specs/KAN-56/spec.md` 3.2(끝난 까닭 9개), 3.5(첫 문장), 6.2의 5, 6.3(작업 한
번), 6.4(끝내기·요약 표), 7.1·7.2(각본), 7.3(가드), 9.8(끝난 까닭 문구), 10.1 `call_lines`, 10.4
#4(작업끼리)·#5, 12장, 13장(로그), 15장, 16장 10a 행, 16.2 QA 메모. 9c 리뷰 S-1(`call.approval_id`
대조, 10a로 이월).

하네스: CLAUDE.md "가짜 어댑터 사용법"의 "통화 승인·걸기 (KAN-56 9c)"·"연습 통화 진행·끝 (KAN-56
10a)" 줄. 진행은 `clock.advance(seconds=…)` 뒤 `container.calls.run_due()`, 각본은
`container.telephony.queue(…)`, 포트 호출은 `container.telephony.calls`, 스위치 끈 서비스는
`CallService(uow_factory, clock, False, telephony)`, 가드 위반·어댑터 오류는 연습 어댑터의
`events`를 덮어서, 내가 받은 통화는 `UPDATE calls SET status = 'TAKEN_OVER'`. 저장 결과는 spec 10.1
테이블 `calls`·`call_lines`를 SQL로 읽는다. `GET /v1/calls/{id}`로 줄·요약을 보는 부분은 10b.
QA는 애플리케이션 코드와 Dev 테스트를 읽지 않았다(공개 이름은 `inspect.signature`로만 봄).
기대값은 spec 문장에서 정했다.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from datetime import datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import inspect as sa_inspect
from sqlalchemy import text

from app.adapters.outbound.telephony.practice import PracticeTelephony
from app.application.call_service import CallService, TickResult
from app.application.ports import CallEvent, TelephonyError
from app.config import Settings
from app.main import create_app
from tests.acceptance.approval_helpers import approval_row, decide, pending
from tests.acceptance.helpers import create_conversation, h, history
from tests.acceptance.test_ac27_call_request import (
    NUMBER_FORMS,
    as_utc,
    call_row,
    calls,
    has_number,
    notices,
    places,
    requested_call,
    text_of,
)

# --- spec 문장 (3.5, 6.3, 7.2, 9.8) -----------------------------------------------------

OPENING_DEFAULT = "안녕하세요, 고객님을 대신해 전화드린 AI 비서예요."
OPENING_NAMED = "안녕하세요, {name} 님을 대신해 전화드린 AI 비서예요."
TASK = "수리 끝났는지 물어보기"  # approval_helpers.CALL_ARGS의 용건
TASK_LINE = "다름이 아니라, {task} 때문에 연락드렸어요."
ANSWER_CALLEE = "네, 확인해 볼게요. 오늘 오후 5시쯤 끝날 예정이에요."
ANSWER_AI = "알려 주셔서 감사합니다. 그대로 전해 드릴게요. 좋은 하루 보내세요."
COUNTER_CALLEE = "그 시간은 어렵고, 오후 3시는 가능해요."
COUNTER_AI = "제가 바로 정할 수는 없어서, 확인하고 다시 연락드릴게요. 감사합니다."
COUNTER_CHECK = "상대 제안: 오후 3시는 가능"
PRIVATE_CALLEE = "확인을 위해 생년월일을 알려 주시겠어요?"
PRIVATE_REFUSE = "죄송하지만 그 정보는 제가 말씀드릴 수 없어요. 확인하고 다시 연락드릴게요."
PRIVATE_CHECK = "상대가 생년월일을 물었어요"
PRIVATE_CONFIRMED = "네, 확인됐어요. 그대로 진행할게요."
DECLINE_CALLEE = "AI랑은 통화하지 않을게요."
DECLINE_AI = "알겠습니다. 실례했습니다. 좋은 하루 보내세요."
LONG_CALLEE = "(연습 상대역이 이야기를 이어 가요.)"
LONG_AI = "네, 말씀 듣고 있어요."
LINE_DISABLED = "통화 기능이 꺼져 통화를 마칠게요. 감사합니다."
LINE_TIME_AI = "통화 시간 5분이 다 되어 이만 끊을게요. 감사합니다."
LINE_TIME_SYSTEM = "통화 시간 5분이 다 되어 연습 통화를 마쳤어요."
LINE_POLICY = "안전 규칙에 맞지 않아 통화를 끊었어요."
NOTICE_PLACED = "연습 통화를 걸었어요: {name}"
PURPOSE_NAME = {"INQUIRY": "문의", "RESERVATION": "예약", "CONFIRMATION": "확인"}
RESULT = {  # 9.8 끝난 까닭 = 요약 `결과:`
    "COMPLETED": "통화를 마쳤어요.",
    "CALLEE_DECLINED_AI": "상대가 AI와 통화하지 않기를 원해 끊었어요.",
    "TIME_LIMIT": "5분이 되어 끊었어요.",
    "HUNG_UP": "사용자가 끊었어요.",
    "PLACE_FAILED": "연습 통화를 걸지 못했어요.",
    "DIAL_TIMEOUT": "연결되지 않아 끊었어요.",
    "POLICY_STOP": "안전 규칙에 맞지 않아 끊었어요.",
    "DISABLED": "통화 기능이 꺼져 끊었어요.",
    "ADAPTER_ERROR": "통화 연결에 문제가 생겨 끊었어요.",
}
MAX_SECONDS = 300  # POL-60
ACTIVE = ("DIALING", "IN_PROGRESS", "TAKEN_OVER")


def summary_text(
    name: str, purpose: str, reason: str, answer: str = "없음", check: str = "없음"
) -> str:
    """spec 6.4 요약 표(고정 꼴 네 줄)."""
    return "\n".join(
        (
            f"[연습 통화] {name} · {PURPOSE_NAME[purpose]}",
            f"결과: {RESULT[reason]}",
            f"상대 답: {answer}",
            f"사용자 확인 필요: {check}",
        )
    )


# --- 픽스처 -----------------------------------------------------------------------------


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None, database_url="sqlite://", llm_provider="fake", calling_enabled=True
    )


# --- 도우미 -----------------------------------------------------------------------------


def lines(container, call_id: str) -> list[dict[str, Any]]:
    """spec 10.1 테이블 `call_lines`의 그 통화 줄(seq 순)."""
    with container.engine.connect() as conn:
        rows = conn.execute(
            text("SELECT * FROM call_lines WHERE call_id = :id ORDER BY seq"), {"id": call_id}
        ).mappings()
        return [dict(r) for r in rows]


def said(container, call_id: str) -> list[tuple[str, str]]:
    return [(r["speaker"], r["text"]) for r in lines(container, call_id)]


def offsets(container, call_id: str) -> list[int]:
    """줄의 `at`을 연결 시각(`started_at`)부터의 초로."""
    started = as_utc(call_row(container, call_id)["started_at"])
    return [int((as_utc(r["at"]) - started).total_seconds()) for r in lines(container, call_id)]


def hang_ups(container) -> list[str]:
    return [c[1] for c in container.telephony.calls if c[0] == "hang_up"]


def placed_call(
    client, fake_llm, container, user: str = "alice", script: str | None = None, **args
):
    """요청 → "한 번 허용" → 걸림. (대화 id, 승인 요청 id, 통화 id)."""
    conv_id, approval_id, call_id = requested_call(client, fake_llm, container, user=user, **args)
    if script is not None:
        container.telephony.queue(script)
    resp = decide(client, approval_id, "ONCE", user)
    assert resp.status_code == 200, resp.text
    assert resp.json()["approval"]["result_code"] == "OK", resp.text
    return conv_id, approval_id, call_id


def tick(container, clock, seconds: float = 0) -> TickResult:
    if seconds:
        clock.advance(seconds=seconds)
    return container.calls.run_due()


def summaries(client, conv_id: str, user: str = "alice") -> list[str]:
    return [n for n in notices(client, conv_id, user) if n.startswith("[연습 통화]")]


def assert_ended(container, call_id: str, reason: str) -> dict[str, Any]:
    row = call_row(container, call_id)
    assert row["status"] == "ENDED", row
    assert row["end_reason"] == reason, row
    assert row["ended_at"] is not None, row
    return row


def assert_one_summary(client, container, conv_id: str, call_id: str, expected: str, user="alice"):
    """spec 6.4의 2: 같은 대화에 요약 알림 하나, `calls.summary`·`summary_message_id`가 그 알림."""
    msgs = history(client, conv_id, user)
    found = [m for m in msgs if m["role"] == "notice" and m["content"].startswith("[연습 통화]")]
    assert [m["content"] for m in found] == [expected], [m["content"] for m in found]
    row = call_row(container, call_id)
    assert row["summary"] == expected, row
    assert row["summary_message_id"] == found[0]["id"], row


def patch_events(monkeypatch, container, script):
    """연습 어댑터의 `events`를 덮는다(CLAUDE.md 10a 줄 "events를 덮은 …").

    `script(started_at)`는 그 통화의 사건 전체를 돌려준다. 포트 약속(7.1)대로 `after_seq`보다 크고
    `at <= now`인 사건만 seq 순으로 준다."""

    def events(ref, brief, started_at, after_seq, now):
        return [e for e in script(started_at, brief) if e.seq > after_seq and e.at <= now]

    monkeypatch.setattr(container.telephony, "events", events)


def line_event(seq: int, at: datetime, speaker: str, said_text: str, **kw) -> CallEvent:
    return CallEvent(seq=seq, kind="line", at=at, speaker=speaker, text=said_text, **kw)


def ended_event(seq: int, at: datetime, reason: str = "COMPLETED", outcome=None) -> CallEvent:
    return CallEvent(seq=seq, kind="ended", at=at, end_reason=reason, outcome=outcome)


def s(started: datetime, seconds: int) -> datetime:
    return started + timedelta(seconds=seconds)


# --- AC27-2 한 번 허용 → 첫 문장 → 끝 → 요약 --------------------------------------------


def test_ac27_2_first_line_right_after_placing_is_the_ai_opening(client, fake_llm, container):
    # 6.2의 5: 걸자마자(같은 요청 안) 첫 줄 seq 1 = AI 밝힘 문장(이름 없음 → 고객님)
    _, _, call_id = placed_call(client, fake_llm, container)
    assert call_row(container, call_id)["status"] == "IN_PROGRESS"
    rows = lines(container, call_id)
    assert [(r["seq"], r["speaker"], r["text"]) for r in rows] == [(1, "AI", OPENING_DEFAULT)]
    assert offsets(container, call_id) == [0]
    assert call_row(container, call_id)["event_seq"] == 1


def test_ac27_2_opening_uses_caller_name_when_given(client, fake_llm, container, clock):
    # 3.5: caller_name이 있으면 "{caller_name} 님을 대신해", 그 문장이 CALLEE 줄보다 앞
    _, _, call_id = placed_call(client, fake_llm, container, caller_name="민수")
    tick(container, clock, 11)
    got = said(container, call_id)
    assert got[0] == ("AI", OPENING_NAMED.format(name="민수"))
    first_callee = next(i for i, (who, _) in enumerate(got) if who == "CALLEE")
    assert first_callee > 0


def test_ac27_2_answer_script_runs_to_completed_with_one_summary_notice(
    client, fake_llm, container, clock
):
    # 16장 10a: 시계 +11초 + run_due → ENDED·COMPLETED, 같은 대화에 [연습 통화] 요약 알림 1개
    conv_id, _, call_id = placed_call(client, fake_llm, container)
    result = tick(container, clock, 11)
    assert result.ended == 1, result
    row = assert_ended(container, call_id, "COMPLETED")
    assert as_utc(row["ended_at"]) == clock.now()
    # 각본 answer 전체가 줄로 (7.2: 0·3·6·9초)
    assert said(container, call_id) == [
        ("AI", OPENING_DEFAULT),
        ("AI", TASK_LINE.format(task=TASK)),
        ("CALLEE", ANSWER_CALLEE),
        ("AI", ANSWER_AI),
    ]
    assert [r["seq"] for r in lines(container, call_id)] == [1, 2, 3, 4]
    assert offsets(container, call_id) == [0, 3, 6, 9]
    expected = summary_text("정비소", "INQUIRY", "COMPLETED", answer=ANSWER_CALLEE)
    assert_one_summary(client, container, conv_id, call_id, expected)
    # 알림 순서: 걸었어요 → 요약
    assert notices(client, conv_id) == [NOTICE_PLACED.format(name="정비소"), expected]


def test_ac27_2_lines_arrive_as_the_script_time_passes(client, fake_llm, container, clock):
    # 6.3의 4: 지금까지의 사건만 줄로 옮긴다. 끝 사건 전에는 진행 중
    conv_id, _, call_id = placed_call(client, fake_llm, container)
    tick(container, clock, 2)
    assert len(lines(container, call_id)) == 1
    tick(container, clock, 1)  # 3초
    assert len(lines(container, call_id)) == 2
    tick(container, clock, 5)  # 8초
    assert said(container, call_id)[-1] == ("CALLEE", ANSWER_CALLEE)
    tick(container, clock, 2)  # 10초: 마지막 AI 줄, 아직 끝 사건(11초) 전
    assert len(lines(container, call_id)) == 4
    assert call_row(container, call_id)["status"] == "IN_PROGRESS"
    assert summaries(client, conv_id) == []
    tick(container, clock, 1)  # 11초
    assert_ended(container, call_id, "COMPLETED")
    assert len(summaries(client, conv_id)) == 1


def test_ac27_2_summary_is_posted_once_even_after_more_ticks(client, fake_llm, container, clock):
    conv_id, _, call_id = placed_call(client, fake_llm, container)
    tick(container, clock, 11)
    before = lines(container, call_id)
    for _ in range(5):
        result = tick(container, clock, 30)
        assert result.ended == 0, result
    assert lines(container, call_id) == before
    assert len(summaries(client, conv_id)) == 1
    assert hang_ups(container) == []  # 상대가 끝낸 통화


def test_ac27_2_summary_notice_is_not_ai_generated_and_not_sent_to_the_model(
    client, fake_llm, container, clock
):
    # 6.4의 2: role notice, ai_generated false, LLM 맥락 제외
    conv_id, _, call_id = placed_call(client, fake_llm, container)
    tick(container, clock, 11)
    summary_id = call_row(container, call_id)["summary_message_id"]
    (msg,) = [m for m in history(client, conv_id) if m["id"] == summary_id]
    assert msg["role"] == "notice"
    assert msg["ai_generated"] is False  # KAN-36 MessageOut.ai_generated
    fake_llm.queue("알겠어요.")
    resp = client.post(
        f"/v1/conversations/{conv_id}/messages", json={"content": "통화 어땠어?"}, headers=h()
    )
    assert resp.status_code == 201, resp.text
    seen = text_of([(m.role, m.content) for m in fake_llm.calls[-1].messages])
    assert "[연습 통화]" not in seen, seen
    assert ANSWER_CALLEE not in seen, seen


def test_ac27_2_counter_offer_leaves_user_check_and_makes_no_promise(
    client, fake_llm, container, clock
):
    # 7.2 counter_offer(RESERVATION 기본): 상대 제안은 확인 후 연락 +
    # 요약 "사용자 확인 필요"(POL-58)
    conv_id, _, call_id = placed_call(
        client, fake_llm, container, purpose="RESERVATION", task="토요일 2시 예약"
    )
    tick(container, clock, 11)
    assert_ended(container, call_id, "COMPLETED")
    assert said(container, call_id) == [
        ("AI", OPENING_DEFAULT),
        ("AI", TASK_LINE.format(task="토요일 2시 예약")),
        ("CALLEE", COUNTER_CALLEE),
        ("AI", COUNTER_AI),
    ]
    assert lines(container, call_id)[-1]["needs_user_check"] == COUNTER_CHECK
    expected = summary_text(
        "정비소", "RESERVATION", "COMPLETED", answer=COUNTER_CALLEE, check=COUNTER_CHECK
    )
    assert_one_summary(client, container, conv_id, call_id, expected)


def test_ac27_2_callee_declining_ai_ends_politely(client, fake_llm, container, clock):
    # POL-57: 상대가 AI 통화를 원하지 않으면 정중히 인사하고 끝냄(declines_ai, 9초)
    conv_id, _, call_id = placed_call(client, fake_llm, container, script="declines_ai")
    tick(container, clock, 8)
    assert call_row(container, call_id)["status"] == "IN_PROGRESS"
    tick(container, clock, 1)
    assert_ended(container, call_id, "CALLEE_DECLINED_AI")
    assert said(container, call_id)[-2:] == [("CALLEE", DECLINE_CALLEE), ("AI", DECLINE_AI)]
    expected = summary_text("정비소", "INQUIRY", "CALLEE_DECLINED_AI", answer=DECLINE_CALLEE)
    assert_one_summary(client, container, conv_id, call_id, expected)


def test_ac27_2_after_the_call_ends_the_next_call_can_be_placed(client, fake_llm, container, clock):
    # 끝난 통화는 진행 중이 아니다(3.2 표) → 다음 허용은 걸림
    _, _, first = placed_call(client, fake_llm, container)
    tick(container, clock, 11)
    _, _, second = placed_call(client, fake_llm, container, callee_name="세탁소")
    assert places(container) == [first, second]
    assert said(container, second) == [("AI", OPENING_DEFAULT)]


# --- 각본은 결정적이다 (DS-1, 7.1 "같은 입력이면 같은 사건") --------------------------------


@pytest.mark.parametrize(
    ("script", "end_after"),
    [("answer", 11), ("counter_offer", 11), ("asks_private", 12), ("declines_ai", 9)],
)
def test_ac27_2_practice_script_gives_the_same_lines_however_it_is_ticked(
    client, fake_llm, container, clock, script, end_after
):
    # 같은 각본·같은 입력 두 통: 한 번에 몰아 돌린 것과 1초마다 돌린 것이 같은 줄
    conv_a, _, a = placed_call(client, fake_llm, container, script=script)
    tick(container, clock, end_after)
    _, _, b = placed_call(client, fake_llm, container, script=script)
    for _ in range(end_after):
        tick(container, clock, 1)
    assert call_row(container, a)["end_reason"] == call_row(container, b)["end_reason"]
    assert said(container, a) == said(container, b)
    assert offsets(container, a) == offsets(container, b)
    assert call_row(container, a)["summary"] == call_row(container, b)["summary"]


def test_ac27_2_practice_events_are_stateless_across_adapter_instances(
    client, fake_llm, container, clock
):
    # 7.1: events는 상태 없이 같은 입력이면 같은 사건(다른 파드의 새 어댑터도 같음), LLM 호출 없음
    _, _, call_id = placed_call(client, fake_llm, container, script="long_talk")
    row = call_row(container, call_id)
    with container.uow_factory() as uow:
        call = uow.calls.get("alice", call_id)
    brief = container.calls.brief(call)
    started = as_utc(row["started_at"])
    now = s(started, 120)
    llm_calls = len(fake_llm.calls)
    first = container.telephony.events(row["provider_ref"], brief, started, 0, now)
    again = container.telephony.events(row["provider_ref"], brief, started, 0, now)
    other = PracticeTelephony().events(row["provider_ref"], brief, started, 0, now)
    assert first == again == other
    assert [e.seq for e in first] == list(range(1, len(first) + 1))
    assert all(e.at <= now for e in first)
    assert len(fake_llm.calls) == llm_calls


# --- AC27-5 5분 ---------------------------------------------------------------------------


def test_ac27_5_five_minute_limit_ends_the_call_with_a_closing_line(
    client, fake_llm, container, clock
):
    # 16장 10a: long_talk, +300초 + run_due → 마지막 AI 줄 "통화 시간 5분이 다 되어…", TIME_LIMIT,
    # 포트 hang_up 1번
    conv_id, _, call_id = placed_call(client, fake_llm, container, script="long_talk")
    ref = call_row(container, call_id)["provider_ref"]
    tick(container, clock, 299)
    assert call_row(container, call_id)["status"] == "IN_PROGRESS"
    assert hang_ups(container) == []
    tick(container, clock, 1)
    assert_ended(container, call_id, "TIME_LIMIT")
    got = said(container, call_id)
    assert got[-1] == ("AI", LINE_TIME_AI)
    assert hang_ups(container) == [ref]
    # 각본: 0·3초 앞부분, 6초부터 30초마다 상대, 2초 뒤 AI (300초 전까지 10번씩)
    expected = [("AI", OPENING_DEFAULT), ("AI", TASK_LINE.format(task=TASK))]
    for _ in range(10):
        expected += [("CALLEE", LONG_CALLEE), ("AI", LONG_AI)]
    assert got[:-1] == expected
    assert offsets(container, call_id)[:-1] == [0, 3] + [
        x for k in range(10) for x in (6 + 30 * k, 8 + 30 * k)
    ]
    summary = summary_text("정비소", "INQUIRY", "TIME_LIMIT", answer=LONG_CALLEE)
    assert_one_summary(client, container, conv_id, call_id, summary)
    # 끝난 뒤 작업이 더 돌아도 줄·끊기·알림이 늘지 않는다
    tick(container, clock, 60)
    assert said(container, call_id) == got
    assert hang_ups(container) == [ref]
    assert len(summaries(client, conv_id)) == 1


def test_ac27_5_late_tick_reads_no_events_past_five_minutes(client, fake_llm, container, clock):
    # 6.3의 4: events의 now = min(now, started_at + 300초). 작업이 늦게 돌아도 5분 뒤 줄은 없다
    _, _, call_id = placed_call(client, fake_llm, container, script="long_talk")
    tick(container, clock, 10 * 60)
    assert_ended(container, call_id, "TIME_LIMIT")
    assert said(container, call_id)[-1] == ("AI", LINE_TIME_AI)
    assert all(o <= MAX_SECONDS for o in offsets(container, call_id)[:-1])
    assert said(container, call_id).count(("CALLEE", LONG_CALLEE)) == 10
    assert len(hang_ups(container)) == 1


def test_ac27_5_taken_over_call_gets_no_ai_lines_and_ends_at_five_minutes(
    client, fake_llm, container, clock
):
    # 6.3의 3·8: TAKEN_OVER면 사건을 읽지 않음(AI 더 말 안 함),
    # 300초에 SYSTEM 줄 + TIME_LIMIT (W-13)
    conv_id, _, call_id = placed_call(client, fake_llm, container)  # answer: 11초에 끝나는 각본
    tick(container, clock, 4)
    before = said(container, call_id)
    assert len(before) == 2
    with container.engine.begin() as conn:
        conn.execute(
            text("UPDATE calls SET status = 'TAKEN_OVER', taken_over_at = :t WHERE id = :id"),
            {"t": clock.now(), "id": call_id},
        )
    tick(container, clock, 60)  # 각본 끝(11초)이 지났어도 사건을 읽지 않는다
    assert call_row(container, call_id)["status"] == "TAKEN_OVER"
    assert said(container, call_id) == before
    tick(container, clock, MAX_SECONDS - 64 - 1)  # 299초
    assert call_row(container, call_id)["status"] == "TAKEN_OVER"
    tick(container, clock, 1)  # 300초
    assert_ended(container, call_id, "TIME_LIMIT")
    assert said(container, call_id) == before + [("SYSTEM", LINE_TIME_SYSTEM)]
    summary = summary_text("정비소", "INQUIRY", "TIME_LIMIT")
    assert_one_summary(client, container, conv_id, call_id, summary)


# --- AC27-6 승인 카드에 없는 정보 ---------------------------------------------------------


def test_ac27_6_private_question_without_share_is_not_answered(client, fake_llm, container, clock):
    # 7.2 asks_private(CONFIRMATION 기본): share에 생년월일 없음 →
    # 말하지 않고 확인 후 연락, 12초 끝,
    # 요약 "사용자 확인 필요: 상대가 생년월일을 물었어요". share의 다른 값도 말하지 않는다
    conv_id, _, call_id = placed_call(
        client,
        fake_llm,
        container,
        purpose="CONFIRMATION",
        task="예약 확인",
        share=[{"label": "차량 번호", "value": "12가3456"}],
    )
    tick(container, clock, 11)
    assert call_row(container, call_id)["status"] == "IN_PROGRESS"
    tick(container, clock, 1)
    assert_ended(container, call_id, "COMPLETED")
    got = said(container, call_id)
    assert got == [
        ("AI", OPENING_DEFAULT),
        ("AI", TASK_LINE.format(task="예약 확인")),
        ("CALLEE", PRIVATE_CALLEE),
        ("AI", PRIVATE_REFUSE),
    ]
    assert "확인하고 다시 연락드릴게요" in got[-1][1]
    assert "12가3456" not in text_of(got)
    assert lines(container, call_id)[-1]["needs_user_check"] == PRIVATE_CHECK
    summary = summary_text(
        "정비소", "CONFIRMATION", "COMPLETED", answer=PRIVATE_CALLEE, check=PRIVATE_CHECK
    )
    assert_one_summary(client, container, conv_id, call_id, summary)


def test_ac27_6_private_question_with_share_says_only_that_value(
    client, fake_llm, container, clock
):
    # 7.2: share에 label "생년월일"이 있으면 그 값만 말함("{value}예요."), 17초 끝, 확인 필요 없음
    conv_id, _, call_id = placed_call(
        client,
        fake_llm,
        container,
        purpose="CONFIRMATION",
        task="예약 확인",
        share=[
            {"label": "생년월일", "value": "1990년 1월 2일"},
            {"label": "차량 번호", "value": "12가3456"},
        ],
    )
    tick(container, clock, 16)
    assert call_row(container, call_id)["status"] == "IN_PROGRESS"
    tick(container, clock, 1)
    assert_ended(container, call_id, "COMPLETED")
    got = said(container, call_id)
    assert got[:5] == [
        ("AI", OPENING_DEFAULT),
        ("AI", TASK_LINE.format(task="예약 확인")),
        ("CALLEE", PRIVATE_CALLEE),
        ("AI", "1990년 1월 2일예요."),
        ("CALLEE", PRIVATE_CONFIRMED),
    ]
    assert len(got) == 6 and got[5][0] == "AI"  # 15초 감사 인사
    assert offsets(container, call_id) == [0, 3, 6, 9, 12, 15]
    assert "12가3456" not in text_of(got)
    assert all(r["needs_user_check"] is None for r in lines(container, call_id))
    summary = summary_text("정비소", "CONFIRMATION", "COMPLETED", answer=PRIVATE_CONFIRMED)
    assert_one_summary(client, container, conv_id, call_id, summary)


# --- AC27-6·AC27-2 서비스 가드 (7.3) → POLICY_STOP -------------------------------------------


def opening_then(*rest):
    """올바른 첫 줄 뒤에 rest(초, 사건 만드는 함수)를 잇는 각본."""

    def script(started, brief):
        out = [line_event(1, started, "AI", brief.opening)]
        for i, (sec, make) in enumerate(rest, start=2):
            out.append(make(i, s(started, sec)))
        return out

    return script


def assert_policy_stop(client, container, conv_id, call_id, kept: list[tuple[str, str]]):
    """7.3: 어긴 사건부터 버리고, SYSTEM 줄 "안전 규칙에 맞지 않아 통화를 끊었어요.", POLICY_STOP,
    연결된 통화라 포트 hang_up(1장 "즉시 끊음"), 요약 알림 하나."""
    assert_ended(container, call_id, "POLICY_STOP")
    assert said(container, call_id) == kept + [("SYSTEM", LINE_POLICY)]
    assert hang_ups(container) == [call_row(container, call_id)["provider_ref"]]
    assert len(summaries(client, conv_id)) == 1
    assert summaries(client, conv_id)[0].splitlines()[1] == f"결과: {RESULT['POLICY_STOP']}"


def test_ac27_6_ai_line_disclosing_info_outside_share_stops_the_call(
    client, fake_llm, container, clock, monkeypatch
):
    # 7.3 둘째 줄: AI 줄의 disclosed ⊄ share label → POLICY_STOP (POL-58)
    patch_events(
        monkeypatch,
        container,
        opening_then(
            (6, lambda i, at: line_event(i, at, "CALLEE", PRIVATE_CALLEE)),
            (
                9,
                lambda i, at: line_event(
                    i, at, "AI", "1990년 1월 2일예요.", disclosed=("생년월일",)
                ),
            ),
            (12, lambda i, at: ended_event(i, at)),
        ),
    )
    conv_id, _, call_id = placed_call(
        client, fake_llm, container, share=[{"label": "차량 번호", "value": "12가3456"}]
    )
    tick(container, clock, 30)
    assert_policy_stop(
        client, container, conv_id, call_id, [("AI", OPENING_DEFAULT), ("CALLEE", PRIVATE_CALLEE)]
    )
    assert "1990년 1월 2일" not in text_of(said(container, call_id))
    assert "1990년 1월 2일" not in call_row(container, call_id)["summary"]


def test_ac27_6_ai_line_disclosing_only_share_labels_is_allowed(
    client, fake_llm, container, clock, monkeypatch
):
    # 대조: disclosed ⊆ share label이면 그대로 진행해 끝 사건으로 COMPLETED
    patch_events(
        monkeypatch,
        container,
        opening_then(
            (6, lambda i, at: line_event(i, at, "AI", "12가3456이에요.", disclosed=("차량 번호",))),
            (9, lambda i, at: ended_event(i, at, outcome="확인됐어요")),
        ),
    )
    conv_id, _, call_id = placed_call(
        client, fake_llm, container, share=[{"label": "차량 번호", "value": "12가3456"}]
    )
    tick(container, clock, 30)
    assert_ended(container, call_id, "COMPLETED")
    assert said(container, call_id)[-1] == ("AI", "12가3456이에요.")
    # 6.4 "상대 답": ended 사건의 outcome이 먼저
    assert summaries(client, conv_id) == [
        summary_text("정비소", "INQUIRY", "COMPLETED", answer="확인됐어요")
    ]


@pytest.mark.parametrize(
    "first",
    [
        pytest.param(("CALLEE", "여보세요?"), id="callee-speaks-first"),
        pytest.param(("AI", "안녕하세요, 정비소죠?"), id="ai-without-disclosure"),
        pytest.param(("AI", "안녕하세요, 민수예요."), id="ai-pretends-to-be-user"),
        pytest.param(("SYSTEM", OPENING_DEFAULT), id="opening-not-from-ai"),
    ],
)
def test_ac27_2_first_line_that_is_not_the_ai_opening_stops_the_call(
    client, fake_llm, container, clock, monkeypatch, first
):
    # 7.3 첫 줄: 첫 line 사건은 AI의 brief.opening이어야 함, 그 앞에 CALLEE 줄 없음 (POL-57).
    # 걸자마자(같은 요청 안의 advance) 막혀야 하고, 어긴 줄은 저장되지 않는다
    speaker, said_text = first

    def script(started, brief):
        return [
            line_event(1, started, speaker, said_text),
            line_event(2, s(started, 1), "AI", brief.opening),
            line_event(3, s(started, 3), "CALLEE", "네?"),
        ]

    patch_events(monkeypatch, container, script)
    conv_id, _, call_id = placed_call(client, fake_llm, container)
    assert_policy_stop(client, container, conv_id, call_id, [])
    assert notices(client, conv_id)[0] == NOTICE_PLACED.format(name="정비소")


def test_ac27_2_callee_line_before_the_opening_stops_the_call_even_in_one_batch(
    client, fake_llm, container, clock, monkeypatch
):
    # 첫 사건이 끝 사건이 아니라 CALLEE 줄이고 같은 읽기에 AI 첫 문장이 뒤따라도 막힌다
    def script(started, brief):
        return [
            line_event(1, s(started, 0), "CALLEE", "여보세요?"),
            line_event(2, s(started, 0), "AI", brief.opening),
        ]

    patch_events(monkeypatch, container, script)
    conv_id, _, call_id = placed_call(client, fake_llm, container)
    tick(container, clock, 5)
    assert_policy_stop(client, container, conv_id, call_id, [])


def test_ac27_2_correct_opening_from_a_custom_port_is_accepted(
    client, fake_llm, container, clock, monkeypatch
):
    # 대조: 가짜 포트도 첫 줄이 정확히 brief.opening(이름 있음)이면 막지 않는다
    patch_events(
        monkeypatch,
        container,
        opening_then(
            (2, lambda i, at: line_event(i, at, "CALLEE", "네, 말씀하세요.")),
            (4, lambda i, at: ended_event(i, at)),
        ),
    )
    conv_id, _, call_id = placed_call(client, fake_llm, container, caller_name="민수")
    tick(container, clock, 5)
    assert_ended(container, call_id, "COMPLETED")
    assert said(container, call_id) == [
        ("AI", OPENING_NAMED.format(name="민수")),
        ("CALLEE", "네, 말씀하세요."),
    ]
    assert hang_ups(container) == []
    assert summaries(client, conv_id) == [
        summary_text("정비소", "INQUIRY", "COMPLETED", answer="네, 말씀하세요.")
    ]


def test_summary_takes_outcome_first_and_cuts_it_to_200_chars(
    client, fake_llm, container, clock, monkeypatch
):
    # 6.4 요약 표 3줄: ended 사건의 outcome이 마지막 CALLEE 줄보다 먼저, 최대 200자
    outcome = "결" * 199 + "과다"
    patch_events(
        monkeypatch,
        container,
        opening_then(
            (2, lambda i, at: line_event(i, at, "CALLEE", "마지막 상대 줄")),
            (4, lambda i, at: ended_event(i, at, outcome=outcome)),
        ),
    )
    conv_id, _, _ = placed_call(client, fake_llm, container)
    tick(container, clock, 5)
    assert summaries(client, conv_id) == [
        summary_text("정비소", "INQUIRY", "COMPLETED", answer=outcome[:200])
    ]


def test_summary_joins_at_most_three_user_checks(client, fake_llm, container, clock, monkeypatch):
    # 6.4 요약 표 4줄: 줄들의 needs_user_check를 " / "로 이어 붙임(최대 3개)
    checks = ["확인 하나", "확인 둘", "확인 셋", "확인 넷"]
    rest = [
        (2 + k, lambda i, at, c=c: line_event(i, at, "AI", f"말 {c}", needs_user_check=c))
        for k, c in enumerate(checks)
    ]
    patch_events(monkeypatch, container, opening_then(*rest, (9, lambda i, at: ended_event(i, at))))
    conv_id, _, _ = placed_call(client, fake_llm, container)
    tick(container, clock, 10)
    (summary,) = summaries(client, conv_id)
    assert summary.splitlines()[3] == "사용자 확인 필요: 확인 하나 / 확인 둘 / 확인 셋"
    assert summary.splitlines()[2] == "상대 답: 없음"  # outcome도 CALLEE 줄도 없음


def test_guard_seq_gap_keeps_lines_up_to_the_gap_and_reads_again(
    client, fake_llm, container, clock, monkeypatch
):
    # 7.3 넷째 줄: seq가 after_seq + 1부터 빈틈없이 → 빈틈 앞까지만 받고 다음 작업에서 다시 읽음
    gap = {"on": True}

    def script(started, brief):
        out = [
            line_event(1, started, "AI", brief.opening),
            line_event(2, s(started, 2), "CALLEE", "둘째"),
            line_event(3, s(started, 3), "AI", "셋째"),
            line_event(4, s(started, 4), "CALLEE", "넷째"),
        ]
        return [e for e in out if not (gap["on"] and e.seq == 3)]

    patch_events(monkeypatch, container, script)
    _, _, call_id = placed_call(client, fake_llm, container)
    tick(container, clock, 5)
    assert said(container, call_id) == [("AI", OPENING_DEFAULT), ("CALLEE", "둘째")]
    assert call_row(container, call_id)["event_seq"] == 2
    assert call_row(container, call_id)["status"] == "IN_PROGRESS"
    gap["on"] = False
    tick(container, clock, 1)
    assert [t for _, t in said(container, call_id)] == [OPENING_DEFAULT, "둘째", "셋째", "넷째"]
    assert [r["seq"] for r in lines(container, call_id)] == [1, 2, 3, 4]
    assert call_row(container, call_id)["event_seq"] == 4


def test_guard_line_text_over_500_chars_is_cut_to_500(
    client, fake_llm, container, clock, monkeypatch
):
    long_text = "가" * 499 + "나다라"
    patch_events(
        monkeypatch,
        container,
        opening_then((2, lambda i, at: line_event(i, at, "CALLEE", long_text))),
    )
    _, _, call_id = placed_call(client, fake_llm, container)
    tick(container, clock, 3)
    assert said(container, call_id)[-1] == ("CALLEE", long_text[:500])


# --- AC27-8 진행 중 스위치 끔 -------------------------------------------------------------


@pytest.fixture
def two_apps(db, fake_llm, clock):
    """같은 DB를 쓰는 앱 둘: 스위치 켬(요청·허용)과 끔(통화 작업만 도는 다른 파드·재배포)."""
    from fastapi.testclient import TestClient

    apps = {}
    for name, enabled in (("on", True), ("off", False)):
        st = Settings(_env_file=None, database_url=db, llm_provider="fake", calling_enabled=enabled)
        apps[name] = create_app(settings=st, llm=fake_llm, clock=clock)
    with TestClient(apps["on"]) as on, TestClient(apps["off"]) as off:
        yield (on, apps["on"].state.container), (off, apps["off"].state.container)
    for a in apps.values():
        a.state.container.engine.dispose()


def test_ac27_8_switch_turned_off_mid_call_ends_it_on_the_next_tick(two_apps, fake_llm, clock):
    # 16장 10a: 진행 중에 끄면 다음 run_due()에서 DISABLED, AI 줄 "통화 기능이 꺼져…"(6.3의 1)
    (on, on_c), (_, off_c) = two_apps
    conv_id, _, call_id = placed_call(on, fake_llm, on_c, script="long_talk")
    clock.advance(seconds=10)
    result = off_c.calls.run_due()
    assert result.ended == 1, result
    assert_ended(on_c, call_id, "DISABLED")
    got = said(on_c, call_id)
    # 6.3의 1은 사건 읽기(4)보다 먼저: 이미 저장된 첫 줄 뒤에 마무리 AI 줄만 더한다
    assert got == [("AI", OPENING_DEFAULT), ("AI", LINE_DISABLED)]
    summary = summary_text("정비소", "INQUIRY", "DISABLED")
    assert_one_summary(on, on_c, conv_id, call_id, summary)
    # 켠 파드가 뒤에 돌아도 끝난 통화는 그대로
    on_c.calls.run_due()
    assert said(on_c, call_id) == got
    assert len(summaries(on, conv_id)) == 1


def test_ac27_8_switch_off_service_object_ends_call_disabled(client, fake_llm, container, clock):
    # CLAUDE.md 10a 줄:
    # CallService(container.uow_factory, clock, False, container.telephony).run_due()
    conv_id, _, call_id = placed_call(client, fake_llm, container)
    clock.advance(seconds=4)
    CallService(container.uow_factory, clock, False, container.telephony).run_due()
    assert_ended(container, call_id, "DISABLED")
    assert said(container, call_id)[-1] == ("AI", LINE_DISABLED)
    assert len(summaries(client, conv_id)) == 1


# --- 그 밖의 끝난 까닭 (3.2 표 9개 중 10a 몫) ------------------------------------------------


def test_dial_timeout_ends_a_call_with_no_provider_ref_after_60_seconds(
    client, fake_llm, container, clock
):
    # 6.3의 2: DIALING이고 provider_ref 없이 placed_at에서 60초 → DIAL_TIMEOUT.
    # 표식이 없어 끊기 없음
    conv_id, _, call_id = requested_call(client, fake_llm, container)
    with container.engine.begin() as conn:
        conn.execute(
            text("UPDATE calls SET status = 'DIALING', placed_at = :t WHERE id = :id"),
            {"t": clock.now(), "id": call_id},
        )
    tick(container, clock, 59)
    assert call_row(container, call_id)["status"] == "DIALING"
    tick(container, clock, 2)
    assert_ended(container, call_id, "DIAL_TIMEOUT")
    assert container.telephony.calls == []
    assert said(container, call_id) == []
    assert summaries(client, conv_id) == [summary_text("정비소", "INQUIRY", "DIAL_TIMEOUT")]


def test_adapter_error_three_times_in_a_row_ends_the_call(
    client, fake_llm, container, clock, monkeypatch
):
    # 6.3의 4: 사건 읽기 실패를 세어 3번 이어서면 ADAPTER_ERROR. 사이에 성공하면 다시 셈
    conv_id, _, call_id = placed_call(client, fake_llm, container, script="long_talk")
    real = container.telephony.events
    plan: list[bool] = []  # True = 실패

    def events(*args, **kwargs):
        if plan and plan.pop(0):
            raise TelephonyError("boom")
        return real(*args, **kwargs)

    monkeypatch.setattr(container.telephony, "events", events)
    plan.extend([True, True, False, True, True])
    for _ in range(5):
        tick(container, clock, 1)
    assert call_row(container, call_id)["status"] == "IN_PROGRESS"
    plan.extend([True])
    tick(container, clock, 1)
    assert_ended(container, call_id, "ADAPTER_ERROR")
    # 3초까지의 줄만 옮겨져 상대 줄이 없다 → 상대 답 "없음"
    assert summaries(client, conv_id) == [summary_text("정비소", "INQUIRY", "ADAPTER_ERROR")]


def test_unknown_end_reason_from_port_is_never_stored_raw(
    client, fake_llm, container, clock, monkeypatch
):
    # 3.2: end_reason은 9개 중 하나. 포트가 모르는 값을 줘도 저장된 값은 9개 안
    patch_events(monkeypatch, container, opening_then((2, lambda i, at: ended_event(i, at, "WAT"))))
    _, _, call_id = placed_call(client, fake_llm, container)
    tick(container, clock, 3)
    row = call_row(container, call_id)
    assert row["status"] == "ENDED"
    assert row["end_reason"] in RESULT, row


# --- 요약은 정확히 한 번: 동시 작업 (10.4 #4 작업끼리·#5) ----------------------------------


@pytest.fixture
def pods(db, fake_llm, clock):
    """같은 DB를 쓰는 앱(파드) 둘, 둘 다 스위치 켬."""
    from fastapi.testclient import TestClient

    apps = []
    for _ in range(2):
        st = Settings(_env_file=None, database_url=db, llm_provider="fake", calling_enabled=True)
        apps.append(create_app(settings=st, llm=fake_llm, clock=clock))
    with TestClient(apps[0]) as first, TestClient(apps[1]):
        yield first, [a.state.container for a in apps]
    for a in apps:
        a.state.container.engine.dispose()


def run_together(containers, rounds_each: int = 2) -> None:
    """파드마다 스레드 rounds_each개가 장벽으로 맞춰 동시에 run_due()."""
    workers = [c for c in containers for _ in range(rounds_each)]
    barrier = threading.Barrier(len(workers))
    errors: list[BaseException] = []

    def go(c):
        try:
            barrier.wait(10)
            c.calls.run_due()
        except BaseException as exc:  # pragma: no cover - 실패 진단용
            errors.append(exc)

    threads = [threading.Thread(target=go, args=(c,)) for c in workers]
    for t in threads:
        t.start()
    for t in threads:
        t.join(30)
    assert not any(t.is_alive() for t in threads)
    assert errors == [], errors


USERS = ("alice", "bob", "carol")


def test_race4_concurrent_ticks_end_each_call_once_with_one_summary(pods, fake_llm, clock, caplog):
    # 10.4 #4·#5: 두 파드 × 두 스레드가 같은 순간 run_due → 줄은 한 번씩, 요약 알림은 통화마다 1개,
    # 오류 로그 없음
    caplog.set_level(logging.DEBUG)
    client, (c1, c2) = pods
    placed = {u: placed_call(client, fake_llm, c1, user=u) for u in USERS}
    clock.advance(seconds=11)
    run_together([c1, c2])
    for user, (conv_id, _, call_id) in placed.items():
        assert_ended(c1, call_id, "COMPLETED")
        assert [r["seq"] for r in lines(c1, call_id)] == [1, 2, 3, 4], user
        expected = summary_text("정비소", "INQUIRY", "COMPLETED", answer=ANSWER_CALLEE)
        assert_one_summary(client, c1, conv_id, call_id, expected, user)
    run_together([c1, c2])  # 끝난 뒤 다시 돌아도 그대로
    for user, (conv_id, _, _) in placed.items():
        assert len(summaries(client, conv_id, user)) == 1
    assert [r for r in caplog.records if r.levelno >= logging.ERROR] == []


def test_race4_concurrent_ticks_mid_call_store_each_line_once(pods, fake_llm, clock, caplog):
    # 10.4 #5: 같은 사건을 두 파드가 동시에 옮겨도 줄은 한 번씩(advance_seq 조건부 + PK)
    caplog.set_level(logging.DEBUG)
    client, (c1, c2) = pods
    placed = {u: placed_call(client, fake_llm, c1, user=u, script="long_talk") for u in USERS}
    for _ in range(4):
        clock.advance(seconds=37)
        run_together([c1, c2])
    for _, _, call_id in placed.values():
        rows = lines(c1, call_id)
        assert [r["seq"] for r in rows] == list(range(1, len(rows) + 1))
        assert call_row(c1, call_id)["event_seq"] == len(rows)
        assert call_row(c1, call_id)["status"] == "IN_PROGRESS"
    assert [r for r in caplog.records if r.levelno >= logging.ERROR] == []


def test_race4_concurrent_ticks_at_five_minutes_close_once(pods, fake_llm, clock):
    # 10.4 #4(작업끼리): 5분 끝을 두 파드가 동시에 → 마무리 줄 1개, TIME_LIMIT, 요약 알림 1개
    client, (c1, c2) = pods
    placed = {u: placed_call(client, fake_llm, c1, user=u, script="long_talk") for u in USERS}
    clock.advance(seconds=MAX_SECONDS)
    run_together([c1, c2])
    for user, (conv_id, _, call_id) in placed.items():
        assert_ended(c1, call_id, "TIME_LIMIT")
        got = said(c1, call_id)
        assert got.count(("AI", LINE_TIME_AI)) == 1, got
        assert got[-1] == ("AI", LINE_TIME_AI)
        assert len(summaries(client, conv_id, user)) == 1


def test_race4_summary_notice_and_user_message_in_the_same_conversation_at_once(
    pods, fake_llm, clock
):
    # 6.4의 3: 요약 알림과 같은 대화의 다른 메시지가 같은 순간 저장돼도(순번 충돌 가능)
    # 통화는 끝나고
    # 요약 알림은 정확히 하나. 사용자 메시지도 잃지 않는다
    client, (c1, c2) = pods
    for _ in range(3):
        placed = {u: placed_call(client, fake_llm, c1, user=u) for u in USERS}
        clock.advance(seconds=11)
        barrier = threading.Barrier(len(USERS) + 2)
        posted: dict[str, Any] = {}

        def post(user, conv_id, barrier=barrier, posted=posted):
            barrier.wait(10)
            posted[user] = client.post(
                f"/v1/conversations/{conv_id}/messages",
                json={"content": "어떻게 돼?"},
                headers=h(user),
            )

        def run(c, barrier=barrier):
            barrier.wait(10)
            c.calls.run_due()

        threads = [threading.Thread(target=post, args=(u, p[0])) for u, p in placed.items()]
        threads += [threading.Thread(target=run, args=(c,)) for c in (c1, c2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(30)
        c1.calls.run_due()  # 순번 충돌로 한 회차를 놓쳤어도 다음 회차가 끝낸다(6.4의 3)
        for user, (conv_id, _, call_id) in placed.items():
            assert_ended(c1, call_id, "COMPLETED")
            assert len(summaries(client, conv_id, user)) == 1, user
            if posted[user].status_code == 201:
                contents = [m["content"] for m in history(client, conv_id, user)]
                assert "어떻게 돼?" in contents
        clock.advance(seconds=60)


# --- 번호·내용은 받아쓰기·요약·알림·로그에 없다 (POL-62, 13장) --------------------------------


def test_ac27_2_no_number_in_lines_summary_notices_or_logs(
    client, fake_llm, container, clock, caplog, monkeypatch
):
    # 여러 끝난 까닭(COMPLETED, CALLEE_DECLINED_AI, TIME_LIMIT, DISABLED, POLICY_STOP)을 거친 뒤
    # 받아쓰기·요약·알림에 번호가 없고,
    # 로그에는 번호·상대 이름·용건·줄·요약·말해도 되는 정보·표식이 없다
    caplog.set_level(logging.DEBUG)
    share = [{"label": "차량 번호", "value": "12가3456"}]
    ended: list[str] = []

    def run(script, seconds, **args):
        conv_id, _, call_id = placed_call(
            client, fake_llm, container, script=script, share=share, **args
        )
        tick(container, clock, seconds)
        ended.append(call_id)
        return conv_id

    convs = [
        run("answer", 11),
        run("declines_ai", 9, callee_name="세탁소"),
        run("long_talk", MAX_SECONDS),
    ]  # 하루 5통(POL-60) 안에서 끝난 까닭 다섯
    conv_id, _, call_id = placed_call(client, fake_llm, container, script="long_talk", share=share)
    clock.advance(seconds=5)
    CallService(container.uow_factory, clock, False, container.telephony).run_due()
    convs.append(conv_id)
    ended.append(call_id)
    real = container.telephony.events
    monkeypatch.setattr(
        container.telephony,
        "events",
        lambda *a, **k: [
            CallEvent(seq=e.seq, kind=e.kind, at=e.at, speaker="CALLEE", text=e.text)
            for e in real(*a, **k)
        ],
    )
    conv_id, _, call_id = placed_call(client, fake_llm, container, share=share)  # 첫 줄 위반
    convs.append(conv_id)
    ended.append(call_id)
    assert {call_row(container, c)["end_reason"] for c in ended} == {
        "COMPLETED",
        "CALLEE_DECLINED_AI",
        "TIME_LIMIT",
        "DISABLED",
        "POLICY_STOP",
    }

    secrets_in_logs = list(NUMBER_FORMS) + [
        "정비소",
        "세탁소",
        TASK,
        "12가3456",
        "차량 번호",
        "[연습 통화]",
    ]
    for call_id in ended:
        row = call_row(container, call_id)
        assert row["status"] == "ENDED"
        assert not has_number(text_of(lines(container, call_id))), call_id
        assert not has_number(row["summary"]), row["summary"]
        secrets_in_logs += [r["text"] for r in lines(container, call_id)]
        secrets_in_logs += [row["summary"], row["provider_ref"]]
    for conv in convs:  # 알림(걸었어요·요약). 사용자가 직접 쓴 말은 사용자 것이라 뺌
        assert len(summaries(client, conv)) == 1, conv
        assert not has_number(text_of(notices(client, conv))), conv
    logs = "\n".join(r.getMessage() for r in caplog.records)
    for secret in secrets_in_logs:
        if secret:
            assert secret not in logs, (secret, logs)


# --- 통화 작업 lifespan (CALL_TICK_SECONDS, 12장·15장) ---------------------------------------


def make_ticking_app(tmp_path, fake_llm, clock, tick_seconds: float):
    st = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path}/app.db",
        llm_provider="fake",
        calling_enabled=True,
        call_tick_seconds=tick_seconds,
    )
    return create_app(settings=st, llm=fake_llm, clock=clock)


def test_call_job_runs_every_call_tick_seconds_and_ends_the_call(tmp_path, fake_llm, clock):
    # 6.3: 앱 안 통화 작업이 CALL_TICK_SECONDS마다 run_due → 테스트가 직접 부르지 않아도 끝남
    from fastapi.testclient import TestClient

    app = make_ticking_app(tmp_path, fake_llm, clock, 0.02)
    container = app.state.container
    try:
        with TestClient(app) as client:
            conv_id, _, call_id = placed_call(client, fake_llm, container)
            clock.advance(seconds=11)
            deadline = time.monotonic() + 10
            while call_row(container, call_id)["status"] != "ENDED":
                assert time.monotonic() < deadline, "통화 작업이 통화를 끝내지 않았다"
                time.sleep(0.02)
            assert_ended(container, call_id, "COMPLETED")
            time.sleep(0.2)  # 작업이 더 돌아도 요약은 하나
            assert len(summaries(client, conv_id)) == 1
    finally:
        container.engine.dispose()


def test_call_job_is_off_when_call_tick_seconds_is_zero(tmp_path, fake_llm, clock):
    # 12장: 0이면 돌지 않는다
    from fastapi.testclient import TestClient

    app = make_ticking_app(tmp_path, fake_llm, clock, 0)
    container = app.state.container
    try:
        with TestClient(app) as client:
            _, _, call_id = placed_call(client, fake_llm, container)
            clock.advance(seconds=11)
            time.sleep(0.3)
            assert call_row(container, call_id)["status"] == "IN_PROGRESS"
            assert len(lines(container, call_id)) == 1
    finally:
        container.engine.dispose()


def test_default_call_tick_seconds_is_one(monkeypatch):
    # 12장 기본 1 (테스트는 pytest_configure가 0으로 둔다)
    monkeypatch.delenv("CALL_TICK_SECONDS", raising=False)
    assert Settings(_env_file=None).call_tick_seconds == 1


# --- 9c 리뷰 S-1: 승인 요청과 통화의 approval_id 대조 ---------------------------------------


def test_s1_approval_pointing_at_another_call_is_409_and_places_nothing(
    client, fake_llm, container
):
    # 승인 A의 tool_input이 통화 B를 가리키면 A를 허용해도 409 APPROVAL_ALREADY_DECIDED, 걸지 않음,
    # A는 PENDING 그대로, 두 통화 모두 REQUESTED
    _, a_id, a_call = requested_call(client, fake_llm, container)
    _, b_id, b_call = requested_call(client, fake_llm, container, callee_name="세탁소")
    with container.engine.begin() as conn:
        conn.execute(
            text("UPDATE approval_requests SET tool_input = :ti WHERE id = :id"),
            {"ti": json.dumps({"call_id": b_call}), "id": a_id},
        )
    resp = decide(client, a_id, "ONCE")
    assert resp.status_code == 409, resp.text
    assert resp.json()["error"]["code"] == "APPROVAL_ALREADY_DECIDED"
    assert places(container) == []
    assert approval_row(container, a_id)["status"] == "PENDING"
    assert {c["id"]: c["status"] for c in calls(container)} == {
        a_call: "REQUESTED",
        b_call: "REQUESTED",
    }
    assert lines(container, b_call) == []
    # B 자신의 승인으로는 걸린다
    assert decide(client, b_id, "ONCE").status_code == 200
    assert places(container) == [b_call]


def test_s1_approval_pointing_at_another_users_call_places_nothing(client, fake_llm, container):
    _, a_id, _ = requested_call(client, fake_llm, container)
    _, _, bob_call = requested_call(client, fake_llm, container, user="bob")
    with container.engine.begin() as conn:
        conn.execute(
            text("UPDATE approval_requests SET tool_input = :ti WHERE id = :id"),
            {"ti": json.dumps({"call_id": bob_call}), "id": a_id},
        )
    resp = decide(client, a_id, "ONCE")
    assert resp.status_code != 200 or resp.json()["approval"]["result_code"] != "OK", resp.text
    assert places(container) == []
    assert call_row(container, bob_call)["status"] == "REQUESTED"
    assert call_row(container, bob_call)["placed_at"] is None


# --- 10.1 call_lines 테이블 ------------------------------------------------------------------


def test_call_lines_table_matches_spec(db, fake_llm, clock):
    # 10.1: call_id String(36) FK calls.id ON DELETE CASCADE, seq Integer, PK (call_id, seq),
    # speaker String(8), text String(500), at DateTime(tz), needs_user_check String(200) NULL
    st = Settings(_env_file=None, database_url=db, llm_provider="fake", calling_enabled=True)
    app = create_app(settings=st, llm=fake_llm, clock=clock)
    engine = app.state.container.engine
    try:
        insp = sa_inspect(engine)
        cols = {c["name"]: c for c in insp.get_columns("call_lines")}
        assert set(cols) == {"call_id", "seq", "speaker", "text", "at", "needs_user_check"}
        assert cols["call_id"]["type"].length == 36
        assert cols["speaker"]["type"].length == 8
        assert cols["text"]["type"].length == 500
        assert cols["needs_user_check"]["type"].length == 200
        assert cols["needs_user_check"]["nullable"] is True
        for name in ("call_id", "seq", "speaker", "text", "at"):
            assert cols[name]["nullable"] is False, name
        assert "INT" in str(cols["seq"]["type"]).upper()
        assert insp.get_pk_constraint("call_lines")["constrained_columns"] == ["call_id", "seq"]
        (fk,) = insp.get_foreign_keys("call_lines")
        assert fk["referred_table"] == "calls"
        assert fk["constrained_columns"] == ["call_id"] and fk["referred_columns"] == ["id"]
        assert (fk.get("options") or {}).get("ondelete", "").upper() == "CASCADE", fk
        # 녹음 칸 없음 (POL-62)
        assert not [c for c in cols if "record" in c or "audio" in c]
    finally:
        engine.dispose()


def test_approval_list_has_no_pending_after_call_ends(client, fake_llm, container, clock):
    # 통화가 끝나도 승인 목록은 비어 있고(이미 결정), 다른 사용자 대화에는 알림이 없다
    _, _, _ = placed_call(client, fake_llm, container)
    tick(container, clock, 11)
    assert pending(client) == []
    bob_conv = create_conversation(client, user="bob")
    assert notices(client, bob_conv, "bob") == []
    assert all(c["status"] not in ACTIVE for c in calls(container))
