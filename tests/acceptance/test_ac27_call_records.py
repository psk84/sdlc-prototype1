"""KAN-56 PR 10b 인수 테스트: 통화 기록 목록·한 건·열람 기록·30일 지우기 (`AC27-7`).

기준: 기획서 S27 `AC27-7`(30일 뒤 받아쓰기·요약 지움, 본인만 봄·다른 사용자 404, 볼 때마다 열람
기록, 녹음 파일 없음, 서버 로그에 번호·받아쓰기·요약 본문 없음), 정책서 POL-17·62, spec
`docs/specs/KAN-56/spec.md` 3.1, 3.3(표시 형식), 5.3, 5.4, 5.7, 6.3 끝(10분에 한 번), 6.6, 10.1
`call_access_logs`, 10.4 #7, 11장, 13장, 15장 "30일 지우기" 행, 16장 10b 행, 16.2, W-9~W-11·W-15·
W-19, 20.2 제안 1·2.

하네스: CLAUDE.md "가짜 어댑터 사용법"의 9b·9c·10a·10b 줄. 기록은 공개 API `GET /v1/calls`·
`GET /v1/calls/{id}`, 지우기는 `clock` 옮긴 뒤 `container.calls.run_due()`(경계는 직접
`container.calls.purge(now)`), 통화 심기는 9b 줄의 `uow.calls.add(Call(...))`. 저장 결과는 spec 10.1
테이블 `calls`·`call_lines`·`call_access_logs`를 SQL로 읽는다.
QA는 애플리케이션 코드와 Dev 테스트를 읽지 않았다. 기대값은 spec 문장에서 정했다.
"""

from __future__ import annotations

import logging
import threading
from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import inspect as sa_inspect
from sqlalchemy import text

from app.config import Settings
from app.domain.models import CallStatus
from app.main import create_app
from tests.acceptance.helpers import h, history
from tests.acceptance.test_ac27_call_request import (
    NUMBER_FORMS,
    as_utc,
    call_row,
    requested_call,
    seed_call,
)
from tests.acceptance.test_ac27_call_run import (
    ANSWER_AI,
    ANSWER_CALLEE,
    OPENING_NAMED,
    TASK,
    TASK_LINE,
    lines,
    placed_call,
    said,
    summaries,
    tick,
)

# --- spec 값 (5.3, 5.4, 6.6, 10.1) --------------------------------------------------------

PURGED_NOTICE = "통화 요약은 30일이 지나 지웠어요."
KEEP = timedelta(days=30)
LIST_KEYS = {
    "id",
    "practice",
    "status",
    "end_reason",
    "callee_name",
    "purpose",
    "placed_at",
    "ended_at",
    "conversation_id",
    "content_deleted",
}
DETAIL_KEYS = {
    "id",
    "practice",
    "status",
    "end_reason",
    "phone_number",
    "callee_name",
    "purpose",
    "task",
    "share",
    "caller_name",
    "expected_minutes",
    "placed_at",
    "started_at",
    "taken_over_at",
    "ended_at",
    "lines",
    "last_seq",
    "summary",
    "content_deleted",
    "conversation_id",
    # 기대 바뀜 (KAN-62 D2, spec 4.4·6장): 한 건 응답에 두 칸을 더함
    "opening",
    "estimated_cost_won",
}
LINE_KEYS = {"seq", "speaker", "text", "at"}
SHARE = [{"label": "차량 번호", "value": "12가3456"}]
CALLER = "민수"
RECORDING_WORDS = ("recording", "audio", "voice", "sound", "wav", "mp3", "녹음")


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None, database_url="sqlite://", llm_provider="fake", calling_enabled=True
    )


# --- 도우미 -----------------------------------------------------------------------------


def records(client, user: str = "alice", query: str = ""):
    return client.get(f"/v1/calls{query}", headers=h(user))


def record(client, call_id: str, user: str = "alice", query: str = ""):
    return client.get(f"/v1/calls/{call_id}{query}", headers=h(user))


def assert_error(resp, status: int, code: str) -> None:
    assert resp.status_code == status, resp.text
    assert resp.json()["error"]["code"] == code, resp.text


def access_logs(container) -> list[dict[str, Any]]:
    """spec 10.1 테이블 `call_access_logs`."""
    with container.engine.connect() as conn:
        rows = conn.execute(text("SELECT * FROM call_access_logs ORDER BY viewed_at, id"))
        return [dict(r) for r in rows.mappings()]


def full_call(client, fake_llm, container, clock, user: str = "alice"):
    """share·내 이름이 있는 `answer` 통화를 끝까지(11초) 돌린다. (대화 id, 통화 id)."""
    conv_id, _, call_id = placed_call(
        client, fake_llm, container, user=user, share=SHARE, caller_name=CALLER
    )
    tick(container, clock, 11)
    assert call_row(container, call_id)["status"] == "ENDED"
    return conv_id, call_id


def summary_notice(client, conv_id: str, call_id: str, container, user="alice") -> dict[str, Any]:
    msg_id = call_row(container, call_id)["summary_message_id"]
    (msg,) = [m for m in history(client, conv_id, user) if m["id"] == msg_id]
    return msg


def all_ids(client, user: str = "alice", limit: int = 2) -> list[str]:
    """`next_cursor`를 따라 끝까지 읽은 id."""
    out, cursor = [], None
    for _ in range(50):
        query = f"?limit={limit}" + (f"&cursor={cursor}" if cursor else "")
        resp = records(client, user, query)
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert len(body["items"]) <= limit
        out += [i["id"] for i in body["items"]]
        cursor = body["next_cursor"]
        if cursor is None:
            return out
    raise AssertionError("next_cursor가 끝나지 않는다")


# --- 5.3 목록 ----------------------------------------------------------------------------


def test_ac27_7_list_shows_only_placed_calls_newest_first(client, container, clock):
    # 5.3: placed_at 있는 통화만, placed_at 내림차순, 같으면 id 내림차순
    t0 = clock.now()
    for status in (CallStatus.REQUESTED, CallStatus.DENIED, CallStatus.BLOCKED):
        seed_call(container, clock, status)
    placed = {
        seed_call(container, clock, CallStatus.ENDED, placed_at=t0 - timedelta(hours=k)): k
        for k in (3, 1, 2)
    }
    same = [seed_call(container, clock, CallStatus.ENDED, placed_at=t0) for _ in range(3)]
    expected = sorted(same, reverse=True) + sorted(placed, key=placed.get)

    resp = records(client)

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert set(body) == {"items", "next_cursor"}
    assert [i["id"] for i in body["items"]] == expected
    assert body["next_cursor"] is None
    assert all_ids(client, limit=2) == expected
    assert all_ids(client, limit=1) == expected


def test_ac27_7_list_item_has_no_number_task_lines_or_summary(client, fake_llm, container, clock):
    # 5.3: 항목 칸 열 개. 번호·용건·받아쓰기·요약·share는 목록에 없다
    conv_id, call_id = full_call(client, fake_llm, container, clock)
    resp = records(client)
    assert resp.status_code == 200, resp.text
    (item,) = resp.json()["items"]
    assert set(item) == LIST_KEYS, item
    row = call_row(container, call_id)
    assert item == {
        "id": call_id,
        "practice": True,
        "status": "ENDED",
        "end_reason": "COMPLETED",
        "callee_name": "정비소",
        "purpose": "INQUIRY",
        "placed_at": item["placed_at"],
        "ended_at": item["ended_at"],
        "conversation_id": conv_id,
        "content_deleted": False,
    }
    assert item["placed_at"].endswith("Z") and item["ended_at"].endswith("Z"), item
    assert as_utc(item["placed_at"]) == as_utc(row["placed_at"])
    assert as_utc(item["ended_at"]) == as_utc(row["ended_at"])
    blob = resp.text
    for secret in (*NUMBER_FORMS, TASK, ANSWER_CALLEE, "12가3456", "차량 번호", "[연습 통화]"):
        assert secret not in blob, secret


def test_ac27_7_list_default_limit_is_20_and_50_is_the_max(client, container, clock):
    t0 = clock.now()
    ids = [
        seed_call(container, clock, CallStatus.ENDED, placed_at=t0 - timedelta(minutes=k))
        for k in range(51)
    ]
    first = records(client).json()
    assert [i["id"] for i in first["items"]] == ids[:20]
    assert first["next_cursor"]
    fifty = records(client, query="?limit=50").json()
    assert [i["id"] for i in fifty["items"]] == ids[:50]
    rest = records(client, query=f"?limit=50&cursor={fifty['next_cursor']}").json()
    assert [i["id"] for i in rest["items"]] == ids[50:]
    assert rest["next_cursor"] is None


@pytest.mark.parametrize("query", ["?limit=0", "?limit=51", "?limit=-1", "?limit=abc", "?limit="])
def test_ac27_7_list_bad_limit_is_400(client, container, query):
    assert_error(records(client, query=query), 400, "INVALID_REQUEST")


@pytest.mark.parametrize("cursor", ["garbage", "%00", "eyJ4IjoxfQ", "1"])
def test_ac27_7_list_bad_cursor_is_400(client, container, clock, cursor):
    seed_call(container, clock, CallStatus.ENDED, placed_at=clock.now())
    assert_error(records(client, query=f"?cursor={cursor}"), 400, "INVALID_REQUEST")


def test_ac27_7_list_is_only_the_users_own_and_leaves_no_access_log(
    client, fake_llm, container, clock
):
    # 본인 것만, 목록은 열람 기록을 남기지 않는다(W-10)
    _, alice_call = full_call(client, fake_llm, container, clock)
    _, bob_call = full_call(client, fake_llm, container, clock, user="bob")

    assert [i["id"] for i in records(client).json()["items"]] == [alice_call]
    assert [i["id"] for i in records(client, "bob").json()["items"]] == [bob_call]
    assert records(client, "carol").json() == {"items": [], "next_cursor": None}
    assert access_logs(container) == []


def test_ac27_7_list_needs_the_user_header(client):
    assert records(client).status_code == 200
    assert client.get("/v1/calls").status_code == 401
    assert client.get("/v1/calls/x").status_code == 401


# --- 5.4 한 건 ---------------------------------------------------------------------------


def test_ac27_7_detail_has_the_spec_fields(client, fake_llm, container, clock):
    conv_id, call_id = full_call(client, fake_llm, container, clock)
    row = call_row(container, call_id)

    resp = record(client, call_id)

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert set(body) == DETAIL_KEYS, set(body) ^ DETAIL_KEYS
    assert body["id"] == call_id and body["conversation_id"] == conv_id
    assert body["practice"] is True
    assert (body["status"], body["end_reason"]) == ("ENDED", "COMPLETED")
    assert body["phone_number"] == "010-1234-5678"  # 3.3 표시 형식
    assert body["callee_name"] == "정비소" and body["purpose"] == "INQUIRY"
    assert body["task"] == TASK
    assert body["share"] == SHARE
    assert body["caller_name"] == CALLER
    assert body["expected_minutes"] == 3
    for key in ("placed_at", "started_at", "ended_at"):
        assert body[key].endswith("Z"), body
        assert as_utc(body[key]) == as_utc(row[key])
    assert body["taken_over_at"] is None
    assert [set(line) for line in body["lines"]] == [LINE_KEYS] * 4
    assert [(x["seq"], x["speaker"], x["text"]) for x in body["lines"]] == [
        (1, "AI", OPENING_NAMED.format(name=CALLER)),
        (2, "AI", TASK_LINE.format(task=TASK)),
        (3, "CALLEE", ANSWER_CALLEE),
        (4, "AI", ANSWER_AI),
    ]
    assert [as_utc(x["at"]) for x in body["lines"]] == [
        as_utc(r["at"]) for r in lines(container, call_id)
    ]
    assert body["last_seq"] == 4
    assert body["summary"] == row["summary"]
    assert body["summary"] == summary_notice(client, conv_id, call_id, container)["content"]
    assert body["content_deleted"] is False


def test_ac27_7_detail_polling_returns_only_lines_after_after_seq(
    client, fake_llm, container, clock
):
    # 5.4·8장: 진행 중 폴링 — after_seq보다 큰 seq만, last_seq는 돌려준 마지막 줄
    _, _, call_id = placed_call(client, fake_llm, container)
    first = record(client, call_id).json()
    assert (first["status"], [x["seq"] for x in first["lines"]], first["last_seq"]) == (
        "IN_PROGRESS",
        [1],
        1,
    )
    assert first["summary"] is None and first["ended_at"] is None

    tick(container, clock, 4)
    second = record(client, call_id, query=f"?after_seq={first['last_seq']}").json()
    assert [(x["seq"], x["text"]) for x in second["lines"]] == [(2, TASK_LINE.format(task=TASK))]
    assert second["last_seq"] == 2

    tick(container, clock, 7)  # 11초: 끝
    third = record(client, call_id, query="?after_seq=2").json()
    assert [x["seq"] for x in third["lines"]] == [3, 4]
    assert (third["last_seq"], third["status"]) == (4, "ENDED")
    assert third["summary"].startswith("[연습 통화] 정비소 · 문의")

    nothing = record(client, call_id, query="?after_seq=4").json()
    assert (nothing["lines"], nothing["last_seq"]) == ([], 4)
    assert record(client, call_id, query="?after_seq=0").json()["last_seq"] == 4


@pytest.mark.parametrize(
    "query", ["?after_seq=-1", "?after_seq=abc", "?after_seq=1.5", "?after_seq="]
)
def test_ac27_7_detail_bad_after_seq_is_400_and_leaves_no_access_log(
    client, fake_llm, container, clock, query
):
    _, call_id = full_call(client, fake_llm, container, clock)
    assert_error(record(client, call_id, query=query), 400, "INVALID_REQUEST")
    assert access_logs(container) == []


def test_ac27_7_other_users_call_is_404_and_leaves_no_access_log(
    client, fake_llm, container, clock
):
    # AC27-7 "다른 사용자는 404", 목록에도 없음
    _, call_id = full_call(client, fake_llm, container, clock)

    resp = record(client, call_id, user="bob")

    assert_error(resp, 404, "CALL_NOT_FOUND")
    for secret in (*NUMBER_FORMS, "정비소", TASK):
        assert secret not in resp.text
    assert records(client, "bob").json()["items"] == []
    assert access_logs(container) == []


@pytest.mark.parametrize("status", [CallStatus.REQUESTED, CallStatus.DENIED, CallStatus.BLOCKED])
def test_ac27_7_not_placed_call_is_404(client, container, clock, status):
    call_id = seed_call(container, clock, status)
    assert_error(record(client, call_id), 404, "CALL_NOT_FOUND")
    assert access_logs(container) == []


def test_ac27_7_requested_call_from_a_real_request_is_404(client, fake_llm, container):
    _, _, call_id = requested_call(client, fake_llm, container)
    assert_error(record(client, call_id), 404, "CALL_NOT_FOUND")
    assert_error(record(client, "00000000-0000-0000-0000-000000000000"), 404, "CALL_NOT_FOUND")


# --- 열람 기록 (5.4 "200을 줄 때마다", W-11) ------------------------------------------------


def test_ac27_7_every_200_view_leaves_one_access_log_row(client, fake_llm, container, clock):
    _, _, call_id = placed_call(client, fake_llm, container)
    seen = []
    for after in (0, 1, 1):  # 폴링도 한 번씩
        clock.advance(seconds=2)
        seen.append(clock.now())
        assert record(client, call_id, query=f"?after_seq={after}").status_code == 200

    logs = access_logs(container)
    assert [(r["user_id"], r["call_id"]) for r in logs] == [("alice", call_id)] * 3
    assert [as_utc(r["viewed_at"]) for r in logs] == seen
    assert len({r["id"] for r in logs}) == 3
    # 목록·끊기·내가 받기는 기록이 아니다(5.3·W-10)
    records(client)
    client.post(f"/v1/calls/{call_id}/takeover", headers=h())
    assert len(access_logs(container)) == 3


def test_ac27_7_access_log_rows_carry_no_number_or_content(client, fake_llm, container, clock):
    # 10.1: 열람 기록은 누가(user_id)·언제(viewed_at)·어떤 통화(call_id)뿐
    _, call_id = full_call(client, fake_llm, container, clock)
    record(client, call_id)
    (row,) = access_logs(container)
    assert set(row) == {"id", "user_id", "call_id", "viewed_at"}
    blob = " ".join(str(v) for v in row.values())
    for secret in (*NUMBER_FORMS, "01012345678", "정비소", TASK, ANSWER_CALLEE, "12가3456", CALLER):
        assert secret not in blob, secret


# --- 6.6 30일 지우기 ------------------------------------------------------------------------


def test_ac27_7_thirty_days_after_the_end_lines_and_summary_are_deleted(
    client, fake_llm, container, clock
):
    conv_id, call_id = full_call(client, fake_llm, container, clock)
    before = call_row(container, call_id)
    notice = summary_notice(client, conv_id, call_id, container)
    record(client, call_id)
    clock.set(as_utc(before["ended_at"]) + KEEP + timedelta(minutes=1))

    container.calls.run_due()

    row = call_row(container, call_id)
    assert lines(container, call_id) == []
    assert row["summary"] is None
    assert row["share"] == "[]"
    assert as_utc(row["content_deleted_at"]) == clock.now()
    # 6.6의 3: 번호·이름·용건·상태·시각은 남는다
    for key in (
        "callee_number",
        "callee_name",
        "task",
        "status",
        "end_reason",
        "placed_at",
        "started_at",
        "ended_at",
        "conversation_id",
        "summary_message_id",
    ):
        assert row[key] == before[key], key
    # 6.6의 2: 요약 알림 본문만 고정 문장으로, 다른 메시지는 그대로
    after = history(client, conv_id)
    (changed,) = [m for m in after if m["id"] == notice["id"]]
    assert changed["content"] == PURGED_NOTICE
    assert changed["role"] == "notice"
    assert summaries(client, conv_id) == []
    assert "연습 통화를 걸었어요: 정비소" in [m["content"] for m in after]
    # 열람 기록은 지우지 않는다(20.2 제안 2)
    assert len(access_logs(container)) == 1


def test_ac27_7_purged_call_api_shows_content_deleted(client, fake_llm, container, clock):
    # 5.4: lines [], summary null, share [], content_deleted true. 목록도 content_deleted true
    _, call_id = full_call(client, fake_llm, container, clock)
    polled = record(client, call_id).json()
    clock.set(as_utc(call_row(container, call_id)["ended_at"]) + KEEP + timedelta(minutes=1))
    container.calls.run_due()

    body = record(client, call_id).json()

    assert (body["lines"], body["summary"], body["share"], body["content_deleted"]) == (
        [],
        None,
        [],
        True,
    )
    assert body["phone_number"] == "010-1234-5678"
    assert body["task"] == TASK and body["callee_name"] == "정비소"
    assert (body["status"], body["end_reason"]) == ("ENDED", "COMPLETED")
    # 폴링하던 화면(after_seq = 앞 last_seq)에는 last_seq 그대로 (5.4)
    again = record(client, call_id, query=f"?after_seq={polled['last_seq']}").json()
    assert (again["lines"], again["last_seq"]) == ([], polled["last_seq"])
    (item,) = records(client).json()["items"]
    assert item["content_deleted"] is True
    for secret in (ANSWER_CALLEE, "12가3456", "[연습 통화]"):
        assert secret not in record(client, call_id).text


def test_ac27_7_twenty_nine_days_later_nothing_is_deleted(client, fake_llm, container, clock):
    conv_id, call_id = full_call(client, fake_llm, container, clock)
    kept = said(container, call_id), call_row(container, call_id)["summary"]
    clock.advance(days=29, hours=23)

    container.calls.run_due()

    assert (said(container, call_id), call_row(container, call_id)["summary"]) == kept
    assert call_row(container, call_id)["content_deleted_at"] is None
    assert record(client, call_id).json()["content_deleted"] is False
    assert len(summaries(client, conv_id)) == 1


def test_ac27_7_purge_boundary_is_strictly_older_than_thirty_days(
    client, fake_llm, container, clock
):
    # 6.6 "now - 30일보다 ended_at이 이른" → 꼭 30일은 남고, 1초 넘으면 지운다
    _, call_id = full_call(client, fake_llm, container, clock)
    ended = as_utc(call_row(container, call_id)["ended_at"])

    clock.set(ended + KEEP)
    container.calls.purge(clock.now())
    assert call_row(container, call_id)["content_deleted_at"] is None
    assert len(lines(container, call_id)) == 4

    clock.set(ended + KEEP + timedelta(seconds=1))
    content, _ = container.calls.purge(clock.now())
    assert content == 1
    assert call_row(container, call_id)["content_deleted_at"] is not None
    assert lines(container, call_id) == []
    # 다시 지워도 같다(두 번째는 0)
    assert container.calls.purge(clock.now())[0] == 0


def test_ac27_7_in_progress_and_recent_calls_are_never_purged(client, fake_llm, container, clock):
    # 진행 중(내가 받은) 통화는 30일이 지나도 지우지 않는다(ENDED만, 6.6)
    _, _, call_id = placed_call(client, fake_llm, container, script="long_talk")
    client.post(f"/v1/calls/{call_id}/takeover", headers=h())
    kept = said(container, call_id)
    container.calls.purge(clock.now() + KEEP + timedelta(days=1))
    assert said(container, call_id) == kept
    assert call_row(container, call_id)["content_deleted_at"] is None


def test_ac27_7_purge_runs_from_the_job_at_most_every_ten_minutes(
    client, fake_llm, container, clock
):
    # 6.3 끝: run_due()는 10분에 한 번 지우기를 부른다
    _, alice = full_call(client, fake_llm, container, clock)
    clock.advance(minutes=5)
    _, bob = full_call(client, fake_llm, container, clock, user="bob")
    alice_end = as_utc(call_row(container, alice)["ended_at"])
    bob_end = as_utc(call_row(container, bob)["ended_at"])
    assert bob_end - alice_end > timedelta(minutes=5)

    clock.set(alice_end + KEEP + timedelta(minutes=1))
    container.calls.run_due()  # 지우기 회차: alice만 30일 넘음
    purged_at = clock.now()
    assert call_row(container, alice)["content_deleted_at"] is not None
    assert call_row(container, bob)["content_deleted_at"] is None

    clock.set(max(bob_end + KEEP + timedelta(seconds=1), purged_at + timedelta(minutes=5)))
    assert clock.now() < purged_at + timedelta(minutes=10)
    container.calls.run_due()  # 10분 안: 지우지 않음
    assert call_row(container, bob)["content_deleted_at"] is None

    clock.set(purged_at + timedelta(minutes=10, seconds=1))
    container.calls.run_due()
    assert call_row(container, bob)["content_deleted_at"] is not None
    assert lines(container, bob) == []


def test_w15_unplaced_call_rows_older_than_thirty_days_are_deleted(
    client, fake_llm, container, clock
):
    # W-15: created_at이 30일보다 이른 REQUESTED·DENIED·BLOCKED 행은 지운다. 걸었던 통화 행은 남는다
    t0 = clock.now()
    old = [
        seed_call(container, clock, s)
        for s in (CallStatus.REQUESTED, CallStatus.DENIED, CallStatus.BLOCKED)
    ]
    placed = seed_call(container, clock, CallStatus.ENDED, placed_at=t0)
    clock.advance(days=1)
    young = [
        seed_call(container, clock, s)
        for s in (CallStatus.REQUESTED, CallStatus.DENIED, CallStatus.BLOCKED)
    ]
    clock.set(t0 + KEEP + timedelta(minutes=1))

    _, deleted = container.calls.purge(clock.now())

    assert deleted == 3
    with container.engine.connect() as conn:
        left = {r[0] for r in conn.execute(text("SELECT id FROM calls"))}
    assert left == {placed, *young}
    assert not set(old) & left


def test_w15_requested_call_from_a_real_request_is_deleted_after_thirty_days(
    client, fake_llm, container, clock
):
    _, _, call_id = requested_call(client, fake_llm, container)
    clock.advance(days=30, minutes=1)
    container.calls.run_due()
    with container.engine.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM calls")).scalar_one() == 0


# --- 녹음 없음, 테이블 (AC27-7, 10.1) ------------------------------------------------------


@pytest.fixture
def db_container(db, fake_llm, clock):
    st = Settings(_env_file=None, database_url=db, llm_provider="fake", calling_enabled=True)
    app = create_app(settings=st, llm=fake_llm, clock=clock)
    from fastapi.testclient import TestClient

    with TestClient(app) as c:
        yield c, app.state.container
    app.state.container.engine.dispose()


def test_ac27_7_no_recording_column_or_table(db_container):
    # AC27-7 "녹음 파일은 없다", POL-62: 통화 테이블에 녹음 칸이 없고 녹음 테이블도 없다
    _, container = db_container
    insp = sa_inspect(container.engine)
    tables = set(insp.get_table_names())
    assert {"calls", "call_lines", "call_access_logs"} <= tables
    for table in tables:
        assert not any(w in table.lower() for w in RECORDING_WORDS), table
    for table in ("calls", "call_lines", "call_access_logs"):
        for col in insp.get_columns(table):
            assert not any(w in col["name"].lower() for w in RECORDING_WORDS), (table, col["name"])


def test_call_access_logs_table_matches_spec(db_container):
    # 10.1: id String(36) PK, user_id String(64), call_id String(36)(FK 없음), viewed_at
    # DateTime(tz), 색인 (call_id, viewed_at)
    _, container = db_container
    insp = sa_inspect(container.engine)
    cols = {c["name"]: c for c in insp.get_columns("call_access_logs")}
    assert set(cols) == {"id", "user_id", "call_id", "viewed_at"}
    assert getattr(cols["id"]["type"], "length", None) == 36
    assert getattr(cols["user_id"]["type"], "length", None) == 64
    assert getattr(cols["call_id"]["type"], "length", None) == 36
    assert insp.get_pk_constraint("call_access_logs")["constrained_columns"] == ["id"]
    assert insp.get_foreign_keys("call_access_logs") == []
    assert ["call_id", "viewed_at"] in [
        i["column_names"] for i in insp.get_indexes("call_access_logs")
    ]


def test_ac27_7_access_log_survives_on_both_databases(db_container, fake_llm, clock):
    # 같은 동작을 PostgreSQL에서도: 볼 때마다 한 줄, 다른 사용자 404는 남지 않음
    client, container = db_container
    _, _, call_id = placed_call(client, fake_llm, container)
    for _ in range(2):
        assert record(client, call_id).status_code == 200
    assert_error(record(client, call_id, user="bob"), 404, "CALL_NOT_FOUND")
    assert [(r["user_id"], r["call_id"]) for r in access_logs(container)] == [
        ("alice", call_id)
    ] * 2


def test_ac27_7_two_pods_purging_at_once_give_the_same_result(db, fake_llm, clock):
    # 15장 "두 파드가 같은 행을 지워도 결과 같음": 같은 순간 purge 둘 → 오류 없음,
    # 결과는 한 번 지운 것과 같음
    from fastapi.testclient import TestClient

    apps = []
    for _ in range(2):
        st = Settings(_env_file=None, database_url=db, llm_provider="fake", calling_enabled=True)
        apps.append(create_app(settings=st, llm=fake_llm, clock=clock))
    containers = [a.state.container for a in apps]
    with TestClient(apps[0]) as client, TestClient(apps[1]):
        ended = []
        for user in ("alice", "bob", "carol"):
            conv_id, call_id = full_call(client, fake_llm, containers[0], clock, user=user)
            ended.append((user, conv_id, call_id))
        clock.advance(days=30, minutes=1)
        barrier = threading.Barrier(2)
        errors: list[BaseException] = []

        def go(c):
            try:
                barrier.wait(10)
                c.calls.purge(clock.now())
            except BaseException as exc:  # pragma: no cover - 실패 진단용
                errors.append(exc)

        threads = [threading.Thread(target=go, args=(c,)) for c in containers]
        for t in threads:
            t.start()
        for t in threads:
            t.join(30)
        assert errors == [], errors
        for user, conv_id, call_id in ended:
            row = call_row(containers[0], call_id)
            assert row["summary"] is None and row["content_deleted_at"] is not None
            assert lines(containers[0], call_id) == []
            contents = [
                m["content"] for m in history(client, conv_id, user) if m["role"] == "notice"
            ]
            assert contents.count(PURGED_NOTICE) == 1, contents
    for c in containers:
        c.engine.dispose()


# --- 13장 로그 (AC27-7 "서버 로그에 번호·받아쓰기·요약 본문이 없다") ----------------------------


def test_ac27_7_logs_hold_no_number_transcript_or_summary(
    client, fake_llm, container, clock, caplog
):
    # 통화 한 번을 끝까지(요청 → 허용 → 진행 → 기록 보기·폴링 → 받기 → 끊기 → 지우기) 돌린 뒤
    # DEBUG 로그 전체에 번호(정리 전·후·표시 형식), 상대 이름, 용건, share, 내 이름, 받아쓰기 줄,
    # 요약 본문, provider_ref, after_seq 값이 없다
    caplog.set_level(logging.DEBUG)
    conv_id, _, call_id = placed_call(
        client, fake_llm, container, script="long_talk", share=SHARE, caller_name=CALLER
    )
    first = full_call(client, fake_llm, container, clock, user="bob")
    for _ in range(3):
        tick(container, clock, 10)
        record(client, call_id, query="?after_seq=1")
        record(client, first[1], user="bob", query="?after_seq=2")
    records(client)
    record(client, call_id, user="bob")
    client.post(f"/v1/calls/{call_id}/takeover", headers=h())
    client.post(f"/v1/calls/{call_id}/hangup", headers=h())
    ref = call_row(container, call_id)["provider_ref"]
    texts = [t for _, t in said(container, call_id)] + [t for _, t in said(container, first[1])]
    summaries_text = [call_row(container, c)["summary"] for c in (call_id, first[1])]
    clock.advance(days=30, minutes=11)
    container.calls.run_due()
    assert call_row(container, call_id)["content_deleted_at"] is not None

    logged = "\n".join(
        r.getMessage() for r in caplog.records if not r.name.startswith(("httpx", "httpcore"))
    )
    assert "path=/v1/calls/{call_id} status=200" in logged  # 13장: 경로 틀
    secrets = [
        *NUMBER_FORMS,
        "01012345678",
        "정비소",
        TASK,
        "12가3456",
        "차량 번호",
        CALLER,
        ref,
        "practice:",
        "[연습 통화]",
        "after_seq=",
        *[t for t in texts if t],
        *[line for s in summaries_text if s for line in s.splitlines()],
    ]
    for secret in secrets:
        assert secret not in logged, secret
