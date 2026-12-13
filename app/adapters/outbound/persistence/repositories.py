"""SQLAlchemy 저장소와 UnitOfWork (spec 8장)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from sqlalchemy import Engine, create_engine, delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.adapters.outbound.persistence.orm import (
    ConversationRow,
    MessageRow,
    SendLeaseRow,
    TodoRow,
)
from app.application.ports import SeqConflictError
from app.domain.models import Conversation, Message, Role, Todo, TodoStatus


def build_engine(database_url: str) -> Engine:
    if database_url in ("sqlite://", "sqlite:///:memory:"):
        return create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
    if database_url.startswith("sqlite:///"):
        path = Path(database_url.removeprefix("sqlite:///"))
        path.parent.mkdir(parents=True, exist_ok=True)
        return create_engine(database_url, connect_args={"check_same_thread": False})
    return create_engine(database_url)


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
    )


def _to_todo(row: TodoRow) -> Todo:
    return Todo(
        id=row.id,
        user_id=row.user_id,
        title=row.title,
        status=TodoStatus(row.status),
        due_date=row.due_date,
        created_at=row.created_at,
        completed_at=row.completed_at,
    )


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

    def list_recent(self, conversation_id: str, limit: int) -> Sequence[Message]:
        rows = list(
            self._s.scalars(
                select(MessageRow)
                .where(MessageRow.conversation_id == conversation_id)
                .order_by(MessageRow.seq.desc())
                .limit(limit)
            )
        )
        rows.reverse()
        return [_to_message(r) for r in rows]

    def next_seq(self, conversation_id: str) -> int:
        current = self._s.scalar(
            select(func.max(MessageRow.seq)).where(MessageRow.conversation_id == conversation_id)
        )
        return (current or 0) + 1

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
            )
        )
        self._s.flush()

    def get(self, todo_id: str, user_id: str) -> Todo | None:
        row = self._s.scalar(
            select(TodoRow).where(TodoRow.id == todo_id, TodoRow.user_id == user_id)
        )
        return _to_todo(row) if row else None

    def list(self, user_id: str, status: TodoStatus | None) -> Sequence[Todo]:
        stmt = select(TodoRow).where(TodoRow.user_id == user_id)
        if status is not None:
            stmt = stmt.where(TodoRow.status == status.value)
        rows = self._s.scalars(stmt.order_by(TodoRow.created_at.asc(), TodoRow.id.asc()))
        return [_to_todo(r) for r in rows]

    def save(self, todo: Todo) -> None:
        row = self._s.get(TodoRow, todo.id)
        if row is None:
            return
        row.title = todo.title
        row.status = todo.status.value
        row.due_date = todo.due_date
        row.completed_at = todo.completed_at
        self._s.flush()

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


class SqlUnitOfWork:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._factory = session_factory

    def __enter__(self) -> SqlUnitOfWork:
        self.session = self._factory()
        self.conversations = SqlConversationRepository(self.session)
        self.messages = SqlMessageRepository(self.session)
        self.todos = SqlTodoRepository(self.session)
        self.send_leases = SqlSendLeaseRepository(self.session)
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

    def __call__(self) -> SqlUnitOfWork:
        return SqlUnitOfWork(self._factory)
