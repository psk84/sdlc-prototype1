"""알림 확인 폴링 요청 로그 줄이기 (KAN-55 spec 5.4, `AC26-5`, W-3·W-4).

성공한 `GET /v1/reminders`는 앱 요청 로그(`app.request`)를 DEBUG로 내리고 uvicorn 접근 로그
(`uvicorn.access`)에서 버린다. 실패한 확인과 다른 경로는 이전처럼 INFO로 남는다.
"""

from __future__ import annotations

import logging

import pytest

from app.adapters.inbound.http.logging import QuietReminderPolls
from tests.conftest import headers

ACCESS_FORMAT = '%s - "%s %s HTTP/%s" %d'  # uvicorn h11_impl·httptools_impl과 같은 인자 5개
SINCE = "?since=2026-12-12T00:00:00Z"


def _access(path: str, status: int, method: str = "GET") -> None:
    logging.getLogger("uvicorn.access").info(
        ACCESS_FORMAT, "127.0.0.1:5000", method, path, "1.1", status
    )


@pytest.fixture(autouse=True)
def _access_at_info(caplog):
    """다른 테스트의 uvicorn 서버가 접근 로그 수준을 WARNING으로 바꿔 둘 수 있다 (운영은 INFO)."""
    caplog.set_level(logging.INFO, logger="uvicorn.access")


def _lines(caplog, name: str, level: int = logging.INFO) -> list[logging.LogRecord]:
    return [r for r in caplog.records if r.name == name and r.levelno == level]


def test_ac26_5_successful_polls_leave_no_info_lines(app, client, caplog):
    caplog.set_level(logging.DEBUG)
    caplog.set_level(logging.DEBUG, logger="app.request")  # 운영은 INFO라 DEBUG 줄이 안 나간다
    for _ in range(10):
        r = client.get(f"/v1/reminders{SINCE}", headers=headers())
        assert r.status_code == 200
        _access(f"/v1/reminders{SINCE}", r.status_code)
    assert _lines(caplog, "app.request") == []
    debug = _lines(caplog, "app.request", logging.DEBUG)
    assert len(debug) == 10  # 수준만 내렸다: 장애 조사 때 DEBUG로 올리면 보인다
    assert "path=/v1/reminders status=200" in debug[0].getMessage()
    assert [r for r in caplog.records if r.name == "uvicorn.access"] == []


@pytest.mark.parametrize(
    ("query", "hdrs", "status"),
    [("?since=bad-since-value", headers(), 400), ("", {}, 401)],
    ids=["bad-since", "no-user"],
)
def test_ac26_5_failed_poll_is_logged(app, client, caplog, query, hdrs, status):
    caplog.set_level(logging.DEBUG)
    r = client.get(f"/v1/reminders{query}", headers=hdrs)
    assert r.status_code == status
    _access(f"/v1/reminders{query}", r.status_code)
    (line,) = _lines(caplog, "app.request")
    assert f"path=/v1/reminders status={status}" in line.getMessage()
    (access,) = [r for r in caplog.records if r.name == "uvicorn.access"]
    assert access.getMessage() == f'127.0.0.1:5000 - "GET /v1/reminders HTTP/1.1" {status}'


def test_ac26_5_other_paths_unchanged(app, client, caplog):
    caplog.set_level(logging.INFO)
    assert client.get("/v1/todos", headers=headers()).status_code == 200
    _access("/v1/todos", 200)
    _access("/v1/reminders", 200, method="POST")  # GET만 버린다
    (line,) = _lines(caplog, "app.request")
    assert "path=/v1/todos status=200" in line.getMessage()
    assert len([r for r in caplog.records if r.name == "uvicorn.access"]) == 2


def test_ac26_5_root_path_prefix(app, caplog):
    caplog.set_level(logging.INFO)
    _access("/assistant/v1/reminders?since=2026-12-12T00:00:00Z", 200)
    _access("/assistant/v1/reminders", 304)
    _access("/assistant/v1/reminders", 500)
    (kept,) = [r for r in caplog.records if r.name == "uvicorn.access"]
    assert kept.getMessage().endswith('"GET /assistant/v1/reminders HTTP/1.1" 500')


@pytest.mark.parametrize(
    "args",
    [
        ("다른 모양",),
        ("127.0.0.1:5000", "GET", "/v1/reminders", "1.1", "200"),  # 상태가 정수가 아님
        ("127.0.0.1:5000", None, "/v1/reminders", "1.1", 200),
    ],
)
def test_ac26_5_unexpected_record_args_pass(args):
    record = logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1, "%s", args, None)
    assert QuietReminderPolls().filter(record) is True
    assert record.args == args
