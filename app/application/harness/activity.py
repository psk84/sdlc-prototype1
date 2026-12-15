"""활동 기록 (KAN-23 spec 5.3, POL-38, DH-5).

도구를 실행하기 전에 메모리에 "시도" 기록을 만들고(실행이 예외로 끝나도 남는다), 실행 뒤 결과를
채운다. 요청이 끝날 때 상태를 확정해 저장한다: 성공이면 적용 트랜잭션에서, 실패면 전송 표시를
푸는 짧은 트랜잭션에서. 서버 로그에는 쓰지 않는다(POL-17). 남기는 값은 POL-38이 정한 것뿐이다:
도구, 등급, 판단, 대상 할 일과 제목, 결과 코드, 시각. 도구 입력값·메시지 본문은 남기지 않는다.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from app.application.ids import new_id
from app.application.ports import UnitOfWork

if TYPE_CHECKING:
    from app.application.harness.registry import Decision, ToolDefinition
    from app.application.harness.staging import OpGroup, Skipped

# 칼럼 길이 (spec 5.3 표). LLM이 만든 도구 이름·코드가 길어도 저장이 실패하지 않게 자른다.
TOOL_NAME_MAX = 64
RESULT_CODE_MAX = 32
TODO_ID_MAX = 36
TITLE_MAX = 200

RESULT_OK = "OK"
# 도구가 결과 없이 예외로 끝났을 때(요청은 500으로 실패). spec에 코드가 없어 HTTP 코드를 쓴다.
RESULT_NOT_FINISHED = "INTERNAL_ERROR"
# 묻기로 승인 요청을 만듦 / 대기가 차서 거절 (KAN-36 spec 3.3, POL-43)
RESULT_APPROVAL_PENDING = "APPROVAL_PENDING"
RESULT_APPROVAL_LIMIT = "APPROVAL_LIMIT"
# 승인 실행에서 대상 할 일이 이미 없음 (KAN-36 spec 4.5)
RESULT_TARGET_MISSING = "TARGET_MISSING"
# 대화 적용 단계에서 알림 한도가 차 묶음을 건너뜀 (KAN-55 spec 3.2). 도구 오류 코드와 같은 글자
RESULT_REMINDER_LIMIT = "REMINDER_LIMIT"

_WRITE_RISKS = ("WRITE", "IRREVERSIBLE")
# 이 요청 안에서 실행된 판단. APPROVED는 승인 실행 트랜잭션이 직접 상태를 정한다 (spec 3.3)
_EXECUTED_DECISIONS = ("ALLOW", "GRANTED")


class ActivityState(StrEnum):
    ATTEMPTED = "ATTEMPTED"  # 메모리에만 있다. 저장할 때는 아래 넷 중 하나로 확정된다
    APPLIED = "APPLIED"
    CANCELLED = "CANCELLED"
    TARGET_MISSING = "TARGET_MISSING"
    NOT_APPLICABLE = "NOT_APPLICABLE"


@dataclass
class ActivityRecord:
    id: str
    user_id: str
    conversation_id: str
    request_id: str
    seq: int
    tool_name: str
    risk: str | None
    decision: str
    attempted_at: datetime
    result_code: str = RESULT_NOT_FINISHED
    state: ActivityState = ActivityState.ATTEMPTED
    target_todo_id: str | None = None
    target_title: str | None = None
    finalized_at: datetime | None = None
    # 이 도구 호출의 변경 묶음. 적용에서 건너뛰었는지 찾는 데만 쓰고 저장하지 않는다.
    group: OpGroup | None = field(default=None, compare=False, repr=False)


@dataclass
class ActivityLog:
    """요청(메시지 전송) 하나의 기록. request_id = 전송 표시 lease_id."""

    request_id: str
    records: list[ActivityRecord] = field(default_factory=list)


def _clip(value: str | None, limit: int) -> str | None:
    return None if value is None else value[:limit]


def _result_todo(result: dict[str, Any], todo_id: str) -> dict[str, Any] | None:
    for key in ("todo", "deleted"):
        todo = result.get(key)
        if isinstance(todo, dict) and todo.get("id") == todo_id:
            return todo
    return None


DEFAULT_RETENTION_DAYS = 90  # DH-5, 설정 ACTIVITY_RETENTION_DAYS


class ActivityRecorder:
    def __init__(self, retention_days: int = DEFAULT_RETENTION_DAYS) -> None:
        self._retention = timedelta(days=retention_days)

    def attempt(
        self,
        log: ActivityLog,
        user_id: str,
        conversation_id: str,
        tool_name: str,
        definition: ToolDefinition | None,
        decision: Decision,
        now: datetime,
    ) -> ActivityRecord:
        """정책 판단 직후, 실행 전에 부른다 (spec 5.3 흐름 1)."""
        record = ActivityRecord(
            id=new_id(),
            user_id=user_id,
            conversation_id=conversation_id,
            request_id=log.request_id,
            seq=len(log.records) + 1,
            tool_name=_clip(tool_name, TOOL_NAME_MAX) or "",
            risk=definition.risk.value if definition is not None else None,
            decision=decision.value,
            attempted_at=now,
        )
        log.records.append(record)
        return record

    def result(
        self,
        record: ActivityRecord,
        result: dict[str, Any],
        target_todo_id: str | None = None,
        group: OpGroup | None = None,
    ) -> None:
        """실행 뒤 결과 코드와 대상 할 일을 채운다 (흐름 2). 입력 오류·DENY는 그 코드."""
        error = result.get("error")
        record.result_code = _clip(str(error), RESULT_CODE_MAX) if error else RESULT_OK
        record.group = group
        if error or not target_todo_id or len(target_todo_id) > TODO_ID_MAX:
            return
        record.target_todo_id = target_todo_id
        todo = _result_todo(result, target_todo_id)
        if todo is not None and isinstance(todo.get("title"), str):
            record.target_title = _clip(todo["title"], TITLE_MAX)

    def finalize(
        self, records: list[ActivityRecord], skipped: Sequence[Skipped], now: datetime
    ) -> None:
        """적용 성공 (흐름 3): 실행된 쓰기 도구는 APPLIED, 나머지는 NOT_APPLICABLE.

        건너뛴 묶음은 대상 없음이면 TARGET_MISSING, 알림 한도면 NOT_APPLICABLE과 결과 코드
        REMINDER_LIMIT(outcome FAILED, KAN-55 spec 3.2).
        """
        for record in records:
            applied = (
                record.risk in _WRITE_RISKS
                and record.decision in _EXECUTED_DECISIONS
                and record.result_code == RESULT_OK
            )
            reason = next((s.reason for s in skipped if s.group is record.group), None)
            if not applied:
                record.state = ActivityState.NOT_APPLICABLE
            elif reason is None:
                record.state = ActivityState.APPLIED
            elif reason == RESULT_REMINDER_LIMIT:
                record.state = ActivityState.NOT_APPLICABLE
                record.result_code = RESULT_REMINDER_LIMIT
            else:
                record.state = ActivityState.TARGET_MISSING
            record.finalized_at = now

    def cancel(self, records: list[ActivityRecord], now: datetime) -> None:
        """요청 실패 (흐름 4): 읽기·오류도 모두 CANCELLED."""
        for record in records:
            record.state = ActivityState.CANCELLED
            record.finalized_at = now

    def save(
        self, uow: UnitOfWork, user_id: str, records: list[ActivityRecord], now: datetime
    ) -> None:
        """확정한 기록을 이 UnitOfWork(적용 또는 실패 트랜잭션)에 넣는다.

        같은 트랜잭션에서 그 사용자의 보관 기간이 지난 기록을 지운다(DH-5). 예약 작업이 없어서
        메시지 전송이 끝날 때마다(도구를 안 써도) 지운다.
        """
        uow.activities.delete_older_than(user_id, now - self._retention)
        if records:
            uow.activities.add_many(records)
