# KAN-54 QA 보고서 — PR 7b (웹 푸시 보내기)

기준: spec `docs/specs/KAN-54/spec.md`(G2 승인, `docs/specs/sprint6-g2-review.md` 반영) 5장(5.1~5.4), 7.1·7.2(보내기), 7.3, 7.4(키 검사 표, VAPID, 암호화, 보내기·응답 대응·리다이렉트), 7.6, 9.4 마지막 행, 10장, 11장, 12장, 14장, 15장 `AC24-2`~`AC24-6` 행, 17장 7b 행, 18장 W-2·W-5·W-6·W-7·W-8. 기획서 S24 `AC24-2`·`AC24-3`·`AC24-4`·`AC24-5`, 정책서 POL-66·POL-17.

## PR 7b KAN-54 PR #64 (`agent/dev-KAN-54-7b`)

대상 Dev 마지막 커밋 `73b70d6`. PR이 main과 충돌(`CLAUDE.md` 가짜 어댑터 표 한 줄)해 CI가 돌지 않으므로 QA가 `origin/main`(`1a1a03b`, KAN-56 PR 10a merge)을 merge했다(`ac2110c`). 충돌은 `CLAUDE.md`뿐이고 양쪽을 살렸다: main의 "연습 통화 진행·끝 (KAN-56 10a)" 줄 + 이 PR의 "푸시 등록 (KAN-54 7a)" 줄(7b 보내기 설명이 들어간 쪽). 앱 코드는 충돌 없이 합쳐졌고 merge 뒤 전체 테스트가 통과했다(6장). `app/` 507줄은 리드가 ③ 크기 예외로 받아들였다.

QA는 애플리케이션 코드(`app/**`)와 Dev 테스트(`tests/unit/test_push_notifier.py`, `test_reminder_push.py`, `test_webpush.py`, `test_make_vapid_keys.py` 등)를 읽지 않았다(변이 검사 대상 PR 아님). merge 충돌은 `CLAUDE.md` 구간만 봤다. 쓴 것: 공개 HTTP API, 하네스(`fake_push`, `FakePush(available=False)`, `.sent`·`.payloads()`·`.gone`·`.failing`, `container.reminders.run_due()`, `container.push_notifier`, FixedClock, `tests/push_keys.py`, `db`·`pg_url` 픽스처), PR 본문 "QA에 넘길 것", spec이 적은 생성자(5.2 `PushNotifier(uow_factory, port, monotonic)`, 5.4 `ReminderService(uow_factory, clock, notifier)`, 7.4 `WebPushSender(..., transport, wall_clock)`, 7.1 `PushTarget`·`PushMessage`·`PushOutcome`), `Settings`의 11장 변수 칸, `scripts/make_vapid_keys.py`를 프로세스로 실행. 생성자 인자 이름은 `inspect.signature`로만 확인했다. 기대값은 spec 문장에서 정했다.

푸시 서비스로는 아무 요청도 보내지 않았다: `FakePush`, 또는 spec 7.4의 시험용 `transport`(기록만 하는 함수)를 넣은 `WebPushSender`. 기본 urllib transport는 리다이렉트 검사에서만 127.0.0.1 임시 HTTP 서버로 썼다. VAPID 키와 브라우저 쪽 키는 모두 테스트 실행 때 만들고 커밋하지 않는다.

### 1. 결론

**7b 범위 AC 4개(`AC24-2`, `AC24-3`, `AC24-4` 보내지 않음, `AC24-5` 메시지만)와 7a가 넘긴 `AC24-6` 밀린 주소 모두 통과. 새 인수 테스트 69개(로컬 67 + `pg` 2), 실패 0, 코드 결함 0, 하네스 요청 0, spec 질문 0. CI는 7장.**

리드가 짚은 것:

| 확인할 것 | 결과 | 테스트 |
| --- | --- | --- |
| 실제 푸시 서비스로 요청 없음 | 지킴. `FakePush`와 기록용 `transport`만 쓰고, 기본 transport는 127.0.0.1에만. 설정으로 켠 실제 어댑터(`push enabled`) 테스트는 등록까지만 하고 보내지 않음 | 파일 전체 |
| VAPID 키는 테스트 안에서 만듦 | 지킴. `vapid_pair()`·`ua_keys()`·키 스크립트 출력 모두 실행 때 만들고 파일·로그에 남기지 않음 | `test_qa_ac24_push_sending.py` |
| 로그에 주소·키·메시지 본문·개인 데이터 없음 (12장) | 통과. 12장 줄 꼴을 글자 그대로 확인: `push enabled`, `push disabled reason=not_configured`(INFO), `missing_config missing=<이름,…>`·`invalid_config field=<이름>`(WARNING), `push run sent=<n> gone=<n> failed=<n> dropped=<n>`(0이 아닐 때만), `push send failed subscription=<id> reason=http_<n>\|timeout\|network\|error`(WARNING), `push subscription removed subscription=<id> reason=gone`(INFO). DEBUG로 올린 실제 보내기 경로(성공·410·500) 뒤 모든 레코드(메시지와 레코드 칸 전체)에 주소 토큰, 호스트, `p256dh`, `auth`, VAPID 공개·비밀 키, JWT, 할 일 제목, `tag`, `aes128gcm` 없음. 설정 오류 로그에도 키·`subject` 값 없음 | `test_ac24_3_push_logs_have_ids_and_counts_only`, `test_ac24_3_real_adapter_outcome_table` (13), `test_ac24_2_debug_logging_never_shows_secrets_on_the_real_send_path`, `test_ac24_5_config_*` |
| 푸시 글은 할 일 제목만 | 통과. `FakePush` 페이로드 6칸이 5.2·5.3 값과 정확히 같음. 대화의 사적인 문장·다른 할 일·다른 사용자 할 일·알림 메시지 문장이 페이로드에 없음. 실제 어댑터의 선로 몸통을 테스트가 RFC 8291대로 브라우저 키로 풀어 같은 6칸을 확인, 평문 제목은 선로에 없고 다른 브라우저 키로는 안 풀림 | `test_ac24_2_each_registered_browser_gets_one_push_with_title_only`, `..._push_text_has_no_other_content`, `test_ac24_2_real_adapter_sends_encrypted_title_only_payload`, `..._wrong_key_cannot_read_payload` |

### 2. AC별 결과

| AC | 테스트 | 결과 | 비고 |
| --- | --- | --- | --- |
| `AC24-2` 등록마다 하나, 제목만 | `test_ac24_push.py::test_ac24_2_each_registered_browser_gets_one_push_with_title_only`, `..._push_text_has_no_other_content` | 통과 | notice "알림: 보고서 제출" 1개, 알림 `SENT`, e1·e2 각 1(등록 차례), 페이로드 `{v:1, kind:"reminder", title:"AI 비서 알림", body:"보고서 제출", conversation_id:<알림 메시지의 대화>, tag:"reminder-<todo_id>"}`, `ttl_s 3600`·`urgency high`(W-7), LLM 호출 없음 |
| `AC24-2` 늦은 알림 제목 | `..._late_reminder_has_late_title` (3: 4분59초·5분·10분) | 통과 | 5분 이상 `AI 비서 늦은 알림`, 4분59초는 보통 제목. 본문·tag·대화 그대로 |
| `AC24-2` 그 사용자의 브라우저만 | `..._only_the_owners_browsers_get_the_push`, `..._endpoint_moved_to_other_user_pushes_only_to_new_owner` | 통과 | alice 알림은 bob 브라우저로 안 감, 각자 한 번. W-2로 옮겨 간 주소에는 alice 알림이 안 감 |
| `AC24-2` 한 확인에 알림 둘, 다시 보내지 않음 | `..._two_reminders_in_one_run_push_each_once` | 통과 | 알림마다 등록당 1, 다시 확인해도 더 없음(W-6) |
| `AC24-2` 커밋 뒤 보내기 (5.1-1·5.1-3) | `..._pushes_after_the_notice_is_committed` | 통과 | 보내는 순간 새 읽기에서 알림 메시지 2개와 `SENT` 둘이 보임(모든 메시지를 남긴 뒤 보냄) |
| `AC24-2` 푸시 없음 (5.4) | `..._no_push_for_missed_deferred_or_completed` | 통과 | 놓침(+24시간 1분) 없음, 답하는 중 미룸 동안 없음 → 표시 끝난 뒤 한 번 |
| `AC24-2` 실제 어댑터 | `test_qa_ac24_push_sending.py::test_ac24_2_real_adapter_sends_encrypted_title_only_payload`, `..._wrong_key_cannot_read_payload` | 통과 | 등록마다 POST 1번(주소 그대로), 머리 `Content-Encoding: aes128gcm`·`Content-Type: application/octet-stream`·`TTL: 3600`·`Urgency: high`, 시간 제한 5초(11장 기본), `Authorization: vapid t=<JWT>, k=<공개 키>`의 JWT 머리 `{"typ":"JWT","alg":"ES256"}`, 내용 `{aud: "https://<호스트>", exp: 벽시계+12시간, sub}`, 서명이 공개 키로 검증됨(RFC 8292). 몸통 rs 4096·idlen 65·`0x04` 공개 키, 풀면 5.2 여섯 칸. 보낼 때마다 새 salt |
| `AC24-2` 동시 확인 (9.4 마지막 행) | `test_ac24_2_two_reminder_runs_push_once` (`[sqlite]`·`[pg]`) | 통과 | `ReminderService` 둘이 `Barrier` 뒤 동시에: 메시지 1개, 등록마다 푸시 1개. 로컬에서 각 5번 더 돌려 흔들림 없음 |
| `AC24-3` 만료 등록 | `test_ac24_push.py::test_ac24_3_expired_registration_is_removed_and_others_still_get_it`, `..._all_registrations_expired_message_still_stays` | 통과 | `gone={e1}` → 메시지 1개 그대로, `SENT`, e2만 받음, `GET /v1/push` 1개(e2). 다음 알림도 e2로만. 모두 만료면 메시지·상태 남고 등록 0 |
| `AC24-3` 실패는 남김, 다시 안 보냄 | `..._failed_push_keeps_registration_and_is_not_retried` | 통과 | `failing={e2}` → e2 남음, 다음 확인들에서 다시 보내지 않음(W-6) |
| `AC24-3` 실제 어댑터 응답 대응 (7.4) | `test_qa_ac24_push_sending.py::test_ac24_3_real_adapter_outcome_table` (13), `..._transport_bug_is_failed_not_crash` | 통과 | 200·201·202 → SENT. 404·410 → 등록 지움 + INFO 로그. 400·403·413·429·500·503 → 남김 + WARNING `reason=http_<n>`(403도 지우지 않음, SQ-6). `TimeoutError` → `reason=timeout`, `URLError` → `reason=network`, 예상 밖 예외 → `reason=error`, 어느 경우도 메시지 1개 그대로·다른 등록은 받음·다시 확인에서 다시 안 보냄 |
| `AC24-3` 리다이렉트 안 따름 (7.4, SSRF) | `..._default_transport_does_not_follow_redirects` (301·302·303·307·308) | 통과 | 기본 urllib transport로 127.0.0.1: 3xx → FAILED이고 `Location`(/landed)으로 요청이 가지 않음. 같은 서버 201 → SENT, 410 → GONE |
| `AC24-3` 시간 예산 (W-8) | `..._budget_drops_remaining_pushes_but_keeps_messages` (2) | 통과 | 한 번에 30초씩: 둘째(정확히 30초)까지 보내고 셋째 버림(`dropped=1`). 30.5초씩: 둘째부터 버림(`dropped=2`). 메시지 남음, 버린 등록은 지우지 않음 |
| `AC24-3` 결과 수 (5.2-3) | `..._push_notifier_result_counts` | 통과 | `PushRunResult(sent=1, gone=1, failed=1, dropped=0)`, 빈 목록·등록 없는 사용자 `PushRunResult()` |
| `AC24-3` 로그 (12장) | `test_ac24_push.py::test_ac24_3_push_logs_have_ids_and_counts_only`, `..._no_push_run_log_when_nothing_to_push` | 통과 | 1장 표 셋째 줄. `push run`은 0이 아닐 때만 |
| `AC24-4` 끈 뒤 보내지 않음 | `test_ac24_4_after_turning_off_that_browser_gets_no_push`, `..._all_turned_off_no_push_message_stays`, `..._other_users_failed_delete_does_not_stop_owner_push` | 통과 | 끈 브라우저로 안 감, 남은 브라우저는 받음. 모두 끄면 `sent` 0·메시지 남음. bob의 DELETE(404)는 alice 푸시를 막지 않음 |
| `AC24-5` 키 없음은 메시지만 | `test_ac24_5_without_keys_reminder_is_message_only`, `..._keys_removed_leftover_registrations_get_nothing`, `..._default_app_without_keys_reminder_is_message_only` | 통과 | `FakePush(available=False)`: 알림 메시지 1개, `SENT`, `sent` 0. 키가 있을 때 만든 등록이 남은 DB를 키 없는 서버로 열어도 푸시 시도 0, 등록 그대로(5.2-0), `push run` 줄 없음. `push`를 안 넘긴 앱(`DisabledPush`)도 메시지만 |
| `AC24-5` 키 설정 (7.4 첫 표, 11장, W-5) | `test_qa_ac24_push_sending.py::test_ac24_5_config_none_is_disabled_info`, `..._partial_is_disabled_with_names_only` (4), `..._invalid_is_disabled_with_field_name` (7), `test_ac24_5_config_valid_is_enabled` (2), `..._private_key_is_hidden`, `..._reads_environment_variable_names`, `test_ac24_5_env_example_has_names_without_values` | 통과 | 넷 다 앱이 뜸(`/health` 200). 없음·빈 글자 → `not_configured`, GET `available:false`, POST 409. 일부 → `missing=`에 빠진 이름만. 틀림(비밀 키 31바이트·base64url 아님, 공개 키 64바이트·`0x02`, 짝 안 맞음, `subject`가 `mailto:`·`https://` 아님) → `field=<이름>`. 맞음(`mailto:`·`https://`) → `push enabled`, GET이 그 공개 키, POST 201. 비밀 키는 `repr`·설정 오류 문장에 없음, 시간 제한 기본 5·0·31은 거부·30 됨. 환경 변수 이름 그대로 읽음. `.env.example` 셋은 값 비움 |
| `AC24-5` 키 스크립트 (7.6, Q-39) | `test_ac24_5_key_script_prints_two_matching_lines_and_writes_nothing` | 통과 | 표준 출력 두 줄(`WEB_PUSH_VAPID_PUBLIC_KEY=` 65바이트 `0x04`, `WEB_PUSH_VAPID_PRIVATE_KEY=` 32바이트), 비밀 키에서 나온 공개 키와 같음, 실행 디렉터리에 파일 없음, 실행마다 다른 키, 그 값으로 켜면 `push enabled` |
| `AC24-6` 밀린 주소 (7a가 넘김) | `test_ac24_push.py::test_ac24_6_evicted_endpoint_gets_no_push` | 통과 | 6개 등록 뒤 알림은 2~6번째로만, 첫째(밀림)로 안 감 |
| 운영: 트랜잭션 쥐지 않음 (14장) | `test_qa_ac24_push_sending.py::test_ac24_2_no_transaction_held_while_sending` (`[sqlite]`·`[pg]`) | 통과 | 보내는 도중 다른 사용자의 DELETE가 204로 1.5초 안에 끝남 |

### 3. 이 PR 밖 (다음 PR, 결함 아님)

| 항목 | 어디서 |
| --- | --- |
| 아침 브리핑 푸시(`kind:"brief"`, `ttl_s 10800`, `urgency normal`, 개수 문장, `AC25-7`) | 8b |
| `AC24-1`·`AC24-4`·`AC24-5` 화면, `AC24-7`(알림 누르면 그 대화) | 11a |

### 4. 결함·질문·하네스 요청·남은 위험

- 코드 결함: 없음.
- 하네스 요청: 없음. PR 본문 "QA에 넘길 것"과 spec이 적은 생성자·`transport`로 모두 재현했다.
- spec 질문: 없음.
- 남은 위험 (결함 아님):
  1. 키 짝이 안 맞을 때 로그 `field=`는 `WEB_PUSH_VAPID_PUBLIC_KEY`로 나온다. spec 7.4는 어느 이름인지 정하지 않아 테스트는 둘 다 받는다.
  2. `push send failed subscription=<id> reason=…`는 Dev 결정(상태 파일 "기록할 것", 리드 ①)대로 실제 어댑터가 남긴다. 그래서 `FakePush.failing`으로는 이 줄이 없고 `push run … failed=1`만 남는다. 실제 어댑터 경로에서 이 줄을 확인했다.
  3. "트랜잭션 쥐지 않음" 검사는 쓰기 트랜잭션(SQLite `BEGIN IMMEDIATE`)과 PostgreSQL 행 잠금을 잡는다. 이 앱의 파일 SQLite에서 읽기 트랜잭션만 쥔 경우는 다른 쓰기를 막지 않아 이 검사로는 드러나지 않는다(QA가 따로 해 본 결과: 쓰기 트랜잭션을 쥐면 DELETE가 5초 뒤 500, 읽기만 쥐면 바로 204). spec 5.1-1의 목적(다른 쓰기를 막지 않음)에는 맞는다.
  4. 실제 푸시 서비스(FCM, 모질라, 애플, WNS)가 이 VAPID·암호화를 받는지는 확인 못 함: 테스트는 RFC 규칙과 브라우저 쪽 복호화로만 본다(Dev 단위 테스트의 RFC 8291 부록 A 시험 벡터가 바이트를 고정). 배포 키 등록 뒤 사람이 확인(SQ-3·SQ-4·SQ-5).
  5. 비밀 키에서 공개 키가 나오는지 짝 검사를 하므로 키를 바꾸면 예전 등록은 403(SQ-6, 지우지 않음). 테스트로 403이 남는 것만 확인했다.

### 5. 운영 환경 점검 (spec 14장)

| 항목 | 7b에서 |
| --- | --- |
| 로그 수준 | `test_ac24_2_debug_logging_never_shows_secrets_on_the_real_send_path`(DEBUG, 실제 어댑터 성공·410·500, 주소·키·JWT·페이로드 없음), `test_ac24_3_real_adapter_outcome_table`(13꼴 DEBUG), `test_ac24_3_push_logs_have_ids_and_counts_only`. spec이 적은 Dev 단위 `tests/unit/test_webpush.py::test_no_secret_in_logs`도 있음(읽지 않음, 전체 실행에서 통과) |
| 비용 드는 호출 | 기본 테스트는 네트워크를 쓰지 않음: `conftest`가 `FakePush`, QA 실제 어댑터 테스트는 기록용 `transport`, 기본 transport는 127.0.0.1(`test_ac24_3_default_transport_does_not_follow_redirects`). 설정으로 켠 앱(`test_ac24_5_config_valid_is_enabled`, 키 스크립트 테스트)은 등록만 하고 보내지 않음 |
| 백그라운드 작업과 DB 연결 | `test_ac24_2_no_transaction_held_while_sending[sqlite]`·`[pg]`, `test_ac24_2_pushes_after_the_notice_is_committed`. 작업 스레드 안의 차례(리마인더 → 푸시)는 `run_due()` 직접 호출로만 봄(테스트에서 스레드 꺼짐) |
| 격리 수준과 경합 | `test_ac24_2_two_reminder_runs_push_once[pg]`(9.4 마지막 행) |
| 여러 파드 | 같은 테스트: 확인 둘이 같은 알림을 잡아도 잡은 쪽만 푸시(파드 둘과 같은 꼴, 같은 프로세스 스레드로) |
| 접근 로그 | 7b는 새 HTTP 경로 없음. 7a `test_ac24_push_paths_never_log_endpoint_or_keys` 그대로 통과 |
| HTTPS | 확인 못 함: 배포 주소, 사람 확인(SQ-4) |
| 나가는 길(egress) | 확인 못 함: 클라우드에 AWS 접속 없음(SQ-5). 막혔을 때의 꼴(`URLError` → `reason=network`, 메시지 그대로)은 `test_ac24_3_real_adapter_outcome_table[URLError]` |
| 비밀값 | `test_ac24_5_config_*`(없음·일부·틀림·맞음, 앱은 늘 뜸, 값 없는 로그), `test_ac24_5_config_private_key_is_hidden`, `test_ac24_5_env_example_has_names_without_values`, `test_ac24_5_key_script_prints_two_matching_lines_and_writes_nothing`. 배포 비밀값 등록은 사람 할 일 |

### 6. 실행 명령과 숫자

QA 커밋 기준(Dev `73b70d6` + main `1a1a03b` merge `ac2110c` + QA 테스트):

```bash
uv run pytest -q tests/acceptance/test_ac24_push.py tests/acceptance/test_qa_ac24_push_sending.py
                                                                  # 168 passed, 2 deselected (pg)
                                                                  #  = 7a 101 + 7b 22 (test_ac24_push.py) + 45 (새 파일)
TEST_PG_URL=postgresql+psycopg://postgres:postgres@localhost:5432/postgres \
  uv run pytest -q -m pg -rs tests/acceptance/test_qa_ac24_push_sending.py
                                                                  # 2 passed, 건너뜀 0 (로컬 PostgreSQL 16)
uv run pytest -m "not ui and not perf and not pg" -q              # 3211 passed, 3 skipped (live, 원래부터), 710 deselected, 2 xfailed
TEST_PG_URL=… uv run pytest -m pg -rs -q                          # 302 passed, 건너뜀 0
uv run ruff check . && uv run ruff format --check .               # 통과
```

merge 전(Dev `73b70d6` + QA 테스트)에는 `not ui and not perf and not pg` 3107 passed(Dev 3040 + QA 67), `-m pg` 259 passed였다. 동시·트랜잭션 테스트(`[sqlite]`·`[pg]`)는 5번 더 돌려 모두 통과했다. 화면 테스트(`-m ui`)는 이 PR이 화면을 바꾸지 않아 CI `ui` 결과로 본다(세션에 브라우저 없음).

### 7. CI 실행·리포트 링크

| 무엇 | 링크 |
| --- | --- |
| CI (QA 커밋 `f7b0bfa`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49688542055: `test` success, `pg` success, `ui` success, `allure-report` success. 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49688542128 `build` success |
| 테스트 리포트 | CI `allure-report` 잡 산출물 |
