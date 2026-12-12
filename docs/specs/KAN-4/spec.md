작성: Spec Agent · 2026-12-12 · 상태: G2 승인 (2026-12-12) · 에픽: KAN-4 (스토리 KAN-5~9) · 입력: docs/planning/01-policy.md, docs/planning/01-requirements.md (G1 확정)

이 문서는 AI 비서 MVP의 기술 spec이다. 원본은 repo `docs/specs/KAN-4/spec.md`이고, Confluence와 Notion에는 사본을 둔다. Dev Agent는 이 문서만 보고 구현하고, QA Agent는 10장의 AC 매핑으로 인수 테스트를 만든다. 규칙의 근거는 정책서의 POL-n이다.

## 1. 결정 요약

| 항목 | 결정 |
| --- | --- |
| 언어·런타임 | Python 3.12 |
| 웹 | FastAPI, Pydantic v2, uvicorn |
| 저장소 | SQLite + SQLAlchemy 2.x (동기 세션). 시작 시 `create_all`로 테이블 생성, Alembic은 로드맵 R7 |
| LLM | 포트 뒤에 어댑터 2개: `fake`(기본, 테스트·로컬용), `anthropic`(Claude API) |
| 패키지 관리 | uv + `pyproject.toml` |
| 테스트 | pytest + FastAPI TestClient, 가짜 LLM, 메모리 SQLite, 주입 가능한 시계 |
| 정적 검사 | ruff (lint + format) |
| 엔드포인트 스타일 | 동기 `def` 핸들러 (LLM 호출도 동기, 타임아웃은 남은 시간으로 전달) |

## 2. 패키지 구조 (헥사고날)

```
app/
  main.py                    # create_app(): 설정 읽기, 어댑터 조립, 라우터·에러 핸들러 등록
  config.py                  # Settings (pydantic-settings), 9장 환경 변수
  domain/
    models.py                # Conversation, Message, Todo, Role, TodoStatus
    errors.py                # DomainError(code, http_status, message)와 하위 클래스
  application/
    ports.py                 # LlmPort, ConversationRepository, MessageRepository, TodoRepository, Clock, UnitOfWork
    conversation_service.py  # 대화 생성·목록
    chat_service.py          # 메시지 보내기 (5장 흐름)
    todo_service.py          # 할 일 추가·목록·완료
    assistant_tools.py       # 도구 정의(6장)와 실행기
    system_prompt.py         # 비서 지시문 (응답에 노출 금지, POL-9)
  adapters/
    inbound/http/
      routers.py             # 4장 엔드포인트
      schemas.py             # 요청·응답 Pydantic 모델
      deps.py                # X-User-Id 검증, 서비스 주입
      errors.py              # DomainError·검증 오류 → 4.1 에러 형식
    outbound/persistence/
      orm.py                 # SQLAlchemy 테이블 (7장)
      repositories.py        # 포트 구현
    outbound/llm/
      fake.py                # FakeLlm: 각본 응답 큐
      anthropic_llm.py       # AnthropicLlm: Claude API
    outbound/clock.py        # SystemClock
tests/
  unit/                      # 서비스·도구 단위 테스트
  api/                       # 엔드포인트 테스트 (Dev 작성)
  acceptance/                # AC별 인수 테스트 (QA 작성)
  conftest.py                # 앱 팩토리, 메모리 DB, FakeLlm, FixedClock 픽스처
```

의존 방향: `adapters` → `application` → `domain`. `application`과 `domain`은 FastAPI, SQLAlchemy, LLM SDK를 import하지 않는다.

## 3. 도메인 모델

| 모델 | 필드 | 규칙 |
| --- | --- | --- |
| Conversation | id(UUID 문자열), user_id, title, created_at, last_message_at | title 1~100자, 없으면 "새 대화"(POL-3). last_message_at은 생성 시 created_at과 같다 |
| Message | id, conversation_id, user_id, role(`user`/`assistant`), content, created_at, seq | seq는 대화 안에서 1부터 증가. user content는 strip 후 1~4,000자(POL-4) |
| Todo | id, user_id, title, status(`OPEN`/`DONE`), due_date(날짜, 선택), created_at, completed_at | title strip 후 1~200자, 새 할 일은 OPEN(POL-11). 다시 완료해도 DONE 유지, completed_at 불변(POL-14) |

시각은 모두 UTC `datetime`(tz-aware)으로 다루고 저장한다(POL-18).

## 4. API 계약

모든 `/v1` 요청은 `X-User-Id` 헤더가 필요하다. 형식은 `^[A-Za-z0-9_-]{1,64}$`. 없거나 틀리면 401 `UNAUTHORIZED`(POL-1). 응답 시각은 ISO-8601 UTC(`2026-12-12T03:00:00Z`).

| 메서드·경로 | 요청 | 성공 응답 | 에러 |
| --- | --- | --- | --- |
| `GET /health` | 헤더 불필요 | 200 `{"status":"ok"}` | |
| `POST /v1/conversations` | `{"title": "선택"}` | 201 Conversation | 400, 401 |
| `GET /v1/conversations?limit=20&offset=0` | limit 1~100(기본 20), offset ≥0 | 200 `{"items":[Conversation], "next_offset": 20 또는 null}` | 400, 401 |
| `GET /v1/conversations/{id}/messages` | | 200 `{"items":[Message]}` seq 오름차순, 전체 | 401, 404 |
| `POST /v1/conversations/{id}/messages` | `{"content": "..."}` | 201 `{"user_message": Message, "assistant_message": Message}` | 400, 401, 404, 429, 503 |
| `GET /v1/todos?status=OPEN` | status `OPEN`/`DONE` 선택 | 200 `{"items":[Todo]}` created_at 오름차순 | 400, 401 |

응답 모델:

- Conversation: `id`, `title`, `created_at`, `last_message_at`
- Message: `id`, `role`, `content`, `created_at` (system 역할과 비서 지시문은 어떤 응답에도 없다, POL-9)
- Todo: `id`, `title`, `status`, `due_date`(`YYYY-MM-DD` 또는 null), `created_at`, `completed_at`

대화 목록 정렬: `last_message_at` 내림차순, 같으면 `created_at` 내림차순(POL-6). 다른 사용자의 대화 ID는 존재해도 404 `CONVERSATION_NOT_FOUND`(POL-2).

### 4.1 에러 형식

```json
{"error": {"code": "CONVERSATION_NOT_FOUND", "message": "대화를 찾을 수 없어요."}}
```

| 코드 | HTTP | 발생 |
| --- | --- | --- |
| UNAUTHORIZED | 401 | 헤더 없음·형식 오류 |
| INVALID_REQUEST | 400 | 본문·쿼리 검증 실패. FastAPI의 422 검증 오류도 400으로 바꾼다 |
| CONVERSATION_NOT_FOUND | 404 | 대화 없음 또는 다른 사용자 |
| TODO_NOT_FOUND | 404 | (MVP API에는 할 일 단건 경로가 없어 도구 결과로만 쓴다, 6장) |
| DAILY_LIMIT_EXCEEDED | 429 | 5장 4단계 |
| LLM_UNAVAILABLE | 503 | 5장 5단계 실패 |
| INTERNAL_ERROR | 500 | 그 밖의 예외. message는 고정 문구, 스택은 응답에 넣지 않는다 |

## 5. 메시지 보내기 흐름 (`POST /v1/conversations/{id}/messages`)

전체를 **하나의 트랜잭션(UnitOfWork)** 으로 처리한다. 어느 단계든 실패하면 롤백해서 사용자 메시지, 비서 메시지, 도구로 바뀐 할 일이 모두 저장되지 않는다(POL-8).

1. `X-User-Id` 검증 → 401.
2. content strip 후 1~4,000자 검증 → 400.
3. 대화를 `id`와 `user_id`로 조회 → 없으면 404.
4. 오늘 사용량 확인: 이 사용자가 보낸 `role=user` 메시지 중 `created_at`이 한국 시간 오늘 00:00 이상, 내일 00:00 미만인 것의 수(모든 대화 합계). 100 이상이면 429(POL-16). 실패한 요청은 저장되지 않으므로 별도 카운터 테이블은 두지 않는다.
5. LLM 호출:
   - 맥락: 이 대화의 최근 메시지 19개(seq 오름차순) + 새 사용자 메시지 = 최대 20개(POL-5).
   - system: `system_prompt.build(today_kst)`. 오늘 날짜(한국 시간)를 넣어 "내일" 같은 상대 날짜를 LLM이 `YYYY-MM-DD`로 바꾸게 한다.
   - tools: 6장의 도구 3개.
   - 응답이 도구 호출이면 도구를 실행하고 결과를 붙여 다시 호출한다. 도구 왕복은 최대 5회. 넘으면 실패로 본다.
   - 마감: 첫 호출 시점부터 총 `LLM_TIMEOUT_SECONDS`(기본 30초). 각 호출에는 남은 시간을 타임아웃으로 넘긴다. 시간 초과, LLM 오류, 왕복 초과, 빈 응답은 모두 `LlmUnavailableError` → 503.
6. 사용자 메시지(seq n), 비서 메시지(seq n+1, 최종 텍스트)를 저장하고 대화의 `last_message_at`을 비서 메시지 시각으로 갱신한 뒤 커밋한다.
7. 201로 두 메시지를 돌려준다.

## 6. LLM 포트와 도구

```python
class LlmPort(Protocol):
    def complete(self, system: str, messages: list[LlmMessage],
                 tools: list[ToolSpec], timeout_s: float) -> LlmResponse: ...

@dataclass
class ToolCall:   id: str; name: str; arguments: dict
@dataclass
class LlmResponse: text: str | None; tool_calls: list[ToolCall]
# LlmMessage: role("user"|"assistant"|"tool"), content, tool_calls?, tool_call_id?
```

오류는 어댑터가 `LlmUnavailableError`로 바꿔 던진다.

| 도구 | 입력 | 성공 결과 | 실패 결과 (HTTP 에러가 아니라 도구 결과로 LLM에 돌려준다) |
| --- | --- | --- | --- |
| `add_todo` | `title`(필수), `due_date`(`YYYY-MM-DD`, 선택) | `{"todo": Todo}` | `{"error":"INVALID_TITLE"}`(빈 제목), `{"error":"TITLE_TOO_LONG"}`(200자 초과), `{"error":"INVALID_DUE_DATE"}` |
| `list_todos` | `status`(`OPEN`/`DONE`, 선택) | `{"items":[Todo]}` | `{"error":"INVALID_STATUS"}` |
| `complete_todo` | `todo_id`(필수) | `{"todo": Todo}` (이미 DONE이면 그대로) | `{"error":"TODO_NOT_FOUND"}` (없거나 다른 사용자, POL-13) |

도구는 요청한 사용자의 `user_id`로만 동작한다. LLM이 다른 `user_id`를 넘길 방법은 없다(입력 스키마에 없음). 도구 실패 결과를 받은 LLM은 사용자에게 이유를 설명한다(AC3-4, AC3-5). 비서의 행동은 이 세 도구뿐이다(POL-10).

어댑터:

- **FakeLlm** (`LLM_PROVIDER=fake`, 기본): 생성자로 받은 각본 큐에서 `LlmResponse`를 하나씩 꺼낸다. 각본이 비면 `"알겠어요."`를 돌려준다. 받은 `messages`, `tools`, `timeout_s`를 기록해 테스트에서 검사한다. 지연·예외를 각본으로 넣을 수 있다.
- **AnthropicLlm** (`LLM_PROVIDER=anthropic`): 공식 `anthropic` SDK의 Messages API와 tool use를 쓴다. 모델은 `ASSISTANT_LLM_MODEL`, 키는 `ANTHROPIC_API_KEY`. 둘 중 하나라도 없으면 앱이 시작할 때 설정 오류로 멈춘다. 최대 출력 토큰은 `LLM_MAX_TOKENS`(기본 1024).

## 7. 저장소

`DATABASE_URL` 기본값 `sqlite:///./data/app.db`(디렉터리가 없으면 만든다). 테스트는 `sqlite://`(메모리, StaticPool).

| 테이블 | 컬럼 | 인덱스 |
| --- | --- | --- |
| conversations | id PK, user_id, title, created_at, last_message_at | (user_id, last_message_at desc) |
| messages | id PK, conversation_id FK, user_id, role, content, seq, created_at | (conversation_id, seq) unique, (user_id, role, created_at) |
| todos | id PK, user_id, title, status, due_date null, created_at, completed_at null | (user_id, status, created_at) |

ID는 `uuid4` 문자열. 시각 컬럼은 UTC로 저장하고, 읽을 때 tz-aware UTC로 돌려준다.

## 8. 시계와 하루 경계

`Clock.now() -> datetime(UTC)` 포트를 둔다. 한국 시간 하루 경계는 `zoneinfo.ZoneInfo("Asia/Seoul")`로 계산해 UTC 범위로 바꿔 조회한다. 테스트는 `FixedClock`으로 자정 전후를 재현한다(AC5-2).

## 9. 환경 변수

| 이름 | 기본값 | 설명 |
| --- | --- | --- |
| `LLM_PROVIDER` | `fake` | `fake` 또는 `anthropic` |
| `ASSISTANT_LLM_MODEL` | 없음 | anthropic일 때 필수. 모델 이름은 코드에 넣지 않는다(POL-20) |
| `ANTHROPIC_API_KEY` | 없음 | anthropic일 때 필수. repo와 로그에 넣지 않는다(POL-19) |
| `LLM_TIMEOUT_SECONDS` | `30` | 메시지 하나의 LLM 총 마감 |
| `LLM_MAX_TOKENS` | `1024` | 답변 최대 토큰 |
| `DAILY_MESSAGE_LIMIT` | `100` | 하루 메시지 한도 |
| `DATABASE_URL` | `sqlite:///./data/app.db` | |
| `LOG_LEVEL` | `INFO` | |

`.env.example`에 키 이름만 두고 값은 비운다.

## 10. 수용 기준 → 테스트 매핑

| AC | 테스트 방법 | 위치 |
| --- | --- | --- |
| AC1-1 | 제목 없이 생성 → 201, title "새 대화" | acceptance |
| AC1-2 | 101자 제목 → 400 INVALID_REQUEST | acceptance |
| AC1-3 | A 3개·B 1개 생성, A 목록 → 3개, last_message_at 내림차순 (FixedClock으로 시각 차이) | acceptance |
| AC1-4 | 헤더 없이 각 `/v1` 경로 호출 → 401 | acceptance |
| AC2-1 | FakeLlm "안녕하세요" → 201, 이력에 user·assistant 순서 | acceptance |
| AC2-2 | 공백만, 4,001자 → 400, 이력 0건 | acceptance |
| AC2-3 | 메시지 30개 미리 저장 후 전송 → FakeLlm이 받은 messages 길이 20, 마지막이 새 메시지 | acceptance |
| AC2-4 | B의 대화에 A가 전송·조회 → 404 | acceptance |
| AC2-5 | 이력 응답에 role system 없음, 비서 지시문 문자열 없음 | acceptance |
| AC3-1 | FakeLlm 각본: add_todo(title, due_date=내일) → 텍스트. 할 일 1건 OPEN, due_date 확인 | acceptance |
| AC3-2 | OPEN 2·DONE 1 준비, 각본 list_todos(OPEN) → 도구 결과 2건, 비서 답변 저장 | acceptance |
| AC3-3 | complete_todo 두 번 → 두 번 모두 DONE, 오류 없음 | acceptance |
| AC3-4 | B의 할 일 id로 complete_todo → 도구 결과 TODO_NOT_FOUND, B의 할 일 그대로 | acceptance |
| AC3-5 | 201자 add_todo → 도구 결과 TITLE_TOO_LONG, 할 일 0건 | acceptance |
| AC4-1~3 | 할 일 조회, status 필터, 다른 사용자 미노출 | acceptance |
| AC5-1 | 오늘 user 메시지 100건 준비 → 101번째 429, 저장 0건 | acceptance |
| AC5-2 | FixedClock을 한국 시간 다음 날 00:00으로 → 201 | acceptance |
| AC5-3 | FakeLlm이 시간 초과 예외 → 503, 메시지 0건, 이후 사용량 그대로. 도구 실행 후 실패하면 할 일도 롤백 | acceptance |
| AC5-4 | caplog로 전체 요청 로그 수집 → 메시지 본문·할 일 제목 문자열 없음 | acceptance |

## 11. 로그 (POL-17)

요청마다 한 줄: `method`, `path`(경로 템플릿), `status`, `duration_ms`, `user_id`, `content_length`(있을 때), `error_code`(있을 때), `llm_rounds`(메시지 전송일 때). 본문, 메시지 내용, 할 일 제목, 비서 지시문, API 키는 남기지 않는다. 예외 로그에도 요청 본문을 넣지 않는다.

## 12. 비기능

| 항목 | 기준 | 확인 |
| --- | --- | --- |
| 테스트 | API 키 없이 `uv run pytest` 전부 통과 | CI·로컬 |
| 커버리지 | `app/` 라인 커버리지 85% 이상 | pytest-cov |
| 성능 | FakeLlm 기준 메시지 전송 p95 200ms 이하 | 간단한 반복 측정 테스트 (선택) |
| 정적 검사 | `uv run ruff check`, `ruff format --check` 통과 | CI |
| 문서 | `/docs`(OpenAPI) 자동 제공 | 수동 |

## 13. 실행 명령 (Dev가 README에 반영)

```bash
uv sync
uv run uvicorn app.main:app --reload     # 기본 fake LLM
uv run pytest
LLM_PROVIDER=anthropic ASSISTANT_LLM_MODEL=<모델> ANTHROPIC_API_KEY=<키> uv run uvicorn app.main:app
```

## 14. Dev 작업 순서 (한 PR, 커밋 단위)

1. 프로젝트 골격: `pyproject.toml`, ruff 설정, `app/main.py`, `/health`, conftest
2. 도메인 모델·에러, 에러 핸들러, `X-User-Id` 의존성 (KAN-5 일부)
3. 저장소 어댑터와 대화 생성·목록 (KAN-5)
4. LLM 포트, FakeLlm, 메시지 전송·이력 (KAN-6)
5. 도구와 할 일 서비스 (KAN-7), 할 일 조회 API (KAN-8)
6. 사용량 제한, 마감·롤백, 로그 (KAN-9)
7. AnthropicLlm 어댑터 (실제 호출 테스트는 키가 있을 때만 도는 선택 테스트로 표시)
8. CI 워크플로(`.github/workflows/ci.yml`: ruff + pytest), README·CLAUDE.md 갱신

예상 크기: 앱 코드 약 900줄, 테스트 별도.

## 15. 미결 사항 (G2에서 결정됨, 2026-12-12)

| ID | 질문 | 결정 |
| --- | --- | --- |
| SQ-1 | 메시지 이력 조회에 페이지 나누기가 필요한가? | MVP는 전체 반환. 대화가 길어지면 로드맵에서 추가 |
| SQ-2 | CI를 GitHub Actions로 둘까? | 둔다. 다만 agent가 워크플로 파일을 push할 권한이 없으면 파일만 PR에 넣고 사용자가 확인 |
| SQ-3 | 가짜 LLM을 로컬 실행 기본값으로 둘까? | 둔다. 키 없이도 앱이 뜨고, 실제 비서는 환경 변수로 켠다 |

## 변경 이력

| 날짜 | 내용 |
| --- | --- |
| 2026-12-12 | 최초 작성 (Spec Agent) |
| 2026-12-12 | G2 승인: Python 유지, SQ-1~3 제안 기본값으로 결정 |
