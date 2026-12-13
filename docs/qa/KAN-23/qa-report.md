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
