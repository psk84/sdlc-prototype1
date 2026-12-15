작성: Spec Agent · 2026-12-14 · 작업: KAN-48 디자인 개편(S20, F16, POL-54)과 스프린트 5 화면 장 전부: KAN-50 스트리밍 표시·아바타 상태(S22), KAN-47 해볼 만한 일 제안(S19), KAN-49 리마인더 표시·다가오는 알림·끄기(S21), KAN-46 연습 모드 표시(S18) (스프린트 5, 화면 트랙) · 입력: docs/planning/01-policy.md (POL-22·23·40·49·53·54, 8장 문구 표), docs/planning/01-requirements.md (S18 `AC18-3`, S19 `AC19-3`, S20 `AC20-1`부터 `AC20-6`까지, S21 `AC21-1`·`AC21-8`, S22 `AC22-4`부터 `AC22-6`까지, Q-29·Q-30·Q-32), docs/sprints/sprint5-plan.md (DS-6, PR 5·6), docs/specs/KAN-46/spec.md 6장(스트리밍 전송 계약), docs/specs/KAN-47/spec.md 8장(화면이 쓰는 것, 다시 읽기, 경합), docs/specs/KAN-42/spec.md 5장(고지·활동 기록·승인 영역), 기존 코드(`app/adapters/inbound/web/static/` 전부, `mount.py`), 기존 화면 테스트(`tests/ui/` 22개 파일), `tests/api/test_web_static.py`, `tests/unit/test_guide_numbers.py`

이 문서는 스프린트 5 화면의 기술 spec이다. D-10·I-34에 따라 이번 스프린트의 화면 장은 **모두 이 문서 한곳**에 있다. KAN-46 spec은 6장 "스트리밍 전송 계약"을, KAN-47 spec은 8장 "화면이 쓰는 것"을 이 문서에 넘겼다. 서버 쪽 동작은 그 두 spec이 기준이고, 이 문서는 화면이 그 계약을 어떻게 읽고 보이는지만 정한다.

이 문서의 함수 이름, 상태 칸 이름, 모듈 사이 연결 방법은 **예시**다(I-34). 선택자(12장), 화면 문구(11장), 시간 값(폴링 간격, 다시 읽기 일정), 표시 규칙(9장)은 테스트가 기대는 값이라 **정한 값**이다.

모델 이름은 이 문서와 화면 어디에도 쓰지 않는다(POL-20). 화면 자산은 모두 이 저장소에서 직접 만든 것이다. 다른 서비스의 로고, 이름, 아이콘, 글꼴, 그림을 쓰지 않고, 화면 글자와 CSS 클래스 이름에 다른 서비스나 제품 이름을 넣지 않는다(POL-54, `AC20-4`).

## 0. 이 spec을 만든 방법 (추적)

| 입력 | 이 spec에서 쓴 곳 |
| --- | --- |
| 정책서 POL-54 디자인(자산, 시스템 글꼴, 아바타, 움직임 줄이기, 대비, 키보드, 30초 안 알림) | 3장, 7.5, 16장 |
| 정책서 POL-49 진행 상태 이름 | 3.7 아바타 글자, 5장 |
| 정책서 POL-53 해볼 만한 일 | 6장 |
| 정책서 POL-40 AI 사용 고지, POL-22 글자 그대로, POL-23 오류 문구 | 3.9, 5.5, 11장 |
| 기획서 S20 `AC20-1`부터 `AC20-6`까지 | 3·4장, 14장 |
| 기획서 S18 `AC18-3`, S19 `AC19-3`, S21 `AC21-1`·`AC21-8`, S22 `AC22-4`부터 `AC22-6`까지(화면 부분) | 5·6·7·8장, 14장 |
| 기획서 Q-29(화면은 보이기와 끄기만), Q-30(알림 메시지와 화면 표시), Q-32(밝은 테마 하나) | 7장, 3.1, 20장 |
| 스프린트 계획 DS-6(`app.js` 1,043줄 나누기), PR 5·6 | 2장, 18장 |
| KAN-46 spec 6장(이벤트, 순서 규칙, 끊김), W-1(status에서 글자 지움) | 5장 |
| KAN-47 spec 8.1부터 8.3까지 | 6·7장, 10장 |
| KAN-42 spec 5장(상단 바 고지, 활동 기록 대화 상자, 승인 영역, 5.5 선택자) | 3.9, 4.3, 12장 |
| 기존 코드와 테스트 | 2장 제약, 12장, 14.1 |
| 정해야 했는데 입력에 없던 것 | 19장 W-1부터 W-26까지, 20장 SQ-1부터 SQ-9까지 |

## 1. 결정 요약

| 항목 | 결정 | 이유 |
| --- | --- | --- |
| 첫 화면 | 대화 보기. 위에 아바타와 상태 글자, 대화 보기 안 왼쪽에 대화 목록(좁은 화면에서는 접힘) | `AC20-1` |
| 보기 전환 | 탭 3개 "대화"·"할 일"·"알림과 기록". 모든 폭에서 탭이 보기를 바꾼다(W-1) | `AC20-1`. 폭마다 다른 배치를 두면 테스트와 코드가 두 벌이 된다 |
| 활동 기록 | 대화 상자에서 "알림과 기록" 보기 안으로 옮긴다(W-2). 선택자는 그대로 | 탭 이름이 "알림과 기록"이라 한곳에 둔다. KAN-42 5.4의 대화 상자 결정을 바꾼다(20.3) |
| 파일 나누기 | `app.js`를 보기별 ES 모듈 파일로 나눈다. 빌드 없음, 하위 폴더 없음 | DS-6. 정적 파일 검사가 하위 폴더를 보지 않는다(2.2) |
| 디자인 토큰 | `tokens.css` 한 파일, CSS 사용자 속성. 대비는 단위 테스트가 계산해 확인 | POL-54 4.5:1을 사람이 아닌 테스트가 지킨다 |
| 아바타 | 인라인 SVG 빛 구슬 하나, `data-state`로 7가지 모양. 움직임 줄이기면 움직임 없음, 모양은 상태마다 다름 | `AC20-3` |
| 보내기 | 스트리밍 경로(`…/messages/stream`)로 바꾼다. 초안 말풍선, 상태 글자, `done`이면 저장된 답으로 바꾸고 목록을 다시 읽는다 | `AC22-6`, KAN-46 6장 |
| 끊김 | 2초 뒤부터 5초마다, 끊긴 뒤 65초까지 메시지 목록을 다시 읽는다 | KAN-46 6.6(답은 60초 안에 저장 또는 실패) |
| 해볼 만한 일 | 빈 대화에 칩 3개. 누르면 입력창에 채우기만 하고 보내지 않는다 | `AC19-3`, POL-53 |
| 리마인더 | 할 일 줄에 시각과 "끄기", "알림과 기록" 보기에 다가오는 알림과 최근 알림, 10초 폴링 | `AC21-1`·`AC21-8`, POL-54 "30초 안" |
| 연습 모드 | 상단 바에 "연습 모드" 표시. `/health`의 `llm_mode`로 정한다 | `AC18-3`·`AC20-6` |
| PR | 화면 PR 5개(5a·5b·5c·6a·6b). 5a는 옮기기만 하는 크기 예외 | D-9 400줄. 18장 |

## 2. 파일 구조와 모듈

### 2.1 나눈 뒤의 파일 (모두 `app/adapters/inbound/web/static/` 바로 아래)

| 파일 | 맡는 것 | 들어오는 PR | 대략 줄 수 |
| --- | --- | --- | --- |
| `index.html` | 뼈대, 인라인 SVG 아바타, 스타일시트 두 개 링크 | 기존(5b·5c·6a·6b에서 고침) | 약 190 |
| `tokens.css` | 디자인 토큰(3.2) | 5b | 약 70 |
| `styles.css` | 배치와 부품 모양. 토큰만 쓴다(색 값을 직접 쓰지 않음) | 기존(5b에서 다시 씀) | 약 420 |
| `app.js` | 시작점. `USER_ID_KEY`·`USER_ID_PATTERN`, 사용자 ID 대화 상자, 화면 비우기, 시작 순서, 이벤트 연결, 보기 사이 다시 읽기 연결 | 기존(5a에서 줄임) | 약 190 |
| `api.js` | `/v1` 호출. 6a에서 `streamMessage`, 6b에서 `listReminders`·`listIdeas`·`clearReminder` 추가 | 기존 | 약 130 |
| `messages.js` | 오류 문구와 화면 문구 표 | 기존 | 약 140 |
| `dom.js` | `$`, `el` 요소 표, `textElement`, 알림 줄 보이기·지우기 | 5a | 약 70 |
| `state.js` | `state`, 상수, `api` 인스턴스, `handleError`, `guarded`, 사용자 ID 초기화 연결, 다시 읽기 연결(`hooks`) | 5a | 약 80 |
| `format.js` | 한국 시간 형식, 반복 글자, 글자 수, 조합 중 확인, 6b에서 알림 시각 형식 | 5a | 약 60 |
| `view-chat.js` | 대화 목록, 메시지 목록, 보내기, 좁은 화면 대화 목록 열고 닫기 | 5a | 약 300 |
| `view-todos.js` | 오늘 요약, 할 일 탭·목록·고치기·지우기, 6b에서 알림 시각 줄 | 5a | 약 300 |
| `view-approvals.js` | 승인 영역 | 5a | 약 90 |
| `view-activity.js` | 활동 기록(5c에서 보기 안으로) | 5a | 약 90 |
| `view-guide.js` | 이용 안내 대화 상자 | 5a | 약 50 |
| `view-nav.js` | 보기 탭, 기록 보기 배지 | 5c | 약 75 |
| `stream.js` | SSE 읽기(5.3), 스트리밍 보내기 흐름 | 6a | 약 120 |
| `avatar.js` | 아바타 상태와 상태 글자 | 6a | 약 45 |
| `view-ideas.js` | 해볼 만한 일 칩 | 6b | 약 55 |
| `view-reminders.js` | 다가오는 알림, 최근 알림, 폴링 | 6b | 약 130 |

줄 수는 계획용 어림이다. PR 크기는 18장.

### 2.2 지켜야 할 제약 (기존 테스트와 보안 헤더에서)

1. **하위 폴더를 만들지 않는다.** `tests/api/test_web_static.py`가 `STATIC_DIR.iterdir()`로 바로 아래 파일만 검사한다. 하위 폴더에 넣으면 금지 패턴(`innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `eval(`, `@import`, 외부 URL) 검사를 빠져나간다.
2. **`app.js`에 `const USER_ID_KEY = "aibo.userId";`와 `const USER_ID_PATTERN = /^[A-Za-z0-9_-]{1,64}$/;`를 이 글자 그대로 둔다.** `test_app_keeps_user_id_under_spec_key`가 `app.js` 글자를 읽는다. 다른 모듈이 필요하면 `app.js`가 넘긴다.
3. `index.html`에 `src="static/app.js"`와 `href="static/styles.css"`를 그대로 둔다(`test_index_links_only_local_assets`). `tokens.css`는 `styles.css` **앞에** 별도 `<link>`로 건다. `@import`는 금지 패턴이라 쓰지 않는다.
4. CSP(`mount.py`)가 `style-src 'self'`라 **HTML의 `style` 속성과 `setAttribute("style", …)`를 쓰지 않는다.** CSSOM(`element.style.top = …`)은 CSP가 막지 않으므로 이용 안내 대화 상자 위치에만 쓴다(3.5). 인라인 SVG는 HTML 안 요소라 허용된다. SVG 안에도 `style` 속성은 쓰지 않고 클래스만 쓴다.
5. 글자는 모두 `textContent`나 `createTextNode`로 넣는다(POL-22, `AC6-6`). 요소는 `document.createElement`/`createElementNS`로 만든다.
6. 오류 문구는 `messages.js`의 `ERROR_MESSAGES`만 쓴다(`test_screen_texts_match_policy_table`). 새 오류 코드와 새 오류 문구는 없다.
7. `GUIDE_SECTIONS` 글자에 숫자를 새로 넣지 않는다(`tests/unit/test_guide_numbers.py`의 `test_guide_has_no_other_numbers`). 6b의 안내 한 줄(11장)에는 숫자가 없다.
8. `TOOL_LABELS`는 서버 도구 이름과 대조된다(`tests/unit/test_tool_labels.py`). 이 spec은 바꾸지 않는다.
9. 경로는 페이지 기준 상대 경로(`v1/…`, `health`)다. `/<서비스>/` 접두사 아래에서도 동작해야 한다.

### 2.3 모듈 사이 규칙 (예시)

- 보기 파일(`view-*.js`)끼리는 서로 가져오지 않는다. 다른 보기를 다시 읽어야 하면 `state.js`의 `hooks`(예: `hooks.afterSend()`, `hooks.refreshTodoArea()`, `hooks.loadReminders()`)를 부르고, 실제 함수는 `app.js`가 시작할 때 넣는다. 이렇게 하면 10장 표의 "무엇이 무엇을 다시 읽는가"가 `app.js` 한곳에 모인다.
- `stream.js`는 화면 요소를 만지지 않는다. 이벤트를 콜백(`onStatus`, `onText`, `onDone`, `onError`, `onDisconnect`)으로 넘기고, 그리기는 `view-chat.js`가 한다. 그래서 읽기 규칙(5.3)을 화면 없이 생각할 수 있다.
- 5a는 **동작을 바꾸지 않는다.** 함수 몸통은 그대로 옮기고, 바뀌는 것은 `import`/`export`와 `hooks` 연결뿐이다.

## 3. 디자인 기반

### 3.1 방향과 자산

- 밝은 테마 하나(Q-32). 어두운 테마, 테마 바꾸기 없음.
- 느낌: 연한 보라·하늘·분홍이 섞인 머리 띠, 흰 카드, 둥근 모서리, 넉넉한 여백, 부드러운 그림자, 가운데의 빛 구슬 아바타. 글꼴은 시스템 글꼴(`system-ui, sans-serif`)만 쓴다.
- 자산은 **세 가지뿐**이다. 리뷰는 이 목록으로 `AC20-4`를 확인한다.

| 자산 | 어디 | 만든 방법 |
| --- | --- | --- |
| 아바타 빛 구슬 | `index.html` 안 인라인 `<svg id="avatar">` | 원, 방사형 그라데이션, 고리, 점 3개를 직접 그림 |
| 머리 띠·배경 그라데이션 | `tokens.css`의 `--grad-header` | CSS `linear-gradient` |
| 탭과 버튼의 작은 표시(배지 점, 펼치기 화살표) | `styles.css` | CSS 테두리·도형. 아이콘 글꼴·그림 파일 없음 |

- 그림 파일(`<img>`, `.png`·`.svg` 파일), 웹 글꼴(`@font-face`), 아이콘 묶음, 외부 CSS·스크립트를 쓰지 않는다. `url(`은 SVG 안 그라데이션 참조(`url(#…)`)에만 쓴다. 14장 `test_web_static.py` 추가 검사가 지킨다.

### 3.2 디자인 토큰 (`tokens.css`, `:root`)

색 (대비는 3.3):

| 토큰 | 값 | 쓰는 곳 |
| --- | --- | --- |
| `--color-bg` | `#F7F5FB` | 페이지 바탕 |
| `--color-surface` | `#FFFFFF` | 카드, 입력창, 말풍선 |
| `--color-surface-muted` | `#F1EEF8` | 사용자 말풍선, 빈 상태 카드 |
| `--color-text` | `#1E1B2E` | 본문 |
| `--color-text-muted` | `#5B5670` | 보조 글자(시각, 도움말) |
| `--color-accent` | `#5B3FD9` | 기본 버튼 바탕, 선택된 탭 밑줄, 링크 |
| `--color-accent-hover` | `#4A2FC4` | 기본 버튼 올림·누름 |
| `--color-accent-soft` | `#ECE7FD` | 선택된 대화, 칩 바탕, 선택된 보기 탭 |
| `--color-accent-strong` | `#3F2A9E` | 칩 글자, `accent-soft` 위 글자 |
| `--color-border` | `#DDD8EA` | 장식 테두리(카드 구분). 정보 전달에 쓰지 않음 |
| `--color-border-strong` | `#8A84A3` | 입력창·버튼 테두리(구성 요소 경계 3:1) |
| `--color-focus` | `#5B3FD9` | 초점 고리 |
| `--color-warning-bg` / `--color-warning-text` | `#FFF4D6` / `#6B4500` | AI 고지, 승인 영역 |
| `--color-notice-bg` / `--color-notice-text` | `#FFF0E6` / `#8F3A00` | 오류 알림 줄(`#notice` 등) |
| `--color-danger` | `#B42318` | 지우기 버튼 글자·바탕 |
| `--color-danger-bg` / `--color-danger-text` | `#FDECEA` / `#8A1C12` | 기한 지남 표시 |
| `--color-success-bg` / `--color-success-text` | `#E6F6EE` / `#14532D` | 새 알림 강조(7.4) |
| `--color-band-bg` / `--color-band-text` | `#EEEAF6` / `#3D3852` | 서비스 알림 메시지(`.message.notice`) 띠 |
| `--color-info-bg` / `--color-info-text` | `#E3F1FF` / `#0B4A8B` | 연습 모드 표시 |
| `--color-orb-1` / `--color-orb-2` / `--color-orb-3` | `#B9A8FF` / `#7FC4FF` / `#FFB3D9` | 아바타 그라데이션(장식, 글자 아님) |
| `--color-orb-warm-1` / `--color-orb-warm-2` | `#FFD27A` / `#FF9F6B` | 아바타 승인 상태 |
| `--grad-header` | `linear-gradient(120deg, #EDE7FF 0%, #E3F1FF 55%, #FCE9F3 100%)` | 상단 바 |

모서리, 간격, 글자, 그림자, 움직임:

| 토큰 | 값 | 쓰는 곳 |
| --- | --- | --- |
| `--radius-s` | `8px` | 버튼, 입력창, 목록 줄 |
| `--radius-m` | `12px` | 카드, 패널 |
| `--radius-l` | `18px` | 말풍선, 입력 영역 |
| `--radius-pill` | `999px` | 칩, 배지, 보기 탭(넓은 화면) |
| `--space-1`부터 `--space-6`까지 | `4px`, `8px`, `12px`, `16px`, `24px`, `32px` | 4px 단위 간격 |
| `--font-sans` | `system-ui, sans-serif` | 모든 글자 |
| `--text-xs` | `0.75rem` (12px) | 배지 숫자, 작은 표시 |
| `--text-s` | `0.875rem` (14px) | 시각, 도움말, 칩 |
| `--text-m` | `1rem` (16px) | 본문, 입력창(모바일 확대 방지로 16px 아래로 내리지 않음) |
| `--text-l` | `1.125rem` (18px) | 패널 제목, 빈 대화 인사 |
| `--text-xl` | `1.375rem` (22px) | 상단 바 제목 |
| `--leading` / `--leading-tight` | `1.5` / `1.3` | 본문 / 제목 |
| `--weight-regular` / `--weight-bold` | `400` / `600` | |
| `--shadow-1` | `0 1px 2px rgba(30, 27, 46, 0.06), 0 1px 3px rgba(30, 27, 46, 0.08)` | 카드, 말풍선 |
| `--shadow-2` | `0 4px 16px rgba(30, 27, 46, 0.10)` | 대화 상자, 좁은 화면 대화 목록 서랍, 아래 탭 |
| `--duration-fast` / `--ease` | `150ms` / `cubic-bezier(0.2, 0, 0, 1)` | 올림·선택 바뀜 |
| `--tap-min` | `44px` | 좁은 화면 버튼·탭·칩 최소 높이 |

`styles.css`는 색을 `var(--…)`로만 쓴다. 단위 테스트가 `styles.css`에 `#` 색 값이 없는지 본다(14장).

### 3.3 대비 (WCAG 상대 휘도로 계산, POL-54 4.5:1)

| 글자 / 바탕 | 대비 | 기준 |
| --- | --- | --- |
| `text` / `surface` | 16.78 | 4.5 |
| `text` / `bg` | 15.51 | 4.5 |
| `text` / 머리 띠 세 색(`#EDE7FF`·`#E3F1FF`·`#FCE9F3`) | 13.96부터 14.62까지 | 4.5 |
| `text-muted` / `surface` | 6.98 | 4.5 |
| `text-muted` / `bg` | 6.45 | 4.5 |
| `text-muted` / 머리 띠 세 색 | 5.81부터 6.08까지 | 4.5 |
| `text-muted` / `surface-muted` | 6.09 | 4.5 |
| `text-muted` / `accent-soft`(선택된 대화의 시각) | 5.79 | 4.5 |
| `text` / `accent-soft`(선택된 대화 제목) | 13.92 | 4.5 |
| 흰색 / `accent`(기본 버튼) | 6.65 | 4.5 |
| 흰색 / `accent-hover` | 8.42 | 4.5 |
| `accent` / `surface`(링크·탭 글자) | 6.65 | 4.5 |
| `accent` / `bg` | 6.15 | 4.5 |
| `accent` / `surface-muted` | 5.80 | 4.5 |
| `accent-strong` / `accent-soft`(칩, 선택된 보기 탭) | 8.55 | 4.5 |
| 흰색 / `accent-strong`(배지 숫자) | 10.31 | 4.5 |
| `warning-text` / `warning-bg`(AI 고지, 승인 영역) | 7.74 | 4.5 |
| `text` / `warning-bg` | 15.31 | 4.5 |
| `text-muted` / `warning-bg`(승인 시각) | 6.37 | 4.5 |
| `notice-text` / `notice-bg` | 6.80 | 4.5 |
| `danger` / `surface`, 흰색 / `danger` | 6.57 | 4.5 |
| `danger-text` / `danger-bg` | 8.14 | 4.5 |
| `success-text` / `success-bg` | 8.15 | 4.5 |
| `text-muted` / `success-bg` | 6.24 | 4.5 |
| `band-text` / `band-bg` | 9.40 | 4.5 |
| `info-text` / `info-bg`(연습 모드) | 7.73 | 4.5 |
| `border-strong` / `surface`(입력창 테두리) | 3.55 | 3.0 (글자 아닌 구성 요소) |
| `border-strong` / `bg` | 3.28 | 3.0 |
| `focus` / `surface`(초점 고리) | 6.65 | 3.0 |

`border`(`#DDD8EA`, 흰 바탕 1.39)는 장식용이다. 입력창, 버튼, 체크 상자 같은 구성 요소 경계에는 쓰지 않는다. 아바타 색은 글자를 담지 않으므로 대비 대상이 아니다. 상태는 아바타 옆 글자(`#avatar-status`, `text` / 머리 띠)로도 보인다.

### 3.4 배치

넓은 화면(721px 이상):

```
+----------------------------------------------------------------------------+
| [아바타] AI 비서  생각하는 중   [답변은 AI가 만들어요] [연습 모드]           |
|                                         사용자: u1  [ID 바꾸기] [이용 안내] |
+----------------------------------------------------------------------------+
| [입력창으로 건너뛰기]  ( 대화 )  ( 할 일 )  ( 알림과 기록 [2] )             |
+----------------------------------------------------------------------------+
| 승인을 기다리는 요청 (있을 때만)                                             |
+----------------------------------------------------------------------------+
| 대화 목록 260px   | 대화                                                     |
| [새 대화]         |  제목                                                    |
|  대화 1 (선택)    |  ... 메시지 ...                                          |
|  대화 2           |  (빈 대화: 인사 + 해볼 만한 일 칩 3개)                   |
|  [더 보기]        |  [알림 줄]                                               |
|                   |  [ 입력창                         ] 0/4000 [보내기]      |
+----------------------------------------------------------------------------+
| 바닥글                                                                      |
+----------------------------------------------------------------------------+
```

좁은 화면(720px 이하, 390px에서 확인):

```
+--------------------------------------+
| [아바타] AI 비서 · 생각하는 중         |
| [답변은 AI가 만들어요] [연습 모드]     |
| u1 [ID 바꾸기] [이용 안내]             |
+--------------------------------------+
| 승인 영역 (있을 때만)                  |
+--------------------------------------+
| [대화 목록 v]  제목                    |
|  ... 메시지 ...                        |
|  [ 입력창          ] [보내기]          |
+--------------------------------------+
| (  대화  ) (  할 일  ) ( 알림과 기록 ) |  <- 아래 고정 탭
+--------------------------------------+
```

- 넓은 화면: 보기 탭은 상단 바 아래 알약 모양 묶음. 대화 보기는 `260px | 1fr` 격자. 할 일 보기와 알림과 기록 보기는 가운데 정렬 한 칸(최대 폭 760px).
- 좁은 화면: 보기 탭은 화면 아래 고정(`position: fixed; bottom: 0`), 높이 `--tap-min` 이상. 본문 아래에 탭 높이만큼 여백을 둔다. 대화 목록은 접혀 있고 `#toggle-conversations`로 연다(4.1).
- 나누는 폭은 720px(SQ-5). 기존 `899px` 미디어 쿼리는 없앤다.
- `[hidden] { display: none !important; }`를 전역 규칙으로 둔다. 보기와 서랍을 `hidden` 속성으로 숨기는데, `display`를 정한 클래스가 `hidden`을 이기지 않게 한다.

### 3.5 상단 바 (`header.topbar`)

| 순서 | 요소 | 내용 |
| --- | --- | --- |
| 1 | `<svg id="avatar" class="avatar" data-state="idle" aria-hidden="true" focusable="false">` | 빛 구슬(3.7). 장식이므로 읽지 않음 |
| 2 | `h1` "AI 비서" | 지금 제목 그대로(SQ-4) |
| 3 | `#avatar-status` `role="status"` | 상태 글자(3.7). 바뀌면 화면 읽기 프로그램이 읽음(W-10) |
| 4 | `#ai-notice` `[data-testid=ai-notice]` "답변은 AI가 만들어요" | KAN-42 그대로 |
| 5 | `#practice-badge` `[data-testid=practice-badge]` "연습 모드" | 8장. 기본 `hidden` |
| 6 | `#user-id-label`, `#change-user` "ID 바꾸기", `#open-guide` "이용 안내" | 그대로 |

- `#open-activity` "활동 기록" 버튼은 없앤다. 활동 기록은 "알림과 기록" 보기에 있다(4.3).
- 이용 안내 대화 상자(`#guide-dialog`, `show()`로 염)는 상단 바를 가리지 않게 연다. 지금은 CSS에 `top: 64px`가 박혀 있는데, 새 상단 바는 높이가 폭마다 다르다. 열 때마다 `header.topbar`의 `getBoundingClientRect().bottom + 8`을 `dialog.style.top`에 넣는다(CSSOM, 2.2-4, W-24). 아래 탭이 있는 좁은 화면에서는 대화 상자 아래쪽이 탭을 가리지 않게 `max-height`를 CSS로 둔다.

### 3.6 보기 탭 (`nav#view-nav.view-nav`)

- `role="tablist"`, `aria-label="보기"`. 탭 3개:

| 탭 | id | `data-view` | `aria-controls` |
| --- | --- | --- | --- |
| 대화 | `#tab-chat` | `chat` | `view-chat` |
| 할 일 | `#tab-todos` | `todos` | `view-todos` |
| 알림과 기록 | `#tab-records` | `records` | `view-records` |

- 탭은 `button role="tab"`, `aria-selected`, 고르지 않은 탭은 `tabindex="-1"`(움직이는 tabindex). 왼쪽·오른쪽 화살표, Home, End로 초점을 옮기면 **바로 그 보기로 바뀐다**(W-21). 클릭, Enter, Space도 바꾼다.
- 클래스 이름은 `.tabs`가 아니다. 기존 테스트가 `.tabs [role=tab]` 개수(할 일 탭 4개)를 센다.
- "알림과 기록" 탭 안 배지 `#records-badge`: 아직 보지 않은 새 알림 수(7.4). 0이면 `hidden`. 글자는 숫자만, 화면 읽기용으로 `.sr-only` "새 알림 n개"를 함께 둔다. 탭 이름은 "알림과 기록"으로 시작한다.
- 보기는 `section role="tabpanel"`이고 고르지 않은 보기는 `hidden`이다. 보기를 바꿔도 다시 읽지 않는다. 단 "알림과 기록"에 들어가면 활동 기록을 처음부터 다시 읽는다(KAN-42 W-3의 "열 때마다 처음부터"를 이어 감, W-3).
- 사용자를 바꾸면 대화 보기로 돌아간다(W-4).

### 3.7 아바타

SVG 구조(예시, 클래스 이름은 정한 값):

```
<svg id="avatar" class="avatar" viewBox="0 0 64 64" data-state="idle" aria-hidden="true" focusable="false">
  <defs>
    <radialGradient id="orb-fill"> 정지점 3개: --color-orb-1, --color-orb-2, --color-orb-3 </radialGradient>
    <radialGradient id="orb-fill-warm"> --color-orb-warm-1, --color-orb-warm-2 </radialGradient>
  </defs>
  <circle class="orb-halo" .../>      흐린 바깥 빛
  <circle class="orb" .../>           몸통, fill="url(#orb-fill)"
  <circle class="orb-shine" .../>     왼쪽 위 반사
  <circle class="orb-ring" .../>      가는 고리(점선 길이로 모양을 바꿈)
  <g class="orb-dots"> 작은 원 3개 </g>
</svg>
```

- 정지점 색은 SVG 속성 대신 CSS(`.orb-stop-1 { stop-color: var(--color-orb-1) }`)로 준다. `transform-box: fill-box; transform-origin: center;`로 각 도형이 제자리에서 돈다.
- 상태와 모양(`data-state`), 상태 글자(`AVATAR_LABELS`, 11장):

| `data-state` | 언제 | 상태 글자 | 움직임 | 움직임 줄이기에서의 정지 모양 |
| --- | --- | --- | --- | --- |
| `idle` | 기다림 | 준비됐어요 | 4초 숨쉬기(크기 1에서 1.04) | 고리 숨김, 점 숨김 |
| `thinking` | `status` `thinking` | 생각하는 중 | 점 3개가 1.6초에 한 바퀴 | 점 3개 보임 |
| `reading` | `status` `reading` | 할 일 보는 중 | 고리 점선이 1.2초마다 훑음 | 고리 점선(짧은 점선) 보임 |
| `writing` | `status` `writing` | 할 일 바꾸는 중 | 고리가 1초에 그려짐 | 고리 실선 보임 |
| `approval` | `status` `approval` | 승인 요청 만드는 중 | 몸통이 따뜻한 색, 2초 깜빡임 | 따뜻한 색 몸통 |
| `answering` | `status` `answering` | 답 쓰는 중 | 바깥 빛이 1.2초마다 퍼짐 | 바깥 빛 진하게 |
| `checking` | 끊긴 뒤 확인(5.6) | 답을 확인하는 중 | 고리 3초에 한 바퀴 | 고리 반만 보임 |

- 상태 글자 다섯 개는 POL-49 이름 그대로다. `idle`과 `checking`은 이 spec이 더한다(SQ-8).
- `@media (prefers-reduced-motion: reduce)`: 아바타의 모든 `animation`과 `transition`을 `none`으로 둔다. 상태마다 정지 모양이 달라 움직임 없이도 구분되고, 상태 글자도 바뀐다(`AC20-3`). 화면의 다른 전환(`--duration-fast`)도 같은 쿼리에서 끈다.
- `approval` 상태는 `status` `approval`을 받은 동안만이다(W-23). 승인 요청이 남아 있어도 답이 끝나면 `idle`이다. 승인 요청은 승인 영역이 보인다.

### 3.8 키보드와 초점

초점 순서(Tab, 넓은 화면, 대화 보기):

1. `#skip-to-input` "입력창으로 건너뛰기"(초점을 받을 때만 보임, W-20)
2. 상단 바: `#change-user`, `#open-guide` (상태 글자·고지·연습 모드는 초점을 받지 않음)
3. 보기 탭(고른 탭 하나만 Tab 정지점)
4. 승인 영역(보일 때): 줄마다 "한 번 허용", "이 대화 동안 허용", "거부"
5. 대화 보기: `#new-conversation`, 대화 목록 줄, `#more-conversations`, (빈 대화면) 칩 3개, `#message-input`, `#send-button`
6. 바닥글

좁은 화면에서는 3이 화면 아래에 보이지만 DOM 순서는 같다(시각 순서와 초점 순서가 다른 것은 아래 고정 탭 하나뿐이고, 건너뛰기 링크가 입력창으로 바로 보낸다). 대화 보기의 5는 `#toggle-conversations`가 맨 앞에 오고, 서랍이 닫혀 있으면 대화 목록 줄은 건너뛴다.

할 일 보기: 오늘 요약(초점 없음), 할 일 탭 4개(기존 동작 그대로), 할 일 줄의 버튼(완료, 고치기, 지우기, 6b부터 "끄기"). 알림과 기록 보기: 다가오는 알림의 "끄기", 활동 기록 "기록 더 보기".

초점 모양:

- `:focus-visible { outline: 3px solid var(--color-focus); outline-offset: 2px; }`를 모든 버튼, 링크, 탭, 칩, 입력창, 목록 줄 버튼에 둔다. `outline: none`을 쓰지 않는다.
- 기본 버튼(바탕이 `accent`) 위에서도 바깥 2px 틈 덕분에 고리가 흰 바탕 위에 보인다.
- 초점이 사라지는 동작의 초점 규칙: 할 일 고치기·지우기는 기존 규칙(KAN-28) 그대로. 리마인더 끄기 뒤 그 줄이 없어지면 초점은 다음 줄의 "끄기", 없으면 앞 줄, 그것도 없으면 그 목록 제목(`tabindex="-1"`)으로 간다. 할 일 줄 "끄기"(7.2)는 성공해도 줄이 남으므로 초점은 그 줄의 "고치기" 버튼으로 가고(KAN-25 "저장 성공"과 같은 꼴, 6b-2의 고치기 끝과 같은 자리), `TODO_NOT_FOUND`(404)로 줄이 없어지면 KAN-25 2.3 "지운 뒤" 규칙(다음 줄 "고치기", 앞 줄, `#todo-list`)을 따른다. 그 밖의 실패는 줄과 "끄기"가 남으므로 초점은 그 "끄기"로 돌아온다(KAN-25 2.3 "실패"와 같은 꼴, Review 정리 R-1). 칩을 누르면 입력창으로 간다. 보기 탭을 바꾸면 초점은 탭에 남는다.
- Escape: 이용 안내 대화 상자 닫기(기존), 좁은 화면 대화 목록 서랍 닫기(초점은 `#toggle-conversations`로).

### 3.9 AI 사용 고지 자리 (KAN-42에서 이어 감)

- 상단 바의 `#ai-notice`는 어느 보기에서도 늘 보인다(보기 바깥, `AC20-6`, POL-40). 좁은 화면에서도 줄바꿈될 뿐 숨지 않는다.
- 비서 답변의 `[data-testid=ai-badge]` "AI 답변"은 그대로다. 스트리밍 초안에는 붙이지 않고, `done` 뒤 저장된 답에 붙는다(`AC22-6`).
- 사용자 ID 대화 상자의 `[data-testid=ai-notice-intro]`와 `#open-guide-from-intro`는 그대로다.
- 이용 안내는 상단 바를 가리지 않는다(3.5).

### 3.10 기존 기능이 옮겨 가는 곳

| 기존 | 새 자리 | 선택자 |
| --- | --- | --- |
| 왼쪽 칸 대화 목록 | 대화 보기 안 왼쪽(좁으면 서랍) | 그대로(`#conversation-list` 등) |
| 가운데 칸 대화 | 대화 보기 안 오른쪽 | 그대로 |
| 오른쪽 칸 할 일(요약, 탭, 목록) | 할 일 보기 | 그대로(`#todo-summary`, `.tabs`, `#todo-list` 등) |
| 활동 기록 대화 상자 `#activity-dialog` | 알림과 기록 보기 안 `#activity-section` | 목록·버튼·빈 상태 선택자 그대로, 대화 상자와 여닫기 버튼 없어짐 |
| 상단 바 "활동 기록" 버튼 | 없음(보기 탭 "알림과 기록") | `#open-activity` 없어짐 |
| 승인 영역 | 그대로 보기 바깥, 상단 바와 보기 탭 아래 | 그대로 |
| 이용 안내 | 그대로 대화 상자 | 그대로 |

## 4. 보기별 배치와 상태

"상태"는 I-23에 따라 그 표시가 보이는 조건이다. 9장에 한 표로 모았다.

### 4.1 대화 보기 (`#view-chat`)

구성: `aside.panel.conversations`(`aria-label="대화 목록"`, `id="conversation-rail"`)와 `section.panel.chat`(`aria-label="대화"`).

| 상태 | 보이는 것 |
| --- | --- |
| 대화 목록 첫 응답 전 | 목록 비어 있음, 빈 글자 없음(깜빡임 방지). 따로 읽는 중 표시는 두지 않는다(기존과 같음) |
| 대화 없음 | 목록 비어 있음, 대화 쪽에 빈 대화 화면(인사 + 칩, 6장) |
| 대화 있음, 메시지 0개 | 빈 대화 화면 |
| 대화 있음, 메시지 있음 | 메시지 목록. 빈 대화 화면 숨김 |
| 보내는 중(스트리밍) | 초안 말풍선(5.4), `#typing` "답하는 중…", 입력창 읽기 전용, 보내기 버튼 잠김, 칩 숨김 |
| 끊긴 뒤 확인 중 | 초안 없음, `#typing` 보임, 입력창 잠김, 아바타 `checking` |
| 오류 | `#notice`(`role="alert"`)에 문구, 입력창 문장 그대로 |

- 메시지 모양: 사용자 말풍선은 오른쪽, `surface-muted`. 비서 말풍선은 왼쪽, `surface` + `--shadow-1`, 아래에 "AI 답변" 배지. 서비스 알림(`role=notice`, 리마인더 포함)은 가운데 정렬 띠(`band-bg`), 앞에 "알림"(KAN-42 5.3 글자 그대로) — 7.6.
- 좁은 화면 대화 목록: `#toggle-conversations` 버튼 "대화 목록"(`aria-expanded`, `aria-controls="conversation-rail"`)을 대화 제목 줄 왼쪽에 둔다. 누르면 서랍이 대화 위로 열린다(`--shadow-2`). 대화를 고르거나, Escape를 누르거나, 버튼을 다시 누르면 닫힌다. 서랍은 `role="dialog"`가 아니다(기존 테스트가 `get_by_role("dialog")`로 사용자 ID 대화 상자를 찾는다). 넓은 화면에서는 버튼을 숨기고 목록을 늘 보인다(W-19).
- 새 대화 버튼 `#new-conversation`은 대화 목록 위에 그대로. 좁은 화면에서는 서랍 안에 있다.

### 4.2 할 일 보기 (`#view-todos`)

- 기존 오른쪽 칸 내용을 그대로 옮긴다: `#todo-summary`(`role="group"` "오늘 요약"), `.tabs`(`OPEN`·다가오는 일·`DONE`·전체), `#todo-notice`, `#todo-list`, `#todo-empty`.
- 넓은 화면에서 카드 폭이 넓어지므로 할 일 줄은 `제목 | 기한·반복·알림 | 버튼` 한 줄, 좁은 화면에서는 두 줄.
- 6b부터 할 일 줄에 알림 표시(7.2).
- 상태: 첫 응답 전(빈 글자 숨김), 빈 목록(`#todo-empty`), 목록, 오류(`#todo-notice`), 줄 고치는 중(기존 KAN-28 규칙).

### 4.3 알림과 기록 보기 (`#view-records`)

위에서 아래로:

1. `#reminder-section`(6b, 제목 "알림"): 다가오는 알림 `#upcoming-reminders`, 최근 알림 `#recent-reminders`, `#reminder-notice` (7.3)
2. `#activity-section`(5c, 제목 "활동 기록"): `#activity-notice`, `#activity-list`, `[data-testid=activity-empty]`, `#activity-more` "기록 더 보기"

- 5c에서는 1이 없고 2만 있다.
- 활동 기록 동작은 KAN-42 5.4 그대로이고 여는 방법만 바뀐다. 보기에 들어갈 때마다 처음부터 읽는다. 보기를 떠나면 `activitySeq`를 올려 늦게 온 응답을 버린다.
- 상태: 첫 응답 전(빈 글자 숨김), 빈 목록, 목록, 오류(각 알림 줄).

### 4.4 승인 영역, 대화 상자

- 승인 영역(`#approval-area`)은 KAN-42 5.6 그대로. 보기 바깥이라 어느 보기에서나 보인다. 좁은 화면에서 버튼 3개는 줄을 바꿔 각 `--tap-min` 높이.
- 사용자 ID 대화 상자(`showModal()`)와 이용 안내 대화 상자(`show()`)는 그대로. 모양만 토큰을 따른다.

## 5. 스트리밍 표시 (KAN-50, S22)

### 5.1 보내기 흐름

1. 보낼 수 있는지 확인(기존과 같음): 보내는 중이 아님, 사용자 ID 있음, 글자 수 1부터 4,000까지. 넘으면 `INVALID_REQUEST` 문구.
2. 대화가 없으면 먼저 만든다(기존과 같음).
3. 보내는 상태로: `state.sending = { conversationId, content, knownIds, finished: false }`(예시). `knownIds`는 지금 메시지 목록의 id 집합(5.6에 씀). 보내기 버튼 `disabled`, 입력창 `readOnly`, `#typing` 보임, 칩 숨김, 아바타 `thinking`.
4. 사용자 초안 말풍선을 붙인다(W-5). 글자는 보낸 문장 그대로.
5. `POST v1/conversations/{id}/messages/stream`을 `fetch`로 보내고 응답 몸통을 읽는다(5.3).
6. 이벤트마다 5.2대로 그린다.
7. 끝: `done` 또는 `error` 또는 끊김(5.6) 또는 스트림 전 오류(5.5). 어느 쪽이든 보내는 상태를 풀고(끊김은 확인이 끝난 뒤), 아바타 `idle`. 초점은 그때 초점이 입력창, 보내기 버튼, `body` 중 하나에 있을 때만 입력창으로 돌린다. 보내는 동안 사용자가 다른 곳(대화 줄, 보기 탭 등)으로 옮긴 초점은 그대로 둔다(5c Review R-5).

### 5.2 이벤트별 화면

| 이벤트 | 화면 |
| --- | --- |
| `status` | 아바타 `data-state` = `phase`, 상태 글자 바꿈. **비서 초안 글자를 지운다**(KAN-46 6.5 규칙 4, W-6). 비서 초안 말풍선이 없으면 아직 만들지 않는다 |
| `text` | 비서 초안 말풍선이 없으면 만들고, `delta`를 이어 붙인다(`textContent += delta`가 아니라 텍스트 노드에 `appendData`) |
| `done` | 초안 둘을 지운다. 보낸 대화가 **지금 열린 대화면** `user_message`, `assistant_message`를 메시지 목록에 붙인다(이미 같은 id가 있으면 붙이지 않음). 입력창을 비운다. 보내는 상태를 푼다. 그다음 **늘** 대화 목록, 할 일 영역(목록·요약), 승인 목록, 다가오는 알림을 다시 읽는다(W-7). 저장된 답 글자가 흘려 받은 글자와 달라도 저장된 것만 보인다(6.5 규칙 5) |
| `error` | 초안 둘을 지운다. `#notice`에 `messageFor(error.code)`(모르는 코드는 `INTERNAL_ERROR` 문구). 입력창 문장 그대로(`AC22-4`). 아무것도 다시 읽지 않는다(저장된 것이 없음). 단 `DAILY_LIMIT_EXCEEDED`도 같은 처리 |
| keepalive(`:`로 시작하는 줄) | 무시. 5.6 감시 시계만 다시 잰다 |
| 모르는 이벤트 이름 | 무시 |

- 초안은 `ol#stream-list`(`aria-live="off"`, 메시지 목록 바로 아래)에 둔다. 줄은 `li.draft.draft-user`, `li.draft.draft-assistant`이고 `.message` 클래스가 없다. 그래서 기존 테스트의 `.message` 개수 세기와 AI 배지 세기가 바뀌지 않는다.
- 초안은 보낸 대화에 묶인다(W-22). 보내는 동안 다른 대화를 고르면 `#stream-list`를 숨기고, 보낸 대화로 돌아오면 다시 보인다. 끝(`done`)에서 열린 대화가 다르면 메시지를 붙이지 않고, 나중에 그 대화를 열 때 목록 읽기로 보인다.
- 초안 목록 `#stream-list`는 메시지 목록 아래에 따로 두고 높이를 창 높이의 40%(`max-height: 40vh`)까지로 해, 넘치면 그 안에서 스크롤한다. 초안이 자랄 때 초안 목록이 아래 끝에 있을 때만 아래로 따라간다. 사용자가 위로 올려 읽는 중이면(메시지 목록이든 초안 목록이든) 그 위치를 옮기지 않는다.

### 5.3 SSE 읽기 규칙 (`stream.js`)

1. 응답 상태가 200이 아니면 지금 `request`와 같은 방법으로 JSON 오류를 읽어 `ApiError(code, status)`를 던진다(5.5).
2. 200인데 `Content-Type`이 `text/event-stream`으로 시작하지 않으면 `INTERNAL_ERROR`로 끝낸다.
3. `TextDecoder("utf-8")`를 `{ stream: true }`로 써서 조각 경계에서 한글이 깨지지 않게 한다. `\r\n`과 `\r`는 `\n`으로 바꾼다.
4. 빈 줄(`\n\n`)로 묶음을 나눈다. 묶음 안에서 `:`로 시작하는 줄은 주석(keepalive)이라 버린다. `event:` 줄이 이름, `data:` 줄들을 `\n`으로 이은 것이 JSON이다. `data`가 JSON으로 읽히지 않으면 그 묶음을 버린다.
5. `seq`가 지금까지 받은 가장 큰 값 이하이면 버린다(중복·역순 방지).
6. `done`이나 `error`를 받으면 더 읽지 않고 읽기를 닫는다(`reader.cancel()`).
7. 몸통이 끝났는데 `done`도 `error`도 없었으면 끊김이다(5.6).
8. `reader.read()`가 실패하면(네트워크) 끊김이다.
9. 감시 시계: 마지막으로 바이트를 받은 뒤 45초 동안 아무것도 오지 않으면 끊김으로 본다(W-9). 서버는 15초마다 keepalive를 보내므로 정상 연결에서는 걸리지 않는다.
10. 사용자를 바꾸면(`generation`이 바뀜) `AbortController.abort()`로 끊고, 아무것도 그리지 않는다.

### 5.4 상태와 초안의 접근성

- `#avatar-status`(`role="status"`)가 상태 글자 바뀜을 알린다. 같은 글자가 연달아 오면 다시 넣지 않는다(W-10).
- 초안 목록은 `aria-live="off"`라 글자 조각마다 읽지 않는다. 저장된 답이 `#message-list`(`aria-live="polite"`)에 붙을 때 한 번 읽힌다.
- `#typing` "답하는 중…"은 기존처럼 보이기만 한다(`AC6-4`).

### 5.5 스트림 전 오류와 오류 문구 대응

| 경우 | 화면 | 다시 읽기 |
| --- | --- | --- |
| 401 `UNAUTHORIZED` | 기존: 사용자 ID 대화 상자로 돌아감 | 없음 |
| 400 `INVALID_REQUEST` | `#notice` 문구, 입력창 그대로 | 없음 |
| 404 `CONVERSATION_NOT_FOUND` | 기존: 문구, 그 대화를 목록에서 빼고 다른 대화로 | 대화 목록 |
| 409 `SEND_IN_PROGRESS` | `#notice` 문구(정책서 8장 그대로), 입력창 그대로, 초안 지움 | 없음 |
| 429 `DAILY_LIMIT_EXCEEDED` | `#notice` 문구, 입력창 그대로 | 없음 |
| `fetch` 자체 실패(`NETWORK_ERROR`) | `INTERNAL_ERROR` 문구, 입력창 그대로 | 없음 |
| `error` 이벤트 `LLM_UNAVAILABLE`·`DAILY_LIMIT_EXCEEDED`·`INTERNAL_ERROR` | 5.2 | 없음 |

문구는 모두 `messages.js`의 기존 `ERROR_MESSAGES`다. 새 문구 없음.

### 5.6 끊김 (`AC22-5`)

끊김(5.3의 7·8·9)을 알면:

1. 초안 둘을 지운다. 아바타 `checking`, 상태 글자 "답을 확인하는 중". `#typing`은 남기고, 입력창과 보내기 버튼은 계속 잠근다(서버는 아직 답을 만드는 중이라 보내도 409다).
2. 끊긴 때를 0초로 두고 **2초, 7초, 12초, … 62초**(2초 뒤부터 5초마다, 65초 안)에 `GET v1/conversations/{보낸 대화}/messages`를 읽는다(W-8). 한 번에 하나만 보낸다(앞 요청이 끝나지 않았으면 그 회차를 건너뜀).
3. 저장 확인 조건: 서버 목록에 `knownIds`에 없는 `user` 메시지가 있고, 그 `content`를 앞뒤 공백 빼고 비교하면 보낸 문장(앞뒤 공백 뺌)과 같고, 그 뒤에 `assistant` 메시지가 있다.
4. 조건이 맞으면 성공과 같다: 열린 대화가 보낸 대화면 메시지 목록을 그 서버 목록으로 그리고(R-7 병합), 입력창을 비우고, 보내는 상태를 풀고, `done`과 같이 대화 목록·할 일 영역·승인·다가오는 알림을 다시 읽는다.
5. 65초까지 조건이 맞지 않으면 `#notice`에 `LLM_UNAVAILABLE` 문구, 입력창 문장 그대로, 보내는 상태를 풀고 아바타 `idle`. 서버는 실패하면 아무것도 저장하지 않으므로(6.4) 이 경우 다시 보내도 중복이 생기지 않는다.
6. 확인 중 읽기가 401이면 기존대로 사용자 ID 입력으로 간다. 그 밖의 읽기 실패는 다음 회차에 다시 읽는다.
7. 확인 중 사용자를 바꾸면 확인을 그만둔다(`generation`).

65초는 KAN-46 6.6의 `LLM_TIMEOUT_SECONDS` 기본 60초에 저장 여유 5초를 더한 값이다. 화면은 이 값을 서버에서 받지 않는다. 서버 기본값이 바뀌면 같이 고쳐야 한다(20.2).

### 5.7 409와 보내기 잠금

- 보내는 동안(스트림 중, 확인 중) 보내기 버튼 `disabled`, Enter 보내기 막음, 입력창 `readOnly`(기존 `AC6-4`). 칩도 숨긴다.
- 같은 사용자가 다른 탭에서 보내는 중이면 서버가 409를 준다(5.5). 화면은 문구만 보이고 다시 시도하지 않는다.
- 승인 결정 버튼은 기존대로 눌리고, 서버가 409를 주면 KAN-42 5.6대로 문구만 보인다.

## 6. 해볼 만한 일 (KAN-47, S19)

### 6.1 언제 보이나

빈 대화 화면 `#chat-empty`가 보일 때 그 안에 보인다. `#chat-empty`는 아래가 모두 참일 때 보인다.

- 사용자 ID가 있다.
- 대화가 하나도 없거나(대화 목록 첫 응답을 받은 뒤), 열린 대화의 메시지 목록 응답을 받았고 메시지가 0개다.
- 보내는 중(스트림, 끊김 확인)이 아니다.

`#chat-empty` 내용: 인사 `h2` "무엇을 도와드릴까요?", 그 아래 `div#idea-chips`(`role="group"`, `aria-label="해볼 만한 일"`)에 `button.idea-chip` 3개(`data-idea-id`, 글자는 `title`).

### 6.2 읽기와 그리기

- `#chat-empty`가 보이게 될 때마다 `GET v1/ideas`를 읽는다(W-11). 순번 `ideaSeq`로 마지막 요청의 응답만 쓴다(경합 가).
- 응답을 **그릴 때** 위 조건을 다시 본다. 그새 메시지가 생겼거나 다른 대화로 옮겼으면 그리지 않는다(경합 라).
- 실패(어떤 오류든)하면 칩 묶음을 숨기고 오류 문구는 보이지 않는다(W-11). 인사는 남는다. 401만 기존대로 사용자 ID 입력으로 간다.
- 항목이 3개가 아니어도 받은 만큼 그린다(서버는 늘 3개, KAN-47 8.1).

### 6.3 누르기와 키보드

- 칩을 누르면(클릭, Enter, Space) 입력창 값을 그 항목의 `prompt`로 **바꾸고**(이미 쓰던 글이 있어도 바꿈), 글자 수 표시를 고치고, 입력창에 초점을 두고 커서를 끝에 둔다. **보내지 않는다**(`AC19-3`).
- 칩은 Tab 정지점이다. 좁은 화면에서는 줄을 바꿔 각 `--tap-min` 높이.
- 보낸 뒤 메시지가 생기면 `#chat-empty`가 숨는다.

## 7. 리마인더 표시 (KAN-49, S21)

### 7.1 시각 형식

- `formatReminderTime(remind_at)`: 한국 시간 `M월 D일 HH:mm`(예: `12월 15일 09:00`). 0을 앞에 채우지 않는 월·일, 24시간제 시·분. 연도는 보이지 않는다(알림은 가까운 미래·과거라서, W-13).
- `remind_at`은 UTC `Z` 문자열이다. 기존 `formatKst`처럼 `Intl.DateTimeFormat`에 `timeZone: "Asia/Seoul"`로 바꾼다.

### 7.2 할 일 줄 (`AC21-1`·`AC21-8`)

`reminder_state`별(할 일 탭이나 할 일 상태와 상관없이, 고치는 중인 줄은 빼고):

| `reminder_state` | 보이는 것 | "끄기" 버튼 |
| --- | --- | --- |
| `SCHEDULED` | `span.reminder` "알림 {M월 D일 HH:mm}" | 있음: `button[data-action=clear-reminder]` 글자 "끄기", `aria-label` "{제목} 알림 끄기" |
| `SENT` | `span.reminder` "알림 보냄 {M월 D일 HH:mm}" | 없음 |
| `MISSED` | `span.reminder` "알림 놓침 {M월 D일 HH:mm}" | 없음 |
| `CANCELLED`, `null` | 없음 | 없음 |

- 고치는 중인 줄(고치기 칸이 열린 줄)에는 알림 표시가 없다. 화면에서 시각을 정하지 않는다(Q-29).
- "끄기"는 확인 없이 바로 `PATCH v1/todos/{id}` `{"remind_at": null}`(W-14). 기존 `runTodoAction` 방식(KAN-25 2.2 `todoBusy`처럼 할 일 영역의 모든 `button[data-action]`과 탭 잠금, 끝나면 다시 읽기)을 따른다.
- 끄기 성공: 할 일 목록(지금 탭), 오늘 요약, 다가오는 알림을 다시 읽는다. 실패: `TODO_NOT_FOUND`면 기존 404 처리 + 다가오는 알림, 그 밖은 `#todo-notice`에 문구.

### 7.3 알림과 기록 보기의 알림 칸 (`#reminder-section`)

다가오는 알림(`#upcoming-reminders`, 제목 "다가오는 알림"):

- `GET v1/reminders` `upcoming[]` 순서 그대로. 줄 `li.reminder-row[data-todo-id]`: `.reminder-title`(할 일 제목), `.reminder-time`(`M월 D일 HH:mm`), 버튼 "끄기"(`aria-label` "{제목} 알림 끄기").
- 비면 `[data-testid=reminders-empty]` "다가오는 알림이 없어요".
- 끄기: 7.2와 같은 요청. 성공하면 다가오는 알림, 할 일 목록, 오늘 요약을 다시 읽는다. 실패하면 `#reminder-notice`에 문구(`TODO_NOT_FOUND`면 다가오는 알림을 다시 읽음).

최근 알림(`#recent-reminders`, 제목 "최근 알림", W-17):

- `fired[]`(서버 기준 지난 24시간, 최대 20개, 새것이 위)를 화면이 모아 둔 목록. 줄 `li.reminder-row.fired[data-todo-id]`: 제목, 시각(`fired_at`, 없으면 `remind_at`), 상태 글자 `.reminder-state`.
- 화면은 새 알림을 목록 위에 붙이고 최대 20개만 두며, 시간이 지났다고 줄을 빼지 않는다(서버의 24시간 창은 서버가 보내는 것에만 적용된다).

| 서버 값 | 상태 글자 |
| --- | --- |
| `state=SENT`, `late=false` | 보냄 |
| `state=SENT`, `late=true` | 늦은 알림 (W-25) |
| `state=MISSED` | 놓침 |

- 새 알림(7.4)인 줄은 `.is-new` 클래스(`success-bg`)와 글자 "새 알림"(`.reminder-new`)을 단다. 색만으로 알리지 않는다.
- 비면 `[data-testid=recent-reminders-empty]` "지난 하루 동안 보낸 알림이 없어요".

`#reminder-notice`: 다가오는 알림 읽기 실패 문구. 폴링 실패는 조용히 넘기고 다음 회차에 다시 읽는다(문구를 띄우지 않음, 10초마다 깜빡이지 않게).

### 7.4 폴링과 새 알림 (`AC21-8`, POL-54 "30초 안")

- 간격 `REMINDER_POLL_MS = 10000`(10초, SQ-3). `setInterval`이 아니라 응답을 받은 뒤 다음 `setTimeout`을 건다(요청이 겹치지 않음).
- 사용자 ID가 정해진 뒤 시작하고, 사용자를 바꾸면 멈췄다가 새 사용자로 다시 시작한다.
- 브라우저 탭이 숨으면(`document.visibilityState === "hidden"`) 멈추고, 다시 보이면 바로 한 번 읽고 이어 간다(W-15).
- 첫 읽기는 `since` 없이 보내고, 이때 온 `fired`는 "새 알림"으로 치지 않는다(처음 연 화면에 지난 알림이 모두 새것으로 뜨지 않게). 다가오는 알림과 최근 알림은 그린다.
- 다음부터 `since` = 앞서 받아들인 응답의 `now`에서 60초를 뺀 값(G2 검토: 확인 작업이 `fired_at`을 정한 뒤 커밋하기 전에 폴링이 끼어도 놓치지 않게). 이미 본 알림은 `todo_id`와 `fired_at`으로 걸러 "새 알림"으로 두 번 세지 않는다. 순번 `reminderSeq`로 늦게 온 응답을 버린다(경합 가). 버린 응답의 `now`는 쓰지 않는다.
- 응답의 `fired[]` 중 화면이 아직 모르는 것(`todo_id`와 `fired_at`으로 구분)이 **새 알림**이다. 새 알림이 하나라도 있으면:
  1. 최근 알림 목록 위에 붙이고 `.is-new`를 단다.
  2. 지금 보기가 "알림과 기록"이 아니면 `#records-badge` 수를 늘린다.
  3. 대화 목록을 다시 읽는다(알림이 대화를 맨 위로 올리거나 새 대화를 만듦, KAN-47 W-16). 대화 목록 읽기에 순번 `conversationSeq`를 더한다(지금은 없음).
  4. 열린 대화가 어느 새 알림의 `conversation_id`면 그 메시지 목록을 다시 읽는다. 보내는 중이면 미뤄 두고 보내기가 끝난 뒤 한 번 읽는다(경합 나·라).
  5. 할 일 영역(목록·요약)을 다시 읽는다. 할 일 줄을 고치는 중이거나 할 일 동작이 진행 중이면 다시 그리지 않고 "다시 읽어야 함"만 표시했다가, 고치기가 끝나면 읽는다(경합 다). 할 일 동작이 끝나면(성공·실패 모두) 고치는 줄이 없을 때 바로 읽는다. 이 다시 읽기로 그 줄 "끄기"가 없어지면 초점은 그 줄 "고치기"로, 줄도 없으면 3.8 "지운 뒤" 규칙으로 간다(Review 정리 R-1, 리드 결정).
- 배지는 "알림과 기록" 보기에 들어가면 0이 된다. `.is-new` 강조는 그 보기를 **떠날 때** 지운다(들어가서 본 뒤 떠나면 새것이 아님, W-16).
- 30초 계산: 서버 확인 작업 15초 + 폴링 10초 + 그리기 여유 = 25초 안. 브라우저 탭이 숨은 동안은 멈추므로, 다시 보인 뒤 바로 읽는다.

### 7.5 대화의 알림 메시지 모양

- 리마인더 메시지는 `role=notice`, `ai_generated=false`인 서비스 알림이다(KAN-47 8.1). 기존 `.message.notice`(`data-role=notice`, 앞에 "알림") 모양을 그대로 쓰고 새 칸이나 새 클래스가 없다.
- 띠 모양: 가운데 정렬, `band-bg`/`band-text`, `--radius-pill`, AI 배지 없음.
- 글자는 서버가 준 그대로("알림: {제목}", "늦은 알림: {제목} (M월 D일 HH:MM 알림)"). 화면이 다시 만들지 않는다.

## 8. 연습 모드 표시 (KAN-46, S18)

- 페이지를 열면 사용자 ID와 상관없이 **한 번** `fetch("health")`를 보낸다(W-18). `/v1`이 아니고 사용자 정보가 없는 요청이라 "ID 전에는 `/v1` 요청 없음"(`AC6-1`)을 어기지 않는다. `X-User-Id`를 붙이지 않는다.
- 응답이 200이고 `llm_mode === "practice"`면 `#practice-badge`를 보인다. 그 밖(`"real"`, 다른 값, 실패, JSON 아님)이면 숨긴다.
- 글자 "연습 모드", `title` "실제 모델이 아닌 정해진 답으로 돌아요". 모양 `info-bg`/`info-text`, `--radius-pill`, `--text-xs`.
- 상단 바에 있으므로 모든 보기에서 보인다(`AC20-6`). 사용자를 바꿔도 다시 읽지 않는다.
- 화면 어디에도 모델 이름을 넣지 않는다. `/health`도 모델 이름을 주지 않는다(KAN-46).

## 9. 표시 규칙과 적용 상태 (I-23)

| 표시 | 보이는 조건 | 안 보이는 조건 |
| --- | --- | --- |
| `#ai-notice` | 늘(사용자 ID 전에도 상단 바에) | 없음 |
| `#practice-badge` | `/health`가 `llm_mode=practice`를 줌 | 그 밖 전부 |
| 아바타 `idle`이 아닌 상태 | 보내는 중이고 마지막 `status`가 그 `phase`, 또는 끊김 확인 중(`checking`) | 보내지 않을 때 |
| 초안 말풍선 | 보내는 중이고 열린 대화가 보낸 대화 | 끝났거나, 다른 대화가 열림, 끊김 확인 중 |
| `#typing` | 보내는 중(스트림, 끊김 확인) | 그 밖 |
| `#chat-empty` | 6.1의 세 조건 | 그 밖 |
| 칩 | `#chat-empty`가 보이고 `GET v1/ideas`가 성공 | 실패, 아직 응답 없음 |
| 할 일 줄 알림 표시 | 7.2 표(모든 할 일 탭, 할 일 상태와 무관) | 고치는 중인 줄, `CANCELLED`·`null` |
| 할 일 줄 "끄기" | `reminder_state=SCHEDULED`이고 고치는 중이 아님 | 그 밖 |
| 다가오는 알림 줄 | `upcoming[]`에 있음 | 없음 |
| `#records-badge` | 아직 보지 않은 새 알림이 1개 이상이고 지금 보기가 "알림과 기록"이 아님 | 0개, 또는 그 보기에 있음 |
| `.is-new` | 새 알림이고 그 뒤 "알림과 기록" 보기를 떠난 적이 없음 | 떠난 뒤 |
| 좁은 화면 대화 목록 | 폭 720px 이하이고 서랍을 엶 | 닫힘 |
| `#toggle-conversations` | 폭 720px 이하 | 넓은 화면 |
| `#skip-to-input` | 초점을 받음 | 그 밖(화면 밖에 둠, `hidden` 아님) |
| 승인 영역 | KAN-42 5.6 그대로(결정 전 요청이나 오류 문구가 있을 때) | 그 밖 |

## 10. 다시 읽는 목록과 경합 (I-30)

### 10.1 상태를 바꾸는 동작 → 다시 읽는 목록

| 동작 | 다시 읽는 것 |
| --- | --- |
| 보내기 `done`, 끊김 뒤 저장 확인 | 대화 목록, 할 일 목록(지금 탭)과 오늘 요약, 승인 목록, 다가오는 알림 (W-7: `todos_changed`·`approvals_created`와 상관없이 늘) |
| 보내기 `error`, 스트림 전 오류(404 빼고), 끊김 뒤 실패 | 없음 |
| 보내기 404 | 대화 목록(기존) |
| 새 대화 만들기 | 대화 목록(기존), 해볼 만한 일(빈 대화가 열림) |
| 대화 고르기 | 그 메시지 목록(기존), 비었으면 해볼 만한 일 |
| 할 일 고치기·지우기·완료(화면) | 기존(할 일 목록, 오늘 요약) + 다가오는 알림 |
| 알림 끄기 성공(할 일 줄이나 다가오는 알림) | 할 일 목록, 오늘 요약, 다가오는 알림 |
| 알림 끄기 404 | 할 일 목록, 오늘 요약, 다가오는 알림 |
| 승인 결정 성공 | 기존(승인 목록, 할 일 영역) + 다가오는 알림 |
| 폴링 응답에 새 알림 | 대화 목록, (열린 대화가 그 알림의 대화면) 메시지 목록, 할 일 영역 (7.4) |
| "알림과 기록" 보기에 들어감 | 활동 기록(처음부터) |
| 사용자 바꾸기 | 전부 처음부터(기존) + 폴링 다시 시작, 대화 보기로 |
| 브라우저 탭이 다시 보임 | 리마인더 폴링 한 번 |

### 10.2 경합 꼴과 기대 동작

| 꼴 | 해당 | 기대 동작 | 테스트 |
| --- | --- | --- | --- |
| (가) 같은 목록 요청 둘의 응답 역순 | 다가오는 알림·폴링(`reminderSeq`), 해볼 만한 일(`ideaSeq`), 대화 목록(`conversationSeq`, 새로 더함), 기존 할 일·요약·승인·활동 기록 | 마지막에 보낸 요청의 응답만 그린다. 버린 폴링 응답의 `now`는 `since`에 쓰지 않는다. 대화 목록은 처음부터 새로 읽기가 늘 이긴다: "더 보기" 응답은 보낸 뒤 새로 읽기가 시작됐으면 버리고, "더 보기"는 새로 읽기 응답을 버리게 하지 않는다(더 보기 순번 `conversationMoreSeq`를 따로 둠, 6b-1 Review R-3) | `test_kan48_races.py::test_race_a_reminder_poll_out_of_order`, `test_race_a_fresh_conversation_list_wins_over_more` |
| (나) 먼저 붙인 항목을 늦게 온 전체 목록이 덮음 | 폴링이 메시지 목록을 다시 읽는 중에 `done`이 두 메시지를 붙임 | 기존 R-7 병합(서버 목록 뒤에 서버 목록에 없는 로컬 메시지를 붙임)으로 붙인 메시지가 남는다. KAN-47 8.3의 "버리고 한 번 더 읽기"와 결과가 같으므로 새 장치를 두지 않는다 | `test_race_b_late_list_keeps_streamed_answer` |
| (다) 편집 중 갱신 | 할 일 줄을 고치는 중에 새 알림이 할 일 영역 다시 읽기를 부름 | 다시 그리지 않고 입력값을 지킨다(POL-28). 고치기를 저장하거나 그만두면 그때 읽는다 | `test_race_c_edit_survives_reminder_poll` |
| (라) 대화·보기 전환 직후 | 폴링 응답, 해볼 만한 일 응답, `done`이 대화를 바꾼 뒤 도착 | 열린 대화 비교는 **그릴 때** 한다. 해볼 만한 일은 그때 그 대화가 여전히 비어 있을 때만 그린다. `done`은 보낸 대화가 열려 있을 때만 메시지를 붙인다(다시 읽기는 늘) | `test_race_d_ideas_after_switch_not_drawn`, `test_race_d_done_after_switch_not_appended` |

## 11. 화면 문구 (`messages.js`에 더하는 것)

| 상수(예시 이름) | 글자 |
| --- | --- |
| `VIEW_LABELS` | 대화 / 할 일 / 알림과 기록 |
| `AVATAR_LABELS` | `idle` 준비됐어요, `thinking` 생각하는 중, `reading` 할 일 보는 중, `writing` 할 일 바꾸는 중, `approval` 승인 요청 만드는 중, `answering` 답 쓰는 중, `checking` 답을 확인하는 중 |
| `PRACTICE_LABEL` / `PRACTICE_TITLE` | 연습 모드 / 실제 모델이 아닌 정해진 답으로 돌아요 |
| `IDEAS_GREETING` / `IDEAS_GROUP_LABEL` | 무엇을 도와드릴까요? / 해볼 만한 일 |
| `REMINDER_STATE_LABELS` | 할 일 줄: 알림 / 알림 보냄 / 알림 놓침. 최근 알림: 보냄 / 늦은 알림 / 놓침 |
| `REMINDER_TEXTS` | 끄기, "{제목} 알림 끄기", 다가오는 알림, 최근 알림, 다가오는 알림이 없어요, 지난 하루 동안 보낸 알림이 없어요, 새 알림, 새 알림 {n}개 |
| 그 밖 화면 글자(HTML에 그대로) | 보기, 입력창으로 건너뛰기, 대화 목록(서랍 버튼), 알림, 활동 기록 |
| `GUIDE_SECTIONS` 한 줄 추가(6b, W-26) | 할 일에 알림 시각을 정하면 그 시각에 대화로 알려 줘요. |

- 새 버튼 이름에 "보내기"나 "시작하기"를 넣지 않는다. 기존 화면 테스트가 정확하지 않은 이름 찾기(`get_by_role("button", name="보내기")`)를 쓴다.
- 오류 문구는 새로 없다(2.2-6).

## 12. 선택자 목록 (화면 테스트용, I-6)

### 12.1 그대로 두는 것

| 선택자 | 무엇 |
| --- | --- |
| `header.topbar`, `[data-testid=ai-notice]`, `#user-id-label`, `#change-user`, `#open-guide` | 상단 바 |
| `#user-dialog`, `[data-testid=ai-notice-intro]`, `#open-guide-from-intro`, `#user-id-input`, `#user-id-error` | 사용자 ID 대화 상자 |
| `#guide-dialog`, `#guide-dialog section`(6b부터 글자 한 줄이 더해짐, 섹션 수 5개 그대로), 버튼 "이용 안내 닫기" | 이용 안내 |
| `#new-conversation`, `#conversation-list li.conversation`, `#more-conversations` | 대화 목록 |
| `#chat-title`, `#message-list li.message`(`.user`·`.assistant`·`.notice`, `data-role`), `.message-text`, `.message.assistant [data-testid=ai-badge]` | 메시지 |
| `#notice`(`role=alert`), `#typing`, `#composer`, `#message-input`, `#char-count`, `#send-button` | 입력 |
| `#todo-summary`, `.tabs [role=tab]`(4개, `data-status`), `#todo-notice`, `#todo-list li.todo`, `#todo-empty`, 할 일 줄 버튼 | 할 일 |
| `#approval-area`, `li.approval-row`, `[data-choice=ONCE\|CONVERSATION\|DENY]`, `#approval-notice` | 승인 영역 |
| `#activity-list li.activity-row`, `.activity-what`, `.activity-detail`, `#activity-more`, `[data-testid=activity-empty]`, `#activity-notice` | 활동 기록(자리만 보기 안으로) |

### 12.2 없어지는 것

| 선택자 | 대신 |
| --- | --- |
| `#open-activity` | `#tab-records` |
| `#activity-dialog`, 버튼 "활동 기록 닫기"(`#close-activity`) | `#activity-section`, 다른 보기 탭을 누르면 떠남 |

### 12.3 새로 생기는 것

| 선택자 | 무엇 | PR |
| --- | --- | --- |
| `#avatar`(`data-state`), `#avatar .orb`, `.orb-ring`, `.orb-dots`, `.orb-halo` | 아바타 | 5b(정지), 6a(상태) |
| `#avatar-status`(`role=status`) | 상태 글자 | 5b(글자 "준비됐어요"), 6a |
| `#practice-badge`, `[data-testid=practice-badge]` | 연습 모드 | 5c |
| `#skip-to-input` | 건너뛰기 링크 | 5c |
| `nav#view-nav`, `#tab-chat`, `#tab-todos`, `#tab-records`(`role=tab`, `data-view`, `aria-selected`) | 보기 탭 | 5c |
| `#records-badge`, `[data-testid=records-badge]` | 새 알림 배지 | 5c(자리), 6b(숫자) |
| `#view-chat`, `#view-todos`, `#view-records`(`role=tabpanel`) | 보기 | 5c |
| `#conversation-rail`, `#toggle-conversations`(`aria-expanded`) | 대화 목록 칸, 좁은 화면 서랍 버튼 | 5c |
| `#activity-section` | 활동 기록 칸 | 5c |
| `#stream-list`, `li.draft.draft-user`, `li.draft.draft-assistant` | 스트리밍 초안 | 6a |
| `#chat-empty`, `#idea-chips`, `button.idea-chip[data-idea-id]` | 빈 대화, 해볼 만한 일 | 6b |
| `li.todo .reminder`, `li.todo [data-action=clear-reminder]` | 할 일 줄 알림 | 6b |
| `#reminder-section`, `#upcoming-reminders li.reminder-row[data-todo-id]`, `.reminder-title`, `.reminder-time`, 버튼 "끄기" | 다가오는 알림 | 6b |
| `[data-testid=reminders-empty]`, `[data-testid=recent-reminders-empty]` | 빈 알림 목록 | 6b |
| `#recent-reminders li.reminder-row.fired`, `.reminder-state`, `.is-new`, `.reminder-new` | 최근 알림, 새 알림 강조 | 6b |
| `#reminder-notice` | 알림 칸 오류 | 6b |

## 13. 외부 의존성, 저장소, 시계, 환경 변수

- 새 외부 의존성 없음(라이브러리, 글꼴, 그림, CDN 모두 없음). 서버 쪽 바뀜 없음(`mount.py`, CSP 그대로).
- 브라우저 저장소: 기존 `localStorage` `aibo.userId` 하나. 새로 저장하는 것 없음(배지 수, 본 알림 목록은 메모리에만 두고 새로 고침하면 사라짐, W-16).
- 시계: 화면은 시각 계산에 브라우저 시계를 쓰지 않는다. 폴링의 `since`는 서버가 준 `now`다. 시각 표시는 서버 값을 한국 시간으로 바꾸기만 한다.
- 환경 변수 없음.

## 14. AC → 테스트 매핑

모두 `tests/ui/`(표시 `ui`, CI 작업 `ui`)이고 로컬 테스트는 따로 적었다. 준비는 기존 `live_server` 고정 장치(`.url`, `.app`, `.fake_llm`, `.clock`)와 Playwright `page.route`, `page.clock`, `page.emulate_media`를 쓴다.

| AC / 항목 | 준비 | 실행 | 기대 | 테스트 |
| --- | --- | --- | --- | --- |
| `AC20-1` | 사용자 ID 넣음 | 화면 열기 | 대화 보기가 고른 탭, 상단 바에 `#avatar`와 `#avatar-status`, 대화 목록 보임, 탭 3개 이름 | `test_ac20_design.py::test_ac20_1_chat_view_first` |
| `AC20-1` | 폭 390px | 화면 열기, 서랍 버튼 | 대화 목록 숨김, `#toggle-conversations` 누르면 보임, 대화 고르면 닫힘 | `::test_ac20_1_rail_collapses_on_narrow` |
| `AC20-2` | 기존 | 기존 화면 테스트 전체 | 모두 통과(14.1의 준비 바뀜 반영) | 기존 22개 파일 |
| `AC20-3` | 가짜 SSE 몸통(`route.fulfill`)에 `thinking`·`reading`·`answering` | 보내기 | `MutationObserver`로 모은 `data-state` 순서가 받은 `phase` 순서, 상태 글자도 같은 순서 | `::test_ac20_3_avatar_follows_status` |
| `AC20-3` | `emulate_media(reduced_motion="reduce")` | 상태 여러 개 | 아바타 요소들의 계산된 `animation-name`이 `none`, 상태마다 `data-state`와 글자는 바뀜 | `::test_ac20_3_reduced_motion_no_animation` |
| `AC20-4` | 모든 요청 기록 | 화면 열고 보기 셋 돌기, 보내기 | 요청 URL이 모두 같은 출처 | `::test_ac20_4_no_external_requests` |
| `AC20-4` | 정적 파일 | 읽기 | 파일 목록이 2.1 표 안이고, 2.1 "들어오는 PR" 칸으로 그 PR까지 들어올 파일은 모두 있음(6b 뒤에는 2.1 표와 같음, Review 정리 R-4), 하위 폴더 없음, `@font-face` 없음, `<img` 없음, `url(`은 `url(#`만 | `tests/api/test_web_static.py::test_static_assets_are_listed_own_files`(로컬, 2.1 표 안), QA `tests/acceptance/test_qa_ac20_5b_design_tokens.py::test_ac20_4_static_files_follow_spec_2_1_table`(로컬, 그 PR까지 모두 있음) |
| `AC20-5` | 폭 390px | 보내기, 보기 셋, 승인 결정, 알림 끄기, 할 일 고치기 | 모두 됨, 가로 스크롤 없음(`scrollWidth <= clientWidth`) | `::test_ac20_5_narrow_everything_works` |
| `AC20-5` | 토큰 파일 | 읽기 | 3.3 표의 글자/바탕 짝 대비 4.5 이상, 구성 요소 짝 3.0 이상, `styles.css`에 `#` 색 값 없음 | `tests/unit/test_design_tokens.py`(로컬) |
| `AC20-5` | 키보드만 | Tab·화살표·Enter로 보내기, 보기 바꾸기, 승인, 알림 끄기 | 모두 됨, 각 정지점에서 `outline-style`이 `solid` | `::test_ac20_5_keyboard_only` |
| `AC20-6` | 연습 모드 서버, 비서 답 하나 | 보기 셋 차례로 | 각 보기에서 `[data-testid=ai-notice]`, `[data-testid=practice-badge]` 보임, 대화 보기에서 `ai-badge` 보임 | `::test_ac20_6_notices_in_every_view` |
| `AC18-3` | 연습 모드 서버 | 화면 열기 | "연습 모드" 보임 | `test_ac18_practice_badge.py::test_ac18_3_badge_in_practice` |
| `AC18-3` | `health`를 `{"status":"ok","llm_mode":"real"}`로 `route.fulfill` | 화면 열기 | 표시 숨김 | `::test_ac18_3_badge_hidden_in_real` |
| `AC18-3` | `health` 실패(500) | 화면 열기 | 표시 숨김, 다른 기능 정상 | `::test_ac18_3_badge_hidden_on_failure` |
| `AC18-3` | 서버 설정 | 화면 열고 보내기 | 화면 글자에 서버 설정의 모델 값(테스트가 설정에서 읽음, 글자로 적지 않음)이 없음 | `::test_ac18_3_no_model_name_on_screen` |
| `AC18-3`·`AC6-1` | 새 브라우저 | 화면 열기 | `health` 요청은 있고 ID 전 `/v1` 요청은 없음 | `::test_health_before_id_is_not_v1` |
| `AC19-3` | 빈 대화 | 열기 | 칩 3개, 글자는 서버 `title` | `test_ac19_ideas_screen.py::test_ac19_3_three_chips_on_empty` |
| `AC19-3` | 빈 대화, 요청 기록 | 칩 누르기 | 입력창 = `prompt`, 초점 입력창, `…/messages/stream` 요청 0개 | `::test_ac19_3_tap_fills_without_sending` |
| `AC19-3` | 빈 대화 | Tab으로 칩, Enter | 입력창 채움, 보내지 않음 | `::test_ac19_3_keyboard_fills` |
| `AC19-3` | 메시지 있는 대화 | 열기, 보낸 뒤 | 칩 없음 | `::test_ac19_3_hidden_when_messages` |
| `AC19-3` | `v1/ideas` 500 | 빈 대화 열기 | 인사 보임, 칩 없음, 오류 문구 없음 | `::test_ac19_3_failure_hides_chips` |
| `AC21-1` | 알림 시각 정한 할 일(API) | 할 일 보기 | 줄에 "알림 {M월 D일 HH:mm}"(한국 시간) | `test_ac21_reminder_screen.py::test_ac21_1_todo_row_time` |
| `AC21-1` | 같음 | 알림과 기록 보기 | 다가오는 알림에 제목과 시각 | `::test_ac21_1_upcoming_time` |
| `AC21-8` | 같음 | 할 일 줄 "끄기" | 줄의 알림 표시 사라짐, 다가오는 알림에서 빠짐 | `::test_ac21_8_clear_from_todo_row` |
| `AC21-8` | 같음 | 다가오는 알림 "끄기" | 그 줄 빠짐, 할 일 줄 표시 사라짐, 초점이 다음 줄이나 제목 | `::test_ac21_8_clear_from_upcoming` |
| `AC21-8` | `SENT`·`MISSED` 할 일 | 할 일 보기 | 상태 글자 있고 "끄기" 없음 | `::test_ac21_8_sent_missed_rows` |
| `AC21-8` | 화면 열어 둠, 알림 시각을 가까이 정하고 서버 시계(`live_server.clock`)를 그 뒤로 옮기고 `container.reminders.run_due()`를 테스트가 직접 부름(pytest에서는 확인 작업이 꺼져 있음, `REMINDER_CHECK_INTERVAL_SECONDS=0`) | 기다림(실제 시간) | 30초 안에 열린 대화에 "알림: {제목}", 최근 알림에 `.is-new`, 다른 보기에 있으면 배지 1 | `::test_ac21_8_new_reminder_within_30s` |
| `AC21-8` | 늦은 알림(`late=true`)을 `route.fulfill` | 알림과 기록 보기 | "늦은 알림" | `::test_ac21_8_late_label` |
| `AC21-8` | 새 알림 둘 | 보기에 들어갔다 나옴 | 들어가면 배지 0, 나오면 `.is-new` 없음 | `::test_ac21_8_badge_and_highlight_lifecycle` |
| `AC22-4` | 가짜 SSE: `status`, `text` "반쯤", `error` `LLM_UNAVAILABLE` | 보내기 | 초안 사라짐, `#notice` 문구, 입력창 문장 그대로, `.message` 개수 그대로 | `test_ac22_stream_screen.py::test_ac22_4_error_clears_draft_keeps_input` |
| `AC22-5` | `route.fetch()`로 실제 응답을 받고 앞 일부만 `route.fulfill` | 보내기 | 초안 사라짐, 아바타 `checking`, 이어서 저장된 답(AI 배지)이 보임, 입력창 비움 | `::test_ac22_5_disconnect_rereads_saved_answer` |
| `AC22-5` | 끊긴 몸통, `GET …/messages`는 늘 이전 목록, `page.clock`으로 시간 넘김 | 65초 넘김 | `LLM_UNAVAILABLE` 문구, 입력창 그대로, 보내기 다시 됨 | `::test_ac22_5_disconnect_without_answer` |
| `AC22-5` | 끊긴 뒤 확인 중 | 보내기 시도 | 보내기 버튼 잠김 | `::test_ac22_5_locked_while_checking` |
| `AC22-6` | 실제 서버(연습 모드) | 보내기 | 아바타가 `idle`이 아닌 상태를 거침, 끝나면 `.message.assistant`에 AI 배지, 초안 없음 | `::test_ac22_6_status_then_saved_answer` |
| `AC22-6` | 가짜 SSE: `text` "임시", `done` 내용 "저장본" | 보내기 | 보이는 답은 "저장본" | `::test_ac22_6_done_replaces_streamed_text` |
| `AC22-6` | 가짜 SSE: `text` "확인해 볼게요", `status` `writing`, `text` "끝" | 보내기, `done` 전 멈춤 | 초안 글자는 "끝"만 | `::test_status_clears_draft_text` |
| `AC22-3`(화면) | 스트림 경로를 409로 `route.fulfill` | 보내기 | `SEND_IN_PROGRESS` 문구, 입력창 그대로 | `::test_pre_stream_409_text` |
| `AC6-4` | 몸통을 붙잡아 둠 | 보내기 | 보내기 버튼 잠김, 입력창 읽기 전용, "답하는 중…" | `::test_ac6_4_locked_while_streaming` |
| 5.3 읽기 규칙 | 가짜 SSE: keepalive, `\r\n` 줄끝, 같은 `seq` 두 번, 모르는 이벤트, 한글을 바이트 중간에서 자름 | 보내기 | 저장본 하나만 보이고 깨진 글자 없음 | `::test_parser_rules` |
| 10.2 (가)부터 (라)까지 | 10.2 표 | 10.2 표 | 10.2 표 | `tests/ui/test_kan48_races.py` |
| W-22 | 보내는 중 다른 대화로 | 돌아옴 | 초안은 보낸 대화에만 | `test_kan48_races.py::test_drafts_stay_with_their_conversation` |

### 14.1 기존 테스트 영향 (I-28)

| PR | 파일 | 바뀜 | 내용 |
| --- | --- | --- | --- |
| 5a | 전체 | 없음 | 동작이 같아야 한다. 전체 통과가 5a의 완료 조건 |
| 5b | 전체 | 없음 | 모양만 바뀜. 선택자와 배치 구조는 그대로 |
| 5c | `tests/ui/ac6_helpers.py` | 도우미 추가 | `show_view(page, name)`: 탭 이름으로 보기를 고름(SQ-9) |
| 5c | `test_ac6_3_todo_refresh.py`, `test_ac9_todo_edit_delete.py`, `test_ac13_screen.py`, `test_kan25_polish.py`, `test_kan28_screen.py`, `test_kan39_todo_race.py`, `test_todo_edit_delete_behaviour.py`, `test_spec_behaviour.py` | 준비만 바뀜 | 할 일을 누르거나 보이는지 보기 전에 `show_view(page, "할 일")`. 개수만 세는 기대(`to_have_count`, `to_have_text`)는 숨은 보기에서도 그대로 통과하므로 바꾸지 않는다 |
| 5c | `test_ac15_activity_view.py`, `test_qa_ac15_activity.py`, `kan42_helpers.py`, `qa_kan42_helpers.py` | 준비만 바뀜 | 여는 도우미는 `#tab-records` 누르기, 닫는 도우미는 `#tab-chat` 누르기. `activity_dialog()`·`activity_rows()`는 `#activity-section` 기준 |
| 5c | `test_ac14_ai_notice.py::test_ac14_2_*`, `test_qa_ac14_notice.py::test_ac14_2_notice_stays_in_every_view` | 준비만 바뀜 | "모든 보기"를 보기 탭 셋으로 돎 |
| 5c | `test_ac14_ai_notice.py`의 "이용 안내를 열면 활동 기록 대화 상자는 숨음(한 번에 하나만)" 기대(`to_be_hidden`) | 기대 바뀜 | 활동 기록 대화 상자가 없으므로 그 줄을 지운다. 이용 안내가 열린 동안 상단 바 고지가 가려지지 않는 기대는 남는다 |
| 5c | `test_smoke.py::test_narrow_screen_stacks_panels` | 기대 바뀜 | 600px에서 "대화 목록" 칸이 접혀 있어 위치 비교(`chat.y > conversations.y`)를 할 수 없다. 접혀 있음과 `#toggle-conversations`로 열림을 본다 |
| 6a | `test_spec_behaviour.py`의 보내기 네트워크 오류(`route.abort`)와 보내기 404, `test_internal_error_shows_policy_text_and_keeps_input` | 준비만 바뀜 | 보내기를 가로채는 `page.route` 패턴 `**/v1/conversations/*/messages`를 `**/v1/conversations/*/messages/stream`으로. 대화를 고를 때의 메시지 목록 404(`{gone_id}/messages`)는 그대로. `test_internal_error_…`는 실패를 넣는 `monkeypatch` 자리를 `chat.send`에서 `chat.run`으로(스트림 경로의 작업이 `run`을 부름). 기대(정책 문구, 입력창 그대로)는 같고, 화면은 HTTP 500 대신 `error` 이벤트 `INTERNAL_ERROR`를 받는다 |
| 6a | `fake_llm`으로 답을 정하는 보내기 테스트 전부 | 없음 | 스트림 경로도 같은 가짜 LLM을 쓴다(KAN-46). 기대(두 메시지가 붙음, 입력창 비움)는 같다 |
| 6b | `test_qa_ac15_activity.py:251`, `test_qa_ac16_approval.py:316` | 준비만 바뀜 | `expect_response`의 조건이 사용자 헤더만 보면 10초 폴링 응답이 걸릴 수 있다. 조건에 URL 경로를 더한다 |
| 6b | `tests/unit/test_guide_numbers.py` | 없음 | 더하는 안내 줄에 숫자가 없다 |
| 6b | `test_web_static.py::test_screen_texts_match_policy_table` | 없음 | 오류 문구 그대로 |

## 15. 로그

- 화면 쪽 로그 없음(`console.log`를 남기지 않는다).
- 서버 요청 로그에 폴링 요청이 한 줄씩 쌓인다. 화면 하나를 열어 두면 10초마다 한 줄, 하루 약 8,640줄. 탭이 숨으면 멈춘다. 줄일지는 서버 쪽 후속으로 남긴다(20.2).

## 16. 비기능

- 대비 4.5:1(글자), 3:1(구성 요소 경계, 초점 고리) — 3.3, 단위 테스트.
- 키보드만으로 모든 기능 — 3.8, `AC20-5` 테스트.
- 움직임 줄이기 — 3.7.
- 폭 390px에서 가로 스크롤 없음, 버튼·탭·칩 높이 44px 이상(좁은 화면).
- 첫 그리기: 정적 파일 수가 늘어도(모듈 15개 안팎) 같은 출처 HTTP 요청이라 빌드 없이 둔다. 모듈은 `import`로 이어 받으므로 순서가 정해진다.
- 새 알림 30초 안 — 7.4.

## 17. 실행 명령

| 무엇 | 명령 |
| --- | --- |
| 로컬 테스트(화면 제외) | `uv run pytest -m "not ui"` |
| 화면 테스트 | `uv run pytest -m ui` (CI 작업 `ui`) |
| 대비 계산만 | `uv run pytest tests/unit/test_design_tokens.py` |
| 5a 옮김 확인 | `git diff --color-moved=zebra --color-moved-ws=allow-indentation-change main -- app/adapters/inbound/web/static/` |
| 서버 띄우기(눈으로 보기) | 기존 README의 실행 명령 그대로 |

## 18. Dev 순서와 PR 분할

### 18.1 순서와 다른 트랙 의존

| 순서 | PR | 담는 것 | 앞서야 하는 것 | Gate |
| --- | --- | --- | --- | --- |
| 1 | 5a 파일 나누기 | 2장. 동작 바뀜 없음 | 없음(서버 트랙과 나란히) | 중간 PR, D-4. 크기 예외(SQ-1) |
| 2 | 5b 토큰과 모양 | 3.1부터 3.3까지, 3.7 정지 아바타, 기존 화면 다시 입히기 | 5a | 중간 PR, D-4 |
| 3 | 5c 배치와 보기 | 3.4부터 3.6까지, 3.8, 3.10, 4장, 8장 연습 모드 | 5b, KAN-46 PR 1(`/health` `llm_mode`) | 중간 PR, D-4 |
| 4 | 6a 스트리밍 표시 | 5장, 3.7 아바타 상태 | 5c, KAN-46 PR 2(스트림 경로) | 중간 PR, D-4 |
| 5 | 6b 해볼 만한 일과 리마인더 | 6·7장, 10장 나머지 | 6a, KAN-47 PR 3c(`/v1/reminders`, 알림 칸 3a·보내기 3b 뒤)·PR 4(`/v1/ideas`) | **마지막 PR**, D-6(조건이 맞으면 에이전트가 머지) |

계획서는 화면 PR을 2개(PR 5 디자인, PR 6 새 기능 화면)로 잡았다. 400줄 안에 넣으려면 5개가 필요하다(SQ-2). 이름은 계획서 번호를 이어 5a·5b·5c·6a·6b로 둔다.

### 18.2 줄 수 어림 (`app/` 아래, 테스트 제외, 더한 줄 + 지운 줄)

| PR | 파일별 어림 | 합 |
| --- | --- | --- |
| 5a | `app.js` 약 −870(1,043에서 약 170으로), 새 모듈 8개 약 +1,000(옮긴 줄 약 +900, `import`/`export`·`hooks` 연결 약 +100) | 약 1,870(옮기지 않은 실제 바뀜 약 110부터 150까지) |
| 5b | `tokens.css` +70, `styles.css` 약 246(다시 씀, 더함·지움 합), `index.html` 약 26(링크, 아바타 SVG, 상태 글자), JS 0 | 약 342 |
| 5c | `index.html` 약 90, `styles.css` 약 110, `view-nav.js` 약 75, `view-activity.js` 약 40, `app.js` 약 35(`health`, 사용자 바꾸면 대화 보기), `view-chat.js` 약 15(서랍), `dom.js` 약 10 | 약 375 |
| 6a | `stream.js` 약 120, `view-chat.js` 약 110(보내기 다시 씀, 초안, 끊김 확인), `avatar.js` 약 45, `styles.css` 약 50(아바타 움직임, 초안), `api.js` 약 15, `index.html` 약 14, `messages.js` 약 12 | 약 366 |
| 6b | `view-reminders.js` 약 130, `styles.css` 약 65, `view-ideas.js` 약 55, `view-todos.js` 약 45, `app.js` 약 25, `index.html` 약 22, `api.js` 약 12, `messages.js` 약 12, `format.js` 약 10 | 약 376 |

스프린트 4의 화면 PR은 어림보다 1.6배부터 2.8배까지 컸다. 그래서 각 PR이 400을 넘을 때 나눌 자리를 미리 정한다.

| PR | 넘으면 나누는 자리 |
| --- | --- |
| 5b | 5b-1 `tokens.css`와 상단 바·대화, 5b-2 할 일·승인·대화 상자 모양 |
| 5c | 5c-1 보기 탭과 활동 기록 옮기기(기존 테스트 준비 바뀜 포함), 5c-2 좁은 화면 서랍·건너뛰기 링크·연습 모드 |
| 6a | 6a-1 `stream.js`와 보내기 바꾸기(초안, `done`, `error`, 스트림 전 오류), 6a-2 끊김 확인과 아바타 움직임 |
| 6b | 6b-1 할 일 줄 알림과 해볼 만한 일, 6b-2 알림과 기록 보기의 알림 칸과 폴링(마지막 PR, D-6) |

나누면 마지막 PR은 늘 6b의 마지막 조각이다(D-10).

### 18.3 5a 크기 예외 근거

- 5a는 옮기기만 한다. 줄 수 대부분이 지운 줄과 같은 글자의 더한 줄이다. 리뷰는 `--color-moved` 차이(17장)로 옮기지 않은 줄 약 110부터 150까지만 읽는다.
- 나누어 옮기면(보기 하나씩) 중간 상태마다 `app.js`와 새 모듈이 같은 상태를 나눠 가지는 연결 코드가 생겼다 없어져 실제 바뀜이 더 커진다.
- 완료 조건: 기존 테스트 전부 통과, 테스트 파일 바뀜 0.

## 19. AC보다 넓은 동작 (G2에서 고름)

| ID | 동작 | 기본 |
| --- | --- | --- |
| W-1 | 넓은 화면에서도 할 일을 따로 보기로(탭으로 바꿈). 세 칸을 한 화면에 두지 않음 | 넣음 |
| W-2 | 활동 기록을 대화 상자에서 "알림과 기록" 보기로 옮김 | 넣음 |
| W-3 | 보기를 바꿔도 다시 읽지 않음. "알림과 기록"에 들어갈 때만 활동 기록을 처음부터 | 넣음 |
| W-4 | 사용자를 바꾸면 대화 보기로 돌아감 | 넣음 |
| W-5 | 보내자마자 사용자 초안 말풍선을 보임 | 넣음 |
| W-6 | `status`마다 비서 초안 글자를 지움(KAN-46 W-1을 화면에서 따름) | 넣음 |
| W-7 | `done` 뒤 `todos_changed`·`approvals_created`와 상관없이 늘 다시 읽음 | 넣음 |
| W-8 | 끊긴 뒤 2초부터 5초마다 65초까지 다시 읽음, 그 뒤 `LLM_UNAVAILABLE` 문구 | 넣음 |
| W-9 | 45초 동안 바이트가 없으면 끊김으로 봄 | 넣음 |
| W-10 | 상태 글자 바뀜을 `role=status`로 알림(같은 글자 반복은 알리지 않음) | 넣음 |
| W-11 | 빈 대화가 보일 때마다 해볼 만한 일을 다시 읽음, 실패는 조용히 숨김 | 넣음 |
| W-12 | 대화가 하나도 없는 첫 화면에도 해볼 만한 일을 보임 | 넣음 |
| W-13 | 할 일 줄에 `SENT`·`MISSED`도 상태 글자와 시각을 보임(끄기 없음), 연도는 보이지 않음 | 넣음 |
| W-14 | "끄기"는 확인 없이 바로 | 넣음 |
| W-15 | 폴링 10초, 브라우저 탭이 숨으면 멈추고 다시 보이면 바로 읽음 | 넣음 |
| W-16 | 배지는 보기에 들어가면 0, 강조는 보기를 떠나면 지움, 새로 고침하면 둘 다 사라짐 | 넣음 |
| W-17 | 최근 알림 목록(지난 24시간 보낸·놓친 알림)을 보임 | 넣음 |
| W-18 | `/health`를 사용자 ID 전에 한 번 읽음 | 넣음 |
| W-19 | 좁은 화면 대화 목록은 서랍. 대화를 고르면 닫힘 | 넣음 |
| W-20 | "입력창으로 건너뛰기" 링크 | 넣음 |
| W-21 | 보기 탭은 화살표로 초점을 옮기면 바로 바뀜(자동 선택) | 넣음 |
| W-22 | 초안은 보낸 대화에 묶임. 다른 대화를 보면 숨김 | 넣음 |
| W-23 | 아바타 `approval`은 `status` `approval` 동안만 | 넣음 |
| W-24 | 이용 안내 대화 상자 위치를 상단 바 아래로 계산 | 넣음 |
| W-25 | 늦게 보낸 알림을 "늦은 알림"으로 따로 표시 | 넣음 |
| W-26 | 이용 안내에 알림 한 줄 추가(숫자 없음) | 넣음 |

## 20. 미결 사항, 결정 기록, 기획 변경 제안

### 20.1 SQ (G2에서 정함)

| ID | 질문 | 기본값 |
| --- | --- | --- |
| SQ-1 | 5a(파일 나누기)를 400줄 크기 예외로 받나? | 예. 옮긴 줄을 빼면 약 110부터 150까지, 옮김 확인 명령으로 리뷰(18.3) |
| SQ-2 | 화면 PR을 계획의 2개 대신 5개로 하나? | 예(5a·5b·5c·6a·6b). 마지막은 6b(D-6) |
| SQ-3 | 리마인더 폴링 간격 | 10초. 15초면 확인 작업 15초와 합쳐 30초 경계에 걸린다 |
| SQ-4 | 상단 바 제목을 "AI 비서" 그대로 두나? | 예. 비서 이름을 따로 짓지 않음 |
| SQ-5 | 좁은 화면 나누는 폭 | 720px |
| SQ-6 | 보기 탭 이름을 기획서 그대로 "알림과 기록"으로 하나? | 예 |
| SQ-7 | 끊김 실패(65초) 테스트에 `page.clock`으로 시간을 넘기나? | 예. 새 알림 30초 테스트만 실제 시간으로 기다림 |
| SQ-8 | 기다림·확인 중 상태 글자("준비됐어요", "답을 확인하는 중")를 더하나? | 예. POL-49의 다섯 이름은 그대로 |
| SQ-9 | 보기 고르기 도우미 위치 | `tests/ui/ac6_helpers.py`의 `show_view(page, name)` |

### 20.2 열린 일 (이 스프린트 밖)

- 폴링 요청이 서버 요청 로그에 화면 하나당 하루 약 8,640줄 쌓인다. 폴링 경로를 요청 로그에서 줄이는 일은 서버 쪽 후속으로 둔다.
- 어두운 테마는 Q-32에 따라 하지 않는다.
- 끊긴 뒤 다시 읽기 기한(65초)은 서버 `LLM_TIMEOUT_SECONDS`를 따라가지 않는다. 서버 기본값을 바꾸면 이 값도 같이 바꿔야 한다.

### 20.3 기획·다른 spec과 어긋난 곳 (기획 변경 제안)

| 무엇 | 어긋남 | 제안 |
| --- | --- | --- |
| Q-30 결정 글자 | "30초마다 확인"이라고 적혀 있는데 POL-54와 `AC21-8`은 "30초 안에 보임". 서버 확인 작업이 15초라 30초 폴링이면 30초 안을 지킬 수 없다 | Q-30 글자를 "새 알림이 30초 안에 보이도록 확인"으로 고친다. 이 spec은 10초 |
| `AC14-2` 보기 이름 | "대화·할 일·활동 기록"으로 적혀 있음 | "대화·할 일·알림과 기록"으로 고친다(`AC20-1`과 맞춤) |
| KAN-42 spec 5.4, W-3·W-4 | 활동 기록을 상단 바 버튼으로 여는 대화 상자 | 이 spec 3.6·4.3이 대신한다. KAN-42 spec 5.4 끝에 "스프린트 5에서 KAN-48 spec 4.3으로 바뀜"을 적는다(Review 정리에서) |
| 스프린트 계획 PR 5·6 | 화면 PR 2개 | 5개(SQ-2). 계획서 PR 표를 고친다 |
| `AC21-8` "알림 표시" | 무엇인지 정해지지 않음 | "알림과 기록" 탭의 배지와 최근 알림 목록의 "새 알림"으로 정함(7.4) |
| KAN-46 spec 6.5 규칙 6 | "KAN-48이 정함" | 늘 다시 읽음(W-7)으로 정함 |
| 정적 파일 검사 | 하위 폴더를 보지 않음 | 이 spec은 하위 폴더를 쓰지 않는 것으로 맞춘다(2.2-1). 검사를 재귀로 바꾸는 것은 QA 후속 제안 |
| 새 오류 코드 | 없음 | 해당 없음 |

## 변경 이력

| 날짜 | 내용 |
| --- | --- |
| 2026-12-14 | 최초 작성 (KAN-48 디자인 개편과 스프린트 5 화면 장 전부: KAN-50·KAN-47·KAN-49·KAN-46 화면 부분) |
| 2026-12-14 | G2 독립 검토 반영(사람이 G2를 위임): 작은 수정, 계획서 "G2 묶음 검토" 결과 표 참고 |
| 2026-12-14 | Review 정리(R-4, PR #38 5b): 14장 `AC20-4` 로컬 행의 "파일 목록이 2.1 표와 같음"을 "2.1 표 안이고 그 PR까지 들어올 파일은 모두 있음(6b 뒤에는 같음)"으로 고침(5c·6a·6b 파일이 2.1 표에 있어 6b 전에는 같을 수 없음, Dev spec 질문 1·QA 제안, Dev 해석 1). 동작 변경 없음 |
| 2026-12-15 | Review 정리(R-2, PR #41 5c): 14.1의 5c "준비만 바뀜" 행에 `test_spec_behaviour.py`를 더함(5c에서 할 일 확인 전 `show_view(page, "할 일")` 준비 2곳만 더했고 기대는 그대로, 6a 행은 그대로. Dev 질문 (a)·QA SQ-5c-1, 리드가 G2 위임으로 결정, Dev 해석 1). 동작 변경 없음 |
| 2026-12-15 | Review 정리(R-3·R-4·R-5, PR #44 6a): R-3 14.1의 6a "준비만 바뀜" 행에 `test_spec_behaviour.py::test_internal_error_shows_policy_text_and_keeps_input`의 `monkeypatch` 자리 바꿈(`chat.send` → `chat.run`)을 더함(QA SQ-6a-1·Dev 질문 5). R-4 5.1-7에 끝난 뒤 초점 조건(초점이 입력창·보내기 버튼·`body`일 때만 입력창으로)을 적음(QA SQ-6a-2, 5c Review R-5 제안). 둘 다 리드가 G2 위임으로 결정. R-5 5.2의 "따라 내려감" 문장을 초안 목록 기준(따로 스크롤, `max-height: 40vh`)으로 고침(Dev 질문 3). Dev 해석 3. 동작 변경 없음(코드가 이미 그렇게 함) |
| 2026-12-15 | 리드 결정(G2 위임): 3b를 나눠 3c가 생김. KAN-47 PR 3b가 크기(D-9)로 5.3 `GET /v1/reminders`를 PR 3c로 나눠(KAN-47 spec 15장 "2-1 PR 3c" 행), 18.1 6b 행의 앞서야 하는 것을 "PR 3b(알림 칸·`/v1/reminders`)"에서 "PR 3c(`/v1/reminders`)"로 고침. 문장 고침만, 동작 변경 없음 |
| 2026-12-15 | 리드 결정(G2 위임, PR #48 6b-1 QA): SQ-6b1-1 3.8 초점 규칙에 할 일 줄 "끄기" 한 줄을 더함(성공하면 줄이 남아 그 줄 "고치기", 404면 KAN-25 2.3 "지운 뒤" 규칙). SQ-6b1-2 7.2 "그 줄 버튼 잠금"을 KAN-25 2.2 `todoBusy`처럼 할 일 영역의 모든 `button[data-action]`과 탭 잠금으로 고침. 문서·코드 맞추기, 동작 변경 없음(코드가 이미 그렇게 함) |
| 2026-12-15 | Review 정리(R-1, PR #48 6b-1): 3.8 할 일 줄 "끄기"의 초점 규칙에 404가 아닌 실패를 더함(줄과 "끄기"가 남으므로 그 "끄기"로, KAN-25 2.3 "실패"와 같은 꼴). 요청 중 잠긴 버튼에서 빠진 초점을 되돌리는 코드와 화면 테스트를 함께 고침. 화면 문구·선택자·표시 규칙 바뀜 없음 |
| 2026-12-15 | 리드 결정(G2 위임, PR 6b-2): 7.3 최근 알림(W-17)에 한 문장을 더함. 화면은 새 알림을 목록 위에 붙이고 최대 20개만 두며 시간이 지났다고 줄을 빼지 않는다(서버의 24시간 창은 서버가 보내는 것에만 적용). 문장 더함만, 동작 변경 없음 |
| 2026-12-15 | 리드 결정(G2 위임, PR #49 6b-2, 6b-1 Review R-3): 10.2 (가)에 대화 목록 처음부터 새로 읽기와 "더 보기"의 순번 규칙을 더함. 둘이 `conversationSeq`를 같이 써서 새로 읽기가 기다리는 중에 누른 "더 보기"가 새 목록 응답을 버렸음. 새로 읽기가 늘 이기게 "더 보기"는 따로 순번을 둔다. 화면 문구·선택자·표시 규칙 바뀜 없음 |
| 2026-12-15 | Review 정리(R-1, PR #49 6b-2, Dev 질문 5 리드 결정): 7.4-5에 한 문장을 더함. 할 일 동작 중 새 알림으로 미룬 할 일 영역 다시 읽기는 동작이 끝나면(성공·실패 모두) 고치는 줄이 없을 때 바로 한다(전에는 404가 아닌 실패 뒤 다음 고치기 끝·동작·새 알림까지 남음). 그 다시 읽기로 그 줄 "끄기"가 없어지면 초점은 그 줄 "고치기", 줄도 없으면 3.8 "지운 뒤" 규칙. 제품 변경 없음 |
