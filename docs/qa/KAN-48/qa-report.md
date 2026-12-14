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

## PR 5b 토큰과 모양 (PR #38)

### 1. 결론

**5b 몫 AC 부분 통과(로컬 39개 통과, 화면 4개는 CI `ui`로 판정), 코드 결함 0, spec 질문 0(문서 정리 제안 1), 하네스 요청 0.** 5b는 spec 18.1 순서 2(3.1부터 3.3까지, 3.7 정지 아바타, 기존 화면 다시 입히기)다. spec 14장 매핑표에서 5b가 맡는 행은 로컬 행 둘(`AC20-5` 대비·토큰, `AC20-4` 정적 자산)이고, `AC20-1`·`AC20-3`은 12.3이 5b에 정한 정지 아바타와 상태 글자 "준비됐어요"만 5b 몫이다(화면 테스트 `test_ac20_design.py` 전체는 5c·6a 뒤). `AC20-2`는 14.1 "5b 전체: 바뀜 없음(모양만 바뀜)"으로, 기존 화면 테스트를 고치지 않고 모두 통과하는 것이 5b의 완료 조건이다. 이 브랜치에는 5a 절이 든 이 보고서가 이미 있어(PR #36 merge 뒤 분기) 이 절을 덧붙였다.

### 2. AC 표

| AC | 5b 몫 | 테스트 | 결과 | 비고 |
| --- | --- | --- | --- | --- |
| `AC20-5` 대비 4.5:1 | 전부(토큰) | `tests/acceptance/test_qa_ac20_5b_design_tokens.py`: `test_ac20_5_color_tokens_have_spec_values`, `test_ac20_5_header_gradient_and_font_tokens`, `test_ac20_5_text_pairs_at_least_4_5`(3.3 표 25짝), `test_ac20_5_text_on_header_band_at_least_4_5`(2), `test_ac20_5_component_pairs_at_least_3_0`(3), `test_ac20_5_styles_take_colors_only_from_tokens`, `test_ac20_5_styles_use_system_font_token_only` | 통과 | `GET /static/tokens.css`의 `:root` 값을 3.2 표와 대조하고 WCAG 상대 휘도로 다시 계산. 3.3 표 숫자와 모두 ±0.01 안에서 일치(표 자체도 맞음). `styles.css` 선언 값에 `#`·`rgb(`·`hsl(` 색 없음 |
| `AC20-5` 초점 | 일부(5b가 3.8 초점 모양을 당겨 넣음) | `tests/ui/test_qa_ac20_5b_look.py::test_ac20_5_keyboard_focus_ring_uses_focus_token` | CI `ui` | Tab으로 `#change-user`에 닿으면 `outline` 3px 실선, `--color-focus`. 초점 순서·키보드만으로 모든 기능은 5c(`test_ac20_5_keyboard_only`) |
| `AC20-4` 외부 요청·자산 | 정적 자산 부분 | `test_ac20_4_page_and_styles_request_nothing_external`, `test_ac20_4_tokens_linked_before_styles`, `test_ac20_4_static_files_follow_spec_2_1_table` | 통과 | `<img` 없음, `@font-face`·`@import` 없음, `url(`은 `url(#…)`만, 링크·스크립트는 상대 경로. 파일 이름은 2.1 표 안이고 "들어오는 PR"이 기존·5a·5b인 파일은 모두 있음, 하위 폴더 없음. "다른 서비스의 로고·이름·아이콘 없음"은 기획서대로 리뷰가 자산 목록(3.1)으로 확인. 화면 요청 기록(`test_ac20_4_no_external_requests`)은 5c 이후 |
| `AC20-1` 위쪽 아바타와 상태 | 정지 아바타, 상태 글자 | `test_ac20_1_still_avatar_in_topbar`, `test_ac20_1_avatar_status_text_ready`(로컬), `tests/ui/test_qa_ac20_5b_look.py::test_ac20_1_avatar_and_status_on_top`(CI) | 로컬 통과, 화면 CI `ui` | `header.topbar` 안 `svg#avatar.avatar`(`data-state="idle"`, `aria-hidden="true"`, `focusable="false"`, 부품 `.orb`·`.orb-halo`·`.orb-ring`·`.orb-dots`, `style` 속성 없음), `#avatar-status` `role=status` "준비됐어요". 대화 보기·탭 3개는 5c |
| `AC20-3` 움직임 줄이기 | 정지 모양, 전환 끄기 | `test_ac20_3_reduced_motion_avatar_still`, `test_ac20_3_reduced_motion_turns_off_transitions`(CI) | CI `ui` | `reduce`에서 아바타 요소 `animation-name` 모두 `none`, idle 정지 모양(고리·점 숨김, 몸통 보임), 화면 모든 요소의 `transition-duration` 0. 상태에 따라 바뀌는 부분은 6a |
| `AC20-2` 기존 기능 그대로 | 회귀(14.1 "모양만 바뀜") | 기존 `tests/ui/` 22개 파일 148개 | 통과(CI `ui`, Dev head `0471d89`) | 3장 |
| `AC20-6` | 없음 | — | — | 5c(연습 모드)·6a |

### 3. "모양만 바뀜" 회귀 근거 (spec 14.1)

- 기존 화면 테스트 바뀜 0: `git diff --numstat origin/main...HEAD -- tests/ui` 비어 있음(이 QA 커밋 전). Dev head `0471d89`의 CI `ui` **148 passed**, `test` 845 passed 1 skipped.
- 선택자: spec 12.1의 "그대로 두는 것" 전부가 기존 화면 테스트에서 직접 선택자나 접근성 이름으로 쓰인다(예: `#change-user`는 "ID 바꾸기", `#new-conversation`은 "새 대화", `#send-button`은 "보내기", `#typing`은 "답하는 중…", `#user-dialog`는 `get_by_role("dialog")`). 5c에서 없어질 `#open-activity`·`#activity-dialog`도 아직 쓰이고 통과한다. `#composer`만 직접 쓰는 테스트가 없고 보내기 테스트가 그 안의 입력창·버튼으로 덮는다.
- 배치: 세 칸과 좁은 화면 쌓임은 `test_smoke.py::test_narrow_screen_stacks_panels`(대화 목록 칸 아래에 대화 칸), 이용 안내가 상단 바 고지를 가리지 않음은 `qa_kan42_helpers.is_uncovered`를 쓰는 `test_ac14_ai_notice.py`·`test_qa_ac14_notice.py`가 본다.
- 깜빡임: 150ms 색 전환이 생겼지만 기존 테스트는 클릭·글자·개수만 본다(PR 본문). `test_ac14_3_*`의 "알림 배경 ≠ 비서 답변 배경"은 `--color-band-bg`와 `--color-surface`라 다르다(3.2 값).

### 4. 당겨 넣은 모양 셋과 대화 상자 위치 (문서 대조)

| 항목 | spec | 18.1 순서상 | 판단 |
| --- | --- | --- | --- |
| `:focus-visible` 3px 실선 고리 | 3.8 초점 모양 | 5c | 값이 3.8 문장과 같고(`3px solid var(--color-focus)`, `outline-offset: 2px`) 3.3 초점 고리 대비 행이 5b 토큰에 있다. 동작(초점 순서)은 바꾸지 않으므로 14.1 "모양만"과 맞는다. QA 화면 테스트 1개로 확인 |
| 전역 `[hidden] { display: none !important; }` | 3.4 끝 문장 | 5c | 3.4 문장 그대로. `hidden`을 지키던 개별 규칙을 대신할 뿐 보이는 결과는 같아야 한다. 숨김·보임을 보는 기존 화면 테스트(승인 영역, 오늘 요약, 빈 글자, 대화 상자) 148개 통과가 근거 |
| 움직임 줄이기에서 전환 끄기 | 3.7 "화면의 다른 전환도 같은 쿼리에서 끈다" | 3.7은 5b(정지 아바타) | 5b 범위 안. QA 화면 테스트 1개로 확인 |
| 이용 안내 `top` 64px → 76px | 3.5: 열 때마다 상단 바 `bottom + 8` 계산(W-24) | 5c | 5c 전까지의 임시 값. 계산으로 바꾸는 것은 5c 몫이라 5b가 CSS 값만 옮긴 것은 3.5와 어긋나지 않는다. 남은 위험 5장 |

모두 spec 값·문장과 같아 spec 질문은 없다.

**문서 정리 제안(G4 비차단, Review 판단):** spec 14장 `AC20-4` 로컬 행의 "파일 목록이 2.1 표와 같음"은 6b 전에는 맞을 수 없다(2.1 표에 5c·6a·6b 파일이 있음). 2.1 표의 "들어오는 PR" 칸으로 기대값을 정할 수 있어 QA는 "2.1 표 안 + 그 PR까지 들어올 파일은 모두 있음"으로 검사했다(Dev의 spec 질문 1과 같은 결론). 14장 문장을 "그 PR까지 들어올 파일과 같음(6b에서 2.1 표 전부)"으로 다듬기를 제안한다.

### 5. 남은 위험

- 이용 안내 `top: 76px`는 넓은 화면의 상단 바 높이에 맞춘 값이다. 좁은 화면에서 상단 바가 줄바꿈해 76px보다 높아지면 대화 상자가 고지를 가릴 수 있다. 기존 `is_uncovered` 테스트가 보는 폭에서는 통과했고, 5c의 계산(3.5, W-24)이 이 위험을 없앤다. 5c QA가 좁은 폭에서 확인할 항목.
- 대비 검사는 토큰 짝(3.3 표)에 대한 것이다. 어떤 요소가 어떤 짝을 쓰는지(예: 글자에 `--color-border`를 쓰지 않는지)는 화면 계산값으로 보지 않았다. 3.3이 짝으로 정하고 `styles.css`가 토큰만 쓰는 것까지가 이 PR의 검사 범위이고, 요소별 확인은 리뷰 몫이다.
- 화면 테스트 4개는 로컬 브라우저가 없어 CI로만 판정한다.

### 6. 실행 명령과 숫자

| 무엇 | 명령 | 결과 |
| --- | --- | --- |
| QA 인수(로컬) | `uv run pytest -q tests/acceptance/test_qa_ac20_5b_design_tokens.py` | 39 passed |
| 화면 제외 전체(로컬, QA 커밋 포함) | `uv run pytest -q -m "not ui and not perf"` | 884 passed, 1 skipped(Dev 845 + QA 39) |
| 화면(CI `ui`) | `uv run pytest -m ui` | Dev head `0471d89`: 148 passed. QA 커밋 뒤 기대 152(QA 4개 더함) |
| 린트 | `uv run ruff check .`, `uv run ruff format --check .` | 통과 |

애플리케이션 코드는 읽지 않았다. 화면 파일은 공개 HTTP로 받아 검사했고, `test_ac20_4_static_files_follow_spec_2_1_table`만 정적 폴더의 파일 이름을 본다(내용은 읽지 않음).

### 7. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/38 |
| CI (Dev head `0471d89`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49335440608 (`test`, `ui`, `allure-report` success), build https://github.com/psk84/sdlc-prototype1/actions/runs/49335440446 |
| CI (QA 커밋) | 아래 커밋 push 뒤 실행. 결과는 Jira 코멘트와 G4 보고에 적음 |
| 테스트 리포트 | CI `allure-report` 작업 산출물 |
