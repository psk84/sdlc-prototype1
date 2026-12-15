"""uvicorn 접근 로그에 질의 문자열이 남지 않음 (KAN-47 spec 12장 `since`, POL-17, Review R-2).

배포 이미지(`Dockerfile`)는 uvicorn을 기본 설정으로 띄워 `uvicorn.access` 로거가 요청마다
`클라이언트 - "GET 경로?질의 HTTP/1.1" 상태` 한 줄을 남긴다. 앱 요청 로그(`app.request`)는 경로
틀만 남기지만 이 줄은 질의를 그대로 남겼다. `create_app`이 거르개를 단다.
"""

from __future__ import annotations

import logging

import pytest

from app.adapters.inbound.http.logging import (
    DropQueryString,
    QuietReminderPolls,
    install_access_log_filter,
)

ACCESS_FORMAT = '%s - "%s %s HTTP/%s" %d'  # uvicorn h11_impl·httptools_impl과 같은 인자 5개


def _log_access(path: str) -> None:
    logging.getLogger("uvicorn.access").info(
        ACCESS_FORMAT, "127.0.0.1:5000", "GET", path, "1.1", 200
    )


def test_create_app_drops_since_from_uvicorn_access_log(app, caplog):
    # 준비 바뀜: 성공한 알림 확인 줄은 이제 버려져(KAN-55 spec 5.4) 다른 경로로 같은 검사
    with caplog.at_level(logging.INFO, logger="uvicorn.access"):
        _log_access("/v1/activities?cursor=abc")
    (record,) = [r for r in caplog.records if r.name == "uvicorn.access"]
    assert record.getMessage() == '127.0.0.1:5000 - "GET /v1/activities HTTP/1.1" 200'
    assert "cursor" not in caplog.text and "abc" not in caplog.text


def test_filter_is_added_once_per_process(app):
    install_access_log_filter()  # create_app을 여러 번 불러도(테스트마다) 하나만
    access = logging.getLogger("uvicorn.access")
    assert sum(isinstance(f, DropQueryString) for f in access.filters) == 1
    assert sum(isinstance(f, QuietReminderPolls) for f in access.filters) == 1  # KAN-55


@pytest.mark.parametrize(
    "args",
    [
        ("127.0.0.1:5000", "GET", "/v1/todos", "1.1", 200),  # 질의 없음: 그대로
        ("다른 모양",),  # uvicorn 접근 줄이 아닌 기록: 그대로
    ],
)
def test_other_records_are_unchanged(args):
    record = logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1, "%s", args, None)
    assert DropQueryString().filter(record) is True
    assert record.args == args
