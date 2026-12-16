"""이용 안내의 숫자가 서버 설정 기본값과 같다 (KAN-42 spec 5.2, SQ-1).

이용 안내(`static/messages.js`의 `GUIDE_SECTIONS`)는 정적 문구다. 하루 메시지 한도, 활동 기록
보관 일수, 승인 만료 시간의 기본값을 바꾸면 이 테스트가 실패해 문구도 함께 고치게 한다.
"""

from __future__ import annotations

import re
from pathlib import Path

from app.config import Settings
from app.domain.models import PUSH_MAX_PER_USER

MESSAGES_JS = (
    Path(__file__).resolve().parents[2]
    / "app"
    / "adapters"
    / "inbound"
    / "web"
    / "static"
    / "messages.js"
)


def _guide_block() -> str:
    source = MESSAGES_JS.read_text(encoding="utf-8")
    match = re.search(r"export const GUIDE_SECTIONS = Object\.freeze\(\[(.*?)\]\);", source, re.S)
    assert match, "GUIDE_SECTIONS를 messages.js에서 찾지 못했다"
    return match.group(1)


def test_guide_numbers_match_settings_defaults():
    settings = Settings(_env_file=None)
    block = _guide_block()
    assert f"하루 {settings.daily_message_limit}개" in block
    assert f"{settings.activity_retention_days}일" in block
    assert f"{settings.approval_ttl_hours}시간" in block
    # KAN-54 spec 8.8: 앱 밖 알림 등록 상한
    assert f"브라우저는 {PUSH_MAX_PER_USER}개까지예요." in block


def test_guide_has_no_other_numbers():
    # 숫자가 더 생기면 설정과 대조할 대상인지 정하고 위 테스트에 더한다.
    settings = Settings(_env_file=None)
    expected = {
        str(settings.daily_message_limit),
        str(settings.activity_retention_days),
        str(settings.approval_ttl_hours),
        str(PUSH_MAX_PER_USER),
    }
    assert set(re.findall(r"\d+", _guide_block())) == expected


def test_guide_has_five_sections_in_spec_order():
    titles = re.findall(r'title: "([^"]+)"', _guide_block())
    assert titles == [
        "AI가 하는 일",
        "AI가 하지 않는 일",
        "저장하는 데이터",
        "하루 한도",
        "승인이 필요한 일",
    ]


KAN54_SPEC = MESSAGES_JS.parents[5] / "docs" / "specs" / "KAN-54" / "spec.md"


def _items(block: str, title: str) -> list[str]:
    part = block[block.index(f'title: "{title}"') :]
    part = part[: part.index("],")]
    return re.findall(r'^\s+"([^"]+)",$', part, re.M)


def test_guide_has_brief_and_push_lines_from_spec():
    # KAN-54 spec 8.8: "AI가 하는 일"에 아침 브리핑, "저장하는 데이터"에 앱 밖 알림 한 줄씩
    spec = KAN54_SPEC.read_text(encoding="utf-8")
    brief = (
        "아침 브리핑을 켜면 정한 시각에 오늘 할 일을 대화로 알려 줘요. "
        "할 일 정리는 AI가 아니라 정해진 규칙으로 해요."
    )
    push = (
        "앱 밖 알림을 켜면 그 브라우저의 알림 주소를 저장하고, 끄면 지워요. 브라우저는 5개까지예요."
    )
    for text in (brief, push):
        assert f"`{text}`" in spec
    block = _guide_block()
    assert _items(block, "AI가 하는 일")[-1] == brief
    assert _items(block, "저장하는 데이터")[-1] == push
