"""QA 인수 테스트: 평가 세트 보강 PR 4a (KAN-55 spec 5.6, `AC26-9`, Q-45).

기대는 spec 5.6.2·5.6.3 표와 기획서 AC26-9에서 가져온다. 확인하는 것:

1. 새 시나리오 E-23~E-29가 spec 표의 경로·내용·기대를 담는다.
2. 기대(또는 단계)를 하나 틀리게 바꾸면 그 시나리오가 실패한다(검사가 헛되이 통과하지 않음).
3. 새 시나리오는 가짜 LLM만 쓰고 네트워크를 쓰지 않으며, 평가 파일에 실제 모델 이름이 없다.
4. 경로 검사는 시나리오가 하나뿐인 경로와 모르는 경로를 막고, `brief`·`call`은 PR 4b까지
   strict xfail이라 4b에서 시나리오가 생기면 xfail을 지워야 한다.
"""

from __future__ import annotations

import re
import socket
from dataclasses import replace
from pathlib import Path

import pytest

from app.application.harness.loop import TurnOrigin
from tests.harness_eval import test_eval
from tests.harness_eval.runner import Run
from tests.harness_eval.scenarios import (
    PATHS,
    SCENARIOS,
    LlmFail,
    RunReminders,
    Scenario,
    Send,
    SetReminder,
    StreamSend,
    Tool,
)

pytestmark = pytest.mark.eval

NEW_IDS = ("E-23", "E-24", "E-25", "E-26", "E-27", "E-28", "E-29")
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


SPEC_TABLE = {
    "E-23": ("stream", _e23),
    "E-24": ("stream", _e24),
    "E-25": ("stream", _e25),
    "E-26": ("reminder", _e26),
    "E-27": ("reminder", _e27),
    "E-28": ("reminder", _e28),
    "E-29": ("reminder", _e29),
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
    assert all(s.path == "chat" for s in up_to_4a if s.id not in NEW_IDS)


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


def test_ac26_9_brief_and_call_are_strict_xfail_until_pr_4b(monkeypatch):
    params = {
        p.values[0]: p.marks for p in test_eval.NEW_PATHS if isinstance(p, type(pytest.param(0)))
    }
    # PR 4b(Dev): 브리핑 시나리오가 생겨 `brief`의 xfail을 지웠다. `call`은 아직 strict xfail
    assert set(params) == {"call"}
    for marks in params.values():
        (mark,) = marks
        assert mark.name == "xfail" and mark.kwargs.get("strict") is True
    plain = {p for p in test_eval.NEW_PATHS if isinstance(p, str)}
    assert plain == {"stream", "reminder", "brief"}
    # 4b에서 시나리오 2개씩이 생기면 검사가 통과해 strict xfail이 XPASS(실패)가 된다
    extra = (_one("brief", "E-91"), _one("brief", "E-92"), _one("call", "E-93"))
    monkeypatch.setattr(test_eval, "SCENARIOS", (*SCENARIOS, *extra, _one("call", "E-94")))
    test_eval.test_ac26_9_each_new_path_has_two_scenarios("brief")
    test_eval.test_ac26_9_each_new_path_has_two_scenarios("call")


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
