"""UTC로 바꿀 때 날짜 범위를 넘는 알림 시각·`since` (KAN-47 spec 3.3 순서 2, 5.3·5.5, R-1).

`0001-01-01T00:00+09:00`은 UTC로 바꾸면 1년보다 앞이고 `9999-12-31T23:59-09:00`은 9999년 뒤라
`astimezone`이 OverflowError를 낸다. 형식은 맞아도 "날짜·시각이 없는 값"이므로 400이어야 한다
(500이 아님). 활동 기록 커서의 같은 경우는 KAN-42 Review R-2.
"""

from __future__ import annotations

import json

import pytest

from app.application.reminder_rules import ReminderRuleError, parse_remind_at
from app.application.reminder_service import _parse_since
from app.domain.errors import InvalidRequestError
from tests.api.test_harness_flow import new_conversation, send, tool
from tests.conftest import headers

OUT_OF_RANGE = ["0001-01-01T00:00+09:00", "9999-12-31T23:59-09:00"]
OUT_OF_RANGE_QUERY = ["0001-01-01T00:00%2B09:00", "9999-12-31T23:59-09:00"]


def _add(container, title="보고서", user="alice"):
    with container.uow_factory(write=True) as uow:
        todo = container.todo_service.add(uow, user, title, None)
        uow.commit()
    return todo


def _assert_400(r):
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "INVALID_REQUEST"


@pytest.mark.parametrize("value", OUT_OF_RANGE)
def test_parse_since_out_of_utc_range_is_invalid_request(value):
    with pytest.raises(InvalidRequestError):
        _parse_since(value)


@pytest.mark.parametrize("value", OUT_OF_RANGE)
def test_parse_remind_at_out_of_utc_range_is_invalid_remind_at(clock, value):
    with pytest.raises(ReminderRuleError) as e:
        parse_remind_at(clock.now(), remind_at=value)
    assert e.value.tool_code == "INVALID_REMIND_AT"


@pytest.mark.parametrize("query", OUT_OF_RANGE_QUERY)
def test_get_reminders_since_out_of_utc_range_is_400(client, query):
    _assert_400(client.get(f"/v1/reminders?since={query}", headers=headers()))


@pytest.mark.parametrize("value", OUT_OF_RANGE)
def test_patch_remind_at_out_of_utc_range_is_400_and_unchanged(client, container, value):
    todo = _add(container)
    r = client.patch(f"/v1/todos/{todo.id}", headers=headers(), json={"remind_at": value})
    _assert_400(r)
    item = client.get("/v1/todos", headers=headers()).json()["items"][0]
    assert (item["remind_at"], item["reminder_state"]) == (None, None)


def test_chat_remind_at_out_of_utc_range_is_tool_error(client, container, fake_llm):
    todo = _add(container)
    cid = new_conversation(client)
    fake_llm.queue(
        tool("update_todo", todo_id=todo.id, remind_at=OUT_OF_RANGE[0]),
        "시간대를 붙여 다시 알려 주세요.",
    )
    assert send(client, cid, "알려줘").status_code == 201
    result = json.loads(next(m.content for m in fake_llm.calls[-1].messages if m.role == "tool"))
    assert result["error"] == "INVALID_REMIND_AT"
