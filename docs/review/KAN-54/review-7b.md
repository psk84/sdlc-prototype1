# KAN-54 리뷰 — PR 7b (웹 푸시 보내기)

작성: Review Agent · 2026-12-16 · 기준: spec `docs/specs/KAN-54/spec.md`(G2 위임 통과, `docs/specs/sprint6-g2-review.md` 반영)의 7b 부분(17장 2번째 줄: 5장, 7.1~7.2 보내기, 7.3, 7.4~7.6, 11장, 12장 로그, 그리고 9.3 `delete_ids`, 9.4 마지막 두 줄, 10장 VAPID `exp`, 13장, 14장, 15장 `AC24-2`~`AC24-5` 행·Dev 필수 단위 테스트 `webpush`·`push_notifier`·키 스크립트, 18장 W-5~W-9, 19장 SQ-4~SQ-7), 기획서 S24 `AC24-2`·`AC24-3`·`AC24-4`·`AC24-5`, 정책서 POL-66·POL-17·POL-19, 7a 리뷰 `docs/review/KAN-54/review-7a.md` R-2, QA 보고서 `docs/qa/KAN-54/qa-report-7b.md`.

## PR 7b KAN-54 PR #64 (`agent/dev-KAN-54-7b`, 중간 PR)

대상: Dev 커밋 4개(`00523f1` 7a R-2 호스트 글자, `5b9d2bc` 7b-1 보내기·가짜·리마인더 연결, `37c6c45` 7b-2 실제 어댑터·설정·키 스크립트, `73b70d6` 상태 파일), QA 커밋 3개(`ac2110c` main `1a1a03b` merge, `f7b0bfa` 인수 테스트·보고서, `9ea6263` CI 링크), 리뷰 커밋(R-4 테스트 정리, 이 보고서, 상태 파일). base main `1a1a03b`(QA merge로 PR 안에 들어 있음), 쌓인 PR 아님, 마이그레이션 없음. 리드 수정 커밋 없음(I-44). 범위 밖(지적하지 않음): 아침 브리핑 푸시(8b), 화면·서비스 워커(11a).

### 1. 결론

**merge 가능.** 커밋 뒤 보내기(5.1), `PushNotifier`(5.2: 사용자별 읽기 → 등록마다 보내기 → 만료 지우기, 30초 예산, 다시 보내지 않음), 푸시 글(5.3, 본문은 할 일 제목만), 리마인더 연결(5.4), 포트·가짜·꺼진 어댑터(7.1~7.3), 실제 어댑터(7.4: 키 검사 표, RFC 8292 VAPID, RFC 8291 aes128gcm, 리다이렉트 안 따름, 응답 대응), 키 스크립트(7.6), 환경 변수(11장), 로그(12장)가 spec대로다. 리드가 짚은 보안 항목을 코드와 실행으로 모두 확인했다(5장). 차단 0, 주요 0, 경미 1(R-4, 리뷰 커밋에서 고침), 제안 3(R-1~R-3, 기록만). 7a 리뷰 R-2는 들어왔다. 크기는 `app/` 507줄(예상 332의 1.53배)로 400을 넘지만 리드가 ③ 크기 예외로 받아들였다(차단 아님). QA 결함 0, spec 질문 0, 하네스 요청 0. 사람 결정 항목 없음.

**Dev 해석으로 spec을 고친 수: 0.** Dev가 적은 해석(6장 표)은 spec이 "예시"·"선택"으로 둔 시그니처·동작이거나 spec보다 엄격한 쪽, 또는 spec이 꼴을 정하지 않은 로그 한 줄이라 spec을 고치지 않았다(I-34).

### 2. 지적 목록

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 제안 | `app/application/push_notifier.py:62` | spec 5.2(2-a 실패는 정하지 않음), 5.1-2 | 사용자별 등록 읽기(2-a)에서 DB 예외가 나면 잡지 않아 그 확인의 **남은 사용자 푸시를 모두 건너뛰고** `ReminderService.run_due` 밖으로 예외가 나간다(`reminder_service.py:112`). 메시지·알림 상태는 이미 커밋돼 그대로이고(5.1-2 지킴) 작업 루프가 `reminder job error reason=<예외 이름>`을 남기고 계속 돌아 해는 작다. 8b에서 브리핑도 같은 `PushNotifier`를 쓰므로 그때 사용자 하나의 읽기 실패를 로그 한 줄(`reason=<예외 이름>`)로 남기고 다음 사용자로 가게 하면 꼴이 고르다 | 기록만. 8b Dev 참고 |
| R-2 | 제안 | `app/adapters/outbound/push/webpush.py:125`·`:171` | 문서 근거 없음(W-1 방어 깊이) | 보낼 때 저장된 주소를 다시 검사하지 않는다. 등록 API(`push_rules`)가 유일한 입구라 지금은 `https`·허용 호스트·LDH 주소만 저장되지만, 7a는 이미 배포됐고(main `e89046c` deploy success) R-2 전 규칙으로 저장된 등록이 LDH 밖 글자를 가질 수 있다(7a 리뷰: 끝 라벨이 허용 이름이라 해 없음). 또 `build_opener`의 기본 처리기에 `file:`·`ftp:`가 남아 있다. 보내기 직전 `https` scheme만 확인하거나 `push_rules`로 다시 보면 한 겹 더 막는다 | 기록만 |
| R-3 | 제안 | `app/adapters/outbound/push/webpush.py:129` | spec 13장(30초 예산), W-8 | `urlopen(timeout=5)`은 소켓 연산마다의 제한이라 DNS 지연이나 응답을 천천히 흘리는 서버면 한 번 보내기가 5초를 넘을 수 있고, 30초 예산은 보내기 **전**에만 본다. 대상이 큰 회사 푸시 서비스 넷이라 위험은 낮다 | 기록만 (7장 남은 위험) |
| R-4 | 경미 | `tests/unit/test_webpush.py:195`·`:196` | 15장 Dev 필수 단위 테스트(시간 초과·`URLError`) | `test_transport_errors_are_failed_with_reason` 매개 변수 표에 `(TimeoutError("timed out"), "timeout")`이 두 번 있었다(같은 꼴을 두 번 돌림, 빠진 꼴은 없음) | **고침(리뷰 커밋)**: 겹친 줄을 지움. 테스트 1개 줄어 `not ui and not perf and not pg` 3210 passed |

### 3. 문서 대조표

| spec 절 | 결과 | 근거 |
| --- | --- | --- |
| 2장 바뀌는 파일·의존 방향 | 맞음 | 7b 몫 파일만. `cryptography`는 `app/adapters/outbound/push/`(`fake.py`, `webpush.py`)와 `scripts/`에서만 import, `test_architecture.py` `FORBIDDEN` 통과. `push_notifier`·`reminder_service`·`notices`는 `ports`만 본다. 모델 이름 없음 |
| 5.1 원칙 | 맞음 | ① 등록 읽기 UoW를 닫은 뒤 보냄, `_fire`의 쓰기 UoW는 반환 전에 닫힘, `run_due`는 루프 뒤 한꺼번에 `notifier.send` ② 어떤 결과도 메시지·알림 상태를 바꾸지 않음 ③ 모든 메시지 뒤 보냄(`test_ac24_2_pushes_after_the_notice_is_committed`) ④ 다시 보내지 않음(W-6) |
| 5.2 `PushNotifier.send` | 맞음 (R-1 제안) | 0 꺼짐·빈 목록이면 DB도 안 읽음, 1 `monotonic` 주입, 2-a 읽기 트랜잭션, 2-b 예산 `>` 30초면 `dropped`, 2-c `delete_ids` 쓰기 트랜잭션. 어댑터 예외 `FAILED`, 2-c 실패 로그만. `PushMessage.payload()` 여섯 칸, `ensure_ascii=False`·`(",", ":")`. TTL·급함 `DELIVERY`(W-7) |
| 5.3 푸시 글 | 맞음 (리마인더 두 줄) | `notices.reminder_push`: `AI 비서 알림`·`AI 비서 늦은 알림`, 본문 `todo.title`, tag `reminder-{todo_id}`. 브리핑 줄은 8b |
| 5.4 리마인더 연결 | 맞음 | `ReminderService(uow_factory, clock, notifier=None)`, `_fire`가 `(결과, PushItem \| None)`, `sent`·`late`만 푸시, `RunResult` 그대로. 기존 호출·테스트 그대로 |
| 6장 | 해당 없음 | 8a·8b |
| 7.1 `PushPort` 보내기 | 맞음 (Dev 해석 ①) | `PushOutcome` 셋, `PushTarget`에 `subscription_id`를 더함(시그니처는 예시, 12장 로그용), `PushPort.send` |
| 7.2 `FakePush` 보내기 | 맞음 | `.sent`(`SentPush`), `.gone`·`.failing`(`.sent`에 안 넣음), `.payloads(endpoint=None)`, `threading.Lock` |
| 7.3 `DisabledPush.send` | 맞음 | `FAILED`, 부르지 않음(`available` 거짓) |
| 7.4 키 검사 표 | 맞음 | `build_push`: 셋 다 없음 INFO `not_configured`, 일부 WARNING `missing=<이름,…>`, 틀림(비밀 키 32바이트 아님·base64url 아님·범위 밖, 공개 키 65바이트 `0x04` 아님·짝 다름, `subject`) WARNING `field=<이름>`, 맞음 INFO `push enabled`. 앱은 늘 뜸(W-5) |
| 7.4 VAPID (RFC 8292) | 맞음 | 머리 `{"typ":"JWT","alg":"ES256"}`, `aud`=`scheme://host`(포트는 443만 저장되므로 기본 포트 생략이 맞음), `exp`=벽시계+12시간 정수(RFC 8292 24시간 한도 안), `sub`, DER → `r‖s` 64바이트, `Authorization: vapid t=…, k=…`. 1시간 다시 쓰기(선택)는 넣지 않음(Dev 해석 ①) |
| 7.4 암호화 (RFC 8291) | 맞음 | 식이 spec 7.4와 줄마다 같음. 부록 A 벡터 바이트 일치(`test_rfc8291_appendix_a_vector`), 보낼 때마다 새 salt·새 보내는 쪽 키, 브라우저 쪽 계산으로 풀림(Dev·QA 둘 다), 다른 키로는 안 풀림 |
| 7.4 보내기·응답 대응 | 맞음 | 머리 넷 + `Authorization`, 시간 제한 `WEB_PUSH_TIMEOUT_SECONDS`, 리다이렉트 처리기 없음, 2xx `SENT`, 404·410 `GONE`, 그 밖 HTTP `FAILED`(403 지우지 않음, SQ-6), 시간 초과·`URLError`·`OSError`·예외 `FAILED`. `transport` 주입. TLS 검증은 urllib 기본 |
| 7.5 라이브러리 | 맞음 | 새 의존성 없음(7a에서 `cryptography`). `pywebpush` 없음 |
| 7.6 키 스크립트 | 맞음 | 표준 출력 두 줄, 파일 안 씀, 짝 맞음(`test_make_vapid_keys.py`, QA 프로세스 실행) |
| 8장 | 해당 없음 | 11a·11b |
| 9.3 `delete_ids` | 맞음 | 빈 목록 0, `IN` 지우기, 사용자 가리지 않음. `[sqlite]`·`[pg]` |
| 9.4 마지막 두 줄 | 맞음 | 보내기와 끄기 겹침은 받아들임(해당 없음). 리마인더 확인 둘 동시: 잡은 쪽만 푸시(`test_ac24_2_two_reminder_runs_push_once[sqlite]`·`[pg]`, Dev `test_reminder_push.py`) |
| 10장 시계 | 맞음 | VAPID `exp`는 `time.time`(주입 `wall_clock`), 예산은 `time.monotonic`(주입) |
| 11장 환경 변수 | 맞음 | 넷, 비밀 키 `Field(repr=False)`, 빈 글자 `None`(`_blank_is_none`), 시간 제한 `gt=0`·`le=30`. `.env.example` 키 셋은 값 비움(시간 제한은 기본값 `5`, 다른 줄과 같은 관례) |
| 12장 로그 | 맞음 (Dev 해석 ① 한 줄 더함) | 표의 푸시 줄 여섯 꼴 그대로. 주소·키·페이로드·제목·JWT 없음(DEBUG 포함). 만료 지우기 실패 WARNING `push subscription remove failed reason=<예외 이름>` 더함 |
| 13장 비기능 | 맞음 | 푸시 지연·30초 예산 `test_push_notifier.py::test_budget_drops_the_rest_without_sending`(주입 `monotonic`) |
| 14장 운영 환경에서 달라지는 것 | 아래 표 | |
| 15장 `AC24-2`~`AC24-5`, `AC24-6`(밀린 주소) | 맞음 | QA 2장 표. 테스트가 Then을 페이로드 여섯 칸 동등, `GET /v1/push` 등록 수, 메시지 수·알림 상태로 본다. 건너뛰기·xfail 없음 |
| 15장 Dev 필수 단위 `webpush` | 맞음 (R-4 고침) | 부록 A 벡터, 왕복, JWT 서명 검증·`aud`·`exp`·`sub`, 상태 대응 200·201·404·410·301·307·400·403·413·429·500·503, 시간 초과·`URLError`·연결 오류·예외, 127.0.0.1로 301·302·303·307·308 안 따름, 키 검사 표 네 줄 + 틀린 꼴, `test_no_secret_in_logs` |
| 15장 Dev 필수 단위 `push_notifier` | 맞음 | 사용자 여럿, `GONE` 지움, 예산 `dropped`, 꺼짐이면 DB 안 읽음, `test_no_transaction_held_while_sending` |
| 15장 키 스크립트 | 맞음 | `tests/unit/test_make_vapid_keys.py` |
| 15.1 기존 테스트 영향 | 맞음 | `ReminderService(factory, clock)`·`RunResult`·`ReminderJob` 그대로, 기존 테스트 바뀜 없음 |
| 15.2 `CLAUDE.md` 가짜 어댑터 줄 | 맞음 | 7a 줄에 보내기 설명을 더함(Dev). 6장 웹 푸시 환경 변수 문단. 3장은 고치지 않음(I-38) |
| 17장 7b 행 | 맞음 | 5장, 7.1~7.2 보내기, 7.4~7.6, 11장, `.env.example`. 커밋 경계 spec대로(7b-1 / 7b-2) |
| 18장 W-5~W-9 | 맞음 | W-5 키 틀려도 앱 뜸, W-6 다시 안 보냄·404·410만 지움, W-7 TTL·급함, W-8 30초, W-9 고정 제목 |
| 19장 SQ-4·SQ-5 | 확인 못 함 → 남은 위험 | 사람 확인 |
| 19장 SQ-6·SQ-7 | 맞음 | 403 지우지 않고 로그만. `cryptography`만 |
| **크기** (D-9, I-29, I-41) | 400 넘음, 리드 ③ 예외 | 테스트를 뺀 `app/` 변경 **507줄**(+487 −20, 11개 파일, `git diff --numstat origin/main...HEAD -- app/`). spec 예상 약 332, **배수 1.53배**. 늘어난 곳은 `webpush.py` 187(예상 140), `push_notifier.py` 111(예상 65). 커밋 경계 R-2 4 / 7b-1 `5b9d2bc` 271 / 7b-2 `37c6c45` 232. PR 본문·상태 파일에 이유와 경계가 있다. 리뷰 커밋은 `app/`을 바꾸지 않음 |

**14장 운영 환경에서 달라지는 것 (I-45)**

| 항목 | 7b 대조 |
| --- | --- |
| 로그 수준 | 맞음: `test_webpush.py::test_no_secret_in_logs`(DEBUG), `test_push_notifier.py::test_logs_have_no_endpoint_keys_or_payload`, QA `test_ac24_2_debug_logging_never_shows_secrets_on_the_real_send_path`. 코드에도 주소·키·몸통을 넘기는 로그 호출이 없고, 예외는 `type(exc).__name__`만, `exc_info` 없음 |
| 비용 드는 호출 | 맞음: 테스트는 푸시 서비스로 요청을 보내지 않는다. `conftest`의 `app`·`live_server`는 `FakePush`, 실제 어댑터 테스트는 기록용 `transport`, 기본 urllib transport는 127.0.0.1 임시 서버(리다이렉트 검사)에만. QA 설정 테스트(`test_ac24_5_config_valid_is_enabled`, 키 스크립트)는 `transport` 없이 `WebPushSender`를 만들지만 등록만 하고 알림을 보내지 않는다(네트워크 없음, 코드로 확인) |
| 백그라운드 작업과 DB 연결 | 맞음: `test_no_transaction_held_while_sending`(열린 UoW 0, 쓰기 트랜잭션이 바로 열림), QA `[sqlite]`·`[pg]`. 리마인더 → 푸시 차례는 `run_due` 안. 작업 스레드 순서 자체는 테스트에서 꺼짐(QA 5장) |
| 격리 수준과 경합 | 맞음: `test_ac24_2_two_reminder_runs_push_once[pg]`, `delete_ids[pg]` |
| 여러 파드 | 맞음: 잡은 파드만 푸시(위 테스트) |
| 접근 로그 | 해당 없음: 새 HTTP 경로 없음 |
| HTTPS | 확인 못 함 → 남은 위험(SQ-4, 사람) |
| 나가는 길(egress) | 확인 못 함 → 남은 위험(SQ-5, 사람). 막혔을 때 꼴(`reason=network`, 메시지 그대로)은 테스트됨 |
| 비밀값 | 맞음: 없거나 틀리면 꺼짐·앱 뜸·로그에 값 없음, `repr` 숨김. repo에 실제 키 없음(5장) |

### 4. 테스트 읽기

- QA 인수 테스트와 Dev 단위 테스트 모두 Then을 실제 값으로 본다: 페이로드 dict 전체 동등, 선로 몸통을 브라우저 키로 풀어 같은 바이트, 등록 목록, 메시지 수, 로그 줄 글자 그대로. 건너뛰기·xfail 없음. `FakePush`가 가리는 실제 동작(암호화, 머리, 상태 대응, 리다이렉트)은 실제 어댑터에 기록용 `transport`를 넣은 테스트가 따로 덮는다.
- AC 밖 spec 동작: 예산 경계(정확히 30초는 보냄, `>`), 어댑터 예외 `FAILED`, 만료 지우기 실패 로그, 깨진 저장 키 `FAILED`(예외 아님), 키 검사 틀린 꼴 8개, 시간 제한 범위 모두 테스트가 있다. 2-a 읽기 실패는 spec이 정하지 않아 테스트 없음(R-1 제안).
- (I-15·I-31) uuid `id` 정렬: 새 코드에 정렬 없음. 등록 순서는 7a `list`(`created_at`, `id` 오름차순, spec 9.3). 테스트는 등록 사이에 `clock.advance(seconds=1)` 또는 고정 id(`sub-n`)를 써서 결정적이다.
- (I-22) 측정·성능 테스트 없음. (I-16·I-21·I-30) 화면 없음.
- 네트워크: 기본 실행에서 바깥으로 나가는 요청 없음(위 14장 "비용 드는 호출"). 리다이렉트 테스트는 프록시 환경 변수를 지우고 127.0.0.1에만 붙는다.

### 5. 리드가 짚은 것

| 확인할 것 | 결과 |
| --- | --- |
| 크기 | `app/` 507줄(+487 −20), 예상 332의 1.53배. 리드 ③ 예외라 차단 아님, 기록만 |
| 7a 리뷰 R-2(호스트 LDH) | 들어옴. `push_rules.py` `_HOST_CHARS = [a-z0-9.-]+`를 순서 3에서 허용 목록 비교 **앞**에 보고 `지원하지 않는 푸시 서비스예요.`(400). 7a가 든 세 꼴(`x\.`, `evil.com;.`, `a%2f.`)과 `_`·`!`·`$` 꼴이 400(6꼴), `wns2-par02p.notify.windows.com`·대문자 호스트·`web.push.apple.com`은 그대로 됨(3꼴, `tests/unit/test_push_rules.py`) |
| SSRF: 호스트 허용 목록 | 맞음. 보내는 주소는 등록 때 `push_rules`를 통과한 것만(https, 443, 사용자 정보 없음, 허용 이름 꼬리, LDH). 보낼 때 다시 보지는 않음(R-2 제안) |
| SSRF: 리다이렉트 안 따름 | 맞음. `_NoRedirect.redirect_request`가 `None` → 3xx는 `HTTPError`로 올라와 `FAILED`. 127.0.0.1 실제 서버로 301·302·303·307·308 모두 `Location`으로 두 번째 요청이 가지 않음(Dev·QA 각각) |
| SSRF: 시간 제한 | 맞음. `WEB_PUSH_TIMEOUT_SECONDS`(기본 5, ≤30)를 `opener.open(timeout=…)`에. 소켓 연산마다라는 한계는 R-3 |
| RFC 8291 암호화 | 맞음. HKDF 단계·info 문자열·`0x02` 구분자·rs 4096·idlen 65가 RFC와 같고 부록 A 결과 바이트와 일치. salt·보내는 쪽 키는 매번 새로 |
| VAPID JWT 클레임 | 맞음. `aud` 원점, `exp` 12시간(정수), `sub` `mailto:`·`https://`만 받음, ES256 `r‖s`. 공개 키로 서명 검증하는 테스트 있음 |
| 로그에 키·주소·몸통 없음 | 맞음. 로그 호출 전부 확인: 값은 등록 id·수·이유 코드·변수 이름·예외 이름뿐 |
| 커밋된 키 없음 (부록 A 벡터) | 맞음. diff에 더해진 고정 키·바이트 값은 `tests/unit/test_webpush.py:100`~`:126`의 다섯 개뿐이고(20자 넘는 base64url 꼴 문자열을 diff 전체에서 찾음), 모두 RFC 8291 부록 A에 실린 값이다: 보내는 쪽 비밀 키 `yfWPiYE-…`, 브라우저 공개 키 `BCVxsr7N…`, auth `BTBZMqHH…`, salt `DGv6ra1n…`, 결과 몸통 `DGv6ra1n…AAEABBBP4z9KsN…`(몸통 안 `BP4z9KsN…`는 부록 A의 보내는 쪽 공개 키로, 코드가 비밀 키에서 계산한 값과 같음). 이 서비스의 VAPID 키가 아니다. repo 전체에서 그 밖 65바이트(`B…` 87자)·32바이트 꼴 문자열과 `WEB_PUSH_VAPID_PRIVATE_KEY=<값>` 없음. `.env.example` 키 셋은 빈 값 |
| 보내는 동안 트랜잭션 없음 | 맞음. 코드: 읽기 UoW `with`를 닫고 보냄, `run_due`는 루프 뒤 보냄. 테스트: 보내는 중 열린 UoW 0, 다른 쓰기 트랜잭션이 1초 안에 열림(Dev), 다른 사용자 DELETE가 바로 204(QA `[sqlite]`·`[pg]`) |
| 테스트에서 실제 푸시 서비스 요청 없음 | 맞음. 4장 마지막 줄, 3장 14장 표 |
| Dev 해석 1~5 | 6장 |

### 6. Dev 해석 판단 (상태 파일 "기록할 것"·PR 본문 "spec과 다르게 한 점")

| # | 해석 | 판단 |
| --- | --- | --- |
| 1 | `PushTarget.subscription_id` 추가 | 받아들임(리드 ①). spec 7.1은 예시 시그니처이고, 12장 `push send failed subscription=<id> reason=…`를 이유를 아는 어댑터가 남기려면 id가 필요하다. 로그에 주소 대신 id를 쓰는 12장 목적과 맞다. `FakePush.failing`은 이 줄을 남기지 않지만 `push run … failed=n`은 남는다(QA 남은 위험 2, 결함 아님) |
| 2 | 만료 지우기 실패 WARNING `push subscription remove failed reason=<예외 이름>` | 받아들임(리드 ①). spec 5.2 "로그만"의 꼴을 정한 것. 값 없이 예외 이름만이라 12장 규칙 안 |
| 3 | JWT 1시간 다시 쓰기 안 함 | 받아들임(리드 ①). spec 7.4 "선택, 예시". 보낼 때마다 서명은 ECDSA 한 번이라 부담이 작고 캐시 상태가 없어 단순하다 |
| 4 | 7a R-2 LDH | 받아들임(리드 ①). spec 3.2보다 엄격한 쪽, 실제 푸시 호스트는 모두 LDH |
| 5 | RFC 8291 부록 A 공개 시험 벡터를 테스트에 둠 | 받아들임(리드 ①). spec 15장이 요구하는 테스트이고 값은 RFC 공개 예시(5장) |
| 6 | `container.push_notifier` 칸, VAPID `exp`는 `time.time` 주입 | 받아들임(리드 ①). spec 5.4·10장과 같다. 8b가 같은 칸을 쓴다 |
| 7 | 사용법 갱신(`CLAUDE.md` 6장·7장, `docs/deploy.md` 한 줄) | 받아들임(리드 ①). 3장은 고치지 않음(I-38) |

### 7. 리드 수정·흔들린 테스트·QA 질문·남은 위험

- 리드 수정 (I-44): 없음.
- 흔들린 테스트 (I-42): 없음. 이 브랜치의 CI 세 번(`73b70d6`, `f7b0bfa`, `9ea6263`) 모두 첫 시도 success. QA가 동시·트랜잭션 테스트를 5번 더 돌려 흔들림 없음.
- QA spec 질문: 0. 하네스 요청: 0.
- 남은 위험, 사람이 확인할 것:
  1. 실제 푸시 서비스(FCM, 모질라, 애플, WNS)가 이 VAPID·암호화를 받는지는 확인 못 함. RFC 벡터와 브라우저 쪽 복호화로만 고정됨. 배포 키 등록 뒤 사람이 확인(SQ-3).
  2. 배포 주소 HTTPS(SQ-4), 파드의 443 나가는 길(SQ-5) — 사람.
  3. R-3: 느린 응답·DNS 지연이면 한 확인의 푸시가 30초 예산을 조금 넘을 수 있음(메시지는 이미 남음).
  4. 7a 배포 뒤 R-2 전 규칙으로 저장된 등록이 있으면 LDH 밖 글자를 가진 주소로도 보낸다(R-2 제안, 허용 이름 꼬리라 해 없음).
  5. 키를 바꾸면 예전 등록은 403으로 남아 매 알림마다 `http_403` 경고가 쌓인다(SQ-6, 지우지 않기로 함). 화면 다시 켜기는 11a.

사람 할 일: VAPID 키를 만들어 배포 비밀값 등록(11a merge 전, 계획대로). main 워크플로 최근 `CI`·`deploy`(`1a1a03b`) success(I-27), 새 사람 할 일 없음.

### 8. G5

- 중간 PR(D-4). 결론 merge 가능, 사람 결정 0, QA 결함 0. merge 조건(CI·충돌)은 리뷰 커밋의 CI로 다시 본다. squash merge 권장(`KAN-54: 웹 푸시 보내기 (#64)`).
- merge 뒤: 상태 파일 "기록할 것"을 공용 표로(리드), Jira 스토리 진행, 다음 8a(main에서 시작). 8b Dev는 R-1 참고.

### 9. CI 실행·리포트 링크

| 무엇 | 링크 |
| --- | --- |
| QA 마지막 `9ea6263` | https://github.com/psk84/sdlc-prototype1/actions/runs/49690054729 (`test`·`pg`·`ui`·`allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49690054777 (`build` success) |
| 리뷰 커밋 | PR 코멘트와 상태 파일에 적음 |
| 테스트 리포트 | CI `allure-report` 잡 산출물 |

로컬(리뷰 커밋, R-4 반영): `uv run pytest -m "not ui and not perf and not pg" -q` → 3210 passed, 3 skipped, 710 deselected, 2 xfailed (R-4 전 `9ea6263` 3211 passed). `TEST_PG_URL=… uv run pytest -m pg -q -rs`(로컬 PostgreSQL 16) → 302 passed, 건너뜀 0. `ruff check`·`ruff format --check` 통과.
