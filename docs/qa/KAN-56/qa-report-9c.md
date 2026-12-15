# KAN-56 QA 보고서 — PR 9c (통화 승인·연습 통화 걸기)

기준: spec `docs/specs/KAN-56/spec.md`(G2 승인, `docs/specs/sprint6-g2-review.md` 반영) 3.2~3.5, 5.1·5.2, 6.1·6.2, 6.7, 7.2(`place`), 9.8 끝난 까닭 문구, 10.1 `ux_calls_user_active`, 10.4 #1~#3, 11장, 15장, 16장 9c 행·경합 행, 16.2 QA 메모. 기획서 S27 `AC27-1`·`AC27-2`·`AC27-4`·`AC27-8`, 정책서 POL-55·56·60·62·64·65.

## PR 9c KAN-56 PR #60 (`agent/dev-KAN-56-3`)

대상 Dev 마지막 커밋 `81b6201`. `origin/main`(`9c54566`, PR 9b merge)은 이미 브랜치에 들어 있어 merge할 것이 없었다. 이 PR은 spec 18장 순서 3대로 승인 응답의 `kind`·`choices`·`call` 칸, 통화 승인 결정(다시 검사 → 잡기·막기, 거부), 같은 요청 안의 연습 통화 `place`, 걸기 실패 끝내기(`PLACE_FAILED` 요약 알림)를 담는다. `app/` 614줄은 리드가 ③ 크기 예외로 받아들였다.

QA는 애플리케이션 코드(`app/**`)와 Dev 테스트(`tests/api/test_call_approval_*.py`, `tests/unit/test_call_*.py` 등)를 읽지 않았다(변이 검사 대상 PR 아님). 공개 HTTP API(대화·메시지·승인·활동 기록), FakeLlm 각본, FixedClock, CLAUDE.md "가짜 어댑터 사용법"의 "통화 요청 만들기 (KAN-56 9b)"·"통화 승인·걸기 (KAN-56 9c)" 줄(`container.telephony.queue`·`place_should_fail`·`calls`, `container.calls.place`, 경합용 `container.approvals._apply_call`·`container.calls.recheck` 감싸기), spec 10.1·KAN-36 spec 3.2 테이블의 SQL 읽기만 썼다. 공개 이름은 `inspect.signature`로만 봤다. 기대값은 spec 문장에서 정했다.

### 1. 결론

**9c 범위 AC 4개(`AC27-1` 카드, `AC27-2` 거부·만료·`CONVERSATION`·걸기·걸기 실패, `AC27-4` 승인 때, `AC27-8` 승인 때)와 경합 10.4 #1~#3 모두 통과. 새 인수 테스트 64개(로컬 54 + `pg` 10), 코드 결함 0, 하네스 요청 0, spec 질문 0.**

리드가 짚은 것을 모두 확인했다.

| 확인할 것 | 결과 | 테스트 |
| --- | --- | --- |
| 사용자의 명시적 `ONCE` 없이는 걸지 않음 | 통과. 요청만, `CONVERSATION`(400), 다른 사용자의 결정(404 `APPROVAL_NOT_FOUND`), `DENY`, 30분 만료 뒤 `ONCE`(409), 사용자 없는 턴의 요청, `REQUESTED`·`DENIED` 통화에 서비스 `place` 직접 호출(6.2의 1) 모두 포트 호출 0번, `placed_at` 없음. 그 뒤 남은 요청을 `ONCE`로 허용하면 그때 정확히 1번 | `test_ac27_1_nothing_is_placed_without_a_once_approval`, `test_ac27_1_other_user_cannot_see_or_decide_the_call`, `test_ac27_2_choices_other_than_once_and_deny_are_400_and_change_nothing` (4) |
| 요청과 승인 사이에 스위치를 끄면 걸지 않음 | 통과(SQLite 파일·PostgreSQL). 같은 DB를 쓰는 켠 앱으로 요청, 끈 앱으로 허용 → 200, 승인 `ALLOWED` + `CALLING_DISABLED`, 통화 `BLOCKED`, 알림 "지금은 통화 기능이 꺼져 있어 걸지 않았어요: 정비소", 두 앱 모두 `place` 0번. 꺼짐 + 진행 중 + 20:10이어도 `CALLING_DISABLED`(순서 1이 먼저). 대조로 켠 앱의 허용은 걸림 | `test_ac27_8_*` (3 × `[sqlite]`·`[pg]`) |
| 시간대·하루 5통을 승인 때 다시 검사 | 통과. 19:50 요청 → 20:00 허용 `CALL_OUTSIDE_HOURS`, 19:59:59 허용은 걸림. 요청 때 4통 → 허용 때 5통이면 `CALL_DAILY_LIMIT`. 오늘 4통 + 요청 셋: 첫 허용이 5통째, 끝난 뒤 둘째 허용은 `CALL_DAILY_LIMIT`, `placed_at` 있는 통화는 5개뿐. 걸기 실패(`PLACE_FAILED`)도 5통에 셈(W-4). 순서: 진행 중 + 5통 + 20:10 → `CALL_IN_PROGRESS`. 저장된 행의 번호·용건도 다시 검사(119 → `CALL_EMERGENCY_NUMBER`, 060 → `CALL_INVALID_NUMBER`, "송금" → `CALL_FORBIDDEN_PURPOSE`, 알림 "걸 수 없는 통화라 걸지 않았어요") | `test_ac27_4_*` (14), `test_ac27_2_failed_place_counts_toward_the_daily_limit` |
| 두 번 허용해도 한 번만 걸림 | 통과. 순차: 둘째 `ONCE`·`DENY` 409 `APPROVAL_ALREADY_DECIDED`. 동시: 첫 결정을 3단계 앞에 세운 채 둘째 409 `SEND_IN_PROGRESS`, 풀면 첫째 200, 다시 눌러도 409. 장벽으로 맞춘 4개 동시 클릭은 200 하나, 나머지 409(`SEND_IN_PROGRESS`·`APPROVAL_ALREADY_DECIDED`). 어느 꼴이든 `place` 1번, 진행 중 통화 1개 | `test_ac27_2_approving_twice_places_once`, `test_race1_*` (3 × `[sqlite]`·`[pg]`) |
| 번호가 모델·활동 기록에 가지 않음 | 통과. 걸림·막힘·걸기 실패·거부를 모두 거친 뒤 한 턴 더 보낸 상태에서: 모든 LLM 호출의 시스템 프롬프트와 메시지(사용자 말, 도구 결과, 비서 글. 모델이 직접 쓴 도구 인자만 뺌), 네 대화의 메시지 전체(알림 포함), `approval_requests` 행 전체, 활동 기록 행 전체와 `GET /v1/activities`, DEBUG 로그 전체에 번호 다섯 꼴이 없음. 로그에는 상대 이름·용건도 없음(13장). 번호는 `calls.callee_number`에만 | `test_ac27_1_number_never_reaches_model_notices_activity_or_logs_after_placing` |
| 승인 목록에는 표시 번호만 | 통과. 승인 목록 JSON에 `010-1234-5678`이 `call.phone_number` 한 번뿐, 정리된 숫자 `01012345678` 없음, 그 칸을 빼면 번호 꼴이 하나도 없음. 결정 응답도 같음. 표시 형식 8가지(010, `+82`, 02 7·8자리, 031 7·8자리, 070, 1588) | `test_ac27_1_approval_list_shows_only_the_display_number`, `test_ac27_1_call_card_number_is_in_display_form` (8) |

### 2. AC별 결과

| AC | 테스트 | 결과 | 비고 |
| --- | --- | --- | --- |
| `AC27-1` 카드 | `test_ac27_call_request.py::test_ac27_1_approval_list_shows_the_call_card` | 통과 | `kind == "CALL"`, `choices == ["ONCE","DENY"]`, `call` 칸 집합이 5.1의 12개와 같음: 표시 번호, 이름, `INQUIRY`, 용건, `share == []`, `caller_name` null, 첫 문장 "안녕하세요, 고객님을 대신해 전화드린 AI 비서예요.", `expected_minutes 3`, `estimated_cost_won 0`, `practice true`, `status REQUESTED`. 카드가 떠도 `place` 0번 |
| `AC27-1` 카드 선택 칸 | `..._call_card_carries_share_caller_name_and_minutes` | 통과 | `share` 2개, `caller_name`, 첫 문장 "안녕하세요, 민수 님을 대신해 전화드린 AI 비서예요."(3.5), `RESERVATION`, 5분 |
| `AC27-1` 표시 번호 | `..._call_card_number_is_in_display_form` (8), `..._approval_list_shows_only_the_display_number` | 통과 | 1장 표 마지막 줄 |
| `AC27-1` `TOOL` 종류 | `..._tool_approval_keeps_three_choices_and_no_call` | 통과 | 할 일 지우기 승인은 `["ONCE","CONVERSATION","DENY"]`, `call` null |
| `AC27-1` 본인 것만 | `..._other_user_cannot_see_or_decide_the_call` | 통과 | bob 목록 비어 있음, bob의 `ONCE`·`DENY` 404, 통화 `REQUESTED`·승인 `PENDING` 그대로 |
| `AC27-2` 한 번 허용 → 걸기 | `..._once_places_one_practice_call_in_the_same_request` | 통과 | 200, 승인 `ALLOWED`·`scope ONCE`·`result_code OK`, 응답 `call.status` IN_PROGRESS(화면이 창을 여는 값), 알림 "연습 통화를 걸었어요: 정비소". 포트 `place` 1번(응답 전에), 통화 `IN_PROGRESS`, `placed_at`·`started_at` = 지금, `provider_ref == practice:answer:{id}`. LLM 호출 없음(DS-1). 활동 기록 `APPROVED`/`OK`/`APPLIED`, `request_id` = 승인 id |
| `AC27-2` 각본 | `..._practice_script_follows_purpose` (2), `..._queued_script_is_used_for_the_next_place` | 통과 | 7.2: `RESERVATION` → `counter_offer`, `CONFIRMATION` → `asks_private`, 큐 `long_talk`가 먼저 |
| `AC27-2` 거부 | `..._deny_marks_call_denied_without_placing` | 통과 | 200, 승인·통화 `DENIED`, 알림 "통화 요청을 거부했어요: 정비소", `place` 0번, 뒤의 `ONCE`는 409 |
| `AC27-2` 만료 | `..._after_30_minutes_the_decision_is_409_and_nothing_is_placed` (2), `..._at_29_minutes_59_seconds_the_decision_still_works` (2) | 통과 | +30분: 목록에서 빠짐, `ONCE`·`DENY` 모두 409 `APPROVAL_ALREADY_DECIDED`, 승인 `EXPIRED`, 통화 `REQUESTED` 그대로(3.2), 알림·`place` 없음. +29분 59초는 `ONCE` 걸림·`DENY` 거부 |
| `AC27-2` `CONVERSATION` → 400 | `..._choices_other_than_once_and_deny_are_400_and_change_nothing` (4) | 통과 | `CONVERSATION`, `ALWAYS`, `once`, 빈 문자열 → 400 `INVALID_REQUEST`. 승인 `PENDING`·통화 `REQUESTED`·알림 없음·`place` 0번. 400 뒤에도 `ONCE`는 됨(전송 표시를 붙잡지 않음) |
| `AC27-2` 걸기 실패 | `..._place_failure_ends_call_with_place_failed_and_200`, `..._failed_place_counts_toward_the_daily_limit` | 통과 | 200, 승인 `ALLOWED`·`OK`. 통화 `ENDED`·`PLACE_FAILED`, `placed_at` 있음, `provider_ref` 없음. 알림 둘: "연습 통화를 걸었어요: 정비소" 뒤 요약 `[연습 통화] 정비소 · 문의` / `결과: 연습 통화를 걸지 못했어요.` / `상대 답: 없음` / `사용자 확인 필요: 없음`(6.4·9.8), `calls.summary`·`summary_message_id`가 그 알림, `ai_generated false`. 진행 중이 아니라 다음 통화는 걸림 |
| `AC27-2` 두 번 허용 | `..._approving_twice_places_once` | 통과 | 1장 표 넷째 줄 |
| `AC27-4` 승인 때 시간대 | `test_ac27_4_request_at_1950_approved_at_2000_is_blocked`, `..._approved_at_195959_is_placed` | 통과 | 200, 승인 `ALLOWED` + `CALL_OUTSIDE_HOURS`, 응답 `call.status BLOCKED`, 통화 `BLOCKED`(`end_reason`·`placed_at` 없음), 알림 "통화 가능 시간(오전 9시~오후 8시)이 아니라 걸지 않았어요: 정비소", `place` 0번, 다시 결정 409 |
| `AC27-4` 승인 때 하루 5통 | `..._daily_limit_reached_after_request_blocks_approval`, `..._sixth_call_of_the_day_is_never_placed` | 통과 | 알림 "오늘 통화 5통을 모두 써서 걸지 않았어요: …" |
| `AC27-4` 승인 때 진행 중 | `..._active_call_after_request_blocks_approval` (3), `..._approving_a_second_request_while_first_is_in_progress_is_blocked`, `..._other_users_active_call_does_not_block_approval` | 통과 | `DIALING`·`IN_PROGRESS`·`TAKEN_OVER` 모두 `CALL_IN_PROGRESS`, 알림 "진행 중인 통화가 있어 걸지 않았어요: …". 공개 API만으로도(첫째 허용 뒤 둘째 허용) 같음. 다른 사용자 것은 막지 않음 |
| `AC27-4` 다시 검사 순서·범위 | `..._approval_recheck_runs_in_spec_order`, `..._approval_rechecks_number_and_purpose_from_the_stored_call` (3) | 통과 | 6.1 3-2 "3.4의 1, 3~8". 번호·용도는 행을 SQL로 바꿔 재현 |
| `AC27-4` 막힘 활동 기록 | `..._blocked_approval_activity_record_keeps_the_rule_code` | 통과 | `APPROVED`, `result_code CALL_OUTSIDE_HOURS`, `state`는 `APPLIED`가 아님(`NOT_APPLICABLE`) |
| `AC27-8` 승인 때 | `test_ac27_8_switch_turned_off_between_request_and_approval_blocks_placing`, `..._switch_off_is_checked_first_at_approval`, `..._switch_on_service_places_the_same_kind_of_request` (각 `[sqlite]`·`[pg]`) | 통과 | 1장 표 둘째 줄 |
| 경합 #1 | `test_ac27_call_races.py::test_race1_second_click_while_first_is_deciding_gets_409_and_places_once`, `..._deny_while_once_is_deciding_gets_409_and_once_wins`, `..._many_simultaneous_clicks_place_exactly_once` (각 `[sqlite]`·`[pg]`) | 통과 | 1장 표 넷째 줄. `ONCE` 중의 `DENY`도 409, `ONCE`가 이김 |
| 경합 #2 | `test_race2_second_approval_during_first_gets_409_then_blocked`, `..._two_simultaneous_approvals_leave_one_active_call` (각 `[sqlite]`·`[pg]`), `..._pg_other_session_starts_a_call_after_recheck_blocks` (`pg`만) | 통과 | 다른 통화 허용이 표시에 막히면 409 `SEND_IN_PROGRESS`(승인 `PENDING` 그대로), 다시 누르면 200 `BLOCKED` + `CALL_IN_PROGRESS`. 동시 둘은 하나만 `OK`·진행 중 1개·`place` 1번, 다른 하나는 `BLOCKED`+`CALL_IN_PROGRESS` 또는 409 `SEND_IN_PROGRESS`. PostgreSQL 깊은 길: 다시 검사를 지난 뒤 다른 세션이 진행 중 통화를 커밋 → 200 `BLOCKED` + `CALL_IN_PROGRESS`(6.1 3-4), 알림 하나, `place` 0번 |
| 경합 #3 | `test_race3_fourth_call_today_two_simultaneous_approvals_place_only_the_fifth` (`[sqlite]`·`[pg]`) | 통과 | 오늘 4통 + 동시 허용 둘: 5통째 하나만 걸림, 다른 하나는 `CALL_IN_PROGRESS` 또는 `SEND_IN_PROGRESS`. 5통째를 끝낸 뒤 남은 승인은 `CALL_DAILY_LIMIT`. `placed_at` 있는 통화 5개, `place` 1번 |

경합 테스트는 로컬에서 `[sqlite]`·`[pg]` 각 8번 더 돌려 모두 통과했다(흔들림 없음).

### 3. 이 PR 밖 (다음 PR, 결함 아님)

| 항목 | 어디서 |
| --- | --- |
| 6.2의 5 `advance` 한 번(걸자마자 첫 문장 줄), 받아쓰기 줄, 통화 작업, 진행 중 스위치 끔 `DISABLED`, 5분 | 10a |
| 끊기·내가 받기 API, 통화 기록 API, 30일 지우기, 통화 한 번을 끝까지 돌린 로그 검사, 10.4 #4~#7 | 10b |
| 화면(카드, 통화 창, `#approval-notice`) | 12a·12b |

### 4. 결함·질문·하네스 요청·남은 위험

- 코드 결함: 없음.
- 하네스 요청: 없음. CLAUDE.md "통화 승인·걸기 (KAN-56 9c)" 줄로 모두 재현했다. 스위치를 사이에 끄는 것은 같은 DB를 쓰는 앱 둘(켬·끔)로 했다(`two_apps` 픽스처, 파일 SQLite·PostgreSQL).
- spec 질문: 없음.
- 남은 위험 (spec대로라 결함 아님):
  1. 걸기 실패여도 승인 요청 `result_code`는 `OK`, 활동 기록은 `APPROVED`/`OK`/`APPLIED`다(6.1: 3단계 커밋 뒤 `place`, 실패는 응답을 바꾸지 않음). 실패는 통화 `PLACE_FAILED`와 요약 알림으로만 보인다. 활동 기록 화면만 보는 사용자는 걸린 것으로 읽을 수 있다. 연습 어댑터는 실제로 실패하지 않으므로(15장) 실제 어댑터 PR에서 다시 볼 것.
  2. 한 통 색인 충돌의 "표시를 잃은 뒤" 길(Dev 메모: 503 `LLM_UNAVAILABLE`, 모두 롤백, 다시 누르면 `BLOCKED`)은 전송 표시를 잃게 만들어야 해서 QA가 따로 재현하지 않았다. 표시를 쥔 채 충돌하는 길은 `pg`로 확인했다.
  3. 경합 #3의 "셈 → 잡기 사이" 깊은 길은 #2와 같은 색인이 막는다는 spec 10.4 설명에 기대고, `pg` 깊은 길 테스트는 #2 꼴(진행 중 통화가 끼어듦)로만 썼다.
  4. 9a·9b 남은 위험(보이지 않는 글자 우회, `caller_name` 금지 낱말 미검사 H-1, 활동 기록 대상 제목에 상대 이름)은 그대로다(사람 결정, 막지 않음).

### 5. 운영 환경 점검 (spec 15장)

| 항목 | 9c에서 |
| --- | --- |
| 스위치 | `test_ac27_8_switch_turned_off_between_request_and_approval_blocks_placing[sqlite·pg]`, `..._switch_off_is_checked_first_at_approval`. 배포 뒤 사람 확인은 확인 못 함: 운영 환경 없음 |
| 통화 작업 | 확인 못 함: 작업이 10a부터 |
| 한 통 규칙 (PostgreSQL 부분 유일 색인) | `test_race2_*[pg]`, `test_race2_pg_other_session_starts_a_call_after_recheck_blocks`, `test_race3_*[pg]` (`pg` 경합 #2·#3) |
| 30일 지우기 | 확인 못 함: 10b |
| `place` 실패 | `test_ac27_2_place_failure_ends_call_with_place_failed_and_200`, `..._failed_place_counts_toward_the_daily_limit`(연습 어댑터 테스트 스위치). 실제 어댑터는 다음 스프린트 |
| 시간대 (서버 UTC, 판단 KST) | `test_ac27_4_request_at_1950_approved_at_2000_is_blocked`, `..._approved_at_195959_is_placed` |
| 진행 폴링 | 확인 못 함: 10b·12a |
| 로그 (13장, POL-62) | 승인·걸기·걸기 실패 범위: `test_ac27_1_number_never_reaches_model_notices_activity_or_logs_after_placing`(DEBUG 로그에 번호·상대 이름·용건 없음). 통화 한 번을 끝까지 돌린 검사는 10b |

### 6. 실행 명령과 숫자

```bash
uv run pytest -q tests/acceptance/test_ac27_call_request.py tests/acceptance/test_ac27_call_races.py
                                                                  # 137 passed, 24 deselected (9b 83 + 9c 54)
TEST_PG_URL=postgresql+psycopg://postgres:postgres@localhost:5432/postgres \
  uv run pytest -q -m pg -rs tests/acceptance/test_ac27_call_request.py tests/acceptance/test_ac27_call_races.py
                                                                  # 24 passed, 건너뜀 0 (9b 14 + 9c 10, 로컬 PostgreSQL 16)
uv run pytest -q                                                  # 2590 passed, 608 deselected (Dev 2536 + QA 54)
TEST_PG_URL=… uv run pytest -q -m pg -rs                          # 197 passed, 건너뜀 0 (Dev 187 + QA 10)
uv run ruff check . && uv run ruff format --check .               # 통과
```

화면 테스트(`-m ui`)는 이 PR이 화면을 바꾸지 않아 CI `ui` 결과로 본다.

### 7. CI 실행·리포트 링크

| 무엇 | 링크 |
| --- | --- |
| CI (QA 커밋 `a87a4e7`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49626474852 (`test`, `pg`, `ui`, `allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49626475009 (`build` success). 이 줄을 더한 보고서 커밋에서도 CI를 다시 확인 |
| 테스트 리포트 | CI `allure-report` 잡 산출물 |
