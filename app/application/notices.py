"""승인 결정 알림 문구 (KAN-36 spec 4.7, POL-44).

알림 메시지(`role = notice`)는 서비스가 만든다. LLM 맥락에는 넣지 않는다(SQ-1).
도구의 사람용 이름 표는 화면(`static/messages.js`의 `TOOL_LABELS`)에도 같은 표가 있다(SQ-3).
`tests/unit/test_tool_labels.py`가 두 표를 대조하니 한쪽을 고치면 다른 쪽도 고친다.
"""

from __future__ import annotations

from datetime import datetime

from app.application.briefing_service import Briefing, BriefingGroup
from app.application.harness.activity import RESULT_OK, RESULT_TARGET_MISSING
from app.application.ports import PushMessage
from app.application.time_utils import KST

TOOL_LABELS: dict[str, str] = {
    "add_todo": "할 일 추가",
    "list_todos": "할 일 목록 보기",
    "complete_todo": "할 일 완료",
    "update_todo": "할 일 고치기",
    "delete_todo": "할 일 지우기",
    "get_briefing": "오늘 브리핑 보기",
    "list_upcoming": "다가오는 일 보기",
    "request_call": "전화 걸기",  # KAN-56 spec 9.9 (12b)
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


# ---- 푸시 글 (KAN-54 spec 5.3, POL-66, W-9). 본문은 할 일 제목만 ----

PUSH_REMINDER_TITLE = "AI 비서 알림"
PUSH_REMINDER_LATE_TITLE = "AI 비서 늦은 알림"


def reminder_push(todo_id: str, title: str, conversation_id: str, late: bool) -> PushMessage:
    heading = PUSH_REMINDER_LATE_TITLE if late else PUSH_REMINDER_TITLE
    return PushMessage("reminder", heading, title, conversation_id, f"reminder-{todo_id}")


# ---- 아침 브리핑 (KAN-54 spec 6.3·5.3, POL-30·67, W-14). 규칙 문장, LLM 없음 ----

PUSH_BRIEF_TITLE = "AI 비서 아침 브리핑"


def _brief_line(label: str, group: BriefingGroup) -> str:
    """`기한 지남 {n}개: 제목, 제목 외 {more}개`. 0개면 쌍점과 제목 없이."""
    if group.count == 0:
        return f"{label} 0개"
    titles = ", ".join(t.title for t in group.items)
    more = f" 외 {group.more}개" if group.more > 0 else ""
    return f"{label} {group.count}개: {titles}{more}"


def brief_total(b: Briefing) -> int:
    return b.overdue.count + b.due_today.count + b.rest_count


def morning_brief(b: Briefing) -> str:
    """아침 브리핑 메시지 (spec 6.3). 묶음 셋의 개수는 늘 보인다. 늦게 보내도 표시 없음(W-14)."""
    return "\n".join(
        [
            f"아침 브리핑: 오늘 할 일 {brief_total(b)}개",
            _brief_line("기한 지남", b.overdue),
            _brief_line("오늘 마감", b.due_today),
            f"남은 일 {b.rest_count}개",
        ]
    )


def brief_push(b: Briefing, conversation_id: str) -> PushMessage:
    """브리핑 푸시 글 (spec 5.3, AC25-7). 본문은 개수만, 할 일 제목은 넣지 않는다."""
    body = (
        f"오늘 할 일 {brief_total(b)}개: 기한 지남 {b.overdue.count}, "
        f"오늘 마감 {b.due_today.count}, 남은 일 {b.rest_count}"
    )
    return PushMessage("brief", PUSH_BRIEF_TITLE, body, conversation_id, f"brief-{b.today}")


# ---- 통화 (KAN-56 spec 6.7, 고정 문장) ----

CALL_BLOCKED_REASONS: dict[str, str] = {
    "CALLING_DISABLED": "지금은 통화 기능이 꺼져 있어 걸지 않았어요",
    "CALL_IN_PROGRESS": "진행 중인 통화가 있어 걸지 않았어요",
    "CALL_DAILY_LIMIT": "오늘 통화 5통을 모두 써서 걸지 않았어요",
    "CALL_OUTSIDE_HOURS": "통화 가능 시간(오전 9시~오후 8시)이 아니라 걸지 않았어요",
}
CALL_BLOCKED_OTHER = "걸 수 없는 통화라 걸지 않았어요"  # 번호·용도 코드


def call_placed(callee_name: str) -> str:
    return f"연습 통화를 걸었어요: {callee_name}"


def call_denied(callee_name: str) -> str:
    return f"통화 요청을 거부했어요: {callee_name}"


def call_blocked(result_code: str, callee_name: str) -> str:
    """승인 때 다시 검사에 걸려 걸지 않은 통화 (spec 6.7)."""
    return f"{CALL_BLOCKED_REASONS.get(result_code, CALL_BLOCKED_OTHER)}: {callee_name}"


# 용건 이름과 끝난 까닭 문장 (spec 9.8, 요약 `결과:`와 같음). 화면 표는 12a가 맞춘다
CALL_PURPOSE_NAMES: dict[str, str] = {
    "INQUIRY": "문의",
    "RESERVATION": "예약",
    "CONFIRMATION": "확인",
}
CALL_END_RESULTS: dict[str, str] = {
    "COMPLETED": "통화를 마쳤어요.",
    "CALLEE_DECLINED_AI": "상대가 AI와 통화하지 않기를 원해 끊었어요.",
    "TIME_LIMIT": "5분이 되어 끊었어요.",
    "HUNG_UP": "사용자가 끊었어요.",
    "PLACE_FAILED": "연습 통화를 걸지 못했어요.",
    "DIAL_TIMEOUT": "연결되지 않아 끊었어요.",
    "POLICY_STOP": "안전 규칙에 맞지 않아 끊었어요.",
    "DISABLED": "통화 기능이 꺼져 끊었어요.",
    "ADAPTER_ERROR": "통화 연결에 문제가 생겨 끊었어요.",
}
# 서비스가 더하는 받아쓰기 줄 (spec 6.3, 고정 문장)
CALL_LINE_DISABLED = "통화 기능이 꺼져 통화를 마칠게요. 감사합니다."
CALL_LINE_POLICY_STOP = "안전 규칙에 맞지 않아 통화를 끊었어요."
CALL_LINE_TIME_LIMIT = "통화 시간 5분이 다 되어 이만 끊을게요. 감사합니다."
CALL_LINE_TIME_LIMIT_TAKEN_OVER = "통화 시간 5분이 다 되어 연습 통화를 마쳤어요."
CALL_LINE_TAKEN_OVER = "사용자가 통화를 받았어요(연습 통화라 실제로 연결되지는 않아요)."  # spec 5.6
CALL_SUMMARY_DELETED = (
    "통화 요약은 30일이 지나 지웠어요."  # 30일 지우기 뒤 요약 알림 본문 (spec 6.6)
)
CALL_ANSWER_MAX = 200
CALL_CHECKS_MAX = 3


def call_summary(
    callee_name: str,
    purpose: str,
    end_reason: str,
    answer: str | None = None,
    checks: tuple[str, ...] = (),
) -> str:
    """통화 요약 (spec 6.4 고정 꼴). 끝난 통화의 알림 메시지 본문이다. 서버 로그에 남기지 않는다."""
    return "\n".join(
        [
            f"[연습 통화] {callee_name} · {CALL_PURPOSE_NAMES.get(purpose, purpose)}",
            f"결과: {CALL_END_RESULTS[end_reason]}",
            f"상대 답: {(answer or '없음')[:CALL_ANSWER_MAX]}",
            f"사용자 확인 필요: {' / '.join(checks[:CALL_CHECKS_MAX]) or '없음'}",
        ]
    )
