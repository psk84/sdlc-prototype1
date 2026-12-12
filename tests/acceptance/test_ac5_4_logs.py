"""S5 AC5-4: 어떤 요청이든 서버 로그에 메시지 본문과 할 일 제목이 없다 (POL-17, spec 11장).

LOG_LEVEL=DEBUG(spec 9장 환경 변수)로 앱을 띄우고, 루트 로거를 DEBUG로 caplog에 모은다.
표준 출력·에러로 직접 쓰는 로그도 capfd로 함께 본다.
"""

from __future__ import annotations

import logging

import pytest

from app.adapters.outbound.llm.fake import FakeStep
from app.config import Settings
from tests.acceptance.helpers import (
    create_conversation,
    h,
    send,
    tool_call,
    tool_response,
    tool_results,
)

SECRET_MESSAGE = "비밀메시지-7f3a9c 내일까지 견적서 보내기 추가해줘"
SECRET_TODO = "비밀할일-b81e42 견적서 보내기"
SECRET_FAILED = "실패요청본문-4d2c11"
SECRET_INVALID = "검증실패본문-9e0f77"
# Review R-3: POL-17은 ID·글자 수·소요 시간·결과 코드만 허용하므로 대화 제목도 남기지 않는다
SECRET_TITLE = "비밀제목-3c5d70 견적 협의"
SECRETS = [
    SECRET_TITLE,
    SECRET_MESSAGE,
    "비밀메시지-7f3a9c",
    SECRET_TODO,
    "비밀할일-b81e42",
    SECRET_FAILED,
    SECRET_INVALID,
]


@pytest.fixture
def settings(monkeypatch) -> Settings:
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    return Settings(_env_file=None, database_url="sqlite://", llm_provider="fake")


def _record_text(record: logging.LogRecord) -> str:
    parts = [record.getMessage(), repr(record.args), record.exc_text or ""]
    if record.exc_info:
        parts.append(logging.Formatter().formatException(record.exc_info))
    parts.extend(repr(v) for v in record.__dict__.values())
    return "\n".join(parts)


def test_ac5_4_logs_never_contain_message_content_or_todo_titles(client, fake_llm, caplog, capfd):
    caplog.set_level(logging.DEBUG)  # 루트 로거

    # 전체 흐름: 대화 생성 → 도구로 할 일 추가 → 목록 도구 → 완료 도구 → 이력·할 일 조회
    conv_id = create_conversation(client, title=SECRET_TITLE)
    add = tool_call("add_todo", title=SECRET_TODO, due_date="2026-12-13")
    fake_llm.queue(tool_response(add), f"{SECRET_TODO}을 추가했어요.")
    assert send(client, conv_id, SECRET_MESSAGE).status_code == 201
    todo_id = tool_results(fake_llm, -1)[add.id]["todo"]["id"]

    fake_llm.queue(tool_response(tool_call("list_todos", status="OPEN")), "목록이에요.")
    assert send(client, conv_id, f"{SECRET_MESSAGE} 목록").status_code == 201
    fake_llm.queue(tool_response(tool_call("complete_todo", todo_id=todo_id)), "완료했어요.")
    assert send(client, conv_id, f"{SECRET_MESSAGE} 완료").status_code == 201

    # 실패 경로: LLM 실패(503), 검증 실패(400), 다른 사용자 대화(404)
    fake_llm.queue(tool_response(tool_call("add_todo", title=SECRET_TODO)))
    fake_llm.extend([FakeStep(error=TimeoutError("upstream timeout"))])
    assert send(client, conv_id, SECRET_FAILED).status_code == 503
    assert send(client, conv_id, SECRET_INVALID + "가" * 4001).status_code == 400
    assert send(client, conv_id, SECRET_MESSAGE, user="bob").status_code == 404

    assert client.get(f"/v1/conversations/{conv_id}/messages", headers=h()).status_code == 200
    assert client.get("/v1/todos", headers=h()).status_code == 200
    assert client.get("/v1/conversations", headers=h()).status_code == 200

    records = caplog.records
    # 로그가 실제로 모였는지 확인 (spec 11장: 요청마다 한 줄)
    assert any("/v1/" in _record_text(r) for r in records), "요청 로그를 caplog에서 볼 수 없다"

    captured = capfd.readouterr()
    for secret in SECRETS:
        for r in records:
            assert secret not in _record_text(r), (secret, r.name, r.getMessage())
        assert secret not in captured.out, secret
        assert secret not in captured.err, secret
