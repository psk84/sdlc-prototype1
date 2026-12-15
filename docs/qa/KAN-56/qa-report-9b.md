# KAN-56 QA 보고서 — PR 9b (통화 저장·비서 도구 `request_call`)

기준: spec `docs/specs/KAN-56/spec.md`(G2 승인, `docs/specs/sprint6-g2-review.md` 반영) 3.2~3.4, 4장(4.1~4.6), 10.1, 11장, 15장, 16장 9b 행, 16.2 QA 메모, 18장. 기획서 S27 `AC27-1`·`AC27-3`·`AC27-4`·`AC27-8`·`AC27-9`, 정책서 POL-43·55·56·59·60·62·63·64.

## PR 9b KAN-56 PR #58 (`agent/dev-KAN-56-2`)

대상 Dev 마지막 커밋 `63a30d7`(그 위에 QA가 `origin/main` `f4d28bb`(KAN-53 PR 5·6, 문서·테스트만)를 충돌 없이 merge). 이 PR은 spec 18장 순서 2대로 `calls` 테이블(마이그레이션 `0008_calls`), `CallRepository`, `CallService.check_request`, 도구 `request_call`, 규칙 0·규칙 4 제외, 승인 초안(30분, `tool_input = {"call_id"}`), 적용 때 통화 행 저장, 시스템 프롬프트 통화 줄을 담는다. `app/` 496줄은 리드가 ③ 크기 예외로 받아들였다.

QA는 애플리케이션 코드(`app/**`)와 Dev 테스트(`tests/unit/test_call_*.py`, `tests/api/test_call_request_api.py`)를 읽지 않았다(변이 검사 대상 PR 아님). 공개 HTTP API, FakeLlm 각본, FixedClock, CLAUDE.md "가짜 어댑터 사용법"의 "통화 요청 만들기 (KAN-56 9b)" 줄(스위치 켜기, 통화 심기, 사용자 없는 턴), spec 10.1·KAN-36 spec 3.2 테이블의 SQL 읽기만 썼다. 공개 이름(`Call`·`ApprovalDraft` 칸, `ToolSpec`)은 `inspect.signature`로만 봤다. 기대값은 spec 문장에서 정했다.

### 1. 결론

**9b 범위 AC 5개(`AC27-1` 요청, `AC27-3`, `AC27-4` 요청, `AC27-8` 요청, `AC27-9`) 모두 통과. 인수 테스트 97개(`tests/acceptance/test_ac27_call_request.py`, 로컬 83 + `pg` 14), 코드 결함 0, 하네스 요청 0, spec 질문 1(SQ-9b-1, 막지 않음 제안).**

리드가 짚은 다섯 가지를 모두 확인했다.

| 확인할 것 | 결과 | 테스트 |
| --- | --- | --- |
| 사용자 없는 턴은 거절, 승인 요청 없음 | 통과. 스위치 켬·끔 모두 도구 결과 `TOOL_DENIED`, 승인 요청 0, 통화 0, 활동 기록 `DENY`. 대화 범위 허용 행이 있어도 `DENY`(규칙 0이 규칙 4보다 앞). 대조로 같은 턴 꼴의 `add_todo`는 기존대로 `ASK` | `test_ac27_9_unattended_turn_*` (4) |
| "이 대화 동안 허용"은 통화에 쓰이지 않음 | 통과. `ALLOWED`+`CONVERSATION` 행(KAN-36 1장의 대화 범위 허용)이 있는 대화에서 `request_call` → 새 승인 요청 `PENDING`, 활동 기록 `ASK`(`GRANTED` 없음), 통화 `REQUESTED`·`placed_at` 없음. 승인 API로 `CONVERSATION`을 골라도(9b는 200, 아래 SQ-9b-1) 다음 요청은 다시 `ASK`, 걸리지 않음 | `test_ac27_1_conversation_grant_never_applies_to_request_call`, `..._conversation_choice_on_call_approval_grants_nothing_later` |
| 번호가 모델·활동 기록에 가지 않음 | 통과. 모든 LLM 호출의 `role=tool` 결과, 시스템 프롬프트, `approval_requests` 행 전체 칼럼, `activity_records` 행 전체, `GET /v1/activities`, DEBUG 로그 전체에 번호 다섯 꼴(`010-1234-5678`, `01012345678`, `1234-5678`, `12345678`, `010 1234 5678`)이 없음. 번호는 `calls.callee_number`(정리된 숫자)에만. 거절 결과도 고정 문장이라 없음. `caller_id`·`from_number`는 버려져 어디에도 저장 안 됨 | `test_ac27_1_number_never_reaches_*`, `..._rejected_request_tool_result_has_no_number`, `test_ac27_9_caller_id_argument_is_dropped_and_never_stored` |
| 진행 중 한 통 색인 (SQLite·PostgreSQL) | 통과(로컬 PostgreSQL 16에서도). `DIALING`·`IN_PROGRESS`·`TAKEN_OVER` 3×3 조합 모두 둘째 행 거절, 다른 사용자는 각자 하나, 진행 중 아닌 상태(`REQUESTED`·`DENIED`·`BLOCKED`·`ENDED`)는 여러 개 됨, `REQUESTED → DIALING` UPDATE도 DB가 막고 진행 중을 끝내면 됨. 색인 정의가 이름 `ux_calls_user_active`, UNIQUE, `(user_id) WHERE status IN ('DIALING','IN_PROGRESS','TAKEN_OVER')`. 승인 하나에 통화 하나(`approval_id` 유일) | `test_ac27_4_db_*` (24), `test_ac27_1_db_one_call_per_approval` (2) |
| 거절 요청은 승인 요청 0, HTTP 400이 아닌 도구 결과 | 통과. 결과 코드 여덟 개 모두(`CALLING_DISABLED`, `CALL_INVALID_INPUT`, `CALL_INVALID_NUMBER`, `CALL_EMERGENCY_NUMBER`, `CALL_FORBIDDEN_PURPOSE`, `CALL_IN_PROGRESS`, `CALL_DAILY_LIMIT`, `CALL_OUTSIDE_HOURS`) HTTP 201, 도구 결과 `{"error", "message"}`(문장은 spec 3.4 그대로), 승인 요청·통화·대기 목록 그대로, 비서 답(FakeLlm 둘째 응답)이 대화에 남음, 활동 기록 결과 코드 = 그 코드. 스트림 전송(SSE)에서도 `error` 이벤트 없이 비서 답 | `assert_rejected`를 쓰는 테스트 전부, `test_ac27_3_rejection_is_a_tool_result_on_the_stream_path_too` |

### 2. AC별 결과

| AC | 테스트 (`tests/acceptance/test_ac27_call_request.py`) | 결과 | 비고 |
| --- | --- | --- | --- |
| `AC27-1` 요청 | `test_ac27_1_request_call_creates_pending_approval_and_requested_call` | 통과 | 도구 결과 `approval_required` + `kind == "CALL"`. 승인 요청 1개 `PENDING`, `expires_at − created_at == 30분`, `tool_input == {"call_id": 통화 id}`, `target_title == "정비소"`. 통화 `REQUESTED`, `PRACTICE`, `INQUIRY`, `callee_number == "01012345678"`, `expected_minutes == 3`, `share == []`, `placed_at`·`started_at`·`ended_at`·`provider_ref` 없음. 비서 답 저장. 활동 기록 `ASK`/`APPROVAL_PENDING`, `IRREVERSIBLE`, 대상 제목 상대 이름 |
| `AC27-1` 선택 인자 | `..._optional_arguments_are_saved_on_the_call` | 통과 | `share` 2개, `caller_name`, `expected_minutes == 5`, `RESERVATION`, 02 번호 정리, 앞뒤 공백 뺌 |
| `AC27-1` W-5 | `..._pending_call_request_does_not_block_a_new_request` | 통과 | 대기 중 통화 요청이 있어도 둘째 요청 생김(승인 요청 2, 통화 2) |
| `AC27-1` 프롬프트 4.6 | `..._system_prompt_has_the_call_lines` | 통과 | 네 줄 고정 문장이 고정 부분(`stable`)에 그대로, 날짜는 고정 부분에 없음 |
| `AC27-1` PostgreSQL | `..._call_request_is_saved_on_postgres_too` (`[sqlite]`·`[pg]`) | 통과 | 같은 적용에서 승인 요청과 통화 행 |
| `AC27-1` 저장 원자성 | `..._pending_limit_rejects_call_without_saving_a_call_row`, `..._refused_answer_discards_the_call_draft`, `..._llm_failure_after_tool_call_saves_nothing` | 통과 | 대기 상한(POL-43, `approval_pending_max=1`) → `APPROVAL_LIMIT`, 통화 행 없음. 거절 응답(KAN-46) → 초안 버림, 통화 0. 도구 호출 뒤 LLM 실패 → 503, 승인 요청·통화 0 |
| `AC27-1` 번호 노출 | 1장 표 셋째 줄 | 통과 | POL-62, spec 4.3의 4 |
| `AC27-1`·4.2 규칙 4 제외 | 1장 표 둘째 줄 | 통과 | |
| `AC27-3` 긴급·특수번호 | `test_ac27_3_emergency_number_creates_no_approval_and_assistant_explains` (5) | 통과 | 112, 119, 114, 1382, `1-1-9` |
| `AC27-3` 금지 용도 | `..._forbidden_purpose_creates_no_approval_and_assistant_explains` (10) | 통과 | 3.6 여섯 분류, `task`·`callee_name`·`share` label·value, 띄어 쓴 "비 밀 번 호". 메시지 `{분류}` 채움 |
| `AC27-3` 받지 않는 번호·입력 | `..._disallowed_number_creates_no_approval` (4), `..._bad_input_creates_no_approval` (7) | 통과 | 060·080·`+1`·011 / 번호 없음, 공백만 이름, 용건 201자, enum 밖, 6분, 숫자 든 `caller_name`, label 겹침 |
| `AC27-3` 순서·한 턴 두 요청 | `..._emergency_number_is_checked_before_forbidden_purpose`, `..._one_rejected_and_one_valid_call_in_the_same_turn` | 통과 | 한 턴에 119와 정비소: 승인 요청·통화는 통과한 것 하나만 |
| `AC27-3` 스트림 | `..._rejection_is_a_tool_result_on_the_stream_path_too` | 통과 | |
| `AC27-3` 만들기 API 없음 | `..._there_is_no_api_to_create_an_approval` | 통과 | `POST /v1/approvals` 404/405, OpenAPI에 `/v1/approvals` POST·`/v1/calls*` POST 없음 |
| `AC27-4` 진행 중 | `test_ac27_4_in_progress_call_blocks_a_new_request` (3), `..._not_active_calls_do_not_block` (3), `..._other_users_active_call_does_not_block` | 통과 | 진행 중 세 상태는 `CALL_IN_PROGRESS`, 승인 요청 0. `REQUESTED`·`DENIED`·`BLOCKED`와 다른 사용자 것은 막지 않음 |
| `AC27-4` 하루 5통 | `..._five_placed_calls_today_hit_daily_limit`, `..._four_placed_calls_today_still_allow_a_request`, `..._daily_limit_counts_the_kst_day`, `..._daily_limit_is_per_user` | 통과 | 5통 막힘, 4통(+ 걸지 않은 요청 3)은 됨. 어제 23:59 KST 5통은 안 셈, 오늘 00:00 KST 정각(UTC 전날 15:00) 5통은 셈. 사용자마다 셈 |
| `AC27-4` 시간대 | `..._outside_call_hours_blocks_a_request` (4), `..._inside_call_hours_allows_a_request` (2) | 통과 | 20:00 정각·22:30·08:59:59·03:00 KST 막힘, 09:00 정각·19:59:59 KST 됨 |
| `AC27-4` 순서 | `..._state_checks_run_in_spec_order`, `..._static_checks_come_before_state_checks` | 통과 | 20:00 + 오늘 5통 + 진행 중 → `CALL_IN_PROGRESS`, 진행 중을 끝내면 `CALL_DAILY_LIMIT`. 정적(112·금지 낱말)이 상태보다 먼저 |
| `AC27-4` 한 통 색인 | 1장 표 넷째 줄 | 통과 | SQLite·PostgreSQL |
| `AC27-8` 요청 | `test_ac27_8_switch_off_rejects_request_without_approval`, `..._switch_off_is_checked_first`, `..._default_settings_have_calling_off` | 통과 | 기본 꺼짐. 꺼짐이면 112·빈 이름·진행 중·22시도 `CALLING_DISABLED`, 승인 요청 0, 비서 답 |
| `AC27-9` 발신번호 | `test_ac27_9_tool_schema_has_exactly_seven_arguments_and_no_caller_number`, `..._caller_id_argument_is_dropped_and_never_stored` | 통과 | `properties` 키 = 4.1의 7개, `required` = 필수 4개, `purpose` enum 3개. `caller_id`·`from_number`는 저장된 통화·승인 요청에 없고, `calls`에 발신번호 칼럼 없음 |
| `AC27-9` 사용자 없는 턴 | 1장 표 첫 줄 | 통과 | |

### 3. 이 PR 밖 (다음 PR, 결함 아님)

| 항목 | 어디서 |
| --- | --- |
| `AC27-1` 포트 `place` 0번(`container.telephony.calls`): 9b에는 통화 포트 어댑터가 없어 `placed_at`·상태로 "걸지 않음"을 확인 | 9c |
| `AC27-1` 승인 카드 칸(`kind`, `choices`, `call`) | 9c |
| `AC27-2` 거부·만료, `CONVERSATION` 400 | 9c |
| `AC27-4`·`AC27-8` 승인 때 다시 검사(`BLOCKED`) | 9c |
| 경합 10.4 #1~#3 (`pg`, 두 스레드) | 9c |
| `AC27-2`·`5`·`6`·`7`, 화면 | 10a~12b |

### 4. 결함·질문·하네스 요청·남은 위험

- 코드 결함: 없음.
- 하네스 요청: 없음. CLAUDE.md "통화 요청 만들기 (KAN-56 9b)" 줄로 모두 재현했다. spec 16.2의 `approval_helpers.ask_call`은 QA가 더했다.
- **spec 질문 SQ-9b-1 (리드 ① 문서 맞춤, 막지 않음 제안):** spec 18장은 "9b~12a 사이에는 … '이 대화 동안 허용'은 400이 된다"고 하고, 5.2 표(`CONVERSATION` → 400)는 "(PR 9c)"라고 한다. 9b에서는 통화 승인에 `CONVERSATION`을 고르면 200, 승인 요청 `ALLOWED`·`scope = CONVERSATION`·`result_code = CALLING_DISABLED`, 통화는 `REQUESTED` 그대로다(`ONCE`도 같음, PR 본문 "spec과 다르게 한 점" 셋째). 걸리지 않고, 그 대화 범위 허용 행은 다음 통화 요청에 쓰이지 않으며(테스트로 확인), 스위치가 기본 꺼짐이라 배포 영향이 없다. 5.2 표를 따라 9c에서 400으로 바꾸는 것으로 읽고 18장 문장을 "9c~12a 사이"로 맞추기를 제안한다.
- 남은 위험 (spec대로라 결함 아님):
  1. 9b~9c 사이에 허용된 통화 요청은 승인 요청 `ALLOWED`인데 통화 행은 `REQUESTED`로 남는다. 9c가 승인 분기를 넣은 뒤에는 이 행이 다시 결정될 길이 없으므로(승인 요청은 이미 결정됨) W-15 30일 지우기(10b) 전까지 번호가 남는다. 스위치가 꺼져 있으면 요청 자체가 생기지 않아 실제로는 생기지 않는다.
  2. 9a QA 남은 위험 1·2(보이지 않는 글자 우회, `caller_name` 금지 낱말 미검사 H-1)는 그대로다(사람 결정, 막지 않음).
  3. 활동 기록 대상 제목에 상대 이름이 남는다(SQ-8 기본값, POL-38). 번호는 남지 않음을 확인했다.

### 5. 운영 환경 점검 (spec 15장)

| 항목 | 9b에서 |
| --- | --- |
| 스위치 | `test_ac27_8_default_settings_have_calling_off`, `test_ac27_8_switch_off_rejects_request_without_approval`, `test_ac27_8_switch_off_is_checked_first`. 배포 뒤 사람 확인(대화로 요청해 "꺼져 있어" 답)은 확인 못 함: 운영 환경 없음 |
| 통화 작업 | 확인 못 함: 작업이 10a부터 |
| 한 통 규칙 (SQLite 부분 색인 / PostgreSQL 부분 유일 색인) | `test_ac27_4_db_allows_only_one_active_call_per_user[sqlite·pg]`, `..._db_one_active_index_ignores_not_active_statuses`, `..._db_one_active_index_blocks_status_update_too`, `..._db_one_active_index_is_a_unique_partial_index`(색인 정의). 동시 승인 경합(#2·#3)은 9c |
| 30일 지우기 | 확인 못 함: 10b |
| `place` 실패 | 확인 못 함: 어댑터가 9c |
| 시간대 (서버 UTC, 판단 KST) | `test_ac27_4_outside_call_hours_blocks_a_request`, `..._inside_call_hours_allows_a_request`, `..._daily_limit_counts_the_kst_day`(UTC 날짜와 KST 날짜가 다른 경계) |
| 진행 폴링 | 확인 못 함: 10b·12a |
| 로그 (13장, POL-62) | 요청 때 범위만: `test_ac27_1_number_never_reaches_model_tool_result_activity_or_approval`(DEBUG 로그 전체에 번호 없음). 통화 한 번을 끝까지 돌린 로그 검사는 10b |

### 6. 실행 명령과 숫자

```bash
uv run pytest -q tests/acceptance/test_ac27_call_request.py      # 83 passed, 14 deselected
TEST_PG_URL=postgresql+psycopg://postgres:postgres@localhost:5432/postgres \
  uv run pytest -q -m pg tests/acceptance/test_ac27_call_request.py   # 14 passed (로컬 PostgreSQL 16)
uv run pytest -q                                                  # 2432 passed, 536 deselected (Dev 2341 + main 8 + QA 83)
TEST_PG_URL=… uv run pytest -q -m pg                              # 125 passed (Dev 111 + QA 14)
uv run pytest -q -m eval                                          # 23 passed
uv run ruff check . && uv run ruff format --check .               # 통과
```

화면 테스트(`-m ui`)는 이 PR이 화면을 바꾸지 않아 CI `ui` 결과로 본다.

### 7. CI 실행·리포트 링크

| 무엇 | 링크 |
| --- | --- |
| CI (QA 커밋 `2b90f35`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49577964952 (`test`, `pg`, `ui`, `allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49577964942 (`build` success). 이 줄을 더한 보고서 커밋에서도 CI를 다시 확인 |
| 테스트 리포트 | CI `allure-report` 잡 산출물 |
