"""도구 단위 테스트 도우미. 실제 흐름처럼 모아 두기(StagedUnitOfWork)로 실행하고 바로 적용한다.

도구 동작만 보려고 판단표의 모든 도구를 허용하는 게이트를 쓴다(묻기인 delete_todo도 실행).
판단 2차는 `test_policy_v2.py`, 묻기 흐름은 인수 테스트 `test_ac16_*`가 본다 (KAN-36).
"""

from __future__ import annotations

import json
from typing import Any

from app.adapters.outbound.clock import SystemClock
from app.application.briefing_service import BriefingService
from app.application.harness.activity import ActivityRecorder
from app.application.harness.loop import ToolContext
from app.application.harness.policy import DECISIONS, PolicyGate
from app.application.harness.registry import Decision, RegistryExecutor, ToolRegistry
from app.application.harness.staging import StagedUnitOfWork, apply_groups
from app.application.ports import ToolCall, ToolSpec, UnitOfWorkFactory
from app.application.time_utils import kst_today
from app.application.todo_service import TodoService
from app.application.tools import todo_tools


def make_executor(
    todos: TodoService, briefing: BriefingService | None = None, cap: int = 50
) -> RegistryExecutor:
    registry = ToolRegistry(todo_tools.definitions(todos, briefing, cap))
    gate = PolicyGate({name: Decision.ALLOW for name in DECISIONS})
    return RegistryExecutor(registry, gate, ActivityRecorder(), todos.clock, cap)


def tool_specs() -> list[ToolSpec]:
    return make_executor(TodoService(SystemClock())).specs()


class ToolRunner:
    def __init__(self, uow_factory: UnitOfWorkFactory, executor: RegistryExecutor, clock) -> None:
        self.uow_factory = uow_factory
        self.executor = executor
        self.clock = clock

    def raw(self, user: str, call: ToolCall, conversation_id: str = "conv") -> dict[str, Any]:
        staged = StagedUnitOfWork(self.uow_factory)
        ctx = ToolContext(user, conversation_id, staged, kst_today(self.clock.now()))
        out = json.loads(self.executor.execute(call, ctx))
        with self.uow_factory(write=True) as uow:
            apply_groups(uow.todos, staged.groups)
            uow.commit()
        return out

    def __call__(self, user: str, name: str, args: Any = None) -> dict[str, Any]:
        return self.raw(user, ToolCall("c", name, {} if args is None else args))
