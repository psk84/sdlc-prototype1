"""KAN-62 PR D2 인수 테스트: `GET /v1/calls/{id}`의 `opening`·`estimated_cost_won` (`AC31-4`).

기준: spec `docs/specs/KAN-62/spec.md` 4.4, 6장 `AC31-4` 행. 화면은 PR S.
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from app.application import call_rules
from app.config import Settings
from tests.acceptance.test_ac27_call_records import KEEP, full_call, record
from tests.acceptance.test_ac27_call_request import as_utc, call_row
from tests.acceptance.test_ac27_call_run import placed_call, tick


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None, database_url="sqlite://", llm_provider="fake", calling_enabled=True
    )


def test_ac31_4_detail_has_opening_with_caller_name_and_zero_cost(
    client, fake_llm, container, clock
):
    _, call_id = full_call(client, fake_llm, container, clock)  # caller_name "민수"
    body = record(client, call_id).json()
    assert body["opening"] == call_rules.opening("민수")
    assert body["opening"] == "안녕하세요, 민수 님을 대신해 전화드린 AI 비서예요."
    assert body["estimated_cost_won"] == 0


def test_ac31_4_detail_without_caller_name_uses_the_default_opening(
    client, fake_llm, container, clock
):
    _, _, call_id = placed_call(client, fake_llm, container)
    tick(container, clock, 11)
    body = record(client, call_id).json()
    assert body["opening"] == "안녕하세요, 고객님을 대신해 전화드린 AI 비서예요."
    assert body["estimated_cost_won"] == 0


def test_ac31_4_fields_are_there_while_in_progress(client, fake_llm, container):
    _, _, call_id = placed_call(client, fake_llm, container, caller_name="민수")
    body = record(client, call_id).json()
    assert body["status"] in {"DIALING", "IN_PROGRESS"}
    assert body["opening"] == call_rules.opening("민수")
    assert body["estimated_cost_won"] == 0


def test_ac31_4_fields_stay_after_the_30_day_purge(client, fake_llm, container, clock):
    _, call_id = full_call(client, fake_llm, container, clock)
    clock.set(as_utc(call_row(container, call_id)["ended_at"]) + KEEP + timedelta(minutes=1))
    container.calls.run_due()
    body = record(client, call_id).json()
    assert body["content_deleted"] is True
    assert body["opening"] == call_rules.opening("민수")  # caller_name은 지우기 대상이 아님
    assert body["estimated_cost_won"] == 0


def test_ac31_4_list_is_unchanged(client, fake_llm, container, clock):
    full_call(client, fake_llm, container, clock)
    (row,) = client.get("/v1/calls", headers={"X-User-Id": "alice"}).json()["items"]
    assert "opening" not in row and "estimated_cost_won" not in row
