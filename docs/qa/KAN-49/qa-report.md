# KAN-49 QA 보고서 (스프린트 5, 기능 트랙: 리마인더)

기준: spec `docs/specs/KAN-47/spec.md`(KAN-47·KAN-49 공통 spec, G2 승인, 변경 이력 2026-12-15 포함)의 3장, 4장, 5.1·5.2, 9장, 14장 `AC21` 행, 16장 W-1부터 W-11까지, 기획서 S21 `AC21-1`부터 `AC21-9`까지, 정책서 POL-25·POL-50·POL-51·POL-52·8장 `INVALID_REQUEST`. KAN-49의 Dev PR(PR 3a, PR 3b)을 PR마다 절로 더한다.

## PR 3a KAN-49 PR #43 (알림 칸·정하기)

대상 브랜치 `agent/dev-KAN-49-1`, Dev 마지막 커밋 `2772d4b`(main merge 커밋, CI `build`·`test`·`ui`·`allure-report` 모두 통과 확인 뒤 시작). QA 작업 트리는 Dev 작업 트리와 따로 만들었다.

이 PR이 맡는 AC(PR 본문 "QA에 넘길 것", spec 15장 표): `AC21-1`(도구·할 일 목록 부분), `AC21-3`, `AC21-4`(취소 상태), `AC21-6`, `AC21-7`, `AC21-9`(정하기·끄기·404). 리드가 G2 위임으로 정한 두 가지(계획서 06:10 행, spec 변경 이력 2026-12-15)를 기대값에 넣었다: 4.5 규칙 2(적용 때 지금 값이 `SCHEDULED`면 시각·대화는 지금 값을 두고 `CANCELLED`), 3.3 1행(`remind_at: null`과 `remind_in_minutes`를 함께 주면 `REMIND_BOTH_GIVEN`, `remind_in_minutes: null`만이면 주지 않은 것).

QA는 애플리케이션 코드(`app/**`)와 Dev의 단위·API 테스트(`tests/unit/test_reminder_rules.py`, `test_todo_service_reminder.py`, `test_tools_reminder.py`, `tests/api/test_todo_reminder_api.py` 등)를 읽지 않았다(변이 검사 대상 PR이 아님). 쓴 것: spec, 기획서·정책서, PR 본문, CLAUDE.md "가짜 어댑터 사용법" 표, `tests/conftest.py`, `tests/acceptance/helpers.py`. 공개 이름은 spec과 CLAUDE.md에 적힌 것(`todo_service.add(..., remind_at=, remind_in_minutes=)`, `ReminderState`, `Todo.reminder_state`·`reminder_fired_at`, `uow.todos.get/save`, `Settings(reminder_pending_max=)`, `TurnOrigin`, `uow.approvals.get().result_code`)만 썼다.

### 1. 결론

**이 PR이 맡는 AC 6개 모두 통과. 코드 결함 0, spec 질문 0, 하네스 요청 0.** 인수 테스트 81개(`tests/acceptance/test_ac21_reminder_set.py` 76개, `tests/acceptance/test_ac21_reminder_staging.py` 5개), 모두 API 키 없이 돈다. 건너뛰기·xfail 없음.

### 2. AC별 결과

| AC | 테스트 | 결과 | 비고 |
| --- | --- | --- | --- |
| `AC21-1` (도구·목록) | `test_ac21_1_update_todo_sets_reminder_shown_in_tool_result_and_todo_list` | 통과 | spec 14장 각본 그대로: 할 일 "보고서", `update_todo{remind_at:"2026-12-13T09:00:00+09:00"}` → "내일 오전 9시에 알려 드릴게요.". 도구 결과 `remind_at` `+09:00`·`SCHEDULED`(대화 id·보낸 시각 칸 없음, 4.2), `GET /v1/todos` `2026-12-13T00:00:00Z`, 다른 칸 그대로, 활동 기록 `update_todo`/`WRITE`/`ALLOW`/`OK`/`DONE`/"보고서" |
| `AC21-1` | `..._add_todo_with_remind_at_creates_scheduled_todo`, `..._remind_in_minutes_drops_seconds`(초 30, 10장), `..._remind_in_minutes_on_add_todo`, `..._any_offset_is_converted_and_365_days_is_accepted`(`Z`·`-05:00`·now+365일 경계) | 통과 | 3.3 아래 규칙 |
| `AC21-1` | `..._remind_at_with_null_minutes_counts_as_not_given`, `..._only_null_minutes_is_no_change` | 통과 | 변경 이력 2026-12-15, 3.6 `NO_CHANGES` |
| `AC21-1` | `..._update_todo_turns_reminder_off`, `..._change_time_and_editing_other_fields_keeps_reminder`, `..._resetting_time_on_sent_reminder_schedules_again` | 통과 | 3.2 1·2행, W-10, "제목·기한을 고쳐도 알림 칸 그대로" |
| `AC21-1` | `..._todo_out_has_reminder_fields_everywhere`, `..._list_todos_result_has_reminder_fields` | 통과 | 5.1(`/v1/todos`·`briefing`·`upcoming`), 4.2(`list_todos`) |
| `AC21-1` | `..._llm_gets_reminder_arguments_and_prompt_rules` | 통과 | 4.1 인자 스키마·설명 문장, 도구 설명 끝 문장, 4.6 프롬프트 5줄이 삭제 승인 줄 바로 다음 |
| `AC21-1` | `..._setting_on_done_todo_is_rejected_but_turning_off_works` | 통과 | 3.6·W-4 `REMINDER_ON_DONE`, 끄기는 됨 |
| `AC21-1` (모아 두기) | `test_ac21_reminder_staging.py`: `..._new_time_in_loop_over_sent_reminder_writes_whole_block`, `..._turn_off_in_loop_over_sent_reminder_clears_whole_block` | 통과 | 4.5 규칙 1, 6.6 4행. 루프 중(마지막 LLM 단계에서 막아 둠) 저장소로 `SENT`를 만든 뒤 적용 → 새 `SCHEDULED`(또는 끔). 파일 SQLite |
| `AC21-3` | `test_ac21_3_past_time_via_chat_is_not_set_and_result_has_now` | 통과 | 1분 이른 시각 → `REMIND_AT_IN_PAST` "지금(2026-12-12 12:00)보다 늦은 시각으로 정해 주세요.", 할 일 그대로, 활동 기록 결과 코드 `REMIND_AT_IN_PAST`·`FAILED`(4.3), 다시 묻기 프롬프트 줄 |
| `AC21-3` | `..._time_equal_to_now_is_past`, `..._past_time_on_add_todo_creates_nothing`, `..._past_time_does_not_touch_existing_reminder` | 통과 | 3.3 경계, 만들지 않음, 제목도 안 바뀜 |
| `AC21-3` (API) | `..._past_time_via_api_is_400_and_unchanged`, `..._invalid_remind_at_via_api_is_400_and_unchanged`(6경우) | 통과 | 400 `INVALID_REQUEST`, 제목과 함께여도 아무것도 바뀌지 않음 |
| `AC21-3` (검사 표) | `..._invalid_reminder_input_via_chat_changes_nothing`(17경우), `..._format_check_comes_before_finding_the_todo`, `..._525600_minutes_is_accepted` | 통과 | 3.3 순서 1~6 문장 그대로, 1이 2보다 먼저, 형식 검사가 찾기보다 먼저(3.6) |
| `AC21-3` (승인) | `..._unattended_approval_checks_time_at_approval` | 통과 | 4.4: 사용자 없는 턴의 `update_todo{remind_at}`은 승인 요청, 1시간 뒤 승인하면 결과 코드 `REMIND_AT_IN_PAST`, 할 일 그대로 |
| `AC21-4` (취소 상태) | `test_ac21_4_completing_via_chat_cancels_reminder_keeping_time`, `..._deleting_removes_todo_with_reminder` | 통과 | 완료 → `CANCELLED`, `remind_at` 그대로(3.2). 지우기 → 할 일과 함께 없어짐(W-11), 다른 알림 그대로 |
| `AC21-4` | `..._completing_after_sent_or_missed_keeps_that_state`(2경우), `..._completing_without_reminder_leaves_no_reminder` | 통과 | 취소는 `SCHEDULED`일 때만 |
| `AC21-4` (모아 두기) | `test_ac21_reminder_staging.py`: `..._complete_in_loop_cancels_even_if_time_changed_meanwhile`, `..._complete_in_loop_after_reminder_was_sent_keeps_sent`, `..._complete_in_loop_after_reminder_turned_off_keeps_none` | 통과 | 4.5 규칙 2(2026-12-15): 루프 중 API가 시각을 바꾸면 적용 때 새 시각 그대로 `CANCELLED`, `SENT`면 `SENT`·`DONE`(6.6 3행), 꺼졌으면 null·`DONE` |
| `AC21-6` | `test_ac21_6_next_occurrence_reminder_is_day_before_new_due_at_1800` | 통과 | spec 14장 준비 그대로(12-13 일요일, `WEEKLY [MON]` 기한 12-14, 알림 12-13 18:00): `next.due_date` 12-21, `next.remind_at` `2026-12-20T18:00:00+09:00`·`SCHEDULED`, API `2026-12-20T09:00:00Z`, 완료한 회차 `CANCELLED` |
| `AC21-6` | `..._positive_offset_is_kept`, `..._sent_or_missed_occurrence_still_passes_reminder_on`(2경우), `..._occurrence_without_reminder_passes_nothing`, `..._inherited_time_already_past_gives_no_reminder` | 통과 | 3.5 1~4, W-5(새 시각이 지났으면 알림 없음) |
| `AC21-7` | `test_ac21_7_51st_reminder_via_chat_is_not_set`, `..._51st_reminder_via_add_todo_creates_nothing`, `..._51st_reminder_via_api_is_400` | 통과 | 기본 상한 50: `REMINDER_LIMIT` 문장 그대로(시각·몇 분 뒤 둘 다), 할 일 안 생김, API 400, 예정 수 50 그대로 |
| `AC21-7` | `..._changing_time_of_one_of_fifty_is_allowed`, `..._turning_off_or_completing_frees_a_slot`, `..._sent_reminders_do_not_count`, `..._limit_follows_setting` | 통과 | 3.4: 시각 바꾸기는 됨, 끄기·완료(`CANCELLED`)·`SENT`는 세지 않음, 상한·문장 숫자는 설정값 |
| `AC21-9` | `test_ac21_9_patch_sets_reminder`, `..._patch_accepts_any_offset`(3경우, 초 생략 포함), `..._patch_null_turns_reminder_off`, `..._patch_null_on_sent_reminder_clears_it`, `..._patch_title_and_remind_at_together`, `..._patch_other_fields_keeps_reminder` | 통과 | 5.2 표 |
| `AC21-9` (404) | `..._other_users_todo_is_404_and_unchanged`, `..._format_error_comes_before_404` | 통과 | bob 할 일·없는 id → 404 `TODO_NOT_FOUND`, bob 할 일 그대로. 형식 오류가 먼저 400 |
| `AC21-9` | `..._patch_on_done_todo`, `..._remind_in_minutes_is_not_an_api_field`, `..._api_rejects_without_user_id` | 통과 | W-4 400·끄기 200, `remind_in_minutes`는 모르는 필드(바꿀 값 없으면 400, POL-25), 401 `UNAUTHORIZED` |

### 3. 이 PR 밖 (PR 3b, 결함 아님)

| 항목 | 어디서 |
| --- | --- |
| `AC21-1` `GET /v1/reminders`의 `upcoming`에 그 할 일 | PR 3b (5.3) |
| `AC21-2` 알림 메시지·`SENT`·동시 확인 | PR 3b |
| `AC21-4` 완료·지운 할 일의 알림 메시지가 오지 않음 | PR 3b (이 PR은 `CANCELLED`·함께 없어짐까지) |
| `AC21-5` 늦은 알림·놓침, 서버 시작 확인 | PR 3b |
| `AC21-9` API로 정한 알림이 가장 최근 대화(없으면 "새 대화")에 남음, `reminder_conversation_id` 채워짐 | PR 3b (6.3) |
| `AC21-8` 화면 | KAN-48 화면 PR |

### 4. 결함·질문·하네스 요청

- 코드 결함: 없음.
- spec 질문: 없음. (spec 14장은 인수 테스트 파일을 `tests/acceptance/test_ac21_reminders.py`로 적었다. 3a는 리드 지시대로 `test_ac21_reminder_set.py`에 두었고 3b QA가 14장 파일 이름을 쓰면 된다.)
- 하네스 요청: 없음. 막힌 곳 메모:
  - `SENT`·`MISSED` 만들기(PR 본문, CLAUDE.md 표)는 `reminder_state`만 적었다. 3.1 지킬 조건(`SENT`·`MISSED`면 `reminder_fired_at`이 있음)에 맞추려고 QA는 `reminder_fired_at`도 함께 넣었다. 3b 뒤에는 `run_due()`로 만들면 된다.
  - 문서 메모(결함 아님): CLAUDE.md 3장 "리마인더 KAN-49 3a" 행의 "취소는 적용 때 아직 `SCHEDULED`·같은 시각일 때만"은 2026-12-15 결정(시각이 달라도 `CANCELLED`) 전 문장이었다. 같은 표 "갱신" 행과 코드(인수 테스트 통과)는 새 결정과 맞다. QA 커밋에서 그 행 문장을 새 결정에 맞췄다.

### 5. 남은 위험

- 4.5 규칙 2의 루프 경합은 SQLite 파일 DB에서 "마지막 LLM 단계에서 막아 두기"로만 재현했다. 운영 PostgreSQL에서의 읽은 뒤 덮어쓰기와 상한 51개 경합은 spec 17.1 SQ-1대로 후속 티켓이다.
- 알림이 아직 보내지지 않는다(3b 전). 사용자에게 열린 화면이 없어 문제는 없다(spec 15장).

### 6. 실행 명령과 숫자

| 명령 | 결과 |
| --- | --- |
| `uv run pytest tests/acceptance/test_ac21_reminder_set.py tests/acceptance/test_ac21_reminder_staging.py` | 81개 통과 (`AC21-1` 16, `AC21-3` 31, `AC21-4` 8, `AC21-6` 6, `AC21-7` 7, `AC21-9` 13) |
| `uv run pytest -m "not ui and not perf"` (CI 명령, QA 커밋 포함) | 1372개 통과, 3개 건너뜀(live, 기존). Dev 1291개 + QA 81개 |
| `uv run ruff check .`, `uv run ruff format --check .` | 통과 |
| `-m ui` | 이 PR은 화면 변경 없음. CI `ui` 결과로 확인 |

### 7. CI 실행·리포트 링크

| 커밋 | CI | 리포트 |
| --- | --- | --- |
| Dev `2772d4b` | `build`·`test`·`ui`·`allure-report` 통과 | Actions 산출물 `allure-report` |
| QA `de41f0d` (인수 테스트·보고서) | `build`·`test`·`ui`·`allure-report` 통과. https://github.com/psk84/sdlc-prototype1/actions/runs/49402317480 (test·ui·allure-report), https://github.com/psk84/sdlc-prototype1/actions/runs/49402317484 (build) | 그 실행의 산출물 `allure-report` (`QA 인수` 층, feature `AC21-n`, Jira KAN-49) |
| QA 이 줄을 더한 커밋 (보고서만) | 이 커밋의 CI는 PR 화면 확인 | 같음 |

## PR 3b KAN-49 PR #46 (알림 보내기·확인 작업)

대상 브랜치 `agent/dev-KAN-49-2`, Dev 마지막 커밋 `659c4d0e2ea11fa84e65c4149cd67a703a27589b`(CI `build`·`test`·`ui`·`allure-report` 모두 통과 확인 뒤 시작). QA 작업 트리는 Dev 작업 트리와 따로 만든 분리 HEAD 작업 트리다.

이 PR이 맡는 AC(PR 본문 "QA에 넘길 것", spec 15장 3b 행): `AC21-2`(메시지 한 번, 동시 확인), `AC21-4`(완료·지운 할 일은 메시지 없음), `AC21-5`(늦은 알림·놓침·정확히 24시간은 보냄·시작 확인), `AC21-9`(정해 둔 대화가 그 사용자의 것이면 그 대화, 아니면 가장 최근 대화, 없으면 새 "새 대화", `reminder_conversation_id` 채움). 함께 본 것: W-8(전송 표시가 있는 동안 미룸), 리드 G2 위임 결정(계획서 07:52 행, spec 6.6 마지막 행, 17.1 SQ-1: 완료와 확인 작업은 서로 덮어쓰지 않는다, 취소는 조건부 UPDATE, 알림 칸을 바꾸지 않은 저장은 알림 칸을 쓰지 않는다). 이 PR에서 나눈 `GET /v1/reminders`(5.3)는 PR 3c 몫이다(아래 3절).

QA는 애플리케이션 코드(`app/**`)와 Dev의 단위·API 테스트(`tests/unit/test_reminder_*.py`, `tests/api/test_reminder_startup.py`, `test_todo_repository.py` 등)를 읽지 않았다(변이 검사 대상 PR이 아님). 쓴 것: spec(이 브랜치의 `docs/specs/KAN-47/spec.md`, 6.6 마지막 행·17.1·변경 이력 2026-12-15 PR 3b 포함), 기획서·정책서, PR 본문, CLAUDE.md "가짜 어댑터 사용법" 표("알림 있는 할 일 직접 넣기", "알림 보내기 (KAN-49 3b)", "파일 SQLite", "LLM에서 막아 두기"), `tests/conftest.py`, `tests/acceptance/helpers.py`. 공개 이름은 spec·CLAUDE.md·PR 본문에 적힌 것(`container.reminders.run_due()`, `RunResult`, `ReminderService(container.uow_factory, clock)`, `uow.send_leases.acquire`, `uow.todos.get(...).reminder_conversation_id`·`reminder_fired_at`, `Settings(reminder_check_interval_seconds=, reminder_pending_max=)`)만 썼다. ①·② 사이 변경은 PR 본문이 말한 "첫 쓰기 트랜잭션 직전에 변경을 넣는 UnitOfWork 팩토리 감싸개"를 QA가 `uow_factory(write=True)` 호출 모양만 보고 따로 썼다(`BeforeFirstWrite`).

### 1. 결론

**이 PR이 맡는 AC 4개(`AC21-2`, `AC21-4`, `AC21-5`, `AC21-9`)와 W-8, G2 결정 모두 통과. 코드 결함 0, spec 질문 0, 하네스 요청 0.** 인수 테스트 65개(`tests/acceptance/test_ac21_reminders.py` 52개, `tests/acceptance/test_ac21_concurrency.py` 13개), 모두 API 키 없이 돈다. 건너뛰기·xfail 없음. 로컬에서 새 두 파일을 5번 거푸 돌려 65개 모두 통과(흔들림 없음).

### 2. AC별 결과

| AC | 테스트 | 결과 | 비고 |
| --- | --- | --- | --- |
| `AC21-2` | `test_ac21_2_reminder_set_in_chat_sends_one_notice_to_that_conversation` | 통과 | spec 14장 각본 그대로(AC21-1 대화로 정함 → `clock.set(2026-12-13T00:00:05Z)` → `run_due()` 2번): 첫 결과 `RunResult(sent=1)`, 둘째 빈 결과, 그 대화에 `role=notice` "알림: 보고서" 1개, `ai_generated == false`, 메시지 시각 = 판단 시각, `SENT`, `reminder_fired_at` = 판단 시각, `reminder_conversation_id` = 그 대화, LLM 호출 수 그대로 |
| `AC21-2` | `..._notice_does_not_count_toward_daily_limit` | 통과 | POL-16: 99개 보낸 뒤 알림이 와도 100번째 201, 101번째 429 |
| `AC21-2` | `..._notice_does_not_change_the_todo`, `..._notice_is_not_put_into_llm_context` | 통과 | POL-51 할 일 칸 그대로, W-12 다음 턴 LLM 메시지에 알림 문장 없음 |
| `AC21-2` | `..._not_sent_before_time_and_sent_exactly_at_time`, `..._notice_uses_title_at_send_time`, `..._each_reminder_once_and_other_users_separately`, `..._new_time_after_sent_schedules_and_sends_again` | 통과 | 1초 전은 안 감, 정각 보통 알림, 보낼 때의 제목(3.2), 사용자별 자기 대화, 보낸 뒤 새 시각이면 새 `SCHEDULED`·`fired_at` 비움·그 시각에 다시 한 번 |
| `AC21-2` (로그) | `..._logs_have_ids_but_no_titles`, `..._run_with_nothing_to_do_logs_no_summary` | 통과 | 12장·POL-17: `reminder sent/missed/deferred` 줄과 `reminder run` 요약, 제목·알림 문장 없음, 할 일이 없으면 요약 없음 |
| `AC21-2` (동시) | `test_ac21_concurrency.py`: `test_ac21_2_two_concurrent_runs_send_one_message`, `..._separate_services_like_two_pods_send_each_reminder_once[2·4]`, `..._repeated_concurrent_rounds_never_duplicate` | 통과 | 14장 동시 행: 파일 SQLite, `Barrier` 뒤 `run_due()` 동시 → 메시지 1개, 합계 `sent == 1`. 서비스 2·4개(파드처럼)로 알림 12개 → 알림마다 1개. 15회 반복 중복 없음 |
| `AC21-2` (①·② 사이, 6.6) | `..._race_time_changed_...`, `..._race_turned_off_...`, `..._race_title_changed_...` | 통과 | 시각 바뀜·끔 → `RunResult(skipped=1)`, 메시지 없음, 새 시각에 다시 감. 제목만 바뀜 → 새 제목으로 보냄 |
| `AC21-2` (W-8) | `..._w8_active_send_lease_defers_until_it_ends`, `..._w8_expired_lease_does_not_defer`, `..._w8_deferred_reminder_becomes_late_notice_...`, `..._w8_over_24h_is_missed_even_while_lease_held`, `..._w8_reminder_waits_while_assistant_is_answering`, `..._w8_other_users_turn_does_not_defer` | 통과 | 표시가 살아 있으면 `deferred=1`·`SCHEDULED`·메시지 없음, 다른 사용자는 보냄, `expires_at == now`면 보냄, 미루다 5분을 넘기면 늦은 알림, 24시간 초과는 표시와 상관없이 `MISSED`(②-2가 ②-3보다 먼저). 실제 대화 턴을 LLM에서 막아 둔 동안 미루고, 턴이 끝난 뒤 보내 메시지 순서 user → assistant → notice |
| `AC21-4` | `test_ac21_4_completed_and_deleted_todos_get_no_notice` | 통과 | 14장 각본(A `complete_todo` 각본, B `DELETE`) → `run_due()` 빈 결과, A `CANCELLED`, 알림 메시지 0개(`GET /v1/reminders` 비어 있음 확인은 PR 3c) |
| `AC21-4` | `..._completed_reminder_never_sent_however_late[0·3·25시간]`, `..._turned_off_reminder_gets_no_notice`, `..._moved_reminder_is_not_sent_at_old_time` | 통과 | 취소된 알림은 늦은 알림·놓침 대상도 아님, 끈 알림, 옮긴 알림의 옛 시각 |
| `AC21-4` (G2) | `..._g2_completing_after_job_keeps_sent_or_missed_and_todo_is_done[sent·missed]`, `..._g2_completing_directly_after_sent_keeps_sent`, `..._g2_completing_first_means_job_skips_and_cancelled_stays`, `..._g2_deleting_after_sent_keeps_the_notice`, `test_ac21_2_g2_editing_title_or_due_after_sent_does_not_resend` | 통과 | 계획서 07:52: 확인이 먼저면 완료 뒤에도 `SENT`·`MISSED`·`fired_at` 그대로, 할 일 `DONE`. 완료가 먼저면 확인이 건너뛰고 `CANCELLED` 그대로. 보낸 뒤 제목·기한 수정(API·대화)은 알림 칸을 되돌리지 않아 다시 보내지 않음. 보낸 뒤 지우면 메시지 남음 |
| `AC21-4` (G2 동시) | `test_ac21_concurrency.py`: `..._g2_completed_between_read_and_write_...`, `..._race_deleted_between_read_and_write_...`, `..._g2_job_and_completion_at_the_same_time_never_overwrite`, `..._g2_complete_in_turn_while_due_defers_then_cancels_without_message` | 통과 | ①·② 사이 완료·지우기 → 건너뜀. 확인과 완료를 `Barrier`로 동시에 15회: 언제나 `DONE`이고 (메시지 1개 ⇔ `SENT`), (메시지 0개 ⇔ `CANCELLED`). 루프 중 완료하는 동안 확인은 미루고 적용 뒤에는 `CANCELLED`라 메시지 없음 |
| `AC21-5` | `test_ac21_5_under_five_minutes_late_is_normal_notice[4m59s·정각]` | 통과 | 6.2 1행 |
| `AC21-5` | `..._five_minutes_to_24_hours_late_is_late_notice[5m·1h·23h59m·24h 정각]` | 통과 | 14장: "늦은 알림: 보고서 (12월 13일 09:00 알림)", `SENT`, `RunResult(sent=1, late=1)`. 정확히 5분은 늦은 알림, 정확히 24시간은 보냄(W-7) |
| `AC21-5` | `..._over_24_hours_late_is_missed_without_message[24h1s·24h1m·3d]`, `..._missed_does_not_create_a_conversation` | 통과 | 메시지 없음, `MISSED`, `fired_at` = 판단 시각, 할 일 `OPEN` 그대로, 다음 확인에도 안 감, 대화 없는 사용자에게 새 대화도 안 만듦 |
| `AC21-5` | `..._late_notice_uses_kst_date_and_zero_padded_time`, `..._mixed_backlog_one_run`, `..._backlog_over_100_sends_rest_next_run_latest_last` | 통과 | 6.4 한국 시간(UTC와 날짜가 다른 00:05), 한 확인에 보통·늦음·놓침, 6.1 한 번에 100개·나머지 다음 확인·가장 덜 늦은 것이 남음 |
| `AC21-5` (시작) | `..._startup_sends_late_notice_within_2s`, `..._startup_marks_over_24h_missed_without_message`, `..._interval_zero_starts_no_job` | 통과 | 14장 준비 그대로(파일 SQLite, `reminder_check_interval_seconds=3600`, 열기 전 1시간 뒤 알림 + 3시간): `TestClient`를 열면 2초 안에 "늦은 알림: 보고서 (12월 12일 13:00 알림)" 1개(새 "새 대화"에), 그 뒤 더 안 감. 시작 때 24시간 초과는 `MISSED`. 간격 0이면 작업이 돌지 않음(6.5·11장) |
| `AC21-9` | `test_ac21_9_api_set_reminder_goes_to_most_recent_conversation` | 통과 | 14장 각본(alice 대화 2개, 뒤에 만든 것에 메시지, bob 할 일): PATCH로 정하면 대화 `null`, 보낼 때 가장 최근 대화에 메시지·`reminder_conversation_id` 채움 / PATCH `null` / bob 할 일 404 |
| `AC21-9` | `..._most_recent_is_by_last_message_not_creation`, `..._most_recent_is_decided_at_send_time` | 통과 | 가장 최근 = 마지막 메시지 시각(먼저 만든 대화에 나중 메시지), W-9 정할 때가 아니라 보낼 때 |
| `AC21-9` | `..._no_conversation_creates_new_conversation`, `..._second_reminder_reuses_created_conversation` | 통과 | 6.3-3: 제목 "새 대화", `created_at == last_message_at ==` 판단 시각, 메시지 1개, 다른 사용자에게는 안 생김. 같은 확인의 둘째 알림은 그 대화 |
| `AC21-9` | `..._chat_set_reminder_goes_to_its_own_conversation`, `..._set_conversation_not_users_own_falls_back_to_most_recent[missing·other_user]`, `..._inherited_repeat_reminder_goes_to_original_conversation`, `..._notice_moves_conversation_to_top` | 통과 | 6.3-1: 대화로 정한 알림은 더 최근 대화가 있어도 그 대화, 없는 대화·남의 대화면 가장 최근 대화(남의 대화에는 안 남김), 반복 이어받은 알림은 지난 회차의 대화, W-16 알림이 대화를 목록 맨 위로(`last_message_at` = 판단 시각) |

### 3. 이 PR 밖 (PR 3c `GET /v1/reminders`, 결함 아님)

| 항목 | 어디서 |
| --- | --- |
| `AC21-1` `GET /v1/reminders`의 `upcoming`에 그 할 일 | PR 3c (5.3, D-9 분할) |
| `AC21-4` 끝의 "`GET /v1/reminders` 비어 있음" | PR 3c |
| `AC21-5` `fired[].late == true`, `fired`에 `state == "MISSED"` | PR 3c. 이 PR에서는 같은 사실을 할 일 목록 `reminder_state`, 저장소 `reminder_fired_at`, 메시지 문장으로 확인했다 |
| `AC21-8` 화면 | KAN-48 화면 PR |

### 4. 결함·질문·하네스 요청

- 코드 결함: 없음.
- spec 질문: 없음. 파일 이름은 spec 14장대로 `tests/acceptance/test_ac21_reminders.py`, 동시 행은 14장의 `tests/acceptance/test_ac21_concurrency.py`. 14장 시작 행의 위치 `tests/api/test_reminder_startup.py`는 Dev 파일이라 QA는 같은 준비로 인수 파일에 따로 두었다.
- 하네스 요청: 없음. 막힌 곳 메모:
  - `reminder_conversation_id`·`reminder_fired_at`은 API 응답에 없어(5.1은 `remind_at`·`reminder_state`만) `uow.todos.get(...)`으로 읽었다. PR 3c의 `ReminderOut.conversation_id`·`fired_at`이 오면 API로 볼 수 있다.
  - ①·② 사이 변경용 감싸개는 CLAUDE.md 표에 없고 PR 본문이 Dev 단위 테스트(`_HookedFactory`)를 가리켰다. QA는 그 파일을 읽지 않고 `uow_factory(*args, **kwargs)`를 감싸 첫 `write=True` 호출 직전에 변경을 넣는 클래스를 따로 썼다. 다음 QA를 위해 CLAUDE.md "알림 보내기" 줄에 감싸개 모양 한 문장을 더하면 좋다(제안, 막히지는 않음).

### 5. 남은 위험

- G2 결정(완료와 확인 작업이 서로 덮어쓰지 않음)은 파일 SQLite에서만 재현했다. SQLite는 쓰기 트랜잭션이 직렬화되어(`BEGIN IMMEDIATE`) 운영 PostgreSQL(READ COMMITTED)의 "읽은 뒤 덮어쓰기" 틈을 그대로 만들 수 없다. 인수 테스트는 순서 두 가지(①·② 사이 완료, 확인 뒤 완료)와 동시 15회의 불변식으로 동작을 확인했고, PostgreSQL 틈 자체는 Dev 단위 테스트(같은 세션 Core UPDATE)와 리뷰에 기댄다. 상한 51개 경합은 spec 17.1 SQ-1대로 후속.
- 시작 확인 테스트는 실제 작업 스레드를 2초 폴링으로 기다린다. 로컬 5회 반복은 흔들림이 없었다.
- `GET /v1/reminders`가 없어 화면이 새 알림을 알 길은 아직 대화 메시지뿐이다. 중간 PR이라 사용자에게 열린 화면은 없다(spec 15장).

### 6. 실행 명령과 숫자

| 명령 | 결과 |
| --- | --- |
| `uv run pytest tests/acceptance/test_ac21_reminders.py tests/acceptance/test_ac21_concurrency.py` | 65개 통과 (`AC21-2` 24, `AC21-4` 15, `AC21-5` 16, `AC21-9` 10). 5번 거푸 돌려 모두 통과 |
| `uv run pytest -m "not ui and not perf"` (CI 명령, QA 커밋 포함) | 1494개 통과, 3개 건너뜀(live, 기존). Dev 1429개 + QA 65개 |
| `uv run ruff check .`, `uv run ruff format --check .` | 통과 |
| `-m ui` | 이 PR은 화면 변경 없음. CI `ui` 결과로 확인 |

### 7. CI 실행·리포트 링크

| 커밋 | CI | 리포트 |
| --- | --- | --- |
| Dev `659c4d0` | `build`·`test`·`ui`·`allure-report` 통과 | Actions 산출물 `allure-report` |
| QA `6cd9e34` (인수 테스트·보고서) | `build`·`test`·`ui`·`allure-report` 통과(`test` 1494개 통과, 3개 건너뜀). https://github.com/psk84/sdlc-prototype1/actions/runs/49418842793 (test·ui·allure-report), https://github.com/psk84/sdlc-prototype1/actions/runs/49418842850 (build) | 그 실행의 산출물 `allure-report` (`QA 인수` 층, feature `AC21-n`, Jira KAN-49) |
| QA 이 줄을 더한 커밋 (보고서만) | 이 커밋의 CI는 PR 화면 확인 | 같음 |

## PR 3c KAN-49 PR #47 (`GET /v1/reminders`)

대상 브랜치 `agent/dev-KAN-49-3`, Dev 마지막 커밋 `59d7ed62c37deca9f51f346b8af29748f2134141`(CI `build`·`test`·`ui`·`allure-report` 모두 통과 확인 뒤 시작). QA 작업 트리는 Dev 작업 트리와 따로 만든 분리 HEAD 작업 트리다.

이 PR이 맡는 AC(spec 15장 "2-1 PR 3c" 행, PR 본문 "QA에 넘길 것"): `AC21-1`(`GET /v1/reminders` `upcoming`에 그 할 일), `AC21-4`(완료·지운 할 일이면 `GET /v1/reminders` 비어 있음), `AC21-5`(`fired[].late == true` 23h59m·24h, `fired`에 `state == "MISSED"` 24h1m). 함께 본 것: 5.3 전 행(`now`, `upcoming` 정렬, `fired` 창·정렬·20개, `ReminderOut` 칸 일곱, `late` 경계), W-11, W-13, `since` 형식, 남의 알림, 읽기만 함, 12장 로그, 401.

QA는 애플리케이션 코드(`app/**`)와 Dev의 단위·API 테스트(`tests/unit/test_reminder_overview.py`, `tests/api/test_reminders_api.py`)를 읽지 않았다(변이 검사 대상 PR이 아님). 쓴 것: spec(`docs/specs/KAN-47/spec.md` 3.1·3.2·5장·5.3·5.5·6.2·6.3·12장·14장·15장·16장, `docs/specs/KAN-48/spec.md` 7.4의 `since` 규칙), 기획서·정책서, PR 본문, CLAUDE.md "가짜 어댑터 사용법"("알림 있는 할 일 직접 넣기", "알림 보내기 (KAN-49 3b)", "알림 목록 읽기 (KAN-49 3c)"), `tests/conftest.py`, `tests/acceptance/helpers.py`. 데이터는 `container.todo_service.add(..., remind_at=)`·`clock.set`·`container.reminders.run_due()`로 만들고 결과는 모두 공개 API `GET /v1/reminders`로 읽었다.

### 1. 결론

**이 PR이 맡는 AC 3개(`AC21-1`, `AC21-4`, `AC21-5`의 `GET /v1/reminders` 부분)와 5.3 전 행, W-11·W-13, 12장 모두 통과. 코드 결함 0, spec 질문 0, 하네스 요청 0.** 인수 테스트 59개(새 파일 `tests/acceptance/test_ac21_reminder_list.py`), 모두 API 키 없이 돈다. 건너뛰기·xfail 없음. 로컬에서 15번 거푸 돌려 59개 모두 통과(첫 커밋의 준비 실수 하나는 아래 4절, 고침).

### 2. AC별 결과

| AC | 테스트 | 결과 | 비고 |
| --- | --- | --- | --- |
| `AC21-1` | `test_ac21_1_chat_set_reminder_is_in_upcoming` | 통과 | 14장 각본(대화 `update_todo{remind_at:"2026-12-13T09:00:00+09:00"}`) → `upcoming == [{todo_id, title "보고서", remind_at "2026-12-13T00:00:00Z", state SCHEDULED, conversation_id 그 대화, fired_at null, late false}]`, `fired == []`, `now`는 서버 시각 UTC `Z` |
| `AC21-1` | `..._api_set_reminder_is_in_upcoming_without_conversation`, `..._upcoming_remind_at_is_utc_z_for_any_offset` | 통과 | API로 정하면 `conversation_id == null`. `+09:00`·`Z`·`-05:00` 입력 모두 UTC `Z` |
| `AC21-1` | `..._upcoming_sorted_by_remind_at_then_created_at_then_id` | 통과 | `remind_at` 오름차순, 같으면 `created_at`(먼저 만든 것을 일부러 뒤에 넣음), 같으면 `id` |
| `AC21-1` | `..._upcoming_has_only_scheduled_and_all_of_them` | 통과 | `SCHEDULED` 50개 전부(페이지 없음), 알림 없음·끔·`CANCELLED`·`SENT`·`MISSED`는 빠짐(`SENT`·`MISSED`는 `fired`에) |
| `AC21-1` | `..._upcoming_title_is_current_title`, `..._changed_time_moves_in_upcoming`, `..._other_users_reminders_are_not_visible`, `..._no_reminders_is_empty_lists`, `..._now_follows_server_clock` | 통과 | 지금 제목, 시각을 바꾸면 순서·값이 바뀜, 남의 알림 안 보임(bob·carol), 빈 목록, `now == "2026-12-14T12:53:10Z"`(5.3 예시 모양) |
| `AC21-1` (읽기만) | `..._overdue_scheduled_stays_upcoming_until_job_runs`, `..._reading_does_not_send_or_change_anything`, `..._works_when_daily_limit_is_used_up`, `..._requires_user_id`, `..._unknown_query_is_ignored` | 통과 | 30시간 지난 `SCHEDULED`도 GET만으로는 `upcoming`·`SCHEDULED`(놓침 처리는 확인 작업만), 그 뒤 `run_due()`가 `MISSED`. GET은 할 일·대화·메시지·활동 기록·LLM 호출을 바꾸지 않고 알림을 보내지 않음. 한도 다 써도 200. 사용자 ID 없으면 401 `UNAUTHORIZED`. 모르는 질의 무시 |
| `AC21-4` | `test_ac21_4_completed_and_deleted_reminders_are_gone` | 통과 | 14장 각본(A `complete_todo` 각본, B `DELETE`) → 시각 지나게 하고 `run_due()` → `upcoming == []`, `fired == []`, 알림 메시지 0개 |
| `AC21-4` | `..._completed_reminder_never_appears_in_fired[0·3·25시간]`, `..._turned_off_reminder_is_gone` | 통과 | `CANCELLED`·끈 알림은 어느 목록에도 없음 |
| `AC21-4` (W-11) | `..._w11_deleting_after_sent_removes_from_fired_but_keeps_message`, `..._completing_after_sent_keeps_it_in_fired` | 통과 | 보낸 뒤 지우면 `fired`에서 사라지고 대화의 메시지는 남음. 보낸 뒤 완료하면 `SENT` 그대로 `fired`에 남음(5.3 `fired`는 상태로만 거름) |
| `AC21-5` | `test_ac21_5_late_reminder_is_fired_with_late_true[23h59m·24h_exact]` | 통과 | 14장: 늦은 알림 메시지 "늦은 알림: 보고서 (12월 13일 09:00 알림)", `fired == [{state SENT, late true, fired_at = 판단 시각, conversation_id = 메시지 대화, remind_at Z}]`, `upcoming == []` |
| `AC21-5` | `test_ac21_5_missed_reminder_is_fired_with_state_missed` | 통과 | 14장: +24h1m → 메시지 없음, `fired == [{state MISSED, late false, conversation_id null, fired_at = 판단 시각}]` |
| `AC21-5` | `..._missed_chat_set_reminder_keeps_its_conversation`, `..._late_flag_boundary_is_five_minutes[정각·4m59s·5m·1h]`, `..._sent_entry_shows_conversation_the_message_went_to`, `..._sent_with_no_conversation_shows_new_conversation`, `..._fired_title_is_current_title` | 통과 | `MISSED`는 정해 둔 대화, `late`는 5분 이상만, `SENT`는 실제로 남긴 대화(정할 때 `null` → 보낸 뒤 가장 최근 대화, 대화가 없으면 새로 만든 대화), `fired`의 제목은 지금 제목(메시지는 보낼 때 제목) |
| W-13 | `test_w13_fired_window_is_last_24_hours_strictly`, `..._sorted_by_fired_at_desc`, `..._same_fired_at_sorted_by_id_desc`, `..._sent_and_missed_mixed_in_one_list`, `..._is_at_most_20_newest`, `..._limit_applies_after_window` | 통과 | `fired_at > now − 24시간`(24시간 − 1초는 들어가고 정확히 24시간은 빠짐), `fired_at` 내림차순, 같은 확인에서 보낸 5개는 `id` 내림차순, `SENT`·`MISSED` 섞임, 25개 중 최근 20개, 창 밖은 20개에 세지 않음 |
| 5.3 `since` | `test_since_filters_fired_strictly_after`, `..._older_than_24_hours_is_floored_to_24_hours`, `..._does_not_affect_upcoming` | 통과 | `fired_at > max(since, now − 24시간)`, `since == fired_at`이면 빠짐, 오래된 `since`는 24시간으로 바닥, 미래 `since`면 `fired`만 빔 |
| 5.3 `since` | `test_since_accepts_iso_with_timezone_and_converts_offset[kst·z·minus5·no_seconds·millis_z·micros]`, `test_since_round_trip_from_now_minus_60_seconds` | 통과 | 같은 순간의 여러 모양이 같은 결과. 화면 규칙(KAN-48 7.4, 받은 `now` − 60초)대로 `now` 그대로·`Z`·`Date.toISOString()` 밀리초 모양(`.000Z`)을 다시 보내도 200이고 그 사이 보낸 알림이 들어감 |
| 5.3·5.5 `since` | `test_since_bad_format_is_400_invalid_request[no_tz·date_only·word·epoch·bad_date·bad_time·raw_plus·empty·too_long]` | 통과 | 400 `INVALID_REQUEST`(새 코드 없음) |
| 12장 | `test_logs_have_no_since_value_or_titles` | 통과 | 앱 로그는 기존 요청 줄(`path=/v1/reminders status=200`·`400`)만, `since` 값·제목 없음 |

### 3. Dev가 정한 해석 4개 (PR 본문 "spec과 다르게 한 점")

| 해석 | 판단 | 근거 |
| --- | --- | --- |
| 1. 질의의 날것 `+`는 공백으로 풀려 400 | 문제없음 | 질의 문자열의 `+`는 공백으로 읽는 것이 표준 디코딩이고, 공백이 든 값은 "시간대가 붙은 ISO-8601"이 아니므로 5.3 "형식이 틀리면 400" 그대로다. 화면은 서버가 준 `now`(`Z` 모양)에서 60초를 빼 보내므로(KAN-48 7.4·`시계` 줄) `+`가 생기지 않는다. `test_since_round_trip_from_now_minus_60_seconds`로 확인 |
| 2. `since` 모양은 알림 시각과 같은 꼴, 초·소수 초 허용 | 문제없음 | spec 1장이 입력 시각을 "시간대가 붙은 ISO-8601"로 정하고 3.3이 그 모양을 구체로 적었다. `now`가 초를 가지므로 초 허용은 5.3·KAN-48 7.4에 필요하다. 화면이 쓸 법한 밀리초 모양(`.000Z`)·마이크로초·초 없음·`-05:00`이 모두 받아들여짐을 확인했다. 소문자 `z`·숫자 타임스탬프 거절은 spec이 요구하지 않는 모양이라 보수적 해석으로 맞다 |
| 3. `fired` 바닥은 `> max(since, now − 24시간)` 엄격, 미래 `since`면 `fired` 빔 | 문제없음(해석 아님) | 5.3 표가 `reminder_fired_at > max(since, now − 24시간)`로 엄격한 `>`를 적었다. 미래 `since`면 식대로 빈다. 화면은 60초를 빼므로 경계에서 놓치지 않는다 |
| 4. 24시간 넘게 지난 `SCHEDULED`는 확인 작업 전까지 `upcoming`에 남음 | 문제없음(해석 아님) | 5.3 "읽기만 한다(놓침 처리는 확인 작업만, 6.2)", `upcoming` = `SCHEDULED` 전부. `test_ac21_1_overdue_scheduled_stays_upcoming_until_job_runs`로 확인 |

### 4. 결함·질문·하네스 요청

- 코드 결함: 없음.
- spec 질문: 없음. 14장은 `AC21-1`·`AC21-4`·`AC21-5`의 파일을 `tests/acceptance/test_ac21_reminders.py`로 적었지만, 그 파일은 PR 3b QA가 알림 보내기로 채웠으므로(52개) 이 PR의 `GET /v1/reminders` 확인은 리드 지시대로 새 파일 `tests/acceptance/test_ac21_reminder_list.py`에 두었다. 테스트 이름에 AC ID가 있어 Allure `AC21 → KAN-49`로 모인다.
- 테스트 결함(QA가 고침): 첫 QA 커밋 `2c557ab`의 CI `test`에서 `test_ac21_5_sent_entry_shows_conversation_the_message_went_to`가 한 번 실패했다. 대화 둘의 마지막 메시지 시각이 같은 순간(FixedClock)이라 "가장 최근 대화"가 정해지지 않는 준비였다(QA 실수, 코드 결함 아님). 메시지 전에 `clock.advance(seconds=10)`를 두어 고치고, 로컬에서 15번 거푸 돌려 59개 모두 통과.
- 하네스 요청: 없음. CLAUDE.md "알림 목록 읽기 (KAN-49 3c)" 줄만으로 막힘 없이 썼다. 메모: 로그 검사에서 테스트 클라이언트(httpx)의 요청 줄은 질의 문자열을 그대로 남기므로, 앱 로그만 보려면 `caplog.records`를 로거 이름 `app`으로 거른다(서버 로그가 아님).

### 5. 남은 위험

- 화면(KAN-48 6b)이 `since`를 `encodeURIComponent` 없이 `+09:00` 모양으로 만들면 400이 된다. 7.4대로 서버 `now`에서 만들면 `Z`라 문제없다. 6b QA의 폴링 테스트에서 실제 요청이 200인지 볼 것.
- 서버가 켜진 직후 확인 작업이 처음 돌기 전에는 24시간 넘게 지난 알림이 잠깐 `upcoming`에 보일 수 있다(5.3대로). 확인 작업이 시작 때 바로 한 번 돌므로(6.5) 실제로는 짧다.
- 중간 PR이라 사용자에게 열린 화면은 없다(spec 15장).

### 6. 실행 명령과 숫자

| 명령 | 결과 |
| --- | --- |
| `uv run pytest tests/acceptance/test_ac21_reminder_list.py` | 59개 통과 (`AC21-1` 15, `AC21-4` 7, `AC21-5` 11, W-13 6, `since` 19, 로그 1). 고친 뒤 15번 거푸 돌려 모두 통과 |
| `uv run pytest -m "not ui and not perf"` (CI 명령, QA 커밋 포함) | 1741개 통과, 3개 건너뜀(live, 기존). Dev 1682개 + QA 59개 |
| `uv run ruff check .`, `uv run ruff format --check .` | 통과 |
| `-m ui` | 이 PR은 화면 변경 없음. CI `ui` 결과로 확인 |

### 7. CI 실행·리포트 링크

| 커밋 | CI | 리포트 |
| --- | --- | --- |
| Dev `59d7ed6` | `build`·`test`·`ui`·`allure-report` 통과. https://github.com/psk84/sdlc-prototype1/actions/runs/49429475357 , https://github.com/psk84/sdlc-prototype1/actions/runs/49429475417 (build) | Actions 산출물 `allure-report` |
| QA `2c557ab` (인수 테스트·보고서) | `build`·`ui`·`allure-report` 통과, `test` 실패 1개(1740개 통과, 4절 테스트 결함). https://github.com/psk84/sdlc-prototype1/actions/runs/49431570889 | 같은 실행의 `allure-report` |
| QA 테스트 준비를 고친 커밋 (이 줄을 더한 커밋) | 이 커밋의 CI는 PR 화면 확인 | 그 실행의 산출물 `allure-report` (`QA 인수` 층, feature `AC21-n`, Jira KAN-49) |
