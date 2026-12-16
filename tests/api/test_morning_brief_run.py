"""아침 브리핑 보내기, 앱 조립 그대로 (KAN-54 spec 6.1~6.3·9.4, POL-67, AC25-1~AC25-7).

확인 작업 스레드는 테스트에서 꺼져 있어 `container.morning_briefs.run_due()`를 직접 부른다.
푸시는 `fake_push`(`FakePush`). 경합(9.4)은 파일 SQLite와 PostgreSQL(`[pg]`, 두 세션)에서.
"""

from __future__ import annotations

import json
import threading
from datetime import UTC, date, datetime

import pytest
from sqlalchemy import text

from app.application.morning_brief_service import BriefRunResult, MorningBriefService
from app.config import Settings
from app.domain.models import BriefResult, MorningBrief
from tests.conftest import headers
from tests.pg import database_name, hold_message_insert, wait_for_lock_wait
from tests.push_keys import subscription_body

TODAY = date(2026, 12, 13)
AT_0500 = datetime(2026, 12, 12, 20, 0, tzinfo=UTC)  # 12-13 05:00 KST
AT_0600 = datetime(2026, 12, 12, 21, 0, tzinfo=UTC)
AT_0729_59 = datetime(2026, 12, 12, 22, 29, 59, tzinfo=UTC)
AT_0730_05 = datetime(2026, 12, 12, 22, 30, 5, tzinfo=UTC)
AT_0800_05 = datetime(2026, 12, 12, 23, 0, 5, tzinfo=UTC)
AT_0900 = datetime(2026, 12, 13, 0, 0, tzinfo=UTC)
AT_1030 = datetime(2026, 12, 13, 1, 30, 5, tzinfo=UTC)
AT_1100 = datetime(2026, 12, 13, 2, 0, 0, tzinfo=UTC)
AT_1130 = datetime(2026, 12, 13, 2, 30, 5, tzinfo=UTC)
NEXT_0800_05 = datetime(2026, 12, 13, 23, 0, 5, tzinfo=UTC)
AC25_1_TEXT = (
    "아침 브리핑: 오늘 할 일 5개\n"
    "기한 지남 1개: 세금 신고\n"
    "오늘 마감 2개: 보고서, 회의 준비\n"
    "남은 일 2개"
)


def put(client, body, user: str = "alice"):
    res = client.put("/v1/morning-brief", json=body, headers=headers(user))
    assert res.status_code == 200, res.text
    return res


def new_conversation(client, clock, user: str = "alice") -> str:
    conv_id = client.post("/v1/conversations", json={}, headers=headers(user)).json()["id"]
    clock.advance(seconds=1)  # 가장 최근 대화를 시계로 정한다 (I-15)
    return conv_id


def messages(client, conv_id: str, user: str = "alice") -> list[dict]:
    res = client.get(f"/v1/conversations/{conv_id}/messages", headers=headers(user))
    assert res.status_code == 200
    return res.json()["items"]


def notice_count(container, user: str = "alice") -> int:
    with container.uow_factory() as uow:
        return uow.session.execute(
            text("SELECT count(*) FROM messages WHERE user_id = :u AND role = 'notice'"),
            {"u": user},
        ).scalar_one()


def stored(container, user: str = "alice") -> MorningBrief | None:
    with container.uow_factory() as uow:
        return uow.morning_briefs.get(user)


def add_todo(container, clock, title: str, due: str | None = None, user: str = "alice") -> str:
    with container.uow_factory(write=True) as uow:
        todo = container.todo_service.add(uow, user, title, due)
        uow.commit()
    clock.advance(seconds=1)
    return todo.id


def seed_ac25_1(client, container, clock, user: str = "alice") -> tuple[str, str]:
    """spec 15장 AC25-1 준비: 05:00에 켬, 대화 둘, OPEN 5개 + DONE 1개."""
    clock.set(AT_0500)
    put(client, {"enabled": True}, user)
    older = new_conversation(client, clock, user)
    latest = new_conversation(client, clock, user)
    add_todo(container, clock, "세금 신고", "2026-12-12", user)
    add_todo(container, clock, "보고서", "2026-12-13", user)
    add_todo(container, clock, "회의 준비", "2026-12-13", user)
    add_todo(container, clock, "언젠가 1", None, user)
    add_todo(container, clock, "언젠가 2", None, user)
    done = add_todo(container, clock, "끝난 일", None, user)
    with container.uow_factory(write=True) as uow:
        container.todo_service.complete(uow, user, done)
        uow.commit()
    return older, latest


def test_ac25_1_brief_matches_briefing_api_and_uses_no_llm(client, container, clock, fake_llm):
    older, latest = seed_ac25_1(client, container, clock)
    clock.set(AT_0800_05)
    calls = len(fake_llm.calls)
    assert container.morning_briefs.run_due() == BriefRunResult(sent=1)
    assert messages(client, older) == []
    [msg] = messages(client, latest)
    assert (msg["role"], msg["content"], msg["ai_generated"]) == ("notice", AC25_1_TEXT, False)
    briefing = client.get("/v1/todos/briefing", headers=headers("alice")).json()
    assert briefing["overdue"]["count"] == 1 and briefing["due_today"]["count"] == 2
    assert briefing["rest"]["count"] == 2
    titles = [t["title"] for g in ("overdue", "due_today") for t in briefing[g]["items"]]
    assert titles == ["세금 신고", "보고서", "회의 준비"]
    assert len(fake_llm.calls) == calls
    with container.uow_factory() as uow:
        assert (
            uow.session.execute(
                text("SELECT count(*) FROM messages WHERE role = 'user'")
            ).scalar_one()
            == 0
        )
    assert stored(container).last_result is BriefResult.SENT


def test_ac25_1_user_without_conversation_gets_new_one(client, container, clock):
    clock.set(AT_0500)
    put(client, {"enabled": True})
    add_todo(container, clock, "보고서")
    clock.set(AT_0800_05)
    assert container.morning_briefs.run_due() == BriefRunResult(sent=1)
    convs = client.get("/v1/conversations", headers=headers("alice")).json()["items"]
    assert [c["title"] for c in convs] == ["새 대화"]
    assert [m["role"] for m in messages(client, convs[0]["id"])] == ["notice"]


def test_ac25_2_once_a_day_then_again_next_day(client, container, clock):
    seed_ac25_1(client, container, clock)
    clock.set(AT_0800_05)
    assert container.morning_briefs.run_due() == BriefRunResult(sent=1)
    assert container.morning_briefs.run_due() == BriefRunResult()
    assert notice_count(container) == 1
    clock.set(NEXT_0800_05)
    assert container.morning_briefs.run_due() == BriefRunResult(sent=1)
    assert notice_count(container) == 2


def test_ac25_3_no_open_todos_sends_nothing_that_day(client, container, clock):
    clock.set(AT_0500)
    put(client, {"enabled": True})
    done = add_todo(container, clock, "끝난 일")
    with container.uow_factory(write=True) as uow:
        container.todo_service.complete(uow, "alice", done)
        uow.commit()
    clock.set(AT_0800_05)
    assert container.morning_briefs.run_due() == BriefRunResult(empty=1)
    assert stored(container).last_result is BriefResult.EMPTY
    clock.set(AT_0900)
    add_todo(container, clock, "새 일")
    assert container.morning_briefs.run_due() == BriefRunResult()
    assert notice_count(container) == 0


def test_ac25_4_off_or_never_set_sends_nothing(client, container, clock):
    clock.set(AT_0500)
    put(client, {"enabled": False}, "bob")
    for user in ("alice", "bob"):
        add_todo(container, clock, "보고서", None, user)
    clock.set(AT_0800_05)
    assert container.morning_briefs.run_due() == BriefRunResult()
    assert notice_count(container, "alice") == notice_count(container, "bob") == 0
    assert client.get("/v1/morning-brief", headers=headers("alice")).json() == {
        "enabled": False,
        "time": "08:00",
    }


def test_ac25_5_sends_at_the_chosen_time_for_that_user_only(client, container, clock):
    clock.set(AT_0600)
    put(client, {"enabled": True, "time": "07:30"})
    for user in ("alice", "bob"):
        add_todo(container, clock, "보고서", None, user)
    clock.set(AT_0729_59)
    assert container.morning_briefs.run_due() == BriefRunResult()
    clock.set(AT_0730_05)
    assert container.morning_briefs.run_due() == BriefRunResult(sent=1)
    assert (notice_count(container, "alice"), notice_count(container, "bob")) == (1, 0)


def test_ac25_5_enabling_after_todays_time_starts_tomorrow(client, container, clock):
    """W-10: 08:00이 지나 켜면 오늘은 보내지 않는다(늦게 보내기는 서버·작업이 밀린 경우만)."""
    clock.set(AT_0900)
    put(client, {"enabled": True})
    add_todo(container, clock, "보고서")
    assert container.morning_briefs.run_due() == BriefRunResult()
    clock.set(NEXT_0800_05)
    assert container.morning_briefs.run_due() == BriefRunResult(sent=1)


@pytest.mark.parametrize(
    ("at", "result"),
    [(AT_1030, BriefRunResult(sent=1)), (AT_1100, BriefRunResult(sent=1))],
    ids=["10:30", "11:00"],
)
def test_ac25_6_late_within_three_hours_is_sent(client, container, clock, at, result):
    seed_ac25_1(client, container, clock)
    clock.set(at)
    assert container.morning_briefs.run_due() == result
    assert notice_count(container) == 1


def test_ac25_6_later_than_three_hours_skips_the_day(client, container, clock):
    seed_ac25_1(client, container, clock)
    clock.set(AT_1130)
    assert container.morning_briefs.run_due() == BriefRunResult(late=1)
    assert notice_count(container) == 0
    assert stored(container).last_result is BriefResult.LATE
    clock.set(NEXT_0800_05)
    assert container.morning_briefs.run_due() == BriefRunResult(sent=1)


def test_ac25_7_push_has_counts_only(client, container, clock, fake_push):
    seed_ac25_1(client, container, clock)
    for n in (1, 2):
        body = subscription_body(f"https://fcm.googleapis.com/fcm/send/b-{n}")
        assert (
            client.post("/v1/push/subscriptions", json=body, headers=headers()).status_code == 201
        )
        clock.advance(seconds=1)
    clock.set(AT_0800_05)
    assert container.morning_briefs.run_due() == BriefRunResult(sent=1)
    assert len(fake_push.sent) == 2
    assert {s.ttl_s for s in fake_push.sent} == {10800}
    payloads = fake_push.payloads()
    latest = client.get("/v1/conversations", headers=headers()).json()["items"][0]["id"]
    for p in payloads:
        assert p["kind"] == "brief"
        assert p["title"] == "AI 비서 아침 브리핑"
        assert p["body"] == "오늘 할 일 5개: 기한 지남 1, 오늘 마감 2, 남은 일 2"
        assert p["conversation_id"] == latest
        assert p["tag"] == "brief-2026-12-13"
    raw = json.dumps(payloads, ensure_ascii=False)
    for title in ("세금 신고", "보고서", "회의 준비", "언젠가", "끝난 일"):
        assert title not in raw


def test_push_failure_keeps_the_message_and_the_day(client, container, clock, fake_push):
    """푸시가 실패해도 대화 안 브리핑과 그날의 `SENT`는 그대로다 (POL-66, 5.1-2)."""
    seed_ac25_1(client, container, clock)
    endpoint = "https://fcm.googleapis.com/fcm/send/f-1"
    body = subscription_body(endpoint)
    assert client.post("/v1/push/subscriptions", json=body, headers=headers()).status_code == 201
    fake_push.failing.add(endpoint)
    clock.set(AT_0800_05)
    assert container.morning_briefs.run_due() == BriefRunResult(sent=1)
    assert fake_push.sent == []
    assert notice_count(container) == 1
    assert stored(container).last_result is BriefResult.SENT


def _run_threads(targets) -> list:
    barrier = threading.Barrier(len(targets))
    results: list = [None] * len(targets)

    def run(i: int) -> None:
        barrier.wait(5)
        try:
            results[i] = targets[i]()
        except Exception as exc:  # 스레드 밖에서 확인한다
            results[i] = exc

    threads = [threading.Thread(target=run, args=(i,)) for i in range(len(targets))]
    for t in threads:
        t.start()
    for t in threads:
        t.join(30)
    assert not any(t.is_alive() for t in threads)
    return results


class TestRaces:
    """경합 (spec 9.4): 파일 SQLite와 PostgreSQL(`[pg]`, CI `pg` 잡)에서."""

    @pytest.fixture
    def settings(self, db) -> Settings:
        return Settings(_env_file=None, database_url=db, llm_provider="fake")

    def test_two_runs_send_once(self, client, container, clock, fake_push):
        """확인 둘(스레드, 파드)이 같은 사용자를 동시에 잡아도 메시지·푸시는 하나 (AC25-2)."""
        seed_ac25_1(client, container, clock)
        body = subscription_body("https://fcm.googleapis.com/fcm/send/r-1")
        assert (
            client.post("/v1/push/subscriptions", json=body, headers=headers()).status_code == 201
        )
        clock.set(AT_0800_05)
        second = MorningBriefService(
            container.uow_factory, clock, container.briefing_service, container.push_notifier
        )
        results = _run_threads([container.morning_briefs.run_due, second.run_due])
        assert all(isinstance(r, BriefRunResult) for r in results), results
        assert sum(r.sent for r in results) == 1
        assert sum(r.failed for r in results) == 0
        assert notice_count(container) == 1
        assert len(fake_push.sent) == 1
        assert stored(container).last_result is BriefResult.SENT

    @pytest.mark.parametrize(
        "body", [{"enabled": False}, {"enabled": True, "time": "09:00"}], ids=["off", "moved"]
    )
    def test_run_and_settings_change_overlap(self, client, container, clock, body):
        """확인과 저장이 겹침: 확인이 먼저면 그날은 보내고 저장은 `last_*`를 덮지 않는다.
        저장이 먼저면 조건이 틀려 보내지 않는다. 어느 쪽이든 저장한 설정은 그대로다."""
        seed_ac25_1(client, container, clock)
        clock.set(AT_0800_05)
        results = _run_threads(
            [
                container.morning_briefs.run_due,
                lambda: client.put("/v1/morning-brief", json=body, headers=headers()),
            ]
        )
        run, res = results
        assert isinstance(run, BriefRunResult), run
        assert res.status_code == 200
        row = stored(container)
        assert row.enabled is body["enabled"]
        assert row.minute == (540 if "time" in body else 480)
        if run.sent:
            assert notice_count(container) == 1
            assert (row.last_date, row.last_result) == (TODAY, BriefResult.SENT)
        else:
            assert run == BriefRunResult() or run == BriefRunResult(skipped=1)
            assert notice_count(container) == 0
            assert row.last_date is None


@pytest.mark.pg
class TestRacesTwoSessionsPg:
    """PostgreSQL 두 세션 재현 (spec 9.4, I-43)."""

    @pytest.fixture
    def settings(self, pg_url) -> Settings:
        return Settings(_env_file=None, database_url=pg_url, llm_provider="fake")

    def test_put_waits_for_an_uncommitted_brief_and_keeps_its_day(
        self, client, container, clock, pg_admin, pg_url
    ):
        """확인이 그날을 잡고 메시지를 넣는 중(커밋 전)에 끄기가 들어오면 끄기는 잡힌 줄을
        기다린다. 확인이 커밋하면 메시지 1개·`SENT`, 끄기는 그 뒤에 켜짐만 바꾼다."""
        _, latest = seed_ac25_1(client, container, clock)
        clock.set(AT_0800_05)
        dbname = database_name(pg_url)
        out: dict = {}
        with hold_message_insert(container.engine, latest, "alice") as held:
            runner = threading.Thread(
                target=lambda: out.update(run=container.morning_briefs.run_due())
            )
            runner.start()
            wait_for_lock_wait(pg_admin, dbname)  # 확인이 순번을 기다린다(그날은 잡은 채)
            putter = threading.Thread(
                target=lambda: out.update(
                    res=client.put("/v1/morning-brief", json={"enabled": False}, headers=headers())
                )
            )
            putter.start()
            wait_for_lock_wait(pg_admin, dbname, count=2)  # 끄기가 잡힌 줄을 기다린다
            held.rollback()  # 붙잡은 메시지를 되돌리면 확인이 그 순번으로 넣고 커밋한다
            runner.join(20)
            putter.join(20)
        assert out["run"] == BriefRunResult(sent=1)
        assert out["res"].status_code == 200
        assert out["res"].json() == {"enabled": False, "time": "08:00"}
        assert stored(container) == MorningBrief("alice", False, 480, TODAY, BriefResult.SENT)
        assert notice_count(container) == 1

    def test_run_waits_for_an_uncommitted_turn_off_and_skips(
        self, client, container, clock, pg_admin, pg_url
    ):
        """끄기가 커밋 전이면 확인의 잡기가 그 줄을 기다리고, 끄기가 커밋된 뒤 조건이 틀려 0행."""
        seed_ac25_1(client, container, clock)
        clock.set(AT_0800_05)
        out: dict = {}
        with container.uow_factory(write=True) as uow:
            uow.morning_briefs.save_settings("alice", False, 480, AT_0800_05)
            runner = threading.Thread(
                target=lambda: out.update(run=container.morning_briefs.run_due())
            )
            runner.start()
            wait_for_lock_wait(pg_admin, database_name(pg_url))
            uow.commit()
        runner.join(20)
        assert out["run"] == BriefRunResult(skipped=1)
        assert notice_count(container) == 0
        assert stored(container).last_date is None
