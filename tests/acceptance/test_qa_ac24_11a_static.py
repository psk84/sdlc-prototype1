"""QA 인수 테스트: KAN-54 PR 11a 정적 파일과 화면 주소 (`AC24-1`·`AC24-7` 로컬 행).

기준: spec `docs/specs/KAN-54/spec.md` 2장(`static/` 바로 아래 새 파일 `sw.js`·`view-notify.js`),
8.4(서비스 워커는 정적 파일 `static/sw.js`, 범위 `static/`), 8.5(화면 주소 `/?conversation=<id>`),
14장(접근 로그는 질의 문자열을 빼고, CSP는 그대로라 워커는 `script-src 'self'`를 따른다).

브라우저 없이 공개 HTTP로만 본다(화면 동작은 `tests/ui/test_qa_ac24_11a_push_screen.py`, CI `ui`).
QA는 애플리케이션 코드를 읽지 않았다.
"""

from __future__ import annotations

import json
import logging
import re
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = ROOT / "docs" / "specs" / "KAN-54" / "spec.md"
STATIC_DIR = ROOT / "app" / "adapters" / "inbound" / "web" / "static"


def _spec_new_static_files() -> set[str]:
    """spec 2장 파일 목록의 `adapters/inbound/web/static/<이름>  새:` 줄."""
    text = SPEC.read_text(encoding="utf-8")
    section = text[text.index("## 2. 바뀌는 파일") : text.index("## 3. 도메인 모델")]
    return set(re.findall(r"adapters/inbound/web/static/([\w.-]+)\s+새:", section))


def _csp(response) -> dict[str, str]:
    header = response.headers.get("content-security-policy", "")
    parts = [p.strip() for p in header.split(";") if p.strip()]
    return {p.split()[0]: p for p in parts}


def test_ac24_spec_2_new_static_files_are_read():
    assert _spec_new_static_files() == {"sw.js", "view-notify.js"}


def test_ac24_1_new_static_files_exist_directly_under_static(client):
    """2장: 새 파일은 `static/` 바로 아래에 있고 같은 출처에서 자바스크립트로 받는다."""
    for name in sorted(_spec_new_static_files()):
        assert (STATIC_DIR / name).is_file(), name
        response = client.get(f"/static/{name}")
        assert response.status_code == 200, (name, response.status_code)
        assert "javascript" in response.headers["content-type"], response.headers["content-type"]
        assert response.text.strip(), name


def test_ac24_1_service_worker_follows_same_origin_script_policy(client):
    """14장·15.1: CSP는 그대로다. `worker-src`가 없으면 `script-src 'self'`를 따르므로 같은 출처의
    `static/sw.js`를 워커로 등록할 수 있고 바깥 출처는 안 된다."""
    for path in ("/", "/static/sw.js"):
        policy = _csp(client.get(path))
        assert policy, path
        directive = policy.get("worker-src") or policy.get("script-src") or policy["default-src"]
        sources = directive.split()[1:]
        assert "'self'" in sources, (path, directive)
        assert not [s for s in sources if s.startswith("http") or s == "*"], (path, directive)


def test_ac24_7_screen_address_with_conversation_query_serves_the_screen(client):
    """8.5: 알림을 눌러 여는 주소 `/?conversation=<id>`는 화면 그 자체다."""
    plain = client.get("/")
    with_query = client.get(f"/?conversation={uuid.uuid4()}")
    assert with_query.status_code == 200
    assert with_query.headers["content-type"].startswith("text/html")
    assert with_query.text == plain.text


def test_ac24_7_conversation_query_is_not_logged(client, caplog):
    """14장 접근 로그 행: `?conversation=`은 화면 주소의 질의라 로그에 남지 않는다(DEBUG에서도)."""
    caplog.set_level(logging.DEBUG)
    token = "conv-" + uuid.uuid4().hex
    assert client.get(f"/?conversation={token}").status_code == 200
    assert client.get(f"/static/sw.js?conversation={token}").status_code == 200
    # 테스트 클라이언트(httpx)가 스스로 남기는 요청 줄은 앱 로그가 아니라 뺀다.
    records = [r for r in caplog.records if not r.name.startswith("httpx")]
    assert any(r.name.startswith("app") for r in records), "앱 요청 로그가 없다"
    blob = "\n".join(
        [r.getMessage() for r in records]
        + [json.dumps(r.__dict__, default=str, ensure_ascii=False) for r in records]
    )
    assert token not in blob
