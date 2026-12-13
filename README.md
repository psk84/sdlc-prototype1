# sdlc-prototype1 · AI 비서

agent 기반 SDLC 파이프라인을 검증하는 샘플 프로젝트입니다. 서비스는 대화로 할 일을 관리하는 AI 비서 API입니다.

- 기술: Python + FastAPI, 헥사고날 아키텍처
- 작업 관리: Jira KAN (에픽 KAN-4)
- 작업 흐름과 현재 상태: [CLAUDE.md](CLAUDE.md)

## 문서

| 문서 | 경로 |
| --- | --- |
| 정책서 | [docs/planning/01-policy.md](docs/planning/01-policy.md) |
| 요구사항 기획서 | [docs/planning/01-requirements.md](docs/planning/01-requirements.md) |
| spec | [docs/specs/KAN-4/spec.md](docs/specs/KAN-4/spec.md) |

## 진행 상황

| 단계 | 상태 |
| --- | --- |
| 기획 (G1) | 확정 |
| Spec (G2) | 승인 |
| Dev (G3) | 완료, PR #1 |
| QA (G4) | 완료, 수용 기준 22개 통과 (`docs/qa/KAN-4/qa-report.md`), 리뷰 진행 승인됨 |
| 웹 화면 KAN-10 | 사용자 요청으로 추가. 기획·spec 확정, Dev 완료 PR #2, QA 진행 승인 대기 |
| Review (G5) | 완료, merge 가능 (`docs/review/KAN-4/review.md`), merge 승인 대기 |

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
