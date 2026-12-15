"""KAN-55 PR 3 인수 테스트 (QA): `AC26-5` 알림 확인 요청 로그 줄이기.

AC26-5 (docs/planning/01-requirements.md S26): Given 화면이 열린 채 알림 목록을 10초마다 확인함,
When 서버 요청 로그를 보면, Then 성공한 알림 확인 요청이 한 줄씩 쌓이지 않는다
(KAN-48 spec 20.2). 실패한 확인은 그대로 남는다.

기대값은 KAN-55 spec 5.4(앱 요청 로그 `app.request` 성공 `GET /v1/reminders`는 DEBUG, 그 밖 INFO;
uvicorn 접근 로그 `uvicorn.access`는 GET·경로가 `/v1/reminders`로 끝남·`200 <= 상태 < 400`인 줄을
버림, `ROOT_PATH` 앞붙이, 기록 인자 꼴이 다르면 통과), 12장, 14장(운영 INFO, DEBUG로 올리면
`app.request` 줄은 다시 보이고 접근 로그는 계속 버림), W-3·W-4, POL-17(검색어·제목 없음),
KAN-47 spec 5.3·5.5(`since` 형식 오류 400, 사용자 없음 401)에서 가져온다.
접근 로그는 실제 uvicorn 서버(`create_app`으로 만든 앱, 하네스 fixture `app`)를 띄워 확인한다.
애플리케이션 코드와 Dev의 테스트(`test_ac26_reminder_poll_log.py`, `test_access_log_query.py`)는
읽지 않았다.
"""

from __future__ import annotations

import logging
import socket
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager

import httpx
import pytest
import uvicorn

from app.config import Settings
from app.main import create_app
from tests.acceptance.helpers import h

SINCE = "2026-12-12T02:59:00Z"
SINCE_ENC = "2026-12-12T02%3A59%3A00Z"
TITLES = ("비밀 병원 예약", "월세 이체")
POLLS = 10  # AC: 10초마다 확인 → 10번


def poll_lines(records: list[logging.LogRecord], logger: str, level: int | None = None):
    return [
        r
        for r in records
        if r.name == logger
        and "/v1/reminders" in r.getMessage()
        and (level is None or r.levelno == level)
    ]


def seed_reminders(container) -> None:
    """CLAUDE.md "알림 있는 할 일 직접 넣기": 제목이 로그에 새면 안 되는 알림 둘."""
    with container.uow_factory(write=True) as uow:
        for i, title in enumerate(TITLES):
            container.todo_service.add(
                uow, "alice", title, None, remind_at=f"2026-12-20T{9 + i:02d}:00:00+09:00"
            )
        uow.commit()


def assert_no_secrets(records: list[logging.LogRecord]) -> None:
    """POL-17: 검색어 값과 할 일 제목은 어느 로그에도 없다."""
    for r in records:
        if r.name.startswith(("httpx", "httpcore")):
            continue  # 테스트 쪽 HTTP 클라이언트의 로그(서버 로그가 아님)
        msg = r.getMessage()
        for bad in (SINCE, SINCE_ENC, "02:59", "02%3A59", *TITLES):
            assert bad not in msg, (r.name, msg)


# ---------------------------------------------------------------- app.request (TestClient)


def test_ac26_5_ten_successful_polls_leave_no_info_request_lines(client, container, caplog):
    """5.4 표 1행: 성공한 `GET /v1/reminders` 10번 → `app.request` INFO 0줄.
    W-4: 버리지 않고 DEBUG로 남는다(10줄, 검색어·제목 없음)."""
    seed_reminders(container)
    caplog.set_level(logging.DEBUG, logger="app.request")
    for i in range(POLLS):
        url = "/v1/reminders" if i == 0 else f"/v1/reminders?since={SINCE_ENC}"
        resp = client.get(url, headers=h("alice"))
        assert resp.status_code == 200, resp.text
        assert len(resp.json()["upcoming"]) == 2

    assert poll_lines(caplog.records, "app.request", logging.INFO) == []
    assert len(poll_lines(caplog.records, "app.request", logging.DEBUG)) == POLLS
    assert_no_secrets(caplog.records)


def test_ac26_5_failed_polls_stay_info(client, container, caplog):
    """5.4 "실패(4xx·5xx)는 그대로 INFO": `since` 형식 오류 400, 사용자 없음 401.
    검색어 값은 실패 줄에도 없다(POL-17)."""
    seed_reminders(container)
    caplog.set_level(logging.DEBUG, logger="app.request")
    bad = client.get("/v1/reminders?since=2026-12-12T02%3A59%3A00", headers=h("alice"))
    assert bad.status_code == 400, bad.text
    assert bad.json()["error"]["code"] == "INVALID_REQUEST"
    anon = client.get(f"/v1/reminders?since={SINCE_ENC}")
    assert anon.status_code == 401, anon.text

    info = poll_lines(caplog.records, "app.request", logging.INFO)
    assert len(info) == 2, [r.getMessage() for r in info]
    assert any("400" in r.getMessage() for r in info)
    assert any("401" in r.getMessage() for r in info)
    assert_no_secrets(caplog.records)


def test_ac26_5_other_reads_keep_info_request_lines(client, container, caplog):
    """W-3: 다른 경로(할 일 목록, 활동 기록, 알림 한 건 수정)는 INFO 그대로."""
    seed_reminders(container)
    caplog.set_level(logging.INFO, logger="app.request")
    for path in ("/v1/todos", "/v1/activities", "/v1/approvals"):
        assert client.get(path, headers=h("alice")).status_code == 200
    msgs = [r.getMessage() for r in caplog.records if r.name == "app.request"]
    for path in ("/v1/todos", "/v1/activities", "/v1/approvals"):
        assert sum(1 for m in msgs if path in m) == 1, (path, msgs)


# ---------------------------------------------------------------- uvicorn.access (실제 서버)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextmanager
def serve(app, root_path: str = "") -> Iterator[str]:
    """`create_app`으로 만든 앱을 실제 uvicorn으로 띄운다. 접근 로그는 켜고 로그 설정은 건드리지
    않는다(caplog가 받는다)."""
    port = free_port()
    config = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=port,
        log_config=None,
        access_log=True,
        lifespan="on",
        root_path=root_path,
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        assert time.monotonic() < deadline, "uvicorn이 뜨지 않았다"
        time.sleep(0.02)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(10)


@pytest.fixture(autouse=True)
def access_logger_reaches_caplog(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """앞서 돈 다른 테스트가 uvicorn 기본 로그 설정(`dictConfig`, 예: `log_level="warning"`)으로
    `uvicorn.access`의 수준을 올리거나 전파를 막아 두었을 수 있다(`test_ac23_deploy_check.py`).
    이 파일의 검사는 caplog(루트 처리기)가 그 로거의 INFO 기록을 받아야 뜻이 있다."""
    logger = logging.getLogger("uvicorn.access")
    monkeypatch.setattr(logger, "propagate", True)
    monkeypatch.setattr(logger, "disabled", False)
    caplog.set_level(logging.INFO, logger="uvicorn.access")


def access_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == "uvicorn.access"]


@pytest.fixture
def settings(tmp_path) -> Settings:
    """서버 스레드와 요청 스레드가 함께 쓰므로 파일 SQLite(CLAUDE.md "파일 SQLite")."""
    return Settings(
        _env_file=None, database_url=f"sqlite:///{tmp_path}/app.db", llm_provider="fake"
    )


def test_ac26_5_uvicorn_access_log_drops_successful_polls_and_keeps_failures(
    app, container, caplog
):
    """5.4 표 2행: 실제 uvicorn에서 성공한 폴링 10번은 접근 로그에 0줄, 400·401은 남고(검색어
    없이), 다른 경로(`GET /v1/todos`)는 남는다. 어느 로그에도 제목·검색어 값 없음."""
    seed_reminders(container)
    caplog.set_level(logging.INFO)
    with serve(app) as base, httpx.Client(base_url=base, timeout=10) as http:
        for _ in range(POLLS):
            r = http.get(f"/v1/reminders?since={SINCE_ENC}", headers=h("alice"))
            assert r.status_code == 200, r.text
        assert http.get("/v1/reminders?since=nope", headers=h("alice")).status_code == 400
        assert http.get(f"/v1/reminders?since={SINCE_ENC}").status_code == 401
        assert http.get("/v1/todos", headers=h("alice")).status_code == 200

    lines = access_lines(caplog)
    reminder_lines = [m for m in lines if "/v1/reminders" in m]
    assert len(reminder_lines) == 2, lines
    assert any(" 400" in m for m in reminder_lines), reminder_lines
    assert any(" 401" in m for m in reminder_lines), reminder_lines
    assert all("since" not in m and "nope" not in m for m in reminder_lines), reminder_lines
    assert sum(1 for m in lines if "/v1/todos" in m) == 1, lines
    assert_no_secrets(caplog.records)


def test_ac26_5_access_log_still_drops_polls_at_debug_level(app, container, caplog):
    """14장: 장애 조사로 DEBUG로 올려도 uvicorn 접근 로그는 계속 버린다. `app.request`는 DEBUG
    줄로 보이고 검색어·제목은 없다."""
    seed_reminders(container)
    caplog.set_level(logging.DEBUG)
    caplog.set_level(logging.DEBUG, logger="app.request")
    with serve(app) as base, httpx.Client(base_url=base, timeout=10) as http:
        for _ in range(3):
            assert (
                http.get(f"/v1/reminders?since={SINCE_ENC}", headers=h("alice")).status_code == 200
            )
        assert http.get("/v1/todos", headers=h("alice")).status_code == 200

    assert sum(1 for m in access_lines(caplog) if "/v1/todos" in m) == 1  # 접근 로그는 잡힌다
    assert [m for m in access_lines(caplog) if "/v1/reminders" in m] == []
    assert len(poll_lines(caplog.records, "app.request", logging.DEBUG)) == 3
    assert poll_lines(caplog.records, "app.request", logging.INFO) == []
    assert_no_secrets(caplog.records)


def test_ac26_5_access_log_drops_polls_behind_root_path(
    container, caplog, tmp_path, fake_llm, clock
):
    """5.4 "끝나는가로 보는 이유: ROOT_PATH가 있으면 접근 로그 경로 앞에 붙는다". uvicorn
    `root_path`(앞단이 앞붙이를 떼고 넘기는 배포)인 실제 서버에서도 성공한 폴링은 버리고 실패는
    남긴다."""
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path}/root.db",
        llm_provider="fake",
    )
    application = create_app(settings=settings, llm=fake_llm, clock=clock)
    caplog.set_level(logging.INFO)
    try:
        with (
            serve(application, root_path="/assistant") as base,
            httpx.Client(base_url=base, timeout=10) as http,
        ):
            ok = [http.get("/v1/reminders", headers=h("alice")) for _ in range(3)]
            assert [r.status_code for r in ok] == [200, 200, 200], [r.text for r in ok]
            assert http.get("/v1/reminders").status_code == 401
    finally:
        application.state.container.engine.dispose()

    reminder_lines = [m for m in access_lines(caplog) if "/v1/reminders" in m]
    assert len(reminder_lines) == 1 and " 401" in reminder_lines[0], reminder_lines
    assert "/assistant/v1/reminders" in reminder_lines[0], reminder_lines  # 앞붙이가 실제로 붙음


# ---------------------------------------------------------------- uvicorn.access (기록 꼴)


@pytest.mark.parametrize(
    ("method", "path", "status", "kept"),
    [
        ("GET", "/v1/reminders", 200, False),
        ("GET", "/v1/reminders?since=2026-12-12T02:59:00Z", 304, False),
        ("GET", "/assistant/v1/reminders?since=x", 200, False),
        ("GET", "/v1/reminders", 400, True),
        ("GET", "/v1/reminders", 401, True),
        ("GET", "/v1/reminders", 500, True),
        ("POST", "/v1/reminders", 200, True),
        ("GET", "/v1/todos", 200, True),
        ("GET", "/v1/reminders/other", 200, True),
    ],
)
def test_ac26_5_access_filter_rules_on_uvicorn_records(app, caplog, method, path, status, kept):
    """5.4 표 2행 조건을 uvicorn 접근 기록 꼴(5개 인자)로 하나씩: GET이고 경로(검색어 뺀 것)가
    `/v1/reminders`로 끝나고 `200 <= 상태 < 400`일 때만 버린다. 남는 줄에 검색어 값은 없다."""
    caplog.set_level(logging.INFO, logger="uvicorn.access")
    logging.getLogger("uvicorn.access").info(
        '%s - "%s %s HTTP/%s" %d', "127.0.0.1:5000", method, path, "1.1", status
    )
    lines = access_lines(caplog)
    assert len(lines) == (1 if kept else 0), lines
    assert all("2026-12-12T02:59:00Z" not in m and "since=x" not in m for m in lines), lines


@pytest.mark.parametrize(
    "args",
    [(), ("127.0.0.1:5000", "GET", "/v1/reminders"), {"path": "/v1/reminders"}],
    ids=["none", "three", "dict"],
)
def test_ac26_5_unexpected_access_record_args_pass_through(app, caplog, args):
    """5.4 "기록 인자 꼴(5개 튜플)이 다르면 지우지 않고 통과시킨다"."""
    caplog.set_level(logging.INFO, logger="uvicorn.access")
    logger = logging.getLogger("uvicorn.access")
    record = logger.makeRecord(
        "uvicorn.access", logging.INFO, __file__, 0, "GET /v1/reminders 200 %s", (), None
    )
    record.args = args
    record.msg = "%s %s %s" if len(args) == 3 else "GET /v1/reminders 200"
    logger.handle(record)
    assert len([r for r in caplog.records if r.name == "uvicorn.access"]) == 1
