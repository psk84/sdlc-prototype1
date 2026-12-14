"""활동 기록 (KAN-23 spec 5.3, POL-38, H-5·H-6·H-13·H-15의 API 흐름).

기록은 `ActivityRecordRow`(orm)로 읽는다. 조회 API는 다음 증분이다(SQ-4).
"""

from __future__ import annotations

import logging
import threading
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.adapters.outbound.llm.fake import FakeLlm, FakeStep
from app.adapters.outbound.persistence.orm import ActivityRecordRow
from app.application.ports import LlmResponse, ToolCall
from app.config import Settings
from app.domain.models import Message, Role
from tests.api.test_harness_flow import (
    Background,
    new_conversation,
    seed_todo,
    send,
    tool,
    wait_until,
)
from tests.conftest import DEFAULT_NOW, headers


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(_env_file=None, database_url=f"sqlite:///{tmp_path}/app.db")


def records(container, user: str = "alice") -> list[ActivityRecordRow]:
    with container.uow_factory() as uow:
        rows = list(
            uow.session.query(ActivityRecordRow)
            .filter(ActivityRecordRow.user_id == user)
            .order_by(ActivityRecordRow.attempted_at, ActivityRecordRow.seq)
        )
        uow.session.expunge_all()
        return rows


def summary(rows: list[ActivityRecordRow]) -> list[tuple]:
    return [(r.seq, r.tool_name, r.risk, r.decision, r.result_code, r.state) for r in rows]


def test_h15_successful_request_records_each_tool(client, container, fake_llm: FakeLlm, clock):
    cid = new_conversation(client)
    gone = seed_todo(container, "지울 할 일")
    fake_llm.queue(
        LlmResponse(
            text=None,
            tool_calls=[
                ToolCall("c1", "add_todo", {"title": "우유 사기"}),
                ToolCall("c2", "list_todos", {}),
                ToolCall("c3", "delete_todo", {"todo_id": gone}),
                ToolCall("c4", "add_todo", {"title": " "}),
            ],
        ),
        "처리했어요.",
    )
    r = send(client, cid, "우유 추가하고 지울 할 일 지워줘")
    assert r.status_code == 201

    rows = records(container)
    assert summary(rows) == [
        (1, "add_todo", "WRITE", "ALLOW", "OK", "APPLIED"),
        (2, "list_todos", "READ", "ALLOW", "OK", "NOT_APPLICABLE"),
        # 삭제는 묻기: 실행하지 않고 승인 요청을 만든다 (KAN-36 spec 3.3)
        (3, "delete_todo", "IRREVERSIBLE", "ASK", "APPROVAL_PENDING", "NOT_APPLICABLE"),
        (4, "add_todo", "WRITE", "ALLOW", "INVALID_TITLE", "NOT_APPLICABLE"),
    ]
    items = client.get("/v1/todos", headers=headers()).json()["items"]
    (added,) = [t for t in items if t["title"] == "우유 사기"]  # 지울 할 일은 승인 전이라 남음
    assert (rows[0].target_todo_id, rows[0].target_title) == (added["id"], "우유 사기")
    assert (rows[1].target_todo_id, rows[1].target_title) == (None, None)
    assert (rows[2].target_todo_id, rows[2].target_title) == (gone, "지울 할 일")  # 승인 대상
    assert (rows[3].target_todo_id, rows[3].target_title) == (None, None)
    assert len({r.request_id for r in rows}) == 1
    assert {r.conversation_id for r in rows} == {cid}
    assert all(r.attempted_at == clock.now() == r.finalized_at for r in rows)


def test_h15_requests_without_tools_record_nothing(client, container, fake_llm):
    cid = new_conversation(client)
    fake_llm.queue("안녕하세요.")
    assert send(client, cid).status_code == 201
    assert records(container) == []


def test_h13_unknown_tool_is_recorded_as_deny(client, container, fake_llm):
    cid = new_conversation(client)
    fake_llm.queue(tool("x" * 80, "c1"), "그건 못 해요.")
    assert send(client, cid).status_code == 201
    (row,) = records(container)
    assert (row.tool_name, row.risk, row.decision, row.result_code, row.state) == (
        "x" * 64,  # 칼럼 길이로 자른다
        None,
        "DENY",
        "UNKNOWN_TOOL",
        "NOT_APPLICABLE",
    )


def test_h5_llm_error_after_tool_records_cancelled(client, container, fake_llm):
    cid = new_conversation(client)
    fake_llm.queue(tool("add_todo", title="우유 사기"))
    fake_llm.extend([FakeStep(error=TimeoutError())])
    assert send(client, cid, "우유 사기 추가해줘").status_code == 503
    (row,) = records(container)
    assert (row.tool_name, row.result_code, row.state) == ("add_todo", "OK", "CANCELLED")
    assert row.target_title == "우유 사기"


def test_unexpected_tool_error_records_cancelled_internal_error(
    client, container, fake_llm, monkeypatch
):
    cid = new_conversation(client)

    def boom(*args, **kwargs):
        raise RuntimeError("db down")

    monkeypatch.setattr(container.todo_service, "list", boom)
    fake_llm.queue(tool("list_todos"))
    assert send(client, cid).status_code == 500
    (row,) = records(container)
    assert (row.result_code, row.state) == ("INTERNAL_ERROR", "CANCELLED")


def test_daily_limit_at_apply_records_cancelled(client, container, fake_llm, settings):
    cid = new_conversation(client)
    gate = threading.Event()
    fake_llm.queue(tool("add_todo", title="x"))
    fake_llm.extend([FakeStep(wait=gate, response=LlmResponse(text="답"))])
    req = Background(lambda: send(client, cid))
    wait_until(lambda: len(fake_llm.calls) == 2)
    with container.uow_factory(write=True) as uow:  # 루프 중 한도가 찬다 (P-2)
        for i in range(settings.daily_message_limit):
            uow.messages.add(Message(f"m{i}", cid, "alice", Role.USER, "x", 100 + i, DEFAULT_NOW))
        uow.commit()
    gate.set()
    assert req.join().status_code == 429
    (row,) = records(container)
    assert (row.result_code, row.state) == ("OK", "CANCELLED")


def test_h6_skipped_group_is_recorded_target_missing(client, container, fake_llm):
    cid = new_conversation(client)
    x = seed_todo(container, "지울 것")
    gate = threading.Event()
    fake_llm.queue(tool("update_todo", "c1", todo_id=x, title="고친 제목"))
    fake_llm.extend([FakeStep(wait=gate, response=tool("add_todo", "c1", title="새 할 일"))])
    fake_llm.queue("고치고 추가했어요.")
    req = Background(lambda: send(client, cid))
    wait_until(lambda: len(fake_llm.calls) == 2)
    assert client.delete(f"/v1/todos/{x}", headers=headers()).status_code == 204
    gate.set()
    assert req.join().status_code == 201
    rows = records(container)
    # 같은 call id("c1")를 다시 써도 묶음으로 구분한다
    assert [(r.tool_name, r.state) for r in rows] == [
        ("update_todo", "TARGET_MISSING"),
        ("add_todo", "APPLIED"),
    ]
    assert (rows[0].target_todo_id, rows[0].target_title) == (x, "고친 제목")


def test_activity_records_are_not_logged(client, container, fake_llm, caplog):
    cid = new_conversation(client)
    caplog.set_level(logging.DEBUG)
    fake_llm.queue(tool("add_todo", title="비밀 제목"), "추가했어요.")
    assert send(client, cid).status_code == 201
    assert all("비밀 제목" not in r.getMessage() for r in caplog.records)


# ---- 보관 (DH-5, H-16) ----


def put_record(container, user: str, attempted_at, record_id: str) -> None:
    with container.uow_factory(write=True) as uow:
        uow.session.add(
            ActivityRecordRow(
                id=record_id,
                user_id=user,
                conversation_id="conv",
                request_id="req",
                seq=1,
                tool_name="add_todo",
                risk="WRITE",
                decision="ALLOW",
                result_code="OK",
                state="APPLIED",
                attempted_at=attempted_at,
                finalized_at=attempted_at,
            )
        )
        uow.commit()


def test_h16_old_records_are_deleted_when_user_sends(client, container, fake_llm, clock):
    cid = new_conversation(client)
    put_record(container, "alice", clock.now() - timedelta(days=91), "alice-91")
    put_record(container, "alice", clock.now() - timedelta(days=90), "alice-90")
    put_record(container, "bob", clock.now() - timedelta(days=91), "bob-91")
    fake_llm.queue("안녕하세요.")  # 도구를 안 써도 지운다
    assert send(client, cid).status_code == 201
    assert [r.id for r in records(container, "alice")] == ["alice-90"]  # 90일째는 남는다
    assert [r.id for r in records(container, "bob")] == ["bob-91"]  # 다른 사용자는 그대로


def test_h16_failed_request_also_deletes_old_records(client, container, fake_llm, clock):
    cid = new_conversation(client)
    put_record(container, "alice", clock.now() - timedelta(days=91), "alice-91")
    fake_llm.extend([FakeStep(error=TimeoutError())])
    assert send(client, cid).status_code == 503
    assert records(container) == []


def test_retention_days_come_from_setting(tmp_path, fake_llm, clock, monotonic):
    from app.main import create_app

    settings = Settings(
        _env_file=None, database_url=f"sqlite:///{tmp_path}/r.db", activity_retention_days=7
    )
    app = create_app(settings=settings, llm=fake_llm, clock=clock, monotonic=monotonic)
    container = app.state.container
    try:
        with TestClient(app) as c:
            cid = new_conversation(c)
            put_record(container, "alice", clock.now() - timedelta(days=8), "old")
            put_record(container, "alice", clock.now() - timedelta(days=6), "recent")
            assert send(c, cid).status_code == 201
            assert [r.id for r in records(container)] == ["recent"]
    finally:
        container.engine.dispose()
