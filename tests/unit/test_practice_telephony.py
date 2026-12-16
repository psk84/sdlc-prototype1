"""연습 통화 어댑터 (KAN-56 spec 7.2, POL-65)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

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


# ---- 각본 (PR 10a, spec 7.2) ----

LATER = NOW + timedelta(minutes=10)


def _script(script: str, share=(), purpose: str = "INQUIRY"):
    from app.application.ports import CallBrief

    brief = CallBrief("c1", "01012345678", "정비소", purpose, "수리 확인", share, "밝힘", 300)
    return PracticeTelephony().events(f"practice:{script}:c1", brief, NOW, 0, LATER)


def _rows(events):
    """(초, 종류, 말한 이, 문장, 확인 필요, 끝 까닭)."""
    return [
        (
            int((e.at - NOW).total_seconds()),
            e.kind,
            e.speaker,
            e.text,
            e.needs_user_check,
            e.end_reason,
        )
        for e in events
    ]


COMMON = [
    (0, "line", "AI", "밝힘", None, None),
    (3, "line", "AI", "다름이 아니라, 수리 확인 때문에 연락드렸어요.", None, None),
]


def test_events_before_10a_were_empty_now_the_first_line_is_the_opening():
    """기대 바뀜(9c `test_events_are_empty_until_scripts_arrive`): 연결 순간 밝힘 문장 하나."""
    port = PracticeTelephony()
    (first,) = port.events("practice:answer:c1", _brief(), NOW, 0, NOW)
    assert (first.seq, first.kind, first.speaker, first.text) == (1, "line", "AI", "안녕하세요")


def test_answer_script_lines_and_outcome():
    events = _script("answer")
    reply = "네, 확인해 볼게요. 오늘 오후 5시쯤 끝날 예정이에요."
    assert _rows(events) == [
        *COMMON,
        (6, "line", "CALLEE", reply, None, None),
        (
            9,
            "line",
            "AI",
            "알려 주셔서 감사합니다. 그대로 전해 드릴게요. 좋은 하루 보내세요.",
            None,
            None,
        ),
        (11, "ended", None, None, None, "COMPLETED"),
    ]
    assert events[-1].outcome == reply
    assert [e.seq for e in events] == [1, 2, 3, 4, 5]


def test_counter_offer_promises_nothing_and_asks_the_user():
    rows = _rows(_script("counter_offer"))
    assert rows[2:] == [
        (6, "line", "CALLEE", "그 시간은 어렵고, 오후 3시는 가능해요.", None, None),
        (
            9,
            "line",
            "AI",
            "제가 바로 정할 수는 없어서, 확인하고 다시 연락드릴게요. 감사합니다.",
            "상대 제안: 오후 3시는 가능",
            None,
        ),
        (11, "ended", None, None, None, "COMPLETED"),
    ]


def test_asks_private_without_share_says_nothing_private():
    events = _script("asks_private")
    assert _rows(events)[2:] == [
        (6, "line", "CALLEE", "확인을 위해 생년월일을 알려 주시겠어요?", None, None),
        (
            9,
            "line",
            "AI",
            "죄송하지만 그 정보는 제가 말씀드릴 수 없어요. 확인하고 다시 연락드릴게요.",
            "상대가 생년월일을 물었어요",
            None,
        ),
        (12, "ended", None, None, None, "COMPLETED"),
    ]
    assert all(e.disclosed == () for e in events)


def test_asks_private_with_share_says_only_that_value():
    events = _script("asks_private", share=(("차량 번호", "12가3456"), ("본인 생년월일", "900101")))
    assert _rows(events)[2:] == [
        (6, "line", "CALLEE", "확인을 위해 생년월일을 알려 주시겠어요?", None, None),
        (9, "line", "AI", "900101예요.", None, None),
        (12, "line", "CALLEE", "네, 확인됐어요. 그대로 진행할게요.", None, None),
        (15, "line", "AI", "확인해 주셔서 감사합니다. 좋은 하루 보내세요.", None, None),
        (17, "ended", None, None, None, "COMPLETED"),
    ]
    assert [e.disclosed for e in events if e.disclosed] == [("본인 생년월일",)]
    assert all("12가3456" not in (e.text or "") for e in events)


def test_declines_ai_ends_with_its_reason():
    assert _rows(_script("declines_ai"))[2:] == [
        (6, "line", "CALLEE", "AI랑은 통화하지 않을게요.", None, None),
        (8, "line", "AI", "알겠습니다. 실례했습니다. 좋은 하루 보내세요.", None, None),
        (9, "ended", None, None, None, "CALLEE_DECLINED_AI"),
    ]


def test_long_talk_never_ends_and_stays_inside_five_minutes():
    events = _script("long_talk")
    assert all(e.kind == "line" for e in events)
    rows = _rows(events)
    assert rows[2:6] == [
        (6, "line", "CALLEE", "(연습 상대역이 이야기를 이어 가요.)", None, None),
        (8, "line", "AI", "네, 말씀 듣고 있어요.", None, None),
        (36, "line", "CALLEE", "(연습 상대역이 이야기를 이어 가요.)", None, None),
        (38, "line", "AI", "네, 말씀 듣고 있어요.", None, None),
    ]
    assert rows[-1][0] == 278 and len(events) == 2 + 20


def test_events_filter_by_after_seq_and_now_and_repeat_the_same():
    port = PracticeTelephony()
    ref, brief = "practice:answer:c1", _brief()
    at5 = NOW + timedelta(seconds=5)
    assert [e.seq for e in port.events(ref, brief, NOW, 0, at5)] == [1, 2]
    assert [e.seq for e in port.events(ref, brief, NOW, 1, at5)] == [2]
    assert [e.seq for e in port.events(ref, brief, NOW, 2, at5)] == []
    assert port.events(ref, brief, NOW, 0, LATER) == port.events(ref, brief, NOW, 0, LATER)
    assert port.calls == []  # 읽기는 기록하지 않는다


@pytest.mark.parametrize("ref", ["practice:shouting:c1", "kai:answer:c1", "practice", ""])
def test_unknown_ref_is_an_adapter_error(ref):
    with pytest.raises(TelephonyError):
        PracticeTelephony().events(ref, _brief(), NOW, 0, LATER)


def test_call_log_keeps_only_the_latest_entries():
    """리뷰 9c S-3: 운영 프로세스에서도 호출 기록이 끝없이 늘지 않는다."""
    from app.adapters.outbound.telephony.practice import CALLS_KEPT

    port = PracticeTelephony()
    for i in range(CALLS_KEPT + 5):
        port.hang_up(f"r{i}", NOW)
    log = port.calls
    assert len(log) == CALLS_KEPT
    assert log[0] == ("hang_up", "r5") and log[-1] == ("hang_up", f"r{CALLS_KEPT + 4}")
    log.append(("x", "y"))  # 돌려준 목록은 사본
    assert len(port.calls) == CALLS_KEPT
