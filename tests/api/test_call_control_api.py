"""끊기·내가 받기 API (KAN-56 PR 10b, spec 5.5·5.6·5.7). 인수 테스트는 QA 몫."""

from __future__ import annotations

import pytest

from app.adapters.outbound.telephony.practice import PracticeTelephony
from app.application.ports import TelephonyError
from app.config import Settings
from tests.api.call_helpers import (
    ask_call,
    call_rows,
    decide,
    new_conversation,
    notices_of,
    only_approval_id,
    settings_on,
)
from tests.conftest import headers

ITEM_KEYS = {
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


@pytest.fixture
def settings() -> Settings:
    return settings_on()


def _call(client, fake_llm) -> tuple[str, str]:
    cid = new_conversation(client)
    ask_call(client, fake_llm, cid)
    resp = decide(client, only_approval_id(client), "ONCE")
    assert resp.status_code == 200, resp.text
    return cid, resp.json()["approval"]["call"]["id"]


def _post(client, call_id: str, action: str, user: str = "alice", **kw):
    return client.post(f"/v1/calls/{call_id}/{action}", headers=headers(user), **kw)


def test_hang_up_returns_the_list_item_and_a_second_press_is_409(client, fake_llm, clock):
    cid, call_id = _call(client, fake_llm)
    clock.advance(seconds=4)
    resp = _post(client, call_id, "hangup", json={"ignored": True})  # 본문은 무시
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert set(body) == ITEM_KEYS
    assert body["status"] == "ENDED"
    assert body["end_reason"] == "HUNG_UP"
    assert body["practice"] is True
    assert body["placed_at"] == "2026-12-12T03:00:00Z"
    assert body["ended_at"] == "2026-12-12T03:00:04Z"
    assert body["content_deleted"] is False
    assert body["conversation_id"] == cid
    assert "01012345678" not in resp.text and "010-1234-5678" not in resp.text
    assert notices_of(client, cid)[-1].startswith("[연습 통화] 정비소")

    again = _post(client, call_id, "hangup")
    assert again.status_code == 409
    assert again.json() == {
        "error": {"code": "CALL_ALREADY_ENDED", "message": "이미 끝난 통화예요."}
    }


def test_take_over_twice_is_200_then_ending_makes_it_409(client, fake_llm, container):
    _, call_id = _call(client, fake_llm)
    first = _post(client, call_id, "takeover")
    assert first.status_code == 200, first.text
    assert first.json()["status"] == "TAKEN_OVER"
    second = _post(client, call_id, "takeover")
    assert second.status_code == 200
    assert second.json() == first.json()
    assert _post(client, call_id, "hangup").json()["end_reason"] == "HUNG_UP"
    ended = _post(client, call_id, "takeover")
    assert ended.status_code == 409
    assert ended.json()["error"]["code"] == "CALL_ALREADY_ENDED"


@pytest.mark.parametrize("action", ["hangup", "takeover"])
def test_unknown_someone_elses_or_unplaced_call_is_404(client, fake_llm, action):
    _, call_id = _call(client, fake_llm)
    if action == "takeover":
        assert _post(client, call_id, "takeover").status_code == 200
    assert _post(client, call_id, "hangup").status_code == 200  # 한 통 규칙을 비운다
    cid = new_conversation(client)
    ask_call(client, fake_llm, cid, callee_name="세탁소")  # 걸지 않은(REQUESTED) 통화
    (unplaced,) = [c.id for c in call_rows(client.app.state.container) if c.status == "REQUESTED"]
    for user, target in (("bob", call_id), ("alice", "no-such-call"), ("alice", unplaced)):
        resp = _post(client, target, action, user=user)
        assert resp.status_code == 404, (user, target)
        assert resp.json() == {
            "error": {"code": "CALL_NOT_FOUND", "message": "통화 기록을 찾을 수 없어요."}
        }


@pytest.mark.parametrize("action", ["hangup", "takeover"])
def test_port_failure_is_503_and_the_call_stays(client, fake_llm, container, action):
    _, call_id = _call(client, fake_llm)

    class _Down(PracticeTelephony):
        def hang_up(self, ref, now):
            raise TelephonyError("down")

        def take_over(self, ref, now):
            raise TelephonyError("down")

    container.calls._port = _Down()
    resp = _post(client, call_id, action)
    assert resp.status_code == 503
    assert resp.json() == {
        "error": {
            "code": "CALL_CONTROL_FAILED",
            "message": "통화를 제어하지 못했어요. 잠시 뒤 다시 눌러 주세요.",
        }
    }
    assert call_rows(container)[0].status == "IN_PROGRESS"


def test_control_needs_the_user_header(client, fake_llm):
    _, call_id = _call(client, fake_llm)
    assert client.post(f"/v1/calls/{call_id}/hangup").status_code == 401
