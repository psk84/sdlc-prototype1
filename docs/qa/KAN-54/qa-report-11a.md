# KAN-54 QA 보고서 — PR 11a (앱 밖 알림 화면과 서비스 워커)

기준: spec `docs/specs/KAN-54/spec.md`(G2 승인, `docs/specs/sprint6-g2-review.md` 반영) 2장(새 정적 파일), 8.1~8.5, 8.7, 8.9, 8.10, 8.12, 14장, 15장 `AC24-1`·`AC24-4`·`AC24-5`(화면)·`AC24-7` 행, 17장 11a 행, 18장 W-2·W-17·W-21·W-22. 기획서 S24 `AC24-1`·`AC24-4`·`AC24-5`·`AC24-7`, 정책서 POL-66과 8장 화면 문구.

## PR 11a KAN-54 PR #67 (`agent/dev-KAN-54-11a`)

대상 Dev 마지막 커밋 `adede8f`(main `82d2c2e` 위). 작업 중 main은 움직이지 않았고 PR은 충돌 없음(`clean`), merge하지 않았다.

QA는 애플리케이션 코드(`app/**`, `static/*.js` 포함)와 Dev 화면·정적 테스트(`tests/ui/test_ac24_push_screen.py`, `tests/api/test_web_static.py`)를 읽지 않았다(변이 검사 대상 PR 아님). 쓴 것: PR 본문 "QA에 넘길 것"의 선택자·전역 함수 이름·메시지 꼴, CLAUDE.md 7장 "앱 밖 알림 화면" 줄의 하네스(`install_fake_push`, `fake_push_state`, `stored_record`, `release_permission`, `register_worker`, 픽스처 `live_server_push_off`, `FAKE_ENDPOINT`), `live_server.fake_push`(`.public_key`, `.sent`, `.payloads()`), 공개 HTTP API, KAN-49 리마인더 하네스(`seed_reminder`, `send_due`). 기대 문구는 spec 8.2·8.3과 정책서 8장에서 다시 옮겼다(Dev 도우미 상수를 쓰지 않음). Dev가 고친 QA 테스트 두 개는 읽고 판단했다(5장).

푸시 서비스로는 아무 요청도 나가지 않는다: 화면은 하네스의 가짜 `PushManager` 구독(주소는 허용 목록 호스트 이름만), 서버는 `FakePush`. 키는 하네스가 실행 때 만든다(repo·테스트에 키 없음).

**브라우저:** 이 세션은 `uv run playwright install chromium`이 다운로드 실패로 막혀(Chrome for Testing 다운로드 차단) 화면 테스트를 로컬에서 돌리지 못했다. 화면 테스트는 CI `ui`로 판정했다. skill I-42의 "push 전 바뀐 화면 테스트 파일만 CI에서 먼저 돌리기"는 하지 못했다: 서비스 CI는 `pull_request`와 main push로만 돌고 수동 실행 워크플로·경로 필터가 없으며, 임시 브랜치는 PR을 하나 더 열어야 해서 리드 지시대로 PR 브랜치에 push해 판정했다. 첫 CI에서 QA 테스트 1개가 테스트 결함으로 실패해 고쳤다(6장).

### 1. 결론

**11a 범위 AC 4개(`AC24-1`·`AC24-4`·`AC24-5` 화면, `AC24-7`) 모두 통과. 새 인수 테스트 41개(화면 36, CI `ui` / 로컬 5), 실패 0, 코드 결함 0, 하네스 요청 0, spec 질문 0. CI 모두 통과(7장).**

리드가 짚은 것:

| 확인할 것 | 판단 |
| --- | --- |
| 화면 테스트는 CI `ui`로 | 그렇게 함. 첫 실행(`b59e3ee`) 473 passed 1 failed(QA 테스트 결함), 고친 뒤(`ea1077f`) 474 passed(기존 438 + QA 36) |
| Dev가 고친 QA 정적 테스트 둘 | 의미는 유지된다. 고칠 것 없음. 빠진 "새 파일이 실제로 있고 받아진다"는 QA 새 로컬 테스트가 채웠다(5장) |
| `AC24-7`을 `aiboOpenConversation(id)` 직접 호출로 본 것 | **그것만으로는 모자란다**고 봤다: 워커에 `notificationclick` 리스너가 없거나 알림의 `data.conversation_id`를 잘못 읽어도 통과한다. QA는 워커 안에서 `notificationclick`·`push` 이벤트를 `self.dispatchEvent`로 보내 실제 리스너를 거치게 했다(합성 이벤트의 진짜 `waitUntil`은 `isTrusted` 거짓이라 예외를 내므로, `notification`·`data`·`waitUntil`을 붙인 보통 `Event`를 쓴다). 리스너가 알림을 닫고, `waitUntil`에 처리를 넘기고, 열린 창이 있으면 그 창이 그 대화를 열고, 없으면 `clients.openWindow(<서버>/?conversation=<id>)`를 부르는지 확인했다. 리마인더가 실제로 보낸 페이로드로 `push` 이벤트를 보내 `showNotification` 인자도 확인했다. **남는 틈**: 실제 OS 알림 표시와 사람의 누름(사용자 동작이 있어야 `client.focus()`·`openWindow`가 허용됨), 브라우저 푸시 서비스를 거친 실제 전달은 헤드리스 CI에서 재현할 수 없다. 배포 주소에서 사람이 확인(SQ-3·SQ-4) |
| 키 하드코딩 없음, 가짜 어댑터, 실제 푸시 서비스로 안 보냄 | 지킴. 화면이 구독에 넘긴 서버 키가 `GET /v1/push`의 `public_key`(`FakePush`가 실행 때 만든 키)와 바이트가 같음을 확인(`test_ac24_1_turn_on_asks_once_registers_and_shows_on`) |
| main 이동 시 merge | main `82d2c2e` 그대로라 merge하지 않음 |

### 2. AC별 결과

화면 테스트는 `tests/ui/test_qa_ac24_11a_push_screen.py`(CI `ui`), 로컬은 `tests/acceptance/test_qa_ac24_11a_static.py`.

| AC | 테스트 | 결과 | 비고 |
| --- | --- | --- | --- |
| `AC24-1` 칸 배치 (8.1) | `test_ac24_1_notify_section_is_first_in_records_view` | 통과 | `#view-records`의 첫 `section`이 `#notify-section`, `#reminder-section` 앞. 제목 "알림 받기", `role=group` "앱 밖 알림"(안에 같은 이름 제목), `#push-state` `role=status`, `#push-notice` `role=alert`, `#push-toggle` `type=button` |
| `AC24-1` 누르기 전에는 묻지 않음 (8.3-2) | `test_ac24_1_opening_screen_and_reading_state_never_asks_permission`, `test_ac24_5_loading_state_hides_toggle_until_first_read` | 통과 | 열기, 보기 바꾸기, 다시 열기, 사용자 바꾸기(상태 다시 읽기) 뒤 `requestPermission` 0번, 구독 0, POST·DELETE 0, `off`·`켜기`. 첫 응답 전 `loading`(글자 비움, 버튼 숨김) |
| `AC24-1` 켜기 → 등록, "켜짐" (8.3 1~7, 8.9) | `test_ac24_1_turn_on_asks_once_registers_and_shows_on` | 통과 | 권한 1번, 구독 1번(서버 공개 키 바이트 그대로), POST 1번(`X-User-Id` alice, 몸통 `endpoint`·`keys`), POST 뒤 `GET v1/push` 다시 읽음, `on`·`켜짐: 이 브라우저로 리마인더와 아침 브리핑을 보내요.`·`끄기`, `aibo.push = {userId: alice, id: <서버 등록 id>}`. 그 뒤 리마인더 푸시가 그 브라우저 주소로 1번 |
| `AC24-1` 권한 거부 (8.3-3) | `test_ac24_1_denied_permission_does_not_register`, `..._dismissed_permission_prompt_does_not_register` | 통과 | `denied`·`default` 둘 다: 구독·POST 0, 서버 등록 0, 로컬 기록 없음, `#push-notice` "알림 권한을 허용하지 않아 켜지 않았어요. …", `off` |
| `AC24-1` 이미 막힘 (8.2) | `test_ac24_1_blocked_permission_shows_settings_notice_without_asking` | 통과 | 열 때 `off` + "브라우저에서 이 사이트의 알림이 막혀 있어요. …", 묻지 않음 |
| `AC24-1` 요청 중 잠김 (8.2) | `test_ac24_1_toggle_is_locked_while_asking` | 통과 | 권한 질문 동안 `disabled`, `aria-busy` 없음, 끝나면 `on`·풀림 |
| `AC24-1` 서버 키 바뀜 (8.3-5) | `test_ac24_1_stale_browser_subscription_is_replaced` | 통과 | 다른 키의 구독을 풀고(1) 새 키로 구독(1) |
| `AC24-1` 실패 갈래 (8.3) | `test_ac24_1_subscription_error_shows_notice_and_does_not_register`, `test_ac24_1_register_error_keeps_off_and_reuses_browser_subscription[500·400]` | 통과 | 구독 예외 → "이 브라우저에서 앱 밖 알림을 켜지 못했어요. …", 등록 없음. POST 500 → `INTERNAL_ERROR` 문구, 400 → `INVALID_REQUEST` 문구, `off`, 로컬 기록 없음, 브라우저 구독 남김 → 다시 켜기에서 구독을 새로 만들지 않고 다시 씀 |
| `AC24-1` 다시 열기 (8.2 `on` 조건) | `test_ac24_1_on_state_survives_reload_and_needs_server_registration` | 통과 | 다시 열어도 묻지 않고 `on`. API로 등록을 지운 뒤 다시 열면 `off` |
| `AC24-1` 경합 (8.10 (가)·(라)) | `test_ac24_1_late_push_read_of_previous_user_is_not_drawn`, `..._user_switch_during_permission_question_does_not_register`, `..._user_switch_after_post_does_not_draw_or_record` | 통과 | (가) 이전 사용자의 늦은 `GET v1/push`(일부러 `available:false`로 보냄)를 그리지 않음. (라) 권한 질문 도중 바꾸면 POST 0, 등록 0. POST 뒤 바꾸면 그리지 않고 로컬 기록도 안 씀, 서버 등록은 alice에 남음, 새 사용자 화면은 `off`·`켜기` 쓸 수 있음 |
| `AC24-4` 끄기 (8.3 끄기, 8.9) | `test_ac24_4_turn_off_deletes_registration_and_no_more_push` | 통과 | `DELETE /v1/push/subscriptions/<로컬 id>` 1번, 구독 풀기 1번, 로컬 기록 지움, `GET v1/push` 다시 읽어 `off`, 서버 등록 0. 그 뒤 리마인더는 대화 안 알림만, `fake_push.sent` 0 |
| `AC24-4` 404는 성공, 500은 `on` 그대로 | `test_ac24_4_turn_off_404_counts_as_success`, `..._turn_off_server_error_stays_on` | 통과 | 404 → `off`, 안내 없음. 500 → `INTERNAL_ERROR` 문구, `on`, 구독·로컬 기록·서버 등록 그대로 |
| `AC24-4` 다른 사용자 (W-17, W-2) | `test_ac24_4_other_user_cannot_see_or_remove_registration`, `..._new_user_turning_on_takes_over_the_browser` | 통과 | ID 바꾸기는 지우지 않음(DELETE 0), bob 화면 `off`, bob 목록 비어 있음, bob의 DELETE는 404 `PUSH_SUBSCRIPTION_NOT_FOUND`, alice로 돌아오면 `on`. bob이 켜면 주소가 bob으로 옮겨지고 alice 화면은 `off`, alice 알림은 그 브라우저로 안 감 |
| `AC24-5` 키 없음 화면 | `test_ac24_5_server_without_keys_shows_notice_instead_of_toggle` | 통과 | `unavailable` + "이 서버에서는 앱 밖 알림을 쓸 수 없어요. 알림은 대화 안에서만 와요.", 켜기 숨김(다시 열어도), 권한 0, 구독·POST 0. 리마인더는 대화에 알림 메시지로 보이고 `sent` 0 |
| `AC24-5` 처음 맞는 줄 (8.2) | `test_ac24_5_unavailable_wins_over_leftover_browser_record` | 통과 | 권한 허용·구독·이 사용자의 로컬 기록이 있어도 키가 없으면 `unavailable` |
| `AC24-5` 켜는 중 키 없어짐 (8.3, 8.9) | `test_ac24_5_keys_gone_while_turning_on_shows_unavailable` | 통과 | POST 409 `PUSH_UNAVAILABLE` → `GET v1/push` 다시 읽어 `unavailable`, 켜기 숨김, 로컬 기록 없음 |
| `AC24-5` 브라우저가 못 씀 (8.2 `unsupported`) | `test_ac24_5_unsupported_browser_says_so` | 통과 | `PushManager` 없는 브라우저 → `unsupported` 문구 그대로, 켜기 숨김, 권한 0 |
| `AC24-7` 받은 푸시 → 알림 (8.4 `push`) | `test_ac24_7_push_event_shows_notification_for_that_conversation`, `test_ac24_7_push_without_usable_payload_still_shows_default_notice[없음·JSON 아님·칸 없음]` | 통과 | 리마인더가 보낸 실제 페이로드로 `push` 이벤트 → `waitUntil` 받고 `showNotification("AI 비서 알림", {body: "보고서 제출", tag: "reminder-<id>", data: {conversation_id: <알림 메시지의 대화>}})` 정확히. `aiboNotification`도 같은 값. 페이로드가 없거나 틀려도 기본 알림 하나(`AI 비서 알림`, body `""`, data `{}`) |
| `AC24-7` 누르면 그 대화 (열린 화면, 8.4·8.5) | `test_ac24_7_clicking_notification_opens_its_conversation_in_open_screen` | 통과 | 화면이 다른 대화·"알림과 기록" 보기에 있을 때 `notificationclick` → 알림 닫음 1, `waitUntil` 받음, 새 창 안 엶, 화면이 대화 보기로 바뀌고 알림의 대화가 `aria-current`, 그 대화의 알림 메시지가 보임 |
| `AC24-7` 열린 화면 없음 (W-21, 8.5) | `test_ac24_7_clicking_notification_without_open_screen_opens_that_address` | 통과 | `clients.openWindow("<서버>/?conversation=<id>")` 정확히. 그 주소를 열면 그 대화(오래된 A)가 열리고 주소 질의가 지워짐 |
| `AC24-7` 주소 (8.4 `aiboOpenUrl`) | `test_ac24_7_worker_open_url_is_screen_address` | 통과 | 범위 `<서버>/static/`, `<서버>/?conversation=A`, `https://h/assistant/static/` → `https://h/assistant/?conversation=c-1`, `encodeURIComponent`(`a b/c?&=` → `a%20b%2Fc%3F%26%3D`), id 없으면 `<서버>/` |
| `AC24-7` 주소로 열기 (8.5) | `test_ac24_7_address_opens_conversation_beyond_first_page`, `test_ac24_7_unknown_or_other_users_conversation_falls_back_to_first[missing·bob]`, `test_ac24_7_worker_message_is_ignored_before_user_id` | 통과 | 대화 22개 중 목록 첫 쪽(20개) 밖의 가장 오래된 대화도 열림(메시지 2개), 질의 지움. 없는 대화·다른 사용자 대화는 첫 대화로(W-22), bob 대화 제목 안 보임. 사용자 ID 전(대화 상자)에는 워커 메시지 무시 |
| `AC24-1`·`AC24-7` 로컬 (2장, 8.4, 8.5, 14장) | `test_qa_ac24_11a_static.py` 5개 | 통과 | spec 2장 새 파일 `sw.js`·`view-notify.js`가 `static/` 바로 아래 있고 JS로 받음. CSP는 `worker-src` 없이 `script-src 'self'`(바깥 출처 없음). `/?conversation=<id>`는 `/`와 같은 화면. `?conversation=` 값은 DEBUG에서도 앱 로그에 없음 |

### 3. 이 PR 밖 (다음 PR, 결함 아님)

| 항목 | 어디서 |
| --- | --- |
| 아침 브리핑 칸(`#brief-*`, `AC25-5` 화면), 이용 안내 문장(8.8), KAN-55 후속 2건(`AC26-7`·`AC26-8`) | 11b |
| 8.6 "앱 밖 알림을 켜면 브라우저 알림으로도 받아요." 덧붙임 | 11b |

### 4. 결함·질문·하네스 요청·남은 위험

- 코드 결함: 없음.
- 하네스 요청: 없음. 하네스 가짜 구독은 문서마다 새로 만들어져 다시 열기 뒤 "이 브라우저의 구독이 있음"을 재현할 수 없어, QA 도우미(`tests/ui/qa_kan54_11a_helpers.py`)가 하네스 위에서 되살린다(`restore_fake_subscription`). 하네스로 넣어 두면 좋겠다는 정도의 제안이고 막히지는 않았다.
- spec 질문: 없음.
- 남은 위험 (결함 아님):
  1. 실제 알림 표시·사람의 누름·브라우저 푸시 서비스 경유 전달은 재현 못 함(1장 표). 합성 이벤트에서는 사용자 동작이 없어 `client.focus()`가 거절되는데 spec대로 넘어가는 것까지만 봤다.
  2. `unsupported`는 `PushManager`가 없는 경우로만 봤다. `isSecureContext`가 거짓인 HTTP 배포는 재현 못 함(아래 운영 점검 HTTPS).
  3. ID 바꾸기 뒤 화면이 대화 보기로 돌아가는 것은 기존 동작이다(첫 CI 실패의 원인, QA 테스트를 고침).
  4. 휴대폰 브라우저(8.12)는 CI 데스크톱 크로뮴만. 사람 확인(SQ-3).

### 5. Dev가 고친 QA 정적 테스트 판단

`tests/acceptance/test_qa_kan48_6b2_static.py`와 `test_qa_ac20_5b_design_tokens.py`는 KAN-48 spec 2.1 표 밖 파일을 막아 `sw.js`·`view-notify.js`로 깨졌다(KAN-54 spec 15.1에 빠짐). Dev는 KAN-54 spec 2장의 `adapters/inbound/web/static/<이름>  새:` 줄을 읽어 그 이름만 더 허용했다.

- 의미 유지: KAN-48 표 파일이 모두 있어야 한다(6b2), 5b까지의 파일이 있어야 한다(20_5b), 하위 폴더가 없어야 한다는 검사는 그대로다. 더 허용하는 것은 KAN-54 spec이 "새"로 적은 두 이름뿐이고, `test_later_spec_new_files_are_read`가 읽은 결과를 `{"sw.js", "view-notify.js"}`로 못 박아 정규식이 넓게 잡거나 아무것도 못 잡는 것을 막는다. spec 표를 읽는 방식도 기존 테스트와 같다.
- 약해진 곳: 두 테스트는 KAN-54 새 파일을 "있어도 됨"으로만 보고 "있어야 함"은 보지 않는다. QA 새 로컬 테스트 `test_ac24_1_new_static_files_exist_directly_under_static`가 두 파일이 있고 JS로 받아짐을 확인해 채웠다. 그래서 고치지 않았다.
- 앞으로: KAN-56 PR 12 등이 `static/`에 새 파일을 더하면 같은 함수에 그 spec을 더해야 한다(리드 ①, 기록할 것).

### 6. 운영 환경 점검 (spec 14장)

11a는 서버 코드를 바꾸지 않는다. 서버 쪽 항목은 7b 보고서 5장 그대로이고, 이 PR에서 본 것만 적는다.

| 항목 | 11a에서 |
| --- | --- |
| 로그 수준 | 해당 없음(서버 변경 없음). 화면 주소 질의는 `test_ac24_7_conversation_query_is_not_logged`(DEBUG) |
| 비용 드는 호출 | 화면 테스트는 가짜 구독과 `FakePush`만. 푸시 서비스로 나가는 요청 없음(파일 전체) |
| 백그라운드 작업과 DB 연결 | 해당 없음(7b `test_ac24_2_no_transaction_held_while_sending`) |
| 격리 수준과 경합 | 해당 없음(서버). 화면 경합은 8.10 테스트 셋 |
| 여러 파드 | 해당 없음 |
| 접근 로그 | `test_ac24_7_conversation_query_is_not_logged`: 앱 요청 로그는 경로만(`path=/`), 값 없음. uvicorn 접근 로그 필터(spec 14장 "기존 `DropQueryString`")는 TestClient에 없어 확인 못 함 |
| HTTPS | 확인 못 함: 배포 주소(SQ-4, 사람). HTTP면 `unsupported`가 될 것으로 spec이 정했고, `unsupported` 표시는 `test_ac24_5_unsupported_browser_says_so`로만 봄 |
| 나가는 길(egress) | 확인 못 함(SQ-5). 화면과 무관 |
| 비밀값 | 화면은 공개 키를 `GET /v1/push`로만 받는다: 구독에 넘긴 키 = 서버 응답 키(`test_ac24_1_turn_on_asks_once_registers_and_shows_on`). 키 없는 서버는 `AC24-5` 화면 테스트. 배포 비밀값 등록은 사람 할 일 ④(이 PR merge 전) |

### 7. 실행 명령과 숫자

QA 커밋 기준(Dev `adede8f` + QA `b59e3ee`·`ea1077f` + 이 보고서):

```bash
uv run pytest -q tests/acceptance/test_qa_ac24_11a_static.py      # 5 passed
uv run pytest -m "not ui and not perf and not pg" -q              # 3224 passed, 3 skipped, 777 deselected, 2 xfailed (Dev 3219 + QA 5)
uv run ruff check . && uv run ruff format --check .               # 통과
uv run pytest -m ui tests/ui/test_qa_ac24_11a_push_screen.py      # 로컬 실행 못 함(브라우저 다운로드 막힘) → CI ui
```

CI `ui`: `b59e3ee` 473 passed 1 failed(`test_ac24_1_opening_screen_and_reading_state_never_asks_permission`: ID 바꾸기 뒤 대화 보기로 돌아가 "알림과 기록" 보기의 버튼이 보이지 않음 — 테스트 결함, 보기를 다시 열도록 고침) → `ea1077f` **474 passed**(Dev 438 + QA 36). CI `test` 3224 passed. 건너뛰기·xfail로 통과시킨 QA 테스트 없음.

### 8. CI 실행·리포트 링크

| 무엇 | 링크 |
| --- | --- |
| CI (QA 테스트 커밋 `ea1077f`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49709415158: `test` success, `ui` success, `pg` success, `allure-report` success. 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49709415106 `build` success |
| CI (첫 QA 커밋 `b59e3ee`, ui 1 실패) | https://github.com/psk84/sdlc-prototype1/actions/runs/49708225582 |
| 테스트 리포트 | CI `allure-report` 잡 산출물(같은 실행). 화면 실패 스크린샷은 `allure-results-ui` 산출물 |
| CI (보고서 커밋) | PR #67 check-runs에서 확인(문서만 바뀜) |
