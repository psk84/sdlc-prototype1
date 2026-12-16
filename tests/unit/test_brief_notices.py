"""아침 브리핑 문장과 푸시 글 (KAN-54 spec 6.3·5.3, POL-30·67, W-14, AC25-1·AC25-7)."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta

from app.application import notices
from app.application.briefing_service import BRIEFING_TITLES_MAX, Briefing, BriefingGroup
from app.domain.models import Todo, TodoStatus

TODAY = date(2026, 12, 13)
AT = datetime(2026, 12, 12, 23, 0, tzinfo=UTC)


def todos(*titles: str) -> list[Todo]:
    return [
        Todo(f"t{i}", "alice", title, TodoStatus.OPEN, TODAY, AT + timedelta(seconds=i))
        for i, title in enumerate(titles)
    ]


def group(*titles: str, more: int = 0) -> BriefingGroup:
    return BriefingGroup(count=len(titles) + more, items=todos(*titles), more=more)


def test_ac25_1_spec_example():
    b = Briefing(TODAY, group("세금 신고"), group("보고서", "회의 준비"), 2)
    assert notices.morning_brief(b) == (
        "아침 브리핑: 오늘 할 일 5개\n"
        "기한 지남 1개: 세금 신고\n"
        "오늘 마감 2개: 보고서, 회의 준비\n"
        "남은 일 2개"
    )


def test_empty_groups_keep_their_counts_without_colon():
    b = Briefing(TODAY, group(), group(), 3)
    assert notices.morning_brief(b) == (
        "아침 브리핑: 오늘 할 일 3개\n기한 지남 0개\n오늘 마감 0개\n남은 일 3개"
    )


def test_eleven_titles_show_ten_and_the_rest_as_count():
    titles = [f"일{i}" for i in range(1, BRIEFING_TITLES_MAX + 1)]
    b = Briefing(TODAY, group(*titles, more=1), group("보고서"), 0)
    lines = notices.morning_brief(b).split("\n")
    assert lines[0] == "아침 브리핑: 오늘 할 일 12개"
    assert lines[1] == f"기한 지남 11개: {', '.join(titles)} 외 1개"
    assert lines[2] == "오늘 마감 1개: 보고서"
    assert lines[3] == "남은 일 0개"


def test_ac25_7_brief_push_has_counts_only():
    b = Briefing(TODAY, group("세금 신고"), group("보고서", "회의 준비"), 2)
    push = notices.brief_push(b, "conv-1")
    assert push.kind == "brief"
    assert push.title == "AI 비서 아침 브리핑"
    assert push.body == "오늘 할 일 5개: 기한 지남 1, 오늘 마감 2, 남은 일 2"
    assert push.conversation_id == "conv-1"
    assert push.tag == "brief-2026-12-13"
    raw = push.payload().decode()
    assert set(json.loads(raw)) == {"v", "kind", "title", "body", "conversation_id", "tag"}
    for title in ("세금 신고", "보고서", "회의 준비"):
        assert title not in raw


def test_brief_total():
    assert notices.brief_total(Briefing(TODAY, group("a", more=3), group(), 4)) == 8
