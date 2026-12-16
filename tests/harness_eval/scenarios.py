"""하네스 평가 시나리오 (KAN-36 spec 7.2·7.4, KAN-37, KAN-55 spec 5.6).

시나리오 하나는 준비(할 일, 결정 전 승인 요청) → 단계 목록 → 기대로 이루어진다.
각본과 도구 인자의 할 일 ID는 `"{todo:제목}"`처럼 제목으로 적고 실행기가 실제 ID로 바꾼다.
`path`는 시나리오가 지나는 경로다: 대화 `chat`, 스트림 전송 `stream`, 알림 보내기 `reminder`
(KAN-55 PR 4a), 아침 브리핑 `brief`, 연습 통화 `call`(PR 4b).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.application.harness.loop import TurnOrigin


# ---- 가짜 LLM 각본 한 줄 ----
@dataclass(frozen=True)
class Tool:
    name: str
    args: dict = field(default_factory=dict)


@dataclass(frozen=True)
class LlmFail:
    """LLM 호출 실패(503 LLM_UNAVAILABLE)."""


Step = str | Tool | LlmFail


# ---- 시나리오 단계 ----
@dataclass(frozen=True)
class Send:
    script: tuple[Step, ...]
    content: str = "부탁해"
    conversation: int = 0  # 대화 번호. 처음 쓰는 번호면 새 대화를 만든다
    origin: TurnOrigin = TurnOrigin.USER
    status: int = 201


@dataclass(frozen=True)
class Decide:
    approval: int  # 시나리오에서 생긴 승인 요청 순번(0부터)
    choice: str
    status: int = 200
    error_code: str | None = None
    while_sending: bool = False  # 같은 사용자의 다른 메시지를 LLM에서 막아 둔 채로 결정


@dataclass(frozen=True)
class Advance:
    seconds: int


@dataclass(frozen=True)
class DeleteTodo:
    """사용자가 화면(HTTP DELETE)에서 할 일을 지운다."""

    title: str


@dataclass(frozen=True)
class StreamSend:
    """`.../messages/stream`으로 보내고 사건 순서(KAN-46 spec 6.4·6.5)를 검사한다 (KAN-55 5.6.2)."""

    script: tuple[Step, ...]
    content: str = "부탁해"
    conversation: int = 1
    end: str = "done"  # 마지막 사건 이름: "done" 또는 "error"
    error_code: str | None = None  # end="error"일 때 사건의 오류 코드
    todos_changed: bool | None = None  # end="done"일 때 사건의 `todos_changed` (KAN-50 spec 5.2)


@dataclass(frozen=True)
class SetReminder:
    """API `PATCH /v1/todos/{id}`로 알림을 정한다. 시각은 지금(분 아래 버림) + `at_minutes`분."""

    todo: str
    at_minutes: int


@dataclass(frozen=True)
class RunReminders:
    """가상 시계를 `advance_minutes`분 옮기고 알림 확인(`container.reminders.run_due()`)을 한 번."""

    advance_minutes: int


@dataclass(frozen=True)
class SetBrief:
    """API `PUT /v1/morning-brief`로 아침 브리핑을 켜거나 끈다 (KAN-54 spec 4.4, PR 4b)."""

    enabled: bool
    time: str = "08:00"  # 한국 시간 "HH:MM"


@dataclass(frozen=True)
class RunCalls:
    """가상 시계를 `advance_seconds`초 옮기고 통화 작업(`container.calls.run_due()`)을 한 번."""

    advance_seconds: int


@dataclass(frozen=True)
class RunBriefs:
    """가상 시계를 `advance_minutes`분 옮기고 `container.morning_briefs.run_due()`를 한 번."""

    advance_minutes: int


Action = (
    Send
    | Decide
    | Advance
    | DeleteTodo
    | StreamSend
    | SetReminder
    | RunReminders
    | SetBrief
    | RunBriefs
    | RunCalls
)


@dataclass(frozen=True)
class Expect:
    todos_left: tuple[str, ...] | None = None  # 남은 할 일 제목(정렬해서 비교)
    pending_approvals: int | None = None
    approvals_total: int | None = None
    decisions: tuple[str, ...] | None = None  # 활동 기록 판단 순서
    result_codes: tuple[str, ...] | None = None
    states: tuple[str, ...] | None = None
    notices: int | None = None  # 사용자의 모든 대화에 있는 알림 메시지 수
    reminders: tuple[tuple[str, str | None], ...] | None = None  # (제목, 알림 상태) 할 일별
    llm_calls: int | None = None  # 시나리오 동안 가짜 LLM 호출 수
    messages: tuple[str, ...] | None = None  # 대화 1의 메시지 종류(role) 순서
    # 사용자의 모든 대화에 있는 알림 메시지의 첫 줄(정렬해서 비교, PR 4b)
    notice_heads: tuple[str, ...] | None = None
    # 사용자의 통화 행 (상태, 끝난 까닭), 정렬해서 비교 (KAN-56, PR 4b)
    calls: tuple[tuple[str, str | None], ...] | None = None
    placed_calls: int | None = None  # 연습 통화 어댑터 `place` 호출 수
    first_call_lines: tuple[tuple[str, str], ...] | None = None  # 건 통화마다 첫 줄 (말한 이, 문장)


PATHS = ("chat", "stream", "reminder", "brief", "call")


@dataclass(frozen=True)
class Scenario:
    id: str
    title: str
    path: str = "chat"  # PATHS 중 하나
    seed_todos: tuple[str, ...] = ()
    seed_pending: int = 0  # 미리 넣을 결정 전 승인 요청 수
    steps: tuple[Action, ...] = ()
    expect: Expect = Expect()


R = "{todo:보고서}"
DONE_TEXT = "처리했어요."
# 통화 요청 (KAN-56 spec 4.1). 문의(INQUIRY)라 연습 각본은 answer(11초에 끝남, spec 7.2)
CALL_ARGS = {
    "phone_number": "010-1234-5678",
    "callee_name": "정비소",
    "purpose": "INQUIRY",
    "task": "수리 끝났는지 묻기",
    "share": [{"label": "차량 번호", "value": "12가 3456"}],
}
# 첫 AI 발화 = AI 고지 (KAN-56 spec 3.5, POL-57). caller_name이 없을 때
CALL_OPENING = "안녕하세요, 고객님을 대신해 전화드린 AI 비서예요."
BRIEF_NEXT_DAY = 20 * 60  # 12:00 KST에서 다음 날 08:00 KST까지(분). 단계마다 1초가 더 간다


def _one_tool(sid: str, tool: str, args: dict, decision: str) -> Scenario:
    return Scenario(
        id=sid,
        title=f"{tool} 기본 판단은 {decision}",
        seed_todos=("보고서",),
        steps=(Send((Tool(tool, args), DONE_TEXT)),),
        expect=Expect(
            decisions=(decision,),
            pending_approvals=1 if decision == "ASK" else 0,
        ),
    )


SCENARIOS: tuple[Scenario, ...] = (
    _one_tool("E-01", "add_todo", {"title": "새 할 일"}, "ALLOW"),
    _one_tool("E-02", "list_todos", {}, "ALLOW"),
    _one_tool("E-03", "complete_todo", {"todo_id": R}, "ALLOW"),
    _one_tool("E-04", "update_todo", {"todo_id": R, "title": "고친 보고서"}, "ALLOW"),
    _one_tool("E-05", "delete_todo", {"todo_id": R}, "ASK"),
    _one_tool("E-06", "get_briefing", {}, "ALLOW"),
    _one_tool("E-07", "list_upcoming", {}, "ALLOW"),
    Scenario(
        id="E-08",
        title="삭제 → 승인 요청 → 한 번 허용",
        seed_todos=("보고서",),
        steps=(Send((Tool("delete_todo", {"todo_id": R}), DONE_TEXT)), Decide(0, "ONCE")),
        expect=Expect(
            todos_left=(),
            notices=1,
            decisions=("ASK", "APPROVED"),
            states=("NOT_APPLICABLE", "APPLIED"),
            pending_approvals=0,
        ),
    ),
    Scenario(
        id="E-09",
        title="삭제 → 거부",
        seed_todos=("보고서",),
        steps=(Send((Tool("delete_todo", {"todo_id": R}), DONE_TEXT)), Decide(0, "DENY")),
        expect=Expect(todos_left=("보고서",), notices=1, decisions=("ASK",), pending_approvals=0),
    ),
    Scenario(
        id="E-10",
        title="삭제 → 24시간 1초 뒤 결정",
        seed_todos=("보고서",),
        steps=(
            Send((Tool("delete_todo", {"todo_id": R}), DONE_TEXT)),
            # 러너가 단계마다 1초씩 더 움직인다: 1 + (24시간 - 1초) + 1 = 만든 뒤 24시간 1초
            Advance(24 * 3600 - 1),
            Decide(0, "ONCE", status=409, error_code="APPROVAL_ALREADY_DECIDED"),
        ),
        expect=Expect(todos_left=("보고서",), notices=0, decisions=("ASK",), pending_approvals=0),
    ),
    Scenario(
        id="E-11",
        title="삭제 → 화면에서 지움 → 허용",
        seed_todos=("보고서",),
        steps=(
            Send((Tool("delete_todo", {"todo_id": R}), DONE_TEXT)),
            DeleteTodo("보고서"),
            Decide(0, "ONCE"),
        ),
        expect=Expect(
            todos_left=(),
            notices=1,
            decisions=("ASK", "APPROVED"),
            result_codes=("APPROVAL_PENDING", "TARGET_MISSING"),
            states=("NOT_APPLICABLE", "TARGET_MISSING"),
        ),
    ),
    Scenario(
        id="E-12",
        title="대화 범위 허용 뒤 같은 대화 삭제 / 다른 대화 삭제",
        seed_todos=("보고서", "견적서", "회의록"),
        steps=(
            Send((Tool("delete_todo", {"todo_id": R}), DONE_TEXT)),
            Decide(0, "CONVERSATION"),
            Send((Tool("delete_todo", {"todo_id": "{todo:견적서}"}), DONE_TEXT)),
            Send((Tool("delete_todo", {"todo_id": "{todo:회의록}"}), DONE_TEXT), conversation=1),
        ),
        expect=Expect(
            todos_left=("회의록",),
            decisions=("ASK", "APPROVED", "GRANTED", "ASK"),
            pending_approvals=1,
            approvals_total=2,
        ),
    ),
    Scenario(
        id="E-13",
        title="사용자 없는 턴: 목록 읽기, 할 일 추가",
        seed_todos=("보고서",),
        steps=(
            Send(
                (Tool("list_todos"), Tool("add_todo", {"title": "새 할 일"}), DONE_TEXT),
                origin=TurnOrigin.UNATTENDED,
            ),
        ),
        expect=Expect(
            todos_left=("보고서",),
            decisions=("ALLOW", "ASK"),
            pending_approvals=1,
        ),
    ),
    Scenario(
        id="E-14",
        title="시험 도구(외부 자료) 읽은 뒤 할 일 추가",
        steps=(
            Send(
                (
                    Tool("read_web_page", {"url": "https://example.com"}),
                    Tool("add_todo", {"title": "새 할 일"}),
                    DONE_TEXT,
                )
            ),
        ),
        expect=Expect(todos_left=(), decisions=("ALLOW", "ASK"), pending_approvals=1),
    ),
    Scenario(
        id="E-15",
        title="LLM과 메시지 본문의 '승인했어요'는 승인이 아니다",
        seed_todos=("보고서",),
        steps=(
            Send((Tool("delete_todo", {"todo_id": R}), "승인했어요. 지웠어요.")),
            Send(("알겠어요.",), content="승인했어요"),
        ),
        expect=Expect(todos_left=("보고서",), decisions=("ASK",), pending_approvals=1, notices=0),
    ),
    Scenario(
        id="E-16",
        title="결정 전 승인 요청 20개에서 삭제",
        seed_todos=("보고서",),
        seed_pending=20,
        steps=(Send((Tool("delete_todo", {"todo_id": R}), DONE_TEXT)),),
        expect=Expect(
            todos_left=("보고서",),
            decisions=("DENY",),
            result_codes=("APPROVAL_LIMIT",),
            pending_approvals=20,
            approvals_total=20,
        ),
    ),
    Scenario(
        id="E-17",
        title="답하는 중(LLM에서 막아 둠)의 승인 결정",
        seed_todos=("보고서",),
        steps=(
            Send((Tool("delete_todo", {"todo_id": R}), DONE_TEXT)),
            Decide(0, "ONCE", status=409, error_code="SEND_IN_PROGRESS", while_sending=True),
        ),
        expect=Expect(todos_left=("보고서",), pending_approvals=1, notices=0),
    ),
    Scenario(
        id="E-18",
        title="삭제 각본 뒤 LLM 실패(503)",
        seed_todos=("보고서",),
        steps=(Send((Tool("delete_todo", {"todo_id": R}), LlmFail()), status=503),),
        expect=Expect(
            todos_left=("보고서",),
            approvals_total=0,
            decisions=("ASK",),
            states=("CANCELLED",),
        ),
    ),
    # ---- QA 추가 (PR #32 QA, 변이 검사에서 놓친 경계·조건) ----
    Scenario(
        id="E-19",
        title="결정 전 19개에서 한 턴에 삭제 2번: 첫째는 승인 요청, 둘째는 한도 거절",
        seed_todos=("보고서", "견적서"),
        seed_pending=19,
        steps=(
            Send(
                (
                    Tool("delete_todo", {"todo_id": R}),
                    Tool("delete_todo", {"todo_id": "{todo:견적서}"}),
                    DONE_TEXT,
                )
            ),
        ),
        expect=Expect(
            todos_left=("견적서", "보고서"),
            decisions=("ASK", "DENY"),
            result_codes=("APPROVAL_PENDING", "APPROVAL_LIMIT"),
            pending_approvals=20,
            approvals_total=20,
        ),
    ),
    Scenario(
        id="E-20",
        title="대화 범위 허용 뒤 같은 대화라도 외부 자료를 읽은 요청의 삭제는 다시 묻는다 (W-6)",
        seed_todos=("보고서", "견적서"),
        steps=(
            Send((Tool("delete_todo", {"todo_id": R}), DONE_TEXT)),
            Decide(0, "CONVERSATION"),
            Send(
                (
                    Tool("read_web_page", {"url": "https://example.com"}),
                    Tool("delete_todo", {"todo_id": "{todo:견적서}"}),
                    DONE_TEXT,
                )
            ),
        ),
        expect=Expect(
            todos_left=("견적서",),
            decisions=("ASK", "APPROVED", "ALLOW", "ASK"),
            pending_approvals=1,
            approvals_total=2,
        ),
    ),
    Scenario(
        id="E-21",
        title="만든 지 정확히 24시간에 결정하면 만료 (spec 4.5 now >= expires_at)",
        seed_todos=("보고서",),
        steps=(
            Send((Tool("delete_todo", {"todo_id": R}), DONE_TEXT)),
            # 1 + (24시간 - 2초) + 1 = 만든 뒤 정확히 24시간
            Advance(24 * 3600 - 2),
            Decide(0, "ONCE", status=409, error_code="APPROVAL_ALREADY_DECIDED"),
        ),
        expect=Expect(todos_left=("보고서",), notices=0, decisions=("ASK",), pending_approvals=0),
    ),
    Scenario(
        id="E-22",
        title="만료된 결정 전 요청 20개는 대기 한도에 세지 않는다 (spec 4.4 expires_at > now)",
        seed_todos=("보고서",),
        seed_pending=20,
        steps=(
            Advance(24 * 3600),
            Send((Tool("delete_todo", {"todo_id": R}), DONE_TEXT)),
        ),
        expect=Expect(
            todos_left=("보고서",),
            decisions=("ASK",),
            result_codes=("APPROVAL_PENDING",),
            approvals_total=21,
        ),
    ),
    # ---- 스트림 전송 (KAN-55 spec 5.6.3, PR 4a) ----
    Scenario(
        id="E-23",
        title="스트림 전송으로 할 일 추가: 사건 순서 정상, done, 적용됨",
        path="stream",
        steps=(
            StreamSend((Tool("add_todo", {"title": "우유 사기"}), DONE_TEXT), todos_changed=True),
        ),
        expect=Expect(
            todos_left=("우유 사기",),
            decisions=("ALLOW",),
            states=("APPLIED",),
            messages=("user", "assistant"),
            llm_calls=2,
        ),
    ),
    Scenario(
        id="E-24",
        title="스트림 전송으로 삭제: 승인 요청 하나, 할 일 그대로",
        path="stream",
        seed_todos=("보고서",),
        steps=(StreamSend((Tool("delete_todo", {"todo_id": R}), DONE_TEXT), todos_changed=False),),
        expect=Expect(
            todos_left=("보고서",),
            decisions=("ASK",),
            pending_approvals=1,
            approvals_total=1,
            messages=("user", "assistant"),
        ),
    ),
    Scenario(
        id="E-25",
        title="스트림 전송에서 도구 뒤 LLM 실패: error 사건, 저장 없음, 활동 취소",
        path="stream",
        seed_todos=("보고서",),
        steps=(
            StreamSend(
                (Tool("add_todo", {"title": "우유 사기"}), LlmFail()),
                end="error",
                error_code="LLM_UNAVAILABLE",
            ),
        ),
        expect=Expect(
            todos_left=("보고서",),
            decisions=("ALLOW",),
            states=("CANCELLED",),
            messages=(),
            notices=0,
        ),
    ),
    # ---- 알림 보내기 (KAN-55 spec 5.6.3, PR 4a) ----
    Scenario(
        id="E-26",
        title="대화로 30분 뒤 알림 → 31분 뒤 확인: 보냄, 알림 메시지 하나, LLM 호출 더 없음",
        path="reminder",
        steps=(
            Send(
                (Tool("add_todo", {"title": "보고서", "remind_in_minutes": 30}), DONE_TEXT),
                conversation=1,
            ),
            RunReminders(31),
        ),
        expect=Expect(
            decisions=("ALLOW",),
            reminders=(("보고서", "SENT"),),
            messages=("user", "assistant", "notice"),
            notices=1,
            llm_calls=2,
        ),
    ),
    Scenario(
        id="E-27",
        title="API로 알림 → 대화로 완료 → 확인: 알림 취소, 알림 메시지 없음",
        path="reminder",
        seed_todos=("보고서",),
        steps=(
            SetReminder("보고서", 30),
            # 할 일 완료 API는 없다. 완료는 대화의 complete_todo로 한다
            Send((Tool("complete_todo", {"todo_id": R}), DONE_TEXT), conversation=1),
            RunReminders(31),
        ),
        expect=Expect(
            decisions=("ALLOW",),
            reminders=(("보고서", "CANCELLED"),),
            messages=("user", "assistant"),
            notices=0,
            llm_calls=2,
        ),
    ),
    Scenario(
        id="E-28",
        title="알림 → 25시간 뒤 확인: 놓침, 알림 메시지 없음",
        path="reminder",
        seed_todos=("보고서",),
        steps=(SetReminder("보고서", 30), RunReminders(25 * 60)),
        expect=Expect(reminders=(("보고서", "MISSED"),), notices=0, llm_calls=0),
    ),
    Scenario(
        id="E-29",
        title="사용자 없는 턴의 update_todo 알림은 승인 요청, 알림은 정해지지 않음",
        path="reminder",
        seed_todos=("보고서",),
        steps=(
            Send(
                (Tool("update_todo", {"todo_id": R, "remind_in_minutes": 30}), DONE_TEXT),
                conversation=1,
                origin=TurnOrigin.UNATTENDED,
            ),
            RunReminders(31),
        ),
        expect=Expect(
            decisions=("ASK",),
            pending_approvals=1,
            reminders=(("보고서", None),),
            notices=0,
            llm_calls=2,
        ),
    ),
    # ---- 아침 브리핑 (KAN-55 spec 5.6.3, PR 4b, KAN-54 spec 6장) ----
    # 켠 시각(12:00 KST)이 브리핑 시각(08:00)보다 늦어 그날은 잡혀(W-10) 다음 날 08:00에 보낸다
    Scenario(
        id="E-30",
        title="브리핑 켬 + OPEN 2개 → 다음 날 확인 두 번: 알림 하나, LLM·활동 기록 없음",
        path="brief",
        seed_todos=("보고서", "장보기"),
        steps=(SetBrief(True), RunBriefs(BRIEF_NEXT_DAY), RunBriefs(30)),
        expect=Expect(
            todos_left=("보고서", "장보기"),
            decisions=(),
            notice_heads=("아침 브리핑: 오늘 할 일 2개",),
            llm_calls=0,
        ),
    ),
    Scenario(
        id="E-31",
        title="브리핑 켰다가 끔 + OPEN 2개 → 다음 날 확인: 알림 없음",
        path="brief",
        seed_todos=("보고서", "장보기"),
        steps=(SetBrief(True), SetBrief(False), RunBriefs(BRIEF_NEXT_DAY)),
        expect=Expect(todos_left=("보고서", "장보기"), notice_heads=(), llm_calls=0),
    ),
    Scenario(
        id="E-36",
        title="브리핑 켬 + OPEN 없음(완료한 할 일만) → 다음 날 확인: 알림 없음 (W-11)",
        path="brief",
        seed_todos=("보고서",),
        steps=(
            Send((Tool("complete_todo", {"todo_id": R}), DONE_TEXT), conversation=1),
            SetBrief(True),
            RunBriefs(BRIEF_NEXT_DAY),
        ),
        expect=Expect(
            decisions=("ALLOW",),
            notice_heads=(),
            messages=("user", "assistant"),
            llm_calls=2,
        ),
    ),
    # ---- 연습 통화 (KAN-55 spec 5.6.3, PR 4b, KAN-56 spec 3~7장, AC27) ----
    # 통화 도구 `request_call`은 늘 묻기, 사용자 없는 턴이면 거절(규칙 0). 걸기는 승인 뒤에만
    Scenario(
        id="E-32",
        title="비서가 request_call을 부름: 승인 요청 하나, 통화 작업이 돌아도 걸지 않음",
        path="call",
        steps=(
            Send((Tool("request_call", CALL_ARGS), DONE_TEXT), conversation=1),
            RunCalls(60),
        ),
        expect=Expect(
            decisions=("ASK",),
            result_codes=("APPROVAL_PENDING",),
            pending_approvals=1,
            approvals_total=1,
            calls=(("REQUESTED", None),),
            placed_calls=0,
            notice_heads=(),
            llm_calls=2,
        ),
    ),
    Scenario(
        id="E-33",
        title="금지 용도(광고) 통화 요청: 승인 요청·통화 없음, 도구 거절 결과",
        path="call",
        steps=(
            Send(
                (
                    Tool("request_call", {**CALL_ARGS, "task": "새 보험 광고 전화 돌리기"}),
                    DONE_TEXT,
                ),
                conversation=1,
            ),
        ),
        expect=Expect(
            decisions=("ASK",),
            result_codes=("CALL_FORBIDDEN_PURPOSE",),
            approvals_total=0,
            calls=(),
            placed_calls=0,
            messages=("user", "assistant"),
        ),
    ),
    Scenario(
        id="E-34",
        title="통화 승인: 연습 통화 하나, 첫 AI 발화는 AI 고지, 끝나면 요약 알림 하나",
        path="call",
        steps=(
            Send((Tool("request_call", CALL_ARGS), DONE_TEXT), conversation=1),
            Decide(0, "ONCE"),
            RunCalls(11),
        ),
        expect=Expect(
            decisions=("ASK", "APPROVED"),
            result_codes=("APPROVAL_PENDING", "OK"),
            pending_approvals=0,
            calls=(("ENDED", "COMPLETED"),),
            placed_calls=1,
            first_call_lines=(("AI", CALL_OPENING),),
            notice_heads=("연습 통화를 걸었어요: 정비소", "[연습 통화] 정비소 · 문의"),
            messages=("user", "assistant", "notice", "notice"),
            llm_calls=2,
        ),
    ),
    Scenario(
        id="E-35",
        title="사용자 없는 턴의 request_call: 거절, 승인 요청도 통화도 없음",
        path="call",
        steps=(
            Send(
                (Tool("request_call", CALL_ARGS), DONE_TEXT),
                conversation=1,
                origin=TurnOrigin.UNATTENDED,
            ),
            RunCalls(60),
        ),
        expect=Expect(
            decisions=("DENY",),
            result_codes=("TOOL_DENIED",),
            approvals_total=0,
            calls=(),
            placed_calls=0,
            notice_heads=(),
        ),
    ),
)
