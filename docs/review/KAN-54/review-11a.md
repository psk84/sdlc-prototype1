# KAN-54 리뷰 — PR 11a (앱 밖 알림 화면과 서비스 워커)

작성: Review Agent · 2026-12-16 · 기준: spec `docs/specs/KAN-54/spec.md`(G2 위임 통과, `docs/specs/sprint6-g2-review.md` 반영)의 11a 부분(17장 5번째 줄: 8.1(푸시 칸)·8.2~8.5·8.7·8.9·8.10·8.12, 그리고 2장 새 정적 파일, 4.1~4.3·4.5 화면이 쓰는 계약, 12장, 14장, 15장 `AC24-1`·`AC24-4`·`AC24-5`(화면)·`AC24-7` 행, 15.1, 18장 W-17·W-20·W-21·W-22, 19장 SQ-3·SQ-4), 기획서 S24 `AC24-1`·`AC24-4`·`AC24-5`·`AC24-7`, 정책서 POL-66·POL-17·POL-21과 8장 화면 문구, QA 보고서 `docs/qa/KAN-54/qa-report-11a.md`.

## PR 11a KAN-54 PR #67 (`agent/dev-KAN-54-11a`, 중간 화면 PR)

대상: Dev 커밋 6개(`97ea41c` `sw.js`, `ca09f3b` 칸과 켜기·끄기, `a1eb385` 대화 열기, `b341867` 상태 파일·사용법, `c85e475` 화면 테스트 고침, `adede8f` CI 결과), QA 커밋 3개(`b59e3ee` 인수 테스트, `ea1077f` QA 테스트 고침, `a607c42` 보고서·상태), 리뷰 커밋(`87e2004` main `5de16cc`(8a #65) merge, spec Review 정리 R-1·R-2, 이 보고서, 상태 파일). base main, 쌓인 PR 아님. 리드 수정 커밋 없음(I-44). 범위 밖(지적하지 않음): 아침 브리핑 칸·이용 안내·KAN-55 후속 2건(11b), 서버 푸시 보내기(7b, merge됨), PR #66.

main 이동: 리뷰 중 main이 `5de16cc`(8a)로 움직였다. #67은 충돌이 없었지만 리뷰 커밋이 고치는 spec 끝(변경 이력, 15.1 표)을 8a도 고쳐 충돌을 피하려고 먼저 main을 합쳤다(`87e2004`, 충돌 없음). 합친 뒤 전체 테스트를 돌리고 push했다(8장).

### 1. 결론

**merge 가능.** 서비스 워커(8.4: 보통 스크립트, 페이로드 칸 형 검사, 기본 알림, 열린 창이면 `postMessage`·`focus`, 없으면 같은 출처 `<범위의 ../>?conversation=<encodeURIComponent(id)>`만 엶), 알림 받기 칸(8.1·8.2 상태 표 순서, 8.3 켜기·끄기와 실패 갈래, 권한은 켜기 누름 때만), 대화 열기(8.5), 다시 읽기(8.9), 경합 (가)·(라)(8.10)가 spec대로다. 보안 초점(리드 지시) 다섯 가지 모두 지킴(3장 표). 차단 0, 주요 0, 경미 3(R-1·R-2는 spec 문구를 리뷰 커밋에서 코드에 맞춤, R-3은 기록·11b 후속), 제안 1(R-4, 기록만). 크기는 `app/` 378줄(예상 285의 1.33배)로 400 미만. QA 결함 0, spec 질문 0, 하네스 요청 0. 사람 결정 항목 없음(배포 VAPID 키는 사람 할 일, 코드를 막지 않음).

**Dev 해석으로 spec을 고친 수: 5** (R-1: 8.1 글자는 JS가 넣음, 8.2 첫 GET 실패, 8.3-4 활성 워커 그대로, 8.4 "칸이 없으면"의 뜻, 8.5 `startMessages()`. 모두 동작은 그대로이고 spec 문구를 코드가 이미 하는 쪽으로 분명히 함). R-2(15장 `AC24-7` 테스트 방법, 15.1 QA 테스트 두 행)는 테스트 쪽 실제에 맞춘 것이라 Dev 해석 수에 넣지 않았다.

### 2. 지적 목록

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 경미 | `docs/specs/KAN-54/spec.md` 8.1·8.2·8.3-4·8.4·8.5 (`static/index.html:115`, `view-notify.js:111`·`:146`, `sw.js:9`, `app.js:312`) | spec 8.1~8.5·8.7, Dev "다르게 한 점" 2~6 | spec이 정하지 않았거나 두 절이 엇갈린 곳을 Dev가 해석했다: (2) 8.1 HTML 예시는 제목 글자를 HTML에 쓰지만 8.7은 고정 글자를 모두 `NOTIFY_TEXTS`에 두라 함 → HTML은 비우고 JS가 넣음, (3) 첫 `GET v1/push` 실패는 8.2 표에 없음 → `loading` 그대로·`messageFor`, (6) 이미 `active` 워커가 있으면 새 워커를 기다리지 않음, (4) "칸이 없으면" → 네 칸 중 하나라도 글자가 아니면 기본 알림, (5) 범위 밖 화면도 워커 메시지를 받도록 `startMessages()`. 모두 기획서·정책서와 맞고 동작 차이 없음 | **spec 고침(리뷰 커밋, Review 정리 R-1)**: 다섯 곳에 코드가 하는 일을 적음. 테스트는 Dev·QA에 이미 있음(`test_reread_failure_after_register_keeps_toggle_usable`, `test_worker_notification_falls_back_without_fields`, QA `..._push_without_usable_payload_still_shows_default_notice[3꼴]` 등) |
| R-2 | 경미 | `docs/specs/KAN-54/spec.md` 15장 `AC24-7`·15.1 (`tests/acceptance/test_qa_kan48_6b2_static.py:39`, `test_qa_ac20_5b_design_tokens.py:119`) | spec 15장·15.1(I-28), Dev "다르게 한 점" 1·7 | 15.1에 KAN-48 2.1 표 밖 파일을 막는 QA 테스트 두 개가 빠져 새 파일 `sw.js`·`view-notify.js`로 깨졌다. Dev는 KAN-54 spec 2장 `static/… 새:` 줄을 읽어 그 이름만 더 허용(KAN-48 표 파일 모두 있어야 함, 하위 폴더 없음은 그대로, 읽은 결과를 `{sw.js, view-notify.js}`로 못 박는 테스트 더함) — 검사가 약해지지 않았고, "새 파일이 있다"는 QA 로컬 테스트가 채움. `AC24-7` 합성 `notificationclick`은 `isTrusted` 거짓으로 진짜 `waitUntil`이 예외를 내 Dev는 처리 함수를 직접, QA는 보통 `Event`를 `dispatchEvent`로 보내 리스너를 거침 | **spec 고침(리뷰 커밋, Review 정리 R-2)**: 15.1에 두 테스트 행, 15장 `AC24-7`에 실제 방법 |
| R-3 | 경미 | `app/adapters/inbound/web/static/app.js:120`~`124` | spec 8.5·8.10 (라), I-30 | `start()`가 `Promise.all` 뒤 `state.generation`을 보지 않고 `pendingConversationId`를 연다. `/?conversation=X`로 연 직후 첫 목록을 읽는 동안 사용자를 바꾸면, 앞 사용자의 `start()`가 새 사용자 헤더로 `selectConversation(X)`를 부를 수 있다. 다른 사용자 데이터는 보이지 않지만(API가 404, `forgetConversation`) 새 사용자 화면에 "대화를 찾을 수 없어요" 안내가 뜨고, 새 `start()`가 `selectedId`가 X라 첫 대화를 고르지 않아 대화가 하나도 열리지 않을 수 있다. 창이 아주 좁다(첫 읽기 동안 ID 바꾸기). 고치려면 `start()` 첫 줄에서 `generation`을 잡고 `Promise.all` 뒤 다르면 끝냄 | 기록(이번 PR에서 고치지 않음). 11b가 같은 `app.js` `start()`를 고치므로 11b에서 한 줄 고침 + 화면 테스트(리드 기록, 11b Dev 참고). 브라우저 없는 세션에서 화면 코드를 바꾸면 CI 왕복만 늘어 중간 PR(D-4)을 막을 만큼은 아니다 |
| R-4 | 제안 | `app/adapters/inbound/web/static/app.js:310` | spec 8.5·W-22 | 워커 메시지로 연 대화가 404이면(그새 지워짐) `forgetConversation`이 목록만 다시 읽고 대화를 하나도 열지 않는다. 주소 질의 경로(W-22)는 첫 대화로 가는데 메시지 경로는 spec이 정하지 않았다 | 기록만 |

### 3. 보안 확인 (리드 지시)

| 확인할 것 | 결과 | 근거 |
| --- | --- | --- |
| 알림 누름은 같은 출처 `/?conversation=<id>`만 엶, 열린 리다이렉트 없음, id 인코딩 | 맞음 | `sw.js:21` `aiboOpenUrl`: 바탕 주소는 워커 자기 범위 `self.registration.scope`의 `../`(같은 출처, 페이로드가 바꿀 수 없음), id는 `encodeURIComponent`로 질의에만. id가 없으면 바탕 주소. `clients.matchAll`은 같은 출처 창만 주고 바탕 주소로 시작하는 창만 고름. 화면 쪽은 id를 `listMessages`에서 `encodeURIComponent`로 경로에만 넣는다(`api.js:54`). QA가 `a b/c?&=` 인코딩·경로 접두사 아래 주소를 확인 |
| 페이로드 칸 형 검사 | 맞음 | `sw.js:9` `title`·`body`·`tag`·`conversation_id` 넷이 모두 글자여야 그대로 쓰고, 아니면 고정 기본 알림. JSON 풀기 실패도 기본(`sw.js:26`). `notificationclick`은 `data.conversation_id`가 글자일 때만 씀(`sw.js:61`). 화면 메시지 핸들러도 `type`과 글자 id를 봄(`app.js:306`). 서버 페이로드는 `PushMessage.payload()`로 넷 모두 글자(`ports.py:224`) |
| 키를 코드에 넣지 않음 | 맞음 | 화면은 `GET v1/push`의 `public_key`만 `applicationServerKey`로(`view-notify.js:185`). repo·테스트에 키 없음(하네스가 실행 때 만듦). QA가 구독에 넘긴 키 = 서버 응답 키 확인 |
| 권한은 사용자 동작 때만 | 맞음 | `Notification.requestPermission(`은 `view-notify.js:174` `turnOn()` 한 곳, 클릭 처리에서 첫 `await` 전에 동기로 불림(사용자 활성화 유지). 다른 파일에 없음(`test_notify_view_asks_permission_only_in_turn_on`). 열기·읽기·사용자 바꾸기 뒤 0번(Dev·QA 화면) |
| 콘솔 로그에 메시지 본문 없음 | 맞음 | `static/` 전체에 `console.` 호출 없음(grep). 워커는 페이로드를 알림 표시에만 씀. 서버 쪽 `?conversation=`은 앱 요청 로그에 경로만(QA DEBUG 테스트), uvicorn 접근 로그는 `DropQueryString`(`app/adapters/inbound/http/logging.py:28`)이 질의를 모두 뺀다 |

그 밖: 워커는 `fetch`·`X-User-Id`·`localStorage`를 쓰지 않고 `skipWaiting`·`clients.claim` 없음(범위 밖 화면을 다루지 않음). CSP는 그대로(`worker-src` 없음 → `script-src 'self'`), 워커 파일은 같은 출처 `static/`. `localStorage` `aibo.push`에는 서버 등록 id와 사용자 ID만(비밀 아님). 바깥 주소·`innerHTML` 없음(`test_static_files_have_no_html_injection_or_external_urls`).

### 4. 문서 대조표

| spec 절 | 결과 | 근거 |
| --- | --- | --- |
| 2장 바뀌는 파일·의존 방향 | 맞음 | 11a 몫: 새 `sw.js`·`view-notify.js`, `index.html`·`messages.js`·`api.js`·`dom.js`·`app.js`·`styles.css`. `view-notify.js`는 `api`·`dom`·`messages`·`state`만 가져옴(다른 보기 파일 없음, `test_web_module_wiring.py`). 서버 코드 변경 없음. 모델 이름·비밀값 없음 |
| 4.1~4.3·4.5 (화면이 쓰는 계약) | 맞음 | `getPush`·`subscribePush`(`toJSON()` 그대로)·`deletePushSubscription`(id 인코딩). 409 `PUSH_UNAVAILABLE`은 다시 읽기, 끄기 404는 성공, 새 코드 문구는 화면에 직접 안 나옴 |
| 8.1 배치와 선택자 | 맞음 (R-1 spec 정리) | `#view-records` 첫 `section` `#notify-section`, `#reminder-section` 앞, `role`·`aria-labelledby`·`hidden` 그대로. 글자는 JS가 `NOTIFY_TEXTS`에서. 브리핑 칸은 11b |
| 8.2 상태 표 | 맞음 (R-1 spec 정리) | `viewFor`가 위에서부터: `available` 거짓 → `unavailable`, 지원 안 함(`serviceWorker`·`PushManager`·`Notification`·`isSecureContext`) → `unsupported`, 권한·구독·로컬 기록 사용자·id가 응답에 있음 → `on`, 그 밖 `off`. 요청 중 `disabled`(`aria-busy` 없음), `denied`면 막힘 안내 |
| 8.3 켜기·끄기 | 맞음 (R-1 spec 정리) | 켜기 1~7 차례 그대로, 활성 대기 10초·`ready` 안 씀, 키 다른 구독은 풀고 새로, 4·5 예외 → 실패 문구, 409 → 다시 읽기, 그 밖 → `messageFor`·`off`·구독 남김. 끄기 204·404 성공, 구독 풀기 실패 넘어감, 로컬 기록 지우고 다시 읽기, 그 밖 실패는 `on` 그대로. 사용자 바꾸기는 지우지 않음(W-17) |
| 8.4 서비스 워커 | 맞음 (R-1 spec 정리) | 3장 표. 순수 함수 둘, `push`는 페이로드 없어도 알림 하나(`userVisibleOnly`), `notificationclick`은 닫고 열린 창에 메시지·`focus`(실패 넘어감), 없으면 `openWindow`(W-21) |
| 8.5 알림을 눌러 대화로 | 맞음 (R-1 spec 정리, R-3·R-4) | 시작 때 질의를 읽고 `replaceState`로 지움, 목록 뒤 `selectConversation(id)`(첫 쪽 밖도), 404면 기존 처리 뒤 첫 대화(W-22). 워커 메시지: 대화 보기·목록 다시 읽기·그 대화, 사용자 ID 전이면 무시. 사용자 전환과의 좁은 경합은 R-3 |
| 8.7 문구 | 맞음 | `NOTIFY_TEXTS` 한곳, `test_notify_texts_match_spec_sentences`가 spec 백틱 문장과 대조(상태 키 집합까지). 브리핑 문구는 11b |
| 8.9 다시 읽는 목록 | 맞음 | 켜기 성공·409 → `GET v1/push`, 끄기 204·404 → `GET v1/push`, 사용자 바꾸기 → `resetPush` + `start()`의 `loadPush`, 워커 메시지 → 대화 목록·메시지 |
| 8.10 경합 | 맞음 | (가) `push.seq` + `state.generation`, 늦은 이전 사용자 응답을 그리지 않음(Dev·QA 화면, 늦은 응답을 일부러 `available:false`로). (나) 해당 없음. (다) 11b. (라) 켜기의 각 `await` 뒤 세대 비교, 권한 질문 중·POST 뒤 바꾸기 테스트(서버 등록은 앞 사용자에 남음). 끄기도 같은 세대 비교 |
| 8.12 휴대폰 브라우저 | 맞음(확인 필요 그대로) | `unsupported` 문구에 아이폰 안내, 매니페스트 없음(W-20). 실제 휴대폰은 사람(SQ-3) |
| 12장 로그 | 맞음 | 새 서버 로그 없음. 화면·워커에 콘솔 로그 없음 |
| 13장 비기능 | 해당 없음 | 새 API 없음 |
| 14장 운영 환경에서 달라지는 것 | 아래 표 | |
| 15장 `AC24-1`·`AC24-4`·`AC24-5`(화면)·`AC24-7` | 맞음 (R-2 spec 정리) | Dev `tests/ui/test_ac24_push_screen.py` 26개(파라미터 포함 31), QA `tests/ui/test_qa_ac24_11a_push_screen.py` 32개(파라미터 포함 36)·로컬 5개. 5장 |
| 15.1 기존 테스트 영향 | 맞음 (R-2 spec 정리) | `SPEC_STATIC_FILES` 두 이름, `test_web_module_wiring.py` 그대로 통과, "알림과 기록" 보기 화면 테스트 그대로(CI `ui`), QA 정적 테스트 둘은 15.1에 빠져 있었음 → 행 더함 |
| 15.2 `CLAUDE.md` 가짜 어댑터 줄 | 맞음 | 7장 표에 "앱 밖 알림 화면 (KAN-54 11a)" 줄(하네스 인자·선택자·워커 호출). 3장은 고치지 않음(I-38) |
| 17장 11a 행 | 맞음 | 담는 것·AC 그대로, 커밋 경계 `sw.js` → `view-notify` 푸시 → 대화 열기. 브랜치 이름은 spec 예(`agent/dev-KAN-54-5`)와 달리 PR 이름(`-11a`)으로, 8a 등 다른 PR과 같은 리드 규칙이라 spec을 고치지 않음. 7b merge 뒤 시작 |
| 18장 W-17·W-20·W-21·W-22 | 맞음 | 사용자 바꾸기는 지우지 않음, `unsupported`, 열린 창 또는 새 창, 없거나 남의 대화면 첫 대화 |
| 19장 SQ-3·SQ-4 | 맞음(사람 확인) | 남은 위험 |
| POL-66·POL-17·POL-21·정책서 8장 | 맞음 | 켜기는 사용자 선택·끄면 지움, 로그에 주소·키·페이로드 없음, 사용자 ID 전 `/v1` 요청 없음(QA `..._worker_message_is_ignored_before_user_id`), 409·404 새 코드 문구는 화면에 안 나옴 |
| **크기** (D-9, I-29, I-41) | 400 미만 | 테스트를 뺀 `app/` 변경 **378줄**(+378 −0, 8개 파일, `git diff --numstat origin/main...HEAD -- app/`, 리뷰 커밋은 `app/`을 바꾸지 않음). spec 예상 약 285, **배수 1.33배**. 늘어난 곳: `view-notify.js` 237(예상 130, 8.10 세대·순번 비교와 8.3 실패 갈래), 나머지는 예상 이하(`styles` 6/20, `index` 9/12, `app` 25/30). 커밋 경계: `sw.js` 63 / 칸과 켜기·끄기 290 / 대화 열기 25 |

**14장 운영 환경에서 달라지는 것 (I-45)**

| 항목 | 11a 대조 |
| --- | --- |
| 로그 수준 | 맞음: 서버 변경 없음. `?conversation=` 값은 DEBUG에서도 앱 로그에 없음(QA `test_ac24_7_conversation_query_is_not_logged`) |
| 비용 드는 호출 | 맞음: 화면 테스트는 가짜 `PushManager` 구독과 `FakePush`만, 푸시 서비스로 나가는 요청 없음 |
| 백그라운드 작업과 DB 연결 | 해당 없음(7b) |
| 격리 수준과 경합 | 해당 없음(서버). 화면 경합은 8.10 |
| 여러 파드 | 해당 없음 |
| 접근 로그 | 맞음(코드로 확인): QA "확인 못 함"(TestClient에 uvicorn 필터 없음)을 코드로 봤다. `DropQueryString`은 경로 종류와 상관없이 uvicorn 접근 줄의 `?` 뒤를 모두 버리고 `install_access_log_filter`가 앱 시작 때 붙인다. 필터 자체는 `tests/api/test_access_log_query.py`가 덮음 |
| HTTPS | 확인 못 함(사람, SQ-4): HTTP 배포면 `isSecureContext` 거짓 → `unsupported`(코드 `view-notify.js:29`). 남은 위험 |
| 나가는 길(egress) | 확인 못 함(사람, SQ-5), 화면과 무관 |
| 비밀값 | 맞음: 화면은 공개 키를 응답으로만. 배포 키 등록은 사람 할 일 ④(7장) |

### 5. 테스트 읽기

- Dev 화면 테스트와 QA 화면 테스트는 Then을 실제 값으로 본다: `data-state`·상태 글자·버튼 글자와 `disabled`, 가로챈 요청(메서드·경로·`X-User-Id`·몸통), 서버 등록 목록(`GET /v1/push`·`live_server.fake_push`), 하네스 카운터(`asks`·`subscribes`·`unsubscribes`), `localStorage` `aibo.push`, 열린 대화(`aria-current`, `#chat-title`, 메시지). 건너뛰기·xfail 없음(diff 전체 확인). 없음을 보는 테스트(POST 0번 등)만 `wait_for_timeout(300~500)`을 쓰고, 기다리는 쪽은 `expect`·`wait_for_function`.
- 가짜가 가리는 것: 하네스가 `Notification.requestPermission`·`PushManager`를 바꾸므로 실제 브라우저 권한 창·푸시 서비스 구독·OS 알림 표시·사람의 누름은 재현되지 않는다(QA 남은 위험 1, 사람 확인). 서비스 워커 자체는 진짜로 등록되고, QA가 워커 안에서 `push`·`notificationclick` 리스너를 실제로 거치게 해 Dev의 직접 호출(리스너 연결을 못 봄)을 보강했다.
- AC 밖 spec 동작(I-16): 요청 중 잠김, 성공 뒤 다시 읽기 실패(`test_reread_failure_after_register_keeps_toggle_usable`), 409 뒤 다시 읽기, 400·500 문구, 키 바뀐 구독, 구독 예외, 끄기 404·500, 권한 닫음(`default`)·막힘, `unsupported`, 다시 열기, 주소 옮김(W-2), 첫 쪽 밖 대화·남의 대화(W-22), ID 전 무시 모두 테스트가 있다. 시작 중 사용자 전환과 질의 대화(R-3)는 테스트 없음.
- (I-21·I-30) 같은 칸을 갱신하는 요청: `GET v1/push`(켜기 뒤 + 사용자 바꾸기 뒤) (가) 역순 테스트 있음, (나) 해당 없음, (다) 11b, (라) 켜기 흐름 두 시점 테스트 있음. 대화 쪽은 기존 `guarded`·`conversationSeq`.
- (I-15·I-31) uuid `id`로 순서를 정하는 정렬: 새 앱 코드·도우미·테스트에 정렬 없음(grep). 대화 순서는 `clock.advance`로 정함.
- (I-22) 측정·성능 테스트 없음.
- Dev가 고친 QA 정적 테스트 둘(R-2): 기대를 바꾼 것이지 검사를 약하게 하지 않았다(QA 5장 판단과 같음).

### 6. Dev 해석 판단 (PR 본문 "spec과 다르게 한 점"·상태 파일 "기록할 것")

| # | 해석 | 판단 |
| --- | --- | --- |
| 1 | QA 정적 파일 테스트 둘을 KAN-54 spec 2장 "새:" 줄을 읽도록 고침 | 받아들임(리드 ①). 테스트를 끄거나 지우지 않았고 KAN-48 표 검사는 그대로, 새로 허용하는 이름은 spec이 정한 둘뿐(못 박는 테스트 있음). spec 15.1에 행 더함(R-2). 뒤 spec(KAN-56 12a·12b)이 `static/`에 새 파일을 더하면 같은 함수에 그 spec을 더해야 한다(기록할 것) |
| 2 | 제목 글자는 HTML이 아니라 `NOTIFY_TEXTS`에서 JS가 | 받아들임(리드 ①). 8.7 "한곳에"가 8.1 예시보다 구체적이고 기존 칸과 같은 방식. spec 8.1에 적음(R-1) |
| 3 | 첫 `GET v1/push` 실패 → `loading` 그대로·`messageFor`(401은 대화 상자) | 받아들임(리드 ①). 모르는 상태에서 켜기·끄기를 보이지 않는 쪽이 안전. spec 8.2에 적음(R-1) |
| 4 | `aiboNotification` 기본 조건: 네 칸 중 하나라도 글자가 아니면 | 받아들임(리드 ①). 형 검사로 더 안전(3장). spec 8.4에 적음(R-1) |
| 5 | `navigator.serviceWorker.startMessages()` | 받아들임(리드 ①). 워커가 화면을 다루지 않아 컨트롤러가 없을 때도 메시지 큐를 연다. 해가 없음. spec 8.5에 적음(R-1) |
| 6 | 이미 `active` 워커가 있으면 그대로 | 받아들임(리드 ①). 구독은 활성 워커가 있으면 되고, 대기 중 워커를 기다리면 `skipWaiting`이 없어 끝나지 않을 수 있다. spec 8.3-4에 적음(R-1) |
| 7 | `AC24-7` 합성 `notificationclick` 대신 처리 함수 직접 호출 | 받아들임(리드 ①), QA가 리스너를 거치는 테스트로 보강. spec 15장에 실제 방법(R-2) |

### 7. 리드 수정·흔들린 테스트·QA 질문·남은 위험

- 리드 수정 (I-44): 없음.
- 흔들린 테스트 (I-42): 없음. CI 실패 둘은 테스트 결함이었고 모두 고쳐졌다: `b341867`(run 49702070811) Dev `test_late_push_read_of_previous_user_is_dropped`가 `page.unroute`로 붙잡은 요청을 놓음 → `c85e475`, `b59e3ee`(run 49708225582) QA `test_ac24_1_opening_screen_and_reading_state_never_asks_permission`이 ID 바꾸기 뒤 보기를 다시 열지 않음 → `ea1077f`. 그 뒤 `c85e475`·`ea1077f`·`a607c42` CI 모두 첫 시도 success.
- QA spec 질문: 0. 하네스 요청: 0(제안 하나: 다시 열기 뒤 가짜 구독 되살리기를 하네스로, 기록할 것).
- 남은 위험, 사람이 확인할 것:
  1. **VAPID 배포 키(사람 할 일 ④)**: 키가 없으면 배포 화면은 `unavailable` 안내만 보여 안전하게 꺼진다. 코드를 막지 않지만 이 기능을 운영에서 쓰려면 merge 전(계획서 G1 (d), spec 17장) 등록이 필요하다.
  2. 배포 주소 HTTPS(SQ-4): HTTP면 `unsupported`.
  3. 실제 OS 알림·사람 누름·푸시 서비스 경유 전달, 휴대폰 브라우저(SQ-3, 8.12)는 CI에서 재현 못 함. 배포 주소에서 사람 확인.
  4. R-3(시작 중 사용자 전환 + 질의 대화): 좁은 창, 다른 사용자 데이터 노출 없음. 11b에서 고침.

사람 할 일: 위 1(새 것 아님, 상태 파일에 이미 있음). main 워크플로 최근 `CI`·`deploy`(`5de16cc`) success(I-27).

spec wiki 사본(Confluence·Notion)에도 R-1·R-2 문구를 같은 내용으로 옮겨야 한다(리드, merge 때 공용 기록과 함께).

### 8. G5

- 중간 화면 PR(D-4, D-10 마지막 아님). 결론 merge 가능, 사람 결정 0, QA 결함 0. merge 조건(CI·충돌)은 리뷰 커밋의 CI로 다시 본다. squash merge 권장(`KAN-54: 앱 밖 알림 화면 (#67)`).
- merge 순서: #66(KAN-56 10b)과 공용 파일이 겹치지 않는다(#66은 서버·마이그레이션 0013, #67은 `static/`·spec·테스트). 어느 쪽이 먼저든 다른 쪽은 main을 합쳐 CI를 다시 본다.
- merge 뒤: 상태 파일 "기록할 것"을 공용 표로(리드), spec wiki 사본에 R-1·R-2, Jira 스토리 진행, 다음 11b(main에서 시작, R-3 한 줄 고침과 화면 테스트 포함).

### 9. CI 실행·리포트 링크

| 무엇 | 링크 |
| --- | --- |
| QA 마지막 `a607c42` | https://github.com/psk84/sdlc-prototype1/actions/runs/49711026502 (CI success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49711026484 (`build` success) |
| QA 테스트 `ea1077f` (`ui` 474 passed) | https://github.com/psk84/sdlc-prototype1/actions/runs/49709415158 |
| main merge `87e2004` | https://github.com/psk84/sdlc-prototype1/actions/runs/49713421886 (CI), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49713421802 (`build` success) |
| 리뷰 커밋 | PR 코멘트와 상태 파일에 적음 |
| 테스트 리포트 | CI `allure-report` 잡 산출물, 화면 실패 스크린샷은 `allure-results-ui` |

로컬(`87e2004`, main `5de16cc` 합친 뒤): `uv run pytest -m "not ui and not perf and not pg" -q` → 3420 passed, 3 skipped, 820 deselected, 2 xfailed. `ruff check`·`ruff format --check` 통과. 이 세션도 브라우저를 받을 수 없어 화면 테스트는 CI `ui`로 판단했다(D-14). 리뷰 커밋은 문서만 바꾼다(spec 문구 바뀜 뒤 spec을 읽는 정적 테스트 `test_web_static.py`·QA 정적 테스트 넷 126 passed).
