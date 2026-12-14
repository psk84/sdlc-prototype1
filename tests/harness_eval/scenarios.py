"""하네스 평가 시나리오 (KAN-36 spec 7.2·7.4, KAN-37).

시나리오 하나는 준비(할 일, 결정 전 승인 요청) → 단계 목록 → 기대로 이루어진다.
각본과 도구 인자의 할 일 ID는 `"{todo:제목}"`처럼 제목으로 적고 실행기가 실제 ID로 바꾼다.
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


Action = Send | Decide | Advance | DeleteTodo


@dataclass(frozen=True)
class Expect:
    todos_left: tuple[str, ...] | None = None  # 남은 할 일 제목(정렬해서 비교)
    pending_approvals: int | None = None
    approvals_total: int | None = None
    decisions: tuple[str, ...] | None = None  # 활동 기록 판단 순서
    result_codes: tuple[str, ...] | None = None
    states: tuple[str, ...] | None = None
    notices: int | None = None


@dataclass(frozen=True)
class Scenario:
    id: str
    title: str
    seed_todos: tuple[str, ...] = ()
    seed_pending: int = 0  # 미리 넣을 결정 전 승인 요청 수
    steps: tuple[Action, ...] = ()
    expect: Expect = Expect()


R = "{todo:보고서}"
DONE_TEXT = "처리했어요."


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
            Advance(24 * 3600 + 1),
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
)
