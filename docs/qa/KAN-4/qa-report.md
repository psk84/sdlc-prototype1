# QA 보고서 — KAN-4 AI 비서 MVP

작성: QA Agent · 2026-12-12 · 대상: PR #1 (`agent/dev-KAN-4`) · 기준: `docs/specs/KAN-4/spec.md` 10장, `docs/planning/01-requirements.md` AC · skill: qa 0.1.0

## 결론

수용 기준 22개(AC1-1~AC5-4, AC4-1~3 따로)가 모두 통과했다. 코드 결함은 없다. spec 질문 5개와 하네스 요청 1개를 Review·다음 사이클로 넘긴다.

## 독립성

QA는 spec, 기획서, README, CLAUDE.md와 테스트 하네스(`tests/conftest.py`, `app/adapters/outbound/llm/fake.py`, `app/adapters/outbound/clock.py`, `app/application/ports.py`)만 읽었다. 그 밖의 `app/` 코드와 Dev의 `tests/api`, `tests/unit`은 읽지 않았다. 기대값은 문서에서 정했다.

## AC별 결과

| AC | 테스트 (`tests/acceptance/`) | 결과 | 비고 |
| --- | --- | --- | --- |
| AC1-1 | test_ac1_1_create_without_title_defaults_to_new_conversation | 통과 | 제목 "새 대화", last_message_at = created_at |
| AC1-2 | test_ac1_2_title_of_101_chars_is_invalid_request | 통과 | 100자 경계 포함, 저장 0건 |
| AC1-3 | test_ac1_3_list_shows_only_own_conversations_by_last_message_desc | 통과 | 마지막 메시지 시각 순, 다른 사용자 제외, 페이지 |
| AC1-4 | test_ac1_4_every_v1_route_without_user_header_is_unauthorized | 통과 | `/v1` 5개 경로, 형식 오류 5종 |
| AC2-1 | test_ac2_1_send_message_returns_reply_and_history_in_order | 통과 | |
| AC2-2 | test_ac2_2_blank_or_4001_char_message_is_invalid_and_not_saved | 통과 | 저장 0건, LLM 미호출 |
| AC2-3 | test_ac2_3_context_is_last_20_messages | 통과 | 19개 + 새 메시지, 순서까지 |
| AC2-4 | test_ac2_4_other_users_conversation_is_not_found | 통과 | 전송·조회 모두 404 |
| AC2-5 | test_ac2_5_history_has_no_system_role_or_system_prompt | 통과 | |
| AC3-1 | test_ac3_1_add_todo_tool_creates_open_todo_with_due_date | 통과 | 한국 시간 날짜가 비서 지시문에 들어감 |
| AC3-2 | test_ac3_2_list_todos_tool_returns_open_items_and_reply_is_saved | 통과 | |
| AC3-3 | test_ac3_3_complete_todo_twice_stays_done_without_error | 통과 | completed_at 불변(POL-14) |
| AC3-4 | test_ac3_4_complete_other_users_todo_is_not_found_and_unchanged | 통과 | |
| AC3-5 | test_ac3_5_add_todo_with_201_char_title_is_rejected | 통과 | 200자 경계, INVALID_TITLE, INVALID_DUE_DATE 포함 |
| AC4-1 | test_ac4_1_list_without_status_returns_all_three | 통과 | |
| AC4-2 | test_ac4_2_filter_by_open_returns_two | 통과 | 잘못된 status는 400 |
| AC4-3 | test_ac4_3_other_users_todos_are_not_visible | 통과 | |
| AC5-1 | test_ac5_1_101st_message_today_is_rejected_and_not_saved | 통과 | 두 대화 합계, 다른 사용자 영향 없음 |
| AC5-2 | test_ac5_2_after_kst_midnight_user_can_send_again | 통과 | 23:59:59 KST 429, 00:00 KST 201 |
| AC5-3 | test_ac5_3_llm_timeout_returns_503_and_saves_nothing 외 | 통과 | 도구 실행 뒤 실패도 롤백, 실패는 사용량에 안 셈 |
| AC5-4 | test_ac5_4_logs_never_contain_message_content_or_todo_titles | 통과 | DEBUG 로그 전체 수집 |

## 결함

없음. 첫 실행 실패 5건은 테스트 결함이었다(도구 실패 결과 전체를 그대로 비교해서, Dev가 더한 `message` 필드에 걸림). spec은 `error` 코드만 정하므로 코드만 비교하도록 고쳤다.

## spec 질문 (Review와 다음 spec 갱신 때 정리)

1. 도구 실패 결과에 `message` 필드가 붙는다. spec 6장에 적거나 "추가 필드 허용"을 적는다.
2. "도구 왕복 최대 5회"가 도구 실행 5회인지 LLM 호출 5회인지 모호하다. 확실한 초과(10회)만 테스트했다.
3. POL-17 "대화 내용"에 대화 제목이 들어가는지 정해지지 않았다.
4. 저장되는 메시지가 strip된 값인지, 빈 문자열 제목 `""`이 400인지 "새 대화"인지 정해지지 않았다.
5. `docs/planning/` 두 문서 머리말이 아직 "G1 검토 대기"다(실제로는 G1 확정).

## 하네스 요청

여러 도구 왕복에 걸친 총 30초 마감은 지금 하네스로 재현할 수 없다(FakeStep 지연이 실제로 sleep). 가상 시간 단계나 주입 가능한 단조 시계를 하네스에 공개해 달라. 지금은 호출 하나가 마감을 넘는 경우와 넘겨받은 타임아웃이 30초 이하인지만 확인했다.

## 남은 위험

"비서가 ~라고 답한다"는 실제 LLM 답변에 달려 있다. 인수 테스트는 올바른 도구 결과가 LLM에 전달되고 답변이 저장되는지까지 확인한다. 실제 모델 확인은 키가 있을 때 도는 선택 테스트와 수동 확인 몫이다.

## 숫자

| 항목 | 결과 |
| --- | --- |
| 인수 테스트 `uv run pytest tests/acceptance` | 50 통과, 0 실패 (skip·xfail 없음) |
| 전체 `uv run pytest --cov=app` | 125 통과, 1 건너뜀(키가 있을 때만 도는 실제 API 테스트), 커버리지 99% |
| `ruff check .`, `ruff format --check .` | 통과 |
