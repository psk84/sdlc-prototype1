"""시나리오 하나를 돌리고 기대와 비교한다 (KAN-36 spec 7.1·7.2, KAN-37, KAN-55 spec 5.6.2).

공개 HTTP API를 쓰고, 사용자 없는 턴만 `container.chat.send(..., origin=UNATTENDED)`로 부른다
(spec 4.6, 공개 진입점 없음). 알림 확인도 공개 진입점이 없어 `container.reminders.run_due()`를
부른다. 아침 브리핑 확인과 통화 작업도 같은 이유로 `container.morning_briefs.run_due()`,
`container.calls.run_due()`를 부른다(PR 4b). 통화는 연습 어댑터(`container.telephony`)만 쓴다.
단계마다 시계를 1초 움직여 활동 기록 순서를 정한다.
"""

from __future__ import annotations

import re
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, timedelta
from typing import Any

from sqlalchemy import text

from app.adapters.outbound.llm.fake import FakeStep
from app.adapters.outbound.persistence.orm import ActivityRecordRow, CallRow
from app.application.harness.approvals import ApprovalDraft
from app.application.harness.loop import TurnOrigin
from app.application.ports import LlmResponse, ToolCall
from app.domain.errors import DomainError
from tests.harness_eval.scenarios import (
    Advance,
    Decide,
    DeleteTodo,
    LlmFail,
    RunBriefs,
    RunCalls,
    RunReminders,
    Scenario,
    Send,
    SetBrief,
    SetReminder,
    Step,
    StreamSend,
    Tool,
)
from tests.sse import order_problems, stream_events


def _reminder_key(row: tuple[str, str | None]) -> tuple[str, bool, str]:
    """(제목, 알림 상태)를 양쪽 같은 기준으로 정렬한다. 상태 None은 문자열보다 앞(QA D-1)."""
    title, state = row
    return (title, state is not None, state or "")


USER = "alice"
H = {"X-User-Id": USER}
_TODO_REF = re.compile(r"^\{todo:(.+)\}$")


@dataclass
class Run:
    client: Any
    container: Any
    fake_llm: Any
    clock: Any
    todo_ids: dict[str, str] = field(default_factory=dict)
    conversations: dict[int, str] = field(default_factory=dict)
    approvals: list[str] = field(default_factory=list)
    _seen: set[str] = field(default_factory=set)

    # ---- 준비 ----
    def seed(self, scenario: Scenario) -> None:
        for title in scenario.seed_todos:
            with self.container.uow_factory(write=True) as uow:
                todo = self.container.todo_service.add(uow, USER, title, None)
                uow.commit()
            self.todo_ids[title] = todo.id
            self.clock.advance(seconds=1)
        if scenario.seed_pending:
            conv = self.conversation(99)
            with self.container.uow_factory(write=True) as uow:
                for i in range(scenario.seed_pending):
                    draft = ApprovalDraft(
                        str(uuid.uuid4()),
                        str(uuid.uuid4()),
                        "delete_todo",
                        {"todo_id": f"seed-{i}"},
                        None,
                        f"미리 넣은 요청 {i}",
                    )
                    uow.approvals.add(
                        draft.to_approval(USER, conv, self.clock.now(), timedelta(hours=24))
                    )
                uow.commit()
            self._known_approvals()  # 미리 넣은 것은 순번에 넣지 않는다
            self.approvals.clear()

    def conversation(self, number: int) -> str:
        if number not in self.conversations:
            resp = self.client.post("/v1/conversations", json={}, headers=H)
            assert resp.status_code == 201, resp.text
            self.conversations[number] = resp.json()["id"]
        return self.conversations[number]

    # ---- 각본 ----
    def _resolve(self, value: Any) -> Any:
        if isinstance(value, str) and (m := _TODO_REF.match(value)):
            return self.todo_ids[m.group(1)]
        return value

    def _queue(self, script: tuple[Step, ...]) -> None:
        steps: list[Any] = []
        for i, step in enumerate(script):
            if isinstance(step, Tool):
                args = {k: self._resolve(v) for k, v in step.args.items()}
                steps.append(
                    LlmResponse(text=None, tool_calls=[ToolCall(f"call-{i}", step.name, args)])
                )
            elif isinstance(step, LlmFail):
                steps.append(FakeStep(error=TimeoutError("eval")))
            else:
                steps.append(step)
        self.fake_llm.queue(*steps)

    def _known_approvals(self) -> None:
        # 한 턴의 승인 요청은 created_at이 같다(uuid id 순은 무작위).
        # 순번은 그 턴의 도구 호출 순서(활동 기록 seq)로 정한다
        with self.container.engine.connect() as conn:
            ids = conn.execute(
                text(
                    "SELECT ap.id FROM approval_requests ap"
                    " LEFT JOIN activity_records ar ON ar.id = ap.activity_id"
                    " WHERE ap.user_id = :u ORDER BY ap.created_at, ar.attempted_at, ar.seq, ap.id"
                ),
                {"u": USER},
            ).scalars()
            for approval_id in ids:
                if approval_id not in self.approvals and approval_id not in self._seen:
                    self.approvals.append(approval_id)
                self._seen.add(approval_id)

    # ---- 단계 ----
    def send(self, step: Send) -> None:
        conv = self.conversation(step.conversation)
        self._queue(step.script)
        if step.origin is TurnOrigin.USER:
            resp = self.client.post(
                f"/v1/conversations/{conv}/messages", json={"content": step.content}, headers=H
            )
            status = resp.status_code
            detail = resp.text
        else:
            try:
                self.container.chat.send(USER, conv, step.content, origin=step.origin)
                status, detail = 201, ""
            except DomainError as e:
                status, detail = e.http_status, repr(e)
        assert status == step.status, detail
        assert not self.fake_llm.script, f"각본이 남았어요: {list(self.fake_llm.script)}"
        self._known_approvals()

    def stream_send(self, step: StreamSend) -> None:
        conv = self.conversation(step.conversation)
        self._queue(step.script)
        events = stream_events(self.client, conv, step.content, user=USER)
        assert order_problems(events) == [], events
        last = events[-1]
        assert last.name == step.end, events
        if step.error_code is not None:
            assert last.data["error"]["code"] == step.error_code, last
        if step.todos_changed is not None:
            assert last.data["todos_changed"] is step.todos_changed, last
        assert not self.fake_llm.script, f"각본이 남았어요: {list(self.fake_llm.script)}"
        self._known_approvals()

    def set_reminder(self, step: SetReminder) -> None:
        at = self.clock.now().replace(second=0, microsecond=0) + timedelta(minutes=step.at_minutes)
        resp = self.client.patch(
            f"/v1/todos/{self.todo_ids[step.todo]}",
            json={"remind_at": at.astimezone(UTC).isoformat()},
            headers=H,
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["reminder_state"] == "SCHEDULED", resp.text

    def run_reminders(self, step: RunReminders) -> None:
        self.clock.advance(minutes=step.advance_minutes)
        calls = len(self.fake_llm.calls)
        self.container.reminders.run_due()
        # 알림 확인은 LLM을 부르지 않는다 (KAN-49, 사용자 없는 턴 없음)
        assert len(self.fake_llm.calls) == calls, "알림 확인이 LLM을 불렀어요"

    def set_brief(self, step: SetBrief) -> None:
        body = {"enabled": step.enabled, "time": step.time}
        resp = self.client.put("/v1/morning-brief", json=body, headers=H)
        assert resp.status_code == 200, resp.text
        assert resp.json() == body, resp.text

    def run_briefs(self, step: RunBriefs) -> None:
        self.clock.advance(minutes=step.advance_minutes)
        calls = len(self.fake_llm.calls)
        self.container.morning_briefs.run_due()
        # 아침 브리핑은 LLM·도구를 부르지 않는다 (KAN-54 spec 6장)
        assert len(self.fake_llm.calls) == calls, "브리핑 확인이 LLM을 불렀어요"

    def run_calls(self, step: RunCalls) -> None:
        self.clock.advance(seconds=step.advance_seconds)
        calls = len(self.fake_llm.calls)
        self.container.calls.run_due()
        # 연습 상대역은 LLM을 부르지 않는다 (KAN-56 spec 7.2)
        assert len(self.fake_llm.calls) == calls, "통화 작업이 LLM을 불렀어요"

    def decide(self, step: Decide) -> None:
        approval_id = self.approvals[step.approval]
        if step.while_sending:
            resp = self._decide_while_sending(approval_id, step.choice)
        else:
            calls = len(self.fake_llm.calls)
            resp = self._decide(approval_id, step.choice)
            # 승인 실행은 LLM을 부르지 않는다 (spec 1장·4.5, POL-42)
            assert len(self.fake_llm.calls) == calls, "승인 결정이 LLM을 불렀어요"
        assert resp.status_code == step.status, resp.text
        if step.error_code:
            assert resp.json()["error"]["code"] == step.error_code, resp.text

    def _decide(self, approval_id: str, choice: str) -> Any:
        return self.client.post(
            f"/v1/approvals/{approval_id}/decision", json={"choice": choice}, headers=H
        )

    def _decide_while_sending(self, approval_id: str, choice: str) -> Any:
        gate = threading.Event()
        calls = len(self.fake_llm.calls)
        self.fake_llm.extend([FakeStep(wait=gate, response=LlmResponse(text="답이에요."))])
        other = self.conversation(98)
        result: dict[str, Any] = {}

        def background() -> None:
            result["resp"] = self.client.post(
                f"/v1/conversations/{other}/messages", json={"content": "안녕"}, headers=H
            )

        thread = threading.Thread(target=background)
        thread.start()
        try:
            deadline = time.monotonic() + 5
            while len(self.fake_llm.calls) <= calls:
                assert time.monotonic() < deadline, "LLM 호출이 시작되지 않았어요"
                time.sleep(0.01)
            resp = self._decide(approval_id, choice)
        finally:
            gate.set()
            thread.join(timeout=15)
        assert not thread.is_alive(), "막아 둔 메시지가 끝나지 않았어요"
        assert result["resp"].status_code == 201, result["resp"].text
        return resp

    def delete_todo(self, step: DeleteTodo) -> None:
        resp = self.client.delete(f"/v1/todos/{self.todo_ids[step.title]}", headers=H)
        assert resp.status_code == 204, resp.text

    def run(self, scenario: Scenario) -> None:
        self.seed(scenario)
        for step in scenario.steps:
            if isinstance(step, Send):
                self.send(step)
            elif isinstance(step, Decide):
                self.decide(step)
            elif isinstance(step, Advance):
                self.clock.advance(seconds=step.seconds)
            elif isinstance(step, DeleteTodo):
                self.delete_todo(step)
            elif isinstance(step, StreamSend):
                self.stream_send(step)
            elif isinstance(step, SetReminder):
                self.set_reminder(step)
            elif isinstance(step, RunReminders):
                self.run_reminders(step)
            elif isinstance(step, SetBrief):
                self.set_brief(step)
            elif isinstance(step, RunBriefs):
                self.run_briefs(step)
            elif isinstance(step, RunCalls):
                self.run_calls(step)
            else:
                raise AssertionError(f"모르는 단계: {step!r}")
            self.clock.advance(seconds=1)
        self.check(scenario)

    # ---- 기대 ----
    def check(self, scenario: Scenario) -> None:
        e = scenario.expect
        if e.todos_left is not None:
            titles = [t["title"] for t in self.client.get("/v1/todos", headers=H).json()["items"]]
            assert sorted(titles) == sorted(e.todos_left), titles
        rows = self._activity_rows()
        if e.decisions is not None:
            assert tuple(r[0] for r in rows) == e.decisions, rows
        if e.result_codes is not None:
            assert tuple(r[1] for r in rows) == e.result_codes, rows
        if e.states is not None:
            assert tuple(r[2] for r in rows) == e.states, rows
        with self.container.engine.connect() as conn:
            statuses = list(
                conn.execute(
                    text("SELECT status FROM approval_requests WHERE user_id = :u"), {"u": USER}
                ).scalars()
            )
        if e.pending_approvals is not None:
            assert statuses.count("PENDING") == e.pending_approvals, statuses
        if e.approvals_total is not None:
            assert len(statuses) == e.approvals_total, statuses
        if e.notices is not None:
            # 알림 확인은 대화가 없으면 새 대화를 만든다(KAN-49 W-9). 사용자의 대화를 모두 센다
            notices = sum(
                1
                for conv in self._all_conversations()
                for role in self._roles(conv)
                if role == "notice"
            )
            assert notices == e.notices
        if e.messages is not None:
            assert 1 in self.conversations, "대화 1이 없어요"
            roles = tuple(self._roles(self.conversations[1]))
            assert roles == e.messages, roles
        if e.reminders is not None:
            todos = self.client.get("/v1/todos", headers=H).json()["items"]
            got = tuple(
                sorted(((t["title"], t["reminder_state"]) for t in todos), key=_reminder_key)
            )
            assert got == tuple(sorted(e.reminders, key=_reminder_key)), got
        if e.llm_calls is not None:
            assert len(self.fake_llm.calls) == e.llm_calls, len(self.fake_llm.calls)
        if e.notice_heads is not None:
            heads = sorted(
                content.split("\n", 1)[0]
                for conv in self._all_conversations()
                for role, content in self._messages(conv)
                if role == "notice"
            )
            assert tuple(heads) == tuple(sorted(e.notice_heads)), heads
        if e.calls is not None:
            got_calls = tuple(sorted(self._call_rows(), key=_reminder_key))
            assert got_calls == tuple(sorted(e.calls, key=_reminder_key)), got_calls
        if e.placed_calls is not None:
            placed = [c for c in self.container.telephony.calls if c[0] == "place"]
            assert len(placed) == e.placed_calls, placed
        if e.first_call_lines is not None:
            firsts = sorted(self._first_line(c["id"]) for c in self._placed_calls())
            assert tuple(firsts) == tuple(sorted(e.first_call_lines)), firsts

    def _all_conversations(self) -> list[str]:
        ids: list[str] = []
        offset: int | None = 0
        while offset is not None:
            page = self.client.get(
                "/v1/conversations", params={"limit": 100, "offset": offset}, headers=H
            ).json()
            ids += [c["id"] for c in page["items"]]
            offset = page["next_offset"]
        return ids

    def _roles(self, conversation_id: str) -> list[str]:
        return [role for role, _ in self._messages(conversation_id)]

    def _messages(self, conversation_id: str) -> list[tuple[str, str]]:
        resp = self.client.get(f"/v1/conversations/{conversation_id}/messages", headers=H)
        assert resp.status_code == 200, resp.text
        return [(m["role"], m["content"]) for m in resp.json()["items"]]

    def _call_rows(self) -> list[tuple[str, str | None]]:
        with self.container.uow_factory() as uow:
            rows = uow.session.query(CallRow).filter(CallRow.user_id == USER).all()
            return [(r.status, r.end_reason) for r in rows]

    def _placed_calls(self) -> list[dict[str, Any]]:
        resp = self.client.get("/v1/calls", params={"limit": 50}, headers=H)
        assert resp.status_code == 200, resp.text
        return resp.json()["items"]

    def _first_line(self, call_id: str) -> tuple[str, str]:
        resp = self.client.get(f"/v1/calls/{call_id}", headers=H)
        assert resp.status_code == 200, resp.text
        lines = resp.json()["lines"]
        assert lines, f"통화 줄이 없어요: {call_id}"
        return (lines[0]["speaker"], lines[0]["text"])

    def _activity_rows(self) -> list[tuple[str, str, str]]:
        with self.container.uow_factory() as uow:
            rows = (
                uow.session.query(ActivityRecordRow)
                .filter(ActivityRecordRow.user_id == USER)
                .order_by(ActivityRecordRow.attempted_at, ActivityRecordRow.seq)
                .all()
            )
            return [(r.decision, r.result_code, r.state) for r in rows]
