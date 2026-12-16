# KAN-54 리뷰 — PR 11b (아침 브리핑 설정 화면, 이용 안내, KAN-55 후속 R-7·본 알림 정리, 11a 리뷰 R-3)

작성: Review Agent · 2026-12-16 · 기준: spec `docs/specs/KAN-54/spec.md`(G2 위임 통과, `docs/specs/sprint6-g2-review.md` 반영)의 11b 부분(17장 6번째 줄: 8.1 브리핑 묶음·8.6·8.8, 8.11, 그리고 8.7·8.9·8.10, 14장, 15장 `AC25-5` 화면 행, 15.1), KAN-55 spec `docs/specs/KAN-55/spec.md` 6.1~6.4(`AC26-7`·`AC26-8`)·11장·11.1, 11a 리뷰 `docs/review/KAN-54/review-11a.md` R-3·R-4, 기획서 S25 `AC25-5`·S26 `AC26-7`·`AC26-8`, 정책서 POL-40·POL-67·POL-17과 8장 화면 문구, QA 보고서 `docs/qa/KAN-54/qa-report-11b.md`.

## PR 11b KAN-54 PR #69 (`agent/dev-KAN-54-11b`, 중간 화면 PR)

대상: Dev 커밋(`19e631e` 브리핑 칸 + R-3, `5688458` 이용 안내, `035a788` KAN-55 후속, `ca8e7ea`·`a3c62dd` 상태 파일, `e3cfc11` 기존 화면 테스트 둘 준비 바꿈, `8e9ba96` CI 기록), QA 커밋 3개(`c59467d` 인수 테스트, `c9cf39a` QA 테스트 고침, `3c676a7` 보고서·상태), 리뷰 커밋(`65164d9` R-1 코드 고침·화면 테스트, spec Review 정리 R-1~R-3, 그리고 이 보고서 커밋). base main `1ea4d36`(8b #68), 쌓인 PR 아님, 리뷰 동안 main은 움직이지 않음. 리드 수정 커밋 없음(I-44). 범위 밖(지적하지 않음): 앱 밖 알림 칸(11a, merge됨), 서버 브리핑(8a·8b, merge됨), PR #70(KAN-55 4b, 평가 세트·`CLAUDE.md`, 이 PR과 파일이 겹치지 않음).

### 1. 결론

**merge 가능.** 아침 브리핑 묶음(8.1 자리·선택자·13개 시각, 8.6 GET·PUT·서버 값으로만 그리는 상태 글자·저장 중 잠김·실패 문구·앱 밖 알림 안내), 이용 안내 두 줄(8.8, 숫자 5 대조), 다시 읽기(8.9), 경합 (가)·(다)(8.10), KAN-55 R-7 기준 목록 읽기(6.1·6.4 (가)), 본 알림 정리(6.2·6.4 (다)), 11a 리뷰 R-3이 spec대로다. 차단 0, 주요 0, 경미 2(R-1은 리뷰 커밋에서 코드·화면 테스트·spec을 고침, R-2는 spec 문구 정리), 제안 2(R-3·R-4, spec에 기록만). 크기는 `app/` 200줄(Dev, 예상 181의 1.10배), 리뷰 고침 뒤 198줄(1.09배)로 400 미만. QA 결함 0, spec 질문 0, 하네스 요청 0. 사람 결정 항목 없음.

리드 질문 "QA 남은 위험 1(8.10 (다) 깃발 하나)": **진짜 결함으로 보고 고쳤다(R-1).** 첫 GET 전에 한 입력만 바꾸고 저장하면 건드리지 않은 다른 입력의 기본값이 저장돼, 사용자가 손대지 않은 서버 설정이 바뀐다(켜짐 → 꺼짐, 또는 07:30 → 08:00). Dev 테스트 `test_late_read_does_not_overwrite_edited_inputs`가 바로 그 결과(서버 켜짐 09:30 → 시각만 10:00으로 바꿔 저장 → 꺼짐 10:00)를 기대로 굳혀 두고 있었다. 고침은 깃발을 입력마다 따로 두는 것(`view-notify.js` +14 −16)으로 작고 분명히 맞으며, spec 8.10 (다)의 뜻("사용자가 편집 중인 값을 덮지 않음")은 그대로이고 문구만 입력마다로 좁혔다.

**Dev 해석으로 spec을 고친 수: 7** (R-2: 8.1 라벨 글자 자리 id, 8.6 안내 조건, 8.6 첫 GET 전 기본값·GET 실패, 8.6 저장 중 버튼 잠김·늦은 GET 버림, KAN-55 6.1-4·6.4 (가) 고른 대화 비교, KAN-55 6.1 `AC26-7` 404 가로채기, R-3: 8.5 11a R-3 고친 방식). 모두 동작은 그대로이고 코드가 이미 하는 일을 적음. 테스트 쪽 기록(15.1 `test_ac20_5`, KAN-55 11.1 QA 알림 칸 테스트)은 Dev 해석 수에 넣지 않았다. R-1은 동작을 바꾼 리뷰 고침이라 따로 센다.

### 2. 지적 목록

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 경미 | `app/adapters/inbound/web/static/view-notify.js:42`~`43`·`:289`~`295`, `tests/ui/test_ac25_brief_settings.py:308` | spec 8.6·8.10 (다), POL-67(설정은 사용자가 정함), QA 11b 남은 위험 1 | `brief.dirty` 하나가 두 입력을 함께 봐, 첫 `GET v1/morning-brief` 응답 전에 한 입력만 건드리면 GET 응답이 두 입력 모두를 덮지 않는다. 그대로 저장하면 건드리지 않은 입력의 기본값(꺼짐 또는 `08:00`)이 PUT으로 가 서버 설정이 사용자 뜻과 다르게 바뀐다. 상태 글자(서버 값 켜짐)와 체크 상자(꺼짐)가 엇갈려 보이긴 하지만 창이 좁아(첫 GET 동안) 사용자가 알아채기 어렵다. Dev 화면 테스트가 이 결과를 기대로 적어 두었다 | **고침(리뷰 커밋 `65164d9`)**: `dirty`를 `{enabled, time}`으로, 각 입력의 `change`가 자기 깃발만 켜고 `showBrief`가 건드리지 않은 입력만 서버 값으로 채움. 저장 성공·`resetBrief`는 둘 다 끔. Dev 테스트 기대 바꿈(시각만 바꿈 → 체크 상자는 서버 켜짐, 저장 뒤 서버 `{true, "10:00"}`), 반대쪽 테스트 `test_late_read_keeps_checked_box_and_fills_untouched_time` 더함(체크만 → 시각은 서버 `07:30`). QA `test_ac25_5_late_read_does_not_overwrite_inputs_being_edited`는 체크 상자를 보지 않아 그대로 통과. spec 8.10 (다) 문구(Review 정리 PR 11b R-1) |
| R-2 | 경미 | `docs/specs/KAN-54/spec.md` 8.1·8.6·15.1, `docs/specs/KAN-55/spec.md` 6.1·6.4·11.1 (`index.html:125`~`126`, `view-notify.js:285`·`:326`, `view-chat.js:321`, `tests/ui/test_ac20_design.py:481`, `tests/ui/test_qa_ac21_6b2_reminder_section.py:524`) | spec 8.1·8.6·8.7·15.1, KAN-55 6.1·6.4·11.1(I-28), PR 본문 "spec과 다르게 한 점" 1~5 | spec이 정하지 않았거나 문구가 코드 구조와 어긋난 곳을 Dev가 해석했다(6장 표). 기존 테스트 둘의 준비가 바뀌었는데 15.1·11.1에 행이 없었다 | **spec 고침(리뷰 커밋, Review 정리 PR 11b R-2)**: 코드가 하는 일을 적음, 15.1·11.1에 행. 테스트는 Dev·QA에 이미 있음 |
| R-3 | 제안 | `app/adapters/inbound/web/static/app.js:309`~`315`, `view-chat.js:117`~`131` | spec 8.5·W-22, 11a 리뷰 R-4 | 워커 메시지로 연 대화가 404이면 `#notice`에 `CONVERSATION_NOT_FOUND` 문구, 열려 있던 대화도 닫히고 목록만 다시 읽어 대화가 하나도 열리지 않는다. 주소 질의 경로는 첫 대화로 간다. 리드 지시대로 코드는 그대로 | **spec에 지금 동작 기록**(8.5, Review 정리 PR 11b R-3). 바꿀지는 정하지 않음. 11a R-3 고친 방식도 8.5에 적음 |
| R-4 | 제안 | `app/adapters/inbound/web/static/view-notify.js:326` | spec 8.6·8.10 (가) | 저장 때 읽기 순번을 올려 앞서 보낸 GET을 버리므로, 첫 GET 응답 전에 저장했다가 실패하면 `#brief-state`는 빈 채로 남는다(입력값 그대로, 다시 저장하거나 다시 열면 채워짐). 서버 값과 다른 것을 그리지는 않아 I-23은 지킴. 창이 아주 좁다 | 기록만(spec 8.6 11b 실제 셋째 줄) |

### 3. 문서 대조표

| spec 절 | 결과 | 근거 |
| --- | --- | --- |
| 2장 바뀌는 파일·의존 방향 | 맞음 | 11b 몫: `index.html`·`view-notify.js`·`messages.js`·`api.js`·`dom.js`·`app.js`·`styles.css`·`view-chat.js`·`view-reminders.js`·`format.js`. 새 정적 파일 없음(QA 허용 목록 그대로). `view-notify.js`는 `api`·`dom`·`messages`·`state`만, `view-reminders.js`는 `format`을 더 가져옴(보기 파일끼리 가져오지 않음, `test_web_module_wiring.py` 통과). 서버 코드·마이그레이션 변경 없음. 모델 이름·비밀값 없음 |
| 4.4 `GET`·`PUT /v1/morning-brief` (화면이 쓰는 계약) | 맞음 | `api.js` `getMorningBrief`·`saveMorningBrief(enabled, time)` 몸통 `{enabled, time}`. 400·500·401은 `handleError`(정책서 8장 문구) |
| 8.1 배치와 선택자 | 맞음 (R-2 spec 정리) | `#notify-section` 안 `.notify-push` 다음 `.notify-brief` `role=group` `aria-labelledby=brief-title`, `#brief-enabled`·`#brief-time`(13개, `value` = 글자, 서버 `BRIEF_MINUTE_*` 대조 테스트)·`#brief-save type=button`·`#brief-state role=status`·`#brief-notice role=alert hidden`. 라벨 글자 자리 `#brief-enabled-text`·`#brief-time-label` |
| 8.5 알림을 눌러 대화로 (11a R-3) | 맞음 (R-3 spec 기록) | `start()`가 처음에 세대와 질의 id를 잡고 비움, `Promise.all` 뒤 세대가 다르면 끝, 첫 대화 고르기도 세대 비교. 사용자가 바뀌면 누구도 그 id를 열지 않음(앞 사용자의 것). Dev `test_query_conversation_not_opened_for_user_changed_during_first_read`, QA `test_r3_…`(`GET …/A/messages` 0번). 401로 다시 ID를 넣는 경우도 같은 규칙(질의 id를 열지 않음)이라 받아들임 |
| 8.6 아침 브리핑 설정 | 맞음 (R-1 고침, R-2 spec 정리, R-4 기록) | 시작·사용자 바꾸기 때 GET, 상태 글자는 `brief.data`(서버 값)로만, 저장은 세 컨트롤을 막고 PUT, 응답으로 다시 그림, 실패는 `#brief-notice`에 `messageFor`·입력 그대로. 안내는 저장 뒤·켜짐·`off`일 때만 |
| 8.7 문구 | 맞음 | `NOTIFY_TEXTS` 한곳, `test_brief_texts_match_spec_sentences`가 spec 백틱 문장과 대조 |
| 8.8 이용 안내 | 맞음 | 두 줄 spec 글자 그대로 각 섹션 끝, `test_guide_numbers.py`가 5 = `PUSH_MAX_PER_USER`, 숫자 집합에 5 더함 |
| 8.9 다시 읽는 목록 | 맞음 | 저장은 다시 읽지 않음(QA `test_ac25_5_save_does_not_reread`), 사용자 바꾸기 → `resetBrief` + `start()`의 `loadBrief` |
| 8.10 경합 | 맞음 (R-1 고침) | (가) `brief.seq` + `state.generation`, 저장 때도 순번 올림. (나) 해당 없음. (다) 입력마다 깃발(리뷰 고침 뒤). (라) 11a 그대로, `start()`는 R-3 |
| 8.11 KAN-55 후속 → KAN-55 6.1 R-7 | 맞음 (R-2 spec 정리) | 목록 응답 전(`messagesLoadedFor !== conversationId`)이고 대화가 있을 때만, 스트림 POST·초안 전에 `listMessages` 한 번, `knownIds`에만 넣고 `state.messages`는 그대로. 실패는 기존 `catch`(401 대화 상자, 404 `forgetConversation`, 그 밖 알림 줄), 입력 그대로, `finally`가 `endSend`. 새 대화를 만든 경우·목록이 온 경우 추가 읽기 없음 |
| KAN-55 6.2 본 알림 정리 | 맞음 | `rem.seen` `Map(key → firedMs)`, 차례 검사 뒤 새것을 세고 표시를 계산한 다음 `pruneSeen(rem.seen, data.now, 120000)`. `firedMs < now − keep`만 지움(경계 남김), `now`를 못 읽으면 아무것도 안 지움. 배지는 다시 세지 않음. `resetReminders`는 새 `Map` |
| KAN-55 6.3·6.4 | 맞음 (R-2 spec 정리) | 다시 읽기 없음. (가) 고른 대화 비교, (다) 버린 응답은 정리 전에 `return`(QA `…dropped_out_of_order_response…`) |
| 12장 로그 | 맞음 | 서버 변경 없음. `static/`에 `console.` 호출 없음(grep) |
| 13장 비기능 | 해당 없음 | 새 API 없음 |
| 14장 운영 환경에서 달라지는 것 | 아래 표 | |
| 15장 `AC25-5` 화면 | 맞음 | Dev `tests/ui/test_ac25_brief_settings.py` 16개(리뷰 뒤 17), QA `tests/ui/test_qa_ac25_11b_brief_screen.py` 20개. 5장 |
| KAN-55 11장 `AC26-7`·`AC26-8` | 맞음 (R-2 spec 정리) | Dev `test_ac26_7_send_right_after_select.py` 5개·`test_ac26_8_seen_pruning.py` 1개·`tests/unit/test_web_seen.py` 4개(CI `test`에서 Node로 실제 실행), QA 14개 |
| 15.1 / KAN-55 11.1 기존 테스트 영향 | 맞음 (R-2 spec 정리) | `test_guide_numbers.py` 기대 바뀜(15.1에 있음). `test_ac20_5_keyboard_only` Tab 한도, QA 알림 칸 대비 테스트 가짜 응답: 행이 없어 더함 |
| 17장 11b 행 | 맞음 | 담는 것·AC 그대로, 커밋 경계 브리핑 칸 → 이용 안내 → KAN-55 후속. 8b·11a merge 뒤 시작 |
| 18장 W-15·W-19 | 맞음 | 브리핑 메시지는 다음 대화 다시 읽기 때 보임(새 폴링 없음), 이용 안내에 "AI가 아니라 정해진 규칙" |
| POL-40·POL-67·POL-17·정책서 8장 | 맞음 | 이용 안내 데이터 줄, 설정은 사용자 자신 것만(`X-User-Id`, QA 다른 사용자 테스트), 로그 없음, 오류 문구는 `messageFor` |
| **크기** (D-9, I-29, I-41) | 400 미만 | 테스트를 뺀 `app/` 변경: Dev **200줄**(+184 −16, 10개 파일, `git diff --numstat origin/main...HEAD -- app/`), spec 예상 약 181, **배수 1.10배**. 리뷰 고침 뒤 **198줄**(+182 −16, 1.09배). 늘어난 곳: `view-notify.js` +104 −1(예상 75: 순번·깃발, 저장 잠김, 안내 조건), 나머지는 예상 이하(`index` 8/14, `messages` 12/20, `api` 7/8, `app` 13/6 — R-3 몫, `styles` 10/10, `view-chat` 8/12, `view-reminders` 12/18, `format` 14/12) |

**14장 운영 환경에서 달라지는 것 (I-45)**

| 항목 | 11b 대조 |
| --- | --- |
| 로그 수준 | 해당 없음(서버 변경 없음). 화면 콘솔 로그 없음 |
| 비용 드는 호출 | 맞음: 화면 테스트는 `FakeLlm`·`FakePush`·가짜 구독·가짜 스트림만 |
| 백그라운드 작업과 DB 연결 | 해당 없음(8b). 화면 테스트는 `run_due()` 직접 |
| 격리 수준과 경합 | 해당 없음(서버). 화면 경합은 8.10·KAN-55 6.4 |
| 여러 파드 | 해당 없음 |
| 접근 로그 | 해당 없음(새 경로 없음) |
| HTTPS | 확인 못 함(사람, SQ-4). 브리핑 칸은 `unsupported`에서 안내를 붙이지 않음(코드 `view-notify.js:285`, QA 테스트) |
| 나가는 길(egress) | 확인 못 함(사람, SQ-5), 화면과 무관 |
| 비밀값 | 해당 없음. 키 없는 서버(`unavailable`)에서 안내를 붙이지 않음 |

### 4. 경합·실패 경로 (I-16, I-21, I-30)

- 같은 칸을 갱신하는 요청이 둘 이상인 꼴: `GET v1/morning-brief`(시작·사용자 바꾸기)와 `PUT`. (가) 역순: 순번과 세대(Dev `test_late_brief_read_of_previous_user_is_dropped`, QA `…late_brief_read_of_previous_user_is_not_drawn`). 저장이 앞선 GET을 버림(Dev 테스트 있음, 경계는 R-4). (나) 해당 없음. (다) 편집 중 늦은 GET: 리뷰 고침 뒤 입력마다(Dev 두 테스트, QA 하나). (라) 사용자 바꾸기 직후: `resetBrief`가 순번을 올리고 기본값으로.
- 기준 목록 읽기(R-7): 읽는 동안 다른 대화(Dev `test_baseline_read_dropped_when_other_conversation_chosen`, QA), 사용자 바꾸기(QA, 서버 저장 0), 실패 500·404·401(Dev·QA). (나) 기준 읽기 중 `selectConversation` 응답: 화면 목록과 `knownIds`가 따로라 같은 뜻.
- 폴링: 버린 응답은 정리에 쓰지 않음(QA), 숨김 뒤 `since`가 오래돼 서버가 다시 준 알림은 세기 뒤 정리라 새것이 아님(QA).
- 덜 입력된 값: 체크만·시각만(위 (다)). 요청 중 다른 동작: 저장 중 세 컨트롤 잠김(Dev·QA). 성공 뒤 후속 요청 실패: 저장은 후속 요청이 없음.
- (I-15·I-31) uuid `id`로 순서를 정하는 정렬: 새 앱 코드·도우미·테스트에 없음(diff grep). `seen`은 `Map` 키 조회만.
- (I-22) 측정·성능 테스트 없음.

### 5. 테스트 읽기

- Dev·QA 화면 테스트는 Then을 실제 값으로 본다: 체크 상자·선택값·`disabled`, 상태 글자 전문, 가로챈 요청(메서드·`X-User-Id`·PUT 몸통 전체), 서버 `GET /v1/morning-brief`, 서버 메시지 수, 배지 수·`.is-new` 수. 건너뛰기·xfail 없음(diff 전체 확인). 없음을 보는 테스트만 `wait_for_timeout`.
- 가짜가 가리는 것: 앱 밖 알림 상태는 `install_fake_push`의 가짜 권한·구독(11a와 같음). 브리핑 보내기는 `run_due()` 직접 호출(확인 작업 주기는 8b). `AC26-7` 404는 실제 서버에 대화 지우기가 없어 가로채기로 만든다(받아들임, KAN-55 6.1 표에 적음).
- AC 밖 spec 동작(I-16): GET 실패(Dev·QA), 저장 실패 500·400, 저장 뒤 안내 지움, 안내 `on`·`unavailable`·`unsupported`, 저장 뒤 앱 밖 알림 켜고 끄기, 키보드(QA), 13개 시각과 서버 상수(Dev 정적), 이용 안내의 5 = 실제 등록 상한(QA). 첫 GET 전 체크만 바꿈은 테스트가 없어 리뷰가 더함(R-1).
- `tests/unit/test_web_seen.py`의 Node 테스트는 `skipif(node 없음)`이지만 CI `test`(ubuntu 러너에 Node 있음)에서 4 passed 로그로 실제 실행을 확인했다. 로컬에도 Node 22가 있어 돌았다.
- 바뀐 기존 테스트 둘(리드 질문): **둘 다 의미 유지로 받아들임.** `test_ac20_5_keyboard_only` Tab 한도 3 → 6은 새 정지점 셋(받기·시각·저장)과 정확히 같고, 목표에 키보드로 닿아 Enter로 끄는 검사와 목표의 초점 고리 검사는 그대로다(지나는 새 정지점의 초점 고리는 QA 키보드 테스트가 봄). QA `test_spec_3_3_reminder_texts_contrast_including_new_highlight`의 두 번째 가짜 응답은 서버가 줄 수 없는 응답(`since` 앞 알림)이었고, 정리 뒤 그 알림을 다시 새것으로 세는 것은 KAN-55 6.2-3이 정한 동작이다. 서버처럼 고친 것이 맞고, 대비 검사 대상("old" 줄)은 화면 목록에 남아 검사가 약해지지 않았다. 두 행을 spec 15.1·KAN-55 11.1에 더함(R-2).

### 6. Dev 해석 판단 (PR 본문 "spec과 다르게 한 점"·상태 파일 "기록할 것", 리드 질문)

| # | 해석 | 판단 |
| --- | --- | --- |
| 1 | 앱 밖 알림 안내는 이 화면에서 **저장한 뒤**, 서버 값 켜짐, 상태 `off`일 때만(`loading` 제외). 앱 밖 알림을 켜면 빠지고 끄면 다시 붙음. 다시 열면 붙이지 않음 | 받아들임(리드 ①). spec 문장 "켠 상태로 저장하면"을 그대로 읽은 것이고, `loading`은 상태를 모르므로 안 붙이는 쪽이 맞다. 상태를 따라 빠지고 붙는 것은 안내가 사실과 어긋나지 않게 함. spec 8.6에 적음(R-2) |
| 2 | 라벨 글자 자리 `#brief-enabled-text`·`#brief-time-label` | 받아들임(리드 ①). 11a R-1(글자는 JS가 `NOTIFY_TEXTS`에서)과 같은 방식, 접근 이름 그대로(QA 역할·이름 선택자로 확인). spec 8.1에 적음 |
| 3 | 저장 중 `#brief-save`도 막고, 저장 때 읽기 순번을 올려 앞선 늦은 GET을 버림 | 받아들임(리드 ①). 두 번 저장을 막고, 늦은 GET이 저장 결과를 덮지 않게 함(저장 응답이 더 새 값). 실패 때 빈 상태 글자는 R-4 기록. spec 8.6에 적음 |
| 4 | 첫 GET 전 입력은 기본값(꺼짐·08:00)이고 막지 않음, 상태 글자 비움, GET 실패는 `#brief-notice` | 받아들임(리드 ①). 상태 글자를 비워 I-23을 지키고, 입력을 막지 않아도 R-1 고침 뒤에는 건드린 입력만 사용자의 값이 된다. spec 8.6에 적음 |
| 5 | 11a 리뷰 R-3: `start()`가 세대·질의 id를 처음에 잡음, 사용자가 바뀌면 누구도 열지 않음 | 받아들임(리드 ①). 리뷰 11a가 제안한 고침 그대로이고, 새 사용자에게 앞 사용자의 id를 열지 않는 쪽이 맞다. Dev·QA 화면 테스트, 정적 순서 테스트. spec 8.5에 적음(R-3) |
| 6 | KAN-55 6.1-4·6.4 (가): 세대에 더해 `state.selectedId !== conversationId`로 그만둠 | 받아들임(리드 ①). 화면 세대는 사용자 바꾸기에만 바뀌므로 spec 문구("세대가 바뀌어")만으로는 다른 대화를 고른 경우를 못 잡는다. 그만둘 때 입력 그대로·잠기지 않음(QA 바로 Y로 보냄 확인). KAN-55 spec에 적음(R-2) |
| 7 | `AC26-7` 404를 가로채기로(기준 읽기 404 + 다시 읽는 목록에서 X 뺌) | 받아들임(리드 ①). 서버에 대화 지우기가 없어 다른 길이 없고, 화면 쪽 처리(`forgetConversation`·문구·입력 그대로·POST 0)는 실제 코드로 지난다. KAN-55 6.1 표에 적음(R-2) |
| 8 | 11a 리뷰 R-4 고치지 않음 | 받아들임(리드 지시). 지금 동작을 spec 8.5에 적음(R-3) |
| 9 | 기존 테스트 둘 준비 바꿈 | 받아들임. 5장 |

### 7. 리드 수정·흔들린 테스트·QA 질문·남은 위험

- 리드 수정 (I-44): 없음.
- 흔들린 테스트 (I-42): `tests/ui/test_qa_ac15_activity.py::test_ac15_4_conversation_scope_shows_scope_prefix`가 Dev `e3cfc11` CI `ui`에서 실패(기대 "승인 범위로 허용", 첫 줄 "승인으로 허용"), 그 뒤 `8e9ba96`·`c59467d`·`c9cf39a`·`3c676a7` 실행에서는 통과. 이 PR은 활동 기록·승인 화면을 바꾸지 않아 리드 지시대로 쫓지 않았다. review-7a가 "다시 나오면 후속 티켓 후보"로 적은 것이 다시 나왔으므로 후속 티켓 후보(리드). 리뷰 고침 `65164d9`의 CI `ui`에서는 나오지 않았다.
- QA spec 질문: 0. 하네스 요청: 0.
- QA 남은 위험 처리: 1 → R-1로 고침. 2(저장과 늦은 GET 순서) → Dev 해석 3으로 받아들이고 spec 8.6에 적음, 실패 경계는 R-4. 3(안내 덧붙임 상태 따라감) → Dev 테스트 `test_brief_hint_dropped_when_push_turned_on_after_save`가 덮음, spec 8.6에 적음. 4·5 → 아래.
- 남은 위험, 사람이 확인할 것:
  1. 브리핑 보내기 실제 주기(15초 확인 작업)와 휴대폰 알림은 8b·11a 보고서와 사람 확인(SQ-3·SQ-4).
  2. 휴대폰 브라우저(8.12)는 CI 데스크톱 크로뮴만.
  3. 이 세션도 브라우저를 받을 수 없어 리뷰 고침(R-1)의 화면 테스트는 CI `ui`로만 판단했다(D-14, 9장).

사람 할 일: 없음(새 것 없음. VAPID 배포 키는 11a 때부터 상태 파일에 있음). main 워크플로 최근 `CI`·`deploy`(`1ea4d36`) success(I-27).

spec wiki 사본(Confluence·Notion)에도 KAN-54 R-1~R-3, KAN-55 R-2 문구를 같은 내용으로 옮겨야 한다(리드, merge 때 공용 기록과 함께).

### 8. G5

- 중간 화면 PR(D-4, D-10 마지막 아님 — 마지막은 KAN-56 12b). 결론 merge 가능, 사람 결정 0, QA 결함 0. merge 조건(CI·충돌)은 리뷰 커밋의 CI로 다시 본다. squash merge 권장(`KAN-54: 아침 브리핑 설정 화면과 KAN-55 화면 후속 (#69)`).
- merge 순서: #70(KAN-55 4b)과 파일이 겹치지 않는다(#70은 `CLAUDE.md`·`tests/harness_eval/`·KAN-55 QA 보고서·상태 파일, #69는 `static/`·두 spec·화면 테스트). 어느 쪽이 먼저든 다른 쪽은 main을 합쳐 CI를 다시 본다. #70 리뷰가 KAN-55 spec 변경 이력 끝에 줄을 더하면 그 표 끝에서 글자 충돌이 날 수 있다(두 줄 모두 남김).
- merge 뒤: 상태 파일 "기록할 것"을 공용 표로(리드), spec wiki 사본, Jira 스토리 진행(KAN-54는 11b로 화면까지 끝, KAN-55 `AC26-7`·`AC26-8` 끝), 흔들린 테스트 후속 티켓 판단.

### 9. CI 실행·리포트 링크

| 무엇 | 링크 |
| --- | --- |
| QA 마지막 `3c676a7` | https://github.com/psk84/sdlc-prototype1/actions/runs/49749665461 (`test`·`ui`·`pg`·`allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49749665448 (`build` success) |
| 리뷰 고침 `65164d9` | https://github.com/psk84/sdlc-prototype1/actions/runs/49755338118 (`test` 3681 passed, `ui` **533 passed**(532 + 리뷰 1, `test_ac25_brief_settings.py` 17개 모두 통과), `pg`·`allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49755337881 (`build` success) |
| 리뷰 보고서 커밋 | PR 코멘트와 상태 파일에 적음 |
| 테스트 리포트 | CI `allure-report` 잡 산출물, 화면 실패 스크린샷은 `allure-results-ui` |

로컬(`65164d9`): `uv run pytest -m "not ui and not perf and not pg" -q` → 3681 passed, 3 skipped, 973 deselected, 2 xfailed(리뷰가 화면 테스트 1개를 더해 deselected 972 → 973). `ruff check`·`ruff format --check` 통과. `node --check`로 `view-notify.js` 문법 확인. 화면 테스트는 CI `ui`로 판단(D-14).
