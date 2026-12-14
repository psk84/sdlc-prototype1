작성: Spec Agent · 2026-12-14 · 작업: KAN-43 S14 AI 사용 고지 보기(A-1), KAN-44 S15 활동 기록 보기(A-2), KAN-39 R-14 할 일 목록 응답 순서 (에픽 KAN-42 신뢰 장치, 스프린트 4) · 입력: docs/planning/01-policy.md (POL-40·41·44), docs/planning/01-requirements.md (F11·F12, S14·S15, Q-16·Q-19·Q-20), docs/specs/KAN-36/spec.md (승인·알림·`ai_generated`), docs/review/KAN-28/review.md (R-14), docs/design/harness.md 10장

이 문서는 신뢰 장치 기능 트랙의 기술 spec이다. 기존 spec에 **더하거나 바꾸는 부분만** 적는다. 하네스 트랙 spec `docs/specs/KAN-36/spec.md`와 PR 순서를 같이 쓰고(10장), 화면은 두 spec을 합친 마지막 PR 하나로 만든다.

## 0. 이 spec을 만든 방법 (추적)

| 입력 | 이 spec에서 쓴 곳 |
| --- | --- |
| 정책서 POL-40 AI 사용 고지 | 5.1, 5.2 |
| 정책서 POL-41 활동 기록 보기 | 4장, 5.4 |
| 정책서 POL-44 알림 메시지 | 5.3 (표시만, 저장은 KAN-36 spec) |
| 기획서 S14 `AC14-1`부터 `AC14-5`까지, S15 `AC15-1`부터 `AC15-5`까지 | 8장 테스트 매핑 |
| KAN-28 리뷰 R-14 | 6장 |
| KAN-36 spec 3.3·5.3 | 활동 기록 판단 값, `MessageOut.ai_generated` |
| 기존 코드 | `activity_records` 테이블(`orm.py`), `routers.py` 대화 목록 페이지, `static/index.html`·`app.js`·`messages.js` |
| 정해야 했는데 입력에 없던 것 | 9장 W-1~W-6, 11장 SQ-1~SQ-4 |

## 1. 결정 요약

| 항목 | 결정 | 이유 |
| --- | --- | --- |
| 메시지 종류 표시 (API) | `MessageOut.role` = `user`·`assistant`·`notice`, `ai_generated: bool` 추가 | 설계서 10-3의 `kind` 대신 기존 `role` 칸을 넓힌다. 칸 하나 더(`ai_generated`)로 "AI가 만든 답변인지"를 바로 읽는다(`AC14-5`). KAN-36 PR 1에서 들어간다 |
| 활동 기록 조회 | `GET /v1/activities?limit=&cursor=` | POL-41. 새 기록이 위에 쌓여도 이어 받기가 밀리지 않게 커서 방식(`AC15-2` "앞에서 받지 않은 기록") |
| 결과 표시 | 서버가 `outcome` 한 칸으로 계산해 준다 | 판단·결과 코드·상태·승인 상태 네 칸을 화면이 다시 조합하지 않게 |
| 화면 위치 | 상단 바에 "활동 기록"·"이용 안내" 버튼, 각각 대화 상자 | 지금 3단 화면(대화 목록·대화·할 일)을 그대로 둔다 |
| AI 고지 | 사용자 ID 입력 대화 상자와 상단 바 고정 문구 | POL-40. 끌 수 없음 |
| R-14 | 목록 요청 순번 `todoSeq` | 요약에 쓴 `summarySeq`와 같은 방식 |

## 2. 패키지 구조

```
app/
  application/
    activity_query.py (새)          # ActivityQueryService: 조회, outcome 계산
    ports.py                        # ActivityReadRepository (조회용 포트)
  adapters/
    inbound/http/routers.py         # GET /v1/activities
    inbound/http/schemas.py         # ActivityOut, ActivityPageOut
    outbound/persistence/
      repositories.py               # SqlActivityReadRepository (approval_requests 왼쪽 조인)
    inbound/web/static/
      index.html                    # 고지 문구, 버튼 2개, 대화 상자 2개 (+ KAN-36 승인 영역)
      app.js                        # todoSeq, 활동 기록·이용 안내 열기 (+ 승인 영역)
      messages.js                   # outcome·도구 이름 표, 이용 안내 문구
      style.css                     # AI 답변 표시, 알림 메시지 모양
  container.py                      # ActivityQueryService 조립
```

활동 기록 테이블과 마이그레이션은 바꾸지 않는다.

## 3. 데이터

### 3.1 메시지 (`MessageOut`, KAN-36 spec 5.3과 같은 정의)

| 칸 | 값 |
| --- | --- |
| `role` | `user`, `assistant`, `notice` |
| `ai_generated` | `role == "assistant"`일 때만 `true` |

`GET /v1/conversations/{id}/messages`, `POST …/messages` 응답, 승인 결정 응답의 `notice_message` 모두 같은 모양.

### 3.2 활동 기록 항목 (`ActivityOut`)

```json
{
  "id": "…",
  "conversation_id": "…",
  "tool_name": "delete_todo",
  "risk": "IRREVERSIBLE",
  "decision": "ASK",
  "target_title": "보고서",
  "result_code": "APPROVAL_PENDING",
  "outcome": "APPROVAL_PENDING",
  "attempted_at": "2026-12-12T03:00:00Z"
}
```

`state`, `request_id`, `seq`, `target_todo_id`는 응답에 넣지 않는다(내부 칸).

### 3.3 `outcome` 계산 (`ActivityQueryService`)

위에서부터 처음 맞는 줄.

| 조건 | `outcome` | 화면 말 |
| --- | --- | --- |
| `decision == ASK`, 승인 요청 `PENDING`, `expires_at > now` | `APPROVAL_PENDING` | 승인 대기 |
| `decision == ASK`, 승인 요청 `PENDING`이고 `expires_at <= now`, 또는 `EXPIRED` | `APPROVAL_EXPIRED` | 승인 만료 |
| `decision == ASK`, 승인 요청 `ALLOWED` | `APPROVAL_ALLOWED` | 승인 허용 |
| `decision == ASK`, 승인 요청 `DENIED` | `APPROVAL_DENIED` | 승인 거부 |
| `decision == ASK`, 승인 요청 없음(실패로 저장 안 됨, `TODO_NOT_FOUND` 등) | `state == CANCELLED`면 `CANCELLED`, 아니면 `REFUSED` | 취소됨 / 거절됨 |
| `decision == DENY` | `REFUSED` | 거절됨 |
| `state == CANCELLED` | `CANCELLED` | 취소됨 |
| `state == TARGET_MISSING` | `TARGET_MISSING` | 대상 없음 |
| `result_code == OK` | `DONE` | 실행됨 |
| 그 밖 (도구 오류) | `FAILED` | 실행 안 됨 |

`APPROVED`·`GRANTED` 판단의 실행 기록은 아래 네 줄(취소·대상 없음·실행됨·실행 안 됨)로 간다. 화면은 판단이 `APPROVED`면 "승인으로 허용", `GRANTED`면 "승인 범위로 허용"을 앞에 붙인다(POL-43).

## 4. 활동 기록 조회 API (`GET /v1/activities`)

| 항목 | 내용 |
| --- | --- |
| 헤더 | `X-User-Id` (없으면 401, 기존과 같음) |
| `limit` | 기본 20, 1부터 100까지. 밖이면 `INVALID_REQUEST` 400 |
| `cursor` | 앞 응답의 `next_cursor`. 처음은 없음. 형식이 틀리면 `INVALID_REQUEST` 400 |
| 순서 | `attempted_at` 내림차순, 같으면 `id` 내림차순 |
| 커서 | `next_cursor`는 마지막 항목의 (`attempted_at`, `id`)를 base64url로 감싼 문자열. 다음 쪽은 `(attempted_at, id) < 커서` 조건. 더 없으면 `null` |
| 범위 | 그 사용자의 기록만. 다른 사용자의 커서를 넣어도 `user_id` 조건이 먼저라 그 사용자 기록만 나온다 |
| 승인 상태 | `approval_requests`를 `activity_id`로 왼쪽 조인해서 `status`, `expires_at`을 같이 읽는다 |
| 한도 | 하루 메시지 한도를 세지도 막지도 않는다(`AC15-5`) |
| 쓰기 | 없음. 만료 상태 바꾸기도 하지 않는다(읽기 전용, 표시만 3.3으로) |
| 보관 | 90일 지난 기록 지우기는 지금처럼 메시지 전송 때(KAN-23). 조회는 `attempted_at >= now - 보관일`인 것만 보여 준다(W-1) |

응답 200: `{"items": [ActivityOut …], "next_cursor": "…" | null}`.

## 5. 화면

### 5.1 AI 고지 (`AC14-1`, `AC14-2`)

- 사용자 ID 입력 대화 상자(`#user-dialog`): 입력란 위에 `<p id="ai-notice-intro" data-testid="ai-notice-intro">답변은 AI가 만들어요. 틀릴 수 있으니 중요한 일은 확인해 주세요.</p>`와 "이용 안내" 버튼(`#open-guide-from-intro`).
- 상단 바(`.topbar`): 사용자 ID 옆에 `<span id="ai-notice" data-testid="ai-notice">답변은 AI가 만들어요</span>`. 닫기 버튼 없음, 숨기는 설정 없음.
- 활동 기록·이용 안내 대화 상자를 열어도 상단 바는 그대로 보인다(대화 상자는 `<dialog>`이지만 `showModal()` 대신 `show()`로 열어 상단 바를 가리지 않는다, W-4). 예외: 사용자 ID 입력 대화 상자(모달) 위에서 이용 안내를 열 때만 `showModal()`로 연다. 모달 뒤의 요소는 누를 수 없기 때문이다(Review 정리 R-9, Dev 해석).
- 이용 안내와 활동 기록 대화 상자는 같은 자리에 뜨므로 한 번에 하나만 연다. 하나를 열면 다른 하나를 닫는다(Review 정리 R-9, Dev 해석 5). `show()`로 연 대화 상자는 브라우저가 Esc로 닫지 않으므로 화면이 Esc를 받아 닫는다.

### 5.2 이용 안내 (`AC14-4`)

- 상단 바 버튼 "이용 안내"(`#open-guide`) → `<dialog id="guide-dialog">`. 닫기 버튼과 Esc.
- 내용은 `messages.js`의 `GUIDE_SECTIONS` 상수(정적 문구, 서버 값 없음):
  1. AI가 하는 일: 대화로 할 일을 추가·조회·고치기·완료·지우기, 오늘 브리핑과 다가오는 일 보여 주기.
  2. AI가 하지 않는 일: 할 일 밖의 계정·결제·외부 전송, 승인 없이 대화에서 할 일 지우기.
  3. 저장하는 데이터: 대화와 메시지, 할 일, 활동 기록(90일 뒤 지움).
  4. 하루 한도: 메시지 100개(한국 시간 자정에 새로 셈). 활동 기록 보기와 승인 결정은 세지 않음.
  5. 승인이 필요한 일: 대화에서 할 일 지우기. 화면의 승인 영역에서 한 번 허용, 이 대화 동안 허용, 거부를 고른다. 24시간이 지나면 만료.
- 숫자 100·90·24는 서버 설정 기본값과 같다. 설정을 바꾸면 문구도 바꿔야 한다는 주석을 둔다(SQ-1).

### 5.3 메시지 표시 (`AC14-3`)

- 비서 답변(`ai_generated == true`): 말풍선 위에 `<span class="ai-badge" data-testid="ai-badge">AI 답변</span>`.
- 알림(`role == "notice"`): 가운데 정렬의 회색 띠 `.message.notice`, 앞에 "알림" 글자. AI 답변 표시 없음.
- 승인 결정 응답의 `notice_message`는 지금 열린 대화가 그 대화면 목록 끝에 붙이고, 아니면 붙이지 않는다(KAN-36 SQ-4). 대화 목록 순서는 다음 대화 목록 읽기 때 바뀐다.

### 5.4 활동 기록 보기 (`AC15-4`)

- 상단 바 버튼 "활동 기록"(`#open-activity`) → `<dialog id="activity-dialog">`.
- 열 때마다 처음부터 `GET /v1/activities?limit=20`. 아래에 "기록 더 보기" 버튼(`#activity-more`)은 `next_cursor`가 있을 때만. 글자는 대화 목록의 "더 보기"와 접근성 이름이 겹치지 않도록 "기록 더 보기"로 한다(Review 정리 R-9, Dev 해석 4).
- 줄 하나(`li.activity-row`, `data-id`): `{도구 이름} · {결과 말}` 한 줄, 그 아래 `{대상 제목 또는 "대상 없음"} · {위험 등급 말} · {시각(KST, YYYY-MM-DD HH:mm)}`. 예: "할 일 지우기 · 승인 대기". 위험 등급이 없는 기록(`risk = null`, 표에 없는 도구)은 그 칸을 빼고 `{대상} · {시각}`으로 보인다(Review 정리 R-9, Dev 해석 3).
- 판단이 `APPROVED`면 결과 말 앞에 "승인으로 허용 · ", `GRANTED`면 "승인 범위로 허용 · ".
- 도구 이름 말(`TOOL_LABELS`): add_todo 할 일 추가, list_todos 할 일 목록 보기, update_todo 할 일 고치기, complete_todo 할 일 완료, delete_todo 할 일 지우기, get_briefing 오늘 브리핑 보기, list_upcoming 다가오는 일 보기. 표에 없는 이름은 그대로 보인다. 서버 `notices.TOOL_LABELS`와 같은 표(KAN-36 SQ-3, 단위 테스트로 대조).
- 위험 등급 말: READ 읽기, WRITE 쓰기, IRREVERSIBLE 되돌릴 수 없음.
- 빈 목록: `<p data-testid="activity-empty">아직 비서가 도구를 쓴 기록이 없어요.</p>`
- 조회 실패: 대화 상자 안 `#activity-notice`에 기존 에러 문구(`messages.js`).
- 기록 내용은 모두 `textContent`로 넣는다(제목에 HTML이 있어도 글자로, AC6-6과 같은 규칙).
- 열린 채로 사용자를 바꾸면 대화 상자를 닫는다. 늦게 온 응답은 순번 `activitySeq`로 버린다(R-14와 같은 규칙, I-21).

### 5.5 선택자 목록 (화면 테스트용, I-6)

| 선택자 | 무엇 |
| --- | --- |
| `[data-testid=ai-notice-intro]`, `#open-guide-from-intro` | 사용자 ID 대화 상자의 고지, 이용 안내 열기 |
| `[data-testid=ai-notice]` | 상단 바 고지 |
| `#open-guide`, `#guide-dialog`, `#guide-dialog section`(5개, 제목 `h3`), 버튼 "이용 안내 닫기" | 이용 안내 |
| `.message.assistant [data-testid=ai-badge]`, 본문 `.message-text` | AI 답변 표시 |
| `.message.notice`(`data-role=notice`, 앞에 "알림") | 알림 메시지 |
| `#open-activity`, `#activity-dialog`, `li.activity-row`(`data-id`, `.activity-what`, `.activity-detail`), `#activity-more`, `[data-testid=activity-empty]`, `#activity-notice`, 버튼 "활동 기록 닫기" | 활동 기록 보기 |
| `#approval-area`, `li.approval-row`(`data-id`, `.approval-what`, `.approval-time`), 버튼 `[data-choice=ONCE\|CONVERSATION\|DENY]`, `#approval-notice` | 승인 영역 (KAN-36 `AC16-10`, 5.6) |

승인 영역 선택자는 화면 PR(#33)에서 더했다(Review 정리 R-8).

### 5.6 승인 영역 (KAN-36 `AC16-10`, 화면 PR에서 정함)

KAN-36 spec은 승인 영역의 자리·빈 상태·줄 모양을 정하지 않았다. 화면 PR(#33)의 Dev 해석 1·2를 Review가 받아들여 여기에 적는다(Review 정리 R-9).

- 자리: 상단 바 아래, 세 칸 화면(대화 목록·대화·할 일) 밖의 `<section id="approval-area">`(제목 "승인을 기다리는 요청"). 결정 전 요청이 없고 오류 문구도 없으면 숨긴다(Dev 해석 1).
- 읽기: 화면 시작, 메시지 전송 뒤, 결정 뒤에 `GET /v1/approvals?status=PENDING`. 늦게 온 이전 응답은 순번 `approvalSeq`로, 사용자를 바꾼 뒤의 응답은 `generation`으로 버린다(I-21).
- 줄 하나(`li.approval-row`, `data-id` = 승인 요청 id): `{도구 이름} · {대상 제목 또는 "대상 없음"}`(`.approval-what`), `요청 {YYYY-MM-DD HH:mm} · {YYYY-MM-DD HH:mm}까지`(`.approval-time`, 요청·만료 시각, 한국 시간, Dev 해석 2), 버튼 "한 번 허용"(`ONCE`), "이 대화 동안 허용"(`CONVERSATION`), "거부"(`DENY`). 글자는 모두 `textContent`.
- 결정 요청 중에는 모든 줄의 버튼을 잠근다.
- 성공: 그 줄을 빼고, 5.3대로 알림을 붙이고, 승인 목록과 할 일 영역을 다시 읽는다. 대화 목록은 다시 읽지 않는다(KAN-36 SQ-4). 결정 전에 시작한 메시지 목록 읽기가 늦게 와도 붙인 알림은 남는다(리뷰 R-7).
- `APPROVAL_NOT_FOUND`·`APPROVAL_ALREADY_DECIDED`: `#approval-notice`에 문구(KAN-36 spec 5.4)를 보이고 승인 목록을 다시 읽는다. `SEND_IN_PROGRESS`·`LLM_UNAVAILABLE`·그 밖: 문구만 보이고 줄을 남긴다(서버에서도 결정 전, KAN-36 W-4). `UNAUTHORIZED`는 사용자 ID 입력으로 돌아간다.

## 6. R-14 할 일 목록 응답 순서 (KAN-39)

- `state.todoSeq` 추가. `loadTodos`가 시작할 때 `const seq = ++state.todoSeq`, 응답을 받은 뒤 `seq !== state.todoSeq`면 버린다(지금 `state.todoStatus !== status` 확인은 그대로 둔다).
- 사용자 바꾸기(지금 `summarySeq += 1` 하는 곳)에서 `todoSeq`도 올린다.
- 테스트: `page.route`로 첫 `GET /v1/todos?status=OPEN` 응답을 붙잡아 두고, 탭을 "전체"로 바꿨다가 다시 "할 일"로 바꾼 뒤(두 번째 OPEN 요청), 두 번째 응답을 먼저 놓고 첫 응답을 나중에 놓는다. 그 사이 할 일 하나를 API로 더해 두 응답 내용이 다르게 한다. 목록은 두 번째 응답 내용이어야 한다. 위치 `tests/ui/test_kan39_todo_race.py`, CI만.

## 7. 비기능, 로그

- 활동 기록 조회는 사용자별 인덱스(`ix_activity_user_attempted`, KAN-23)로 읽는다. 기록 1000개 사용자에서 로컬 p95 200ms 안(기존 API 기준, 별도 성능 테스트 없음).
- 로그는 기존 요청 로그 한 줄. 기록 내용은 남기지 않는다.

## 8. 테스트 매핑

| AC / 항목 | 준비 | 실행 | 기대 | 위치 | 실행 위치 |
| --- | --- | --- | --- | --- | --- |
| `AC14-1` | 새 브라우저 | 화면 열기 | 사용자 ID 대화 상자에 고지와 이용 안내 열기 | `tests/ui/test_ac14_ai_notice.py` | CI만 |
| `AC14-2` | 사용자 ID 넣음 | 대화 선택, 할 일 탭 바꾸기, 활동 기록 열기 | 매번 `[data-testid=ai-notice]` 보임, 닫기 버튼 없음 | 같은 파일 | CI만 |
| `AC14-3` | 비서 답변 1, 승인 결정으로 알림 1 | 대화 보기 | 답변에 AI 답변 표시, 알림은 `.message.notice`이고 표시 없음 | 같은 파일 | CI만 |
| `AC14-4` | | 이용 안내 열기 | 다섯 부분(하는 일, 하지 않는 일, 저장 데이터 90일, 한도 100, 승인 필요한 일) | 같은 파일 | CI만 |
| `AC14-5` | 사용자 메시지, 비서 답변, 알림 | `GET …/messages` | `role`과 `ai_generated`가 각각 user/false, assistant/true, notice/false | `tests/acceptance/test_ac14_message_kind.py` | 로컬 |
| `AC15-1` | alice 기록 25개(도구 여러 개), bob 기록 3개 | `GET /v1/activities` | alice 기록 20개, 최근 것부터, 칸 6개(도구, 위험, 판단, 제목, 결과, 시각) | `tests/acceptance/test_ac15_activities.py` | 로컬 |
| `AC15-2` | 기록 25개 | 첫 쪽 뒤 새 기록 1개 추가, `cursor`로 다음 쪽 / `limit=100` | 다음 쪽 5개, 겹침·빠짐 없음, 같은 순서 / 26개 | 같은 파일 | 로컬 |
| `AC15-3` | bob 기록 | alice로 조회, alice가 bob 커서를 흉내 | bob 기록 없음 | 같은 파일 | 로컬 |
| `AC15-4` | 승인 대기 기록 1, 실행됨 1 / 기록 없음 | 화면에서 열기 | "할 일 지우기 · 승인 대기" 줄 / 빈 목록 안내 | `tests/ui/test_ac15_activity_view.py` | CI만 |
| `AC15-5` | 오늘 메시지 100개 보냄(저장소로 넣음) | 조회 2번 뒤 메시지 전송 | 조회 200 2번, 전송은 여전히 429 한도(한도가 더 줄지도 않고 풀리지도 않음) | `tests/acceptance/test_ac15_activities.py` | 로컬 |
| outcome 계산 | 3.3 각 줄 | | | `tests/unit/test_activity_query.py` | 로컬 |
| 커서 형식 | 틀린 base64, `limit=0`, `limit=101` | | 400 `INVALID_REQUEST` | `tests/api/test_activities_api.py` | 로컬 |
| 도구 이름 표 대조 | `notices.TOOL_LABELS`와 `messages.js` 표 | | 같음 | `tests/unit/test_tool_labels.py` | 로컬 |
| R-14 | 6장 | | | `tests/ui/test_kan39_todo_race.py` | CI만 |
| 활동 기록 늦은 응답 | 열고 응답 붙잡기, 사용자 바꾸기, 놓기 | | 대화 상자 닫힘, 이전 사용자 기록 안 보임 | `tests/ui/test_ac15_activity_view.py` | CI만 |

화면 테스트는 로컬 브라우저가 없어서 CI `ui` 작업으로 판정한다(I-20).

## 9. AC보다 넓은 동작 (G2에서 고름)

| ID | 동작 | 기본 |
| --- | --- | --- |
| W-1 | 아직 지워지지 않은 90일 넘은 기록은 조회에서 뺀다 | 넣음 |
| W-2 | 응답에 `conversation_id`를 넣는다(화면은 아직 쓰지 않음) | 넣음 |
| W-3 | 활동 기록 대화 상자는 열 때마다 처음부터 다시 읽는다(자동 새로 고침 없음) | 넣음 |
| W-4 | 대화 상자를 `show()`로 열어 상단 바 고지가 가려지지 않게 | 넣음 |
| W-5 | 사용자를 바꾸면 열린 활동 기록·이용 안내 대화 상자를 닫는다 | 넣음 |
| W-6 | 도구 이름 표에 없는 도구는 이름을 그대로 보인다 | 넣음 |

## 10. Dev 작업 순서와 PR 분할 계획

두 spec을 한 순서로 진행한다. 전체 순서는 KAN-36 spec 10장 표가 기준이고, 이 spec이 담는 PR은 아래와 같다.

| 순서 | PR | 담는 것 | 예상 줄(테스트 제외) | Gate |
| --- | --- | --- | --- | --- |
| 2 | KAN-39 | 6장 | 약 20 | 중간 PR, D-4 |
| 4 | KAN-44·KAN-43 API | 3.2~4장, `AC14-5` 테스트(칸은 KAN-36 PR 1에서 들어감) | 약 120 | 중간 PR, D-4 |
| 6 | 화면 (두 spec) | 5장 전부 + KAN-36 승인 영역·알림 표시 | 약 350 | **마지막 PR, 사람 G5** (D-6 꺼짐) |

## 11. 미결 사항과 결정 기록

| ID | 질문 | 기본값 |
| --- | --- | --- |
| SQ-1 | 이용 안내의 숫자(100, 90, 24)를 서버에서 받아 오나? | 아니오. 정적 문구. 설정 기본값과 다르면 테스트가 실패하도록 `tests/unit/test_guide_numbers.py`가 `Settings()` 기본값과 `messages.js` 문구를 대조 |
| SQ-2 | 활동 기록을 대화별로 걸러 보나? | 아니오(AC 밖). 나중에 `conversation_id` 쿼리로 더할 수 있게 응답에 칸만 둠(W-2) |
| SQ-3 | 상단 바 고지 문구를 짧게("답변은 AI가 만들어요")만 두나? | 예. 자세한 내용은 이용 안내 |
| SQ-4 | 활동 기록에 메시지 본문이나 도구 입력을 보이나? | 아니오. POL-17·POL-41 "보이는 칸"만 |

## 변경 이력

| 날짜 | 내용 |
| --- | --- |
| 2026-12-14 | 최초 작성 (KAN-43·KAN-44·KAN-39, 스프린트 4) |
| 2026-12-14 | **G2 승인** (사람 "기본값대로 승인", 11:31 KST): W-1~W-6, SQ-1~SQ-4 기본값 |
| 2026-12-14 | Review 정리(R-8·R-9, PR #33): 5.5 선택자 표를 실제 선택자로 채우고 승인 영역 행을 더함(R-8). 화면 PR Dev 해석 5개를 받아들여 5.1(이용 안내·활동 기록 한 번에 하나, ID 입력 위에서만 `showModal()`), 5.4("기록 더 보기" 글자, 위험 등급 없는 기록), 새 5.6 승인 영역(자리·빈 상태·줄 모양·결정 처리)에 적음(R-9). 5.6에 결정 뒤 늦은 메시지 목록 응답 처리(R-7)를 적음. 동작 변경은 R-7 하나(알림이 사라지던 경합을 고침) |
