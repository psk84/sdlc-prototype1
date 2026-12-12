"""HTTP 라우터 (spec 4장)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Request, status

from app.adapters.inbound.http.deps import ContainerDep, UserId
from app.adapters.inbound.http.schemas import (
    ConversationOut,
    ConversationPageOut,
    CreateConversationIn,
    ErrorOut,
    MessageListOut,
    MessageOut,
    SendMessageIn,
    SendMessageOut,
    TodoListOut,
    TodoOut,
)
from app.application.todo_service import parse_status
from app.domain.errors import InvalidRequestError

health_router = APIRouter()
v1 = APIRouter(prefix="/v1", responses={401: {"model": ErrorOut}, 400: {"model": ErrorOut}})


@health_router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@v1.post("/conversations", status_code=status.HTTP_201_CREATED, response_model=ConversationOut)
def create_conversation(
    user_id: UserId, c: ContainerDep, body: CreateConversationIn | None = None
) -> ConversationOut:
    title = body.title if body else None
    return ConversationOut.of(c.conversations.create(user_id, title))


@v1.get("/conversations", response_model=ConversationPageOut)
def list_conversations(
    user_id: UserId,
    c: ContainerDep,
    limit: Annotated[int, Query()] = 20,
    offset: Annotated[int, Query()] = 0,
) -> ConversationPageOut:
    page = c.conversations.list(user_id, limit, offset)
    return ConversationPageOut(
        items=[ConversationOut.of(x) for x in page.items], next_offset=page.next_offset
    )


@v1.get(
    "/conversations/{conversation_id}/messages",
    response_model=MessageListOut,
    responses={404: {"model": ErrorOut}},
)
def list_messages(user_id: UserId, c: ContainerDep, conversation_id: str) -> MessageListOut:
    items = c.conversations.messages(user_id, conversation_id)
    return MessageListOut(items=[MessageOut.of(m) for m in items])


@v1.post(
    "/conversations/{conversation_id}/messages",
    status_code=status.HTTP_201_CREATED,
    response_model=SendMessageOut,
    responses={404: {"model": ErrorOut}, 429: {"model": ErrorOut}, 503: {"model": ErrorOut}},
)
def send_message(
    request: Request,
    user_id: UserId,
    c: ContainerDep,
    conversation_id: str,
    body: SendMessageIn,
) -> SendMessageOut:
    request.state.content_length = len(body.content)
    result = c.chat.send(user_id, conversation_id, body.content)
    request.state.llm_rounds = result.llm_rounds
    return SendMessageOut(
        user_message=MessageOut.of(result.user_message),
        assistant_message=MessageOut.of(result.assistant_message),
    )


@v1.get("/todos", response_model=TodoListOut)
def list_todos(
    user_id: UserId,
    c: ContainerDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
) -> TodoListOut:
    try:
        todo_status = parse_status(status_filter)
    except InvalidRequestError as exc:
        raise InvalidRequestError(exc.message) from exc
    with c.uow_factory() as uow:
        items = c.todo_service.list(uow, user_id, todo_status)
    return TodoListOut(items=[TodoOut.of(t) for t in items])
