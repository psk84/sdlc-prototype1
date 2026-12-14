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
