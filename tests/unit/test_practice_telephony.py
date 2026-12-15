"""연습 통화 어댑터 (KAN-56 spec 7.2, POL-65)."""

from __future__ import annotations

from datetime import UTC, datetime

from app.adapters.outbound.telephony.practice import PracticeTelephony

NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)


def test_practice_costs_nothing_and_controls_do_nothing_but_record():
    port = PracticeTelephony()
    assert port.mode == "PRACTICE"
    assert [port.estimate_cost_won(m) for m in (1, 3, 5)] == [0, 0, 0]
    port.hang_up("practice:answer:c1", NOW)
    port.take_over("practice:answer:c1", NOW)
    assert port.calls == [("hang_up", "practice:answer:c1"), ("take_over", "practice:answer:c1")]
