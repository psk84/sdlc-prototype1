"""KAN-54 PR 8b QA 인수 테스트: 아침 브리핑 확인의 경합 (spec 9.4, I-43).

AC25-2 "확인 작업이 두 번 동시에 돌면 그날 브리핑은 하나뿐"과 9.4 표의 브리핑 줄:
- 브리핑 확인 둘이 같은 사용자를 동시에 잡음 → 메시지 1개, `last_result = SENT`(6.1 조건부 갱신).
  spec이 이름을 정한 `test_ac25_2_two_runs_send_once`를 파일 SQLite와 `[pg]`로 돈다.
- 브리핑 확인과 설정 저장(끄기·시각 바꿈)이 겹침 → 저장이 먼저면 0행으로 건너뜀, 확인이 먼저면
  그날은 보내고 저장은 `last_*`를 덮지 않음(6.1, 6.4-2).
- 브리핑 메시지 순번이 다른 세션의 메시지와 충돌 → 그 트랜잭션 롤백 뒤 한 번 다시(6.1). spec은
  "`pg`에서 재현 어려움 → 단위 테스트로만"이라 했지만 하네스 `tests.pg.hold_message_insert`로
  PostgreSQL 두 세션에서 재현해 본다(`_pg` 테스트).

기대값: docs/specs/KAN-54/spec.md 6.1(①·② 흐름, claim 조건, 실패와 롤백), 6.4-2·3, 9.4 표,
14장(격리 수준, 여러 파드), 15장 AC25-2 (동시) 행. 하네스: CLAUDE.md "아침 브리핑 보내기"
(`MorningBriefService(container.uow_factory, clock, container.briefing_service,
container.push_notifier)`를 하나 더 만듦), "PostgreSQL에서도"(`settings(db)`, `pg_url`·`pg_admin`,
`hold_message_insert`·`wait_for_lock_wait`), "알림 보내기"의 "첫 쓰기 전" 팩토리 감싸개.
애플리케이션 코드와 Dev 테스트는 읽지 않았다.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.adapters.outbound.clock import FixedClock
from app.adapters.outbound.push.fake import FakePush
from app.application.morning_brief_service import BriefRunResult, MorningBriefService
from app.config import Settings
from app.domain.models import BriefResult
from app.main import create_app
from tests.acceptance.helpers import create_conversation, h, history
from tests.conftest import DEFAULT_NOW
from tests.pg import database_name, hold_message_insert, wait_for_lock_wait
from tests.push_keys import subscription_body

WAIT_S = 10.0
PATH = "/v1/morning-brief"
FCM = "https://fcm.googleapis.com/fcm/send/"
FIELDS = ("sent", "empty", "late", "deferred", "skipped", "failed", "not_yet")


@pytest.fixture
def settings(db) -> Settings:
    # CLAUDE.md "PostgreSQL에서도": [sqlite](파일)·[pg]. 메모리 SQLite는 연결 하나라 경합이 없다
    return Settings(_env_file=None, database_url=db, llm_provider="fake")


def kst(day: int, hour: int, minute: int = 0, second: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, second, tzinfo=UTC) - timedelta(hours=9)


def put_ok(client, body: dict, user: str = "alice") -> None:
    resp = client.put(PATH, json=body, headers=h(user))
    assert resp.status_code == 200, resp.text


def seed_todo(container, title: str, due: str | None, user: str = "alice") -> None:
    with container.uow_factory() as uow:
        container.todo_service.add(uow, user, title, due)
        uow.commit()


def stored(container, user: str = "alice"):
    with container.uow_factory() as uow:
        return uow.morning_briefs.get(user)


def briefs(client, user: str = "alice") -> list[str]:
    resp = client.get("/v1/conversations", headers=h(user))
    assert resp.status_code == 200, resp.text
    out: list[str] = []
    for conv in resp.json()["items"]:
        out += [
            m["content"]
            for m in history(client, conv["id"], user)
            if m["role"] == "notice" and m["content"].startswith("아침 브리핑:")
        ]
    return out


def service(container, clock) -> MorningBriefService:
    """두 번째 파드 흉내(CLAUDE.md): 같은 팩토리·시계·브리핑·알림."""
    return MorningBriefService(
        container.uow_factory, clock, container.briefing_service, container.push_notifier
    )


def total(results: list[BriefRunResult]) -> BriefRunResult:
    return BriefRunResult(**{f: sum(getattr(r, f) for r in results) for f in FIELDS})


def run_together(fns: list[Callable[[], Any]]) -> list[Any]:
    barrier = threading.Barrier(len(fns))
    results: list[Any] = [None] * len(fns)
    errors: list[BaseException] = []

    def worker(i: int, fn: Callable[[], Any]) -> None:
        try:
            barrier.wait(WAIT_S)
            results[i] = fn()
        except BaseException as exc:  # pragma: no cover - 실패 진단용
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i, f), daemon=True) for i, f in enumerate(fns)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(WAIT_S)
        assert not t.is_alive(), "동시 호출이 시간 안에 끝나지 않았다"
    assert not errors, errors
    return results


class BeforeFirstWrite:
    """확인 ①(읽기) 뒤 ②(첫 쓰기 트랜잭션) 직전에 변경을 넣는 감싸개(CLAUDE.md "알림 보내기"의
    "첫 쓰기 전" 팩토리 감싸개를 브리핑에 같은 꼴로)."""

    def __init__(self, inner, hook: Callable[[], None]) -> None:
        self.inner = inner
        self.hook = hook
        self.fired = False

    def __call__(self, *args: Any, **kwargs: Any):
        write = kwargs.get("write", args[0] if args else False)
        if write and not self.fired:
            self.fired = True
            self.hook()
        return self.inner(*args, **kwargs)


# ---------------------------------------------------------------- AC25-2 (동시)


def test_ac25_2_two_runs_send_once(client, container, clock, fake_push):
    """spec 9.4 첫 줄, 15장 AC25-2 (동시): `MorningBriefService` 둘을 스레드 둘이 `Barrier` 뒤
    `run_due()` → 메시지 1개, 결과 합 `sent == 1`, `last_result = SENT`, 푸시 1개. 사흘 연속
    날마다 다시 겨룬다."""
    clock.set(kst(13, 5))
    put_ok(client, {"enabled": True})
    create_conversation(client)
    seed_todo(container, "보고서", None)
    resp = client.post("/v1/push/subscriptions", json=subscription_body(FCM + "e-1"), headers=h())
    assert resp.status_code == 201, resp.text
    services = [service(container, clock) for _ in range(2)]

    for n, day in enumerate((13, 14, 15), start=1):
        clock.set(kst(day, 8, 0, 5))
        results = run_together([s.run_due for s in services])
        assert total(results).sent == 1, (day, results)
        assert total(results).failed == 0, (day, results)
        assert len(briefs(client)) == n, day
        assert len(fake_push.sent) == n, day
        row = stored(container)
        assert (row.last_date, row.last_result) == (date(2026, 12, day), BriefResult.SENT)


@pytest.mark.parametrize("workers", [2, 4])
def test_ac25_2_many_users_many_runs_each_get_one(client, container, clock, fake_push, workers):
    """6.1·14장 "여러 파드": 사용자 여섯(시각 셋)을 확인 2·4개가 동시에 돌아도 사용자마다 하나."""
    clock.set(kst(13, 5))
    users = [f"user{i}" for i in range(6)]
    for i, user in enumerate(users):
        put_ok(client, {"enabled": True, "time": ("07:00", "07:30", "08:00")[i % 3]}, user)
        seed_todo(container, f"{user} 할 일", None, user)
    clock.set(kst(13, 8, 0, 5))

    results = run_together([service(container, clock).run_due for _ in range(workers)])

    assert total(results).sent == 6, results
    assert total(results).failed == 0, results
    for user in users:
        assert briefs(client, user) == [
            "아침 브리핑: 오늘 할 일 1개\n기한 지남 0개\n오늘 마감 0개\n남은 일 1개"
        ], user
        assert stored(container, user).last_result is BriefResult.SENT


@pytest.mark.parametrize(
    ("at", "result", "field"),
    [(kst(13, 8, 0, 5), BriefResult.EMPTY, "empty"), (kst(13, 11, 30), BriefResult.LATE, "late")],
    ids=["empty", "late"],
)
def test_ac25_2_two_runs_mark_a_skipped_day_once(client, container, clock, at, result, field):
    """6.1-3·6: `LATE`·`EMPTY` 잡기도 같은 조건부 갱신이라 동시 확인 둘 중 하나만 세고
    메시지는 없다."""
    clock.set(kst(13, 5))
    put_ok(client, {"enabled": True})
    if result is BriefResult.LATE:
        seed_todo(container, "보고서", None)
    clock.set(at)

    results = run_together([service(container, clock).run_due for _ in range(2)])

    assert getattr(total(results), field) == 1, results
    assert total(results).sent == 0
    assert briefs(client) == []
    row = stored(container)
    assert (row.last_date, row.last_result) == (date(2026, 12, 13), result)


# ---------------------------------------------------------------- 9.4 확인과 설정 저장


def _put(client, body: dict, user: str = "alice") -> int:
    return client.put(PATH, json=body, headers=h(user)).status_code


@pytest.mark.parametrize(
    "change",
    [{"enabled": False}, {"enabled": True, "time": "09:00"}, {"enabled": True, "time": "07:30"}],
    ids=["turn_off", "move_later", "move_earlier_passed"],
)
def test_ac25_2_settings_saved_between_read_and_claim_win(client, container, clock, change):
    """9.4 둘째 줄 "저장이 먼저면 조건(`enabled`, `minute`)이 틀려 0행, 건너뜀": 확인 ①이 후보로
    읽은 뒤 ② 전에 끄거나 시각을 바꾸면 그 확인은 보내지 않는다(메시지 0, `sent == 0`).
    끄기·늦춤은 그날을 잡지 않고, 이미 지난 07:30으로 당기면 저장이 `SET_AFTER`(W-10)."""
    clock.set(kst(13, 5))
    put_ok(client, {"enabled": True})
    seed_todo(container, "보고서", None)
    clock.set(kst(13, 8, 0, 5))
    saved: list[int] = []
    hooked = MorningBriefService(
        BeforeFirstWrite(container.uow_factory, lambda: saved.append(_put(client, change))),
        clock,
        container.briefing_service,
        container.push_notifier,
    )

    result = hooked.run_due()

    assert saved == [200]
    assert result.sent == 0, result
    assert result.failed == 0, result
    assert result.skipped + result.not_yet == 1, result
    assert briefs(client) == []
    row = stored(container)
    if change.get("time") == "07:30":
        assert (row.last_date, row.last_result) == (date(2026, 12, 13), BriefResult.SET_AFTER)
    else:
        assert (row.last_date, row.last_result) == (None, None)
    if change.get("time") == "09:00":  # 늦춘 시각에는 보낸다
        clock.set(kst(13, 9, 0, 5))
        assert container.morning_briefs.run_due() == BriefRunResult(sent=1)
        assert len(briefs(client)) == 1


def test_ac25_2_run_first_then_save_keeps_the_sent_day(client, container, clock):
    """9.4 둘째 줄 "확인이 먼저면 그날은 보냄, 저장은 `last_*`를 덮지 않음": 보낸 뒤 끄고 다시 켜고
    시각을 늦춰도 `SENT`·12-13 그대로, 그날 더 오지 않는다."""
    clock.set(kst(13, 5))
    put_ok(client, {"enabled": True})
    seed_todo(container, "보고서", None)
    clock.set(kst(13, 8, 0, 5))
    assert container.morning_briefs.run_due() == BriefRunResult(sent=1)

    put_ok(client, {"enabled": False})
    put_ok(client, {"enabled": True, "time": "10:00"})
    clock.set(kst(13, 10, 0, 5))
    assert container.morning_briefs.run_due() == BriefRunResult()

    row = stored(container)
    assert (row.last_date, row.last_result) == (date(2026, 12, 13), BriefResult.SENT)
    assert len(briefs(client)) == 1


def test_ac25_2_run_and_turn_off_together_never_disagree(client, container, clock):
    """9.4 둘째 줄을 실제 동시에(5회): 확인과 끄기가 겹치면 끝은 늘 꺼짐이고, 메시지가 있으면
    그날 `SENT`, 없으면 그날은 잡히지 않는다. 메시지는 많아야 하나."""
    seed_todo(container, "보고서", None)
    for day in range(13, 18):
        clock.set(kst(day, 5))
        put_ok(client, {"enabled": True})
        before = len(briefs(client))
        clock.set(kst(day, 8, 0, 5))

        result, status = run_together(
            [container.morning_briefs.run_due, lambda: _put(client, {"enabled": False})]
        )

        assert status == 200
        assert result.failed == 0, result
        got = len(briefs(client)) - before
        row = stored(container)
        assert row.enabled is False
        if got == 1:
            assert result.sent == 1
            assert (row.last_date, row.last_result) == (date(2026, 12, day), BriefResult.SENT)
        else:
            assert got == 0 and result.sent == 0, (day, result)
            sent_today = (row.last_date, row.last_result) == (date(2026, 12, day), BriefResult.SENT)
            assert not sent_today, (day, row)


# -------------------------------------------------- 6.1 순번 충돌 (PostgreSQL 두 세션)


def _pg_app(pg_url: str, clock: FixedClock):
    settings = Settings(_env_file=None, database_url=pg_url, llm_provider="fake")
    return create_app(settings=settings, clock=clock, push=FakePush())


@pytest.mark.pg
@pytest.mark.parametrize("other", ["commit", "rollback"])
def test_ac25_1_brief_seq_conflict_retries_once_pg(pg_admin, pg_url, other):
    """6.1 "9에서 `SeqConflictError`면 롤백(그날은 잡히지 않음)하고 한 번만 새 트랜잭션으로 다시":
    다른 세션이 그 대화의 다음 순번 notice를 넣고 커밋 전에 붙잡는다. 확인은 순번에서 기다리고,
    상대가 커밋하면 충돌 뒤 다시 해서 그다음 순번에 브리핑 하나(`sent == 1`, `SENT`), 상대가
    되돌리면 기다린 순번에 그대로 하나. 9.4 "다른 파드의 메시지와 충돌"의 두 세션 재현."""
    clock = FixedClock(DEFAULT_NOW)
    app = _pg_app(pg_url, clock)
    container = app.state.container
    try:
        with TestClient(app) as client:
            clock.set(kst(13, 5))
            put_ok(client, {"enabled": True})
            conv = create_conversation(client)
            seed_todo(container, "보고서", None)
            clock.set(kst(13, 8, 0, 5))
            box: dict[str, Any] = {}

            with hold_message_insert(container.engine, conv, "alice") as held:
                worker = threading.Thread(
                    target=lambda: box.setdefault("r", container.morning_briefs.run_due()),
                    daemon=True,
                )
                worker.start()
                wait_for_lock_wait(pg_admin, database_name(pg_url))
                if other == "commit":
                    held.commit()
                else:
                    held.rollback()
                worker.join(WAIT_S)
                assert not worker.is_alive()

            assert box["r"].sent == 1 and box["r"].failed == 0, box["r"]
            notices = [m for m in history(client, conv) if m["role"] == "notice"]
            texts = [m["content"] for m in notices]
            assert [t for t in texts if t.startswith("아침 브리핑:")] == [
                "아침 브리핑: 오늘 할 일 1개\n기한 지남 0개\n오늘 마감 0개\n남은 일 1개"
            ]
            assert len(texts) == (2 if other == "commit" else 1)
            if other == "commit":  # 붙잡은 순번 다음에 브리핑
                assert texts[-1].startswith("아침 브리핑:")
            row = stored(container)
            assert (row.last_date, row.last_result) == (date(2026, 12, 13), BriefResult.SENT)
    finally:
        container.engine.dispose()
