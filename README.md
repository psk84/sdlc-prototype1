# sdlc-prototype1 · AI 비서

agent 기반 SDLC 파이프라인을 검증하는 샘플 프로젝트입니다. 서비스는 대화로 할 일을 관리하는 AI 비서 API입니다.

- 기술: Python + FastAPI, 헥사고날 아키텍처
- 작업 관리: Jira KAN (에픽 KAN-4)
- 작업 흐름과 현재 상태: [CLAUDE.md](CLAUDE.md)
- 로컬 Claude Code로 이어받기: [docs/HANDOFF.md](docs/HANDOFF.md)

## 문서

| 문서 | 경로 |
| --- | --- |
| 정책서 | [docs/planning/01-policy.md](docs/planning/01-policy.md) |
| 요구사항 기획서 | [docs/planning/01-requirements.md](docs/planning/01-requirements.md) |
| spec | [docs/specs/KAN-4/spec.md](docs/specs/KAN-4/spec.md) |
| spec (웹 화면) | [docs/specs/KAN-10/spec.md](docs/specs/KAN-10/spec.md) |
| 분석 리포트 (2026-12-13) | [docs/analysis/2026-12-13-report.md](docs/analysis/2026-12-13-report.md) |

## 진행 상황

| 단계 | 상태 |
| --- | --- |
| 기획 (G1) | 확정 |
| Spec (G2) | 승인 |
| Dev (G3) | 완료, PR #1 (KAN-4 API), PR #2 (KAN-10 웹 화면) |
| QA (G4) | 완료, 수용 기준 22개 통과 (`docs/qa/KAN-4/qa-report.md`), 리뷰 진행 승인됨 |
| 웹 화면 KAN-10 | 기획·spec 확정 (`docs/specs/KAN-10/spec.md`). Dev 완료, PR #2 (`agent/dev-KAN-10` → main). QA 완료, 수용 기준 7개 통과 (`docs/qa/KAN-10/qa-report.md`). Review 완료 (`docs/review/KAN-10/review.md`), PR #2 main에 merge됨 (2026-12-13). 테스트 159개 통과·1개 건너뜀(커버리지 99%), 화면 테스트 24개 |
| Review (G5) | KAN-4 완료 (`docs/review/KAN-4/review.md`), PR #1 main에 merge됨 (2026-12-13) |

## 실행

```bash
uv sync
uv run uvicorn app.main:app --reload     # 기본 가짜 LLM, API 문서는 /docs
uv run pytest --cov                      # API 키 없이 전부 돈다
LLM_PROVIDER=anthropic ASSISTANT_LLM_MODEL=<모델> ANTHROPIC_API_KEY=<키> uv run uvicorn app.main:app
```

모든 `/v1` 요청에는 `X-User-Id` 헤더가 필요합니다.

```bash
curl -s -X POST localhost:8000/v1/conversations -H 'X-User-Id: me' -H 'Content-Type: application/json' -d '{}'
curl -s -X POST localhost:8000/v1/conversations/<id>/messages -H 'X-User-Id: me' \
  -H 'Content-Type: application/json' -d '{"content": "내일 우유 사기 추가해줘"}'
curl -s localhost:8000/v1/todos -H 'X-User-Id: me'
```

환경 변수는 `.env.example`을 참고하세요.

## 웹 화면

```bash
uv run uvicorn app.main:app              # 브라우저에서 http://127.0.0.1:8000/ 열기
uv run playwright install chromium       # 화면 테스트용 브라우저 (처음 한 번)
uv run pytest -m ui                      # 화면 테스트
```

처음 열면 사용자 ID를 묻고 그 브라우저에만 저장합니다. 로그인이 아니므로 개인 PC나 내부망에서만 쓰고 공개 인터넷에 열지 마세요.

### 화면 테스트에서 오류 재현

`tests/ui/`의 서버(`live_server`)는 테스트와 같은 프로세스의 스레드에서 돕니다. 예시는 `tests/ui/test_spec_behaviour.py`에 있습니다.

| 오류 | 방법 |
| --- | --- |
| `LLM_UNAVAILABLE`(503) | `live_server.fake_llm.extend([FakeStep(error=TimeoutError())])`. `FakeStep`의 예외는 종류와 상관없이 503이 됩니다(일반 예외를 넣어도 500이 아님) |
| `INTERNAL_ERROR`(500) | 서버 서비스를 바꿔치기합니다: `monkeypatch.setattr(live_server.app.state.container.chat, "send", boom)` (`boom`은 `RuntimeError`를 던지는 함수). 요청 로그 미들웨어가 500 `INTERNAL_ERROR`로 바꿉니다 |
| 네트워크 오류 | `page.route("**/v1/conversations/*/messages", lambda route: route.abort())`. 화면은 `INTERNAL_ERROR` 문구를 보여줍니다 |
| 401, 404 등 서버로 만들기 어려운 응답 | `page.route(...)`에서 `route.fulfill(status=404, content_type="application/json", body='{"error": {"code": "CONVERSATION_NOT_FOUND", "message": "..."}}')` |
