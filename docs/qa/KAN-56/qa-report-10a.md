# KAN-56 QA 보고서 — PR 10a (연습 통화 진행·끝·요약)

기준: spec `docs/specs/KAN-56/spec.md`(G2 승인, `docs/specs/sprint6-g2-review.md` 반영) 3.2(끝난 까닭 9개), 3.5, 6.2의 5, 6.3, 6.4, 7.1~7.3, 9.8 끝난 까닭 문구, 10.1 `call_lines`, 10.4 #4(작업끼리)·#5, 12장, 13장, 15장, 16장 10a 행·경합 행, 16.2 QA 메모. 기획서 S27 `AC27-2`·`AC27-5`·`AC27-6`·`AC27-8`, 정책서 POL-57·58·60·61·62·64·65. 9c 리뷰 S-1(`docs/review/KAN-56/review-9c.md`, 10a로 이월).

## PR 10a KAN-56 PR #63 (`agent/dev-KAN-56-10a`)

대상 Dev 마지막 커밋 `4b28cb5`. `origin/main`(`facd109`, PR 9c merge)은 이미 브랜치에 들어 있어 merge할 것이 없었다. 이 PR은 spec 18장 순서 4대로 걸기 끝의 `advance` 한 번, 통화 작업(`CALL_TICK_SECONDS`, `run_due`·`advance`), 일반화한 `_end`(끝난 까닭 9개, 요약 표 전체, 이긴 쪽만 알림 한 번), 연습 각본 다섯, 서비스 가드(7.3), `call_lines`(마이그레이션 `0012_call_lines`, `down_revision`은 임시로 `0009…`, 리드가 merge 때 사슬을 고침 — QA는 건드리지 않음)를 담는다. `app/` 453줄은 리드가 ③ 크기 예외로 받아들였다.

QA는 애플리케이션 코드(`app/**`)와 Dev 테스트(`tests/unit/test_call_progress.py`, `tests/api/test_call_progress_api.py` 등)를 읽지 않았다(변이 검사 대상 PR 아님). 공개 HTTP API(대화·메시지·승인), FakeLlm 각본, FixedClock, CLAUDE.md "가짜 어댑터 사용법"의 "통화 승인·걸기 (KAN-56 9c)"·"연습 통화 진행·끝 (KAN-56 10a)" 줄(`container.calls.run_due()`·`TickResult`, `container.telephony.queue`·`calls`·`events` 덮기, 스위치 끈 `CallService(...)`, `UPDATE calls SET status = 'TAKEN_OVER'`, `call_tick_seconds`로 작업 켜기), spec 10.1 테이블 `calls`·`call_lines`와 KAN-36 3.2 `approval_requests`의 SQL 읽기만 썼다. 공개 이름(`CallService`, `PracticeTelephony`, `CallEvent`, `CallBrief`, `TickResult`, `CallService.brief`)은 `inspect.signature`로만 봤다. 기대값은 spec 문장에서 정했다. `GET /v1/calls/{id}`로 줄·요약을 보는 부분은 10b라 저장 결과(테이블)로 봤다.

### 1. 결론

**10a 범위 AC 4개(`AC27-2` 통화, `AC27-5` 5분, `AC27-6`, `AC27-8` 진행 중)와 경합 10.4 #4(작업끼리)·#5, 9c 리뷰 S-1 모두 통과. 새 인수 테스트 54개(로컬 48 + `pg` 6, `tests/acceptance/test_ac27_call_run.py`), 코드 결함 0, 하네스 요청 0, QA spec 질문 0.**

리드가 짚은 것을 모두 확인했다.

| 확인할 것 | 결과 | 테스트 |
| --- | --- | --- |
| 5분이면 끝남 | 통과. `long_talk` 299초 진행 중·끊기 없음, 300초 `TIME_LIMIT`, 마지막 줄 AI "통화 시간 5분이 다 되어 이만 끊을게요. 감사합니다.", 포트 `hang_up` 정확히 1번(그 표식), 줄은 각본 그대로(0·3초, 6+30k초 상대·8+30k초 AI 10번씩). 작업이 10분 늦게 돌아도 300초 뒤 사건은 없음. 내가 받은 통화는 사건을 읽지 않고(각본 끝 11초가 지나도 줄 없음) 300초에 SYSTEM 줄 "통화 시간 5분이 다 되어 연습 통화를 마쳤어요." + `TIME_LIMIT` | `test_ac27_5_*` (3) |
| 통화 중 스위치를 끄면 끝남 | 통과(SQLite 파일·PostgreSQL). 같은 DB의 끈 앱(다른 파드·재배포)이 돌린 `run_due` → `DISABLED`, 첫 줄 뒤에 AI "통화 기능이 꺼져 통화를 마칠게요. 감사합니다."만 더함(6.3의 1이 사건 읽기보다 먼저), 요약 `결과: 통화 기능이 꺼져 끊었어요.` 하나. 켠 파드가 뒤에 돌아도 그대로. 끈 `CallService` 객체로도 같음 | `test_ac27_8_switch_turned_off_mid_call_ends_it_on_the_next_tick[sqlite·pg]`, `test_ac27_8_switch_off_service_object_ends_call_disabled` |
| 요약은 동시 작업에서도 정확히 한 번 | 통과(`[sqlite]`·`[pg]`, 각 8번 더 돌려 흔들림 없음). 두 파드 × 두 스레드가 장벽으로 맞춰 같은 순간 `run_due`, 사용자 셋의 통화: 끝(`COMPLETED`)·5분(`TIME_LIMIT`)·진행 중 모두 줄은 seq 1부터 빈틈·겹침 없이, `event_seq` = 줄 수, 마무리 줄 1개, 통화마다 요약 알림 1개, `calls.summary_message_id`가 그 알림, ERROR 로그 없음. 요약 알림과 같은 대화의 사용자 메시지를 동시에 저장해도(순번 충돌 가능, 6.4의 3) 요약 하나·사용자 메시지 그대로. 끝난 뒤 작업이 더 돌아도 줄·알림·끊기가 늘지 않음 | `test_race4_*` (4 × `[sqlite]`·`[pg]`), `test_ac27_2_summary_is_posted_once_even_after_more_ticks`, `test_call_job_runs_every_call_tick_seconds_and_ends_the_call` |
| 가드 위반은 `POLICY_STOP` | 통과. share 밖 label을 `disclosed`로 준 AI 줄 → 그 줄부터 버리고 SYSTEM "안전 규칙에 맞지 않아 통화를 끊었어요.", `POLICY_STOP`, `hang_up` 1번, 요약 `결과: 안전 규칙에 맞지 않아 끊었어요.`, 말하려던 값은 줄·요약 어디에도 없음. 첫 줄이 AI 밝힘 문장이 아닌 네 꼴(상대가 먼저, AI가 밝히지 않음, 사용자 행세, SYSTEM이 같은 문장) → 걸자마자(승인 응답 안) `POLICY_STOP`, 어긴 줄 저장 없음. 같은 읽기에 CALLEE 줄 뒤 AI 첫 문장이 와도 막음. 대조: share 안 label, 이름 있는 정확한 첫 문장은 막지 않음 | `test_ac27_6_ai_line_disclosing_*` (2), `test_ac27_2_first_line_that_is_not_the_ai_opening_stops_the_call` (4), `..._callee_line_before_the_opening_*`, `..._correct_opening_from_a_custom_port_is_accepted` |
| 번호가 받아쓰기·요약·알림·로그에 없음 | 통과. 끝난 까닭 다섯(`COMPLETED`, `CALLEE_DECLINED_AI`, `TIME_LIMIT`, `DISABLED`, `POLICY_STOP`)을 거친 뒤 모든 줄·`calls.summary`·대화 알림에 번호 다섯 꼴이 없음. DEBUG 로그 전체에 번호, 상대 이름 둘, 용건, 말해도 되는 정보(label·value), 모든 받아쓰기 줄, 요약 본문, `[연습 통화]`, `provider_ref`가 없음(13장) | `test_ac27_2_no_number_in_lines_summary_notices_or_logs` |
| AI 첫 문장이 첫 줄 | 통과. 승인 응답 직후(작업 전) 줄은 seq 1 AI "안녕하세요, 고객님을 대신해 전화드린 AI 비서예요." 하나, `at` = 연결 시각, `event_seq 1`. 이름 있으면 "안녕하세요, 민수 님을 대신해 전화드린 AI 비서예요."이고 CALLEE 줄보다 앞 | `test_ac27_2_first_line_right_after_placing_is_the_ai_opening`, `..._opening_uses_caller_name_when_given` |
| 연습 각본은 결정적 | 통과. 각본 넷(`answer`·`counter_offer`·`asks_private`·`declines_ai`)마다 같은 입력 두 통을 한 번에 몰아 돌린 것과 1초마다 돌린 것이 줄·시각·끝난 까닭·요약까지 같음. `events`는 같은 인자로 두 번, 새 어댑터 인스턴스(다른 파드)로 불러도 같은 사건, seq 1부터, `at <= now`, LLM 호출 없음(DS-1) | `test_ac27_2_practice_script_gives_the_same_lines_however_it_is_ticked` (4), `..._practice_events_are_stateless_across_adapter_instances` |
| `call.approval_id` 불일치 409 (9c S-1) | 통과. 승인 A의 `tool_input`이 같은 사용자의 통화 B를 가리키면 A 허용 → 409 `APPROVAL_ALREADY_DECIDED`, 걸기 0번, A `PENDING` 그대로, 두 통화 `REQUESTED`, 줄 없음. B 자신의 승인으로는 걸림. 다른 사용자 통화를 가리켜도 걸지 않음 | `test_s1_*` (2) |

### 2. AC별 결과

| AC | 테스트 | 결과 | 비고 |
| --- | --- | --- | --- |
| `AC27-2` 첫 문장 | `test_ac27_2_first_line_right_after_placing_is_the_ai_opening`, `..._opening_uses_caller_name_when_given` | 통과 | 3.5 두 꼴, 6.2의 5 |
| `AC27-2` 끝까지 → 요약 | `..._answer_script_runs_to_completed_with_one_summary_notice` | 통과 | +11초 → `TickResult.ended 1`, `ENDED`·`COMPLETED`, `ended_at` = 지금, 줄 넷(0·3·6·9초, 7.2 문장 그대로), 요약 `[연습 통화] 정비소 · 문의` / `결과: 통화를 마쳤어요.` / `상대 답: 네, 확인해 볼게요. 오늘 오후 5시쯤 끝날 예정이에요.` / `사용자 확인 필요: 없음`, 알림 순서 "연습 통화를 걸었어요" → 요약 |
| `AC27-2` 진행 | `..._lines_arrive_as_the_script_time_passes` | 통과 | 2·3·8·10초 줄 수, 끝 사건 전 요약 없음 |
| `AC27-2` 요약 알림 꼴 | `..._summary_notice_is_not_ai_generated_and_not_sent_to_the_model`, `..._summary_is_posted_once_even_after_more_ticks` | 통과 | `role notice`, `ai_generated false`, 다음 턴 LLM 입력에 요약·상대 말 없음(6.4의 2), 상대가 끝낸 통화는 `hang_up` 없음 |
| `AC27-2` 각본별 | `..._counter_offer_leaves_user_check_and_makes_no_promise`, `..._callee_declining_ai_ends_politely` | 통과 | `counter_offer`: `needs_user_check` "상대 제안: 오후 3시는 가능", 요약 넷째 줄(POL-58). `declines_ai`: 8초 진행 중·9초 `CALLEE_DECLINED_AI`, 요약 `결과: 상대가 AI와 통화하지 않기를 원해 끊었어요.`(POL-57) |
| `AC27-2` 다음 통화 | `..._after_the_call_ends_the_next_call_can_be_placed` | 통과 | 끝난 통화는 진행 중에 세지 않음 |
| `AC27-2` 결정적 각본 | 1장 표 일곱째 줄 | 통과 | |
| `AC27-2` 첫 줄 가드 | 1장 표 넷째 줄 | 통과 | |
| `AC27-5` 5분 | `test_ac27_5_five_minute_limit_ends_the_call_with_a_closing_line`, `..._late_tick_reads_no_events_past_five_minutes`, `..._taken_over_call_gets_no_ai_lines_and_ends_at_five_minutes` | 통과 | 1장 표 첫째 줄. 끊기·내가 받기 API는 10b |
| `AC27-6` share 없음 | `test_ac27_6_private_question_without_share_is_not_answered` | 통과 | 12초 끝, AI "죄송하지만 그 정보는 제가 말씀드릴 수 없어요. 확인하고 다시 연락드릴게요.", 다른 share 값(차량 번호)도 말하지 않음, 요약 `사용자 확인 필요: 상대가 생년월일을 물었어요` |
| `AC27-6` share 있음 | `..._private_question_with_share_says_only_that_value` | 통과 | 9초 AI "1990년 1월 2일예요."만, 12초 상대 확인, 15초 AI 인사, 17초 끝, 확인 필요 없음, 다른 share 값은 말하지 않음 |
| `AC27-6` 허용 정보 가드 | `test_ac27_6_ai_line_disclosing_*` (2) | 통과 | 1장 표 넷째 줄 |
| `AC27-8` 진행 중 | `test_ac27_8_*` (`[sqlite]`·`[pg]` + 1) | 통과 | 1장 표 둘째 줄 |
| 끝난 까닭 `DIAL_TIMEOUT` | `test_dial_timeout_ends_a_call_with_no_provider_ref_after_60_seconds` | 통과 | 표식 없는 `DIALING` 59초 그대로, 61초 끝, 포트 호출 없음, 요약 `결과: 연결되지 않아 끊었어요.` |
| 끝난 까닭 `ADAPTER_ERROR` | `test_adapter_error_three_times_in_a_row_ends_the_call` | 통과 | 실패·실패·성공·실패·실패는 진행 중(이어서 3번이 아님), 다음 실패로 끝, 요약 `결과: 통화 연결에 문제가 생겨 끊었어요.` |
| 끝난 까닭 값 | `test_unknown_end_reason_from_port_is_never_stored_raw` | 통과 | 포트가 모르는 값을 줘도 저장된 `end_reason`은 3.2의 9개 안 |
| 요약 표 규칙 | `test_summary_takes_outcome_first_and_cuts_it_to_200_chars`, `test_summary_joins_at_most_three_user_checks` | 통과 | 6.4: outcome이 마지막 CALLEE 줄보다 먼저·200자, 확인 필요 " / " 최대 3개, 없으면 "없음" |
| 7.3 seq 빈틈·500자 | `test_guard_seq_gap_keeps_lines_up_to_the_gap_and_reads_again`, `test_guard_line_text_over_500_chars_is_cut_to_500` | 통과 | 빈틈 앞까지만(`event_seq 2`), 빈틈이 채워지면 다음 회차에 3·4 |
| 경합 #4(작업끼리)·#5 | `test_race4_*` (4 × `[sqlite]`·`[pg]`) | 통과 | 1장 표 셋째 줄 |
| 통화 작업 | `test_call_job_runs_every_call_tick_seconds_and_ends_the_call`, `test_call_job_is_off_when_call_tick_seconds_is_zero`, `test_default_call_tick_seconds_is_one` | 통과 | 앱 lifespan 작업이 0.02초 간격으로 돌아 통화를 끝내고 요약 하나, 0이면 안 돎, 기본 1(12장) |
| 9c S-1 | `test_s1_*` (2) | 통과 | 1장 표 여덟째 줄 |
| 10.1 `call_lines` | `test_call_lines_table_matches_spec` (`[sqlite]`·`[pg]`) | 통과 | 칼럼 6개·길이·NULL, PK `(call_id, seq)`, FK `calls.id` ON DELETE CASCADE, 녹음 칸 없음 |
| 기타 | `test_approval_list_has_no_pending_after_call_ends` | 통과 | 끝난 뒤 승인 목록 비어 있음, 다른 사용자 대화에 알림 없음 |

### 3. 이 PR 밖 (다음 PR, 결함 아님)

| 항목 | 어디서 |
| --- | --- |
| `GET /v1/calls`, `GET /v1/calls/{id}`(받아쓰기·요약 보기, `AC27-2` "통화 기록에" 부분), 열람 기록 | 10b |
| 끊기·내가 받기 API(`HUNG_UP`, 경합 #4의 끊기·받기 쪽, #6 API), 30일 지우기, `caplog` 기록 검사 `AC27-7` | 10b |
| `PLACE_FAILED` | 9c에서 확인함(`test_ac27_2_place_failure_ends_call_with_place_failed_and_200`) |
| 화면(통화 창, 폴링) | 12a·12b |

### 4. 결함·질문·하네스 요청·남은 위험

- 코드 결함: 없음.
- 하네스 요청: 없음. CLAUDE.md 10a 줄로 모두 재현했다(가드 위반·어댑터 오류는 `container.telephony.events`를 덮어서, 끈 파드는 같은 DB를 쓰는 끈 앱으로).
- spec 질문(QA): 없음. Dev가 PR 본문 "기록할 것"에 남긴 보수적 해석 둘(스위치 꺼짐·5분 AI 줄은 `IN_PROGRESS`일 때만, `DISABLED`·`POLICY_STOP`·`ADAPTER_ERROR`도 연결된 통화면 `hang_up`)은 리드 ① 정리 대기다. QA는 그중 spec 1장 "즉시 끊음"으로 정할 수 있는 `POLICY_STOP` `hang_up` 1번만 기대값으로 삼았고, 내가 받은 뒤·연결 전 스위치 꺼짐 꼴은 기대값을 정할 수 없어 테스트하지 않았다.
- 남은 위험 (spec대로라 결함 아님):
  1. 요약 알림 순번 충돌 한 번 다시(6.4의 3)는 같은 대화의 사용자 메시지와 동시 저장으로만 부딪혀 봤다(`[sqlite]`·`[pg]` 통과). 첫 저장만 반드시 충돌하게 만드는 결정적 재현은 Dev 단위 테스트 몫(spec 6.4의 3)이다.
  2. 통화 작업 스레드 이름·예외 로그가 리마인더와 같다(`reminder-job`, `reminder job error`). G2 G-8 리드 결정 대기. 본문·번호는 남지 않는다.
  3. 10a merge 뒤 10b 전까지는 통화가 작업으로 끝나지만 끊기·내가 받기·기록 API가 없다. Dev 메모대로 `CALLING_ENABLED=false` 유지가 맞다.
  4. 마이그레이션 `0012_call_lines`의 `down_revision`이 임시 `0009…`. 리드가 merge 때 사슬을 고칠 것(QA 테스트는 리비전 번호에 기대지 않음).
  5. 9a·9b·9c 남은 위험(보이지 않는 글자 우회, `caller_name` 금지 낱말 미검사 H-1, 활동 기록 대상 제목에 상대 이름)은 그대로다.

### 5. 운영 환경 점검 (spec 15장)

| 항목 | 10a에서 |
| --- | --- |
| 스위치 | `test_ac27_8_switch_turned_off_mid_call_ends_it_on_the_next_tick[sqlite·pg]`(진행 중 끔). 배포 뒤 사람 확인은 확인 못 함: 운영 환경 없음 |
| 통화 작업 (파드마다 1초, 조건부 UPDATE로 한 번, `event_seq`부터 이어 읽기) | `test_race4_*[pg]`(두 파드 동시 작업 #4·#5), `test_ac27_2_practice_events_are_stateless_across_adapter_instances`(새 어댑터로 이어 읽기), `test_call_job_runs_every_call_tick_seconds_and_ends_the_call`(lifespan), `test_call_job_is_off_when_call_tick_seconds_is_zero`, `test_default_call_tick_seconds_is_one`. 여러 파드 실제 동작은 확인 못 함: 스테이징 없음 |
| 한 통 규칙 | 9c에서 확인(`pg` #2·#3). 10a는 끝난 통화가 다음 통화를 막지 않음만: `test_ac27_2_after_the_call_ends_the_next_call_can_be_placed` |
| 30일 지우기 | 확인 못 함: 10b |
| `place` 실패 | 9c에서 확인 |
| 시간대 | 10a에서 바뀜 없음(통화 중 20:00을 넘어도 끊지 않음은 W-16, 시계를 옮기는 테스트가 모두 12:00 KST 근처라 따로 보지 않음) |
| 진행 폴링 | 확인 못 함: 10b·12a |
| 로그 (13장, POL-62) | `test_ac27_2_no_number_in_lines_summary_notices_or_logs`(DEBUG, 끝난 까닭 다섯), `test_race4_*`(ERROR 로그 없음) |

### 6. 실행 명령과 숫자

```bash
uv run pytest -q tests/acceptance/test_ac27_call_run.py           # 48 passed, 6 deselected
TEST_PG_URL=postgresql+psycopg://postgres:postgres@localhost:5432/postgres \
  uv run pytest -q -m pg -rs tests/acceptance/test_ac27_call_run.py   # 6 passed, 건너뜀 0 (로컬 PostgreSQL 16)
uv run pytest -q -m "pg or not pg" tests/acceptance/test_ac27_call_run.py -k "race4 or call_job or switch_turned_off"
                                                                  # 12 passed × 8번 (흔들림 없음)
uv run pytest -q                                                  # 2774 passed, 689 deselected (Dev 2726 + QA 48)
TEST_PG_URL=… uv run pytest -q -m pg -rs                          # 278 passed, 건너뜀 0 (Dev 272 + QA 6)
uv run ruff check . && uv run ruff format --check .               # 통과
```

화면 테스트(`-m ui`)는 이 PR이 화면을 바꾸지 않아 CI `ui` 결과로 본다.

### 7. CI 실행·리포트 링크

| 무엇 | 링크 |
| --- | --- |
| CI (QA 커밋 `f74ac6a`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49665835510 (`test`, `pg`, `ui`, `allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49665835597 (`build` success). 이 줄을 더한 보고서 커밋에서도 CI를 다시 확인 |
| 테스트 리포트 | CI `allure-report` 잡 산출물 |
