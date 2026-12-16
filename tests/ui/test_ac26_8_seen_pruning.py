"""AC26-8 본 알림 모음 정리 (KAN-55 spec 6.2·6.4, KAN-48 6b-2 리뷰 R-2). Dev, CI `ui`.

KAN-54 PR 11b에서 구현한다(KAN-54 spec 8.11). 화면을 오래 열어 두어도 같은 알림을 두 번
세지 않는다. 모음 크기는 단위 테스트(`tests/unit/test_web_seen.py`)가 맡고, 화면에 시험용 고리를
두지 않는다.

브라우저 시계는 멈춰 두고(`pause_page_clock`) `next_poll`로 폴링 한 회차씩 돌린다. 서버 시계도
회차마다 10초씩 옮겨 실제처럼 흐르게 하고, 확인 작업은 테스트가 회차마다 직접 부른다.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from tests.ui.ac6_helpers import open_with_stored_id
from tests.ui.kan48_6b_helpers import (
    ReminderRequests,
    next_poll,
    pause_page_clock,
    recent_rows,
    records_badge,
    seed_reminder,
    send_due,
    wait_settled,
)

pytestmark = pytest.mark.ui

POLLS = 40


def test_ac26_8_long_session_counts_each_reminder_once(page: Page, live_server):
    pause_page_clock(page)
    reqs = ReminderRequests(page)
    for title, at in (("하나", "12:01"), ("둘", "12:03"), ("셋", "12:05")):
        seed_reminder(live_server, title, f"2026-12-12T{at}:00+09:00")
    open_with_stored_id(page, live_server.url)
    wait_settled(page, reqs, 1)

    sent = []
    # 서버 시간 약 400초: 세 알림이 시간차로 나가고, 정리 기준(120초)을 여러 번 넘긴다
    for _ in range(POLLS):
        live_server.clock.advance(seconds=10)
        sent.append(send_due(live_server).sent)
        next_poll(page, reqs)
        if sum(sent) > 0:
            expect(records_badge(page)).to_have_text(str(sum(sent)))
    assert sum(sent) == 3
    assert len([n for n in sent if n]) == 3  # 서로 다른 회차에 하나씩

    expect(records_badge(page)).to_have_text("3")
    expect(recent_rows(page)).to_have_count(3)
    expect(recent_rows(page).locator(".reminder-title")).to_have_text(["셋", "둘", "하나"])
