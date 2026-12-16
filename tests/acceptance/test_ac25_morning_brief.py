"""KAN-54 인수 테스트 (QA): 아침 브리핑. 이 파일의 지금 내용은 PR 8a(설정) 몫이다.

AC (docs/planning/01-requirements.md S25), 8a가 맡는 부분 (spec 17장 표 3행):
- AC25-4 (GET): 브리핑을 켜지 않은 사용자(기본)는 꺼짐·08:00으로 보인다.
- AC25-5 (API): 사용자가 시각을 07:30으로 바꿀 수 있다. 다른 사용자의 설정은 보거나 바꿀 수 없다.
"보내지 않는다"(AC25-4), "07:30이 지나면 그때 보낸다"(AC25-5)는 `run_due`(8b) 몫이라
여기서는 저장 결과와 spec 9.3 저장소 `candidates`(6.1 ① 후보 조건)로만 본다.

기대값은 docs/specs/KAN-54/spec.md 3.3(`MorningBrief`, 기본 꺼짐·480), 3.4(시각 글자와 경계),
4.4(API 계약), 4.5(에러), 6.4(설정 저장, W-10 `SET_AFTER`), 10장(시각), 18장 W-10·W-18과
docs/planning/01-policy.md POL-67·POL-16·POL-1, Q-40에서 가져온다.
쓰는 것: 공개 HTTP API, 하네스(FixedClock, FakeLlm), PR 본문 "QA에 넘길 것"의 저장소
`uow.morning_briefs.get`·`claim`과 `BriefResult`, spec 9.3의 `candidates`.
애플리케이션 코드와 Dev의 테스트(`tests/api/test_morning_brief_api.py`,
`tests/unit/test_morning_brief_*`)는 읽지 않았다.
"""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.domain.models import BriefResult
from tests.acceptance.helpers import create_conversation, h, send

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
