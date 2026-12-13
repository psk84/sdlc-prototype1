작성: QA Agent · 2026-12-13 · 대상: PR #17 (`agent/dev-KAN-25`) · Jira: KAN-25 · 기준: spec `docs/specs/KAN-25/spec.md` 2~3장(G2 승인), KAN-13 spec 6장, 정책서 7-1·POL-23

## 1. 결론

수용 기준 **8개 중 8개 통과**(AC25-1~AC25-8). 코드 결함 0건, 문서 문제 0건, 하네스 요청 0건.

spec 3장은 AC25를 `tests/ui/test_kan25_polish.py`의 화면 테스트로 직접 매핑했고 Dev가 그 파일을 썼다(KAN-13 AC7-5와 같은 방식). QA는 중복 테스트를 쓰지 않고, 테스트마다 spec 3장의 "기대"를 문장 단위로 대조해 Then을 검증하는지 확인한 뒤 실행했다. QA는 애플리케이션 코드(`app/`)를 읽지 않았다.

## 2. AC별 결과

| AC | 테스트 | 결과 | spec 기대와 대조 |
| --- | --- | --- | --- |
| AC25-1 | `test_ac25_1_initial_list_failure_shows_todo_notice` | 통과 | 시작 시 `GET /v1/todos` 500 → `#todo-notice`에 `INTERNAL_ERROR` 문구, `#notice` 숨김 |
| AC25-2 | `test_ac25_2_tab_change_failure_then_success` | 통과 | 탭 바꾸기 실패 → 문구, 다음 탭 바꾸기 성공 → 숨김 |
| AC25-3 | `test_ac25_3_other_rows_and_tabs_blocked_while_saving` | 통과 | `PATCH` 보류 중 다른 줄 고치기·지우기와 탭 3개 `disabled`, 입력칸은 사용 가능(W-1), 응답 뒤 모두 풀림 |
| AC25-4 | `test_ac25_4_tab_click_ignored_while_delete_pending_then_failure` | 통과 | `DELETE` 보류 중 탭 클릭(강제 클릭·이벤트 발송 포함) 무시, 500 뒤 같은 탭에 문구, 확인 상태 유지 |
| AC25-5 | `test_ac25_5_enter_saves_and_focuses_edit_button` | 통과 | Enter 저장, 새 제목, 초점 `고치기` |
| AC25-6 | `test_ac25_6_escape_cancels_edit_without_request` | 통과 | Esc 취소, 값 그대로, 쓰기 요청 0, 초점 `고치기` |
| AC25-7 | `test_ac25_7_escape_cancels_delete_confirm_without_request` | 통과 | 지우기 시작 시 초점 `지우기 확인`, Esc 취소, 요청 0 |
| AC25-8 | `test_ac25_8_focus_after_delete_next_previous_then_list` | 통과 | 가운데 지움 → 다음 줄, 마지막 지움 → 이전 줄, 모두 지움 → `#todo-list` |
| (2.3 표 "실패") | `test_save_failure_focuses_title_input` | 통과 | AC 밖 spec 동작. 실패 뒤 초점 제목 칸, 입력값 유지 |

기존 R-5 테스트 2개(`test_todo_edit_delete_behaviour.py`)는 spec 4장대로 문구 위치 기대만 `#todo-notice`로 바뀌었고 통과.

## 3. 결함과 질문

없음.

## 4. 남은 위험

- 한글 조합 중 Enter는 화면 테스트로 재현하지 않았다(spec 3장). 리뷰에서 메시지 입력칸과 같은 조건식을 쓰는지 확인할 것.
- CI는 chromium만 돈다. Safari·좁은 화면은 확인하지 않았다(KAN-13과 같음).

## 5. 실행 명령과 숫자

- `uv run pytest -m ui -q tests/ui/test_kan25_polish.py tests/ui/test_todo_edit_delete_behaviour.py` → 19 passed (로컬 chromium)
- PR #17 CI: `test`, `ui`(화면 54개), `build` 통과
