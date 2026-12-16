"""SQLAlchemy 저장소와 UnitOfWork (spec 8장)."""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import date, datetime
from pathlib import Path

from sqlalchemy import (
    ColumnElement,
    Engine,
    and_,
    case,
    create_engine,
    delete,
    event,
    func,
    or_,
    select,
    text,
    update,
)
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.orm.attributes import flag_modified, set_committed_value
from sqlalchemy.pool import StaticPool

from app.adapters.outbound.persistence.orm import (
    ActivityRecordRow,
    ApprovalRequestRow,
    CallAccessLogRow,
    CallLineRow,
    CallRow,
    ConversationRow,
    MessageRow,
    MorningBriefRow,
    PushSubscriptionRow,
    SendLeaseRow,
    TodoRow,
)
from app.application.harness.activity import ActivityRecord
from app.application.ports import (
    ActiveCallConflictError,
    ActivityView,
    BriefCandidate,
    DueReminder,
    PushEndpointTakenError,
    SeqConflictError,
)
from app.domain.models import (
    ACTIVE_CALL_STATUSES,
    REMINDER_FIELDS,
    Approval,
    ApprovalScope,
    ApprovalStatus,
    BriefResult,
    Call,
    CallEndReason,
    CallLine,
    CallMode,
    CallPurpose,
    CallSpeaker,
    CallStatus,
    Conversation,
    Message,
    MorningBrief,
    PushSubscription,
    ReminderState,
    Role,
    ShareItem,
    Todo,
    TodoStatus,
    TokenUsage,
)
from app.domain.repeat import from_storage, to_storage

WRITE_OPTION = "sqlite_write"  # 이 실행 옵션이 있으면 SQLite에서 BEGIN IMMEDIATE
# 알림 한도 잠금의 권고 잠금 공간 (KAN-55 spec 5.3.2). 마이그레이션 잠금 23_0001과 다르다.
REMINDER_QUOTA_LOCK_SPACE = 26_0004
# 알림 목록에 보이는 상태 (KAN-55 spec 5.5). CANCELLED·알림 없음은 읽지 않는다
_LISTED_REMINDER_STATES = tuple(
    s.value for s in (ReminderState.SCHEDULED, ReminderState.SENT, ReminderState.MISSED)
)


def build_engine(database_url: str) -> Engine:
    if database_url in ("sqlite://", "sqlite:///:memory:"):
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        _configure_sqlite(engine, file_db=False)
        return engine
    if database_url.startswith("sqlite:///"):
        path = Path(database_url.removeprefix("sqlite:///"))
        path.parent.mkdir(parents=True, exist_ok=True)
        engine = create_engine(database_url, connect_args={"check_same_thread": False})
        _configure_sqlite(engine, file_db=True)
        return engine
    return create_engine(database_url)


def _configure_sqlite(engine: Engine, file_db: bool) -> None:
    """SQLite 설정 (KAN-23 spec 4.6).

    드라이버의 자동 BEGIN을 끄고 트랜잭션 시작을 직접 낸다. 쓰기 UnitOfWork는
    BEGIN IMMEDIATE로 시작해 쓰기 잠금을 처음에 잡는다(읽은 뒤 쓰기로 올리다 실패하지 않게).
    파일 DB는 WAL로 읽기와 쓰기가 서로 막지 않게 하고, 잠금은 5초까지 기다린다.
    """

    @event.listens_for(engine, "connect")
    def _on_connect(dbapi_connection, _record):  # type: ignore[no-untyped-def]
        dbapi_connection.isolation_level = None
        if file_db:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA busy_timeout=5000")
            cursor.close()

    @event.listens_for(engine, "begin")
    def _on_begin(conn):  # type: ignore[no-untyped-def]
        write = conn.get_execution_options().get(WRITE_OPTION, False)
        conn.exec_driver_sql("BEGIN IMMEDIATE" if write else "BEGIN")


def _to_conversation(row: ConversationRow) -> Conversation:
    return Conversation(
        id=row.id,
        user_id=row.user_id,
        title=row.title,
        created_at=row.created_at,
        last_message_at=row.last_message_at,
    )


def _to_message(row: MessageRow) -> Message:
    return Message(
        id=row.id,
        conversation_id=row.conversation_id,
        user_id=row.user_id,
        role=Role(row.role),
        content=row.content,
        seq=row.seq,
        created_at=row.created_at,
        usage=_to_usage(row),
    )


def _to_usage(row: MessageRow) -> TokenUsage | None:
    """네 칸이 모두 NULL이면 None (KAN-46 spec 3.2)."""
    values = (
        row.usage_input_tokens,
        row.usage_output_tokens,
        row.usage_cache_read_tokens,
        row.usage_cache_write_tokens,
    )
    if all(v is None for v in values):
        return None
    return TokenUsage(*(v or 0 for v in values))


def _to_todo(row: TodoRow) -> Todo:
    return Todo(
        id=row.id,
        user_id=row.user_id,
        title=row.title,
        status=TodoStatus(row.status),
        due_date=row.due_date,
        created_at=row.created_at,
        completed_at=row.completed_at,
        repeat=from_storage(row.repeat_rule),  # 알 수 없는 값은 ValueError (spec 7장)
        remind_at=row.remind_at,
        reminder_state=ReminderState(row.reminder_state) if row.reminder_state else None,
        reminder_conversation_id=row.reminder_conversation_id,
        reminder_fired_at=row.reminder_fired_at,
    )


def _reminder_columns(todo: Todo) -> dict[str, object]:
    return {
        "remind_at": todo.remind_at,
        "reminder_state": todo.reminder_state.value if todo.reminder_state else None,
        "reminder_conversation_id": todo.reminder_conversation_id,
        "reminder_fired_at": todo.reminder_fired_at,
    }


def _usage_columns(usage: TokenUsage | None) -> dict[str, int | None]:
    if usage is None:
        return {}
    return {
        "usage_input_tokens": usage.input_tokens,
        "usage_output_tokens": usage.output_tokens,
        "usage_cache_read_tokens": usage.cache_read_tokens,
        "usage_cache_write_tokens": usage.cache_write_tokens,
    }


class SqlConversationRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    def add(self, conversation: Conversation) -> None:
        self._s.add(
            ConversationRow(
                id=conversation.id,
                user_id=conversation.user_id,
                title=conversation.title,
                created_at=conversation.created_at,
                last_message_at=conversation.last_message_at,
            )
        )
        self._s.flush()

    def get(self, conversation_id: str, user_id: str) -> Conversation | None:
        row = self._s.scalar(
            select(ConversationRow).where(
                ConversationRow.id == conversation_id, ConversationRow.user_id == user_id
            )
        )
        return _to_conversation(row) if row else None

    def list(self, user_id: str, limit: int, offset: int) -> Sequence[Conversation]:
        rows = self._s.scalars(
            select(ConversationRow)
            .where(ConversationRow.user_id == user_id)
            .order_by(
                ConversationRow.last_message_at.desc(),
                ConversationRow.created_at.desc(),
                ConversationRow.id.desc(),
            )
            .limit(limit)
            .offset(offset)
        )
        return [_to_conversation(r) for r in rows]

    def touch(self, conversation_id: str, at: datetime) -> None:
        row = self._s.get(ConversationRow, conversation_id)
        if row is not None:
            row.last_message_at = at
            self._s.flush()


class SqlMessageRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    def add(self, message: Message) -> None:
        self._s.add(
            MessageRow(
                id=message.id,
                conversation_id=message.conversation_id,
                user_id=message.user_id,
                role=message.role.value,
                content=message.content,
                seq=message.seq,
                created_at=message.created_at,
                **_usage_columns(message.usage),
            )
        )
        try:
            self._s.flush()
        except IntegrityError as exc:
            raise SeqConflictError() from exc

    def list_all(self, conversation_id: str) -> Sequence[Message]:
        rows = self._s.scalars(
            select(MessageRow)
            .where(MessageRow.conversation_id == conversation_id)
            .order_by(MessageRow.seq.asc())
        )
        return [_to_message(r) for r in rows]

    def list_recent(
        self, conversation_id: str, limit: int, roles: Sequence[Role] | None = None
    ) -> Sequence[Message]:
        query = select(MessageRow).where(MessageRow.conversation_id == conversation_id)
        if roles is not None:
            query = query.where(MessageRow.role.in_([r.value for r in roles]))
        rows = list(self._s.scalars(query.order_by(MessageRow.seq.desc()).limit(limit)))
        rows.reverse()
        return [_to_message(r) for r in rows]

    def next_seq(self, conversation_id: str) -> int:
        current = self._s.scalar(
            select(func.max(MessageRow.seq)).where(MessageRow.conversation_id == conversation_id)
        )
        return (current or 0) + 1

    def replace_content(self, message_id: str, content: str) -> None:
        self._s.execute(
            update(MessageRow)
            .where(MessageRow.id == message_id)
            .values(content=content)
            .execution_options(synchronize_session=False)
        )

    def count_user_messages(self, user_id: str, start: datetime, end: datetime) -> int:
        bind_start = start
        bind_end = end
        return int(
            self._s.scalar(
                select(func.count())
                .select_from(MessageRow)
                .where(
                    MessageRow.user_id == user_id,
                    MessageRow.role == Role.USER.value,
                    MessageRow.created_at >= bind_start,
                    MessageRow.created_at < bind_end,
                )
            )
            or 0
        )


class SqlTodoRepository:
    def __init__(self, session: Session) -> None:
        self._s = session
        # 읽은 행을 붙잡아 둔다. 세션은 행을 약하게 들고 있어, 놓으면 save가 다시 읽어
        # 운영 PostgreSQL에서 그사이 확인 작업이 쓴 값과 비교하게 된다 (spec 9.2 "읽은 행", SQ-1)
        self._read: dict[str, TodoRow] = {}

    def add(self, todo: Todo) -> None:
        self._s.add(
            TodoRow(
                id=todo.id,
                user_id=todo.user_id,
                title=todo.title,
                status=todo.status.value,
                due_date=todo.due_date,
                created_at=todo.created_at,
                completed_at=todo.completed_at,
                repeat_rule=to_storage(todo.repeat),
                **_reminder_columns(todo),
            )
        )
        self._s.flush()

    def get(self, todo_id: str, user_id: str) -> Todo | None:
        row = self._s.scalar(
            select(TodoRow).where(TodoRow.id == todo_id, TodoRow.user_id == user_id)
        )
        if row is None:
            return None
        self._read[row.id] = row
        return _to_todo(row)

    def list(self, user_id: str, status: TodoStatus | None) -> Sequence[Todo]:
        stmt = select(TodoRow).where(TodoRow.user_id == user_id)
        if status is not None:
            stmt = stmt.where(TodoRow.status == status.value)
        rows = list(self._s.scalars(stmt.order_by(TodoRow.created_at.asc(), TodoRow.id.asc())))
        self._read.update((r.id, r) for r in rows)
        return [_to_todo(r) for r in rows]

    def save(self, todo: Todo) -> None:
        row = self._s.get(TodoRow, todo.id)
        if row is None:
            return
        row.title = todo.title
        row.status = todo.status.value
        row.due_date = todo.due_date
        row.completed_at = todo.completed_at
        row.repeat_rule = to_storage(todo.repeat)
        reminder = _reminder_columns(todo)
        cancel = ReminderState.CANCELLED.value
        if reminder["reminder_state"] == cancel and row.reminder_state != cancel:
            self._s.flush()  # 완료(상태·완료 시각)는 그대로 쓴다
            self._cancel_if_scheduled(row, todo)
            return
        if any(getattr(row, name) != reminder[name] for name in REMINDER_FIELDS):
            # 알림 칸은 한 덩어리 (KAN-47 SQ-1): 하나라도 바뀌면 넷 모두 UPDATE에 넣는다.
            # 그래야 운영 PostgreSQL에서 확인 작업이 바꾼 행에 새 시각만 쓰여
            # "SENT + 새 시각"이 남지 않는다.
            for name in REMINDER_FIELDS:
                setattr(row, name, reminder[name])
                flag_modified(row, name)
        self._s.flush()

    def _cancel_if_scheduled(self, row: TodoRow, todo: Todo) -> None:
        """완료의 취소는 아직 SCHEDULED일 때만 쓴다 (KAN-47 spec 17.1 SQ-1, 6.6).

        CANCELLED는 완료로만 생기고 시각·대화는 그대로라 상태 칸 하나만 조건부로 쓴다.
        운영 PostgreSQL에서 읽은 뒤 확인 작업이 SENT·MISSED를 커밋했으면 0행이라 그 값을 둔다.
        그때는 DB 값을 다시 읽어 todo에 넣는다(응답이 DB와 같게).
        """
        result = self._s.execute(
            update(TodoRow)
            .where(TodoRow.id == row.id, TodoRow.reminder_state == ReminderState.SCHEDULED.value)
            .values(reminder_state=ReminderState.CANCELLED.value)
            .execution_options(synchronize_session=False)
        )
        if result.rowcount == 1:
            set_committed_value(row, "reminder_state", ReminderState.CANCELLED.value)
            return
        self._s.refresh(row, list(REMINDER_FIELDS))
        current = _to_todo(row)
        for name in REMINDER_FIELDS:
            setattr(todo, name, getattr(current, name))

    def lock_reminder_quota(self, user_id: str) -> None:
        """사용자별 알림 한도 잠금 (KAN-55 spec 5.3.2). 트랜잭션이 끝나면 풀린다.

        SQLite는 쓰기 트랜잭션이 이미 DB 전체를 잠가 아무것도 하지 않는다.
        """
        if self._s.get_bind().dialect.name != "postgresql":
            return
        self._s.execute(
            text("SELECT pg_advisory_xact_lock(:space, hashtext(:user_id))"),
            {"space": REMINDER_QUOTA_LOCK_SPACE, "user_id": user_id},
        )

    def delete(self, todo_id: str, user_id: str) -> bool:
        """행을 지운다 (KAN-13 spec 4.1, POL-26). 지웠으면 True."""
        row = self._s.scalar(
            select(TodoRow).where(TodoRow.id == todo_id, TodoRow.user_id == user_id)
        )
        if row is None:
            return False
        self._s.delete(row)
        self._s.flush()
        return True


class SqlSendLeaseRepository:
    """사용자별 전송 표시 (KAN-23 spec 4.2). 여러 파드에서도 DB 한 곳으로 직렬화한다."""

    def __init__(self, session: Session) -> None:
        self._s = session

    def acquire(self, user_id: str, lease_id: str, now: datetime, expires_at: datetime) -> bool:
        current = self._s.execute(
            select(SendLeaseRow.lease_id, SendLeaseRow.expires_at).where(
                SendLeaseRow.user_id == user_id
            )
        ).first()
        if current is None:
            try:
                with self._s.begin_nested():
                    self._s.add(
                        SendLeaseRow(user_id=user_id, lease_id=lease_id, expires_at=expires_at)
                    )
            except IntegrityError:
                return False  # 동시에 다른 요청이 먼저 넣었다
            return True
        old_lease_id, old_expires_at = current
        if old_expires_at > now:
            return False
        result = self._s.execute(
            update(SendLeaseRow)
            .where(SendLeaseRow.user_id == user_id, SendLeaseRow.lease_id == old_lease_id)
            .values(lease_id=lease_id, expires_at=expires_at)
            .execution_options(synchronize_session=False)
        )
        return result.rowcount == 1

    def release(self, user_id: str, lease_id: str) -> None:
        self._s.execute(
            delete(SendLeaseRow)
            .where(SendLeaseRow.user_id == user_id, SendLeaseRow.lease_id == lease_id)
            .execution_options(synchronize_session=False)
        )

    def holds(self, user_id: str, lease_id: str, now: datetime) -> bool:
        expires_at = self._s.execute(
            select(SendLeaseRow.expires_at).where(
                SendLeaseRow.user_id == user_id, SendLeaseRow.lease_id == lease_id
            )
        ).scalar_one_or_none()
        return expires_at is not None and expires_at > now

    def active(self, user_id: str, now: datetime) -> bool:
        expires_at = self._s.execute(
            select(SendLeaseRow.expires_at).where(SendLeaseRow.user_id == user_id)
        ).scalar_one_or_none()
        return expires_at is not None and expires_at > now


class SqlReminderRepository:
    """알림 보내기 (KAN-47 spec 6.1, 9.2). 잡기는 조건부 UPDATE 하나라 한 번만 간다 (AC21-2)."""

    def __init__(self, session: Session) -> None:
        self._s = session

    def due(self, now: datetime, limit: int) -> Sequence[DueReminder]:
        rows = self._s.execute(
            select(TodoRow.id, TodoRow.user_id, TodoRow.remind_at, TodoRow.reminder_conversation_id)
            .where(
                TodoRow.reminder_state == ReminderState.SCHEDULED.value,
                TodoRow.remind_at <= now,
                TodoRow.status == TodoStatus.OPEN.value,
            )
            .order_by(TodoRow.remind_at.asc(), TodoRow.id.asc())
            .limit(limit)
        ).all()
        return [DueReminder(*row) for row in rows]

    def claim(
        self, todo_id: str, remind_at: datetime, to_state: ReminderState, fired_at: datetime
    ) -> bool:
        result = self._s.execute(
            update(TodoRow)
            .where(
                TodoRow.id == todo_id,
                TodoRow.reminder_state == ReminderState.SCHEDULED.value,
                TodoRow.remind_at == remind_at,
                TodoRow.status == TodoStatus.OPEN.value,
            )
            .values(reminder_state=to_state.value, reminder_fired_at=fired_at)
            .execution_options(synchronize_session=False)
        )
        return result.rowcount == 1

    def set_conversation(self, todo_id: str, conversation_id: str) -> None:
        self._s.execute(
            update(TodoRow)
            .where(TodoRow.id == todo_id)
            .values(reminder_conversation_id=conversation_id)
            .execution_options(synchronize_session=False)
        )

    def list_for_user(self, user_id: str) -> Sequence[Todo]:
        rows = self._s.scalars(
            select(TodoRow)
            .where(
                TodoRow.user_id == user_id,
                TodoRow.reminder_state.in_(_LISTED_REMINDER_STATES),
            )
            .order_by(TodoRow.created_at.asc(), TodoRow.id.asc())
        )
        return [_to_todo(r) for r in rows]


class SqlActivityRepository:
    """도구 활동 기록 (KAN-23 spec 5.3, POL-38)."""

    def __init__(self, session: Session) -> None:
        self._s = session

    def add_many(self, records: Sequence[ActivityRecord]) -> None:
        self._s.add_all(
            ActivityRecordRow(
                id=r.id,
                user_id=r.user_id,
                conversation_id=r.conversation_id,
                request_id=r.request_id,
                seq=r.seq,
                tool_name=r.tool_name,
                risk=r.risk,
                decision=r.decision,
                target_todo_id=r.target_todo_id,
                target_title=r.target_title,
                result_code=r.result_code,
                state=r.state.value,
                attempted_at=r.attempted_at,
                finalized_at=r.finalized_at,
            )
            for r in records
        )
        self._s.flush()

    def delete_older_than(self, user_id: str, cutoff: datetime) -> int:
        result = self._s.execute(
            delete(ActivityRecordRow)
            .where(ActivityRecordRow.user_id == user_id, ActivityRecordRow.attempted_at < cutoff)
            .execution_options(synchronize_session=False)
        )
        return int(result.rowcount or 0)


def _to_approval(row: ApprovalRequestRow) -> Approval:
    return Approval(
        id=row.id,
        user_id=row.user_id,
        conversation_id=row.conversation_id,
        activity_id=row.activity_id,
        tool_name=row.tool_name,
        tool_input=json.loads(row.tool_input),
        target_todo_id=row.target_todo_id,
        target_title=row.target_title,
        status=ApprovalStatus(row.status),
        scope=ApprovalScope(row.scope) if row.scope else None,
        created_at=row.created_at,
        expires_at=row.expires_at,
        decided_at=row.decided_at,
        result_code=row.result_code,
    )


class SqlApprovalRepository:
    """승인 요청 (KAN-36 spec 3.2, POL-42·43)."""

    def __init__(self, session: Session) -> None:
        self._s = session

    def add(self, approval: Approval) -> None:
        self._s.add(
            ApprovalRequestRow(
                id=approval.id,
                user_id=approval.user_id,
                conversation_id=approval.conversation_id,
                activity_id=approval.activity_id,
                tool_name=approval.tool_name,
                tool_input=json.dumps(approval.tool_input, ensure_ascii=False),
                target_todo_id=approval.target_todo_id,
                target_title=approval.target_title,
                status=approval.status.value,
                scope=approval.scope.value if approval.scope else None,
                created_at=approval.created_at,
                expires_at=approval.expires_at,
                decided_at=approval.decided_at,
                result_code=approval.result_code,
            )
        )
        self._s.flush()

    def get(self, approval_id: str, user_id: str) -> Approval | None:
        row = self._s.get(ApprovalRequestRow, approval_id)
        if row is None or row.user_id != user_id:
            return None
        return _to_approval(row)

    def save(self, approval: Approval) -> None:
        row = self._s.get(ApprovalRequestRow, approval.id)
        if row is None:
            return
        row.status = approval.status.value
        row.scope = approval.scope.value if approval.scope else None
        row.decided_at = approval.decided_at
        row.result_code = approval.result_code
        self._s.flush()

    def list_pending(self, user_id: str) -> Sequence[Approval]:
        rows = self._s.scalars(
            select(ApprovalRequestRow)
            .where(
                ApprovalRequestRow.user_id == user_id,
                ApprovalRequestRow.status == ApprovalStatus.PENDING.value,
            )
            .order_by(ApprovalRequestRow.created_at.desc(), ApprovalRequestRow.id.desc())
        )
        return [_to_approval(r) for r in rows]

    def expire_due(self, user_id: str, now: datetime) -> int:
        result = self._s.execute(
            update(ApprovalRequestRow)
            .where(
                ApprovalRequestRow.user_id == user_id,
                ApprovalRequestRow.status == ApprovalStatus.PENDING.value,
                ApprovalRequestRow.expires_at <= now,
            )
            .values(status=ApprovalStatus.EXPIRED.value)
            .execution_options(synchronize_session=False)
        )
        return int(result.rowcount or 0)

    def count_pending(self, user_id: str, now: datetime) -> int:
        return int(
            self._s.scalar(
                select(func.count())
                .select_from(ApprovalRequestRow)
                .where(
                    ApprovalRequestRow.user_id == user_id,
                    ApprovalRequestRow.status == ApprovalStatus.PENDING.value,
                    ApprovalRequestRow.expires_at > now,
                )
            )
            or 0
        )

    def granted_tools(self, user_id: str, conversation_id: str) -> frozenset[str]:
        names = self._s.scalars(
            select(ApprovalRequestRow.tool_name)
            .where(
                ApprovalRequestRow.user_id == user_id,
                ApprovalRequestRow.conversation_id == conversation_id,
                ApprovalRequestRow.status == ApprovalStatus.ALLOWED.value,
                ApprovalRequestRow.scope == ApprovalScope.CONVERSATION.value,
            )
            .distinct()
        )
        return frozenset(names)


class SqlActivityReadRepository:
    """활동 기록 조회 (KAN-42 spec 4장). 승인 요청을 `activity_id`로 왼쪽 조인한다."""

    def __init__(self, session: Session) -> None:
        self._s = session

    def page(
        self,
        user_id: str,
        since: datetime,
        before: tuple[datetime, str] | None,
        limit: int,
    ) -> Sequence[ActivityView]:
        a, ap = ActivityRecordRow, ApprovalRequestRow
        stmt = (
            select(a, ap.status, ap.expires_at)
            .outerjoin(ap, and_(ap.activity_id == a.id, ap.user_id == a.user_id))
            .where(a.user_id == user_id, a.attempted_at >= since)
        )
        if before is not None:
            at, rid = before
            stmt = stmt.where(or_(a.attempted_at < at, and_(a.attempted_at == at, a.id < rid)))
        stmt = stmt.order_by(a.attempted_at.desc(), a.id.desc()).limit(limit)
        return [
            ActivityView(
                id=row.id,
                conversation_id=row.conversation_id,
                tool_name=row.tool_name,
                risk=row.risk,
                decision=row.decision,
                target_title=row.target_title,
                result_code=row.result_code,
                state=row.state,
                attempted_at=row.attempted_at,
                approval_status=status,
                approval_expires_at=expires_at,
            )
            for row, status, expires_at in self._s.execute(stmt).all()
        ]


_ACTIVE_CALL_STATUSES = tuple(s.value for s in ACTIVE_CALL_STATUSES)


def _to_call(row: CallRow) -> Call:
    return Call(
        id=row.id,
        user_id=row.user_id,
        conversation_id=row.conversation_id,
        approval_id=row.approval_id,
        mode=CallMode(row.mode),
        status=CallStatus(row.status),
        purpose=CallPurpose(row.purpose),
        callee_number=row.callee_number,
        callee_name=row.callee_name,
        task=row.task,
        share=tuple(ShareItem(i["label"], i["value"]) for i in json.loads(row.share)),
        caller_name=row.caller_name,
        expected_minutes=row.expected_minutes,
        created_at=row.created_at,
        provider_ref=row.provider_ref,
        event_seq=row.event_seq,
        placed_at=row.placed_at,
        started_at=row.started_at,
        taken_over_at=row.taken_over_at,
        ended_at=row.ended_at,
        end_reason=CallEndReason(row.end_reason) if row.end_reason else None,
        summary=row.summary,
        summary_message_id=row.summary_message_id,
        content_deleted_at=row.content_deleted_at,
    )


class SqlCallRepository:
    """통화와 받아쓰기 줄 (KAN-56 spec 10.3). 제어·기록·지우기 메서드는 10b에서 더한다."""

    def __init__(self, session: Session) -> None:
        self._s = session

    def add(self, call: Call) -> None:
        share = [{"label": i.label, "value": i.value} for i in call.share]
        self._s.add(
            CallRow(
                id=call.id,
                user_id=call.user_id,
                conversation_id=call.conversation_id,
                approval_id=call.approval_id,
                mode=call.mode.value,
                status=call.status.value,
                purpose=call.purpose.value,
                callee_number=call.callee_number,
                callee_name=call.callee_name,
                task=call.task,
                share=json.dumps(share, ensure_ascii=False),
                caller_name=call.caller_name,
                expected_minutes=call.expected_minutes,
                provider_ref=call.provider_ref,
                event_seq=call.event_seq,
                created_at=call.created_at,
                placed_at=call.placed_at,
                started_at=call.started_at,
                taken_over_at=call.taken_over_at,
                ended_at=call.ended_at,
                content_deleted_at=call.content_deleted_at,
                end_reason=call.end_reason.value if call.end_reason else None,
                summary=call.summary,
                summary_message_id=call.summary_message_id,
            )
        )
        self._s.flush()

    def get(self, user_id: str, call_id: str) -> Call | None:
        row = self._s.get(CallRow, call_id)
        return _to_call(row) if row is not None and row.user_id == user_id else None

    def get_by_approval(self, approval_id: str) -> Call | None:
        row = self._s.scalar(select(CallRow).where(CallRow.approval_id == approval_id))
        return _to_call(row) if row is not None else None

    def active(self, user_id: str) -> Call | None:
        row = self._s.scalar(
            select(CallRow).where(
                CallRow.user_id == user_id, CallRow.status.in_(_ACTIVE_CALL_STATUSES)
            )
        )
        return _to_call(row) if row is not None else None

    def count_placed(self, user_id: str, start: datetime, end: datetime) -> int:
        return int(
            self._s.scalar(
                select(func.count())
                .select_from(CallRow)
                .where(CallRow.user_id == user_id, CallRow.placed_at >= start)
                .where(CallRow.placed_at < end)
            )
            or 0
        )

    def claim(self, call_id: str, now: datetime) -> bool:
        try:
            return self._move(call_id, CallStatus.DIALING, placed_at=now)
        except IntegrityError as exc:  # 바꾸는 칸 중 유일 색인은 한 통 색인뿐
            raise ActiveCallConflictError() from exc

    def block(self, call_id: str) -> bool:
        return self._move(call_id, CallStatus.BLOCKED)

    def deny(self, call_id: str) -> bool:
        return self._move(call_id, CallStatus.DENIED)

    def set_placed(self, call_id: str, ref: str, now: datetime) -> None:
        # UPDATE 한 번 (spec 6.2의 3): 그 사이 끊겼으면(ENDED) 상태는 그대로 둔다 (10.4 #6)
        dialing = CallStatus.DIALING.value
        self._s.execute(
            update(CallRow)
            .where(CallRow.id == call_id)
            .values(
                provider_ref=ref,
                started_at=func.coalesce(CallRow.started_at, now),
                status=case(
                    (CallRow.status == dialing, CallStatus.IN_PROGRESS.value),
                    else_=CallRow.status,
                ),
            )
            .execution_options(synchronize_session=False)
        )

    def end(
        self,
        call_id: str,
        reason: CallEndReason,
        now: datetime,
        from_status: CallStatus | None = None,
    ) -> bool:
        allowed = _ACTIVE_CALL_STATUSES if from_status is None else (from_status.value,)
        result = self._s.execute(
            update(CallRow)
            .where(CallRow.id == call_id, CallRow.status.in_(allowed))
            .values(status=CallStatus.ENDED.value, end_reason=reason.value, ended_at=now)
            .execution_options(synchronize_session=False)
        )
        return result.rowcount == 1

    def take_over(self, call_id: str, now: datetime) -> bool:
        before = (CallStatus.DIALING.value, CallStatus.IN_PROGRESS.value)
        result = self._s.execute(
            update(CallRow)
            .where(CallRow.id == call_id, CallRow.status.in_(before))
            .values(status=CallStatus.TAKEN_OVER.value, taken_over_at=now)
            .execution_options(synchronize_session=False)
        )
        return result.rowcount == 1

    def set_summary(self, call_id: str, summary: str, message_id: str) -> None:
        self._s.execute(
            update(CallRow)
            .where(CallRow.id == call_id)
            .values(summary=summary, summary_message_id=message_id)
            .execution_options(synchronize_session=False)
        )

    def in_progress_all(self, limit: int) -> Sequence[Call]:
        rows = self._s.scalars(
            select(CallRow)
            .where(CallRow.status.in_(_ACTIVE_CALL_STATUSES))
            .order_by(CallRow.placed_at, CallRow.id)
            .limit(limit)
        )
        return [_to_call(r) for r in rows]

    def advance_seq(self, call_id: str, old: int, new: int) -> bool:
        result = self._s.execute(
            update(CallRow)
            .where(
                CallRow.id == call_id,
                CallRow.event_seq == old,
                CallRow.status == CallStatus.IN_PROGRESS.value,
            )
            .values(event_seq=new)
            .execution_options(synchronize_session=False)
        )
        return result.rowcount == 1

    def next_line_seq(self, call_id: str) -> int:
        last = self._s.scalar(
            select(func.max(CallLineRow.seq)).where(CallLineRow.call_id == call_id)
        )
        return int(last or 0) + 1

    def add_lines(self, lines: Sequence[CallLine]) -> None:
        for line in lines:
            self._s.add(
                CallLineRow(
                    call_id=line.call_id,
                    seq=line.seq,
                    speaker=line.speaker.value,
                    text=line.text,
                    at=line.at,
                    needs_user_check=line.needs_user_check,
                )
            )
        self._s.flush()

    def lines(self, call_id: str, after_seq: int) -> Sequence[CallLine]:
        rows = self._s.scalars(
            select(CallLineRow)
            .where(CallLineRow.call_id == call_id, CallLineRow.seq > after_seq)
            .order_by(CallLineRow.seq)
        )
        return [
            CallLine(r.call_id, r.seq, CallSpeaker(r.speaker), r.text, r.at, r.needs_user_check)
            for r in rows
        ]

    def list_placed(
        self, user_id: str, limit: int, before: tuple[datetime, str] | None
    ) -> Sequence[Call]:
        stmt = select(CallRow).where(CallRow.user_id == user_id, CallRow.placed_at.is_not(None))
        if before is not None:
            at, cid = before
            stmt = stmt.where(
                or_(CallRow.placed_at < at, and_(CallRow.placed_at == at, CallRow.id < cid))
            )
        rows = self._s.scalars(
            stmt.order_by(CallRow.placed_at.desc(), CallRow.id.desc()).limit(limit)
        )
        return [_to_call(r) for r in rows]

    def log_access(self, log_id: str, user_id: str, call_id: str, now: datetime) -> None:
        self._s.add(CallAccessLogRow(id=log_id, user_id=user_id, call_id=call_id, viewed_at=now))
        self._s.flush()

    def purge_content(self, before: datetime, now: datetime, limit: int) -> Sequence[Call]:
        rows = list(
            self._s.scalars(
                select(CallRow)
                .where(
                    CallRow.status == CallStatus.ENDED.value,
                    CallRow.ended_at < before,
                    CallRow.content_deleted_at.is_(None),
                )
                .order_by(CallRow.ended_at, CallRow.id)
                .limit(limit)
            )
        )
        done: list[Call] = []
        for row in rows:
            call = _to_call(row)
            won = self._s.execute(
                update(CallRow)
                .where(CallRow.id == call.id, CallRow.content_deleted_at.is_(None))
                .values(summary=None, share="[]", content_deleted_at=now)
                .execution_options(synchronize_session=False)
            )
            if won.rowcount == 1:  # 다른 파드가 먼저 지웠으면 0행
                self._s.execute(delete(CallLineRow).where(CallLineRow.call_id == call.id))
                done.append(call)
        return done

    def delete_unplaced(self, before: datetime, limit: int) -> int:
        unplaced = (CallStatus.REQUESTED.value, CallStatus.DENIED.value, CallStatus.BLOCKED.value)
        ids = list(
            self._s.scalars(
                select(CallRow.id)
                .where(CallRow.status.in_(unplaced), CallRow.created_at < before)
                .order_by(CallRow.created_at, CallRow.id)
                .limit(limit)
            )
        )
        if not ids:
            return 0
        result = self._s.execute(
            delete(CallRow)
            .where(CallRow.id.in_(ids), CallRow.status.in_(unplaced))
            .execution_options(synchronize_session=False)
        )
        return int(result.rowcount)

    def _move(self, call_id: str, to: CallStatus, **values: object) -> bool:
        """`REQUESTED`일 때만 바꾸는 조건부 UPDATE. 영향 1행이면 True."""
        result = self._s.execute(
            update(CallRow)
            .where(CallRow.id == call_id, CallRow.status == CallStatus.REQUESTED.value)
            .values(status=to.value, **values)
            .execution_options(synchronize_session=False)
        )
        return result.rowcount == 1


def _to_push(row: PushSubscriptionRow) -> PushSubscription:
    return PushSubscription(
        id=row.id,
        user_id=row.user_id,
        endpoint=row.endpoint,
        p256dh=row.p256dh,
        auth=row.auth,
        created_at=row.created_at,
    )


class SqlPushSubscriptionRepository:
    """푸시 등록 (KAN-54 spec 9.3)."""

    def __init__(self, session: Session) -> None:
        self._s = session

    def by_endpoint(self, endpoint: str) -> PushSubscription | None:
        row = self._s.scalar(
            select(PushSubscriptionRow).where(PushSubscriptionRow.endpoint == endpoint)
        )
        return _to_push(row) if row is not None else None

    def list(self, user_id: str) -> Sequence[PushSubscription]:
        rows = self._s.scalars(
            select(PushSubscriptionRow)
            .where(PushSubscriptionRow.user_id == user_id)
            .order_by(PushSubscriptionRow.created_at.asc(), PushSubscriptionRow.id.asc())
        )
        return [_to_push(r) for r in rows]

    def lock_user(self, user_id: str) -> None:
        """PostgreSQL: 그 사용자의 등록 행을 `FOR UPDATE`로 잠근다(같은 사용자의 등록이 차례로).

        행이 없으면 잠글 것이 없다(W-24). SQLite는 쓰기 트랜잭션이 이미 DB 전체를 잠가 둔다.
        """
        if self._s.get_bind().dialect.name != "postgresql":
            return
        self._s.execute(
            select(PushSubscriptionRow.id)
            .where(PushSubscriptionRow.user_id == user_id)
            .with_for_update()
        ).all()

    def add(self, sub: PushSubscription) -> None:
        self._s.add(
            PushSubscriptionRow(
                id=sub.id,
                user_id=sub.user_id,
                endpoint=sub.endpoint,
                p256dh=sub.p256dh,
                auth=sub.auth,
                created_at=sub.created_at,
            )
        )
        try:
            self._s.flush()
        except IntegrityError as exc:
            raise PushEndpointTakenError() from exc

    def update_keys(self, subscription_id: str, p256dh: str, auth: str) -> None:
        self._s.execute(
            update(PushSubscriptionRow)
            .where(PushSubscriptionRow.id == subscription_id)
            .values(p256dh=p256dh, auth=auth)
        )

    def delete(self, subscription_id: str, user_id: str) -> bool:
        result = self._s.execute(
            delete(PushSubscriptionRow).where(
                PushSubscriptionRow.id == subscription_id,
                PushSubscriptionRow.user_id == user_id,
            )
        )
        return result.rowcount == 1

    def trim(self, user_id: str, keep: int, protect: str | None = None) -> int:
        newest_first = [PushSubscriptionRow.created_at.desc(), PushSubscriptionRow.id.desc()]
        if protect is not None:  # 방금 넣은 등록은 시각이 같거나 앞서도 남긴다 (R-1)
            newest_first.insert(0, case((PushSubscriptionRow.id == protect, 0), else_=1))
        stale = self._s.scalars(
            select(PushSubscriptionRow.id)
            .where(PushSubscriptionRow.user_id == user_id)
            .order_by(*newest_first)
            .offset(keep)
        ).all()
        if not stale:
            return 0
        result = self._s.execute(
            delete(PushSubscriptionRow).where(PushSubscriptionRow.id.in_(stale))
        )
        return int(result.rowcount or 0)

    def delete_ids(self, ids: Sequence[str]) -> int:
        if not ids:
            return 0
        result = self._s.execute(
            delete(PushSubscriptionRow).where(PushSubscriptionRow.id.in_(list(ids)))
        )
        return int(result.rowcount or 0)


class SqlMorningBriefRepository:
    """아침 브리핑 설정 (KAN-54 spec 9.3). 그날 잡기는 조건부 갱신 하나다(6.1, 9.4)."""

    def __init__(self, session: Session) -> None:
        self._s = session

    def get(self, user_id: str, lock: bool = False) -> MorningBrief | None:
        # save_settings·claim은 SQL 문으로 바꾸므로 같은 세션에서도 늘 다시 읽는다.
        # `FOR UPDATE`는 SQLite에서 SQL에 나오지 않는다(쓰기 트랜잭션이 이미 BEGIN IMMEDIATE)
        row = self._s.get(
            MorningBriefRow, user_id, populate_existing=True, with_for_update=True if lock else None
        )
        if row is None:
            return None
        return MorningBrief(
            user_id=row.user_id,
            enabled=row.enabled,
            minute=row.minute,
            last_date=row.last_date,
            last_result=BriefResult(row.last_result) if row.last_result is not None else None,
        )

    def save_settings(self, user_id: str, enabled: bool, minute: int, at: datetime) -> None:
        """`INSERT … ON CONFLICT (user_id) DO UPDATE`. 처음 저장 둘이 겹쳐도 한 줄, 나중 값(9.4).

        `last_date`·`last_result`는 넣을 때만 NULL이고 바꾸지 않는다(확인 작업이 쓴 값을 덮지 않게).
        """
        insert = pg_insert if self._s.get_bind().dialect.name == "postgresql" else sqlite_insert
        stmt = insert(MorningBriefRow).values(
            user_id=user_id, enabled=enabled, minute=minute, updated_at=at
        )
        excluded = stmt.excluded
        self._s.execute(
            stmt.on_conflict_do_update(
                index_elements=[MorningBriefRow.user_id],
                set_={
                    "enabled": excluded.enabled,
                    "minute": excluded.minute,
                    "updated_at": excluded.updated_at,
                },
            )
        )

    def candidates(self, today: date, now_minute: int, limit: int) -> Sequence[BriefCandidate]:
        rows = self._s.execute(
            select(MorningBriefRow.user_id, MorningBriefRow.minute)
            .where(MorningBriefRow.enabled, MorningBriefRow.minute <= now_minute, _not_done(today))
            .order_by(MorningBriefRow.minute.asc(), MorningBriefRow.user_id.asc())
            .limit(limit)
        )
        return [BriefCandidate(user_id, minute) for user_id, minute in rows]

    def claim(self, user_id: str, today: date, minute: int, result: BriefResult) -> bool:
        res = self._s.execute(
            update(MorningBriefRow)
            .where(
                MorningBriefRow.user_id == user_id,
                MorningBriefRow.enabled,
                MorningBriefRow.minute == minute,
                _not_done(today),
            )
            .values(last_date=today, last_result=result.value)
            .execution_options(synchronize_session=False)
        )
        return res.rowcount == 1


def _not_done(today: date) -> ColumnElement[bool]:
    """오늘(한국 날짜) 아직 처리하지 않은 줄."""
    return or_(MorningBriefRow.last_date.is_(None), MorningBriefRow.last_date < today)


class SqlUnitOfWork:
    def __init__(self, session_factory: sessionmaker[Session], write: bool = False) -> None:
        self._factory = session_factory
        self._write = write

    def __enter__(self) -> SqlUnitOfWork:
        self.session = self._factory()
        if self._write:
            # SQLite: BEGIN IMMEDIATE로 바로 시작한다. PostgreSQL은 이 옵션을 쓰지 않는다.
            self.session.connection(execution_options={WRITE_OPTION: True})
        self.conversations = SqlConversationRepository(self.session)
        self.messages = SqlMessageRepository(self.session)
        self.todos = SqlTodoRepository(self.session)
        self.send_leases = SqlSendLeaseRepository(self.session)
        self.activities = SqlActivityRepository(self.session)
        self.approvals = SqlApprovalRepository(self.session)
        self.activity_reads = SqlActivityReadRepository(self.session)
        self.reminders = SqlReminderRepository(self.session)
        self.calls = SqlCallRepository(self.session)
        self.push_subscriptions = SqlPushSubscriptionRepository(self.session)
        self.morning_briefs = SqlMorningBriefRepository(self.session)
        return self

    def __exit__(self, *exc: object) -> None:
        # commit()을 부르지 않고 나가면 모두 되돌린다 (spec 5.3 롤백 규칙).
        self.session.rollback()
        self.session.close()

    def commit(self) -> None:
        self.session.commit()

    def rollback(self) -> None:
        self.session.rollback()


class SqlUnitOfWorkFactory:
    def __init__(self, engine: Engine) -> None:
        self._factory = sessionmaker(bind=engine, expire_on_commit=False)

    def __call__(self, write: bool = False) -> SqlUnitOfWork:
        return SqlUnitOfWork(self._factory, write)
