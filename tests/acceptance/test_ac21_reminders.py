"""S21 리마인더 보내기 인수 테스트 (KAN-49 PR 3b): AC21-2(메시지 한 번), AC21-4(완료·지운 할 일은
메시지 없음), AC21-5(늦은 알림·놓침·시작 확인), AC21-9(메시지를 남길 대화), W-8(답하는 중 미룸),
리드 G2 위임 결정(계획서 07:52 행: 완료와 확인 작업은 서로 덮어쓰지 않는다).
동시 확인과 ①·② 사이 변경은 `test_ac21_concurrency.py`.

기대값: docs/specs/KAN-47/spec.md 3.1·3.2(상태 바뀜, "알림 메시지는 보낼 때의 제목"),
6.1(확인 한 번, 결과 칸), 6.2(늦은 알림·놓침 경계), 6.3(대화 고르기), 6.4(문장 고정),
6.5(시작 확인), 6.6(경합 표, 마지막 행 2026-12-15 결정), 9.2, 12장(로그), 14장 매핑,
16장 W-6·W-7·W-8·W-9·W-11·W-12·W-16, 17.1 SQ-1, 정책서 POL-16·POL-17·POL-51·POL-52,
기획서 AC21-2·4·5·9. `GET /v1/reminders`(5.3, `AC21-1` `upcoming`, `AC21-5` `fired[]`)는
PR 3c 몫이라 여기서 보지 않는다(D-9 분할).

하네스: 공개 HTTP API, FakeLlm 각본, FixedClock, CLAUDE.md "가짜 어댑터 사용법"의
"알림 있는 할 일 직접 넣기 (KAN-49)", "알림 보내기 (KAN-49 3b)", "반복 할 일 직접 넣기",
"할 일 직접 넣기"만 쓴다. `RunResult`는 PR #46 "QA에 넘길 것"의 import.
애플리케이션 코드와 Dev의 단위·API 테스트는 읽지 않았다.

시계는 FixedClock 기본값 2026-12-12 12:00 KST(03:00Z). 알림 시각은 그 뒤로 정하고 시계를 옮긴다.
"""

from __future__ import annotations

import logging
import time
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.adapters.outbound.llm.fake import FakeLlm
from app.application.reminder_service import RunResult
from app.config import Settings
from app.domain.models import ReminderState
from app.main import create_app
from tests.acceptance.helpers import (
    chat_with_tool,
    create_conversation,
    h,
    history,
    parse_utc,
    send,
    todos,
    tool_call,
)

REMIND_KST = "2026-12-13T09:00:00+09:00"  # spec 14장 AC21-1 각본
REMIND_UTC = datetime(2026, 12, 13, 0, 0, tzinfo=UTC)
LATE_TEXT = "늦은 알림: 보고서 (12월 13일 09:00 알림)"  # spec 14장 AC21-5
NORMAL_TEXT = "알림: 보고서"  # spec 6.4


# 도우미 ---------------------------------------------------------------------------


def seed(container, title: str, due: str | None = None, repeat=None, *, user="alice", **rem) -> str:
    """CLAUDE.md "알림 있는 할 일 직접 넣기 (KAN-49)"."""
    with container.uow_factory() as uow:
        todo = container.todo_service.add(uow, user, title, due, repeat, **rem)
        uow.commit()
    return todo.id


def stored(container, todo_id: str, user: str = "alice"):
    with container.uow_factory() as uow:
        return uow.todos.get(todo_id, user)


def run(container) -> RunResult:
    return container.reminders.run_due()


def notices(client, conv_id: str, user: str = "alice") -> list[dict[str, Any]]:
    return [m for m in history(client, conv_id, user) if m["role"] == "notice"]


def conversations(client, user: str = "alice") -> list[dict[str, Any]]:
    resp = client.get("/v1/conversations", params={"limit": 100}, headers=h(user))
    assert resp.status_code == 200, resp.text
    return resp.json()["items"]


def all_notices(client, user: str = "alice") -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for conv in conversations(client, user):
        out.extend(notices(client, conv["id"], user))
    return out


def item(client, todo_id: str, user: str = "alice") -> dict[str, Any]:
    (found,) = [t for t in todos(client, user) if t["id"] == todo_id]
    return found


def lease(container, user: str, now: datetime, expires: datetime) -> None:
    """CLAUDE.md "알림 보내기": 전송 표시를 직접 넣는다(W-8 미룸 재현)."""
    with container.uow_factory(write=True) as uow:
        uow.send_leases.acquire(user, f"lease-{user}", now, expires)
        uow.commit()


def complete_via_chat(client, fake_llm, conv_id: str, todo_id: str) -> dict[str, Any]:
    _, result = chat_with_tool(
        client, fake_llm, conv_id, tool_call("complete_todo", todo_id=todo_id)
    )
    return result


# AC21-2 알림 시각이 되면 메시지 하나, 상태 SENT -------------------------------------


def test_ac21_2_reminder_set_in_chat_sends_one_notice_to_that_conversation(
    client, fake_llm, container, clock
):
    # Given AC21-1 각본: 할 일 "보고서", 대화에서 update_todo{remind_at: 내일 09:00 KST}
    todo_id = seed(container, "보고서")
    conv_id = create_conversation(client)
    _, result = chat_with_tool(
        client,
        fake_llm,
        conv_id,
        tool_call("update_todo", todo_id=todo_id, remind_at=REMIND_KST),
        final_text="내일 오전 9시에 알려 드릴게요.",
        content="보고서 내일 오전 9시에 알려줘",
    )
    assert result["todo"]["reminder_state"] == "SCHEDULED"
    before = history(client, conv_id)
    llm_calls = len(fake_llm.calls)

    # When clock.set(2026-12-13T00:00:05Z) 뒤 run_due() 2번
    t = datetime(2026, 12, 13, 0, 0, 5, tzinfo=UTC)
    clock.set(t)
    first = run(container)
    second = run(container)

    # Then 결과: 첫 번째 보냄 1(늦지 않음), 두 번째는 할 일 없음
    assert first == RunResult(sent=1)
    assert second == RunResult()
    # 그 대화에 role=notice "알림: 보고서" 1개, ai_generated false, 시각 t
    after = history(client, conv_id)
    assert after[: len(before)] == before
    (notice,) = after[len(before) :]
    assert (notice["role"], notice["content"], notice["ai_generated"]) == (
        "notice",
        NORMAL_TEXT,
        False,
    )
    assert parse_utc(notice["created_at"]) == t
    # 상태 SENT, 보낸 시각 t, 남긴 대화 (3.1)
    assert item(client, todo_id)["reminder_state"] == "SENT"
    todo = stored(container, todo_id)
    assert todo.reminder_state is ReminderState.SENT
    assert todo.reminder_fired_at.astimezone(UTC) == t
    assert todo.reminder_conversation_id == conv_id
    # LLM 호출 없음 (POL-52)
    assert len(fake_llm.calls) == llm_calls


def test_ac21_2_notice_does_not_change_the_todo(client, container, clock):
    # POL-51: 알림 메시지는 할 일을 바꾸지 않는다 (상태·제목·기한·알림 시각 그대로)
    todo_id = seed(container, "보고서", "2026-12-20", remind_at=REMIND_KST)
    create_conversation(client)
    before = item(client, todo_id)
    clock.set(REMIND_UTC + timedelta(seconds=5))
    assert run(container) == RunResult(sent=1)
    after = item(client, todo_id)
    assert after["reminder_state"] == "SENT"
    for key in ("title", "status", "due_date", "remind_at", "completed_at", "created_at"):
        assert after[key] == before[key], key


def test_ac21_2_notice_does_not_count_toward_daily_limit(client, container, clock):
    # 오늘 role=user 메시지 수 그대로 (POL-16, 6.1): 99개 보낸 뒤 알림이 와도 100번째는 되고
    # 101번째만 429
    conv_id = create_conversation(client)
    for i in range(99):
        assert send(client, conv_id, f"메시지 {i}").status_code == 201
    seed(container, "보고서", remind_in_minutes=1)
    clock.advance(minutes=1, seconds=5)
    assert run(container) == RunResult(sent=1)
    assert [m["content"] for m in notices(client, conv_id)] == [NORMAL_TEXT]

    assert send(client, conv_id, "백 번째").status_code == 201
    resp = send(client, conv_id, "백한 번째")
    assert resp.status_code == 429, resp.text
    assert resp.json()["error"]["code"] == "DAILY_LIMIT_EXCEEDED"


def test_ac21_2_notice_is_not_put_into_llm_context(client, fake_llm, container, clock):
    # W-12, 6.4: 알림 메시지는 LLM 맥락에 넣지 않는다
    conv_id = create_conversation(client)
    seed(container, "보고서", remind_at=REMIND_KST, reminder_conversation_id=conv_id)
    clock.set(REMIND_UTC + timedelta(seconds=5))
    assert run(container) == RunResult(sent=1)

    fake_llm.queue("네")
    assert send(client, conv_id, "그거 끝냈어").status_code == 201
    contents = [m.content for m in fake_llm.calls[-1].messages]
    assert all(NORMAL_TEXT not in (c or "") for c in contents), contents
    assert any("그거 끝냈어" in (c or "") for c in contents)


def test_ac21_2_not_sent_before_time_and_sent_exactly_at_time(client, container, clock):
    conv_id = create_conversation(client)
    todo_id = seed(container, "보고서", remind_at=REMIND_KST)

    # 1초 전: due 아님 (remind_at <= now 조건, 6.1 ①)
    clock.set(REMIND_UTC - timedelta(seconds=1))
    assert run(container) == RunResult()
    assert notices(client, conv_id) == []
    assert item(client, todo_id)["reminder_state"] == "SCHEDULED"

    # 정각: 늦음 0 → 보통 알림
    clock.set(REMIND_UTC)
    assert run(container) == RunResult(sent=1)
    assert [m["content"] for m in notices(client, conv_id)] == [NORMAL_TEXT]
    assert item(client, todo_id)["reminder_state"] == "SENT"


def test_ac21_2_notice_uses_title_at_send_time(client, container, clock):
    # 3.2: 제목을 고쳐도 알림 칸은 그대로, 알림 메시지는 보낼 때의 제목
    conv_id = create_conversation(client)
    todo_id = seed(container, "보고서", remind_at=REMIND_KST)
    resp = client.patch(f"/v1/todos/{todo_id}", json={"title": "주간 보고서"}, headers=h())
    assert resp.status_code == 200, resp.text
    clock.set(REMIND_UTC + timedelta(seconds=5))
    assert run(container) == RunResult(sent=1)
    assert [m["content"] for m in notices(client, conv_id)] == ["알림: 주간 보고서"]


def test_ac21_2_each_reminder_once_and_other_users_separately(client, container, clock):
    # 여러 알림·여러 사용자: 알림마다 메시지 하나, 자기 대화에만
    alice_conv = create_conversation(client)
    bob_conv = create_conversation(client, "bob")
    seed(container, "보고서", remind_at=REMIND_KST)
    seed(container, "회의록", remind_at="2026-12-13T09:01:00+09:00")
    seed(container, "견적서", remind_at=REMIND_KST, user="bob")
    clock.set(REMIND_UTC + timedelta(minutes=2))
    assert run(container) == RunResult(sent=3)
    assert run(container) == RunResult()
    assert sorted(m["content"] for m in notices(client, alice_conv)) == [
        "알림: 보고서",
        "알림: 회의록",
    ]
    assert [m["content"] for m in notices(client, bob_conv, "bob")] == ["알림: 견적서"]


def test_ac21_2_new_time_after_sent_schedules_and_sends_again(client, container, clock):
    # 3.2 1행·6.6 2행: 보낸 뒤 새 시각을 정하면 새 SCHEDULED, 그 시각에 다시 한 번
    conv_id = create_conversation(client)
    todo_id = seed(container, "보고서", remind_at=REMIND_KST)
    clock.set(REMIND_UTC + timedelta(seconds=5))
    assert run(container) == RunResult(sent=1)

    resp = client.patch(
        f"/v1/todos/{todo_id}", json={"remind_at": "2026-12-13T10:00:00+09:00"}, headers=h()
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["reminder_state"] == "SCHEDULED"
    todo = stored(container, todo_id)
    assert todo.reminder_fired_at is None
    assert run(container) == RunResult()

    clock.set(REMIND_UTC + timedelta(hours=1, seconds=5))
    assert run(container) == RunResult(sent=1)
    assert run(container) == RunResult()
    assert [m["content"] for m in notices(client, conv_id)] == [NORMAL_TEXT, NORMAL_TEXT]


def test_ac21_2_logs_have_ids_but_no_titles(client, container, clock, caplog):
    # 12장·POL-17: 제목·알림 문장은 로그에 없고, 할 일 id와 결과 수만 남는다
    create_conversation(client)
    missed_id = seed(container, "비밀 회의록", remind_in_minutes=1)  # 12-12 03:01Z
    sent_id = seed(container, "비밀 보고서", remind_at="2026-12-13T12:00:00+09:00")
    bob_id = seed(container, "비밀 견적서", remind_at="2026-12-13T12:00:00+09:00", user="bob")
    now = datetime(2026, 12, 13, 3, 2, tzinfo=UTC)  # 회의록 24h1m 늦음, 보고서 2분
    clock.set(now)
    lease(container, "bob", now, now + timedelta(seconds=90))

    with caplog.at_level(logging.INFO):
        assert run(container) == RunResult(sent=1, missed=1, deferred=1)
    text = "\n".join(r.getMessage() for r in caplog.records)
    assert f"reminder sent todo={sent_id} late=false" in text
    assert f"reminder missed todo={missed_id}" in text
    assert f"reminder deferred todo={bob_id} reason=send_in_progress" in text
    assert "reminder run sent=1 missed=1 deferred=1 skipped=0 failed=0" in text
    for secret in ("비밀", "알림:", "보고서", "회의록", "견적서"):
        assert secret not in text, secret


def test_ac21_2_run_with_nothing_to_do_logs_no_summary(container, caplog):
    # 12장: 요약 로그는 하나라도 0이 아닐 때만
    with caplog.at_level(logging.INFO):
        assert run(container) == RunResult()
    assert not [r for r in caplog.records if "reminder run" in r.getMessage()]


# AC21-4 완료하거나 지운 할 일은 메시지 없음 ------------------------------------------


def test_ac21_4_completed_and_deleted_todos_get_no_notice(client, fake_llm, container, clock):
    # spec 14장: 알림 2개(A, B), A는 complete_todo 각본, B는 DELETE, 시각 지나게 하고 run_due()
    conv_id = create_conversation(client)
    a = seed(container, "보고서", remind_at=REMIND_KST)
    b = seed(container, "회의록", remind_at=REMIND_KST)
    result = complete_via_chat(client, fake_llm, conv_id, a)
    assert result["todo"]["status"] == "DONE"
    assert client.delete(f"/v1/todos/{b}", headers=h()).status_code == 204

    clock.set(REMIND_UTC + timedelta(minutes=1))
    assert run(container) == RunResult()
    assert item(client, a)["reminder_state"] == "CANCELLED"
    assert [t["id"] for t in todos(client)] == [a]
    assert all_notices(client) == []


@pytest.mark.parametrize("hours_late", [0, 3, 25])
def test_ac21_4_completed_reminder_never_sent_however_late(client, container, clock, hours_late):
    # CANCELLED는 늦은 알림·놓침 처리 대상도 아니다 (3.2 마지막 행)
    create_conversation(client)
    todo_id = seed(container, "보고서", remind_at=REMIND_KST)
    with container.uow_factory(write=True) as uow:
        container.todo_service.complete(uow, "alice", todo_id)
        uow.commit()
    clock.set(REMIND_UTC + timedelta(hours=hours_late, seconds=5))
    assert run(container) == RunResult()
    assert all_notices(client) == []
    assert item(client, todo_id)["reminder_state"] == "CANCELLED"
    assert stored(container, todo_id).reminder_fired_at is None


def test_ac21_4_turned_off_reminder_gets_no_notice(client, container, clock):
    create_conversation(client)
    todo_id = seed(container, "보고서", remind_at=REMIND_KST)
    resp = client.patch(f"/v1/todos/{todo_id}", json={"remind_at": None}, headers=h())
    assert resp.status_code == 200, resp.text
    clock.set(REMIND_UTC + timedelta(minutes=1))
    assert run(container) == RunResult()
    assert all_notices(client) == []


def test_ac21_4_moved_reminder_is_not_sent_at_old_time(client, container, clock):
    # 6.6 2행: 수정이 먼저면 옛 시각에는 보내지 않고 새 시각에 보낸다
    conv_id = create_conversation(client)
    todo_id = seed(container, "보고서", remind_at=REMIND_KST)
    resp = client.patch(
        f"/v1/todos/{todo_id}", json={"remind_at": "2026-12-13T10:00:00+09:00"}, headers=h()
    )
    assert resp.status_code == 200, resp.text
    clock.set(REMIND_UTC + timedelta(minutes=1))
    assert run(container) == RunResult()
    clock.set(REMIND_UTC + timedelta(hours=1))
    assert run(container) == RunResult(sent=1)
    assert [m["content"] for m in notices(client, conv_id)] == [NORMAL_TEXT]


# G2 위임 결정 (계획서 07:52, spec 6.6 마지막 행, 17.1 SQ-1)
# 완료와 확인 작업은 서로 덮어쓰지 않는다


@pytest.mark.parametrize(
    ("late", "state"),
    [(timedelta(seconds=5), "SENT"), (timedelta(hours=24, minutes=1), "MISSED")],
    ids=["sent", "missed"],
)
def test_ac21_4_g2_completing_after_job_keeps_sent_or_missed_and_todo_is_done(
    client, fake_llm, container, clock, late, state
):
    # 확인이 먼저 SENT·MISSED를 커밋했으면 완료의 취소는 0행이라 그 값이 남고 할 일은 DONE
    conv_id = create_conversation(client)
    todo_id = seed(container, "보고서", remind_at=REMIND_KST)
    clock.set(REMIND_UTC + late)
    run(container)
    fired_at = stored(container, todo_id).reminder_fired_at

    result = complete_via_chat(client, fake_llm, conv_id, todo_id)
    assert result["todo"]["status"] == "DONE"
    got = item(client, todo_id)
    assert (got["status"], got["reminder_state"], got["remind_at"]) == (
        "DONE",
        state,
        "2026-12-13T00:00:00Z",
    )
    assert stored(container, todo_id).reminder_fired_at == fired_at
    assert run(container) == RunResult()


def test_ac21_4_g2_completing_directly_after_sent_keeps_sent(client, container, clock):
    # 완료 경로 셋 중 서비스 직접 호출(API 완료 경로가 지나는 저장)
    create_conversation(client)
    todo_id = seed(container, "보고서", remind_at=REMIND_KST)
    clock.set(REMIND_UTC + timedelta(seconds=5))
    assert run(container) == RunResult(sent=1)
    with container.uow_factory(write=True) as uow:
        done = container.todo_service.complete(uow, "alice", todo_id)
        uow.commit()
    assert done.todo.reminder_state is ReminderState.SENT
    assert stored(container, todo_id).reminder_state is ReminderState.SENT
    assert item(client, todo_id)["status"] == "DONE"


def test_ac21_4_g2_completing_first_means_job_skips_and_cancelled_stays(
    client, fake_llm, container, clock
):
    # 완료가 먼저면 claim이 0행 → 메시지 없음, CANCELLED 그대로
    conv_id = create_conversation(client)
    todo_id = seed(container, "보고서", remind_at=REMIND_KST)
    clock.set(REMIND_UTC + timedelta(seconds=5))
    complete_via_chat(client, fake_llm, conv_id, todo_id)
    assert run(container) == RunResult()
    assert notices(client, conv_id) == []
    got = item(client, todo_id)
    assert (got["status"], got["reminder_state"]) == ("DONE", "CANCELLED")


def test_ac21_2_g2_editing_title_or_due_after_sent_does_not_resend(
    client, fake_llm, container, clock
):
    # 6.6 마지막 행·9.2: 알림 칸을 바꾸지 않은 저장(제목·기한)은 알림 칸을 쓰지 않는다
    conv_id = create_conversation(client)
    todo_id = seed(container, "보고서", remind_at=REMIND_KST)
    clock.set(REMIND_UTC + timedelta(seconds=5))
    assert run(container) == RunResult(sent=1)

    resp = client.patch(
        f"/v1/todos/{todo_id}", json={"title": "보고서 v2", "due_date": "2026-12-20"}, headers=h()
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["reminder_state"] == "SENT"
    _, result = chat_with_tool(
        client, fake_llm, conv_id, tool_call("update_todo", todo_id=todo_id, title="보고서 v3")
    )
    assert result["todo"]["reminder_state"] == "SENT"

    assert run(container) == RunResult()
    assert [m["content"] for m in notices(client, conv_id)] == [NORMAL_TEXT]
    assert stored(container, todo_id).reminder_state is ReminderState.SENT


def test_ac21_4_g2_deleting_after_sent_keeps_the_notice(client, container, clock):
    # 6.6 "확인이 먼저면 메시지가 남고 할 일이 지워짐", W-11
    conv_id = create_conversation(client)
    todo_id = seed(container, "보고서", remind_at=REMIND_KST)
    clock.set(REMIND_UTC + timedelta(seconds=5))
    assert run(container) == RunResult(sent=1)
    assert client.delete(f"/v1/todos/{todo_id}", headers=h()).status_code == 204
    assert todos(client) == []
    assert [m["content"] for m in notices(client, conv_id)] == [NORMAL_TEXT]
    assert run(container) == RunResult()


# AC21-5 늦은 알림과 놓침 ------------------------------------------------------------


@pytest.mark.parametrize(
    "late",
    [timedelta(minutes=4, seconds=59), timedelta(seconds=0)],
    ids=["4m59s", "on_time"],
)
def test_ac21_5_under_five_minutes_late_is_normal_notice(client, container, clock, late):
    conv_id = create_conversation(client)
    todo_id = seed(container, "보고서", remind_at=REMIND_KST)
    clock.set(REMIND_UTC + late)
    assert run(container) == RunResult(sent=1)
    assert [m["content"] for m in notices(client, conv_id)] == [NORMAL_TEXT]
    assert item(client, todo_id)["reminder_state"] == "SENT"


@pytest.mark.parametrize(
    "late",
    [
        timedelta(minutes=5),
        timedelta(hours=1),
        timedelta(hours=23, minutes=59),
        timedelta(hours=24),
    ],
    ids=["5m", "1h", "23h59m", "24h_exact"],
)
def test_ac21_5_five_minutes_to_24_hours_late_is_late_notice(client, container, clock, late):
    # 6.2: 5분 이상 24시간 이하 → SENT + 늦은 알림.
    # 정확히 5분은 늦은 알림, 정확히 24시간은 보냄(W-7)
    conv_id = create_conversation(client)
    todo_id = seed(container, "보고서", remind_at=REMIND_KST)
    t = REMIND_UTC + late
    clock.set(t)
    assert run(container) == RunResult(sent=1, late=1)
    (notice,) = notices(client, conv_id)
    assert (notice["content"], notice["ai_generated"]) == (LATE_TEXT, False)
    assert parse_utc(notice["created_at"]) == t
    assert item(client, todo_id)["reminder_state"] == "SENT"
    assert stored(container, todo_id).reminder_fired_at.astimezone(UTC) == t
    assert run(container) == RunResult()


@pytest.mark.parametrize(
    "late",
    [timedelta(hours=24, seconds=1), timedelta(hours=24, minutes=1), timedelta(days=3)],
    ids=["24h1s", "24h1m", "3d"],
)
def test_ac21_5_over_24_hours_late_is_missed_without_message(client, container, clock, late):
    conv_id = create_conversation(client)
    todo_id = seed(container, "보고서", remind_at=REMIND_KST)
    t = REMIND_UTC + late
    clock.set(t)
    assert run(container) == RunResult(missed=1)
    assert notices(client, conv_id) == []
    got = item(client, todo_id)
    assert (got["reminder_state"], got["status"], got["remind_at"]) == (
        "MISSED",
        "OPEN",
        "2026-12-13T00:00:00Z",
    )
    assert stored(container, todo_id).reminder_fired_at.astimezone(UTC) == t
    # 놓친 알림은 다음 확인에서도 보내지 않는다
    clock.advance(minutes=1)
    assert run(container) == RunResult()
    assert all_notices(client) == []


def test_ac21_5_missed_does_not_create_a_conversation(client, container, clock):
    # 6.1 ②-2: 놓침은 메시지가 없으므로 대화가 없는 사용자에게 새 대화도 만들지 않는다
    seed(container, "보고서", remind_at=REMIND_KST)
    clock.set(REMIND_UTC + timedelta(hours=25))
    assert run(container) == RunResult(missed=1)
    assert conversations(client) == []


def test_ac21_5_late_notice_uses_kst_date_and_zero_padded_time(client, container, clock):
    # 6.4: 한국 시간, 월·일 앞 0 없음, 시·분 두 자리. 12-13 00:05 KST = 12-12 15:05Z(날짜가 다름)
    conv_id = create_conversation(client)
    seed(container, "약 먹기", remind_at="2026-12-13T00:05:00+09:00")
    clock.set(datetime(2026, 12, 12, 15, 30, tzinfo=UTC))
    assert run(container) == RunResult(sent=1, late=1)
    assert [m["content"] for m in notices(client, conv_id)] == [
        "늦은 알림: 약 먹기 (12월 13일 00:05 알림)"
    ]


def test_ac21_5_mixed_backlog_one_run(client, container, clock):
    # 한 번의 확인에서 보통·늦은·놓침이 함께 (6.2 표, 결과 칸: sent는 늦은 알림 포함)
    conv_id = create_conversation(client)
    seed(container, "보통", remind_at="2026-12-14T09:00:00+09:00")
    seed(container, "늦음", remind_at="2026-12-14T08:00:00+09:00")
    missed = seed(container, "놓침", remind_at="2026-12-13T08:00:00+09:00")
    clock.set(datetime(2026, 12, 14, 0, 1, tzinfo=UTC))  # 12-14 09:01 KST
    assert run(container) == RunResult(sent=2, late=1, missed=1)
    assert sorted(m["content"] for m in notices(client, conv_id)) == sorted(
        ["알림: 보통", "늦은 알림: 늦음 (12월 14일 08:00 알림)"]
    )
    assert item(client, missed)["reminder_state"] == "MISSED"


def test_ac21_5_backlog_over_100_sends_rest_next_run_latest_last(client, clock):
    # 6.1: 한 번에 100개, 나머지는 다음 확인(늦을수록 먼저). 상한은 설정으로 넓힌다
    settings = Settings(
        _env_file=None, database_url="sqlite://", llm_provider="fake", reminder_pending_max=200
    )
    app = create_app(settings=settings, llm=FakeLlm(), clock=clock)
    container = app.state.container
    try:
        with TestClient(app) as c:
            conv_id = create_conversation(c)
            base = datetime(2026, 12, 12, 4, 0, tzinfo=UTC)  # 13:00 KST
            for i in range(101):
                seed(
                    container, f"할 일 {i:03d}", remind_at=(base + timedelta(minutes=i)).isoformat()
                )
            clock.set(base + timedelta(minutes=101))
            assert container.reminders.run_due().sent == 100
            # 가장 늦게 정한(가장 덜 늦은) 하나가 남는다
            (left,) = [t for t in todos(c) if t["reminder_state"] == "SCHEDULED"]
            assert left["title"] == "할 일 100"
            assert container.reminders.run_due() == RunResult(sent=1)
            assert len(notices(c, conv_id)) == 101
    finally:
        container.engine.dispose()


# AC21-5 서버가 켜질 때 (lifespan 시작 확인) ------------------------------------------


def _file_app(tmp_path, clock, fake_llm, interval: int = 3600):
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path}/app.db",
        llm_provider="fake",
        reminder_check_interval_seconds=interval,
    )
    return create_app(settings=settings, llm=fake_llm, clock=clock)


def _poll(cond, timeout: float = 2.0):
    deadline = time.monotonic() + timeout
    while True:
        value = cond()
        if value or time.monotonic() >= deadline:
            return value
        time.sleep(0.05)


def test_ac21_5_startup_sends_late_notice_within_2s(tmp_path, clock):
    # spec 14장: TestClient를 열기 전에 1시간 뒤 알림을 정하고 clock.advance(hours=3)
    app = _file_app(tmp_path, clock, FakeLlm())
    container = app.state.container
    try:
        todo_id = seed(container, "보고서", remind_in_minutes=60)  # 12-12 13:00 KST
        clock.advance(hours=3)
        with TestClient(app) as c:
            # When 서버가 켜지면 Then 2초 안에 늦은 알림 메시지 1개
            convs = _poll(lambda: [x for x in conversations(c) if notices(c, x["id"])])
            assert len(convs) == 1, conversations(c)
            assert [m["content"] for m in notices(c, convs[0]["id"])] == [
                "늦은 알림: 보고서 (12월 12일 13:00 알림)"
            ]
            assert item(c, todo_id)["reminder_state"] == "SENT"
            # 간격 1시간이라 그 뒤 더 보내지 않는다(한 번만)
            time.sleep(0.3)
            assert len(all_notices(c)) == 1
    finally:
        container.engine.dispose()


def test_ac21_5_startup_marks_over_24h_missed_without_message(tmp_path, clock):
    app = _file_app(tmp_path, clock, FakeLlm())
    container = app.state.container
    try:
        late_id = seed(container, "보고서", remind_in_minutes=60)
        missed_id = seed(container, "회의록", remind_in_minutes=1)
        clock.advance(hours=24, minutes=50)  # 보고서 23h50m 늦음, 회의록 24h49m 늦음
        with TestClient(app) as c:
            assert _poll(lambda: item(c, missed_id)["reminder_state"] == "MISSED")
            assert _poll(lambda: item(c, late_id)["reminder_state"] == "SENT")
            assert [m["content"] for m in all_notices(c)] == [
                "늦은 알림: 보고서 (12월 12일 13:00 알림)"
            ]
    finally:
        container.engine.dispose()


def test_ac21_5_interval_zero_starts_no_job(tmp_path, clock):
    # 6.5·11장: REMINDER_CHECK_INTERVAL_SECONDS=0이면 시작하지 않는다(알림이 가지 않는다)
    app = _file_app(tmp_path, clock, FakeLlm(), interval=0)
    container = app.state.container
    try:
        todo_id = seed(container, "보고서", remind_in_minutes=1)
        clock.advance(minutes=5)
        with TestClient(app) as c:
            time.sleep(0.5)
            assert item(c, todo_id)["reminder_state"] == "SCHEDULED"
            assert all_notices(c) == []
    finally:
        container.engine.dispose()


# AC21-9 메시지를 남길 대화 (6.3) ----------------------------------------------------


def test_ac21_9_api_set_reminder_goes_to_most_recent_conversation(
    client, fake_llm, container, clock
):
    # spec 14장: alice 대화 2개(뒤에 만든 것에 메시지), bob의 할 일
    older = create_conversation(client)
    clock.advance(seconds=1)
    newer = create_conversation(client)
    fake_llm.queue("네")
    assert send(client, newer, "안녕").status_code == 201
    todo_id = seed(container, "보고서")
    bob_todo = seed(container, "견적서", user="bob")

    # PATCH 정하기: 대화는 null(보낼 때 정함)
    resp = client.patch(f"/v1/todos/{todo_id}", json={"remind_at": REMIND_KST}, headers=h())
    assert resp.status_code == 200, resp.text
    assert stored(container, todo_id).reminder_conversation_id is None

    clock.set(REMIND_UTC + timedelta(seconds=5))
    assert run(container) == RunResult(sent=1)
    assert [m["content"] for m in notices(client, newer)] == [NORMAL_TEXT]
    assert notices(client, older) == []
    assert stored(container, todo_id).reminder_conversation_id == newer

    # PATCH null → remind_at null / 남의 할 일 → 404 (3a 몫, spec 14장 행 그대로 다시 확인)
    resp = client.patch(f"/v1/todos/{todo_id}", json={"remind_at": None}, headers=h())
    assert (resp.status_code, resp.json()["remind_at"]) == (200, None)
    # (지금보다 늦은 시각이어야 한다: 형식·범위 검사가 찾기보다 먼저, 3.6)
    resp = client.patch(
        f"/v1/todos/{bob_todo}", json={"remind_at": "2026-12-14T09:00:00+09:00"}, headers=h()
    )
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "TODO_NOT_FOUND"


def test_ac21_9_most_recent_is_by_last_message_not_creation(client, fake_llm, container, clock):
    # 가장 최근 대화 = 마지막 메시지 시각 내림차순(기존 정렬). 먼저 만든 대화에 나중에 메시지
    first = create_conversation(client)
    clock.advance(seconds=1)
    second = create_conversation(client)
    clock.advance(seconds=1)
    fake_llm.queue("네")
    assert send(client, first, "안녕").status_code == 201
    seed(container, "보고서", remind_at=REMIND_KST)
    clock.set(REMIND_UTC + timedelta(seconds=5))
    assert run(container) == RunResult(sent=1)
    assert [m["content"] for m in notices(client, first)] == [NORMAL_TEXT]
    assert notices(client, second) == []


def test_ac21_9_most_recent_is_decided_at_send_time(client, fake_llm, container, clock):
    # W-9: API로 정한 알림의 대화는 정할 때가 아니라 보낼 때의 가장 최근 대화
    a = create_conversation(client)
    clock.advance(seconds=1)
    b = create_conversation(client)
    todo_id = seed(container, "보고서")
    resp = client.patch(f"/v1/todos/{todo_id}", json={"remind_at": REMIND_KST}, headers=h())
    assert resp.status_code == 200, resp.text  # 이때 가장 최근은 b
    clock.advance(minutes=1)
    fake_llm.queue("네")
    assert send(client, a, "안녕").status_code == 201  # 이제 a가 가장 최근
    clock.set(REMIND_UTC + timedelta(seconds=5))
    assert run(container) == RunResult(sent=1)
    assert [m["content"] for m in notices(client, a)] == [NORMAL_TEXT]
    assert notices(client, b) == []
    assert stored(container, todo_id).reminder_conversation_id == a


def test_ac21_9_no_conversation_creates_new_conversation(client, container, clock):
    # 6.3-3: 대화가 하나도 없으면 같은 트랜잭션에서 "새 대화"를 만든다
    # (created_at = last_message_at = t)
    todo_id = seed(container, "보고서", remind_at=REMIND_KST)
    assert conversations(client) == []
    t = REMIND_UTC + timedelta(seconds=5)
    clock.set(t)
    assert run(container) == RunResult(sent=1)
    (conv,) = conversations(client)
    assert conv["title"] == "새 대화"
    assert parse_utc(conv["created_at"]) == t
    assert parse_utc(conv["last_message_at"]) == t
    (only,) = history(client, conv["id"])
    assert (only["role"], only["content"]) == ("notice", NORMAL_TEXT)
    assert stored(container, todo_id).reminder_conversation_id == conv["id"]
    # 다른 사용자에게는 대화가 생기지 않는다
    assert conversations(client, "bob") == []


def test_ac21_9_second_reminder_reuses_created_conversation(client, container, clock):
    # 같은 확인에서 알림 둘이어도 새 대화는 하나(첫 알림이 만든 대화가 가장 최근)
    seed(container, "보고서", remind_at=REMIND_KST)
    seed(container, "회의록", remind_at="2026-12-13T09:01:00+09:00")
    clock.set(REMIND_UTC + timedelta(minutes=2))
    assert run(container) == RunResult(sent=2)
    (conv,) = conversations(client)
    assert [m["content"] for m in notices(client, conv["id"])] == ["알림: 보고서", "알림: 회의록"]


def test_ac21_9_chat_set_reminder_goes_to_its_own_conversation(client, fake_llm, container, clock):
    # 6.3-1: 대화로 정한 알림은 그 대화. 다른 대화가 더 최근이어도
    set_conv = create_conversation(client)
    todo_id = seed(container, "보고서")
    chat_with_tool(
        client,
        fake_llm,
        set_conv,
        tool_call("update_todo", todo_id=todo_id, remind_at=REMIND_KST),
    )
    assert stored(container, todo_id).reminder_conversation_id == set_conv
    clock.advance(minutes=1)
    other = create_conversation(client)
    fake_llm.queue("네")
    assert send(client, other, "다른 이야기").status_code == 201
    clock.set(REMIND_UTC + timedelta(seconds=5))
    assert run(container) == RunResult(sent=1)
    assert [m["content"] for m in notices(client, set_conv)] == [NORMAL_TEXT]
    assert notices(client, other) == []


@pytest.mark.parametrize("kind", ["missing", "other_user"])
def test_ac21_9_set_conversation_not_users_own_falls_back_to_most_recent(
    client, container, clock, kind
):
    # 6.3-1 "그 대화가 이 사용자의 것으로 있으면": 없거나 남의 대화면 가장 최근 대화
    bob_conv = create_conversation(client, "bob")
    mine = create_conversation(client)
    target = "00000000-0000-4000-8000-000000000000" if kind == "missing" else bob_conv
    todo_id = seed(container, "보고서", remind_at=REMIND_KST, reminder_conversation_id=target)
    clock.set(REMIND_UTC + timedelta(seconds=5))
    assert run(container) == RunResult(sent=1)
    assert [m["content"] for m in notices(client, mine)] == [NORMAL_TEXT]
    assert notices(client, bob_conv, "bob") == []
    assert stored(container, todo_id).reminder_conversation_id == mine


def test_ac21_9_inherited_repeat_reminder_goes_to_original_conversation(
    client, fake_llm, container, clock
):
    # 6.3-1 "이어받은 알림": 다음 회차는 지난 회차의 대화(3.5-3)
    clock.set(datetime(2026, 12, 13, 1, 0, tzinfo=UTC))  # 일요일 10:00 KST
    set_conv = create_conversation(client)
    todo_id = seed(
        container,
        "주간 보고",
        "2026-12-14",
        {"kind": "WEEKLY", "weekdays": ["MON"]},
        remind_at="2026-12-13T18:00:00+09:00",
        reminder_conversation_id=set_conv,
    )
    clock.advance(minutes=1)
    other = create_conversation(client)
    result = complete_via_chat(client, fake_llm, other, todo_id)
    nxt = result["next"]
    assert nxt["remind_at"] == "2026-12-20T18:00:00+09:00"

    clock.set(datetime(2026, 12, 20, 9, 0, 5, tzinfo=UTC))
    assert run(container) == RunResult(sent=1)
    assert [m["content"] for m in notices(client, set_conv)] == ["알림: 주간 보고"]
    assert notices(client, other) == []
    assert item(client, nxt["id"])["reminder_state"] == "SENT"
    assert item(client, todo_id)["reminder_state"] == "CANCELLED"


def test_ac21_9_notice_moves_conversation_to_top(client, fake_llm, container, clock):
    # W-16: 알림 메시지가 대화의 마지막 메시지 시각을 바꿔 목록 맨 위로
    target = create_conversation(client)
    clock.advance(seconds=1)
    top = create_conversation(client)
    fake_llm.queue("네")
    assert send(client, top, "안녕").status_code == 201
    seed(container, "보고서", remind_at=REMIND_KST, reminder_conversation_id=target)
    t = REMIND_UTC + timedelta(seconds=5)
    clock.set(t)
    assert run(container) == RunResult(sent=1)
    listed = conversations(client)
    assert [c["id"] for c in listed] == [target, top]
    assert parse_utc(listed[0]["last_message_at"]) == t


# W-8 답하는 중(전송 표시)인 사용자의 알림은 미룸 --------------------------------------


def test_ac21_2_w8_active_send_lease_defers_until_it_ends(client, container, clock):
    conv_id = create_conversation(client)
    bob_conv = create_conversation(client, "bob")
    todo_id = seed(container, "보고서", remind_at=REMIND_KST)
    seed(container, "견적서", remind_at=REMIND_KST, user="bob")
    now = REMIND_UTC + timedelta(seconds=5)
    clock.set(now)
    lease(container, "alice", now, now + timedelta(seconds=90))

    # 표시가 있는 alice는 미룸, bob은 보냄
    assert run(container) == RunResult(sent=1, deferred=1)
    assert notices(client, conv_id) == []
    assert item(client, todo_id)["reminder_state"] == "SCHEDULED"
    assert stored(container, todo_id).reminder_fired_at is None
    assert [m["content"] for m in notices(client, bob_conv, "bob")] == ["알림: 견적서"]

    # 아직 표시가 살아 있으면 계속 미룸
    clock.set(now + timedelta(seconds=89))
    assert run(container) == RunResult(deferred=1)

    # 표시가 만료되면(expires_at > now가 아님) 다음 확인에서 보낸다. 늦음 < 5분이라 보통 알림
    clock.set(now + timedelta(seconds=90))
    assert run(container) == RunResult(sent=1)
    assert [m["content"] for m in notices(client, conv_id)] == [NORMAL_TEXT]
    assert item(client, todo_id)["reminder_state"] == "SENT"


def test_ac21_2_w8_expired_lease_does_not_defer(client, container, clock):
    conv_id = create_conversation(client)
    seed(container, "보고서", remind_at=REMIND_KST)
    now = REMIND_UTC + timedelta(seconds=5)
    lease(container, "alice", now - timedelta(seconds=100), now - timedelta(seconds=1))
    clock.set(now)
    assert run(container) == RunResult(sent=1)
    assert [m["content"] for m in notices(client, conv_id)] == [NORMAL_TEXT]


def test_ac21_2_w8_deferred_reminder_becomes_late_notice_if_lease_held_past_5_minutes(
    client, container, clock
):
    # 6.2: late는 판단 시각 기준. 미루다가 5분을 넘기면 늦은 알림
    conv_id = create_conversation(client)
    seed(container, "보고서", remind_at=REMIND_KST)
    now = REMIND_UTC + timedelta(seconds=5)
    clock.set(now)
    lease(container, "alice", now, now + timedelta(minutes=10))
    assert run(container) == RunResult(deferred=1)
    clock.set(now + timedelta(minutes=10))
    assert run(container) == RunResult(sent=1, late=1)
    assert [m["content"] for m in notices(client, conv_id)] == [LATE_TEXT]


def test_ac21_2_w8_over_24h_is_missed_even_while_lease_held(client, container, clock):
    # 6.1 ②-2가 ②-3보다 먼저: 24시간을 넘긴 알림은 표시와 상관없이 MISSED(메시지 없음)
    conv_id = create_conversation(client)
    todo_id = seed(container, "보고서", remind_at=REMIND_KST)
    now = REMIND_UTC + timedelta(hours=24, minutes=1)
    clock.set(now)
    lease(container, "alice", now, now + timedelta(seconds=90))
    assert run(container) == RunResult(missed=1)
    assert notices(client, conv_id) == []
    assert item(client, todo_id)["reminder_state"] == "MISSED"
