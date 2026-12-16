"""화면의 도구 이름 표가 서버 표와 같다 (KAN-42 spec 5.4, KAN-36 SQ-3).

서버 `app/application/notices.py`의 `TOOL_LABELS`(알림 문구)와 화면 `static/messages.js`의
`TOOL_LABELS`(활동 기록·승인 영역)는 API로 내보내지 않고 두 곳에 같은 표를 둔다. 어긋나면 실패한다.
"""

from __future__ import annotations

import re
from pathlib import Path

from app.application import notices

MESSAGES_JS = (
    Path(__file__).resolve().parents[2]
    / "app"
    / "adapters"
    / "inbound"
    / "web"
    / "static"
    / "messages.js"
)


def js_object(source: str, name: str) -> dict[str, str]:
    """`export const NAME = Object.freeze({ key: "값", ... });`의 키와 문자열 값을 읽는다."""
    match = re.search(rf"export const {name} = Object\.freeze\(\{{(.*?)\}}\);", source, re.S)
    assert match, f"{name} 표를 messages.js에서 찾지 못했다"
    pairs = re.findall(r'^\s*([A-Za-z_][A-Za-z0-9_]*):\s*"([^"]*)",?\s*$', match.group(1), re.M)
    return dict(pairs)


def test_screen_tool_labels_equal_server_tool_labels():
    screen = js_object(MESSAGES_JS.read_text(encoding="utf-8"), "TOOL_LABELS")
    assert screen == notices.TOOL_LABELS


def test_js_object_reader_reads_every_line():
    # 읽기 도우미가 줄을 빠뜨리면 위 대조가 헛돈다. 표의 줄 수와 읽은 개수가 같아야 한다.
    source = MESSAGES_JS.read_text(encoding="utf-8")
    block = re.search(
        r"export const TOOL_LABELS = Object\.freeze\(\{(.*?)\}\);", source, re.S
    ).group(1)
    lines = [line for line in block.splitlines() if line.strip()]
    assert len(js_object(source, "TOOL_LABELS")) == len(lines) == 8  # KAN-56 12b: request_call
