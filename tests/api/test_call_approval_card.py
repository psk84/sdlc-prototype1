"""승인 응답의 종류·선택지·통화 칸 (KAN-56 PR 9c, spec 5.1, AC27-1 카드)."""

from __future__ import annotations

import pytest
from sqlalchemy import text

from app.config import Settings
from tests.api.call_helpers import ask_call, new_conversation, pending, settings_on


@pytest.fixture
def settings() -> Settings:
    return settings_on()


def test_call_approval_has_kind_two_choices_and_card(client, fake_llm):
    ask_call(client, fake_llm, new_conversation(client))
    (item,) = pending(client)
    assert (item["kind"], item["choices"], item["tool_name"]) == (
        "CALL",
        ["ONCE", "DENY"],
        "request_call",
    )
    assert item["call"] == {
        "id": item["call"]["id"],
        "practice": True,
        "phone_number": "010-1234-5678",
        "callee_name": "정비소",
        "purpose": "INQUIRY",
        "task": "수리 끝났는지 묻기",
        "share": [{"label": "차량 번호", "value": "12가 3456"}],
        "caller_name": None,
        "opening": "안녕하세요, 고객님을 대신해 전화드린 AI 비서예요.",
        "expected_minutes": 3,
        "estimated_cost_won": 0,
        "status": "REQUESTED",
    }


def test_card_uses_caller_name_and_display_number(client, fake_llm):
    ask_call(
        client,
        fake_llm,
        new_conversation(client),
        phone_number="+82 2 1234 5678",
        caller_name="박서준",
        expected_minutes=5,
        share=[],
    )
    (item,) = pending(client)
    call = item["call"]
    assert call["phone_number"] == "02-1234-5678"
    assert call["opening"] == "안녕하세요, 박서준 님을 대신해 전화드린 AI 비서예요."
    assert (call["caller_name"], call["expected_minutes"], call["share"]) == ("박서준", 5, [])


def test_other_users_see_no_call_card(client, fake_llm):
    ask_call(client, fake_llm, new_conversation(client))
    assert pending(client, "bob") == []


def test_card_is_null_when_call_row_is_missing(client, fake_llm, container):
    ask_call(client, fake_llm, new_conversation(client))
    with container.uow_factory(write=True) as uow:
        uow.session.execute(text("DELETE FROM calls"))
        uow.commit()
    (item,) = pending(client)
    assert (item["kind"], item["choices"], item["call"]) == ("CALL", ["ONCE", "DENY"], None)
