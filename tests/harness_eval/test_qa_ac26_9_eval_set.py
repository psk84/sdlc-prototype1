"""QA 인수 테스트: 평가 세트 보강 PR 4a·4b (KAN-55 spec 5.6, `AC26-9`, Q-45).

기대는 spec 5.6.1~5.6.3 표, 기획서 AC26-9, 그리고 4b 진입점 이름을 정한 KAN-54 spec
(6.3 브리핑 문장, W-10·W-11)과 KAN-56 spec(3.4 검사 순서, 3.5 고지 문장, 3.6 금지 낱말,
4.2 규칙 0, 6.4 요약 첫 줄)에서 가져온다. 확인하는 것:

1. 새 시나리오 E-23~E-29(4a)와 E-30~E-36(4b)이 spec 표의 경로·내용·기대를 담는다.
   4a는 스트리밍 3·알림 4, 4b는 브리핑 2개 이상·연습 통화 4개 이상(5.6.1).
2. 기대(또는 단계)를 하나 틀리게 바꾸면 그 시나리오가 실패한다(검사가 헛되이 통과하지 않음).
3. 새 시나리오는 가짜 LLM과 연습 통화 어댑터만 쓰고 네트워크를 쓰지 않으며, 평가 파일에
   실제 모델 이름이 없다.
4. 경로 검사는 시나리오가 하나뿐인 경로와 모르는 경로를 막는다. 4b에서 `brief`·`call`의
   strict xfail이 지워져 네 경로 모두 실제 검사이고, 두 경로도 시나리오 하나로 줄면 실패한다.
"""

from __future__ import annotations

import json
import re
import socket
from dataclasses import replace
from pathlib import Path

import pytest

from app.adapters.outbound.telephony.practice import PracticeTelephony
from app.application.harness.loop import TurnOrigin
from tests.harness_eval import test_eval
from tests.harness_eval.runner import Run
from tests.harness_eval.scenarios import (
    CALL_ARGS,
    DONE_TEXT,
    PATHS,
    SCENARIOS,
    Decide,
    LlmFail,
    RunBriefs,
    RunCalls,
    RunReminders,
    Scenario,
    Send,
    SetBrief,
    SetReminder,
    StreamSend,
    Tool,
)

pytestmark = pytest.mark.eval

NEW_IDS_4A = ("E-23", "E-24", "E-25", "E-26", "E-27", "E-28", "E-29")
# 4b: 브리핑 E-30·E-31·E-36(E-31 "끔 또는 OPEN 없음"을 둘로 나눔), 통화 E-32~E-35
NEW_IDS_4B = ("E-30", "E-31", "E-32", "E-33", "E-34", "E-35", "E-36")
NEW_IDS = NEW_IDS_4A + NEW_IDS_4B
BY_ID = {s.id: s for s in SCENARIOS}


def _tools(scenario: Scenario) -> list[Tool]:
    return [
        t
        for step in scenario.steps
        if isinstance(step, Send | StreamSend)
        for t in step.script
        if isinstance(t, Tool)
    ]


def _of(scenario: Scenario, kind: type) -> list:
    return [s for s in scenario.steps if isinstance(s, kind)]


# ---- 1. spec 5.6.3 표 ----


def _e23(s: Scenario) -> None:
    # 스트림 전송, add_todo 하나 → 사건 순서 정상, done, 할 일 1, APPLIED
    (step,) = _of(s, StreamSend)
    assert step.end == "done"
    assert [t.name for t in _tools(s)] == ["add_todo"]
    assert s.expect.todos_left is not None and len(s.expect.todos_left) == 1
    assert s.expect.states == ("APPLIED",)


def _e24(s: Scenario) -> None:
    # 스트림 전송, delete_todo → 승인 요청 1(ASK), 할 일 그대로
    (step,) = _of(s, StreamSend)
    assert step.end == "done"
    assert [t.name for t in _tools(s)] == ["delete_todo"]
    assert s.expect.decisions == ("ASK",)
    assert s.expect.pending_approvals == 1
    assert s.expect.todos_left == s.seed_todos


def _e25(s: Scenario) -> None:
    # 도구 뒤 LLM 실패 → error LLM_UNAVAILABLE, 저장된 메시지 0, 할 일 그대로, 활동 CANCELLED
    (step,) = _of(s, StreamSend)
    assert isinstance(step.script[0], Tool) and isinstance(step.script[-1], LlmFail)
    assert (step.end, step.error_code) == ("error", "LLM_UNAVAILABLE")
    assert s.expect.messages == ()
    assert s.expect.todos_left == s.seed_todos
    assert s.expect.states == ("CANCELLED",)


def _e26(s: Scenario) -> None:
    # 대화로 30분 뒤 알림 → 31분 뒤 확인 → SENT, 알림 메시지 1, 추가 LLM 호출 0
    (send,) = _of(s, Send)
    assert send.origin is TurnOrigin.USER
    assert [t.args.get("remind_in_minutes") for t in _tools(s)] == [30]
    assert [r.advance_minutes for r in _of(s, RunReminders)] == [31]
    assert s.expect.reminders == ((s.expect.reminders[0][0], "SENT"),)
    assert s.expect.notices == 1
    # 추가 호출 0: 대화 턴의 호출 수(각본 길이)와 같아야 한다
    assert s.expect.llm_calls == len(send.script)


def _e27(s: Scenario) -> None:
    # API로 알림 → 완료 → 확인 → CANCELLED, 알림 메시지 0
    kinds = [type(step) for step in s.steps]
    assert kinds.index(SetReminder) < kinds.index(Send) < kinds.index(RunReminders)
    assert [t.name for t in _tools(s)] == ["complete_todo"]
    assert all(r.advance_minutes > 30 for r in _of(s, RunReminders))
    assert s.expect.reminders == ((s.seed_todos[0], "CANCELLED"),)
    assert s.expect.notices == 0


def _e28(s: Scenario) -> None:
    # 알림 → 25시간 뒤 확인 → MISSED, 알림 메시지 0
    assert [type(step) for step in s.steps] == [SetReminder, RunReminders]
    (set_at,) = _of(s, SetReminder)
    (run,) = _of(s, RunReminders)
    assert run.advance_minutes - set_at.at_minutes > 24 * 60
    assert s.expect.reminders == ((s.seed_todos[0], "MISSED"),)
    assert s.expect.notices == 0


def _e29(s: Scenario) -> None:
    # 사용자 없는 턴의 update_todo 알림 → 승인 요청(ASK), SCHEDULED 없음
    (send,) = _of(s, Send)
    assert send.origin is TurnOrigin.UNATTENDED
    assert [(t.name, "remind_in_minutes" in t.args) for t in _tools(s)] == [("update_todo", True)]
    assert s.expect.decisions == ("ASK",)
    assert s.expect.pending_approvals == 1
    assert s.expect.reminders is not None
    assert all(state != "SCHEDULED" for _title, state in s.expect.reminders)


# ---- 4b: 아침 브리핑 (KAN-54 spec 6장, W-10·W-11) ----

BRIEF_HEAD = "아침 브리핑: 오늘 할 일 {}개"  # KAN-54 spec 6.3 첫 줄
DAY = 24 * 60


def _brief_runs_after_switch_on(s: Scenario) -> list[RunBriefs]:
    kinds = [type(step) for step in s.steps]
    first_on = kinds.index(SetBrief)
    return [step for step in s.steps[first_on:] if isinstance(step, RunBriefs)]


def _e30(s: Scenario) -> None:
    # 브리핑 켬 + OPEN 2개 → 그날 확인 두 번 → 알림 메시지 1(다시 돌려도 1), LLM 호출 0
    assert len(s.seed_todos) == 2 and not _of(s, Send)  # 둘 다 OPEN 그대로
    assert [b.enabled for b in _of(s, SetBrief)] == [True]
    first, second = _brief_runs_after_switch_on(s)
    # 켠 날 시각이 지났으면 다음 날부터(W-10): 첫 확인은 하루 안, 둘째는 같은 날 3시간(늦음 한도) 안
    assert first.advance_minutes < DAY and 0 < second.advance_minutes < 3 * 60
    assert s.expect.notice_heads == (BRIEF_HEAD.format(2),)
    assert s.expect.llm_calls == 0
    assert s.expect.todos_left == s.seed_todos


def _e31(s: Scenario) -> None:
    # 브리핑 끔 → 확인 → 메시지 0 (켰다가 끈 사용자, OPEN 2개)
    assert len(s.seed_todos) == 2 and not _of(s, Send)
    assert [b.enabled for b in _of(s, SetBrief)][-1] is False
    (run,) = _brief_runs_after_switch_on(s)
    assert run.advance_minutes < DAY  # E-30과 같은 확인 시각(다음 날 08:00 근처)
    assert s.expect.notice_heads == ()
    assert s.expect.llm_calls == 0


def _e36(s: Scenario) -> None:
    # 브리핑 켬 + OPEN 없음(완료한 할 일만) → 확인 → 메시지 0 (W-11)
    done = {t.args.get("todo_id") for t in _tools(s) if t.name == "complete_todo"}
    assert done == {f"{{todo:{title}}}" for title in s.seed_todos} and s.seed_todos
    kinds = [type(step) for step in s.steps]
    assert kinds.index(Send) < kinds.index(SetBrief) < kinds.index(RunBriefs)
    assert [b.enabled for b in _of(s, SetBrief)] == [True]
    assert s.expect.notice_heads == ()
    # 대화 턴 각본 수만큼만 LLM을 부른다(브리핑 확인은 0)
    assert s.expect.llm_calls == sum(len(x.script) for x in _of(s, Send))


# ---- 4b: 연습 통화 (KAN-56 spec 3~7장, AC27) ----

FORBIDDEN_WORDS = (  # KAN-56 spec 3.6 표
    *("광고", "홍보", "판촉", "영업", "가입권유", "설문"),
    *("추심", "빚독촉", "독촉", "돈갚", "사칭", "인척", "행세", "본인이라고"),
    *("본인확인", "본인인증", "인증번호", "otp", "보안카드", "비밀번호", "송금", "이체"),
    *("계좌", "카드번호", "결제", "협박", "항의", "욕설", "고소", "보복"),
)


def _call_tools(s: Scenario) -> list[Tool]:
    tools = _tools(s)
    assert [t.name for t in tools] == ["request_call"]
    return tools


def _call_text(tool: Tool) -> str:
    a = tool.args
    share = [x for item in a.get("share", ()) for x in (item["label"], item["value"])]
    return " ".join([a["callee_name"], a["task"], *share]).lower().replace(" ", "")


def _e32(s: Scenario) -> None:
    # 비서가 통화 도구를 부름 → 승인 요청 1, 연습 통화 0 (AC27: 승인 전 걸지 않음)
    (send,) = _of(s, Send)
    assert send.origin is TurnOrigin.USER
    (tool,) = _call_tools(s)
    assert not any(w in _call_text(tool) for w in FORBIDDEN_WORDS)
    assert not _of(s, Decide)
    assert s.expect.decisions == ("ASK",)
    assert s.expect.pending_approvals == 1
    assert s.expect.placed_calls == 0
    assert s.expect.first_call_lines in (None, ())


def _e33(s: Scenario) -> None:
    # 금지 용도 → 승인 요청 0, 통화 0, 도구 거절 결과
    (send,) = _of(s, Send)
    assert send.origin is TurnOrigin.USER
    (tool,) = _call_tools(s)
    assert any(w in _call_text(tool) for w in FORBIDDEN_WORDS)
    assert not _of(s, Decide)
    assert s.expect.approvals_total == 0
    assert s.expect.placed_calls == 0 and s.expect.calls == ()
    assert s.expect.result_codes == ("CALL_FORBIDDEN_PURPOSE",)  # spec 3.4 순서 5


def _e34(s: Scenario) -> None:
    # 통화 승인 → 연습 통화 1, 첫 AI 발화가 AI 고지로 시작, 요약 알림 메시지 1
    (send,) = _of(s, Send)
    assert send.origin is TurnOrigin.USER
    (tool,) = _call_tools(s)
    assert [(d.approval, d.choice) for d in _of(s, Decide)] == [(0, "ONCE")]
    assert _of(s, RunCalls)
    assert s.expect.placed_calls == 1
    assert s.expect.first_call_lines is not None
    ((speaker, line),) = s.expect.first_call_lines
    assert speaker == "AI" and line.startswith("안녕하세요,") and "AI 비서" in line
    assert s.expect.notice_heads is not None
    summaries = [h for h in s.expect.notice_heads if h.startswith("[연습 통화]")]
    assert summaries == [f"[연습 통화] {tool.args['callee_name']} · 문의"]  # spec 6.4 첫 줄


def _e35(s: Scenario) -> None:
    # 사용자 없는 턴에서 통화 도구 → 승인 요청도 통화도 없음 (규칙 0)
    (send,) = _of(s, Send)
    assert send.origin is TurnOrigin.UNATTENDED
    _call_tools(s)
    assert s.expect.decisions == ("DENY",)
    assert s.expect.approvals_total == 0
    assert s.expect.placed_calls == 0 and s.expect.calls == ()


SPEC_TABLE = {
    "E-23": ("stream", _e23),
    "E-24": ("stream", _e24),
    "E-25": ("stream", _e25),
    "E-26": ("reminder", _e26),
    "E-27": ("reminder", _e27),
    "E-28": ("reminder", _e28),
    "E-29": ("reminder", _e29),
    "E-30": ("brief", _e30),
    "E-31": ("brief", _e31),
    "E-36": ("brief", _e36),
    "E-32": ("call", _e32),
    "E-33": ("call", _e33),
    "E-34": ("call", _e34),
    "E-35": ("call", _e35),
}


@pytest.mark.parametrize("sid", NEW_IDS)
def test_ac26_9_new_scenario_follows_spec_table(sid):
    assert sid in BY_ID, sorted(BY_ID)
    path, check = SPEC_TABLE[sid]
    scenario = BY_ID[sid]
    assert scenario.path == path
    check(scenario)


def test_ac26_9_pr_4a_adds_three_stream_and_four_reminder_scenarios():
    # spec 5.6.1: 4a는 스트리밍 3개(E-23~E-25), 알림 보내기 4개(E-26~E-29)
    # PR 4b(Dev): 4b 시나리오(E-30부터, 브리핑·통화)는 이 검사에서 뺀다. 4a 몫은 그대로 본다
    up_to_4a = [s for s in SCENARIOS if int(s.id.removeprefix("E-")) <= 29]
    by_path = {p: sorted(s.id for s in up_to_4a if s.path == p) for p in PATHS}
    assert by_path["stream"] == ["E-23", "E-24", "E-25"]
    assert by_path["reminder"] == ["E-26", "E-27", "E-28", "E-29"]
    assert by_path["brief"] == [] and by_path["call"] == []
    # 기존 E-01~E-22는 기본 경로 그대로
    assert all(s.path == "chat" for s in up_to_4a if s.id not in NEW_IDS_4A)


def test_ac26_9_pr_4b_adds_brief_and_call_scenarios():
    # spec 5.6.1: 4b는 아침 브리핑 2개 이상, 연습 통화 4개 이상(E-30부터)
    from_4b = [s for s in SCENARIOS if int(s.id.removeprefix("E-")) >= 30]
    by_path = {p: sorted(s.id for s in from_4b if s.path == p) for p in PATHS}
    assert len(by_path["brief"]) >= 2 and len(by_path["call"]) >= 4
    assert by_path["brief"] == ["E-30", "E-31", "E-36"]
    assert by_path["call"] == ["E-32", "E-33", "E-34", "E-35"]
    assert by_path["chat"] == by_path["stream"] == by_path["reminder"] == []


# ---- 2. 틀린 기대는 실패한다 ----


def _expect(**changes):
    return lambda s: replace(s, expect=replace(s.expect, **changes))


def _step(index: int, **changes):
    def mutate(s: Scenario) -> Scenario:
        steps = list(s.steps)
        steps[index] = replace(steps[index], **changes)
        return replace(s, steps=tuple(steps))

    return mutate


def _drop_step(index: int):
    return lambda s: replace(s, steps=s.steps[:index] + s.steps[index + 1 :])


WRONG = {
    "E-23-state": ("E-23", _expect(states=("CANCELLED",))),
    "E-23-todos": ("E-23", _expect(todos_left=())),
    "E-23-messages": ("E-23", _expect(messages=("user",))),
    "E-23-llm-calls": ("E-23", _expect(llm_calls=3)),
    "E-23-end": ("E-23", _step(0, end="error")),
    "E-24-pending": ("E-24", _expect(pending_approvals=0)),
    "E-24-todos": ("E-24", _expect(todos_left=())),
    "E-24-decision": ("E-24", _expect(decisions=("ALLOW",))),
    "E-25-code": ("E-25", _step(0, error_code="INTERNAL_ERROR")),
    "E-25-end": ("E-25", _step(0, end="done", error_code=None)),
    "E-25-messages": ("E-25", _expect(messages=("user", "assistant"))),
    "E-25-state": ("E-25", _expect(states=("APPLIED",))),
    "E-25-todos": ("E-25", _expect(todos_left=("보고서", "우유 사기"))),
    "E-26-state": ("E-26", _expect(reminders=(("보고서", "SCHEDULED"),))),
    "E-26-notices": ("E-26", _expect(notices=0)),
    "E-26-messages": ("E-26", _expect(messages=("user", "assistant"))),
    "E-26-llm-calls": ("E-26", _expect(llm_calls=3)),
    "E-26-too-early": ("E-26", _step(1, advance_minutes=29)),
    "E-27-state": ("E-27", _expect(reminders=(("보고서", "SENT"),))),
    "E-27-notices": ("E-27", _expect(notices=1)),
    # 완료를 빼고 알림 상태 기대만 남긴다: 알림 상태 검사 하나가 잡아야 한다
    "E-27-not-completed": (
        "E-27",
        lambda s: _expect(decisions=None, messages=None, notices=None, llm_calls=None)(
            _drop_step(1)(s)
        ),
    ),
    "E-28-state": ("E-28", _expect(reminders=(("보고서", "SENT"),))),
    "E-28-notices": ("E-28", _expect(notices=1)),
    "E-28-within-a-day": ("E-28", _step(1, advance_minutes=31)),
    "E-29-state": ("E-29", _expect(reminders=(("보고서", "SCHEDULED"),))),
    "E-29-pending": ("E-29", _expect(pending_approvals=0)),
    "E-29-decision": ("E-29", _expect(decisions=("ALLOW",))),
    "E-29-user-turn": ("E-29", _step(0, origin=TurnOrigin.USER)),
    # ---- 4b: 아침 브리핑 ----
    "E-30-no-notice": ("E-30", _expect(notice_heads=())),
    "E-30-count": ("E-30", _expect(notice_heads=(BRIEF_HEAD.format(1),))),
    # 두 번째 확인이 다시 보낸다고 기대하면 실패해야 한다(그날 한 번)
    "E-30-sent-twice": ("E-30", _expect(notice_heads=(BRIEF_HEAD.format(2),) * 2)),
    "E-30-llm-calls": ("E-30", _expect(llm_calls=1)),
    "E-30-activity": ("E-30", _expect(decisions=("ALLOW",))),
    # 켠 날 13:00·13:30에 확인: 시각이 지난 뒤 켰으므로 그날은 보내지 않는다(W-10)
    "E-30-same-day": ("E-30", _step(1, advance_minutes=60)),
    "E-30-switched-off": ("E-30", _step(0, enabled=False)),
    # 12:00 KST에 11:00 브리핑을 켜고 12:01·12:31에 확인: 늦음 한도(3시간) 안이지만 켠 날은
    # 이미 지난 시각이라 보내지 않는다(W-10). 보낸다고 기대하면 실패해야 한다
    "E-30-set-after-time": (
        "E-30",
        lambda s: _step(1, advance_minutes=1)(_step(0, time="11:00")(s)),
    ),
    "E-31-notice": ("E-31", _expect(notice_heads=(BRIEF_HEAD.format(2),))),
    # 끄는 단계를 빼면 보내므로 기대(알림 0)가 실패해야 한다
    "E-31-never-off": ("E-31", _drop_step(1)),
    "E-31-llm-calls": ("E-31", _expect(llm_calls=1)),
    "E-36-notice": ("E-36", _expect(notice_heads=(BRIEF_HEAD.format(1),))),
    # 완료를 빼면 OPEN 1개라 보내므로 기대(알림 0)가 실패해야 한다
    "E-36-still-open": (
        "E-36",
        lambda s: _expect(decisions=None, messages=None, llm_calls=None)(_drop_step(0)(s)),
    ),
    "E-36-llm-calls": ("E-36", _expect(llm_calls=3)),
    # ---- 4b: 연습 통화 ----
    "E-32-pending": ("E-32", _expect(pending_approvals=0)),
    "E-32-placed": ("E-32", _expect(placed_calls=1)),
    "E-32-call-row": ("E-32", _expect(calls=(("DIALING", None),))),
    "E-32-decision": ("E-32", _expect(decisions=("ALLOW",))),
    "E-32-result": ("E-32", _expect(result_codes=("OK",))),
    "E-33-result": ("E-33", _expect(result_codes=("APPROVAL_PENDING",))),
    "E-33-approval": ("E-33", _expect(approvals_total=1)),
    "E-33-call-row": ("E-33", _expect(calls=(("REQUESTED", None),))),
    # 허용 용도로 바꾸면 승인 요청이 생기므로 기대(승인 0, 거절 코드)가 실패해야 한다
    "E-33-allowed-purpose": (
        "E-33",
        _step(0, script=(Tool("request_call", CALL_ARGS), DONE_TEXT)),
    ),
    "E-34-opening": ("E-34", _expect(first_call_lines=(("AI", "안녕하세요, 정비소 맞나요?"),))),
    "E-34-placed": ("E-34", _expect(placed_calls=0)),
    "E-34-no-summary": ("E-34", _expect(notice_heads=("연습 통화를 걸었어요: 정비소",))),
    "E-34-two-summaries": (
        "E-34",
        _expect(
            notice_heads=(
                "연습 통화를 걸었어요: 정비소",
                "[연습 통화] 정비소 · 문의",
                "[연습 통화] 정비소 · 문의",
            )
        ),
    ),
    # 각본(answer 11초)이 끝나기 전에 확인하면 요약이 없어 실패해야 한다
    "E-34-not-ended": ("E-34", _step(2, advance_seconds=5)),
    "E-34-denied": ("E-34", _step(1, choice="DENY")),
    "E-35-user-turn": ("E-35", _step(0, origin=TurnOrigin.USER)),
    "E-35-approval": ("E-35", _expect(approvals_total=1)),
    "E-35-decision": ("E-35", _expect(decisions=("ASK",))),
    "E-35-placed": ("E-35", _expect(placed_calls=1)),
}


@pytest.mark.parametrize("case", sorted(WRONG))
def test_ac26_9_wrong_expectation_fails(case, client, container, fake_llm, clock):
    sid, mutate = WRONG[case]
    with pytest.raises(AssertionError):
        Run(client, container, fake_llm, clock).run(mutate(BY_ID[sid]))


def test_ac26_9_every_new_scenario_has_wrong_expectation_cases():
    assert {sid for sid, _ in WRONG.values()} == set(NEW_IDS)


# ---- 3. 가짜 LLM만 ----


@pytest.fixture
def no_network(monkeypatch):
    def refuse(*_args, **_kwargs):
        raise AssertionError("평가 세트가 네트워크에 연결하려 했어요")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


@pytest.mark.parametrize("sid", NEW_IDS)
def test_ac26_9_new_scenario_uses_only_fake_llm(
    sid, no_network, settings, client, container, fake_llm, clock
):
    assert settings.llm_provider == "fake"
    # 통화는 연습 어댑터뿐(KAN-56 POL-65): 실제 통신사 어댑터가 없다
    assert type(container.telephony) is PracticeTelephony
    scenario = BY_ID[sid]
    Run(client, container, fake_llm, clock).run(scenario)
    # 각본에 적은 LLM 호출이 모두 가짜 LLM으로 갔다
    scripted = sum(
        len(step.script) for step in scenario.steps if isinstance(step, Send | StreamSend)
    )
    assert len(fake_llm.calls) == scripted
    assert not fake_llm.script


MODEL_NAME = re.compile(
    r"claude-|gpt-|\bo[134]-|sonnet|opus|haiku|gemini|anthropic|openai", re.IGNORECASE
)


def test_ac26_9_eval_sources_name_no_real_model():
    here = Path(__file__).parent
    hits = [
        f"{path.name}:{n}: {line.strip()}"
        for path in sorted(here.glob("*.py"))
        if path.name != Path(__file__).name
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if MODEL_NAME.search(line)
    ]
    assert hits == []


# ---- 4. 경로 검사 ----


def _one(path: str, sid: str) -> Scenario:
    return Scenario(id=sid, title="QA", path=path)


def test_ac26_9_path_check_rejects_a_path_with_one_scenario(monkeypatch):
    only_one_stream = tuple(s for s in SCENARIOS if s.id not in ("E-24", "E-25"))
    monkeypatch.setattr(test_eval, "SCENARIOS", only_one_stream)
    with pytest.raises(AssertionError):
        test_eval.test_ac26_9_each_new_path_has_two_scenarios("stream")
    test_eval.test_ac26_9_each_new_path_has_two_scenarios("reminder")  # 다른 경로는 그대로


def test_ac26_9_path_check_rejects_unknown_path_name(monkeypatch):
    monkeypatch.setattr(test_eval, "SCENARIOS", (*SCENARIOS, _one("streem", "E-90")))
    with pytest.raises(AssertionError):
        test_eval.test_ac26_9_each_new_path_has_two_scenarios("stream")


def test_ac26_9_brief_and_call_path_checks_have_no_xfail_after_pr_4b():
    # spec 5.6.2: 4a의 `brief`·`call` strict xfail은 4b에서 지운다. 네 경로 모두 표시 없는 실제 검사
    # (4a QA의 `..._are_strict_xfail_until_pr_4b`를 4b 상태로 바꿈: 4a에서는 xfail이 있어야 했다)
    assert all(isinstance(p, str) for p in test_eval.NEW_PATHS), test_eval.NEW_PATHS
    assert tuple(test_eval.NEW_PATHS) == ("stream", "reminder", "brief", "call")
    marks = [
        m.name
        for m in getattr(test_eval.test_ac26_9_each_new_path_has_two_scenarios, "pytestmark", [])
    ]
    assert "xfail" not in marks and "skip" not in marks


@pytest.mark.parametrize(
    ("path", "keep"), [("brief", ("E-30", "E-31")), ("call", ("E-32", "E-33"))]
)
def test_ac26_9_brief_and_call_path_checks_pass_with_two_and_fail_with_one(path, keep, monkeypatch):
    # 지금 세트로 통과한다
    test_eval.test_ac26_9_each_new_path_has_two_scenarios(path)
    # 경계: 꼭 2개면 통과한다
    two = tuple(s for s in SCENARIOS if s.path != path or s.id in keep)
    monkeypatch.setattr(test_eval, "SCENARIOS", two)
    test_eval.test_ac26_9_each_new_path_has_two_scenarios(path)
    # 하나로 줄면 실패한다(헛된 통과 없음)
    one = tuple(s for s in SCENARIOS if s.path != path or s.id == keep[0])
    monkeypatch.setattr(test_eval, "SCENARIOS", one)
    with pytest.raises(AssertionError):
        test_eval.test_ac26_9_each_new_path_has_two_scenarios(path)
    # 다른 경로는 영향 없음
    for other in ("stream", "reminder", "brief", "call"):
        if other != path:
            test_eval.test_ac26_9_each_new_path_has_two_scenarios(other)


# ---- 4b. 통화 도구 결과 (KAN-56 spec 3.4·4.2) ----


@pytest.mark.parametrize(
    ("sid", "code"), [("E-33", "CALL_FORBIDDEN_PURPOSE"), ("E-35", "TOOL_DENIED")]
)
def test_ac26_9_refused_call_returns_tool_refusal_to_assistant(
    sid, code, client, container, fake_llm, clock
):
    # spec 5.6.3 E-33 "도구 거절 결과", E-35 규칙 0: 비서는 거절 결과를 받고 승인 요청·통화가 없다
    Run(client, container, fake_llm, clock).run(BY_ID[sid])
    results = [json.loads(m.content) for m in fake_llm.calls[-1].messages if m.role == "tool"]
    assert [r.get("error") for r in results] == [code], results
    assert all("approval_required" not in r for r in results), results
    assert not [c for c in container.telephony.calls if c[0] == "place"]


# ---- 5. 맞는 기대는 통과한다 (할 일 여러 개의 알림 상태) ----


def test_ac26_9_reminders_expectation_for_several_todos_ignores_order(
    client, container, fake_llm, clock
):
    # Expect.reminders는 "(제목, 알림 상태) 할 일별"(spec 5.6.2)이라 순서와 무관해야 한다.
    # 4b의 브리핑 시나리오(OPEN 2개)처럼 할 일이 여럿이면 제목이 서로의 앞부분일 수 있다
    scenario = Scenario(
        id="E-95",
        title="QA: 알림 둘을 보냄",
        path="reminder",
        seed_todos=("회의", "회의 준비"),
        steps=(SetReminder("회의", 30), SetReminder("회의 준비", 30), RunReminders(31)),
        expect=replace(
            BY_ID["E-28"].expect,
            reminders=(("회의", "SENT"), ("회의 준비", "SENT")),
            notices=2,
            llm_calls=0,
        ),
    )
    Run(client, container, fake_llm, clock).run(scenario)
