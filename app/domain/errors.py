"""도메인 에러 (spec 4.1). HTTP 어댑터가 code와 http_status로 응답을 만든다."""


class DomainError(Exception):
    code = "INTERNAL_ERROR"
    http_status = 500
    default_message = "요청을 처리하지 못했어요."

    def __init__(self, message: str | None = None) -> None:
        self.message = message or self.default_message
        super().__init__(self.message)


class UnauthorizedError(DomainError):
    code = "UNAUTHORIZED"
    http_status = 401
    default_message = "사용자 식별 헤더가 없거나 형식이 맞지 않아요."


class InvalidRequestError(DomainError):
    code = "INVALID_REQUEST"
    http_status = 400
    default_message = "요청 형식이 맞지 않아요."


class ConversationNotFoundError(DomainError):
    code = "CONVERSATION_NOT_FOUND"
    http_status = 404
    default_message = "대화를 찾을 수 없어요."


class TodoNotFoundError(DomainError):
    code = "TODO_NOT_FOUND"
    http_status = 404
    default_message = "할 일을 찾을 수 없어요."


class DailyLimitExceededError(DomainError):
    code = "DAILY_LIMIT_EXCEEDED"
    http_status = 429
    default_message = "오늘 보낼 수 있는 메시지를 모두 썼어요. 내일 다시 시도해 주세요."


class LlmUnavailableError(DomainError):
    code = "LLM_UNAVAILABLE"
    http_status = 503
    default_message = "지금은 답변을 만들 수 없어요. 잠시 후 다시 시도해 주세요."


class SendInProgressError(DomainError):
    """같은 사용자가 앞 메시지의 답을 기다리는 중에 또 보냄 (POL-39, KAN-23 spec 4.1)."""

    code = "SEND_IN_PROGRESS"
    http_status = 409
    default_message = "앞 메시지에 답하는 중이에요. 답이 온 뒤 다시 보내 주세요."


class ApprovalNotFoundError(DomainError):
    """승인 요청이 없거나 다른 사용자의 것 (POL-43, KAN-36 spec 5.4)."""

    code = "APPROVAL_NOT_FOUND"
    http_status = 404
    default_message = "승인 요청을 찾을 수 없어요."


class ApprovalAlreadyDecidedError(DomainError):
    """이미 결정했거나 만료된 승인 요청 (POL-43, KAN-36 spec 5.4)."""

    code = "APPROVAL_ALREADY_DECIDED"
    http_status = 409
    default_message = "이미 처리했거나 시간이 지난 승인 요청이에요."


class CallRejectedError(InvalidRequestError):
    """통화 요청 검사 실패 (KAN-56 spec 3.4). HTTP 에러가 아니라 도구 결과 코드로 쓴다."""

    def __init__(self, tool_code: str, message: str) -> None:
        self.tool_code = tool_code
        super().__init__(message)


class PushUnavailableError(DomainError):
    """서버에 푸시 키가 없는데 등록함 (POL-66, KAN-54 spec 4.5)."""

    code = "PUSH_UNAVAILABLE"
    http_status = 409
    default_message = "이 서버는 앱 밖 알림을 보낼 수 없어요."


class PushSubscriptionNotFoundError(DomainError):
    """푸시 등록이 없거나 다른 사용자의 것 (POL-66, KAN-54 spec 4.5). 존재를 알리지 않는다."""

    code = "PUSH_SUBSCRIPTION_NOT_FOUND"
    http_status = 404
    default_message = "알림 등록을 찾을 수 없어요."


class CallNotFoundError(DomainError):
    """통화가 없거나 남의 것이거나 걸기 시작하지 않음 (KAN-56 spec 5.4~5.7). 있음을 알리지 않음."""

    code = "CALL_NOT_FOUND"
    http_status = 404
    default_message = "통화 기록을 찾을 수 없어요."


class CallAlreadyEndedError(DomainError):
    """끝난 통화를 끊거나 받음 (KAN-56 spec 5.5·5.6)."""

    code = "CALL_ALREADY_ENDED"
    http_status = 409
    default_message = "이미 끝난 통화예요."


class CallControlFailedError(DomainError):
    """통화 포트의 끊기·이어받기 실패 (KAN-56 spec 5.5·5.6). 상태는 그대로라 다시 누를 수 있다."""

    code = "CALL_CONTROL_FAILED"
    http_status = 503
    default_message = "통화를 제어하지 못했어요. 잠시 뒤 다시 눌러 주세요."
