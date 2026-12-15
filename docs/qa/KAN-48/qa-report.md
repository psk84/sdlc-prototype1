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

## PR 5c 배치와 보기 (PR #41)

### 1. 결론

**5c 몫 AC 모두 통과(CI `ui`), 코드 결함 0, spec 질문 2(문서 쪽, 화면 동작 영향 없음), 하네스 요청 0.** 5c는 spec 18.1 순서 3(3.4부터 3.6까지, 3.8, 3.10, 4장, 8장 연습 모드)이다. QA는 5c 몫 `AC20-1`, `AC20-4`(스트리밍 경로 빼고), `AC20-5`(5c 몫: 390px 모든 기능, 키보드만 보내기·보기 탭·승인), `AC20-6`, `AC18-3` 화면 몫을 Dev 테스트와 따로 썼고(Dev의 새 화면 테스트 `test_ac20_design.py`·`test_ac18_practice_badge.py`는 읽지 않음), 바뀐 기존 화면 테스트 16개 파일(도우미 3개 포함)을 spec 14.1과 줄 단위로 대조했다. 5b에서 넘어온 두 항목(이용 안내 위치, 상단 바 버튼 테두리 대비)도 화면 계산값으로 확인했다. 열린 spec 질문이 있어 G4는 자동 통과가 아니다(6장).

### 2. AC 표

| AC | 5c 몫 | 테스트 (`tests/ui/`, CI `ui`) | 결과 | 비고 |
| --- | --- | --- | --- | --- |
| `AC20-1` 대화 보기가 첫 화면, 위에 아바타·상태, 옆에 대화 목록(좁으면 접힘), 탭 셋 | 전부 | `test_qa_ac20_5c_layout.py::test_ac20_1_chat_view_first_with_avatar_rail_and_three_tabs`, `::test_ac20_1_narrow_rail_collapsed_tabs_at_bottom_and_closes_on_pick` | 통과 | ID를 넣고 열면 `#tab-chat`만 `aria-selected=true`, `#view-chat`만 보임. `nav#view-nav` `role=tablist` `aria-label=보기`, 탭 순서·이름·`data-view`·`aria-controls`, 보기 `role=tabpanel`(3.6 표). 넓은 화면은 대화 목록이 대화 왼쪽 같은 줄, 서랍 버튼 없음. 390px은 탭이 아래 고정(`position: fixed`, 바닥에 붙음), 대화 목록 접힘, `#toggle-conversations`(`aria-expanded`, `aria-controls`)로 열고 대화를 고르면 닫힘(W-19) |
| `AC20-4` 외부 글꼴·그림·스크립트 요청 없음 | 화면 요청(스트리밍 경로는 6a) | `::test_ac20_4_no_external_font_image_or_script_requests` | 통과 | ID 입력, 새 대화, 보내기, 보기 셋, 이용 안내, 390px 서랍까지 모든 요청이 같은 출처, `font`·`image` 요청 0(브라우저 favicon만 뺌). 정적 자산 검사는 5b QA 로컬 테스트가 계속 덮음 |
| `AC20-5` 390px 모든 기능 | 보내기·보기 셋·승인·할 일 고치기(알림 끄기는 6b) | `test_qa_ac20_5c_narrow.py::test_ac20_5_narrow_390_send_views_approval_and_todo_edit_without_side_scroll`, `::test_ac20_5_narrow_buttons_and_tabs_at_least_tap_min` | 통과 | 단계마다 가로 스크롤 없음, 끝까지 내리면 입력창·보내기 버튼이 아래 탭에 가리지 않음(3.4 여백). 대화·서랍·할 일·알림과 기록 상태에서 보이는 버튼과 탭 높이 모두 44px 이상(16장, 3.2 `--tap-min`, 4.4 승인 버튼) |
| `AC20-5` 키보드만 | 보내기·보기 탭·승인 | `::test_ac20_5_keyboard_only_send_switch_views_and_approve[wide\|narrow-390]` | 통과 | Tab·Shift+Tab·화살표·Home·End·Enter만. 지나간 모든 정지점 `outline-style: solid`. 고른 탭만 `tabindex=0`, 화살표로 옮기면 바로 그 보기(W-21), 초점은 탭에 남음. 탭 다음 정지점이 승인 영역(3.8 순서). 390px은 닫힌 서랍의 대화 목록 줄을 건너뛰고 서랍 버튼 Enter로 연다 |
| `AC20-5` 대비(5b R-3 이어받음) | 상단 바 버튼 테두리 | `test_qa_ac20_5c_layout.py::test_ac20_5_topbar_button_border_contrast_on_header_at_least_3` | 통과 | 상단 바의 보이는 버튼(`#change-user`, `#open-guide`) 테두리 네 변의 계산된 색을 둘레 배경(가장 가까운 배경을 가진 조상, 여기서는 머리 띠 그라데이션의 정지점 사이 sRGB 표본 101점)과 버튼 바탕에 대해 WCAG 대비로 계산, 모두 3.0 이상 |
| `AC20-6` 모든 보기에서 고지·AI 표시·연습 모드 | 전부 | `::test_ac20_6_ai_notice_badge_and_practice_mark_in_every_view[wide\|narrow-390]` | 통과 | 연습 모드 서버, 비서 답 하나. 보기 셋과 다시 대화 보기에서 `[data-testid=ai-notice]` "답변은 AI가 만들어요", `[data-testid=practice-badge]` "연습 모드", 대화 보기에서 "AI 답변" 표시 |
| `AC18-3` 화면 몫 | 전부 | `test_qa_ac18_3_practice_badge.py`: `test_ac18_3_practice_server_shows_badge_in_topbar`, `test_ac18_3_health_once_before_id_without_user_header_and_not_v1`, `test_ac18_3_health_not_reread_on_view_switch_or_user_change`, `test_ac18_3_badge_only_for_200_practice_and_other_features_still_work[7]`, `test_ac18_3_real_adapter_server_hides_badge_and_no_model_name_on_screen` | 통과 | 아래 3장 |

5c 범위 spec 동작(AC 매핑표 밖이지만 5c가 넣은 W 항목)도 같이 확인했다: W-3 보기를 바꿔도 다시 읽지 않고 "알림과 기록"에 들어갈 때만 `GET /v1/activities`(할 일·대화 목록 요청 0), I-30 (가)·(라) 보기를 떠났다 다시 들어간 뒤 늦게 온 첫 활동 기록 응답은 버림(4.3 `activitySeq`), W-4 사용자를 바꾸면 대화 보기, 4.4 승인 영역은 보기 밖이라 세 보기 모두에서 보임, 3.10·12.2 활동 기록은 `#view-records #activity-section`이고 `#open-activity`·`#activity-dialog`·`#close-activity`는 없음, 3.8·W-20 건너뛰기 링크는 `hidden`이 아니고 화면 밖에 있다가 첫 Tab에서 보이고 Enter로 `#message-input`에 초점(넓은·390px), 3.8 Escape로 서랍을 닫으면 초점이 `#toggle-conversations`로. (가)부터 (라)까지 중 (나)·(다)는 5c에 해당 요청이 없다(10.2 표의 해당 행은 6a·6b).

### 3. `AC18-3` 화면 몫과 이어받은 항목

| 항목 | 방법 | 결과 |
| --- | --- | --- |
| 연습 모드 서버 | `live_server`(가짜 LLM) | 상단 바 `#practice-badge` 보임, 글자 "연습 모드", `title` "실제 모델이 아닌 정해진 답으로 돌아요"(8장, 11장) |
| `health` 읽기 | 요청 기록 | ID 대화 상자가 떠 있는 동안 `GET …/health` 한 번, 경로에 `/v1` 없음, `X-User-Id` 없음, ID 전 `/v1` 요청 0(`AC6-1`). ID 뒤에도, 보기 셋을 돌고 사용자를 바꿔도 `health`는 1번(8장 "사용자를 바꿔도 다시 읽지 않는다") |
| `page.route`로 바꾼 응답 7가지 | PR 본문 방법 | 200 `practice`(대조군)만 보이고, 200 `real`·200 `unknown`·200 `llm_mode` 없음·**500인데 몸통은 `practice`**·200 JSON 아님·네트워크 실패는 숨김(8장 "응답이 200이고"). 일곱 경우 모두 보내기·AI 표시·할 일 보기·알림과 기록 보기가 그대로 동작 |
| 실제 어댑터 서버 | CLAUDE.md "실제 어댑터를 키 없이": `tests/llm_wire.py` `Wire`로 실제 어댑터(모델 `llm_wire.TEST_MODEL`)를 넣은 uvicorn 서버를 테스트 파일 안 픽스처로 띄움 | `/health`가 `{"status":"ok","llm_mode":"real"}`, 표시 숨김. 화면에서 보내 실제 어댑터 답이 보이고(어댑터 요청 본문의 `model`이 그 값인지 준비 확인), 보기 셋과 이용 안내를 열 때마다 `page.content()`에 모델 값 없음, `/health` 응답에도 없음. 모델 값은 상수에서 읽고 글자로 적지 않음(14장) |
| 이용 안내 위치(5b 남은 위험) | 화면 계산값 | 넓은 화면과 390px 모두 대화 상자 `top` = `header.topbar` 아래 끝 + 8(±1.5px), 상단 바 고지와 연습 모드 표시를 가리지 않음(`elementFromPoint`), 390px에서 대화 상자 아래 끝이 아래 탭 위이고 탭 셋을 가리지 않음. 넓게 열고 닫은 뒤 390px로 줄여 다시 열면 새 상단 바 높이로 다시 계산됨(열 때마다, W-24) — `test_spec_3_5_guide_opens_topbar_bottom_plus_8_without_covering_notice[wide\|narrow-390]`, `test_spec_3_5_guide_top_is_recomputed_on_every_open` |
| 상단 바 버튼 테두리(5b R-3) | 화면 계산값 | 2장 `AC20-5` 대비 행. Dev 단위 테스트(`test_design_tokens.py`, 토큰 값으로 계산)와 따로, 실제 그려진 색으로 확인 |

### 4. 바뀐 기존 화면 테스트 대조 (spec 14.1, I-28)

`git diff origin/main...ccf4a38 -- tests/ui`에서 지운 줄을 모두 보고, 테스트 함수 삭제·이름 바꿈·건너뛰기·xfail이 없음을 확인했다.

| 파일 | 바뀐 것 | 14.1 근거 | 판단 |
| --- | --- | --- | --- |
| `ac6_helpers.py` | `show_view(page, name)` 추가(`#view-nav` 안 탭 이름, 고른 뒤 `aria-selected=true` 확인) | "도우미 추가", SQ-9 | 맞음 |
| `kan42_helpers.py`, `qa_kan42_helpers.py` | `activity_dialog()`·`activity_rows()`를 `#activity-section` 기준으로 | "`#activity-section` 기준" | 맞음 |
| `test_ac15_activity_view.py`, `test_qa_ac15_activity.py` | 여는 도우미 `#tab-records`, 닫는 도우미 `#tab-chat`, "활동 기록 닫기" 버튼 줄 지움 | "여는 도우미는 `#tab-records`, 닫는 도우미는 `#tab-chat`" | 맞음. 기대(`to_be_visible`·`to_be_hidden`, 행 수, 처음부터 다시 읽음, 늦은 응답)는 그대로 |
| `test_ac14_ai_notice.py::test_ac14_2_*` | 보기 탭으로 할 일·알림과 기록을 돎(고지 보임 확인 한 줄 더함), "한 번에 하나만" `to_be_hidden` 한 줄 지움 | 준비 바뀜 + "기대 바뀜: 그 줄을 지운다. 이용 안내가 열린 동안 고지가 가려지지 않는 기대는 남는다" | 맞음. 고지가 활동 기록 칸 위에 있다는 위치 비교도 남음 |
| `test_qa_ac14_notice.py::test_ac14_2_notice_stays_in_every_view` | 보기 셋을 돎, 닫기는 `show_view(page, "대화")` | "모든 보기를 보기 탭 셋으로 돎" | 맞음 |
| `test_ac6_3_todo_refresh.py`, `test_ac9_todo_edit_delete.py`, `test_ac13_screen.py`, `test_kan25_polish.py`, `test_kan28_screen.py`, `test_kan39_todo_race.py`, `test_todo_edit_delete_behaviour.py` | 할 일을 누르거나 보기 전에 `show_view(page, "할 일")`. `test_ac9`·`test_ac13`의 보내는 테스트 3개는 보내기 전에 `show_view(page, "대화")` | "준비만 바뀜: … 전에 `show_view(page, "할 일")`" | 맞음. 추가한 줄만 있고 기대 줄은 바뀜 0. "대화"로 돌아가는 줄은 같은 준비의 짝(대화 보기에서만 입력창을 누를 수 있음)이라 14.1 범위 안으로 봄 |
| `test_smoke.py::test_narrow_screen_stacks_panels` | 600px에서 위치 비교를 지우고 "대화 목록" 접힘·`#toggle-conversations`로 열림 확인 | "기대 바뀜: 접혀 있음과 `#toggle-conversations`로 열림을 본다" | 맞음(이름 그대로) |
| `test_spec_behaviour.py` | 할 일 확인 전에 `show_view(page, "할 일")` 2곳, 기대 바뀜 0 | **14.1 5c 행에 없음**(14.1은 이 파일을 6a 행에만 둠) | 바뀐 내용은 7개 파일 행과 같은 꼴의 준비만이지만 근거 목록에 빠짐 → spec 질문 SQ-5c-1 |
| `tests/api/test_web_static.py`, `tests/unit/test_design_tokens.py` | Dev 로컬 테스트 추가만(기존 기대 바뀜 없음) | 14장 로컬 행 | QA는 내용을 읽지 않음(qa 1장) |

### 5. Dev 열린 질문 (b) 탭 글자 위치

spec 11장 제목은 "화면 문구 (`messages.js`에 더하는 것)"이고 첫 행이 `VIEW_LABELS` "대화 / 할 일 / 알림과 기록"이다. 같은 표의 마지막 행 "그 밖 화면 글자(HTML에 그대로)"에는 보기, 입력창으로 건너뛰기, 대화 목록(서랍 버튼), 알림, 활동 기록만 있고 탭 이름은 없다. 머리말은 상수 이름만 예시로 두고 문구는 정한 값이라고 한다. 따라서 spec은 탭 글자를 `messages.js`에 두도록 적고 있고, PR 본문이 밝힌 `index.html` 고정 글자는 그와 다르다 → spec 질문 SQ-5c-2. 화면에 보이는 글자는 spec 3.6 표·11장과 같다(`test_ac20_1_*`가 접근성 이름으로 확인). QA는 `messages.js`를 읽지 않았고 위치는 PR 본문의 Dev 설명에 기댄다.

### 6. spec 질문 (G4 차단, 리드 판단 필요)

| ID | 질문 | QA 제안 |
| --- | --- | --- |
| SQ-5c-1 | `tests/ui/test_spec_behaviour.py`가 5c에서 준비 단계(`show_view(page, "할 일")` 2곳)를 더했는데 14.1의 5c 행 목록에 없다(Dev 질문 (a)). 기대는 바뀌지 않았다 | 14.1의 "준비만 바뀜" 7개 파일 행에 이 파일을 더한다(Review 정리). 코드·테스트 바뀜 불필요 |
| SQ-5c-2 | 보기 탭 글자를 spec 11장대로 `messages.js` 상수로 두나, 지금처럼 `index.html` 고정 글자로 두나(Dev 질문 (b)) | 둘 다 화면 동작은 같다. 11장 표에서 `VIEW_LABELS`를 "그 밖 화면 글자(HTML에 그대로)" 행으로 옮기는 spec 정리가 가장 작다. 상수로 옮기기로 하면 Dev가 6a 전에 고친다 |

### 7. 남은 위험

- Dev (f): 사용자를 바꾼 뒤 이전 사용자의 활동 기록 행이 숨은 "알림과 기록" 보기 DOM에 남는다(다음에 들어갈 때 다시 읽음). 보이지는 않지만 다시 들어간 직후 응답이 오기 전 잠깐 보일 수 있는지는 확인하지 않았다(4.3 "첫 응답 전" 상태가 목록을 비우는지 spec이 정하지 않음). Review 판단.
- `AC20-3`(아바타 상태), `AC20-4` 스트리밍 경로, `AC20-5` 알림 끄기는 6a·6b 몫이라 이 PR에서 보지 않았다.
- 화면 테스트는 로컬 브라우저가 없어 CI로만 판정했다. QA 첫 push(`6470a68`)에서 `is_uncovered`가 화면 밖 좌표를 받아 실패한 1건은 테스트 결함(문서 끝까지 내리지 않음)이라 QA가 고쳤다(`e65ad82`).

### 8. 실행 명령과 숫자

| 무엇 | 명령 | 결과 |
| --- | --- | --- |
| 화면 제외 전체(로컬, QA 커밋 포함) | `uv run pytest -q -m "not ui and not perf"` | 1,053 passed, 2 skipped(QA는 로컬 테스트를 더하지 않음) |
| QA 화면 테스트 수집 | `uv run pytest -m ui --collect-only tests/ui/test_qa_ac20_5c_layout.py tests/ui/test_qa_ac20_5c_narrow.py tests/ui/test_qa_ac18_3_practice_badge.py` | 32개(17 + 4 + 11) |
| 화면(CI `ui`) | `uv run pytest -m ui` | Dev head `ccf4a38`: 174 passed. QA 첫 push `6470a68`: 205 passed 1 failed(테스트 결함). QA 테스트 고친 뒤 `e65ad82`: **206 passed**(Dev 174 + QA 32) |
| 린트 | `uv run ruff check .`, `uv run ruff format --check .` | 통과 |

애플리케이션 코드와 Dev의 새 화면 테스트(`test_ac20_design.py`, `test_ac18_practice_badge.py`)는 읽지 않았다. 바뀐 기존 테스트는 4장 대조를 위해 diff만 읽었다. 새 공통 도우미는 `tests/ui/qa_kan48_helpers.py`(선택자, 가로 스크롤·초점·대비 계산).

### 9. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/41 |
| CI (QA 첫 push `6470a68`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49368248099 (`test` success, `ui` 205 passed 1 failed: 테스트 결함), build https://github.com/psk84/sdlc-prototype1/actions/runs/49368247903 |
| CI (QA 테스트 고친 뒤 `e65ad82`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49369058366 (`test` 1,053 passed 2 skipped, perf 1 passed, `ui` **206 passed**), build https://github.com/psk84/sdlc-prototype1/actions/runs/49369058331 |
| CI (이 보고서 커밋) | 문서만 바뀜. 결과는 Jira 코멘트와 G4 보고에 적음 |
| 테스트 리포트 | CI `allure-report` 작업 산출물 |

## PR 6a 스트리밍 표시 (PR #44)

### 1. 결론

**6a 몫 AC 모두 통과, 코드 결함 0, 하네스 요청 0, spec 질문 2(둘 다 문서 정리, 코드·테스트 바뀜 불필요).** spec 질문이 열려 있어 qa 3장 8항대로 G4 자동 통과는 하지 않고 리드 판단을 기다린다. 인수 테스트 43개(`tests/ui/test_qa_ac22_6a_stream.py` 35개, `tests/ui/test_qa_ac20_3_avatar.py` 8개)와 공통 도우미 `tests/ui/qa_kan48_stream_helpers.py`를 더했다. 기준은 기획서 `AC22-3`(화면)·`AC22-4`·`AC22-5`·`AC22-6`·`AC20-3`·`AC6-4`·`AC20-4`(스트림 경로), spec KAN-48 3.7·5장·9장·10.2 (라)·12.3, KAN-46 spec 6장. CI `ui` 265 passed(Dev 222 + QA 43), `test` 1,203 passed 3 skipped.

### 2. AC 표

| AC / 항목 | 테스트 (`tests/ui/`, CI `ui`) | 결과 | 비고 |
| --- | --- | --- | --- |
| `AC22-6` 아바타 상태와 답 글자가 차례로, 끝나면 저장된 답(AI 표시) | `test_qa_ac22_6a_stream.py::test_ac22_6_real_stream_shows_user_draft_status_and_text_then_saved_answer`, `::test_ac22_6_done_shows_saved_text_and_rereads_lists_always`, `::test_spec_5_3_events_after_done_in_same_body_are_ignored` | 통과 | 실제 서버(가짜 LLM, `HeldDeltas`로 `done` 전에 멈춤): 보내자마자 `li.draft.draft-user`(W-5), `text`가 `li.draft.draft-assistant`에 이어 붙음, 아바타 `answering`·"답 쓰는 중", 초안은 `.message` 아님. 놓으면 초안 0, 저장된 두 메시지, 답에 "AI 답변", 흘려 받은 글자는 없음(6.5 규칙 5), 입력창 비움, 아바타 `idle`. 가짜 SSE `text` "임시" → `done` "저장본"이면 "저장본"만. `done` 뒤 같은 몸통의 `text`·`error`는 무시 |
| `AC22-6` W-6 `status`에서 비서 초안 지움 | `::test_w6_status_clears_assistant_draft_in_tool_round`, `::test_spec_5_2_status_before_text_makes_no_assistant_draft` | 통과 | 실제 서버 도구 왕복(add_todo): 상태 `idle → thinking → answering → writing → thinking → answering`, 초안은 마지막 호출 글자 "추가했어요"만. `status`만 온 동안 비서 초안 말풍선을 만들지 않음(5.2) |
| `AC22-6` W-7 `done` 뒤 늘 다시 읽기(6a 몫) | `::test_ac22_6_done_shows_saved_text_and_rereads_lists_always`, `::test_w7_w23_approval_phase_then_idle_and_approval_area_reread` | 통과 | `todos_changed=false`, `approvals_created=0`이어도 대화 목록, 할 일 목록, 오늘 요약(`/v1/todos/briefing`), 승인 목록을 다시 읽음. 실제 서버 delete_todo(ASK) 뒤 승인 영역에 1줄. 다가오는 알림 다시 읽기는 6b(아래 4장 7) |
| `AC22-4` 화면은 흘려 받은 글자를 지우고 입력한 문장을 남김 | `::test_ac22_4_error_event_clears_drafts_keeps_input_and_rereads_nothing[4]`, `::test_ac22_4_real_llm_failure_after_tool_round_keeps_input_and_saves_nothing` | 통과 | `error` `LLM_UNAVAILABLE`·`DAILY_LIMIT_EXCEEDED`·`INTERNAL_ERROR`는 정책서 8장 문구, 모르는 코드는 `INTERNAL_ERROR` 문구(5.2). 초안 0, "반쯤" 없음, 입력창 그대로, `.message` 수 그대로, 아무것도 다시 읽지 않음. 실제 서버(첫 왕복 뒤 실패)도 같고 저장된 메시지 0 |
| `AC22-3`(화면) 스트림 전 오류 | `::test_ac22_3_pre_stream_json_error_shows_policy_text_and_keeps_input[400,409,429,500]`, `::test_ac22_3_pre_stream_401_returns_to_id_dialog`, `::test_ac22_3_real_409_while_another_send_holds_the_user`, `::test_spec_5_3_200_without_event_stream_type_is_internal_error_not_disconnect` | 통과 | 5.5 표대로 문구, 입력창 그대로, 다시 시도 없음(스트림 요청 1번, 5.7), 다시 읽기 없음. 401은 ID 대화 상자. 실제 409: 다른 탭(공개 API)이 가짜 LLM에서 멈춘 동안 화면에서 보내면 `SEND_IN_PROGRESS` 문구. 200인데 `Content-Type`이 `text/event-stream`이 아니면 `INTERNAL_ERROR`, 끊김 확인 읽기 없음(5.3-2). 404·네트워크 실패는 기존 `test_spec_behaviour.py`가 덮음 |
| `AC22-5` 끊겨도 답은 저장되어 목록에 보임 | `::test_ac22_5_real_server_disconnect_then_saved_answer_appears`, `::test_ac22_5_read_failure_then_recheck_finds_saved_answer_trimmed_and_failed_read_retried`, `::test_ac22_5_recheck_works_when_conversation_is_created_by_this_send` | 통과 | 실제 서버 응답의 첫 묶음만 넘김(spec 14장 방법): 초안 0, 아바타 `checking`·"답을 확인하는 중", `#typing` 보임, 잠김 → 저장된 답(AI 표시), 입력창 비움, 다시 읽기. 읽기 실패(`reader.read()` 오류, 5.3-8) 뒤 첫 확인 읽기가 500이면 문구 없이 다음 회차(5.6-6), 앞뒤 공백을 뺀 같은 문장이면 저장 확인(5.6-3). 대화를 이 보내기에서 만든 경우도 확인됨 |
| `AC22-5` 확인 일정과 포기(W-8) | `::test_w8_recheck_schedule_skips_overlap_and_gives_up_after_65_seconds`, `::test_ac22_5_recheck_ignores_known_message_and_other_text_then_gives_up` | 통과 | `page.clock`: 1.9초 0번, 2.1초 1번, 둘째 읽기 응답을 붙잡으면 12.1초 회차를 건너뜀, 이어서 5초마다, 62.1초까지 12번, 61.9초에는 문구 없음, 65.1초 `LLM_UNAVAILABLE` 문구·입력창 그대로·`idle`, 그 뒤 읽기 없음. 보내기 전부터 있던 같은 글자 메시지(`knownIds`)와 새 메시지지만 글자가 다른 것은 저장 확인으로 보지 않음 |
| `AC22-5` 확인 중 잠김, 401, 사용자 바뀜 | `::test_ac22_5_locked_while_checking`, `::test_spec_5_6_401_while_checking_returns_to_id_dialog`, `::test_spec_5_6_user_change_stops_checking` | 통과 | 버튼 잠김, 입력창 읽기 전용, Enter로 다시 보내지 않음. 확인 읽기 401이면 ID 대화 상자. 사용자를 바꾸면 그 뒤 70초 동안 이전 대화 읽기 0, 문구 없음 |
| 5.3 SSE 읽기 규칙, W-9 | `::test_spec_5_3_parser_rules_crlf_comments_split_bytes_seq_unknown_and_close`, `::test_w9_no_bytes_for_45_seconds_is_disconnect_and_keepalive_resets_it` | 통과 | keepalive 주석, 묶음 안 주석 줄, `\r\n`·`\r` 줄끝, 한글을 바이트 중간에서 자름(깨진 글자 없음), 같은·작은 `seq` 버림, 모르는 이벤트 무시, JSON 아닌 묶음 버림, `data` 줄 여럿은 `\n`으로 이음, 조각 경계에 걸친 묶음, `done`이면 읽기를 닫음. 44초 무소식은 그대로, keepalive가 감시를 다시 재고, 바이트 없이 45초를 넘기면 `checking` |
| 5.3-10 사용자 바꾸면 끊고 그리지 않음 | `::test_spec_5_3_10_user_change_aborts_stream_and_draws_nothing` | 통과 | `fetch`의 `signal`이 abort됨, 새 사용자 화면에 초안·이전 문장 없음, 3초 뒤에도 끊김 확인으로 가지 않음 |
| W-22, 10.2 (라) 초안은 보낸 대화에 묶임 | `::test_w22_drafts_stay_with_their_conversation`, `::test_race_d_done_after_switch_is_not_appended_but_lists_reread` | 통과 | 다른 대화를 고르면 초안 숨김, 돌아오면 다시 보임. 다른 대화가 열린 채 `done`이면 그 대화에 붙이지 않고 다시 읽기는 함, 보낸 대화를 열면 저장된 답 |
| `AC6-4` 보내는 동안 잠김 | `::test_ac6_4_locked_while_streaming_and_enter_does_not_send_again` | 통과 | 버튼 잠김, 입력창 읽기 전용, "답하는 중…", Enter로 다시 보내지 않음(스트림 요청 1번) |
| `AC20-4` 스트림 경로도 같은 출처 | `::test_ac20_4_streaming_send_makes_only_same_origin_requests` | 통과 | 5c에서 남긴 스트리밍 부분 |
| spec 1장 화면은 스트림 경로로 보냄 | `::test_spec_1_send_uses_stream_route_not_sync_route` | 통과 | 동기 `POST …/messages` 0번(PR 질문 2) |
| 5.2 아래 끝일 때만 따라감 | `::test_spec_5_2_draft_follows_only_when_at_bottom` | 통과 | 메시지 24개, 1280×900. 아래 끝에서 초안이 자라면 초안 끝이 감싼 스크롤 칸 안에 보임, 메시지 목록을 위로 올린 뒤에는 초안이 자라도 `scrollTop` 그대로(PR 질문 3) |
| `AC20-3` 진행 상태가 바뀌면 아바타 표시와 글자가 바뀜 | `test_qa_ac20_3_avatar.py::test_ac20_3_avatar_state_and_label_follow_every_phase_in_order`, `::test_w10_same_label_in_a_row_is_not_written_again`, `::test_spec_5_4_live_regions`, `::test_unknown_phase_keeps_avatar_in_a_known_state_and_send_finishes` | 통과 | phase 다섯을 차례로 받으면 `data-state`와 상태 글자가 3.7·11장 표 순서 그대로, 끝나면 `idle`·"준비됐어요". 같은 phase가 연달아 오면 글자를 다시 넣지 않음(W-10). `#avatar-status` `role=status`, `#stream-list` `aria-live=off`, `#message-list` `aria-live=polite` |
| `AC20-3` 움직임 줄이기면 움직이지 않음, 상태마다 모양이 다름 | `::test_spec_3_7_every_state_moves_without_reduced_motion`, `::test_ac20_3_reduced_motion_avatar_never_moves_and_each_state_looks_different`, `::test_ac20_3_reduced_motion_states_and_labels_still_change`, `::test_spec_3_7_reduced_motion_nothing_on_screen_moves_while_streaming` | 통과 | 보통은 일곱 상태 모두 움직임이 있음(대조군). `reduce`면 아바타와 그 안 요소의 `animation-name` 모두 `none`, `transition-duration` 0. 일곱 정지 모양이 서로 다르고 3.7 표대로 `idle`은 고리·점 숨김, `thinking`은 점 3개 보임, `reading`·`writing`·`checking`은 고리 보임(`reading`은 점선), `approval`은 몸통 칠이 `idle`과 다름, `answering`은 바깥 빛이 `idle`과 다름. 흐름에서 상태·글자는 그대로 바뀜. 스트리밍 중 문서 전체 요소에 움직임·전환 없음 |
| 5.1-7 끝나면 입력창에 초점 | 위 테스트의 `_expect_idle_after_end` | 통과 | `done`, `error`, 스트림 전 오류, 끊김 성공·포기 뒤 `document.activeElement`가 `#message-input`. 대화 줄을 누른 뒤 끝난 경우는 보지 않음(SQ-6a-2) |

`AC20-5` 알림 끄기, 10.2 (가)·(나)·(다), W-7의 다가오는 알림은 6b 몫이라 보지 않았다(4장 7).

### 3. 바뀐 기존 화면 테스트 대조 (spec 14.1, I-28)

`git diff origin/main...803cd22 -- tests/`에서 지운 줄은 4줄이고 모두 아래 표에 있다. 테스트 함수 삭제·이름 바꿈·건너뛰기·xfail 없음.

| 파일 | 바뀐 것 | 14.1 근거 | 판단 |
| --- | --- | --- | --- |
| `test_spec_behaviour.py::test_network_error_shows_internal_text_and_keeps_input`, `::test_not_found_when_sending_refreshes_list_clears_selection_and_keeps_input` | `page.route` 패턴을 `…/messages/stream`으로 | 6a 행 "준비만 바뀜" | 맞음 |
| `test_spec_behaviour.py::test_internal_error_shows_policy_text_and_keeps_input` | `monkeypatch` 대상 `chat.send` → `chat.run`, 기대 그대로 | **14.1에 없음**(PR 질문 5) | 준비만 바뀐 같은 꼴이지만 근거 목록에 빠짐 → SQ-6a-1. 이 바꿈으로 이 테스트는 HTTP 500이 아니라 `error` 이벤트 `INTERNAL_ERROR`를 보게 됐다. 스트림 전 500은 QA `test_ac22_3_pre_stream_json_error_shows_policy_text_and_keeps_input[500]`이 덮는다 |
| `test_ac20_design.py` | 머리말 한 줄, `AC20-3` 테스트 추가 | 14장 `AC20-3` 행 | 맞음(기존 기대 바뀜 없음) |
| `tests/api/test_web_static.py`, `tests/unit/test_web_stream.py`, `tests/ui/test_ac22_stream_screen.py`, `tests/ui/test_kan48_races.py`, `tests/ui/stream_helpers.py` | Dev 테스트·도우미 추가만 | 14장 | QA는 도우미(`stream_helpers.py`)만 읽고 나머지 내용은 읽지 않음 |

### 4. Dev PR 질문 판단

| # | Dev 질문 | 판단 | 근거 |
| --- | --- | --- | --- |
| 1 | 사용자 중지 버튼 없음 | 괜찮음 | spec 5장·12.3에 중지 버튼이 없고 끊기는 때는 사용자 바뀜뿐(5.3-10). 넣으면 spec 밖 동작 |
| 2 | 동기 `api.sendMessage`를 남기고 화면에서 안 씀 | 괜찮음(Review 판단) | 화면은 스트림 경로만 부름(`test_spec_1_send_uses_stream_route_not_sync_route`). spec 1장은 대체 경로를 두지 않는다. 쓰지 않는 함수를 지울지는 코드 정리라 Review 몫 |
| 3 | 초안 목록 `max-height: 40vh` 따로 스크롤, 끝일 때만 따라감 | 괜찮음 | 5.2는 높이를 정하지 않고 "아래 끝일 때만 따라감, 올려 읽는 중이면 따라가지 않음"만 정한다. 두 동작 모두 통과(`test_spec_5_2_draft_follows_only_when_at_bottom`) |
| 4 | 모르는 `status` phase는 아바타 그대로, 초안 지움 | 괜찮음 | 서버 계약(KAN-46 6.4)은 phase 다섯만 보낸다. 화면은 3.7의 일곱 상태 밖으로 가지 않고 글자도 짝이 맞으며 보내기가 정상 끝남(`test_unknown_phase_…`). 초안을 지우는 것은 5.2 "`status`면 초안 지움"과 같은 쪽이다. spec에 한 줄 적을지는 선택(질문으로 올리지 않음) |
| 5 | `test_spec_behaviour.py` monkeypatch 바꿈이 14.1에 없음 | **spec 질문 SQ-6a-1** | 3장. 5c의 SQ-5c-1과 같은 꼴 |
| 6 | 이 보내기에서 대화를 만들면 `knownIds`가 비어 있음 | 괜찮음 | 5.1-3은 "지금 메시지 목록의 id 집합"이고 새 대화는 메시지가 없으니 빈 집합이 맞다. 저장 확인도 됨(`test_ac22_5_recheck_works_when_conversation_is_created_by_this_send`) |
| 7 | W-7 알림 다시 읽기와 10.2 (가)(나)(다)를 6b로 | 괜찮음 | 18.1이 6a를 "5장, 3.7 아바타 상태", 6b를 "6·7장, 10장 나머지"로 나눈다. 다가오는 알림(`/v1/reminders`), 폴링(`reminderSeq`), 해볼 만한 일(`ideaSeq`)은 6b에 생긴다. (가)의 `conversationSeq`(새로 더함)도 10.2 표 행이라 6b QA에서 본다. 6a 몫인 (라) `done`은 통과 |

### 5. spec 질문 (G4 차단, 리드 판단 필요, 둘 다 문서만)

| ID | 질문 | QA 제안 |
| --- | --- | --- |
| SQ-6a-1 | `tests/ui/test_spec_behaviour.py::test_internal_error_shows_policy_text_and_keeps_input`의 `monkeypatch` 대상이 `chat.send`에서 `chat.run`으로 바뀌었는데 14.1의 6a 행에 없다(Dev 질문 5). 기대는 그대로 | 14.1 6a 행에 "`test_internal_error_…`: 준비만 바뀜(실패를 넣는 자리를 `chat.run`으로, 스트림 경로가 부름)"을 더한다(Review 정리). 스트림 전 500은 QA 테스트가 따로 덮는다 |
| SQ-6a-2 | spec 5.1-7은 "끝: … 입력창에 초점"인데, 6a는 5c Review R-5 제안대로 "초점이 아직 입력창·보내기 버튼·`body`일 때만" 입력창으로 보낸다(CLAUDE.md 3장 6a 줄. PR 본문은 "보낸 뒤 입력창으로 초점 되돌림(5c R-5)"만 적음). 보내는 동안 사용자가 다른 곳(대화 줄, 보기 탭)으로 옮긴 초점은 뺏지 않는다 | R-5 조건이 키보드 사용자에게 낫다. 5.1-7에 그 조건을 적는다(Review 정리). QA는 보내기 버튼·입력창에서 보낸 경우만 확인했다 |

### 6. 남은 위험

- `FETCH_STUB`(도우미 머리말)은 화면이 스트림 경로에 부르는 `fetch`의 응답 자리만 테스트가 쥔 `ReadableStream`으로 바꾼다. 화면이 `fetch` 대신 다른 방법으로 읽게 바뀌면 이 테스트들이 먼저 실패해 알려 준다. 실제 서버 경로는 실제 서버 테스트 11개가 따로 덮는다.
- 아바타 정지 모양은 상태마다 `data-state`를 직접 바꿔 계산된 스타일로 봤다(눈으로 본 그림 비교는 아님). 흐름에서 `data-state`가 바뀌는지는 따로 확인했다.
- 끊김 확인 기한 65초는 서버 `LLM_TIMEOUT_SECONDS`를 따라가지 않는다(spec 20.2, 기존 위험).
- 첫 push(`ac8b8da`)의 화면 실패 12개는 모두 테스트 결함이라 QA가 고쳤다(`b9efbb3`): 빈 입력에서 보내기 버튼이 잠기는 기존 동작(AC6-4)을 끝 상태 확인에 넣지 않음 9개, 조각 끝 `\r`(다음 `\n`을 기다릴 수 있음)로 묶음을 끝낸 읽기 규칙 준비 1개, 새 대화 선택을 기다리지 않음 2개(W-22·(라)), 창 전체 높이로 따라감을 본 확인 1개(배치가 바닥글까지 창보다 길어 스크롤 칸 기준으로 바꿈, 1280×900).

### 7. 실행 명령과 숫자

| 무엇 | 명령 | 결과 |
| --- | --- | --- |
| 화면 제외 전체(로컬, QA 커밋 포함) | `uv run pytest -q -m "not ui and not perf"` | 1,203 passed, 3 skipped(QA는 로컬 테스트를 더하지 않음) |
| QA 화면 테스트 수집 | `uv run pytest -m ui --collect-only tests/ui/test_qa_ac22_6a_stream.py tests/ui/test_qa_ac20_3_avatar.py` | 43개(35 + 8) |
| 화면(CI `ui`) | `uv run pytest -m ui` | Dev head `803cd22`: 222 passed. QA 첫 push `ac8b8da`: 253 passed 12 failed(테스트 결함). 고친 뒤 `b9efbb3`: **265 passed**(Dev 222 + QA 43) |
| 린트 | `uv run ruff check .`, `uv run ruff format --check .` | 통과 |

애플리케이션 코드(`app/**`, 화면 HTML·JS·CSS)와 Dev의 새 화면 테스트(`test_ac22_stream_screen.py`, `test_kan48_races.py`, `test_ac20_design.py`의 6a 부분)는 읽지 않았다. 하네스로는 `tests/ui/stream_helpers.py`, `tests/ui/conftest.py`, CLAUDE.md "가짜 어댑터 사용법", 가짜 LLM의 `FakeStep` 칸 정의(`app/adapters/outbound/llm/fake.py` 머리 부분, 하네스 표가 가리키는 곳)만 읽었다. 바뀐 기존 테스트는 3장 대조를 위해 diff만 읽었다. 초점 조건(SQ-6a-2)은 CLAUDE.md 3장과 `docs/review/KAN-48/review.md` 5c R-5 줄에서 확인했다.

### 8. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/44 |
| CI (Dev head `803cd22`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49398891619 (`test`, `ui` 222 passed, `allure-report` success), build https://github.com/psk84/sdlc-prototype1/actions/runs/49398891618 |
| CI (QA 첫 push `ac8b8da`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49402745802 (`test` success, `ui` 253 passed 12 failed: 테스트 결함) |
| CI (QA 테스트 고친 뒤 `b9efbb3`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49404203045 (`test` 1,203 passed 3 skipped, perf 1 passed, `ui` **265 passed**), build https://github.com/psk84/sdlc-prototype1/actions/runs/49404202710 |
| CI (이 보고서 커밋) | 문서만 바뀜. 결과는 Jira 코멘트와 G4 보고에 적음 |
| 테스트 리포트 | CI `allure-report` 작업 산출물 |

## PR 6b-1 할 일 줄 알림과 해볼 만한 일 (PR #48)

### 1. 결론

> 다시 확인(9장, head `824304a`): **G4 통과.** 아래 1~8장은 첫 확인(head `53f75c7`) 기록이다.

**G4 통과 못 함. 6b-1 몫 AC 중 `AC19-3`에 코드 결함 1(D-6b1-1), spec 질문 2(둘 다 문서만), 하네스 요청 0.** `AC21-1`(화면: 할 일 줄)과 `AC21-8`(할 일 줄 시각·끄기)은 통과했다. 인수 테스트 49개(`tests/ui/test_qa_ac19_3_6b1_ideas.py` 21개, `tests/ui/test_qa_ac21_6b1_todo_reminder.py` 20개, `tests/ui/test_qa_kan48_6b1_ideas_races.py` 8개)와 공통 도우미 `tests/ui/qa_kan48_6b_helpers.py`를 더했다. CI `ui` 326개 중 324 통과, 2 실패(둘 다 D-6b1-1, 실패하는 테스트를 그대로 커밋). `test` 1,688 passed 3 skipped. 범위는 PR 본문과 리드 범위대로 6b-1만이다. 다가오는·최근 알림 칸, 폴링, 배지, W-7의 다가오는 알림 다시 읽기, 정적 파일 목록 같음은 6b-2 몫이라 보지 않았다. 함께 보이는 PR #47(KAN-49 3c) 커밋 셋은 따로 검토 중이라 보지 않았다.

### 2. AC 표

| AC / 항목 | 테스트 (`tests/ui/`, CI `ui`) | 결과 | 비고 |
| --- | --- | --- | --- |
| `AC19-3` 빈 대화에 해볼 만한 일 3개(W-12 대화 없는 첫 화면 포함) | `test_qa_ac19_3_6b1_ideas.py::test_ac19_3_first_screen_without_conversations_shows_greeting_and_server_ideas`, `::test_spec_9_no_chips_until_response_then_drawn`, `::test_spec_6_2_draws_what_it_gets_as_plain_text` | 통과 | 인사 `h2` "무엇을 도와드릴까요?", `#idea-chips` `role=group` 이름 "해볼 만한 일", 칩 글자·`data-idea-id`가 서버 `GET /v1/ideas` 순서 그대로. 응답 전에는 칩 없음. 2개가 오면 2개, 글자는 마크업이 되지 않음(POL-22). 화면을 여는 것만으로 쓰기 요청 없음 |
| `AC19-3` 누르면 입력창에 채우고 보내지 않음 | `::test_ac19_3_tap_fills_prompt_replacing_text_focus_end_and_sends_nothing`, `::test_ac19_3_keyboard_tab_reaches_chips_before_input_and_enter_space_fill` | 통과 | 쓰던 글을 `prompt`로 바꿈, 글자 수 표시가 같은 값을 직접 넣었을 때와 같음, 초점·커서는 입력창 끝, 쓰기 요청 0(대화도 만들지 않음), 메시지 0. 칩 3개는 Tab 정지점이고 입력창 앞(3.8). Enter·Space 모두 채움 |
| `AC19-3` 메시지가 있으면·보낸 뒤 숨김 | `::test_ac19_3_conversation_with_messages_shows_no_empty_chat_and_never_reads_ideas`, `::test_ac19_3_hidden_after_message_is_sent` | 통과 | 메시지 있는 대화만 열면 `#chat-empty`가 보이지 않고 `GET /v1/ideas`도 0번(6.2). 빈 대화를 고르면 보이고 돌아오면 숨음(10.1). 실제 서버로 보내면 숨음 |
| `AC19-3` 실패면 칩만 숨김(W-11) | `::test_ac19_3_failure_hides_chips_keeps_greeting_without_text[500,400,404,429,abort,not-json]`, `::test_spec_6_2_401_goes_to_user_id_dialog` | 통과 | 인사는 남고 칩 없음, `#notice` 문구 없음. 다른 대화로 갔다가 빈 대화가 다시 보이면 다시 읽어 칩이 보임. 401은 사용자 ID 대화 상자 |
| 5.1-3·5.7·9장 보내는 동안 숨김, 실패 뒤 다시 읽기 | `::test_spec_5_7_empty_chat_hidden_while_sending_and_back_with_reread_after_error` | 통과 | 스트림을 붙잡은 동안 `#chat-empty` 숨김. `error`로 끝나 여전히 비었으면 다시 보이고 `GET /v1/ideas`를 다시 읽음 |
| 10.1 새 대화 → 해볼 만한 일 | `::test_spec_10_1_new_conversation_opens_empty_chat_with_chips_and_rereads_ideas` | 통과 | 메시지 있는 대화에서 새 대화를 만들면 다시 읽고 칩 3개 |
| 10.1 새 대화 → 해볼 만한 일(대화 없는 첫 화면에서) | `::test_spec_10_1_new_conversation_from_first_screen_rereads_ideas` | **실패(D-6b1-1)** | 첫 화면에서 새 대화를 만들면 다시 읽지 않는다 |
| `AC19-3`·10.2 (라) 첫 화면 응답이 새 대화를 연 뒤 도착 | `test_qa_kan48_6b1_ideas_races.py::test_race_d_first_screen_response_after_new_conversation_still_shows_chips` | **실패(D-6b1-1)** | 새 빈 대화에 칩이 끝내 0개 |
| 10.2 (가) `ideaSeq` 응답 역순 | `::test_race_a_ideas_two_requests_only_last_response_is_drawn[newer_first,older_first]` | 통과 | 빈 대화 둘을 차례로 열어 요청 둘을 붙잡고 어느 순서로 놓아도 마지막 요청 것만. 먼저 놓은 옛 응답은 그 사이에도 그리지 않음 |
| 10.2 (라) 대화 전환·메시지 생김 뒤 늦은 응답 | `::test_race_d_ideas_after_switch_to_conversation_with_messages_not_drawn`, `::test_race_d_ideas_after_message_appeared_not_drawn` | 통과 | 그리지 않음. 빈 대화로 돌아오면 다시 읽어 그림 |
| 사용자 바꾸기 뒤 이전 사용자 응답 | `::test_race_user_switch_old_users_ideas_never_drawn[old_user_first,new_user_first]`, `::test_race_user_switch_to_user_with_messages_old_ideas_not_drawn` | 통과 | 새 사용자의 응답만 그림. 새 사용자 첫 대화에 메시지가 있으면 아무것도 그리지 않고 읽지도 않음 |
| `AC6-1` ID 전 요청 없음 | `test_qa_ac19_3_6b1_ideas.py::test_ac6_1_no_ideas_request_and_no_empty_chat_before_user_id` | 통과 | ID 전 `GET /v1/ideas` 0, ID를 넣은 뒤 읽음 |
| 16장·3.3·W-26 | `::test_spec_16_narrow_chips_are_tap_size_and_no_horizontal_scroll`, `::test_spec_3_3_chip_and_greeting_text_contrast_at_least_4_5`, `::test_w26_guide_has_reminder_line_and_still_five_sections` | 통과 | 390px에서 칩 높이 44px 이상, 가로 스크롤 없음. 칩·인사 글자 대비 4.5 이상(실제 계산된 색). 이용 안내에 11장 한 줄, 섹션 5개 그대로 |
| `AC21-8` 한국 시간 "알림 {M월 D일 HH:mm}", "끄기"(`aria-label` "{제목} 알림 끄기") | `test_qa_ac21_6b1_todo_reminder.py::test_ac21_8_scheduled_rows_show_kst_time_without_year_and_clear_button` | 통과 | 브라우저 시간대를 `America/Los_Angeles`로 두어도 한국 시간. 0 안 채운 월·일, 24시간제, 연도 없음, UTC 날짜·해가 다른 경계(12월 13일 00:30, 1월 1일 08:00). 알림 없는 줄은 둘 다 없음 |
| `AC21-8`·W-13 `SENT` "알림 보냄", `MISSED` "알림 놓침", 끄기 없음 | `::test_ac21_8_sent_and_missed_rows_show_state_without_clear_in_any_status` | 통과 | 확인 작업으로 만든 실제 `SENT`(완료한 할 일, DONE 탭)·`MISSED`(OPEN 탭), 전체 탭. 시각은 `remind_at` |
| 7.2 `CANCELLED`·`null`, 모든 탭 | `::test_spec_7_2_cancelled_and_no_reminder_rows_show_nothing`, `::test_spec_7_2_scheduled_row_shows_in_every_tab_it_appears_in` | 통과 | 완료로 `CANCELLED`된 줄은 표시 없음. 예정 줄은 OPEN·다가오는 일·전체 탭에서 같음 |
| 9장 "끄기" = `SCHEDULED`이고 고치는 중 아님 | `::test_spec_9_editing_row_hides_reminder_and_clear_confirm_mode_keeps_them` | 통과 | 고치기 칸이 열린 줄만 표시·끄기 없음, 다른 줄은 그대로. 지우기 확인 중인 줄은 남음(리드 G2 위임 결정) |
| `AC21-1` 화면 몫 | `::test_ac21_1_reminder_set_in_chat_shows_on_todo_row` | 통과 | 대화에서 가짜 LLM `update_todo{remind_at}` 뒤 할 일 줄에 "알림 12월 13일 09:00"과 끄기. 다가오는 알림 칸은 6b-2 |
| 7.2·W-14·10.1 끄기 성공 | `::test_ac21_8_clear_sends_patch_null_without_confirm_and_rereads_list_and_summary`, `::test_spec_10_1_clear_rereads_the_current_tab[1,3]` | 통과 | 대화 상자 없이 `PATCH /v1/todos/{id}` 몸통 `{"remind_at": null}` 한 번, 쓰기는 그것뿐. 줄은 남고 표시·끄기만 사라짐, 다른 줄 그대로, 서버 `remind_at`·`reminder_state` null. 끝나면 지금 탭 목록(다가오는 일 탭은 `/v1/todos/upcoming`, 전체 탭은 같은 URL)과 오늘 요약을 다시 읽음 |
| 7.2 "기존 `runTodoAction` 방식" 잠금 | `::test_spec_7_2_todo_buttons_locked_while_clearing_and_one_request` | 통과 | 요청 중 할 일 영역 모든 `button[data-action]`과 탭 잠김(KAN-25 2.2), 다시 눌러도 요청 하나, 끝나면 풀림. SQ-6b1-2 참고 |
| 7.2·10.1 끄기 404 | `::test_spec_7_2_clear_todo_not_found_shows_text_and_rereads` | 통과 | API로 지운 뒤 끄기: `#todo-notice` 정책서 8장 `TODO_NOT_FOUND` 문구, 목록·요약 다시 읽어 그 줄 없어짐 |
| 7.2 그 밖 실패 | `::test_spec_7_2_clear_other_failure_shows_text_and_keeps_row[500,400,network]` | 통과 | `#todo-notice`에 정책서 문구(네트워크는 `INTERNAL_ERROR`), 줄·끄기 그대로(눌림 가능), 서버 값 그대로 |
| 3.8 키보드·초점 | `::test_ac20_5_keyboard_clear_works_and_focus_is_not_lost[Enter,Space]` | 통과 | Tab으로 "끄기"에 닿고 초점 고리 실선, Enter·Space로 꺼짐, 초점이 `body`로 떨어지지 않고 할 일 보기 안. 정확한 자리는 SQ-6b1-1 |
| 16장·3.3 | `::test_spec_16_narrow_clear_button_tap_size_and_no_horizontal_scroll`, `::test_spec_3_3_reminder_text_contrast_on_plain_and_overdue_rows` | 통과 | 390px에서 끄기 높이 44px 이상, 가로 스크롤 없음. 알림 글자와 끄기 글자 대비가 보통 줄과 기한 지난 줄(`overdue`) 모두 4.5 이상(새 짝 `text-muted`/`danger-bg` 포함, 계산된 색) |
| POL-13, 화면 범위 | `::test_pol13_clear_changes_only_own_todo`, `::test_spec_7_2_clear_does_not_change_chat` | 통과 | 다른 사용자의 같은 시각 알림은 그대로. 끄기는 열린 대화·입력창을 바꾸지 않음 |

`messages.js`의 `REMINDER_STATE_LABELS`·`REMINDER_TEXTS`·`IDEAS_*` 중 6b-1이 쓰는 글자("알림", "알림 보냄", "알림 놓침", "끄기", "{제목} 알림 끄기", 인사, 묶음 이름)는 위 화면 테스트가 11장 글자와 그대로 대조한다. 6b-2가 쓸 글자는 화면에 아직 없어 보지 않았다.

### 3. 결함 (Dev로 되돌림)

| ID | 무엇 | 기대(문서) | 실제 | 테스트 |
| --- | --- | --- | --- | --- |
| D-6b1-1 | 대화가 하나도 없는 첫 화면에서 "새 대화"를 만들면 `GET /v1/ideas`를 다시 읽지 않는다. 그래서 첫 화면의 해볼 만한 일 응답이 새 대화를 연 뒤 오면 (라) 규칙(그릴 때 다른 대화면 그리지 않음)으로 버려지고, 새 빈 대화에 칩이 끝내 보이지 않는다 | spec 10.1 "새 대화 만들기 → 해볼 만한 일(빈 대화가 열림)", KAN-47 spec 8.2 "새 빈 대화를 열거나 … → 해볼 만한 일", `AC19-3` "빈 대화를 열면 해볼 만한 일 3개가 보이고" | 첫 화면 → 새 대화에서 읽기 0번. 첫 화면 요청을 붙잡은 채 새 대화를 열고 놓으면 칩 0개(5초). 첫 화면을 열자마자 새 대화를 누르는 사용자에게 그대로 생긴다(QA 둘째 push의 `test_spec_5_7_…`가 이 때문에 한 번 흔들렸고, 그 테스트는 첫 화면 칩을 기다린 뒤 새 대화를 열도록 바꿔 따로 고정함) | `test_qa_ac19_3_6b1_ideas.py::test_spec_10_1_new_conversation_from_first_screen_rereads_ideas`, `test_qa_kan48_6b1_ideas_races.py::test_race_d_first_screen_response_after_new_conversation_still_shows_chips` |

6.2 "보이게 될 때마다"는 읽는 때의 아래 한계로 읽었다. 10.1·KAN-47 8.2는 새 대화 만들기를 따로 적어 두었고, 그렇게 읽지 않으면 (라) 규칙과 겹쳐 `AC19-3`이 깨진다. 그래서 문서 문제가 아니라 코드 결함으로 분류했다. 고치는 방법은 Dev 몫이다(예: 새 대화를 열 때 늘 다시 읽기).

### 4. Dev PR 질문 판단

| # | Dev 질문 | 판단 |
| --- | --- | --- |
| 1 | 크기로 6b-1 / 6b-2 나눔 | 괜찮음. spec 18.2가 정한 자리 |
| 2 | 지우기 확인 중인 줄에도 "끄기" | 리드가 G2 위임으로 결정(9장 글자대로). QA 테스트가 그 동작을 고정함 |
| 3 | 인사·묶음 이름을 `messages.js`에서 넣음 | 리드 결정(11장). 화면 글자와 접근성 이름이 11장과 같음 |
| 4 | `conversationSeq` 테스트는 6b-2 | 리드 결정. 이 PR에서는 보지 않음 |
| 5 | 6a R-7 `knownIds` | 6a 몫이라 이 PR 범위 밖. 판단하지 않음 |
| 6 | 6b-2 최근 알림 해석 | 6b-2 몫 |

### 5. spec 질문 (G4 차단, 리드 판단 필요, 둘 다 문서만)

| ID | 질문 | QA 제안 |
| --- | --- | --- |
| SQ-6b1-1 | 3.8 초점 규칙은 "리마인더 끄기 뒤 **그 줄이 없어지면** 다음 줄의 끄기, 앞 줄, 목록 제목"이다. 할 일 줄 끄기는 성공해도 줄이 남고 "끄기" 버튼만 없어지므로 초점 자리가 정해져 있지 않다. 404로 그 할 일 줄이 없어질 때도 이 규칙(다음 줄의 "끄기")을 쓸지, KAN-25 2.3 "지운 뒤" 규칙(다음 줄 `고치기`, 이전 줄, `#todo-list`)을 쓸지 정해져 있지 않다 | 성공: 같은 줄의 `고치기` 버튼(KAN-25 "저장 성공"과 같은 꼴). 404: KAN-25 "지운 뒤" 규칙. 3.8에 "할 일 줄 끄기"를 한 줄 더한다. QA는 지금 초점이 `body`로 떨어지지 않고 할 일 보기 안에 남는 것만 확인했다 |
| SQ-6b1-2 | 7.2는 "기존 `runTodoAction` 방식(그 줄 버튼 잠금, …)"이라 적었는데, 가리키는 기존 방식(KAN-25 2.2 `todoBusy`)은 할 일 영역의 모든 `button[data-action]`과 탭을 잠근다. 화면은 KAN-25대로 모두 잠근다 | 7.2 괄호를 "할 일 영역 버튼·탭 잠금(KAN-25 2.2)"으로 고친다(Review 정리). 동작은 바꾸지 않음 |

### 6. 남은 위험

- 초점 자리(SQ-6b1-1)가 정해지기 전에는 키보드 사용자가 끄기 뒤 어디로 가는지 테스트가 고정하지 않는다.
- 대비는 계산된 글자색과 조상 바탕색을 겹쳐 봤다. 조상 중 그라데이션 바탕(`background-image`)은 세지 않는다. 할 일 줄과 칩 둘레에는 그라데이션이 없다(3.2 `--grad-header`는 상단 바에만).
- 끄기 뒤 다가오는 알림 다시 읽기(10.1)는 6b-2에서 칸과 함께 들어온다. 6b-2 QA에서 할 일 줄 끄기 → `/v1/reminders` 다시 읽기를 같이 봐야 한다.
- QA 첫 push(`8ad30f9`)의 화면 실패 8개 중 7개는 테스트 결함이었다(`test_spec_7_2_…locked…`가 7.2 괄호만 보고 "다른 줄은 안 잠김"을 기대한 것 1개, 실패 회복 단계를 첫 화면 새 대화에 기대 D-6b1-1에 걸린 6개). 고친 테스트는 위 표에 있다. 나머지 1개는 D-6b1-1 그대로다.

### 7. 실행 명령과 숫자

| 무엇 | 명령 | 결과 |
| --- | --- | --- |
| 화면 제외 전체(로컬, QA 커밋 포함) | `uv run pytest -q -m "not ui and not perf"` | 1,688 passed, 3 skipped(QA는 로컬 테스트를 더하지 않음) |
| QA 화면 테스트 수집 | `uv run pytest -m ui --collect-only tests/ui/test_qa_ac19_3_6b1_ideas.py tests/ui/test_qa_ac21_6b1_todo_reminder.py tests/ui/test_qa_kan48_6b1_ideas_races.py` | 49개(21 + 20 + 8) |
| 화면(CI `ui`) | `uv run pytest -m ui` | Dev head `447e7f4`: 277 passed. QA 첫 push `8ad30f9`: 316 passed 8 failed. `1b950c7`: 323 passed 1 failed(D-6b1-1 경합). `53f75c7`: **324 passed 2 failed**(Dev 277 + QA 47 통과, D-6b1-1 테스트 2개 실패) |
| 린트 | `uv run ruff check .`, `uv run ruff format --check .` | 통과 |

애플리케이션 코드(`app/**`, 화면 HTML·JS·CSS)와 Dev의 새 화면 테스트(`test_ac19_ideas_screen.py`, `test_ac21_reminder_screen.py`, `test_kan48_races.py`의 6b-1 부분)는 읽지 않았다. 하네스로는 `tests/ui/kan48_6b_helpers.py`, `tests/ui/conftest.py`, 기존 QA 도우미, CLAUDE.md "가짜 어댑터 사용법"(알림 있는 할 일 직접 넣기, 알림 보내기, 해볼 만한 일 준비)만 읽었다. 잠금 범위는 KAN-25 spec 2.2, 404 문구는 정책서 8장, 탭 순서·선택자는 KAN-13 6.4·KAN-28 6.2·6.5에서 가져왔다.

### 8. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/48 |
| CI (QA 첫 push `8ad30f9`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49435993178 (`test` success, `ui` 316 passed 8 failed) |
| CI (`1b950c7`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49437249731 (`ui` 323 passed 1 failed) |
| CI (`53f75c7`, 마지막 테스트 커밋) | https://github.com/psk84/sdlc-prototype1/actions/runs/49439617082 (`test` 1,688 passed 3 skipped, perf 1 passed, `ui` **324 passed 2 failed**, `allure-report` success), build https://github.com/psk84/sdlc-prototype1/actions/runs/49439617000 |
| CI (이 보고서 커밋) | 문서만 바뀜. 결과는 Jira 코멘트와 G4 보고에 적음 |
| 테스트 리포트 | CI `allure-report` 작업 산출물 |

### 9. 다시 확인 (head `824304a`)

**결론: G4 통과. 6b-1 몫 AC 3/3(`AC19-3`, `AC21-1`, `AC21-8`) 통과, 열린 코드 결함 0, 열린 spec 질문 0, 하네스 요청 0, CI 모든 작업 성공.**

첫 확인 뒤 바뀐 것: main(PR #47 3c squash)을 합침(`ad44745`), Dev가 D-6b1-1을 고침(`96b9a4e`, `view-chat.js`), 리드가 SQ-6b1-1·SQ-6b1-2를 G2 위임으로 결정해 spec 3.8·7.2와 `docs/sprints/sprint5-plan.md` 11:00 행에 적음(`03deb4c`), Dev가 CLAUDE.md·README를 고침(`56a3fc5`). QA가 테스트를 더하는 사이 리뷰가 같은 브랜치에 R-1(404가 아닌 끄기 실패 뒤 초점을 그 "끄기"로 돌림, `view-todos.js`와 spec 3.8 한 줄, `ac3a22c`·`d4aa563`)과 R-2(경합 테스트, `091e794`)를 올렸고, QA는 그 위에 다시 얹어 마지막 head에서 확인했다. QA 테스트 파일 49개는 그 사이 바뀌지 않았다(`git diff 9ba5dfa 56a3fc5 -- tests/ui/test_qa_*`가 비어 있음). 이번에도 앱 코드와 Dev 화면 테스트는 읽지 않았다(spec, 계획 기록, PR 본문, CI 결과만).

| 항목 | 근거 | 결과 |
| --- | --- | --- |
| D-6b1-1 | Dev head `56a3fc5` CI `ui` 327 passed 0 failed(Dev 278 + QA 49). 실패하던 `test_qa_ac19_3_6b1_ideas.py::test_spec_10_1_new_conversation_from_first_screen_rereads_ideas`와 `test_qa_kan48_6b1_ideas_races.py::test_race_d_first_screen_response_after_new_conversation_still_shows_chips`가 고치지 않은 그대로 통과. QA head `ce314f7`에서도 통과 | **닫힘** |
| SQ-6b1-1 → spec 3.8 새 줄 | 새 테스트 `tests/ui/test_qa_ac21_6b1_clear_focus.py` 7개(아래, 리뷰 R-1 줄 2개 포함), CI `ui` 통과 | **닫힘** |
| SQ-6b1-2 → spec 7.2 잠금 문구 | 고친 7.2 "KAN-25 2.2 `todoBusy`처럼 할 일 영역의 모든 `button[data-action]`과 탭 잠금"이 첫 확인 때 QA 테스트 `test_spec_7_2_todo_buttons_locked_while_clearing_and_one_request`가 이미 기대한 동작과 같음. 테스트 그대로 통과 | **닫힘** |
| 나머지 6b-1 AC·spec 항목(2장 표) | 같은 QA 테스트 47개, `824304a` CI `ui` 통과(리뷰 R-1 코드 바뀜 뒤에도) | 통과 그대로 |

spec 3.8 새 줄 테스트(`tests/ui/test_qa_ac21_6b1_clear_focus.py`, CI `ui`):

| 테스트 | 기대(문서) | 결과 |
| --- | --- | --- |
| `test_spec_3_8_clear_success_moves_focus_to_same_rows_edit_button[Enter,click]` | 할 일 3개 중 가운데 줄을 끄기(키보드 Enter, 마우스) → 줄은 남고 표시·끄기만 없어지고 초점은 같은 줄의 `고치기`(`button[data-action="edit"]`) | 통과 |
| `test_spec_3_8_clear_404_focus_follows_kan25_after_delete_rule[middle]` | API로 지운 가운데 줄을 끄기 → 정책서 8장 `TODO_NOT_FOUND` 문구, 줄 없어짐, 초점은 화면 순서로 다음 줄 `고치기`(KAN-25 2.3) | 통과 |
| `…[last]` | 마지막 줄 → 앞 줄 `고치기` | 통과 |
| `test_spec_3_8_clear_404_on_only_row_focuses_todo_list` | 하나뿐인 줄 → `#todo-list`(`tabindex="-1"`) | 통과 |
| `test_spec_3_8_clear_other_failure_returns_focus_to_same_clear_button[500,network]` | 리뷰 R-1이 3.8에 더한 줄: 404가 아닌 실패 → `#todo-notice` 문구, 그 줄 "끄기"가 다시 눌림 가능하고 초점이 그 "끄기"(KAN-25 2.3 "실패") | 통과 |

남은 위험(다시 확인):

- 첫 확인 6장의 "초점 자리를 테스트가 고정하지 않음"은 위 테스트로 없어졌다. 다가오는 일 탭에서 끈 뒤 그 줄이 보기에서 빠지는 경우(KAN-25 "저장 성공" 단서)는 끄기가 기한을 바꾸지 않아 생기지 않으므로 보지 않았다.
- 끄기 뒤 다가오는 알림 다시 읽기(10.1)는 그대로 6b-2 QA 몫.
- main 합침으로 들어온 PR 3c 테스트와 Dev가 고친 Dev 화면 테스트(`test_ac20_design.py`, `test_ac21_reminder_screen.py`)는 Dev·리뷰 몫이라 대조하지 않았다. CI에서 모두 통과.

실행 명령과 숫자(다시 확인):

| 무엇 | 명령 | 결과 |
| --- | --- | --- |
| 화면 제외 전체(로컬 `ce314f7`, CI `824304a`) | `uv run pytest -q -m "not ui and not perf"` | 1,760 passed, 3 skipped |
| 새 QA 화면 테스트 수집 | `uv run pytest -m ui --collect-only tests/ui/test_qa_ac21_6b1_clear_focus.py` | 7개 |
| 화면(CI `ui`) | `uv run pytest -m ui` | Dev `56a3fc5`: 327 passed. QA `ce314f7`: 332 passed(Dev 278 + QA 54). 마지막 QA 테스트 커밋 `824304a`: **336 passed**(Dev 278 + 리뷰 2 + QA 56), 0 failed |
| 린트 | `uv run ruff check .`, `uv run ruff format --check .` | 통과 |

CI 실행·리포트 링크(다시 확인):

| 무엇 | 위치 |
| --- | --- |
| CI (Dev 고침 `56a3fc5`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49443317269 (`test` 1,760 passed 3 skipped, perf 1 passed, `ui` 327 passed, `allure-report` success), build https://github.com/psk84/sdlc-prototype1/actions/runs/49443317360 |
| CI (QA 테스트 커밋 `ce314f7`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49444372077 (`test` 1,760 passed 3 skipped, perf 1 passed, `ui` **332 passed**, `allure-report` success), build https://github.com/psk84/sdlc-prototype1/actions/runs/49444371981 |
| CI (마지막 QA 테스트 커밋 `824304a`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49445412188 (`test` 1,760 passed 3 skipped, perf 1 passed, `ui` **336 passed**, `allure-report` success), build https://github.com/psk84/sdlc-prototype1/actions/runs/49445412228 |
| CI (이 보고서 커밋) | 문서만 바뀜. 결과는 Jira 코멘트와 G4 보고에 적음 |
| 테스트 리포트 | CI `allure-report` 작업 산출물 |

## PR 6b-2 알림과 기록 보기의 알림 칸과 폴링 (PR #49, 스프린트 5 마지막 PR)

### 1. 결론

**G4 통과. 6b-2 몫 AC 4/4(`AC21-1` 화면, `AC21-8` 다가오는 알림 끄기·새 알림 30초 안, `AC20-5` 알림 끄기, `AC6-1` ID 전 요청 없음) 통과, 열린 코드 결함 0, 열린 spec 질문 0, 하네스 요청 0, CI 모든 작업 성공(head `fcdef8a`).**

인수 테스트 67개를 더했다. 화면(CI `ui`) 47개: `tests/ui/test_qa_ac21_6b2_reminder_section.py` 14개, `tests/ui/test_qa_ac21_6b2_polling.py` 12개, `tests/ui/test_qa_kan48_6b2_rereads_races.py` 21개, 공통 도우미 `tests/ui/qa_kan48_6b2_helpers.py`(응답을 정하거나 붙잡는 `ReminderFeed`, 요청 기록 `Requests`). 로컬 20개: `tests/acceptance/test_qa_kan48_6b2_static.py`(spec 2.1 표를 spec 파일에서 직접 읽어 정적 파일 목록과 같음을 봄). 범위는 리드 지시대로 6b-2가 바꾼 동작만이다. main에 이미 있는 6b-1(#48)·KAN-49 3c(#47)는 다시 보지 않았고, 6b-1 QA가 넘긴 위험(할 일 줄 끄기 → 다가오는 알림 다시 읽기)만 이 PR에서 봤다.

QA가 테스트를 더하는 사이 리뷰가 같은 브랜치에 Review 정리 R-1(리드 결정, Dev 질문 5: 할 일 동작이 끝나면 미룬 할 일 영역 다시 읽기를 바로 함, `view-todos.js`와 spec 7.4-5 한 문장, `2d9a682`·`0a291fe`)과 R-5(Dev 경합 테스트 준비, `9c7f648`)를 올렸다. QA 첫 push는 R-1 뒤라 그 규칙의 테스트는 처음부터 고친 코드에서 돌았다.

### 2. AC 표

| AC / 항목 | 테스트 (`tests/ui/`, CI `ui`) | 결과 | 비고 |
| --- | --- | --- | --- |
| 4.3 배치, 7.3·12.3 제목 | `test_qa_ac21_6b2_reminder_section.py::test_spec_4_3_reminder_section_above_activity_with_headings` | 통과 | `#reminder-section`(`h2` "알림")이 같은 보기 안 `#activity-section`보다 DOM·화면 모두 위. `h3` "다가오는 알림"(`#upcoming-title`, `tabindex=-1`), "최근 알림"(`#recent-title`), `#reminder-notice` `role=alert` |
| 7.3 빈 글자 | `::test_spec_7_3_empty_texts_when_no_reminders` | 통과 | "다가오는 알림이 없어요", "지난 하루 동안 보낸 알림이 없어요", 오류 문구 없음 |
| `AC21-1` 화면(다가오는 알림) | `::test_ac21_1_upcoming_shows_title_and_kst_time_in_server_order`, `::test_ac21_1_reminder_set_in_chat_shows_in_upcoming_without_reload` | 통과 | 브라우저 시간대 `America/Los_Angeles`에서도 한국 시간 `M월 D일 HH:mm`(UTC 날짜·해 경계, 연도 없음), 줄 순서 = API `upcoming[]` 순서, "끄기" 이름 "{제목} 알림 끄기", 제목은 글자로만(POL-22). 대화에서 `update_todo{remind_at}` 뒤 폴링 회차 없이(W-7) 다가오는 알림에 "12월 13일 09:00" |
| 7.3 최근 알림 상태 글자·시각 | `::test_spec_7_3_recent_labels_and_times_from_real_server`, `::test_spec_7_3_recent_time_falls_back_to_remind_at_and_title_is_plain_text` | 통과 | 실제 확인 작업으로 만든 `SENT`·`late` "늦은 알림"(W-25), `SENT` "보냄", `MISSED` "놓침", 서버 순서, 시각은 `fired_at`(한국 시간), 없으면 `remind_at`. "끄기" 없음 |
| `AC21-8` 다가오는 알림 "끄기"·3.8 초점·10.1 | `::test_ac21_8_clear_from_upcoming_patches_null_rereads_and_moves_focus` | 통과 | 확인 없이 `PATCH v1/todos/{id}` `{"remind_at": null}` 한 번, 다가오는 알림·할 일 목록·오늘 요약 다시 읽기, 서버 `remind_at` null, 할 일 줄 알림 표시도 사라짐. 초점: 가운데 줄 → 다음 줄 "끄기", 마지막 줄(Enter) → 앞 줄 "끄기", 하나뿐인 줄 → `#upcoming-title` |
| 7.3·10.1 끄기 404, 그 밖 실패 | `::test_spec_7_3_clear_404_shows_text_and_rereads_upcoming_and_todos`, `::test_spec_7_3_clear_other_failure_shows_text_and_keeps_row[500,network]` | 통과 | 404: `#reminder-notice` 정책서 `TODO_NOT_FOUND` 문구, 다가오는 알림·할 일 목록·오늘 요약 다시 읽어 그 줄 없어짐. 500·네트워크: `INTERNAL_ERROR` 문구, 줄과 "끄기" 그대로, 서버 값 그대로 |
| 7.3 폴링 실패는 조용히 | `::test_spec_7_3_poll_failure_is_silent_and_next_round_reads_again` | 통과 | 10초 회차 500 → 문구 없음, 줄 그대로. 다음 회차에 다시 읽어 그림 |
| `AC20-5` 390px 키보드만 알림 끄기, 16장 | `::test_ac20_5_narrow_keyboard_only_clears_upcoming_with_visible_focus`, `::test_spec_16_narrow_reminder_rows_tap_size_and_no_horizontal_scroll` | 통과 | Tab·화살표(W-21)로 "알림과 기록", Tab으로 "끄기", Enter로 꺼짐, 정지점마다 `outline-style` 실선, 끈 뒤 초점은 다음 줄 "끄기". 긴 제목에도 가로 스크롤 없음, "끄기" 높이 44px 이상 |
| 3.3 대비, "색만으로 알리지 않음" | `::test_spec_3_3_reminder_texts_contrast_including_new_highlight` | 통과 | `.is-new` 줄의 "새 알림"·상태 글자, 보통 줄 상태 글자, 다가오는 알림 제목·시각·"끄기" 글자 대비 4.5 이상(계산된 색). 새 알림 줄에 글자 "새 알림" |
| 7.4 `since`·URL 인코딩 | `test_qa_ac21_6b2_polling.py::test_spec_7_4_first_read_without_since_then_accepted_now_minus_60s_url_encoded` | 통과 | 실제 서버: 첫 읽기 `since` 없음, 다음부터 앞 응답 `now` − 60초, 질의에 날것 `+` 없음, 서버 200(KAN-47 5.3) |
| 7.4 10초, 응답 뒤 `setTimeout`, 겹치지 않음 | `::test_spec_7_4_next_poll_10s_after_response_and_never_overlaps` | 통과 | 9초에는 요청 없음, 10초에 하나. 응답을 붙잡은 동안 35초가 지나도 다음 요청 없음, 놓은 뒤 10초에 다음 |
| 7.4 첫 읽기 `fired`는 새 알림 아님 | `::test_spec_7_4_first_read_fired_is_drawn_but_not_new` | 통과 | 최근 알림 3줄은 그리고 `.is-new`·"새 알림"·배지 없음 |
| 7.4 새 알림 = 모르는 `todo_id`+`fired_at` | `::test_spec_7_4_new_is_unknown_todo_id_and_fired_at_and_never_counted_twice` | 통과 | `since` 창이 겹쳐 같은 알림이 다시 와도 한 번만 셈. 같은 할 일이 다른 `fired_at`으로 오면 새것(Dev 질문 3) |
| 3.6 배지 | `::test_spec_3_6_badge_counts_new_in_other_views_with_sr_label_and_tab_name` | 통과 | 대화·할 일 보기에서 숫자만(`aria-hidden=true`), `#records-badge-label` "새 알림 n개", 탭 이름 "알림과 기록 … 새 알림 n개", 늘어남 |
| W-16 배지·강조 생애 | `::test_w16_badge_zero_on_enter_highlight_cleared_on_leave_and_gone_after_reload` | 통과 | 들어가면 배지 숨음, 보기 안에서 온 새 알림은 배지를 늘리지 않고 `.is-new`만, 떠나면 `.is-new`·"새 알림" 없음, 새로 고치면 둘 다 없음 |
| W-17(리드 결정) | `::test_w17_recent_list_new_on_top_keeps_at_most_20_and_never_drops_by_age` | 통과 | 20줄 위에 새 알림 2개 → 새것이 위, 20줄, 가장 오래된 2줄 빠짐. 서버 `now`가 이틀 뒤여도 줄 그대로 |
| W-15 숨음·보임 | `::test_w15_hidden_tab_stops_polling_and_visible_reads_at_once_then_continues` | 통과 | 숨은 40초 동안 요청 없음, 보이자마자 한 번(`since` 있음), 그 뒤 10초 간격 |
| 7.4·10.1 사용자 바꾸기 | `::test_spec_7_4_user_switch_restarts_for_new_user_and_drops_old_users_late_response` | 통과 | 새 사용자 첫 읽기는 `since` 없음, 배지 초기화, 이전 사용자의 늦은 폴링 응답은 그리지 않음, 그 뒤 요청은 모두 새 사용자 |
| `AC6-1` | `::test_ac6_1_no_reminder_request_before_user_id` | 통과 | ID 대화 상자 동안 `GET /v1/reminders` 0, ID 뒤 첫 읽기 `since` 없음 |
| `AC21-8` 새 알림(정해진 회차, 실제 서버) | `::test_ac21_8_real_reminder_becomes_new_after_next_poll` | 통과 | 확인 작업 뒤 다음 회차에 배지 1, 최근 알림 "보냄"·`.is-new`, 다가오는 알림에서 빠짐 |
| `AC21-8` 30초 안(실제 시간, SQ-7) | `::test_ac21_8_new_reminder_shows_in_open_conversation_and_badge_within_30s` | 통과 | 열린 대화에 "알림: 약 먹기", 배지 1이 30초 안, 최근 알림 `.is-new` |
| 7.4-3·5 새 알림 뒤 대화 목록·할 일 영역 | `test_qa_kan48_6b2_rereads_races.py::test_spec_7_4_3_and_5_new_reminder_rereads_conversations_and_todo_area_only_when_new` | 통과 | 새 알림 없는 회차는 다시 읽지 않음. 새 알림이면 대화 목록(처음부터)·할 일 목록·오늘 요약 |
| 7.4-4 열린 대화만 | `::test_spec_7_4_4_messages_reread_only_for_open_conversation[open,other]`, `::test_spec_7_4_4_open_conversation_shows_real_notice_after_new_reminder` | 통과 | 열린 대화의 알림이면 메시지 목록 한 번, 다른 대화면 0. 실제 확인 작업의 "알림: 물 마시기"가 다음 회차 뒤 보임 |
| 7.4-4 보내는 중 미룸 | `::test_spec_7_4_4_reread_deferred_while_sending_then_once_after` | 통과 | 스트림을 붙잡은 동안 0, `done` 뒤 정확히 한 번, 붙인 메시지 남음(서버는 보내는 중 알림을 미루므로 `route.fulfill`) |
| 10.2 (다) 편집 중 | `::test_race_c_edit_survives_new_reminder_and_todo_area_reads_after_edit_ends[escape,save]` | 통과 | 고치는 중 새 알림 → 할 일 목록 읽기 0, 입력값 그대로. Escape·저장 뒤 읽음 |
| 7.4-5 R-1(리드 결정) | `::test_lead_decision_deferred_todo_reread_runs_when_todo_action_ends[failure,success,failure_cleared_elsewhere,failure_deleted_elsewhere]` | 통과 | 할 일 줄 끄기를 붙잡은 동안 새 알림 → 읽기 0. 끝나면(성공·실패) 바로 할 일 목록·요약. 초점: 실패로 "끄기"가 남으면 그 "끄기"(3.8 R-1), 다시 읽기로 "끄기"가 없어지면 그 줄 "고치기", 줄이 없어지면 다음 줄 "고치기"(3.8 "지운 뒤") |
| 10.1 W-7 | `::test_w7_send_done_rereads_upcoming_and_send_error_does_not`, `::test_w7_todo_actions_reread_upcoming[edit,delete,clear]`, `::test_w7_approval_decision_rereads_upcoming` | 통과 | 보내기 `done`·할 일 고치기·지우기·할 일 줄 끄기·승인 결정 뒤 다가오는 알림 다시 읽기(실제 서버 값: 고친 제목, 지운·끈 줄 빠짐). 보내기 `error` 뒤에는 읽지 않음. 6b-1 QA가 넘긴 위험(할 일 줄 끄기 → 다가오는 알림) 닫힘 |
| 10.2 (가) 폴링 응답 역순 | `::test_race_a_stale_poll_response_dropped_and_its_now_not_used_for_since` | 통과 | 폴링을 붙잡고 W-7 다시 읽기가 먼저 끝난 뒤 옛 응답을 놓으면 옛 응답(다가오는 알림·새 알림 모두) 버림, 다음 `since`는 나중 응답 `now` − 60초 |
| 10.2 (가) 대화 목록 새로 읽기가 이김(리드 결정, R-3) | `::test_race_a_fresh_conversation_list_always_wins_over_more[fresh,more]` | 통과 | 새로 읽기를 붙잡고 "더 보기"를 눌러도 새 목록이 그려짐. "더 보기"를 붙잡고 새로 읽기가 끝난 뒤 놓으면 "더 보기" 응답은 버림(20줄 그대로) |
| 10.2 (나) | `::test_race_b_late_message_list_keeps_streamed_messages` | 통과 | 새 알림이 부른 메시지 목록 응답(보내기 전 상태)이 `done` 뒤 와도 붙인 두 메시지 남음 |
| 10.2 (라) | `::test_race_d_message_reread_after_switch_is_not_drawn` | 통과 | 다른 대화로 옮긴 뒤 온 옛 대화 메시지 목록은 그리지 않음 |
| `AC20-4` 정적 파일(로컬) | `tests/acceptance/test_qa_kan48_6b2_static.py` 20개 | 통과 | 6b 뒤 정적 파일 목록 = spec 2.1 표(19개), 하위 폴더 없음, 표의 자산 18개를 `GET /static/…`로 받음 |

`AC20-5`의 다른 몫(보내기·승인·보기 탭 키보드, 대비 토큰)과 `AC21-8`의 할 일 줄 몫은 앞 PR(5b·5c·6a·6b-1) QA가 통과로 확인했다. Dev `test_ac20_design.py` `AC20-5` 두 테스트에 더한 알림 끄기 단계는 Dev 몫이라 대조하지 않았고 CI에서 통과했다.

### 3. 결함

없음. QA 첫 push(`3c4b163`)의 화면 실패 1개(`test_w7_todo_actions_reread_upcoming[edit]`)는 테스트 결함이었다: 알림 응답을 테스트가 정하는 준비(`ReminderFeed`)를 써서 실제 서버의 고친 제목이 보일 수 없었다. 실제 서버를 읽도록 고쳤다(`fcdef8a`). 같은 테스트의 `delete`·`clear`도 그 고침으로 실제 값을 본다.

### 4. Dev PR 질문 판단

| # | Dev 질문 | 판단 |
| --- | --- | --- |
| 1 | 첫 읽기·동작 뒤 읽기 실패는 문구, 10초 회차·보임 뒤 읽기 실패는 조용히 | 7.3("다가오는 알림 읽기 실패 문구", "폴링 실패는 조용히")과 맞음. QA는 회차 실패가 조용함과 끄기 실패 문구를 봄 |
| 2 | 다가오는 알림 끄기 성공 뒤 할 일 영역 다시 읽기는 고치는 중이면 미룸 | 10.2 (다)와 같은 규칙이라 맞음 |
| 3 | 같은 할 일이 다시 알리면 최근 알림에 두 줄 | 7.4 "`todo_id`와 `fired_at`으로 구분"과 맞음. QA 테스트가 이 동작을 고정함 |
| 4 | R-7은 다음 스프린트 | 리드 결정, 범위 밖 |
| 5 | 할 일 동작이 404가 아닌 실패로 끝나면 미룬 다시 읽기가 남음 | 리드 결정으로 리뷰가 고침(R-1, spec 7.4-5 한 문장). QA 테스트 4개로 확인 |

### 5. spec 질문

없음.

### 6. 남은 위험

- 폴링 회차는 브라우저 시계를 멈추고 10초씩 움직여 본다(Dev 하네스). 실제 시간으로 기다리는 것은 30초 테스트 하나(SQ-7)라, 실제 시간에서 타이머가 겹치는 경우는 그 하나와 Dev 테스트에만 기댄다.
- 대비는 계산된 글자색과 조상 바탕색을 겹쳐 봤다. 그라데이션 바탕은 세지 않는다(알림 칸에는 없음).
- 7.4-5 R-1 테스트는 리뷰 고침(`2d9a682`) 뒤 코드에서만 돌았다. 고치기 전 코드에서 실패했는지는 보지 않았다(리드 지시대로 결함으로 세지 않음).
- 폴링 요청 로그(spec 20.2)와 R-7은 다음 스프린트.

### 7. 실행 명령과 숫자

| 무엇 | 명령 | 결과 |
| --- | --- | --- |
| 화면 제외 전체(로컬·CI, `fcdef8a`) | `uv run pytest -q -m "not ui and not perf"` | 1,784 passed, 3 skipped(Dev 1,764 + QA 로컬 20) |
| QA 화면 테스트 수집 | `uv run pytest -m ui --collect-only tests/ui/test_qa_ac21_6b2_polling.py tests/ui/test_qa_ac21_6b2_reminder_section.py tests/ui/test_qa_kan48_6b2_rereads_races.py` | 47개(12 + 14 + 21) |
| 화면(CI `ui`) | `uv run pytest -m ui` | Dev `c9caa36`: 359 passed. QA `3c4b163`: 406 passed 1 failed(테스트 결함). **`fcdef8a`: 407 passed, 0 failed**(Dev·리뷰 360 + QA 47) |
| 린트 | `uv run ruff check .`, `uv run ruff format --check .` | 통과 |

애플리케이션 코드(`app/**`, 화면 HTML·JS·CSS)와 Dev·리뷰의 화면 테스트(`test_ac21_reminder_screen.py`, `test_kan48_races.py`, `test_ac20_design.py`)는 읽지 않았다. 리뷰 커밋은 spec 문장(7.4-5)과 변경 이력만 읽었다. 하네스로는 `tests/ui/kan48_6b_helpers.py`, `tests/ui/conftest.py`, 기존 QA 도우미, CLAUDE.md "가짜 어댑터 사용법"(알림 있는 할 일, 알림 보내기, 알림 목록 읽기)만 읽었다. 응답 모양은 KAN-47 spec 5.3, 대화 목록 20개·`offset`은 KAN-4·KAN-10 spec, 할 일 줄 버튼은 KAN-25 spec, 문구는 정책서 8장에서 가져왔다.

### 8. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/49 |
| CI (QA 첫 push `3c4b163`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49451877427 (`test` success, `ui` 406 passed 1 failed) |
| CI (마지막 QA 테스트 커밋 `fcdef8a`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49452963973 (`test` 1,784 passed 3 skipped, perf 1 passed, `ui` **407 passed**, `allure-report` success), build https://github.com/psk84/sdlc-prototype1/actions/runs/49452964002 |
| CI (이 보고서 커밋) | 문서만 바뀜. 결과는 Jira 코멘트와 G4 보고에 적음 |
| 테스트 리포트 | CI `allure-report` 작업 산출물 |
