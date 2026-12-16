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
