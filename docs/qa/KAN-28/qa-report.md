작성: QA Agent · 2026-12-13 · 대상: PR #20 (`agent/dev-KAN-28-1`, PR 1/3), PR #23 (`agent/dev-KAN-28-2`, PR 2/3) · Jira: KAN-28 (S10 KAN-29, S11 KAN-30, S12 KAN-31) · 기준: spec `docs/specs/KAN-28/spec.md` 3·4·5·8·9·10·12·13장(10장 표의 PR 1 행 = AC10-1 ~ AC11-5, PR 2 행 = AC12-1 ~ AC12-6), 정책서 POL-12·POL-16·POL-25·POL-29~POL-35, 기획서 `docs/planning/01-requirements.md`(S10·S11·S12 AC)

# PR 1

## 1. 결론

PR 1 범위 수용 기준 **10개 중 10개 통과**(AC10-1 ~ AC10-5, AC11-1 ~ AC11-5). spec 10장이 모두 acceptance로 매핑해서 새 인수 테스트 24개로 확인했고 모두 통과. AC10-5는 unit도 함께 매핑되어 있어 Dev 단위 테스트 2개를 이름으로만 골라 실행했고 통과. 코드 결함 0건, 문서 문제(spec 질문) 0건, 하네스 요청 0건.

QA는 애플리케이션 코드(`app/`)와 Dev의 단위·API 테스트 코드를 읽지 않았다. 기대값은 위 문서에서만 가져왔고, 하네스는 `tests/conftest.py`, `tests/acceptance/helpers.py`, CLAUDE.md "가짜 어댑터 사용법", PR #20 본문 "QA에 넘길 것"에 적힌 방법(`clock.set`, `container.uow_factory()` + `container.todo_service.add/complete`로 할 일 직접 넣기, `clock.advance(seconds=1)`로 만든 순서 정하기, FakeLlm 각본 `get_briefing`·`list_upcoming`, `fake_llm.calls[n].system`)만 썼다.

반복 할 일(S12, AC12-*)과 화면(S13, AC13-*)은 PR 2·PR 3 몫이라 이번 범위가 아니다.

## 2. AC별 결과

오늘은 별도 표시가 없으면 spec 10장 기본값 `FixedClock` 2026-12-13 10:00 KST(01:00Z). 준비 도우미는 `tests/acceptance/briefing_seed.py`(할 일마다 시계 1초 이동).

| AC | 테스트 | 결과 | 비고 |
| --- | --- | --- | --- |
| AC10-1 | `tests/acceptance/test_ac10_briefing.py::test_ac10_1_get_briefing_tool_groups_open_todos_and_excludes_done` | 통과 | spec 10장 데이터(OPEN 12-12 1, 12-13 2, 12-20 1, 없음 1, DONE 12-13 1) + 각본 `get_briefing` → 도구 결과 `overdue.count=1`, `due_today.count=2`, `rest.count=2`, `more` 0, DONE id·제목 없음, 두 묶음 제목이 기한 → 만든 순서대로 있음, `rest`에 `items` 없음(3.1 "개수만") |
| AC10-1 | `test_ac10_1_briefing_api_has_same_counts_as_tool` | 통과 | W-1·5장: `GET /v1/todos/briefing`이 도구 결과와 같은 형식·같은 값. 시각 문자열은 값으로 비교(아래 3장 참고 사항 1) |
| AC10-2 | `test_ac10_2_kst_date_boundary_after_utc_midnight_offset`, `test_ac10_2_just_before_kst_midnight_is_still_previous_day` | 통과 | `2026-12-13T15:30:00Z` → `today="2026-12-14"`, 12-13은 `overdue`, 12-14는 `due_today`. 반대쪽 경계 14:59:59Z(KST 23:59:59)는 `today="2026-12-13"`, 12-13 오늘 마감, 12-14 남은 일 |
| AC10-3 | `test_ac10_3_overdue_shows_ten_earliest_titles_and_more`, `test_ac10_3_exactly_ten_has_no_more`, `test_ac10_3_due_today_cap_ten_in_created_order` | 통과 | 기한 지남 12개(만든 순서를 기한과 섞음) → `count=12`, `items` 10개가 12-01~12-10 오름차순, `more=2`. 정확히 10개 → `more=0`. 오늘 마감 11개(도구) → 앞 10개가 만든 순서, `more=1` |
| AC10-4 | `test_ac10_4_no_open_todos_gives_three_empty_groups` | 통과 | DONE만 있는 사용자 → API와 도구 모두 `{"today", "overdue": {0, [], 0}, "due_today": {0, [], 0}, "rest": {"count": 0}}`. "할 일이 없다고 답한다"는 각본이 정하는 텍스트라 확인 대상 아님 |
| AC10-5 | `test_ac10_5_briefing_does_not_change_todos` | 통과 | 브리핑 API, 다가오는 일 API, 도구 `get_briefing`, `list_upcoming` 전후 `GET /v1/todos`(status 없음·OPEN·DONE) 결과 같음 |
| AC10-5 | `test_ac10_5_system_prompt_says_brief_only_when_asked` | 통과 | 루프가 보낸 `fake_llm.calls[0].system`에 4.6 "- 브리핑은 사용자가 물을 때만 해. 묻지 않았는데 먼저 브리핑하지 마." |
| AC10-5 (unit) | Dev `tests/unit/test_time_and_prompt.py::test_system_prompt_has_briefing_rules`, `tests/unit/test_briefing_service.py::test_briefing_and_upcoming_do_not_change_todos` | 통과 | spec 매핑대로 unit도. 이름으로만 실행 |
| AC11-1 | `tests/acceptance/test_ac11_upcoming.py::test_ac11_1_upcoming_is_overdue_plus_seven_days_in_due_order`, `test_ac11_1_window_boundaries_today_plus_6_in_today_plus_7_out` | 통과 | spec 10장 데이터 → 기한 `[12-10, 12-13, 12-19]`, `today="2026-12-13"`, `until="2026-12-19"`, 12-20·기한 없음·DONE 없음, 키는 `{today, until, items}`뿐(W-7). 경계: today+6 포함, today+7·+8 제외, 2025-01-01 기한 지남 포함 |
| AC11-2 | `test_ac11_2_same_due_date_earlier_created_comes_first` | 통과 | 같은 기한 5개를 1초 간격으로 만듦 → 만든 순서 그대로(우연히 id 순과 같을 확률 1/120) |
| AC11-3 | `test_ac11_3_other_users_todos_are_not_visible` | 통과 | bob의 할 일은 alice의 다가오는 일 API·브리핑 API·도구 `list_upcoming`(`total=1`)에 없음. bob 조회에는 bob 것이 있음 |
| AC11-4 | `test_ac11_4_list_upcoming_tool_returns_same_list_as_api` | 통과 | AC11-1 데이터 + 각본 `list_upcoming` → `items` id 순서가 API와 같음, `truncated=false`, `total=3`, `today`, `until`, 할 일마다 `repeat: null` |
| AC11-4 (4.3 상한) | `test_ac11_4_tool_caps_at_50_with_truncated_and_total`, `test_ac11_4_tool_exactly_50_is_not_truncated` | 통과 | 창 안 52개 → 도구 `items` 50개(API 순서의 앞 50개), `truncated=true`, `total=52`. API는 52개 전부(W-7). 정확히 50개 → `truncated=false`, `total=50` |
| AC11-5 | `test_ac11_5_user_at_daily_limit_can_still_get_upcoming_and_briefing`, `test_ac11_5_reads_do_not_count_toward_daily_limit` | 통과 | 메시지 100개 보낸 뒤 101번째 429 확인 → 두 GET 200, 내용 정상. 99개 + 두 GET 3번씩 → 100번째 201, 101번째 429(조회가 한도를 세지 않음, 3.1) |
| 5장 공통 | `test_spec5_briefing_requires_user_header`, `test_spec5_upcoming_requires_user_header`, `test_spec5_upcoming_ignores_unknown_query_keys`, `test_spec5_todo_out_and_tool_todo_have_repeat_null` | 통과 | 헤더 없으면 401 `UNAUTHORIZED`. 모르는 쿼리 키(`foo`, `limit`) 무시. `GET /v1/todos`·브리핑 API·도구 결과의 할 일에 `repeat: null`(4.1·5장, PR 1) |
| 4.6 | `tests/acceptance/test_ac10_briefing.py::test_spec4_6_system_prompt_has_briefing_and_upcoming_lines` | 통과 | 4.6의 PR 1 몫 나머지 두 줄(get_briefing, list_upcoming 안내) |
| 회귀 | 전체 `uv run pytest -q` | 통과 | 기존 테스트 전부 통과 |

## 3. 결함과 질문

- 코드 결함: 없음.
- spec 질문: 없음.
- 하네스 요청: 없음. 아래는 막히지 않은 참고 사항이다(G4 조건 아님).
  1. 도구 결과 할 일의 시각은 `2026-12-13T01:00:03+00:00`, API(`TodoOut`)는 `2026-12-13T01:00:03Z`로 쓴다. 둘 다 ISO-8601 UTC라 문서 위반은 아니다. 처음 쓴 `test_ac10_1_briefing_api_has_same_counts_as_tool`이 문자열을 그대로 비교해 실패했고, 테스트 결함으로 분류해 값으로 비교하게 고쳤다. spec 4.3·5장의 "같은 형식"을 문자 그대로 읽으면 다르게 볼 수도 있으니, 화면이 브리핑 API와 도구 결과를 섞어 쓸 일이 생기면(PR 3) 표기를 맞출지 정하면 좋다.
  2. spec 10장 AC10-5는 `GET /v1/todos?status=`로 적었다. QA는 빈 값 대신 status 없음·`OPEN`·`DONE` 세 가지를 비교했다(빈 값의 처리는 KAN-4 spec 범위).
  3. PR 본문의 할 일 직접 넣기 방법을 인수 테스트 공용 도우미 `tests/acceptance/briefing_seed.py`로 묶었다. PR 2(반복)에서 같은 도우미를 쓸 수 있다.

## 4. 남은 위험

- AC10-1·AC11-4의 "비서 답변에 제목이 담긴다"는 실제 LLM이 정한다. spec 10장대로 FakeLlm이 받은 도구 결과에 제목이 있는지만 확인했다. 실제 모델이 브리핑 순서(기한 지남·오늘 마감 먼저)를 지키는지는 키가 필요한 실제 API 테스트 범위다.
- AC10-5 "물을 때만"은 지시문 조각만 확인한다. 모델이 묻지 않았는데 먼저 브리핑하지 않는지는 확인할 수 없다.
- 같은 기한끼리 순서(AC11-2, AC10-3 오늘 마감)는 1초 간격으로 만든 경우만 확인했다. 같은 시각에 만든 할 일의 `id` 순서는 uuid라 테스트로 고정하지 않았다(spec 3.1 세 번째 키).
- 메모리 SQLite만 썼다. PostgreSQL에서의 날짜 비교는 CI 범위 밖이다(계산은 애플리케이션 계층이라고 PR 본문이 적음).

## 5. 실행 명령과 숫자

- `uv run pytest -q tests/acceptance/test_ac10_briefing.py tests/acceptance/test_ac11_upcoming.py` → 24 passed (1.6s). 10번 반복 → 10번 모두 24 passed
- `uv run pytest -q tests/unit -k "test_system_prompt_has_briefing_rules or test_briefing_and_upcoming_do_not_change_todos"` → 2 passed, 126 deselected (AC10-5 unit)
- `uv run pytest -q tests/acceptance` → 125 passed
- `uv run pytest -q` → 364 passed, 1 skipped, 56 deselected (QA 테스트 24개 포함)
- `uv run ruff check . && uv run ruff format --check .` → 통과

# PR 2

대상: PR #23 "KAN-28: Repeat todos (PR 2/3)" (`agent/dev-KAN-28-2`) · 스토리 S12 (KAN-31) · 기준: spec 3.2, 3.3(검증 순서, 에러 코드·문구 표), 4.1, 4.4, 4.5, 4.6(반복 두 줄), 5장(`TodoOut.repeat`, 반복 할 일의 `PATCH` 기한 검사, `PATCH`의 `repeat` 무시), 10장 AC12-1 ~ AC12-6, 12장 W-2·W-3·W-5·W-6, 13장 SQ-1, 정책서 POL-12·POL-25·POL-33~POL-35, 기획서 S12 AC.

## 1. 결론

PR 2 범위 수용 기준 **6개 중 6개 통과**(AC12-1 ~ AC12-6). spec 10장이 모두 acceptance로 매핑해서 새 인수 테스트 파일 `tests/acceptance/test_ac12_repeat.py`에 37개를 썼다(AC 테스트 12개, spec 동작 테스트 25개). 37개 모두 통과, 5번 반복해도 같다. 코드 결함 0건, 문서 문제(spec 질문) 0건, 하네스 요청 0건. 테스트 결함은 줄 길이(ruff E501)·포맷만 있었고 QA가 고쳤다.

QA는 애플리케이션 코드(`app/`)와 Dev의 단위·API 테스트(`tests/unit/`, `tests/api/`)를 읽지 않았다. 기대값은 위 문서에서만 가져왔고, 하네스는 `tests/conftest.py`, `tests/acceptance/helpers.py`, `tests/acceptance/briefing_seed.py`, CLAUDE.md "가짜 어댑터 사용법", PR #23 본문 "QA에 넘길 것"(반복 할 일 직접 넣기: `container.todo_service.add(uow, user, title, due, repeat)`, 도구 결과 읽기, FakeLlm 도구 각본, `clock.advance(seconds=1)`, `clock.set(2026-12-13 01:00Z)`)만 썼다.

화면(S13, AC13-*)은 PR 3 몫이라 이번 범위가 아니다.

## 2. AC별 결과

오늘은 spec 10장 기본값 `FixedClock` 2026-12-13(일) 10:00 KST(01:00Z). 12-14 월, 12-15 화, 12-16 수, 12-17 목, 12-21 월. 할 일은 PR #23 방법으로 직접 넣고, 넣을 때마다 시계를 1초 옮긴다. 테스트 파일은 모두 `tests/acceptance/test_ac12_repeat.py`.

| AC | 테스트 | 결과 | 비고 |
| --- | --- | --- | --- |
| AC12-1 | `test_ac12_1_add_todo_weekly_mon_thu_without_due_gets_next_monday` | 통과 | 각본 `add_todo{title:"주간 보고", repeat:{WEEKLY,[MON,THU]}}`(기한 없음) → 도구 결과·`GET /v1/todos` 모두 제목 "주간 보고", 기한 12-14, `OPEN`, `repeat={"kind":"WEEKLY","weekdays":["MON","THU"]}` |
| AC12-2 | `test_ac12_2_complete_weekly_creates_next_on_thursday_once` | 통과 | `complete_todo` → 그 회차 `DONE`, `next`는 새 id·같은 제목·같은 규칙·기한 12-17·`OPEN`. 같은 id로 다시 완료 → `DONE`, `next=null`. `OPEN` 회차 1개, 전체 2개 |
| AC12-3 | `test_ac12_3_daily_overdue_next_due_skips_past_days_to_today`, `test_ac12_3_weekly_overdue_next_due_is_first_matching_day_from_today`, `test_ac12_3_weekly_next_due_equal_to_today_is_kept` | 통과 | DAILY 기한 12-10을 12-13에 완료 → `next.due_date=12-13`. 같은 규칙(POL-34)을 매주에도: 월·목 기한 12-03 → 12-14, 일요일 기한 12-06 → 12-13(오늘과 같으면 오늘) |
| AC12-4 | `test_ac12_4_add_todo_with_bad_rule_or_mismatched_due_creates_nothing`, `test_ac12_4_update_todo_with_bad_rule_or_mismatched_due_changes_nothing`, `test_ac12_4_update_due_only_on_repeat_todo_must_match_rule` | 통과 | spec 10장의 다섯 값(`{WEEKLY}`, `{WEEKLY, []}`, `{MONTHLY}`, `{DAILY, [MON]}`, `WEEKLY [MON]` + 12-15)으로 `add_todo` → 앞 넷 `INVALID_REPEAT`, 마지막 `DUE_DATE_NOT_IN_REPEAT`, `message`가 3.3 표 문장과 같고 할 일 수 그대로. `update_todo`로 같은 값을 반복 할 일·보통 할 일에 → 같은 코드, 데이터 그대로. 반복 할 일의 기한만 화요일로 → `DUE_DATE_NOT_IN_REPEAT`, 목요일로 → 바뀜(3.3). "비서가 무엇이 잘못됐는지 답한다"는 비서가 받는 도구 결과의 `message`로 확인(답변 텍스트는 각본) |
| AC12-5 | `test_ac12_5_turning_repeat_off_keeps_todo_and_stops_next` | 통과 | `update_todo{repeat:null}` → `repeat=null`, 나머지 필드(제목·기한·상태·만든 시각 등) 그대로. 이어서 완료 → `next=null`, `OPEN` 0개, 전체 1개 |
| AC12-6 | `test_ac12_6_next_occurrence_takes_edited_title`, `test_ac12_6_deleting_current_occurrence_ends_repeat` | 통과 | 제목만 고침(규칙 그대로) → 완료 → `next.title="주간 보고서"`, 기한 12-17. 지금 회차 `delete_todo` → `OPEN` 0개, 할 일 0개(새 회차 없음) |
| 3.2 | `test_spec3_2_first_due_includes_today_when_today_matches`, `test_spec3_2_weekdays_are_sorted_mon_to_sun_and_unknown_keys_ignored`, `test_spec3_2_given_due_must_match_and_past_matching_date_is_accepted`, `test_spec3_2_add_todo_with_repeat_null_is_a_plain_todo`, `test_spec3_2_more_invalid_rule_shapes_are_invalid_repeat` | 통과 | 첫 기한은 오늘 포함(DAILY·일요일 → 12-13, 수요일 → 12-16). 요일은 월→일로 정렬, 모르는 키 무시. 맞는 과거 기한(12-07 월) 받음. `repeat:null`은 보통 할 일. 소문자 kind·요일, 중복 요일, 8개, 모르는 요일, kind 없음·숫자, 빈 객체, 문자열 → 모두 `INVALID_REPEAT`, 아무것도 안 생김 |
| 3.2 | `test_spec3_2_next_occurrence_fields_and_done_occurrence_keeps_rule`, `test_spec3_2_next_due_wraps_week_and_year`, `test_spec3_2_next_occurrence_takes_edited_rule`, `test_spec3_2_rule_and_due_together_must_match` | 통과 | 다음 회차 `created_at`=완료 시각, `completed_at=null`, 같은 사용자만 봄. 완료한 회차는 규칙·기한 그대로. 목 12-17 → 월 12-21, DAILY 12-31 → 2027-01-01. 규칙을 월·금으로 고치면 다음 회차 12-18·월·금. 규칙과 기한을 함께 바꾸면 기한이 새 규칙에 맞아야 함 |
| 3.3 | `test_spec3_3_add_validation_order_title_then_due_format_then_repeat`, `test_spec3_3_update_validates_repeat_before_finding_todo`, `test_spec3_3_clearing_due_of_repeat_todo_is_rejected`, `test_spec3_3_turn_off_repeat_and_clear_due_in_one_call` | 통과 | add 순서: 빈 제목+틀린 규칙 → `INVALID_TITLE`, 틀린 기한 형식+틀린 규칙 → `INVALID_DUE_DATE`. update: 없는 id + 틀린 규칙 → `INVALID_REPEAT`(찾기보다 먼저), 맞는 규칙 → `TODO_NOT_FOUND`. 반복 할 일 `due_date:null` → `REPEAT_NEEDS_DUE_DATE`, 그대로. `repeat:null`과 `due_date:null`을 한 번에 → 허용(3.3 (5)를 QA가 읽은 대로, 아래 3장 참고 2) |
| 4.1·4.4 | `test_spec4_1_list_todos_and_list_upcoming_tools_include_repeat`, `test_spec4_4_complete_plain_todo_has_next_null` | 통과 | `list_todos`·`list_upcoming` 결과 할 일에 `repeat`(반복은 규칙, 보통은 null). 보통 할 일 완료 결과에 `"next": null` |
| 4.5 | `test_spec4_5_next_occurrence_is_visible_to_later_tools_in_same_message` | 통과 | 한 메시지 안에서 `complete_todo` 뒤 `list_upcoming` → 새 회차(12-17) 하나만 보이고 `total=1`. 메시지 뒤 저장 결과도 같음 |
| 4.6 | `test_spec4_6_system_prompt_has_repeat_lines` | 통과 | `fake_llm.calls[0].system`에 4.6 반복 두 줄이 글자 그대로 있음 |
| 5장 | `test_spec5_todo_out_repeat_in_list_briefing_and_upcoming` | 통과 | `GET /v1/todos`, `/v1/todos/upcoming`, `/v1/todos/briefing`의 할 일 `repeat`: 매주 `{"kind":"WEEKLY","weekdays":["MON","THU"]}`, 매일 `{"kind":"DAILY","weekdays":[]}`, 보통 `null` |
| 5장·W-6 | `test_spec5_patch_due_on_repeat_todo_checks_rule`, `test_spec5_patch_due_on_plain_todo_is_unchanged_behaviour` | 통과 | 반복 할 일 `PATCH {due_date:"2026-12-15"}` → 400 `INVALID_REQUEST`, message "마감일이 반복 요일과 맞지 않아요.", `{due_date:null}` → 400, message "반복 할 일은 마감일이 있어야 해요. 반복을 먼저 꺼 주세요.", 둘 다 데이터 그대로. 12-17 → 200, 규칙 그대로. 보통 할 일의 기한 변경·지우기는 기존대로 200 |
| 5장 | `test_spec5_patch_ignores_repeat_field` | 통과 | `PATCH {"repeat": null}`만 → 400 `INVALID_REQUEST`(바꿀 값 없음, POL-25), 그대로. 제목과 함께 `repeat:null` → 제목만 바뀌고 규칙 그대로. 보통 할 일에 `repeat:DAILY` → 반복 안 켜짐 |
| W-2 | `test_spec12_w2_turn_on_repeat_for_plain_todo` | 통과 | 보통 할 일에 `update_todo{repeat:월·목}`: 기한 없음 → 12-14, 화요일 기한 → 12-14, 목요일 기한 → 12-17 그대로. 켠 반복을 완료하면 다음 회차 12-21 |
| W-3 | `test_spec12_w3_rule_only_change_moves_due_to_first_matching_day` | 통과 | 월·목(12-14)을 수요일 규칙으로만 바꿈 → 기한 12-16으로 옮겨짐 |
| W-5 | `test_spec12_w5_weekly_with_all_seven_weekdays_is_accepted_as_weekly` | 통과 | 요일 7개(거꾸로 줌) → `WEEKLY`, 월→일 7개로 저장, 기한 12-13 |
| SQ-1 | `test_spec13_sq1_changing_repeat_of_done_occurrence_is_rejected`, `test_spec13_sq1_title_edit_of_done_repeat_occurrence_is_allowed` | 통과 | `DONE` 반복 회차의 규칙 바꾸기·끄기, `DONE` 보통 할 일에 켜기 → `REPEAT_ON_DONE`, message 3.3 표 문장, 데이터 그대로. `DONE` 반복 회차의 제목 고치기 → 허용, `DONE`·규칙 그대로, 새 회차 없음 |
| 회귀 | `uv run pytest -q tests/acceptance`, `uv run pytest -q` | 통과 | PR 1 인수 테스트 포함 기존 테스트 전부 통과 |

## 3. 결함과 질문

- 코드 결함: 없음.
- spec 질문: 없음.
- 하네스 요청: 없음. PR #23 "QA에 넘길 것"만으로 모든 상태를 만들었다. 아래는 막히지 않은 참고 사항이다(G4 조건 아님).
  1. spec 4.1은 도구 결과의 `DAILY` 규칙 표기를 예시하지 않는다(5장 `RepeatOut`만 `weekdays: []`로 정함). 도구 결과 쪽 테스트는 `weekdays`가 없거나 빈 배열이면 같은 것으로 보고, API 쪽은 `[]`를 그대로 확인했다. 화면이 도구 결과를 쓸 일이 없으면 문제없다.
  2. `test_spec3_3_turn_off_repeat_and_clear_due_in_one_call`은 3.3 (5) "최종 규칙이 있으면 최종 기한이 있어야" 문장을 근거로 "반복 끄기와 기한 지우기를 한 번에"를 허용으로 기대했다. 3.3 표 문구("반복을 먼저 꺼 주세요")는 두 번에 나누는 흐름을 떠올리게 하지만 한 번에 하는 경우를 막지는 않는다고 읽었다. 구현도 같게 동작했다.
  3. 확인하지 않은 모호한 곳: `DONE` 반복 회차의 기한을 규칙에 안 맞는 날로 고치는 경우. SQ-1은 "제목·기한 고치기는 기존대로 허용", 3.3 (5)는 "최종 규칙이 있으면 맞는 날이어야"라 두 문장이 다르게 읽힌다. AC 밖이라 테스트를 쓰지 않았다. 필요하면 Spec이 한 줄로 정하면 된다.

## 4. 남은 위험

- AC12-1·AC12-5의 "말을 규칙으로 바꾸기"(예: "매주 월·목" → `{WEEKLY,[MON,THU]}`, "반복 그만" → `repeat:null`)는 실제 LLM이 한다. 각본으로 도구 호출을 고정했으므로 실제 모델이 4.4 스키마·4.6 지시대로 인자를 만드는지는 키가 필요한 실제 API 테스트 범위다. AC12-4·AC12-2의 답변 문장(무엇이 잘못됐는지, 다음 마감일 알리기)도 같다. 비서가 받는 도구 결과에 필요한 값(`message`, `next.due_date`)이 있는지만 확인했다.
- 4.5의 "적용 시점에 대상 회차가 없어 건너뛰면 다음 회차 추가도 건너뜀"(DH-4, 동시 삭제)은 재현하지 않았다. 같은 메시지 안의 반영만 확인했다.
- 메모리 SQLite만 썼다. 마이그레이션 `0004`와 PostgreSQL의 `repeat_rule` 저장은 인수 테스트 범위 밖이다.
- 로컬 실행 인터프리터가 CPython 3.13이었다(repo에 `.python-version` 없음, `requires-python >=3.12`). CI(3.12) 결과로 다시 확인한다.

## 5. 실행 명령과 숫자

- `uv run pytest -q tests/acceptance/test_ac12_repeat.py` → 37 passed (약 2.5~3.3s). 5번 반복 → 5번 모두 37 passed
- `uv run pytest -q tests/acceptance` → 181 passed
- `uv run pytest -q` → 621 passed, 1 skipped, 56 deselected, 3 warnings (QA 테스트 37개 포함. 경고 3개는 Dev 단위 테스트 `tests/unit/test_root_path.py`의 FastAPI `root_path` 사용 중단 경고로 이번 범위와 무관)
- `uv run ruff check . && uv run ruff format --check .` → 통과

# PR 3

대상: PR #24 "KAN-28: Today summary, upcoming tab and repeat label (PR 3/3)" (`agent/dev-KAN-28-3`) · 스토리 S13 (KAN-32) · 기준: spec 6장(6.1 요약, 6.2 다가오는 일, 6.3 반복 표시, 6.4 새로 고침, 6.5 QA용 선택자), 10장 AC13-1 ~ AC13-5(데이터는 AC10-1·AC11-1 행), 12장 W-4·W-6·W-8·W-9, 13장 SQ-1 ~ SQ-4, 정책서 POL-22·POL-30·POL-36과 8장 "화면 문구", 기획서 S13 AC, KAN-13 spec 6.4(줄·고치기·지우기 선택자).

## 1. 결론

PR 3 범위 수용 기준 5개(AC13-1 ~ AC13-5)를 새 화면 인수 테스트 파일 `tests/ui/test_ac13_screen.py`에 20개로 덮었다(AC 테스트 12개, spec 동작 테스트 8개). 이 세션에는 Playwright 브라우저가 없고 설치하지 않으므로 **화면 테스트를 로컬에서 돌리지 못했다. 판정은 CI `ui` 작업 결과로 한다.**

**CI 결과 (오케스트레이터 추가, 커밋 6f9e420)**: [`ui` 작업](https://github.com/psk84/sdlc-prototype1/actions/runs/49120065670/job/151099106192)에서 `tests/ui/test_ac13_screen.py` 20개 모두 통과(화면 테스트 전체 83 passed). `test`, `allure-report`, `build`도 통과. 따라서 **AC13-1부터 AC13-5까지 5개 중 5개 통과, 코드 결함 0건.** 로컬에서는 문법, ruff 검사·포맷, 테스트 수집(20개)만 확인했다.

QA는 애플리케이션 코드(`app/`)와 Dev 테스트(`tests/ui/test_kan28_screen.py` 등)를 읽지 않았다. 기대값은 위 문서에서만 가져왔고, 선택자는 spec 6.5와 PR #24 "QA에 넘길 것", KAN-13 spec 6.4만 썼다. 하네스는 `tests/ui/conftest.py`(`live_server`의 `.clock`, `.app.state.container`, `.fake_llm`), `tests/ui/ac6_helpers.py`, CLAUDE.md "가짜 어댑터 사용법"(할 일·반복 할 일 직접 넣기, `todo_service.complete`, `clock.set`, `clock.advance(seconds=1)`), 기존 QA 화면 테스트(`test_ac6_3_todo_refresh.py`, `test_ac9_todo_edit_delete.py`)의 FakeLlm 각본 방법만 썼다.

## 2. AC별 결과

오늘은 spec 10장 기본값 `FixedClock` 2026-12-13(일) 10:00 KST(01:00Z). 12-14 월, 12-15 화, 12-17 목. 할 일은 직접 넣고 넣을 때마다 시계를 1초 옮긴다. 테스트 파일은 모두 `tests/ui/test_ac13_screen.py`.

| AC | 테스트 | 결과 | 비고 |
| --- | --- | --- | --- |
| AC13-1 | `test_ac13_1_summary_shows_counts_of_ac10_1_data_with_alert` | 통과 (CI) | spec 10장 AC10-1 데이터(OPEN 12-12 1, 12-13 2, 12-20 1, 없음 1, DONE 12-13 1) → `#todo-summary`(`aria-label="오늘 요약"`) 보임, 칸 이름 "기한 지남"·"오늘 마감"·"남은 일", 숫자 1 / 2 / 2. 기한 지남 칸만 `alert`. 요약이 탭보다 위(6.1) |
| AC13-1 | `test_ac13_1_no_alert_when_nothing_overdue_and_done_is_not_counted` | 통과 (CI) | 오늘 마감 1 + 기한 지난 DONE 1 → 0 / 1 / 0, `alert` 없음(POL-30: DONE은 세지 않음) |
| AC13-2 | `test_ac13_2_upcoming_tab_shows_same_todos_in_same_order_as_ac11_1` | 통과 (CI) | spec 10장 AC11-1 데이터(만든 순서를 기한과 섞음) → 탭 `.tabs [role=tab][data-status="UPCOMING"]` "다가오는 일" → 줄 3개가 "지난 일"(12-10), "오늘 마감 일"(12-13), "주말 장보기"(12-19) 순서. 줄 `data-id` 순서가 기대 id 순서이자 `GET /v1/todos/upcoming` 순서와 같음. 12-20·기한 없음·DONE 줄 없음, `#todo-empty` 숨김 |
| AC13-2 | `test_ac13_2_same_due_date_rows_follow_server_order` | 통과 (CI) | 같은 기한 두 개(1초 간격) + 더 이른 기한 하나 → 기한 오름차순, 같으면 먼저 만든 것(3.1), API 순서와 같음 |
| AC13-3 | `test_ac13_3_weekly_repeat_row_shows_label_and_edit_form_has_no_repeat_field` | 통과 (CI) | `WEEKLY [THU, MON]`(거꾸로 줌, 기한 없음) → 줄 기한 12-14, `.repeat` 글자 "반복 · 매주 월·목". 보통 할 일 줄에는 `.repeat` 없음. 고치기 폼: `input` 2개(`title`, `due_date`, 값 현재 값), `select`·`textarea` 없음(POL-36) |
| AC13-3 | `test_ac13_3_daily_repeat_row_shows_every_day_label` | 통과 (CI) | `DAILY`(기한 없음) → 기한 12-13, "반복 · 매일". 다가오는 일 탭에서도 같은 표시(6.2 "줄 모양은 다른 탭과 같다") |
| AC13-4 | `test_ac13_4_edit_refreshes_summary_and_list` | 통과 (CI) | 기한 지남 1 + 오늘 마감 1 → 화면에서 기한 지난 할 일의 기한을 12-13으로 저장 → 줄에 새 기한, `overdue` 줄 0, 요약 0 / 2 / 0, `alert` 사라짐 |
| AC13-4 | `test_ac13_4_delete_refreshes_summary` | 통과 (CI) | 0 / 1 / 2에서 오늘 마감 줄 지우기 → 줄 사라짐, 요약 0 / 0 / 2 |
| AC13-4 | `test_ac13_4_delete_in_upcoming_tab_refreshes_summary_and_upcoming_list` | 통과 (CI) | 다가오는 일 탭에서 12-15 줄 지우기 → 지금 보기(다가오는 일)가 새로 고쳐져 빈 목록 문구 "7일 안에 마감인 할 일이 없어요."(OPEN 목록으로 바뀌면 12-20 줄이 보여 실패), 요약 남은 일 2 → 1 |
| AC13-4 | `test_ac13_4_assistant_completes_repeat_todo_shows_next_occurrence_and_new_summary` | 통과 (CI) | spec 10장 매핑: 반복 할 일(월·목, 기한 12-10 목, 기한 지남 1, 줄 `overdue`) + FakeLlm 각본 `complete_todo` → 답변 뒤 OPEN 탭에서 끝낸 회차 줄 사라지고 새 회차(새 id, 기한 12-14, POL-34, "반복 · 매주 월·목", `overdue` 아님) 보임, 요약 1 / 0 / 0 → 0 / 0 / 1, `alert` 사라짐 |
| AC13-4 | `test_ac13_4_assistant_adds_todo_refreshes_summary_and_current_upcoming_view` | 통과 (CI) | 다가오는 일 탭(빈 목록)에서 각본 `add_todo{치과 예약, 12-15}` → 답변 뒤 지금 보기에 새 줄, 빈 목록 문구 숨김, 요약 0 / 0 / 1 |
| AC13-5 | `test_ac13_5_no_todos_summary_zero_and_upcoming_empty_text` | 통과 (CI) | 할 일 없음 → 요약 보임, 0 / 0 / 0, `alert` 없음. OPEN 탭 `#todo-empty` "할 일이 없어요.", 다가오는 일 탭 `#todo-empty` "7일 안에 마감인 할 일이 없어요." |
| 6.2·W-9 | `test_spec6_2_tabs_order_open_upcoming_done_all` | 통과 (CI) | 탭 4개, 순서 OPEN, 다가오는 일, DONE, 전체. 두 번째 탭의 `data-status="UPCOMING"` |
| 6.2·W-8 | `test_spec6_2_overdue_class_on_open_rows_with_past_due_in_every_tab` | 통과 (CI) | AC10-1 데이터 → OPEN·다가오는 일·전체 탭 모두 `#todo-list li.todo.overdue`는 12-12 줄 하나. 오늘 마감·미래·기한 없음 줄은 아님. DONE 줄은 기한 12-13이라 이 테스트는 DONE 줄 표시 여부를 판단하지 않음(아래 3장 spec 질문) |
| 6.3·W-4 | `test_spec12_w4_done_occurrence_still_shows_repeat_label` | 통과 (CI) | 완료한 반복 회차 → DONE 탭 줄(`data-status="DONE"`)에 "반복 · 매주 월·목" |
| 6.3 | `test_spec6_3_clearing_due_of_repeat_todo_shows_invalid_request_without_patch` | 통과 (CI) | 반복 할 일 고치기 폼에서 기한을 비우고 저장 → `#todo-notice`에 `INVALID_REQUEST` 문구, `PATCH /v1/todos/{id}` 요청 0개, 저장값(기한 12-14, 규칙) 그대로 |
| 6.3·W-6 | `test_spec6_3_w6_due_not_matching_rule_shows_invalid_request` | 통과 (CI) | 반복 할 일 기한을 화요일(12-15)로 저장 → 서버 400, `#todo-notice`에 기존 `INVALID_REQUEST` 문구, 저장값 그대로 |
| 6.4 | `test_spec6_4_todo_not_found_refreshes_summary` | 통과 (CI) | API로 지운 할 일을 화면에서 고치기 → `TODO_NOT_FOUND` 문구, 줄 사라짐, 요약 0 / 1 / 1 → 0 / 0 / 1 |
| 6.4 | `test_spec6_4_overdue_row_uses_briefing_today_at_kst_boundary` | 통과 (CI) | 시계 `2026-12-13T15:30:00Z`(KST 12-14 00:30) → 기한 12-13 줄만 `overdue`, 요약 1 / 1 / 0. 브라우저의 실제 시계·시간대가 아니라 브리핑 `today`를 쓰는지 확인 |
| 6.4 | `test_spec6_4_summary_load_failure_shows_code_text_in_todo_notice` | 통과 (CI) | `GET /v1/todos/briefing`을 가로채 500 `INTERNAL_ERROR` → `#todo-notice`에 "문제가 생겼어요. 잠시 뒤 다시 시도해 주세요.", `#notice`는 숨김(KAN-25 R-7) |

## 3. 결함과 질문

- 코드 결함: 없음 (CI `ui` 20개 통과).
- spec 질문 1건(G4 조건에는 열린 질문으로 남지 않게, 리뷰에서 한 줄로 정하면 된다):
  1. **기한이 지난 DONE 줄의 `overdue` 표시.** spec 6.2는 "기한이 오늘보다 이르면 줄에 `class="overdue"`(모든 탭 공통)", W-8은 "기한이 지난 줄에 `overdue` 강조(모든 탭)"라 글자 그대로 읽으면 DONE·전체 탭의 끝낸 줄도 표시한다. 반면 3.1·POL-30의 "기한 지남"은 OPEN만 대상이고, PR #24 본문은 요약과 맞추려고 OPEN 줄에만 적용했다고 밝혔다. QA는 OPEN만으로 읽는 쪽이 3.1의 용어 정의와 맞아 결함으로 보지 않았고, DONE 줄에 대한 기대값은 테스트에 넣지 않았다(실패하는 테스트를 쓰지 않음). Spec이 6.2에 "OPEN 할 일만" 한 줄을 더하면 끝난다.
- 하네스 요청: 없음. 아래는 막히지 않은 참고 사항이다(G4 조건 아님).
  1. 로컬에 브라우저가 없어 화면 테스트를 실행하지 못했다. 테스트는 문서의 선택자·문구만으로 썼고, CI `ui`에서 처음 실행된다. CI에서 실패하면 원인을 코드 결함 / 문서 문제 / 테스트 결함으로 다시 분류한다.
  2. 요약 칸의 `alert`은 class 이름에 `alert` 단어가 있는지로, `overdue`도 같은 방식으로 본다(다른 class가 함께 있어도 통과).
  3. AC13-3 "반복 규칙을 고치는 칸은 없다"는 spec 10장 문장("`input`은 제목·기한 두 개")에 더해 `select`·`textarea`가 없는지도 본다(POL-36 "화면에서 만들거나 고치지 않는다").
  4. 요약 위치(6.1 "탭 위")는 요약 영역 아래쪽이 다가오는 일 탭 위쪽보다 위인지 화면 좌표로 본다.

## 4. 남은 위험

- 화면 테스트 결과가 CI에만 있다. CI 결과가 나오기 전까지 AC13-1 ~ AC13-5 통과를 주장하지 않는다.
- AC13-4의 비서 답변은 FakeLlm 각본으로 고정했다. 실제 모델이 반복 회차를 완료하는 도구 호출을 고르는지는 키가 필요한 실제 API 테스트 범위다.
- 요약 조회 실패는 500만 재현했다. 401(기존 규칙)과 네트워크 오류는 확인하지 않았다.
- 탭 바꾸기 때 요약을 다시 읽지 않는 것(6.4 "탭 바꾸기(목록만)")은 화면 결과로 구분되지 않아 테스트하지 않았다.

## 5. 실행 명령과 숫자

- `uv run python -c "import ast,sys; ast.parse(open(sys.argv[1]).read())" tests/ui/test_ac13_screen.py` → 통과
- `uv run ruff check tests/ui && uv run ruff format --check tests/ui` → 통과
- `uv run pytest --collect-only -q -m ui tests/ui/test_ac13_screen.py` → 20 tests collected
- `uv run pytest -q -m ui tests/ui/test_ac13_screen.py` → 로컬 실행 불가(브라우저 없음). **CI `ui` 확인 대기**
