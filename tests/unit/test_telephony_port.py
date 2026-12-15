"""통화 포트 정의와 설정 (KAN-56 spec 7.1, 12장, PR 9a)."""

from __future__ import annotations

import dataclasses
import inspect
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.application import call_rules
from app.application.ports import CallBrief, CallEvent, TelephonyError, TelephonyPort
from app.config import Settings

NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)


class _ScriptedPort:
    """포트 모양 확인용 최소 구현(연습 어댑터는 PR 9c·10a)."""

    mode = "PRACTICE"

    def __init__(self, events: list[CallEvent]) -> None:
        self._events = events

    def estimate_cost_won(self, minutes: int) -> int:
        return 0

    def place(self, brief: CallBrief, now: datetime) -> str:
        if not brief.number:
            raise TelephonyError("place failed")
        return f"test:{brief.call_id}"

    def events(self, ref, brief, started_at, after_seq, now):
        return [e for e in self._events if e.seq > after_seq and e.at <= now]

    def hang_up(self, ref: str, now: datetime) -> None:
        return None

    def take_over(self, ref: str, now: datetime) -> None:
        return None


def _brief(number="01012345678") -> CallBrief:
    return CallBrief(
        call_id="c1",
        number=number,
        callee_name="정비소",
        purpose="INQUIRY",
        task="수리 끝났는지 확인",
        share=(("차량 번호", "12가3456"),),
        opening=call_rules.opening(None),
        max_seconds=call_rules.CALL_MAX_SECONDS,
    )


def test_port_methods_match_spec_7_1():
    names = {n for n, _ in inspect.getmembers(TelephonyPort, inspect.isfunction)}
    assert names >= {"estimate_cost_won", "place", "events", "hang_up", "take_over"}


def test_place_takes_no_caller_id_argument():
    # 발신번호는 정할 수 없다 (POL-63, AC27-9)
    assert list(inspect.signature(TelephonyPort.place).parameters) == ["self", "brief", "now"]
    assert {f.name for f in dataclasses.fields(CallBrief)} == {
        "call_id",
        "number",
        "callee_name",
        "purpose",
        "task",
        "share",
        "opening",
        "max_seconds",
    }


def test_brief_and_event_are_frozen_with_defaults():
    brief = _brief()
    with pytest.raises(dataclasses.FrozenInstanceError):
        brief.number = "0"  # type: ignore[misc]
    event = CallEvent(seq=1, kind="line", at=NOW, speaker="AI", text=brief.opening)
    assert event.disclosed == () and event.needs_user_check is None
    assert event.end_reason is None and event.outcome is None


def test_a_structural_port_can_be_used_through_the_protocol():
    later = datetime(2026, 12, 12, 3, 0, 6, tzinfo=UTC)
    port: TelephonyPort = _ScriptedPort(
        [
            CallEvent(1, "line", NOW, "AI", "안녕하세요"),
            CallEvent(2, "ended", later, end_reason="COMPLETED", outcome="네"),
        ]
    )
    ref = port.place(_brief(), NOW)
    assert [e.seq for e in port.events(ref, _brief(), NOW, 0, NOW)] == [1]
    assert [e.seq for e in port.events(ref, _brief(), NOW, 1, later)] == [2]
    assert port.estimate_cost_won(3) == 0
    with pytest.raises(TelephonyError):
        port.place(_brief(number=""), NOW)


def test_calling_settings_defaults(monkeypatch):
    # 10a부터 tests/conftest.py가 CALL_TICK_SECONDS=0을 두므로 환경을 비우고 기본값을 본다
    monkeypatch.delenv("CALLING_ENABLED", raising=False)
    monkeypatch.delenv("CALL_TICK_SECONDS", raising=False)
    s = Settings(_env_file=None)
    assert s.calling_enabled is False  # POL-64 기본 꺼짐
    assert s.call_tick_seconds == 1


def test_calling_settings_from_env(monkeypatch):
    monkeypatch.setenv("CALLING_ENABLED", "true")
    monkeypatch.setenv("CALL_TICK_SECONDS", "0")
    s = Settings(_env_file=None)
    assert s.calling_enabled is True and s.call_tick_seconds == 0


def test_negative_call_tick_is_rejected():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, call_tick_seconds=-1)
