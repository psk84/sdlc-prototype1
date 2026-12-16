"""아침 브리핑 설정 API (KAN-54 spec 4.4·6.4·9.4, POL-67, Q-40, AC25-4·AC25-5 API, W-10·W-18)."""

from __future__ import annotations

import logging
import threading
from datetime import UTC, date, datetime

import pytest
from sqlalchemy import text

from app.config import Settings
from app.domain.models import BriefResult, MorningBrief
from tests.conftest import headers
from tests.pg import database_name, wait_for_lock_wait

URL = "/v1/morning-brief"
TODAY = date(2026, 12, 13)
AT_0500 = datetime(2026, 12, 12, 20, 0, tzinfo=UTC)  # 12-13 05:00 KST
AT_0900 = datetime(2026, 12, 13, 0, 0, tzinfo=UTC)  # 12-13 09:00 KST
TIME_MESSAGE = "time은 05:00부터 11:00까지 30분 단위로 적어 주세요."


def put(client, body, user: str = "alice"):
    return client.put(URL, json=body, headers=headers(user))


def get(client, user: str = "alice") -> dict:
    res = client.get(URL, headers=headers(user))
    assert res.status_code == 200
    return res.json()


def stored(container, user: str = "alice") -> MorningBrief | None:
    with container.uow_factory() as uow:
        return uow.morning_briefs.get(user)


def row_count(container) -> int:
    with container.uow_factory() as uow:
        return uow.session.execute(text("SELECT count(*) FROM morning_brief_settings")).scalar_one()


@pytest.fixture(autouse=True)
def _five_am(clock):
    """브리핑 전날 설정처럼 12-13 05:00 KST에서 시작한다 (spec 10장)."""
    clock.set(AT_0500)


# ---- AC25-4 (GET) ----


def test_ac25_4_get_without_row_is_default_and_writes_nothing(client, container):
    assert get(client) == {"enabled": False, "time": "08:00"}
    assert row_count(container) == 0


def test_ac25_4_put_disabled_then_get_is_off(client, container):
    res = put(client, {"enabled": False})
    assert res.status_code == 200
    assert res.json() == {"enabled": False, "time": "08:00"}
    assert get(client) == {"enabled": False, "time": "08:00"}
    assert stored(container) == MorningBrief("alice", False, 480)


# ---- AC25-5 (API) ----


def test_ac25_5_put_enabled_with_time_is_saved(client, container):
    res = put(client, {"enabled": True, "time": "07:30"})
    assert res.status_code == 200
    assert res.json() == {"enabled": True, "time": "07:30"}
    assert get(client) == {"enabled": True, "time": "07:30"}
    assert stored(container) == MorningBrief("alice", True, 450, None, None)


def test_ac25_5_users_do_not_see_or_change_each_other(client):
    assert put(client, {"enabled": True, "time": "07:30"}).status_code == 200
    assert get(client, "bob") == {"enabled": False, "time": "08:00"}
    assert put(client, {"enabled": True, "time": "10:00"}, "bob").status_code == 200
    assert get(client, "bob") == {"enabled": True, "time": "10:00"}
    assert get(client) == {"enabled": True, "time": "07:30"}


@pytest.mark.parametrize(
    "value",
    ["11:30", "08:15", "04:30", "8:00", "08:00:00", "", "０８:００", " 08:00", "24:00"],
)
def test_ac25_5_invalid_time_is_400_and_saves_nothing(client, container, value):
    assert put(client, {"enabled": True, "time": "07:30"}).status_code == 200
    res = put(client, {"enabled": False, "time": value})
    assert res.status_code == 400
    assert res.json() == {"error": {"code": "INVALID_REQUEST", "message": TIME_MESSAGE}}
    assert get(client) == {"enabled": True, "time": "07:30"}
    assert put(client, {"enabled": True, "time": value}, "bob").status_code == 400
    assert stored(container, "bob") is None


@pytest.mark.parametrize(
    "value", ["05:00", "05:30", "08:00", "10:30", "11:00"], ids=lambda v: v.replace(":", "")
)
def test_ac25_5_boundary_times_are_accepted(client, value):
    res = put(client, {"enabled": True, "time": value})
    assert res.status_code == 200
    assert res.json()["time"] == value


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"time": "07:30"},
        {"enabled": None},
        {"enabled": "true"},
        {"enabled": 1},
        {"enabled": True, "time": 730},
        {"enabled": True, "time": ["07:30"]},
    ],
    ids=[
        "empty",
        "no_enabled",
        "enabled_null",
        "enabled_text",
        "enabled_number",
        "time_number",
        "time_list",
    ],
)
def test_body_shape_errors_are_400_and_save_nothing(client, container, body):
    res = put(client, body)
    assert res.status_code == 400
    error = res.json()["error"]
    assert error["code"] == "INVALID_REQUEST"
    assert "07:30" not in error["message"]  # 값을 되풀이하지 않는다
    assert row_count(container) == 0


def test_non_object_body_is_400(client, container):
    res = client.put(
        URL, content=b"[true]", headers={**headers(), "Content-Type": "application/json"}
    )
    assert res.status_code == 400
    assert row_count(container) == 0


@pytest.mark.parametrize("body", [{"enabled": True}, {"enabled": True, "time": None}])
def test_time_omitted_or_null_keeps_current(client, body):
    """W-18: 없으면 지금 값, 줄이 없으면 08:00."""
    assert put(client, body).json() == {"enabled": True, "time": "08:00"}
    assert put(client, {"enabled": True, "time": "10:30"}).status_code == 200
    assert put(client, {**body, "enabled": False}).json() == {"enabled": False, "time": "10:30"}


def test_unknown_fields_are_ignored(client):
    res = put(client, {"enabled": True, "time": "07:30", "user_id": "bob", "last_result": "SENT"})
    assert res.status_code == 200
    assert get(client, "bob") == {"enabled": False, "time": "08:00"}


def test_user_header_is_required(client, container):
    assert client.get(URL).status_code == 401
    assert client.put(URL, json={"enabled": True}).status_code == 401
    assert row_count(container) == 0


def test_enabling_after_todays_time_starts_tomorrow(client, container, clock):
    """W-10·6.4: 09:00에 08:00으로 켜면 오늘은 `SET_AFTER`로 잡아 두고 응답은 저장한 값."""
    clock.set(AT_0900)
    assert put(client, {"enabled": True, "time": "08:00"}).json() == {
        "enabled": True,
        "time": "08:00",
    }
    assert stored(container) == MorningBrief("alice", True, 480, TODAY, BriefResult.SET_AFTER)


def test_enabling_before_todays_time_keeps_today(client, container):
    assert put(client, {"enabled": True, "time": "07:30"}).status_code == 200
    assert stored(container).last_date is None


def test_no_llm_call_and_no_message(client, container, fake_llm):
    """spec 4장: LLM을 부르지 않고 하루 메시지 한도에 세지 않는다."""
    put(client, {"enabled": True, "time": "07:30"})
    get(client)
    assert fake_llm.calls == []
    with container.uow_factory() as uow:
        assert uow.session.execute(text("SELECT count(*) FROM messages")).scalar_one() == 0


def test_request_log_has_path_only(client, caplog):
    caplog.set_level(logging.DEBUG)
    put(client, {"enabled": True, "time": "07:30"})
    assert URL in caplog.text
    assert "07:30" not in caplog.text


class TestRaces:
    """경합 (spec 9.4): 파일 SQLite와 PostgreSQL(`[pg]`, CI `pg` 잡)에서."""

    @pytest.fixture
    def settings(self, db) -> Settings:
        return Settings(_env_file=None, database_url=db, llm_provider="fake")

    def test_put_does_not_overwrite_claimed_day(self, client, container):
        """확인이 먼저 그날을 잡으면, 뒤의 저장(시각 바꿈·끄기)은 `last_*`를 덮지 않는다."""
        assert put(client, {"enabled": True, "time": "08:00"}).status_code == 200
        with container.uow_factory(write=True) as uow:
            assert uow.morning_briefs.claim("alice", TODAY, 480, BriefResult.SENT)
            uow.commit()
        assert put(client, {"enabled": True, "time": "10:00"}).status_code == 200
        assert stored(container) == MorningBrief("alice", True, 600, TODAY, BriefResult.SENT)
        assert put(client, {"enabled": False}).status_code == 200
        assert stored(container) == MorningBrief("alice", False, 600, TODAY, BriefResult.SENT)

    @pytest.mark.parametrize(
        "body", [{"enabled": False}, {"enabled": True, "time": "08:30"}], ids=["off", "moved"]
    )
    def test_saved_first_then_claim_misses(self, client, container, body):
        """저장이 먼저면 확인의 조건(`enabled`, `minute`)이 틀려 0행, 그날을 잡지 않는다."""
        assert put(client, {"enabled": True, "time": "08:00"}).status_code == 200
        assert put(client, body).status_code == 200
        with container.uow_factory(write=True) as uow:
            assert not uow.morning_briefs.claim("alice", TODAY, 480, BriefResult.SENT)
            uow.commit()
        assert stored(container).last_date is None

    def test_first_put_twice_concurrently(self, client, container):
        """줄이 없을 때 처음 저장 둘이 겹쳐도 `ON CONFLICT DO UPDATE`라 한 줄, 둘 다 200."""
        bodies = [{"enabled": True, "time": "07:00"}, {"enabled": True, "time": "09:30"}]
        barrier = threading.Barrier(len(bodies))
        results: list = [None] * len(bodies)

        def run(i: int) -> None:
            barrier.wait(5)
            results[i] = put(client, bodies[i])

        threads = [threading.Thread(target=run, args=(i,)) for i in range(len(bodies))]
        for t in threads:
            t.start()
        for t in threads:
            t.join(20)
        assert [r.status_code for r in results] == [200, 200]
        assert row_count(container) == 1
        final = get(client)
        assert final in [r.json() for r in results]
        assert stored(container).last_date is None


@pytest.mark.pg
class TestRacesTwoSessionsPg:
    """PostgreSQL 두 세션 재현: 확인이 그날을 잡고 커밋하기 전에 저장이 들어온다 (spec 9.4)."""

    @pytest.fixture
    def settings(self, pg_url) -> Settings:
        return Settings(_env_file=None, database_url=pg_url, llm_provider="fake")

    def test_put_waits_for_claim_and_keeps_it(self, client, container, pg_admin, pg_url):
        assert put(client, {"enabled": True, "time": "08:00"}).status_code == 200
        result: dict = {}
        with container.uow_factory(write=True) as uow:
            assert uow.morning_briefs.claim("alice", TODAY, 480, BriefResult.SENT)
            worker = threading.Thread(
                target=lambda: result.update(res=put(client, {"enabled": True, "time": "10:00"}))
            )
            worker.start()
            wait_for_lock_wait(pg_admin, database_name(pg_url))  # 저장이 그 줄을 기다린다
            uow.commit()
        worker.join(20)
        assert result["res"].status_code == 200
        assert result["res"].json() == {"enabled": True, "time": "10:00"}
        assert stored(container) == MorningBrief("alice", True, 600, TODAY, BriefResult.SENT)

    def test_turn_on_waits_for_an_uncommitted_turn_off_and_starts_tomorrow(
        self, client, container, clock, pg_admin, pg_url
    ):
        """8a 리뷰 R-4: 같은 사용자의 저장 둘이 겹침(탭 X가 끄는 중, 탭 Y가 같은 시각으로 켬).
        Y는 X의 커밋을 기다린 뒤 꺼진 값을 읽어 "새로 켬"으로 보고, 지난 시각이라 `SET_AFTER`."""
        assert put(client, {"enabled": True, "time": "08:00"}).status_code == 200
        clock.set(AT_0900)
        result: dict = {}
        with container.uow_factory(write=True) as uow:
            uow.morning_briefs.save_settings("alice", False, 480, AT_0900)  # 탭 X, 커밋 전
            worker = threading.Thread(
                target=lambda: result.update(res=put(client, {"enabled": True, "time": "08:00"}))
            )
            worker.start()
            wait_for_lock_wait(pg_admin, database_name(pg_url))  # Y가 X의 줄을 기다린다
            uow.commit()
        worker.join(20)
        assert result["res"].status_code == 200
        assert stored(container) == MorningBrief("alice", True, 480, TODAY, BriefResult.SET_AFTER)
