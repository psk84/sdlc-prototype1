# Review 보고서 — KAN-10 웹 화면

작성: Review Agent · 2026-12-12 · 대상: PR #2 (`agent/dev-KAN-10` → `agent/dev-KAN-4`), 리뷰 시작 커밋 `da7ad04` · 기준: `docs/planning/01-policy.md`(POL-21~23, 7-1장·8장 "화면 문구", 관련 POL-1·2·17), `docs/planning/01-requirements.md`(S6, AC6-1~AC6-7), `docs/specs/KAN-10/spec.md`(API는 `docs/specs/KAN-4/spec.md` 4장), `docs/qa/KAN-10/qa-report.md` · skill: reviewer 0.1.0

범위 밖: PR #1(KAN-4 API)의 변경. 이 브랜치에 merge된 KAN-4 커밋은 `docs/review/KAN-4/review.md`에서 리뷰했다. 리뷰한 diff는 `git diff agent/dev-KAN-4...HEAD`(KAN-10 변경만).

## 결론

**merge 가능.** AC·POL 위반, 보안 문제(HTML 해석, 외부 자원), 거짓으로 통과하는 테스트가 없다(차단 0). 주요 1건(R-1, 대화를 열 때 404 처리 누락)과 경미 5건은 이 브랜치에서 고쳤고, 제안 4건은 기록만 했다. 사람 결정 1건(RQ-1)은 기획서 AC6-5 문구를 spec에 맞출지이며, merge를 막지 않는다. merge는 PR #1이 먼저 merge된 뒤 대상을 main으로 바꿔서 한다(아래 "merge 전 사람이 확인할 것").

시작 시점 확인: 리뷰 시작 커밋 `da7ad04`의 CI `test`·`ui` 성공, PR은 충돌 없이 합칠 수 있음(`mergeable: true`). 리뷰 코드·테스트 수정을 올린 커밋 `aa7694f`의 CI `test` 성공, `ui` 성공(24 passed: Dev 스모크 2, QA AC6 13, Review 9).

## 지적 목록

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 주요 | `app/adapters/inbound/web/static/app.js:180-190`(수정 전 `selectConversation`) | spec 3.3, 정책서 8장 404 문구 | 대화를 열 때(`GET .../messages`) 404면 "대화를 찾을 수 없어요. 목록을 새로 고쳤어요."만 보이고 목록 다시 조회·선택 해제를 하지 않았다. 문구가 사실과 다르다. 보내기 쪽만 spec대로였다 | 두 경로가 `forgetConversation()`을 같이 쓰게 고침(`f589c0a`). 화면 테스트 2개(열 때·보낼 때 404) 추가(`aa7694f`). spec 3.3에 "이력 조회도 같다" 명시(`ed2b7a8`) |
| R-2 | 경미 | `app/adapters/inbound/http/logging.py:49`, `app/adapters/inbound/web/mount.py:36-38` | spec 4장 "정적 파일도 경로·상태만 남는다", POL-17 | 정적 파일은 라우트가 아니라 마운트라 요청 로그에 `path=unmatched`로 남아, 없는 경로와 구분되지 않았다 | 웹 미들웨어가 마운트 경로를 넘기고 로그가 `path=/static`으로 남김(파일 이름은 남기지 않음). 서버 테스트 추가(`ad7cee5`). spec 4장 명시(`ed2b7a8`) |
| R-3 | 경미 | `tests/api/test_web_static.py:100-110` | POL-22 후반, spec 7장 | 외부 자원 검사가 `http(s)://`만 찾아 `//cdn...`(프로토콜 생략)과 CSS `@import`는 통과했다. 현재 정적 파일에는 없음(직접 확인) | `src`·`href`·`url()`·`import`의 `//host`와 `@import`를 금지 목록에 추가, 패턴이 이 형태를 잡는지 확인하는 테스트 4개(`e3519e8`). spec 7장 반영(`ed2b7a8`) |
| R-4 | 경미 | `tests/ui/`(없던 테스트) | spec 3.1~3.4, QA 보고서 6장 | QA는 AC6만 덮어, spec이 정한 나머지 화면 동작(500·네트워크 오류, 401, 404, 4,000자 카운터, Shift+Enter, 한국 시간, 20개씩 더 보기, 대화 제목 HTML, ID 바꾸기·형식 검사, 할 일 전체 탭·기한·보기 전용)을 자동으로 확인하는 테스트가 없었다 | `tests/ui/test_spec_behaviour.py` 9개 추가(`aa7694f`). CI `ui`에서 첫 실행에 통과. 코드 결함은 R-1 외에 나오지 않음 |
| R-5 | 경미 | `README.md` | QA 하네스 요청 HR-1 | 화면 테스트에서 500·네트워크 오류를 만드는 방법이 없었다. 확인 결과 `FakeStep(error=일반 예외)`는 FakeLlm이 `LlmUnavailableError`로 감싸 **503**이 되고 500이 아니다 | README "화면 테스트에서 오류 재현" 표 추가: 500은 `monkeypatch.setattr(live_server.app.state.container.chat, "send", boom)`, 네트워크 오류는 `page.route(...).abort()`, 그 밖은 `route.fulfill`. 세 방법 모두 R-4 테스트로 CI에서 확인(`4a69b5e`) |
| R-6 | 경미 | `CLAUDE.md` 7장 | QA 하네스 요청 HR-2 | 가짜 어댑터 사용법이 한 줄뿐이라 QA가 생성자 서명을 직접 찾아봤다 | "가짜 어댑터 사용법 (테스트)" 표 추가: import 위치(`ToolCall`, `LlmResponse`는 `app.application.ports`), `FixedClock.advance(**timedelta 키워드)`, 지연·실패, 픽스처(`4a69b5e`). 코드에서 서명 확인 |
| R-7 | 제안 | `docs/planning/01-requirements.md:91` (AC6-5) | QA 질문 QQ-2, spec 3.3 | AC6-5는 503에서만 "입력한 문장이 남아"를 요구하고, spec 3.3과 구현은 429에서도 입력을 유지한다. 모순은 아니다(spec이 AC보다 넓음). 기획서 문구를 맞출지는 기획 범위라 Review가 고치지 않는다 | RQ-1로 올림. 코드·spec은 그대로 |
| R-8 | 제안 | `app/adapters/inbound/web/mount.py:55` | 없음(운영 의견) | `/`는 `Cache-Control: no-cache`지만 `/static/*`에는 캐시 지시가 없어, 배포 직후 브라우저가 휴리스틱 캐시로 옛 `app.js`를 새 `index.html`과 함께 쓸 수 있다 | 기록. 화면을 고칠 일이 잦아지면 `/static`에도 `no-cache`를 주거나 파일 이름에 버전을 넣는 후속 작업 |
| R-9 | 제안 | `.github/workflows/ci.yml` | 없음(운영 의견), QA 보고서 6장 | `ui` 잡에 `timeout-minutes`가 없고, `actions/checkout@v4`·`astral-sh/setup-uv@v5`는 Node 20 폐기 경고가 나며, pytest-playwright `base_url` 픽스처가 pytest 10 폐기 경고를 낸다(이 PR 코드와 무관) | 기록. 후속 CI 정리 티켓 |
| R-10 | 제안 | `app/adapters/inbound/web/static/app.js:362-369` | 없음(화면 의견) | 할 일 탭을 바꾸면 목록을 비운 뒤 조회하므로, 응답이 올 때까지 "할 일이 없어요."가 잠깐 보인다 | 기록 |

## 문서 대조표 (spec 절별)

| spec 절 | 결과 | 근거 |
| --- | --- | --- |
| 1. 결정 요약 | 맞음 | 같은 서버의 정적 파일, 프레임워크 없는 ES 모듈, 외부 자원 없음, 서버 변경은 마운트와 헤더뿐(`/v1`·도메인·DB 무변경), Playwright, 별도 PR |
| 2. 파일 구조 | 맞음 | 파일 배치 일치. `tests/ui/conftest.py`는 spec상 QA 몫이지만 Dev가 먼저 넣었고 PR 본문에 적혀 있다. `ac6_helpers.py`(QA), `test_smoke.py`(Dev), `test_spec_behaviour.py`(Review) 추가는 무해. `create_app()`이 `register_web(app)` 호출, 의존 방향 검사(`test_architecture.py`) 통과 |
| 3. 화면 구성 | 맞음 | 세 영역, 900px 미만 세로 쌓기(스모크), 남은 메시지 수 없음, 대화 목록 20개·더 보기·한국 시간 `MM-DD HH:mm`, 내 메시지 오른쪽·비서 왼쪽, 4,000자 카운터, Enter·Shift+Enter, 할 일 OPEN 기본·DONE·전체·기한·보기 전용 (R-4로 테스트) |
| 3.1 사용자 ID | 맞음 | `localStorage["aibo.userId"]`, 화면 쪽 형식 검사, 첫 방문엔 `/v1` 요청 없음(AC6-1), ID 바꾸기 시 저장값 삭제·상태 비우기, 401이면 저장값 삭제·대화상자, 하단 안내 문구 |
| 3.2 흐름 | 맞음 | 열 때 `GET /v1/conversations`·`GET /v1/todos?status=OPEN` 후 첫 대화 선택, 새 대화는 맨 위에 넣고 선택, 보내는 동안 버튼·Enter 막음·읽기 전용·"답하는 중…", 201 뒤 이력 추가·입력 비움·목록과 할 일 다시 조회, 대화가 없으면 먼저 만들고 보냄 |
| 3.3 에러 표시 | 맞음 (R-1 수정) | 문구는 `messages.js` 한 곳, 코드로 고름. 503·500·네트워크 오류·429는 입력 유지·이력 미추가, 400은 화면이 먼저 막음, 404는 목록 다시 조회·선택 해제(R-1로 대화 열기 경로도), 알 수 없는 코드·응답 본문이 JSON이 아니면 `INTERNAL_ERROR` 문구 |
| 3.4 표시 규칙 | 맞음 | 모든 문자열을 `textContent`(`textElement`)로 넣음. `innerHTML`·`outerHTML`·`insertAdjacentHTML`·`document.write`·`eval(` 없음(서버 테스트). `white-space: pre-wrap`, 마크다운 없음, `Intl.DateTimeFormat("ko-KR", {timeZone: "Asia/Seoul"})` |
| 4. 서버 변경 | 맞음 (R-2 수정) | `/` 200·`text/html; charset=utf-8`·`no-cache`, `/static` StaticFiles, 없는 파일 404 `NOT_FOUND` 형식, `/`·`/static/*`에 CSP·`nosniff`·`no-referrer`(글자 그대로 비교), `/v1`과 `/health`에는 붙지 않음, `X-User-Id` 불필요, OpenAPI 제외, 경로 탈출 404 |
| 5. 환경 변수 | 맞음 | 추가 없음, `.env.example` 무변경 |
| 6. 의존성 | 맞음 | `pytest-playwright`(dev 그룹)만 추가, 런타임 의존성 무변경(`uv.lock`) |
| 7. 테스트 | 맞음 (R-3 보강) | 서버 테스트 항목 모두 있음, `addopts = "-m 'not ui'"`, CI `test`는 `-m "not ui"`, `ui` 잡은 `playwright install --with-deps chromium` 후 `pytest -m ui` |
| 8. AC 매핑 | 맞음 | AC6-1~AC6-7 모두 `tests/ui/test_ac6_*.py`에 있고 Then을 실제로 검사(아래 "테스트 검토") |
| 9. PR 나누기 | 맞음 | 별도 브랜치·PR, 대상 `agent/dev-KAN-4`. 정적 파일 663줄로 예상(약 400줄)보다 크지만 PR 본문에 이유를 적었고 커밋은 spec 작업 순서대로 나뉨 |
| 10. 결정 사항 | 맞음 | SQ-4 Playwright 사용(CI에서 동작), SQ-5 할 일 보기 전용(버튼·입력 없음을 R-4 테스트로 확인), SQ-6 프레임워크 없음 |

## 정책 대조 (POL-21~23과 관련 POL)

| POL | 결과 | 코드 위치 |
| --- | --- | --- |
| POL-21 사용자 ID | 맞음 | `app.js` `USER_ID_KEY`·`USER_ID_PATTERN`, `api.js`가 모든 요청에 `X-User-Id`, 401이면 `resetUser`. 공개 인터넷 금지 안내는 화면 하단·README·대화상자. 로그인이 아니라는 위험은 남은 위험 1 |
| POL-22 글자 그대로 | 맞음 | 메시지·비서 답변·대화 제목·할 일 제목·사용자 ID 모두 `textContent`. AC6-6(답변·할 일 제목)과 R-4(대화 제목, 대화 머리 제목) 화면 테스트로 요소가 생기지 않음을 확인 |
| POL-22 외부 자원 없음 | 맞음 (R-3 보강) | HTML은 `/static/styles.css`·`/static/app.js`만 참조, CSS 글꼴은 시스템 글꼴, 인라인 스타일·스크립트 없음. CSP `default-src 'self'`, `connect-src 'self'`라 외부 요청은 브라우저가 막는다. 스모크 테스트가 콘솔 오류(CSP 위반 포함) 0을 확인 |
| POL-23 화면 문구 | 맞음 | `messages.js` 문구가 정책서 8장 표와 글자 그대로 같음(서버 테스트가 정책서를 읽어 비교). `LLM_UNAVAILABLE`이면 입력 유지(AC6-5), 429·500·네트워크 오류도 유지(spec 3.3) |
| POL-1, POL-2 | 맞음 | 헤더 형식은 API와 같은 정규식, 남의 대화 404는 R-1 처리로 화면이 목록을 다시 받음 |
| POL-17 로그 | 맞음 (R-2) | 정적 파일 요청도 메서드·경로(`/static`)·상태·소요 시간만. 본문·파일 이름 없음 |

## 테스트 검토

- AC 매핑표(spec 8장)의 AC6-1~AC6-7을 QA 테스트 13개가 덮는다. 상태만 보지 않고 Then을 실제로 검사한다: 요청 기록에 `/v1` 0건과 대조군, 이력 순서와 목록 맨 위·`aria-current`, 할 일 패널 `data-status`, 대기 중 버튼·읽기 전용·두 번째 전송 없음(API 저장 수까지), 문구와 입력 유지·API 저장 0건·재전송 성공, `img`·`b`·`script` 요소 0개와 dialog 0건·스크립트 부작용 없음, 새로 고침 뒤 목록과 첫 대화 이력.
- 가짜 어댑터가 가리는 것: FakeLlm 각본이므로 실제 모델이 도구를 부르는지는 KAN-4 범위(실제 키 테스트). 화면 쪽에서는 가리는 것이 없다(실제 uvicorn·SQLite·브라우저).
- Dev 서버 테스트는 문자열 검사로 `innerHTML` 등과 외부 주소를 막는다. 금지어를 피해 가는 우회(예: `Element.prototype` 조작)는 잡지 못하지만, 화면 테스트가 실제 요소 생성을 확인하므로 두 겹이다.
- 건너뛰기·xfail: 새로 생긴 것 없음(기존 `-m live` 하나만 키가 있을 때).
- 로컬 환경은 브라우저를 내려받을 수 없어 `-m ui`는 수집만 했고, 실제 실행 결과는 CI `ui` 잡으로 확인했다.

## QA 보고서 처리

| 항목 | 결정 | 반영 위치 |
| --- | --- | --- |
| QQ-1 인수 테스트 위치(`tests/acceptance/` 대 `tests/ui/`) | spec 2장이 정한 위치가 맞다. 이 repo는 바꿀 것 없음. 파이프라인 skill 개선 아이디어로 넘김 | 없음 (skill 원본) |
| QQ-2 AC6-5는 503만, spec 3.3은 429도 입력 유지 | 구현은 spec 3.3과 같다(오류 경로는 입력창을 건드리지 않음, AC6-5(a) 테스트가 429 유지 확인). 기획서 문구를 맞출지는 **사람 결정** RQ-1 | R-7 |
| HR-1 500·네트워크 오류 재현 방법 | 실제로 확인: `FakeStep` 예외는 503, 500은 서비스 바꿔치기, 네트워크 오류는 `page.route` abort | README (R-5), 예시 `tests/ui/test_spec_behaviour.py` |
| HR-2 하네스 서명 | `FixedClock.advance(**timedelta 키워드)`, `ToolCall`·`LlmResponse`는 `app.application.ports` | `CLAUDE.md` 7장 "가짜 어댑터 사용법" (R-6) |
| 6장 남은 위험(AC 밖 동작) | 시각 표시, 더 보기, 4,000자 카운터·막기, Shift+Enter, 404·401·500·네트워크 오류, ID 바꾸기·형식 검사, 기한, 전체 탭을 화면 테스트로 확인. 400은 화면이 먼저 막는 경로를 확인(서버 400은 같은 문구 경로). 한글 조합 중 Enter는 코드(`isComposing`, `keyCode 229`)로만 확인 | R-4 |
| 6장 보안 헤더·외부 자원 | 서버 테스트가 헤더를 글자 그대로, 외부 주소를 문자열로 검사. 검사 범위를 넓힘 | R-3 |
| 6장 pytest-playwright 폐기 경고 | 이 PR 코드와 무관. 기록 | R-9 |

## 사람 결정

| ID | 질문 | 제안 |
| --- | --- | --- |
| RQ-1 | 기획서 AC6-5의 "503이면 입력한 문장이 남아"를 spec 3.3처럼 "429·503(그리고 500·네트워크 오류)이면 남아"로 넓힐까? | 넓히기를 권한다. 다음 기획 변경 때 기획 Agent의 범위 변경 절차(planner 8-1)로 한 줄 고치면 된다. 지금 구현이 이미 그렇게 동작하므로 merge를 막지 않는다. 그대로 두어도 모순은 아니다 |

## 남은 위험

1. 로그인이 없다(POL-21). 같은 서버에 닿는 누구나 아무 사용자 ID로 남의 대화를 볼 수 있다. 공개 인터넷에 열지 않는 운영 규칙에 기대며, R2(로그인)에서 해결한다.
2. Chromium에서만 확인했다. Firefox·Safari는 수동 확인이 필요하다(`dialog`, `Object.hasOwn`, `??=`는 최신 브라우저 기준).
3. 한글 조합 중 Enter 처리는 자동 테스트가 없다(Playwright로 IME 조합을 재현하기 어렵다). 한 번 수동 확인을 권한다.
4. R-8 정적 파일 캐시: 화면을 고쳐 배포한 직후 일부 브라우저가 옛 JS를 쓸 수 있다(새로 고침으로 풀림).
5. PR #1을 squash로 merge하면 이 브랜치에는 KAN-4 원래 커밋이 남아 있어, 대상을 main으로 바꿀 때 diff에 KAN-4 변경이 다시 보이거나 `CLAUDE.md`·`README.md`에서 충돌이 날 수 있다(아래 3).

## merge 전 사람이 확인할 것

1. ~~RQ-1 결정(merge와 무관, 기획 문서 정리).~~ 결정됨(아래 "G5 결정").
2. PR #1이 먼저 merge되어야 한다. `agent/dev-KAN-4` 브랜치를 지우기 전에 PR #2의 대상을 main으로 바꾼다.
3. PR #1을 squash로 merge했다면 `agent/dev-KAN-10`에 main을 merge해 충돌(주로 `CLAUDE.md`·`README.md`의 현재 상태 표)을 풀고, CI `test`·`ui`가 다시 성공하는지 확인한다. diff가 KAN-10 변경(정적 파일, `mount.py`, 테스트, 문서)만 남았는지 본다.
4. merge 방법: squash 권장(PR #1과 같은 방식, 리뷰 수정 커밋은 지적 ID로 나뉘어 있어 기록은 PR에 남는다).
5. merge 뒤: `agent/dev-KAN-10` 브랜치 정리, Jira KAN-10 완료 전환, Confluence·Notion spec 사본에 Review 정리(3.3, 4장, 7장, 변경 이력) 반영.

## 숫자

| 항목 | 리뷰 시작(`da7ad04`) | 리뷰 수정 후 |
| --- | --- | --- |
| `uv run pytest --cov` (로컬, `ui` 제외) | 154 통과, 1 건너뜀, 15 해제, 커버리지 99% | 159 통과, 1 건너뜀, 24 해제, 커버리지 99% (913문 중 7문 미실행) |
| 이 중 웹 서버 테스트 `tests/api/test_web_static.py` | 18 | 23 |
| 화면 테스트 `uv run pytest -m ui` (CI `ui` 잡) | 15 통과 (스모크 2, AC6 13) | 24 통과 (스모크 2, AC6 13, Review 9) |
| `ruff check .`, `ruff format --check .` | 통과 | 통과 |
| CI 왕복 | | 1회 (첫 실행 성공) |

## G5 결정

| ID | 결정 (2026-12-13, 사용자) | 반영 |
| --- | --- | --- |
| RQ-1 | 기획서 넓히기 | `docs/planning/01-requirements.md` AC6-5를 "429·503 모두 입력한 문장이 남는다"로 고침, 변경 이력 추가. spec·코드·테스트는 이미 이렇게 동작하므로 바꾸지 않음. Confluence·Notion 기획서 사본도 같이 고침 |
