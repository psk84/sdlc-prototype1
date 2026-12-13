작성: QA Agent · 2026-12-13 · 대상: PR #20 (`agent/dev-KAN-28-1`, PR 1/3) · Jira: KAN-28 (S10 KAN-29, S11 KAN-30) · 기준: spec `docs/specs/KAN-28/spec.md` 3·4·5·8·9·10·12장(10장 표의 PR 1 행 = AC10-1 ~ AC11-5), 정책서 POL-12·POL-16·POL-29~POL-32, 기획서 `docs/planning/01-requirements.md`(S10·S11 AC)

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
