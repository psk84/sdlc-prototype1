"""KAN-54 인수 테스트 (QA): 아침 브리핑. 설정(PR 8a)과 보내기(PR 8b).

AC (docs/planning/01-requirements.md S25):
- 8a (spec 17장 표 3행): AC25-4 (GET), AC25-5 (API). "보내지 않는다"·"07:30에 보낸다"는 8a 때
  저장 결과와 spec 9.3 저장소 `candidates`(6.1 ① 후보 조건)로만 봤다.
- 8b (spec 17장 표 4행, 이 파일 뒤쪽 "PR 8b" 장): AC25-1, AC25-2, AC25-3, AC25-4, AC25-5(보냄),
  AC25-6, AC25-7. 동시 확인(9.4)은 `test_ac25_concurrency.py`.

기대값은 docs/specs/KAN-54/spec.md 3.3(`MorningBrief`, 기본 꺼짐·480), 3.4(시각 글자와 경계),
4.4(API 계약), 4.5(에러), 5.1~5.3(푸시 원칙·브리핑 푸시 글·TTL), 6.1(확인 한 번), 6.2(늦음),
6.3(브리핑 문장), 6.4(설정 저장, W-10 `SET_AFTER`), 6.5(확인 작업), 6.6(시스템 프롬프트),
10장(시각), 12장(로그), 14장, 15장 AC25 행, 18장 W-10~W-16·W-18과
docs/planning/01-policy.md POL-67·POL-66·POL-31·POL-16·POL-17·POL-1, Q-40,
KAN-47 spec 6.3(메시지를 남길 대화)·6.4(알림 문장), KAN-28 spec 3.1·4.3(오늘 브리핑)에서 가져온다.
쓰는 것: 공개 HTTP API, 하네스(FixedClock, FakeLlm, FakePush), PR 본문 "QA에 넘길 것"과
CLAUDE.md "아침 브리핑 보내기" 줄의 `container.morning_briefs.run_due()`·`BriefRunResult`·
`MorningBriefService(uow_factory, clock, briefing_service, notifier)`, 저장소
`uow.morning_briefs.get`·`claim`과 `BriefResult`, spec 9.3의 `candidates`, spec 6.5의
`ReminderJob(service, interval_s, *more)`. 생성자 꼴은 `inspect.signature`로만 확인했다.
애플리케이션 코드와 Dev의 테스트(`tests/api/test_morning_brief_*.py`,
`tests/unit/test_morning_brief_*`, `tests/unit/test_brief_notices.py`)는 읽지 않았다.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.adapters.inbound.jobs.reminder_job import ReminderJob
from app.adapters.outbound.push.fake import FakePush
from app.application.morning_brief_service import BriefRunResult, MorningBriefService
from app.application.time_utils import kst_day_bounds_utc
from app.config import Settings
from app.domain.models import BriefResult
from app.main import create_app
from tests.acceptance.helpers import create_conversation, h, history, send
from tests.push_keys import subscription_body

PATH = "/v1/morning-brief"
DEFAULT = {"enabled": False, "time": "08:00"}  # POL-67, Q-40, spec 4.4
TIME_MESSAGE = "time은 05:00부터 11:00까지 30분 단위로 적어 주세요."  # spec 3.4
VALID_TIMES = [f"{m // 60:02d}:{m % 60:02d}" for m in range(300, 661, 30)]  # 3.3: 13개 값
DEC13 = date(2026, 12, 13)
DEC14 = date(2026, 12, 14)


def kst(day: int, hour: int, minute: int = 0, second: int = 0) -> datetime:
    """2026-12-<day> <hour>:<minute>:<second> KST를 UTC로 (spec 10장)."""
    return datetime(2026, 12, day, hour, minute, second, tzinfo=UTC) - timedelta(hours=9)


def get(client: TestClient, user: str = "alice") -> dict:
    resp = client.get(PATH, headers=h(user))
    assert resp.status_code == 200, resp.text
    return resp.json()


def put(client: TestClient, body, user: str = "alice"):
    return client.put(PATH, json=body, headers=h(user))


def put_ok(client: TestClient, body, user: str = "alice") -> dict:
    resp = put(client, body, user)
    assert resp.status_code == 200, resp.text
    return resp.json()


def stored(container, user: str = "alice"):
    """PR 본문 "QA에 넘길 것": `uow.morning_briefs.get(user)` (줄 없으면 None)."""
    with container.uow_factory() as uow:
        return uow.morning_briefs.get(user)


def candidates(container, today: date, now_minute: int) -> list[str]:
    """spec 6.1 ①·9.3: 그날 그 분에 브리핑을 보낼 후보 사용자."""
    with container.uow_factory() as uow:
        return [c.user_id for c in uow.morning_briefs.candidates(today, now_minute, 100)]


def claim(container, user: str, today: date, minute: int, result: BriefResult) -> bool:
    """PR 본문 "QA에 넘길 것": 확인 작업이 그날을 잡는 것 흉내(8b 전)."""
    with container.uow_factory(write=True) as uow:
        ok = uow.morning_briefs.claim(user, today, minute, result)
        uow.commit()
    return ok


def assert_error(resp, status: int, code: str) -> dict:
    assert resp.status_code == status, resp.text
    body = resp.json()
    assert set(body) == {"error"}, body
    assert body["error"]["code"] == code, body
    assert isinstance(body["error"]["message"], str) and body["error"]["message"], body
    return body["error"]


def assert_not_marked(container, user: str = "alice") -> None:
    row = stored(container, user)
    assert row is not None
    assert row.last_date is None, row
    assert row.last_result is None, row


def assert_marked(container, day: date, result: BriefResult, user: str = "alice") -> None:
    row = stored(container, user)
    assert row is not None
    assert row.last_date == day, row
    assert row.last_result == result, row


# ---------------------------------------------------------------- AC25-4 (GET)


def test_ac25_4_user_without_settings_sees_default_and_nothing_is_written(client, container):
    """Given 브리핑을 켜지 않은 사용자(기본). GET은 꺼짐·08:00이고(POL-67, Q-40) 줄을 쓰지 않는다
    (4.4 "줄이 없으면 GET은 기본값을 주고 아무것도 쓰지 않는다")."""
    assert get(client) == DEFAULT
    assert get(client) == DEFAULT
    assert stored(container) is None


def test_ac25_4_put_disabled_reads_back_as_off(client, container, clock):
    """`PUT {"enabled": false}`인 사용자: 응답·GET 모두 꺼짐·08:00. 저장은 enabled 거짓, 480,
    `last_*` 없음(3.3 기본)."""
    clock.set(kst(13, 6))
    assert put_ok(client, {"enabled": False}) == DEFAULT
    assert get(client) == DEFAULT
    row = stored(container)
    assert row.enabled is False
    assert row.minute == 480
    assert row.last_date is None and row.last_result is None


def test_ac25_4_users_who_did_not_turn_it_on_are_never_brief_candidates(client, container, clock):
    """AC25-4 "보내지 않는다"의 8a 몫: 줄 없는 사용자와 끈 사용자는 6.1 ① 후보가 아니다.
    켠 사용자만 정한 시각부터 후보다(시각 전엔 아니다)."""
    clock.set(kst(13, 5))
    put_ok(client, {"enabled": False}, "dave")
    put_ok(client, {"enabled": False, "time": "05:00"}, "erin")
    put_ok(client, {"enabled": True}, "alice")
    get(client, "carol")  # 읽기만 한 사용자
    assert candidates(container, DEC13, 479) == []
    assert candidates(container, DEC13, 480) == ["alice"]
    assert candidates(container, DEC13, 660) == ["alice"]


# ---------------------------------------------------------------- AC25-5 (API)


def test_ac25_5_time_changed_to_0730_is_saved_and_read_back(client, container, clock):
    """spec 15장 AC25-5 준비: 12-13 06:00에 `PUT {"enabled": true, "time": "07:30"}` → 200 같은 값,
    GET 같은 값, 분 450. 07:30 전엔 후보가 아니고 07:30부터 후보(6.1 ①)."""
    clock.set(kst(13, 6))
    assert put_ok(client, {"enabled": True, "time": "07:30"}) == {
        "enabled": True,
        "time": "07:30",
    }
    assert get(client) == {"enabled": True, "time": "07:30"}
    row = stored(container)
    assert (row.enabled, row.minute) == (True, 450)
    assert_not_marked(container)  # 07:30 전에 켰으니 오늘을 건너뛰지 않는다(W-10 아님)
    assert candidates(container, DEC13, 449) == []
    assert candidates(container, DEC13, 450) == ["alice"]


def test_ac25_5_other_user_cannot_see_or_change_settings(client, container, clock):
    """다른 사용자의 설정은 보거나 바꿀 수 없다(4.4: 경로에 사용자가 없고 헤더의 사용자만)."""
    clock.set(kst(13, 6))
    put_ok(client, {"enabled": True, "time": "07:30"}, "alice")

    assert get(client, "bob") == DEFAULT  # alice 값이 보이지 않는다
    assert stored(container, "bob") is None
    assert put_ok(client, {"enabled": True, "time": "10:00"}, "bob") == {
        "enabled": True,
        "time": "10:00",
    }
    assert get(client, "alice") == {"enabled": True, "time": "07:30"}
    put_ok(client, {"enabled": False}, "bob")
    assert get(client, "alice") == {"enabled": True, "time": "07:30"}
    assert get(client, "bob") == {"enabled": False, "time": "10:00"}

    # 몸통·질의·경로로 다른 사용자를 가리켜도 헤더 사용자만 쓴다
    resp = put(client, {"enabled": False, "time": "11:00", "user_id": "alice"}, "bob")
    assert resp.status_code == 200, resp.text
    resp = client.get(PATH, params={"user_id": "alice"}, headers=h("bob"))
    assert resp.json() == {"enabled": False, "time": "11:00"}
    assert client.get(f"{PATH}/alice", headers=h("bob")).status_code in (404, 405)
    assert client.put(f"{PATH}/alice", json={"enabled": False}, headers=h("bob")).status_code in (
        404,
        405,
    )
    assert get(client, "alice") == {"enabled": True, "time": "07:30"}
    row = stored(container, "alice")
    assert (row.enabled, row.minute) == (True, 450)


@pytest.mark.parametrize("value", VALID_TIMES)
def test_ac25_5_every_half_hour_from_0500_to_1100_is_accepted(client, container, clock, value):
    """3.3·3.4: 05:00부터 11:00까지 30분 단위 13개 값은 200, 분 = HH*60 + MM."""
    clock.set(kst(13, 4))  # 모든 값보다 이른 시각
    assert put_ok(client, {"enabled": True, "time": value}) == {"enabled": True, "time": value}
    assert get(client) == {"enabled": True, "time": value}
    hh, mm = value.split(":")
    assert stored(container).minute == int(hh) * 60 + int(mm)


BAD_TIMES = {
    # spec 3.4 경계 예
    "after_1100": "11:30",
    "quarter": "08:15",
    "before_0500": "04:30",
    "one_digit_hour": "8:00",
    "with_seconds": "08:00:00",
    "empty": "",
    # 같은 규칙의 다른 꼴
    "one_minute_after": "11:01",
    "one_minute_before": "04:59",
    "minute_31": "07:31",
    "noon": "12:00",
    "midnight": "00:00",
    "hour_24": "24:00",
    "minute_60": "05:60",  # 분은 00이나 30만 (분 60을 다음 시로 넘기지 않음)
    "minute_90": "07:90",
    "minute_60_to_0500": "04:60",
    "minute_60_to_1100": "10:60",
    "no_colon": "0730",
    "dash": "07-30",
    "dot": "07.30",
    "leading_space": " 07:30",
    "trailing_space": "07:30 ",
    "letters": "ab:cd",
    "negative": "-1:30",
    "pm_suffix": "07:30PM",
    "three_digit_minute": "07:030",
}


@pytest.mark.parametrize("value", list(BAD_TIMES.values()), ids=list(BAD_TIMES))
def test_ac25_5_invalid_time_is_400_and_nothing_changes(client, container, clock, value):
    """3.4: 어기면 400 `INVALID_REQUEST`, 정한 문구. 부정 케이스는 "저장되지 않았다"까지:
    이미 있던 설정(07:30)이 그대로다."""
    clock.set(kst(13, 6))
    put_ok(client, {"enabled": True, "time": "07:30"})
    before = stored(container)

    err = assert_error(put(client, {"enabled": False, "time": value}), 400, "INVALID_REQUEST")
    assert err["message"] == TIME_MESSAGE

    assert get(client) == {"enabled": True, "time": "07:30"}
    after = stored(container)
    assert (after.enabled, after.minute, after.last_date, after.last_result) == (
        before.enabled,
        before.minute,
        before.last_date,
        before.last_result,
    )


@pytest.mark.parametrize("value", ["11:30", "08:15", ""])
def test_ac25_5_invalid_time_for_new_user_creates_no_row(client, container, value):
    """줄 없는 사용자의 잘못된 PUT은 줄을 만들지 않는다."""
    assert_error(put(client, {"enabled": True, "time": value}), 400, "INVALID_REQUEST")
    assert stored(container) is None
    assert get(client) == DEFAULT


BAD_BODIES = {
    "empty_object": {},
    "time_only": {"time": "07:30"},
    "enabled_null": {"enabled": None, "time": "07:30"},
    "enabled_string_true": {"enabled": "true", "time": "07:30"},
    "enabled_string_false": {"enabled": "false"},
    "enabled_one": {"enabled": 1},
    "enabled_zero": {"enabled": 0},
    "enabled_list": {"enabled": [True]},
    "time_number": {"enabled": True, "time": 730},
    "time_list": {"enabled": True, "time": ["07:30"]},
    "time_bool": {"enabled": True, "time": True},
    "time_object": {"enabled": True, "time": {"h": 7, "m": 30}},
    "array_body": [{"enabled": True}],
    "string_body": "enabled",
    "null_body": None,
}


@pytest.mark.parametrize("body", list(BAD_BODIES.values()), ids=list(BAD_BODIES))
def test_ac25_5_malformed_body_is_400_and_nothing_stored(client, container, body):
    """4.4: `enabled`는 필수 참·거짓(`"true"` 같은 글자는 400), 형식이 틀리면 400
    `INVALID_REQUEST`(4.5 몸통 형식). 아무것도 저장하지 않는다."""
    assert_error(put(client, body), 400, "INVALID_REQUEST")
    assert stored(container) is None
    assert get(client) == DEFAULT


def test_ac25_5_non_json_body_is_400(client, container):
    resp = client.put(
        PATH, content=b"enabled=true", headers={**h(), "Content-Type": "application/json"}
    )
    assert_error(resp, 400, "INVALID_REQUEST")
    assert stored(container) is None


def test_ac25_5_omitted_or_null_time_keeps_current_value(client, container, clock):
    """W-18: `time`을 생략하거나 null이면 지금 값(없으면 08:00) 그대로."""
    clock.set(kst(13, 5))
    assert put_ok(client, {"enabled": True}) == {"enabled": True, "time": "08:00"}
    assert put_ok(client, {"enabled": True, "time": "07:30"}) == {"enabled": True, "time": "07:30"}
    assert put_ok(client, {"enabled": False}) == {"enabled": False, "time": "07:30"}
    assert put_ok(client, {"enabled": True, "time": None}) == {"enabled": True, "time": "07:30"}
    assert get(client) == {"enabled": True, "time": "07:30"}
    assert stored(container).minute == 450
    # 줄 없는 사용자의 null은 08:00
    assert put_ok(client, {"enabled": False, "time": None}, "bob") == DEFAULT


def test_ac25_5_unknown_fields_are_ignored(client, container, clock):
    """4장: 요청의 모르는 칸은 무시한다. 저장 칸 이름(`minute`, `last_*`)을 넣어도 바뀌지 않는다."""
    clock.set(kst(13, 6))
    body = {
        "enabled": True,
        "time": "07:30",
        "minute": 300,
        "last_date": "2026-12-13",
        "last_result": "SENT",
        "user_id": "bob",
        "extra": {"x": 1},
    }
    assert put_ok(client, body) == {"enabled": True, "time": "07:30"}
    row = stored(container)
    assert row.minute == 450
    assert_not_marked(container)
    assert stored(container, "bob") is None


def test_ac25_5_both_paths_need_user_header(client, container):
    """POL-1: `X-User-Id`가 없으면 401 `UNAUTHORIZED`, 저장 없음."""
    assert_error(client.get(PATH), 401, "UNAUTHORIZED")
    assert_error(client.put(PATH, json={"enabled": True, "time": "07:30"}), 401, "UNAUTHORIZED")
    with container.uow_factory() as uow:
        assert uow.morning_briefs.candidates(DEC13, 660, 100) == []


def test_ac25_5_settings_paths_do_not_call_llm_or_count_toward_daily_limit(client, fake_llm, clock):
    """4장: 하루 메시지 한도(POL-16)에 세지 않고 LLM을 부르지 않는다. 99개를 보낸 뒤 GET·PUT을
    여러 번 해도 100번째 메시지는 되고 101번째가 429다."""
    clock.set(kst(13, 6))
    conv = create_conversation(client)
    for i in range(99):
        assert send(client, conv, f"m{i}").status_code == 201
    calls = len(fake_llm.calls)
    for value in ("07:30", "08:00", "10:30"):
        get(client)
        put_ok(client, {"enabled": True, "time": value})
        put_ok(client, {"enabled": False})
    assert len(fake_llm.calls) == calls
    assert send(client, conv, "100번째").status_code == 201
    assert_error(send(client, conv, "101번째"), 429, "DAILY_LIMIT_EXCEEDED")


# ---------------------------------------------------------------- 6.4 저장 규칙 (W-10)


def test_ac25_5_turning_on_after_todays_time_starts_tomorrow(client, container, clock):
    """W-10, 6.4-3: 12-13 09:00에 켬(08:00) → 오늘은 `SET_AFTER`로 잡혀 후보가 아니고,
    다음 날 08:00부터 후보."""
    clock.set(kst(13, 9))
    assert put_ok(client, {"enabled": True}) == {"enabled": True, "time": "08:00"}
    assert_marked(container, DEC13, BriefResult.SET_AFTER)
    assert candidates(container, DEC13, 540) == []
    assert candidates(container, DEC14, 479) == []
    assert candidates(container, DEC14, 480) == ["alice"]


def test_ac25_5_turning_on_at_noon_skips_today_for_every_time(client, container):
    """FixedClock 기본(12-12 12:00 KST)은 11:00보다 늦어 어떤 시각으로 켜도 오늘은 `SET_AFTER`."""
    put_ok(client, {"enabled": True, "time": "11:00"})
    assert_marked(container, date(2026, 12, 12), BriefResult.SET_AFTER)
    assert candidates(container, date(2026, 12, 12), 720) == []
    assert candidates(container, DEC13, 660) == ["alice"]


@pytest.mark.parametrize(
    ("at", "marked"),
    [
        (kst(13, 7, 59, 59), False),  # 08:00 전
        (kst(13, 8, 0, 0), True),  # "지금 KST 시각 ≥ 오늘의 minute"
        (kst(13, 8, 0, 30), True),
    ],
    ids=["0759_59", "0800_00", "0800_30"],
)
def test_ac25_5_turning_on_boundary_at_the_set_minute(client, container, clock, at, marked):
    """6.4-3 경계: 정한 시각과 같으면 이미 지난 것으로 본다(≥)."""
    clock.set(at)
    put_ok(client, {"enabled": True, "time": "08:00"})
    if marked:
        assert_marked(container, DEC13, BriefResult.SET_AFTER)
    else:
        assert_not_marked(container)
        assert candidates(container, DEC13, 480) == ["alice"]


def test_ac25_5_changing_time_to_one_already_passed_starts_tomorrow(client, container, clock):
    """6.4-3: 켠 채 시각을 바꿨고 바꾼 시각이 이미 지났으면 `SET_AFTER`. 아직 안 지난 시각으로
    바꾸면 표시하지 않는다."""
    clock.set(kst(13, 6))
    put_ok(client, {"enabled": True, "time": "08:00"})
    assert_not_marked(container)

    clock.set(kst(13, 7, 45))
    put_ok(client, {"enabled": True, "time": "09:00"})  # 아직 안 지남
    assert_not_marked(container)
    put_ok(client, {"enabled": True, "time": "07:30"})  # 이미 지남
    assert_marked(container, DEC13, BriefResult.SET_AFTER)
    assert get(client) == {"enabled": True, "time": "07:30"}
    assert candidates(container, DEC13, 465) == []
    assert candidates(container, DEC14, 450) == ["alice"]


def test_ac25_5_saving_the_same_settings_again_does_not_block_today(client, container, clock):
    """6.4 끝: 설정을 그대로 다시 저장하면 표시하지 않아 그날의 브리핑을 막지 않는다
    (`time` 생략도 그대로 다시 저장이다)."""
    clock.set(kst(13, 6))
    put_ok(client, {"enabled": True, "time": "08:00"})
    clock.set(kst(13, 9))
    put_ok(client, {"enabled": True, "time": "08:00"})
    put_ok(client, {"enabled": True})
    put_ok(client, {"enabled": True, "time": None})
    assert_not_marked(container)
    assert candidates(container, DEC13, 540) == ["alice"]  # 늦게 보내기(6.2)는 8b가 판단


def test_ac25_5_turning_off_never_marks_and_turning_on_again_later_does(client, container, clock):
    """6.4-3은 `enabled`가 참일 때만. 지난 시각에 끄기·꺼진 채 시각 바꾸기는 표시하지 않고,
    다시 켠 때(거짓 → 참) 이미 지났으면 `SET_AFTER`."""
    clock.set(kst(13, 6))
    put_ok(client, {"enabled": True, "time": "08:00"})
    clock.set(kst(13, 9))
    put_ok(client, {"enabled": False})
    put_ok(client, {"enabled": False, "time": "07:30"})
    assert_not_marked(container)
    put_ok(client, {"enabled": True})
    assert_marked(container, DEC13, BriefResult.SET_AFTER)
    assert get(client) == {"enabled": True, "time": "07:30"}


def test_ac25_5_saving_does_not_overwrite_a_day_already_sent(client, container, clock):
    """6.4-2·3, 9.4: 확인 작업이 오늘을 잡은 뒤(`SENT`) 시각을 늦추거나 끄거나 다시 켜도
    `last_date`·`last_result`는 그대로(하루 한 번). 다음 날 지난 시각으로 바꾸면
    그날만 `SET_AFTER`."""
    clock.set(kst(13, 6))
    put_ok(client, {"enabled": True, "time": "08:00"})
    clock.set(kst(13, 8, 0, 5))
    assert claim(container, "alice", DEC13, 480, BriefResult.SENT) is True

    clock.set(kst(13, 8, 10))
    put_ok(client, {"enabled": True, "time": "10:00"})  # 늦춤
    assert_marked(container, DEC13, BriefResult.SENT)
    assert candidates(container, DEC13, 600) == []  # 그날 다시 보내지 않는다
    put_ok(client, {"enabled": True, "time": "07:30"})  # 지난 시각으로
    put_ok(client, {"enabled": False})
    put_ok(client, {"enabled": True})
    assert_marked(container, DEC13, BriefResult.SENT)

    clock.set(kst(14, 9))
    put_ok(client, {"enabled": True, "time": "08:30"})
    assert_marked(container, DEC14, BriefResult.SET_AFTER)
    assert get(client) == {"enabled": True, "time": "08:30"}


def test_ac25_5_claim_after_settings_changed_misses(client, container, clock):
    """9.4 둘째 줄 "저장이 먼저면 조건(`enabled`, `minute`)이 틀려 0행": 끈 뒤나 시각을 바꾼 뒤
    예전 시각으로 잡기는 실패하고 아무것도 쓰지 않는다."""
    clock.set(kst(13, 6))
    put_ok(client, {"enabled": True, "time": "08:00"})
    put_ok(client, {"enabled": True, "time": "07:30"})
    assert claim(container, "alice", DEC13, 480, BriefResult.SENT) is False
    assert_not_marked(container)
    put_ok(client, {"enabled": False})
    assert claim(container, "alice", DEC13, 450, BriefResult.SENT) is False
    assert_not_marked(container)
    assert claim(container, "bob", DEC13, 480, BriefResult.SENT) is False  # 줄 없음
    assert stored(container, "bob") is None


def test_ac25_5_settings_paths_log_one_request_line_each(client, clock, caplog):
    """12장: 새 HTTP 경로는 기존 요청 로그 한 줄 그대로(path는 라우트 경로). DEBUG로 올려도
    요청 몸통(시각 글자)은 남지 않는다."""
    clock.set(kst(13, 6))
    with caplog.at_level(logging.DEBUG):
        get(client)
        put_ok(client, {"enabled": True, "time": "07:30"})
        put(client, {"enabled": True, "time": "08:15"})
    lines = [r.getMessage() for r in caplog.records if r.name == "app.request"]
    assert len(lines) == 3, lines
    assert all(f"path={PATH} " in line for line in lines), lines
    assert [line.split("status=")[1].split()[0] for line in lines] == ["200", "200", "400"]
    every = " ".join(r.getMessage() + " " + repr(r.__dict__) for r in caplog.records)
    assert "07:30" not in every and "08:15" not in every


# ================================================================ PR 8b: 아침 브리핑 보내기
#
# 준비 꼴은 spec 15장 AC25 행과 CLAUDE.md "아침 브리핑 보내기" 줄: 그날 시각 **전에**
# `PUT /v1/morning-brief {"enabled": true}` → 할 일 넣기 → `clock.set(...)` →
# `container.morning_briefs.run_due()`. 문장 기대값은 spec 6.3을 QA가 따로 옮긴 `expected_text`
# (같은 시각 `GET /v1/todos/briefing`에서 만든다)와 6.3의 예 문장 그대로다.

FCM = "https://fcm.googleapis.com/fcm/send/"
AC25_1_TEXT = (  # spec 6.3 예 (`AC25-1` 데이터)
    "아침 브리핑: 오늘 할 일 5개\n기한 지남 1개: 세금 신고\n"
    "오늘 마감 2개: 보고서, 회의 준비\n남은 일 2개"
)
AC25_7_BODY = "오늘 할 일 5개: 기한 지남 1, 오늘 마감 2, 남은 일 2"  # spec 15장 AC25-7
AC25_1_TITLES = ("세금 신고", "보고서", "회의 준비", "장보기", "책 읽기", "운동")
PUSH_FIELDS = {"v", "kind", "title", "body", "conversation_id", "tag"}  # spec 5.2
SYSTEM_LINE = (  # spec 6.6 (W-16)
    '- 아침 브리핑과 앱 밖 알림은 화면의 "알림과 기록"에서 켜고 끌 수 있어. '
    "대화로는 켜거나 바꿀 수 없다고 알려."
)
OLD_SYSTEM_LINE = "- 브리핑은 사용자가 물을 때만 해. 묻지 않았는데 먼저 브리핑하지 마."


def run(container) -> BriefRunResult:
    return container.morning_briefs.run_due()


def turn_on(client, clock, user: str = "alice", time_: str | None = None, day: int = 13) -> None:
    """그날 05:00 KST(모든 시각보다 이름)에 켠다(CLAUDE.md: 시각 **전에**, W-10)."""
    clock.set(kst(day, 5))
    body: dict[str, Any] = {"enabled": True}
    if time_ is not None:
        body["time"] = time_
    put_ok(client, body, user)


def seed_todo(container, title: str, due: str | None, *, user: str = "alice", done=False) -> str:
    """CLAUDE.md "할 일 직접 넣기": `container.todo_service.add`(완료는 `complete`)."""
    with container.uow_factory() as uow:
        todo = container.todo_service.add(uow, user, title, due)
        if done:
            container.todo_service.complete(uow, user, todo.id)
        uow.commit()
    return todo.id


def seed_ac25_1(container, user: str = "alice") -> None:
    """spec 15장 AC25-1 할 일: 기한 12-12 "세금 신고", 12-13 "보고서"·"회의 준비", 없음 2개,
    `DONE` 1개. 같은 기한은 만든 순서라(KAN-28 3.1) 사이마다 시계를 1초 옮긴다(QA HR-5)."""
    rows = [
        ("세금 신고", "2026-12-12", False),
        ("보고서", "2026-12-13", False),
        ("회의 준비", "2026-12-13", False),
        ("장보기", None, False),
        ("책 읽기", None, False),
        ("운동", None, True),
    ]
    for title, due, done in rows:
        seed_todo(container, title, due, user=user, done=done)
        container.clock.advance(seconds=1)


def two_conversations(client, clock, user: str = "alice") -> tuple[str, str]:
    """대화 둘: A(오래됨), B(최근). 목록 정렬은 `last_message_at` 내림차순(KAN-4 POL-6)."""
    a = create_conversation(client, user, "A")
    clock.advance(seconds=60)
    b = create_conversation(client, user, "B")
    clock.advance(seconds=60)
    return a, b


def conversations(client, user: str = "alice") -> list[dict]:
    resp = client.get("/v1/conversations", headers=h(user))
    assert resp.status_code == 200, resp.text
    return resp.json()["items"]


def notices_in(client, conv_id: str, user: str = "alice") -> list[dict]:
    return [m for m in history(client, conv_id, user) if m["role"] == "notice"]


def all_notices(client, user: str = "alice") -> list[str]:
    """그 사용자의 모든 대화의 notice 내용(대화 목록 순서, 대화 안은 순번 순)."""
    out: list[str] = []
    for conv in conversations(client, user):
        out += [m["content"] for m in notices_in(client, conv["id"], user)]
    return out


def briefs(client, user: str = "alice") -> list[str]:
    return [c for c in all_notices(client, user) if c.startswith("아침 브리핑:")]


def briefing(client, user: str = "alice") -> dict:
    resp = client.get("/v1/todos/briefing", headers=h(user))
    assert resp.status_code == 200, resp.text
    return resp.json()


def total_of(b: dict) -> int:
    return b["overdue"]["count"] + b["due_today"]["count"] + b["rest"]["count"]


def expected_text(b: dict) -> str:
    """spec 6.3을 그대로 옮긴 기대 문장. `b`는 같은 시각 `GET /v1/todos/briefing`(KAN-28 4.3)."""

    def group(name: str, g: dict) -> str:
        if g["count"] == 0:
            return f"{name} 0개"
        titles = ", ".join(t["title"] for t in g["items"])
        more = f" 외 {g['more']}개" if g["more"] > 0 else ""
        return f"{name} {g['count']}개: {titles}{more}"

    return "\n".join(
        [
            f"아침 브리핑: 오늘 할 일 {total_of(b)}개",
            group("기한 지남", b["overdue"]),
            group("오늘 마감", b["due_today"]),
            f"남은 일 {b['rest']['count']}개",
        ]
    )


def expected_push_body(b: dict) -> str:
    """spec 5.3 아침 브리핑 `body`."""
    return (
        f"오늘 할 일 {total_of(b)}개: 기한 지남 {b['overdue']['count']}, "
        f"오늘 마감 {b['due_today']['count']}, 남은 일 {b['rest']['count']}"
    )


def register(client, endpoint: str, user: str = "alice") -> str:
    resp = client.post("/v1/push/subscriptions", json=subscription_body(endpoint), headers=h(user))
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def push_ids(client, user: str = "alice") -> list[str]:
    resp = client.get("/v1/push", headers=h(user))
    assert resp.status_code == 200, resp.text
    return [s["id"] for s in resp.json()["subscriptions"]]


def user_messages_today(container, clock, user: str = "alice") -> int:
    """CLAUDE.md "오늘 사용자 메시지 넣기": `count_user_messages`(POL-16 한도가 세는 수)."""
    with container.uow_factory() as uow:
        return uow.messages.count_user_messages(user, *kst_day_bounds_utc(clock.now()))


def hold_lease(container, clock, user: str = "alice") -> None:
    """CLAUDE.md "알림 보내기"의 미룸: 전송 표시(90초)를 잡아 둔다(W-12)."""
    now = clock.now()
    with container.uow_factory(write=True) as uow:
        uow.send_leases.acquire(user, f"qa-{user}", now, now + timedelta(seconds=90))
        uow.commit()


# ---------------------------------------------------------------- AC25-1


def test_ac25_1_brief_is_left_in_latest_conversation_with_todays_briefing(
    client, container, clock, fake_llm
):
    """Given 켠 사용자(기본 08:00)와 `OPEN` 할 일, When 12-13 08:00:05 KST에 확인이 돌면, Then
    가장 최근 대화(B)에 notice 하나, 내용은 6.3 예 문장이고 같은 시각 `GET /v1/todos/briefing`과
    개수·제목이 같다. 모델은 불리지 않고 오늘 `role=user` 수는 그대로, `last_result == SENT`."""
    turn_on(client, clock)
    conv_a, conv_b = two_conversations(client, clock)
    seed_ac25_1(container)
    clock.set(kst(13, 8, 0, 5))
    calls = len(fake_llm.calls)
    users = user_messages_today(container, clock)

    result = run(container)

    assert result == BriefRunResult(sent=1)
    assert notices_in(client, conv_a) == []
    (msg,) = notices_in(client, conv_b)
    assert msg["content"] == AC25_1_TEXT
    assert msg["content"] == expected_text(briefing(client))
    assert msg["ai_generated"] is False
    assert len(fake_llm.calls) == calls
    assert user_messages_today(container, clock) == users
    assert_marked(container, DEC13, BriefResult.SENT)


def test_ac25_1_latest_means_last_message_not_last_created(client, container, clock):
    """KAN-47 6.3-2: 가장 최근 대화는 `last_message_at` 내림차순. 나중에 만든 B보다 A에 메시지가
    더 최근이면 A에 남는다. 보낸 뒤 그 대화의 `last_message_at`은 보낸 시각(6.1-10 touch)."""
    turn_on(client, clock)
    conv_a, conv_b = two_conversations(client, clock)
    clock.set(kst(13, 7))
    assert send(client, conv_a, "안녕").status_code == 201
    seed_ac25_1(container)
    at = kst(13, 8, 0, 5)
    clock.set(at)

    assert run(container) == BriefRunResult(sent=1)

    assert [m["content"] for m in notices_in(client, conv_a)] == [AC25_1_TEXT]
    assert notices_in(client, conv_b) == []
    first = conversations(client)[0]
    assert first["id"] == conv_a
    assert first["last_message_at"] == at.strftime("%Y-%m-%dT%H:%M:%SZ")


def test_ac25_1_user_without_conversation_gets_a_new_conversation(client, container, clock):
    """AC25-1 "대화가 없으면 새 대화": 제목 "새 대화"(POL-3), 그 안에 브리핑 하나."""
    turn_on(client, clock)
    seed_ac25_1(container)
    assert conversations(client) == []
    clock.set(kst(13, 8, 0, 5))

    assert run(container) == BriefRunResult(sent=1)

    (conv,) = conversations(client)
    assert conv["title"] == "새 대화"
    assert [m["content"] for m in history(client, conv["id"])] == [AC25_1_TEXT]
    assert notices_in(client, conv["id"])[0]["ai_generated"] is False


def test_ac25_1_daily_limit_is_untouched(client, container, clock):
    """AC25-1 "하루 한도는 그대로"(POL-16, POL-67): 오늘 99개를 보낸 뒤 브리핑이 와도
    100번째 메시지는 되고 101번째가 429."""
    turn_on(client, clock)
    conv = create_conversation(client)
    for i in range(99):
        assert send(client, conv, f"m{i}").status_code == 201
    seed_ac25_1(container)
    clock.set(kst(13, 8, 0, 5))

    assert run(container) == BriefRunResult(sent=1)

    assert briefs(client) == [AC25_1_TEXT]
    assert send(client, conv, "100번째").status_code == 201
    assert_error(send(client, conv, "101번째"), 429, "DAILY_LIMIT_EXCEEDED")


def test_ac25_1_brief_is_not_in_llm_context_and_leaves_no_activity(
    client, container, clock, fake_llm
):
    """W-15: 브리핑은 notice라 다음 턴의 LLM 맥락에 들어가지 않는다. 6.1: 활동 기록을 남기지
    않는다(LLM·도구를 지나지 않음)."""
    turn_on(client, clock)
    conv = create_conversation(client)
    seed_ac25_1(container)
    clock.set(kst(13, 8, 0, 5))
    assert run(container) == BriefRunResult(sent=1)
    resp = client.get("/v1/activities", headers=h())
    assert resp.status_code == 200 and resp.json()["items"] == []

    assert send(client, conv, "오늘 뭐 해?").status_code == 201

    contents = " ".join(str(m.content) for m in fake_llm.calls[-1].messages)
    assert "아침 브리핑" not in contents
    assert "세금 신고" not in contents


def test_ac25_1_other_users_todos_are_not_in_the_brief(client, container, clock):
    """POL-2: 브리핑은 그 사용자의 할 일만. bob의 할 일은 alice 브리핑에 없고, 켜지 않은 bob에게는
    아무것도 가지 않는다."""
    turn_on(client, clock)
    seed_ac25_1(container)
    seed_todo(container, "bob 비밀 일", "2026-12-12", user="bob")
    seed_todo(container, "bob 오늘 일", "2026-12-13", user="bob")
    create_conversation(client, "bob")
    clock.set(kst(13, 8, 0, 5))

    assert run(container) == BriefRunResult(sent=1)

    assert briefs(client) == [AC25_1_TEXT]
    assert all_notices(client, "bob") == []


SCENARIOS: dict[str, tuple[list[tuple[str, str | None]], str]] = {
    # spec 6.3: 개수가 0이면 쌍점과 제목 없음, 묶음 셋의 개수는 늘 보임
    "rest_only": (
        [("장보기", None), ("다음 주 일", "2026-12-20")],
        "아침 브리핑: 오늘 할 일 2개\n기한 지남 0개\n오늘 마감 0개\n남은 일 2개",
    ),
    # 제목은 기한 이른 순, 최대 10개, 넘으면 " 외 {more}개"
    "overdue_more_than_ten": (
        [(f"지난 일 {i:02d}", f"2026-11-{i:02d}") for i in range(12, 0, -1)],
        "아침 브리핑: 오늘 할 일 12개\n기한 지남 12개: "
        + ", ".join(f"지난 일 {i:02d}" for i in range(1, 11))
        + " 외 2개\n오늘 마감 0개\n남은 일 0개",
    ),
    "due_today_only": (
        [("오늘 일 하나", "2026-12-13")],
        "아침 브리핑: 오늘 할 일 1개\n기한 지남 0개\n오늘 마감 1개: 오늘 일 하나\n남은 일 0개",
    ),
    "due_today_eleven": (
        [(f"오늘 {i:02d}", "2026-12-13") for i in range(1, 12)],
        "아침 브리핑: 오늘 할 일 11개\n기한 지남 0개\n오늘 마감 11개: "
        + ", ".join(f"오늘 {i:02d}" for i in range(1, 11))
        + " 외 1개\n남은 일 0개",
    ),
}


@pytest.mark.parametrize("name", list(SCENARIOS))
def test_ac25_1_brief_text_follows_spec_6_3(client, container, clock, name):
    """6.3 형식(W-14): 0개 묶음, 10개 넘는 제목, 기한 있는 앞날 할 일은 남은 일. 문장은 같은
    시각 `GET /v1/todos/briefing`에서 6.3대로 만든 문장과도 같다."""
    todo_rows, text = SCENARIOS[name]
    turn_on(client, clock)
    for title, due in todo_rows:
        seed_todo(container, title, due)
        clock.advance(seconds=1)  # 같은 기한은 만든 순서(KAN-28 3.1)
    clock.set(kst(13, 8, 0, 5))

    assert run(container) == BriefRunResult(sent=1)

    assert briefs(client) == [text]
    assert text == expected_text(briefing(client))


# ---------------------------------------------------------------- AC25-2


def test_ac25_2_second_run_the_same_day_sends_nothing(client, container, clock, fake_push):
    """AC25-2 "확인 작업이 다시 돌면 그날 브리핑은 하나뿐": 08:00:05에 두 번, 09:00, 10:59,
    14:00에 다시 돌아도 메시지·푸시 하나. 두 번째부터 결과는 모두 0."""
    turn_on(client, clock)
    register(client, FCM + "a-1")
    seed_ac25_1(container)
    clock.set(kst(13, 8, 0, 5))
    assert run(container) == BriefRunResult(sent=1)

    assert run(container) == BriefRunResult()
    for hour, minute in ((9, 0), (10, 59), (14, 0)):
        clock.set(kst(13, hour, minute))
        assert run(container) == BriefRunResult()

    assert briefs(client) == [AC25_1_TEXT]
    assert len(fake_push.sent) == 1
    assert_marked(container, DEC13, BriefResult.SENT)


def test_ac25_2_next_day_at_0800_sends_again(client, container, clock, fake_push):
    """AC25-2 "다음 날 08:00에는 다시 보낸다": 12-14 08:00:05에 두 번째 브리핑. 내용은 그날의
    브리핑(어제 오늘 마감이던 두 개가 기한 지남으로), 마지막 날짜 12-14. 12-14 07:59:59에는 아직."""
    turn_on(client, clock)
    register(client, FCM + "a-1")
    seed_ac25_1(container)
    clock.set(kst(13, 8, 0, 5))
    assert run(container) == BriefRunResult(sent=1)

    clock.set(kst(14, 7, 59, 59))
    assert run(container) == BriefRunResult()
    clock.set(kst(14, 8, 0, 5))
    assert run(container) == BriefRunResult(sent=1)

    second = (
        "아침 브리핑: 오늘 할 일 5개\n기한 지남 3개: 세금 신고, 보고서, 회의 준비\n"
        "오늘 마감 0개\n남은 일 2개"
    )
    assert second == expected_text(briefing(client))
    assert sorted(briefs(client)) == sorted([AC25_1_TEXT, second])
    assert_marked(container, DEC14, BriefResult.SENT)
    assert [p["tag"] for p in fake_push.payloads()] == ["brief-2026-12-13", "brief-2026-12-14"]


# ---------------------------------------------------------------- AC25-3


def test_ac25_3_no_open_todo_sends_nothing_and_not_again_that_day(
    client, container, clock, fake_push
):
    """AC25-3: `OPEN` 0개(`DONE`만)면 보내지 않는다(`EMPTY`). W-11: 09:00에 할 일이 생겨도 그날
    다시 보내지 않는다. 다음 날은 보낸다. 건너뛴 날은 푸시도 없다."""
    turn_on(client, clock)
    register(client, FCM + "a-1")
    create_conversation(client)
    seed_todo(container, "끝낸 일", "2026-12-13", done=True)
    clock.set(kst(13, 8, 0, 5))

    assert run(container) == BriefRunResult(empty=1)
    assert all_notices(client) == []
    assert_marked(container, DEC13, BriefResult.EMPTY)

    clock.set(kst(13, 9))
    seed_todo(container, "새로 생긴 일", "2026-12-13")
    assert run(container) == BriefRunResult()
    assert all_notices(client) == []
    assert fake_push.sent == []

    clock.set(kst(14, 8, 0, 5))
    assert run(container) == BriefRunResult(sent=1)
    assert len(briefs(client)) == 1
    assert len(fake_push.sent) == 1


def test_ac25_3_user_with_no_todos_at_all_gets_nothing(client, container, clock):
    """AC25-3: 할 일이 아예 없어도 보내지 않는다. 대화도 새로 만들지 않는다."""
    turn_on(client, clock)
    clock.set(kst(13, 8, 0, 5))

    assert run(container) == BriefRunResult(empty=1)

    assert conversations(client) == []
    assert_marked(container, DEC13, BriefResult.EMPTY)


# ---------------------------------------------------------------- AC25-4 (보내지 않음)


def test_ac25_4_users_who_did_not_turn_it_on_get_nothing(client, container, clock, fake_push):
    """AC25-4: 브리핑을 켜지 않은 사용자(줄 없음)와 `PUT {"enabled": false}` 사용자, 켰다가 끈
    사용자는 `OPEN` 할 일과 등록이 있어도 08:00:05·11:00·14:00 어느 확인에서도 받지 않는다.
    GET은 꺼짐."""
    clock.set(kst(13, 5))
    put_ok(client, {"enabled": False}, "bob")
    put_ok(client, {"enabled": True}, "carol")
    put_ok(client, {"enabled": False}, "carol")
    for user in ("alice", "bob", "carol"):
        seed_ac25_1(container, user)
        create_conversation(client, user)
        register(client, f"{FCM}{user}", user)

    for hour, minute, second in ((8, 0, 5), (11, 0, 0), (14, 0, 0)):
        clock.set(kst(13, hour, minute, second))
        assert run(container) == BriefRunResult()

    for user in ("alice", "bob", "carol"):
        assert all_notices(client, user) == [], user
    assert fake_push.sent == []
    assert get(client, "alice") == DEFAULT
    assert get(client, "bob") == DEFAULT
    assert get(client, "carol") == DEFAULT


# ---------------------------------------------------------------- AC25-5 (보냄)


def test_ac25_5_brief_is_sent_when_0730_passes(client, container, clock):
    """spec 15장 AC25-5: 12-13 06:00에 07:30으로 바꿈 → 07:29:59 확인은 0개, 07:30:05는 1개."""
    clock.set(kst(13, 6))
    put_ok(client, {"enabled": True, "time": "07:30"})
    seed_ac25_1(container)

    clock.set(kst(13, 7, 29, 59))
    assert run(container) == BriefRunResult()
    assert briefs(client) == []

    clock.set(kst(13, 7, 30, 5))
    assert run(container) == BriefRunResult(sent=1)
    assert briefs(client) == [AC25_1_TEXT]


def test_ac25_5_brief_is_sent_exactly_at_the_set_minute(client, container, clock):
    """6.1 ① `minute <= now_minute`, ②-2 `t < scheduled`만 아직: 정확히 07:30:00이면 보낸다."""
    clock.set(kst(13, 6))
    put_ok(client, {"enabled": True, "time": "07:30"})
    seed_ac25_1(container)
    clock.set(kst(13, 7, 30, 0))

    assert run(container) == BriefRunResult(sent=1)


def test_ac25_5_each_user_gets_their_own_time_only(client, container, clock):
    """AC25-5 "다른 사용자의 설정은 보거나 바꿀 수 없다": alice 07:30, bob 10:00. bob이 시각을
    바꿔도 alice는 07:30에 받고, bob은 자기 시각에 자기 대화에만 받는다."""
    clock.set(kst(13, 6))
    put_ok(client, {"enabled": True, "time": "07:30"}, "alice")
    put_ok(client, {"enabled": True, "time": "10:00"}, "bob")
    put_ok(client, {"enabled": True, "time": "09:00"}, "bob")
    seed_ac25_1(container, "alice")
    seed_todo(container, "bob 할 일", None, user="bob")

    clock.set(kst(13, 7, 30, 5))
    assert run(container) == BriefRunResult(sent=1)
    assert briefs(client, "alice") == [AC25_1_TEXT]
    assert briefs(client, "bob") == []

    clock.set(kst(13, 9, 0, 5))
    assert run(container) == BriefRunResult(sent=1)
    assert briefs(client, "bob") == [
        "아침 브리핑: 오늘 할 일 1개\n기한 지남 0개\n오늘 마감 0개\n남은 일 1개"
    ]
    assert briefs(client, "alice") == [AC25_1_TEXT]
    assert get(client, "alice") == {"enabled": True, "time": "07:30"}


def test_ac25_5_moving_time_later_before_it_passes_sends_at_the_new_time(client, container, clock):
    """07:00에 08:00 → 09:00으로 바꾸면 08:00:05에는 없고 09:00:05에 하나."""
    turn_on(client, clock)
    seed_ac25_1(container)
    clock.set(kst(13, 7))
    put_ok(client, {"enabled": True, "time": "09:00"})

    clock.set(kst(13, 8, 0, 5))
    assert run(container) == BriefRunResult()
    clock.set(kst(13, 9, 0, 5))
    assert run(container) == BriefRunResult(sent=1)
    assert len(briefs(client)) == 1


def test_ac25_5_moving_time_after_sending_does_not_send_again(client, container, clock):
    """6.4 끝 "이미 오늘 보낸 뒤 시각을 늦춰도 그날 다시 보내지 않는다": 08:00:05에 보낸 뒤
    10:00으로 바꾸고 10:00:05에 돌아도 하나. 다음 날은 10:00에."""
    turn_on(client, clock)
    seed_ac25_1(container)
    clock.set(kst(13, 8, 0, 5))
    assert run(container) == BriefRunResult(sent=1)

    clock.set(kst(13, 8, 30))
    put_ok(client, {"enabled": True, "time": "10:00"})
    clock.set(kst(13, 10, 0, 5))
    assert run(container) == BriefRunResult()
    assert len(briefs(client)) == 1
    assert_marked(container, DEC13, BriefResult.SENT)

    clock.set(kst(14, 9, 59))
    assert run(container) == BriefRunResult()
    clock.set(kst(14, 10, 0, 5))
    assert run(container) == BriefRunResult(sent=1)
    assert len(briefs(client)) == 2


def test_ac25_5_turning_on_after_the_time_sends_from_tomorrow(client, container, clock):
    """W-10을 run_due로: 09:00에 켜면(08:00) 그날 확인은 아무것도 보내지 않고 다음 날 08:00에."""
    seed_ac25_1(container)
    clock.set(kst(13, 9))
    put_ok(client, {"enabled": True})

    assert run(container) == BriefRunResult()
    clock.set(kst(13, 10))
    assert run(container) == BriefRunResult()
    assert briefs(client) == []

    clock.set(kst(14, 8, 0, 5))
    assert run(container) == BriefRunResult(sent=1)
    assert len(briefs(client)) == 1


# ---------------------------------------------------------------- AC25-6


@pytest.mark.parametrize(
    ("at", "sent"),
    [
        (kst(13, 10, 30), True),  # 2시간 30분 늦음: 보냄
        (kst(13, 11, 0, 0), True),  # 정확히 3시간: 보냄 (W-13)
        (kst(13, 11, 0, 1), False),  # 3시간 1초: 건너뜀
        (kst(13, 11, 30), False),  # 3시간 30분: 건너뜀
    ],
    ids=["1030", "1100_00", "1100_01", "1130"],
)
def test_ac25_6_late_check_sends_within_three_hours_only(
    client, container, clock, fake_push, at, sent
):
    """AC25-6, 6.2: 08:00 브리핑을 확인이 늦게 돌면 3시간 이하는 보내고(문장에 늦음 표시 없음,
    W-14), 넘으면 그날은 `LATE`로 건너뛴다(메시지·푸시 없음)."""
    turn_on(client, clock)
    register(client, FCM + "a-1")
    seed_ac25_1(container)
    clock.set(at)

    result = run(container)

    if sent:
        assert result == BriefRunResult(sent=1)
        assert briefs(client) == [AC25_1_TEXT]
        assert len(fake_push.sent) == 1
        assert_marked(container, DEC13, BriefResult.SENT)
    else:
        assert result == BriefRunResult(late=1)
        assert all_notices(client) == []
        assert fake_push.sent == []
        assert_marked(container, DEC13, BriefResult.LATE)


def test_ac25_6_skipped_late_day_sends_again_next_morning(client, container, clock):
    """AC25-6 "11:30에 켜지면 그날은 보내지 않는다" 뒤: 그날 다시 돌아도 없고, 다음 날 08:00:05에
    하나."""
    turn_on(client, clock)
    seed_ac25_1(container)
    clock.set(kst(13, 11, 30))
    assert run(container) == BriefRunResult(late=1)
    clock.set(kst(13, 13))
    assert run(container) == BriefRunResult()

    clock.set(kst(14, 8, 0, 5))
    assert run(container) == BriefRunResult(sent=1)
    assert len(briefs(client)) == 1
    assert_marked(container, DEC14, BriefResult.SENT)


def file_app(tmp_path, fake_llm, clock, monotonic, push, interval: float):
    """CLAUDE.md "알림 보내기"·"아침 브리핑 보내기": 시작 확인은 파일 SQLite + 확인 간격."""
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path}/app.db",
        llm_provider="fake",
        reminder_check_interval_seconds=interval,
    )
    return create_app(settings=settings, llm=fake_llm, clock=clock, monotonic=monotonic, push=push)


def wait_until(check: Callable[[], bool], timeout: float = 2.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if check():
            return True
        time.sleep(0.02)
    return check()


@pytest.mark.parametrize(
    ("at", "expected"),
    [(kst(13, 10, 30), BriefResult.SENT), (kst(13, 11, 30), BriefResult.LATE)],
    ids=["start_1030", "start_1130"],
)
def test_ac25_6_server_start_sends_late_brief_or_skips(
    tmp_path, fake_llm, clock, monotonic, at, expected
):
    """AC25-6 "서버가 꺼진 사이 08:00이 지남, 10:30에 켜지면 늦게 보내고 11:30에 켜지면 그날은
    보내지 않는다"(6.2 끝, 6.5 시작 직후 한 번, spec 15장 AC25-6 (시작) 행): lifespan으로 켜면
    2초 안에 브리핑 1개 / `LATE`이고 메시지 없음."""
    push = FakePush()
    app = file_app(tmp_path, fake_llm, clock, monotonic, push, interval=3600)
    container = app.state.container
    setup = TestClient(app)  # lifespan 없이 준비
    turn_on(setup, clock)
    seed_ac25_1(container)
    clock.set(at)

    with TestClient(app) as c:
        done = wait_until(lambda: stored(container).last_result is not None)
        assert done, "시작 확인이 2초 안에 그날을 처리하지 않았다"
        if expected is BriefResult.SENT:
            assert wait_until(lambda: briefs(c) == [AC25_1_TEXT]), briefs(c)
        else:
            time.sleep(0.2)
            assert all_notices(c) == []
    assert_marked(container, DEC13, expected)
    app.state.container.engine.dispose()


def test_ac25_6_check_interval_zero_sends_nothing_at_start(tmp_path, fake_llm, clock, monotonic):
    """6.5: 간격 0이면 리마인더와 브리핑 둘 다 꺼짐(CLAUDE.md 6장)."""
    app = file_app(tmp_path, fake_llm, clock, monotonic, FakePush(), interval=0)
    container = app.state.container
    setup = TestClient(app)
    turn_on(setup, clock)
    seed_ac25_1(container)
    clock.set(kst(13, 10, 30))

    with TestClient(app) as c:
        time.sleep(0.5)
        assert all_notices(c) == []
    assert_not_marked(container)
    app.state.container.engine.dispose()


# ---------------------------------------------------------------- AC25-7


def test_ac25_7_counts_only_push_goes_to_each_registration(client, container, clock, fake_push):
    """AC25-7, spec 15장: alice 등록 둘 → `fake_push.sent` 2개(각 주소 하나), `kind == "brief"`,
    제목 `AI 비서 아침 브리핑`, 본문은 개수 문장 그대로, `tag == brief-2026-12-13`, 대화 id는
    브리핑 메시지의 대화, 칸은 여섯뿐, `ttl_s == 10800`, 급함 `normal`(W-7). 어느 페이로드에도
    할 일 제목이 없다(POL-66)."""
    turn_on(client, clock)
    _, conv_b = two_conversations(client, clock)
    register(client, FCM + "e-1")
    clock.advance(seconds=1)
    register(client, FCM + "e-2")
    seed_ac25_1(container)
    clock.set(kst(13, 8, 0, 5))

    assert run(container) == BriefRunResult(sent=1)

    assert [p.endpoint for p in fake_push.sent] == [FCM + "e-1", FCM + "e-2"]
    assert {p.ttl_s for p in fake_push.sent} == {10800}
    assert {p.urgency for p in fake_push.sent} == {"normal"}
    assert {p.message.kind for p in fake_push.sent} == {"brief"}
    payloads = fake_push.payloads()
    assert len(payloads) == 2
    for p in payloads:
        assert set(p) == PUSH_FIELDS, p
        assert p["v"] == 1
        assert p["kind"] == "brief"
        assert p["title"] == "AI 비서 아침 브리핑"
        assert p["body"] == AC25_7_BODY
        assert p["body"] == expected_push_body(briefing(client))
        assert p["tag"] == "brief-2026-12-13"
        assert p["conversation_id"] == conv_b
        flat = json.dumps(p, ensure_ascii=False)
        for title in AC25_1_TITLES:
            assert title not in flat, (title, flat)
        assert "아침 브리핑:" not in flat
    assert [m["content"] for m in notices_in(client, conv_b)] == [AC25_1_TEXT]


def test_ac25_7_no_push_without_registration_and_none_to_other_users(
    client, container, clock, fake_push
):
    """AC25-7 "웹 푸시를 켠 사용자": 등록 없는 alice는 메시지만. 등록한 bob은 브리핑을 켜지 않아
    아무것도 받지 않는다(alice 것이 bob 브라우저로 가지 않음)."""
    turn_on(client, clock)
    seed_ac25_1(container)
    register(client, FCM + "bob-1", "bob")
    clock.set(kst(13, 8, 0, 5))

    assert run(container) == BriefRunResult(sent=1)

    assert briefs(client) == [AC25_1_TEXT]
    assert fake_push.sent == []


def test_ac25_7_push_failures_keep_the_brief(client, container, clock, fake_push):
    """POL-66·5.1-2: 만료(`GONE`)·실패(`FAILED`)여도 브리핑 메시지와 `SENT`는 그대로. 만료 등록은
    지우고 실패 등록은 남긴다(W-6, 다시 보내지 않음). 다음 날은 남은 등록에만 간다."""
    turn_on(client, clock)
    gone_id = register(client, FCM + "gone")
    clock.advance(seconds=1)
    fail_id = register(client, FCM + "fail")
    clock.advance(seconds=1)
    ok_id = register(client, FCM + "ok")
    fake_push.gone.add(FCM + "gone")
    fake_push.failing.add(FCM + "fail")
    seed_ac25_1(container)
    clock.set(kst(13, 8, 0, 5))

    assert run(container) == BriefRunResult(sent=1)

    assert briefs(client) == [AC25_1_TEXT]
    assert_marked(container, DEC13, BriefResult.SENT)
    assert [p.endpoint for p in fake_push.sent] == [FCM + "ok"]
    assert sorted(push_ids(client)) == sorted([fail_id, ok_id])
    assert gone_id not in push_ids(client)

    fake_push.failing.clear()
    clock.set(kst(14, 8, 0, 5))
    assert run(container) == BriefRunResult(sent=1)
    assert [p.endpoint for p in fake_push.sent] == [FCM + "ok", FCM + "fail", FCM + "ok"]


def test_ac25_7_push_unavailable_still_leaves_the_brief(fake_llm, clock, monotonic):
    """AC24-5 꼴(키 없음) + 브리핑: 메시지만 남고 푸시는 없다. 등록 POST는 409."""
    push = FakePush(available=False)
    settings = Settings(_env_file=None, database_url="sqlite://", llm_provider="fake")
    app = create_app(settings=settings, llm=fake_llm, clock=clock, monotonic=monotonic, push=push)
    container = app.state.container
    with TestClient(app) as client:
        turn_on(client, clock)
        resp = client.post("/v1/push/subscriptions", json=subscription_body(FCM + "x"), headers=h())
        assert_error(resp, 409, "PUSH_UNAVAILABLE")
        seed_ac25_1(container)
        clock.set(kst(13, 8, 0, 5))

        assert container.morning_briefs.run_due() == BriefRunResult(sent=1)

        assert briefs(client) == [AC25_1_TEXT]
    assert push.sent == []
    container.engine.dispose()


class CheckingPush(FakePush):
    """보내는 순간에 DB를 따로 읽고 쓰기 트랜잭션을 연다(spec 5.1-1, 14장 "푸시 동안 DB
    트랜잭션을 쥐지 않음"). `container`는 앱을 만든 뒤 붙인다."""

    def __init__(self) -> None:
        super().__init__()
        self.container: Any = None
        self.seen: list[tuple[Any, list[str], bool]] = []

    def send(self, target, message, ttl_s, urgency):
        with self.container.uow_factory() as uow:
            row = uow.morning_briefs.get("alice")
        texts = briefs_in_db(self.container, message.conversation_id)
        try:
            with self.container.uow_factory(write=True) as uow:
                uow.commit()
            free = True
        except Exception:  # pragma: no cover - 실패 진단용
            free = False
        self.seen.append((row.last_result, texts, free))
        return super().send(target, message, ttl_s, urgency)


def briefs_in_db(container, conv_id: str) -> list[str]:
    with container.uow_factory() as uow:
        return [
            m.content
            for m in uow.messages.list_all(conv_id)
            if m.content.startswith("아침 브리핑:")
        ]


def test_ac25_7_push_goes_after_the_brief_is_committed(tmp_path, fake_llm, clock, monotonic):
    """5.1-1: 푸시는 대화 안 알림 메시지를 커밋한 뒤에만. 파일 SQLite에서 `send` 안에서 다른
    연결로 읽으면 메시지와 `SENT`가 이미 보이고, 쓰기 트랜잭션이 바로 열린다(14장)."""
    push = CheckingPush()
    app = file_app(tmp_path, fake_llm, clock, monotonic, push, interval=0)
    container = app.state.container
    push.container = container
    with TestClient(app) as client:
        turn_on(client, clock)
        register(client, FCM + "e-1")
        seed_ac25_1(container)
        clock.set(kst(13, 8, 0, 5))

        assert container.morning_briefs.run_due() == BriefRunResult(sent=1)

    assert push.seen == [(BriefResult.SENT, [AC25_1_TEXT], True)]
    container.engine.dispose()


def test_ac25_7_no_push_when_skipped_late_or_deferred(client, container, clock, fake_push):
    """5.4·6.1: 푸시는 보낸(`SENT`) 브리핑만. `EMPTY`·`LATE`·미룸(W-12)은 푸시 없음."""
    clock.set(kst(13, 4))  # 05:00 시각보다 이름(W-10)
    for user, value in (("bob", "08:00"), ("carol", "05:00"), ("dave", "08:00")):
        put_ok(client, {"enabled": True, "time": value}, user)
        register(client, f"{FCM}{user}", user)
    seed_ac25_1(container, "carol")
    seed_ac25_1(container, "dave")
    clock.set(kst(13, 8, 0, 5))
    hold_lease(container, clock, "dave")

    assert run(container) == BriefRunResult(empty=1, late=1, deferred=1)

    assert fake_push.sent == []
    for user in ("bob", "carol", "dave"):
        assert all_notices(client, user) == [], user


# -------------------------------------------------- 6.1 확인 한 번 (W-12, 실패, 100명)


def test_ac25_1_brief_waits_while_an_answer_is_in_progress(client, container, clock):
    """W-12, 6.1-4: 같은 사용자의 전송 표시가 살아 있으면 미룸(`deferred`), 그날은 잡지 않는다.
    표시가 끝난 뒤(90초 지나) 다음 확인에서 보낸다."""
    turn_on(client, clock)
    seed_ac25_1(container)
    clock.set(kst(13, 8, 0, 5))
    hold_lease(container, clock)

    assert run(container) == BriefRunResult(deferred=1)
    assert briefs(client) == []
    assert_not_marked(container)

    clock.set(kst(13, 8, 0, 20))
    assert run(container) == BriefRunResult(deferred=1)
    clock.set(kst(13, 8, 2))
    assert run(container) == BriefRunResult(sent=1)
    assert briefs(client) == [AC25_1_TEXT]


class FailNoticeAdd:
    """`uow_factory(write=True)`가 준 작업 단위에서 정한 대화로의 메시지 저장만 실패시키는 감싸개
    (공개 호출 모양 `uow_factory(write=...)`와 CLAUDE.md의 `uow.messages.add`만 씀)."""

    def __init__(self, inner, conv_id: str) -> None:
        self.inner = inner
        self.conv_id = conv_id

    def __call__(self, *args: Any, **kwargs: Any):
        cm = self.inner(*args, **kwargs)
        target = self.conv_id

        class Wrapped:
            def __enter__(self_inner):
                uow = cm.__enter__()
                real_add = uow.messages.add

                def add(message, *a: Any, **k: Any):
                    if message.conversation_id == target:
                        raise RuntimeError("qa injected")
                    return real_add(message, *a, **k)

                uow.messages.add = add
                return uow

            def __exit__(self_inner, *exc: Any):
                return cm.__exit__(*exc)

            def __getattr__(self_inner, name: str):
                return getattr(cm, name)

        return Wrapped()


def test_ac25_1_failure_rolls_back_that_user_and_others_still_get_it(
    client, container, clock, fake_push, caplog
):
    """6.1 "잡기와 메시지 저장이 한 트랜잭션", 실패와 롤백: alice의 메시지 저장이 실패하면 alice는
    그날이 잡히지 않고(`last_*` 없음) 메시지·푸시도 없다. 결과 `failed == 1`, WARNING
    `morning brief failed user=alice reason=RuntimeError`. bob은 그대로 받는다. 다음 확인에서
    alice도 받는다."""
    turn_on(client, clock, "alice")
    turn_on(client, clock, "bob")
    conv = create_conversation(client, "alice")
    create_conversation(client, "bob")
    register(client, FCM + "alice", "alice")
    seed_ac25_1(container, "alice")
    seed_ac25_1(container, "bob")
    clock.set(kst(13, 8, 0, 5))
    broken = MorningBriefService(
        FailNoticeAdd(container.uow_factory, conv),
        clock,
        container.briefing_service,
        container.push_notifier,
    )

    with caplog.at_level(logging.INFO, logger="app"):
        result = broken.run_due()

    assert result == BriefRunResult(sent=1, failed=1)
    assert briefs(client, "alice") == []
    assert briefs(client, "bob") == [AC25_1_TEXT]
    assert_not_marked(container, "alice")
    assert fake_push.sent == []
    lines = [r.getMessage() for r in caplog.records if r.name == "app.morning_brief"]
    assert "morning brief failed user=alice reason=RuntimeError" in lines, lines
    assert [r.levelname for r in caplog.records if "brief failed" in r.getMessage()] == ["WARNING"]

    clock.set(kst(13, 8, 0, 20))
    assert run(container) == BriefRunResult(sent=1)
    assert briefs(client, "alice") == [AC25_1_TEXT]
    assert len(fake_push.sent) == 1


def test_ac25_1_more_than_100_due_users_are_finished_on_the_next_check(client, container, clock):
    """6.1 ①: 한 번에 100명까지, 나머지는 다음 확인에서(시각이 이른 순, 같으면 user_id 순).
    08:00인 `a-late`는 이름이 앞서도 07:30인 100명 뒤로 밀린다."""
    clock.set(kst(13, 5))
    users = [f"u{i:03d}" for i in range(100)]
    for user in users:
        put_ok(client, {"enabled": True, "time": "07:30"}, user)
        seed_todo(container, "할 일", None, user=user)
    put_ok(client, {"enabled": True, "time": "08:00"}, "a-late")
    seed_todo(container, "할 일", None, user="a-late")
    clock.set(kst(13, 8, 0, 5))

    assert run(container) == BriefRunResult(sent=100)
    assert stored(container, "a-late").last_date is None
    assert run(container) == BriefRunResult(sent=1)
    assert_marked(container, DEC13, BriefResult.SENT, "a-late")
    assert run(container) == BriefRunResult()


# ---------------------------------------------------------------- 12장 로그 (POL-17)


def test_ac25_logs_name_users_and_counts_but_no_titles_text_or_endpoints(
    client, container, clock, fake_push, caplog
):
    """12장: `app.morning_brief` 줄 꼴(보냄·건너뜀 empty·late·미룸·회차 합). DEBUG로 올려도
    `app` 로그 어디에도 할 일 제목, 브리핑 문장, 푸시 글, 등록 주소가 없다(14장 로그 수준)."""
    clock.set(kst(13, 4))  # 05:00 시각보다 이름(W-10)
    for user, value in (
        ("alice", "08:00"),
        ("bob", "08:00"),
        ("carol", "05:00"),
        ("dave", "08:00"),
    ):
        put_ok(client, {"enabled": True, "time": value}, user)
    register(client, FCM + "secret-endpoint-alice", "alice")
    for user in ("alice", "carol", "dave"):
        seed_ac25_1(container, user)
    clock.set(kst(13, 8, 0, 5))
    hold_lease(container, clock, "dave")

    with caplog.at_level(logging.DEBUG, logger="app"):
        assert run(container) == BriefRunResult(sent=1, empty=1, late=1, deferred=1)
        quiet_from = len(caplog.records)
        clock.set(kst(14, 4, 59))  # 아무도 시각 전
        assert run(container) == BriefRunResult()

    app_records = [r for r in caplog.records if r.name.startswith("app")]
    lines = [r.getMessage() for r in app_records if r.name == "app.morning_brief"]
    assert "morning brief sent user=alice" in lines, lines
    assert "morning brief skipped user=bob reason=empty" in lines, lines
    assert "morning brief skipped user=carol reason=late" in lines, lines
    assert "morning brief deferred user=dave reason=send_in_progress" in lines, lines
    assert "morning brief run sent=1 empty=1 late=1 deferred=1 skipped=0 failed=0" in lines, lines
    assert not any(
        r.getMessage().startswith("morning brief run") for r in caplog.records[quiet_from:]
    ), "모두 0인 회차는 run 줄이 없어야 한다"
    every = " ".join(
        f"{r.getMessage()} {r.args!r} {r.exc_text or ''} {getattr(r, '__dict__', {})!r}"
        for r in app_records
    )
    forbidden = [*AC25_1_TITLES, "아침 브리핑", "오늘 할 일", "기한 지남", "secret-endpoint", FCM]
    for word in forbidden:
        assert word not in every, word


# ---------------------------------------------------------------- 6.5 확인 작업, 6.6 프롬프트


class QaFirst:
    def __init__(self, calls: list[str], fail: bool = False) -> None:
        self.calls, self.fail = calls, fail

    def run_due(self) -> None:
        self.calls.append("first")
        if self.fail:
            raise RuntimeError("qa")


class QaSecond(QaFirst):
    def run_due(self) -> None:
        self.calls.append("second")
        if self.fail:
            raise ValueError("qa")


class QaThird(QaFirst):
    def run_due(self) -> None:
        self.calls.append("third")


def run_job_once(*services, expected: int) -> None:
    job = ReminderJob(services[0], 3600, *services[1:])
    job.start()
    try:
        assert wait_until(lambda: len(services[0].calls) >= expected)
    finally:
        job.stop()


def test_spec6_5_job_runs_each_check_in_order(caplog):
    """6.5: 회차마다 `service.run_due()` 다음 `more`의 각 `run_due()`를 차례로, 시작 직후 한 번."""
    calls: list[str] = []
    with caplog.at_level(logging.INFO, logger="app"):
        run_job_once(QaFirst(calls), QaSecond(calls), QaThird(calls), expected=3)
    assert calls == ["first", "second", "third"]
    assert not [r for r in caplog.records if "error" in r.getMessage()]


@pytest.mark.parametrize("failing", ["first", "second"])
def test_spec6_5_one_check_error_does_not_stop_the_others(caplog, failing):
    """6.5: 하나의 예외가 다른 것을 막지 않는다. 첫째 예외 로그는 `reminder job error
    reason=<예외 이름>`, 나머지는 `background job error runner=<클래스 이름> reason=<예외 이름>`
    (`app.reminder`, WARNING 12장)."""
    calls: list[str] = []
    first = QaFirst(calls, fail=failing == "first")
    second = QaSecond(calls, fail=failing == "second")
    with caplog.at_level(logging.INFO, logger="app"):
        run_job_once(first, second, QaThird(calls), expected=3)
        assert wait_until(lambda: len(calls) >= 3)
    assert calls == ["first", "second", "third"]
    lines = [
        (r.name, r.levelname, r.getMessage()) for r in caplog.records if "error" in r.getMessage()
    ]
    if failing == "first":
        assert lines == [("app.reminder", "WARNING", "reminder job error reason=RuntimeError")]
    else:
        assert lines == [
            (
                "app.reminder",
                "WARNING",
                "background job error runner=QaSecond reason=ValueError",
            )
        ]


def test_spec6_5_job_keeps_the_single_service_form():
    """6.5 끝: `ReminderJob(service, interval_s)` 꼴은 그대로(KAN-56이 이 꼴을 쓴다)."""
    calls: list[str] = []
    run_job_once(QaFirst(calls), expected=1)
    assert calls == ["first"]


REMIND_KST = "2026-12-13T09:00:00+09:00"


def test_spec6_5_app_job_sends_reminder_then_brief_at_start(tmp_path, fake_llm, clock, monotonic):
    """6.5 `ReminderJob(container.reminders, interval, container.morning_briefs)`, 14장 "리마인더 →
    브리핑 → 푸시 순서": 10:30에 켜면 09:00 늦은 알림과 08:00 브리핑이 같은 대화에 그 순서로."""
    push = FakePush()
    app = file_app(tmp_path, fake_llm, clock, monotonic, push, interval=3600)
    container = app.state.container
    setup = TestClient(app)
    turn_on(setup, clock)
    conv = create_conversation(setup)
    with container.uow_factory() as uow:
        container.todo_service.add(uow, "alice", "보고서 제출", None, remind_at=REMIND_KST)
        uow.commit()
    register(setup, FCM + "e-1")
    clock.set(kst(13, 10, 30))

    with TestClient(app) as c:
        assert wait_until(lambda: len(notices_in(c, conv)) == 2), notices_in(c, conv)
        contents = [m["content"] for m in notices_in(c, conv)]
    assert contents == [
        "늦은 알림: 보고서 제출 (12월 13일 09:00 알림)",
        "아침 브리핑: 오늘 할 일 1개\n기한 지남 0개\n오늘 마감 0개\n남은 일 1개",
    ]
    assert wait_until(lambda: len(push.sent) == 2)
    assert [p.message.kind for p in push.sent] == ["reminder", "brief"]
    container.engine.dispose()


@pytest.mark.parametrize("broken", ["reminders", "morning_briefs"])
def test_spec6_5_app_job_error_in_one_check_still_runs_the_other(
    tmp_path, fake_llm, clock, monotonic, caplog, broken
):
    """6.5: 앱 작업에서 리마인더 확인이 예외를 내도 브리핑은 가고, 브리핑 확인이 예외를 내도
    리마인더는 간다. 로그는 6.5의 두 꼴."""
    app = file_app(tmp_path, fake_llm, clock, monotonic, FakePush(), interval=3600)
    container = app.state.container
    setup = TestClient(app)
    turn_on(setup, clock)
    conv = create_conversation(setup)
    with container.uow_factory() as uow:
        container.todo_service.add(uow, "alice", "보고서 제출", None, remind_at=REMIND_KST)
        uow.commit()
    clock.set(kst(13, 10, 30))

    def boom() -> None:
        raise RuntimeError("qa")

    getattr(container, broken).run_due = boom
    with caplog.at_level(logging.INFO, logger="app"), TestClient(app) as c:
        assert wait_until(lambda: len(notices_in(c, conv)) == 1)
        assert wait_until(lambda: any("job error" in r.getMessage() for r in caplog.records))
        (content,) = [m["content"] for m in notices_in(c, conv)]
    errors = [r.getMessage() for r in caplog.records if "job error" in r.getMessage()]
    if broken == "reminders":
        assert content.startswith("아침 브리핑:")
        assert errors[0] == "reminder job error reason=RuntimeError"
    else:
        assert content.startswith("늦은 알림: 보고서 제출")
        assert errors[0] == ("background job error runner=MorningBriefService reason=RuntimeError")
    container.engine.dispose()


def test_spec6_6_system_prompt_says_settings_are_on_the_screen(client, fake_llm):
    """6.6 (W-16): 고정 블록에 한 줄을 더하고, 기존 "물을 때만" 문장은 그대로(AC10-5)."""
    conv = create_conversation(client)
    assert send(client, conv, "아침 브리핑 켜 줘").status_code == 201
    system = fake_llm.calls[-1].system
    assert SYSTEM_LINE in system
    assert OLD_SYSTEM_LINE in system
    assert system.count(SYSTEM_LINE) == 1
