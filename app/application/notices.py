"""승인 결정 알림 문구 (KAN-36 spec 4.7, POL-44).

알림 메시지(`role = notice`)는 서비스가 만든다. LLM 맥락에는 넣지 않는다(SQ-1).
도구의 사람용 이름 표는 화면(`static/messages.js`의 `TOOL_LABELS`)에도 같은 표가 있다(SQ-3).
`tests/unit/test_tool_labels.py`가 두 표를 대조하니 한쪽을 고치면 다른 쪽도 고친다.
"""

from __future__ import annotations

from datetime import datetime

from app.application.harness.activity import RESULT_OK, RESULT_TARGET_MISSING
from app.application.time_utils import KST

TOOL_LABELS: dict[str, str] = {
    "add_todo": "할 일 추가",
    "list_todos": "할 일 목록 보기",
    "complete_todo": "할 일 완료",
    "update_todo": "할 일 고치기",
    "delete_todo": "할 일 지우기",
    "get_briefing": "오늘 브리핑 보기",
    "list_upcoming": "다가오는 일 보기",
}

NO_TITLE = "(제목 없음)"
# 모델이 거절했을 때 저장하는 비서 답변 (POL-47 문장 그대로, KAN-46 spec 5.1)
REFUSAL_REPLY = "이 요청에는 답하기 어려워요. 다른 방식으로 말씀해 주세요."
DELETE_TOOL = "delete_todo"


def tool_label(tool_name: str) -> str:
    return TOOL_LABELS.get(tool_name, tool_name)


def allowed(tool_name: str, title: str | None, result_code: str) -> str:
    """허용한 승인 요청을 실행한 뒤의 알림."""
    name = title or NO_TITLE
    if result_code == RESULT_OK:
        if tool_name == DELETE_TOOL:
            return f'할 일 "{name}"을(를) 지웠어요.'
        return f"승인한 작업을 실행했어요: {tool_label(tool_name)}"
    if result_code == RESULT_TARGET_MISSING:
        return f'할 일 "{name}"이(가) 이미 없어서 실행하지 않았어요.'
    return f"승인한 작업을 실행하지 못했어요: {tool_label(tool_name)}"


def denied(tool_name: str, title: str | None) -> str:
    """거부한 승인 요청의 알림."""
    if tool_name == DELETE_TOOL:
        return f'할 일 "{title or NO_TITLE}" 지우기를 거부했어요.'
    return f"승인 요청을 거부했어요: {tool_label(tool_name)}"


def reminder(title: str, remind_at: datetime, late: bool) -> str:
    """리마인더 메시지 (KAN-47 spec 6.4, POL-51). 늦은 알림은 정한 시각을 한국 시간으로 붙인다."""
    if not late:
        return f"알림: {title}"
    at = remind_at.astimezone(KST)
    return f"늦은 알림: {title} ({at.month}월 {at.day}일 {at:%H:%M} 알림)"
