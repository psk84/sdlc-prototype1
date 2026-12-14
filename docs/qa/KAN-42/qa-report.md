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

## PR 6/6 화면 (PR #33)

기준: 기획서 S14 `AC14-1`~`AC14-4`, S15 `AC15-4`, S16 `AC16-10`과 `AC16-2`·`AC16-3`·`AC16-4`·`AC16-5`·`AC16-9`의 "화면에서" 결정, 정책서 POL-40~44와 8장 화면 문구, spec KAN-42 5장(5.1~5.5)·8장·9장(W-3~W-6), spec KAN-36 4.7(알림 문구)·5장·SQ-4. 대상: Dev head `de7c0e1`(브랜치 `agent/dev-KAN-42-2`, 스프린트 4의 6번째이자 마지막 PR). KAN-36 쪽 화면(승인 영역·알림 표시)도 이 절에서 다루고 `docs/qa/KAN-36/qa-report.md`에는 가리키는 짧은 절만 둔다.

QA는 애플리케이션 코드(`app/**`, 화면 HTML·JS·CSS)와 Dev의 화면 테스트(`tests/ui/test_ac14_*`·`test_ac15_*`·`test_ac16_*`)를 읽지 않았다. 선택자는 spec 5.5 표와 PR #33 본문 "QA용 선택자 목록"에 적힌 것(`.message-text`, `.activity-what`·`.activity-detail`, `.approval-what`·`.approval-time`, `#approval-notice` 포함)과 버튼 접근성 이름만 썼다. 준비 데이터는 공개 API, FakeLlm 각본(`FakeStep(wait=Event)` 포함), CLAUDE.md 7장 하네스(`tests/ui/kan42_helpers.py`의 준비 함수 `ask_delete`·`seed_todo`·`send_via_api`·`seed_activities`·`pending_approvals`·`decide_via_api`)로 만들었다. 기대 문구는 QA가 문서에서 따로 옮겨 `tests/ui/qa_kan42_helpers.py`에 두었다. 로컬에 브라우저가 없어(설치하지 않음) 화면 테스트는 CI `ui` 작업으로 판정했다(I-20).

### 1. 결론

**AC 7/7 통과(화면 쪽 `AC14-1`~`AC14-4`, `AC15-4`, `AC16-10`, 그리고 `AC16-2`·`3`·`4`·`5`·`9`의 화면 결정), 결함 0, spec 질문 0, 하네스 요청 0.** 새 화면 인수 테스트 26개. 처음 실행에서 실패한 2개는 모두 QA 테스트 결함(문구 기대를 너무 좁게 잡음, 숨겨진 요소를 "없음"으로 봄)이라 QA가 고쳤고, 고친 커밋에서 CI `ui` 147개 모두 통과.

### 2. AC별 결과

| AC | 테스트 (`tests/ui/`) | 결과 | 비고 |
| --- | --- | --- | --- |
| `AC14-1` | `test_qa_ac14_notice.py::test_ac14_1_id_screen_shows_notice_and_guide_opener_together` | 통과 | ID 입력 대화 상자 안에 `[data-testid=ai-notice-intro]`("답변은 AI가 만들어요" 포함)와 "이용 안내"(`#open-guide-from-intro`). 눌러서 이용 안내 5부분이 열리고, "이용 안내 닫기" 뒤 ID 입력으로 돌아와 시작할 수 있음 |
| `AC14-2` | `…::test_ac14_2_notice_stays_in_every_view` | 통과 | 대화 선택·메시지 전송·새 대화, 할 일 탭 4개(다가오는 일·DONE·전체·OPEN), 활동 기록 열기·닫기, 이용 안내 열기·Esc에서 매번 `[data-testid=ai-notice]`가 "답변은 AI가 만들어요"로 보이고 안에 버튼(닫기) 없음. 대화 상자가 열려 있어도 고지 가운데 점을 다른 요소가 덮지 않음(`elementFromPoint`, W-4) |
| `AC14-2` | `…::test_ac14_2_notice_comes_back_after_reload_and_user_change` | 통과 | 새로 고침, ID 바꾸기 뒤에도 같은 고지 |
| `AC14-3` | `…::test_ac14_3_assistant_reply_has_ai_badge_and_notice_looks_different` | 통과 | 저장된 대화(사용자·비서 답변·승인 결정 알림). 비서 답변에만 "AI 답변"(`[data-testid=ai-badge]`) 1개, 사용자 메시지 없음. 알림은 `.message.notice`, `data-role=notice`, "알림" 글자, 본문 `할 일 "보고서"을(를) 지웠어요.`(KAN-36 4.7), AI 답변 표시 없음, `assistant` 모양과 겹치지 않음 |
| `AC14-3` | `…::test_ac14_3_every_new_assistant_reply_gets_badge` | 통과 | 화면에서 보낸 두 번의 답 모두 표시 |
| `AC14-4` | `…::test_ac14_4_guide_shows_five_parts_with_numbers` | 통과 | `#guide-dialog section` 5개, `h3`가 차례로 AI가 하는 일 / AI가 하지 않는 일 / 저장하는 데이터 / 하루 한도 / 승인이 필요한 일. 대화·할 일·활동 기록·90일, 100, 대화에서 지우기·선택지 세 개·24시간이 각 부분에 있음. 닫기 버튼과 Esc 둘 다 닫음 |
| `AC15-4` | `test_qa_ac15_activity.py::test_ac15_4_shows_same_records_in_human_words` | 통과 | 대화 도구 기록 2개(할 일 추가, 할 일 지우기 승인 요청). 줄 `data-id` 순서가 `GET /v1/activities`와 같음(AC15-1과 같은 기록). "할 일 지우기 · 승인 대기" / "보고서 · 되돌릴 수 없음 · 2026-12-12 12:00", "할 일 추가 · 실행됨" / "우유 사기 · 쓰기 · 2026-12-12 12:00"(KST). 빈 목록 안내 숨김, 더 보기 숨김 |
| `AC15-4` | `…::test_ac15_4_empty_list_shows_guide_text` | 통과 | 기록 없음 → `[data-testid=activity-empty]` "아직 비서가 도구를 쓴 기록이 없어요." |
| `AC15-4` | `…::test_ac15_4_after_allow_once_shows_approved_outcome` | 통과 | 승인 대기 → 승인 영역 "한 번 허용" → 다시 열면(W-3) "할 일 지우기 · 승인으로 허용 · 실행됨", "할 일 지우기 · 승인 허용" |
| `AC15-4` | `…::test_ac15_4_after_deny_shows_denied_outcome` | 통과 | "거부" 뒤 "할 일 지우기 · 승인 거부" |
| `AC15-4` | `…::test_ac15_4_conversation_scope_shows_scope_prefix` | 통과 | "이 대화 동안 허용" 뒤 같은 대화의 다음 삭제 → "할 일 지우기 · 승인 범위로 허용 · 실행됨"(POL-43) |
| `AC15-4` | `…::test_ac15_4_more_button_continues_with_older_records` | 통과 | 기록 25개: 처음 20줄(최근 것부터, 넣은 순서의 역순), `#activity-more` → 25줄, 같은 순서 이어짐, 버튼 숨김 |
| `AC15-4` | `…::test_ac15_4_unknown_tool_name_and_html_title_shown_as_text` | 통과 | 표에 없는 도구 이름 그대로(W-6), 제목 `<b>굵게</b>`는 글자로(`b` 요소 없음), 다른 사용자 기록 안 보임 |
| `AC15-4` | `…::test_ac15_4_load_failure_shows_error_text_in_dialog` | 통과 | 조회 500 → `#activity-notice` "문제가 생겼어요. 잠시 뒤 다시 시도해 주세요." |
| `AC15-4` | `…::test_ac15_4_late_response_of_previous_user_is_not_shown` | 통과 | spec 8장 "활동 기록 늦은 응답"(I-21): alice 조회 응답을 붙잡고 bob으로 바꿈 → 대화 상자 닫힘(W-5), 늦게 온 alice 응답은 안 보이고, bob으로 열면 빈 목록 |
| `AC16-10` | `test_qa_ac16_approval.py::test_ac16_10_open_screen_shows_pending_request_outside_conversation` | 통과 | 화면을 열면 `#approval-area`가 메시지 목록 밖에 보이고 줄 1개(`data-id`가 승인 요청 id). 무엇을("할 일 지우기"), 어떤 할 일에("보고서"), 언제(요청 시각 "2026-12-12 12:00" KST). 버튼 3개 "한 번 허용", "이 대화 동안 허용", "거부"(POL-43) |
| `AC16-10` | `…::test_ac16_10_each_pending_request_has_its_own_row` | 통과 | 승인 요청 2개 → 줄 2개, 각자 버튼 3개 |
| `AC16-10` | `…::test_ac16_10_request_made_in_conversation_on_screen_appears_in_area` | 통과 | 화면 대화에서 "보고서 지워줘" → 비서 답 뒤 할 일은 남고 새로 고침 없이 승인 영역에 요청이 보임 |
| `AC16-10` | `…::test_ac16_10_late_list_of_previous_user_is_not_shown` | 통과 | alice 승인 목록 응답을 붙잡고 bob으로 바꾼 뒤 놓음 → bob 화면에 alice 요청 안 보임(I-21) |
| `AC16-2` (화면) | `…::test_ac16_2_allow_once_on_screen_deletes_and_shows_notice` | 통과 | 전체 흐름: 화면 대화에서 삭제 요청 → 승인 영역 줄 → "한 번 허용" → 줄 사라짐, 할 일 목록·API에서 할 일 없음, 열린 대화 끝에 알림 `할 일 "보고서"을(를) 지웠어요.`(`data-role=notice`, AI 답변 표시 없음, AI 표시는 비서 답 1개 그대로). 새로 고쳐도 알림 남음 |
| `AC16-2` (화면) | `…::test_ac16_2_notice_is_added_only_to_its_own_open_conversation` | 통과 | 다른 대화를 연 채 허용하면 그 대화에는 알림이 붙지 않고, 요청이 생긴 대화를 열면 알림이 있음(spec 5.3, KAN-36 SQ-4) |
| `AC16-3` (화면) | `…::test_ac16_3_deny_on_screen_keeps_todo_and_shows_notice` | 통과 | "거부" → 줄 사라짐, 할 일 남음, 알림 `할 일 "보고서" 지우기를 거부했어요.` |
| `AC16-4` (화면) | `…::test_ac16_4_allow_for_conversation_on_screen_skips_next_request` | 통과 | "이 대화 동안 허용" → 지워지고 알림, 같은 대화의 다음 삭제는 승인 영역 없이 바로 지워짐 |
| `AC16-5` (화면) | `…::test_ac16_5_expired_request_shows_text_and_refreshes_list` | 통과 | 24시간 1초 뒤 "한 번 허용" → `#approval-notice` "이미 처리했거나 시간이 지난 승인 요청이에요. 목록을 새로 고쳤어요.", 줄 사라짐, 할 일 남음 |
| `AC16-5` (화면) | `…::test_ac16_5_request_decided_elsewhere_shows_text_and_refreshes_list` | 통과 | 다른 탭(API)에서 먼저 거부한 요청을 화면에서 허용 → 같은 문구, 줄 사라짐, 할 일 남음 |
| `AC16-9` (화면) | `…::test_ac16_9_decide_while_answer_pending_shows_text_and_keeps_request` | 통과 | 화면에서 보낸 메시지를 LLM 단계에서 막아 둔 채("답하는 중…") "한 번 허용" → `#approval-notice` "앞 메시지에 답하는 중이에요. 답이 온 뒤 다시 보내 주세요.", 줄·할 일·승인 요청 그대로(W-4). 답이 온 뒤 다시 허용하면 지워지고 알림 |

### 3. 결함·질문·하네스 요청

| 종류 | 내용 |
| --- | --- |
| 구현 결함 (QD) | 없음 |
| spec 질문 (QQ) | 없음 |
| 하네스 요청 | 없음 |
| QA 테스트 결함 (고침) | ① `AC14-4` 승인 부분에 "지우기"를 기대했으나 문구는 "대화에서 할 일을 지우려면 승인이 필요해요." → 기획서 AC14-4 "대화에서의 삭제"에 맞춰 "대화"와 "지우"로 고침. ② `AC15-4` 기록이 있을 때 빈 목록 안내 요소 "개수 0"을 기대했으나 요소는 숨겨진 채 있음 → spec은 안내가 "보인다"만 정하므로 "숨김"으로 고침 |

참고(리뷰 판단): spec KAN-42 5.5는 "승인 영역 선택자는 … 같은 PR에서 이 표에 더한다"고 적었지만 이 PR은 spec 5.5 표를 고치지 않았다(선택자는 PR 본문과 CLAUDE.md 7장에 있음). QA는 PR 본문 선택자로 테스트했다. 승인 영역의 위치·빈 상태·"언제" 형식은 Dev 해석 1·2이고, QA는 "언제"에 요청 시각(KST)이 들어 있는지만 봤다.

### 4. 범위 밖, 남은 위험

- `APPROVAL_NOT_FOUND`(404)와 `LLM_UNAVAILABLE`(503) 화면 문구는 실제 서버로 만들 수 없어 QA 인수 테스트에 넣지 않았다(Dev 화면 테스트가 요청 가로채기로 본다). 409 두 종류는 실제 서버 흐름으로 확인했다.
- 승인 결정이 LLM을 다시 부르지 않는지는 화면에서 보지 않고 KAN-36 PR 1 인수 테스트(`AC16-2`)로 덮었다.
- "다른 모양"은 클래스·`data-role`·"알림" 글자·AI 답변 표시 유무로 봤고 색·정렬 같은 그림 모양은 보지 않았다.
- 화면 테스트는 CI 리눅스 chromium 한 가지로만 돈다.

### 5. 실행 명령과 숫자

- `uv run pytest -q`: **795 passed, 1 skipped**(실제 API 키 필요), 148 deselected(`ui`·`perf`). 이 PR의 QA는 비화면 테스트를 더하지 않았다.
- `uv run pytest -m ui --collect-only -q`: **147개**(Dev 121 + QA 26: `test_qa_ac14_notice.py` 6, `test_qa_ac15_activity.py` 9, `test_qa_ac16_approval.py` 11). 로컬은 import 확인만.
- `uv run ruff check . && uv run ruff format --check .`: 통과.
- CI `ui`(QA 고친 커밋 `f9538ea`): **147 passed**.

### 6. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/33 |
| CI (QA 첫 커밋 `ec7f07c`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49221971583 (`test` success, `ui` failure: QA 테스트 결함 2개, `allure-report` success), `build` success |
| CI (QA 고친 커밋 `f9538ea`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49222516432 (`test`, `ui` 147 passed, `allure-report` success), image-build https://github.com/psk84/sdlc-prototype1/actions/runs/49222516459 (`build` success) |
| CI (이 보고서 커밋) | 같은 PR의 Checks 탭. 테스트 코드 변경 없음 |
| Allure | 위 실행의 artifact `allure-report`(14일), PR 요약 댓글. `test_ac14_N_`는 story `AC14-N`·KAN-43, `test_ac15_4_`는 `AC15-4`·KAN-44, `test_ac16_N_`는 `AC16-N`·KAN-36(`tests/allure_support.py` `JIRA_KEYS`) |

### 7. G4 판정

G4 자동 조건: CI 통과(`ui` 포함, QA 커밋 `f9538ea`에서 `test`·`ui`·`allure-report`·`build` 모두 success), 모든 AC 통과(7/7), 열린 코드 결함 0, 열린 spec 질문·하네스 요청 0 → **G4 자동 통과.** 다음은 리뷰, 그 뒤 사람 G5(D-6 꺼짐).
