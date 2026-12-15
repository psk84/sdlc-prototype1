"""KAN-23 하네스 루프 구조 인수 테스트: H-1, H-2, H-3, H-5, H-6, H-7.

기대값: docs/specs/KAN-23/spec.md 4장(준비 → 루프 → 적용, 4.5 대상 없음), 7장(로그),
8장 H-n 표, 정책서 POL-8·POL-39·8장 `SEND_IN_PROGRESS` 행, 설계서 docs/design/harness.md 7장.
(PR 2) H-5·H-6의 활동 기록 부분: spec 5.3 흐름 3·4, POL-38, DH-4. 기록은 PR #22 본문
"QA에 넘길 것"의 방법(`ActivityRecordRow`를 `container.uow_factory()`로)으로 읽는다.

하네스: PR #18 본문 "QA에 넘길 것"의 방법만 쓴다.
- 동시성 테스트는 파일 SQLite(임시 경로). `settings` 픽스처를 덮는다.
- LLM에서 막아 두기: `FakeStep(wait=threading.Event(), response=...)`.
  10초 안에 놓지 않으면 503이므로 테스트가 멈추지 않는다. 그래도 모든 대기에 시간 제한을 둔다.
- 전송 표시 확인: `SendLeaseRow`(문서에 적힌 import 경로)를 `container.uow_factory()`로 센다.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from typing import Any

import pytest

from app.adapters.outbound.llm.fake import FakeStep
from app.adapters.outbound.persistence.orm import ActivityRecordRow, SendLeaseRow
from app.application.ports import LlmResponse
from app.config import Settings
from tests.acceptance.helpers import (
    add_todo_via_chat,
    assert_error,
    create_conversation,
    h,
    history,
    send,
    todos,
    tool_call,
    tool_response,
)

# 정책서 8장 SEND_IN_PROGRESS 행의 화면 문구 = spec 4.1 default_message
SEND_IN_PROGRESS_TEXT = "앞 메시지에 답하는 중이에요. 답이 온 뒤 다시 보내 주세요."
WAIT_S = 5.0  # 스레드·조건 대기 상한. FakeStep 자체 상한(10초)보다 짧다.


@pytest.fixture
def settings(db) -> Settings:
    # KAN-55 spec 5.1.4: 같은 테스트를 [sqlite](파일 SQLite, 이전과 같음)·[pg]로 돈다
    # PR #18 "QA에 넘길 것": 동시성 테스트는 파일 DB (spec 8장 H-1 "파일 SQLite(임시 경로)")
    return Settings(_env_file=None, database_url=db, llm_provider="fake")


class Background:
    """요청 하나를 다른 스레드에서 보낸다. join은 시간 제한이 있다."""

    def __init__(self, fn: Callable[[], Any]) -> None:
        self.result: Any = None
        self.error: BaseException | None = None

        def run() -> None:
            try:
                self.result = fn()
            except BaseException as exc:  # pragma: no cover - 실패 진단용
                self.error = exc

        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()

    def join(self) -> Any:
        self.thread.join(WAIT_S)
        assert not self.thread.is_alive(), "백그라운드 요청이 시간 안에 끝나지 않았다"
        if self.error is not None:
            raise self.error
        return self.result


def wait_until(cond: Callable[[], bool], what: str) -> None:
    deadline = time.monotonic() + WAIT_S
    while time.monotonic() < deadline:
        if cond():
            return
        time.sleep(0.01)
    raise AssertionError(f"시간 안에 조건이 채워지지 않았다: {what}")


def wait_llm_calls(fake_llm, n: int) -> None:
    wait_until(lambda: len(fake_llm.calls) >= n, f"LLM 호출 {n}번")


def lease_count(container, user: str) -> int:
    with container.uow_factory() as uow:
        return uow.session.query(SendLeaseRow).filter_by(user_id=user).count()


def activity_rows(container, user: str = "alice") -> list[dict[str, Any]]:
    """PR #22 "QA에 넘길 것": 활동 기록 읽기."""
    with container.uow_factory() as uow:
        rows = (
            uow.session.query(ActivityRecordRow)
            .filter(ActivityRecordRow.user_id == user)
            .order_by(ActivityRecordRow.attempted_at, ActivityRecordRow.seq)
            .all()
        )
        out = [
            {c.name: getattr(r, c.name) for c in ActivityRecordRow.__table__.columns} for r in rows
        ]
        uow.session.expunge_all()
    return out


def user_messages(client, conv_id: str, user: str = "alice") -> list[dict]:
    return [m for m in history(client, conv_id, user) if m["role"] == "user"]


# --- H-1 (P-1) -------------------------------------------------------------


def test_h1_other_user_patch_is_not_blocked_while_llm_waits(client, fake_llm):
    """A가 add_todo 뒤 LLM을 기다리는 동안 B의 PATCH가 1초 안에 200. 놓으면 A 201, 할 일 1개."""
    bob_conv = create_conversation(client, user="bob")
    bob_todo = add_todo_via_chat(client, fake_llm, bob_conv, "보고서 쓰기", user="bob")
    calls_before = len(fake_llm.calls)

    a_conv = create_conversation(client, user="alice")
    gate = threading.Event()
    fake_llm.queue(tool_response(tool_call("add_todo", title="우유 사기")))
    fake_llm.extend([FakeStep(wait=gate, response=LlmResponse(text="추가했어요."))])
    try:
        a = Background(lambda: send(client, a_conv, "우유 사기 추가해줘", user="alice"))
        wait_llm_calls(fake_llm, calls_before + 2)  # 도구 실행 뒤 두 번째 LLM 호출에서 대기 중

        started = time.monotonic()
        resp = client.patch(
            f"/v1/todos/{bob_todo['id']}", json={"title": "보고서 마감"}, headers=h("bob")
        )
        elapsed = time.monotonic() - started
        assert resp.status_code == 200, resp.text
        assert resp.json()["title"] == "보고서 마감"
        assert elapsed < 1.0, f"B의 PATCH가 {elapsed:.2f}초 걸렸다"
        assert a.thread.is_alive(), "A는 아직 LLM에서 기다리고 있어야 한다"
    finally:
        gate.set()

    a_resp = a.join()
    assert a_resp.status_code == 201, a_resp.text
    alice_todos = todos(client, "alice")
    assert [t["title"] for t in alice_todos] == ["우유 사기"]
    assert [t["title"] for t in todos(client, "bob")] == ["보고서 마감"]


# --- H-2 (POL-39) ----------------------------------------------------------


def _block_first_send(client, fake_llm, conv_id: str, user: str = "alice"):
    gate = threading.Event()
    fake_llm.extend([FakeStep(wait=gate, response=LlmResponse(text="첫 답"))])
    first = Background(lambda: send(client, conv_id, "첫 메시지", user=user))
    wait_llm_calls(fake_llm, 1)
    return gate, first


def test_h2_same_user_second_send_same_conversation_gets_409(client, fake_llm):
    conv_id = create_conversation(client)
    gate, first = _block_first_send(client, fake_llm, conv_id)
    try:
        second = send(client, conv_id, "두 번째 메시지")
        assert_error(second, 409, "SEND_IN_PROGRESS")
        assert second.json()["error"]["message"] == SEND_IN_PROGRESS_TEXT
        assert len(fake_llm.calls) == 1, "409는 LLM을 부르지 않는다"
    finally:
        gate.set()

    assert first.join().status_code == 201
    assert len(fake_llm.calls) == 1
    contents = [m["content"] for m in user_messages(client, conv_id)]
    assert contents == ["첫 메시지"], "두 번째 메시지는 저장되지 않고 사용량은 1"


def test_h2_same_user_other_conversation_also_gets_409(client, fake_llm):
    """전송 표시는 사용자 단위(SQ-5, POL-39)."""
    conv_a = create_conversation(client)
    conv_b = create_conversation(client)
    gate, first = _block_first_send(client, fake_llm, conv_a)
    try:
        second = send(client, conv_b, "다른 대화에서")
        assert_error(second, 409, "SEND_IN_PROGRESS")
        assert len(fake_llm.calls) == 1
    finally:
        gate.set()

    assert first.join().status_code == 201
    assert history(client, conv_b) == []
    assert [m["content"] for m in user_messages(client, conv_a)] == ["첫 메시지"]


def test_h2_after_first_send_finishes_user_can_send_again(client, fake_llm, container):
    """POL-39 "앞 요청이 끝나면 다시 보낼 수 있다"."""
    conv_id = create_conversation(client)
    gate, first = _block_first_send(client, fake_llm, conv_id)
    try:
        assert_error(send(client, conv_id, "기다리는 중"), 409, "SEND_IN_PROGRESS")
    finally:
        gate.set()
    assert first.join().status_code == 201
    assert lease_count(container, "alice") == 0

    again = send(client, conv_id, "다시 보냄")
    assert again.status_code == 201, again.text
    assert [m["content"] for m in user_messages(client, conv_id)] == ["첫 메시지", "다시 보냄"]


# --- H-3 -------------------------------------------------------------------


def test_h3_different_users_send_at_the_same_time_both_201(client, fake_llm):
    conv_a = create_conversation(client, user="alice")
    conv_b = create_conversation(client, user="bob")
    gate = threading.Event()
    fake_llm.extend(
        [
            FakeStep(wait=gate, response=LlmResponse(text="답 1")),
            FakeStep(wait=gate, response=LlmResponse(text="답 2")),
        ]
    )
    try:
        a = Background(lambda: send(client, conv_a, "alice 메시지", user="alice"))
        b = Background(lambda: send(client, conv_b, "bob 메시지", user="bob"))
        wait_llm_calls(fake_llm, 2)  # 두 요청이 동시에 LLM에서 기다린다
    finally:
        gate.set()

    ra, rb = a.join(), b.join()
    assert ra.status_code == 201, ra.text
    assert rb.status_code == 201, rb.text
    assert [m["content"] for m in user_messages(client, conv_a, "alice")] == ["alice 메시지"]
    assert [m["content"] for m in user_messages(client, conv_b, "bob")] == ["bob 메시지"]


# --- H-5 (POL-8, AC5-3) ----------------------------------------------------


def test_h5_llm_error_after_add_todo_saves_nothing_and_frees_lease(client, fake_llm, container):
    conv_id = create_conversation(client)
    fake_llm.queue(tool_response(tool_call("add_todo", title="우유 사기")))
    fake_llm.extend([FakeStep(error=TimeoutError())])

    resp = send(client, conv_id, "우유 사기 추가해줘")
    assert_error(resp, 503, "LLM_UNAVAILABLE")
    assert todos(client) == [], "도구로 추가한 할 일은 반영되지 않는다"
    assert history(client, conv_id) == [], "사용자 메시지도 저장되지 않는다"
    assert lease_count(container, "alice") == 0, "전송 표시가 남지 않는다"

    # 표시가 풀렸으므로 시계를 움직이지 않아도 바로 다시 보낼 수 있다
    again = send(client, conv_id, "다시")
    assert again.status_code == 201, again.text


def test_h5_llm_error_after_add_todo_records_one_cancelled_activity(client, fake_llm, container):
    """(PR 2) spec 8장 H-5 "활동 기록 1건 CANCELLED", 5.3 흐름 2·4."""
    conv_id = create_conversation(client)
    fake_llm.queue(tool_response(tool_call("add_todo", title="우유 사기")))
    fake_llm.extend([FakeStep(error=TimeoutError())])

    resp = send(client, conv_id, "우유 사기 추가해줘")
    assert_error(resp, 503, "LLM_UNAVAILABLE")
    assert todos(client) == []

    (row,) = activity_rows(container)
    assert row["state"] == "CANCELLED"
    assert row["tool_name"] == "add_todo"
    assert row["risk"] == "WRITE"
    assert row["decision"] == "ALLOW"
    assert row["result_code"] == "OK", "실행은 됐고 적용만 취소됐다"
    assert row["target_title"] == "우유 사기"
    assert row["conversation_id"] == conv_id


# --- H-6 (DH-4, W-4) -------------------------------------------------------


def _h6_run(client, fake_llm, caplog):
    conv_id = create_conversation(client)
    x = add_todo_via_chat(client, fake_llm, conv_id, "지워질 할 일")
    calls_before = len(fake_llm.calls)

    gate = threading.Event()
    fake_llm.queue(tool_response(tool_call("update_todo", todo_id=x["id"], title="새 제목")))
    fake_llm.extend(
        [FakeStep(wait=gate, response=tool_response(tool_call("add_todo", title="새 할 일 Y")))]
    )
    fake_llm.queue("처리했어요.")
    caplog.set_level(logging.INFO, logger="app.chat")
    try:
        req = Background(lambda: send(client, conv_id, "고치고 추가해줘"))
        wait_llm_calls(fake_llm, calls_before + 2)  # update_todo 실행 뒤 대기 중
        deleted = client.delete(f"/v1/todos/{x['id']}", headers=h())
        assert deleted.status_code == 204, deleted.text
    finally:
        gate.set()
    return x, req.join()


def test_h6_group_with_missing_target_is_skipped_other_groups_applied(client, fake_llm, caplog):
    x, resp = _h6_run(client, fake_llm, caplog)
    assert resp.status_code == 201, resp.text
    remaining = todos(client)
    assert [t["title"] for t in remaining] == ["새 할 일 Y"]
    assert x["id"] not in {t["id"] for t in remaining}


def test_h6_skip_is_logged_without_todo_id_or_title(client, fake_llm, caplog):
    x, resp = _h6_run(client, fake_llm, caplog)
    assert resp.status_code == 201, resp.text
    chat_lines = [r.getMessage() for r in caplog.records if r.name == "app.chat"]
    assert "tool group skipped reason=target_missing tool=update_todo" in chat_lines
    everything = "\n".join(r.getMessage() for r in caplog.records)
    assert x["id"] not in everything
    assert "지워질 할 일" not in everything
    assert "새 제목" not in everything


def test_h6_missing_target_is_recorded_as_target_missing(client, fake_llm, caplog, container):
    """(PR 2) spec 8장 H-6 "X 기록 TARGET_MISSING", 5.3 흐름 3, DH-4 "활동 기록에 대상 없음"."""
    x, resp = _h6_run(client, fake_llm, caplog)
    assert resp.status_code == 201, resp.text
    (y,) = todos(client)

    rows = activity_rows(container)
    groups: dict[str, list[dict]] = {}
    for r in rows:
        groups.setdefault(r["request_id"], []).append(r)
    (h6,) = [g for g in groups.values() if any(r["tool_name"] == "update_todo" for r in g)]
    h6.sort(key=lambda r: r["seq"])
    assert [r["tool_name"] for r in h6] == ["update_todo", "add_todo"]
    update, add = h6
    assert update["state"] == "TARGET_MISSING"
    assert update["target_todo_id"] == x["id"]
    assert update["risk"] == "WRITE"
    assert update["decision"] == "ALLOW"
    assert add["state"] == "APPLIED"
    assert add["target_todo_id"] == y["id"]
    assert add["target_title"] == "새 할 일 Y"


# --- H-7 (필드 단위) -------------------------------------------------------


def test_h7_field_level_update_keeps_screen_title_and_assistant_due_date(client, fake_llm):
    conv_id = create_conversation(client)
    x = add_todo_via_chat(client, fake_llm, conv_id, "원래 제목", due_date="2026-12-20")
    calls_before = len(fake_llm.calls)

    gate = threading.Event()
    fake_llm.queue(tool_response(tool_call("update_todo", todo_id=x["id"], due_date="2026-12-25")))
    fake_llm.extend([FakeStep(wait=gate, response=LlmResponse(text="기한을 바꿨어요."))])
    try:
        req = Background(lambda: send(client, conv_id, "기한 25일로"))
        wait_llm_calls(fake_llm, calls_before + 2)
        patched = client.patch(f"/v1/todos/{x['id']}", json={"title": "화면 제목"}, headers=h())
        assert patched.status_code == 200, patched.text
    finally:
        gate.set()

    assert req.join().status_code == 201
    (after,) = [t for t in todos(client) if t["id"] == x["id"]]
    assert after["title"] == "화면 제목", "화면에서 고친 제목을 덮어쓰지 않는다"
    assert after["due_date"] == "2026-12-25", "비서가 바꾼 기한은 적용된다"
