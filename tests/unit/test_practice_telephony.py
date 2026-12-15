"""연습 통화 어댑터 (KAN-56 spec 7.2, POL-65)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.adapters.outbound.telephony.practice import DEFAULT_SCRIPTS, PracticeTelephony
from app.application.ports import TelephonyError

NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)


def test_practice_costs_nothing_and_controls_do_nothing_but_record():
    port = PracticeTelephony()
    assert port.mode == "PRACTICE"
    assert [port.estimate_cost_won(m) for m in (1, 3, 5)] == [0, 0, 0]
    port.hang_up("practice:answer:c1", NOW)
    port.take_over("practice:answer:c1", NOW)
    assert port.calls == [("hang_up", "practice:answer:c1"), ("take_over", "practice:answer:c1")]


def _brief(purpose: str = "INQUIRY", call_id: str = "c1"):
    from app.application.ports import CallBrief

    return CallBrief(call_id, "01012345678", "정비소", purpose, "묻기", (), "안녕하세요", 300)


def test_place_picks_script_by_purpose_and_puts_it_in_the_ref():
    port = PracticeTelephony()
    refs = [port.place(_brief(p, f"c{i}"), NOW) for i, p in enumerate(DEFAULT_SCRIPTS)]
    assert refs == [
        "practice:answer:c0",
        "practice:counter_offer:c1",
        "practice:asks_private:c2",
    ]
    assert port.calls == [("place", "c0"), ("place", "c1"), ("place", "c2")]


def test_queue_overrides_next_places_in_order():
    port = PracticeTelephony()
    port.queue("long_talk", "declines_ai")
    assert port.place(_brief(call_id="a"), NOW) == "practice:long_talk:a"
    assert port.place(_brief(call_id="b"), NOW) == "practice:declines_ai:b"
    assert port.place(_brief(call_id="c"), NOW) == "practice:answer:c"  # 큐가 비면 용건


def test_unknown_script_is_refused():
    with pytest.raises(ValueError):
        PracticeTelephony().queue("shouting")


def test_place_should_fail_raises_and_is_recorded():
    port = PracticeTelephony()
    port.place_should_fail(True)
    with pytest.raises(TelephonyError):
        port.place(_brief(), NOW)
    assert port.calls == [("place", "c1")]
    port.place_should_fail(False)
    assert port.place(_brief(), NOW) == "practice:answer:c1"


def test_events_are_empty_until_scripts_arrive():
    assert PracticeTelephony().events("practice:answer:c1", _brief(), NOW, 0, NOW) == []
