# KAN-48 spec QA 보고서 (스프린트 5, 화면 트랙)

기준: spec `docs/specs/KAN-48/spec.md`(main `2a6cce7`). 이 spec의 화면 PR(5a·5b·5c·6a·6b)을 PR마다 절로 더한다.

## PR 5a 파일 나누기 (PR #36)

### 1. 결론

**새 AC 없음, 결함 0, spec 질문 0, 하네스 요청 0.** 5a는 `app.js`를 ES 모듈 9개로 옮기기만 하는 PR이다(spec 2장, 2.3 "동작을 바꾸지 않는다", 14.1 "5a 전체: 바뀜 없음, 전체 통과가 완료 조건", 18.1 순서 1). QA는 (가) 5a가 맡은 AC가 없음을 문서로 확인하고, (나) 기존 회귀 테스트가 옮긴 동작을 덮는지 파일별로 정리하고, (다) 새 모듈 연결에 한정한 변이 검사(I-36)를 했다. 인수 테스트는 더하지 않았다(테스트 파일 바뀜 0이 완료 조건).

### 2. AC 표

| AC | 테스트 | 결과 | 비고 |
| --- | --- | --- | --- |
| (새 AC 없음) | — | — | spec 14장 AC 매핑표에 5a 행 없음. 14.1이 5a를 "전체 통과"로만 정함. `AC20-2`(기존 화면 테스트 전체 통과)는 5c 이후 준비 바뀜을 반영해 확인하는 항목이라 5a 몫이 아님 |

### 3. 회귀 근거

테스트 파일 바뀜 0(`git diff --numstat origin/main...HEAD -- tests/` 비어 있음). `index.html`, `api.js`, `messages.js`도 바뀜 0이라 선택자 목록(spec 12.1)이 그대로다.

| 영역 | 덮는 테스트 파일 (`tests/ui/`, CI `ui`) | 옮겨 간 모듈 |
| --- | --- | --- |
| S6 웹 화면: 첫 방문·사용자 ID (`AC6-1`, `AC6-7`) | `test_ac6_1_first_visit.py`, `test_ac6_7_reload.py`, `test_smoke.py`, `test_spec_behaviour.py`(ID 형식, 401에서 ID 대화 상자) | `app.js`, `state.js` |
| S6 보내기·기다림·오류·이스케이프 (`AC6-2`, `AC6-4`, `AC6-5`, `AC6-6`) | `test_ac6_2_send_message.py`, `test_ac6_4_waiting.py`, `test_ac6_5_errors.py`, `test_ac6_6_html_escape.py`, `test_send_in_progress.py` | `view-chat.js`, `format.js` |
| S6 보낸 뒤 할 일 다시 읽기 (`AC6-3`) | `test_ac6_3_todo_refresh.py` | `hooks.afterSend` → `view-todos.js` |
| S9 할 일 고치기·지우기 (`AC9-1`부터 `AC9-6`까지) | `test_ac9_todo_edit_delete.py`, `test_todo_edit_delete_behaviour.py`, `test_kan39_todo_race.py` | `view-todos.js` |
| S13 화면 (`AC13-1`부터 `AC13-5`까지, `AC10-1`, `AC11-1`) | `test_ac13_screen.py`, `test_kan28_screen.py` | `view-todos.js`, `format.js` |
| KAN-25 다듬기 (`AC25-1`부터 `AC25-8`까지 일부) | `test_kan25_polish.py` | 여러 모듈 |
| S14 AI 사용 고지·이용 안내 (`AC14-1`부터 `AC14-4`까지) | `test_ac14_ai_notice.py`, `test_qa_ac14_notice.py` | `view-guide.js`, `hooks.closeActivity` |
| S15 활동 기록 (`AC15-1`, `AC15-2`, `AC15-4`) | `test_ac15_activity_view.py`, `test_qa_ac15_activity.py` | `view-activity.js`, `hooks.closeGuide` |
| S16 승인 영역 (`AC16-2`부터 `AC16-5`까지, `AC16-9`, `AC16-10`) | `test_ac16_approval_area.py`, `test_qa_ac16_approval.py` | `view-approvals.js`, `hooks.appendNoticeMessage`·`refreshTodoArea` |
| 정적 파일 제약 (spec 2.2-1·2·3·6) | `tests/api/test_web_static.py`(로컬, 32개): `STATIC_DIR.iterdir()`로 새 모듈 8개까지 금지 패턴·외부 URL 검사, `app.js`의 `USER_ID_KEY`·`USER_ID_PATTERN` 글자, `index.html` 링크, 오류 문구 표 | 전 모듈 |

로컬: `uv run pytest -q tests/api/test_web_static.py tests/unit` 414 passed, 1 skipped. 화면 테스트는 로컬에 Playwright 브라우저를 받을 수 없어(다운로드 실패) 돌리지 못했고 CI로 판정한다(qa 2장 1항).

### 4. 변이 검사 (I-36, 새 모듈 연결에 한정)

읽은 범위: `app/adapters/inbound/web/static/*.js`의 `hooks` 표(`state.js`), `Object.assign(hooks, …)`(`app.js`), `hooks.…` 부르는 곳(`view-*.js`)과 `import`/`export` 줄만. 변이는 하나씩 넣고 바로 되돌렸으며 커밋하지 않았다(작업 트리 깨끗함 확인). 로컬 확인은 둘: (1) 로컬 테스트 `tests/api/test_web_static.py`+`tests/unit`, (2) 저장소 밖 임시 Node 스크립트(커밋 안 함): 가짜 `document`로 `app.js`를 불러 모듈 연결 오류와 `hooks` 7개가 모두 함수인지 본다. 화면 테스트는 CI에서만 돌므로 잡을 테스트는 테스트 문장으로 짚었다(돌려 본 것이 아님).

| 변이 | 로컬 테스트 | 임시 연결 검사 | 잡을 화면 테스트(추론) |
| --- | --- | --- | --- |
| M1 `afterSend` 넣기 빠짐 | 통과(못 잡음) | 잡음 | `test_ac6_3_todo_refresh.py::test_ac6_3_added_todo_appears_in_panel_after_answer`(보낸 뒤 할 일 다시 읽기 안 됨), `test_ac16_approval_area.py::test_ac16_10_request_made_on_screen_appears_after_answer` |
| M2 `closeGuide` 빠짐 | 통과 | 잡음 | `test_ac15_activity_view.py` 전부(활동 기록 열 때 `hooks.closeGuide()`에서 멈춤) |
| M3 `closeActivity` 빠짐 | 통과 | 잡음 | `test_ac14_ai_notice.py::test_ac14_1_guide_opens_over_id_dialog_and_returns_to_it`, `::test_ac14_4_guide_shows_five_parts` |
| M4 `resetUser` 빠짐 | 통과 | 잡음 | `test_spec_behaviour.py::test_unauthorized_forgets_id_and_reopens_dialog`, `test_todo_edit_delete_behaviour.py::test_unauthorized_on_delete_resets_user`, `test_ac15_activity_view.py::test_ac15_4_unauthorized_returns_to_id_dialog` |
| M5 `refreshTodoArea` 빠짐 | 통과 | 잡음 | `test_ac16_approval_area.py::test_ac16_2_approve_once_runs_delete_and_appends_notice_to_open_conversation`(`todos` 0개 기대) |
| M6 `appendNoticeMessage` 빠짐 | 통과 | 잡음 | 같은 테스트(알림 메시지 1개 기대), `test_qa_ac16_approval.py::test_ac16_2_allow_once_on_screen_deletes_and_shows_notice` |
| M7 `afterSend`에서 `loadApprovals()` 빠짐(의미 변이) | 통과 | 못 잡음(함수는 있음) | `test_ac16_approval_area.py::test_ac16_10_request_made_on_screen_appears_after_answer`, `test_qa_ac16_approval.py::test_ac16_10_request_made_in_conversation_on_screen_appears_in_area` |
| M8 `view-todos.js`의 `refreshTodoArea` `export` 빠짐 | 통과 | 잡음(`SyntaxError`: export 없음) | 모듈 연결 실패로 화면 전체가 멈춤 → `tests/ui/` 전부 |

- 로컬 테스트: 0 / 8. `test_web_static.py`는 글자 패턴만 보고 동작을 보지 않으므로 예상한 결과다. 연결 회귀는 CI `ui`가 막는다.
- 임시 연결 검사: 7 / 8. M7은 의미 변이라 동작 테스트로만 잡힌다.
- 화면 테스트(문장으로 짚음): 8 / 8. 변이마다 그 동작의 Then을 직접 기대하는 테스트가 하나 이상 있다.

### 5. 남은 위험

- 변이 결과의 화면 열은 CI에서 변이를 돌린 것이 아니라 테스트 문장으로 짚은 것이다(변이를 push하지 않는다는 조건). 변이 없는 head의 CI `ui` 148 passed가 연결이 맞다는 직접 근거다.
- `hooks`가 비어 있을 때 화면은 `TypeError`로 조용히 멈추고 일부는 일반 오류 문구만 보인다. 다음 PR(5b부터)에서 `hooks` 이름을 바꾸거나 빠뜨리면 위 화면 테스트가 잡지만 로컬 테스트는 못 잡는다. Dev가 PR 본문에 쓴 Node 비교 스크립트처럼 로컬 연결 검사를 저장소 테스트로 두는 것은 Review 판단에 남긴다(하네스 요청은 아님).

### 6. 실행 명령과 숫자

| 무엇 | 명령 | 결과 |
| --- | --- | --- |
| 정적·단위(로컬) | `uv run pytest -q tests/api/test_web_static.py tests/unit` | 414 passed, 1 skipped |
| 테스트 파일 바뀜 | `git diff --numstat origin/main...HEAD -- tests/` | 0줄 |
| 화면(CI `ui`, Dev head `d3ba7e4`) | `uv run pytest -m ui` | 148 passed |
| 화면 제외(CI `test`, Dev head `d3ba7e4`) | `uv run pytest -m "not ui and not perf"` | 803 passed, 1 skipped |

애플리케이션 코드는 4장 변이 검사 범위(`static/*.js`의 연결 줄)만 읽었다.

### 7. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/36 |
| CI (Dev head `d3ba7e4`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49313290921 (`test`, `ui`, `allure-report` success), build https://github.com/psk84/sdlc-prototype1/actions/runs/49313290917 |
| CI (QA 커밋) | 아래 커밋 push 뒤 실행. 결과는 Jira 코멘트와 G4 보고에 적음 |
| 테스트 리포트 | CI `allure-report` 작업 산출물 |
