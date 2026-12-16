# KAN-56 QA 보고서 — PR 10b (끊기·내가 받기, 통화 기록 API, 열람 기록, 30일 지우기)

기준: spec `docs/specs/KAN-56/spec.md`(G2 승인, `docs/specs/sprint6-g2-review.md` 반영) 3.1·3.2, 3.3 표시 형식, 5.3~5.7, 6.2의 4, 6.3의 3·8·9와 끝(10분에 한 번), 6.4의 1, 6.5, 6.6, 9.8 끝난 까닭 문구, 10.1 `call_access_logs`, 10.4 #4(끊기·받기 쪽)·#6·#7, 11장, 13장, 15장, 16장 10b 행·경합 행, 16.1, 16.2, W-9~W-15·W-19, 20.2 제안 1·2. 기획서 S27 `AC27-5`(끊기·받기 부분)·`AC27-7`, 정책서 POL-17·61·62와 8장 새 코드 세 행. 6.3의 9는 10a 리뷰 S-1로 Dev가 바꾼 순서(상태 파일 "기록할 것" ①, 리드 메모: 서비스가 끊는 끝의 포트 `hang_up`은 끝내기 커밋 뒤, 이긴 경우만)를 기대값으로 삼았다.

## PR 10b KAN-56 PR #66 (`agent/dev-KAN-56-10b`)

대상 Dev 마지막 커밋 `7c57e77`(Dev CI `test`·`pg`·`ui`·`allure-report`·`build` 모두 success). 마이그레이션 `0013_call_access_logs`의 `down_revision`은 `0011_call_lines`이고 8a(PR #65, 0012)와의 사슬은 리드가 merge 때 고친다(QA는 건드리지 않음, #65도 건드리지 않음).

QA는 애플리케이션 코드(`app/**`)와 Dev 테스트(`tests/unit/test_call_control.py`, `tests/api/test_call_control_api.py`, `test_call_records*.py`, `test_call_purge.py` 등)를 읽지 않았다(변이 검사 대상 PR 아님). 공개 HTTP API(대화·메시지·승인·`/v1/calls`), FakeLlm 각본, FixedClock, CLAUDE.md "가짜 어댑터 사용법"의 9b·9c·10a·10b 줄(`container.calls.run_due()`, `container.calls.purge(now)`, `container.calls.hang_up`·`take_over`, `container.telephony`의 `queue`·`calls`와 `place`·`events`·`hang_up`·`take_over` 덮기, 통화 심기), spec 10.1 테이블 `calls`·`call_lines`·`call_access_logs`의 SQL 읽기만 썼다. 공개 이름(`CallService.hang_up`·`take_over`·`purge`·`detail`·`list_calls`·`run_due`, `PracticeTelephony` 메서드, `TelephonyError`)은 `inspect.signature`로만 봤다. 기대값은 spec 문장에서 정했다.

### 1. 결론

**10b 범위 AC 2개(`AC27-5` 끊기·받기, `AC27-7`)와 경합 10.4 #4(끊기·받기 쪽)·#6, 리드가 짚은 받기 대 작업 경합(6.3의 9 바뀐 순서) 모두 통과. 새 인수 테스트 90개(로컬 78 + `pg` 12: 새 `tests/acceptance/test_ac27_call_control.py` 46, `tests/acceptance/test_ac27_call_records.py` 44), 기존 QA 테스트 하나 다시 확인·강화(I-28). 코드 결함 0, 하네스 요청 0, QA spec 질문 3(모두 막지 않음, 4장).**

리드가 짚은 것:

| 확인할 것 | 결과 | 테스트 |
| --- | --- | --- |
| Dev가 바꾼 QA 테스트(I-28) `test_ac27_3_there_is_no_api_to_create_an_approval` | 좁힘은 맞다. spec 5.5·5.6이 POST 둘을 더했고, 둘은 `{call_id}`로 이미 건 통화만 제어한다. 다만 `posts <= control`은 "둘이 통화·승인을 만들지 않는다"를 증명하지 않아 QA가 강화했다: `/v1/calls` POST 집합이 정확히 둘(`==`), `POST /v1/calls`·`/v1/calls/new`·`/v1/calls/new/place`는 404·405, 둘에 없는 id로 통화 만들기 본문을 보내도 404 `CALL_NOT_FOUND`이고 승인 요청 0·통화 0·포트 호출 0. 걸지 않은 통화(`REQUESTED`, 승인 대기)에 끊기·받기 → 404, 통화 `REQUESTED`·`placed_at` 없음 그대로, 승인 `PENDING` 그대로, `place` 0번, 줄 0 | `test_ac27_3_there_is_no_api_to_create_an_approval`(고침), `test_ac27_5_requested_call_is_404_and_control_never_places_or_approves[hangup·takeover]` |
| 받기 대 작업 경합(6.3의 9 바뀐 순서), 파일 SQLite·PostgreSQL | 통과. 작업이 `long_talk` 통화를 `IN_PROGRESS`로 읽고 300초 끝(`TIME_LIMIT`)을 하려는 사이(포트 `events` 안)에 내가 받기가 먼저 커밋 → 받기 200, 포트 `hang_up` **0번**(받은 통화를 끊지 않음), AI 마무리 줄 "통화 시간 5분이 다 되어 이만 끊을게요." 없음, 받은 뒤 AI 줄 없음, 마지막 두 줄 SYSTEM 받기 줄 → SYSTEM "통화 시간 5분이 다 되어 연습 통화를 마쳤어요.", `TIME_LIMIT`, 요약 1개. 같은 자리에서 `ADAPTER_ERROR`(세 번째 읽기 실패)·`POLICY_STOP`(share 밖 정보)을 하려던 경우도 받은 통화는 `TAKEN_OVER` 그대로, `hang_up` 0번, 어긴 줄 저장 없음, 요약 없음. 반대로 작업이 먼저면 AI 마무리 줄 + `hang_up` 1번, 뒤의 받기·끊기 409. 옛 순서("`_end` 전에 `hang_up` 먼저")였다면 첫 테스트는 `hang_up` 1번으로 실패한다 | `test_race4_takeover_wins_over_the_jobs_five_minute_end_no_port_hangup`, `test_race4_takeover_during_adapter_error_end_keeps_the_taken_over_call`, `test_race4_takeover_during_policy_stop_keeps_the_taken_over_call`, `test_race4_job_wins_then_takeover_and_hangup_are_409`, `test_race4_hangup_wins_over_the_jobs_five_minute_end` (각 `[sqlite]`·`[pg]`) |
| 경합 #4 동시(끊기·받기·두 파드 작업) | 통과. 장벽으로 맞춘 네 스레드(끊기, 다른 파드로 받기, 파드 둘의 `run_due`), 300초 → 상태 `ENDED` 하나(`HUNG_UP` 또는 `TIME_LIMIT`, `HUNG_UP`이면 끊기 200), 요약 1개, 5xx·스레드 예외 없음, 받은 뒤 AI 줄 없음, 받기 줄·5분 줄 각각 1개 이하. 3회 × `[sqlite]`·`[pg]`, 경합 테스트 20개를 11번 더 돌려 실패 0 | `test_race4_hangup_takeover_and_two_pods_at_five_minutes_end_once[0-2]` |
| 경합 #6 걸기 중 누름(순서 고정) | 통과. 포트 `place` 안(표식을 돌려주기 전)에서 끊기 → 승인 200, `ENDED`·`HUNG_UP` 유지, 걸기가 돌려준 표식으로 포트 `hang_up` 1번, AI 줄 없음, 요약 "결과: 사용자가 끊었어요." 1개, 뒤 작업이 바꾸지 않음. 받기 → `TAKEN_OVER` 유지, `started_at`·표식 있음, 포트 `take_over`(그 표식) 1번, 줄은 SYSTEM 받기 줄 하나뿐 | `test_race6_*` (2) |
| 열람 기록·로그에 번호·받아쓰기·본문 없음 | 통과. `call_access_logs` 칼럼은 정확히 `id`·`user_id`·`call_id`·`viewed_at`, 값에 번호 다섯 꼴·상대 이름·용건·받아쓰기·share·내 이름 없음. 통화 둘을 요청 → 허용 → 진행 → 폴링(남의 것 404 포함) → 목록 → 받기 → 끊기 → 30일 지우기까지 돌린 DEBUG 로그 전체에 번호 다섯 꼴과 정리된 꼴, 상대 이름, 용건, share label·value, 내 이름, `provider_ref`, `practice:`, 모든 받아쓰기 줄, 요약 각 줄, `[연습 통화]`, `after_seq=` 값이 없고, 요청 로그는 경로 틀 `path=/v1/calls/{call_id} status=200`. 포트 실패 503 로그에도 번호·이름·용건·표식·포트 예외 메시지가 없음 | `test_ac27_7_access_log_rows_carry_no_number_or_content`, `test_ac27_7_logs_hold_no_number_transcript_or_summary`, `test_ac27_5_port_failure_logs_no_number_name_or_ref` |
| 연습 어댑터만 | 모든 테스트가 `PracticeTelephony`(또는 그 메서드를 덮은 것)만 쓴다. 실제 통화·외부 호출 없음 |

### 2. AC별 결과

| AC | 테스트 | 결과 | 비고 |
| --- | --- | --- | --- |
| `AC27-5` 끊기 | `test_ac27_5_hangup_ends_the_call_at_once_with_hung_up` | 통과 | 200, 5.3 항목 열 칸(번호·용건·받아쓰기·요약 없음), `ENDED`·`HUNG_UP`, `ended_at` = 지금(Z), 포트 `hang_up`(그 표식) 1번, 요약 알림 1개 `결과: 사용자가 끊었어요.` |
| `AC27-5` 다시 끊기 | `..._hangup_twice_is_409_call_already_ended`, `..._hangup_after_the_call_finished_by_itself_is_409` | 통과 | 409 `CALL_ALREADY_ENDED`, 행·`hang_up`·요약 그대로. 각본이 끝낸 통화에 끊기·받기도 409, `COMPLETED` 그대로 |
| `AC27-5` 끊기 본문 무시 | `..._hangup_ignores_any_body` | 통과 | 5.5 "있어도 무시" |
| `AC27-5` 표식 없는 `DIALING` 끊기 | `..._hangup_of_a_dialing_call_without_ref_does_not_call_the_port` | 통과 | 6.5 "provider_ref가 있으면": 포트 호출 없이 `HUNG_UP` |
| `AC27-5` 받은 통화 끊기 | `..._hangup_after_takeover_ends_the_call` | 통과 | 진행 중 셋 모두 끊을 수 있음 |
| `AC27-5` 끊은 뒤 다음 통화 | `..._ended_call_frees_the_one_call_rule` | 통과 | |
| `AC27-5` 내가 받기 | `..._takeover_changes_state_to_taken_over_with_a_system_line` | 통과 | 200, `TAKEN_OVER`, `taken_over_at` = 지금, 포트 `take_over`(그 표식) 1번, 마지막 줄 SYSTEM "사용자가 통화를 받았어요(연습 통화라 실제로 연결되지는 않아요).", `hang_up` 없음, 요약 없음 |
| `AC27-5` 다시 받기 | `..._takeover_twice_is_200_with_the_same_result` | 통과 | W-12: 같은 응답, `taken_over_at` 그대로, SYSTEM 줄 1개 |
| `AC27-5` 끝난 통화 받기 | `..._takeover_of_an_ended_call_is_409` | 통과 | 409, 행·줄 그대로 |
| `AC27-5` `DIALING` 받기 | `..._takeover_of_a_dialing_call` | 통과 | 표식 없으면 포트 호출 없음 |
| `AC27-5` 받은 뒤 AI 말 없음·5분 | `..._after_takeover_the_ai_says_nothing_and_five_minutes_end_it` | 통과 | 241초까지 줄 늘지 않음, 299초 `TAKEN_OVER`, 300초 SYSTEM 5분 줄 + `TIME_LIMIT`, 포트 `hang_up` 0번(W-13, 6.3의 9) |
| `AC27-5` 404 | `..._other_users_call_is_404_and_untouched`, `..._unknown_call_is_404`, `..._requested_call_is_404_*`, `..._not_placed_statuses_are_404` (`REQUESTED`·`DENIED`·`BLOCKED`) | 통과 | 남의 것·없는 id·uuid 아닌 id·걸지 않은 통화 → 404 `CALL_NOT_FOUND`, 상태 그대로 |
| `AC27-5` 503 | `..._port_hangup_failure_is_503_*`, `..._port_takeover_failure_is_503_*` | 통과 | 503 `CALL_CONTROL_FAILED`, 행·줄 그대로(`IN_PROGRESS`, 요약 없음, 받기 줄 없음), 포트가 나아지면 다시 눌러 200 |
| `AC27-5` 인증 | `..._control_api_needs_the_user_header` | 통과 | 머리글 없으면 401, 상태 그대로 |
| 경합 #4·#6 | 1장 표 | 통과 | |
| `AC27-7` 목록 | `test_ac27_7_list_shows_only_placed_calls_newest_first`, `..._list_item_has_no_number_task_lines_or_summary`, `..._list_default_limit_is_20_and_50_is_the_max`, `..._list_bad_limit_is_400`(5), `..._list_bad_cursor_is_400`(4), `..._list_is_only_the_users_own_and_leaves_no_access_log`, `..._list_needs_the_user_header` | 통과 | 걸기 시작한 통화만, `placed_at` 내림차순·같으면 `id` 내림차순, 커서로 끝까지 읽어도 같은 순서(쪽 1·2), 기본 20·최대 50, `limit` 0·51·-1·글자·빈 값과 틀린 커서 400 `INVALID_REQUEST`, 칸 열 개, 번호·용건·받아쓰기·share·요약 없음, 본인 것만, 열람 기록 없음(W-10) |
| `AC27-7` 한 건 | `..._detail_has_the_spec_fields`, `..._detail_polling_returns_only_lines_after_after_seq`, `..._detail_bad_after_seq_is_400_*`(4) | 통과 | 5.4 칸 20개 정확히, 번호 표시 형식 "010-1234-5678", 용건·share·내 이름·예상 분, 시각 Z, 줄 넷(`seq`·`speaker`·`text`·`at`)이 7.2 각본 그대로, `last_seq 4`, 요약 = 대화 알림. 폴링: `after_seq`보다 큰 줄만(1 → 2 → 3·4), 새 줄이 없으면 `[]`·`last_seq` 그대로. `after_seq` -1·글자·1.5·빈 값 400, 기록 없음 |
| `AC27-7` 다른 사용자 404 | `..._other_users_call_is_404_and_leaves_no_access_log`, `..._not_placed_call_is_404`(3), `..._requested_call_from_a_real_request_is_404` | 통과 | 404 본문에 번호·이름·용건 없음, 목록에도 없음, 열람 기록 없음 |
| `AC27-7` 볼 때마다 열람 기록 | `..._every_200_view_leaves_one_access_log_row`, `..._access_log_survives_on_both_databases[sqlite·pg]` | 통과 | 200 세 번(폴링 포함) → 세 줄(`alice`, 그 통화, `viewed_at` = 각 시각, id 다름), 목록·받기는 +0, 404는 +0 |
| `AC27-7` 30일 지우기 | `..._thirty_days_after_the_end_lines_and_summary_are_deleted`, `..._purged_call_api_shows_content_deleted`, `..._twenty_nine_days_later_nothing_is_deleted`, `..._purge_boundary_is_strictly_older_than_thirty_days`, `..._in_progress_and_recent_calls_are_never_purged`, `..._purge_runs_from_the_job_at_most_every_ten_minutes`, `..._two_pods_purging_at_once_give_the_same_result[sqlite·pg]` | 통과 | 끝 + 30일 1분 `run_due` → 줄 0, `summary` NULL, `share '[]'`(W-19), `content_deleted_at` = 지금, 번호·이름·용건·상태·시각 그대로, 요약 알림 본문만 "통화 요약은 30일이 지나 지웠어요."(다른 알림 그대로), 열람 기록 남음. API `lines []`·`summary null`·`share []`·`content_deleted true`, 번호·용건은 보임, 폴링하던 화면(`after_seq` = 앞 `last_seq`)에는 `last_seq` 그대로, 목록 `content_deleted true`. 29일 23시간은 그대로. 꼭 30일은 남고 1초 넘으면 지움, 다시 지우면 0. 받은 통화는 30일 넘어도 안 지움. `run_due`의 지우기는 10분에 한 번(5분 뒤 다시 돌아도 안 지우고 10분 1초 뒤 지움). 두 파드 동시 지우기 → 오류 없음, 결과 한 번 지운 것과 같음 |
| `AC27-7` 걸지 않은 요청 행(W-15) | `test_w15_unplaced_call_rows_older_than_thirty_days_are_deleted`, `test_w15_requested_call_from_a_real_request_is_deleted_after_thirty_days` | 통과 | `created_at` 30일 넘은 `REQUESTED`·`DENIED`·`BLOCKED` 셋 삭제(`purge`가 3을 돌려줌), 29일 것과 걸었던 통화 행은 남음. 실제 요청으로 만든 `REQUESTED`도 30일 뒤 행 없음 |
| `AC27-7` 녹음 없음 | `test_ac27_7_no_recording_column_or_table[sqlite·pg]` | 통과 | 녹음·오디오·음성 이름의 테이블 없음, `calls`·`call_lines`·`call_access_logs`에 그런 칼럼 없음 |
| `AC27-7` 테이블 | `test_call_access_logs_table_matches_spec[sqlite·pg]` | 통과 | 칼럼 넷, 길이 36·64·36, PK `id`, FK 없음, 색인 `(call_id, viewed_at)` |
| `AC27-7` 로그 | 1장 표 | 통과 | |
| I-28 | `test_ac27_3_there_is_no_api_to_create_an_approval` | 통과 | 1장 표 첫째 줄 |

### 3. 이 PR 밖 (다음 PR, 결함 아님)

| 항목 | 어디서 |
| --- | --- |
| 화면: `#call-hangup`·`#call-takeover`, `#call-status`, 기록 `#call-list`·`dialog#call-dialog`·`[data-testid=call-content-deleted]`, 9.8 문구(정책서 8장 새 세 행의 괄호 벗기기) | 12a·12b (CI `ui`) |
| 30일 지우기와 기록 보기 동시(10.4 #7) | spec이 PostgreSQL 확인 "아니오", READ COMMITTED 설명뿐. 지운 뒤 상태 보기는 `test_ac27_7_purged_call_api_shows_content_deleted` |

### 4. 결함·질문·하네스 요청·남은 위험

- 코드 결함: 없음.
- 하네스 요청: 없음. CLAUDE.md 10b 줄로 모두 재현했다(포트 실패는 `container.telephony`의 `hang_up`·`take_over` 덮기 — `container.calls`가 같은 객체를 씀을 확인, 걸기 중 누름은 `place` 덮기, 작업 도중 누름은 `events` 덮기).
- spec 질문(QA, 막지 않음):
  1. 6.3의 9 문장: Dev가 바꾼 순서(서비스가 끊는 끝의 포트 `hang_up`은 끝내기 커밋 뒤, 이긴 경우만, 읽은 상태로만 끝내고 0행이면 새로 읽은 통화로 한 번 다시 고름)를 QA가 기대값으로 삼았다. spec 6.3의 9와 10.4 #4 기대 결과에 "작업이 `ADAPTER_ERROR`·`POLICY_STOP`·`DISABLED`로 끝내려는 사이 받은 통화는 끝내지 않고 `TAKEN_OVER`로 남는다(끊지 않음)"를 한 줄 더하기를 제안한다(Dev ① 요청과 같은 건).
  2. 5.6 응답 모양을 spec이 정하지 않았다. Dev는 5.5(5.3 항목)와 맞췄고 QA는 그 모양(칸 열 개)으로 봤다. 5.6에 "5.5와 같은 모양" 한 마디를 제안한다. 또 "이미 `TAKEN_OVER`면 그대로 200(같은 결과)"를 QA는 SYSTEM 줄을 더하지 않고 `taken_over_at`도 그대로로 읽었다.
  3. 5.4 "30일 지우기 뒤 `last_seq`는 그대로": Dev가 올린 질문과 같은 건. QA는 정할 수 있는 폴링 꼴(`after_seq` = 앞 `last_seq` → 그대로)만 테스트했고, 지운 뒤 `after_seq` 없이 처음 보는 꼴(Dev는 0)은 기대값을 정할 수 없어 테스트하지 않았다.
- 남은 위험 (결함 아님):
  1. `DISABLED`(진행 중 스위치 끔)와 내가 받기가 겹치는 꼴은 하네스로 그 사이에 끼어들 자리(포트 호출)가 없어 결정적으로 재현하지 못했다. 같은 규칙(읽은 상태로만 끝냄)의 `TIME_LIMIT`·`ADAPTER_ERROR`·`POLICY_STOP` 세 꼴은 통과.
  2. 열람 기록 보관 기간이 없다(20.2 제안 2, G2 P-2 사람 결정 대기). 5분 통화를 2초마다 폴링하면 최대 150줄(W-11).
  3. 마이그레이션 `0013_call_access_logs`의 `down_revision`이 `0011_call_lines`. 8a(0012)와의 사슬은 리드가 merge 때 고친다. QA 테스트는 리비전 번호에 기대지 않는다(HEAD 상수 셋은 Dev가 I-28로 바꿈).
  4. 10b 뒤에도 화면(12a·12b)이 없어 계속 `CALLING_ENABLED=false` 권장(Dev 운영 메모와 같음).

### 5. 운영 환경 점검 (spec 15장)

| 항목 | 10b에서 |
| --- | --- |
| 스위치 | 바뀜 없음. 확인은 9b·9c·10a(`AC27-8`). 배포 뒤 사람 확인은 확인 못 함: 운영 환경 없음 |
| 통화 작업 (파드마다, 조건부 UPDATE) | 끊기·받기와 두 파드 작업 동시: `test_race4_hangup_takeover_and_two_pods_at_five_minutes_end_once[pg]`, 작업 도중 받기·끊기 `test_race4_*[pg]`. 여러 파드 실제 동작은 확인 못 함: 스테이징 없음 |
| 한 통 규칙 | 끊은 통화가 다음 통화를 막지 않음: `test_ac27_5_ended_call_frees_the_one_call_rule` |
| 30일 지우기 (파드마다 10분에 한 번, 두 파드 같은 결과) | `test_ac27_7_purge_runs_from_the_job_at_most_every_ten_minutes`, `test_ac27_7_two_pods_purging_at_once_give_the_same_result[sqlite·pg]`(spec은 PostgreSQL 동시 지우기를 따로 확인하지 않는다고 했으나 QA가 더함). `CALL_TICK_SECONDS=0`이면 지우기도 멈춤(12장)은 운영 설정이라 확인 못 함 |
| `place` 실패 | 9c에서 확인. 10b는 포트 `hang_up`·`take_over` 실패 503: `test_ac27_5_port_*_failure_is_503_*` |
| 시간대 | 바뀜 없음. API 시각 Z: `test_ac27_7_detail_has_the_spec_fields`, `test_ac27_5_hangup_ends_the_call_at_once_with_hung_up` |
| 진행 폴링 | API 꼴: `test_ac27_7_detail_polling_returns_only_lines_after_after_seq`, 폴링마다 열람 기록 `test_ac27_7_every_200_view_leaves_one_access_log_row`. 로드밸런서 뒤 운영 지연은 확인 못 함(화면은 12a) |
| 로그·접근 로그 (13장, POL-17·62) | `test_ac27_7_logs_hold_no_number_transcript_or_summary`(DEBUG 전체, 경로 틀, `after_seq` 값 없음), `test_ac27_5_port_failure_logs_no_number_name_or_ref`. 실제 uvicorn 접근 로그의 질의 버림(`DropQueryString`)은 기존 동작이라 따로 보지 않음 |

### 6. 실행 명령과 숫자

```bash
uv run pytest -q tests/acceptance/test_ac27_call_control.py tests/acceptance/test_ac27_call_records.py
                                                                  # 78 passed, 12 deselected
TEST_PG_URL=postgresql+psycopg://postgres:postgres@localhost:5432/postgres \
  uv run pytest -q -m pg -rs tests/acceptance/test_ac27_call_control.py tests/acceptance/test_ac27_call_records.py
                                                                  # 12 passed, 건너뜀 0 (로컬 PostgreSQL 16)
uv run pytest -q -m "pg or not pg" tests/acceptance/test_ac27_call_control.py \
  tests/acceptance/test_ac27_call_records.py -k "race or two_pods"  # 20 passed × 11번 (흔들림 없음)
uv run pytest -m "not ui and not perf and not pg" --cov --cov-fail-under=85
                                                                  # 3213 passed, 3 skipped(live, 원래부터),
                                                                  # 765 deselected, 2 xfailed, 커버리지 99.55%
                                                                  # (Dev 3135 + QA 78)
TEST_PG_URL=… uv run pytest -q -m pg -rs                          # 357 passed, 건너뜀 0 (Dev 345 + QA 12)
uv run ruff check . && uv run ruff format --check .               # 통과
```

화면 테스트(`-m ui`)는 이 PR이 화면을 바꾸지 않아 CI `ui` 결과로 본다.

### 7. CI 실행·리포트 링크

| 무엇 | 링크 |
| --- | --- |
| CI (Dev 커밋 `7c57e77`) | `test`·`pg`·`ui`·`allure-report`·`build` success |
| CI (QA 커밋 `7405a8c`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49695322815 (`test`, `pg`, `ui`, `allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49695322844 (`build` success). 이 줄을 더한 보고서 커밋에서도 CI를 다시 확인 |
| 테스트 리포트 | CI `allure-report` 잡 산출물 |
