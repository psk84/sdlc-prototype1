"""S21 알림 목록 인수 테스트 (KAN-49 PR 3c, `GET /v1/reminders`): AC21-1(`upcoming`에 그 할 일),
AC21-4(완료·지운 할 일은 `GET /v1/reminders`에 없음), AC21-5(`fired[].late` 23h59m·24h,
`state == "MISSED"` 24h1m). 함께: 5.3 전 행(`now`, `upcoming` 정렬, `fired` 창·정렬·20개,
`ReminderOut` 칸, `late` 경계), W-11(지운 할 일은 목록에서 사라짐), W-13(24시간·20개),
`since` 형식(400 `INVALID_REQUEST`), 남의 알림 안 보임, 읽기만 함(놓침 처리 없음, LLM·한도·
활동 기록 무관), 12장 로그(`since` 값·제목 없음), 401.

기대값: docs/specs/KAN-47/spec.md 3.1·3.2, 5장 머리(X-User-Id, 한도 무관, 모르는 질의 무시),
5.3, 5.5, 6.2, 12장, 14장 AC21-1·4·5 행, 15장 "2-1 PR 3c" 행, 16장 W-11·W-13,
docs/specs/KAN-48/spec.md 7.4(화면의 `since` = 받은 `now` − 60초), 정책서 POL-16·17·51·52,
기획서 AC21-1·4·5.

하네스: 공개 HTTP API, FakeLlm 각본, FixedClock, CLAUDE.md "가짜 어댑터 사용법"의
"알림 있는 할 일 직접 넣기 (KAN-49)", "알림 보내기 (KAN-49 3b)", "알림 목록 읽기 (KAN-49 3c)"만
쓴다. 애플리케이션 코드와 Dev의 단위·API 테스트는 읽지 않았다.

시계는 FixedClock 기본값 2026-12-12 12:00 KST(03:00Z). 같은 `run_due()`에서 보낸 알림은
`fired_at`이 같아 `id` 내림차순(uuid라 기대값은 정렬로 계산). `upcoming`의 `created_at`을
다르게 두려면 `clock.advance`로 넣는 사이 시계를 옮긴다(PR #47 "QA에 넘길 것").
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import quote

import pytest

from app.application.reminder_service import RunResult
from tests.acceptance.helpers import (
    assert_error,
    chat_with_tool,
    create_conversation,
    h,
    parse_utc,
    send,
    tool_call,
)

NOW0 = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)  # FixedClock 기본값
REMIND_KST = "2026-12-13T09:00:00+09:00"  # spec 14장 AC21-1 각본
REMIND_UTC = datetime(2026, 12, 13, 0, 0, tzinfo=UTC)
REMIND_Z = "2026-12-13T00:00:00Z"
OUT_KEYS = {"todo_id", "title", "remind_at", "state", "conversation_id", "fired_at", "late"}


# 도우미 ---------------------------------------------------------------------------


def seed(container, title: str, due: str | None = None, *, user="alice", **rem) -> str:
    """CLAUDE.md "알림 있는 할 일 직접 넣기 (KAN-49)"."""
    with container.uow_factory() as uow:
        todo = container.todo_service.add(uow, user, title, due, None, **rem)
        uow.commit()
    return todo.id


def run(container) -> RunResult:
    return container.reminders.run_due()


def reminders_raw(client, user: str = "alice", query: str = ""):
    return client.get(f"/v1/reminders{query}", headers=h(user))


def reminders(client, user: str = "alice", query: str = "") -> dict[str, Any]:
    resp = reminders_raw(client, user, query)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert set(body) == {"now", "upcoming", "fired"}, body
    for entry in body["upcoming"] + body["fired"]:
        assert set(entry) == OUT_KEYS, entry
    return body


def since_q(value: str) -> str:
    """`since` 값을 질의 문자열로 바르게 인코딩한다(`+` → `%2B`)."""
    return "?since=" + quote(value, safe="")


def z(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def ids(entries: list[dict[str, Any]]) -> list[str]:
    return [e["todo_id"] for e in entries]


def notices_all(client, user: str = "alice") -> list[dict[str, Any]]:
    resp = client.get("/v1/conversations", params={"limit": 100}, headers=h(user))
    out: list[dict[str, Any]] = []
    for conv in resp.json()["items"]:
        msgs = client.get(f"/v1/conversations/{conv['id']}/messages", headers=h(user)).json()
        out.extend(m for m in msgs["items"] if m["role"] == "notice")
    return out


def sent_one_at(container, clock, title: str, fire_at: datetime, *, user="alice") -> str:
    """알림을 fire_at 1분 전으로 정하고 fire_at에 보낸다(늦지 않은 SENT, fired_at == fire_at)."""
    clock.set(fire_at - timedelta(minutes=2))
    todo_id = seed(container, title, user=user, remind_in_minutes=1)
    clock.set(fire_at)
    assert run(container) == RunResult(sent=1)
    return todo_id


# AC21-1 다가오는 알림 --------------------------------------------------------------


def test_ac21_1_chat_set_reminder_is_in_upcoming(client, fake_llm, container):
    # spec 14장 AC21-1 각본: 할 일 "보고서", update_todo{remind_at: 내일 09:00 KST}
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

    body = reminders(client)
    # Then GET /v1/reminders upcoming에 그 할 일 (5.3 ReminderOut 칸)
    assert body["upcoming"] == [
        {
            "todo_id": todo_id,
            "title": "보고서",
            "remind_at": REMIND_Z,
            "state": "SCHEDULED",
            "conversation_id": conv_id,  # 대화로 정함 → 그 대화
            "fired_at": None,
            "late": False,
        }
    ]
    assert body["fired"] == []
    assert parse_utc(body["now"]) == NOW0
    assert body["now"].endswith("Z")


def test_ac21_1_api_set_reminder_is_in_upcoming_without_conversation(client, container):
    # 5.3 conversation_id: SCHEDULED이고 API로 정했으면 null
    todo_id = seed(container, "보고서")
    resp = client.patch(f"/v1/todos/{todo_id}", json={"remind_at": REMIND_KST}, headers=h())
    assert resp.status_code == 200, resp.text
    (entry,) = reminders(client)["upcoming"]
    assert (entry["todo_id"], entry["remind_at"], entry["state"]) == (
        todo_id,
        REMIND_Z,
        "SCHEDULED",
    )
    assert entry["conversation_id"] is None
    assert entry["fired_at"] is None and entry["late"] is False


def test_ac21_1_upcoming_remind_at_is_utc_z_for_any_offset(client, container):
    # 5.3 remind_at UTC Z. 입력 오프셋은 어떤 것이든 UTC로(3.3)
    a = seed(container, "가", remind_at="2026-12-13T09:00:00+09:00")
    b = seed(container, "나", remind_at="2026-12-13T01:00:00Z")
    c = seed(container, "다", remind_at="2026-12-12T21:00:00-05:00")  # = 12-13T02:00Z
    got = {e["todo_id"]: e["remind_at"] for e in reminders(client)["upcoming"]}
    assert got == {a: REMIND_Z, b: "2026-12-13T01:00:00Z", c: "2026-12-13T02:00:00Z"}


def test_ac21_1_upcoming_sorted_by_remind_at_then_created_at_then_id(client, container, clock):
    # 5.3: remind_at 오름차순, 같으면 created_at, 같으면 id
    later = seed(container, "늦은 시각", remind_at="2026-12-14T09:00:00+09:00")
    clock.advance(seconds=10)
    second = seed(container, "같은 시각 둘째로 만듦", remind_at=REMIND_KST)
    clock.advance(seconds=10)
    third = seed(container, "같은 시각 셋째로 만듦", remind_at=REMIND_KST)
    clock.set(NOW0 - timedelta(minutes=1))  # 가장 먼저 만든 같은 시각
    first = seed(container, "같은 시각 먼저 만듦", remind_at=REMIND_KST)
    clock.set(NOW0 + timedelta(minutes=1))
    twin_a = seed(container, "쌍둥이 1", remind_at="2026-12-13T12:00:00+09:00")
    twin_b = seed(container, "쌍둥이 2", remind_at="2026-12-13T12:00:00+09:00")
    earliest = seed(container, "가장 이른 시각", remind_at="2026-12-12T18:00:00+09:00")

    twins = sorted([twin_a, twin_b])
    assert ids(reminders(client)["upcoming"]) == [earliest, first, second, third, *twins, later]


def test_ac21_1_upcoming_has_only_scheduled_and_all_of_them(client, fake_llm, container, clock):
    # 5.3: reminder_state == SCHEDULED인 내 할 일 전부(상한 50이라 페이지 없음)
    conv_id = create_conversation(client)
    for i in range(47):
        seed(container, f"예정 {i}", remind_at="2026-12-20T09:00:00+09:00")
    seed(container, "알림 없음")
    off = seed(container, "끔", remind_at=REMIND_KST)
    assert (
        client.patch(f"/v1/todos/{off}", json={"remind_at": None}, headers=h()).status_code == 200
    )
    done = seed(container, "완료", remind_at=REMIND_KST)
    _, result = chat_with_tool(client, fake_llm, conv_id, tool_call("complete_todo", todo_id=done))
    assert result["todo"]["reminder_state"] == "CANCELLED"
    sent = seed(container, "보냄", remind_at="2026-12-13T12:00:00+09:00")  # 12-13 03:00Z
    missed = seed(container, "놓침", remind_at="2026-12-12T12:02:00+09:00")  # 12-12 03:02Z
    clock.set(datetime(2026, 12, 13, 3, 3, tzinfo=UTC))  # 보냄 3분 늦음, 놓침 24h1m
    assert run(container) == RunResult(sent=1, missed=1)
    seed(container, "마지막 예정", remind_at="2026-12-20T10:00:00+09:00")
    seed(container, "끝 예정", remind_at="2026-12-20T11:00:00+09:00")
    seed(container, "오십 번째", remind_at="2026-12-20T12:00:00+09:00")

    body = reminders(client)
    assert len(body["upcoming"]) == 50
    assert {e["state"] for e in body["upcoming"]} == {"SCHEDULED"}
    assert not {off, done, sent, missed} & set(ids(body["upcoming"]))
    assert {e["todo_id"]: e["state"] for e in body["fired"]} == {missed: "MISSED", sent: "SENT"}


def test_ac21_1_upcoming_title_is_current_title(client, container):
    # 5.3 title: 지금 제목
    todo_id = seed(container, "보고서", remind_at=REMIND_KST)
    resp = client.patch(f"/v1/todos/{todo_id}", json={"title": "주간 보고서"}, headers=h())
    assert resp.status_code == 200, resp.text
    (entry,) = reminders(client)["upcoming"]
    assert entry["title"] == "주간 보고서"


def test_ac21_1_changed_time_moves_in_upcoming(client, container):
    a = seed(container, "가", remind_at=REMIND_KST)
    b = seed(container, "나", remind_at="2026-12-13T10:00:00+09:00")
    assert ids(reminders(client)["upcoming"]) == [a, b]
    resp = client.patch(
        f"/v1/todos/{a}", json={"remind_at": "2026-12-13T11:00:00+09:00"}, headers=h()
    )
    assert resp.status_code == 200, resp.text
    body = reminders(client)
    assert ids(body["upcoming"]) == [b, a]
    assert body["upcoming"][1]["remind_at"] == "2026-12-13T02:00:00Z"


def test_ac21_1_other_users_reminders_are_not_visible(client, container, clock):
    # 5.3: 다른 사용자의 할 일은 보이지 않는다
    mine = seed(container, "내 보고서", remind_at=REMIND_KST)
    seed(container, "밥의 예정", user="bob", remind_at=REMIND_KST)
    bob_sent = sent_one_at(container, clock, "밥의 보냄", NOW0 + timedelta(hours=1), user="bob")
    alice = reminders(client)
    assert ids(alice["upcoming"]) == [mine]
    assert alice["fired"] == []
    bob = reminders(client, "bob")
    assert [e["title"] for e in bob["upcoming"]] == ["밥의 예정"]
    assert ids(bob["fired"]) == [bob_sent]
    assert reminders(client, "carol") == {"now": bob["now"], "upcoming": [], "fired": []}


def test_ac21_1_no_reminders_is_empty_lists(client, container):
    seed(container, "알림 없는 할 일")
    body = reminders(client)
    assert (body["upcoming"], body["fired"]) == ([], [])


def test_ac21_1_now_follows_server_clock(client, clock):
    clock.set(datetime(2026, 12, 14, 12, 53, 10, tzinfo=UTC))
    assert reminders(client)["now"] == "2026-12-14T12:53:10Z"  # 5.3 예시 모양


# 5.3 "읽기만 한다" (놓침 처리 없음, LLM·한도·활동 기록 무관) --------------------------


def test_ac21_1_overdue_scheduled_stays_upcoming_until_job_runs(client, container, clock):
    # 5.3: 읽기만 한다(놓침 처리는 확인 작업만, 6.2). 24시간 넘게 지났어도 확인 전에는 SCHEDULED
    todo_id = seed(container, "보고서", remind_at=REMIND_KST)
    clock.set(REMIND_UTC + timedelta(hours=30))
    for _ in range(2):
        body = reminders(client)
        assert ids(body["upcoming"]) == [todo_id]
        assert body["upcoming"][0]["state"] == "SCHEDULED"
        assert body["fired"] == []
    # GET은 상태를 바꾸지 않았다: 확인 작업이 그제야 놓침 처리
    assert run(container) == RunResult(missed=1)
    body = reminders(client)
    assert body["upcoming"] == []
    assert [(e["todo_id"], e["state"]) for e in body["fired"]] == [(todo_id, "MISSED")]


def test_ac21_1_reading_does_not_send_or_change_anything(client, fake_llm, container, clock):
    # 5.3 읽기만: 알림 보내기·LLM 호출·메시지·할 일·활동 기록이 그대로
    conv_id = create_conversation(client)
    assert send(client, conv_id, "안녕").status_code == 201
    seed(container, "보고서", remind_at=REMIND_KST)
    clock.set(REMIND_UTC + timedelta(minutes=1))  # 시각은 지났지만 확인 작업은 안 돎

    def snapshot() -> tuple[Any, ...]:
        return tuple(
            client.get(path, headers=h()).json()
            for path in (
                "/v1/todos",
                "/v1/conversations",
                f"/v1/conversations/{conv_id}/messages",
                "/v1/activities",
            )
        )

    before = snapshot()
    calls = len(fake_llm.calls)
    for query in ("", since_q("2026-12-12T00:00:00Z")):
        reminders(client, query=query)
    assert snapshot() == before
    assert len(fake_llm.calls) == calls
    assert notices_all(client) == []


def test_ac21_1_works_when_daily_limit_is_used_up(client, container):
    # 5장 머리·POL-16: 하루 메시지 한도와 무관
    conv_id = create_conversation(client)
    for i in range(100):
        assert send(client, conv_id, f"메시지 {i}").status_code == 201
    assert send(client, conv_id, "넘침").status_code == 429
    todo_id = seed(container, "보고서", remind_at=REMIND_KST)
    assert ids(reminders(client)["upcoming"]) == [todo_id]


def test_ac21_1_requires_user_id(client):
    # 5.5: 사용자 ID 없음 → 401 UNAUTHORIZED
    assert_error(client.get("/v1/reminders"), 401, "UNAUTHORIZED")


def test_ac21_1_unknown_query_is_ignored(client, container):
    # 5.3: 모르는 질의는 무시
    todo_id = seed(container, "보고서", remind_at=REMIND_KST)
    body = reminders(client, query="?limit=1&foo=bar")
    assert ids(body["upcoming"]) == [todo_id]


# AC21-4 완료하거나 지운 할 일은 목록에 없음 ------------------------------------------


def test_ac21_4_completed_and_deleted_reminders_are_gone(client, fake_llm, container, clock):
    # spec 14장: 알림 2개(A, B), A는 complete_todo 각본, B는 DELETE, 시각 지나게 하고 run_due()
    conv_id = create_conversation(client)
    a = seed(container, "보고서", remind_at=REMIND_KST)
    b = seed(container, "회의록", remind_at=REMIND_KST)
    assert set(ids(reminders(client)["upcoming"])) == {a, b}

    _, result = chat_with_tool(client, fake_llm, conv_id, tool_call("complete_todo", todo_id=a))
    assert result["todo"]["reminder_state"] == "CANCELLED"
    assert client.delete(f"/v1/todos/{b}", headers=h()).status_code == 204
    body = reminders(client)
    assert (body["upcoming"], body["fired"]) == ([], [])

    clock.set(REMIND_UTC + timedelta(minutes=1))
    assert run(container) == RunResult()
    body = reminders(client)
    assert (body["upcoming"], body["fired"]) == ([], [])  # GET /v1/reminders 비어 있음
    assert notices_all(client) == []


@pytest.mark.parametrize("hours_late", [0, 3, 25])
def test_ac21_4_completed_reminder_never_appears_in_fired(client, container, clock, hours_late):
    # CANCELLED는 upcoming도 fired도 아니다(5.3 state는 SCHEDULED·SENT·MISSED)
    todo_id = seed(container, "보고서", remind_at=REMIND_KST)
    with container.uow_factory(write=True) as uow:
        container.todo_service.complete(uow, "alice", todo_id)
        uow.commit()
    clock.set(REMIND_UTC + timedelta(hours=hours_late, seconds=5))
    run(container)
    body = reminders(client)
    assert (body["upcoming"], body["fired"]) == ([], [])


def test_ac21_4_turned_off_reminder_is_gone(client, container):
    # W-10: 끄면 상태 없음 → 목록에 없음
    todo_id = seed(container, "보고서", remind_at=REMIND_KST)
    assert (
        client.patch(f"/v1/todos/{todo_id}", json={"remind_at": None}, headers=h()).status_code
        == 200
    )
    body = reminders(client)
    assert (body["upcoming"], body["fired"]) == ([], [])


def test_ac21_4_w11_deleting_after_sent_removes_from_fired_but_keeps_message(
    client, container, clock
):
    # 5.3·W-11: 지운 할 일의 알림은 목록에서 사라진다(대화의 메시지는 남는다)
    conv_id = create_conversation(client)
    todo_id = sent_one_at(container, clock, "보고서", NOW0 + timedelta(hours=1))
    assert ids(reminders(client)["fired"]) == [todo_id]
    assert client.delete(f"/v1/todos/{todo_id}", headers=h()).status_code == 204
    assert reminders(client)["fired"] == []
    msgs = client.get(f"/v1/conversations/{conv_id}/messages", headers=h()).json()["items"]
    assert [m["content"] for m in msgs if m["role"] == "notice"] == ["알림: 보고서"]


def test_ac21_4_completing_after_sent_keeps_it_in_fired(client, fake_llm, container, clock):
    # 3.2: SENT는 완료해도 그대로(G2 결정) → fired에 SENT로 남는다(5.3 fired는 상태로만 거름)
    conv_id = create_conversation(client)
    todo_id = sent_one_at(container, clock, "보고서", NOW0 + timedelta(hours=1))
    _, result = chat_with_tool(
        client, fake_llm, conv_id, tool_call("complete_todo", todo_id=todo_id)
    )
    assert result["todo"]["status"] == "DONE"
    (entry,) = reminders(client)["fired"]
    assert (entry["todo_id"], entry["state"]) == (todo_id, "SENT")


# AC21-5 fired[].late, state MISSED ------------------------------------------------


@pytest.mark.parametrize(
    "late",
    [timedelta(hours=23, minutes=59), timedelta(hours=24)],
    ids=["23h59m", "24h_exact"],
)
def test_ac21_5_late_reminder_is_fired_with_late_true(client, container, clock, late):
    # spec 14장 AC21-5 앞 둘: 늦은 알림 메시지, SENT, fired[].late == true
    conv_id = create_conversation(client)
    todo_id = seed(container, "보고서", remind_at=REMIND_KST)
    t = REMIND_UTC + late
    clock.set(t)
    assert run(container) == RunResult(sent=1, late=1)

    body = reminders(client)
    assert body["upcoming"] == []
    assert body["fired"] == [
        {
            "todo_id": todo_id,
            "title": "보고서",
            "remind_at": REMIND_Z,
            "state": "SENT",
            "conversation_id": conv_id,  # 메시지를 남긴 대화
            "fired_at": z(t),
            "late": True,
        }
    ]
    msgs = client.get(f"/v1/conversations/{conv_id}/messages", headers=h()).json()["items"]
    assert [m["content"] for m in msgs if m["role"] == "notice"] == [
        "늦은 알림: 보고서 (12월 13일 09:00 알림)"
    ]


def test_ac21_5_missed_reminder_is_fired_with_state_missed(client, container, clock):
    # spec 14장 AC21-5 셋째: + 24시간1분 → 메시지 없음, MISSED, fired에 state == "MISSED"
    conv_id = create_conversation(client)
    todo_id = seed(container, "보고서", remind_at=REMIND_KST)
    t = REMIND_UTC + timedelta(hours=24, minutes=1)
    clock.set(t)
    assert run(container) == RunResult(missed=1)

    body = reminders(client)
    assert body["upcoming"] == []
    assert body["fired"] == [
        {
            "todo_id": todo_id,
            "title": "보고서",
            "remind_at": REMIND_Z,
            "state": "MISSED",
            "conversation_id": None,  # API로 정함 → 정해 둔 대화 없음
            "fired_at": z(t),
            "late": False,  # late는 SENT일 때만
        }
    ]
    assert notices_all(client) == []
    assert conv_id  # 대화가 있어도 놓침은 메시지를 남기지 않는다


def test_ac21_5_missed_chat_set_reminder_keeps_its_conversation(client, container, clock):
    # 5.3 conversation_id: MISSED면 정해 둔 대화
    conv_id = create_conversation(client)
    todo_id = seed(container, "보고서", remind_at=REMIND_KST, reminder_conversation_id=conv_id)
    clock.set(REMIND_UTC + timedelta(days=2))
    assert run(container) == RunResult(missed=1)
    (entry,) = reminders(client)["fired"]
    assert (entry["todo_id"], entry["state"], entry["conversation_id"]) == (
        todo_id,
        "MISSED",
        conv_id,
    )


@pytest.mark.parametrize(
    ("late", "expected"),
    [
        (timedelta(0), False),
        (timedelta(minutes=4, seconds=59), False),
        (timedelta(minutes=5), True),
        (timedelta(hours=1), True),
    ],
    ids=["on_time", "4m59s", "5m_exact", "1h"],
)
def test_ac21_5_late_flag_boundary_is_five_minutes(client, container, clock, late, expected):
    # 5.3 late: SENT이고 fired_at − remind_at >= 5분
    create_conversation(client)
    seed(container, "보고서", remind_at=REMIND_KST)
    clock.set(REMIND_UTC + late)
    run(container)
    (entry,) = reminders(client)["fired"]
    assert entry["state"] == "SENT"
    assert entry["late"] is expected


def test_ac21_5_sent_entry_shows_conversation_the_message_went_to(client, container, clock):
    # 5.3 conversation_id: SENT면 메시지를 남긴 대화(API로 정함 → 보낼 때의 가장 최근 대화)
    create_conversation(client)
    recent = create_conversation(client)
    clock.advance(seconds=10)  # 마지막 메시지 시각이 같으면 순서가 정해지지 않으므로 띄운다
    assert send(client, recent, "최근").status_code == 201
    todo_id = seed(container, "보고서", remind_at=REMIND_KST)
    (entry,) = reminders(client)["upcoming"]
    assert entry["conversation_id"] is None
    clock.set(REMIND_UTC)
    assert run(container) == RunResult(sent=1)
    (entry,) = reminders(client)["fired"]
    assert (entry["todo_id"], entry["conversation_id"]) == (todo_id, recent)


def test_ac21_5_sent_with_no_conversation_shows_new_conversation(client, container, clock):
    # 6.3-3: 대화가 없으면 새 대화 → fired[].conversation_id가 그 대화
    todo_id = seed(container, "보고서", remind_at=REMIND_KST)
    clock.set(REMIND_UTC)
    assert run(container) == RunResult(sent=1)
    (conv,) = client.get("/v1/conversations", headers=h()).json()["items"]
    (entry,) = reminders(client)["fired"]
    assert (entry["todo_id"], entry["conversation_id"]) == (todo_id, conv["id"])


def test_ac21_5_fired_title_is_current_title(client, container, clock):
    # 5.3 title: 지금 제목 (메시지는 보낼 때의 제목 그대로)
    todo_id = sent_one_at(container, clock, "보고서", NOW0 + timedelta(hours=1))
    resp = client.patch(f"/v1/todos/{todo_id}", json={"title": "고친 보고서"}, headers=h())
    assert resp.status_code == 200, resp.text
    (entry,) = reminders(client)["fired"]
    assert entry["title"] == "고친 보고서"
    assert [m["content"] for m in notices_all(client)] == ["알림: 보고서"]


# W-13 fired 창(24시간)·정렬·20개 ----------------------------------------------------


def test_w13_fired_window_is_last_24_hours_strictly(client, container, clock):
    # 5.3: reminder_fired_at > now − 24시간 (경계 같으면 빠짐)
    todo_id = sent_one_at(container, clock, "보고서", NOW0 + timedelta(hours=1))
    fired = NOW0 + timedelta(hours=1)
    clock.set(fired + timedelta(hours=24) - timedelta(seconds=1))
    assert ids(reminders(client)["fired"]) == [todo_id]
    clock.set(fired + timedelta(hours=24))
    assert reminders(client)["fired"] == []
    clock.set(fired + timedelta(days=3))
    assert reminders(client)["fired"] == []


def test_w13_fired_sorted_by_fired_at_desc(client, container, clock):
    a = sent_one_at(container, clock, "가", NOW0 + timedelta(hours=1))
    b = sent_one_at(container, clock, "나", NOW0 + timedelta(hours=3))
    c = sent_one_at(container, clock, "다", NOW0 + timedelta(hours=2))
    clock.set(NOW0 + timedelta(hours=4))
    body = reminders(client)
    assert ids(body["fired"]) == [b, c, a]
    assert [parse_utc(e["fired_at"]) for e in body["fired"]] == [
        NOW0 + timedelta(hours=3),
        NOW0 + timedelta(hours=2),
        NOW0 + timedelta(hours=1),
    ]


def test_w13_fired_same_fired_at_sorted_by_id_desc(client, container, clock):
    # 5.3: 같으면 id 내림차순. 같은 run_due()에서 보내면 fired_at이 같다
    made = [seed(container, f"할 일 {i}", remind_at=REMIND_KST) for i in range(5)]
    create_conversation(client)
    clock.set(REMIND_UTC + timedelta(minutes=1))
    assert run(container) == RunResult(sent=5)
    body = reminders(client)
    assert ids(body["fired"]) == sorted(made, reverse=True)
    assert len({e["fired_at"] for e in body["fired"]}) == 1


def test_w13_fired_sent_and_missed_mixed_in_one_list(client, container, clock):
    create_conversation(client)
    missed = seed(container, "놓침", remind_in_minutes=1)  # 03:01Z
    sent = seed(container, "보냄", remind_at=REMIND_KST)  # 00:00Z 다음날
    t = datetime(2026, 12, 13, 3, 2, tzinfo=UTC)  # 놓침 24h1m, 보냄 3h2m 늦음
    clock.set(t)
    assert run(container) == RunResult(sent=1, late=1, missed=1)
    states = {e["todo_id"]: (e["state"], e["late"]) for e in reminders(client)["fired"]}
    assert states == {missed: ("MISSED", False), sent: ("SENT", True)}


def test_w13_fired_is_at_most_20_newest(client, container, clock):
    # 5.3·W-13: 최대 20개, fired_at 내림차순이라 가장 최근 20개
    made = [
        sent_one_at(container, clock, f"알림 {i}", NOW0 + timedelta(minutes=10 * (i + 1)))
        for i in range(25)
    ]
    body = reminders(client)
    assert len(body["fired"]) == 20
    assert ids(body["fired"]) == list(reversed(made))[:20]


def test_w13_fired_limit_applies_after_window(client, container, clock):
    # 창 밖(24시간 전)의 것은 세지 않는다: 창 안 3개면 3개
    old = [
        sent_one_at(container, clock, f"옛 {i}", NOW0 + timedelta(minutes=10 * (i + 1)))
        for i in range(20)
    ]
    new = [
        sent_one_at(container, clock, f"새 {i}", NOW0 + timedelta(hours=30, minutes=i + 1))
        for i in range(3)
    ]
    body = reminders(client)
    assert ids(body["fired"]) == list(reversed(new))
    assert not set(old) & set(ids(body["fired"]))


# since ---------------------------------------------------------------------------


def test_since_filters_fired_strictly_after(client, container, clock):
    # 5.3: fired_at > max(since, now − 24시간)
    a = sent_one_at(container, clock, "가", NOW0 + timedelta(hours=1))
    b = sent_one_at(container, clock, "나", NOW0 + timedelta(hours=2))
    clock.set(NOW0 + timedelta(hours=3))
    assert ids(reminders(client, query=since_q(z(NOW0)))["fired"]) == [b, a]
    one_hour = z(NOW0 + timedelta(hours=1))
    assert ids(reminders(client, query=since_q(one_hour))["fired"]) == [b]  # 같으면 빠짐
    just_before = z(NOW0 + timedelta(hours=1) - timedelta(seconds=1))
    assert ids(reminders(client, query=since_q(just_before))["fired"]) == [b, a]


def test_since_older_than_24_hours_is_floored_to_24_hours(client, container, clock):
    old = sent_one_at(container, clock, "옛", NOW0 + timedelta(hours=1))
    new = sent_one_at(container, clock, "새", NOW0 + timedelta(hours=26))
    clock.set(NOW0 + timedelta(hours=27))  # 옛은 26시간 전
    body = reminders(client, query=since_q("2026-12-01T00:00:00Z"))
    assert ids(body["fired"]) == [new]
    assert old not in ids(body["fired"])


def test_since_does_not_affect_upcoming(client, container, clock):
    # since는 fired만 거른다. 미래의 since면 fired는 비고 upcoming은 그대로
    sent = sent_one_at(container, clock, "보냄", NOW0 + timedelta(hours=1))
    pending = seed(container, "예정", remind_at="2026-12-20T09:00:00+09:00")
    clock.set(NOW0 + timedelta(hours=2))
    for value in ("2026-12-12T00:00:00Z", "2026-12-25T00:00:00Z"):
        body = reminders(client, query=since_q(value))
        assert ids(body["upcoming"]) == [pending], value
    assert ids(reminders(client, query=since_q("2026-12-12T00:00:00Z"))["fired"]) == [sent]
    assert reminders(client, query=since_q("2026-12-25T00:00:00Z"))["fired"] == []


@pytest.mark.parametrize(
    "value",
    [
        "2026-12-12T13:30:00+09:00",
        "2026-12-12T04:30:00Z",
        "2026-12-11T23:30:00-05:00",
        "2026-12-12T04:30Z",
        "2026-12-12T04:30:00.000Z",  # 화면의 Date.toISOString() 모양(밀리초)
        "2026-12-12T04:30:00.000000+00:00",
    ],
    ids=["kst", "z", "minus5", "no_seconds", "millis_z", "micros"],
)
def test_since_accepts_iso_with_timezone_and_converts_offset(client, container, clock, value):
    # 5.3: 시간대가 붙은 ISO-8601. 모두 같은 순간(04:30Z)이라 결과가 같다
    a = sent_one_at(container, clock, "가", NOW0 + timedelta(hours=1))  # 04:00Z
    b = sent_one_at(container, clock, "나", NOW0 + timedelta(hours=2))  # 05:00Z
    clock.set(NOW0 + timedelta(hours=3))
    body = reminders(client, query=since_q(value))
    assert ids(body["fired"]) == [b]
    assert a not in ids(body["fired"])


def test_since_round_trip_from_now_minus_60_seconds(client, container, clock):
    # KAN-48 7.4: 화면은 받은 now에서 60초를 뺀 값을 다음 since로 넘긴다.
    # 받은 now를 그대로·60초 뺀 값(Z, 밀리초 Z)으로 다시 보내도 400이 아니고,
    # 그 사이 보낸 알림은 빠지지 않는다
    clock.set(datetime(2026, 12, 12, 3, 0, 30, tzinfo=UTC))
    first = reminders(client)
    since_dt = parse_utc(first["now"]) - timedelta(seconds=60)
    todo_id = sent_one_at(container, clock, "보고서", datetime(2026, 12, 12, 3, 0, 40, tzinfo=UTC))
    clock.set(datetime(2026, 12, 12, 3, 0, 45, tzinfo=UTC))
    millis = since_dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{since_dt.microsecond // 1000:03d}Z"
    for value in (first["now"], z(since_dt), millis):
        assert ids(reminders(client, query=since_q(value))["fired"]) == [todo_id], value


@pytest.mark.parametrize(
    "query",
    [
        "?since=2026-12-12T04:30:00",  # 시간대 없음
        "?since=2026-12-12",  # 날짜만
        "?since=yesterday",
        "?since=1765508400",  # 숫자 타임스탬프
        "?since=2026-13-40T04:30:00Z",  # 없는 날짜
        "?since=2026-12-12T25:00:00Z",  # 없는 시각
        "?since=2026-12-12T13:30:00+09:00",  # 날것 + → 공백 (질의 디코딩)
        "?since=",  # 빈 값
        "?since=" + "9" * 41,  # 40자 넘음
    ],
    ids=[
        "no_tz",
        "date_only",
        "word",
        "epoch",
        "bad_date",
        "bad_time",
        "raw_plus",
        "empty",
        "too_long",
    ],
)
def test_since_bad_format_is_400_invalid_request(client, container, query):
    # 5.3·5.5: since 형식이 틀리면 400 INVALID_REQUEST(새 에러 코드 없음)
    seed(container, "보고서", remind_at=REMIND_KST)
    assert_error(reminders_raw(client, query=query), 400, "INVALID_REQUEST")


# 12장 로그 --------------------------------------------------------------------------


def test_logs_have_no_since_value_or_titles(client, container, clock, caplog):
    # 12장·POL-17: 새 경로는 기존 요청 로그 그대로(경로·상태 코드), since 값·제목은 남기지 않음
    caplog.set_level(logging.DEBUG)
    # 준비 바뀜(KAN-55 spec 5.4, `AC26-5`): 성공한 확인 줄은 DEBUG로 내려가 그 수준도 모은다
    caplog.set_level(logging.DEBUG, logger="app.request")
    sent_one_at(container, clock, "비밀 보고서", NOW0 + timedelta(hours=1))
    seed(container, "비밀 회의록", remind_at="2026-12-20T09:00:00+09:00")
    clock.set(NOW0 + timedelta(hours=2))
    since_value = "2026-12-12T03:17:42+09:00"
    caplog.clear()

    reminders(client, query=since_q(since_value))
    reminders(client, query=since_q("2026-12-12T03:17:43Z"))
    reminders_raw(client, query="?since=2026-12-12T03:17:44")  # 400도

    # 앱 로그만 본다(테스트 클라이언트 httpx의 요청 줄은 서버 로그가 아니다)
    logged = "\n".join(r.getMessage() for r in caplog.records if r.name.startswith("app"))
    assert "path=/v1/reminders status=200" in logged
    assert "path=/v1/reminders status=400" in logged
    for secret in ("비밀", "보고서", "회의록", "03:17:4", "03%3A17", "since="):
        assert secret not in logged, secret
