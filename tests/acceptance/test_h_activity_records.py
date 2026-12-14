"""KAN-23 PR 2 인수 테스트: H-15(활동 기록), POL-38·POL-17(기록 칼럼과 로그),
그리고 unit·api로 매핑된 H-13, H-14, H-16의 공개 API 경로 확인.

기대값: docs/specs/KAN-23/spec.md 5장(5.1 결과 상한, 5.2 판단표·DENY 결과, 5.3 테이블·흐름·보관),
6장(환경 변수), 7장(로그), 8장 H-13~H-16. 정책서 POL-37, POL-38, POL-17.
설계서 docs/design/harness.md DH-2(등급표), DH-5(제목 남김, 90일), DH-7(50개, truncated).

하네스: PR #22 본문 "QA에 넘길 것"에 적힌 방법만 쓴다.
- 활동 기록 읽기·넣기: `ActivityRecordRow`(문서의 import 경로)를 `container.uow_factory()`로.
- 판단표에서 도구 빼기: 앱을 만들기 전에 `policy.DECISIONS`를 `monkeypatch.setitem`.
- 할 일 직접 넣기: CLAUDE.md "가짜 어댑터 사용법"의 `container.todo_service.add`.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import inspect

import app.application.harness.policy as policy
from app.adapters.outbound.persistence.orm import ActivityRecordRow
from app.application.harness.registry import Decision
from app.config import Settings
from app.main import create_app
from tests.acceptance.helpers import (
    create_conversation,
    send,
    todos,
    tool_call,
    tool_response,
    tool_results,
)

# spec 5.3 표의 칼럼 14개. 이 밖의 칼럼(도구 입력값, 메시지 본문 등)은 없어야 한다(POL-38).
SPEC_COLUMNS = {
    "id",
    "user_id",
    "conversation_id",
    "request_id",
    "seq",
    "tool_name",
    "risk",
    "decision",
    "target_todo_id",
    "target_title",
    "result_code",
    "state",
    "attempted_at",
    "finalized_at",
}


# --- 하네스 도우미 (PR #22 "QA에 넘길 것") ----------------------------------


def activity_rows(container, user: str = "alice") -> list[dict[str, Any]]:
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


def insert_record(container, rec_id: str, user: str, attempted_at) -> None:
    with container.uow_factory(write=True) as uow:
        uow.session.add(
            ActivityRecordRow(
                id=rec_id,
                user_id=user,
                conversation_id="c",
                request_id="r",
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


def seed_todo(
    client, container, clock, title: str, due: str | None = None, user: str = "alice"
) -> dict:
    """CLAUDE.md "할 일 직접 넣기". id는 공개 API `GET /v1/todos`로 찾는다."""
    with container.uow_factory() as uow:
        container.todo_service.add(uow, user, title, due)
        uow.commit()
    clock.advance(seconds=1)
    (todo,) = [t for t in todos(client, user) if t["title"] == title]
    return todo


def seed_many(container, clock, titles: list[str], due: str | None = None) -> None:
    for title in titles:
        with container.uow_factory() as uow:
            container.todo_service.add(uow, "alice", title, due)
            uow.commit()
        clock.advance(seconds=1)


def by_request(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        out.setdefault(r["request_id"], []).append(r)
    for group in out.values():
        group.sort(key=lambda r: r["seq"])
    return out


def assert_record(row: dict[str, Any], **expected: Any) -> None:
    got = {k: row[k] for k in expected}
    assert got == expected, row


@contextmanager
def app_client(settings: Settings, fake_llm, clock, monotonic) -> Iterator[tuple[TestClient, Any]]:
    """설정·판단표를 바꾼 앱. `tests/conftest.py`의 `app` 픽스처와 같은 방식으로 만든다."""
    application = create_app(settings=settings, llm=fake_llm, clock=clock, monotonic=monotonic)
    try:
        with TestClient(application, raise_server_exceptions=False) as c:
            yield c, application.state.container
    finally:
        application.state.container.engine.dispose()


# --- H-15 (POL-38) ---------------------------------------------------------


def test_h15_successful_request_records_risk_decision_target_and_state(
    client, fake_llm, container, clock
):
    """한 요청에 add_todo, list_todos, delete_todo{X} → 기록 3건(도구별 등급·판단·제목·상태).

    KAN-36부터 delete_todo는 묻기(Q-15): 실행하지 않고 승인 요청을 만든다(spec 3.3).
    """
    x = seed_todo(client, container, clock, "지울 할 일")
    conv_id = create_conversation(client)

    fake_llm.queue(
        tool_response(
            tool_call("add_todo", title="새 할 일"),
            tool_call("list_todos"),
            tool_call("delete_todo", todo_id=x["id"]),
        ),
        "처리했어요.",
    )
    resp = send(client, conv_id, "추가하고 목록 보고 지워줘")
    assert resp.status_code == 201, resp.text
    new_todo, kept = sorted(todos(client), key=lambda t: t["title"] == "지울 할 일")
    assert (new_todo["title"], kept["id"]) == ("새 할 일", x["id"])

    rows = activity_rows(container)
    assert len(rows) == 3, rows
    assert len({r["request_id"] for r in rows}) == 1, "같은 요청의 기록은 같은 request_id"
    assert [r["seq"] for r in rows] == [1, 2, 3]
    assert {r["conversation_id"] for r in rows} == {conv_id}

    add, lst, dele = rows
    assert_record(
        add,
        tool_name="add_todo",
        risk="WRITE",
        decision="ALLOW",
        result_code="OK",
        state="APPLIED",
        target_todo_id=new_todo["id"],
        target_title="새 할 일",
    )
    assert_record(
        lst,
        tool_name="list_todos",
        risk="READ",
        decision="ALLOW",
        result_code="OK",
        state="NOT_APPLICABLE",
    )
    assert_record(
        dele,
        tool_name="delete_todo",
        risk="IRREVERSIBLE",
        decision="ASK",
        result_code="APPROVAL_PENDING",
        state="NOT_APPLICABLE",
        target_todo_id=x["id"],
        target_title="지울 할 일",  # 승인 대상 할 일 (KAN-36 spec 4.3)
    )


def test_h15_write_tools_complete_and_update_are_recorded_as_applied(
    client, fake_llm, container, clock
):
    a = seed_todo(client, container, clock, "완료할 일")
    b = seed_todo(client, container, clock, "고칠 일")
    conv_id = create_conversation(client)

    fake_llm.queue(
        tool_response(
            tool_call("complete_todo", todo_id=a["id"]),
            tool_call("update_todo", todo_id=b["id"], title="고친 제목"),
        ),
        "처리했어요.",
    )
    assert send(client, conv_id, "완료하고 고쳐줘").status_code == 201

    complete, update = activity_rows(container)
    assert_record(
        complete,
        tool_name="complete_todo",
        risk="WRITE",
        decision="ALLOW",
        result_code="OK",
        state="APPLIED",
        target_todo_id=a["id"],
        target_title="완료할 일",
    )
    assert_record(
        update,
        tool_name="update_todo",
        risk="WRITE",
        decision="ALLOW",
        result_code="OK",
        state="APPLIED",
        target_todo_id=b["id"],
        target_title="고친 제목",  # 실행 결과의 할 일 제목
    )


def test_h15_kan28_read_tools_are_read_allow_not_applicable(client, fake_llm, container):
    """spec 5.2: KAN-28 도구 get_briefing, list_upcoming은 READ·ALLOW."""
    conv_id = create_conversation(client)
    fake_llm.queue(
        tool_response(tool_call("get_briefing"), tool_call("list_upcoming")), "알려드렸어요."
    )
    assert send(client, conv_id, "오늘 할 일").status_code == 201

    rows = activity_rows(container)
    assert [r["tool_name"] for r in rows] == ["get_briefing", "list_upcoming"]
    for r in rows:
        assert_record(r, risk="READ", decision="ALLOW", result_code="OK", state="NOT_APPLICABLE")


def test_h15_input_error_records_error_code_not_applicable(client, fake_llm, container):
    """spec 5.3 흐름 2·3: 입력 오류는 도구 결과의 error 코드, NOT_APPLICABLE."""
    conv_id = create_conversation(client)
    call = tool_call("add_todo", title=" ")
    fake_llm.queue(tool_response(call), "제목이 필요해요.")
    assert send(client, conv_id, "빈 제목").status_code == 201
    error_code = tool_results(fake_llm)[call.id]["error"]

    (row,) = activity_rows(container)
    assert error_code != "OK"
    assert_record(
        row,
        tool_name="add_todo",
        risk="WRITE",
        decision="ALLOW",
        result_code=error_code,
        state="NOT_APPLICABLE",
    )
    assert todos(client) == []


def test_h15_record_times_are_attempt_and_finalize_times(client, fake_llm, container, clock):
    conv_id = create_conversation(client)
    now = clock.now()
    fake_llm.queue(tool_response(tool_call("add_todo", title="시각 확인")), "추가했어요.")
    assert send(client, conv_id, "추가").status_code == 201

    (row,) = activity_rows(container)
    assert row["attempted_at"] == now
    assert row["finalized_at"] >= row["attempted_at"]


def test_h15_records_are_per_user(client, fake_llm, container):
    """POL-38: 활동 기록은 본인 데이터. 다른 사용자 기록에 섞이지 않는다."""
    conv_b = create_conversation(client, user="bob")
    fake_llm.queue(tool_response(tool_call("add_todo", title="bob 할 일")), "추가했어요.")
    assert send(client, conv_b, "추가", user="bob").status_code == 201

    assert activity_rows(container, "alice") == []
    (row,) = activity_rows(container, "bob")
    assert row["user_id"] == "bob"
    assert row["conversation_id"] == conv_b


# --- POL-38 / POL-17: 기록 칼럼과 로그 ---------------------------------------


def test_h15_activity_table_has_only_spec_columns():
    assert {c.name for c in ActivityRecordRow.__table__.columns} == SPEC_COLUMNS


def test_h15_records_do_not_store_message_or_tool_input(client, fake_llm, container, clock):
    """POL-38: 도구·등급·판단·대상·결과·시각만 남긴다. 메시지 본문·도구 입력값은 없다."""
    x = seed_todo(client, container, clock, "기한 바꿀 일")
    conv_id = create_conversation(client)
    secret_message = "비밀 메모 본문 7f3a"
    fake_llm.queue(
        tool_response(tool_call("update_todo", todo_id=x["id"], due_date="2026-12-31")),
        "바꿨어요.",
    )
    assert send(client, conv_id, secret_message).status_code == 201

    (row,) = activity_rows(container)
    assert set(row) == SPEC_COLUMNS
    values = " ".join(str(v) for v in row.values())
    assert secret_message not in values
    assert "2026-12-31" not in values, "도구 입력값(기한)은 칼럼에 없다"


def test_h15_logs_during_tool_run_have_no_todo_titles_or_ids(
    client, fake_llm, container, clock, caplog
):
    """POL-17·POL-38·spec 7장: 도구 실행 중 모든 로그에 할 일 제목·id·메시지 본문이 없다."""
    x = seed_todo(client, container, clock, "로그 금지 제목 A")
    conv_id = create_conversation(client)
    caplog.set_level(logging.DEBUG)
    fake_llm.queue(
        tool_response(
            tool_call("add_todo", title="로그 금지 제목 B"),
            tool_call("update_todo", todo_id=x["id"], title="로그 금지 제목 C"),
            tool_call("list_todos"),
        ),
        tool_response(tool_call("delete_todo", todo_id=x["id"])),
        "끝났어요.",
    )
    resp = send(client, conv_id, "로그 금지 본문 D")
    assert resp.status_code == 201, resp.text
    ids = [x["id"]] + [r["target_todo_id"] for r in activity_rows(container) if r["target_todo_id"]]
    assert len(ids) >= 2

    text = "\n".join(
        f"{r.name} {r.getMessage()} {r.__dict__.get('extra', '')}" for r in caplog.records
    )
    assert caplog.records, "로그가 모였어야 한다"
    for forbidden in [
        "로그 금지 제목 A",
        "로그 금지 제목 B",
        "로그 금지 제목 C",
        "로그 금지 본문 D",
    ]:
        assert forbidden not in text
    for todo_id in ids:
        assert todo_id not in text


# --- H-13 (POL-37): 공개 API 경로 -------------------------------------------


def test_h13_unknown_tool_returns_unknown_tool_and_is_recorded_deny(client, fake_llm, container):
    conv_id = create_conversation(client)
    call = tool_call("no_such_tool")
    fake_llm.queue(tool_response(call), "그건 못 해요.")
    assert send(client, conv_id, "이상한 도구").status_code == 201

    assert tool_results(fake_llm)[call.id] == {
        "error": "UNKNOWN_TOOL",
        "message": "알 수 없는 도구예요.",
    }
    (row,) = activity_rows(container)
    assert_record(
        row,
        tool_name="no_such_tool",
        risk=None,
        decision="DENY",
        result_code="UNKNOWN_TOOL",
        state="NOT_APPLICABLE",
    )


def test_h13_registered_tool_removed_from_decision_table_is_denied_and_not_run(
    monkeypatch, settings, fake_llm, clock, monotonic
):
    """spec 5.2: 등록됐지만 판단표에서 DENY면 TOOL_DENIED, 실행하지 않는다."""
    monkeypatch.setitem(policy.DECISIONS, "delete_todo", Decision.DENY)
    with app_client(settings, fake_llm, clock, monotonic) as (c, container):
        x = seed_todo(c, container, clock, "지우면 안 되는 일")
        conv_id = create_conversation(c)
        call = tool_call("delete_todo", todo_id=x["id"])
        fake_llm.queue(tool_response(call), "못 지워요.")
        assert send(c, conv_id, "지워줘").status_code == 201

        assert tool_results(fake_llm)[call.id] == {
            "error": "TOOL_DENIED",
            "message": "이 도구는 쓸 수 없어요.",
        }
        assert [t["id"] for t in todos(c)] == [x["id"]], "실행기가 불리지 않아 할 일이 남는다"
        (row,) = activity_rows(container)
        assert_record(
            row,
            tool_name="delete_todo",
            risk="IRREVERSIBLE",
            decision="DENY",
            result_code="TOOL_DENIED",
            state="NOT_APPLICABLE",
        )


def test_h13_registered_tool_missing_from_decision_table_is_denied(
    monkeypatch, settings, fake_llm, clock, monotonic
):
    """spec 5.2: 등록됐지만 표에 없는 도구는 DENY."""
    monkeypatch.delitem(policy.DECISIONS, "add_todo")
    with app_client(settings, fake_llm, clock, monotonic) as (c, container):
        conv_id = create_conversation(c)
        call = tool_call("add_todo", title="추가되면 안 됨")
        fake_llm.queue(tool_response(call), "못 해요.")
        assert send(c, conv_id, "추가").status_code == 201

        assert tool_results(fake_llm)[call.id]["error"] == "TOOL_DENIED"
        assert todos(c) == []
        (row,) = activity_rows(container)
        assert_record(row, tool_name="add_todo", decision="DENY", result_code="TOOL_DENIED")


# --- H-14 (DH-7): 공개 API 경로 ---------------------------------------------


def _list_result(client, fake_llm, tool: str = "list_todos") -> dict[str, Any]:
    conv_id = create_conversation(client)
    call = tool_call(tool)
    fake_llm.queue(tool_response(call), "목록이에요.")
    assert send(client, conv_id, "목록").status_code == 201
    return tool_results(fake_llm)[call.id]


def test_h14_list_todos_with_51_returns_50_truncated_total_51(client, fake_llm, container, clock):
    seed_many(container, clock, [f"할 일 {i:02d}" for i in range(51)])
    result = _list_result(client, fake_llm)
    assert len(result["items"]) == 50
    assert result["truncated"] is True
    assert result["total"] == 51
    assert len(todos(client)) == 51, "상한은 도구 결과만 자르고 저장된 할 일은 그대로"


def test_h14_list_todos_with_50_is_not_truncated(client, fake_llm, container, clock):
    seed_many(container, clock, [f"할 일 {i:02d}" for i in range(50)])
    result = _list_result(client, fake_llm)
    assert len(result["items"]) == 50
    assert result["truncated"] is False
    assert result["total"] == 50


def test_h14_list_upcoming_uses_the_same_cap(client, fake_llm, container, clock):
    """spec 5.1: KAN-28의 list_upcoming도 50. 오늘(KST 2026-12-12) 마감 51개."""
    seed_many(container, clock, [f"오늘 마감 {i:02d}" for i in range(51)], due="2026-12-12")
    result = _list_result(client, fake_llm, "list_upcoming")
    assert len(result["items"]) == 50
    assert result["truncated"] is True
    assert result["total"] == 51


def test_h14_cap_comes_from_tool_result_cap_setting(fake_llm, clock, monotonic):
    """spec 6장 TOOL_RESULT_CAP (설정 tool_result_cap)."""
    settings = Settings(
        _env_file=None, database_url="sqlite://", llm_provider="fake", tool_result_cap=3
    )
    with app_client(settings, fake_llm, clock, monotonic) as (c, container):
        seed_many(container, clock, [f"할 일 {i}" for i in range(4)])
        result = _list_result(c, fake_llm)
    assert len(result["items"]) == 3
    assert result["truncated"] is True
    assert result["total"] == 4


# --- H-16 (DH-5): 공개 API 경로 ---------------------------------------------


def test_h16_old_records_are_deleted_on_send_other_users_kept(client, fake_llm, container, clock):
    now = clock.now()
    insert_record(container, "alice-91", "alice", now - timedelta(days=91))
    insert_record(container, "alice-90", "alice", now - timedelta(days=90))
    insert_record(container, "bob-91", "bob", now - timedelta(days=91))

    conv_id = create_conversation(client)
    assert send(client, conv_id, "안녕").status_code == 201  # 도구를 쓰지 않는 메시지

    alice_ids = {r["id"] for r in activity_rows(container, "alice")}
    assert "alice-91" not in alice_ids, "91일 전 기록은 지워진다"
    assert "alice-90" in alice_ids, "기준은 attempted_at < now - 90일이라 정확히 90일은 남는다"
    assert {r["id"] for r in activity_rows(container, "bob")} == {"bob-91"}
