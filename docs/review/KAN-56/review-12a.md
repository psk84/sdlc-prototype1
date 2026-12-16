# KAN-56 리뷰 — PR 12a (통화 승인 카드, 통화 창)

작성: Review Agent · 2026-12-16 · 기준: spec `docs/specs/KAN-56/spec.md`(G2 위임 통과, `docs/specs/sprint6-g2-review.md` 반영)의 12a 부분(2장 `inbound/web/static/` 줄, 5.1·5.3~5.7 응답 모양·에러, 6.7 알림 문장, 8장 폴링, 9.1·9.2·9.4~9.6·9.7·9.8, 15장 "진행 폴링", 16장 12a 행, 18장 순서 6), 기획서 S27 `AC27-1`·`AC27-2`·`AC27-4`·`AC27-5`의 화면 부분, 정책서 POL-22·56·60·61·62·65와 8장 통화 에러 세 행, QA 보고서 `docs/qa/KAN-56/qa-report-12a.md`, 10b 리뷰 `review-10b.md`의 12a 할 일(Dev 3).

## PR 12a KAN-56 PR #71 (`agent/dev-KAN-56-6`, 중간 PR)

대상: Dev 커밋 4개(`5e194ab` 카드, `6e097b4` 통화 창, `6596493` 폴링, `c726393` 상태 파일·CLAUDE.md 줄), QA 커밋 3개(`3ae4336` 인수 테스트, `9ccc5f4` 테스트 결함 고침, `e0d1479` 보고서), 리뷰 커밋(아래 8장). base main `889df93`, 쌓인 PR 아님, 충돌 없음(GitHub `mergeable_state: clean`). 리드 수정 커밋 없음(I-44). 서버 코드·데이터베이스 바뀜 없음(마이그레이션 없음). 범위 밖(지적하지 않음): 통화 기록 화면, 도구 이름 `TOOL_LABELS`, 안내 창 문단(12b, 9.3·9.9, D-10).

### 1. 결론

**merge 가능.** 통화 승인 카드(9.1: 연습 통화 배지, 칸 일곱의 순서·문구, 응답 `choices`로 버튼 둘, 막힌 허용 알림), 통화 창(9.2·9.4: 상태 문구, 버튼 보임·막힘, 요약, 진행 중 찾기), 9.5 다시 읽기, 9.6 경합 (가)~(라), 8장 2초 폴링(응답 뒤 다음 회차, 탭 숨김 멈춤, 끝나면 멈춤), 9.8 문구가 spec대로다. 10b에서 넘어온 일(정책서 8장 괄호, 정책 문구 대조 테스트 코드 셋, `SPEC_STATIC_FILES`, QA 허용 목록 도우미)도 모두 됐다. 차단 0, 주요 0, 경미 2(R-1 AC 밖 spec 동작 테스트 없음 — 리뷰가 화면 테스트 더함, R-2 CLAUDE.md 줄 두 곳 — 리뷰가 고침), 제안 1(S-1). QA 결함 0, QA spec 질문 2(① 문서 맞춤), 하네스 요청 0. 사람 결정 항목 없음. 크기 `app/` 386줄 추가·11줄 삭제(예상 380의 1.02배, 400 안).

**Dev 해석으로 spec을 고친 수: 4** (리드 ①, 동작 바뀜 없음 — 코드가 이미 이렇게 함): (가) 9.6 요청 순번은 폴링 응답에만, 끊기·내가 받기 응답은 상태 순위로만, 폴링·진행 중 찾기 실패는 조용히 다음 회차, (나) 9.5 버튼 실패: 409 `CALL_ALREADY_ENDED`는 문구 + 한 번 폴링, 그 밖은 문구만·상태 그대로, (다) 9.2 통화 창은 승인 영역과 같은 층이라 세 보기 모두에서 보임, (라) 9.1 카드 위 줄은 12b 전까지 "request_call · {상대 이름}". 그 밖에 QA spec 질문 둘을 9.5에 기록(4장).

### 2. 지적 목록

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 경미 | `app/adapters/inbound/web/static/view-call.js:114-125`(`applyCall`), `:139-142`(`control`이 끊기 응답을 `applyCall`로 합침), `tests/ui/test_ac27_call_ui.py` | spec 9.5, QA 질문 2, skill 4장 4 "AC 밖 spec 동작" | QA 질문 2(끊기 응답으로 끝났을 때 대화를 다시 읽나)를 코드로 확인: 끊기 응답도 `applyCall`을 지나므로 창의 상태가 진행 중 → `ENDED`로 바뀌는 첫 응답에서 `hooks.callEnded`가 열린 대화의 메시지를 다시 읽는다. 서버는 끊기 응답 전에 요약 알림을 커밋하므로(5.5, 6.4) 요약 알림이 바로 보인다. 뒤따르는 한 번 폴링은 이미 `ENDED`라 다시 읽지 않는다(두 번 읽지 않음). **빈틈 없음** — 다만 이 길을 지키는 테스트가 Dev·QA 모두 없었다(QA는 spec이 정하지 않아 보지 않음, Dev는 폴링으로 끝나는 길만 봄) | 리뷰가 화면 테스트 `test_hangup_response_end_reloads_open_conversation_summary` 추가(끊기 뒤 폴링을 막아도 요약 알림 1개, "결과: 사용자가 끊었어요."). spec 9.5에 "폴링 응답이든 끊기 응답이든 바뀌는 첫 응답 하나"로 기록 |
| R-2 | 경미 | `CLAUDE.md` "가짜 어댑터 사용법" 표 "통화 화면 (KAN-56 12a)" 줄 | skill 4장 4(하네스 사용법), I-39 | 줄은 7장 "가짜 어댑터 사용법" 표에 있다(3장 아님, I-39 지킴). 코드와 대조해 두 곳이 달랐다: `ask_call`의 인자 `conversation_id=None`(있는 대화에 요청을 만들 때 씀)이 빠졌고, `decide_via_api`가 `call_helpers.py`가 아니라 `tests/ui/kan42_helpers.py`에 있음을 적지 않았다. 나머지(픽스처 `live_server_calling` 작업 스레드 없음, `CALL_ARGS` 정비소·문의·차량 번호·3분, `run_calls`, `telephony().calls`, `BEFORE_EIGHT` 19:59·`AT_EIGHT` 20:00 KST, 정규식 넷, `CALL_POLL_MS`, 선택자)는 맞음 | 리뷰가 고침(두 마디) |
| S-1 | 제안 | `view-call.js:26-29`(`visibilitychange`), `:84-87`(`tick`), `:107-109` | spec 8장 "끝나면 멈춤" | 끊기 응답으로 `ENDED`가 된 뒤 요약을 받는 폴링은 한 번뿐이다. 그 한 번이 실패하거나(네트워크) 그 사이 탭이 숨으면 창의 `#call-summary`는 비어 있다(보이면 `ACTIVE`가 아니라 폴링을 다시 시작하지 않음). 대화의 요약 알림은 R-1 길로 이미 보이고, "닫기"로 창을 닫을 수 있어 사용자가 잃는 것은 없다. spec은 끝난 뒤 다시 읽기를 정하지 않음 | 기록만. 12b(통화 기록 창이 요약을 보임)에서 함께 볼 수 있음 |

리뷰가 더한 테스트는 R-1의 화면 테스트 하나다. 그 밖의 AC 밖 spec 동작(9.4 끝난 까닭 아홉·진행 셋, 9.2 진행 중 찾기·끝난 통화만·통화 없음, 8장 간격·겹침 없음·탭 숨김, 9.6 (가)~(라), 버튼 잠금·두 번 누름, 409·503·404, 배지 조건 `practice`, 할 일 카드 버튼 셋, 맨 아래 스크롤)은 Dev 21개·QA 47개 화면 테스트와 Dev 단위 6개에 있다.

### 3. 문서 대조표

| spec | 결과 | 확인 |
| --- | --- | --- |
| 2장 바뀌는 파일 (12a) | 맞음 | `index.html`, `view-approvals.js`, 새 `view-call.js`, `api.js`, `state.js`, `app.js`, `messages.js`, `styles.css`, `dom.js`(2장 줄에 없는 파일이지만 기존 요소 표, 새 파일 아님). `view-call-records.js`는 12b |
| 5.1 승인 응답 칸 | 맞음 | 카드는 `kind == "CALL"`이고 `call`이 있을 때만, 값은 `call`의 칸 그대로. `choices` 없으면 기존 셋(이전 응답 호환) |
| 5.2 결정 응답 | 맞음 | `call.status`가 `DIALING`·`IN_PROGRESS`면 창, `BLOCKED`면 `notice_message.content`를 `#approval-notice`에. 창을 열 때 `conversation_id`는 결정 응답의 승인 항목에서 |
| 5.3~5.6 통화 API | 맞음 | `listCalls(1)`, `getCall(id, after_seq)`, `hangUpCall`, `takeOverCall`. 경로의 id는 `encodeURIComponent`. 응답 칸 이름(`callee_name`, `end_reason`, `lines`, `last_seq`, `summary`, `conversation_id`) 그대로 |
| 5.7 에러 문구 | 맞음 | `ERROR_MESSAGES`에 셋, 정책서 8장과 글자까지 같음(`test_screen_texts_match_policy_table`) |
| 6.7 알림 문장 | 맞음 | 화면은 서버 문장을 그대로 보임(직접 만들지 않음). QA가 시간 밖·진행 중 두 문장 확인 |
| 8장 폴링 | 맞음 | `CALL_POLL_MS = 2000`, 응답 뒤 `setTimeout`(겹치지 않음), `visibilitychange` hidden → 멈춤·visible → 진행 중이면 바로 한 번, `ENDED`면 한 번 읽고 멈춤. `poll.run`으로 이전 회차 묶음 끊음 |
| 9.1 카드 | 맞음 (위 줄 문구 기록) | `li.approval-row[data-kind="CALL"]`, `practice`일 때 배지를 맨 앞에, `dl.call-card` 칸 일곱 순서·`dt` 이름·`dd[data-field]`, "문의 · {task}", 정보 줄들 또는 "없음", "비워 둠 (고객님으로 불러요)", "약 3분 · 0원"(`toLocaleString("ko-KR")`), 버튼은 `choices`∩`APPROVAL_CHOICES` 순서, 결정 중 잠금(기존). 모든 값 `textContent`(POL-22). 위 줄 `.approval-what`은 12b 전까지 "request_call · 정비소" — spec에 기록(Dev 해석 라) |
| 9.2 통화 창 | 맞음 (위치 기록) | `section#call-panel`(`aria-labelledby`, 처음 `hidden`)이 `#approval-area` 바로 다음 형제, `<main>` 밖이라 세 보기 공통(Dev 해석 다). 제목·연습 문구·`role="status"`·`aria-live="polite"`·`ol#call-lines`·`#call-summary` 줄바꿈 그대로(`pre-line`)·`#call-notice` `role="alert"`·버튼 셋·`callBusy`. 새 줄이 오면 맨 아래로. 진행 중 찾기는 `start()`(화면 열기·사용자 바꿈 뒤)와 통화 결정 뒤 |
| 9.4 상태별 표시 | 맞음 | `renderCall`: 끊기는 진행 중 셋, 내가 받기는 `DIALING`·`IN_PROGRESS`, 닫기는 `ENDED`, 요청 중 둘 다 막힘·폴링 계속. "끝남 · {9.8 문구}" |
| 9.5 다시 읽기 | 맞음 (문구 정리) | 결정 → 승인 목록(기존 `loadApprovals`), 알림은 결정 응답의 `notice_message`를 붙임(QA 질문 1), `findActiveCall`(허용·거부 둘 다). 진행 중 → `ENDED`(폴링·끊기 응답) → `callEnded` → 열린 대화가 그 대화면 메시지 다시 읽기(QA 질문 2, R-1). 버튼 응답 → `applyCall` + 바로 폴링, 409 → 문구 + 한 번 폴링, 그 밖 → 문구만(Dev 해석 나). 사용자 바꿈 → `resetCall` + `start()`의 `findActiveCall`. 통화 기록 목록 다시 읽기는 12b |
| 9.6 경합 | 맞음 (해석 기록) | (가) `poll.seq`로 마지막 폴링 응답만, 줄은 `Map(seq)`로 합침, `lastSeq`는 `max`라 되돌지 않음. (나) `RANK` 내림이면 상태 그대로·줄 합침(버튼 응답과 폴링 응답 모두). (다) `call.busy`로 한 번만, 409는 위. (라) `state.generation`과 `call.current !== c`로 버림. 버튼 응답은 순번 없이 순위로만(Dev 해석 가) |
| 9.7 선택자 | 맞음 | 표의 선택자 모두 있음. QA·Dev 테스트가 이 표와 PR "QA용 선택자"만 씀 |
| 9.8 문구 | 맞음 | 용건·말한 이·끝난 까닭 아홉·상태·창 문구. `CALL_END_REASONS == notices.CALL_END_RESULTS`, `CALL_PURPOSES`와 `notices.CALL_PURPOSE_NAMES`를 단위 테스트로 비교(16.1) |
| 9.9 공용 화면 | 해당 없음 | 12b(D-10). 이 PR은 `TOOL_LABELS`·안내를 건드리지 않음 |
| 13장 로그 | 맞음 | 서버 코드 바뀜 없음. 화면 JS에 로그 없음. 번호는 카드 `dd[data-field=phone]`(5.1·POL-56이 허용)에만, 통화 창·요청 URL에는 번호 없음(경로는 통화 id와 `after_seq`뿐) |
| 14장 비기능 | 맞음 | 새 라이브러리 없음. 폴링은 새 줄만(`after_seq`) |
| 16장 12a 행 | 맞음 | `AC27-1`·`2`·`4`·`5` UI → Dev `tests/ui/test_ac27_call_ui.py`(spec이 정한 파일), QA `test_qa_ac27_12a_call_screen.py`·`_call_races.py` |
| 16.1 기존 테스트 영향 | 맞음 | 12a 행 없음. 바꾼 기존 테스트: `test_screen_texts_match_policy_table`(코드 셋), `SPEC_STATIC_FILES`(`view-call.js`), QA 도우미 `_later_spec_new_files` 둘과 기대 집합 — PR 본문·상태 파일에 있음(I-28) |
| 18장 순서 6 | 맞음 | 9.1·9.2·9.4~9.6·9.8. 커밋 단위도 18장 예시(카드 → 통화 창 → 폴링)대로. 320줄 넘으면 나눌 곳(12a-2)은 쓰지 않음(400 안) |
| 크기 (D-9, I-29, I-41) | 400 안 | 테스트를 뺀 `app/` **386줄 추가, 11줄 삭제**(`git diff --numstat origin/main...HEAD -- app/`) — spec 예상 약 380 → **1.02배**. PR 본문의 "390 추가·14 삭제"는 조금 다르게 센 것(리뷰 숫자가 실제). 큰 곳 `view-call.js` 206(예상 170), `messages.js` 56, `styles.css` 43(-9, `.practice-badge`를 옮겨 묶음), `view-approvals.js` 38. 리뷰 커밋은 `app/` 바뀜 없음 |

#### 15장 운영 환경에서 달라지는 것 (I-45)

| 항목 | 12a에서 | 결과 |
| --- | --- | --- |
| 스위치 | 바뀜 없음. 꺼진 배포는 통화 승인 요청이 생기지 않아 카드·창이 나오지 않음(9b·9c). 배포 뒤 사람 확인은 운영 환경 없음 | 맞음 / 남은 위험 1 |
| 통화 작업 | 바뀜 없음. 화면 테스트는 `run_due()` 직접. 여러 파드 실제 동작은 스테이징 없음 | 맞음 / 남은 위험 1 |
| 한 통 규칙 | 화면: 진행 중일 때 둘째 허용은 `CALL_IN_PROGRESS` 알림만, 창은 그대로(QA) | 맞음 |
| 30일 지우기 | 12b | 해당 없음 |
| `place` 실패 | `PLACE_FAILED` 끝 문구(QA 응답을 정해 봄). 실제 어댑터는 다음 스프린트 | 맞음 |
| 시간대 | 화면은 시각을 보이지 않음(12a). 시간 밖 막힘은 서버 FixedClock 20:00 KST(QA·Dev) | 맞음 |
| 진행 폴링 | 2초·응답 뒤·겹침 없음·탭 숨김·끝나면 멈춤을 화면 테스트로(CI `ui`). 로드밸런서 뒤 운영 지연은 확인 못 함(QA 운영 점검 칸과 같음). 폴링마다 열람 기록 한 줄(W-11, 5분 통화면 최대 150) | 맞음 / 남은 위험 2 |

### 4. QA spec 질문과 Dev 해석 처리

| # | 질문·해석 | 결정 | 반영 위치 |
| --- | --- | --- | --- |
| QA 1 | 9.5 결정 뒤 "대화 메시지(기존, 알림)"가 메시지 목록 GET인지 결정 응답의 알림을 붙이는지 | 코드: `hooks.appendNoticeMessage(result)` — 결정 응답의 `notice_message`를 열린 대화가 그 대화일 때 붙이고 다시 읽지 않는다(KAN-36부터의 기존 동작). 지금 동작을 기록 → ① | spec 9.5 첫 행 |
| QA 2 | 9.5 끊기 응답으로 끝났을 때 대화를 다시 읽나 | 코드가 이미 다시 읽음(R-1). 화면이 낡게 남는 빈틈 없음 → 고칠 코드 없음, 리뷰가 화면 테스트 더함, ① 기록 | spec 9.5 둘째 행, R-1 |
| Dev 가 | 9.6 요청 순번은 폴링만, 버튼 응답은 순위만. 폴링·찾기 실패는 조용히 다음 회차 | 받아들임. 버튼 응답 뒤 바로 새 폴링을 보내 그 전 폴링 응답은 순번으로 버려지므로 (가)·(나)를 모두 채운다(QA 경합 테스트 다섯). 폴링 실패 문구는 spec·정책에 없고 리마인더 폴링(KAN-48 7.4)과 같은 꼴 → ① | spec 9.6 표 아래 두 줄 |
| Dev 나 | 9.5 버튼 409 → 문구 + 한 번 폴링, 503·404 등 → 문구만 | 받아들임. 9.6 (다)와 5.5 "상태 그대로, 다시 누를 수 있음" 그대로 → ① | spec 9.5 셋째 행 |
| Dev 다 | 9.2 통화 창을 승인 영역과 같은 층(세 보기 공통) | 받아들임. spec "대화 화면, `#approval-area` 바로 아래"의 `#approval-area` 자체가 세 보기 공통이라 그 아래 형제로 두면 같은 층이다. 다른 보기에서 통화가 안 보이면 POL-61 "언제든 끊기"가 약해짐 → ① | spec 9.2 머리 문장 |
| Dev 라 | 9.1 카드 위 줄 "request_call · {상대 이름}" | 받아들임. 9.9가 도구 이름을 12b에 모았고(D-10), 스위치 기본 꺼짐이라 배포 화면에 안 나옴. 12b가 `TOOL_LABELS`에 더하면 풀림 → ① | spec 9.1 한 줄 |

QA 하네스 요청 없음. Dev가 쓴 CLAUDE.md 줄은 R-2로 고침.

### 5. 리드가 짚은 것

| 확인할 것 | 결과 | 근거 (코드·테스트) |
| --- | --- | --- |
| Dev 해석 넷(② 폴링·버튼 응답 막기, 버튼 오류·409 한 번 폴링, 창 위치, ① 카드 위 줄) | 모두 받아들임, spec에 기록 | 4장 |
| QA 질문 둘 | 둘 다 ① 기록, 질문 2는 빈틈 없음 + 화면 테스트 | 4장, R-1 |
| CLAUDE.md "가짜 어댑터 사용법" 줄 | 3장이 아니라 7장 표(I-39 지킴). 두 곳 고침 | R-2 |
| 넘어온 일: 정책서 8장 괄호·변경 이력 | 됨 | `01-policy.md` 세 행 화면 문구가 `messages.js`와 같고 변경 이력 한 행 |
| 넘어온 일: `test_screen_texts_match_policy_table` 코드 셋 | 됨 | `tests/api/test_web_static.py` 기대 집합에 셋 |
| 넘어온 일: `SPEC_STATIC_FILES`에 `view-call.js` | 됨 | 같은 파일 |
| 넘어온 일: `_later_spec_new_files` 뜻 | 그대로 | 두 도우미가 KAN-54 "새:" 줄에 더해 KAN-56 2장 `inbound/web/static/` 한 줄의 `이름(새)`만 읽음. 줄이 없으면 `None.group`으로 크게 실패(조용히 넓어지지 않음). `view-call-records.js`가 12b보다 먼저 허용 목록에 들지만 spec이 적은 새 파일이라 위 경계가 느슨해지지 않음. 2.1 표 쪽 아래 경계·하위 폴더 검사 그대로. 기대 집합 테스트가 넷을 고정 |
| 연습 어댑터만, 실제 통화 없음 | 맞음 | 화면 테스트는 `live_server_calling`(`create_app` 기본 `PracticeTelephony`), 포트 호출은 `telephony().calls`로 셈. 외부 호출·키 없음 |
| 모델 이름 없음 | 맞음 | diff에 모델 이름 없음 |
| 로그·화면의 번호 | 맞음 | 서버 코드 바뀜 없음(로그 그대로, 10b에서 확인). 화면은 카드 `phone` 칸에만(spec 5.1·9.1·POL-56). 창·요청 경로·`#call-notice`에 번호 없음 |
| D-4 중간 PR | 조건 채움 | 결론 "merge 가능", 사람 결정 항목 없음, QA 결함 0. 리뷰 커밋 CI는 8장 |

### 6. 테스트 숫자 (리뷰가 직접 실행)

```bash
uv run pytest -m "not ui and not perf and not pg" --cov --cov-fail-under=85
                                                   # 3749 passed, 3 skipped, 1041 deselected, 커버리지 99.54% (639초)
uv run pytest -q tests/unit/test_call_screen_texts.py tests/acceptance/test_qa_kan48_6b2_static.py \
  tests/acceptance/test_qa_ac20_5b_design_tokens.py  # 66 passed (spec 9.1·9.4·9.8 문장을 읽는 테스트, spec 고친 뒤)
uv run pytest -m ui --collect-only -q tests/ui/test_ac27_call_ui.py   # 22 (Dev 21 + 리뷰 1)
uv run ruff check . && uv run ruff format --check .  # 통과
```

전체 숫자는 Dev·QA와 같다(새 테스트는 모두 `ui`라 deselected에 들어감, 리뷰 화면 테스트 하나를 더해 CI에서는 1042). 건너뜀 3개는 원래부터 있는 실제 API 키 없는 `live` 테스트. 새 테스트에 skip·xfail 없음.

이 세션은 브라우저를 받을 수 없어(`playwright install chromium` 다운로드 실패) 화면 테스트는 CI `ui`로 판단한다(리드 메모, I-42). 리뷰가 더한 화면 테스트는 리뷰 커밋의 CI `ui`에서 통과했다(602 passed, 8장). 서비스 CI는 PR 브랜치 push로만 돌아 바뀐 파일만 먼저 돌리기는 하지 못했다(QA와 같음).

I-31(uuid `id`로 순서 정하기): `view-call.js`의 줄 순서는 정수 `seq`. 진행 중 찾기는 서버 `placed_at`·`id` 내림차순(spec 5.3이 정한 동점 가르기)의 첫 항목. 새 정렬 없음. 흔들린 테스트(I-42): QA·Dev·리뷰 CI 실행에서 없음(알려진 둘은 실패하지 않음).

### 7. 남은 위험, 사람이 merge 전에 확인할 것

1. 스위치 기본 꺼짐의 배포 뒤 확인, 여러 파드 실제 동작은 운영·스테이징이 없어 확인 못 함(15장).
2. 로드밸런서 뒤 폴링 지연은 확인 못 함. 폴링마다 열람 기록 한 줄(W-11)이고 보관 기간은 사람 결정 대기(20.2 제안 2).
3. **12b 전까지 `CALLING_ENABLED`를 켜지 않는다.** 카드 위 줄이 "request_call · …"이고 통화 기록 화면·안내가 없다.
4. S-1: 끝난 뒤 요약을 받는 한 번의 폴링이 실패하면 창에 요약이 비어 있음(대화의 요약 알림은 보임).
5. 휴대폰 폭은 CI 데스크톱 크로뮴만(QA와 같음).
6. D-4: 결론 "merge 가능", 사람 결정 항목 없음, QA 결함 0. 12b가 스프린트 마지막 PR(D-6·D-13).

merge 방법: squash 권장(`KAN-56: Call approval card and call window (PR 12a) (#71)` 꼴). merge 뒤: 리드가 이 PR 상태 파일의 "기록할 것"과 아래 9장을 공용 표에 모으고 KAN-56 spec wiki 사본(9.1 한 줄, 9.2 머리 문장, 9.5 표, 9.6 표 아래 두 줄, 변경 이력 한 행)을 고친다.

### 8. CI 실행·리포트 링크

| 무엇 | 링크 |
| --- | --- |
| CI (리뷰 전 head `e0d1479`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49781526245 (`test`, `pg`, `ui`, `allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49781526102 (`build` success) |
| CI (리뷰 커밋 `c6c3142`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49786005958 (`test`, `pg`, `ui` 602 passed — QA 때 601 + 리뷰 화면 테스트 1, `allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49786005982 (`build` success). 이 줄을 더한 커밋도 CI를 다시 확인 |
| main 워크플로 최근 결과 (I-27) | `CI` https://github.com/psk84/sdlc-prototype1/actions/runs/49763548658 · `deploy` https://github.com/psk84/sdlc-prototype1/actions/runs/49765445173 — `889df93` success (그 앞 `6c150a9` 둘 다 success) |
| 테스트 리포트 | CI `allure-report` 잡 산출물 |

### 9. 리드가 기록할 것

| 무엇 | 분류 | 근거 |
| --- | --- | --- |
| Dev 해석 넷과 QA 질문 둘을 spec 9.1·9.2·9.5·9.6에 기록. Dev 해석으로 spec 고친 수 4 | ① 문서 맞춤 | 4장 |
| R-1: 끊기 응답으로 끝날 때 대화 다시 읽기 — 코드는 이미 함, 리뷰가 화면 테스트 더함 | 경미, 고침(테스트) | 2장 |
| R-2: CLAUDE.md "통화 화면 (KAN-56 12a)" 줄 두 마디 | 경미, 고침 | 2장 |
| S-1: 끝난 뒤 요약 폴링 한 번 실패 시 창 요약 빔 | 제안, 기록만 | 2장 |
| 크기: `app/` 386·-11(1.02배), PR 본문 숫자(390·-14)와 조금 다름 — 리뷰 숫자가 실제 | 기록 | D-9, I-41 |
| 12b 전까지 `CALLING_ENABLED=false` | 운영 메모 | 7장 3 |
