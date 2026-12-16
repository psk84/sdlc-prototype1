# KAN-56 리뷰 — PR 12b (통화 기록 화면, 공용 화면 바뀜, 12a 리뷰 S-1)

작성: Review Agent · 2026-12-16 · 기준: spec `docs/specs/KAN-56/spec.md`(G2 위임 통과, `docs/specs/sprint6-g2-review.md` 반영)의 12b 부분(2장 `inbound/web/static/` 줄, 5.3·5.4 응답 모양·열람 기록, 5.7 에러 문구, 6.6 30일 지우기, 8장 폴링, 9.3·9.5·9.6·9.7·9.9, 15장, 16장 `AC27-7` UI 행, 16.1 12b 행, 18장 순서 7), 기획서 S27 `AC27-7`, 정책서 POL-22·38·41·56·62·65와 8장 화면 문구, QA 보고서 `docs/qa/KAN-56/qa-report-12b.md`, 12a 리뷰 `review-12a.md` S-1, 리드 결정 D-12 ①(기록 창 다섯 칸)·③(크기 예외).

## PR 12b KAN-56 PR #72 (`agent/dev-KAN-56-7`, 스프린트 6 마지막 PR)

대상: Dev 커밋 5개(`e9d8599` 기록 화면, `7df0a38` 공용 화면, `873099e` S-1, `4039f55` 브리핑 안내 화면 테스트 맞춤, `1b9f9cb` 상태 파일·CLAUDE.md 줄), QA 커밋 2개(`202e24f` 인수 테스트, `ea30885` 보고서), 리뷰 커밋(아래 8장). base main `1066524`(12a merge), 쌓인 PR 아님, 충돌 없음(GitHub `mergeable_state: clean`). 리드 수정 커밋 없음(I-44). 데이터베이스 바뀜 없음(마이그레이션 없음), 서버 코드는 `notices.py` 한 줄.

### 1. 결론

**merge 가능.** 통화 기록 화면(9.3: 절 자리·제목·설명, 줄의 연습 배지·"{상대} · {용건} · {상태}"·한국 시각, 빈 목록, 더 보기, 기록 창, 지운 통화 안내), 9.5 통화 끝 → 기록 목록 다시 읽기, 9.6 (가)(라) 꼴, 9.9 도구 이름 "전화 걸기"(서버·화면)와 안내 문단, 12a 리뷰 S-1(끝난 뒤 요약 다시 읽기)이 spec대로다. 번호는 기록 창의 번호 칸에만 보이고, 열람 기록은 상세 읽기마다 한 줄·목록은 0이다. `dom.js`로 옮긴 조각 셋은 12a 화면 동작을 바꾸지 않았다(코드 대조 + QA 12a 47개·Dev 12a 화면 테스트가 CI `ui`에서 통과). 차단 0, 주요 0, 경미 2(R-1 사용자를 바꿔도 닫힌 기록 창 DOM에 앞 사용자의 번호·받아쓰기·요약이 남음 — 리뷰가 고침·화면 테스트 더함, R-2 옮긴 자리의 빈 줄 둘 — 리뷰가 고침), 제안 1(S-1). QA 결함 0, QA spec 질문 0(메모 2, 모두 9.3에 기록), 하네스 요청 0. **사람 결정 항목 없음**(D-12 ①·③은 리드가 정함). 크기 `app/` 344줄 추가·60줄 삭제(리뷰 뒤, 예상 197의 **1.75배**, 리드 ③ 크기 예외, 400 안).

**Dev 해석으로 spec을 고친 수: 6** (리드 ①·②, 동작 바뀜 없음 — 코드가 이미 이렇게 함): (가) 기록 창 칸은 5.4 응답에 있는 다섯 칸(D-12 ①), (나) 줄 상태 문구 = 9.4 문구(끝난 까닭 포함), (다) 창은 보기 떠남·사용자 바꿈에 닫힘, (라) 상세 GET 실패 → 문구, 창 안 열림, (마) 열람 기록은 상세 읽기마다 한 줄·목록 0, (바) 공통 조각 `dom.js`. 그 밖에 문서만 맞춘 것: QA 메모 둘(30일 뒤 목록 줄은 남음, 시각 꼴 예), 목록 GET 실패 때 지금 동작, 8장·9.4 끝난 통화 폴링(S-1), 16.1 기존 테스트 셋, 18장 크기 예외. 동작이 바뀐 것은 리뷰 R-1 하나.

### 2. 지적 목록

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 경미 | `app/adapters/inbound/web/static/view-call-records.js` `resetCallRecords`(리뷰 전 `:98-103`), `closeCallDialog` | POL-62(번호는 통화 기록에만, 본인만), KAN-48 사용자 바꿈 때 화면 비우기(`clearScreen`), 12a 통화 창(`renderCall`이 닫을 때 줄을 지움) | 기록 창을 연 채 사용자를 바꾸면 창은 닫히지만 `#call-dialog-card`(번호 칸 포함), `#call-dialog-lines`(받아쓰기), `#call-dialog-summary`, 제목이 숨은 DOM에 그대로 남았다. 새 사용자가 기록을 열기 전까지 앞 사용자의 번호·받아쓰기가 페이지에 있다(화면에는 안 보이고 개발 도구로만 보임). QA 테스트는 새 사용자가 자기 창을 연 뒤만 봐서(그때는 덮어씀) 잡히지 않았다 | 리뷰가 고침: `resetCallRecords`가 창의 제목·카드·받아쓰기·요약을 비움(+4줄). 화면 테스트 `test_user_switch_leaves_no_previous_record_in_closed_dialog` 더함(닫힌 창 `textContent`에 번호·상대 이름 없음, 카드·줄 0, 요약 빔). spec 9.3에 한 마디 기록 |
| R-2 | 경미 | `app/adapters/inbound/web/static/view-approvals.js:57-58`(리뷰 전) | 정리 | `callCard`를 `dom.js`로 옮긴 자리에 빈 줄 둘이 남음 | 리뷰가 고침(-1줄) |
| S-1 | 제안 | `view-call-records.js` `openCallRecord` | spec 9.3 "창은 `GET /v1/calls/{id}`를 한 번 부른다" | 진행 중 통화의 줄을 눌러 연 창은 다시 읽지 않아, 통화가 끝나도 창은 연 때의 받아쓰기 그대로다(목록 줄은 9.5로 바뀜). spec대로이고, 진행 중 통화는 통화 창이 따로 보여 주며, 줄을 다시 누르면 새로 읽는다 | 기록만. spec 9.3에 "열린 창은 다시 읽지 않는다"를 적음 |

리뷰가 더한 테스트는 R-1의 화면 테스트 하나다. 그 밖의 AC 밖 spec 동작(9.3 줄 문구 진행 셋·끝남 아홉·용건 셋, 한국 시각 경계, 더 보기·다시 열기, 닫기·Esc·보기 떠남, 목록·상세 실패, 9.5 기록 보기 열림/닫힘 때 목록 다시 읽기, 9.6 (가)(라) 목록·상세, 9.9 카드 위 줄·활동 기록·안내 순서, S-1 실패·낡은 응답·숨은 탭)은 Dev 16+2개·QA 31개 화면 테스트와 Dev 단위 테스트(`test_call_screen_texts.py`, `test_web_format.py`, `test_guide_numbers.py`, `test_web_static.py`)에 있다.

### 3. 문서 대조표

| spec | 결과 | 확인 |
| --- | --- | --- |
| 2장 바뀌는 파일 (12b) | 맞음 (줄 기록) | 새 `view-call-records.js`, `index.html`, `api.js`, `app.js`, `messages.js`, `styles.css`, `notices.py`. 2장 줄에 없던 `dom.js`(공통 조각), `format.js`(통화 시각), `view-guide.js`(옮긴 `placeBelowTopbar`를 씀)를 2장 줄에 더함(새 파일 아님, `(새)` 표시 없음 — QA 허용 목록 도우미 두 개가 읽는 꼴 그대로) |
| 5.3 목록 | 맞음 | `listCalls(20, cursor)`, 커서는 `encodeURIComponent`, 응답 `items`·`next_cursor` 그대로, 줄에 번호·받아쓰기 없음(5.3에 없음). 순서는 서버 순서 그대로(화면 정렬 없음) |
| 5.4 한 건 | 맞음 (칸 기록) | `getCall(id, 0)` 한 번. 응답에 `opening`·`estimated_cost_won`이 없어 `callCard`가 두 칸을 건너뜀(D-12 ①). 받아쓰기는 정수 `seq`로 정렬 |
| 5.7 에러 문구 | 맞음 | 상세 404 → "통화 기록을 찾을 수 없어요.", 그 밖 → 정책서 8장 공통 문구, `handleError`(기존, `UNAUTHORIZED`는 사용자 다시 정하기) |
| 6.6 30일 지우기 | 맞음 (문구 맞춤) | 목록 줄은 남고 창에 지운 안내, 줄·요약 없음, 정보 칸 "없음", 번호 칸 남음. 9.3 문장을 5.3·6.6의 3과 맞춤(QA 메모 1) |
| 8장 폴링 | 맞음 (S-1 기록) | `needsPoll`: 진행 중이거나, `ENDED`인데 `ENDED`가 담긴 한 건 응답을 아직 못 받았으면 폴링. 끊기 응답(요약 없음) 뒤 읽기가 실패하면 다음 회차, 탭이 숨었으면 보일 때 읽고, 받으면 멈춤. 8장·9.4 아래에 한 줄씩 기록 |
| 9.3 통화 기록 | 맞음 (해석 기록) | `section#call-section`이 `#reminder-section` 다음·`#activity-section` 앞(`test_web_static.py`, QA). 문구 9.3 그대로(`test_call_record_texts_are_spec_9_3_sentences`, 리뷰가 spec 고친 뒤 통과). 줄 `li.call-row[data-call-id]` > 배지(`practice`일 때) + `button.call-open`(`.call-what`, `.call-time`). 상태 문구는 통화 창의 `CALL_STATUSES`·`CALL_TEXTS.ended`(Dev 해석 나). 시각 `formatCallTime`(Intl `ko-KR`, `Asia/Seoul`, 시 0 안 채움, 연도 없음 — 예를 9.3에 기록, QA 메모 2). 창: `side-dialog`, `show()` + 상단 바 아래 위치, 닫기 버튼 초점, Esc, 닫으면 누른 줄로 초점. 보기 떠남·사용자 바꿈에 닫힘(Dev 해석 다). 상세 실패 → `#call-records-notice`, 창 안 열림(Dev 해석 라). 줄을 누를 때마다 상세 한 번(Dev 해석 마). 목록 실패 처리는 지금 동작을 기록(4장). 다섯 칸(D-12 ①) |
| 9.4 상태별 표시 | 맞음 | 줄 문구가 같은 표를 씀. `ENDED` 폴링 "멈춤"의 뜻을 표 아래 한 줄로(S-1) |
| 9.5 다시 읽기 | 맞음 | `hooks.callEnded`가 대화 다시 읽기와 함께 `state.view === "records"`면 `loadCallRecords(null)`. 바뀌는 첫 응답 하나에서만(12a `applyCall`) — S-1 재시도는 상태가 이미 `ENDED`라 두 번 부르지 않음 |
| 9.6 경합 | 맞음 | 목록: `rec.seq`(처음 읽기·더 보기·보기 떠남이 함께 올림) + `state.generation` + `state.view` — (가)(라). 상세: `rec.dialogSeq`(나중에 누른 줄, 닫기·보기 떠남이 올림) + `generation` + `view`. (나)(다)는 기록 화면에 상태를 바꾸는 버튼이 없어 해당 없음(QA와 같음) |
| 9.7 선택자 | 맞음 | 표의 기록 선택자 모두 있음. 테스트는 이 표와 PR "선택자" 표만 씀 |
| 9.8 문구 | 맞음 | 줄 용건·끝난 까닭은 12a 표 그대로(`CALL_PURPOSES`, `CALL_END_REASONS` — 서버 표와 단위 테스트로 같음) |
| 9.9 공용 화면 | 맞음 | `notices.TOOL_LABELS`와 `messages.js` `TOOL_LABELS`에 `request_call: "전화 걸기"`(POL-41 사람이 읽는 도구 이름). 안내 "AI가 하는 일" 끝 문단이 spec 문장 그대로(`test_guide_has_call_line_from_spec_at_end_of_ai_section`이 spec에서 읽어 대조), 절 제목 5개 그대로. 숫자 5·9·8·30은 `call_rules` 상수에서 만들어 대조(`test_guide_numbers.py`) |
| 13장 로그 | 맞음 | 서버 로그 바뀜 없음(`notices.py` 표 한 줄). 화면 JS에 `console` 없음, `innerHTML` 없음 — 모든 값 `textContent`(POL-22) |
| 14장 비기능 | 맞음 | 새 라이브러리 없음. 목록 한 쪽 20 |
| 16장 `AC27-7` UI | 맞음 | `tests/ui/test_ac27_call_records_ui.py`(Dev 16 + 리뷰 1), QA `test_qa_ac27_12b_call_records.py` 23·`test_qa_ac27_12b_shared_and_window.py` 8. 16장 행에 파일 이름 더함 |
| 16.1 12b 행 | 맞음 (행 셋 더함) | `test_tool_labels.py` 7 → 8, `test_guide_has_no_other_numbers` 숫자 집합(16.1 그대로). 16.1에 없던 셋(`test_tool_labels_cover_registered_tools`, `test_guide_has_brief_and_push_lines_from_spec`, `test_guide_tells_brief_rule_and_push_storage`)을 행으로 더함(I-28). 셋 모두 뜻이 그대로임을 diff로 확인(QA 3장과 같음: 같음 비교 유지, 자리만 한 칸 앞, 끝 줄은 새 테스트가 고정) |
| 18장 순서 7 | 맞음 | 9.3, 9.9, 16.1 12b 행 + 12a 리뷰 S-1(18장 행에 더함). 커밋 경계 기록 화면 / 공용 / S-1 |
| 크기 (D-9, I-29, I-41) | 400 안, 리드 ③ 예외 | 테스트를 뺀 `app/` **339줄 추가, 59줄 삭제**(Dev, `git diff --numstat origin/main...HEAD -- app/`) → 리뷰 뒤 **344 추가, 60 삭제**. spec 예상 약 197 → **1.72배**(Dev) / **1.75배**(리뷰 뒤). 1.5배를 넘어 리드 ③ 크기 예외(D-12). 큰 곳 `view-call-records.js` 172(예상 130), `dom.js` +64(옮김, 다른 파일 -51), `app.js` 24, `messages.js` 17, `index.html` 19. 18장에 기록 |

#### 15장 운영 환경에서 달라지는 것 (I-45)

| 항목 | 12b에서 | 결과 |
| --- | --- | --- |
| 스위치 | 바뀜 없음. 꺼진 배포에는 통화가 생기지 않아 기록 목록은 빈 목록("아직 건 통화가 없어요.") — 기록 절과 안내 문단은 스위치와 상관없이 보임(9.3·9.9가 스위치 조건을 두지 않음). 배포 뒤 사람 확인은 운영 환경 없음 | 맞음 / 남은 위험 1 |
| 통화 작업 | 바뀜 없음. 화면 테스트는 `run_due()` 직접 | 맞음 / 남은 위험 1 |
| 한 통 규칙 | 12b 범위 아님 | 해당 없음 |
| 30일 지우기 | 화면: 지운 뒤 줄은 남고 창에 안내(QA, SQLite, `purge()` 직접). PostgreSQL 동시 지우기는 spec대로 따로 확인 안 함 | 맞음 |
| `place` 실패 | 줄 문구 `PLACE_FAILED`(QA가 응답을 정해 봄). 실제 어댑터는 다음 스프린트 | 맞음 |
| 시간대 | 줄 시각은 브라우저 시간대와 상관없이 `Asia/Seoul`(Intl `timeZone`). 단위 테스트(KST 자정 넘김·연도 넘김), QA(UTC 16:00 → 다음 날 오전 1:00) | 맞음 |
| 진행 폴링 | S-1 재시도는 실패·숨은 탭일 때만 한 회차씩(2초, 겹침 없음), `ENDED` 한 건 응답을 받으면 멈춤 — 끝없는 폴링 없음(4장 리드 확인). 로드밸런서 뒤 운영 지연은 확인 못 함 | 맞음 / 남은 위험 2 |

### 4. QA spec 질문·메모와 Dev 해석 처리

| # | 질문·해석 | 결정 | 반영 위치 |
| --- | --- | --- | --- |
| D-12 ① | 기록 창 "9.1과 같은 칸"이지만 5.4 응답에 `opening`·`estimated_cost_won` 없음 | 리드 결정: 5.4 응답의 다섯 칸만, API 그대로. 두 칸이 필요하면 5.4에 더하는 것은 후속 후보 | spec 9.3 창 칸 줄 |
| Dev 나 | 줄 "상태 문구" = 9.4 문구(끝남은 끝난 까닭 포함) | 받아들임. 통화 창과 같은 표라 문구가 하나로 유지됨 → ① | spec 9.3 줄 설명 |
| Dev 다 | 창은 기록 보기를 떠날 때·사용자 바꿀 때 닫힘 | 받아들임. 창은 기록 보기의 일부이고 사용자 바꿈은 9.5 "창 닫음"과 같은 꼴. 사용자 바꿈 때 내용도 지우도록 리뷰가 보강(R-1) → ② | spec 9.3 창 줄 |
| Dev 라 | 상세 GET 실패 → `#call-records-notice` 문구, 창 안 열림 | 받아들임. 9.3이 둔 `#call-records-notice`(`role="alert"`)를 쓰고, 빈 창을 여는 것보다 낫다 → ② | spec 9.3 창 줄 |
| Dev 마 | 줄을 누를 때마다 상세 한 번(열람 기록 1줄), 목록은 0 | 받아들임. 5.4 "200마다 한 줄", W-10 목록 없음 그대로 → ① | spec 9.3 창 줄 |
| Dev 바 | 공통 조각 셋을 `dom.js`로 | 받아들임. 보기끼리 가져오지 않는 기존 구조. 12a 동작 바뀜 없음(5장) → ② | spec 9.3 끝 줄, 2장 |
| QA 메모 1 | "30일 지난 기록은 안 보임"은 spec과 다름 — 목록 줄은 남음 | spec(5.3·6.6의 3)대로가 맞음. 9.3 문장을 그와 맞춤 → ① | spec 9.3 30일 줄 |
| QA 메모 2 | 시각의 한 자리 시 꼴 | 코드: 0을 채우지 않음(`hour: "numeric"`), 자정은 "오전 12:00". 예를 9.3에 → ① | spec 9.3 줄 설명 |
| QA 남은 위험 1 | 목록 GET 실패 때 무엇을 보이나 | 코드: `#call-records-notice`에 문구, 앞서 읽은 줄 그대로(처음이면 줄·빈 목록 문구 없음), 더 보기는 커서 그대로라 다시 누를 수 있음, 다시 열면 문구 지우고 처음부터. 활동 기록 칸(`view-activity.js`)과 같은 꼴이라 깨진 동작 아님 → 지금 동작 기록(①), 코드 고침 없음. Dev 화면 테스트 `test_list_failure_shows_notice_and_next_open_clears_it`가 있음 | spec 9.3 목록 실패 줄 |
| Dev | spec 16.1에 없는 기존 테스트 셋 바뀜 | 리드 수락. 16.1에 행 셋 → ① | spec 16.1 |

QA 하네스 요청 없음. Dev가 쓴 CLAUDE.md 줄은 5장에서 확인.

### 5. 리드가 짚은 것

| 확인할 것 | 결과 | 근거 (코드·테스트) |
| --- | --- | --- |
| `dom.js` 옮김(`placeBelowTopbar`, `callCard`, `callLineItem`)이 12a 화면 동작을 바꾸지 않음 | 바뀜 없음 | `placeBelowTopbar(dialog)`: 계산식 그대로, 대상 창만 인자로(안내 창은 `el.guideDialog`를 넘김). `callLineItem`: 옛 `lineItem`과 글자까지 같음. `callCard`: 하나만 다름 — 값이 `undefined`인 칸을 건너뜀(`estimate`는 `estimated_cost_won`이 `undefined`일 때). 승인 응답(5.1)은 `opening`·`estimated_cost_won`을 늘 주므로 승인 카드는 일곱 칸 그대로. CI `ui`에서 QA 12a 47개, Dev·리뷰 12a 화면 테스트, 안내 창 위치(`test_qa_ac20_5c_layout.py`) 통과(651 passed) |
| 번호는 기록 창의 번호 칸에만 | 맞음 | 목록 응답(5.3)에 번호 칸 없음 → 줄에 없음. 창은 `callCard`의 `dd[data-field="phone"]`에만, 제목은 상대 이름. 사용자를 바꾸면 닫힌 창에서도 지움(R-1). QA `test_ac27_7_phone_number_only_in_dialog_phone_field`(번호 칸을 뺀 기록 보기·창에 번호 꼴 0) |
| S-1 고침이 맞고 끝없는 폴링이 없음 | 맞음 | `endRead`는 창 상태가 `ENDED`이고 그 폴링 응답도 `ENDED`일 때만 참. 폴링으로 끝나면 그 응답에서 바로 참 → 멈춤(전과 같음). 끊기 응답으로 끝나면 다음 폴링 하나가 `ENDED`를 받으면 멈춤(서버 상태는 되돌지 않음). 실패만 2초 뒤 다시(진행 중 폴링의 실패 처리와 같은 꼴), 숨은 탭은 멈췄다가 보일 때 한 번. 닫기·사용자 바꿈은 `closeCall`로 폴링을 끊음. `callEnded`는 처음 바뀌는 응답에서만 부름(대화·목록을 두 번 읽지 않음). Dev 2개·QA 3개 화면 테스트가 요약 뒤 폴링 0을 봄 |
| CLAUDE.md "가짜 어댑터 사용법" 새 줄 | 7장 표에 있음(3장 아님, I-39), 정확함 | 줄은 `## 7. 코드 구조` 아래 `### 가짜 어댑터 사용법 (테스트)` 표. 코드와 대조: `ask_call` → `decide_via_api(..., "ONCE")` → `run_calls(live_server, 11)`(`answer` 11초), 통화 id는 승인 항목 `call.id`, `live_server.clock`(`FixedClock`)·`container.calls.purge(now)`, `#tab-records`, 목록 `GET /v1/calls?limit=20`(`PAGE_SIZE = 20`), 상세 `GET /v1/calls/{id}?after_seq=0`(`getCall(id, 0)`), 통화 창 첫 폴링도 `after_seq=0`이라는 주의, `CallAccessLogRow` 위치 — 모두 맞음. 고칠 것 없음 |
| 모델 이름 없음 | 맞음 | diff의 앱·테스트·문서에 모델 이름 없음(커밋 꼬리말의 공동 작성자 줄뿐, 이 repo의 기존 규칙) |
| 연습 어댑터만 | 맞음 | 화면 테스트는 `live_server_calling`(기본 `PracticeTelephony`). 줄마다 "연습 통화" 배지, 설명·안내에 "연습"(POL-65). 외부 호출·키 없음 |
| 흔들린 테스트 | 없음 | head `ea30885` CI `ui` 651 passed·실패 0. 알려진 둘(`test_qa_ac15_activity.py::test_ac15_4_conversation_scope_shows_scope_prefix`, `tests/api/test_stream_messages.py::test_stream_end_log_has_counts_only`)은 Dev·QA·리뷰 CI 어디서도 실패하지 않음 |
| D-6·D-13 | 조건 채움(리뷰 쪽) | 결론 "merge 가능", 사람 결정 항목 없음, QA 결함 0, CI 통과(8장), 충돌 없음. merge는 D-13 분석 에이전트의 "이상 없음, merge 해도 됨" 뒤 |

### 6. 테스트 숫자 (리뷰가 직접 실행)

```bash
uv run pytest -m "not ui and not perf and not pg" --cov --cov-fail-under=85
                                                   # 리뷰 전 head ea30885: 3756 passed, 3 skipped, 1091 deselected, 커버리지 99.54%
uv run pytest -m "not ui and not perf and not pg"  # 리뷰 고친 뒤: 3756 passed, 3 skipped, 1092 deselected (리뷰 화면 테스트 1개가 deselected에 더해짐)
uv run pytest -q tests/unit/test_call_screen_texts.py tests/unit/test_guide_numbers.py \
  tests/acceptance/test_qa_kan48_6b2_static.py tests/acceptance/test_qa_ac20_5b_design_tokens.py \
  tests/api/test_web_static.py tests/unit/test_tool_labels.py      # 144 passed (spec 2장·9.3·9.9를 읽는 테스트, spec 고친 뒤)
uv run pytest -m ui --collect-only -q tests/ui/test_ac27_call_records_ui.py   # 17 (Dev 16 + 리뷰 1)
uv run ruff check . && uv run ruff format --check .  # 통과
```

숫자는 Dev(1060 deselected는 QA 화면 테스트 31개 전)·QA와 같다(새 테스트는 모두 `ui`라 deselected). 건너뜀 3개는 원래부터 있는 실제 API 키 없는 `live` 테스트. 새 테스트에 skip·xfail 없음.

이 세션은 브라우저를 받을 수 없어 화면 테스트는 CI `ui`로 판단한다(리드 메모, I-42). 서비스 CI는 PR 브랜치 push로만 돌아 바뀐 화면 테스트 파일만 먼저 돌리기는 하지 못했다(QA와 같음). 리뷰가 더한 화면 테스트는 리뷰 커밋의 CI `ui`로 확인(8장).

I-31(uuid `id`로 순서 정하기): 기록 줄은 서버 순서(`placed_at`·`id` 내림차순, 5.3이 정한 동점 가르기), 창의 받아쓰기는 정수 `seq`. 새 정렬 없음. QA 도우미·테스트에도 `id` 정렬 없음.

### 7. 남은 위험, 사람이 merge 전에 확인할 것

1. 스위치 기본 꺼짐의 배포 뒤 확인, 여러 파드 실제 동작은 운영·스테이징이 없어 확인 못 함(15장). 12b로 통화 카드·창·기록·안내가 모두 생겼지만 연습 어댑터뿐이라 **실제 통화 어댑터 전까지 `CALLING_ENABLED=false` 권장**(Dev·QA 운영 메모와 같음).
2. 로드밸런서 뒤 폴링 지연은 확인 못 함. 폴링·기록 창 열기마다 열람 기록 한 줄(W-11), 보관 기간은 사람 결정 대기(20.2 제안 2).
3. 휴대폰 폭은 CI 데스크톱 크로뮴만(QA와 같음).
4. 후속 후보: 기록 창에 첫 문장·예상 시간·비용을 보이려면 5.4 응답에 `opening`·`estimated_cost_won`을 더하는 spec 바뀜(D-12 ①). 기록 창은 열 때 한 번만 읽음(S-1, spec대로).
5. 스프린트 마지막 PR: merge는 D-6 사전 허락(켜짐) + D-13 분석 에이전트 "이상 없음, merge 해도 됨" 뒤.

merge 방법: squash 권장(`KAN-56: Call records screen and shared screen changes (PR 12b) (#72)` 꼴). merge 뒤: 리드가 이 PR 상태 파일의 "기록할 것"과 아래 9장을 공용 표에 모으고 KAN-56 spec wiki 사본(2장 화면 줄, 8장 한 문장, 9.3, 9.4 표 아래 한 줄, 16장 `AC27-7` UI 행, 16.1 행 셋, 18장 순서 7·크기 줄, 변경 이력 한 행)을 고친다. Jira KAN-56 완료 전환.

### 8. CI 실행·리포트 링크

| 무엇 | 링크 |
| --- | --- |
| CI (리뷰 전 head `ea30885`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49808205582 (`test` 3756 passed·3 skipped, `pg` 439 passed, `ui` 651 passed, `allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49808205393 (`build` success) |
| CI (리뷰 커밋 `cfa2bcf`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49815183295 (`test` 3756 passed·3 skipped, `pg`, `ui` 652 passed — 651 + 리뷰 화면 테스트 1, 실패 0, `allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49815183532 (`build` success). 이 줄을 더한 커밋도 CI를 다시 확인 |
| main 워크플로 최근 결과 (I-27) | `CI` https://github.com/psk84/sdlc-prototype1/actions/runs/49790519350 · `deploy` https://github.com/psk84/sdlc-prototype1/actions/runs/49792606476 — `1066524` success (그 앞 `889df93` 둘 다 success) |
| 테스트 리포트 | CI `allure-report` 잡 산출물 |

### 9. 리드가 기록할 것

| 무엇 | 분류 | 근거 |
| --- | --- | --- |
| D-12 ① 기록 창 다섯 칸을 spec 9.3에 기록. 5.4에 `opening`·`estimated_cost_won` 더하기는 후속 후보 | ① 문서 맞춤 (리드 결정) | 4장 |
| Dev 해석 다섯(줄 상태 문구, 창 닫힘, 상세 실패, 열람 기록, `dom.js`)과 QA 메모 둘, 목록 실패 지금 동작을 spec 9.3에 기록. Dev 해석으로 spec 고친 수 6 | ①·② | 4장 |
| 12a 리뷰 S-1 고침을 8장·9.4·18장 순서 7에 기록 | ① | 3장 |
| spec 16.1에 12b 기존 테스트 셋 행 | ① | 3장 |
| 크기: `app/` 339·-59(Dev, 1.72배) → 리뷰 뒤 344·-60(1.75배), 리드 ③ 크기 예외, 18장에 기록 | ③ | D-9, I-41 |
| R-1: 사용자 바꿈 때 닫힌 기록 창의 앞 사용자 번호·받아쓰기·요약 지움 + 화면 테스트 | 경미, 고침 | 2장 |
| R-2: `view-approvals.js` 빈 줄 | 경미, 고침 | 2장 |
| S-1: 기록 창은 열 때 한 번만 읽음 | 제안, 기록만 | 2장 |
| 실제 통화 어댑터 전까지 `CALLING_ENABLED=false` | 운영 메모 | 7장 1 |
