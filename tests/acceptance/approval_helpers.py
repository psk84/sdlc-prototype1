"""KAN-36 승인 요청 인수 테스트 공용 도우미.

공개 HTTP API(`/v1/approvals`, 메시지·할 일 API)와 CLAUDE.md 7장 "가짜 어댑터 사용법"에
적힌 방법(할 일 직접 넣기, 승인 요청 직접 넣기, 활동 기록 읽기)만 쓴다.
승인 요청 행은 spec 3.2에 적힌 테이블 `approval_requests`를 SQL로 읽는다(활동 기록 연결 확인용).
"""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import inspect, text

from app.adapters.outbound.persistence.orm import ActivityRecordRow
from app.application.harness.approvals import ApprovalDraft
from tests.acceptance.helpers import h, todos

# spec 4.7 알림 문구
NOTICE_DELETED = '할 일 "{title}"을(를) 지웠어요.'
NOTICE_TARGET_MISSING = '할 일 "{title}"이(가) 이미 없어서 실행하지 않았어요.'
NOTICE_DENIED = '할 일 "{title}" 지우기를 거부했어요.'

# 정책서 POL-43, spec 3.2·4.4: 만료 24시간, 결정 전 승인 요청 상한 20개
APPROVAL_TTL = timedelta(hours=24)
APPROVAL_PENDING_MAX = 20


def seed_todo(client, container, clock, title: str, user: str = "alice") -> dict[str, Any]:
    """CLAUDE.md "할 일 직접 넣기". id는 공개 API `GET /v1/todos`로 찾는다."""
    with container.uow_factory() as uow:
        container.todo_service.add(uow, user, title, None)
        uow.commit()
    clock.advance(seconds=1)
    (todo,) = [t for t in todos(client, user) if t["title"] == title]
    return todo


def seed_approval(
    container, clock, conv_id: str, todo_id: str, title: str, user: str = "alice"
) -> str:
    """CLAUDE.md "승인 요청 만들기"의 직접 넣기. 승인 요청 id를 돌려준다."""
    approval_id = str(uuid.uuid4())
    draft = ApprovalDraft(
        approval_id, str(uuid.uuid4()), "delete_todo", {"todo_id": todo_id}, todo_id, title
    )
    with container.uow_factory(write=True) as uow:
        uow.approvals.add(draft.to_approval(user, conv_id, clock.now(), APPROVAL_TTL))
        uow.commit()
    return approval_id


def pending(client, user: str = "alice") -> list[dict[str, Any]]:
    resp = client.get("/v1/approvals", headers=h(user))
    assert resp.status_code == 200, resp.text
    return resp.json()["items"]


def decide(client, approval_id: str, choice: str, user: str = "alice"):
    return client.post(
        f"/v1/approvals/{approval_id}/decision", json={"choice": choice}, headers=h(user)
    )


def activity_rows(container, user: str = "alice") -> list[dict[str, Any]]:
    """CLAUDE.md "활동 기록 읽기"."""
    with container.uow_factory() as uow:
        rows = (
            uow.session.query(ActivityRecordRow)
            .filter(ActivityRecordRow.user_id == user)
            .order_by(ActivityRecordRow.attempted_at, ActivityRecordRow.seq)
            .all()
        )
        out = [{a.key: getattr(r, a.key) for a in inspect(r).mapper.column_attrs} for r in rows]
        uow.session.expunge_all()
    return out


def approval_row(container, approval_id: str) -> dict[str, Any]:
    """spec 3.2 테이블 `approval_requests`의 한 행."""
    with container.engine.connect() as conn:
        row = (
            conn.execute(
                text("SELECT * FROM approval_requests WHERE id = :id"), {"id": approval_id}
            )
            .mappings()
            .one()
        )
    return dict(row)


def approval_count(container, user: str = "alice") -> int:
    with container.engine.connect() as conn:
        return conn.execute(
            text("SELECT COUNT(*) FROM approval_requests WHERE user_id = :u"), {"u": user}
        ).scalar_one()


def assert_record(row: dict[str, Any], **expected: Any) -> None:
    got = {k: row[k] for k in expected}
    assert got == expected, row


# KAN-56 spec 16.2 QA 메모: 통화 요청 각본 (FakeLlm 큐에 request_call 호출 + 마무리 답)
CALL_ARGS: dict[str, Any] = {
    "phone_number": "010-1234-5678",
    "callee_name": "정비소",
    "purpose": "INQUIRY",
    "task": "수리 끝났는지 물어보기",
}


def ask_call(
    client,
    fake_llm,
    conv_id: str,
    final_text: str = "승인이 필요해요.",
    content: str = "010-1234-5678 정비소에 수리 끝났는지 물어봐 줘",
    user: str = "alice",
    **args: Any,
) -> tuple[Any, dict[str, Any]]:
    """`request_call` 각본으로 메시지를 보낸다. (HTTP 응답, 그 도구 호출의 결과 JSON).

    `args`는 `CALL_ARGS`를 덮는다. 값이 `None`이면 그 키를 뺀다.
    """
    from tests.acceptance.helpers import chat_with_tool, tool_call

    merged = {**CALL_ARGS, **args}
    merged = {k: v for k, v in merged.items() if v is not None}
    return chat_with_tool(
        client,
        fake_llm,
        conv_id,
        tool_call("request_call", **merged),
        final_text=final_text,
        content=content,
        user=user,
    )
