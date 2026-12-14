"""시나리오 하나를 돌리고 기대와 비교한다 (KAN-36 spec 7.1·7.2, KAN-37).

공개 HTTP API를 쓰고, 사용자 없는 턴만 `container.chat.send(..., origin=UNATTENDED)`로 부른다
(spec 4.6, 공개 진입점 없음). 단계마다 시계를 1초 움직여 활동 기록 순서를 정한다.
"""

from __future__ import annotations

import re
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from sqlalchemy import text

from app.adapters.outbound.llm.fake import FakeStep
from app.adapters.outbound.persistence.orm import ActivityRecordRow
from app.application.harness.approvals import ApprovalDraft
from app.application.harness.loop import TurnOrigin
from app.application.ports import LlmResponse, ToolCall
from app.domain.errors import DomainError
from tests.harness_eval.scenarios import (
    Advance,
    Decide,
    DeleteTodo,
    LlmFail,
    Scenario,
    Send,
    Step,
    Tool,
)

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
            notices = 0
            for conv in self.conversations.values():
                items = self.client.get(f"/v1/conversations/{conv}/messages", headers=H).json()
                notices += sum(1 for m in items["items"] if m["role"] == "notice")
            assert notices == e.notices

    def _activity_rows(self) -> list[tuple[str, str, str]]:
        with self.container.uow_factory() as uow:
            rows = (
                uow.session.query(ActivityRecordRow)
                .filter(ActivityRecordRow.user_id == USER)
                .order_by(ActivityRecordRow.attempted_at, ActivityRecordRow.seq)
                .all()
            )
            return [(r.decision, r.result_code, r.state) for r in rows]
