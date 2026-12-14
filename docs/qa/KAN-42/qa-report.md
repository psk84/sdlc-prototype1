# KAN-42 spec QA 보고서 (스프린트 4)

기준: spec `docs/specs/KAN-42/spec.md`(G2 승인 11:31). 이 spec의 Dev PR(KAN-39, 활동 기록 API, 화면 PR)을 PR마다 절로 더한다.

## PR 2/6 KAN-39 R-14 (PR #29)

### 1. 결론

**결함 0.** spec 8장은 R-14를 Dev가 쓰는 화면 테스트 `tests/ui/test_kan39_todo_race.py`(CI만)로 매핑한다. QA는 그 테스트가 변경을 실제로 잡는지와 다른 화면 동작이 그대로인지를 CI로 확인했다. 로컬에는 브라우저가 없어 화면 테스트를 돌리지 못했다(qa 0.1.1 CI 판정).

### 2. 확인

| 항목 | 결과 | 근거 |
| --- | --- | --- |
| 테스트가 버그를 재현하나 | 맞음 | 테스트만 넣은 커밋 `55967f8`에서 CI `ui`가 이 테스트 하나만 실패(늦게 온 첫 응답이 목록을 1개로 덮음, 마지막 확인 줄). 84개는 통과 |
| 고친 뒤 통과하나 | 맞음 | 커밋 `6083a54`에서 CI `ui` 85 passed |
| spec 6장 시나리오와 같나 | 맞음 | 같은 탭(OPEN) 요청 두 개를 붙잡고, 그 사이 할 일을 더해 두 응답 내용을 다르게 하고, 두 번째를 먼저·첫 번째를 나중에 놓는다 |
| 사용자 바꾸기에서 순번 올리기 | 코드 확인 | `clearScreen`에서 `todoSeq += 1`. 사용자 바꾸기 경쟁은 기존 `generation` 확인이 먼저 막아 따로 테스트하지 않음 |
| 단위·API·인수 | 통과 | CI `test` 성공 |

### 3. 남은 위험

- 늦은 응답을 버렸는지 확인하려고 `fulfill` 뒤 300ms를 기다린다. CI가 아주 느리면 확인이 너무 이를 수 있으나, 이때 실패가 아니라 통과 쪽으로 흔들린다(버그를 놓칠 수 있음). 테스트만 넣은 커밋에서 실패가 재현돼 지금 대기 시간으로 충분했다.

### 4. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/29 |
| CI (고친 커밋 `6083a54`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49203927145 (`test`, `ui`, `allure-report` success) |
| Allure | 위 실행의 artifact `allure-report`, R-14는 story `R-14`·KAN-39 링크(KAN-38 리뷰 R-2 매핑) |

## PR 4/6 KAN-44 PR #31 (활동 기록 조회 API)

기준: 기획서 S14 `AC14-5`, S15 `AC15-1`·`AC15-2`·`AC15-3`·`AC15-5`, 정책서 POL-38·POL-40·POL-41·POL-44, spec 3장(3.1 메시지 종류, 3.2 `ActivityOut`, 3.3 `outcome`), 4장(`GET /v1/activities`), 8장 매핑, 9장 W-1~W-6. 대상 커밋 `8312f7f`(브랜치 `agent/dev-KAN-42-1`).

QA는 애플리케이션 코드(`app/**`)와 Dev의 단위·API 테스트를 읽지 않았다. 공개 HTTP API, `tests/conftest.py` 픽스처, CLAUDE.md 7장 "가짜 어댑터 사용법"(활동 기록 넣기 `ActivityRecordRow`, 할 일 직접 넣기, 승인 요청 만들기·결정, FixedClock), 기존 인수 도우미(`helpers.py`, `approval_helpers.py`, `test_h_activity_records.py`의 기록 넣기 칼럼)만 썼다.

### 1. 결론

**AC 5/5 통과, 결함 0, spec 질문 0, 하네스 요청 0.** `AC15-4`(화면)는 spec 8장대로 마지막 화면 PR의 `tests/ui/test_ac15_activity_view.py`에서 본다.

### 2. AC별 결과

| AC | 테스트 (`tests/acceptance/`) | 결과 | 비고 |
| --- | --- | --- | --- |
| `AC14-5` | `test_ac14_message_kind.py::test_ac14_5_messages_api_tells_user_assistant_and_notice_apart` | 통과 | 사용자 메시지·비서 답변·승인 결정("한 번 허용") 알림. `GET …/messages`에서 `role`/`ai_generated`가 user/false, assistant/true, notice/false |
| `AC14-5` | `…::test_ac14_5_post_and_decision_responses_use_same_kind_fields` | 통과 | spec 3.1 "같은 모양": `POST …/messages`의 `user_message`·`assistant_message`, 결정("거부") 응답의 `notice_message`가 같은 칸, 조회 값과 같음 |
| `AC15-1` | `test_ac15_activities.py::test_ac15_1_returns_only_my_records_newest_first_default_20_with_six_fields` | 통과 | alice 25개(저장소 22 + 대화 도구 3: 추가·목록·삭제), bob 3개. 20개, (`attempted_at`, `id`) 내림차순, bob 없음, `next_cursor` 있음. 칸은 spec 3.2의 9개와 정확히 같고 내부 칸(`state`, `request_id`, `seq`, `target_todo_id`) 없음. 삭제는 IRREVERSIBLE/ASK/"보고서"/`APPROVAL_PENDING`. `outcome` 표 줄 `REFUSED`·`CANCELLED`·`TARGET_MISSING`·`FAILED`·`DONE` 확인 |
| `AC15-1` | `…::test_ac15_1_user_without_records_gets_empty_list` | 통과 | 기록 없는 사용자: `items` 빈 목록, `next_cursor` null |
| `AC15-2` | `…::test_ac15_2_next_page_continues_without_overlap_or_gap_in_same_order` | 통과 | 25개(세 개씩 같은 시각, 20번째 경계가 같은 시각 묶음 안). 첫 쪽 뒤 새 기록 1개 추가 → 다음 쪽 5개, 겹침·빠짐 없음, 새 기록은 끼지 않음, 끝 `next_cursor` null. `limit=100` → 26개 |
| `AC15-2` | `…::test_ac15_2_limit_100_returns_at_most_100_then_continues` | 통과 | 105개: `limit=100` 100개 → 이어서 5개. `limit=101` 400 `INVALID_REQUEST` |
| `AC15-3` | `…::test_ac15_3_other_users_records_are_not_visible` | 통과 | bob 기록(저장소 + 대화 도구). 기록 없는 alice는 빈 목록, 기록이 생겨도 자기 것만. bob은 자기 기록만 |
| `AC15-3` | `…::test_ac15_3_imitating_other_users_cursor_shows_only_my_records` | 통과 | alice가 bob의 `next_cursor`를 넣으면 bob 기록 없이, 커서 위치보다 오래된 alice 기록만(spec 4장 범위) |
| `AC15-5` | `…::test_ac15_5_query_works_after_daily_limit_and_does_not_change_it` | 통과 | 오늘 메시지 100개 뒤 101번째 429 → 조회 2번 200(기록 보임) → 전송은 여전히 429 `DAILY_LIMIT_EXCEEDED` |
| `AC15-5` | `…::test_ac15_5_query_does_not_consume_daily_limit` | 통과 | 99개 뒤 조회 2번 → 100번째 201, 101번째 429(조회가 한도를 쓰지 않음) |

`AC15-5` 준비: spec 8장은 "저장소로 넣음"이지만, CLAUDE.md 7장에 메시지를 저장소로 넣는 방법이 없어 공개 API로 100개를 보냈다(기존 `test_ac5_limits.py`와 같은 방식). 판정에는 차이가 없다.

### 3. 결함·질문·하네스 요청

| 종류 | 내용 |
| --- | --- |
| 구현 결함 (QD) | 없음 |
| spec 질문 (QQ) | 없음 |
| 하네스 요청 | 없음. 참고: 활동 기록 넣기의 칼럼 목록이 CLAUDE.md 7장에는 `ActivityRecordRow(..., attempted_at=...)`로만 적혀 있어 KAN-23 QA 도우미(`test_h_activity_records.py` `insert_record`)에서 칼럼을 가져왔다. 표에 칼럼 목록이나 예시 파일을 적어 두면 다음 QA가 덜 찾는다(리뷰에서 판단) |

### 4. 범위 밖, 남은 위험

- W-1(90일 넘은 기록 조회에서 빼기), 커서 형식 오류 400, 승인 만료·허용·거부 표시는 spec 8장대로 Dev의 단위·API 테스트로 매핑돼 인수 테스트를 따로 쓰지 않았다(`limit=101`만 AC15-2 경계로 확인).
- 시간 정렬 비교는 FixedClock 시각과 저장소에 넣은 시각으로 했다. 운영 PostgreSQL에서의 같은 시각·`id` 정렬은 로컬 SQLite로만 확인했다.

### 5. 실행 명령과 숫자

- `uv run pytest -q`: **761 passed, 1 skipped**(실제 API 키 필요), 86 deselected(`ui`·`perf`). 이 PR에서 인수 테스트 10개 추가(`AC14-5` 2, `AC15` 8).
- `uv run ruff check . && uv run ruff format --check .`: 통과.

### 6. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/31 |
| CI (Dev head `8312f7f`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49212066591 (`test`, `ui`, `allure-report` success), image-build https://github.com/psk84/sdlc-prototype1/actions/runs/49212066623 (`build` success) |
| CI (QA 커밋) | push 뒤 같은 PR의 Checks 탭. 결과는 오케스트레이터가 G4 판단 때 확인 |
| Allure | 위 실행의 artifact `allure-report`. `test_ac14_5_`는 story `AC14-5`·KAN-43, `test_ac15_N_`는 story `AC15-N`·KAN-44(`tests/allure_support.py` `JIRA_KEYS`) |
