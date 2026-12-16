"""의존성 조립. 어댑터를 만들어 서비스에 꽂는다."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import Engine

from app.adapters.outbound.clock import SystemClock
from app.adapters.outbound.llm.anthropic_llm import AnthropicLlm, LlmConfigError
from app.adapters.outbound.llm.fake import FakeLlm
from app.adapters.outbound.persistence.migrate import run_migrations
from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory, build_engine
from app.adapters.outbound.push.disabled import DisabledPush
from app.adapters.outbound.push.webpush import PushConfigError, WebPushSender
from app.adapters.outbound.telephony.practice import PracticeTelephony
from app.application.activity_query import ActivityQueryService
from app.application.approval_service import ApprovalService
from app.application.briefing_service import BriefingService
from app.application.call_service import CallService
from app.application.chat_service import ChatService
from app.application.conversation_service import ConversationService
from app.application.harness.activity import ActivityRecorder
from app.application.harness.policy import PolicyGate
from app.application.harness.registry import RegistryExecutor, ToolRegistry
from app.application.ideas import IdeaService
from app.application.morning_brief_service import MorningBriefService
from app.application.ports import Clock, LlmPort, PushPort, UnitOfWorkFactory
from app.application.push_notifier import PushNotifier
from app.application.push_service import PushService
from app.application.reminder_service import ReminderService
from app.application.todo_service import TodoService
from app.application.tools import call_tools, todo_tools
from app.config import Settings


@dataclass
class Container:
    settings: Settings
    engine: Engine
    clock: Clock
    llm: LlmPort
    uow_factory: UnitOfWorkFactory
    conversations: ConversationService
    chat: ChatService
    todo_service: TodoService
    briefing_service: BriefingService
    ideas: IdeaService  # 해볼 만한 일 (KAN-47 spec 7장)
    approvals: ApprovalService
    activities: ActivityQueryService
    reminders: ReminderService
    calls: CallService  # 통화 (KAN-56)
    push: PushPort  # 웹 푸시 (KAN-54 spec 7장)
    push_subscriptions: PushService
    morning_briefs: MorningBriefService  # 아침 브리핑 (KAN-54 spec 6장)
    push_notifier: PushNotifier  # 알림 메시지를 커밋한 뒤 보내기 (KAN-54 spec 5장)
    telephony: PracticeTelephony  # 연습 통화 어댑터 (KAN-56 spec 7.2, POL-65)
    llm_mode: str = "practice"  # "real"이면 실제 모델 (KAN-46 spec 4.8, POL-46)


def build_llm(settings: Settings) -> LlmPort:
    """시작 검사 (KAN-46 spec 4.8, AC18-2). 오류 문장에는 빠진 변수 이름만 넣고 값은 넣지 않는다."""
    if settings.llm_provider == "anthropic":
        required = {
            "ASSISTANT_LLM_MODEL": settings.assistant_llm_model,
            "ANTHROPIC_API_KEY": settings.anthropic_api_key,
        }
        missing = [name for name, value in required.items() if not (value or "").strip()]
        if missing:
            raise LlmConfigError(
                f"LLM_PROVIDER=anthropic에 필요한 설정이 없어요: {', '.join(missing)}"
            )
        return AnthropicLlm(
            model=settings.assistant_llm_model,
            api_key=settings.anthropic_api_key,
            max_tokens=settings.llm_max_tokens,
            effort=settings.llm_effort,
            refusal_fallback=settings.llm_refusal_fallback,
        )
    return FakeLlm()


def build_push(settings: Settings) -> PushPort:
    """키 검사 (KAN-54 spec 7.4, W-5). 앱은 어느 경우에도 뜬다. 로그에는 변수 이름만 넣는다."""
    log = logging.getLogger("app.push")
    values = {
        "WEB_PUSH_VAPID_PUBLIC_KEY": settings.web_push_vapid_public_key,
        "WEB_PUSH_VAPID_PRIVATE_KEY": settings.web_push_vapid_private_key,
        "WEB_PUSH_SUBJECT": settings.web_push_subject,
    }
    missing = [name for name, value in values.items() if value is None]
    if len(missing) == len(values):
        log.info("push disabled reason=not_configured")
        return DisabledPush()
    if missing:
        log.warning("push disabled reason=missing_config missing=%s", ",".join(missing))
        return DisabledPush()
    public, private, subject = (str(v) for v in values.values())
    try:
        sender = WebPushSender(private, public, subject, settings.web_push_timeout_seconds)
    except PushConfigError as exc:
        log.warning("push disabled reason=invalid_config field=%s", exc.field)
        return DisabledPush()
    log.info("push enabled")
    return sender


def build_container(
    settings: Settings,
    llm: LlmPort | None = None,
    clock: Clock | None = None,
    monotonic: Callable[[], float] | None = None,
    push: PushPort | None = None,
) -> Container:
    """monotonic은 LLM 총 마감(spec 5장)을 재는 단조 시계. 테스트는 VirtualMonotonic을 넘긴다.

    push를 안 넘기면 `WEB_PUSH_*` 설정으로 정한다(KAN-54 spec 7.4).
    """
    clock = clock or SystemClock()
    push = push or build_push(settings)
    llm = llm or build_llm(settings)
    engine = build_engine(settings.database_url)
    run_migrations(engine)
    uow_factory = SqlUnitOfWorkFactory(engine)
    todo_service = TodoService(clock, settings.reminder_pending_max)
    briefing_service = BriefingService(clock)
    cap = settings.tool_result_cap
    telephony = PracticeTelephony()
    calls = CallService(uow_factory, clock, settings.calling_enabled, telephony)
    push_notifier = PushNotifier(uow_factory, push)
    registry = ToolRegistry(
        [
            *todo_tools.definitions(todo_service, briefing_service, cap),
            *call_tools.definitions(calls),
        ]
    )
    executor = RegistryExecutor(
        registry,
        PolicyGate(),
        ActivityRecorder(settings.activity_retention_days),
        clock,
        cap,
        pending_max=settings.approval_pending_max,
    )
    return Container(
        settings=settings,
        engine=engine,
        clock=clock,
        llm=llm,
        uow_factory=uow_factory,
        conversations=ConversationService(uow_factory, clock),
        chat=ChatService(
            uow_factory=uow_factory,
            llm=llm,
            tools=executor,
            clock=clock,
            daily_limit=settings.daily_message_limit,
            timeout_s=settings.llm_timeout_seconds,
            monotonic=monotonic or time.monotonic,
            lease_seconds=settings.send_lease_seconds,
            approval_ttl=timedelta(hours=settings.approval_ttl_hours),
            reminder_max=settings.reminder_pending_max,
        ),
        todo_service=todo_service,
        briefing_service=briefing_service,
        ideas=IdeaService(clock),
        approvals=ApprovalService(
            uow_factory, executor, clock, settings.send_lease_seconds, calls=calls
        ),
        activities=ActivityQueryService(uow_factory, clock, settings.activity_retention_days),
        reminders=ReminderService(uow_factory, clock, push_notifier),
        calls=calls,
        push=push,
        push_subscriptions=PushService(uow_factory, clock, push),
        morning_briefs=MorningBriefService(uow_factory, clock, briefing_service, push_notifier),
        push_notifier=push_notifier,
        telephony=telephony,
        llm_mode="real" if isinstance(llm, AnthropicLlm) else "practice",
    )
