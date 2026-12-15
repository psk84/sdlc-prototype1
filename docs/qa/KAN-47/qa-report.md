# KAN-47 QA 보고서 (스프린트 5, 기능 트랙: 해볼 만한 일 제안)

기준: spec `docs/specs/KAN-47/spec.md`(KAN-47·KAN-49 공통 spec, G2 승인)의 5.4·5.5, 7장(7.1부터 7.4까지), 10장(날짜 넘김), 12장(로그), 13장, 14장 `AC19` 행, 16장 W-14·W-15, 기획서 S19 `AC19-1`·`AC19-2`·`AC19-4`, 정책서 POL-53. KAN-47의 Dev PR을 PR마다 절로 더한다.

## PR 4 KAN-47 PR #45 (해볼 만한 일 API, 서버)

대상 브랜치 `agent/dev-KAN-47-1`, Dev 마지막 커밋 `7c0b4bc`(main `0e05d73` 위, CI 통과 확인 뒤 시작). QA 작업 트리는 Dev 작업 트리와 따로 만들었다(분리된 HEAD에서 작업, 같은 브랜치로 push).

이 PR이 맡는 AC(PR 본문 "QA에 넘길 것", spec 15장 표): `AC19-1`, `AC19-2`, `AC19-4`. `AC19-3`(화면 카드, 누르면 입력창)은 KAN-48 PR 6b 몫이라 이 절 밖이다.

QA는 애플리케이션 코드(`app/**`)와 Dev의 단위·API 테스트(`tests/unit/test_ideas.py`, `tests/api/test_ideas_api.py`)를 읽지 않았다(변이 검사 대상 PR이 아님). 쓴 것: spec, 기획서·정책서, PR 본문, CLAUDE.md "가짜 어댑터 사용법" 표, `tests/conftest.py`, `tests/acceptance/helpers.py`. 문장 표는 PR 본문이 알려 준 `IDEAS`를 import하지 않고 spec 7.4 글자를 테스트에 그대로 옮겨 비교했다. 공개 이름은 CLAUDE.md에 적힌 것(`todo_service.add(..., remind_at=)`, `todo_service.complete`, `uow.todos.get/save`, `ReminderState`, `Settings(daily_message_limit=)`)만 썼다.

### 1. 결론

**이 PR이 맡는 AC 3개 모두 통과. 코드 결함 0, spec 질문 0, 하네스 요청 0.** 인수 테스트 42개(`tests/acceptance/test_ac19_ideas.py`), 모두 API 키 없이 돈다. 건너뛰기·xfail 없음.

### 2. AC별 결과

| AC | 테스트 | 결과 | 비고 |
| --- | --- | --- | --- |
| `AC19-1` | `test_ac19_1_spec_mapping_overdue_and_no_due` | 통과 | spec 14장 행 그대로: `OPEN` 기한 12-10 1개, 기한 없음 1개 → `[overdue, remind, set_due]`, 문장 7.4 그대로 |
| `AC19-1` | `test_ac19_1_response_is_items_of_exactly_three_with_table_sentences`, `..._requires_user_id`, `..._unknown_query_is_ignored` | 통과 | 5.4 응답 모양(`items`만, 항목 칸 `id`·`title`·`prompt`), 5.5 사용자 ID 없음 401 `UNAUTHORIZED`, 모르는 질의 무시 |
| `AC19-1` | `test_ac19_1_overdue_always_first_and_three_items` (6경우) | 통과 | 기한 지남이 있는 조합마다 첫째 `overdue`, 7.2 순위·채움(`[add_todo, add_repeat]`) 그대로, 언제나 3개 |
| `AC19-1` | `test_ac19_1_without_overdue_follows_rank_table` (7경우) | 통과 | 7.2 "예" 둘째(오늘 마감 1개, 알림 1개 → `[today, review, add_todo]`) 포함, 기한 지남이 없으면 `overdue` 없음 |
| `AC19-1` | `test_ac19_1_date_boundaries_of_7_1` (5경우) | 통과 | 7.1 경계: 어제는 지남, 오늘은 `today`(지남·곧 아님), 내일·6일 뒤는 `soon`, 7일 뒤는 아님 |
| `AC19-1` | `..._today_is_kst_date_and_rolls_over`, `..._tomorrow_becomes_today_after_kst_midnight` | 통과 | 10장: `2026-12-12T15:30Z`(KST 12-13)에서 오늘 마감이 지남으로, KST 자정(14:59Z → 15:00Z)에 내일이 오늘로 |
| `AC19-1` | `..._done_todos_are_not_counted`, `..._completing_overdue_todo_removes_overdue`, `..._deleted_overdue_todo_is_not_counted` | 통과 | 7.1 `OPEN`만 본다. 완료·삭제(`DELETE /v1/todos/{id}`) 뒤 `overdue` 빠짐 |
| `AC19-1` | `..._only_scheduled_reminder_counts`, `..._turning_reminder_off_via_api_brings_remind_back` | 통과 | 7.1 `scheduled`는 `SCHEDULED`만(`SENT`뿐이면 `remind` 나옴), `PATCH remind_at: null` 뒤 `remind` 돌아옴 |
| `AC19-1` | `..._other_users_todos_are_not_seen`, `..._same_state_same_date_gives_same_result`, `..._many_overdue_todos_still_three_items` | 통과 | 사용자 분리, 7.2 결정적(같은 날 다른 시각에도 같음), 할 일 많아도 3개 |
| `AC19-2` | `test_ac19_2_no_todos_gives_starter_bundle`, `..._only_done_todo_gives_starter_bundle` | 통과 | spec 14장 두 준비(할 일 없음 / `DONE`만 1개) 모두 `[add_todo, add_repeat, first_reminder]`, 문장 7.4 그대로(W-14) |
| `AC19-2` | `..._only_done_todos_with_reminder_gives_starter_bundle`, `..._all_todos_deleted_gives_starter_bundle`, `..._starter_bundle_titles_match_requirement` | 통과 | 알림 있던 할 일을 모두 완료해도, 모두 지워도 시작 묶음. 제목이 기획서 문장(할 일 추가, 반복 할 일 만들기, 알림 정하기)과 맞음 |
| `AC19-4` | `test_ac19_4_ideas_work_when_daily_limit_is_used_up` | 통과 | 한도를 다 쓴 사용자(429 확인), `OPEN` 할 일 "비밀 프로젝트 칠" → `GET /v1/ideas` 2번 200·같은 결과, 다음 전송 여전히 429, LLM 호출 수 그대로, 제목 없음, 모든 문장이 7.4 표 안 |
| `AC19-4` | `test_ac19_4_ideas_do_not_use_up_daily_limit` | 통과 | 7.3: 한도 2에서 1개 보낸 뒤 5번 조회해도 둘째 전송 201, 셋째 429(남은 한도 그대로) |
| `AC19-4` | `..._no_todo_title_date_or_count_in_any_sentence` | 통과 | POL-53·7.4: 모든 조건이 참인 상태와 다른 사용자 상태에서 제목·날짜(`2026`, `12-`, `12월`)·개수가 문장에 없음 |
| `AC19-4` | `..._ideas_change_no_todos_messages_or_activities`, `..._logs_have_no_todo_title` | 통과 | 7.3: 조회 3번 전후 `GET /v1/todos`·대화 목록·메시지·`GET /v1/activities` 같음, LLM 호출 없음. 12장: 로그에 제목 없음, 요청 로그에 경로 `/v1/ideas` |

`AC19-4` 준비는 spec 14장의 "오늘 메시지 100개" 대신 PR 본문 "QA에 넘길 것"대로 `Settings(..., daily_message_limit=2)`로 한도를 줄여 같은 상태(한도 다 씀)를 만들었다. 기획서 문장("하루 한도를 다 쓴 사용자")과 같은 조건이다.

### 3. 이 PR 밖 (결함 아님)

| 항목 | 어디서 |
| --- | --- |
| `AC19-3` 빈 대화 화면의 카드 3개, 누르면 입력창 채움·전송 없음 | KAN-48 PR 6b (`tests/ui/test_ac19_ideas_screen.py`, CI `ui`) |

### 4. 결함·질문·하네스 요청

- 코드 결함: 없음.
- spec 질문: 없음.
- 하네스 요청: 없음. CLAUDE.md "해볼 만한 일 준비 (KAN-47)" 행과 PR 본문만으로 모든 상태를 만들었다. `SENT` 알림은 PR 3b 전이라 CLAUDE.md "알림 있는 할 일 직접 넣기"대로 저장소로 만들었다(`reminder_fired_at`도 함께, 3.1).

### 5. 남은 위험

- 화면 카드(`AC19-3`)는 KAN-48 PR 6b에서 확인한다. 화면이 7.4 문장을 그대로 입력창에 채우는지는 그 PR의 몫이다.
- `AC19-4`는 한도 100 대신 2로 확인했다. 한도 값만 다르고 셈 규칙은 같다(KAN-4 `AC5` 인수 테스트가 100 경계를 이미 본다).

### 6. 실행 명령과 숫자

| 명령 | 결과 |
| --- | --- |
| `uv run pytest tests/acceptance/test_ac19_ideas.py` | 42개 통과 (`AC19-1` 32, `AC19-2` 5, `AC19-4` 5) |
| `uv run pytest -m "not ui and not perf"` (CI 명령, QA 커밋 포함) | 1473개 통과, 3개 건너뜀(live, 기존). Dev 1431개 + QA 42개 |
| `uv run ruff check .`, `uv run ruff format --check .` | 통과 |
| `-m ui` | 이 PR은 화면 변경 없음. CI `ui` 결과로 확인 |

### 7. CI 실행·리포트 링크

| 커밋 | CI | 리포트 |
| --- | --- | --- |
| Dev `7c0b4bc` | 통과(리드 확인) | Actions 산출물 `allure-report` |
| QA `038b826` (인수 테스트·보고서) | `build`·`test`·`ui`·`allure-report` 통과. https://github.com/psk84/sdlc-prototype1/actions/runs/49417569914 (test·ui·allure-report), https://github.com/psk84/sdlc-prototype1/actions/runs/49417569900 (build) | 그 실행의 산출물 `allure-report` (`QA 인수` 층, feature `AC19-n`, Jira KAN-47) |
| QA 이 줄을 더한 커밋 (보고서만) | 이 커밋의 CI는 PR 화면 확인 | 같음 |
