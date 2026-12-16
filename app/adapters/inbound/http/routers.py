"""HTTP 라우터 (spec 4장)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Request, Response, status
from fastapi.responses import StreamingResponse

from app.adapters.inbound.http.deps import ContainerDep, UserId
from app.adapters.inbound.http.schemas import (
    ActivityOut,
    ActivityPageOut,
    ApprovalListOut,
    ApprovalOut,
    BriefingOut,
    CallDetailOut,
    CallItemOut,
    CallPageOut,
    ConversationOut,
    ConversationPageOut,
    CreateConversationIn,
    DecisionIn,
    DecisionOut,
    ErrorOut,
    IdeaListOut,
    IdeaOut,
    MessageListOut,
    MessageOut,
    MorningBriefIn,
    MorningBriefOut,
    PushStatusOut,
    PushSubscriptionIn,
    PushSubscriptionOut,
    RemindersOut,
    SendMessageIn,
    SendMessageOut,
    TodoListOut,
    TodoOut,
    UpcomingOut,
    UpdateTodoIn,
)
from app.adapters.inbound.http.streaming import open_stream
from app.application.todo_service import UNSET, parse_status
from app.domain.errors import InvalidRequestError

health_router = APIRouter()
v1 = APIRouter(prefix="/v1", responses={401: {"model": ErrorOut}, 400: {"model": ErrorOut}})


@health_router.get("/health")
def health(c: ContainerDep) -> dict[str, str]:
    # 연습 모드 표시 (KAN-46 spec 4.8, AC18-3). 모델 이름·설정은 넣지 않는다 (W-14)
    return {"status": "ok", "llm_mode": c.llm_mode}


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


@v1.post(
    "/conversations/{conversation_id}/messages/stream",
    response_class=StreamingResponse,
    responses={404: {"model": ErrorOut}, 409: {"model": ErrorOut}, 429: {"model": ErrorOut}},
)
async def send_message_stream(
    request: Request,
    user_id: UserId,
    c: ContainerDep,
    conversation_id: str,
    body: SendMessageIn,
) -> StreamingResponse:
    """스트리밍 전송 (KAN-50, KAN-46 spec 6장). 준비 단계 오류는 JSON 에러, 성공은 200 SSE."""
    request.state.content_length = len(body.content)
    runner = request.app.state.stream_runner
    limit_s = c.settings.send_lease_seconds  # 안전 상한 (W-13)
    return await open_stream(runner, c.chat, user_id, conversation_id, body.content, limit_s)


@v1.get("/todos", response_model=TodoListOut)
def list_todos(
    user_id: UserId,
    c: ContainerDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
) -> TodoListOut:
    todo_status = parse_status(status_filter)  # 잘못된 값은 INVALID_REQUEST(400)의 하위 예외
    with c.uow_factory() as uow:
        items = c.todo_service.list(uow, user_id, todo_status)
    return TodoListOut(items=[TodoOut.of(t) for t in items])


@v1.get("/todos/briefing", response_model=BriefingOut)
def get_briefing(user_id: UserId, c: ContainerDep) -> BriefingOut:
    """오늘 브리핑 (KAN-28 spec 5장, POL-30). 읽기만 하고 하루 메시지 한도와 무관(POL-16)."""
    with c.uow_factory() as uow:
        return BriefingOut.of(c.briefing_service.briefing(uow, user_id))


@v1.get("/todos/upcoming", response_model=UpcomingOut)
def list_upcoming(user_id: UserId, c: ContainerDep) -> UpcomingOut:
    """다가오는 일 (KAN-28 spec 5장, POL-32). 결과 상한 없음(W-7)."""
    with c.uow_factory() as uow:
        return UpcomingOut.of(c.briefing_service.upcoming(uow, user_id))


@v1.patch("/todos/{todo_id}", response_model=TodoOut, responses={404: {"model": ErrorOut}})
def update_todo(user_id: UserId, c: ContainerDep, todo_id: str, body: UpdateTodoIn) -> TodoOut:
    """제목·기한·알림 시각 수정 (KAN-13 spec 5장, POL-25·50, KAN-47 spec 5.2). 하루 한도와 무관.

    반복은 받지 않는다(KAN-28 spec 5장, Q-12). 반복 할 일의 기한은 서비스가 규칙과 맞춰 본다.
    API로 정한 알림은 대화가 없다(보낼 때 가장 최근 대화, KAN-47 spec 6.3).
    """
    sent = body.model_fields_set
    with c.uow_factory(write=True) as uow:
        todo = c.todo_service.update(
            uow,
            user_id,
            todo_id,
            title=body.title if "title" in sent else UNSET,
            due_date=body.due_date if "due_date" in sent else UNSET,
            remind_at=body.remind_at if "remind_at" in sent else UNSET,
        )
        uow.commit()
    return TodoOut.of(todo)


@v1.delete(
    "/todos/{todo_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses={404: {"model": ErrorOut}},
)
def delete_todo(user_id: UserId, c: ContainerDep, todo_id: str) -> Response:
    """영구 삭제 (KAN-13 spec 5장, POL-26)."""
    with c.uow_factory(write=True) as uow:
        c.todo_service.delete(uow, user_id, todo_id)
        uow.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@v1.get("/ideas", response_model=IdeaListOut)
def list_ideas(user_id: UserId, c: ContainerDep) -> IdeaListOut:
    """해볼 만한 일 3개 (KAN-47 spec 5.4, POL-53). 읽기만 하고 LLM을 부르지 않으며 한도와 무관."""
    with c.uow_factory() as uow:
        return IdeaListOut(items=[IdeaOut.of(i) for i in c.ideas.suggest(uow, user_id)])


@v1.get("/activities", response_model=ActivityPageOut)
def list_activities(
    user_id: UserId,
    c: ContainerDep,
    limit: Annotated[int, Query()] = 20,
    cursor: Annotated[str | None, Query()] = None,
) -> ActivityPageOut:
    """활동 기록 조회 (KAN-42 spec 4장, POL-41). 읽기만 하고 하루 메시지 한도와 무관 (AC15-5)."""
    page = c.activities.list(user_id, limit, cursor)
    return ActivityPageOut(
        items=[ActivityOut.of(x) for x in page.items], next_cursor=page.next_cursor
    )


@v1.get("/reminders", response_model=RemindersOut)
def list_reminders(
    user_id: UserId, c: ContainerDep, since: Annotated[str | None, Query()] = None
) -> RemindersOut:
    """다가오는 알림과 새로 보낸·놓친 알림 (KAN-47 spec 5.3). 읽기만, 하루 메시지 한도와 무관."""
    return RemindersOut.of(c.reminders.overview(user_id, since))


@v1.get("/approvals", response_model=ApprovalListOut)
def list_approvals(
    user_id: UserId,
    c: ContainerDep,
    status_filter: Annotated[str, Query(alias="status")] = "PENDING",
) -> ApprovalListOut:
    """결정 전 승인 요청 (KAN-36 spec 5.1, POL-43). 하루 메시지 한도와 무관.

    시간이 지난 요청을 먼저 EXPIRED로 바꾼다(W-3). 최대 20개라 페이지가 없다.
    """
    if status_filter != "PENDING":
        raise InvalidRequestError("status는 PENDING만 쓸 수 있어요.")
    items = c.approvals.list_pending(user_id)
    calls = c.calls.views(user_id, items)  # 통화 승인의 call 칸 (KAN-56 spec 5.1)
    return ApprovalListOut(items=[ApprovalOut.of(a, calls.get(a.id)) for a in items])


@v1.post(
    "/approvals/{approval_id}/decision",
    response_model=DecisionOut,
    responses={404: {"model": ErrorOut}, 409: {"model": ErrorOut}, 503: {"model": ErrorOut}},
)
def decide_approval(
    user_id: UserId, c: ContainerDep, approval_id: str, body: DecisionIn
) -> DecisionOut:
    """승인 결정 (KAN-36 spec 5.2, POL-43·44). LLM을 부르지 않고 하루 메시지 한도와 무관.

    통화 승인이면 결정 뒤(걸기까지 끝난 뒤) 통화 칸을 다시 읽어 붙인다 (KAN-56 spec 5.2).
    """
    result = c.approvals.decide(user_id, approval_id, body.choice)
    calls = c.calls.views(user_id, [result.approval])
    return DecisionOut.of(result, calls.get(result.approval.id))


_CALL_ERRORS: dict[int | str, dict[str, object]] = {
    404: {"model": ErrorOut},
    409: {"model": ErrorOut},
    503: {"model": ErrorOut},
}


@v1.get("/calls", response_model=CallPageOut)
def list_calls(
    user_id: UserId,
    c: ContainerDep,
    limit: Annotated[int, Query()] = 20,
    cursor: Annotated[str | None, Query()] = None,
) -> CallPageOut:
    """통화 기록 목록 (KAN-56 spec 5.3). 번호·받아쓰기가 없어 열람 기록을 남기지 않는다(W-10)."""
    return CallPageOut.of(c.calls.list_calls(user_id, limit, cursor))


@v1.get("/calls/{call_id}", response_model=CallDetailOut, responses={404: {"model": ErrorOut}})
def get_call(
    user_id: UserId,
    c: ContainerDep,
    call_id: str,
    after_seq: Annotated[int, Query()] = 0,
) -> CallDetailOut:
    """통화 한 건 (KAN-56 spec 5.4, 폴링). 200마다 열람 기록 한 줄(POL-62, W-11)."""
    return CallDetailOut.of(c.calls.detail(user_id, call_id, after_seq))


@v1.post("/calls/{call_id}/hangup", response_model=CallItemOut, responses=_CALL_ERRORS)
def hang_up_call(user_id: UserId, c: ContainerDep, call_id: str) -> CallItemOut:
    """끊기 (KAN-56 spec 5.5, POL-61). 본문은 무시한다. 하루 메시지 한도·전송 표시와 무관."""
    return CallItemOut.of(c.calls.hang_up(user_id, call_id))


@v1.post("/calls/{call_id}/takeover", response_model=CallItemOut, responses=_CALL_ERRORS)
def take_over_call(user_id: UserId, c: ContainerDep, call_id: str) -> CallItemOut:
    """내가 받기 (KAN-56 spec 5.6, POL-61). 이미 받았으면 그대로 200(W-12)."""
    return CallItemOut.of(c.calls.take_over(user_id, call_id))


@v1.get("/push", response_model=PushStatusOut)
def get_push(user_id: UserId, c: ContainerDep) -> PushStatusOut:
    """앱 밖 알림 있음 여부·공개 키·내 등록 (KAN-54 spec 4.1, POL-66, AC24-5). 한도와 무관."""
    return PushStatusOut.of(c.push_subscriptions.status(user_id))


@v1.post(
    "/push/subscriptions",
    status_code=status.HTTP_201_CREATED,
    response_model=PushSubscriptionOut,
    responses={200: {"model": PushSubscriptionOut}, 409: {"model": ErrorOut}},
)
def register_push(
    user_id: UserId, c: ContainerDep, body: PushSubscriptionIn, response: Response
) -> PushSubscriptionOut:
    """푸시 등록 (KAN-54 spec 4.2, POL-66, AC24-1·AC24-6). 새 등록 201, 같은 주소 다시 200(W-3).

    몸통은 길이로도 로그에 남기지 않는다(spec 12장).
    """
    result = c.push_subscriptions.register(user_id, body.endpoint, body.keys.p256dh, body.keys.auth)
    if not result.created:
        response.status_code = status.HTTP_200_OK
    return PushSubscriptionOut.of(result.subscription)


@v1.delete(
    "/push/subscriptions/{subscription_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses={404: {"model": ErrorOut}},
)
def delete_push(user_id: UserId, c: ContainerDep, subscription_id: str) -> Response:
    """푸시 등록 지우기 (KAN-54 spec 4.3, POL-66, AC24-4). 키가 없어도 지울 수 있다(W-4)."""
    c.push_subscriptions.delete(user_id, subscription_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@v1.get("/morning-brief", response_model=MorningBriefOut)
def get_morning_brief(user_id: UserId, c: ContainerDep) -> MorningBriefOut:
    """아침 브리핑 설정 (KAN-54 spec 4.4, POL-67, AC25-4). 줄이 없으면 꺼짐·08:00, 쓰지 않는다."""
    return MorningBriefOut.of(c.morning_briefs.settings(user_id))


@v1.put("/morning-brief", response_model=MorningBriefOut)
def put_morning_brief(user_id: UserId, c: ContainerDep, body: MorningBriefIn) -> MorningBriefOut:
    """아침 브리핑 켜기·끄기·시각 (KAN-54 spec 4.4·6.4, Q-40, AC25-5). 헤더의 사용자 것만 바꾼다."""
    return MorningBriefOut.of(c.morning_briefs.update(user_id, body.enabled, body.time))
