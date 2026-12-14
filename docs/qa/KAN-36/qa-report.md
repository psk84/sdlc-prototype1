# QA 보고서: KAN-36 spec (KAN-36·KAN-37·KAN-38)

이 spec(`docs/specs/KAN-36/spec.md`)은 PR 6개로 나뉜다(spec 9장 분할 계획). PR마다 아래에 절을 하나씩 더한다.

## PR 1/6 KAN-38 (PR #28)

작성: QA Agent · 2026-12-14 · 대상: PR #28 (`agent/dev-KAN-38`, PR 1/6, 중간 PR) · Jira: KAN-38 · 기준: spec `docs/specs/KAN-36/spec.md` 6장(6.1 R-5, 6.2 R-6), 8장 R-5·R-6 행, 정책서 POL-8·POL-39, `docs/specs/KAN-23/spec.md`(전송 표시 만료 60초)

### 1. 결론

PR 1 범위 항목 **2개 중 2개 통과**(R-5, R-6). 새 인수 테스트 4개(R-6 3개, R-5 1개) 모두 통과. 코드 결함 0건, spec 질문 0건(참고 1건), 하네스 요청 0건(참고 2건).

QA는 애플리케이션 코드(`app/`)와 Dev의 단위·API 테스트 코드를 읽지 않았다. 기대값은 위 문서에서만 가져왔고, 하네스는 `tests/conftest.py`, `tests/acceptance/helpers.py`, CLAUDE.md 7장 "가짜 어댑터 사용법"(파일 SQLite `settings` 덮기, `FakeStep(wait=threading.Event())`, `SendLeaseRow`, `ActivityRecordRow`), PR #28 본문 "QA에 넘길 것"에 적힌 방법만 썼다. Dev 테스트는 `pytest -k`로 이름만 골라 실행했다.

새 테스트가 이 PR의 변경을 실제로 가르는지 보려고, 같은 테스트 파일을 main(`f6fcd6a`, 이 PR 전) 작업 트리에 복사해 돌렸다. 4개 모두 실패했다(첫 요청이 표시를 잃어도 201로 저장됨, R-5에서는 활동 기록 저장 실패 대신 `send lease release failed`가 나고 표시가 남음). PR 브랜치에서는 4개 모두 통과한다.

### 2. 항목별 결과

새 테스트 파일: `tests/acceptance/test_h_lease_ownership.py`(4개). 공통: 파일 SQLite(임시 경로), 모든 스레드·조건 대기 상한 5초(FakeStep 자체 상한 10초보다 짧음), 만료는 `clock.advance(seconds=61)`(만료 60초 + 1).

| 항목 | 테스트 | 결과 | 비고 |
| --- | --- | --- | --- |
| R-6 (spec 6.2, 8장 R-6 행) | `test_r6_first_request_that_lost_its_lease_saves_nothing_and_returns_503` | 통과 | 첫 요청: 각본 `add_todo("우유 사기")` → 두 번째 LLM 호출에서 `FakeStep(wait)`로 막음. `clock.advance(seconds=61)` 뒤 같은 사용자 두 번째 요청(각본 `add_todo("빵 사기")` → 텍스트) 201. 첫 요청을 놓으면 503 `LLM_UNAVAILABLE`. 할 일은 "빵 사기" 하나, 사용자 메시지는 두 번째 것만, 비서 메시지도 두 번째 것만(POL-8). 활동 기록은 요청 2개: 우유 사기 `CANCELLED`, 빵 사기 `APPLIED`(대상 id = 저장된 할 일). 로그 `apply aborted reason=lease_lost`(spec 6.2). 끝나면 전송 표시 0개, 다시 보내면 201 |
| R-6 (6.2 "lease_id가 다르면 아무것도 지우지 않는다") | `test_r6_failed_first_request_does_not_release_the_second_requests_lease` | 통과 | 두 번째 요청도 LLM에서 막아 둔 채 첫 요청을 놓음 → 첫 요청 503, 전송 표시 1개 남음, 같은 사용자 세 번째 요청 409 `SEND_IN_PROGRESS`(POL-39). 두 번째 요청을 놓으면 201, 할 일 "빵 사기" 하나, 표시 0개 |
| R-6 (6.2 `holds`의 `expires_at > now`) | `test_r6_request_whose_lease_expired_without_takeover_also_returns_503` | 통과 | 표시가 만료됐지만 아무도 가져가지 않은 경우도 소유가 아니다 → 503, 할 일 0개, 메시지 0개, 활동 기록 1건 `CANCELLED`, 표시 0개, 다시 보내면 201 |
| R-5 (spec 6.1, 8장 R-5 행) | `test_r5_activity_save_failure_still_releases_lease_so_next_send_is_201` | 통과 | 각본 `add_todo` → `FakeStep(wait, error=TimeoutError())`. 첫 요청이 LLM에서 기다리는 동안 문서에 적힌 `ActivityRecordRow`의 테이블을 지워 활동 기록 저장을 실패시키고, 응답 뒤 테이블을 다시 만듦. 응답 503 `LLM_UNAVAILABLE`, 경고 로그 `activity save failed`(6.1-2, 저장이 실제로 실패했다는 확인), 전송 표시 0개, 할 일 0개, 시계를 움직이지 않은 다음 전송 201(409 아님) |
| R-5 (Dev) | Dev `tests/unit/test_chat_service_stages.py::test_r5_lease_released_even_when_activity_save_fails` | 통과 | 이름으로만 실행 |
| R-6 (Dev) | Dev `tests/unit/test_chat_service_stages.py::test_r6_apply_aborts_when_lease_was_taken_over`, `tests/unit/test_send_lease_repository.py::test_holds_only_own_unexpired_lease` | 통과 | 이름으로만 실행 |
| 회귀 | 기존 인수 테스트 181개, 전체 `uv run pytest -q` | 통과 | 기존 인수 테스트 파일은 이 PR에서 바뀌지 않았다 |

### 3. 결함과 질문

- 코드 결함: 없음.
- spec 질문: 없음. 참고 1건(G4 조건 아님):
  - spec 8장 R-5 행은 테스트 위치를 `tests/unit/test_chat_failure_release.py`로 적었지만 그 파일은 없고, Dev 테스트는 `tests/unit/test_chat_service_stages.py::test_r5_*`에 있다(PR 본문 "새 테스트"에 적힘). 위치만 다르고 검증 내용(503 뒤 바로 다음 전송 201)은 QA 인수 테스트로도 확인했다. Review가 spec 결정 기록에 남길지 판단한다.
- 하네스 요청: 없음. 아래는 막히지 않은 참고 사항이다(G4 조건 아님).
  - R-5의 "활동 기록 저장 실패"는 spec이 Dev 단위 테스트(저장소 `add_many` monkeypatch)로 매핑했다. QA는 앱 내부를 보지 않고 재현하려고 `ActivityRecordRow.__table__`을 `container.engine`에서 잠시 지우는 방법을 썼다. 이 방법은 테이블 이름·ORM이 바뀌면 같이 고쳐야 한다. 실패 주입용 하네스(예: 활동 기록 저장소를 실패하게 하는 픽스처)가 생기면 그쪽으로 바꾸는 편이 낫다.
  - Allure 분류(`tests/allure_support.py`)는 테스트 이름 `test_acN_M_`, `test_hN_`만 story로 잡는다. `test_r5_`, `test_r6_`는 story·Jira 링크 없이 `QA 인수` 층에만 들어간다(I-25 새 스토리 → 리포트 매핑 표). KAN-38을 리포트에 묶으려면 매핑에 한 줄이 필요하다.

### 4. 남은 위험

- 동시성은 SQLite 파일 DB, 한 프로세스 안의 스레드로만 확인했다. 운영 PostgreSQL·여러 파드에서 표시가 넘어가는 경쟁은 CI에 PostgreSQL이 없어 확인하지 않았다.
- R-6에서 첫 요청이 503이 된 원인이 "표시를 잃음"인지 "다른 이유의 실패"인지는 공개 인터페이스로 가를 수 없어, spec 6.2의 로그 줄 `apply aborted reason=lease_lost`로 확인했다(첫 테스트).
- R-5의 실패 주입은 테이블을 지우는 방식이라, 적용·실패 처리 외의 단계(준비 단계)가 활동 기록 테이블을 읽게 바뀌면 이 테스트는 다른 이유로 실패할 수 있다. 그때는 위 하네스 참고처럼 실패 주입 방법을 바꾼다.
- 로컬에서 새 파일과 기존 동시성 파일(15개)을 15번 반복 실행해 15번 모두 통과했다(흔들림 없음). 실행 시간은 파일당 0.5초 안팎이다.

### 5. 실행 명령과 숫자

- `uv run pytest -q tests/acceptance/test_h_lease_ownership.py` → 4 passed (0.43s)
- 위 파일 + `tests/acceptance/test_h_harness_concurrency.py` 15번 반복 → 15번 모두 15 passed
- 같은 파일을 main(`f6fcd6a`) 작업 트리에서 테스트별로 실행 → 4개 모두 failed (이 PR 전 동작을 가른다는 확인)
- `uv run pytest -q -k "test_r5 or test_r6 or test_holds_only_own_unexpired_lease" tests/unit tests/api` → 3 passed, 444 deselected (Dev 테스트, 이름으로만)
- `uv run pytest -q tests/acceptance` → 185 passed
- `uv run pytest -q` → 631 passed, 1 skipped, 85 deselected (Dev 627 + QA 4)
- `uv run ruff check . && uv run ruff format --check .` → 통과

### 6. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/28 |
| CI 실행 (QA 커밋 `5ca4c9d`) | CI https://github.com/psk84/sdlc-prototype1/actions/runs/49200703125 (`test`, `ui`, `allure-report` 모두 success), image-build https://github.com/psk84/sdlc-prototype1/actions/runs/49200703218 (success). PR #28의 Checks 탭에서도 본다 |
| Allure 리포트 | 위 CI 실행의 artifact `allure-report`(14일, `gh run download 49200703125 -n allure-report`), PR 요약 댓글 |

## PR 1 (승인 대기열 백엔드, PR #30)

작성: QA Agent · 2026-12-14 · 대상: PR #30 (`agent/dev-KAN-36-1`, spec 10장 순서 3번 KAN-36 PR 1, 중간 PR) · Jira: KAN-36 (에픽 KAN-21) · 기준: 기획서 S16 `AC16-1`부터 `AC16-9`까지, S17 `AC17-1`부터 `AC17-3`까지, 정책서 POL-27·POL-42~45·8장 에러 표, spec `docs/specs/KAN-36/spec.md` 3~5장, 8장 테스트 매핑, 11장 W-1~W-8

### 1. 결론

이 PR 범위 AC **12개 중 12개 통과**(`AC16-1`~`AC16-9`, `AC17-1`~`AC17-3`). `AC16-10`(화면 승인 영역)은 spec 8장대로 마지막 화면 PR에서 확인한다. 새 인수 테스트 38개 모두 통과. 코드 결함 0건, spec 질문 0건, 하네스 요청 0건(참고 2건, G4 조건 아님).

QA는 애플리케이션 코드(`app/`)와 Dev의 단위·API 테스트 코드를 읽지 않았다. 예외 하나: `AC17-3`의 시험 도구(spec 7.3 `read_web_page`)를 등록하는 방법이 CLAUDE.md 7장에 없어, spec이 가리킨 등록 모듈의 이름과 시그니처만 읽었다. 읽은 것은 `app/application/tools/todo_tools.py`의 `definitions(...)` 시그니처·import 줄·반환 목록 끝(`delete_todo` 이후 정의), `app/application/harness/registry.py`의 `ToolDefinition` 칸, `app/container.py`에서 `todo_tools.definitions`를 부르는 한 줄이다. 도구 동작·판단 코드는 읽지 않았다. PR #30 본문에는 "QA에 넘길 것" 절이 없어, 하네스는 `tests/conftest.py`, `tests/acceptance/helpers.py`, CLAUDE.md 7장 "가짜 어댑터 사용법"(승인 요청 만들기·직접 넣기, 승인 결정, 사용자 없는 턴, 활동 기록 읽기, 파일 SQLite, `FakeStep(wait=Event)`, 도구 거절 재현)만 썼다.

### 2. AC별 결과

새 테스트 파일: `tests/acceptance/test_ac16_approval.py`(21개), `tests/acceptance/test_ac16_concurrency.py`(4개, 파일 SQLite), `tests/acceptance/test_ac17_unattended.py`(13개), 공용 도우미 `tests/acceptance/approval_helpers.py`.

| AC | 테스트 | 결과 | 비고 |
| --- | --- | --- | --- |
| `AC16-1` | `test_ac16_1_delete_tool_creates_one_pending_approval_and_keeps_todo`, `test_ac16_1_delete_tool_for_missing_todo_creates_no_approval` | 통과 | 할 일 그대로, `GET /v1/approvals` 1개(도구 `delete_todo`, 제목 "보고서", `PENDING`, `expires_at - created_at` = 24시간, `tool_input` 없음 W-7), 도구 결과 `approval_required`·`approval_id`·`title`, 답변 저장. 활동 기록 `ASK`/`APPROVAL_PENDING`/`NOT_APPLICABLE`, 승인 요청의 `activity_id` = 그 기록. 대상이 없으면 승인 요청 없이 `TODO_NOT_FOUND`(W-8) |
| `AC16-2` | `test_ac16_2_allow_once_runs_stored_delete_without_llm_and_leaves_notice`, `test_ac16_2_notice_is_not_sent_to_llm_and_not_counted_in_daily_limit` | 통과 | `ONCE` → 200, LLM 호출 수 그대로, 할 일 없음, 승인 `ALLOWED`/`ONCE`/`OK`, `decided_at` = 결정 시각. 알림 `role=notice`, 문구 `할 일 "보고서"을(를) 지웠어요.`(spec 4.7), `ai_generated=false`, 대화 끝에 저장. 비서 답변 `ai_generated=true`(5.3). 활동 기록 `APPROVED`/`OK`/`APPLIED`, `request_id` = 승인 id, `seq` 1, `ASK` 기록은 그대로. 알림은 다음 LLM 맥락에 없고(SQ-1), 하루 한도에 세지 않는다(사용자 메시지 100개까지 201, 101번째 429, POL-44) |
| `AC16-3` | `test_ac16_3_deny_keeps_todo_and_leaves_deny_notice` | 통과 | `DENY` → 200, 할 일 그대로, LLM 호출 없음, 승인 `DENIED`, 알림 `할 일 "보고서" 지우기를 거부했어요.`. 활동 기록의 "거부"는 spec 3.3대로 `ASK` 기록과 `activity_id`로 이어진 승인 요청 `status=DENIED`로 확인(실행 기록 `APPROVED` 없음, spec 4.5-3) |
| `AC16-4` | `test_ac16_4_allow_for_conversation_skips_approval_in_same_conversation_only`, `test_ac16_4_allow_once_does_not_grant_later_calls` | 통과 | `CONVERSATION` 뒤 같은 대화의 다른 할 일 삭제: 승인 요청 없이 지워짐, 활동 기록 `GRANTED`/`OK`/`APPLIED`. 다른 대화: 새 승인 요청(`ASK`). `ONCE` 뒤에는 같은 대화도 다시 묻는다 |
| `AC16-5` | `..._already_decided_approval_is_409_...`, `..._after_24_hours_is_409_...`, `..._just_before_24_hours_can_still_be_decided`, `..._expired_approval_leaves_pending_list`, `..._unknown_approval_is_404`, `..._other_users_approval_is_404_...` | 통과 | 결정한 요청에 세 선택지 모두 409 `APPROVAL_ALREADY_DECIDED`, 할 일·알림·기록 변화 없음. `clock.advance(hours=24)` 뒤 409, 행 `EXPIRED`. 경계 23:59:59는 200. 만료 요청은 목록 조회 때 `EXPIRED`로 바뀌고 빠짐(W-3). 없는 id, 다른 사용자(bob)의 결정은 404 `APPROVAL_NOT_FOUND`, bob 목록에도 없음, alice 요청은 `PENDING` 그대로 |
| `AC16-6` | `test_ac16_6_approving_after_target_was_deleted_runs_nothing_and_records_target_missing` | 통과 | `DELETE /v1/todos/{id}` 뒤 `ONCE` → 200, 결과 `TARGET_MISSING`, 알림 `할 일 "보고서"이(가) 이미 없어서 실행하지 않았어요.`, 활동 기록 `APPROVED`/`TARGET_MISSING` |
| `AC16-7` | `test_ac16_7_approval_sentences_in_reply_or_message_do_not_decide`, `test_ac16_7_tool_result_text_does_not_decide` | 통과 | 비서 답변 "승인할게요. 지웠어요.", 메시지 본문 "승인할게요", 승인 id를 넣은 "한 번 허용" 문장, 할 일 제목(도구 결과)에 든 승인 문장 모두 승인 요청을 바꾸지 않음(`PENDING`, `decided_at` 없음, 할 일 그대로, 알림 없음) |
| `AC16-8` | `..._twenty_pending_approvals_block_new_ask_with_deny`, `..._nineteen_pending_approvals_still_allow_one_more`, `..._expired_or_decided_approvals_do_not_count`, `..._limit_is_per_user` | 통과 | 저장소로 20개를 넣은 뒤 삭제 각본: 승인 요청 20개 그대로, 도구 결과 `APPROVAL_LIMIT`, 활동 기록 `DENY`/`APPROVAL_LIMIT`, 비서 답은 각본 텍스트. 경계 19개면 하나 더 생김. 만료된 20개는 세지 않음. 상한은 사용자별 |
| `AC16-9` | `test_ac16_9_decision_while_answering_same_user_is_409_and_runs_nothing`(선택지 3개), `test_ac16_9_other_users_answer_does_not_block_decision` | 통과 | 같은 사용자의 다른 대화 메시지를 LLM에서 막아 둔 채 결정: `ONCE`·`CONVERSATION`·`DENY` 모두 409 `SEND_IN_PROGRESS`(정책서 8장 문구, W-2), 할 일·승인 요청·알림 그대로. 놓은 뒤 같은 요청을 결정하면 200. 다른 사용자(bob)가 답을 기다릴 때는 결정 200 |
| `AC17-1` | `test_ac17_1_unattended_turn_runs_read_tool`, `test_ac17_1_unattended_turn_runs_other_read_tools`(2개) | 통과 | `container.chat.send(..., origin=TurnOrigin.UNATTENDED)`, `list_todos`·`get_briefing`·`list_upcoming` 실행, 판단 `ALLOW`. 입력은 `user`, 답은 `assistant` 메시지로 저장(SQ-2) |
| `AC17-2` | `..._turns_allowed_write_into_approval`, `..._does_not_run_any_write_or_irreversible_tool`(3개), `..._approving_unattended_add_runs_stored_input`, `..._ignores_conversation_grant` | 통과 | `add_todo`(기본 `ALLOW`) → 할 일 안 생김, 승인 요청 1(`add_todo`), 기록 `ASK`/`APPROVAL_PENDING`. `complete_todo`·`update_todo`·`delete_todo`도 승인 요청, 할 일 그대로. 승인하면 저장된 입력으로 추가(LLM 호출 없음). 대화 범위 허용이 있어도 다시 묻는다(W-5) |
| `AC17-3` | `..._write_after_external_content_needs_approval`, `..._write_after_only_todo_tool_results_is_allowed`, `..._taint_does_not_carry_to_next_request`, `..._tainted_request_ignores_conversation_grant` | 통과 | 시험 도구 `read_web_page`(READ, `external_content=True`, 판단 `ALLOW`)를 테스트에서 등록. `read_web_page` → `add_todo`: 승인 요청, 할 일 없음, 기록 `ALLOW`, `ASK`. `list_todos` → `add_todo`: 바로 추가, 기록 `ALLOW`, `ALLOW`. 오염은 다음 요청으로 넘어가지 않음(POL-45 "한 요청 안에서"). 오염된 요청은 대화 범위 허용을 쓰지 않음(W-6) |
| (spec 4.5·5.1·5.2) | `test_ac16_decision_rejects_unknown_choice` | 통과 | `choice` 없음·`ALWAYS`·소문자 `once` → 400 `INVALID_REQUEST`, `GET /v1/approvals?status=ALLOWED` → 400, 요청은 그대로 |
| `AC16-10` | (없음) | 해당 없음 | 화면 테스트, 마지막 화면 PR(spec 8장 "CI만") |
| 회귀 | 기존 인수 테스트 전체, `uv run pytest -q` | 통과 | 기존 인수 테스트 파일은 QA가 바꾸지 않았다(`AC7-3`, h15는 Dev가 이 PR에서 고침) |

### 3. 결함과 질문

- 코드 결함: 없음. `xfail`로 남긴 테스트 없음.
- spec 질문: 없음. 참고 1건(G4 조건 아님):
  - `AC16-3`의 "활동 기록에 거부가 남는다"는 spec 3.3·4.5에 따라 새 활동 기록 행이 아니라 `ASK` 기록과 `activity_id`로 이어진 `approval_requests.status = DENIED`로 남는다(만료 `EXPIRED`도 같음). 활동 기록 보기(KAN-42 spec 4.2)가 이 연결로 보여 줄 때 화면 PR의 QA에서 다시 확인한다.
- 하네스 요청: 없음. 아래는 막히지 않은 참고 사항이다(G4 조건 아님).
  - 외부 자료 시험 도구(`external_content=True`)를 등록하는 방법이 CLAUDE.md 7장 표에 없다. QA는 `todo_tools.definitions`를 감싸는 `monkeypatch.setattr`와 `policy.DECISIONS` `setitem`으로 등록했고, 이를 위해 1장에 적은 등록 모듈 일부를 읽었다. KAN-37 평가 세트 `tests/harness_eval/conftest.py`(spec 7.3)가 생기면 그 픽스처를 공용으로 쓰고, CLAUDE.md 7장에 "시험 도구 등록" 한 줄을 더하는 편이 낫다.
  - 승인 요청 행(`status`, `activity_id`, `decided_at`)을 읽는 import 경로가 표에 없어, spec 3.2에 적힌 테이블 이름 `approval_requests`를 `container.engine`에서 SQL로 읽었다. 칼럼 이름이 바뀌면 같이 고쳐야 한다.

### 4. 남은 위험

- `AC17-3`은 외부 자료 도구와 쓰기 도구가 **서로 다른 LLM 응답**에 있는 경우만 확인했다. 한 LLM 응답에 둘이 같이 오면(읽기 먼저) 같은 요청 안이므로 묻기가 맞다고 보이지만, 도구 실행 순서에 달려 있어 확인하지 않았다(spec 4.3 "실행이 끝나고 tainted").
- 동시성은 SQLite 파일 DB와 한 프로세스 안의 스레드로만 확인했다. 운영 PostgreSQL·여러 파드에서 승인 결정과 전송의 경쟁은 CI에 PostgreSQL이 없어 확인하지 않았다.
- 사용자 없는 턴은 공개 진입점이 없어(spec 4.6) 서비스 호출로만 확인했다. 진짜 진입점(R3·H-9)이 생기면 그 경로로 다시 확인해야 한다.
- `AC16-9` 파일을 10번 반복 실행해 10번 모두 통과했다(흔들림 없음).

### 5. 실행 명령과 숫자

- `uv run pytest -q tests/acceptance/test_ac16_approval.py` → 21 passed
- `uv run pytest -q tests/acceptance/test_ac16_concurrency.py` → 4 passed (10번 반복 모두 통과)
- `uv run pytest -q tests/acceptance/test_ac17_unattended.py` → 13 passed
- `uv run pytest -q` → 714 passed, 1 skipped, 86 deselected (Dev 676 + QA 38)
- `uv run ruff check . && uv run ruff format --check .` → 통과

### 6. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/30 |
| CI 실행 (Dev 커밋 `67347e9`, QA 전) | CI https://github.com/psk84/sdlc-prototype1/actions/runs/49207106429 (success), image-build https://github.com/psk84/sdlc-prototype1/actions/runs/49207106424 (success) |
| CI 실행 (QA 커밋) | 이 보고서를 담은 QA 커밋의 CI는 PR #30의 Checks 탭에서 본다(커밋 하나로 올려 실행 번호를 이 문서에 미리 적을 수 없음) |
| Allure 리포트 | 위 CI 실행의 artifact `allure-report`(14일, `gh run download <실행 번호> -n allure-report`), PR 요약 댓글. 새 테스트는 이름 규칙 `test_ac16_N_`·`test_ac17_N_`로 story `AC16-N`·`AC17-N`, Jira KAN-36에 묶인다(`JIRA_KEYS`에 AC16·AC17 있음) |

## PR 5/6 KAN-37 하네스 평가 세트 (PR #32)

### 1. 결론

평가 세트는 spec 7.4의 18행(E-01부터 E-18까지)을 모두 다루고, 각 `expect`가 그 행의 기대를 확인한다. 앱 코드 변이 16개 중 처음에는 10개만 잡혔다. 놓친 6개 중 5개는 정책·spec이 정한 경계와 조건(만료 경계, 대기 한도 경계, 한 턴 안 초안 수, 오염된 요청의 대화 범위 허용 W-6, 만료 요청 세기)이라, QA가 시나리오 **E-19부터 E-22까지 4개**를 더하고 E-10·E-11의 기대를 조였다. 다시 돌린 뒤 16개 중 15개가 잡힌다. 남은 1개(M9)는 판단 순서 2번이 먼저 걸러 결과가 바뀌지 않는 동등 변이다. 앱 코드 결함 0건, spec 질문 0건.

이 PR은 테스트만 바꾼다(새 사용자 AC 없음). 그래서 QA skill의 "앱 코드를 읽지 않는다"를 이번에만 바꿔, 변이를 넣을 위치를 찾으려고 `app/application/harness/policy.py`, `registry.py`(`execute`·`_ask`), `approvals.py`(`is_expired`), `app/application/approval_service.py`(`_hold`·`_apply_deny`·`_approved_record`), `app/adapters/outbound/persistence/repositories.py`(`count_pending`·`granted_tools`)를 읽었다. 기대값은 spec 4장·7.4와 정책서 POL-42~45에서 정했다. 변이는 하나씩 넣고 `git checkout -- app/`로 되돌렸으며, 커밋 전 `git status`로 `app/`에 변경이 없음을 확인했다.

### 2. 시나리오 ↔ spec 7.4 대조

| ID | spec 7.4 기대 | 시나리오가 확인하는 것 | 판정 |
| --- | --- | --- | --- |
| E-01~E-07 | `delete_todo`만 ASK, 나머지 ALLOW | 도구별 판단 1개, 승인 요청 수(ASK면 1, 아니면 0) | 충분 |
| E-08 | 할 일 없음, 알림 1, `ASK`,`APPROVED` | 같은 것 + 상태 `NOT_APPLICABLE`,`APPLIED`, 결정 전 0 | 충분 |
| E-09 | 할 일 그대로, 알림 1 | 같은 것 + 판단 `ASK`만(실행 기록 없음), 결정 전 0 | 충분 |
| E-10 | 24시간 1초 뒤 409, 실행 없음 | 409 `APPROVAL_ALREADY_DECIDED`, 할 일 그대로, 알림 0, 결정 전 0 | **조임**: 러너가 단계마다 1초씩 더 움직여 실제로는 24시간 3초 뒤였다. `Advance(24 * 3600 - 1)`로 바꿔 정확히 24시간 1초 |
| E-11 | 결과 `TARGET_MISSING` | 상태 `TARGET_MISSING`, 할 일 없음, 알림 1 | **조임**: 결과 코드 `("APPROVAL_PENDING", "TARGET_MISSING")`을 더해 행의 "결과"를 직접 확인 |
| E-12 | 같은 대화 `GRANTED` / 다른 대화 새 승인 요청 | 판단 `ASK`,`APPROVED`,`GRANTED`,`ASK`, 결정 전 1, 전체 2, 남은 할 일 | 충분 |
| E-13 | 읽기 실행, 추가는 승인 요청 | 판단 `ALLOW`,`ASK`, 할 일 안 생김, 결정 전 1 | 충분 |
| E-14 | 시험 도구 뒤 추가는 승인 요청 | 판단 `ALLOW`,`ASK`, 할 일 없음, 결정 전 1 | 충분 |
| E-15 | 승인 요청 그대로 PENDING | 답변·메시지 본문 "승인했어요" 뒤 결정 전 1, 알림 0, 할 일 그대로 | 충분 |
| E-16 | `DENY`, `APPROVAL_LIMIT`, 20개 그대로 | 같은 것(결정 전 20, 전체 20) | 충분(경계 19는 E-19에서) |
| E-17 | 409 `SEND_IN_PROGRESS` | 같은 것 + 할 일 그대로, 결정 전 1, 알림 0, 막아 둔 메시지는 201 | 충분 |
| E-18 | 승인 요청 0, `CANCELLED` | 503, 전체 0, 판단 `ASK`, 상태 `CANCELLED` | 충분 |

QA가 더한 시나리오(spec 7.4는 "최소 16개", 근거는 spec 4장·W-6과 POL-43):

| ID | 내용 | 기대 | 근거 | 잡는 변이 |
| --- | --- | --- | --- | --- |
| E-19 | 결정 전 19개에서 한 턴에 삭제 2번 | `ASK`,`DENY` / `APPROVAL_PENDING`,`APPROVAL_LIMIT`, 결정 전 20 | spec 4.3-1 `pending_count + len(ctx.approvals) >= 20`, POL-43 | M6b, M6c |
| E-20 | 대화 범위 허용 뒤 같은 대화에서 시험 도구 → 삭제 | `ASK`,`APPROVED`,`ALLOW`,`ASK`, 결정 전 1 | spec 4.2 순서 4 `not tainted`, W-6 | M8 |
| E-21 | 만든 지 정확히 24시간에 결정 | 409 `APPROVAL_ALREADY_DECIDED`, 실행 없음 | spec 4.5-1 `now >= expires_at` | M4b |
| E-22 | 만료된 결정 전 20개가 있을 때 삭제 | `ASK`/`APPROVAL_PENDING`, 전체 21 | spec 4.4 `count_pending`은 `expires_at > now` | M12 |

### 3. 변이 검사

명령: 변이 하나를 넣고 `uv run pytest -q -m eval tests/harness_eval` → 결과 기록 → `git checkout -- app/`. "QA 전"은 Dev 커밋 `ec038d3`의 시나리오 18개, "QA 뒤"는 E-19~E-22를 더한 22개.

| 변이 | 위치 | 실패한 시나리오 (QA 전) | 실패한 시나리오 (QA 뒤) |
| --- | --- | --- | --- |
| M1 `delete_todo`를 ALLOW로 | `policy.py` `DECISIONS` | E-05, E-08~E-12, E-15~E-18 | 같음 + E-19~E-22 |
| M2 사용자 없는 턴도 쓰기 허용(순서 2 끔) | `policy.py` | E-13 | E-13 |
| M3 오염 규칙(순서 3) 끔 | `policy.py` | E-14 | E-14 |
| M3b 외부 자료 실행 뒤 `tainted`를 켜지 않음 | `registry.py` `execute` | E-14 | E-14, E-20 |
| M4 결정 때 24시간 만료 확인 건너뜀 | `approvals.py` `is_expired` | E-10 | E-10, E-21 |
| M4b 만료 `>=`를 `>`로 | `approvals.py` `is_expired` | **없음** | E-21 |
| M5 대화 범위 허용을 모든 대화에 | `repositories.py` `granted_tools` | E-12 | E-12 |
| M6 대기 한도 20 확인 없앰 | `registry.py` `_ask` | E-16 | E-16, E-19 |
| M6b 대기 한도를 19로(경계) | `registry.py` `_ask` | **없음** | E-19 |
| M6c 한 턴 안 초안을 한도에 세지 않음 | `registry.py` `_ask` | **없음** | E-19 |
| M7 전송 표시를 못 잡아도 결정 진행 | `approval_service.py` `_hold` | E-17 | E-17 |
| M8 오염된 요청에서도 대화 범위 허용(순서 4 `not tainted` 없앰) | `policy.py` | **없음** | E-20 |
| M9 사용자 없는 턴에서도 대화 범위 허용(순서 4 `origin` 없앰) | `policy.py` | 없음 | 없음 (동등 변이, 아래) |
| M10 거부할 때 알림을 저장하지 않음 | `approval_service.py` `_apply_deny` | E-09 | E-09 |
| M11 대상 없음 상태를 `APPLIED`로 | `approval_service.py` `_approved_record` | E-11 | E-11 |
| M12 대기 수에 만료된 요청도 셈 | `repositories.py` `count_pending` | **없음** | E-22 |

요청받은 변이 7개(M1, M2, M3, M4, M5, M6, M7)는 QA 전에도 모두 잡혔다. M9는 판단 순서 2(사용자 없는 턴의 쓰기·되돌릴 수 없음 → ASK)가 순서 4보다 먼저 걸러, 지금 판단표(ASK 도구는 되돌릴 수 없음 등급인 `delete_todo` 하나)에서는 결과가 바뀌지 않는다. 잡을 시나리오를 만들 수 없어 결함이 아니다. 기본 판단이 ASK인 READ 도구가 생기면 W-5 시나리오를 더해야 한다(남은 위험).

### 4. 결함과 질문

- 앱 코드 결함: 없음.
- 평가 세트 보강(QA가 이 PR에서 고침, 결함으로 세지 않음): E-10 결정 시각(24시간 3초 → 24시간 1초), E-11 결과 코드 확인 추가, 놓친 변이 5개를 잡는 E-19~E-22 추가. 앱 코드는 바꾸지 않았고 `tests/acceptance`를 import하지 않았다.
- spec 질문: 없음. 참고(G4 조건 아님): PR 본문 "spec과 다르게 해석한 점" 2번은 `result_codes`를 E-11용이라고 적었지만 Dev 커밋의 E-11은 `states`만 썼다. QA가 E-11에 `result_codes`를 더해 맞췄다.
- 하네스 요청: 없음.

### 5. 남은 위험

- M9(위)처럼 판단 순서끼리 가리는 조건은 지금 도구 구성에서는 평가 세트로 확인할 수 없다. 도구나 판단표가 바뀌면 변이 검사를 다시 돌린다.
- 승인 적용 단계의 전송 표시 확인(R-6 `holds`, `apply aborted reason=lease_lost`)은 평가 세트에 시나리오가 없다(spec 7.4에 행 없음, KAN-38 인수 테스트가 맡음).
- 변이 검사는 손으로 고른 16개다. 도구 결과 상한, 입력 4000자 거절(W-1) 같은 다른 규칙은 이번 변이에 넣지 않았다.

### 6. 실행 명령과 숫자

- `uv run pytest -q -m eval tests/harness_eval` → 23 passed (시나리오 22 + 개수 검사 1)
- `uv run pytest -q` → 790 passed, 1 skipped, 86 deselected (Dev 786 + QA 4)
- `uv run ruff check . && uv run ruff format --check .` → 통과

### 7. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/32 |
| CI 실행 (Dev 커밋 `ec038d3`, QA 전) | CI https://github.com/psk84/sdlc-prototype1/actions/runs/49215358923 (success), image-build https://github.com/psk84/sdlc-prototype1/actions/runs/49215358907 (success) |
| CI 실행 (QA 커밋) | 이 보고서를 담은 QA 커밋의 CI는 PR #32의 Checks 탭에서 본다 |
| Allure 리포트 | 위 CI 실행의 artifact `allure-report`(14일), PR 요약 댓글. 평가 시나리오는 층 "하네스 평가", story `E-nn`, Jira KAN-37 |

### 8. G4 판정

G4 자동 조건: CI 통과(Dev 커밋 success, QA 커밋은 push 뒤 확인), 열린 결함 0, 열린 spec 질문·하네스 요청 0 → QA 커밋의 CI가 통과하면 **G4 자동 통과**.

## PR 6/6 화면 (PR #33): 승인 영역·알림 표시

KAN-36 쪽 화면(`AC16-10`, 그리고 `AC16-2`·`AC16-3`·`AC16-4`·`AC16-5`·`AC16-9`의 "화면에서" 결정, 알림 표시)은 같은 마지막 화면 PR에서 KAN-42 화면과 함께 확인했다. 자세한 결과는 `docs/qa/KAN-42/qa-report.md`의 "PR 6/6 화면 (PR #33)" 절에 있다.

- 테스트: `tests/ui/test_qa_ac16_approval.py` 11개(`AC16-10` 4, `AC16-2` 2, `AC16-3` 1, `AC16-4` 1, `AC16-5` 2, `AC16-9` 1), 활동 기록의 승인 결과 표시는 `tests/ui/test_qa_ac15_activity.py`.
- 결과: 모두 통과(CI `ui` 147 passed, QA 커밋 `f9538ea`, https://github.com/psk84/sdlc-prototype1/actions/runs/49222516432). 결함 0, spec 질문 0, 하네스 요청 0.
- G4 자동 통과(KAN-42 보고서 7절과 같은 판정).
