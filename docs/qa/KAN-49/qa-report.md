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
