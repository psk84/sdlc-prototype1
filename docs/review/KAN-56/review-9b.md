# KAN-56 리뷰 — PR 9b (통화 저장·비서 도구 `request_call`)

작성: Review Agent · 2026-12-15 · 기준: spec `docs/specs/KAN-56/spec.md`(G2 위임 통과, `docs/specs/sprint6-g2-review.md` 반영)의 9b 부분(3.2~3.4, 4장 4.1~4.6, 10.1~10.3, 11장, 13장, 14장, 15장, 16장 9b 행, 18장 순서 2), 기획서 S27 `AC27-1`·`AC27-3`·`AC27-4`·`AC27-8`·`AC27-9`, 정책서 POL-38·43·45·55·56·59·60·62·63·64, QA 보고서 `docs/qa/KAN-56/qa-report-9b.md`, 9a 리뷰 `review-9a.md`의 S-1.

## PR 9b KAN-56 PR #58 (`agent/dev-KAN-56-2`, 중간 PR)

대상: Dev 커밋 5개(`a296f6a` 저장소·마이그레이션, `1f72ddc` 게이트·레지스트리, `4e72138` 도구·미리 보기, `337846a` 대화 저장·프롬프트, `63a30d7` 상태 파일), QA 커밋 3개(`1510ca4` main merge, `2b90f35` 인수 테스트, `da53e81` CI 링크), 리뷰 커밋(`28266ff` main merge, `caddc85` spec 정리, 이 보고서 커밋). base main, 쌓인 PR 아님. 리드 수정 커밋 없음(I-44). 범위 밖(지적하지 않음): 승인 분기·걸기·카드 칸(9c), 통화 작업·각본·가드(10a), 통화 API·지우기(10b), 화면(12a·12b).

리뷰 시작 때 main이 앞서 있어(KAN-55 PR 2 `062790e`, `ApprovalService._apply_with_retry`) `origin/main`을 merge했다. 충돌 없음: 이 PR은 `approval_service.py`를 고치지 않고, `tests/allure_support.py` `JIRA_KEYS`도 이 PR과 main 모두 바꾸지 않아 `AC26`(KAN-55)·`AC27`(KAN-56)이 그대로 둘 다 있다. merge 뒤 전체 테스트를 다시 돌렸다(6장).

### 1. 결론

**merge 가능.** spec 4장(도구·규칙 0·규칙 4 제외·미리 보기·초안·저장·프롬프트)과 10.1~10.3(`calls` 테이블, 색인 넷, 저장소)대로다. 차단 0, 주요 0, 경미 1(R-1, spec 16.1 표 빠짐, 문서만, 이 PR에서 고침). 크기는 `app/` 496줄로 400을 넘지만 리드가 ③ 크기 예외로 받아들였다(나누지 않음). QA spec 질문 SQ-9b-1은 리드 ① 결정대로 spec 18장을 고쳤다. 사람 결정 항목 없음.

**Dev 해석으로 spec을 고친 수: 0.** Dev가 적은 다른 점 3건(`ux_calls_approval` 이름 있는 유일 색인, `CallRepository` 메서드 5개만, 9c 전 실행기 `CALLING_DISABLED`)은 spec이 "예시"로 둔 내부 구조이거나 18장 PR 경계 안이라 spec을 고치지 않는다(I-34). 이번 spec 수정 두 곳(18장 문장, 16.1 행)은 QA 질문·I-28 빠짐을 맞춘 문서 정리다.

### 2. 지적 목록

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 경미 | `docs/specs/KAN-56/spec.md` 16.1 표 | I-28, spec 16.1 | 9b가 기대를 바꾼 기존 테스트 `tests/api/test_messages.py::test_llm_receives_tools_and_timeout`(도구 이름 집합에 `request_call`)이 16.1 표에 없다. Dev가 PR 본문·상태 파일 "기록할 것"에 ①로 적었다 | 고침 `caddc85`: 16.1에 행 하나, 변경 이력 행 |

#### 제안 (문서 근거 없음, 기록만)

- S-1: 하네스 공용 코드(`harness/registry.py`, `harness/approvals.py`)가 통화 기능의 `CallCard`를 직접 안다(spec 4.3이 정한 구조라 지적 아님). 같은 꼴의 기능 도구가 더 생기면 미리 보기 결과에 "초안에 붙일 값"을 일반화하는 작은 프로토콜로 바꾸는 것을 검토할 만하다.
- S-2: 9b에서 스위치를 켠 채 통화 승인을 허용하면 결과 코드와 알림이 `CALLING_DISABLED`("통화 기능이 꺼져 있어")다. 9c가 승인 분기로 바꿀 때까지의 임시 동작이고 스위치 기본 꺼짐이라 배포 영향은 없다. 9c 리뷰에서 이 경로가 쓰이지 않게 됐는지 본다.

### 3. 문서 대조표

| spec | 결과 | 확인 |
| --- | --- | --- |
| 2장 바뀌는 파일 (9b 줄) | 맞음 | `orm.py` `CallRow`, `0008_calls.py`, `repositories.py` `SqlCallRepository`, `ports.py` `CallRepository`·`UnitOfWork.calls`, `staging.py`, `call_service.py`(새), `tools/call_tools.py`(새), `registry.py`, `policy.py`, `approvals.py`, `chat_service.py`, `system_prompt.py`, `container.py` |
| 3.2 상태 (진행 중·하루 5통 셈) | 맞음 | `active()`는 `ACTIVE_CALL_STATUSES`(DIALING·IN_PROGRESS·TAKEN_OVER), `count_placed()`는 `start <= placed_at < end`라 `ENDED`도 셈. 색인 WHERE 문자열과 도메인 집합이 같음은 QA 색인 테스트(3×3 조합, 진행 중 아닌 상태 여러 개 됨)로 확인 |
| 3.4 요청 검사 순서 | 맞음 | `check_request` = `check_static`(1~5) → 읽기 전용 작업 단위 하나로 진행 중·오늘 수 → `check_state`(6~8). 순서는 Dev 단위·QA 인수(정적이 상태보다 먼저, 20:00 + 5통 + 진행 중 → `CALL_IN_PROGRESS`) |
| 4.1 인자 | 맞음 | 스키마 `properties` 7개, `required` 4개, 발신번호 인자 없음, 모르는 키는 `parse_request`가 읽지 않아 버려짐(`caller_id`·`from_number`가 어디에도 저장 안 됨, QA) |
| 4.2 규칙 0·규칙 4 | 맞음 | `policy.py`: 규칙 1 다음, 규칙 2 앞에 `user_turn_only and UNATTENDED → DENY`(승인 요청 없음), 규칙 4에 `not user_turn_only`. `ALLOWED`+`CONVERSATION` 행이 있어도 `ASK`(QA). `TurnOrigin`은 `USER`·`UNATTENDED` 둘뿐이라 빠진 경로 없음 |
| 4.3 미리 보기·초안 | 맞음 | 대기 상한(1번)이 먼저, `preview` → `check_request`(별도 읽기 작업 단위, `StagedUnitOfWork.calls`는 예외), `_run`이 `CallRejectedError`를 `{"error": tool_code, "message"}`로 바꿈(9a S-1 해결, 미리 보기·실행 모두). 초안 `tool_input = {"call_id"}`, `target_title = callee_name`, `ttl = 30분`, `call = CallCard`. LLM 결과에 `kind: "CALL"`, 번호 없음 |
| 4.4 저장 | 맞음 | `_apply` 한 트랜잭션에서 활동 기록 → (초안마다) 통화 행 `REQUESTED`(`approval_id = draft.id`, `created_at = saved_at`) → 승인 요청. 거절 응답이면 초안을 버려 통화 행도 없음. 알림 순번 충돌 다시 하기(`_apply_with_retry`)는 롤백 뒤 같은 초안으로 다시 저장해 중복 없음(`messages.add`가 먼저 flush하므로 순번 충돌은 통화 행 저장 전에 `SeqConflictError`로 남) |
| 4.5 결과 코드 | 맞음 | 3.4의 8개 코드는 도구 결과(HTTP 201·SSE에 `error` 이벤트 없음, QA), 사용자 없는 턴은 기존 `TOOL_DENIED` |
| 4.6 프롬프트 | 맞음 | 네 줄이 spec 문장과 글자까지 같음, 고정 블록 끝에 붙어 날짜 블록·캐시 규칙 그대로(`test_time_and_prompt.py` 바뀜 없음) |
| 5장 API | 해당 없음 | 9c·10b. 9b에서 승인 API로 통화 승인을 결정하면 기존 실행 경로가 `run` → `CALLING_DISABLED`(걸지 않음, 통화 `REQUESTED` 그대로) |
| 10.1 테이블 | 맞음 | 칼럼 24개 이름·길이·NULL·기본값(`share '[]'`, `event_seq 0`)이 표와 같음. `approval_id` UNIQUE는 이름 있는 유일 색인 `ux_calls_approval`(①). 시각 칼럼은 기존 마이그레이션과 같은 `sa.DateTime()` + ORM `UtcDateTime` |
| 10.1 색인 | 맞음 | `ix_calls_user_placed`, `ix_calls_status_ended`, `ux_calls_user_active`(유일, `sqlite_where`·`postgresql_where` 둘 다). 로컬 PostgreSQL 16에서 `pg_indexes.indexdef`가 부분 유일 색인, 둘째 진행 중 행·`REQUESTED → DIALING` UPDATE를 DB가 거절(QA `test_ac27_4_db_*`, Dev `test_call_repository.py` `[sqlite]`·`[pg]`) |
| 10.2 마이그레이션 번호·downgrade | 맞음 | `0008_calls`, `down_revision = 0007_todo_reminder`(지금 main head도 0007, 겹침 없음). `downgrade`는 색인 넷 → 테이블. SQLite: `test_0008_adds_calls_table_and_downgrade_drops_it`(0007 → 0008 → 0007, `_diff == []`). PostgreSQL: `test_migrations_pg.py` 빈 DB 올리기 = ORM 메타데이터, `base`까지 내리고 다시 올리기 |
| 10.3 저장소 | 맞음 | `add`·`get`(사용자 범위)·`get_by_approval`·`active`·`count_placed` 5개. 나머지는 쓰는 PR에서(예시, ①) |
| 10.4 경합 | 해당 없음 | #1~#3은 9c(승인 분기). #8(미리 보기 판단은 안내일 뿐)은 9b 동작대로: 미리 보기는 읽기만 하고 승인 때 다시 검사는 9c |
| 11장 시계·시간대 | 맞음 | `now`는 주입 `Clock`, 하루 범위·09~20시는 KST(`call_day_bounds`). QA가 UTC 날짜와 KST 날짜가 다른 경계(KST 00:00 = UTC 전날 15:00)를 확인 |
| 12장 환경 변수 | 맞음 | `CALLING_ENABLED`(9a) → `CallService(enabled=…)`. `CALL_TICK_SECONDS`는 10a |
| 13장 로그 (POL-62) | 맞음 | 새 로그 줄 없음. 하네스·통화 서비스·도구에 로거 없음. DEBUG 전체 캡처에 번호 다섯 꼴·상대 이름·용건 없음(Dev `test_logs_hold_no_number_or_task`, QA). 거절 메시지는 고정 문장(`{칸 이름}`은 인자 이름, `{분류}`는 분류 이름)이라 입력을 되풀이하지 않음 |
| 14장 비기능·아키텍처 | 맞음 | `call_service.py`·`call_tools.py`는 `fastapi`·`sqlalchemy`를 가져오지 않음(`test_architecture.py` 통과). 의존 방향: 하네스 → `call_service`(application 안), `call_service` → `ports`·`call_rules`·domain. 순환 없음(`approvals.py`는 `TYPE_CHECKING`만) |
| 16장 AC 매핑 (9b 행) | 맞음 | `AC27-1`(요청)·`AC27-3`·`AC27-4`(요청)·`AC27-8`(요청)·`AC27-9` → `tests/acceptance/test_ac27_call_request.py`(QA 97개). `approval_helpers.ask_call`은 QA가 더함(16.2) |
| 16.1 기존 테스트 영향 | 맞음 (R-1 고침) | `test_registry.py`, `test_ac18_real_model.py`(7 → 8), `test_time_and_prompt.py`(바뀜 없음). 빠졌던 `test_messages.py` 행을 더함 |
| 18장 PR 경계 | 맞음 (SQ-9b-1 고침) | 9b 줄 담는 것 그대로. 문장 "9b~12a"를 5.2 표에 맞춰 "9c~12a"로(4장) |
| 크기 (D-9, I-29, I-41) | 400 넘음, 리드 ③ 예외 | 테스트를 뺀 `app/` **496줄 추가, 13줄 삭제**. spec 예상 약 370 → **1.34배**. 커밋 경계와 나누지 않은 이유가 PR 본문 "크기"에 있음(저장소·마이그레이션 263 / 게이트·레지스트리 85 / 도구·미리 보기 131 / 대화 저장·프롬프트 17). spec 18장 나눌 곳(도구·프롬프트를 9c로)을 쓰면 9b의 AC를 9b에서 시험할 수 없어 쓰지 않음. 리드가 ③으로 받아들임 |

#### 15장 운영 환경에서 달라지는 것 (I-45)

| 항목 | 9b에서 | 결과 |
| --- | --- | --- |
| 스위치 | 기본 꺼짐(`test_ac27_8_default_settings_have_calling_off`), 꺼짐이면 모든 요청 `CALLING_DISABLED`·승인 요청 0. 배포 뒤 사람 확인은 운영 환경 없음 | 맞음 / 배포 뒤 확인은 남은 위험 1 |
| 통화 작업 | 10a | 해당 없음 |
| 한 통 규칙 | SQLite 부분 색인과 PostgreSQL 부분 유일 색인 모두 로컬에서 확인(리뷰도 `-m pg` 다시 돌림). 동시 승인 경합 #2·#3은 9c | 맞음 |
| 30일 지우기 | 10b | 해당 없음 |
| `place` 실패 | 9c | 해당 없음 |
| 시간대 | 서버 UTC·판단 KST 경계(QA) | 맞음 |
| 진행 폴링 | 10b·12a | 해당 없음 |

### 4. QA spec 질문 처리

| ID | 질문 | 결정 | 반영 |
| --- | --- | --- | --- |
| SQ-9b-1 | spec 18장 "9b~12a 사이 … '이 대화 동안 허용'은 400"과 5.2 표 "(PR 9c)"가 다름. 9b는 `CONVERSATION`·`ONCE` 모두 200·`CALLING_DISABLED`·통화 `REQUESTED` | 리드 ① 문서 맞춤: 5.2 표가 맞다. 18장을 "9c~12a"로 고치고 9b 동작을 한 문장 더함(두 허용 모두 200, 걸지 않음, 대화 범위 허용은 다음 요청에 안 쓰임 — QA 테스트로 확인된 것만) | `caddc85` spec 18장, 변경 이력 행. wiki 사본(Confluence·Notion의 KAN-56 spec)은 리드가 merge 뒤 공용 표와 함께 고친다 |

QA 하네스 요청: 없음. QA가 쓴 CLAUDE.md "통화 요청 만들기 (KAN-56 9b)" 줄을 코드와 대조했다(`Settings(..., calling_enabled=True)`, `uow.calls.get_by_approval`, `Call(...)` 위치 인자 순서, `TurnOrigin.UNATTENDED`, 9c 전 `CALLING_DISABLED`). 맞음.

### 5. 리드가 짚은 것

| 확인할 것 | 결과 | 근거 |
| --- | --- | --- |
| 번호가 모델·승인 요청·활동 기록·로그에 가지 않음 | 맞음 | 모델: `_ask` 결과는 `approval_required`·`approval_id`·`title`(상대 이름)·`message`·`kind`뿐, 거절은 고정 문장. 시스템 프롬프트에 번호 없음. 승인 요청: `tool_input = {"call_id"}`, 입력 길이 검사도 `tool_input`에. 활동 기록: 기존대로 입력을 남기지 않고 대상 제목만(상대 이름, SQ-8). `CallCard`(번호 있음)는 메모리 초안에만 있고 적용 때 `calls.callee_number`로만 저장, 로그·SSE·응답 어디에도 직렬화하지 않음(`_dumps`에 들어가는 값에 없음). 로그: 새 로그 줄 없음, DEBUG 캡처 테스트 둘. 대화에 남는 번호는 사용자가 쓴 메시지뿐(W-8) |
| 사용자 없는 턴 | 맞음 | 규칙 0이 규칙 2보다 먼저라 `DENY`(`TOOL_DENIED`), 미리 보기도 초안도 없음(`test_unattended_call_is_denied_without_preview_or_draft`), 스위치 켬·끔·대화 범위 허용 행 있음 모두(QA 4개) |
| "이 대화 동안 허용" | 맞음 | 규칙 4가 `user_turn_only`를 건너뜀(단위), 대화 범위 허용 행이 있어도 새 요청은 `ASK`·`PENDING`, 9b 승인 API에서 `CONVERSATION`을 골라도 다음 요청은 다시 묻고 걸리지 않음(QA). 400은 9c(SQ-9b-1) |
| 트랜잭션 순서 | 맞음 | 통화 행은 승인 요청과 같은 적용 트랜잭션, 승인 요청보다 먼저(spec 4.4). 대기 상한·거절 응답·도구 호출 뒤 LLM 실패 모두 통화 행 0(QA 원자성 3개). 다시 하기는 롤백 뒤 새 트랜잭션 |
| 마이그레이션 downgrade | 맞음 | 3장 10.2 행. SQLite 0008 왕복, PostgreSQL `base` 왕복 |
| 한 통 부분 유일 색인 (sqlite·pg) | 맞음 | 3장 10.1 색인 행. ORM과 마이그레이션이 같은 `text(...)` 조건, 비교 `_diff == []` |
| `CallRejectedError` → 도구 결과 | 맞음 | `_run`의 `except CallRejectedError`(미리 보기·실행). HTTP 400으로 새지 않음: 8개 코드 모두 201·도구 결과(QA), 스트림에서도 `error` 이벤트 없음 |

### 6. 테스트 숫자 (리뷰가 main merge 뒤 직접 실행)

```bash
uv run pytest -q                                   # 2452 passed, 554 deselected (QA 2432 + main KAN-55 PR 2의 20)
TEST_PG_URL=postgresql+psycopg://postgres:postgres@localhost:5432/postgres \
  uv run pytest -q -m pg                           # 143 passed, 2863 deselected (로컬 PostgreSQL 16)
uv run ruff check . && uv run ruff format --check .   # 통과
```

건너뛰기·xfail 없음(`-m pg`는 건너뜀이 있으면 실패하는 conftest 규칙). 리뷰가 고친 것은 문서뿐이라 테스트를 더하지 않았다. 화면은 바뀌지 않아 CI `ui`로 본다.

AC 밖 spec 동작의 테스트: W-5(대기 중 요청이 있어도 새 요청), W-6(이름에 숫자), 3.4 순서, 하루 경계(KST 자정), 사용자별 셈, 한 턴에 거절 하나·통과 하나, 대기 상한이 먼저, `StagedUnitOfWork.calls` 예외, 9c 전 승인 경로 — 모두 Dev 단위 또는 QA 인수에 있다. I-31(uuid `id`로 순서 정하기): 새 앱 코드·테스트에 없음. 흔들린 테스트(I-42): 없음.

### 7. 남은 위험, 사람이 merge 전에 확인할 것

1. 스위치 기본 꺼짐의 배포 뒤 확인(대화로 요청해 "꺼져 있어" 답)은 운영 환경이 없어 확인 못 함(15장).
2. 9b~9c 사이에 스위치를 켜고 통화 승인을 허용하면 승인 요청은 `ALLOWED`, 통화 행은 `REQUESTED`로 남아 다시 결정될 길이 없다(QA 남은 위험 1). 스위치 기본 꺼짐이라 실제로는 생기지 않는다. W-15 30일 지우기(10b)가 이런 행도 지운다.
3. 9a 남은 것(사람 결정 H-1 `caller_name` 금지 낱말 미검사, S-2 결합 문자 우회)은 그대로(막지 않음).
4. D-4: 결론 "merge 가능", 사람 결정 항목 없음, QA 결함 0. 리뷰 커밋의 CI 결과는 8장.

merge 방법: squash 권장(`KAN-56: … (#58)`). merge 뒤: 리드가 이 PR 상태 파일의 "기록할 것"(SQ-9b-1 결정, R-1 포함)을 공용 표에 모으고 KAN-56 spec wiki 사본(18장 문장, 16.1 행, 변경 이력)을 고친다. 9c는 이 merge 뒤 main에서 자른다. 마이그레이션 번호: KAN-54 7a·KAN-55 PR 3이 이 PR보다 늦게 merge되면 그쪽이 다음 번호(0009~)로 정한다(spec 10.2).

### 8. CI 실행·리포트 링크

| 무엇 | 링크 |
| --- | --- |
| CI (리뷰 커밋 `8230ab8`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49585556111 (`test`, `pg`, `ui`, `allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49585556103 (`image-build` success). 이 줄을 더한 커밋도 CI를 다시 확인 |
| 테스트 리포트 | CI `allure-report` 잡 산출물 |
