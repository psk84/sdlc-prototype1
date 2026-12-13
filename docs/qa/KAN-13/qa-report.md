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
| AC9-1~AC9-6 | `tests/ui/test_ac9_todo_edit_delete.py` (PR #10) | 통과 (6/6) | S9 화면(KAN-20)은 Dev PR 2 범위. 결과와 테스트별 표는 아래 "PR 2" 9장 |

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
- 화면 S9 전체는 PR 2 (9장에서 확인).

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

## 9. PR 2 (PR #10, `agent/dev-KAN-13-2`, KAN-20 S9 화면)

작성: QA Agent · 2026-12-13 · 기준: 기획서 S9 AC9-1~AC9-6, spec `docs/specs/KAN-13/spec.md` 6장(6.1 줄 상태, 6.2 `#todo-notice`, 6.3 문구, 6.4 선택자)·8장 매핑, 정책서 8장 "화면 문구", PR #10 본문 "QA에 넘길 것"

### 9.1 결론

S9 수용 기준 **6개 중 6개 통과**. 새 화면 인수 테스트 11개(`tests/ui/test_ac9_todo_edit_delete.py`, marker `ui`) 모두 통과. 코드 결함 0건, 문서 문제 0건, 테스트 결함 0건. 다만 Dev의 화면 테스트 1개(`tests/ui/test_todo_edit_delete_behaviour.py::test_editing_another_row_discards_previous_input`)가 로컬에서 간헐적으로 실패한다(9.3). AC 테스트가 아니고 QA는 고치지 않았다.

QA는 화면 구현(`static/`의 HTML·JS)과 `app/`을 읽지 않았다. 선택자는 spec 6.4와 PR 본문 표만, 할 일 준비는 FakeLlm `add_todo` 각본(`tests/ui/ac6_helpers.py`), 다른 곳에서의 삭제는 공개 API `DELETE /v1/todos/{id}`로 했다.

### 9.2 AC별 결과

| AC | 테스트 | 결과 | 비고 |
| --- | --- | --- | --- |
| AC9-1 | `test_ac9_todo_edit_delete.py::test_ac9_1_edit_title_and_due_date_shows_new_values_in_list` | 통과 | 고치기 → 입력칸에 현재 제목 → 제목·기한(2026-12-20) 바꿔 저장 → 보기 상태, 줄에 새 제목·기한, 옛 기한 없음, `#todo-notice` 숨김. API로 저장값 확인 |
| AC9-1 | `...::test_ac9_1_clearing_due_date_removes_it` | 통과 | spec 6.1: 기한 칸 비우고 저장 → 기한 없음(저장값 null), 제목 그대로 |
| AC9-2 | `...::test_ac9_2_delete_asks_in_page_cancel_keeps_confirm_removes` | 통과 | 지우기 → 줄 안에 "이 할 일을 지울까요?"와 확인 버튼 → 취소: 보기로, 할 일 그대로(API) → 다시 지우기 → 확인: 줄 사라짐, API 목록에 없음. `page.on("dialog")`로 모은 대화상자 0개 |
| AC9-3 | `...::test_ac9_3_invalid_title_shows_invalid_request_and_keeps_input[empty]` | 통과 | 제목 비우고 저장 → `#todo-notice` = INVALID_REQUEST 문구, 고치기 상태·입력값 유지, 저장값 그대로 |
| AC9-3 | `...[blank]` | 통과 | 공백 3자(spec 6.1 strip 뒤 0자) → 같음, 입력값 `"   "` 유지 |
| AC9-3 | `...[201-chars]` | 통과 | 201자 → 같음, 입력칸에 201자 그대로 남음 |
| AC9-4 | `...::test_ac9_4_edit_of_todo_deleted_elsewhere_shows_not_found_and_refreshes` | 통과 | 화면에 할 일 표시 → API로 직접 삭제(204) → 화면에서 고쳐 저장 → `#todo-notice` = TODO_NOT_FOUND 문구, 줄 사라짐(목록 다시 조회) |
| AC9-4 | `...::test_ac9_4_delete_of_todo_deleted_elsewhere_shows_not_found_and_refreshes` | 통과 | AC 문장의 "지우면" 쪽: 지우기 → 확인 → 같은 문구, 줄 사라짐 |
| AC9-5 | `...::test_ac9_5_assistant_delete_todo_reply_removes_row` | 통과 | FakeLlm 각본 `delete_todo{todo_id}` → 답변(메시지 4개) 뒤 줄 사라짐 |
| AC9-5 | `...::test_ac9_5_assistant_update_todo_reply_refreshes_row` | 통과 | AC 문장의 "고치거나" 쪽: `update_todo{title, due_date}` → 답변 뒤 줄에 새 제목·기한 |
| AC9-6 | `...::test_ac9_6_html_title_shown_literally_in_row_and_edit_input` | 통과 | 제목 `<b>x</b>` → 줄에 글자 그대로, 고치기 입력칸 value = `<b>x</b>`, 두 상태 모두 `#todo-list b` 0개, 대화상자 0개 |

### 9.3 결함

| 분류 | 건수 | 내용 |
| --- | --- | --- |
| 코드 결함 | 0 | AC9 테스트에서 문서와 다른 동작 없음 |
| 문서 문제 | 0 | |
| 테스트 결함 (QA) | 0 | |
| Dev 테스트 불안정 (AC 밖) | 1 | `tests/ui/test_todo_edit_delete_behaviour.py::test_editing_another_row_discards_previous_input`가 로컬에서 간헐 실패(단독 실행 6회 중 5회 실패, 전체 `-m ui` 2회 중 2회 실패, 파일 단위 3회 중 1회 실패). 실패 출력: line 53 `expect(... li.todo).nth(0)).to_contain_text("첫째 일")`, 실제 첫 줄 "둘째 일". 출력으로 보아 할 일 두 개의 목록 순서를 가정한 단언이 순서가 정해지지 않을 때 깨지는 것으로 보인다(FixedClock이라 생성 시각이 같을 수 있음). QA는 Dev 테스트를 읽거나 고치지 않았다. Dev가 순서 가정 대신 `data-id`로 줄을 찾도록 고칠 것을 요청한다. 화면 동작 결함인지는 AC 범위 밖이라 판정하지 않았다 |

### 9.4 spec 질문

없음. spec 8장 AC9 행 6개와 기획서 S9 AC 6개가 일치한다. spec 6.1·6.3에 줄의 기한 표시 형식은 적혀 있지 않아, AC9-1·9-5는 줄이 `YYYY-MM-DD` 값을 포함하는지만 확인했다(형식 단언은 하지 않음).

### 9.5 하네스 요청

차단 요청 없음. 선택 요청:

- HR-4: 화면 테스트에서 할 일을 만드는 공개 방법이 FakeLlm `add_todo` 각본뿐이라 매 테스트가 대화를 하나 만든다. PR 본문의 `todo_service.add(uow, ...)`는 `uow`를 어디서 얻는지 문서에 없어 쓰지 않았다. `ac6_helpers.py`나 CLAUDE.md에 "UI 테스트용 할 일 직접 넣기" 도우미(사용자, 제목, 기한)를 두면 좋다.
- HR-5: FixedClock 아래에서 같은 시각에 만든 할 일의 목록 순서 규칙을 spec이나 CLAUDE.md에 적어 달라(9.3 불안정과 관련).

### 9.6 남은 위험

- spec 6.1의 AC 밖 동작(바뀐 것 없으면 요청 없음, 한 번에 한 줄만 고치기, 요청 중 버튼 막기, 401·기타 코드 처리, 탭 전환 시 알림 지움)은 인수 테스트로 보지 않았다. Dev 화면 테스트 몫이며, 그중 "다른 줄 고치기 시 입력 버림" 테스트가 9.3처럼 불안정하다.
- 서버 400 경로(화면 검사를 통과했지만 서버가 거절하는 경우)는 화면이 먼저 막아 인수 테스트로 만들 수 없었다. 같은 문구라는 spec 6.1 문장은 Dev 테스트 몫.
- 좁은 화면 배치, Safari는 확인하지 않았다(CI는 chromium).

### 9.7 실행 명령과 숫자

로컬(head = 이 QA 커밋):

```bash
uv run pytest -q -m ui tests/ui/test_ac9_todo_edit_delete.py   # 11 passed
uv run pytest -q -m ui                         # 1 failed, 38 passed, 237 deselected (실패 = 9.3의 Dev 테스트, 2회 실행 모두)
uv run pytest -q -m "not ui"                   # 236 passed, 1 skipped, 39 deselected
uv run ruff format tests                       # 1 file reformatted, 45 files left unchanged
uv run ruff check .                            # All checks passed!
uv run ruff format --check .                   # 82 files already formatted
```

새 인수 테스트: 11개(AC9-1 2, AC9-2 1, AC9-3 3, AC9-4 2, AC9-5 2, AC9-6 1). 건너뛰기·xfail 없음. 1 skipped는 기존 실제 API 테스트(키 없음).

CI: push 뒤 `gh pr checks 10` 결과를 G4 판정에 쓴다.

### 9.8 G4 판정 (PR 2)

- 모든 AC 통과: 예 (AC9 6/6, PR 1 범위 12/12)
- 열린 코드 결함: 없음
- 열린 spec 질문·하네스 요청: 차단 없음(선택 HR-4, HR-5)
- CI 통과: push 뒤 확인. 9.3의 Dev 테스트가 CI에서도 실패하면 G4 미충족으로 멈추고 Dev에 되돌린다
