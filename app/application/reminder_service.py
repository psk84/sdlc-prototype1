"""리마인더 보내기 (KAN-47 spec 6장, POL-51·52, DS-4).

확인 작업이 `run_due()`를 부른다. LLM·도구·하네스 루프를 지나지 않고(사용자 없는 턴 아님),
활동 기록을 남기지 않는다. 알림 메시지는 `role = notice`라 하루 한도에 세지 않는다.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.application import notices
from app.application.ids import new_id
from app.application.ports import (
    Clock,
    DueReminder,
    SeqConflictError,
    UnitOfWork,
    UnitOfWorkFactory,
)
from app.application.push_notifier import PushItem, PushNotifier
from app.application.reminder_rules import ISO_WITH_TZ, REMIND_AT_MAX_LEN
from app.domain.errors import InvalidRequestError
from app.domain.models import (
    DEFAULT_CONVERSATION_TITLE,
    Conversation,
    Message,
    ReminderState,
    Role,
    Todo,
)

logger = logging.getLogger("app.reminder")

LATE_AFTER = timedelta(minutes=5)  # 이만큼 늦으면 늦은 알림 문장 (W-6)
MISSED_AFTER = timedelta(hours=24)  # 이보다 늦으면 보내지 않고 MISSED (POL-51, W-7)
BATCH = 100  # 확인 한 번에 보는 수. 나머지는 다음 확인 (spec 6.1)
FIRED_MAX = 20  # GET /v1/reminders의 fired: 최근 24시간, 최대 20개 (W-13)


@dataclass
class RunResult:
    sent: int = 0  # late 포함
    late: int = 0
    missed: int = 0
    deferred: int = 0
    skipped: int = 0
    failed: int = 0


@dataclass(frozen=True)
class ReminderOverview:
    """GET /v1/reminders (spec 5.3). 읽기만 한다(놓침 처리는 확인 작업만)."""

    now: datetime
    upcoming: list[Todo]
    fired: list[Todo]


def is_late(todo: Todo) -> bool:
    """보낸 알림이 5분 이상 늦었나 (spec 5.3 `late`)."""
    fired, at = todo.reminder_fired_at, todo.remind_at
    if todo.reminder_state is not ReminderState.SENT or fired is None or at is None:
        return False
    return fired - at >= LATE_AFTER


def _parse_since(value: str) -> datetime:
    if len(value) <= REMIND_AT_MAX_LEN and ISO_WITH_TZ.fullmatch(value):
        try:
            return datetime.fromisoformat(value).astimezone(UTC)
        except (ValueError, OverflowError):  # 13월, UTC로 1년 앞·9999년 뒤 (Review R-1)
            pass
    raise InvalidRequestError("since는 2026-12-15T09:00:00+09:00처럼 시간대를 붙여 주세요.")


class ReminderService:
    def __init__(
        self, uow_factory: UnitOfWorkFactory, clock: Clock, notifier: PushNotifier | None = None
    ) -> None:
        self._uow = uow_factory
        self._clock = clock
        self._notifier = notifier  # 보낸 알림을 앱 밖 푸시로 (KAN-54 spec 5.4)

    def run_due(self) -> RunResult:
        """확인 한 번 (spec 6.1). 알림마다 쓰기 트랜잭션 하나, 실패는 그 알림만 되돌린다.

        푸시는 모든 메시지를 커밋한 뒤 끝에 한꺼번에 보낸다(KAN-54 spec 5.1-3).
        """
        with self._uow() as uow:
            due = list(uow.reminders.due(self._clock.now(), BATCH))
        result = RunResult()
        pushes: list[PushItem] = []
        for item in due:
            outcome, push = self._fire_with_retry(item)
            if push is not None:
                pushes.append(push)
            setattr(result, outcome, getattr(result, outcome) + 1)
            if outcome == "late":
                result.sent += 1
        if any((result.sent, result.missed, result.deferred, result.skipped, result.failed)):
            logger.info(
                "reminder run sent=%d missed=%d deferred=%d skipped=%d failed=%d",
                result.sent,
                result.missed,
                result.deferred,
                result.skipped,
                result.failed,
            )
        if self._notifier is not None:
            self._notifier.send(pushes)
        return result

    def overview(self, user_id: str, since: str | None) -> ReminderOverview:
        now = self._clock.now()
        floor = now - MISSED_AFTER
        if since is not None:
            floor = max(floor, _parse_since(since))
        with self._uow() as uow:
            todos = list(uow.reminders.list_for_user(user_id))  # 알림 있는 행만 (KAN-55 5.5)
        upcoming = [t for t in todos if t.reminder_state is ReminderState.SCHEDULED]
        upcoming.sort(key=lambda t: (t.remind_at, t.created_at, t.id))
        fired = [
            t
            for t in todos
            if t.reminder_state in (ReminderState.SENT, ReminderState.MISSED)
            and t.reminder_fired_at is not None
            and t.reminder_fired_at > floor
        ]
        fired.sort(key=lambda t: (t.reminder_fired_at, t.id), reverse=True)
        return ReminderOverview(now, upcoming, fired[:FIRED_MAX])

    def _fire_with_retry(self, item: DueReminder) -> tuple[str, PushItem | None]:
        """메시지 순번 충돌이면 한 번만 새 트랜잭션으로 다시 한다. 그 밖의 실패는 다음 확인에서."""
        for attempt in (1, 2):
            try:
                return self._fire(item)
            except SeqConflictError as exc:
                if attempt == 2:
                    _log_failed(item, exc)
            except Exception as exc:  # 롤백됐다. 상태는 SCHEDULED로 남는다
                _log_failed(item, exc)
                break
        return "failed", None

    def _fire(self, item: DueReminder) -> tuple[str, PushItem | None]:
        with self._uow(write=True) as uow:
            t = self._clock.now()
            late = t - item.remind_at
            if late > MISSED_AFTER:
                if not uow.reminders.claim(item.todo_id, item.remind_at, ReminderState.MISSED, t):
                    return "skipped", None
                uow.commit()
                logger.info("reminder missed todo=%s", item.todo_id)
                return "missed", None
            if uow.send_leases.active(item.user_id, t):  # 답하는 중이면 다음 확인으로 (W-8)
                logger.info("reminder deferred todo=%s reason=send_in_progress", item.todo_id)
                return "deferred", None
            if not uow.reminders.claim(item.todo_id, item.remind_at, ReminderState.SENT, t):
                return "skipped", None
            todo = uow.todos.get(item.todo_id, item.user_id)
            if todo is None:  # 잡은 트랜잭션 안이라 생기지 않는다
                raise LookupError("claimed todo is missing")
            conversation_id = notice_conversation(
                uow, item.user_id, todo.reminder_conversation_id, t
            )
            is_late = late >= LATE_AFTER
            uow.messages.add(
                Message(
                    id=new_id(),
                    conversation_id=conversation_id,
                    user_id=item.user_id,
                    role=Role.NOTICE,
                    content=notices.reminder(todo.title, item.remind_at, is_late),
                    seq=uow.messages.next_seq(conversation_id),
                    created_at=t,
                )
            )
            uow.conversations.touch(conversation_id, t)
            uow.reminders.set_conversation(item.todo_id, conversation_id)
            uow.commit()
        logger.info("reminder sent todo=%s late=%s", item.todo_id, str(is_late).lower())
        push = notices.reminder_push(item.todo_id, todo.title, conversation_id, is_late)
        return ("late" if is_late else "sent"), PushItem(item.user_id, push)


def notice_conversation(uow: UnitOfWork, user_id: str, preferred: str | None, at: datetime) -> str:
    """메시지를 남길 대화 (spec 6.3): 정해 둔 대화 → 가장 최근 대화 → 새 대화 (W-9)."""
    if preferred is not None and uow.conversations.get(preferred, user_id) is not None:
        return preferred
    latest = uow.conversations.list(user_id, 1, 0)
    if latest:
        return latest[0].id
    conversation = Conversation(new_id(), user_id, DEFAULT_CONVERSATION_TITLE, at, at)
    uow.conversations.add(conversation)
    return conversation.id


def _log_failed(item: DueReminder, exc: Exception) -> None:
    logger.warning("reminder send failed todo=%s reason=%s", item.todo_id, type(exc).__name__)
