"""활동 기록 단위 테스트 (KAN-23 spec 5.3, POL-38)."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta

import pytest

from app.adapters.outbound.clock import FixedClock
from app.adapters.outbound.persistence.migrate import run_migrations
from app.adapters.outbound.persistence.orm import ActivityRecordRow
from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory, build_engine
from app.application.harness.activity import ActivityLog, ActivityRecorder, ActivityState
from app.application.harness.loop import ToolContext
from app.application.harness.policy import PolicyGate
from app.application.harness.registry import Decision, RegistryExecutor, ToolRegistry
from app.application.harness.staging import OpGroup, Skipped, StagedUnitOfWork
from app.application.ports import ToolCall
from app.application.todo_service import TodoService
from app.application.tools import todo_tools

NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)


@pytest.fixture
def uow_factory():
    engine = build_engine("sqlite://")
    run_migrations(engine)
    yield SqlUnitOfWorkFactory(engine)
    engine.dispose()


def _executor(gate: PolicyGate | None = None) -> RegistryExecutor:
    clock = FixedClock(NOW)
    registry = ToolRegistry(todo_tools.definitions(TodoService(clock)))
    return RegistryExecutor(registry, gate or PolicyGate(), ActivityRecorder(), clock)


def _ctx(uow_factory) -> ToolContext:
    log = ActivityLog("req-1")
    return ToolContext("alice", "conv", StagedUnitOfWork(uow_factory), date(2026, 12, 12), log)


def test_records_are_made_before_running_in_call_order(uow_factory):
    ctx = _ctx(uow_factory)
    executor = _executor()
    added = json.loads(executor.execute(ToolCall("c1", "add_todo", {"title": "책"}), ctx))
    executor.execute(ToolCall("c2", "complete_todo", {"todo_id": "없음"}), ctx)
    a, b = ctx.activity.records
    assert (a.seq, a.request_id, a.user_id, a.conversation_id) == (1, "req-1", "alice", "conv")
    assert (a.tool_name, a.risk, a.decision, a.result_code) == ("add_todo", "WRITE", "ALLOW", "OK")
    assert (a.target_todo_id, a.target_title) == (added["todo"]["id"], "책")
    assert a.state is ActivityState.ATTEMPTED and a.attempted_at == NOW
    assert (b.seq, b.result_code, b.target_todo_id) == (2, "TODO_NOT_FOUND", None)


def test_h13_denied_tool_is_recorded_and_not_run(uow_factory):
    ctx = _ctx(uow_factory)
    gate = PolicyGate({"list_todos": Decision.ALLOW})  # delete_todo를 판단표에서 뺐다
    out = json.loads(_executor(gate).execute(ToolCall("c1", "delete_todo", {"todo_id": "x"}), ctx))
    assert out["error"] == "TOOL_DENIED"
    (rec,) = ctx.activity.records
    assert (rec.risk, rec.decision, rec.result_code) == ("IRREVERSIBLE", "DENY", "TOOL_DENIED")
    assert rec.group is None


def test_exception_leaves_attempted_record(uow_factory, monkeypatch):
    ctx = _ctx(uow_factory)
    executor = _executor()

    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(TodoService, "list", boom)
    with pytest.raises(RuntimeError):
        executor.execute(ToolCall("c1", "list_todos", {}), ctx)
    (rec,) = ctx.activity.records
    assert (rec.state, rec.result_code) == (ActivityState.ATTEMPTED, "INTERNAL_ERROR")


def test_no_log_means_no_records(uow_factory):
    ctx = ToolContext("alice", "conv", StagedUnitOfWork(uow_factory), date(2026, 12, 12))
    out = json.loads(_executor().execute(ToolCall("c1", "list_todos", {}), ctx))
    assert out["items"] == []


def _record(log, recorder, name, risk, decision="ALLOW"):
    class _Def:
        def __init__(self, risk):
            self.risk = type("R", (), {"value": risk})()

    return recorder.attempt(
        log, "u", "c", name, _Def(risk) if risk else None, Decision(decision), NOW
    )


def test_finalize_states():
    recorder = ActivityRecorder()
    log = ActivityLog("r")
    applied = _record(log, recorder, "add_todo", "WRITE")
    missing = _record(log, recorder, "update_todo", "WRITE")
    read = _record(log, recorder, "list_todos", "READ")
    failed = _record(log, recorder, "add_todo", "WRITE")
    denied = _record(log, recorder, "nope", None, "DENY")
    kept, skipped = OpGroup("c1"), OpGroup("c1")  # 같은 call id라도 다른 묶음
    recorder.result(applied, {"todo": {"id": "t1", "title": "가"}}, "t1", kept)
    recorder.result(missing, {"todo": {"id": "t2", "title": "나"}}, "t2", skipped)
    recorder.result(read, {"items": []})
    recorder.result(failed, {"error": "INVALID_TITLE", "message": "m"}, "t3")
    recorder.result(denied, {"error": "UNKNOWN_TOOL", "message": "m"})
    later = NOW + timedelta(seconds=3)
    recorder.finalize(log.records, [Skipped(skipped, "TARGET_MISSING")], later)
    assert [r.state.value for r in log.records] == [
        "APPLIED",
        "TARGET_MISSING",
        "NOT_APPLICABLE",
        "NOT_APPLICABLE",
        "NOT_APPLICABLE",
    ]
    assert failed.target_todo_id is None
    assert all(r.finalized_at == later for r in log.records)
    recorder.cancel(log.records, later)
    assert {r.state for r in log.records} == {ActivityState.CANCELLED}


def test_result_clips_long_values():
    recorder = ActivityRecorder()
    log = ActivityLog("r")
    rec = _record(log, recorder, "t", "WRITE")
    recorder.result(rec, {"error": "E" * 50})
    assert rec.result_code == "E" * 32
    rec2 = _record(log, recorder, "t", "WRITE")
    recorder.result(rec2, {"todo": {"id": "i" * 40, "title": "x"}}, "i" * 40)
    assert rec2.target_todo_id is None  # id 칼럼보다 긴 값은 남기지 않는다
    rec3 = _record(log, recorder, "t", "WRITE")
    recorder.result(rec3, {"todo": {"id": "other", "title": "x"}}, "t9")
    assert (rec3.target_todo_id, rec3.target_title) == ("t9", None)


def test_sql_repository_round_trip_and_delete(uow_factory):
    recorder = ActivityRecorder()
    log = ActivityLog("req")
    old = _record(log, recorder, "add_todo", "WRITE")
    old.attempted_at = NOW - timedelta(days=91)
    new = _record(log, recorder, "list_todos", "READ")
    for r in log.records:
        recorder.result(r, {})
    recorder.finalize(log.records, [], NOW)
    with uow_factory(write=True) as uow:
        recorder.save(uow, "u", log.records, NOW)  # 지우기가 먼저라 넣은 91일 전 기록은 남는다
        uow.commit()
    with uow_factory() as uow:
        rows = uow.session.query(ActivityRecordRow).order_by(ActivityRecordRow.seq).all()
        assert [(r.id, r.state, r.attempted_at) for r in rows] == [
            (old.id, "APPLIED", old.attempted_at),
            (new.id, "NOT_APPLICABLE", NOW),
        ]
    with uow_factory(write=True) as uow:
        assert uow.activities.delete_older_than("someone-else", NOW) == 0
        assert uow.activities.delete_older_than("u", NOW - timedelta(days=90)) == 1
        uow.commit()
    with uow_factory() as uow:
        assert [r.id for r in uow.session.query(ActivityRecordRow)] == [new.id]


def test_save_deletes_old_records_of_that_user_even_without_new_records(uow_factory):
    recorder = ActivityRecorder(retention_days=90)
    log = ActivityLog("req")
    for user in ("u", "v"):
        rec = recorder.attempt(log, user, "c", "list_todos", None, Decision.DENY, NOW)
        rec.attempted_at = NOW - timedelta(days=91)
    recorder.cancel(log.records, NOW)
    with uow_factory(write=True) as uow:
        uow.activities.add_many(log.records)
        uow.commit()
    with uow_factory(write=True) as uow:
        recorder.save(uow, "u", [], NOW)
        uow.commit()
    with uow_factory() as uow:
        assert [r.user_id for r in uow.session.query(ActivityRecordRow)] == ["v"]
