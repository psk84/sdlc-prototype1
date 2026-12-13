작성: Spec Agent · 2026-12-12 · 상태: G2 승인 (2026-12-12) · Jira: KAN-10 (에픽 KAN-4) · 기준: 요구사항 기획서 S6, 정책서 POL-21~23 · 선행: `docs/specs/KAN-4/spec.md`(API)

이 문서는 AI 비서 API(KAN-4) 위에 올리는 웹 화면의 기술 spec이다. 서버 API는 바꾸지 않는다. Dev Agent는 이 문서와 KAN-4 spec 4장(API 계약)만 보고 구현하고, QA Agent는 8장 매핑으로 인수 테스트를 만든다.

## 1. 결정 요약

| 항목 | 결정 | 이유 |
| --- | --- | --- |
| 방식 | FastAPI가 정적 파일(HTML, CSS, JS)을 같은 서버에서 내려준다 | 빌드 단계·별도 서버가 없고, 같은 출처라 CORS 설정이 필요 없다 |
| 프런트엔드 | 프레임워크 없는 HTML + CSS + JavaScript(ES 모듈) | 화면이 3개 영역뿐이라 React 등은 의존성과 빌드만 늘린다. 화면이 커지면(로드맵) 다시 판단 |
| 외부 자원 | 없음 (CDN, 웹 글꼴, 분석 도구 금지, POL-22) | 오프라인·내부망에서도 동작, 공급망 위험 없음 |
| 서버 변경 | 정적 파일 마운트와 보안 헤더만. `/v1` API, 도메인, DB는 그대로 | PR #1에서 QA를 마친 API를 다시 건드리지 않는다 |
| UI 테스트 | Playwright(Python, `pytest-playwright`)로 실제 브라우저 인수 테스트. CI에서 별도 잡 | 1인 회사는 화면도 자동으로 확인해야 한다. Python 하나로 유지 |
| PR | PR #1(API)과 별도인 `agent/dev-KAN-10` 브랜치·PR | 9장 참고 |

## 2. 파일 구조 (추가분)

```
app/adapters/inbound/web/
  __init__.py
  mount.py          # register_web(app): "/" → index.html, "/static" 정적 파일, 보안 헤더 미들웨어
  static/
    index.html      # 화면 뼈대
    styles.css
    app.js          # 진입점: 상태, 이벤트, 렌더링
    api.js          # fetch 래퍼: X-User-Id 헤더, 에러 코드 → 문구(POL-23)
    messages.js     # 에러 코드별 화면 문구 표 (정책서 8장과 같은 문장)
tests/api/test_web_static.py       # Dev: 정적 파일·헤더 서버 테스트
tests/ui/conftest.py               # QA: 실제 서버(uvicorn, FakeLlm, FixedClock) 띄우는 픽스처
tests/ui/test_ac6_*.py             # QA: AC6 인수 테스트 (Playwright)
```

`app/main.py`의 `create_app()`이 `register_web(app)`을 호출한다. 헥사고날 규칙은 그대로다(웹은 inbound 어댑터).

## 3. 화면 구성

한 페이지(`/`)에 세 영역. 너비 900px 미만에서는 위아래로 쌓는다.

| 영역 | 내용 |
| --- | --- |
| 상단 바 | 서비스 이름, 사용자 ID 표시와 "ID 바꾸기" 버튼, 오늘 남은 메시지 수는 표시하지 않음(API에 없음) |
| 왼쪽: 대화 목록 | "새 대화" 버튼, 내 대화 목록(제목, 마지막 메시지 시각을 한국 시간 `MM-DD HH:mm`). API 정렬 그대로. 20개씩, "더 보기"로 `next_offset` |
| 가운데: 대화 | 선택한 대화의 이력(seq 순, 내 메시지 오른쪽·비서 왼쪽), 입력창(여러 줄, 4,000자 카운터), 보내기 버튼. Enter 보내기, Shift+Enter 줄바꿈 |
| 오른쪽: 할 일 | 내 할 일 목록, `OPEN`·`DONE`·전체 탭(기본 `OPEN`), 기한 표시. 보기 전용 |

### 3.1 사용자 ID (POL-21)

- 저장: `localStorage["aibo.userId"]`. 형식은 API와 같은 `^[A-Za-z0-9_-]{1,64}$`를 화면에서도 먼저 검사한다.
- 첫 방문(저장값 없음): ID 입력 대화상자만 보이고, 입력 전에는 어떤 `/v1` 요청도 보내지 않는다(AC6-1).
- "ID 바꾸기": 저장값을 지우고 입력 대화상자를 다시 연다. 화면의 대화·할 일 상태를 비운다.
- 401을 받으면 저장값을 지우고 입력 대화상자를 연다.
- 화면 아래에 한 줄 안내: "개인용 화면이에요. 로그인이 없으니 공개 인터넷에 열지 마세요."

### 3.2 흐름

| 동작 | API 호출 | 화면 처리 |
| --- | --- | --- |
| 페이지 열기(ID 있음) | `GET /v1/conversations`, `GET /v1/todos?status=OPEN` | 목록 표시. 대화가 있으면 첫 대화를 선택하고 `GET .../messages` (AC6-7) |
| 새 대화 | `POST /v1/conversations` (제목 없음 → "새 대화") | 목록 맨 위에 넣고 선택 |
| 메시지 보내기 | `POST /v1/conversations/{id}/messages` | 보내는 동안 보내기 버튼·Enter 막음, 입력창 읽기 전용, "답하는 중…" 표시(AC6-4). 201이면 두 메시지를 이력에 붙이고 입력창 비움, 대화 목록 다시 조회(맨 위로), 할 일 목록 다시 조회(AC6-2, AC6-3) |
| 할 일 탭 | `GET /v1/todos?status=...` | 목록 교체 |

새 대화가 아직 없을 때 메시지를 쓰면 먼저 대화를 만들고 보낸다.

### 3.3 에러 표시 (POL-23)

- 입력창 위 알림 줄에 정책서 8장 "화면 문구"를 그대로 보여준다. 문구는 `messages.js` 한 곳에 둔다. 서버 `message` 대신 코드로 문구를 고른다(서버 문구가 바뀌어도 화면이 정책서를 따르도록).
- `LLM_UNAVAILABLE`(503), `INTERNAL_ERROR`(500), 네트워크 오류: 입력창 문장을 그대로 둔다(AC6-5). 저장되지 않았으므로 이력에도 붙이지 않는다.
- `DAILY_LIMIT_EXCEEDED`(429): 문구 표시, 입력창 문장 유지.
- `INVALID_REQUEST`(400): 문구 표시. 화면이 먼저 공백·4,000자 초과를 막으므로 보통 나오지 않는다.
- `CONVERSATION_NOT_FOUND`(404): 문구 표시 후 대화 목록 다시 조회, 선택 해제. 메시지 보내기와 대화 이력 조회(`GET .../messages`) 모두 같다. 보내기였다면 입력창 문장은 그대로 둔다.
- 알 수 없는 코드: `INTERNAL_ERROR` 문구.

### 3.4 표시 규칙 (POL-22)

- 모든 사용자·비서 문자열은 `textContent`나 `createTextNode`로 넣는다. `innerHTML`, `insertAdjacentHTML`, `document.write`를 쓰지 않는다(AC6-6). 줄바꿈은 CSS `white-space: pre-wrap`.
- 마크다운 렌더링은 하지 않는다(로드맵).
- 시각은 API의 UTC를 `Intl.DateTimeFormat("ko-KR", {timeZone: "Asia/Seoul"})`로 표시한다.

## 4. 서버 변경

| 항목 | 내용 |
| --- | --- |
| `GET /` | `index.html`, `Content-Type: text/html; charset=utf-8`, `Cache-Control: no-cache` |
| `GET /static/{파일}` | `StaticFiles`(디렉터리 `app/adapters/inbound/web/static`). 없는 파일은 404 |
| 보안 헤더 (`/`, `/static/*`) | `Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer` |
| 인증 | `/`, `/static`은 `X-User-Id`가 필요 없다(브라우저가 처음 여는 페이지). `/v1` 규칙은 그대로 |
| 로그 | 기존 요청 로그 미들웨어가 그대로 남긴다. 정적 파일도 경로·상태만 남는다(POL-17). 경로는 라우트 경로이므로 `/`는 `path=/`, 정적 파일은 파일 이름 없이 마운트 경로 `path=/static`으로 남긴다 |
| OpenAPI | `/`, `/static`은 스키마에 넣지 않는다(`include_in_schema=False`) |

KAN-4 spec 4.1의 404 형식(`NOT_FOUND`)은 `/static`의 없는 파일에도 그대로 쓴다.

## 5. 환경 변수

추가 없음. 기존 `uv run uvicorn app.main:app` 한 명령으로 화면과 API가 함께 뜬다. 화면 주소는 `http://127.0.0.1:8000/`.

## 6. 의존성 (추가분)

| 패키지 | 그룹 | 용도 |
| --- | --- | --- |
| `pytest-playwright` | dev | UI 인수 테스트. 브라우저는 `uv run playwright install chromium`(CI는 `--with-deps`) |
| `uvicorn` | 기존 | UI 테스트에서 실제 서버를 띄움 |

런타임 의존성은 늘지 않는다.

## 7. 테스트

| 종류 | 담당 | 내용 |
| --- | --- | --- |
| 서버 테스트 `tests/api/test_web_static.py` | Dev | `/` 200·HTML, `/static/app.js` 200·JS 타입, 없는 파일 404 형식, 보안 헤더, `/`에 `X-User-Id` 불필요, OpenAPI에 없음, 정적 파일에 `innerHTML`·`@import`·외부 URL(`http://`, `https://`, `src`·`href`·`url()`·`import`의 `//host`) 문자열 없음, 정적 파일 요청 로그 경로 |
| UI 인수 테스트 `tests/ui/` | QA | Playwright Chromium, 헤드리스. 픽스처가 임시 SQLite·FakeLlm(각본)·FixedClock으로 uvicorn을 별도 스레드에 띄운다. 마커 `ui` |
| CI | Dev | 기존 잡은 `-m "not ui"`. 새 잡 `ui`: `playwright install --with-deps chromium` 후 `pytest -m ui` |

`uv run pytest`(로컬 기본)는 `ui` 마커를 빼고 돈다(`addopts = "-m 'not ui'"`). UI 테스트는 `uv run pytest -m ui`.

## 8. 수용 기준 → 테스트 매핑

| AC | 테스트 방법 |
| --- | --- |
| AC6-1 | 빈 localStorage로 `/` 열기 → ID 대화상자 보임. 네트워크 요청 기록에 `/v1` 없음 |
| AC6-2 | ID 입력 → 새 대화 → "안녕" 보내기(FakeLlm 각본 "안녕하세요") → 이력에 두 말풍선 순서대로, 목록 첫 항목이 이 대화 |
| AC6-3 | FakeLlm 각본: add_todo 도구 호출 → 텍스트. 답변 후 할 일 패널에 새 제목. 이어 complete_todo 각본 → DONE 탭에 보임 |
| AC6-4 | FakeLlm 각본에 지연 1초 → 보내기 직후 버튼 disabled, "답하는 중" 보임, 응답 후 사라짐 |
| AC6-5 | (a) 오늘 100개를 API로 미리 보냄 → 화면 전송 → 429 문구, 입력 유지. (b) FakeLlm 시간 초과 → 503 문구, 입력창 문장 유지, 이력에 안 붙음, 같은 문장 다시 보내기 성공 |
| AC6-6 | FakeLlm 답변 `<img src=x onerror=alert(1)><b>굵게</b>`, add_todo 제목 `<script>…</script>` → 화면 텍스트에 태그 문자열 그대로, `<img>`·`<b>` 요소 없음, dialog 이벤트 없음 |
| AC6-7 | 대화 2개 만든 뒤 새로 고침 → ID 대화상자 없이 목록 2개 |

## 9. PR 나누기

웹 화면은 **PR #1과 별도 PR**로 한다.

- PR #1은 이미 400줄 기준을 넘었고 QA(G4 직전)까지 끝났다. 화면을 넣으면 QA와 Review를 다시 해야 한다.
- 화면은 서버 API를 바꾸지 않으므로 PR #1 위에 쌓을 수 있다. PR #1이 merge되기 전이면 `agent/dev-KAN-10`을 `agent/dev-KAN-4`에서 따고 PR 대상도 그 브랜치로 둔 뒤, PR #1 merge 후 main으로 대상을 바꾼다.
- 예상 크기: 정적 파일 약 400줄, 서버 약 60줄, 테스트 별도. 400줄 안팎.

Dev 작업 순서 (커밋 단위):

1. `register_web`, `/`·`/static`, 보안 헤더, 서버 테스트
2. `index.html`, `styles.css` 화면 뼈대와 반응형 배치
3. `api.js`, `messages.js`: 헤더, 에러 코드 → 문구
4. `app.js`: ID 입력, 대화 목록, 새 대화
5. `app.js`: 메시지 보내기·대기 표시·에러 처리, 할 일 패널
6. Playwright 의존성, `ui` 마커, CI 잡, README·CLAUDE.md

## 10. 결정 사항 (G2, 2026-12-12 사용자 승인, 기본값 채택)

| ID | 질문 | 제안 기본값 |
| --- | --- | --- |
| SQ-4 | UI 인수 테스트에 Playwright(실제 브라우저)를 쓸까? | 쓴다. CI에서 브라우저 설치가 막히면 `ui` 잡만 수동 확인 목록으로 대신하고 G4에 알린다 |
| SQ-5 | 화면에서 할 일을 직접 완료하는 버튼이 필요한가? | MVP는 보기 전용. 완료는 대화로. 직접 조작은 할 일 API가 생기는 R3에서 |
| SQ-6 | 프레임워크 없는 JS로 충분한가? | 충분하다. 화면이 커지면 로드맵에서 다시 판단 |

## 변경 이력

| 날짜 | 내용 |
| --- | --- |
| 2026-12-12 | 최초 작성 (Spec Agent, 사용자 요청으로 웹 화면 추가) |
| 2026-12-12 | G2 승인: SQ-4~6 기본값 채택 |
| 2026-12-12 | Review 정리(R-1~R-3): 3.3 404 처리가 대화 이력 조회에도 적용됨을 명시, 4장 정적 파일 로그 경로를 `path=/static`으로 명시, 7장 Dev 서버 테스트 항목에 `//host`·`@import`·로그 경로 추가 |
