# Review 보고서 — KAN-4 AI 비서 MVP

작성: Review Agent · 2026-12-12 · 대상: PR #1 (`agent/dev-KAN-4` → main), 리뷰 시작 커밋 `d36fdb9` · 기준: `docs/planning/01-policy.md`(POL-1~20), `docs/planning/01-requirements.md`(S1~S5, AC1-1~AC5-4), `docs/specs/KAN-4/spec.md`, `docs/qa/KAN-4/qa-report.md` · skill: reviewer 0.1.0

범위 밖: S6·POL-21~23·`docs/specs/KAN-10/`(웹 화면, 별도 PR `agent/dev-KAN-10`). main을 브랜치에 합친 커밋으로 들어온 KAN-10 문서는 리뷰하지 않았다.

## 결론

**merge 가능.** AC·POL 위반, 보안·개인정보 문제, 거짓으로 통과하는 테스트가 없다(차단 0, 주요 0). 경미 13건 중 11건은 이 브랜치에서 고쳤고(코드 7건, spec 문구 4건), 2건은 기록만 했다. 사람 결정 1건(RQ-1, 대화 제목 strip)은 현재 구현을 유지하자고 제안한다.

시작 시점 확인: 리뷰 시작 커밋 `d36fdb9`의 CI(`test`) 성공, PR은 충돌 없이 합칠 수 있음(`mergeable_state: clean`). 리뷰 수정을 모두 올린 커밋 `39a0350`의 CI도 성공.

## 지적 목록

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 경미 | `app/application/assistant_tools.py:85-89` | spec 6장, 정책서 8장, QA 질문 1 | 도구 실패 결과에 spec에 없는 `message` 필드와 `UNKNOWN_TOOL` 코드가 있다 | spec 6장에 형식 `{"error", "message"}`와 `UNKNOWN_TOOL`을 적음. 코드 그대로 (`39a0350`) |
| R-2 | 경미 | `app/application/chat_service.py:122` | spec 5장, QA 질문 2 | "도구 왕복 최대 5회"가 모호하고, 경계(5회 성공, 6번째 실패)를 API 수준에서 확인한 테스트가 없다 | spec 5장에 정의(왕복 5회 = LLM 호출 최대 6회, 6번째 도구 요청은 실행하지 않고 실패). 경계 테스트 2개 추가 (`2015aed`, `39a0350`) |
| R-3 | 경미 | `tests/acceptance/test_ac5_4_logs.py:29` | POL-17, spec 11장, QA 질문 3 | 로그에 대화 제목을 남기지 않는지 spec에 없고 인수 테스트도 보지 않았다(Dev 테스트만 확인) | spec 11장에 대화 제목 제외를 적고 AC5-4 테스트에 제목을 추가 (`b51ccd8`, `39a0350`) |
| R-4 | 경미 | `app/application/conversation_service.py:26-33`, `app/application/chat_service.py:57` | POL-3, POL-4, QA 질문 4 | 메시지 저장값의 strip 여부, 빈 문자열 제목의 처리가 spec에 없다 | spec 3장에 "strip한 값을 저장", `""` 제목은 400을 적음. 제목 strip은 RQ-1로 올림 (`39a0350`) |
| R-5 | 경미 | `app/adapters/outbound/llm/fake.py:67-84`, `app/container.py`, `app/main.py`, `tests/conftest.py` | spec 5장, QA 하네스 요청 | 여러 호출에 걸친 총 30초 마감을 하네스로 재현할 수 없었다(FakeStep 지연이 실제 sleep) | `VirtualMonotonic` 추가, `create_app(monotonic=...)`으로 주입, conftest 기본값으로 연결. 총 마감 테스트 2개 추가 (`e94c7cc`, `2015aed`) |
| R-6 | 경미 | `app/adapters/outbound/llm/anthropic_llm.py:119` | spec 11장, POL-17 (운영 위험) | LLM 실패 원인이 어디에도 남지 않아, 키 오류와 시간 초과를 구분할 수 없다 | 어댑터가 예외 종류만 경고 로그로 남김(예외 메시지는 남기지 않음). 테스트 추가 (`d5dfe52`) |
| R-7 | 경미 | `app/adapters/outbound/llm/anthropic_llm.py:29-33` | POL-5, spec 6장 | 대화가 20개를 넘으면 최근 19개가 비서 답변으로 시작한다. Messages API는 user 차례로 시작하는 대화를 전제로 하므로 실제 LLM에서 오류나 이상한 답이 날 수 있다(키가 없어 실제 확인은 못 함) | 어댑터에서 맨 앞 비서 답변을 뺌. POL-5는 "20개까지"라 줄어드는 것은 허용. 테스트 추가 (`d5dfe52`) |
| R-8 | 경미 | `app/application/todo_service.py:16,48` | spec 6장 `due_date`(`YYYY-MM-DD`) | `date.fromisoformat`이 `20261213`, `2026-W50-1`도 받는다 | `YYYY-MM-DD` 형식만 받게 함. 테스트 3건 추가 (`1bfc55d`) |
| R-9 | 경미 | `app/adapters/inbound/http/schemas.py:14` | POL-18, spec 4장 | 응답 시각을 UTC로 바꾸지 않고 문자열만 고쳐, 시계가 다른 시간대를 주면 `+09:00`이 나간다 | `astimezone(UTC)` 후 `Z`로 직렬화. 테스트 추가 (`b46714f`) |
| R-10 | 경미 | `app/adapters/inbound/http/errors.py:37-40` | 정책서 8장, spec 4.1 | 정의되지 않은 경로·메서드는 헤더 검사 전에 `NOT_FOUND`(404), `METHOD_NOT_ALLOWED`(405), `HTTP_ERROR`를 준다. 정책서 8장 코드 목록에 없다 | 기록. 기능 오류가 아니라 경로 오류이고 AC1-4는 정의된 `/v1` 경로 기준이라 그대로 둔다. 코드 목록에 넣을지는 기획 확인(아래 "merge 전 확인") |
| R-11 | 경미 | `app/adapters/inbound/http/routers.py:79` | spec 11장 | 503으로 끝난 전송에는 `llm_rounds`가 로그에 없다(왕복 초과인지 첫 호출 실패인지 로그로 구분 불가) | 기록. spec 11장은 성공한 전송 기준으로 정리함(R-2). 필요하면 후속 티켓 |
| R-12 | 경미 | `app/adapters/inbound/http/routers.py:92` | 없음(정리) | 같은 예외를 잡아 같은 종류로 다시 던지는 코드 | 지움 (`0c652a7`) |
| R-13 | 경미 | `.coverage` | `.gitignore`, `CLAUDE.md` 4장 | 테스트 산출물 `.coverage`가 repo에 올라가 있다(main의 KAN-10 문서 커밋 `4e241e8`에서 들어옴) | 추적 해제 (`49cfe5c`). merge하면 main에서도 빠진다 |

## 문서 대조표 (spec 절별)

| spec 절 | 결과 | 근거 |
| --- | --- | --- |
| 1. 결정 요약 | 맞음 | FastAPI·Pydantic v2·SQLAlchemy 2 동기 세션·`create_all`·uv·ruff·동기 `def` 핸들러 |
| 2. 패키지 구조·의존 방향 | 맞음 | 파일 배치 일치(`ids.py`, `time_utils.py`, `container.py` 추가는 무해). `tests/unit/test_architecture.py`가 application·domain의 프레임워크 import 금지를 검사 |
| 3. 도메인 모델 | 맞음 (R-4 문구 정리) | 제목 1~100자·기본 "새 대화", 메시지 strip 후 1~4,000자, 할 일 strip 후 1~200자·OPEN·재완료 시 completed_at 불변 |
| 4. API 계약 | 맞음 | 경로 6개, 상태 코드, `next_offset`, seq 오름차순, 할 일 created_at 오름차순, 응답 필드, 시각 `Z`(R-9로 보강) |
| 4.1 에러 형식 | 맞음 (R-10 기록) | `{"error":{"code","message"}}`, 422 → 400, 500은 고정 문구·스택 없음 |
| 5. 메시지 보내기 흐름 | 맞음 (R-2 문구 정리) | 401 → 400 → 404 → 429 순서, 한 UnitOfWork, 실패 시 롤백(커밋 안 하면 `__exit__`에서 롤백), 맥락 19+1, 총 마감·남은 시간 전달, 왕복 초과·빈 응답 → 503 |
| 6. LLM 포트와 도구 | 맞음 (R-1·R-5·R-7 정리) | 포트 시그니처, 도구 3개, 입력 스키마에 user_id 없음, 오류 → `LlmUnavailableError`, FakeLlm 기본 답·기록, Anthropic 설정 누락 시 시작 실패, `max_retries=0` |
| 7. 저장소 | 맞음 | 테이블·컬럼·인덱스, `uuid4`, UTC 저장·tz-aware 복원, 기본 DB 경로 디렉터리 생성, 테스트 메모리 DB+StaticPool. conversations 인덱스는 오름차순이지만 SQLite가 역방향으로 읽으므로 동작 차이 없음 |
| 8. 시계와 하루 경계 | 맞음 (R-5로 단조 시계 추가) | `Asia/Seoul` 경계를 UTC 범위로 조회, `FixedClock` |
| 9. 환경 변수 | 맞음 | 8개 모두, 기본값 일치, `.env.example`은 값 비움, 키는 `repr=False` |
| 10. AC 매핑 | 맞음 | 아래 "테스트 검토" |
| 11. 로그 | 맞음 (R-3·R-6 정리, R-11 기록) | 요청당 한 줄, 허용 필드만 출력(`ALLOWED_FIELDS`), 처리되지 않은 예외는 종류만 |
| 12. 비기능 | 맞음 | API 키 없이 전부 통과, 커버리지 99%(기준 85%, CI `--cov-fail-under=85`), ruff 통과, `/docs` 자동. 성능 측정은 spec상 선택이라 없음 |
| 13. 실행 명령 | 맞음 | README·CLAUDE.md 6장에 반영 |
| 14. 작업 순서 | 맞음 | 커밋 8단계가 spec 순서와 같음 |
| 15. 미결 사항 | 맞음 | SQ-1 전체 반환, SQ-2 CI 있음, SQ-3 fake 기본. 15-1에 RQ-1 추가 |

## 정책 대조 (POL-1~20)

| POL | 결과 | 코드 위치 |
| --- | --- | --- |
| POL-1 사용자 식별 | 맞음 | `deps.py:13,24` `fullmatch`로 1~64자 검사, 의존성이 본문·쿼리 검증보다 먼저 돌아 401이 먼저 나옴(직접 확인) |
| POL-2 남의 대화 404 | 맞음 | 저장소 `get(id, user_id)`로만 조회. 전송·이력 모두 같은 404 |
| POL-3 제목 | 맞음 (RQ-1) | `conversation_service.py:26-33` |
| POL-4 메시지 길이 | 맞음 | `chat_service.py:57-61`, 저장·LLM 전달도 strip 값 |
| POL-5 맥락 20개 | 맞음 | `chat_service.py:72-74` 19+1, Anthropic은 맨 앞 비서 답변 제외(R-7) |
| POL-6 목록 정렬·개수 | 맞음 | `repositories.py:169-181`, 기본 20·최대 100(넘으면 400) |
| POL-7 동기 응답 | 맞음 | 동기 핸들러, 스트리밍 없음 |
| POL-8 LLM 장애 | 맞음 | 503, 사용자 메시지·할 일 롤백, 사용량 미집계(실패한 요청은 저장되지 않음) |
| POL-9 지시문 비노출 | 맞음 | 메시지 응답 필드에 system 없음, 저장 role은 user/assistant뿐 |
| POL-10 행동 제한 | 맞음 | 도구 3개뿐, 그 밖의 이름은 `UNKNOWN_TOOL` |
| POL-11 할 일 | 맞음 | `todo_service.py` 제목·상태·기한 |
| POL-12 도구 범위 | 맞음 | 추가·조회·완료만 |
| POL-13 남의 할 일 | 맞음 | `todos.get(id, user_id)`, 도구는 요청 사용자 ID로만 동작 |
| POL-14 재완료 | 맞음 | `todo_service.py` DONE이면 그대로, completed_at 불변 |
| POL-15 직접 조회 | 맞음 | `GET /v1/todos?status=` |
| POL-16 하루 100개 | 맞음 | `chat_service.py:67-70` KST 하루, 모든 대화 합계. 동시 요청 경합은 남은 위험 |
| POL-17 로그 | 맞음 | 요청 로그는 허용 필드만, 대화 제목·본문·할 일 제목 없음(AC5-4에 제목 추가, R-3), 예외·LLM 실패는 종류만(R-6) |
| POL-18 UTC | 맞음 | `UtcDateTime`, 응답 `Z`(R-9), 하루 경계만 KST |
| POL-19 비밀값 | 맞음 | 환경 변수만, `repr=False`, repo·로그에 없음(검색 확인) |
| POL-20 모델 | 맞음 | `ASSISTANT_LLM_MODEL` 필수, 코드·문서에 모델 이름 없음(검색 확인) |
| POL-21~23 | 해당 없음 | KAN-10 범위 |

## 테스트 검토

- AC 매핑표(spec 10장)의 22개 AC 모두 `tests/acceptance/`에 테스트가 있고, 각 테스트가 Then을 실제로 검사한다. 상태 코드만이 아니라 저장 0건, LLM 미호출, 순서, 롤백 뒤 할 일 상태, 사용량 미집계까지 본다.
- 가짜 어댑터가 실제 동작을 가리는 곳: FakeLlm은 각본대로 답하므로 "비서가 ~라고 답한다"는 실제 모델 몫이다(QA 보고서와 같은 판단). 도구 결과가 LLM에 넘어가는지, 답이 저장되는지는 확인한다.
- 건너뛰기·xfail: `tests/unit/test_anthropic_llm.py`의 `test_live_round_trip` 하나만 `skipif`(실제 키와 모델이 있을 때만). spec 6장·14장 7단계가 정한 선택 테스트라 지적하지 않는다. xfail 없음.
- QA가 확실한 초과(10회)만 본 도구 왕복 경계와, 단위 테스트로만 본 여러 호출의 총 마감을 API 수준 테스트로 채웠다(R-2, R-5).

## QA spec 질문 처리

| 질문 | 결정 | 근거 | 반영 위치 |
| --- | --- | --- | --- |
| 1. 도구 실패 결과의 `message` | 허용하고 형식으로 적는다: `{"error": 코드, "message": 설명}`. 판정은 코드로, `message`는 입력값을 담지 않는 고정 문구. `UNKNOWN_TOOL`도 적는다 | 정책서 8장 "code와 사람이 읽는 message" 원칙 | spec 6장 (R-1) |
| 2. 도구 왕복 최대 5회 | 왕복 1회 = 도구 호출 응답 → 도구 실행 → 결과를 붙여 재호출. 최대 5회라 LLM 호출은 최대 6회, 6번째도 도구 호출이면 실행하지 않고 실패 | "왕복"의 뜻 그대로. 코드가 이미 이렇게 동작 | spec 5장, `tests/api/test_deadline_and_rounds.py` (R-2) |
| 3. POL-17과 대화 제목 | 대화 제목도 로그에 남기지 않는다 | POL-17 둘째 문장이 남길 수 있는 것을 ID·글자 수·소요 시간·결과 코드로 한정 | spec 11장, AC5-4 테스트 (R-3) |
| 4-1. 저장되는 메시지가 strip 값인가 | strip한 값을 저장하고 LLM에도 넘긴다 | POL-4는 메시지를 "앞뒤 공백을 뺀 뒤"로 정의, spec 3장 "user content는 strip 후" | spec 3장 (R-4) |
| 4-2. 빈 문자열 제목 `""` | 400 `INVALID_REQUEST`. "새 대화"는 `title`이 없거나 null일 때만 | POL-3 "1~100자", "없으면 새 대화" | spec 3장 (R-4) |
| 4-3. (파생) 제목도 strip하는가 | **사람 결정** RQ-1. 현재 구현(strip 후 검사·저장, 공백만이면 400) 유지 제안 | POL-3은 strip을 말하지 않음. 바꾸면 제품 동작이 달라져 Review가 정하지 않음 | spec 15-1 |
| 5. 기획 문서 머리말 "G1 검토 대기" | 이미 main에서 "G1 확정"으로 고쳐짐(이 브랜치에도 merge됨). 할 일 없음 | `docs/planning/01-policy.md`, `01-requirements.md` 1행 | 없음 |
| 하네스 요청: 가상 시간 | 반영. `VirtualMonotonic`을 `create_app(monotonic=...)`과 `FakeLlm(monotonic=...)`에 같이 넘기면 지연이 sleep 없이 가상 시계를 움직인다. conftest 기본값으로 연결(`monotonic` 픽스처) | spec 5장 총 마감 | spec 6장·8장, `tests/conftest.py` (R-5) |

## 남은 위험

1. 실제 LLM 동작은 키가 없어 확인하지 못했다. R-7(맨 앞 비서 답변)과 도구 왕복, 한국어 답변 품질은 키가 있을 때 `uv run pytest -m live`와 수동 대화로 확인해야 한다.
2. SQLite 긴 쓰기 잠금: 한 트랜잭션(spec 5장) 안에서 도구가 할 일을 쓰면 그 뒤 LLM 호출이 끝날 때까지(최대 30초) 쓰기 잠금을 잡는다. 그동안 다른 사용자의 쓰기는 5초 뒤 `database is locked`로 500이 될 수 있다. 개인·로컬 사용(POL-21)에서는 드물고, 운영 단계(R7)의 PostgreSQL 전환 때 다시 본다.
3. 동시 요청 경합: 같은 사용자가 동시에 보내면 하루 한도를 1~2개 넘길 수 있고, 같은 대화에 동시에 보내면 seq 고유 인덱스 충돌로 한쪽이 500이 된다. spec이 카운터 테이블을 두지 않기로 했으므로 MVP에서는 받아들인다.
4. Anthropic SDK의 `timeout`은 연결·읽기 단계별 시간이라, 느린 응답에서는 30초를 조금 넘긴 뒤 503이 날 수 있다(결과 코드는 맞음).

## merge 전 사람이 확인할 것

1. RQ-1: 대화 제목 strip을 현재 구현대로 둘지 결정. 받아들이면 spec 3장에 한 줄 추가.
2. R-10: 경로 오류 코드(`NOT_FOUND`, `METHOD_NOT_ALLOWED`, `HTTP_ERROR`)를 정책서 8장에 넣을지 기획에 넘길지, 지금처럼 둘지.
3. 마지막 커밋의 CI가 성공인지 PR 화면에서 확인.
4. merge 방법: 리뷰 수정 커밋이 지적 ID로 나뉘어 있어 일반 merge 또는 squash 모두 가능. 커밋 기록을 남기려면 일반 merge, main을 간단히 하려면 squash.
5. merge 뒤: `agent/dev-KAN-4` 브랜치 정리, Jira KAN-5~9와 에픽 KAN-4 완료 전환, Confluence·Notion spec 사본에 Review 정리 반영.

## 숫자

| 항목 | 리뷰 시작(`d36fdb9`) | 리뷰 수정 후 |
| --- | --- | --- |
| 단위·API 테스트 | 75 통과, 1 건너뜀 | 86 통과(단위 36, API 50), 1 건너뜀 |
| 인수 테스트 | 50 통과 | 50 통과 |
| 전체 `uv run pytest --cov=app` | 125 통과, 1 건너뜀, 커버리지 99% | 136 통과, 1 건너뜀, 커버리지 99% (886문 중 7문 미실행) |
| `ruff check .`, `ruff format --check .` | 통과 | 통과 |
| 지적 | | 차단 0, 주요 0, 경미 13(고침 11, 기록 2), 사람 결정 1 |
| 리뷰 커밋 | | 10개 (수정 8, spec 1, 보고서 1) |

## G5 결정 (2026-12-12, 사용자)

- RQ-1: 제안대로 대화 제목 strip 유지. spec 3장 Conversation 규칙에 반영.
- R-10: 후속으로 미룸. Jira KAN-11 (기획 Agent가 정책서 8장 반영 여부 결정).
