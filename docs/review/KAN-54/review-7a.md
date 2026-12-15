# KAN-54 리뷰 — PR 7a (웹 푸시 등록)

작성: Review Agent · 2026-12-15 · 기준: spec `docs/specs/KAN-54/spec.md`(G2 위임 통과, `docs/specs/sprint6-g2-review.md` G-1·G-3·G-5 반영)의 7a 부분(2장, 3.1·3.2, 4.1~4.3·4.5, 7.1~7.3·7.5, 9.1~9.4 푸시, 11장 해당 없음, 12장, 14장, 15장 `AC24-*` API 행·Dev 필수 단위 테스트 `push_rules`·마이그레이션, 15.1, 15.2, 17장 7a 행, 18장 W-1~W-4·W-23·W-24, 19장 SQ-1·SQ-3·SQ-7·SQ-8), 기획서 S24 `AC24-1`·`AC24-4`·`AC24-5`·`AC24-6`, 정책서 POL-66·POL-1·POL-2·POL-17과 8장, QA 보고서 `docs/qa/KAN-54/qa-report-7a.md`.

## PR 7a KAN-54 PR #62 (`agent/dev-KAN-54-7a`, 중간 PR)

대상: Dev 커밋 5개(`cb77794` 모델·에러·입력 규칙, `10c5fce` 저장소·마이그레이션 0010, `9d0ca4c` 서비스·포트·어댑터, `75c530a` API, `a010e7a` 상태 파일), QA 커밋 3개(`8927e46` main `facd109` merge, `6b51bfb` 인수 테스트·보고서, `0631d49` CI 링크), Dev D-1 고침 `cf9e03c`, 리뷰 커밋(R-1 고침, `CLAUDE.md` 가짜 어댑터 줄, QA 보고서 "D-1 재확인", 이 보고서, 상태 파일). base main `facd109`, 쌓인 PR 아님. 리뷰 시작 때 `origin/main`이 PR 안에 이미 들어 있어(QA merge) 다시 합칠 것이 없었다. 리드 수정 커밋 없음(I-44). 범위 밖(지적하지 않음): 보내기·`send`·`PushTarget`·`PushOutcome`·`build_push`·`WEB_PUSH_*`·`webpush.py`·키 스크립트·`.env.example`(7b), 화면(11a).

### 0. G4 재확인 (리드 ② 결정, 한 번 왕복을 줄이려고 Review가 맡음)

QA 테스트를 손대지 않고 `cf9e03c` 위에서 다시 돌렸다.

| 무엇 | 결과 |
| --- | --- |
| `uv run pytest -q tests/acceptance/test_ac24_push.py tests/acceptance/test_qa_ac24_push_storage.py` | 108 passed, 7 deselected, 실패 0 (QA 때 104 passed, 4 failed) |
| D-1 네 꼴 `[bad_ipv6_bracket]`·`[stray_bracket]`·`[nfkc_userinfo_trick]`·`[nfkc_fullwidth_at]` | 4 passed, 모두 400 `INVALID_REQUEST` |
| `TEST_PG_URL=… uv run pytest -q -m pg tests/acceptance/test_qa_ac24_push_storage.py` | 7 passed (로컬 PostgreSQL 16) |
| CI `cf9e03c` (run 49663868039) | `test`·`pg`·`ui`·`allure-report`·이미지 `build` 모두 success |

**D-1 닫힘, 열린 코드 결함 0 → G4 통과.** QA 보고서 4장에 "D-1 재확인" 줄을 더했다.

### 1. 결론

**merge 가능.** 등록 API 셋(4.1~4.3), 입력 검사(3.2), 사용자당 5개와 밀어내기(3.1, `AC24-6`), 같은 주소 옮김·다시 등록(W-2·W-3), 키 없음 409·지우기 됨(W-4), 저장소·마이그레이션(9장)이 spec대로다. 리드가 짚은 여섯 가지를 코드와 실행으로 모두 확인했다(5장). 차단 0, 주요 0, 경미 1(R-1, 리뷰 커밋에서 고침), 제안 2(기록만). 크기는 `app/` 573줄(예상 398의 1.44배)로 400을 넘지만 리드가 ③ 크기 예외로 받아들였다. QA spec 질문 0, 하네스 요청 0. 사람 결정 항목 없음.

**Dev 해석으로 spec을 고친 수: 0.** Dev가 상태 파일 "기록할 것"에 적은 해석(마이그레이션 번호 0010, 안쪽 공백·제어 문자·빈 조각·호스트 없음·NFKC로 바뀌는 주소도 400, 키는 `=` 없이 저장, 유일 위반을 flush에서 잡음, 7a가 쓰는 메서드만, 새 에러 API 메시지)은 spec이 "예시"로 둔 시그니처이거나 spec 문장보다 엄격한 쪽이라 spec을 고치지 않았다(I-34). 마이그레이션 번호는 리드 ①(SQ-1)로 이미 정해졌다.

### 2. 지적 목록

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 경미 | `app/application/push_service.py:78`, `app/adapters/outbound/persistence/repositories.py:941` (`trim`) | spec 3.1·9.3, `AC24-6` "6번째 있음", I-31 | `trim`이 `created_at` 내림차순, 같으면 uuid `id` 내림차순으로 다섯 개를 남겨, 방금 넣은 등록과 `created_at`이 같으면(같은 시계 값) 또는 앞서면(파드 시계 차이·NTP 되감기) uuid 순서에 따라 **방금 넣은 등록이 지워질 수 있었다.** 응답은 201과 그 id인데 저장에는 없다. FixedClock으로 같은 시각에 6개를 40번 등록해 4번 재현했다. 운영에서는 마이크로초 시각이라 드물지만 여러 파드에서 생길 수 있다 | **고침(리뷰 커밋, Dev 역할)**: 포트·저장소 `trim(user_id, keep, protect=None)`(spec 9.3 시그니처는 예시), `protect` id를 먼저 남기고 나머지를 새것부터. 서비스가 `protect=new.id`. 테스트 2개 더함: `test_push_repository.py::test_trim_never_drops_the_protected_row`(`[sqlite]`·`[pg]`), `test_push_service.py::test_sixth_registration_is_kept_when_times_are_equal`. 고치기 전 둘 다 실패 확인. `app/` +4줄 |
| R-2 | 제안 | `app/application/push_rules.py:66` | 문서 근거 없음(W-1 방어 깊이) | 호스트 글자를 LDH(`a-z0-9-.`)로 좁히지 않아 `https://x\.fcm.googleapis.com/…`, `https://evil.com;.fcm.googleapis.com/…`, `https://a%2f.fcm.googleapis.com/…`이 통과한다. 끝 라벨이 늘 허용 이름이라 DNS는 그 회사 영역 안에서만 풀리고(내부망·IP로 갈 길 없음) 해는 없다. 7b가 이 주소로 실제 요청을 보내기 시작하므로 그때 LDH 검사를 더하면 방어가 한 겹 늘어난다 | 기록만. 7b Dev 참고 |
| R-3 | 제안 | `app/application/push_rules.py:69` | 문서 근거 없음 | 포트 `:0443`처럼 앞 0이 붙은 443도 통과한다(`urlsplit`이 443으로 읽음). 보낼 때도 443이라 해 없음 | 기록만 |

### 3. 문서 대조표

| spec 절 | 결과 | 근거 |
| --- | --- | --- |
| 2장 바뀌는 파일·의존 방향 | 맞음 | 7a 몫 파일만. `cryptography`는 `app/adapters/outbound/push/fake.py`에서만 import(`grep`, `test_architecture.py::test_cryptography_is_imported_only_in_push_adapters`, `FORBIDDEN`에 `"cryptography"`). application·domain은 프레임워크를 import하지 않음 |
| 3.1 `PushSubscription`, `PUSH_MAX_PER_USER = 5` | 맞음 | `domain/models.py`. "가장 오래된" 순서는 R-1 고침 뒤에도 그대로(새 등록만 보호) |
| 3.2 입력 검사 순서 1~5 | 맞음 (보수적 해석 포함) | 순서 1 길이·앞뒤 공백, 순서 2 `https`·`@` 없음·포트 없음/443·`#` 없음 + 안쪽 공백·제어 문자·NFKC 변화·파싱 오류도 400(D-1 고침), 순서 3 허용 목록 같음 또는 `.`+이름 꼬리, 순서 4·5 키 길이·`0x04`. 메시지에 값 없음. 5장 첫 줄 |
| 3.3·3.4 | 해당 없음 | 8a |
| 4.1 `GET /v1/push` | 맞음 | `available` 거짓이면 `public_key` `null`, 남은 등록은 그대로, `created_at`·`id` 오름차순, 칸은 `id`·`created_at`만(W-23) |
| 4.2 `POST /v1/push/subscriptions` | 맞음 | 처리 순서 몸통 형식 400 → 409 → 3.2 → 등록. 201 새 등록, 200 같은 사용자 같은 주소(W-3, 키만 새로), 다른 사용자 주소는 옮김 201(W-2), 6번째 201. 모르는 칸 무시 |
| 4.3 `DELETE …/{subscription_id}` | 맞음 | 204 몸통 없음, 없거나 남의 것 404 `PUSH_SUBSCRIPTION_NOT_FOUND`(같은 몸통), 키 없어도 됨(W-4) |
| 4.4 | 해당 없음 | 8a |
| 4.5 에러 코드 둘, 정책서 8장 | 맞음 | `PushUnavailableError` 409, `PushSubscriptionNotFoundError` 404, 정책서 8장 두 줄(화면 문구 `(`로 시작) + 변경 이력. `test_screen_texts_match_policy_table` 통과 |
| 5장·6장 | 해당 없음 | 7b·8b |
| 7.1 `PushPort` (있음 여부·공개 키) | 맞음 | `send` 등은 7b |
| 7.2 `FakePush` (있음 여부·공개 키) | 맞음 | 시험용 키를 실행 때 만듦, `available=False`면 `public_key` `None`. `tests/conftest.py` `fake_push`, `tests/ui/conftest.py` `live_server.fake_push`. 기록·잠금은 7b(상태 파일) |
| 7.3 `DisabledPush` | 맞음 | `push`를 안 넘기면 기본(`container.py`). `send`는 7b |
| 7.4·7.6 | 해당 없음 | 7b |
| 7.5 `cryptography>=46` | 맞음 | `pyproject.toml`·`uv.lock`(51.x, `cffi`·`pycparser`) |
| 9.1 테이블 | 맞음 | 칼럼·길이·NOT NULL, `ux_push_endpoint` 유일, `ix_push_user_created`. ORM과 차이 없음(`_diff == []`) |
| 9.2 마이그레이션 | 맞음 (번호는 리드 ①) | `0010_push_subscriptions`, down `0009_todo_user_reminder_index`. 새 테이블만, `downgrade`는 인덱스 둘과 테이블을 지움. SQLite·PostgreSQL 왕복 확인(QA `test_ac24_push_migration_down_and_up_only_touches_push_table`, Dev `test_0010_adds_push_subscriptions_and_downgrade_drops_it`) |
| 9.3 저장소·`register` | 맞음 (R-1 고침) | `by_endpoint` → 같은 사용자면 `update_keys` / 남의 것이면 `delete` → `lock_user` → `add` → `trim` → 커밋. 유일 위반은 flush에서 `PushEndpointTakenError`로 올려 한 번 다시, 두 번째는 500(Dev 해석, 9.3과 같은 결과) |
| 9.4 경합 (푸시 두 줄) | 맞음 | `test_push_api.py::test_concurrent_registration_keeps_five`, `test_same_endpoint_twice_concurrently`(`pg`), QA `[sqlite]`·`[pg]` 동시 테스트. W-24(0개에서 동시 6개 이상)는 받아들임 |
| 10장 시계 | 맞음 | `created_at = clock.now()`(QA `test_ac24_created_at_follows_injected_clock`) |
| 11장 환경 변수 | 해당 없음 | 7b |
| 12장 로그 | 맞음 | 새 코드에 로그 줄 없음. 요청 로그 path는 라우트 경로, POST에 `content_length` 없음. DEBUG로도 주소·키 없음(QA `test_ac24_push_paths_never_log_endpoint_or_keys`, Dev `test_logs_have_no_endpoint_or_keys`). 검증 오류 400은 칸 위치만 알림(`errors.py` 기존) |
| 13장 비기능 | 맞음 | 새 API 셋, 성능 테스트 더하지 않음(spec대로) |
| 14장 운영 환경에서 달라지는 것 | 아래 표 | |
| 15장 `AC24-1`·`AC24-4`·`AC24-5`·`AC24-6` (API) | 맞음 | QA 2장 표, 위 0장 |
| 15장 Dev 필수 단위 테스트 `push_rules` | 맞음 | `wns2-par02p.notify.windows.com` 됨, `evil-fcm.googleapis.com.example` 안 됨, 8443 안 됨, `=` 붙은 base64url 됨(`tests/unit/test_push_rules.py`) |
| 15장 Dev 필수 단위 테스트 마이그레이션 | 맞음 | 빈 DB → head, 직전 head → 새 head, 왕복, `_diff == []` |
| 15.1 기존 테스트 영향 | 맞음 (상태 파일에 두 줄) | `HEAD` 0010, `FORBIDDEN`, `JIRA_KEYS`·`PATH_JIRA_KEYS`, `test_allure_labels.py`, `app`·`live_server` 픽스처. `test_db_made_by_create_all_is_stamped_then_upgraded`는 `create_all`이 예전 세 테이블만 만들어 바꿀 필요 없음(코드 확인). spec에 없던 `test_qa_ac26_6_reminder_overview_query.py` `HEAD` 바뀜은 상태 파일 "기록할 것"(I-28) |
| 15.2 `CLAUDE.md` 가짜 어댑터 줄 | 맞음 (리뷰 커밋) | 리드 지시로 merge 전에 넣음. 7a에 있는 것만 적고 보낸 기록은 7b라고 씀 |
| 17장 크기 | 다름 → 리드 ③ 받아들임 | 아래 크기 행 |
| 18장 W-1~W-4·W-23·W-24 | 맞음 | 5장 |
| 19장 SQ-1·SQ-7·SQ-8 | 맞음 | 0010(리드 ①), `cryptography`(7.5), 정책서 8장 |
| **크기** (D-9, I-29, I-41) | 400 넘음, 리드 ③ 예외 | 테스트를 뺀 `app/` 변경 573줄(+568 −5, 리뷰 R-1 +4 포함; Dev·QA 끝 `cf9e03c`는 569줄 +564 −5). spec 예상 약 398, **배수 1.44배**. 상태 파일의 575(+569 −6)는 main `facd109`를 합치기 전 base `61dce03` 기준이라 지금 diff와 6줄 다르다(충돌 풀이로 겹친 줄). PR 본문·상태 파일에 커밋 경계 넷과 예외 이유가 있다 |

**14장 운영 환경에서 달라지는 것 (I-45)**

| 항목 | 7a 대조 |
| --- | --- |
| 로그 수준 | 맞음: 등록 경로는 DEBUG에서도 주소·키 없음(위 12장). 실제 어댑터 `test_no_secret_in_logs`는 7b |
| 비용 드는 호출 | 맞음: 7a는 외부 호출 없음. 기본 앱은 `DisabledPush`, 테스트는 `FakePush` |
| 백그라운드 작업과 DB 연결 | 해당 없음(보내기 7b) |
| 격리 수준과 경합 | 맞음: `pg` 동시 등록 테스트(9.4). R-1 보호 테스트도 `[pg]`로 돎 |
| 여러 파드 | 맞음: 같은 주소 동시 등록은 유일 인덱스와 한 번 다시. 파드 시계 차이로 새 등록이 밀려나던 길은 R-1로 막음 |
| 접근 로그 | 맞음: 라우트 경로, 질의 문자열 빼기는 기존 |
| HTTPS | 확인 못 함 → 남은 위험(SQ-4, 사람) |
| 나가는 길(egress) | 해당 없음(7b), SQ-5 |
| 비밀값 | 맞음: 없으면 꺼짐(`AC24-5`). repo에 실제 VAPID 키 없음(5장) |

### 4. 테스트 읽기

- QA 인수 테스트는 AC의 Then을 응답과 저장소 둘로 본다(등록 0개, 목록, 지운 id의 DELETE 404). 건너뛰기·xfail 없음. 가짜 어댑터가 가리는 실제 동작 없음(7a는 `available`·`public_key`만 씀).
- AC 밖 spec 동작: 처리 순서(400 → 409 → 3.2), 키 없음에서 남은 등록 보기·지우기, 유일 위반 한 번 다시·두 번째 500(`test_push_service.py::test_endpoint_conflict_is_retried_once`·`test_second_conflict_is_raised`), `lock_user`가 PostgreSQL에서 다른 세션을 막음(`test_lock_user_blocks_second_session_on_postgresql`) 모두 테스트가 있다. 시각이 같을 때 새 등록 보호는 없어서 R-1 테스트를 더했다.
- (I-31) uuid `id` 정렬: `list`(오름차순)와 `trim`(내림차순)은 spec이 정한 동점 규칙이다. `trim`이 새 등록을 지울 수 있던 것만 R-1로 고쳤다. 테스트 도우미에서 id 순서에 기대는 곳은 고정 id(`sub-n`, `id-n`)를 써서 결정적이다.
- (I-22) 측정·성능 테스트 없음. (I-21·I-30) 화면 없음.

### 5. 리드가 짚은 것

| 확인할 것 | 결과 |
| --- | --- |
| 허용 호스트 목록의 SSRF 안전 (IP 없음, 사용자 정보 없음, https만, 호스트 일치) | 안전. `https` 아닌 scheme, `@`(백슬래시 속임 포함), 포트 443 밖, `#`, 공백·제어 문자, NFKC 변화, 파싱 오류는 400. IP(`127.0.0.1`, `169.254.169.254`, `[::ffff:127.0.0.1]`, 10진)·`localhost`는 허용 이름으로 끝나지 않아 400. 호스트는 **이름과 같거나 `.`+이름으로 끝나는 것**만 된다(spec 3.2 순서 3이 하위 이름을 요구한다: 엣지 `wns2-….notify.windows.com`, 사파리 `web.push.apple.com`, 파이어폭스 `updates.push.services.mozilla.com`). 앞붙음·꼬리 속임(`notfcm.googleapis.com`, `fcm.googleapis.com.evil.com`, `evil-fcm.googleapis.com.example`, 끝 점 `fcm.googleapis.com.`)은 400. 남은 글자 문제는 R-2(제안, 해 없음) |
| 로그에 주소·키 없음 | 맞음. 새 코드에 로거 호출 없음, 500 경로도 `unhandled error type=…`뿐, 검증 오류 메시지는 칸 위치만 |
| `cryptography`는 `app/adapters/outbound/push/`에서만 | 맞음(`fake.py` 하나). 아키텍처 테스트가 지킴. 테스트 도우미 `tests/push_keys.py`는 `app/` 밖 |
| repo에 실제 VAPID 키 없음 | 맞음. 키는 `FakePush`·`tests/push_keys.py`가 실행 때 만듦. base64url 65바이트 꼴(`B…` 87자)·32바이트 꼴(43자) 문자열을 repo 전체에서 찾았고 없음. `.env.example`에 `WEB_PUSH_*` 없음(7b에서 이름만) |
| 다른 사용자는 보거나 지울 수 없음 | 맞음. `list`·`delete`가 `user_id`로 거름, 404 몸통이 없는 id와 같음. 경로·몸통에 사용자 칸 없음(헤더만). W-2 옮김은 주소를 아는 쪽만 할 수 있고 응답에 주소를 내보내지 않음 |
| 마이그레이션 downgrade | 맞음. 인덱스 둘과 테이블을 지우고 다른 테이블은 그대로(SQLite·PostgreSQL), 다시 올리면 API가 돎 |

### 6. 리드 수정·흔들린 테스트·QA 질문

- 리드 수정 (I-44): 없음.
- 흔들린 테스트 (I-42): `tests/ui/test_qa_ac15_activity.py::test_ac15_4_conversation_scope_shows_scope_prefix` — QA 커밋 `6b51bfb` CI에서 1회 실패(기대 "승인 범위로 허용", 실제 첫 줄 "승인으로 허용"), 이 PR은 활동 기록 화면을 바꾸지 않고 `cf9e03c` CI에서 통과. 원인은 이 PR 밖(활동 기록 목록의 표시 순서로 보임). 따로 고치지 않음 — 다시 나오면 후속 티켓 후보.
- QA spec 질문: 0. 하네스 요청: 0.

### 7. 남은 위험, 사람이 merge 전에 확인할 것

1. 허용 호스트 목록이 실제 브라우저 주소와 맞는지(SQ-3) — 사람이 배포 주소에서 확인(7b 뒤 실제 푸시로).
2. 배포 주소가 HTTPS인지(SQ-4) — 사람.
3. W-24: 등록 0개에서 동시에 6개 이상이면 5를 넘을 수 있음(받아들임, 다음 등록 때 줄어듦).
4. 7b 전까지 운영 `GET /v1/push`는 `available: false`(꺼진 푸시) — 계획대로.

사람 할 일: 없음(main 워크플로 최근 `CI`·`deploy` `facd109` success, I-27).

### 8. G5

- 중간 PR(D-4). 결론 merge 가능, 사람 결정 0. merge 조건(CI·충돌)은 리뷰 커밋의 CI로 다시 본다. squash merge 권장(`KAN-54: 웹 푸시 등록 (#62)`).
- merge 뒤: 상태 파일 "기록할 것"을 공용 표로(리드), Jira 스토리 진행, 다음은 7b(main에서 시작, R-2 참고).

### 9. CI 실행·리포트 링크

| 무엇 | 링크 |
| --- | --- |
| Dev D-1 고침 `cf9e03c` | https://github.com/psk84/sdlc-prototype1/actions/runs/49663868039 (`test`·`pg`·`ui`·`allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49663868037 |
| 리뷰 커밋 `b7e4e12`(R-1)·`50bf0ee`(문서) | https://github.com/psk84/sdlc-prototype1/actions/runs/49671121825 (`test`·`pg`·`ui`·`allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49671121933 (`build` success) |
| 테스트 리포트 | CI `allure-report` 잡 산출물 |

로컬(리뷰 커밋): `uv run pytest -m "not ui and not perf and not pg" -q` → 2901 passed, 3 skipped, 664 deselected. `TEST_PG_URL=… uv run pytest -m pg -q -rs` → 256 passed, 건너뜀 0. `ruff check`·`ruff format --check` 통과.
