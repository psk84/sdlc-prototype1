"""통화 화면 문구가 서버 표·spec과 같다 (KAN-56 spec 9.1, 9.8, 16.1).

화면 `static/messages.js`의 통화 표는 API로 내보내지 않고 서버 `app/application/notices.py`와
두 곳에 둔다.
"""

from __future__ import annotations

import re

from app.application import notices
from tests.unit.test_tool_labels import MESSAGES_JS, js_object

SPEC = MESSAGES_JS.parents[5] / "docs" / "specs" / "KAN-56" / "spec.md"


def _js() -> str:
    return MESSAGES_JS.read_text(encoding="utf-8")


def _spec_section(start: str, end: str) -> str:
    text = SPEC.read_text(encoding="utf-8")
    return text[text.index(start) : text.index(end)]


def test_screen_call_purposes_equal_server_names():
    assert js_object(_js(), "CALL_PURPOSES") == notices.CALL_PURPOSE_NAMES


def test_call_card_fields_follow_spec_9_1_order():
    section = _spec_section("### 9.1 ", "### 9.2 ")
    spec_fields = re.findall(
        r"([^,:\s(]+[^,:(]*?)\(`(\w+)`", section.split("dl.call-card")[1].split("\n")[0]
    )
    js = _js()
    block = re.search(r"fields: Object\.freeze\(\[(.*?)\]\)", js, re.S).group(1)
    screen = re.findall(r'\["(\w+)", "([^"]+)"\]', block)
    assert [(key, name) for key, name in screen] == [
        (key, name.strip()) for name, key in spec_fields
    ]
    assert len(screen) == 7


def test_call_card_sentences_are_spec_sentences():
    section = _spec_section("### 9.1 ", "### 9.2 ")
    js = _js()
    for sentence in ("연습 통화", "비워 둠 (고객님으로 불러요)", "없음"):
        assert f'"{sentence}"' in js
        assert sentence in section
    assert "약 3분 · 0원" in section
    assert '`약 ${minutes}분 · ${won.toLocaleString("ko-KR")}원`' in js


def test_screen_end_reasons_equal_server_end_results():
    # spec 9.8 끝: notices.py와 messages.js의 끝난 까닭 표는 같은 문장 (16.1)
    assert js_object(_js(), "CALL_END_REASONS") == notices.CALL_END_RESULTS
    assert len(notices.CALL_END_RESULTS) == 9


def test_call_window_status_texts_are_spec_9_4_table():
    section = _spec_section("### 9.4 ", "### 9.5 ")
    spec = dict(re.findall(r'^\| `(\w+)` \| "([^"]+)"', section, re.M))
    assert spec.pop("ENDED") == "끝남 · {끝난 까닭 문구}"
    assert js_object(_js(), "CALL_STATUSES") == spec
    assert "ended: (reason) => `끝남 · ${reason}`" in _js()


def test_call_speakers_and_window_texts_are_spec_sentences():
    section = _spec_section("### 9.8 ", "### 9.9 ")
    speakers = dict(re.findall(r'`(AI|CALLEE|SYSTEM)` "([^"]+)"', section))
    assert js_object(_js(), "CALL_SPEAKERS") == speakers
    window = _spec_section("### 9.2 ", "### 9.3 ")
    js = _js()
    for sentence in ("연습 통화 · 실제로 전화가 걸리지 않아요", "끊기", "내가 받기", "닫기"):
        assert f'"{sentence}"' in js
        assert f'"{sentence}"' in window
    assert '"{상대 이름}에게 거는 통화"' in window
    assert "title: (callee) => `${callee}에게 거는 통화`" in js


def test_call_record_texts_are_spec_9_3_sentences():
    # 12b: 통화 기록 칸과 한 건 창의 문구는 spec 9.3 문장 그대로
    section = _spec_section("### 9.3 ", "### 9.4 ")
    block = re.search(r"export const CALL_RECORD_TEXTS = Object\.freeze\(\{(.*?)\}\);", _js(), re.S)
    assert block, "CALL_RECORD_TEXTS를 messages.js에서 찾지 못했다"
    texts = dict(re.findall(r'^\s+(\w+): "([^"]+)",$', block.group(1), re.M))
    assert texts == {
        "title": "통화 기록",
        "help": (
            "연습 통화 기록이에요. 받아쓰기와 요약은 통화가 끝나고 30일 뒤 지워져요. "
            "녹음은 하지 않아요."
        ),
        "empty": "아직 건 통화가 없어요.",
        "more": "더 보기",
        "deleted": "받아쓰기와 요약은 30일이 지나 지웠어요.",
        "close": "닫기",
        "closeLabel": "통화 기록 닫기",
    }
    for key, text in texts.items():
        if key != "close":
            assert f'"{text}"' in section, key
    assert '"{상대 이름} 통화"' in section
    assert "dialogTitle: (callee) => `${callee} 통화`" in block.group(1)
    assert '"{상대 이름} · {용건 이름} · {상태 문구}"' in section
    assert "row: (callee, purpose, status) => `${callee} · ${purpose} · ${status}`" in block.group(
        1
    )
