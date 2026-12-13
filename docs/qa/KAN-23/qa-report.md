작성: QA Agent · 2026-12-13 · 대상: PR #18 (`agent/dev-KAN-23-1`, PR 1/2) · Jira: KAN-23 · 기준: spec `docs/specs/KAN-23/spec.md` 4·6·7·8장(8장 표의 PR 1 행), 정책서 POL-8·POL-39·8장 `SEND_IN_PROGRESS` 행, 기획서 `docs/planning/01-requirements.md`(AC5-3), 설계서 `docs/design/harness.md` 7장

## 1. 결론

PR 1 범위 수용 기준 **13개 중 13개 통과**(H-1~H-12, H-17). 인수 테스트 대상(H-1, H-2, H-3, H-5, H-6, H-7)은 새 인수 테스트 9개로 확인했고 모두 통과. unit·api 대상(H-4, H-8~H-12, H-17)은 Dev 테스트를 이름으로만 골라 실행했고 모두 통과. 코드 결함 0건, 문서 문제(spec 질문) 0건, 하네스 요청 0건.

QA는 애플리케이션 코드(`app/`)와 Dev의 단위·API 테스트 코드를 읽지 않았다. 기대값은 위 문서에서만 가져왔고, 하네스는 `tests/conftest.py`, `tests/acceptance/helpers.py`, CLAUDE.md "가짜 어댑터 사용법", PR #18 본문 "QA에 넘길 것"에 적힌 방법(`FakeStep(wait=threading.Event())`, 파일 SQLite `settings` 덮기, `SendLeaseRow` import 경로와 `container.uow_factory()`)만 썼다.

(PR 2) 부분(활동 기록 `CANCELLED`·`TARGET_MISSING`, H-13~H-16)은 이번 범위가 아니다.

## 2. H별 결과

| ID | 테스트 | 결과 | 비고 |
| --- | --- | --- | --- |
| H-1 (P-1) | `tests/acceptance/test_h_harness_concurrency.py::test_h1_other_user_patch_is_not_blocked_while_llm_waits` | 통과 | 파일 SQLite. A의 각본 `add_todo` → `FakeStep(wait)`. A가 두 번째 LLM 호출에서 기다리는 동안 B의 `PATCH {title}` 200, 1초 안(실측 수 ms), 그 시점에 A 요청은 아직 진행 중. 놓은 뒤 A 201, A의 할 일 1개 |
| H-2 (POL-39) | `test_h2_same_user_second_send_same_conversation_gets_409`, `test_h2_same_user_other_conversation_also_gets_409`, `test_h2_after_first_send_finishes_user_can_send_again` | 통과 | 두 번째 요청 409 `SEND_IN_PROGRESS`, 문구는 정책서 8장과 같음, FakeLlm 호출 수 1, 두 번째 메시지 저장 안 됨(사용자 메시지 1개 = 사용량 1). 다른 대화로 보내도 409(SQ-5 사용자 단위). 첫 요청이 끝나면 전송 표시 0개, 다시 보내면 201 |
| H-3 | `test_h3_different_users_send_at_the_same_time_both_201` | 통과 | 두 사용자 요청이 동시에 LLM에서 기다린 것(호출 2번)을 확인한 뒤 놓음 → 둘 다 201, 각자 메시지 저장 |
| H-4 | Dev `tests/api/test_harness_flow.py::test_h4_expired_lease_does_not_block`, `test_h4_live_lease_blocks_until_it_expires` | 통과 | spec 매핑대로 api. 이름으로만 실행 |
| H-5 (POL-8, AC5-3) | `test_h5_llm_error_after_add_todo_saves_nothing_and_frees_lease` | 통과 | 각본 `add_todo` → `FakeStep(error=TimeoutError())` → 503 `LLM_UNAVAILABLE`, 할 일 0개, 메시지 0개, `SendLeaseRow` 0개, 시계를 움직이지 않고 다시 보내면 201. 활동 기록 부분은 PR 2 |
| H-6 (DH-4, W-4) | `test_h6_group_with_missing_target_is_skipped_other_groups_applied`, `test_h6_skip_is_logged_without_todo_id_or_title` | 통과 | 각본 `update_todo{X}` → (대기 중 `DELETE /v1/todos/X` 204) → `add_todo{Y}` → 텍스트 → 201, 목록은 Y 하나. `app.chat` 로그에 `tool group skipped reason=target_missing tool=update_todo`(spec 7장), 모든 로그에 X의 id·제목·새 제목 없음. 활동 기록 부분은 PR 2 |
| H-7 (필드 단위) | `test_h7_field_level_update_keeps_screen_title_and_assistant_due_date` | 통과 | 각본 `update_todo{X, due_date}` 대기 중 `PATCH {title}` 200 → 적용 뒤 제목은 화면 값, 기한은 비서 값 |
| H-8 (P-2) | Dev `tests/unit/test_chat_service_stages.py::test_h8_limit_is_counted_again_at_apply` | 통과 | 이름으로만 실행 |
| H-9 (P-3) | Dev `test_chat_service_stages.py::test_h9_seq_conflict_retries_once`, `test_h9_second_seq_conflict_fails_and_saves_nothing` | 통과 | 이름으로만 실행 |
| H-10 | Dev `test_chat_service_stages.py::test_h10_list_in_same_message_sees_staged_todo` | 통과 | 이름으로만 실행 |
| H-11 | Dev `tests/unit/test_staging.py` 전체 | 통과 | 13개 |
| H-12 | Dev `tests/unit/test_migrations.py` 전체 | 통과 | 5개 |
| H-17 | Dev `tests/api/test_web_static.py::test_screen_texts_match_policy_table` | 통과 | 정책서 8장 `SEND_IN_PROGRESS` 행 문구는 QA가 spec 4.1·4.7과 직접 대조해 같음을 확인 |
| 회귀 | 전체 `uv run pytest -q` | 통과 | 기존 테스트 전부 통과 |

## 3. 결함과 질문

- 코드 결함: 없음.
- spec 질문: 없음.
- 하네스 요청: 없음. 아래는 막히지 않은 참고 사항이다(G4 조건 아님).
  - PR 본문은 스레드 요청에 `Background` 도우미를 쓰라고 하지만 그 도우미는 Dev 테스트 파일(`tests/api/test_harness_flow.py`) 안에 있어 QA가 읽을 수 없다. QA는 같은 이름의 작은 도우미를 인수 테스트 파일 안에 따로 만들었다. 공용 `tests/acceptance/helpers.py`나 `tests/conftest.py`로 옮기면 다음 동시성 테스트가 편하다.
  - CLAUDE.md "가짜 어댑터 사용법" 표에 아직 `FakeStep(wait=...)`, 파일 SQLite `settings` 덮기, `SendLeaseRow` 넣기 행이 없다(PR 본문은 오케스트레이터 몫이라고 적음). README에는 같은 이름의 절이 없다.

## 4. 남은 위험

- 동시성은 SQLite 파일 DB, 한 프로세스 안의 스레드 2개로만 확인했다. 운영 PostgreSQL·여러 파드에서의 전송 표시 경쟁(같은 순간 INSERT 충돌)과 `pg_advisory_xact_lock`은 CI에 PostgreSQL이 없어 확인하지 않았다(PR 본문 해석 12).
- H-6 로그 확인은 pytest `caplog`(루트 로거)로 모았다. 운영 로그 포맷터가 덧붙이는 필드(요청 로그 등)에 id가 섞이는지는 요청 로그 기존 AC5-4 테스트 범위다.
- 전송 표시 개수 확인은 문서에 적힌 `SendLeaseRow`와 `uow.session`을 써서 DB를 직접 센다. 표시 테이블 이름·ORM 이름이 PR 2에서 바뀌면 이 확인도 고쳐야 한다.
- 각 동시성 테스트의 대기 상한은 5초, FakeStep 자체 상한은 10초다. 실제 실행은 테스트당 0.05초 안팎이다. 로컬에서 15번 반복 실행해 15번 모두 9개 통과했다(흔들림 없음).

## 5. 실행 명령과 숫자

- `uv run pytest tests/acceptance/test_h_harness_concurrency.py -q` → 9 passed (0.48s). 15번 반복 → 15번 모두 9 passed
- `uv run pytest -q -k "test_h4 or test_h8 or test_h9 or test_h10 or test_screen_texts_match_policy_table" tests/unit tests/api` → 7 passed, 202 deselected
- `uv run pytest -q tests/unit/test_staging.py` → 13 passed (H-11)
- `uv run pytest -q tests/unit/test_migrations.py` → 5 passed (H-12)
- `uv run pytest -q -m ui tests/ui/test_send_in_progress.py` → 1 passed (참고, 4.7 화면)
- `uv run pytest -q` → 309 passed, 1 skipped, 56 deselected (QA 테스트 9개 포함)
- `uv run ruff check . && uv run ruff format --check .` → 통과

## PR 2

작성: QA Agent · 2026-12-13 · 대상: PR #22 (`agent/dev-KAN-23-2`, PR 2/2) · Jira: KAN-23 · 기준: spec `docs/specs/KAN-23/spec.md` 5·6·7·8장(8장 표의 PR 2 행: H-13~H-16, H-5·H-6의 "(PR 2)" 부분), 정책서 POL-37·POL-38·POL-17·POL-8, 설계서 `docs/design/harness.md` DH-2·DH-5·DH-7

### 1. 결론

PR 2 범위 수용 기준 **6개 중 6개 통과**(H-13, H-14, H-15, H-16, H-5 기록, H-6 기록). 인수 테스트 대상(H-15, H-5·H-6의 활동 기록)은 새 인수 테스트로 확인했고, unit·api 대상(H-13, H-14, H-16)은 Dev 테스트를 이름으로만 골라 실행해 모두 통과한 데 더해 공개 API 경로의 인수 테스트도 추가했다. 새 인수 테스트 19개 모두 통과. 코드 결함 0건, spec 질문 0건, 하네스 요청 0건. PR 1 인수 테스트(9개)와 KAN-28 인수 테스트(`test_ac10_briefing.py`, `test_ac11_upcoming.py`)는 고치지 않은 채 통과한다.

QA는 애플리케이션 코드(`app/`)와 Dev의 단위·API 테스트 코드를 읽지 않았다. 기대값은 위 문서에서만 가져왔고, 하네스는 `tests/conftest.py`, `tests/acceptance/helpers.py`, CLAUDE.md "가짜 어댑터 사용법", PR #22 본문 "QA에 넘길 것"에 적힌 방법(`ActivityRecordRow` import 경로와 읽기·넣기 코드, `policy.DECISIONS`를 앱 생성 전에 `monkeypatch`, `container.todo_service.add`)만 썼다. Dev 테스트는 `pytest -k`로 이름만 골라 실행했다.

### 2. H별 결과

새 테스트 파일: `tests/acceptance/test_h_activity_records.py`(17개). 기존 파일 `tests/acceptance/test_h_harness_concurrency.py`에 2개 추가(PR 1 테스트는 그대로).

| ID | 테스트 | 결과 | 비고 |
| --- | --- | --- | --- |
| H-15 (POL-38) | `test_h15_successful_request_records_risk_decision_target_and_state` | 통과 | 한 응답에 `add_todo`, `list_todos`, `delete_todo{X}` → 201, 기록 3건, 같은 `request_id`, `seq` 1·2·3. (WRITE, ALLOW, OK, APPLIED, 새 할 일 id·제목) / (READ, ALLOW, OK, NOT_APPLICABLE) / (IRREVERSIBLE, ALLOW, OK, APPLIED, X의 id와 **지우기 전 제목**) |
| H-15 | `test_h15_write_tools_complete_and_update_are_recorded_as_applied` | 통과 | `complete_todo`, `update_todo` 모두 WRITE·ALLOW·OK·APPLIED, `update_todo`의 `target_title`은 실행 결과 제목(고친 제목) |
| H-15 | `test_h15_kan28_read_tools_are_read_allow_not_applicable` | 통과 | spec 5.2: `get_briefing`, `list_upcoming`은 READ·ALLOW, NOT_APPLICABLE |
| H-15 | `test_h15_input_error_records_error_code_not_applicable` | 통과 | `add_todo{" "}` → `result_code`는 도구 결과의 `error` 코드, NOT_APPLICABLE, 할 일 없음 |
| H-15 | `test_h15_record_times_are_attempt_and_finalize_times` | 통과 | `attempted_at` = 고정 시계, `finalized_at >= attempted_at` |
| H-15 | `test_h15_records_are_per_user` | 통과 | bob의 도구 호출은 bob 기록만, alice 기록 0건 |
| POL-38 칼럼 | `test_h15_activity_table_has_only_spec_columns`, `test_h15_records_do_not_store_message_or_tool_input` | 통과 | 테이블 칼럼 = spec 5.3 표 14개. 메시지 본문과 도구 입력값(기한)이 어느 칼럼 값에도 없음 |
| POL-17 로그 | `test_h15_logs_during_tool_run_have_no_todo_titles_or_ids` | 통과 | `caplog` DEBUG(루트)로 도구 4종 실행(왕복 2번) 동안의 모든 로그를 모아, 할 일 제목 3개·메시지 본문·할 일 id 전부 없음 |
| H-5 (기록, POL-8) | `test_h5_llm_error_after_add_todo_records_one_cancelled_activity` | 통과 | `add_todo` → `FakeStep(error=TimeoutError())` → 503, 할 일 0개, 기록 1건 `CANCELLED`(add_todo, WRITE, ALLOW, `result_code` OK, `target_title` "우유 사기") |
| H-6 (기록, DH-4) | `test_h6_missing_target_is_recorded_as_target_missing` | 통과 | 파일 SQLite·`FakeStep(wait)` 각본 그대로. 그 요청의 기록 `update_todo{X}` → `TARGET_MISSING`(target X), `add_todo{Y}` → `APPLIED`(target Y, 제목 Y) |
| H-13 (POL-37) | Dev `test_registry.py::test_h13_unknown_tool_keeps_code`, `test_h13_denied_or_ask_tool_is_not_run[DENY-TOOL_DENIED]`, `[ASK-TOOL_NEEDS_APPROVAL]`, `test_unknown_and_unlisted_tools_are_denied`, `test_activity.py::test_h13_denied_tool_is_recorded_and_not_run`, `tests/api/test_activity_records.py::test_h13_unknown_tool_is_recorded_as_deny` | 통과 | 이름으로만 실행 |
| H-13 (인수 추가) | `test_h13_unknown_tool_returns_unknown_tool_and_is_recorded_deny`, `test_h13_registered_tool_removed_from_decision_table_is_denied_and_not_run`, `test_h13_registered_tool_missing_from_decision_table_is_denied` | 통과 | 등록 안 된 도구 → `{"error": "UNKNOWN_TOOL", "message": "알 수 없는 도구예요."}`, 기록 `risk=None, DENY, UNKNOWN_TOOL, NOT_APPLICABLE`. `DECISIONS["delete_todo"]=DENY` → `{"error": "TOOL_DENIED", "message": "이 도구는 쓸 수 없어요."}`, X가 지워지지 않음(실행 안 됨), 기록 IRREVERSIBLE·DENY. 표에서 `add_todo`를 빼면 `TOOL_DENIED`, 할 일 없음 |
| H-14 (DH-7) | Dev `test_tools.py::test_h14_list_todos_caps_at_fifty`, `test_h14_list_todos_fifty_is_not_truncated`, `test_result_cap_comes_from_setting`, `test_registry.py::test_tool_result_cap_setting` | 통과 | 이름으로만 실행 |
| H-14 (인수 추가) | `test_h14_list_todos_with_51_returns_50_truncated_total_51`, `test_h14_list_todos_with_50_is_not_truncated`, `test_h14_list_upcoming_uses_the_same_cap`, `test_h14_cap_comes_from_tool_result_cap_setting` | 통과 | 51개 → 50개·`truncated: true`·`total: 51`, 저장된 할 일은 51개 그대로. 50개 → `truncated: false`·`total: 50`. `list_upcoming`(오늘 마감 51개)도 50개 상한. `tool_result_cap=3` → 3개 |
| H-16 (DH-5) | Dev `tests/api/test_activity_records.py::test_h16_old_records_are_deleted_when_user_sends`, `test_h16_failed_request_also_deletes_old_records`, `test_retention_days_come_from_setting`, `test_registry.py::test_activity_retention_setting` | 통과 | 이름으로만 실행 |
| H-16 (인수 추가) | `test_h16_old_records_are_deleted_on_send_other_users_kept` | 통과 | alice 91일 전·정확히 90일 전, bob 91일 전 기록을 넣고 alice가 도구 없는 메시지 → alice 91일 기록만 지워지고 90일 기록과 bob 기록은 남음(`attempted_at < now - 90일`) |
| 회귀 | PR 1 인수 테스트 9개, KAN-28 인수 테스트(AC10·AC11) 24개, 전체 `uv run pytest -q` | 통과 | PR 1·KAN-28 인수 테스트 파일은 이 PR에서 바뀌지 않았다(`git diff main -- tests/acceptance`에는 QA의 추가분만) |

### 3. 결함과 질문

- 코드 결함: 없음.
- spec 질문: 없음.
- 하네스 요청: 없음. 아래는 막히지 않은 참고 사항이다(G4 조건 아님).
  - 활동 기록 읽기·넣기(`ActivityRecordRow`), 판단표 바꾸기(`policy.DECISIONS`, `Decision` import 경로)는 PR 본문에만 있다. merge 뒤 CLAUDE.md "가짜 어댑터 사용법" 표에 옮기면 다음 QA가 PR 본문을 찾지 않아도 된다.
  - `container.todo_service.add`가 만든 할 일을 돌려주는지 CLAUDE.md에 없어서, QA는 id를 `GET /v1/todos`로 찾았다.
  - spec이 정하지 않은 값(예외로 끝난 도구의 `result_code`, 읽기 도구의 대상 칼럼)은 PR 본문 해석 3·5에 따른 Dev 동작이고, QA는 검사하지 않았다.

### 4. 남은 위험

- POL-38 "본인만 볼 수 있다"는 조회 API가 다음 증분(SQ-4)이라 확인하지 못했다. 지금은 저장 시 `user_id`가 요청 사용자와 같은 것만 본다.
- 활동 기록 확인은 문서에 적힌 ORM `ActivityRecordRow`와 `uow.session`으로 DB를 직접 읽는다. 조회 API가 생기면 공개 API로 바꿔야 한다.
- 로그 확인은 pytest `caplog`(루트 로거, DEBUG)로 모았다. 운영 로그 포맷터가 붙이는 필드는 기존 AC5-4 테스트 범위다.
- H-6 기록은 PR 1과 같이 SQLite 파일 DB, 스레드 2개로만 확인했다(PostgreSQL 없음).
- 로컬에서 두 H 파일(28개)을 10번 반복 실행해 10번 모두 통과했다.

### 5. 실행 명령과 숫자

- `uv run pytest -q tests/acceptance/test_h_activity_records.py` → 17 passed
- `uv run pytest -q tests/acceptance/test_h_harness_concurrency.py` → 11 passed (PR 1의 9개 + PR 2 기록 2개)
- 위 두 파일 10번 반복 → 10번 모두 28 passed
- `uv run pytest -q -k "h13 or h14 or h15 or h16 or result_cap or retention or unknown_and_unlisted" tests/unit tests/api` → 16 passed, 306 deselected (Dev 테스트, 이름으로만)
- `uv run pytest -q tests/acceptance` → 144 passed
- `uv run pytest -q tests/acceptance/test_ac10_briefing.py tests/acceptance/test_ac11_upcoming.py` → 24 passed (KAN-28)
- `uv run pytest -q` → 465 passed, 1 skipped, 56 deselected (Dev 446 + QA 19)
- `uv run ruff check . && uv run ruff format --check .` → 통과

### 6. CI와 Allure 리포트

- CI 실행(QA 커밋 `173096a`): https://github.com/psk84/sdlc-prototype1/actions/runs/49111803753 — `test`, `ui`, `allure-report`, `build` 모두 pass
- Allure 리포트: 위 실행의 artifact `allure-report` (`gh run download 49111803753 -n allure-report`로 받아 `index.html`을 연다)
- `summary.json`: total 522, passed 521, skipped 1, status passed
- `data/test-results/*.json` 확인: QA의 새 테스트 19개가 모두 있고 모두 passed, parentSuite `QA 인수`, story는 이름의 H id 그대로(H-5 1개, H-6 1개, H-13 3개, H-14 4개, H-15 9개, H-16 1개), 각 테스트에 issue 링크 `https://psk84.atlassian.net/browse/KAN-23`
