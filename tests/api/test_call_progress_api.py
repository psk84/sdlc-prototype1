"""승인부터 끝까지 연습 통화 (KAN-56 PR 10a, spec 6.2의 5, 6.3, 6.4, 통화 작업 lifespan).

통화 기록 API(`GET /v1/calls/{id}`)는 10b라 줄은 저장소로 읽는다.
"""

from __future__ import annotations

import threading
import time

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.domain.models import CallEndReason, CallStatus
from app.main import create_app
from tests.api.call_helpers import (
    ask_call,
    call_rows,
    decide,
    new_conversation,
    notices_of,
    only_approval_id,
    settings_on,
)

OPENING = "안녕하세요, 고객님을 대신해 전화드린 AI 비서예요."
SUMMARY = (
    "[연습 통화] 정비소 · 문의\n결과: 통화를 마쳤어요.\n"
    "상대 답: 네, 확인해 볼게요. 오늘 오후 5시쯤 끝날 예정이에요.\n사용자 확인 필요: 없음"
)


@pytest.fixture
def settings() -> Settings:
    return settings_on()


def _lines(container, call_id: str) -> list[tuple[int, str, str]]:
    with container.uow_factory() as uow:
        return [(ln.seq, ln.speaker.value, ln.text) for ln in uow.calls.lines(call_id, 0)]


def _approve(client, fake_llm) -> str:
    cid = new_conversation(client)
    ask_call(client, fake_llm, cid)
    resp = decide(client, only_approval_id(client), "ONCE")
    assert resp.status_code == 200, resp.text
    assert resp.json()["approval"]["call"]["status"] == "IN_PROGRESS"
    return cid


def test_approved_call_opens_with_disclosure_and_ends_with_one_summary(
    client, fake_llm, container, clock
):
    cid = _approve(client, fake_llm)
    (call,) = call_rows(container)
    assert _lines(container, call.id) == [(1, "AI", OPENING)]  # 상대 줄보다 먼저 (POL-57)

    clock.advance(seconds=11)
    container.calls.run_due()
    (call,) = call_rows(container)
    assert (call.status, call.end_reason) == ("ENDED", "COMPLETED")
    speakers = [who for _, who, _ in _lines(container, call.id)]
    assert speakers == ["AI", "AI", "CALLEE", "AI"]
    assert notices_of(client, cid) == ["연습 통화를 걸었어요: 정비소", SUMMARY]

    clock.advance(seconds=60)
    container.calls.run_due()
    assert notices_of(client, cid) == ["연습 통화를 걸었어요: 정비소", SUMMARY]  # 한 번만


def test_ended_call_frees_the_one_call_rule(client, fake_llm, container, clock):
    _approve(client, fake_llm)
    clock.advance(seconds=11)
    container.calls.run_due()
    cid = new_conversation(client)
    ask_call(client, fake_llm, cid, callee_name="세탁소")
    resp = decide(client, only_approval_id(client), "ONCE")
    assert resp.json()["approval"]["result_code"] == "OK"
    assert sorted(c.status for c in call_rows(container)) == ["ENDED", "IN_PROGRESS"]


def _job_threads() -> list[threading.Thread]:
    # 통화 작업은 리마인더와 다른 스레드 이름 (G2 G-8 리드 결정)
    return [t for t in threading.enumerate() if t.name == "call-job" and t.is_alive()]


def _app(tmp_path, clock, fake_llm, tick: float):
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path}/app.db",
        llm_provider="fake",
        calling_enabled=True,
        call_tick_seconds=tick,
    )
    return create_app(settings=settings, llm=fake_llm, clock=clock)


def test_call_job_runs_with_the_app_and_ends_the_call(tmp_path, clock, fake_llm):
    app = _app(tmp_path, clock, fake_llm, tick=0.02)
    container = app.state.container
    with TestClient(app) as client:
        assert len(_job_threads()) == 1  # 리마인더 작업은 테스트 환경에서 꺼져 있다
        _approve(client, fake_llm)
        clock.advance(seconds=11)
        deadline = time.monotonic() + 3
        while call_rows(container)[0].status != "ENDED" and time.monotonic() < deadline:
            time.sleep(0.02)
        (call,) = call_rows(container)
        assert (call.status, call.end_reason) == ("ENDED", CallEndReason.COMPLETED.value)
    assert _job_threads() == []


def test_zero_tick_starts_no_call_job(tmp_path, clock, fake_llm):
    app = _app(tmp_path, clock, fake_llm, tick=0)
    with TestClient(app) as client:
        assert _job_threads() == []
        _approve(client, fake_llm)
        clock.advance(seconds=11)
        time.sleep(0.05)
        (call,) = call_rows(app.state.container)
        assert call.status == CallStatus.IN_PROGRESS.value
