# KAN-48 spec 리뷰 보고서 (스프린트 5, 화면 트랙)

기준: 기획서·정책서 `docs/planning/`(main), spec `docs/specs/KAN-48/spec.md`(main `2a6cce7`), QA 보고서 `docs/qa/KAN-48/qa-report.md`. 이 spec의 화면 PR(5a·5b·5c·6a·6b)을 PR마다 절로 더한다.

## PR 5a 파일 나누기 (PR #36)

### 1. 결론

**merge 가능.** `app.js`를 ES 모듈 9개로 나눈 것이 옮기기만 한 것임을 함수 단위로 확인했다(최상위 문장 107개 중 99개가 공백·`export`를 빼면 글자 그대로, 나머지 8개 함수는 다른 보기 부르기 10곳을 `hooks.…`로 바꾼 것뿐, 이벤트 연결 24문장의 순서 그대로). 차단·주요 지적 0. 로컬에서 못 잡던 모듈 연결 회귀를 잡는 테스트를 더했다(R-1).

- Dev 해석으로 spec을 고친 수: **0** (두 배치 선택은 spec 2.1·2.3·I-34 범위 안이라 spec을 고치지 않음, 4장)
- 고친 지적 2(R-1 경미·테스트 추가, R-2 경미), 기록만 한 제안 1(R-3). 사람 결정 없음.
- 이 PR은 분할 계획의 마지막 PR이 아니다(18.1 순서 1, D-4). 이번 지시에 따라 merge는 리드가 한다.

### 2. 옮기기만 했는지 (함수 단위 대조)

방법: 저장소 밖 임시 스크립트(커밋 안 함)로 main의 `app.js`(1,043줄)와 새 모듈 9개를 TypeScript 파서로 읽어 최상위 문장(함수, `const`, 식 문장)을 이름으로 짝짓고, 공백을 하나로 줄이고 앞의 `export `를 뺀 글자를 비교했다. 이어서 모듈마다 원래 `app.js`의 최상위 이름 중 쓰는 것이 모두 그 모듈에 선언되거나 `import` 됐는지 봤다.

| 결과 | 수 | 내용 |
| --- | --- | --- |
| 글자 그대로 | 99 / 107 | 함수 몸통, 요소 표 `el`, `state`, 상수, 이벤트 연결 문장 |
| 바뀐 함수 | 8 | 아래 표. 바뀐 줄은 모두 다른 보기 부르기 → `hooks.…` |
| 빠진 문장 | 0 | |
| 새 문장 | 2 | `state.js`의 `hooks` 표, `app.js`의 `Object.assign(hooks, …)` |
| 이벤트 연결 순서 | 같음 | 원래 식 문장 24개가 새 `app.js`에서 같은 순서. 새 식 문장은 `Object.assign` 하나(이벤트를 걸기 전, `start()` 전) |
| 모듈마다 이름 해석 | 빠짐 0 | 9개 모듈 모두, 쓰는 원래 최상위 이름이 선언되거나 `import` 됨 |

| 함수 → 새 파일 | 원래 | 지금 | 판단 |
| --- | --- | --- | --- |
| `handleError` → `state.js` | `resetUser(…)` | `hooks.resetUser(…)` | 같은 동작 |
| `selectConversation`, `createConversation` → `view-chat.js` | `render()` | `hooks.render()` | 같은 동작 |
| `sendMessage` → `view-chat.js` | `await Promise.all([loadConversations({ reset: true }), refreshTodoArea(), loadApprovals()])` | `await hooks.afterSend()` (`afterSend`가 같은 `Promise.all(…)`을 돌려줌) | 같은 동작(세 요청이 같은 순서로 같은 때 시작) |
| `decideApproval` → `view-approvals.js` | `appendNoticeMessage`, `resetUser`, `refreshTodoArea` | 각각 `hooks.…` | 같은 동작 |
| `runTodoAction` → `view-todos.js` | `resetUser(…)` | `hooks.resetUser(…)` | 같은 동작 |
| `openGuide` → `view-guide.js` | `closeActivity()` | `hooks.closeActivity()` | 같은 동작 |
| `openActivity` → `view-activity.js` | `closeGuide()` | `hooks.closeGuide()` | 같은 동작 |

옮김이 아닌 바뀜은 spec 2.3이 허용한 셋(`import`/`export`, `hooks` 연결)과 파일 머리 주석뿐이다. `hooks`는 `app.js`가 모듈을 읽을 때 바로 채우고, 보기 파일은 함수 안에서만 `hooks`를 부르므로(최상위에서 부르지 않음) 비어 있는 때에 불리는 일이 없다. 이 함수들은 `this`를 쓰지 않아 `hooks.x()`로 불러도 같다. 최상위 `let`이 없어 다른 모듈이 `import`한 이름에 다시 넣는 일(읽기 전용 바인딩 오류)도 없다.

### 3. 지적

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 경미(테스트 추가) | `tests/unit/test_web_module_wiring.py`(새 파일) | spec 2.3, QA 보고서 PR 5a 5장, I-36 | 모듈 연결(`import` 이름, `hooks` 이름)이 어긋나면 화면 전체가 멈추는데 로컬 테스트는 0/8을 잡았다(QA 변이 M1~M8). 글자만 읽는 테스트 셋을 더함: `import`한 이름이 모두 그 파일에서 `export` 됨, 보기 파일끼리 가져오지 않음(2.3), `hooks.…`로 부르는 이름이 모두 `state.js` 표에 있고 표와 `app.js`의 `Object.assign`이 같음 | 고침 `61dbce2`. 변이 6개(M1·M2·M4·M8, `hooks` 이름 오타, 보기끼리 import)를 넣어 각각 실패, 되돌려 통과 확인. QA M7(의미 변이)은 여전히 CI `ui`만 잡는다 |
| R-2 | 경미 | `app.js:173`, `view-todos.js:97` | spec 2.3 "함수 몸통은 그대로" | 옮기며 생긴 빈 줄 두 개 연속(원래 `app.js`에는 없음) | 고침 `0653f93`(빈 줄 하나씩 지움, 동작 무관) |
| R-3 | 제안 | `app/adapters/inbound/web/mount.py:69` | 문서 근거 없음 | `/static`은 `Cache-Control` 없이 `Last-Modified`·`ETag`만 보내 브라우저가 휴리스틱으로 캐시할 수 있다. 5a에서는 새 모듈이 모두 새 URL이고 바뀐 기존 파일은 `app.js`뿐이라 섞인 판이 생기지 않는다. 5b 이후 `view-*.js`만 바뀌는 배포에서 옛 판 모듈이 섞일 수 있으니 `/static`에도 `no-cache`(재검증)를 붙일지 화면 트랙에서 정한다 | 기록만(이 PR 범위 밖, 기존 동작) |

### 4. Dev가 spec과 다르게 한 점 판단

| 점 | spec | 판단 |
| --- | --- | --- |
| 이벤트 연결 전부를 `app.js`에 원래 순서대로 둠(`app.js` 244줄, 어림 약 190) | 2.1 `app.js` 행이 "이벤트 연결"을 맡는다고 적음. `view-todos.js` 행의 "할 일 탭"은 그리기로도 읽힌다. 2.3 "함수 몸통은 그대로, 바뀌는 것은 import/export와 hooks 연결뿐", 줄 수는 "계획용 어림" | **맞음.** 옮기기만 하는 PR에서 리스너 등록 순서를 그대로 두는 것이 2.3에 가장 가깝다. 탭·목록 이벤트를 보기 파일로 옮길지는 그 보기를 고치는 5c·6b에서 정해도 된다. spec 고침 없음 |
| `#approval-notice`·`#activity-notice` 보이기·지우기를 각 보기 파일에 둠 | 2.1 `dom.js` "알림 줄 보이기·지우기" | **맞음.** `showApprovalNotice`·`showActivityNotice`가 `renderApprovals`·`renderActivity`를 부르므로 `dom.js`에 두면 `dom.js`가 보기를 가져와 2.3의 방향(`dom` ← `state` ← `view-*` ← `app`)이 깨진다. 모듈 연결 방법은 예시(머리말, I-34). spec 고침 없음 |

### 5. spec 대조표

| spec 절 | 결과 | 근거 |
| --- | --- | --- |
| 2.1 나눈 뒤의 파일(5a 몫: `app.js` 줄임, `dom.js`·`state.js`·`format.js`·`view-chat/todos/approvals/activity/guide.js`) | 맞음 | 9개 파일이 `static/` 바로 아래. 두 배치 선택은 4장 |
| 2.2-1 하위 폴더 없음 | 맞음 | `test_static_files_have_no_html_injection_or_external_urls`가 새 모듈 8개까지 검사(+8) |
| 2.2-2 `USER_ID_KEY`·`USER_ID_PATTERN` 글자 그대로 `app.js` | 맞음 | `app.js:30-31`, `test_app_keeps_user_id_under_spec_key` |
| 2.2-3 `index.html` 링크 그대로 | 맞음 | `index.html` 바뀜 0, `<script type="module" src="static/app.js">` 하나가 나머지를 `import`로 받음 |
| 2.2-4 CSP, `style` 속성 없음 | 맞음 | `style`·`innerHTML`·`console.log` 없음(grep). 모듈은 같은 출처라 `script-src 'self'` 안. `.js`는 `text/javascript`로 나가 모듈 MIME 검사 통과(이미 `api.js`·`messages.js`를 `import` 하던 방식 그대로), `nosniff` 유지 |
| 2.2-5 `textContent`만 | 맞음 | 함수 몸통 글자 그대로(2장) |
| 2.2-6~9 문구 표, 안내 숫자, 도구 이름, 상대 경로 | 맞음(바뀜 없음) | `messages.js`·`api.js` 바뀜 0 |
| 2.3 보기끼리 import 안 함, `hooks`, 5a 동작 바뀜 없음 | 맞음 | 2장 대조, import 그래프, R-1 테스트 |
| 3장~11장(디자인, 보기, 스트리밍, 해볼 만한 일, 리마인더, 연습 모드, 표시 규칙, 경합, 문구) | 해당 없음 | 5b 이후 |
| 12.1 그대로 두는 선택자 | 맞음 | `index.html` 바뀜 0 |
| 12.2·12.3 | 해당 없음 | 5c 이후 |
| 13장 외부 의존성·저장소·시계·환경 변수 | 맞음(바뀜 없음) | |
| 14장 AC 매핑 | 해당 없음 | 5a 새 AC 없음 |
| 14.1 5a 기존 테스트 영향 "없음" | 맞음 | 기존 테스트 파일 바뀜 0. 이 리뷰가 새 테스트 파일 하나를 더함(R-1) — 기존 테스트를 고친 것이 아니라 18.3 완료 조건의 뜻(기존 테스트 그대로 전부 통과)은 그대로 |
| 15장 로그 | 맞음 | `console.log` 없음 |
| 16장 비기능 "모듈은 `import`로 이어 받으므로 순서가 정해진다" | 맞음 | 2장 순서 대조 |
| 17장 5a 옮김 확인 명령 | 맞음 | PR 본문에 같은 명령 |
| 18.1 순서 1, 앞선 것 없음 | 맞음 | base `main` |
| **크기** (D-9, I-29, 18.2·18.3) | **예외 안(승인됨)** | `git diff --numstat origin/main...HEAD -- app/`: **+913 / −839 = 1,752줄**(리뷰 R-2로 +914→+913, −838→−839). spec 어림 약 1,870, 400줄 기준 넘음 → G2 SQ-1 승인 크기 예외(18.3). 옮김이 아닌 실제 바뀜은 PR 본문 셈 약 134 더함 / 12 지움(어림 110~150 안)이고, 2장의 함수 대조가 그 범위(`export` 앞붙임, `import`, `hooks` 표·넣기, 머리 주석, 부르기 10곳)를 확인함. PR 본문에 이유·세는 방법·리뷰 명령 있음. 커밋 경계: 코드 1커밋 + 문서 1커밋 |
| 19장 W-1~W-26 | 해당 없음 | 5b 이후 |
| 20장 SQ | 맞음 | SQ-1(크기 예외) 그대로 적용, 새 결정 없음 |

정책서 POL-n: 5a는 동작을 바꾸지 않아 새로 지키거나 어기는 POL이 없다. POL-22(글자 그대로)·POL-23(오류 문구)·POL-21(사용자 ID)을 맡는 함수는 글자 그대로 옮겨졌다(2장). POL-54(디자인)·POL-49·POL-53은 5b 이후.

체크리스트 메모: 응답 순서 경합(I-21·I-30)과 실패 경로(I-16)는 함수 몸통과 순번(`generation`, `*Seq`)이 글자 그대로라 바뀜 없음. uuid `id` 정렬(I-31)은 `static/*.js`에 없음(`sort`는 `format.js` 요일 표 하나). 측정 테스트(I-22) 해당 없음. 쌓인 PR 아님.

### 6. QA spec 질문 처리

QA 질문 0, 하네스 요청 0. QA 5장의 "로컬 연결 검사를 저장소 테스트로 둘지 Review 판단"은 둔다고 정했다(R-1).

### 7. 남은 위험, merge 전에 사람이 볼 것

- `hooks` 의미 변이(예: `afterSend`에서 요청 하나 빠짐, QA M7)는 R-1이 못 잡고 CI `ui`만 잡는다. 5b 이후 `hooks`를 고치는 PR은 CI `ui` 결과를 꼭 본다.
- 정적 파일 캐시(R-3): 5b부터 모듈 일부만 바뀌는 배포가 시작된다.
- main의 최근 워크플로(CI·deploy, `2a6cce7`)는 모두 성공. 그 전 deploy 실패(`11aee35`, `254e42f`)는 뒤의 성공으로 대체됨.

### 8. 실행 결과

| 무엇 | 명령 | 결과 |
| --- | --- | --- |
| 화면 제외(로컬, 리뷰 커밋 `0653f93`) | `uv run pytest -q --cov --cov-fail-under=85` | 806 passed, 1 skipped, 149 deselected, 커버리지 99.43% (Dev 803 + R-1 3개) |
| 린트 | `uv run ruff check .`, `uv run ruff format --check .` | 통과 |
| 화면(`ui`) | CI만(로컬 브라우저 없음) | 아래 CI |

### 9. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/36 |
| CI (QA head `274662c`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49325788564 (`test`, `ui`, `allure-report` success), build https://github.com/psk84/sdlc-prototype1/actions/runs/49325788723 |
| CI (리뷰 head) | push 뒤 결과는 G5 보고와 PR 리뷰 코멘트에 적음 |
| 테스트 리포트 | CI `allure-report` 작업 산출물 |

## PR 5b 토큰과 모양 (PR #38)

기준 브랜치 `agent/dev-KAN-48-5b`(분기점 main `ba5cd3c`, 5a merge 뒤라 5a 절이 든 이 파일이 이미 있어 이 절을 덧붙임). 리뷰 시작 head `e62fc42`(QA 커밋). main은 그 뒤 `634ede4`(KAN-46 PR 1a)가 더해져 PR이 `behind`이지만 겹치는 파일이 화면 쪽에 없고 충돌 없음(`mergeable: true`). rebase하지 않았다.

### 1. 결론

**merge 가능.** 5b가 맡은 spec 3.1부터 3.3까지, 3.7 정지 아바타, 기존 화면 다시 입히기가 문서와 맞다. 토큰 56개가 3.2 표와 글자 그대로 같고(색 31·그라데이션 1·모서리·간격·글자·그림자·움직임 24), `styles.css`는 색을 토큰으로만 쓰고, 자산은 3.1 목록의 셋뿐(직접 그린 인라인 SVG, `--grad-header`, CSS 도형), CSP·`mount.py` 바뀜 0, JS 바뀜 0, 선택자 바뀜 0. 기존 화면 테스트 22개 파일을 고치지 않고 CI `ui` 152 passed. 차단·주요 0.

- Dev 해석으로 spec을 고친 수: **1** (14장 `AC20-4` 로컬 행 "2.1 표와 같음" → Dev spec 질문 1·QA 제안대로 "2.1 표 안, 그 PR까지 들어올 파일은 모두 있음", R-4)
- 고친 지적 3(R-1·R-2 경미·테스트 추가, R-4 경미·문서), 5c로 넘긴 지적 1(R-3 경미), 기록만 한 제안 1(R-5). 사람 결정 없음.
- 이 PR은 분할 계획의 마지막 PR이 아니다(18.1 순서 2, D-4). 이번 지시에 따라 merge는 리드가 한다.

### 2. 지적

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 경미(테스트 추가) | `tests/unit/test_design_tokens.py` | POL-54 "글자와 배경의 대비 4.5:1", spec 16장 3:1, 3.3 | 대비 검사는 3.3 표의 짝만 본다. `styles.css`를 요소마다 따라가 실제로 쓰는 짝을 모두 계산했더니 표 밖 짝이 글자 4개(`text`/`surface-muted` 14.64 사용자 말풍선·오늘 요약·읽기 전용 입력창, `danger`/`surface-muted` 5.74 입력 영역 안 글자 수 넘침, `danger-text`/`surface` 9.31 지우기 확인, `text`/`danger-bg` 14.67 기한 지난 할 일), 구성 요소 6개(`border-strong`/`surface-muted` 3.10, `border-strong`/`danger-bg` 3.11, 초점 고리 `focus`/`bg`·`surface-muted`·`danger-bg`·`warning-bg`·머리 띠 세 색 5.52 이상)였다. 모두 기준 이상이라 결함은 없지만 테스트가 지키지 않았다 | 고침 `98f30fd`. 짝 13개 검사 추가(3.3 표는 그대로, "styles.css가 쓰는 짝"으로 따로 둠) |
| R-2 | 경미(테스트 추가) | 같은 파일 | spec 3.8 "`outline: none`을 쓰지 않는다", 3.4 전역 `[hidden]` | 5b가 당겨 넣은 두 규칙을 지키는 로컬 검사가 없었다(화면 테스트가 고리 하나만 봄). `styles.css`에 3.8 문장 그대로의 `:focus-visible` 규칙이 있고 `outline: none`/`0`이 없음, 3.4 문장 그대로의 `[hidden]` 규칙이 있음을 검사 | 고침 `98f30fd`. 변이 2개(`[hidden]`에서 `!important` 뺌, 읽기 전용 입력창에 `outline: none`)를 넣어 각각 실패, 되돌려 통과 확인 |
| R-3 | 경미 | `styles.css` `button`(테두리 `--color-border-strong`), `.topbar`(`--grad-header`) | spec 16장·3.3 "구성 요소 경계 3:1" | 상단 바 버튼 테두리와 머리 띠의 대비가 3.3 표에 없다. 계산하면 `#8A84A3` / 머리 띠는 2.96(0%, `#EDE7FF`)부터 3.10(55%)까지이고 띠의 왼쪽 약 19% 안에서 3.0 아래다. 지금은 `.user`가 오른쪽 끝(`margin-left: auto`)이라 버튼이 3.06 이상인 자리에만 놓여 위반은 없다 | 5c로 넘김. 5c는 좁은 화면 상단 바를 세 줄로 바꾸고(3.4) 셋째 줄 왼쪽에 버튼을 둔다. 5c Dev·QA가 그 자리의 띠 색을 확인하고, 3.0 아래면 버튼 자리나 3.3 표를 고친다(토큰·디자인 값이라 5c spec 판단) |
| R-4 | 경미(문서) | spec 14장 `AC20-4` 로컬 행 | spec 2.1 "들어오는 PR" 칸, Dev spec 질문 1, QA 4장 제안 | "파일 목록이 2.1 표와 같음"은 2.1 표에 5c·6a·6b 파일(`view-nav.js`, `stream.js`, `avatar.js` 등)이 있어 6b 전에는 맞을 수 없다. 기대값은 2.1 표의 "들어오는 PR" 칸으로 정해진다 | spec 문구를 "2.1 표 안이고 그 PR까지 들어올 파일은 모두 있음(6b 뒤에는 같음), 하위 폴더 없음"으로 고치고 테스트 칸에 QA 테스트를 더함. 변경 이력 "Review 정리(R-4)". 동작 변경 없음. Confluence·Notion 사본은 merge 뒤 |
| R-5 | 제안 | `app/adapters/inbound/web/mount.py:69` | 문서 근거 없음 | 5a R-3(정적 파일 `Cache-Control` 없음)이 5b에서 실제가 됐다. `index.html`은 `no-cache`인데 `styles.css`는 휴리스틱 캐시가 될 수 있어, 다시 온 사용자가 새 `index.html`(아바타 SVG)과 옛 `styles.css`를 함께 받으면 아바타에 크기 규칙이 없어 SVG 기본 크기로 크게 보일 수 있다(재검증되면 사라짐, 기능 영향 없음). `/static`에 `Cache-Control: no-cache`를 붙이거나 SVG에 `width`·`height` 속성(48)을 두는 것을 화면 트랙에서 정한다 | 기록만(이 PR 범위 밖, 기존 동작) |

### 3. Dev가 정한 값, 당겨 넣은 것, 대화 상자 위치 판단

| 점 | spec | 판단 |
| --- | --- | --- |
| `:focus-visible { outline: 3px solid var(--color-focus); outline-offset: 2px; }` (3.8을 5b에서) | 3.8 문장 그대로. 18.1은 3.8을 5c에 두지만 `--color-focus` 토큰과 초점 고리 대비(3.3)는 5b | **받아들임.** 브라우저 기본 고리를 토큰 색 고리로 바꾸는 모양뿐이고 초점 순서·초점을 받는 요소는 그대로라 14.1 "모양만 바뀜"과 맞는다. 기존 CSS에 `outline: none`이 없어 사라지는 고리도 없다. R-2가 지킴. 3.8 나머지(순서, 건너뛰기, Escape)는 5c |
| 전역 `[hidden] { display: none !important; }` (3.4를 5b에서) | 3.4 끝 문장 그대로 | **받아들임.** 없어진 개별 규칙은 `.approvals[hidden]`·`.summary[hidden]` 둘로 같은 일을 했다. `index.html`에서 `hidden`으로 시작하는 요소 12개를 JS가 모두 `.hidden` 속성으로만 켜고 끄고, `style.display` 등으로 `hidden`을 이기려는 코드가 없어 보이는 결과가 같다. 기존 숨김·보임 화면 테스트 통과. R-2가 지킴 |
| 움직임 줄이기에서 모든 요소의 `animation`·`transition` 끄기 | 3.7: 아바타의 `animation`·`transition`을 `none`, 화면의 다른 전환도 같은 쿼리에서 끔 | **맞음(5b 범위).** 18.1이 3.7 정지 아바타를 5b에 두고 5b가 150ms 색 전환을 처음 넣으므로 같은 PR에서 끄는 것이 맞다. `*`에 `!important`라 6a의 아바타 움직임도 따로 규칙 없이 꺼진다. 6a는 3.7 "정지 모양은 상태마다 다름"을 `animation`이 아닌 속성(보이기, 점선, 색)으로 만들어야 한다(남은 위험) |
| 이용 안내 `top` 64px → 76px | 3.5: 열 때마다 `header.topbar` `bottom + 8`을 계산(W-24, 5c) | **받아들임(5c 전 임시 값).** 넓은 화면 상단 바 높이는 아바타 48 + 위아래 여백 8×2 = 64px이고 76은 그 아래 12px로 3.5의 "bottom + 8" 이상이다. 예전 64px도 같은 방식의 고정 값이었고 계산은 5c 몫이라 3.5와 어긋나지 않는다. 좁은 화면 위험은 6장 |
| 흰 글자를 `var(--color-surface)`로 | 3.3 "흰색 / `accent`" 등, 흰색 토큰 없음. `--color-surface`가 `#FFFFFF` | **받아들임.** 값이 같고 대비 검사(`WHITE`/`accent` 6.65 등)가 지킨다. `surface`가 바뀌면 흰 글자도 바뀌는 묶임이 생기니, 바꿀 일이 생기면 그때 `--color-on-accent` 같은 토큰을 spec에 더한다. spec 고침 없음 |
| 사용자 ID 대화 상자 뒤 `color-mix(in srgb, var(--color-text) 40%, transparent)` | 3.2에 뒤 배경 토큰 없음, "색은 `var(--…)`로만" | **받아들임.** 토큰에서 만든 장식 색이라 3.2 규칙(색 값을 직접 쓰지 않음)과 맞고 글자를 담지 않는다. `color-mix`를 모르는 오래된 브라우저에서는 선언이 무시되어 브라우저 기본 뒤 배경이 나올 뿐이다 |
| 아바타 48px | 3.5·3.7에 크기 값 없음 | **받아들임.** 테스트가 기대는 값이 아니고(머리말: 정한 값은 선택자·문구·시간·표시 규칙) `viewBox` 64에 맞춘 크기다. spec 고침 없음 |
| `#avatar-status` 글자색 `text-muted` | 3.3 끝 문장 "상태는 `#avatar-status`(`text` / 머리 띠)로도 보인다" | **맞음.** 3.3 표에 `text-muted` / 머리 띠 세 색 5.81부터 6.08까지 행이 있어 4.5 이상이다. 끝 문장은 상태를 글자로도 보인다는 뜻으로 읽음. spec 고침 없음 |
| `AVATAR_LABELS`를 넣지 않음 | 11장 표, 18.2 5b "JS 0" | **맞음.** 5b의 "준비됐어요"는 `index.html` 글자이고 상태 바꾸기·표는 6a(18.1) |

### 4. 자산 확인 (spec 3.1, `AC20-4`, POL-54)

| 확인 | 결과 |
| --- | --- |
| 자산이 3.1 표의 셋뿐 | 인라인 `<svg id="avatar">`(원 4개, 방사형 그라데이션 2개, 점 3개를 좌표로 직접 그림, 정지점 색은 클래스 `.orb-stop-*`로 토큰을 받음), `--grad-header`(`linear-gradient`), CSS 도형. 그림 파일·`<img`·`@font-face`·`@import`·외부 URL 없음(grep, `test_static_assets_are_listed_own_files`, QA `test_ac20_4_*`) |
| `url(` | `index.html`의 `fill="url(#orb-fill)"` 하나(SVG 안 참조) |
| 글꼴 | `--font-sans: system-ui, sans-serif`만(예전 글꼴 이름 목록도 지움) |
| 다른 서비스의 이름·로고·아이콘 | 없음. 클래스 이름은 `avatar`, `orb`, `orb-halo`, `orb-shine`, `orb-ring`, `orb-dots`, `orb-stop-*`, `avatar-status`와 기존 이름뿐, 새 화면 글자는 "준비됐어요" 하나. 모델 이름 없음(POL-20) |
| CSP·`style` 속성 | `mount.py` 바뀜 0. HTML·SVG에 `style` 속성 없음(`test_index_links_only_local_assets`), `xmlns` 없음 |

### 5. spec 대조표

| spec 절 | 결과 | 근거 |
| --- | --- | --- |
| 2.1 파일 (5b 몫 `tokens.css` 새 파일, `styles.css` 다시 씀, `index.html`) | 맞음 | `static/` 바로 아래, 하위 폴더 없음 |
| 2.2-1 하위 폴더 없음 | 맞음 | `test_static_assets_are_listed_own_files`, 금지 패턴 검사가 `tokens.css`까지 |
| 2.2-3 `tokens.css`를 `styles.css` 앞 별도 `<link>`, `@import` 없음 | 맞음 | `index.html:7`, `test_index_links_tokens_before_styles` |
| 2.2-4 CSP, `style` 속성 없음(SVG 안 포함) | 맞음 | 4장 |
| 2.2-2·5~9 | 맞음(바뀜 없음) | JS 바뀜 0 |
| 3.1 방향과 자산 | 맞음 | 밝은 테마 하나, 4장 |
| 3.2 토큰 | 맞음 | 56개 모두 표 값과 같음(리뷰 스크립트로 표를 읽어 대조, QA `test_ac20_5_color_tokens_have_spec_values`), `:root` 하나, `styles.css`에 `#`·`rgb(`·`hsl(` 없음. 3.2 "쓰는 곳"과 실제 쓰임 대조: 승인 영역·AI 고지 `warning`, 오류 줄 `notice`, 기한 지남 `danger-bg/text`, 지우기 `danger`, 서비스 알림 띠 `band`, 선택된 대화 `accent-soft`, 사용자 말풍선 `surface-muted`, 장식 테두리만 `border`, 입력창·버튼 테두리 `border-strong`. `success`·`info`·`orb-warm` 토큰은 아직 안 씀(6a·6b·5c 몫, 정지점 클래스는 있음) |
| 3.3 대비 | 맞음 | 표 25+2+3 짝 계산 일치(Dev·QA 테스트), 표 밖 실제 쓰임 짝도 모두 기준 이상(R-1). 상단 바 버튼 테두리는 R-3 |
| 3.4 배치 | 해당 없음(5c), 전역 `[hidden]`만 당겨 넣음 | 세 칸·`899px` 그대로. 3장 |
| 3.5 상단 바 | 5b 몫 맞음 | 순서 아바타 → `h1` → `#avatar-status` → `.user`(고지, ID, 버튼). `#open-activity` 없애기·대화 상자 위치 계산은 5c. `top` 76px는 3장 |
| 3.6 보기 탭 | 해당 없음(5c) | |
| 3.7 아바타 | 5b 몫(정지) 맞음 | SVG 구조·클래스 이름(정한 값)이 예시와 같음, 정지점 색은 CSS, `transform-box: fill-box; transform-origin: center`, idle 고리·점 숨김, 움직임 줄이기 규칙. 상태 바꾸기·움직임은 6a |
| 3.8 키보드와 초점 | 초점 모양만 당겨 넣음, 맞음 | 3장, R-2. 나머지 5c |
| 3.9 AI 고지 | 맞음 | `#ai-notice`·`ai-badge`·`ai-notice-intro` 그대로, 모양만 바뀜. `AC14-3` 알림 띠(`band-bg`) ≠ 비서 답변(`surface`) |
| 3.10, 4장~11장 | 해당 없음 | 5c 이후 |
| 12.1 그대로 두는 선택자 | 맞음 | `index.html`·JS 선택자 바뀜 0. CSS 규칙에서 없어진 선택자는 `.approvals[hidden]`·`.summary[hidden]`(전역 규칙이 대신)과 `.dialog-head h2`(`dialog h2`가 대신)뿐 |
| 12.2 | 해당 없음(5c) | |
| 12.3 5b 선택자 | 맞음 | `#avatar`(`data-state="idle"`), `.orb`, `.orb-ring`, `.orb-dots`, `.orb-halo`, `#avatar-status`(`role=status`, "준비됐어요") |
| 13장 외부 의존성·저장소·시계·환경 변수 | 맞음 | 새 의존성·저장소 없음, `mount.py` 바뀜 0 |
| 14장 AC 매핑(5b 몫: `AC20-5` 로컬, `AC20-4` 로컬, `AC20-1`·`AC20-3` 정지 부분) | 맞음(문구 R-4) | Dev 로컬 38, QA 로컬 39·화면 4, 리뷰 13 |
| 14.1 5b "기존 테스트 바뀜 없음(모양만 바뀜)" | 맞음 | `tests/ui` 바뀜은 QA 새 파일 하나(+81), 기존 22개 파일 바뀜 0, CI `ui` 152 passed |
| 15장 로그 | 맞음 | JS 바뀜 0 |
| 16장 비기능 | 5b 몫 맞음 | 대비(3.3, R-1), 움직임 줄이기(3.7). 키보드만·390px 가로 스크롤·44px는 5c |
| 17장 실행 명령 | 맞음 | `uv run pytest tests/unit/test_design_tokens.py` |
| 18.1 순서 2, 앞선 것 5a | 맞음 | base `main`(5a merge 뒤) |
| **크기** (D-9, I-29, 18.2) | **맞음(400 아래)** | `git diff --numstat origin/main...HEAD -- app/`: `styles.css` +151 −117, `tokens.css` +69, `index.html` +24 = **361줄**(리뷰 커밋은 테스트·문서만이라 그대로). spec 어림 약 342(1.06배), 400 기준 아래. 나누지 않았고 커밋은 18.2의 나눔 자리(5b-1 토큰·상단 바·대화 `80aa080`, 5b-2 할 일·승인·대화 상자 `399d183`)대로 둘 |
| 19장 W-n | 해당 없음 | W-24는 5c(3장) |
| 20장 SQ | 맞음 | SQ-8 "준비됐어요" 그대로. 새 결정 없음 |

정책서 POL-n: POL-54(직접 만든 자산, 시스템 글꼴, 아바타, 움직임 줄이기, 대비 4.5:1)는 4장·3.3·3.7로 확인, 키보드만·30초 알림은 5c·6b. POL-40(고지·AI 답변 표시는 끌 수 없음)은 요소·글자 그대로이고 모양만 바뀜. POL-22(외부 자원 없음, 글자 그대로)·POL-20(모델 이름 없음) 지킴. POL-49 상태 이름은 6a(5b는 SQ-8의 "준비됐어요"만). 서버 동작을 바꾸지 않아 그 밖의 POL은 해당 없음.

체크리스트 메모: JS 바뀜 0이라 실패 경로(I-16)·응답 순서 경합(I-21·I-30)·uuid `id` 정렬(I-31)은 바뀜 없음(새 테스트에도 정렬 없음). 측정 테스트(I-22) 해당 없음. 쌓인 PR 아님. 커밋 메시지 Jira 키는 모두 `KAN-48`(브랜치·spec과 같음). main의 최근 워크플로(CI·deploy `634ede4`)는 모두 성공.

### 6. QA spec 질문 처리

QA 질문 0, 하네스 요청 0. 문서 정리 제안 1과 Dev spec 질문 1(같은 내용)은 R-4로 정함: 2.1 표 "들어오는 PR" 칸이 답을 주므로 skill 5장대로 spec 문구를 고침(제품 결정 아님). Dev 테스트(2.1 표 안)와 QA 테스트(그 PR까지 모두 있음)가 함께 새 문구를 덮는다. 6b가 마지막 PR이 되면 "같음"이 된다.

### 7. 남은 위험, merge 전에 사람이 볼 것

- 이용 안내 `top: 76px`(QA 5장): 좁은 폭에서 `.user`가 여러 줄로 접히면 상단 바가 76px보다 높아져 대화 상자가 상단 바 아래쪽(버튼 줄)에 겹칠 수 있다. 고지는 `.user`의 첫 줄이라 지금 계산으로는 가려지지 않고, 지금 화면 테스트(기본 폭의 `is_uncovered`)는 모두 통과한다. 5c의 위치 계산(3.5, W-24)이 없애며, 5c QA가 390px에서 확인할 항목.
- 상단 바 버튼 테두리 대비(R-3): 5c 좁은 화면 배치에서 버튼이 머리 띠 왼쪽 약 19% 안에 놓이면 3.0 아래.
- 움직임 줄이기 전역 규칙: 6a는 상태별 정지 모양을 `animation` 없이 만들어야 한다(`*`의 `animation: none !important`가 이긴다).
- 정적 파일 캐시(R-5): 배포 직후 다시 온 사용자에게 옛 `styles.css`가 섞일 수 있다(모양만, 재검증되면 사라짐).
- PR이 main보다 `behind`(KAN-46 PR 1a). 화면 파일과 겹치지 않고 충돌 없음. 저장소 규칙이 최신 반영을 요구하면 merge 전에 main을 합치고 CI를 다시 본다.

### 8. 실행 결과

| 무엇 | 명령 | 결과 |
| --- | --- | --- |
| 화면 제외(로컬, 리뷰 시작 head `e62fc42`) | `uv run pytest -q -m "not ui and not perf"` | 884 passed, 1 skipped, 153 deselected |
| 화면 제외(로컬, 리뷰 커밋 뒤) | `uv run pytest -q -m "not ui and not perf" --cov --cov-fail-under=85` | 897 passed, 1 skipped, 153 deselected, 커버리지 99.43% (884 + 리뷰 13) |
| 대비만 | `uv run pytest tests/unit/test_design_tokens.py` | 48 passed (Dev 35 + R-1·R-2 13) |
| 린트 | `uv run ruff check .`, `uv run ruff format --check .` | 통과 |
| 화면(`ui`) | CI만(로컬 브라우저 없음) | QA head `e62fc42`: 152 passed |

### 9. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/38 |
| CI (QA head `e62fc42`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49337926297 (`test` 994 passed 1 skipped, `ui` 152 passed, `allure-report` success), build https://github.com/psk84/sdlc-prototype1/actions/runs/49337925704 |
| CI (리뷰 head) | push 뒤 결과는 PR 리뷰 코멘트와 G5 보고에 적음 (리뷰 테스트 커밋 `98f30fd` 포함) |
| 테스트 리포트 | CI `allure-report` 작업 산출물 |

## PR 5c 배치와 보기 (PR #41)

기준 브랜치 `agent/dev-KAN-48-5c`(분기점 main `bfed56f`, 5b merge 뒤). 리뷰 시작 head `1775250`(QA 커밋). 그 사이 main에 KAN-50 PR 2a(#40, `62f24f5`)가 더해져 PR이 `CLAUDE.md`·`README.md` 상태표에서 충돌했다. `git merge origin/main`으로 합치고(rebase·강제 push 없음, 머지 커밋 `f4784ef`) 두 쪽 내용을 모두 남겼다(갱신 행은 5c QA·Dev 기록 뒤에 main의 KAN-50 2a 기록을 "이전:"으로 이음, README 스프린트 5 행은 main 글에 5a·5b merge·5c PR 문장을 더함). 화면 파일은 겹치지 않았다.

### 1. 결론

**merge 가능.** 5c가 맡은 spec 3.4부터 3.6까지, 3.8, 3.10, 4장, 8장이 문서와 맞다. 보기 탭(움직이는 tabindex, 화살표로 바로 바뀜), 활동 기록을 "알림과 기록" 보기로 옮김(들어갈 때만 다시 읽음, 떠나면 `activitySeq`로 늦은 응답 버림), 좁은 화면(720px, 아래 고정 탭, 대화 목록 서랍), 건너뛰기 링크, 이용 안내 위치 계산, 연습 모드 표시(`/health` 한 번, ID 전, `/v1` 아님), 5b R-3 상단 바 버튼 테두리 대비가 모두 코드와 테스트에 있다. 차단·주요 0. 리드가 G2 위임으로 정한 QA 질문 둘을 반영했다(R-1 코드, R-2 spec 문구).

- Dev 해석으로 spec을 고친 수: **1** (14.1 5c "준비만 바뀜" 행에 `test_spec_behaviour.py`를 더함, R-2. SQ-5c-2는 spec이 아니라 코드를 spec 11장에 맞춤, R-1)
- 고친 지적 4(R-1 경미·코드, R-2 경미·문서, R-3 경미·테스트 추가, R-4 경미·테스트 경합), 기록만 한 제안 2(R-5, R-6). 사람 결정 없음.
- 이 PR은 분할 계획의 마지막 PR이 아니다(18.1 순서 3, D-4). 이번 지시에 따라 merge는 리드가 한다.

### 2. 지적

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 경미 | `static/index.html` 보기 탭 3개, `messages.js`, `view-nav.js`, `app.js` | spec 11장 `VIEW_LABELS` 행, QA SQ-5c-2·Dev 질문 (b), 리드 결정(G2 위임) | 탭 글자(대화 / 할 일 / 알림과 기록)가 `index.html` 고정 글자였다. spec 11장은 `messages.js`의 `VIEW_LABELS`로 두고 "그 밖 화면 글자(HTML에 그대로)" 행에는 탭 이름이 없다 | 고침 `a6b8465`(Dev 역할). `messages.js`에 `VIEW_LABELS`(`data-view` 값 → 글자, `Object.freeze`), `view-nav.js` `renderViewTabs()`가 각 탭 앞에 텍스트 노드로 넣음(배지 `#records-badge`보다 앞이라 탭 이름이 "알림과 기록"으로 시작, 3.6), `app.js`가 `renderGuide()` 옆에서 한 번 부름. 선택자·`aria-*`·화면 글자 그대로. 로컬 `test_web_static.py::test_view_tab_labels_come_from_messages_js`(HTML 탭에 글자 없음, 상수 값, 가져오기·넣기). 변이(HTML에 "대화"를 되돌림) 실패, 되돌려 통과. 기존·QA 화면 테스트(접근성 이름 "대화" 등) CI 통과 |
| R-2 | 경미(문서) | spec 14.1 5c "준비만 바뀜" 행 | QA SQ-5c-1·Dev 질문 (a), 리드 결정(G2 위임) | `test_spec_behaviour.py`가 5c에서 할 일 확인 전 `show_view(page, "할 일")` 2곳만 더했는데(기대 바뀜 0) 14.1의 5c 행 목록에 없었다(이 파일은 6a 행에만) | spec 14.1 행에 파일을 더하고 변경 이력 "Review 정리(R-2)". 6a 행은 그대로. 동작 변경 없음. Confluence·Notion 사본은 merge 뒤 |
| R-3 | 경미(테스트 추가) | `tests/ui/test_ac20_design.py::test_records_view_after_user_change_never_shows_previous_users_rows` | spec 4.3 "첫 응답 전(빈 글자 숨김)", W-4, I-30 (라), QA 남은 위험, Dev (f) | 사용자를 바꾼 뒤 이전 사용자의 기록 행이 숨은 보기 DOM에 남는데, 새 사용자가 들어갈 때 응답 전에 잠깐 보일 수 있는지 테스트가 없었다. 코드상으로는 `showView`가 보기를 보인 뒤 같은 작업 안에서 `hooks.viewChanged` → `openActivity()`가 목록을 비우고 그린다(그리기 사이에 브라우저가 화면을 그릴 틈이 없음) | 테스트 추가 `3dd2e8d`. 앨리스 기록 2개를 본 뒤 "알림과 기록"에서 bob으로 바꾸고, bob의 요청을 붙잡은 채 `page.evaluate` 안에서 탭을 눌러 클릭 직후(같은 작업, 그리기 전) 보기 보임·행 0·빈 글자 숨김을 확인, 요청이 bob 헤더인지, 응답 뒤 빈 글자. `openActivity`의 목록 비우기를 빼면 행 2로 실패한다. CI `ui` 통과. 깜빡임 없음 → 결함 아님 |
| R-4 | 경미(테스트 경합) | `tests/ui/test_qa_ac20_5c_narrow.py::test_ac20_5_keyboard_only_send_switch_views_and_approve`, `tests/ui/test_ac20_design.py::test_ac20_5_keyboard_only` | I-30 (라)의 테스트 쪽, CI 실패 | 머지 커밋 `f4784ef`와 `3dd2e8d`의 CI `ui`에서 QA 테스트 `[narrow-390]`이 연달아 실패(`#tab-todos` 초점 아님). 보내기는 다시 읽기 셋(`afterSend`)이 끝난 뒤 `finally`에서 입력창에 초점을 준다(5c 전부터의 동작). 좁은 화면은 입력창에서 탭까지 Shift+Tab 정지점이 적어 그 전에 탭에 닿고, 늦게 온 `focus()`가 초점을 입력창으로 끌어가 화살표가 먹지 않았다. QA head `e65ad82`에서는 통과했고 앱 코드 바뀜은 없다 | 고침 `bad407c`. QA 테스트는 보낸 뒤 `expect(#message-input).to_be_focused()`로 `finally`를 기다린 뒤 Shift+Tab(보내기 버튼이 잠겨 초점이 빠졌다가 돌아오는 지점이라 정확한 동기점). Dev 테스트는 입력창에서 Enter로 보내 초점이 처음부터 입력창이라 같은 방법을 못 써, 다시 읽기 응답 셋을 `expect_response`로 받은 뒤 300ms 두고 진행. 기대는 그대로(약하게 하지 않음). CI `ui` 207 passed |
| R-5 | 제안 | `static/view-chat.js` `sendMessage` `finally` | 문서 근거 없음(3.8은 보기 탭을 바꾸면 초점이 탭에 남는다고만) | R-4의 원인: 사용자가 답을 받은 뒤 다시 읽기가 끝나기 전에 초점을 옮기면 입력창으로 끌려온다(키보드 사용자). 5c 전부터의 동작이고 6a가 보내기를 다시 쓴다(spec 5장) | 기록만. 6a에서 "초점이 아직 입력창·보내기 버튼·`body`일 때만 입력창으로"를 고려 |
| R-6 | 제안 | `app.js` `chooseConversation`, `styles.css` `.conversations:not(.open)` | 문서 근거 없음(3.8은 서랍을 Escape로 닫을 때만 초점을 정함) | 좁은 화면에서 서랍의 대화 줄을 Enter로 고르면 서랍이 닫히며 초점이 있던 줄이 사라져 초점이 `body`로 간다. 다음 Tab은 문서 처음부터 | 기록만. 6a·6b에서 고른 뒤 초점을 `#toggle-conversations`나 입력창으로 보낼지 spec에서 정함 |

### 3. Dev가 spec과 다르게 한 점 (PR 본문 c부터 f까지) 판단

| 점 | spec | 판단 |
| --- | --- | --- |
| (c) 상단 바 버튼 테두리 `--color-text-muted`(`.topbar button`) | 3.3 표에 `text-muted` / 머리 띠 세 색 5.81부터 6.08까지 행이 있음. 5b R-3은 "버튼 자리나 3.3 표를 고친다(5c spec 판단)" | **맞음.** 표 안의 토큰만 쓰고 토큰 값은 그대로. Dev 단위 테스트가 머리 띠 101점 최저 5.81, 흰 바탕 6.98을 계산하고, 이전 값(2.96)이 실패함도 보임. QA가 그려진 색으로 따로 확인. 3.3 표 고침 불필요(글자 짝으로 이미 있음) |
| (d) 이용 안내 `style.top`과 CSSOM 사용자 속성 `--dialog-top`을 함께 넣음 | 3.5 "`getBoundingClientRect().bottom + 8`을 `dialog.style.top`에(CSSOM, 2.2-4)", 좁은 화면 `max-height`는 CSS | **맞음.** `--dialog-top`은 CSS `max-height: calc(100vh - var(--dialog-top) - …)`가 쓴다(좁은 화면은 `--tap-min`도 뺌). **CSP**: `style-src 'self'`(`'unsafe-inline'` 없음)는 HTML의 `style` 속성과 `<style>` 요소, `setAttribute("style", …)`를 막지만 `element.style.top = …`·`style.setProperty(…)` 같은 CSSOM 대입은 막지 않는다(CSP 3). `mount.py` 바뀜 0, `index.html`에 `style` 속성 없음(`test_index_links_only_local_assets`). 실제로 CSP가 걸린 `live_server`에서 Dev·QA 화면 테스트가 계산된 `top` = 상단 바 아래 끝 + 8(±1.5px)을 확인하고 통과하므로 CSP 아래에서 적용됨이 보였다 |
| (e) 대화 목록 서랍을 `hidden` 속성이 아니라 클래스 `open`과 720px 질의로 숨김 | 3.4 끝 문장 "보기와 서랍을 `hidden` 속성으로 숨기는데"(전역 `[hidden]` 규칙의 이유), 9장 "좁은 화면 대화 목록: 720px 이하이고 서랍을 엶 / 닫힘", 4.1 "넓은 화면에서는 목록을 늘 보인다" | **받아들임(spec 고침 없음).** 정한 값은 9장 표시 규칙과 선택자(`#conversation-rail`, `#toggle-conversations` `aria-expanded`)이고 둘 다 맞다. `hidden` 속성으로 하면 폭이 바뀔 때마다 JS가 넓은 화면에서 다시 보여야 하는데, 질의로 하면 넓은 화면이 늘 보인다. `display: none`이라 닫힌 서랍의 줄은 초점·접근성 트리에서도 빠진다(QA 키보드 테스트가 건너뜀을 확인). 3.4 문장은 `display` 클래스가 `hidden`을 이기지 않게 하는 전역 규칙의 이유로 읽음 |
| (f) `#records-badge`는 숨긴 빈 자리, 사용자를 바꾼 뒤 이전 사용자의 기록 행이 숨은 보기 DOM에 남음 | 12.3 "`#records-badge` 5c(자리), 6b(숫자)", 4.3 "들어갈 때마다 처음부터 읽는다", W-4 | **맞음.** 배지는 12.3대로. 숨은 행은 `hidden` 보기 안이라 보이지도, 접근성 트리에도 없고, 들어가는 순간 같은 작업 안에서 비워진다(R-3 테스트). 이전 사용자의 늦은 응답은 `generation`과 `activitySeq`로 버린다(QA `test_ac15_4_late_response_of_previous_user_is_not_shown`) |
| (a)·(b) | 6장 | 리드 결정으로 R-2·R-1 |

### 4. 경합과 실패 경로 (I-16, I-21, I-30)

| 꼴 | 5c 해당 | 코드 | 테스트 |
| --- | --- | --- | --- |
| (가) 같은 목록 요청 둘의 응답 역순 | 활동 기록(떠났다 다시 들어감) | `loadActivities`의 `seq === state.activitySeq`, 떠나면 `closeActivity()`가 `activitySeq += 1` | QA `test_spec_4_3_late_activity_response_after_leaving_view_is_dropped` |
| (나) 먼저 붙인 항목을 늦은 전체 목록이 덮음 | 5c에 해당 요청 없음(6a·6b) | | |
| (다) 편집 중 갱신 | 5c는 보기를 바꿔도 다시 읽지 않아(W-3) 새로 생긴 갱신 없음 | 할 일 고치기 중 보기를 떠났다 와도 `#todo-list`를 다시 그리지 않음 | 기존 KAN-28 테스트(준비만 바뀜) |
| (라) 보기·사용자 전환 직후 | 활동 기록 응답이 보기를 떠난 뒤 도착, 사용자를 바꾼 뒤 이전 사용자 응답, 새 사용자가 들어갈 때 남은 행 | `current()`가 `generation`·`activitySeq`·`state.view === "records"`를 그릴 때 봄, `clearScreen`이 `showView("chat")` → `closeActivity()`, `openActivity`가 먼저 비움 | QA 위 테스트·`test_ac15_4_late_response_of_previous_user_is_not_shown`, 리뷰 R-3 |
| 실패 경로 | `/health` 실패·500·JSON 아님·`real`·모르는 값, 활동 기록 조회 실패 | `loadPracticeMode`는 `response.ok`이고 `llm_mode === "practice"`일 때만 보임, 예외는 삼킴 | Dev `test_ac18_3_badge_hidden_on_failure`, QA 7가지(500인데 몸통 `practice` 포함), `test_ac15_4_load_failure_shows_error_text_in_dialog` |
| 요청 중 다른 동작 | 보내는 중 보기 바꾸기, 보낸 뒤 바로 초점 옮기기 | 보내기는 보기와 무관, 끝나면 입력창 초점(R-5) | R-4로 테스트 경합 고침 |

uuid `id` 정렬(I-31): 앱 코드·새 테스트·도우미에 정렬 없음(diff에서 `sort`·`order_by` 0).

### 5. 자산·CSP 확인 (spec 2.2-4, 3.1, 13장, `AC20-4`)

| 확인 | 결과 |
| --- | --- |
| 새 파일 | `view-nav.js` 하나(2.1 표 "5c"). 하위 폴더 없음, 그림 파일·`<img`·`@font-face`·외부 URL 없음(`test_static_assets_are_listed_own_files`, QA `test_ac20_4_*` 로컬·화면) |
| 새 글자 | 탭 이름(R-1로 `messages.js`), "입력창으로 건너뛰기", "대화 목록", "활동 기록"(11장 "HTML에 그대로" 행), "연습 모드"·`title`(`PRACTICE_LABEL`·`PRACTICE_TITLE`, 11장). 다른 서비스 이름·로고 없음, 모델 이름 없음(POL-20, Dev·QA가 실제 어댑터 서버로 확인) |
| CSP·`mount.py` | 바뀜 0. HTML에 `style` 속성 없음. 이용 안내 위치는 CSSOM(3장 (d)) |
| 새 외부 의존성·저장소·환경 변수 | 없음(`localStorage`는 기존 `aibo.userId`만) |

### 6. spec 대조표

| spec 절 | 결과 | 근거 |
| --- | --- | --- |
| 2.1 파일(5c 몫 `view-nav.js`) | 맞음 | `static/` 바로 아래 |
| 2.2 제약(하위 폴더, CSP, `textContent`, 기존 선택자) | 맞음 | 5장. 글자는 `textContent`·텍스트 노드로만(`prepend(문자열)`도 텍스트 노드) |
| 2.3 모듈 사이 규칙 | 맞음 | `view-nav.js`는 `dom`·`messages`·`state`만 가져옴, 보기끼리 가져오지 않음(`test_web_module_wiring.py`), `hooks.viewChanged`는 `state.js` 표와 `app.js` `Object.assign`에 함께 있음 |
| 3.3 대비 | 맞음 | 새 짝 `accent-strong`/`accent-soft`(선택된 탭 8.55), 흰색/`accent-strong`(배지 10.31), `info-text`/`info-bg`(연습 모드 7.73) 모두 표 안. 상단 바 버튼 테두리 3장 (c) |
| 3.4 배치 | 맞음 | 넓은 화면 탭 알약 묶음, 대화 보기 `260px | 1fr`, 할 일·기록 최대 760px 가운데, 720px 질의(`899px` 없앰), 아래 고정 탭과 본문 아래 여백, 서랍(3장 (e)) |
| 3.5 상단 바 | 맞음 | 순서 아바타 → `h1` → 상태 → 고지·연습 모드 → 사용자·버튼, `#open-activity` 없앰, 이용 안내 위치 계산(W-24) |
| 3.6 보기 탭 | 맞음 | `nav#view-nav` `role=tablist` `aria-label=보기`, 탭 id·`data-view`·`aria-controls` 표 그대로, 클래스 `.tabs` 아님, 움직이는 tabindex, 화살표·Home·End로 바로 바뀜(W-21), 보기 `role=tabpanel` `hidden`, 들어갈 때만 활동 기록(W-3), 사용자 바꾸면 대화 보기(W-4). 탭 글자 위치는 R-1 |
| 3.7 아바타 | 해당 없음(6a) | |
| 3.8 키보드와 초점 | 맞음(제안 R-5·R-6) | 건너뛰기 첫째(`hidden` 아님, 화면 밖, 초점 때 보임), 순서 상단 바 → 탭 → 승인 → 대화 보기, 닫힌 서랍 줄 건너뜀, 탭을 바꿔도 초점은 탭, Escape로 서랍 닫고 초점 `#toggle-conversations` |
| 3.9 AI 고지 | 맞음 | 보기 밖 상단 바, 모든 보기·390px(Dev·QA `AC20-6`) |
| 3.10 옮겨 가는 곳 | 맞음 | 표 그대로 |
| 4.1 대화 보기 | 맞음 | `#conversation-rail` `aria-label=대화 목록`, 서랍 버튼은 제목 줄 왼쪽, 고르면 닫힘, `role=dialog` 아님 |
| 4.2 할 일 보기 | 맞음 | 오른쪽 칸 내용을 그대로 옮김 |
| 4.3 알림과 기록 보기 | 맞음 | `#activity-section`(5c는 2만), 들어갈 때 처음부터, 떠나면 `activitySeq` 올림, 첫 응답 전 빈 글자 숨김(R-3) |
| 4.4 승인 영역, 대화 상자 | 맞음 | 보기 밖, 좁은 화면 버튼 `--tap-min` |
| 5장·6장·7장 | 해당 없음(6a·6b) | |
| 8장 연습 모드 | 맞음 | `fetch("health")` 한 번(ID와 무관, `/v1` 아님, 사용자 헤더 없음), 200이고 `practice`일 때만, 글자·`title`, 사용자를 바꿔도 다시 읽지 않음(QA) |
| 9장 표시 규칙 | 맞음 | `#practice-badge`, `#records-badge`(빈 자리), 좁은 화면 대화 목록, `#toggle-conversations`, `#skip-to-input`, 승인 영역 |
| 10장 경합 | 5c 몫 맞음 | 4장 |
| 11장 화면 문구 | 맞음(R-1 뒤) | `VIEW_LABELS`, `PRACTICE_LABEL`·`PRACTICE_TITLE`, "HTML에 그대로" 행의 글자 |
| 12장 선택자 | 맞음 | 12.1 그대로(목록·버튼·빈 상태), 12.2 없어진 셋, 12.3 5c 몫 모두 있음(`test_index_has_view_tabs_and_panels` 등) |
| 13장 | 맞음 | 5장 |
| 14장 AC 매핑(5c 몫 `AC20-1`, `AC20-4` 화면, `AC20-5` 5c 몫, `AC20-6`, `AC18-3`) | 맞음 | Dev 화면 22, QA 화면 32, 리뷰 화면 1(R-3), 로컬 Dev 5·리뷰 1(R-1). 14장 표의 5c 몫 테스트 이름 11개(`test_ac20_1_chat_view_first`부터 `test_health_before_id_is_not_v1`까지)가 모두 Dev 테스트에 그대로 있음 |
| 14.1 기존 테스트 영향 | 맞음(R-2 뒤) | 바뀐 기존 화면 테스트 16개 파일(도우미 3 포함)을 줄 단위로 봄: 할 일 테스트 5개 파일의 바뀜은 `show_view(page, "할 일")` 48줄·`"대화"` 1줄·import만, 지운 줄은 import 줄 바꿈뿐. 활동 기록 셋은 여닫기 도우미만, `test_ac14_ai_notice.py`는 14.1이 지우라 한 "한 번에 하나만" 한 줄만 지움, `test_smoke.py`는 14.1 "기대 바뀜" 그대로(이름 그대로). 함수 삭제·이름 바꿈·건너뛰기·xfail 0. `test_spec_behaviour.py`는 R-2로 근거 생김 |
| 15장 로그 | 맞음 | `console.log` 없음 |
| 16장 비기능 | 5c 몫 맞음 | 키보드만(Dev·QA, R-4), 390px 가로 스크롤 없음·44px(QA), 대비 |
| 17장 실행 명령 | 맞음 | |
| 18.1 순서 3, 앞선 것 5b·KAN-46 PR 1 | 맞음 | base `main`(5b·1a·1b merge 뒤) |
| **크기** (D-9, I-29, 18.2) | **맞음(400 아래)** | `git diff --numstat origin/main...HEAD -- app/`: Dev 316줄 + 리뷰 R-1로 늘어난 11줄(`messages.js` +3, `view-nav.js` +7, `app.js` +1. R-1 커밋 자체는 19줄이지만 `index.html` 탭 3줄과 `app.js` import 줄은 Dev가 더한 줄을 고친 것이라 합계가 늘지 않음) = **327줄**(`styles.css` 92, `app.js` 88, `index.html` 44, `view-nav.js` 40, `view-activity.js` 14, `view-guide.js` 15, `dom.js` 13, `state.js` 8, `messages.js` 7, `view-chat.js` 6). spec 어림 약 375(0.87배), 400 기준 아래라 나누지 않음. 커밋은 18.2의 나눔 자리(5c-1 보기 탭·활동 기록 `3ff4767`, 5c-2 서랍·건너뛰기·위치 `d207004`, 연습 모드 `04936bc`)대로 |
| 19장 W-n | 맞음 | W-1·2·3·4·18·19·20·21·24 넣음(5c 몫) |
| 20장 SQ | 맞음 | SQ-5(720px), SQ-6("알림과 기록"), SQ-9(`show_view`) |

정책서 POL-n: POL-40(고지·AI 답변 표시는 모든 보기에서, 끌 수 없음) 상단 바 보기 밖으로 지킴. POL-54(키보드만, 대비, 직접 만든 자산, 시스템 글꼴) 지킴(30초 알림은 6b). POL-22(글자 그대로, 외부 자원 없음)·POL-20(모델 이름 없음) 지킴. POL-41(활동 기록은 자기 것만, 조회 실패 문구) 옮긴 뒤에도 기존 테스트 통과. 서버 동작을 바꾸지 않아 그 밖의 POL은 해당 없음.

체크리스트 메모: 측정 테스트(I-22) 해당 없음. 쌓인 PR 아님. 커밋 메시지 Jira 키는 모두 `KAN-48`(브랜치·spec과 같음). main의 최근 워크플로(CI·deploy `62f24f5`, `bfed56f`, `9012f9a`)는 모두 성공. QA 하네스 요청 0.

### 7. QA spec 질문 처리

| ID | 질문 | 결정 | 반영 |
| --- | --- | --- | --- |
| SQ-5c-1 | `test_spec_behaviour.py`가 5c에서 준비만 바뀌었는데 14.1 5c 행에 없음(Dev (a)) | 리드가 2026-12-14 사람이 맡긴 G2 위임으로 결정: spec 문구를 고친다(문서 맞추기, 제품 변경 아님) | spec 14.1 5c "준비만 바뀜" 행에 파일 추가, 변경 이력 "Review 정리(R-2)", 계획서 기록 표 |
| SQ-5c-2 | 탭 글자를 11장대로 `messages.js`에 두나, `index.html`에 두나(Dev (b)) | 리드가 같은 G2 위임으로 결정: 코드를 spec에 맞춘다(문서·코드 맞추기, 제품 변경 아님) | Dev 역할로 `VIEW_LABELS`를 `messages.js`로 옮기고 JS가 넣음(R-1, `a6b8465`), 계획서 기록 표 |

둘 다 "사람 결정" 아님. 하네스 요청 0.

### 8. 남은 위험, merge 전에 사람이 볼 것

- 보낸 뒤 초점이 입력창으로 끌려오는 동작(R-5): 키보드 사용자가 답을 받고 바로 보기 탭으로 가면 다시 읽기가 끝날 때 입력창으로 돌아갈 수 있다. 5c 전부터의 동작이고 6a가 보내기를 다시 쓴다.
- 좁은 화면 서랍에서 대화를 고르면 초점이 `body`로(R-6).
- 정적 파일 캐시(5a R-3·5b R-5): 5c는 `index.html`과 여러 모듈을 함께 바꾼다. 다시 온 사용자가 새 `index.html`과 휴리스틱 캐시된 옛 `app.js`·`dom.js`를 받으면 `#open-activity` 등 없는 요소를 찾다 멈출 수 있다(재검증되면 사라짐). `/static` `Cache-Control: no-cache`를 화면 트랙에서 정할 때가 가까워졌다.
- `AC20-3`(아바타 상태), `AC20-4` 스트리밍 경로, `AC20-5` 알림 끄기는 6a·6b 몫.
- spec 14.1 고침(R-2)의 Confluence·Notion 사본 반영은 merge 뒤.

### 9. 실행 결과

| 무엇 | 명령 | 결과 |
| --- | --- | --- |
| 화면 제외(로컬, 머지 커밋 `f4784ef`) | `uv run pytest -m "not ui and not perf" --cov --cov-fail-under=85` | 1100 passed, 2 skipped, 207 deselected, 커버리지 99.45% |
| 화면 제외(로컬, 리뷰 커밋 뒤) | 같음 | 1101 passed, 2 skipped, 208 deselected, 커버리지 99.45% (+ R-1 1) |
| 린트 | `uv run ruff check .`, `uv run ruff format --check .` | 통과 |
| 화면(`ui`) | CI만(로컬 브라우저 없음) | `f4784ef`: 205 passed 1 failed(R-4), `3dd2e8d`: 206 passed 1 failed(R-4, 리뷰 R-3 테스트는 통과), `bad407c`: **207 passed** |
| 성능 | CI `-m perf` | 1 passed |

### 10. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/41 |
| CI (머지 커밋 `f4784ef`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49371872295 (`test` success, `ui` 205 passed 1 failed: R-4) |
| CI (R-4 고친 뒤 `bad407c`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49373445453 (`test` 1101 passed 2 skipped, perf 1 passed, `ui` 207 passed, `allure-report` success), build https://github.com/psk84/sdlc-prototype1/actions/runs/49373445361 |
| CI (이 보고서 커밋) | 문서만 바뀜. 결과는 PR 리뷰 코멘트와 G5 보고에 적음 |
| 테스트 리포트 | CI `allure-report` 작업 산출물 |

## PR 6a 스트리밍 표시 (PR #44)

기준 브랜치 `agent/dev-KAN-48-6a`(분기점 main `e4178eb`, KAN-50 PR 2b merge 뒤라 스트림 경로가 main에 있음). 리뷰 시작 head `1d09c0e`(QA 커밋, CI 성공). 충돌 없음(`mergeable_state` clean). 리뷰는 새 작업 트리에서 했다.

### 1. 결론

**merge 가능.** 6a가 맡은 spec 5장(보내기 흐름, 이벤트별 화면, SSE 읽기 규칙, 접근성, 스트림 전 오류, 끊김, 409 잠금), 3.7 아바타 상태, 9장의 초안·아바타·`#typing` 행, 10.2 (라)의 `done`, 12.3 6a 선택자, KAN-46 spec 6장 계약이 코드와 테스트에 있다. 차단·주요 0. 리드가 G2 위임으로 정한 QA spec 질문 둘(SQ-6a-1, SQ-6a-2)을 spec에 반영했다.

- Dev 해석으로 spec을 고친 수: **3** (R-3 14.1 6a 행에 `test_spec_behaviour.py` monkeypatch 바꿈, R-4 5.1-7 초점 조건, R-5 5.2 따라 내려감 기준을 초안 목록으로. 모두 코드가 이미 하는 일을 적은 것이고 동작 변경 없음)
- 고친 지적 5(R-1 경미·코드, R-2 경미·코드 정리, R-3·R-4·R-5 경미·문서), 기록만 한 제안 2(R-6, R-7). 사람 결정 없음.
- 이 PR은 분할 계획의 마지막 PR이 아니다(18.1 순서 4, D-4). 이번 지시에 따라 merge는 리드가 한다.

### 2. 지적

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 경미 | `static/stream.js` `createSseParser().push`, `readEvents` 끝 | spec 5.3-3(`\r`도 줄 끝), SSE 규칙 | 조각 끝의 `\r`은 다음 조각의 `\n`을 기다리려고 남겨 두는데, 몸통이 끝났을 때도 남겨 두었다. 그래서 `\r`만으로 끝나는 마지막 묶음(예: `event: done\rdata: {…}\r\r`로 몸통 끝)이 버려져 `done`이 끊김으로 바뀌었다(Node로 재현: `{"type":"disconnect"}`). 서버는 `\n`만 보내므로 지금 운영 영향은 없고(끊김이면 다시 읽기로 저장된 답을 찾음), QA도 이 꼴을 테스트 준비에서 피했다(QA 보고 6장) | 고침 `45822a8`(Dev 역할). `push(text, end)`: 몸통 끝 flush에서만 끝 `\r`을 줄 끝으로 읽음(바뀐 줄 4). 빈 줄로 끝나지 않은 묶음은 그대로 버림. 로컬 단위 테스트 2개(`test_read_events_cr_at_the_very_end_of_the_body_still_ends_the_event`, `test_parser_end_flag_reads_a_trailing_cr_as_a_line_end`). 고치기 전 코드로 되돌리면 둘 다 실패, 되돌려 통과 |
| R-2 | 경미(정리) | `static/api.js` `sendMessage` | spec 1장·5.1-5(보내기는 스트림 경로), 2.1 `api.js` 행(6a는 `streamMessage` 추가), Dev 질문 2 | 화면은 동기 전송을 더 부르지 않는데 `api.sendMessage`가 남아 있었다(앱·테스트 어디서도 부르지 않음, spec이 남기라고 하지 않음) | 지움 `f8957b9`(3줄). `test_web_static.py::test_screen_sends_through_stream_route`에 `api.js`에 `sendMessage(`와 동기 POST 경로가 없음을 더함(되돌리면 실패). 동기 경로 `POST …/messages`는 서버 API로 그대로 |
| R-3 | 경미(문서) | spec 14.1 6a "준비만 바뀜" 행 | QA SQ-6a-1·Dev 질문 5, 리드 결정(G2 위임) | `test_spec_behaviour.py::test_internal_error_shows_policy_text_and_keeps_input`의 `monkeypatch` 대상이 `chat.send` → `chat.run`으로 바뀌었는데(기대 그대로) 14.1 6a 행에 없었다 | spec 14.1 6a 행에 테스트 이름과 바뀜(스트림 경로의 작업이 `run`을 부름, 화면은 HTTP 500 대신 `error` 이벤트 `INTERNAL_ERROR`)을 더함. 변경 이력 "Review 정리(R-3·R-4·R-5)". 스트림 전 500은 QA `test_ac22_3_pre_stream_json_error_…[500]`이 덮는다 |
| R-4 | 경미(문서) | spec 5.1-7 | QA SQ-6a-2, 5c Review R-5 제안, 리드 결정(G2 위임) | spec은 "끝: … 입력창에 초점"인데 코드(`view-chat.js` `endSend`)는 초점이 아직 입력창·보내기 버튼·`body`일 때만 입력창으로 보낸다(5c R-5 제안을 6a가 반영) | spec 5.1-7에 그 조건과 "보내는 동안 옮긴 초점은 그대로 둔다"를 적음. 코드 바뀜 없음 |
| R-5 | 경미(문서) | spec 5.2 끝 줄 | Dev 질문 3, spec 5.2 "사용자가 위로 올려 읽는 중이면 따라가지 않는다" | spec은 "메시지 목록이 아래 끝에 있을 때만 초안이 자랄 때 따라간다"인데 코드는 초안 목록 `#stream-list`를 메시지 목록 아래 따로 두고(`max-height: 40vh`, 넘치면 따로 스크롤) 초안 목록이 아래 끝일 때만 따라간다. 메시지 목록의 위치는 초안이 자라도 바뀌지 않으므로(QA `test_spec_5_2_draft_follows_only_when_at_bottom`) "올려 읽는 중이면 옮기지 않음"이라는 뜻은 지킨다 | 받아들이고 spec 5.2 문장을 초안 목록 기준으로 고침(문서 맞추기, 화면 문구·선택자·표시 규칙 바뀜 없음) |
| R-6 | 제안 | `static/avatar.js` `setAvatarState`, `view-chat.js` `onStatus` | KAN-46 spec 6.4(phase 다섯만), Dev 질문 4 | 모르는 `phase`의 `status`는 아바타를 그대로 두고 비서 초안 글자는 지운다. 서버 계약 밖 값이고, 초안 지우기는 6.5 규칙 4("`status`를 받으면")와 같은 쪽, 화면은 3.7 일곱 상태 밖으로 가지 않는다(QA `test_unknown_phase_…`) | 기록만. spec에 적지 않음(계약 밖 값의 방어 처리) |
| R-7 | 제안 | `static/view-chat.js` `sendMessage`의 `knownIds` | spec 5.1-3("지금 메시지 목록의 id 집합"), 5.6-3 | 대화를 고른 직후 메시지 목록 응답이 오기 전에 보내면 `knownIds`가 비어 있다. 그 보내기가 끊기면 확인 읽기가 그 대화의 **예전** 같은 문장(예: 매일 보내는 "오늘 할 일 알려줘")과 그 답을 저장 확인으로 볼 수 있다(목록 읽기 몇백 ms 안에 보내고, 끊기고, 같은 문장이 예전에 있어야 함). spec대로의 동작이다 | 기록만. 6b나 후속에서 "목록 첫 응답 전에는 보내기를 잠그거나 `knownIds`를 확인 첫 회차 전에 다시 읽기"를 spec에서 정할지 고려 |

### 3. Dev PR 질문 판단

| # | Dev 질문 | 판단 |
| --- | --- | --- |
| 1 | 사용자 중지 버튼 없음 | **맞음.** spec 5장·12.3에 없고 끊는 때는 사용자 바뀜뿐(5.3-10) |
| 2 | 동기 `api.sendMessage`를 남김 | **지움(R-2).** 쓰는 곳 없고 spec이 남기지 않는다. 크기 +1줄(363 → 364) |
| 3 | 초안 목록 `max-height: 40vh` 따로 스크롤 | **받아들임, spec 문장 고침(R-5)** |
| 4 | 모르는 phase는 아바타 그대로, 초안 지움 | **받아들임(R-6 기록)** |
| 5 | `test_spec_behaviour.py` monkeypatch 바꿈이 14.1에 없음 | **SQ-6a-1, 리드 결정으로 R-3** |
| 6 | 이 보내기에서 대화를 만들면 `knownIds` 빈 집합 | **맞음.** 새 대화는 메시지가 없다. 비슷하지만 다른 경우(고른 직후, 목록 전)는 R-7 |
| 7 | W-7 알림 다시 읽기, 10.2 (가)(나)(다)는 6b | **맞음.** 18.1이 6b에 "6·7장, 10장 나머지". (나)의 계기(폴링)와 (가)의 `reminderSeq`·`ideaSeq`·`conversationSeq`는 6b에 생긴다. 6a에서 생길 수 있는 (나)(대화를 고른 직후 목록 응답 전에 `done`)는 기존 R-7 병합(`mergeLoaded`, 서버 목록 뒤에 없는 로컬 메시지)으로 남는다 |

### 4. 집중 확인 (SSE 읽기, 감시, 끊김, 경합, 보안)

| 항목 | spec | 코드 | 테스트 | 결과 |
| --- | --- | --- | --- | --- |
| `\r\n`·`\r` 줄끝, 조각 경계 | 5.3-3 | `push`가 `\r\n?` → `\n`, 조각 끝 `\r`은 다음 조각까지 보류, 몸통 끝이면 줄 끝(R-1) | Dev 단위 `test_parser_accepts_crlf_and_cr_…`, 리뷰 R-1 둘, QA 화면 `test_spec_5_3_parser_rules_…` | 맞음(R-1 뒤) |
| 한글이 바이트 중간에서 잘림 | 5.3-3 | `TextDecoder("utf-8")` `{ stream: true }`, 끝에 `decode()` flush | Dev `test_read_events_keeps_korean_split_inside_a_character`, QA 화면 | 맞음 |
| 주석·keepalive, `data` 여러 줄, 나쁜 JSON | 5.3-4 | `:` 줄 버림, `data`를 `\n`으로 이어 `JSON.parse`, 실패면 묶음 버림, `seq`가 정수가 아니면 버림 | Dev 단위 3개, QA 화면 | 맞음 |
| `seq` 중복·역순 | 5.3-5 | `payload.seq <= lastSeq`면 버림(버린 묶음은 `lastSeq`를 바꾸지 않음) | Dev `test_parser_drops_repeated_and_older_seq` | 맞음 |
| `done`·`error` 뒤 멈춤 | 5.3-6 | `ended` 뒤 묶음을 나누지 않고 버퍼 비움, 읽기 고리 끝, `reader.cancel()` | Dev `test_parser_stops_after_done_or_error`, QA `test_spec_5_3_events_after_done_in_same_body_are_ignored` | 맞음 |
| 200인데 `text/event-stream` 아님 | 5.3-2 | 몸통 취소, `INTERNAL_ERROR`(끊김 확인 안 함) | Dev 단위, QA 화면 | 맞음 |
| 몸통 끝·읽기 실패 = 끊김 | 5.3-7·8 | `chunk.done`이나 `reader.read()` 예외면 `{type:"disconnect"}`(받은 `done`이 있으면 `done`) | Dev 단위, QA 화면(읽기 오류) | 맞음 |
| 45초 감시, keepalive가 다시 잼 | 5.3-9, W-9 | 읽기마다 새 45초 시계(`Promise.race`), 바이트가 오면 시계 지움. keepalive도 바이트라 다시 잼 | Dev `test_read_events_silence_past_limit_is_disconnect`·`test_idle_limit_is_45_seconds`, QA `test_w9_…`(44초 그대로, keepalive 뒤 다시 잼, 45초 넘김 `checking`) | 맞음. 응답 머리 전(`fetch`가 아직 안 끝남)에는 감시가 없다(spec도 "바이트를 받은 뒤"). 서버는 검사 뒤 바로 스트림을 연다 |
| 끊김 확인 일정 | 5.6-2, W-8 | 2·7·…·62초 `setTimeout` 13개, 65초 `finish(null)`. 앞 읽기가 안 끝났으면 그 회차 건너뜀(`busy`), 읽기 실패는 `null`로 다음 회차 | Dev 단위 4개(일정, 포기, 겹침 건너뜀, 사용자 바뀜), QA `test_w8_…`(1.9초 0번, 2.1초 1번, 12.1초 건너뜀, 62.1초까지 12번, 65.1초 문구) | 맞음 |
| 확인 조건 | 5.6-3 | `hasSavedReply`: `knownIds`에 없는 `user`, `trim()` 비교, 그 뒤 `assistant` | Dev 단위 2개, QA 화면(앞뒤 공백, 아는 id, 다른 글자) | 맞음(R-7 제안) |
| 확인 중 401·그 밖 실패 | 5.6-6 | 401이고 지금 사용자면 `handleError`(ID 대화 상자, `generation` 바뀜), 그 밖은 `null` | QA `test_spec_5_6_401_…`, `test_ac22_5_read_failure_…` | 맞음 |
| 사용자 바꾸면 끊음 | 5.3-10, 5.6-7 | `clearScreen` → `stopStream()`이 `AbortController.abort()`, 초안 비움, 아바타 `idle`. 이후 콜백은 `stream !== mine`·`current()`로 버림, 확인 회차는 `isCurrent()`로 끝남(새 읽기 없음) | QA `test_spec_5_3_10_…`(signal abort, 초안·문장 없음), `test_spec_5_6_user_change_stops_checking`(70초 동안 이전 대화 읽기 0) | 맞음 |
| 초안은 보낸 대화에 묶임 (W-22), (라) `done` 뒤 | 5.2, 10.2 (라) | `renderDrafts()`가 `stream.conversationId !== state.selectedId`면 숨김(`renderMessages`마다 부름), `finishSaved`는 보낸 대화가 열렸을 때만 붙이고 다시 읽기는 늘 | Dev `test_drafts_stay_with_their_conversation`·`test_race_d_done_after_switch_not_appended`, QA 같은 꼴 둘 | 맞음 |
| 끝난 뒤 초점 | 5.1-7(R-4) | `endSend`: 활성 요소가 입력창·보내기 버튼·`body`일 때만 | QA `_expect_idle_after_end`(끝 꼴 다섯) | 맞음 |
| XSS(서버 글자) | 2.2-5, POL-22 | 초안은 `textElement`(`textContent`)와 텍스트 노드 `appendData`, 저장된 메시지는 기존 `messageItem`. `innerHTML`류 없음 | 정적 금지 패턴 검사(바로 아래 파일 전부), `test_screen_sends_through_stream_route`(`appendData`, `textContent +=` 없음) | 맞음 |
| 같은 출처 | 2.2-9, `AC20-4` | 상대 경로 `v1/…/messages/stream`, 외부 URL 없음 | QA `test_ac20_4_streaming_send_makes_only_same_origin_requests`, 정적 검사 | 맞음 |
| 움직임 줄이기 | 3.7, POL-54 | 전역 `animation: none !important; transition: none !important`, 정지 모양은 `visibility`·`stroke-dasharray`·`fill`·`opacity`로만 | Dev `test_ac20_3_reduced_motion_no_animation`, QA 4개(일곱 정지 모양이 서로 다름, 화면 전체 움직임 없음) | 맞음 |
| 직접 만든 자산, 모델 이름 | 3.1, POL-20, `AC20-4` | 새 파일 `stream.js`·`avatar.js`(2.1 표 안), 그림·글꼴·`url(`(`url(#` 밖) 없음. 정적 파일에 모델·다른 서비스 이름 없음(`grep`) | `test_static_assets_are_listed_own_files` | 맞음 |

uuid `id` 정렬(I-31): 앱 코드·새 테스트·도우미에 정렬 없음(`sort`는 기존 `format.js` 요일 정렬뿐). 측정 테스트(I-22) 해당 없음. 쌓인 PR 아님.

### 5. spec 대조표

| spec 절 | 결과 | 근거 |
| --- | --- | --- |
| 2.1 파일(6a 몫 `stream.js`, `avatar.js`) | 맞음 | `static/` 바로 아래. `api.js` `streamMessage`(R-2로 동기 `sendMessage` 지움) |
| 2.2 제약 | 맞음 | 하위 폴더 없음, `style` 속성 없음, 글자는 `textContent`·텍스트 노드, 오류 문구는 `ERROR_MESSAGES`만(새 코드·문구 없음), 상대 경로 |
| 2.3 모듈 사이 규칙 | 맞음 | `stream.js`는 화면 요소를 만지지 않고(가져오는 것 없음) 콜백·결과로 넘김. `avatar.js`는 `dom`·`messages`만. 다시 읽기는 `hooks.afterSend()` |
| 3.7 아바타 | 맞음 | `data-state` 일곱, 글자 `AVATAR_LABELS`(11장 그대로), 움직임 시간 4·1.6·1.2·1·2·1.2·3초, 정지 모양 표대로, `approval`은 `status` 동안만(W-23, 끝나면 `idle`). `idle` 숨쉬기는 4초 `alternate`(한 번 커졌다 작아지는 데 8초)라 "4초 숨쉬기"를 한 방향 4초로 읽음 |
| 3.9 AI 고지 | 맞음 | 초안에 "AI 답변" 없음, 저장된 답에만(QA) |
| 4.1 대화 보기 상태 | 맞음 | 보내는 중·끊김 확인 중·오류 행(9장과 같음) |
| 5.1 보내기 흐름 | 맞음(R-4 뒤) | 검사 → 대화 만들기 → 잠금·`thinking` → 사용자 초안 → 스트림 → 끝 |
| 5.2 이벤트별 화면 | 맞음(R-5 뒤) | `status` 초안 지움(비서 초안 없으면 만들지 않음), `text` `appendData`, `done` 저장본으로·늘 다시 읽기, `error` 문구·입력창 그대로·다시 읽기 없음, keepalive·모르는 이벤트 무시. `#stream-list` `aria-live=off`, `.message` 아님 |
| 5.3 SSE 읽기 규칙 1부터 10까지 | 맞음(R-1 뒤) | 4장 |
| 5.4 접근성 | 맞음 | `#avatar-status` 같은 글자 다시 안 넣음(W-10), 초안 `aria-live=off` |
| 5.5 스트림 전 오류 | 맞음 | 200이 아니면 JSON 오류를 `ApiError`로(기존 `request`), 401 ID 대화 상자, 404 대화 빼고 목록, 409·429·400 문구, `fetch` 실패 `INTERNAL_ERROR` 문구, 모두 입력창 그대로·초안 지움 |
| 5.6 끊김 | 맞음 | 4장. 성공이면 서버 목록으로 그림(R-7 병합)·입력창 비움·다시 읽기, 65초 실패면 `LLM_UNAVAILABLE` |
| 5.7 409와 잠금 | 맞음 | 스트림·확인 중 버튼 `disabled`, 입력창 `readOnly`, Enter 막음(기존 `state.sending`), 다시 시도 없음 |
| 9장 표시 규칙(6a 몫) | 맞음 | 아바타 `idle` 아닌 상태, 초안 말풍선(열린 대화가 보낸 대화이고 확인 중 아님), `#typing` |
| 10.1 다시 읽기(6a 몫) | 맞음 | `done`·확인 성공: 대화 목록·할 일·요약·승인(다가오는 알림은 6b). `error`·확인 실패: 없음. 404: 대화 목록 |
| 10.2 경합 | 6a 몫 맞음 | (라) `done`. (가)(나)(다)는 6b(3장 7) |
| 11장 문구 | 맞음 | `AVATAR_LABELS`(정적 검사가 표와 대조) |
| 12.3 선택자(6a) | 맞음 | `#avatar[data-state]`, `#avatar-status`, `#stream-list`, `li.draft.draft-user`, `li.draft.draft-assistant` |
| 13장 | 맞음 | 새 외부 의존성·저장소·환경 변수 없음, `mount.py`·CSP 그대로 |
| 14장 AC 매핑(6a 몫) | 맞음 | 14장 6a 행 테스트 이름 14개(`test_ac22_4_error_clears_draft_keeps_input`부터 `test_drafts_stay_with_their_conversation`까지, `test_race_b_…`는 6b)가 Dev 화면 테스트에 그대로 있음. QA 화면 43, 리뷰 로컬 2(R-1) |
| 14.1 기존 테스트 영향 | 맞음(R-3 뒤) | 바뀐 기존 테스트는 `test_spec_behaviour.py` 3곳(경로 패턴 2, monkeypatch 1)과 `test_ac20_design.py`(머리말·추가만). 함수 삭제·이름 바꿈·건너뛰기·xfail 0 |
| 15장 로그 | 맞음 | `console.log` 없음 |
| 16장 비기능 | 6a 몫 맞음 | 움직임 줄이기 |
| 18.1 순서 4, 앞선 것 5c·KAN-46 PR 2 | 맞음 | base main(5c·2a·2b merge 뒤) |
| **크기** (D-9, I-29, 18.2) | **맞음(400 아래)** | `git diff --numstat origin/main...HEAD -- app/`: Dev 363줄 + 리뷰 R-2 1줄(지운 3줄이 Dev의 `api.js` 바꿈과 겹쳐 합계는 +1, R-1은 새 파일 안 4줄 바꿈이라 0) = **364줄**(`view-chat.js` 165, `stream.js` 129, `styles.css` 31, `api.js` 12, `messages.js` 11, `avatar.js` 10, `dom.js` 3, `app.js` 2, `index.html` 1). spec 어림 약 366(0.99배), 400 아래라 나누지 않음. 커밋은 18.2 나눔 자리(6a-1 `6cb99ef`, 6a-2 `e969447`)대로 |
| 19장 W-n | 맞음 | W-5·6·7(6a 몫)·8·9·10·22·23 |
| 20장 SQ | 맞음 | SQ-8(`idle`·`checking` 글자) |
| KAN-46 spec 6장 계약 | 맞음 | 6.1 `fetch` + 몸통 읽기(POST), 6.2 스트림 전 JSON 오류, 6.3 `text/event-stream`·keepalive, 6.4 이벤트 넷과 `seq`, 6.5 규칙 4·5·6(늘 다시 읽음), 6.6 이어 받기 없이 목록 다시 읽기 |

정책서 POL-n: POL-20(모델 이름 없음), POL-22(글자 그대로·외부 자원 없음), POL-23(문구는 코드로), POL-39·44(409는 문구만, 다시 시도 없음), POL-40(AI 표시는 저장된 답에), POL-49(진행 상태 이름 다섯 그대로, 지시문·도구 원문은 화면에 없음), POL-54(움직임 줄이기, 직접 만든 자산) 지킴. 서버 동작을 바꾸지 않아 그 밖의 POL은 해당 없음.

체크리스트 메모: 커밋 메시지 Jira 키는 모두 `KAN-48`(브랜치·spec과 같음). main의 최근 워크플로(CI·deploy `e4178eb`, `563e054`, `62f24f5`)는 모두 성공. QA 하네스 요청 0.

### 6. QA spec 질문 처리

| ID | 질문 | 결정 | 반영 |
| --- | --- | --- | --- |
| SQ-6a-1 | `test_spec_behaviour.py::test_internal_error_shows_policy_text_and_keeps_input` monkeypatch `chat.send` → `chat.run`이 14.1 6a 행에 없음 | 리드가 23:00 G2 위임으로 결정: 14.1 6a 행에 더한다(문서 맞추기, 제품 변경 아님) | spec 14.1(R-3), 변경 이력, 계획서 기록 표 07:21 |
| SQ-6a-2 | 5.1-7 "입력창에 초점"과 코드의 R-5 조건이 다름 | 리드가 같은 G2 위임으로 결정: 5.1-7에 조건(입력창·보내기 버튼·`body`일 때만)을 적는다 | spec 5.1-7(R-4), 변경 이력, 계획서 기록 표 07:21 |

둘 다 "사람 결정" 아님. 이것으로 G4는 통과로 본다. 하네스 요청 0.

### 7. 남은 위험, merge 전에 사람이 볼 것

- R-7: 대화를 고른 직후 목록 응답 전에 보낸 메시지가 끊기면, 예전의 같은 문장을 저장 확인으로 볼 수 있다(드묾). 6b·후속에서 정할지 판단.
- 응답 머리가 오기 전(`fetch`가 안 끝남)에는 45초 감시가 없다. 서버는 검사 뒤 바로 스트림을 열므로 지금은 해당 없음.
- 끊김 확인 기한 65초는 서버 `LLM_TIMEOUT_SECONDS`를 따라가지 않는다(spec 20.2, 기존).
- 정적 파일 캐시(5a R-3·5b R-5): 6a는 `index.html`·`dom.js`·`view-chat.js`·새 모듈을 함께 바꾼다. 휴리스틱 캐시된 옛 모듈과 새 `index.html`이 섞이면 `#stream-list`를 못 찾고 멈출 수 있다(재검증되면 사라짐).
- `tests/unit/test_web_stream.py`는 Node가 없으면 건너뛴다(CI `test`에는 Node가 있어 돈다). 같은 규칙은 CI `ui`가 브라우저에서 본다.
- spec 고침(R-3·R-4·R-5)의 Confluence·Notion 사본 반영은 merge 뒤.

### 8. 실행 결과

| 무엇 | 명령 | 결과 |
| --- | --- | --- |
| 화면 제외(로컬, 리뷰 커밋 `f8957b9`) | `uv run pytest -m "not ui and not perf" --cov --cov-fail-under=85` | 1205 passed, 3 skipped, 266 deselected, 커버리지 99.37% (QA head 1203 + 리뷰 R-1 2) |
| 린트 | `uv run ruff check .`, `uv run ruff format --check .` | 통과 |
| 화면 제외(CI `test`, `f8957b9`) | 같음 | 1205 passed, 3 skipped, 266 deselected |
| 성능(CI) | `uv run pytest -m perf` | 1 passed |
| 화면(CI `ui`, `f8957b9`) | `uv run pytest -m ui`(로컬 브라우저 없음) | **265 passed**(Dev 222 + QA 43, 리뷰가 화면 테스트를 바꾸지 않음) |

### 9. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/44 |
| CI (리뷰 시작 head `1d09c0e`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49405549690 (성공) |
| CI (리뷰 코드 커밋 `f8957b9`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49408363719 (`test` 1205 passed 3 skipped, perf 1 passed, `ui` 265 passed, `allure-report` success), build https://github.com/psk84/sdlc-prototype1/actions/runs/49408363577 (success) |
| CI (이 보고서 커밋) | 문서만 바뀜. 결과는 PR 리뷰 코멘트와 G5 보고에 적음 |
| 테스트 리포트 | CI `allure-report` 작업 산출물 |

## PR 6b-1 할 일 줄 알림과 해볼 만한 일 (PR #48)

기준 브랜치 `agent/dev-KAN-48-6b`(PR 3c #47 merge 뒤 main `26dbd53`을 합침). 리뷰 시작 head `56a3fc5`(Dev D-6b1-1 고침 뒤, CI 성공: `test` 1760 passed 3 skipped, `ui` 327 passed). QA 다시 확인이 같은 브랜치에서 함께 돌았다(QA `ce314f7`, `a9205ab`, `dbe0f38`, `824304a`, `fe680cc`). 리뷰는 새 작업 트리에서 했고, push 전마다 브랜치를 받아 그 위에 올렸다. 충돌 없음.

### 1. 결론

**merge 가능.** 6b-1이 맡은 spec 6장(해볼 만한 일: 언제 보이나, 읽기와 그리기, 누르기), 7.1 시각 형식, 7.2 할 일 줄 알림 표시와 "끄기", 3.8 할 일 줄 "끄기" 초점, 9장의 `#chat-empty`·칩·할 일 줄 알림 행, 10.1의 새 대화·대화 고르기·할 일 줄 끄기 행, 10.2 (가)(라)의 해볼 만한 일, 11장 문구, 12.3 6b-1 선택자, KAN-47 spec 8.1·8.2·8.3의 6b-1 몫이 코드와 테스트에 있다. 차단·주요 0. QA 결함 D-6b1-1은 고쳐졌고(QA 다시 확인 G4 통과), 리드가 G2 위임으로 정한 SQ-6b1-1·SQ-6b1-2가 spec에 들어 있다.

- Dev 해석으로 spec을 고친 수: **2** (SQ-6b1-1 3.8 할 일 줄 "끄기" 초점, SQ-6b1-2 7.2 잠금 문구. 둘 다 코드가 이미 하던 일을 리드 결정으로 spec에 적은 것, `03deb4c`)
- 고친 지적 2(R-1 경미·코드와 spec 3.8 한 줄, R-2 경미·테스트), 6b-2로 넘기는 경미 1(R-3), 기록만 한 제안 2(R-4, R-5). 사람 결정 없음.
- 이 PR은 분할 계획의 마지막 PR이 아니다(18.2, 마지막은 6b-2 #49, D-10). 이번 지시에 따라 merge는 리드가 한다.

### 2. 지적

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 경미 | `static/view-todos.js` `focusFailedTodoRow`, `runTodoAction` | spec 3.8(초점이 사라지는 동작), 16장 "키보드만으로 모든 기능", KAN-25 2.3 "실패" 행 | 할 일 줄 "끄기"가 404가 아닌 이유(500, 400, 네트워크)로 실패하면 줄과 "끄기"는 남는데 초점을 되돌리는 코드가 없었다. `runTodoAction`은 요청 동안 그 버튼을 `disabled`로 잠그므로(KAN-25 2.2) 초점이 빠질 수 있고, 실패 뒤 `focusFailedTodoRow`는 고치기·확인 상태일 때만 초점을 옮긴다. spec 3.8은 성공과 404만 정했다 | 고침 `ac3a22c`(Dev 역할): `runTodoAction`에 `retry` 선택자, 끄기 실패면 그 줄 "끄기"로 초점. 화면 테스트 `test_ac21_reminder_screen.py::test_clear_from_todo_row_failure_returns_focus_to_clear`(키보드 Enter, 500). spec 3.8에 "그 밖의 실패는 줄과 '끄기'가 남으므로 초점은 그 '끄기'로"를 더함 `d4aa563`, 변경 이력 "Review 정리(R-1)". QA가 다시 확인에서 같은 줄을 `test_qa_ac21_6b1_clear_focus.py::test_spec_3_8_clear_other_failure_returns_focus_to_same_clear_button[500,network]`로 따로 고정(`824304a`). 로컬에 브라우저가 없어 고치기 전 코드로 실패하는지는 확인하지 못했다(CI `ui`에서 고친 코드로 통과) |
| R-2 | 경미(테스트) | `tests/ui/test_kan48_races.py`, `test_qa_kan48_6b1_ideas_races.py` | spec 6.2("`ideaSeq`로 마지막 요청의 응답만"), 10.2 (가), 체크리스트 I-21·I-30 | (가) 테스트 셋(Dev 1, QA 2)이 모두 **다른** 빈 대화 둘을 차례로 열어 요청 둘을 만든다. 그러면 옛 응답은 그릴 때의 대화 비교(경합 라)로도 버려져, `ideaSeq` 비교를 지워도 통과한다. 같은 대화에서 요청이 두 번 나가는 경우(보내기가 실패해 빈 대화가 다시 보임, W-11)는 `ideaSeq`만 막는다 | 화면 테스트 `test_kan48_races.py::test_race_a_ideas_same_conversation_only_last_response` 더함 `091e794`: 빈 대화 하나, 첫 요청 붙잡음, 스트림 경로 429로 보내기 실패 → 둘째 요청, 둘째 먼저 놓고 첫째를 놓아도 둘째 칩만. 앱 코드는 이미 맞음 |
| R-3 | 경미(6b-2로) | `static/view-chat.js` `loadConversations` | spec 10.2 (가) "같은 목록 요청 둘", 7.4-3 | `conversationSeq`는 처음부터 읽기(`reset`)와 "대화 더 보기"(`more`)가 같은 순번을 쓴다. 처음부터 읽기가 진행 중일 때 "더 보기"를 누르면 새 처음부터 응답이 버려지고, 옛 목록 뒤에 옛 오프셋의 다음 쪽이 붙는다(다음 처음부터 읽기까지 맨 위 순서가 옛것). 이 PR에서는 처음부터 읽기가 보내기 뒤·404 뒤에만 나가 드물다. 6b-2에서 폴링의 새 알림마다 처음부터 읽기가 나가면 겹칠 일이 늘어난다 | 이 PR에서는 고치지 않음(spec 글자대로이고 Dev가 `conversationSeq` 테스트를 6b-2로 둠, 리드 결정). 6b-2에서 "처음부터 읽기가 진행 중이면 더 보기를 잠그거나, 더 보기 응답만 이후 처음부터 읽기로 버리기" 중 하나를 정하고 테스트할 것을 제안 |
| R-4 | 제안 | `static/view-todos.js` `refreshTodosAfterAction` | KAN-13 spec 6.1·`AC9-5`(목록을 다시 그리면 고치기·확인 중인 줄은 보기로) | 줄 B를 고치는 중에 줄 A의 "끄기"를 누르면, 성공 뒤 다시 그리기로 B의 저장 안 한 입력값이 사라진다. 기존 고치기·지우기 흐름과 같은 규칙(다른 줄의 동작은 모드를 바꿈)이고 POL-28(실패 시 입력값 유지)과 10.2 (다)(폴링)에는 해당하지 않는다 | 기록만 |
| R-5 | 제안 | `static/format.js` `formatReminderTime` | spec 7.1, KAN-49 `TodoOut.remind_at`(UTC `Z`) | 잘못된 시각 문자열이면 `Intl.DateTimeFormat.formatToParts`가 `RangeError`를 던져 할 일 목록 그리기 전체가 멈춘다. 서버 계약상 `reminder_state`가 있으면 `remind_at`은 유효한 시각이라 지금은 생기지 않는다 | 기록만(계약 밖 값) |

### 3. Dev PR 질문 판단

| # | Dev 질문 | 판단 |
| --- | --- | --- |
| 1 | 크기로 6b-1 / 6b-2 나눔(D-9) | **맞음.** spec 18.2 나눔 자리 그대로. 6b-1 `app/` 171줄(리뷰 뒤) |
| 2 | 지우기 확인 중인 줄에도 "끄기" | **맞음.** 9장 "`SCHEDULED`이고 고치는 중이 아님" 글자대로, 리드 결정, QA 테스트가 고정 |
| 3 | 인사·묶음 이름을 `messages.js`에서 JS로 | **맞음.** 11장 상수, 5c R-1 `VIEW_LABELS`와 같은 방식. 접근성 이름은 QA가 대조 |
| 4 | `conversationSeq`를 6b-1에 넣고 테스트는 6b-2 | **받아들임.** R-3을 6b-2에 함께 볼 것 |
| 5 | 6a R-7 `knownIds` | 6b-1 범위 밖. 6a 리뷰 기록 그대로 |
| 6 | 6b-2 최근 알림 해석 | 6b-2 리뷰 몫 |

### 4. 집중 확인

| 항목 | spec | 코드 | 테스트 | 결과 |
| --- | --- | --- | --- | --- |
| 서버 글자에 `innerHTML` 없음 | 2.2-5, POL-22, KAN-47 8.1 | 칩 글자는 `textElement`(`textContent`), `data-idea-id`는 `dataset`, `prompt`는 입력창 `value`, 알림 글자는 `textElement`. 정적 파일 전체에 `innerHTML`·`insertAdjacentHTML`·`outerHTML`·`document.write` 없음(`grep`) | 정적 금지 패턴 검사, QA `test_spec_6_2_draws_what_it_gets_as_plain_text` | 맞음 |
| `#chat-empty` 조건과 읽기 때 | 6.1, 6.2, W-11·W-12, 10.1 | `renderChatEmpty`: 사용자 ID, 보내는 중 아님, (고른 대화 없음 → 목록 첫 응답 뒤 0개) 또는 (메시지 목록 응답을 받은 대화이고 0개). 숨김→보임이거나 보이는 채로 대화가 바뀌면(`emptyFor`, D-6b1-1) 한 번 읽음. `renderConversations`·`renderMessages`·`renderComposer`가 같은 상태를 보고 부르므로 한 그리기에서 두 번 읽지 않음 | Dev 6, QA 21(첫 화면, 새 대화 둘, 메시지 있음 0번, 보낸 뒤 숨김, ID 전 0번, 실패 6꼴, 401) | 맞음. 빠지는 요청: 없음(새 대화·다른 빈 대화로 옮김·보내기 실패 뒤 다시 보임 모두 읽음). 남는 요청: 같은 빈 대화를 다시 고르는 것은 목록에서 막혀 있고(`chooseConversation`), 입력할 때마다 부르는 `renderComposer`는 상태가 같아 읽지 않음 |
| 그릴 때 다시 봄, 순번 | 6.2, 10.2 (가)(라) | `loadIdeas`: 요청 전 칩 비우고 숨김, 응답은 `current()`(사용자), `seq === ideaSeq`, `#chat-empty`가 보임, 같은 대화일 때만 그림. 실패는 조용히(401만 사용자 ID) | Dev (가)(라) 2 + R-2 1, QA (가) 2·(라) 3·사용자 바꾸기 3 | 맞음(R-2로 같은 대화 (가)도 고정) |
| 칩 누르기 | 6.3, `AC19-3` | `value`를 `prompt`로 바꿈, `input` 이벤트로 글자 수·보내기 버튼, 초점·커서 끝. 보내지 않음 | Dev 2, QA 2(클릭, Tab·Enter·Space, 쓰기 요청 0) | 맞음 |
| 초점 | 3.8 | 칩 3개는 `#chat-empty`가 대화 머리 아래·메시지 목록 위에 있어 입력창 앞 Tab 정지점. 할 일 줄 끄기: 성공 → 같은 줄 "고치기", 404 → KAN-25 "지운 뒤", 그 밖 실패 → 그 "끄기"(R-1) | QA `test_qa_ac21_6b1_clear_focus.py` 7, Dev 404·실패 2 | 맞음(R-1 뒤) |
| `todoBusy` 잠금 | 7.2(SQ-6b1-2), KAN-25 2.2 | 끄기는 `runTodoAction` 그대로: 할 일 탭과 `#todo-list button[data-action]` 전부 `disabled`, 클릭 처리기가 `todoBusy`면 무시, 요청 중 다시 그려도 `applyTodoBusy`, 끝(다시 읽기까지)에 풂. 입력칸은 막지 않음 | QA `test_spec_7_2_todo_buttons_locked_while_clearing_and_one_request` | 맞음 |
| 한국 시간 형식 | 7.1, W-13 | `Intl.DateTimeFormat("ko-KR", { timeZone: "Asia/Seoul", month/day "numeric", hour/minute "2-digit", hourCycle "h23" })`의 부분으로 "M월 D일 HH:mm". `h23`이라 자정은 `00`(`hour12: false`의 `24` 문제 없음) | Dev 단위(Node): KST 09:00, UTC 전날 → KST 다음 날 00:05, 해 넘김 1월 1일 00:00, 08:59, 빈 값. QA 화면: 브라우저 시간대 `America/Los_Angeles`에서도 한국 시간, 12월 13일 00:30, 1월 1일 08:00 | 맞음 |
| 직접 만든 자산·원래 문구, 모델 이름 | 3.1, 11장, POL-20, POL-54 | 새 파일 `view-ideas.js`(2.1 표 안), 그림·글꼴·`url(` 없음. 화면 글자는 11장 그대로(인사, 묶음 이름, 알림 상태, 끄기, 이용 안내 한 줄). 앱·테스트·문서 바뀜에 모델 이름 없음(`grep`, CLAUDE.md의 기존 줄 밖) | `test_idea_and_reminder_texts_match_spec_11`, `test_static_assets_are_listed_own_files` | 맞음 |

uuid `id` 정렬(I-31): 앱 코드·새 테스트·도우미에 정렬 없음(`sort`는 기존 `format.js` 요일 정렬뿐). 측정 테스트(I-22) 해당 없음.

### 5. spec 대조표

| spec 절 | 결과 | 근거 |
| --- | --- | --- |
| 2.1 파일(6b-1 몫 `view-ideas.js`) | 맞음 | `static/` 바로 아래. `view-reminders.js`는 6b-2 |
| 2.2 제약 | 맞음 | 하위 폴더 없음, `style` 속성 없음, 글자는 `textContent`, 새 오류 코드·문구 없음, 상대 경로 `v1/ideas` |
| 2.3 모듈 사이 규칙 | 맞음 | `view-chat.js`는 `hooks.loadIdeas`로 부르고 `view-ideas.js`를 가져오지 않음 |
| 3.8 키보드와 초점 | 맞음(R-1 뒤) | 4장 |
| 6.1 언제 보이나 | 맞음 | 4장 |
| 6.2 읽기와 그리기 | 맞음 | 4장 |
| 6.3 누르기와 키보드 | 맞음 | 칩 버튼(Tab 정지점), 390px에서 전역 `button { min-height: var(--tap-min) }`, 줄 바꿈 `flex-wrap` |
| 7.1 시각 형식 | 맞음 | 4장 |
| 7.2 할 일 줄 | 맞음 | `reminder_state`별 표(탭·할 일 상태와 무관, 고치는 중인 줄 빼고), `SCHEDULED`만 "끄기"(`aria-label` "{제목} 알림 끄기"), 확인 없이 `PATCH {"remind_at": null}`, 성공·404 다시 읽기(목록·요약). 다가오는 알림 다시 읽기는 6b-2(칸이 6b-2에 생김) |
| 7.3·7.4·7.5 | 해당 없음(6b-2) | |
| 9장 표시 규칙(6b-1 몫) | 맞음 | `#chat-empty`, 칩, 할 일 줄 알림 표시, 할 일 줄 "끄기" 네 행 |
| 10.1 다시 읽기(6b-1 몫) | 맞음 | 새 대화·대화 고르기 → 해볼 만한 일, 할 일 줄 끄기 성공·404 → 목록·요약(다가오는 알림은 6b-2) |
| 10.2 경합 | 6b-1 몫 맞음 | (가) 해볼 만한 일(R-2로 같은 대화까지), 대화 목록 `conversationSeq`는 들어 있음(R-3, 테스트는 6b-2), (라) 해볼 만한 일. (가) 알림·(나)·(다)는 6b-2 |
| 11장 문구 | 맞음 | `IDEAS_*`, `REMINDER_STATE_LABELS`, `REMINDER_TEXTS`(6b-2 몫 글자 포함), `GUIDE_SECTIONS` 한 줄 |
| 12.3 선택자(6b-1) | 맞음 | `#chat-empty`, `#idea-chips`, `button.idea-chip[data-idea-id]`, `li.todo .reminder`, `li.todo [data-action=clear-reminder]` |
| 13장 | 맞음 | 새 외부 의존성·저장소·환경 변수 없음. 시각은 서버 값만 바꿈 |
| 14장 AC 매핑(6b-1 몫) | 맞음 | `test_ac19_ideas_screen.py` 14장 이름 5개 + 1, `test_ac21_reminder_screen.py` 14장 이름 3개(`test_ac21_1_todo_row_time`, `test_ac21_8_clear_from_todo_row`, `test_ac21_8_sent_missed_rows`) + 3, `test_kan48_races.py` (가)(라) 해볼 만한 일 + R-2. 나머지 14장 이름은 6b-2(PR 본문 목록) |
| 14.1 기존 테스트 영향 | 맞음 | 6b 행 두 곳은 폴링이 생기는 6b-2. 기존 화면 테스트 함수 삭제·이름 바꿈·건너뛰기·xfail 0 |
| 15장 로그 | 맞음 | `console.log` 없음 |
| 16장 비기능 | 6b-1 몫 맞음 | 칩·끄기 44px(390px), 대비(QA 계산), 키보드(R-1 뒤) |
| 18.2 나눔 | 맞음 | 6b-1 할 일 줄 알림과 해볼 만한 일, 6b-2 알림 칸과 폴링(마지막) |
| **크기** (D-9, I-29, 18.2) | **맞음(400 아래)** | `git diff --numstat origin/main...HEAD -- app/`: Dev 159줄 + 리뷰 R-1 12줄 = **171줄**(`view-ideas.js` 44, `view-chat.js` 27, `view-todos.js` 29, `messages.js` 21, `format.js` 16, `api.js` 8, `app.js` 8, `state.js` 5, `styles.css` 5, `dom.js` 4, `index.html` 4). spec 6b 어림 약 376 중 6b-1 몫. Dev가 6b 전체를 약 465줄로 보아 18.2 자리에서 나눔 |
| 19장 W-n | 맞음 | W-11·12·13·14·26 |
| KAN-47 spec 8.1·8.2·8.3 | 6b-1 몫 맞음 | 8.1 해볼 만한 일·할 일 줄 시각·끄기, 8.2 새 빈 대화 → 해볼 만한 일, 끄기 성공·404, 8.3 (가)(라) 해볼 만한 일 |

정책서 POL-n: POL-13(끄기는 자기 할 일만, 404 처리, QA `test_pol13_clear_changes_only_own_todo`), POL-20(모델 이름 없음), POL-22(글자 그대로, 외부 자원 없음), POL-23(끄기 실패 문구는 정책서 8장 코드 문구), POL-28(고치는 중인 줄에 알림 표시·끄기 없음, 실패 시 입력값 유지 기존 그대로), POL-54(직접 만든 자산, 원래 문구) 지킴. 서버 동작을 바꾸지 않아 그 밖의 POL은 해당 없음.

체크리스트 메모: 커밋 메시지 Jira 키는 모두 `KAN-48`(브랜치·spec과 같음, PR 3c 합침 커밋 `26dbd53`은 main의 KAN-49 squash). main의 최근 워크플로(CI·deploy `26dbd53`, `04243ab`, `c155d83`)는 모두 성공. QA 하네스 요청 0. 쌓인 PR: #47은 merge됐고 이 PR은 main 위. 다음 PR #49(6b-2)가 이 브랜치 위에 있다(7장).

### 6. QA spec 질문 처리

| ID | 질문 | 결정 | 반영 |
| --- | --- | --- | --- |
| SQ-6b1-1 | 할 일 줄 "끄기" 뒤 초점 자리(성공해도 줄이 남음, 404면 어느 규칙) | 리드가 G2 위임으로 결정: 성공 → 같은 줄 "고치기", 404 → KAN-25 2.3 "지운 뒤" | spec 3.8(`03deb4c`), 계획서 기록 표 11:00(12-15). 리뷰가 404가 아닌 실패를 더함(R-1) |
| SQ-6b1-2 | 7.2 "그 줄 버튼 잠금"과 KAN-25 2.2 `todoBusy`(영역 전체) | 리드가 같은 G2 위임으로 결정: 7.2를 KAN-25 2.2처럼 할 일 영역 전체로 | spec 7.2(`03deb4c`), 계획서 기록 표 11:00 |

둘 다 "사람 결정" 아님. QA 다시 확인(마지막 `824304a`, QA 보고 6b-1 9장, 리뷰 R-1 코드 뒤)이 G4 통과. 하네스 요청 0.

### 7. 남은 위험, merge 전에 사람이 볼 것

- R-3: 대화 목록 처음부터 읽기와 "더 보기"가 같은 순번을 쓴다. 6b-2(폴링이 처음부터 읽기를 자주 부름)에서 정하고 테스트할 것.
- 할 일 줄 "끄기" 뒤 다가오는 알림 다시 읽기(10.1)는 6b-2에서 칸과 함께 들어온다.
- R-1 고치기 전 코드로 새 화면 테스트가 실패하는지는 로컬 브라우저가 없어 보지 못했다(고친 코드로 CI 통과).
- spec 고침(R-1)의 Confluence·Notion 사본 반영은 merge 뒤.
- **PR #49(6b-2)는 이 브랜치 위에 있다.** 리뷰가 바꾼 파일: `app/adapters/inbound/web/static/view-todos.js`(`runTodoAction`의 `retry`, `focusFailedTodoRow`), `tests/ui/test_ac21_reminder_screen.py`(테스트 1 추가), `tests/ui/test_kan48_races.py`(`notice` 가져오기, 테스트 1 추가), `docs/specs/KAN-48/spec.md`(3.8 한 문장, 변경 이력 한 줄), `docs/review/KAN-48/review.md`(이 절), `CLAUDE.md` 3장 두 줄. QA가 같은 시간에 바꾼 파일: `tests/ui/test_qa_ac21_6b1_clear_focus.py`, `docs/qa/KAN-48/qa-report.md`, `CLAUDE.md`, `README.md`. 6b-2가 다가오는 알림 "끄기"에 `runTodoAction`을 쓰지 않으면 영향 없음. 6b-2를 이 PR merge 뒤 main에 맞출 때 `view-todos.js`·`test_kan48_races.py`·`CLAUDE.md` 겹침을 볼 것.

### 8. 실행 결과

| 무엇 | 명령 | 결과 |
| --- | --- | --- |
| 화면 제외(로컬, 리뷰 시작 `56a3fc5`) | `uv run pytest -m "not ui"` | 1761 passed, 3 skipped, 327 deselected(perf 1 포함) |
| 정적·형식 단위(로컬, 리뷰 커밋 뒤) | `uv run pytest tests/api/test_web_static.py tests/unit/test_web_format.py tests/unit/test_design_tokens.py` | 103 passed |
| 린트 | `uv run ruff check`, `uv run ruff format --check tests/ui/` | 통과 |
| 화면 제외(CI `test`, 리뷰 코드 커밋 `091e794`) | `uv run pytest -m "not ui and not perf" --cov` | 1760 passed, 3 skipped, 커버리지 99.43% |
| 화면(CI `ui`, `091e794`) | `uv run pytest -m ui`(로컬 브라우저 없음) | **334 passed**(QA `ce314f7`의 332 + 리뷰 2) |
| 화면(CI `ui`, QA `824304a`, 리뷰 코드 포함) | 같음 | **336 passed**(Dev 278 + 리뷰 2 + QA 56), `test` 1760 passed 3 skipped, perf 1 passed |

### 9. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/48 |
| CI (리뷰 시작 head `56a3fc5`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49443317269 (성공, `ui` 327 passed) |
| CI (리뷰 코드 커밋 `091e794`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49445146790 (`test` 1760 passed 3 skipped, perf 1 passed, `ui` 334 passed, `allure-report` success), build https://github.com/psk84/sdlc-prototype1/actions/runs/49445146791 (success) |
| CI (QA `824304a`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49445412188 (`ui` 336 passed, 모두 success), build https://github.com/psk84/sdlc-prototype1/actions/runs/49445412228 |
| CI (이 보고서 커밋) | 문서만 바뀜. 결과는 PR 리뷰 코멘트와 G5 보고에 적음 |
| 테스트 리포트 | CI `allure-report` 작업 산출물 |

## PR 6b-2 알림과 기록 보기의 알림 칸과 폴링 (PR #49)

기준 브랜치 `agent/dev-KAN-48-6b-2`(main `252527d` 위, #47 3c·#48 6b-1 merge 뒤 main을 합침 `6fd7899`). 리뷰 시작 head `c9caa36`(CI 성공: `test` 1764 passed 3 skipped, `ui` 359 passed, mergeable `clean`). 스프린트 5 분할 계획의 **마지막 PR**(18.2, D-10). QA가 같은 브랜치에서 함께 일한다. 리뷰는 새 작업 트리에서 했고 push 전마다 브랜치를 받아 그 위에 올렸다. QA 커밋 `53d3126`·`3c4b163`·`fcdef8a`(인수·화면 테스트, R-1 초점 확인)가 리뷰 커밋 사이에 들어왔다. 충돌 없음.

### 1. 결론

**merge 가능.** 6b-2가 맡은 spec 2.1 정적 파일 표(`view-reminders.js`), 3.6 배지, 3.8 다가오는 알림 "끄기" 초점, 4.3 배치, 7.3 알림 칸, 7.4 폴링·`since`·새 알림·배지·`.is-new`·visibilitychange, 9장 해당 행, 10.1 다시 읽기(W-7 포함), 10.2 (가)(나)(다)(라)의 6b-2 몫과 (가) `conversationMoreSeq`(6b-1 Review R-3, 리드 결정), 11장 문구, 12.3 선택자, 14장 6b-2 행, KAN-47 spec 5.3 호출 계약이 코드와 테스트에 있다. 차단·주요 0.

- Dev 해석으로 spec을 고친 수: **1** (Dev 질문 5 → 리드 결정을 7.4-5에 적음, R-1. Dev 질문 1~4는 spec 글자 안의 해석이라 spec을 고치지 않음)
- 고친 지적 2(R-1 경미, 코드 5줄 + 화면 테스트 1 + spec 한 문장. R-5 경미·테스트 흔들림), 기록만 한 제안 3(R-2~R-4). 사람 결정 없음.
- 마지막 PR이므로 merge는 D-6에 따라 분석 Agent 판단 뒤 리드가 한다.

### 2. 지적

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 경미 | `static/view-todos.js` `runTodoAction` `finally` | spec 7.4-5, 10.2 (다), 3.8, Dev 질문 5와 리드 결정(G2 위임, 계획서 기록 11:55) | 할 일 동작(예: 할 일 줄 "끄기") 중 새 알림이 오면 할 일 영역 다시 읽기를 `todoStale`로 미룬다. 동작이 성공·404면 `refreshTodosAfterAction`이 읽어 풀리지만, 그 밖의 실패로 끝나고 고치는 줄이 없으면 다음 고치기 끝·다음 동작·다음 새 알림까지 지난 알림 표시가 남았다 | 고침 `2d9a682`(Dev 역할, spec·계획서 `0a291fe`): `finally`에서 `todoStale`이고 고치는 줄이 없으면 버튼을 풀기 전에 `refreshTodoArea()`(성공 중 새 알림도 같이 덮음). 다시 읽어 그 줄 "끄기"가 없어지면(알림이 보내져 `SENT`) 초점은 같은 줄 "고치기", 줄도 없으면 KAN-25 2.3 "지운 뒤" 규칙(`focusAfterTodoAction`). 화면 테스트 `test_kan48_races.py::test_race_c_deferred_reread_runs_when_failed_action_ends`(끄기 요청을 붙잡고 새 알림 → 500 → "알림 보냄", "끄기" 없음, 실패 문구 남음, "고치기"에 초점). spec 7.4-5 한 문장과 변경 이력 "Review 정리(R-1)", 계획서 기록 11:55. QA가 같은 결정의 테스트를 따로 쓰는 중 |
| R-2 | 제안 | `static/view-reminders.js` `rem.seen` | spec 7.4(이미 본 알림 거르기), W-16(메모리에만) | 본 알림 키(`todo_id fired_at`)를 지우지 않는다. 서버는 `fired_at > since`만 보내므로 `since`보다 오래된 키는 다시 오지 않아 지워도 되지만, 커짐은 탭을 연 동안 실제로 보낸 알림 수(사용자 한 명의 할 일 알림)에 묶여 작다. 지울 때는 서버의 마이크로초와 브라우저의 밀리초 차이로 같은 알림을 새것으로 다시 세지 않게 여유(예: `now − 120초`)를 둘 것 | 기록만 |
| R-3 | 제안 | `docs/specs/KAN-48/spec.md` 7.4-3 | spec 10.2 (가) | "대화 목록 읽기에 순번 `conversationSeq`를 더한다(지금은 없음)"의 "(지금은 없음)"은 6b-1에서 더해져 지난 말이다. 동작과는 상관없음 | 기록만(merge 뒤 문서 정리 때) |
| R-5 | 경미(테스트) | `tests/ui/test_kan48_races.py::test_race_b_late_list_keeps_streamed_answer` | 체크리스트 I-21(경합 테스트가 참으로 통과), 리뷰 커밋 `6c5d714`의 CI `ui` 실패 | 대화 제목은 메시지 목록 요청 **전에** 그려진다(`selectConversation`). 테스트는 제목만 보고 붙잡기를 켜서, 처음 고를 때의 목록 요청이 붙잡기를 켠 뒤에 처리되면 그 요청이 붙잡히고 새 알림 뒤 다시 읽기가 그대로 지나가 알림이 든 목록이 먼저 그려졌다(메시지 1개 → 3개, 기대 2개). 문서만 바꾼 커밋에서 실패해 앱 결함이 아님을 확인 | 고침 `9c7f648`: 붙잡기 전에 `#chat-empty`가 보일 때까지(첫 목록 응답 0개를 받음) 기다림. 기대는 그대로 |
| R-4 | 제안 | `static/app.js` `hooks.remindersFired` → `view-chat.js` `loadConversations` | spec 7.3("폴링 실패는 조용히"), 7.4-3 | 새 알림이 부른 대화 목록 다시 읽기가 실패하면 `guarded` 기본값으로 대화 알림 줄(`#notice`)에 문구가 뜬다. 열린 대화 다시 읽기(7.4-4)는 조용히 넘긴다. spec은 알림 읽기 실패만 조용히라고 정해 어긋남은 아니고, 폴링이 부른 다시 읽기라 드물다 | 기록만 |

### 3. Dev PR 질문 판단

| # | Dev 질문 | 판단 |
| --- | --- | --- |
| 1 | 첫 읽기 실패만 `#reminder-notice`, 10초 회차·탭이 다시 보일 때는 조용히, 동작 뒤 다시 읽기 실패는 문구, 401은 어디서나 사용자 ID | **맞음.** 7.3 "`#reminder-notice`: 다가오는 알림 읽기 실패 문구. 폴링 실패는 조용히"와 10.1 "브라우저 탭이 다시 보임 → 폴링 한 번". 첫 읽기와 동작 뒤 읽기는 폴링 회차가 아니다. 401은 `handleError`가 `resetUser`로 보내고 `clearScreen` → `resetReminders`가 폴링을 멈춘다. 읽기가 성공하면 읽기 실패 문구만 지운다(`readFailed`), 끄기 실패 문구는 남긴다. spec 고침 없음 |
| 2 | 다가오는 알림 "끄기" 성공 뒤 할 일 영역 다시 읽기를 고치는 중이면 미룸 | **맞음.** 7.3 "성공하면 … 할 일 목록, 오늘 요약을 다시 읽는다"를 10.2 (다)·POL-28(입력값 지킴)과 함께 읽은 보수적 해석. 할 일 동작이 진행 중이라 미룬 경우는 R-1로 동작 끝에 읽는다. 할 일 줄 "끄기" 초점(3.8)은 바뀌지 않음 |
| 3 | 반복 할 일이 다시 알림을 보내면 최근 알림에 같은 `todo_id` 줄이 둘 | **맞음.** 7.4가 새 알림을 `todo_id`와 `fired_at`으로 구분하고 7.3은 화면이 모아 둔 목록(W-17)이다. 최근 알림 줄에는 버튼·초점이 없어 같은 `data-todo-id`가 둘이어도 선택자 문제 없음 |
| 4 | 6a R-7(빈 `knownIds`)은 이 PR 밖 | **받아들임.** 리드 결정(계획서 기록 11:00), 다음 스프린트 |
| 5 | 할 일 동작 중 새 알림으로 미룬 다시 읽기가 실패 뒤 남음 | 리드가 G2 위임으로 결정(성공·실패 모두 동작 끝에 고치는 줄이 없으면 바로 읽기). R-1로 고침 |

### 4. 집중 확인

| 항목 | spec | 코드 | 테스트 | 결과 |
| --- | --- | --- | --- | --- |
| 서버 글자에 `innerHTML` 없음 | 2.2-5, POL-22 | 알림 줄의 제목·시각·상태·"새 알림"은 `textElement`(`textContent`), `data-todo-id`는 `dataset`, 줄 찾기는 `CSS.escape`. 정적 파일 전체에 `innerHTML`·`insertAdjacentHTML`·`outerHTML`·`document.write` 없음(`grep`) | 정적 금지 패턴 검사 | 맞음 |
| 폴링 수명 | 7.4, W-15, AC6-1 | `startReminderPolling`은 늘 먼저 멈추고(`poll.run` 증가, `clearTimeout`), 사용자 ID가 없거나 숨었으면 시작하지 않음. 다음 회차는 응답(새 알림 뒤 다시 읽기까지) 뒤 `setTimeout` 하나, 회차 번호가 바뀌면 걸지 않음 → 타이머 늘 하나, 요청 겹침 없음. 숨으면 멈춤, 보이면 바로 한 번. 사용자 바꾸기·401은 `resetUser`가 ID를 비우고 `resetReminders`로 멈춤, `useUserId` → `start`가 다시 시작. 오류 뒤에도 10초 뒤 한 번(폭주 없음) | `test_polling_stops_while_hidden_and_reads_when_visible`, `test_polling_restarts_for_new_user`, `test_poll_failure_is_quiet_first_read_failure_shows_notice`, 정적 `test_reminder_poll_reads_since_encoded_and_waits_for_reply` | 맞음 |
| `since` 인코딩 | 7.4, KAN-47 5.3(날것 `+` 금지) | 받아들인 응답의 `now − 60초`를 `toISOString()`(밀리초, `Z`)으로, 질의는 늘 `encodeURIComponent`. 서버 `ISO_WITH_TZ`가 소수 초 1~6자리를 받음. 버린 응답의 `now`는 쓰지 않음(순번 비교 뒤에 바꿈) | `test_poll_since_is_accepted_now_minus_60s`, `test_since_from_offset_now_is_encoded` | 맞음 |
| 순번·세대 | 7.4, 10.2 (가)(라) | `rem.seq`(=`reminderSeq`)와 `state.generation`을 응답·오류 모두에서 비교. 폴링과 동작 뒤 다시 읽기가 같은 순번을 써서 마지막 요청만 그림. 버린 폴링 응답의 새 알림은 `since`가 그대로라 다음 읽기에 다시 옴. 끄기도 `generation`을 보고, `resetReminders`가 `clearing`을 비움 | `test_race_a_reminder_poll_out_of_order` | 맞음 |
| 대화 목록 순번(R-3) | 10.2 (가) | 새로 읽기만 `conversationSeq`를 올리고, 모든 읽기가 `conversationMoreSeq`를 올림. 더 보기 응답은 둘 다 같을 때만, 새로 읽기 응답은 `conversationSeq`만 봄 | `test_race_a_fresh_conversation_list_wins_over_more`, `test_race_a_conversations_out_of_order` | 맞음 |
| 배지 접근성 | 3.6, 9장 | 숫자 `span`은 `aria-hidden`, 옆 `.sr-only` " 새 알림 n개". 탭 이름은 "알림과 기록"으로 시작(`renderViewTabs`가 앞에 텍스트 노드). 0이면 `hidden`, 그 보기에 들어가면 0, 그 보기 안에서 온 새 알림은 세지 않음 | `test_ac21_8_badge_and_highlight_lifecycle`, `test_ac21_8_new_reminder_within_30s` | 맞음 |
| 미루기 | 7.4-4·5, 10.2 (나)(다) | 할 일 영역: 고치는 중·동작 중이면 `todoStale`, 고치기 끝(`setTodoMode` "view")과 동작 끝(R-1)에 읽음, `refreshTodoArea`가 표시를 지움, `clearScreen`이 비움. 열린 대화: 보내는 중이면 `reloadAfterSend`에 두고 `endSend`(모든 끝 경로)에서 한 번, `stopStream`이 비움, 읽을 때 그 대화가 여전히 열렸는지 봄, 병합은 R-7 `mergeLoaded` | `test_race_c_edit_survives_reminder_poll`, R-1 테스트, `test_reminder_while_sending_rereads_after_send`, `test_race_b_late_list_keeps_streamed_answer` | 맞음(R-1 뒤) |
| 본 알림 집합 메모리 | W-16 | R-2 | | 제안만 |
| 초점 | 3.8 | 다가오는 알림 끄기: 요청 전 다음 줄·앞 줄 순서를 잡아 두고, 성공·404 뒤 다음 줄 "끄기", 앞 줄, `#upcoming-title`(`tabindex=-1`). 그 밖의 실패는 그 "끄기". 10초마다 다시 그려도 끄기에 있던 초점을 같은 줄로 돌림. 할 일 줄 끄기는 6b-1 규칙 그대로 + R-1 | `test_ac21_8_clear_from_upcoming`, `test_clear_from_upcoming_failure_keeps_row`, `test_clear_from_upcoming_not_found_rereads`, `test_ac20_design.py` AC20-5 | 맞음 |
| 원래 문구·직접 만든 자산, 모델 이름 | 3.1, 11장, POL-20, POL-54 | 새 파일은 2.1 표의 `view-reminders.js` 하나(정적 목록 = 2.1 표). 그림·글꼴·`url(` 없음. 글자는 11장 `REMINDER_TEXTS`·`REMINDER_STATE_LABELS`와 HTML "알림". 앱·테스트·문서 바뀜에 모델 이름 없음(`grep`, CLAUDE.md 기존 줄 밖) | `test_static_assets_are_listed_own_files`, 11장 문구 검사 | 맞음 |

uuid `id` 정렬(I-31): 새 앱 코드·테스트·도우미에 정렬 없음(서버 `upcoming` 순서 그대로). 측정 테스트(I-22) 해당 없음.

### 5. spec 대조표

| spec 절 | 결과 | 근거 |
| --- | --- | --- |
| 2.1 정적 파일 표 | 맞음 | `view-reminders.js` 더해져 표와 같음(테스트가 `==`로 봄) |
| 2.2 제약 | 맞음 | 하위 폴더·`style` 속성 없음, `textContent`, 새 오류 코드 없음, 상대 경로 `v1/reminders` |
| 2.3 모듈 사이 규칙 | 맞음 | `view-reminders.js`는 `hooks.remindersFired`·`refreshTodoAreaWhenFree`로만 다른 보기를 부르고, 무엇을 다시 읽는지는 `app.js`에 모음 |
| 3.6 보기 탭 배지 | 맞음 | 4장 |
| 3.8 초점 | 맞음(R-1 뒤) | 4장 |
| 4.3 알림과 기록 보기 | 맞음 | `#reminder-section`이 `#activity-section` 위(정적 테스트) |
| 7.3 알림 칸 | 맞음 | 다가오는 알림 서버 순서·제목·시각·끄기(`aria-label`), 빈 글자 두 개(첫 응답 전 숨김), 최근 알림 상태 글자(보냄·늦은 알림·놓침), `.is-new` + "새 알림", 20개, 나이로 빼지 않음(W-17 리드 결정 문장) |
| 7.4 폴링과 새 알림 | 맞음(R-1 뒤) | 4장 |
| 7.5 알림 메시지 모양 | 맞음 | 바뀜 없음(기존 `.message.notice`) |
| 9장 표시 규칙 | 맞음 | 다가오는 알림 줄, `#records-badge`, `.is-new` 행 |
| 10.1 다시 읽기, W-7 | 맞음 | 보내기 `done`·끊긴 뒤 저장(`afterSend`, 늘), 할 일 동작(`refreshTodosAfterAction`), 끄기 성공·404, 승인 결정 성공, 새 알림, 사용자 바꾸기, 탭 다시 보임 |
| 10.2 (가)~(라) | 맞음 | 4장(가 알림·대화 목록, 나, 다 + R-1, 라는 그릴 때 대화 비교) |
| 11장 문구 | 맞음 | 6b-1에서 들어온 상수를 그대로 씀 |
| 12.3 선택자(6b-2) | 맞음 | PR 본문 표와 `index.html`·`view-reminders.js` 대조 |
| 13장 | 맞음 | 새 외부 의존성·저장소·환경 변수 없음. 브라우저 시계는 `setTimeout`만 |
| 14장 AC 매핑 | 맞음 | 14장 표의 테스트 이름이 모두 있음(스크립트로 대조). 6b-2: `test_ac21_reminder_screen.py` 17, `test_kan48_races.py` 6 + R-1 1 |
| 14.1 기존 테스트 영향 | 맞음 | `test_qa_ac15_activity.py`·`test_qa_ac16_approval.py`는 `expect_response`에 경로 조건만 더함(준비만). `ac6_helpers.show_view` 앞부분 맞춤. 기존 테스트 삭제·이름 바꿈·건너뛰기·xfail 0 |
| 15장 로그 | 맞음 | `console.log` 없음 |
| 16장 비기능 | 맞음 | 끄기 버튼 전역 `min-height`, 대비 `text`/`success-bg` 짝을 토큰 테스트에 더함 |
| 18.2 나눔 | 맞음 | 6b-2 = 알림 칸과 폴링(마지막 PR) |
| **크기** (D-9, I-29, 18.2) | **맞음(400 아래)** | `git diff --numstat origin/main...HEAD -- app/`: Dev 315줄 + 리뷰 R-1 5줄 = **320줄**(`view-reminders.js` 195, `app.js` 29, `view-chat.js` 30, `view-todos.js` 20, `index.html` 12, `dom.js` 10, `styles.css` 10, `state.js` 8, `api.js` 4, `view-approvals.js` 2). spec 6b 어림 약 376 중 6b-2 몫, 6b 합은 6b-1 171 + 320 = 491(어림의 1.3배) |
| 19장 W-n | 맞음 | W-7·W-15·W-16·W-17·W-25 |
| KAN-47 spec 5.3 | 맞음 | `GET v1/reminders`(첫 읽기 `since` 없음, 이후 `now − 60초`를 `Z`로 인코딩), `now`·`upcoming`·`fired`, `late`·`state`, `conversation_id`로 열린 대화 비교 |

정책서 POL-n: POL-13(끄기는 자기 할 일만, 404 처리 기존), POL-17(질의 `since`는 서버 접근 로그에서 빠짐, KAN-49 R-2), POL-20(모델 이름 없음), POL-22(글자 그대로, 외부 자원 없음), POL-23(오류 문구는 정책서 8장 코드 문구), POL-28(고치는 중 입력값 지킴), POL-54(30초 안 표시: 15 + 10 + 그리기, 직접 만든 자산과 원래 문구) 지킴. 서버 동작을 바꾸지 않아 그 밖의 POL은 해당 없음.

체크리스트 메모: 커밋 메시지 Jira 키는 모두 `KAN-48`(main 합침 커밋은 main 쪽 squash 포함). main의 최근 워크플로(CI·deploy `252527d`, `26dbd53`, `04243ab`)는 모두 성공. QA 하네스 요청 없음(리뷰 시점에 6b-2 QA 보고 절 없음, QA 진행 중). 쌓인 PR 아님(base main).

### 6. QA spec 질문 처리

리뷰 시점에 QA 보고서에 6b-2 절과 spec 질문이 없다(QA가 같은 브랜치에서 진행 중, 테스트 커밋 3개는 들어옴: `tests/acceptance/test_qa_kan48_6b2_static.py`, 화면 `test_qa_ac21_6b2_polling.py`·`test_qa_ac21_6b2_reminder_section.py`·`test_qa_kan48_6b2_rereads_races.py`, 도우미 `qa_kan48_6b2_helpers.py`). QA의 R-1 테스트(`test_lead_decision_deferred_todo_reread_runs_when_todo_action_ends` 4꼴)는 spec 7.4-5 문장과 같은 초점 자리를 기대하고 통과한다. 그 뒤 QA 보고서 "PR 6b-2" 절(`3919bfc`)이 들어왔다: G4 통과, 결함 0, spec 질문 0, 하네스 요청 0. Dev 질문 1~5 판단은 이 절 3장과 같다. Dev 질문 5는 리드가 G2 위임으로 정했고 R-1로 반영했다(사람 결정 아님). QA가 새 spec 질문을 올리면 리드 판단 몫이다.

### 7. 남은 위험, merge 전에 사람이 볼 것

- 화면 테스트는 로컬에 브라우저가 없어 CI `ui`에서만 돌았다. R-1 테스트가 고치기 전 코드로 실패하는지는 로컬에서 보지 못했다(고치기 전에는 500 뒤 다시 읽기가 없어 "알림 12월 12일 12:05"가 남으므로 첫 기대에서 실패해야 함).
- 실제 시간으로 기다리는 화면 테스트는 `test_ac21_8_new_reminder_within_30s` 하나(SQ-7). 폴링 응답이 사용자 헤더만 보는 `expect_response`에 걸리는 흔들림은 이 PR이 두 곳 고쳤고, 새 테스트는 URL 경로를 보라(PR 본문).
- spec 고침(R-1, 6b-2 리드 결정 두 줄)의 Confluence·Notion 사본 반영은 merge 뒤.
- merge 뒤: squash 권장(`KAN-48: … (#49)`), Jira 완료 전환과 브랜치 정리는 리드·사람.

### 8. 실행 결과

| 무엇 | 명령 | 결과 |
| --- | --- | --- |
| 화면 제외(로컬, R-1 뒤) | `uv run pytest -m "not ui and not perf"` | 1764 passed, 3 skipped, 361 deselected |
| 린트 | `uv run ruff check tests/ui/test_kan48_races.py`, `ruff format --check` | 통과 |
| JS 문법 | `node --check`(바꾼 `view-todos.js`) | 통과 |
| 화면 제외(CI `test`, 리뷰 시작 `c9caa36`) | `uv run pytest -m "not ui and not perf" --cov` | 1764 passed, 3 skipped |
| 화면(CI `ui`, `c9caa36`) | `uv run pytest -m ui` | 359 passed |
| CI `test`(마지막 head `fcdef8a`, QA 인수 테스트 포함) | `uv run pytest -m "not ui and not perf" --cov` | 1784 passed, 3 skipped, perf 1 passed |
| CI `ui`(R-1 커밋 `0a291fe`) | `uv run pytest -m ui` | success(Dev 359 + R-1 1) |
| CI `ui`(마지막 head `fcdef8a`) | 같음 | **407 passed**, 실패 0 |

### 9. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/49 |
| CI (리뷰 시작 head `c9caa36`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49448876904 (success), build https://github.com/psk84/sdlc-prototype1/actions/runs/49448876800 (success) |
| CI (R-1 커밋 `0a291fe`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49451032796 (success) |
| CI (보고서 커밋 `6c5d714`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49451242245 (`ui` 실패 1: R-5 흔들림, 문서만 바뀐 커밋) |
| CI (QA `53d3126`·`3c4b163`, R-5 `9c7f648`) | `ui` 실패 1: QA 테스트 `test_qa_kan48_6b2_rereads_races.py::test_w7_todo_actions_reread_upcoming[edit]`가 가짜 알림 응답을 써서 고친 제목을 볼 수 없었음(테스트 쪽, 앱 결함 아님). QA가 `fcdef8a`에서 실제 응답을 읽게 고침 |
| CI (QA `fcdef8a`, 리뷰 코드 모두 포함) | https://github.com/psk84/sdlc-prototype1/actions/runs/49452963973 (`test` 1784 passed 3 skipped, `ui` 407 passed, `allure-report` success, build success) |
| CI (QA 보고서 `3919bfc`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49454160129 (`test` 1784 passed 3 skipped, `ui` 407 passed, 모두 success) |
| CI (이 보고서 고침 커밋) | 문서만 바뀜. 결과는 PR 리뷰 코멘트와 G5 보고에 적음 |
| 테스트 리포트 | CI `allure-report` 작업 산출물 |
