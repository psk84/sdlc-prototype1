작성: QA Agent · 2026-12-13 · 대상: PR #9 (`agent/dev-KAN-13-1`, KAN-13 Dev PR 1/2) · Jira: KAN-18(S7), KAN-19(S8), KAN-11(AC1-5) · 기준: spec `docs/specs/KAN-13/spec.md` 3~5장·8장, `docs/specs/KAN-4/spec.md` 4.1.1·8장 AC1-5 행, 기획서 S7·S8·AC1-5, 정책서 POL-13·16·24~27

## 1. 결론

이 PR 범위의 수용 기준 **12개 중 12개 통과**(AC7-1~AC7-5, AC8-1~AC8-6, KAN-11 AC1-5. AC7-5는 spec 매핑대로 Dev unit 테스트로 확인). 새 인수 테스트 38개(AC7 9, AC8 20, AC1-5·AC1-4 확장 9) 모두 통과. 코드 결함 0건, 문서 문제 0건, 테스트 결함 1건(QA가 고침). S9(AC9-1~AC9-6)는 PR 2 범위라 이번에 쓰지 않았다.

QA는 애플리케이션 코드(`app/`)와 Dev의 단위·API 테스트를 읽지 않았다. 기대값은 위 문서에서만 가져왔고, 하네스는 `tests/conftest.py`, `tests/acceptance/helpers.py`, CLAUDE.md "가짜 어댑터 사용법"만 썼다.

## 2. AC별 결과

| AC | 테스트 | 결과 | 비고 |
| --- | --- | --- | --- |
| AC7-1 | `test_ac7_assistant_edit_delete.py::test_ac7_1_update_todo_tool_changes_only_due_date` | 통과 | 기한 내일 → 각본 `update_todo{todo_id, due_date: 모레}`. 도구 결과 `todo.due_date` 모레, 저장값은 기한만 바뀌고 제목·상태·created_at 그대로, 답변 저장 |
| AC7-1 | `...::test_ac7_1_update_todo_tool_null_due_date_clears_it` | 통과 | spec 4.3·SQ-2: `due_date: null` → 기한 지움 |
| AC7-2 | `...::test_ac7_2_update_todo_tool_rejects_201_char_title` | 통과 | 결과 `TITLE_TOO_LONG`(+message), 할 일 그대로, 답변 저장 |
| AC7-2 | `...::test_ac7_2_update_todo_tool_without_changes_is_no_changes` | 통과 | `{todo_id}`만 → `NO_CHANGES`, 할 일 그대로 |
| AC7-2 | `...::test_ac7_2_update_todo_tool_invalid_title_and_due_date` | 통과 | spec 4.3 실패 코드: 공백 제목 `INVALID_TITLE`, `2026/12/14` `INVALID_DUE_DATE` |
| AC7-3 | `...::test_ac7_3_delete_todo_tool_removes_todo_and_returns_its_title` | 통과 | 결과 `deleted.title` = "견적서 보내기", 목록(모든 상태)에서 사라짐, 다른 할 일은 남음, 답변에 제목 |
| AC7-4 | `...::test_ac7_4_tools_on_other_users_todo_are_not_found_and_unchanged` | 통과 | B의 할 일 id로 `update_todo`·`delete_todo` → 둘 다 `TODO_NOT_FOUND`, B의 할 일 그대로 |
| AC7-4 | `...::test_ac7_4_tools_on_deleted_todo_are_not_found` | 통과 | 지운 id로 두 도구 → `TODO_NOT_FOUND`, 되살아나지 않음 |
| AC7-4 | `...::test_ac7_4_tools_on_unknown_todo_id_are_not_found` | 통과 | 없는 id |
| AC7-5 | `tests/unit/test_time_and_prompt.py::test_system_prompt_has_delete_rules` (Dev) | 통과 | spec 8장 매핑대로 unit. QA는 중복 작성하지 않고 실행 결과만 확인(1 passed) |
| AC8-1 | `test_ac8_todo_edit_delete_api.py::test_ac8_1_patch_title_only_changes_title_and_returns_todo` | 통과 | 200, 응답 = 저장값, 제목만 바뀜 |
| AC8-1 | `...::test_ac8_1_patch_due_date_null_clears_due_date` | 통과 | `{due_date: null}` → 기한 null, 제목 그대로 |
| AC8-1 | `...::test_ac8_1_patch_title_is_stored_stripped` | 통과 | spec 3장 strip 저장 |
| AC8-1 | `...::test_ac8_1_patch_title_200_chars_is_accepted` | 통과 | 경계값 200자 |
| AC8-2 | `...::test_ac8_2_invalid_patch_is_400_and_todo_unchanged` (9개 매개변수) | 통과 | `{}`, `{status:OPEN}`, `{status:DONE}`, 공백 제목, 201자, `title:null`, `2026/12/31`, `title:123`, 배열 본문 → 모두 400 `INVALID_REQUEST`, 저장값 그대로 |
| AC8-2 | `...::test_ac8_2_status_field_with_title_does_not_change_status` | 통과 | spec 5장 W-2: status 무시, 제목만 바뀜 |
| AC8-3 | `...::test_ac8_3_patch_done_todo_keeps_status_and_completed_at` | 통과 | 완료 1시간 뒤 제목 수정 → 200, `DONE`·completed_at·created_at 그대로, OPEN 목록에 없음 |
| AC8-4 | `...::test_ac8_4_delete_then_gone_and_repeat_is_not_found` | 통과 | 204·빈 본문, 목록에 없음. 다시 DELETE·PATCH → 404 `TODO_NOT_FOUND` |
| AC8-4 | `...::test_ac8_4_delete_done_todo` | 통과 | DONE 할 일 삭제 |
| AC8-4 | `...::test_ac8_4_unknown_todo_id_is_not_found` | 통과 | 없는 id |
| AC8-5 | `...::test_ac8_5_other_users_todo_patch_and_delete_are_not_found` | 통과 | A가 B의 할 일 PATCH·DELETE → 404, B의 할 일 그대로. 빈 본문 PATCH는 400(처리 순서 400 → 404, spec 5장) |
| AC8-6 | `...::test_ac8_6_patch_and_delete_work_after_daily_message_limit` | 통과 | FakeLlm 답변으로 오늘 100개(할 일 추가 2 + 일반 98) 전송, 101번째 429 확인 → PATCH 200, DELETE 204. 이후에도 여전히 429(사용량 변동 없음) |
| AC1-5 (KAN-11) | `test_ac1_5_path_errors.py::test_ac1_5_undefined_path_without_header_is_not_found` (3개) | 통과 | 헤더 없이 `GET /v1/nope`, `/nope`, `/v1/todos/abc/extra` → 404 `NOT_FOUND`, message "경로를 찾을 수 없어요.", 본문 키 `error{code,message}`만 |
| AC1-5 (KAN-11) | `...::test_ac1_5_disallowed_method_without_header_is_method_not_allowed` (4개) | 통과 | `DELETE /v1/conversations`, `PUT`·`PATCH`·`DELETE /v1/todos` → 405 `METHOD_NOT_ALLOWED`, "허용되지 않은 메서드예요." |
| AC1-5 (KAN-11) | `...::test_ac1_5_path_errors_with_valid_header_are_the_same_and_change_nothing` | 통과 | spec 4.1.1: 헤더가 있어도 같은 응답, 저장 변화 없음 |
| AC1-4 (확장) | `...::test_ac1_4_todo_item_routes_without_header_are_unauthorized` | 통과 | 새 정의 경로 `PATCH`·`DELETE /v1/todos/{id}` 헤더 없음 → 401(빈 본문도 401, 순서 401 → 400), 할 일 그대로 |
| AC9-1~AC9-6 | — | PR 2 | S9 화면(KAN-20)은 Dev PR 2 `agent/dev-KAN-13-2` 범위. 그 PR의 QA에서 `tests/ui/`에 쓴다 |

## 3. 결함

| 분류 | 건수 | 내용 |
| --- | --- | --- |
| 코드 결함 | 0 | |
| 문서 문제 | 0 | |
| 테스트 결함 | 1 | AC8-3 첫 작성에서 `GET /v1/todos`(status 없음)를 OPEN 목록으로 착각. KAN-4 spec 4장대로 status는 선택(없으면 전체)이라 `status=OPEN`으로 고침. 기대값 자체는 약하게 하지 않았다 |

## 4. spec 질문

없음. spec 8장 매핑표와 기획서 S7·S8 AC 11개, KAN-4 spec 8장 AC1-5 행이 일치한다.

## 5. 하네스 요청

차단 요청 없음. 모든 AC를 공개 HTTP API, FakeLlm 각본(`fake_llm.queue`), FixedClock, `tests/acceptance/helpers.py`만으로 재현했다. 선택 요청:

- HR-3: CLAUDE.md "가짜 어댑터 사용법"에 FakeLlm 각본이 비었을 때의 기본 답변("알겠어요.")은 있으나, 한도 채우기 같은 반복 전송에서 그 기본 답변을 그대로 써도 된다는 점과 `GET /v1/todos`의 status 생략 = 전체라는 점을 helpers 주석에 적어 두면 QA 테스트 결함(3장)을 줄일 수 있다.

## 6. 남은 위험 (AC 밖이거나 이번 테스트가 보지 않은 것)

- 대화로 고치기·지우기 뒤 LLM 실패(503) 시 수정·삭제 롤백: spec 4.2 "커밋은 호출한 쪽"으로 기존 흐름을 따른다고 했고 AC에는 없어 인수 테스트로 확인하지 않았다(add/complete는 기존 AC5-3 테스트가 확인).
- 같은 값으로 수정(W-1, 200)과 과거 날짜 기한(W-4)은 G2에서 정한 넓은 동작이지만 AC가 아니라 확인하지 않았다.
- 새 경로 로그(POL-17: 제목·기한 미기록)와 p95 200ms(spec 9장)는 인수 테스트에 없다. Dev 성능·로그 테스트 몫.
- POL-27(삭제는 분명할 때만)은 LLM 행동이라 지시문 문구만 unit으로 확인된다. 실제 모델의 준수 여부는 FakeLlm으로 볼 수 없다.
- 화면 S9 전체는 PR 2.

## 7. 실행 명령과 숫자

로컬(head = 이 QA 커밋):

```bash
uv run ruff format tests                       # 44 files left unchanged
uv run ruff check .                            # All checks passed!
uv run ruff format --check .                   # 80 files already formatted
uv run pytest -q -m "not ui"                   # 231 passed, 1 skipped, 24 deselected
uv run pytest -q -m "not ui" --cov=app         # TOTAL 966 stmts, 5 miss, 99%
uv run pytest -q tests/unit/test_time_and_prompt.py::test_system_prompt_has_delete_rules   # 1 passed (AC7-5)
```

새 인수 테스트: 38개 (`test_ac7_assistant_edit_delete.py` 9, `test_ac8_todo_edit_delete_api.py` 20, `test_ac1_5_path_errors.py` 9). 건너뛰기·xfail 없음. 1 skipped는 기존 실제 API 테스트(키 없음).

CI: 아래 커밋 push 뒤 `gh pr checks 9` 결과를 G4 판정에 쓴다.

## 8. 인계 메모

- 지시 범위(테스트와 이 보고서만 수정)에 따라 `CLAUDE.md`·`README.md` 현재 상태 갱신은 이 커밋에 넣지 않았다. 다음 단계(Review 또는 오케스트레이터)가 "QA PR 1 완료, AC 12/12, 결함 0"을 반영한다.
