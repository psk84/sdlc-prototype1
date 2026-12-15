# KAN-54 QA 보고서 — PR 7a (웹 푸시 등록)

기준: spec `docs/specs/KAN-54/spec.md`(G2 승인, `docs/specs/sprint6-g2-review.md` 반영) 3.1·3.2, 4.1~4.3·4.5, 7.2·7.3, 9.1~9.4, 12장, 14장, 15장 `AC24-*` 행, 17장 7a 행, 18장 W-1~W-4·W-23. 기획서 S24 `AC24-1`·`AC24-4`·`AC24-5`·`AC24-6`, 정책서 POL-66·POL-17·POL-1과 8장.

## PR 7a KAN-54 PR #62 (`agent/dev-KAN-54-7a`)

대상 Dev 마지막 커밋 `a010e7a`. QA가 `origin/main`(`facd109`, KAN-56 9c merge)을 merge했다(`8927e46`). 충돌 셋(`routers.py`, `repositories.py`, `container.py`)은 양쪽을 모두 살렸다: 승인 결정 경로는 main의 통화 칸 붙이기 + 이 PR의 푸시 경로 셋, import 둘, 컨테이너 칸 `push`·`push_subscriptions`·`telephony`. merge 뒤 Dev·main 테스트가 모두 통과했다(아래 6장). main에 새 마이그레이션이 없어 사슬은 `0009_todo_user_reminder_index` → `0010_push_subscriptions` 그대로다. `app/` 575줄은 리드가 ③ 크기 예외로 받아들였다.

QA는 애플리케이션 코드(`app/**`)와 Dev 테스트(`tests/api/test_push_api.py`, `tests/unit/test_push_*` 등)를 읽지 않았다(변이 검사 대상 PR 아님). merge 충돌을 풀 때 충돌 구간만 봤다. 공개 HTTP API, 하네스(`fake_push`, `FakePush(available=False)`, `push`를 안 넘긴 `create_app`, FixedClock, `tests/push_keys.py`, `db`·`pg_url` 픽스처), PR 본문 "QA에 넘길 것"의 `uow.push_subscriptions.list`·`container.push_subscriptions.register`, 기존 QA 테스트와 같은 alembic downgrade 방식만 썼다. 기대값은 spec 문장에서 정했다.

### 1. 결론

**7a 범위 AC 4개 중 `AC24-4`(API)·`AC24-5`(API)·`AC24-6` 통과, `AC24-1`(API)은 실패(코드 결함 D-1). 새 인수 테스트 115개(로컬 108 + `pg` 7), 실패 4(모두 D-1), 코드 결함 1, 하네스 요청 0, spec 질문 0. G4 못 채움(열린 코드 결함) → 멈춤.**

리드가 짚은 것:

| 확인할 것 | 결과 | 테스트 |
| --- | --- | --- |
| 다른 사용자는 등록을 보거나 지울 수 없음 | 통과. bob의 DELETE(alice id)는 404 `PUSH_SUBSCRIPTION_NOT_FOUND`이고 alice 등록은 남음. bob GET 목록에 alice id 없음. 없는 id·uuid 아닌 id·다른 사용자 id의 404 몸통이 같음(존재를 알리지 않음). 밀려나거나 옮겨 간 등록도 원래 주인이 못 지움 | `test_ac24_4_other_user_cannot_see_or_delete`, `test_ac24_4_not_found_does_not_reveal_existence`, `test_ac24_1_endpoint_taken_by_other_user_moves` |
| 주소 검사 (호스트, scheme, 제어 문자, 조각, IP) | **부분 실패(D-1).** 허용 호스트 9꼴(하위 이름, 대소문자, `:443`)은 201. 거부 47꼴 중 43꼴은 400 `INVALID_REQUEST`, 메시지에 값 없음, 저장 없음: 꼬리 속임(`evil-fcm.googleapis.com.example`, `fcm.googleapis.com.evil.com`, `notfcm.googleapis.com`), 질의·`%2e`·IP(127.0.0.1, 169.254.169.254, 10.0.0.1, 10진 2130706433, `[::1]`), `localhost`, `http`·`ftp`·`wss`·`file`·scheme 없음, 사용자 정보(`@`, `\@`), 포트 8443·80·0·99999·`abc`, 조각(`#x`, 빈 `#`, `#@` 속임), 호스트 없음, 앞뒤 공백, 안쪽 탭·줄바꿈·CR·NUL·공백, 2,049자, 유니코드 점(`。`)·동형 글자. **4꼴은 500 `INTERNAL_ERROR`**: 대괄호가 짝이 안 맞는 주소 둘, NFKC로 `#`·`@`가 되는 전각 글자 둘 | `test_ac24_1_bad_endpoint_is_400_without_echo_and_not_stored` (47), `test_ac24_1_allowed_push_service_hosts_register` (9), `..._endpoint_of_2048_chars_is_accepted` |
| 같은 주소 두 번 → 200 | 통과. 같은 `id`, `created_at` 그대로(30초 뒤), 키만 새 값(저장소로 확인), 등록 1개. 세 번째도 200. 동시에 둘(서비스·HTTP, SQLite 파일·PostgreSQL): 201 하나와 200 하나, 같은 id, 500 없음 | `test_ac24_1_same_endpoint_again_is_200_same_id_and_new_keys`, `test_ac24_1_same_endpoint_twice_concurrently_gives_one_registration`, `..._same_endpoint_concurrently_over_http` (각 `[sqlite]`·`[pg]`) |
| 6번째는 가장 오래된 것을 밀어냄 | 통과. 6번째 201(응답 칸 `id`·`created_at`뿐), 목록 2~6번째, 첫째 DELETE 404. 7번째는 둘째를 밀어냄. 5개일 때 있는 주소를 다시 등록하면 200이고 아무것도 안 지움. 상한은 사용자당(alice 6번째가 bob 5개를 안 건드림). 5개인 bob이 alice 주소를 가져가면 alice 0개, bob은 가장 오래된 것을 잃음. 이미 4개에서 동시 둘 → 5개(SQLite 파일·PostgreSQL) | `test_ac24_6_*` (5), `test_ac24_6_concurrent_sixth_registrations_keep_five` (`[sqlite]`·`[pg]`) |
| 키 없음 → POST 409, 지우기는 됨 | 통과. `FakePush(available=False)`와 `push`를 안 넘긴 앱(`DisabledPush`) 모두 GET `{"available": false, "public_key": null, "subscriptions": []}`, POST 409 `PUSH_UNAVAILABLE`, 저장 없음. 처리 순서: 몸통 형식 400이 먼저, 그다음 409(호스트가 틀려도 409). 키가 있을 때 만든 DB를 키 없는 앱으로 열면 GET이 남은 등록을 보여주고 DELETE 204, 다른 사용자 것은 404 | `test_ac24_5_*` (5) |
| 주소·키가 로그에 없음 | 통과. DEBUG로 등록·다시 등록·옮김·400 셋·6번째 밀어냄·GET·404·204를 거친 뒤 모든 로그 레코드(메시지와 레코드 칸 전체)에 주소 토큰, 호스트, `fcm/send`, `p256dh`, `auth` 값이 없음. 요청 로그는 남고 DELETE의 path는 라우트 경로 `/v1/push/subscriptions/{subscription_id}`, POST 줄에 `content_length` 없음(12장). D-1의 500도 로그는 `unhandled error type=ValueError`뿐(값 없음) | `test_ac24_push_paths_never_log_endpoint_or_keys` |
| 마이그레이션 up/down (SQLite·PostgreSQL) | 통과. head `0010_push_subscriptions`. 칼럼·길이·NOT NULL·PK가 9.1과 같고 `ux_push_endpoint(endpoint)` 유일, `ix_push_user_created(user_id, created_at)`, ORM과 차이 없음. `0009`로 내리면 `push_subscriptions`만 사라지고 대화·할 일 자료 그대로, 다시 올리면 테이블·인덱스가 돌아오고 API가 돎. 빈 DB에서 두 번 올리기, 내리기, 다시 올리기. DB가 다른 사용자라도 같은 주소 줄을 막음 | `test_qa_ac24_push_storage.py` 4개 (각 `[sqlite]`·`[pg]`) |

### 2. AC별 결과

| AC | 테스트 | 결과 | 비고 |
| --- | --- | --- | --- |
| `AC24-1` (API) 등록 | `test_ac24_push.py::test_ac24_1_valid_subscription_is_registered`, `..._get_gives_vapid_public_key_when_available` | 통과 | 201 `{"id","created_at"}`, uuid, `created_at` = 시계 `Z`. GET에 그 하나. 응답에 주소·키 없음(W-23). `public_key` base64url 65바이트 `0x04` |
| `AC24-1` (API) spec 15장 잘못된 넷 | `..._spec_invalid_bodies_are_400_and_nothing_stored` (4) | 통과 | 목록 밖 호스트, `p256dh` 64바이트, `auth` 15바이트, `http://` → 400, 등록 0 |
| `AC24-1` (API) 주소 검사 3.2-1~3 | `..._bad_endpoint_is_400_without_echo_and_not_stored` (47), `..._allowed_push_service_hosts_register` (9), `..._endpoint_of_2048_chars_is_accepted` | **실패 4/47 (D-1)** | 1장 표 둘째 줄 |
| `AC24-1` (API) 키 검사 3.2-4·5 | `..._bad_keys_are_400_and_not_stored` (7), `..._padded_base64url_keys_are_accepted` | 통과 | `0x02` 시작, 66바이트, base64url 아닌 글자, 빈 값, `auth` 17바이트 → 400, 메시지에 키 없음. 끝 `=` 됨 |
| `AC24-1` (API) 몸통 형식 | `..._malformed_body_is_400` (8), `..._unknown_fields_are_ignored` | 통과 | 칸 없음·형 틀림·null → 400. 모르는 칸 무시 |
| `AC24-1` (API) 같은 주소, 옮김 | `..._same_endpoint_again_is_200_same_id_and_new_keys`, `..._endpoint_taken_by_other_user_moves` | 통과 | W-3, W-2 |
| `AC24-1` (API) 헤더 | `..._all_push_paths_need_user_header` (3) | 통과 | 세 경로 401 `UNAUTHORIZED` |
| `AC24-1` 동시 | `test_qa_ac24_push_storage.py::test_ac24_1_same_endpoint_twice_concurrently_gives_one_registration`, `..._same_endpoint_concurrently_over_http` (각 `[sqlite]`·`[pg]`) | 통과 | 9.4 |
| `AC24-4` (API) | `test_ac24_4_other_user_cannot_see_or_delete`, `..._not_found_does_not_reveal_existence`, `..._delete_only_removes_that_one_and_twice_is_404`, `..._deleted_endpoint_can_register_again_as_new` | 통과 | 204 몸통 없음. 그 등록만 지워짐, 두 번째 404. 끈 주소 다시 켜기는 새 id 201. "이후 푸시가 가지 않음"은 7b |
| `AC24-5` (API: GET·POST) | `test_ac24_5_*` (5) | 통과 | 1장 표 다섯째 줄. 정책서 8장 두 줄(409·404, 화면 문구 `(`로 시작) 확인. "메시지만"은 7b |
| `AC24-6` | `test_ac24_6_*` (5), `test_qa_ac24_push_storage.py::test_ac24_6_concurrent_sixth_registrations_keep_five` (`[sqlite]`·`[pg]`) | 통과 | 1장 표 넷째 줄. "6번째 뒤 지운 주소로 안 감"은 7b |
| 저장소·마이그레이션 (9.1·9.2) | `test_ac24_push_table_matches_spec_and_orm`, `..._migration_down_and_up_only_touches_push_table`, `..._fresh_database_upgrades_to_0010_twice`, `..._endpoint_is_unique_in_the_database` (각 `[sqlite]`·`[pg]`) | 통과 | 1장 표 마지막 줄 |
| 로그 (12장) | `test_ac24_push_paths_never_log_endpoint_or_keys` | 통과 | 1장 표 여섯째 줄 |
| 시계 (10장) | `test_ac24_created_at_follows_injected_clock` | 통과 | |

동시 테스트는 로컬에서 `[sqlite]`·`[pg]` 각 5번 더 돌려 모두 통과했다(흔들림 없음).

### 3. 이 PR 밖 (다음 PR, 결함 아님)

| 항목 | 어디서 |
| --- | --- |
| `AC24-2`, `AC24-3`, `AC24-4`(끈 뒤 보내지 않음), `AC24-5`(메시지만, `sent` 0), `AC24-6`(6번째 뒤 지운 주소로 안 감), `build_push`·`WEB_PUSH_*`, 실제 어댑터 로그(`test_no_secret_in_logs`) | 7b |
| `AC24-1`·`AC24-4`·`AC24-5` 화면, `AC24-7` | 11a |

### 4. 결함·질문·하네스 요청·남은 위험

**코드 결함**

| ID | 심각도 | 내용 | 재현 | 기대 (문서) |
| --- | --- | --- | --- | --- |
| D-1 | 중간 (보안 문제 아님, 계약 위반) | 주소를 `urlsplit`으로 풀 때 나는 `ValueError`를 잡지 않아 500 `INTERNAL_ERROR`, 로그 ERROR `unhandled error type=ValueError`. 4꼴: `https://[fcm.googleapis.com/x`, `https://fcm.googleapis.com]/x`(짝 없는 대괄호, "Invalid IPv6 URL"), `https://evil.com＃@fcm.googleapis.com/x`, `https://evil.com＠fcm.googleapis.com/x`(NFKC로 `#`·`@`가 되는 전각 글자). 저장은 되지 않음(등록 0 확인), 로그에 값 없음. 같은 계열인 포트 `99999`·`abc`는 400으로 잘 됨 | `test_ac24_1_bad_endpoint_is_400_without_echo_and_not_stored[bad_ipv6_bracket]`, `[stray_bracket]`, `[nfkc_userinfo_trick]`, `[nfkc_fullwidth_at]` | spec 3.2 "순서대로 보고 처음 걸린 곳에서 `INVALID_REQUEST`(400)", 순서 2 `urlsplit` 검사. 4.5 `INVALID_REQUEST` 400 "3.2 검사" |

D-1은 실패하는 테스트를 그대로 커밋했다(건너뛰기·xfail 없음). 고친 뒤 같은 테스트를 다시 돌린다.

**D-1 재확인** (2026-12-15, Review가 G4 재확인을 맡음, 리드 ② 한 번 왕복을 줄이려고): Dev 고침 `cf9e03c` 위에서 QA 테스트를 손대지 않고 다시 돌렸다. `uv run pytest -q tests/acceptance/test_ac24_push.py tests/acceptance/test_qa_ac24_push_storage.py` → 108 passed, 7 deselected(실패 0). D-1 네 꼴(`[bad_ipv6_bracket]`, `[stray_bracket]`, `[nfkc_userinfo_trick]`, `[nfkc_fullwidth_at]`)만 따로 → 4 passed, 모두 400 `INVALID_REQUEST`. `TEST_PG_URL=… uv run pytest -q -m pg tests/acceptance/test_qa_ac24_push_storage.py` → 7 passed(로컬 PostgreSQL 16). CI(`cf9e03c`) https://github.com/psk84/sdlc-prototype1/actions/runs/49663868039: `test`·`pg`·`ui`·`allure-report` 모두 success. **D-1 닫힘, 열린 코드 결함 0 → G4 통과.** 6장의 `ui` 실패 1개(`test_qa_ac15_activity.py::test_ac15_4_conversation_scope_shows_scope_prefix`)도 이 CI에서 통과해 흔들림으로 본다.

- 하네스 요청: 없음. PR 본문 "QA에 넘길 것"으로 모두 재현했다. 키 없음과 키 있음을 같은 DB로 보는 것은 같은 파일 SQLite를 쓰는 앱 둘로 했다.
- spec 질문: 없음.
- 남은 위험 (결함 아님):
  1. 빈 포트 `https://fcm.googleapis.com:/x`는 201이다. `urlsplit`의 포트가 없음(`None`)이라 spec 3.2-2 "포트 없음"에 맞고, 보낼 때도 443이라 해가 없다. 테스트에서 뺐다.
  2. Dev 보수적 해석(안쪽 공백·제어 문자, 빈 조각, 호스트 없음도 400)은 테스트로 확인했고 spec보다 엄격한 쪽이다(상태 파일 "기록할 것").
  3. 0개에서 동시에 6개 이상 등록하면 5를 넘을 수 있다(spec W-24, 받아들임). 테스트하지 않았다.
  4. 허용 호스트 목록이 실제 브라우저가 주는 주소와 맞는지는 확인 필요(spec SQ-3). 사람이 배포 주소에서 확인.

### 5. 운영 환경 점검 (spec 14장)

| 항목 | 7a에서 |
| --- | --- |
| 로그 수준 | 등록 API 범위: `test_ac24_push_paths_never_log_endpoint_or_keys`(DEBUG로 올려도 주소·키 없음). 실제 어댑터 `test_no_secret_in_logs`는 7b |
| 비용 드는 호출 | 7a는 외부 호출 없음. 기본 테스트는 `FakePush`, 앱 기본은 `DisabledPush`(`test_ac24_5_default_app_without_push_is_disabled`) |
| 백그라운드 작업과 DB 연결 | 확인 못 함: 보내기가 7b부터 |
| 격리 수준과 경합 | `test_ac24_6_concurrent_sixth_registrations_keep_five[pg]`, `test_ac24_1_same_endpoint_twice_concurrently_gives_one_registration[pg]`, `..._same_endpoint_concurrently_over_http[pg]` |
| 여러 파드 | 7a는 등록만. 같은 주소 동시 등록(두 탭·두 파드 같은 꼴)은 위 `pg` 테스트 |
| 접근 로그 | 요청 로그 path가 라우트 경로(`test_ac24_push_paths_never_log_endpoint_or_keys`). 질의 문자열 빼기는 기존 그대로 |
| HTTPS | 확인 못 함: 배포 주소, 사람 확인(SQ-4) |
| 나가는 길(egress) | 확인 못 함: 7b 보내기, 클라우드 접속 없음(SQ-5) |
| 비밀값 | 없으면 꺼짐: `test_ac24_5_*`. 키 설정 읽기는 7b |

### 6. 실행 명령과 숫자

```bash
uv run pytest -q tests/acceptance/test_ac24_push.py tests/acceptance/test_qa_ac24_push_storage.py
                                                                  # 104 passed, 4 failed (D-1), 7 deselected
TEST_PG_URL=postgresql+psycopg://postgres:postgres@localhost:5432/postgres \
  uv run pytest -q -m pg -rs tests/acceptance/test_qa_ac24_push_storage.py
                                                                  # 7 passed, 건너뜀 0 (로컬 PostgreSQL 16)
uv run pytest -m "not ui and not perf and not pg" -q              # 2885 passed, 4 failed (D-1), 3 skipped (live, 원래부터), 663 deselected
TEST_PG_URL=… uv run pytest -m pg -rs -q                          # 255 passed, 건너뜀 0
uv run ruff check . && uv run ruff format --check .               # 통과
```

화면 테스트(`-m ui`)는 이 PR이 화면을 바꾸지 않아 CI `ui` 결과로 본다(세션에 브라우저 없음).

### 7. CI 실행·리포트 링크

| 무엇 | 링크 |
| --- | --- |
| CI (QA 커밋 `6b51bfb`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49655776984: `pg` success, `allure-report` success, `test` failure(D-1 4개뿐: 4 failed, 2885 passed, 3 skipped), `ui` failure 1개 `tests/ui/test_qa_ac15_activity.py::test_ac15_4_conversation_scope_shows_scope_prefix`(기대 "승인 범위로 허용", 실제 첫 줄 "승인으로 허용". 406 passed). 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49655776940 `build` success. 이 PR은 활동 기록·승인 화면을 바꾸지 않고 Dev `a010e7a`·main `facd109`의 `ui`는 success라 흔들림으로 보인다. QA 세션은 잡 다시 돌리기 권한이 없어(403) 이 줄을 더한 보고서 커밋의 CI로 다시 본다 |
| 테스트 리포트 | CI `allure-report` 잡 산출물 |
