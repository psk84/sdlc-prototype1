작성: Spec Agent · 2026-12-15 · 작업: KAN-54 먼저 찾아오는 비서 — S24 웹 푸시 알림(F20), S25 정해진 시각 아침 브리핑(F21) (스프린트 6) · 입력: docs/planning/01-policy.md (POL-66·67, 바뀐 POL-31, POL-16·17·19·30·44·51·54), docs/planning/01-requirements.md (F20·F21, S24 `AC24-1`부터 `AC24-7`까지, S25 `AC25-1`부터 `AC25-7`까지, Q-39·Q-40·Q-43), docs/sprints/sprint6-plan.md (PR 7·8·11, DS-3·DS-4·DS-5·DS-7), docs/specs/KAN-47/spec.md, docs/specs/KAN-48/spec.md, 지금 코드(main `f498f33`)

이 문서는 "먼저 찾아오는 비서" 트랙의 기술 spec이다. 기존 spec(KAN-4, KAN-28, KAN-36, KAN-42, KAN-46, KAN-47, KAN-48)에 **더하거나 바꾸는 부분만** 적는다. 서버(PR 7·8)와 화면(PR 11)을 함께 정한다. 이 트랙의 화면 장은 이 spec 8장 한곳에 둔다(I-34). PR 11에 함께 넣는 리마인더 화면 후속 2건(R-7, 본 알림 정리)은 KAN-55 spec이 정하고 여기서는 가리키기만 한다(8.11).

## 0. 이 spec을 만든 방법 (추적)

| 입력 | 이 spec에서 쓴 곳 |
| --- | --- |
| G1 (2026-12-15 20:40 KST, 사람 "추천대로") | Q-39 키는 사람이 만들어 배포 비밀값, 테스트는 실행 때 만든 키 → 7.4·7.6·11장. Q-40 기본 꺼짐, 08:00, 30분 단위 05:00~11:00, 화면과 API, 대화로 켜기는 다음 → 3.3·4.4·6.6. Q-43 웹 푸시만, 휴대폰은 확인 필요 → 8.12, 19.1 SQ-3. G2 위임 켜짐 → 제품 결정은 19.2에만 |
| POL-66 웹 푸시 | 3.1·3.2, 4.1~4.3, 5장, 7장, 8.2~8.5 |
| POL-67 아침 브리핑 | 3.3·3.4, 4.4, 6장, 8.6 |
| 바뀐 POL-31 (LLM은 먼저 말하지 않음, 화면 밖 알림은 웹 푸시만) | 6.3(규칙 문장, LLM 없음), 6.6(시스템 프롬프트 그대로 + 한 줄) |
| POL-16·17·19·30·44·51·54 | 한도(6.1), 로그(12장), 키(11장), 브리핑 묶음(6.3), 알림 종류(6.1), 리마인더 연결(5.4), 화면 30초(8.9) |
| 계획서 DS-3(같은 간격 작업), DS-4(Web Push·VAPID, 서비스 워커는 정적 파일, 가짜 어댑터), DS-5(마이그레이션 0008부터), DS-7(새 에러 코드는 spec, 8장 표는 Dev PR), PR 7·8·11 | 6.5, 7장, 9.2, 4.5, 17장 |
| 기존 코드 | `reminder_service.py`(`run_due`, `_fire`, `_conversation`), `reminder_job.py`, `briefing_service.py`(`BriefingService.briefing`), `notices.py`, `ports.py`(`UnitOfWork`, `SendLeaseRepository.active`, `SeqConflictError`), `repositories.py`(`SqlUnitOfWork`), `orm.py`, `config.py`, `container.py`, `main.py`(lifespan), `routers.py`, `schemas.py`, `errors.py`, `web/mount.py`(CSP), `static/*`(`app.js` 시작 순서, `view-reminders.js`, `messages.js` `GUIDE_SECTIONS`), 테스트 `tests/conftest.py`, `tests/ui/conftest.py`, `tests/unit/test_migrations.py`, `tests/unit/test_reminder_job.py`, `tests/api/test_web_static.py`, `tests/allure_support.py` |
| 마지막 번호 확인 (I-37) | 마이그레이션 폴더 마지막은 `0007_todo_reminder`(확인함). 이 트랙의 새 테이블 둘은 **merge 때 main의 마지막 + 1**(9.2, SQ-1). 새 정책·AC 번호 없음. 에러 코드 2개 새로(4.5) |
| 정해야 했는데 입력에 없던 것 | 18장 W-1부터 W-24까지, 19장 SQ-1부터 SQ-8까지 |

## 1. 결정 요약

| 항목 | 결정 | 이유 |
| --- | --- | --- |
| 푸시 방식 | 표준 Web Push(RFC 8030) + VAPID(RFC 8292) + 메시지 암호화 aes128gcm(RFC 8291). 브라우저 회사 푸시 서비스로 서버가 HTTPS POST | DS-4, Q-43(웹 푸시만). 앱·계정 가입 없이 크롬·엣지·파이어폭스·사파리가 받는다 |
| 라이브러리 | **`cryptography` 하나만 더한다**(직접 의존성 `cryptography>=46`). VAPID 서명(ECDSA P-256), 키 합의(ECDH P-256), AES-128-GCM은 표준 라이브러리에 없다. HKDF는 `hmac`·`hashlib`, 보내기는 `urllib.request`(표준). `pywebpush`는 쓰지 않는다(7.5) | 저장소 규칙 "새 라이브러리는 이유와 함께, 표준 라이브러리 먼저". `pywebpush` 2.5.0은 `aiohttp`·`requests`·`http-ece`·`py-vapid`·`cryptography`를 함께 끌어온다 |
| 키 | `WEB_PUSH_VAPID_PUBLIC_KEY`, `WEB_PUSH_VAPID_PRIVATE_KEY`, `WEB_PUSH_SUBJECT` 셋 다 있어야 켜짐. 하나라도 없거나 틀리면 **앱은 뜨고 푸시만 꺼짐**(경고 로그에 변수 이름만) | POL-66 "없으면 꺼진 채로 화면이 알린다", POL-19, Q-39 |
| 포트 | `PushPort`(있음 여부, 공개 키, 보내기). 어댑터 셋: `WebPushSender`(실제), `DisabledPush`(키 없음), `FakePush`(테스트: 받은 푸시를 모아 둠) | 비기능 "가짜 어댑터로 모든 AC" |
| 등록 저장 | 새 테이블 `push_subscriptions`. 사용자당 5개, 넘으면 가장 오래된 것을 지움. 브라우저 주소(endpoint)는 전체에서 하나(다른 사용자가 같은 브라우저로 켜면 옮김) | POL-66, W-2 |
| 등록 API | `GET /v1/push`(있음 여부·공개 키·내 등록 id 목록), `POST /v1/push/subscriptions`, `DELETE /v1/push/subscriptions/{id}` | POL-66, `AC24-1`·`AC24-4`·`AC24-5`·`AC24-6` |
| 언제 보내나 | 리마인더 알림 메시지(`SENT`, 늦은 알림 포함)와 아침 브리핑 메시지를 **커밋한 뒤** 같은 확인 작업이 보낸다. 실패해도 메시지는 남는다 | POL-66 "푸시가 실패해도 대화 안 알림은 남는다" |
| 푸시 글 | 제목은 고정 문장, 본문은 할 일 제목(리마인더) 또는 개수 문장(브리핑). 대화 id를 실어 누르면 그 대화가 열린다 | POL-66, `AC24-2`·`AC24-7`·`AC25-7` |
| 아침 브리핑 설정 | 새 테이블 `morning_brief_settings`(사용자당 한 줄, 없으면 기본: 꺼짐·08:00). `GET`·`PUT /v1/morning-brief` | POL-67, Q-40 |
| 아침 브리핑 보내기 | 기존 확인 작업(15초)이 `MorningBriefService.run_due()`도 부른다. 사용자마다 쓰기 트랜잭션 하나에서 **조건부 갱신으로 그날을 잡고** 같은 트랜잭션에 알림 메시지를 남긴다. 내용은 `BriefingService.briefing`의 규칙 문장, LLM·도구 없음 | DS-3, POL-67, `AC25-2` |
| 메시지 종류 | 새 종류 없이 `role = notice`. `ai_generated = false`, LLM 맥락 제외, 하루 한도에 안 셈 | POL-67 "POL-44 종류", POL-16 |
| 화면 | "알림과 기록" 보기 맨 위에 "알림 받기" 칸: 앱 밖 알림 켜기·끄기, 아침 브리핑 켜기·시각. 서비스 워커는 정적 파일 `static/sw.js`(범위 `static/`) | DS-4, POL-66 "켜기를 누른 뒤에만 권한", Q-40 |
| PR | 계획서 PR 7·8·11을 크기(D-9) 때문에 각각 둘로: 7a·7b, 8a·8b, 11a·11b(17장) | 층별 어림이 각각 400줄을 넘는다 |

## 2. 바뀌는 파일

```
app/
  domain/models.py                       PushSubscription, MorningBrief, BriefResult, 브리핑 시각 상수 (7a, 8a)
  domain/errors.py                       PushUnavailableError, PushSubscriptionNotFoundError (7a)
  application/ports.py                   PushPort·PushTarget·PushMessage·PushOutcome(7a·7b),
                                         PushSubscriptionRepository(7a), MorningBriefRepository(8a), UnitOfWork 칸 둘
  application/push_rules.py              새: 등록 입력 검사 (7a)
  application/push_service.py            새: 등록 보기·하기·지우기 (7a)
  application/push_notifier.py           새: 보내기와 만료 등록 지우기 (7b)
  application/morning_brief_service.py   새: 설정(8a), run_due(8b)
  application/reminder_service.py        보낸 알림을 푸시로 (7b), notice_conversation 공개 (8b)
  application/notices.py                 푸시 글(7b), 아침 브리핑 문장(8b)
  application/system_prompt.py           한 줄 (8b, W-16)
  adapters/outbound/push/__init__.py     새
  adapters/outbound/push/disabled.py     새: DisabledPush (7a)
  adapters/outbound/push/fake.py         새: FakePush (7a 있음 여부, 7b 보내기 기록)
  adapters/outbound/push/webpush.py      새: WebPushSender, PushConfigError (7b)
  adapters/outbound/persistence/orm.py           PushSubscriptionRow(7a), MorningBriefRow(8a)
  adapters/outbound/persistence/repositories.py  SqlPushSubscriptionRepository(7a), SqlMorningBriefRepository(8a)
  adapters/outbound/persistence/migrations/versions/00NN_push_subscriptions.py      (7a, 9.2)
  adapters/outbound/persistence/migrations/versions/00NN_morning_brief_settings.py  (8a, 9.2)
  adapters/inbound/http/routers.py, schemas.py   /v1/push…(7a), /v1/morning-brief(8a)
  adapters/inbound/jobs/reminder_job.py   작업 하나가 여러 확인을 부름 (8b)
  config.py, container.py, main.py        키 설정(7b), push 주입(7a), 브리핑 연결(8a·8b)
  adapters/inbound/web/static/sw.js            새: 서비스 워커 (11a)
  adapters/inbound/web/static/view-notify.js   새: 알림 받기 칸 (11a 앱 밖 알림, 11b 아침 브리핑)
  adapters/inbound/web/static/index.html, messages.js, api.js, dom.js, app.js, styles.css  (11a·11b)
  adapters/inbound/web/static/view-chat.js, view-reminders.js, format.js   KAN-55 후속 2건 (11b, 8.11, `pruneSeen`은 format.js)
scripts/make_vapid_keys.py                새: 사람이 키 한 쌍을 만드는 도구 (7b, app/ 밖)
pyproject.toml, uv.lock                   cryptography 추가 (7a: 가짜 어댑터의 시험용 키, 7b: 실제 어댑터)
.env.example                              WEB_PUSH_* 이름만, 값 없음 (7b)
docs/planning/01-policy.md 8장            새 에러 코드 2줄 (7a, DS-7)
tests/allure_support.py                   JIRA_KEYS에 "AC24": "KAN-54", "AC25": "KAN-54" + 기존 KAN-24·KAN-25 테스트 파일 예외 (7a, I-25, 15.1)
```

의존 방향은 그대로다. `cryptography`는 `adapters/outbound/push/`에서만 import한다. `tests/unit/test_architecture.py`의 `FORBIDDEN`에 `"cryptography"`를 더해 application·domain이 쓰지 않음을 지킨다(7a).

## 3. 도메인 모델

### 3.1 푸시 등록 (`PushSubscription`, POL-66)

| 칸 | 형 | 규칙 |
| --- | --- | --- |
| `id` | str(36) | uuid4 |
| `user_id` | str(64) | 등록한 사용자 |
| `endpoint` | str(≤2048) | 브라우저가 준 푸시 주소. **전체에서 하나**(W-2). 응답·로그에 내보내지 않는다(이 주소를 아는 사람은 그 브라우저에 푸시를 보낼 수 있다, W-23) |
| `p256dh` | str | 브라우저 공개 키, base64url(여백 없음). 풀면 65바이트, 첫 바이트 `0x04` |
| `auth` | str | 인증 비밀, base64url. 풀면 16바이트 |
| `created_at` | datetime UTC | 처음 등록한 시각. 같은 주소를 다시 등록해도 바뀌지 않는다(W-3). "가장 오래된"은 `created_at` 오름차순, 같으면 `id` 오름차순 |

사용자당 상한 `PUSH_MAX_PER_USER = 5`(POL-66, 상수). 6번째를 등록하면 같은 트랜잭션에서 가장 오래된 것부터 지워 5개를 남긴다(`AC24-6`).

### 3.2 등록 입력 검사 (`push_rules.parse_subscription`, 예시)

순서대로 보고 처음 걸린 곳에서 `INVALID_REQUEST`(400). 메시지는 칸 이름만 말하고 값을 되풀이하지 않는다.

| 순서 | 검사 | 메시지 (예) |
| --- | --- | --- |
| 1 | `endpoint`가 문자열, 앞뒤 공백 없음, 1~2,048자 | `endpoint를 확인해 주세요.` |
| 2 | `urllib.parse.urlsplit`: scheme `https`, 사용자 정보 없음, 포트 없음 또는 443, 조각(`#`) 없음 | 같음 |
| 3 | 호스트가 허용 목록 `PUSH_SERVICE_HOSTS`의 이름과 같거나 그 하위 이름(`.`+이름으로 끝남): `fcm.googleapis.com`(크롬·안드로이드), `push.services.mozilla.com`(파이어폭스), `push.apple.com`(사파리), `notify.windows.com`(엣지). 대소문자 무시 | `지원하지 않는 푸시 서비스예요.` |
| 4 | `keys.p256dh`: base64url(끝 `=` 허용)로 풀려 65바이트, 첫 바이트 `0x04` | `keys.p256dh를 확인해 주세요.` |
| 5 | `keys.auth`: base64url로 풀려 16바이트 | `keys.auth를 확인해 주세요.` |

허용 목록(W-1)은 서버가 사용자가 준 주소로 HTTPS 요청을 보내므로 내부망 주소로 보내게 만드는 길(SSRF)을 막는다. 목록 밖 브라우저는 400이고 화면은 그 문구를 보여준다. 목록은 브라우저가 실제로 주는 주소로 확인해야 한다(SQ-3, 확인 필요).

### 3.3 아침 브리핑 설정 (`MorningBrief`, POL-67, Q-40)

| 칸 | 형 | 기본 | 규칙 |
| --- | --- | --- | --- |
| `user_id` | str(64) | | 사용자당 한 줄 |
| `enabled` | bool | `False` | POL-67 기본 꺼짐 |
| `minute` | int | `480`(08:00) | 한국 시간 하루의 분. `300`(05:00)부터 `660`(11:00)까지 30의 배수. 13개 값 |
| `last_date` | date \| None | `None` | 그날(한국 날짜)을 처리했으면 그 날짜. **하루 한 번**의 기준 |
| `last_result` | `BriefResult` \| None | `None` | `SENT`(보냄), `EMPTY`(`OPEN` 할 일 없어 건너뜀), `LATE`(3시간 넘게 늦어 건너뜀), `SET_AFTER`(켜거나 바꾼 때 이미 지난 시각이라 다음 날부터, W-10) |

상수(`domain/models.py`, POL 값이라 환경 변수로 두지 않는다): `BRIEF_MINUTE_MIN = 300`, `BRIEF_MINUTE_MAX = 660`, `BRIEF_MINUTE_STEP = 30`, `BRIEF_MINUTE_DEFAULT = 480`, `BRIEF_LATE_LIMIT = timedelta(hours=3)`.

### 3.4 시각 글자 (`time`)

- API와 화면은 `"HH:MM"`(두 자리, 24시간). 바꾸기: `minute = HH*60 + MM`, 거꾸로 `f"{m // 60:02d}:{m % 60:02d}"`.
- 받는 글자 검사: 정규식 `^\d{2}:\d{2}$` → 분이 `00`이나 `30` → 300 ≤ minute ≤ 660. 하나라도 어기면 `INVALID_REQUEST`(400) `time은 05:00부터 11:00까지 30분 단위로 적어 주세요.` 경계: `"05:00"`·`"11:00"` 됨, `"04:30"`·`"11:30"`·`"08:15"`·`"8:00"`·`"08:00:00"`·`""` 안 됨.
- 정규식의 숫자는 ASCII `0`~`9`만이고 글자 전체가 맞아야 한다(파이썬 `\d`는 전각·아랍 숫자도, `$`는 끝 줄바꿈도 받으므로 `[0-9]{2}:[0-9]{2}`를 `fullmatch`로). 분 칸은 합친 분이 아니라 **그 칸만** 본다(합친 분만 보면 `"05:60"`이 06:00으로 통과한다, 8a QA D-1). 그래서 `"05:60"`·`"07:90"`·`"０８:００"`·`"08:00\n"`도 안 됨. `time`이 글자가 아니면(숫자·목록) 몸통 형식 400(`StrictStr`). (Review 정리 R-1)

## 4. API 계약

모든 경로는 `X-User-Id`(POL-1)가 필요하고, 하루 메시지 한도(POL-16)에 세지 않으며, LLM을 부르지 않는다. 에러 형식은 기존 그대로(`{"error": {"code", "message"}}`). 요청의 모르는 칸은 무시한다(기존 스키마와 같음, 예: 브라우저가 주는 `expirationTime`). 시각은 UTC `Z`(POL-18).

### 4.1 `GET /v1/push` (POL-66, `AC24-5`)

```json
200 {"available": true, "public_key": "BNc…(base64url 65바이트)", "subscriptions": [{"id": "…", "created_at": "2026-12-12T03:00:00Z"}]}
```

- `available`: 서버에 키가 있어 보낼 수 있으면 `true`(포트의 `available`). `false`면 `public_key`는 `null`.
- `subscriptions`: 이 사용자의 등록, `created_at`·`id` 오름차순, 최대 5개. `available`이 `false`여도 남은 등록을 보여준다. 브라우저 주소와 키는 넣지 않는다(W-23).

### 4.2 `POST /v1/push/subscriptions` (POL-66, `AC24-1`·`AC24-6`)

요청 몸통은 브라우저 `PushSubscription.toJSON()` 그대로:

```json
{"endpoint": "https://fcm.googleapis.com/fcm/send/…", "expirationTime": null, "keys": {"p256dh": "…", "auth": "…"}}
```

처리 순서: ① 몸통 형식(`endpoint` 문자열, `keys.p256dh`·`keys.auth` 문자열. 없거나 형이 틀리면 기존 검증 오류 400 `INVALID_REQUEST`) → ② `available`이 거짓이면 409 `PUSH_UNAVAILABLE` → ③ 3.2 검사 → ④ 등록(9.3 `register`).

| 경우 | 응답 |
| --- | --- |
| 새 등록 | 201 `{"id": "…", "created_at": "…Z"}` |
| 같은 사용자가 같은 주소를 다시 등록 | 200 같은 `id`, `created_at` 그대로, 키만 새 값(W-3) |
| 다른 사용자의 등록과 주소가 같음 | 그 등록을 지우고 새로 만들어 201(W-2) |
| 6번째 | 가장 오래된 것을 지우고 201. 응답에 지운 것을 알리지 않는다 |

### 4.3 `DELETE /v1/push/subscriptions/{subscription_id}` (POL-66, `AC24-4`)

204, 몸통 없음. 없거나 다른 사용자의 것이면 404 `PUSH_SUBSCRIPTION_NOT_FOUND`(존재를 알리지 않음, POL-2와 같은 방식). `available`이 거짓이어도 지울 수 있다(W-4).

### 4.4 `GET`·`PUT /v1/morning-brief` (POL-67, Q-40, `AC25-4`·`AC25-5`)

```json
GET 200 {"enabled": false, "time": "08:00"}
PUT {"enabled": true, "time": "07:30"} → 200 {"enabled": true, "time": "07:30"}
```

- 줄이 없으면 GET은 기본값(꺼짐, 08:00)을 주고 아무것도 쓰지 않는다.
- PUT: `enabled`는 필수 참·거짓(`StrictBool`, `"true"` 같은 글자는 400). `time`은 생략하거나 `null`이면 지금 값(없으면 08:00) 그대로(W-18). 검사는 3.4. 저장 규칙은 6.4.
- 다른 사용자 설정을 읽거나 바꿀 길이 없다(경로에 사용자가 없고 헤더의 사용자만 쓴다).

### 4.5 에러 정리

| 코드 | HTTP | 언제 | 화면 문구 (정책서 8장, Dev PR 7a가 표에 더함, DS-7) |
| --- | --- | --- | --- |
| `INVALID_REQUEST` | 400 | 3.2·3.4 검사, 몸통 형식 | 기존 문구 |
| `PUSH_UNAVAILABLE` (새) | 409 | 서버에 푸시 키가 없는데 등록함 (POL-66) | `(화면에 직접 나오지 않음. 화면은 키가 없으면 켜기 대신 안내를 보인다)` |
| `PUSH_SUBSCRIPTION_NOT_FOUND` (새) | 404 | 등록이 없거나 다른 사용자의 것 (POL-66) | `(화면에 직접 나오지 않음. 화면은 끄기의 404를 성공으로 본다)` |
| `UNAUTHORIZED` | 401 | 헤더 (POL-1) | 기존 |

두 새 코드의 화면 문구가 `(`로 시작하므로 `tests/api/test_web_static.py::test_screen_texts_match_policy_table`의 기대 집합과 `messages.js`는 바뀌지 않는다(15.1). 도메인 예외는 `PushUnavailableError(DomainError)`, `PushSubscriptionNotFoundError(DomainError)`.

## 5. 핵심 흐름: 푸시 보내기 (POL-66, DS-4)

### 5.1 원칙

1. 푸시는 **대화 안 알림 메시지를 커밋한 뒤**에만 보낸다. 네트워크 호출 동안 DB 쓰기 트랜잭션을 쥐지 않는다(SQLite `BEGIN IMMEDIATE`가 다른 쓰기를 막지 않게).
2. 푸시가 어떻게 끝나든(성공, 만료, 실패, 시간 예산 넘음) 메시지와 알림·브리핑 상태는 그대로다(`AC24-3`).
3. 확인 한 번(`run_due`)은 먼저 모든 메시지를 남기고, 끝에 모은 푸시를 한꺼번에 보낸다. 푸시가 느려도 다음 알림 메시지가 늦지 않는다.
4. 다시 보내지 않는다(W-6). 늦게 도착한 알림은 없느니만 못하다.

### 5.2 `PushNotifier.send(items)` (`application/push_notifier.py`, 예시)

```
items: list[PushItem(user_id, message: PushMessage)]
0. port.available이 거짓이거나 items가 비면 끝 (DB도 읽지 않음)
1. started = monotonic()
2. 사용자마다(items 순서, 같은 사용자 여럿이면 차례로):
   a. 읽기 트랜잭션: subs = uow.push_subscriptions.list(user_id)
   b. 등록마다: monotonic() − started > PUSH_RUN_BUDGET_S(30초)면 남은 것은 "dropped"로 세고 보내지 않음 (W-8)
      outcome = port.send(PushTarget(endpoint, p256dh, auth), message, ttl_s, urgency)
      SENT → sent, GONE → gone_ids에 넣음, FAILED → failed
   c. gone_ids가 있으면 쓰기 트랜잭션: uow.push_subscriptions.delete_ids(gone_ids); commit
3. 결과 PushRunResult(sent, gone, failed, dropped). 하나라도 0이 아니면 로그 한 줄(12장)
```

- `port.send`가 예외를 내면(어댑터 버그) `FAILED`로 세고 다음 등록으로 간다. 2-c가 실패하면 로그만 남긴다(다음 푸시 때 다시 `GONE`이 와서 지운다).
- 2-a(한 사용자의 등록 읽기)가 예외를 내면 WARNING 한 줄(12장, 예외 이름만) 뒤 그 사용자를 건너뛰고 다음 사용자로 간다. 그 사용자는 `PushRunResult`에 세지 않는다(7b 리뷰 R-1, PR 8b).
- `PushMessage`(예시): `kind`(`"reminder"`·`"brief"`), `title`, `body`, `conversation_id`, `tag`. `payload()`는 `{"v": 1, "kind", "title", "body", "conversation_id", "tag"}`를 `json.dumps(…, ensure_ascii=False, separators=(",", ":"))`로 UTF-8 바이트. 이 여섯 칸 밖은 넣지 않는다.
- TTL·급함(W-7): 리마인더 `ttl_s = 3600`, `urgency = "high"`. 브리핑 `ttl_s = 10800`, `urgency = "normal"`.

### 5.3 푸시 글 (`notices.py`, 고정)

| 경우 | `title` | `body` | `tag` |
| --- | --- | --- | --- |
| 리마인더 (보통) | `AI 비서 알림` | 할 일 제목 그대로 | `reminder-{todo_id}` |
| 리마인더 (늦은 알림, 5분 이상) | `AI 비서 늦은 알림` | 할 일 제목 그대로 | `reminder-{todo_id}` |
| 아침 브리핑 | `AI 비서 아침 브리핑` | `오늘 할 일 {합}개: 기한 지남 {a}, 오늘 마감 {b}, 남은 일 {c}` | `brief-{YYYY-MM-DD}` |

`AC24-2`의 "푸시 글에는 할 일 제목만"과 `AC25-7`의 "개수만"은 `body`가 위 값과 **정확히 같음**으로 확인한다. 대화 내용, 메시지 본문, 받아쓰기, 다른 할 일 제목은 넣지 않는다(POL-66). 할 일 제목은 200자까지라(POL-11) 암호화 전 페이로드 한도(약 3,990바이트) 안이다.

### 5.4 리마인더 연결 (`ReminderService`, PR 7b)

- 생성자에 선택 인자 `notifier: PushNotifier | None = None`(기존 `ReminderService(uow_factory, clock)` 호출과 테스트는 그대로, 15.1).
- `_fire`가 `"sent"`·`"late"`로 커밋하면 `PushItem(user_id, PushMessage("reminder", 5.3 제목, todo.title, conversation_id, f"reminder-{todo_id}"))`를 돌려주고(예시: `tuple[str, PushItem | None]`), `run_due`가 모아 루프 뒤 `notifier.send(items)`. `missed`·`deferred`·`skipped`·`failed`는 푸시 없음.
- `RunResult`는 바꾸지 않는다(푸시 수는 `PushRunResult`와 로그로만).

## 6. 핵심 흐름: 아침 브리핑 (POL-67, DS-3)

### 6.1 확인 한 번 (`MorningBriefService.run_due()`, PR 8b, 예시)

```
① 읽기 트랜잭션: now = clock.now(), today = kst_today(now), now_minute = KST 시·분을 분으로
   cands = uow.morning_briefs.candidates(today, now_minute, limit=100)
   (enabled AND minute <= now_minute AND (last_date IS NULL OR last_date < today), minute·user_id 오름차순)
② 후보마다 쓰기 트랜잭션 하나 (uow_factory(write=True)):
   1. t = clock.now(), today = kst_today(t), scheduled = (today, minute)의 KST 시각을 UTC로
      (minute은 ①에서 읽은 후보의 값. 설정을 다시 읽지 않는다)
   2. t < scheduled → 롤백, "not_yet" (세지만 로그 없음). ①의 후보는 minute <= now_minute라
      ②가 ①과 같은 한국 날짜면 생기지 않는다. ①과 ② 사이에 한국 날짜가 바뀐 경우(이론상)를 거른다.
      ①과 ② 사이에 설정을 끄거나 시각을 바꾼 경우는 여기가 아니라 3·6·7의 조건부 갱신이 0행으로 거른다
   3. t − scheduled > 3시간 → claim(user, today, minute, LATE). 0행이면 롤백, "skipped".
      1행이면 커밋. "late" (메시지 없음)
   4. uow.send_leases.active(user, t) → 롤백, "deferred" (W-12)
   5. b = briefing_service.briefing(uow, user, today); total = b.overdue.count + b.due_today.count + b.rest_count
   6. total == 0 → claim(..., EMPTY). 0행이면 롤백, "skipped". 1행이면 커밋. "empty" (W-11)
   7. claim(..., SENT)가 False → 롤백, "skipped"
   8. 대화 = notice_conversation(uow, user, None, t)  (가장 최근 대화, 없으면 "새 대화". KAN-47 6.3의 2·3)
   9. 메시지: role NOTICE, content = 6.3 문장, seq = next_seq(대화), created_at = t
  10. conversations.touch(대화, t). 커밋. "sent", PushItem("brief", …) 모음
③ notifier.send(모은 것). 결과 BriefRunResult(sent, empty, late, deferred, skipped, failed, not_yet)
   (not_yet은 세지만 12장 `morning brief run` 로그 줄에는 넣지 않는다)
```

- **정확히 한 번**(`AC25-2`): `claim`은 조건부 갱신 하나다.
  `UPDATE morning_brief_settings SET last_date = :today, last_result = :r WHERE user_id = :u AND enabled AND minute = :m AND (last_date IS NULL OR last_date < :today)`, 바뀐 행이 1이면 `True`. 잡기와 메시지 저장이 한 트랜잭션이다. 확인이 둘 동시에 돌면(스레드, 파드) 뒤의 것은 0행으로 건너뛴다(9.4).
- `minute = :m`, `enabled` 조건은 ①과 ② 사이에 설정을 끄거나 시각을 바꾼 경우를 거른다.
- 실패와 롤백: 9에서 `SeqConflictError`면 롤백(그날은 잡히지 않음)하고 **한 번만** 새 트랜잭션으로 다시 한다(리마인더 `_fire_with_retry`와 같은 방식). 또 실패하거나 다른 예외면 롤백, 로그, 다음 후보. 다음 확인(15초 뒤)에서 다시 시도한다.
- LLM·도구·하네스 루프를 지나지 않는다(POL-67, 사용자 없는 턴 아님). 활동 기록을 남기지 않는다. 알림 메시지는 `role = notice`라 `count_user_messages`에 들어가지 않는다(POL-16).
- 한 번에 100명을 넘게 밀려 있으면 나머지는 다음 확인에서(시각이 이른 순).
- 하루 경계: 시각 범위가 05:00~11:00이고 늦음 한도가 3시간이라 보낼 수 있는 마지막은 14:00 KST. 한국 자정을 넘는 경우가 없다.

### 6.2 늦음 (POL-67, `AC25-6`)

`late = t − scheduled`.

| `late` | 처리 |
| --- | --- |
| 0 이상, 3시간 이하 | 보냄(`SENT`). 문장에 늦음 표시 없음(W-14) |
| 3시간 초과 | 그날 건너뜀(`LATE`), 메시지 없음. 다음 날 정한 시각에 다시 |

경계: 정확히 3시간은 보낸다(W-13). 서버가 꺼졌다 켜지면 6.5의 시작 확인이 이 표로 처리한다.

### 6.3 브리핑 문장 (`notices.morning_brief(b: Briefing) -> str`, 고정)

줄은 `\n`으로 잇는다(화면 `.message-text`가 `white-space: pre-wrap`). 묶음 셋의 개수는 늘 보인다(POL-30 "묶음마다 개수").

```
아침 브리핑: 오늘 할 일 {합}개
기한 지남 {a}개: {제목1}, {제목2}, … 외 {n}개
오늘 마감 {b}개: {제목1}, …
남은 일 {c}개
```

- 둘째·셋째 줄: 개수가 0이면 `기한 지남 0개`(쌍점과 제목 없음). 제목은 `BriefingGroup.items` 순서(기한 이른 순, 최대 10개), `, `로 잇고, `more > 0`이면 끝에 ` 외 {more}개`.
- 예(`AC25-1` 데이터): `아침 브리핑: 오늘 할 일 5개\n기한 지남 1개: 세금 신고\n오늘 마감 2개: 보고서, 회의 준비\n남은 일 2개`.
- 같은 시각 `GET /v1/todos/briefing`과 개수·제목이 같다(`AC25-1`). 같은 `BriefingService.briefing(uow, user, today)`를 쓰기 때문이다.

### 6.4 설정 저장 (`MorningBriefService.update(user, enabled, time)`, PR 8a)

쓰기 트랜잭션 하나:

1. `current = repo.get(user, lock=True)` (없으면 기본값). `minute = parse(time)` 또는 `current.minute`. `lock`은 PostgreSQL에서 `SELECT … FOR UPDATE`라 같은 사용자의 저장 둘이 겹치면 뒤의 것이 앞의 커밋을 기다린 뒤 읽는다(SQLite는 쓰기 트랜잭션이 이미 `BEGIN IMMEDIATE`라 SQL에 나오지 않음, 8a 리뷰 R-4·PR 8b). 줄이 없으면 잠글 것이 없지만 두 저장 모두 "새로 켬"으로 보고 3의 잡기가 조건부라 결과가 같다.
2. `repo.save_settings(user, enabled, minute, now)`: 없으면 넣고 있으면 `enabled`·`minute`·`updated_at`만 바꾼다(`INSERT … ON CONFLICT (user_id) DO UPDATE`, 9.3). **`last_date`·`last_result`는 여기서 쓰지 않는다**(확인 작업이 쓴 값을 덮지 않게, 9.4).
3. 새로 켰거나(`current.enabled`가 거짓 → 참) 시각을 바꿨고(`minute != current.minute`), `enabled`가 참이고, 지금 KST 시각 ≥ 오늘의 `minute`이면(`kst_minute(now) >= minute`. 초를 버려도 `minute`이 정수라 `now >= kst_at(today, minute)`과 같다. 6.1 ① `minute <= now_minute`와 같은 기준, Review 정리 R-2) `repo.claim(user, today, minute, SET_AFTER)`(6.1과 같은 조건부 갱신, 이미 오늘 처리했으면 0행이라 그대로) → 오늘은 보내지 않고 내일부터(W-10).
4. 커밋. 응답은 저장된 `enabled`·`time`.

설정을 그대로 다시 저장하면 3이 일어나지 않아 그날의 브리핑을 막지 않는다. 이미 오늘 보낸 뒤 시각을 늦춰도 그날 다시 보내지 않는다(하루 한 번).

### 6.5 확인 작업 (`adapters/inbound/jobs/reminder_job.py`, PR 8b, DS-3)

- `ReminderJob(service, interval_s, *more)`: 회차마다 `service.run_due()` 다음 `more`의 각 `run_due()`를 차례로 부른다. 하나의 예외가 다른 것을 막지 않는다. 첫째의 예외 로그는 지금 그대로 `reminder job error reason=<예외 이름>`, 나머지는 `background job error runner=<클래스 이름> reason=<예외 이름>`. 시작 직후 한 번, 그 뒤 간격마다(지금과 같음).
- `main._lifespan`: `ReminderJob(container.reminders, interval, container.morning_briefs)`. 간격은 같은 `REMINDER_CHECK_INTERVAL_SECONDS`(기본 15초, 0이면 둘 다 꺼짐). 테스트는 지금처럼 꺼져 있고 `container.morning_briefs.run_due()`를 직접 부른다.
- KAN-56은 `*more`를 쓰지 않는다. 통화 작업은 `ReminderJob`을 하나 더 만들어 `CallService`를 넣고 `CALL_TICK_SECONDS` 간격으로 돌며, 30일 지우기는 그 작업의 `run_due()` 안에서 한다(KAN-56 spec 6.3, SQ-2). 그래서 `*more`는 기존 꼴 `ReminderJob(service, interval_s)`과 그대로 맞아야 한다(더 받는 것이 없으면 지금과 같은 동작, G2 검토로 고침).

### 6.6 시스템 프롬프트 (PR 8b, W-16)

바뀐 POL-31에서도 "비서(LLM)가 먼저 메시지를 쓰지 않는다"는 그대로라 기존 문장 `- 브리핑은 사용자가 물을 때만 해. 묻지 않았는데 먼저 브리핑하지 마.`는 그대로 둔다(`AC10-5` 테스트 그대로). 대화로 켜기는 없으므로(Q-40) 고정 블록에 한 줄을 더한다(알림 줄들 뒤):

`- 아침 브리핑과 앱 밖 알림은 화면의 "알림과 기록"에서 켜고 끌 수 있어. 대화로는 켜거나 바꿀 수 없다고 알려.`

고정 블록이 바뀌어 캐시는 배포 뒤 한 번 새로 쓰인다(날짜 블록과 무관).

## 7. 외부 의존성 포트

### 7.1 `PushPort` (`application/ports.py`, 예시 시그니처)

```python
class PushOutcome(StrEnum):
    SENT = "SENT"      # 푸시 서비스가 받음 (2xx)
    GONE = "GONE"      # 등록 만료·없음 (404, 410) → 등록을 지운다
    FAILED = "FAILED"  # 그 밖 (4xx, 5xx, 시간 초과, 연결 오류) → 남긴다

@dataclass(frozen=True)
class PushTarget:
    endpoint: str
    p256dh: str
    auth: str

class PushPort(Protocol):
    available: bool            # 보낼 수 있나 (키가 있고 맞음)
    public_key: str | None     # 화면의 applicationServerKey (base64url). available이 거짓이면 None
    def send(self, target: PushTarget, message: PushMessage, ttl_s: int, urgency: str) -> PushOutcome: ...
```

7a는 `available`·`public_key`만 쓰고(등록 API), `send`·`PushTarget`·`PushOutcome`은 7b에서 더한다.

### 7.2 가짜 어댑터 (`adapters/outbound/push/fake.py`, `FakePush`)

| 칸·메서드 | 동작 |
| --- | --- |
| `FakePush(available=True, public_key=None)` | `public_key`를 안 주면 만들 때 `cryptography`로 시험용 P-256 키를 만들어 공개 키만 base64url로 둔다(repo에 키 없음, Q-39). `available=False`면 `public_key`는 `None` |
| `.sent: list[SentPush]` | 보낸 차례대로 `SentPush(endpoint, message, ttl_s, urgency)` (7b) |
| `.gone: set[str]`, `.failing: set[str]` | 이 주소로 보내면 `GONE`·`FAILED`를 돌려주고 `.sent`에 넣지 않는다 (7b) |
| `.payloads(endpoint=None) -> list[dict]` | 보낸 페이로드를 `json.loads`한 목록 (7b) |
| 스레드 | `threading.Lock`으로 기록을 지킨다(화면 테스트 서버 스레드) |

조립: `create_app(..., push=None)`·`build_container(..., push=None)`에 `push`를 넘기면 그것을 쓰고, 안 넘기면 `build_push(settings)`(7.4). `tests/conftest.py`에 `fake_push` 픽스처(`FakePush()`)를 두고 `app` 픽스처가 넘긴다. `tests/ui/conftest.py`의 `live_server`도 `FakePush()`를 넘기고 `LiveServer.fake_push`로 준다. 키 없음은 `FakePush(available=False)`.

### 7.3 꺼진 어댑터 (`adapters/outbound/push/disabled.py`, `DisabledPush`)

`available = False`, `public_key = None`, `send`는 부르지 않지만 부르면 `FAILED`. 키가 없을 때 운영·로컬 기본(7a부터).

### 7.4 실제 어댑터 (`adapters/outbound/push/webpush.py`, `WebPushSender`, PR 7b)

**만들기와 키 검사** (`build_push(settings)`, `container.py`):

| 설정 | 결과 | 로그 |
| --- | --- | --- |
| `WEB_PUSH_*` 셋 다 비어 있음 | `DisabledPush` | INFO `push disabled reason=not_configured` |
| 일부만 있음 | `DisabledPush` | WARNING `push disabled reason=missing_config missing=WEB_PUSH_SUBJECT` (빠진 이름만, 값 없음) |
| 셋 다 있지만 틀림: 비밀 키가 base64url 32바이트가 아님, 공개 키가 65바이트 `0x04…`가 아님, 비밀 키에서 나온 공개 키와 다름, `subject`가 `mailto:`·`https://`로 시작하지 않음 | `DisabledPush` | WARNING `push disabled reason=invalid_config field=<변수 이름>` |
| 셋 다 맞음 | `WebPushSender` | INFO `push enabled` |

앱은 어느 경우에도 뜬다(W-5). LLM 설정(KAN-46)과 달리 시작을 막지 않는 이유: POL-66이 "없으면 꺼진 채로"를 정했고, 리마인더·브리핑은 대화 안 알림으로 계속 돈다.

**VAPID 헤더** (RFC 8292):

- JWT 머리 `{"typ":"JWT","alg":"ES256"}`, 내용 `{"aud": "<endpoint의 scheme://host>", "exp": now + 12시간(정수 초), "sub": WEB_PUSH_SUBJECT}`. 서명은 ECDSA P-256 SHA-256, DER을 `r‖s` 64바이트로 바꿔 base64url.
- `Authorization: vapid t=<JWT>, k=<WEB_PUSH_VAPID_PUBLIC_KEY>`.
- 같은 `aud`의 JWT는 만든 지 1시간 안이면 다시 쓴다(선택, 예시).

**메시지 암호화** (RFC 8291 aes128gcm, `encrypt(payload, ua_public, auth_secret, *, salt=None, sender_private=None) -> bytes`):

```
as_private = sender_private or 새 P-256 키, as_public = 65바이트 비압축
ecdh_secret = ECDH(as_private, ua_public)
prk_key = HMAC-SHA256(auth_secret, ecdh_secret)
ikm = HMAC-SHA256(prk_key, "WebPush: info\x00" ‖ ua_public ‖ as_public ‖ 0x01)
salt = salt or os.urandom(16)
prk = HMAC-SHA256(salt, ikm)
cek = HMAC-SHA256(prk, "Content-Encoding: aes128gcm\x00" ‖ 0x01)[:16]
nonce = HMAC-SHA256(prk, "Content-Encoding: nonce\x00" ‖ 0x01)[:12]
ciphertext = AESGCM(cek).encrypt(nonce, payload ‖ 0x02, None)   # 레코드 하나, 채움 없음
body = salt ‖ uint32_be(4096) ‖ uint8(65) ‖ as_public ‖ ciphertext
```

`salt`·`sender_private`은 시험 벡터를 위한 인자다. RFC 8291 부록 A의 예(고정 키·salt, 평문 `When I grow up, I want to be a watermelon`)로 결과 바이트가 RFC와 같음을 확인한다(15장).

**보내기**: `urllib.request`로 `POST endpoint`, 머리 `Content-Encoding: aes128gcm`, `Content-Type: application/octet-stream`, `TTL: <ttl_s>`, `Urgency: <urgency>`, `Authorization: vapid …`. 시간 제한 `WEB_PUSH_TIMEOUT_SECONDS`(기본 5초). **리다이렉트를 따르지 않는다**(리다이렉트 처리기가 없는 opener, SSRF). 응답 대응: 2xx → `SENT`, 404·410 → `GONE`, 그 밖 HTTP 상태 → `FAILED`(403은 키가 바뀌어 예전 등록이 안 맞는 경우가 많다. 지우지 않고 로그만, SQ-6), 시간 초과·`URLError` → `FAILED`. 시험용으로 생성자에 `transport`(예시: `Callable[[str, dict[str, str], bytes, float], int]`, 기본 urllib)를 받는다. 테스트는 네트워크를 쓰지 않는다.

### 7.5 라이브러리 결정 (`cryptography`, ②기술 결정)

| 안 | 더하는 패키지 | 판단 |
| --- | --- | --- |
| 표준 라이브러리만 | 없음 | **불가.** ECDSA P-256 서명, ECDH P-256, AES-GCM이 표준에 없다(`hashlib`·`hmac`·`ssl`로 대신할 수 없음) |
| `pywebpush` 2.5.0 | `aiohttp`, `requests`, `http-ece`, `py-vapid`, `cryptography>=47`(+ 그 의존성) | 쓰지 않음. 비동기 HTTP와 동기 HTTP 라이브러리를 둘 다 끌어오고 우리는 둘 다 쓰지 않는다 |
| **`cryptography`만** + RFC 구현 약 90줄 | `cryptography`(+ `cffi`, `pycparser`) | **고름.** 널리 쓰이는 암호 기본 요소만 쓰고 프로토콜(약 90줄)은 RFC 시험 벡터로 고정한다. 보내기는 표준 `urllib.request` |

`pyproject.toml` `dependencies`에 `"cryptography>=46"`(지금 최신 51.x), `uv.lock` 갱신. 7a에서 넣는다(`FakePush`가 시험용 키를 만들 때도 쓰므로).

### 7.6 키 만들기 (`scripts/make_vapid_keys.py`, PR 7b, Q-39)

`uv run python scripts/make_vapid_keys.py`가 새 키 한 쌍을 만들어 표준 출력에 두 줄만 쓴다: `WEB_PUSH_VAPID_PUBLIC_KEY=<base64url 65바이트>`, `WEB_PUSH_VAPID_PRIVATE_KEY=<base64url 32바이트>`. 파일을 쓰지 않는다. 사람은 이 두 값과 `WEB_PUSH_SUBJECT`(예 `mailto:` 연락 주소)를 배포 비밀값에 등록한다(repo·채팅·Jira에 붙여 넣지 않음). 키를 바꾸면 예전 등록은 안 맞아 사용자가 끄고 다시 켜야 한다(SQ-6).

## 8. 화면 (PR 11a·11b)

### 8.1 배치와 선택자

"알림과 기록" 보기(`#view-records`) 맨 위, `#reminder-section` 앞에 새 칸을 둔다. 기존 칸 순서(알림 → 활동 기록)는 그대로다.

```html
<section id="notify-section" class="panel notify" aria-labelledby="notify-title">
  <h2 id="notify-title">알림 받기</h2>
  <div class="notify-push" role="group" aria-labelledby="push-title">            <!-- 11a -->
    <h3 id="push-title">앱 밖 알림</h3>
    <p id="push-state" data-state="loading" role="status"></p>
    <button type="button" id="push-toggle" hidden></button>
    <p id="push-notice" class="notice" role="alert" hidden></p>
  </div>
  <div class="notify-brief" role="group" aria-labelledby="brief-title">          <!-- 11b -->
    <h3 id="brief-title">아침 브리핑</h3>
    <label><input type="checkbox" id="brief-enabled"> 아침 브리핑 받기</label>
    <label for="brief-time">시각</label> <select id="brief-time"></select>
    <button type="button" id="brief-save">저장</button>
    <p id="brief-state" role="status"></p>
    <p id="brief-notice" class="notice" role="alert" hidden></p>
  </div>
</section>
```

`#brief-time`의 `option`은 13개(`05:00`부터 `11:00`까지 30분마다), `value`와 글자가 같다. 화면 JS는 새 모듈 `view-notify.js`(보기 파일끼리 가져오지 않음, `hooks`로 잇는다, KAN-48 2.3)와 서비스 워커 `sw.js`. 위 HTML의 고정 글자(제목, 라벨, 버튼)는 자리를 보이는 예시다. 실제 `index.html`에서는 요소를 비워 두고 화면 JS가 `NOTIFY_TEXTS`(8.7)에서 넣는다(다른 칸의 `upcoming-title`과 같은 방식, Review 정리 R-1). 브리핑 묶음의 라벨 글자 자리는 받기 라벨 안 `<span id="brief-enabled-text">`와 시각 라벨 `<label for="brief-time" id="brief-time-label">`이다. 접근 이름은 그대로 `아침 브리핑 받기`·`시각`(Review 정리 PR 11b R-2).

### 8.2 앱 밖 알림 상태 (`#push-state[data-state]`, I-23)

위에서부터 처음 맞는 줄 하나.

| `data-state` | 조건 | 상태 글자 | `#push-toggle` |
| --- | --- | --- | --- |
| `loading` | 첫 `GET /v1/push` 응답 전 | (비움) | 숨김 |
| `unavailable` | 응답 `available == false` | `이 서버에서는 앱 밖 알림을 쓸 수 없어요. 알림은 대화 안에서만 와요.` (`AC24-5`) | 숨김 |
| `unsupported` | 브라우저에 `serviceWorker`·`PushManager`·`Notification` 중 하나가 없거나 `window.isSecureContext`가 거짓 | `이 브라우저에서는 앱 밖 알림을 쓸 수 없어요. 아이폰·아이패드는 홈 화면에 추가한 앱에서만 될 수 있어요.` | 숨김 |
| `on` | 권한 `granted`, 이 브라우저의 구독이 있음, 로컬 기록(`localStorage` `aibo.push` = `{"userId", "id"}`)의 사용자가 지금 사용자이고 그 `id`가 응답 `subscriptions`에 있음 | `켜짐: 이 브라우저로 리마인더와 아침 브리핑을 보내요.` | 보임, `끄기` |
| `off` | 그 밖(권한 `denied` 포함) | `꺼짐` | 보임, `켜기` |

요청 중에는 `#push-toggle.disabled = true`(`aria-busy` 없이). 권한 `denied`이면 `off`이고 `#push-notice`에 `브라우저에서 이 사이트의 알림이 막혀 있어요. 브라우저 설정에서 허용한 뒤 다시 켜 주세요.`를 보인다.

첫 `GET v1/push`가 실패하면(표 밖) 상태는 `loading`(글자 비움, 버튼 숨김) 그대로이고 `#push-notice`에 `messageFor(code)`를 보인다. 401은 기존 처리(사용자 ID 대화 상자)를 따른다. 다시 읽기는 사용자 바꾸기나 다시 열기 때(Review 정리 R-1).

### 8.3 켜기·끄기 (`AC24-1`·`AC24-4`, POL-66)

**켜기** (`off`에서 누름):

1. 버튼을 막고 `#push-notice`를 비운다.
2. `perm = await Notification.requestPermission()` — **권한을 묻는 곳은 여기 하나뿐**이다. 화면을 열거나 상태를 읽을 때는 묻지 않는다(`AC24-1`).
3. `perm !== "granted"` → 등록하지 않는다. `#push-notice`: `알림 권한을 허용하지 않아 켜지 않았어요. 브라우저 설정에서 허용한 뒤 다시 눌러 주세요.` 상태 `off`.
4. `reg = await navigator.serviceWorker.register("static/sw.js")`. 그 워커가 `activated`가 될 때까지 기다린다(설치·대기 중이면 `statechange`, 10초 넘으면 실패 처리). **`navigator.serviceWorker.ready`는 쓰지 않는다**: 워커 범위가 `static/`이라 화면 주소(`/`)를 다루지 않으므로 `ready`가 끝나지 않는다. 등록에 이미 `active` 워커가 있으면 그것을 쓴다(새 워커가 대기 중이어도 기다리지 않는다. 구독은 활성 워커로 된다, Review 정리 R-1).
5. `sub = await reg.pushManager.getSubscription()`. 있는데 그 `options.applicationServerKey`가 응답 `public_key`와 바이트가 다르면 `sub.unsubscribe()` 뒤 없는 것으로 본다(서버 키가 바뀜). 없으면 `reg.pushManager.subscribe({userVisibleOnly: true, applicationServerKey: <public_key를 푼 Uint8Array>})`.
6. `POST v1/push/subscriptions` 몸통 `sub.toJSON()` → 응답 `id`를 `localStorage` `aibo.push`에 `{"userId": 지금 사용자, "id"}`로 쓴다.
7. `GET v1/push`를 다시 읽어 그린다(`on`).

실패: 4·5에서 예외 → `#push-notice` `이 브라우저에서 앱 밖 알림을 켜지 못했어요. 잠시 뒤 다시 시도해 주세요.` 6에서 409 `PUSH_UNAVAILABLE` → `GET v1/push`를 다시 읽어 `unavailable`로. 6에서 그 밖 오류 → `messageFor(code)`를 `#push-notice`에(400이면 `INVALID_REQUEST` 문구), 상태 `off`. 브라우저 구독은 남겨 둔다(다음 켜기에서 다시 씀).

**끄기** (`on`에서 누름):

1. `DELETE v1/push/subscriptions/{로컬 id}`. 204와 404는 둘 다 성공으로 본다(이미 만료나 6번째 등록으로 지워짐).
2. 브라우저 구독 `sub.unsubscribe()`(실패해도 넘어감).
3. `localStorage`에서 `aibo.push`를 지우고 `GET v1/push`를 다시 읽는다(`off`).

1이 404 밖으로 실패하면(네트워크, 500) `#push-notice`에 `messageFor(code)`, 상태는 `on` 그대로.

사용자 바꾸기("ID 바꾸기")는 브라우저 구독과 서버 등록을 지우지 않는다(W-17). 새 사용자 화면은 로컬 기록의 사용자가 달라 `off`로 보이고, 새 사용자가 켜면 같은 브라우저 주소가 새 사용자에게 옮겨진다(4.2, W-2).

### 8.4 서비스 워커 (`static/sw.js`, 11a)

ES 모듈이 아닌 보통 스크립트(모든 브라우저의 서비스 워커가 받는다). 바깥 주소, `innerHTML` 같은 금지어 없음(`test_static_files_have_no_html_injection_or_external_urls`). 화면 API를 부르지 않는다(`X-User-Id` 없음).

- 최상위 순수 함수 둘(화면 테스트가 따로 부른다):
  - `aiboNotification(data)` → `{title, options}`: `title = data.title`, `options = {body: data.body, tag: data.tag, data: {conversation_id: data.conversation_id}}`. `data`가 JSON이 아니거나 칸이 없으면 `{title: "AI 비서 알림", options: {body: "", data: {}}}`. "칸이 없으면"은 `title`·`body`·`tag`·`conversation_id` 넷 중 하나라도 문자열이 아닌 경우다(서버 페이로드는 넷 모두 글자, 5.2, Review 정리 R-1).
  - `aiboOpenUrl(scope, conversationId)` → `new URL("../", scope)`에 `conversationId`가 있으면 `?conversation=<encodeURIComponent>`를 붙인 주소 글자. 범위가 `https://h/assistant/static/`면 `https://h/assistant/?conversation=…`(경로 접두사 아래에서도 맞음).
- `push` 이벤트: `event.waitUntil(self.registration.showNotification(title, options))`. 페이로드가 없어도 알림을 하나 보인다(`userVisibleOnly`).
- `notificationclick` 이벤트(`AC24-7`): 알림을 닫고, `clients.matchAll({type: "window", includeUncontrolled: true})`에서 주소가 `new URL("../", scope)`로 시작하는 창을 찾는다. 있으면 `client.postMessage({type: "aibo-open-conversation", conversation_id})` 뒤 `client.focus()`(실패해도 넘어감). 없으면 `clients.openWindow(aiboOpenUrl(scope, id))`(W-21).
- `install`에서 `self.skipWaiting()`, `activate`에서 `self.clients.claim()`은 하지 않는다(범위 밖 화면을 다루지 않음).

### 8.5 알림을 눌러 대화로 (`AC24-7`, `app.js`, 11a)

- 시작 때 `new URLSearchParams(location.search).get("conversation")`을 읽어 모듈 변수에 두고, `history.replaceState(null, "", location.pathname)`로 질의를 지운다. 사용자 ID가 정해진 뒤 `start()`가 대화 목록을 읽은 다음 그 id가 있으면 첫 대화 대신 `selectConversation(id)`(목록 첫 쪽에 없어도 부른다). 메시지 목록이 404이면 기존 처리(`forgetConversation`, 안내)를 따르고 첫 대화로 간다(W-22).
- 질의의 대화 id는 그 주소로 연 사용자의 **첫** `start()`만 쓴다. `start()`는 처음에 `state.generation`을 잡고 모듈 변수의 id를 꺼내 비운다. 대화 목록 등을 읽는 동안 사용자가 바뀌면(세대가 다름) 그 `start()`는 아무 대화도 열지 않고 끝나고, 새 사용자의 `start()`도 그 id를 열지 않는다(앞 사용자의 것이므로) — 새 사용자는 자기 첫 대화가 열린다(11a 리뷰 R-3, 11b에서 고침, 8.10 (라)).
- `navigator.serviceWorker`가 있으면 `message` 이벤트에서 `type === "aibo-open-conversation"`일 때 `showView("chat")`, `loadConversations({reset: true})`, `selectConversation(conversation_id)`. 사용자 ID가 없으면(대화 상자) 무시한다. `conversation_id`가 글자가 아니면 무시한다. 워커가 화면 주소를 다루지 않아도(범위 밖) 메시지가 오도록 시작 때 `navigator.serviceWorker.startMessages()`를 부른다(Review 정리 R-1).
- 워커 메시지로 연 대화의 메시지 목록이 404이면(그새 지워졌거나 다른 사용자의 것) 지금 동작은 `selectConversation`의 기존 처리 그대로다: `#notice`에 `CONVERSATION_NOT_FOUND` 문구, 열려 있던 대화도 닫히고(`selectedId` 없음, 메시지 비움) 대화 목록만 다시 읽는다. 주소 질의 경로(W-22)와 달리 첫 대화로 가지 **않는다**. 바꿀지는 정하지 않았다(기록만, 11a 리뷰 R-4, Review 정리 PR 11b R-3).

### 8.6 아침 브리핑 설정 (11b, `AC25-4`·`AC25-5`)

- 시작과 사용자 바꾸기 때 `GET v1/morning-brief` → `#brief-enabled.checked`, `#brief-time.value`, `#brief-state`.
- `#brief-state`(I-23): `enabled`가 참이면 `매일 {time}에 오늘 할 일을 대화로 보내요. 할 일이 없는 날은 보내지 않아요.`, 거짓이면 `꺼져 있어요.`. 서버가 준 값으로만 그린다(저장 전 입력값으로 그리지 않음).
- `#brief-save` → 체크 상자와 시각을 막고 `PUT v1/morning-brief` `{"enabled": 체크, "time": 고른 값}` → 응답으로 다시 그린다. 실패하면 `#brief-notice`에 `messageFor(code)`, 입력값은 그대로 둔다(POL-28과 같은 방식).
- 앱 밖 알림이 `on`이 아니고 브리핑을 켠 상태로 저장하면 `#brief-state` 뒤에 `앱 밖 알림을 켜면 브라우저 알림으로도 받아요.`를 붙인다(`unavailable`·`unsupported`면 붙이지 않음).
- 11b 실제(Review 정리 PR 11b R-2, 동작 그대로 적음):
  - 안내는 이 사용자가 이 화면에서 **저장한 뒤**에만, 서버 값이 켜짐이고 앱 밖 알림 상태가 `off`일 때만 상태 글자 뒤에 한 칸 띄고 붙인다(`loading`·`on`·`unavailable`·`unsupported`면 안 붙임). 저장 뒤 앱 밖 알림을 켜면 바로 빠지고 끄면 다시 붙는다. 다시 열거나 사용자를 바꾸면 저장 전이라 붙이지 않는다.
  - 첫 `GET v1/morning-brief` 응답 전에는 입력이 기본값(꺼짐, `08:00`)이고 막지 않으며 `#brief-state`는 비운다. 이 GET이 실패하면 `#brief-notice`에 `messageFor(code)`(401은 사용자 ID 대화 상자), 상태 글자는 비운 채(서버 값이 없으므로).
  - 저장 중에는 체크 상자·시각과 함께 `#brief-save`도 막는다(두 번 저장 방지). 저장을 보낼 때 읽기 순번(8.10 (가))을 올려 앞서 보낸 GET의 늦은 응답을 버린다. 그래서 첫 GET 응답 전에 저장했다가 실패하면 상태 글자는 비운 채로 남는다(입력값은 그대로, 다시 저장하거나 다시 열면 채워짐, 기록만 R-4).

### 8.7 문구 (`messages.js` `NOTIFY_TEXTS`, 11a·11b)

8.1~8.6의 고정 글자(제목 `알림 받기`, `앱 밖 알림`, `아침 브리핑`, `켜기`, `끄기`, `저장`, `아침 브리핑 받기`, `시각`, 상태 글자, 안내 문구)는 모두 `NOTIFY_TEXTS` 한곳에 둔다. 화면 테스트와 `tests/api/test_web_static.py`의 새 대조 테스트가 이 spec 문장과 같은지 본다.

### 8.8 이용 안내 (`GUIDE_SECTIONS`, 11b, POL-40, W-19)

- "AI가 하는 일"에 더함: `아침 브리핑을 켜면 정한 시각에 오늘 할 일을 대화로 알려 줘요. 할 일 정리는 AI가 아니라 정해진 규칙으로 해요.`
- "저장하는 데이터"에 더함: `앱 밖 알림을 켜면 그 브라우저의 알림 주소를 저장하고, 끄면 지워요. 브라우저는 5개까지예요.`
- 숫자 5는 `PUSH_MAX_PER_USER`와 같다. `tests/unit/test_guide_numbers.py`에 대조 한 줄을 더한다.

### 8.9 상태를 바꾸는 동작 → 다시 읽는 목록 (I-30)

| 동작 | 다시 읽는 것 |
| --- | --- |
| 앱 밖 알림 켜기 성공 / 409 | `GET v1/push` |
| 앱 밖 알림 끄기 (204·404) | `GET v1/push` |
| 아침 브리핑 저장 | 없음(응답이 저장된 값) |
| 사용자 바꾸기 | `GET v1/push`, `GET v1/morning-brief` (기존 다시 읽기에 더함) |
| 서비스 워커 메시지(알림 누름) | 대화 목록, 그 대화의 메시지 목록 |
| 아침 브리핑 메시지가 대화에 남음 | 따로 없음. 기존 폴링(`GET v1/reminders`)은 브리핑을 모르므로, 열린 대화에는 다음 대화 다시 읽기(보내기 뒤, 대화 고르기) 때 보인다(W-15). POL-54의 30초 표시는 리마인더만 대상이다 |

### 8.10 경합 꼴과 기대 동작 (I-30)

| 꼴 | 해당 | 기대 동작 |
| --- | --- | --- |
| (가) 같은 목록 요청 둘의 응답 역순 | `GET v1/push`(켜기 뒤 + 사용자 바꾸기 뒤), `GET v1/morning-brief` | 요청 순번(`pushSeq`, `briefSeq`)을 두고 마지막에 보낸 요청의 응답만 그린다. `state.generation`이 바뀐 응답은 버린다 |
| (나) 먼저 붙인 항목을 늦은 전체 목록이 덮음 | 해당 없음(이 칸은 목록이 아니라 상태 하나) | — |
| (다) 편집 중 갱신 | 시간 선택을 바꾸는 중에 늦은 `GET v1/morning-brief` 응답이 옴 | 건드렸는지는 입력마다 따로 둔다(`brief.dirty.enabled`·`brief.dirty.time`). GET 응답은 사용자가 건드린 입력은 덮지 않고, 건드리지 않은 입력은 서버 값으로 채운다. `#brief-state`는 늘 서버 값으로 그린다. 저장 성공 뒤 둘 다 거짓(응답이 두 입력을 정함). 한 깃발로 두 입력을 함께 보면 첫 GET 전에 시각만 바꾸고 저장할 때 건드리지 않은 체크 상자의 기본값(꺼짐)이 저장돼 서버의 켜짐이 꺼짐으로 바뀐다(QA 11b 남은 위험 1, Review 정리 PR 11b R-1) |
| (라) 대화·사용자 전환 직후 | 켜기 흐름(권한·구독은 브라우저 일이라 몇 초 걸림) 도중 사용자 바꾸기 | 각 `await` 뒤 `state.generation`을 비교해 바뀌었으면 POST하지 않고 끝낸다. POST 뒤에 바뀌었으면 결과를 그리지 않고 로컬 기록도 쓰지 않는다(서버 등록은 이전 사용자에게 남음, 끄기는 그 사용자로 다시 들어와서) |

### 8.11 KAN-55 후속 2건 (KAN-55 spec에서 정의, PR 11에서 구현 — 이 spec의 11b)

| 후속 | AC | 무엇 (요약만, 자세한 동작·테스트는 KAN-55 spec) | 파일 |
| --- | --- | --- | --- |
| R-7: 대화를 고른 직후 빈 `knownIds` | `AC26-7` | 메시지 목록 첫 응답 전에 보낸 메시지가 끊겨 확인 읽기가 돌 때 그 대화의 예전 같은 문장을 이번 답으로 잘못 보지 않게 한다(KAN-48 리뷰 R-7) | `view-chat.js` |
| 본 알림 모음 정리 | `AC26-8` | `view-reminders.js`의 `rem.seen`이 끝없이 늘지 않게 더 다시 오지 않을 오래된 것을 지우고, 같은 알림을 새것으로 다시 세지 않는다(KAN-48 6b-2 리뷰 R-2) | `view-reminders.js`, `format.js`(`pruneSeen`, KAN-55 spec 6.2) |

이 spec은 두 건의 크기만 17장 11b에 세고, 설계·테스트·AC 매핑은 KAN-55 spec을 따른다. 두 spec이 다르면 KAN-55를 따른다(G2 위임 검토).

### 8.12 휴대폰 브라우저 (Q-43, 확인 필요, 막지 않음)

| 환경 | 이 spec의 기대 | 상태 |
| --- | --- | --- |
| 데스크톱 크롬·엣지·파이어폭스, 맥 사파리 16 이상 | 켜고 받음 | 비기능 기준(최신 데스크톱 크롬·사파리) |
| 안드로이드 크롬·삼성 인터넷·파이어폭스 | 브라우저 탭에서 켜고 받음(홈 화면 추가 불필요)로 알고 있음 | **확인 필요** |
| 아이폰·아이패드(iOS·iPadOS 16.4 이상) | 홈 화면에 추가한 웹 앱에서만 웹 푸시가 되고, 그러려면 웹 앱 매니페스트(`display: standalone`)가 필요할 수 있음. 이번에는 매니페스트를 더하지 않으므로 사파리 탭에서는 `PushManager`가 없어 `unsupported` 안내가 보인다 | **확인 필요**. 매니페스트는 다음 스프린트 후보(19.2 제안) |

`AC24-*` 화면 테스트는 데스크톱 크로뮴(CI)에서만 돈다. 휴대폰 확인은 사람이 배포 주소(HTTPS, SQ-4)에서 한다.

## 9. 저장소

### 9.1 테이블

`push_subscriptions` (7a):

| 칼럼 | 형 | 비고 |
| --- | --- | --- |
| `id` | `String(36)` PK | |
| `user_id` | `String(64)` NOT NULL | |
| `endpoint` | `String(2048)` NOT NULL | 유일 인덱스 `ux_push_endpoint`(PostgreSQL btree 한도 약 2,700바이트 안) |
| `p256dh` | `String(100)` NOT NULL | |
| `auth` | `String(40)` NOT NULL | |
| `created_at` | `DateTime` NOT NULL | UTC(`UtcDateTime`) |

인덱스 `ix_push_user_created` (`user_id`, `created_at`). 대화·사용자 FK 없음(기존 규칙).

`morning_brief_settings` (8a):

| 칼럼 | 형 | 비고 |
| --- | --- | --- |
| `user_id` | `String(64)` PK | |
| `enabled` | `Boolean` NOT NULL | 기본 `false` |
| `minute` | `Integer` NOT NULL | 기본 480 |
| `last_date` | `Date` NULL | 한국 날짜 |
| `last_result` | `String(10)` NULL | `SENT`·`EMPTY`·`LATE`·`SET_AFTER` |
| `updated_at` | `DateTime` NOT NULL | UTC |

인덱스 `ix_morning_brief_due` (`enabled`, `minute`).

### 9.2 마이그레이션 (DS-5, I-37, SQ-1)

- 파일 둘: `00NN_push_subscriptions.py`(7a), `00NN_morning_brief_settings.py`(8a). `NN`과 `down_revision`은 **PR을 올릴 때 main의 마지막 revision + 1**이다. 계획서 순서(PR 3 → 7a → 8a → 9)대로면 KAN-55 PR 3의 인덱스 마이그레이션이 `0008`이고 이 트랙은 `0009_push_subscriptions`, `0010_morning_brief_settings`. revision id는 파일 이름에서 `.py`를 뺀 것(기존 규칙). 실제(리드 ①, SQ-1): `0010_push_subscriptions`(7a, down `0009_todo_user_reminder_index`), `0012_morning_brief_settings`(8a, down `0011_call_lines`, 0011은 KAN-56 10a). KAN-56 10b가 0013 (Review 정리 R-3).
- 새 테이블만 만들고 기존 행을 바꾸지 않는다. `downgrade`는 인덱스와 테이블을 지운다.
- `tests/unit/test_migrations.py`의 `HEAD`를 새 마지막으로(15.1), 새 테이블이 ORM과 같은지(`_diff == []`) 그대로 본다.

### 9.3 저장소 메서드 (예시)

| 포트 (`uow.` 칸) | 메서드 | 동작 |
| --- | --- | --- |
| `PushSubscriptionRepository` (`uow.push_subscriptions`) | `by_endpoint(endpoint) -> PushSubscription \| None` | 모든 사용자에서 |
| | `list(user_id) -> list[PushSubscription]` | `created_at`, `id` 오름차순 |
| | `lock_user(user_id) -> None` | PostgreSQL: `SELECT id FROM push_subscriptions WHERE user_id = :u FOR UPDATE`. SQLite: 아무것도 안 함(쓰기 트랜잭션이 이미 `BEGIN IMMEDIATE`) |
| | `add(sub)`, `update_keys(id, p256dh, auth)` | |
| | `delete(id, user_id) -> bool` | 바뀐 행 1이면 `True` |
| | `delete_ids(ids) -> int` | 만료 등록 지우기(5.2) |
| | `trim(user_id, keep) -> int` | 새것부터 `keep`개를 남기고 나머지를 지움 |
| `MorningBriefRepository` (`uow.morning_briefs`) | `get(user_id, lock=False) -> MorningBrief \| None` | `lock`이면 PostgreSQL `SELECT … FOR UPDATE`(6.4-1). SQLite는 같은 읽기 |
| | `save_settings(user_id, enabled, minute, at)` | 방언별 `insert(...).on_conflict_do_update(index_elements=["user_id"], set_={enabled, minute, updated_at})`(`sqlalchemy.dialects.postgresql`·`sqlite`). `last_*`는 넣을 때만 `NULL` |
| | `candidates(today, now_minute, limit) -> list[BriefCandidate(user_id, minute)]` | 6.1 ① |
| | `claim(user_id, today, minute, result) -> bool` | 6.1 조건부 갱신 |

`PushService.register`(쓰기 트랜잭션 하나): ① `existing = by_endpoint(endpoint)`: 같은 사용자면 `update_keys` 뒤 커밋, `(existing, created=False)`. 다른 사용자면 `delete(existing.id, existing.user_id)`. ② `lock_user(user)` ③ `add(새 등록)` ④ `trim(user, 5)` ⑤ 커밋. 커밋에서 `endpoint` 유일 위반(`IntegrityError`, 동시에 같은 주소)이면 롤백하고 처음부터 **한 번** 다시 한다(그때는 ①이 찾는다). 두 번째도 실패하면 500.

### 9.4 경합 (I-43)

"PostgreSQL에서 확인"의 `pg` 마커와 CI 작업은 KAN-55 PR 1이 만든다(지금 `.github/workflows/ci.yml`에 PostgreSQL 작업 없음, I-17 확인). 마커 이름이 달라지면 KAN-55를 따른다.

| 경합 | 기대 동작 | 근거 | PostgreSQL에서 확인 |
| --- | --- | --- | --- |
| 브리핑 확인 둘이 같은 사용자를 동시에 잡음 | 메시지 1개, `last_result = SENT` | 6.1 조건부 갱신 | `tests/acceptance/test_ac25_concurrency.py::test_ac25_2_two_runs_send_once`를 `pg` 마커로도(KAN-55 PR 1 뒤 CI `pg` 작업) |
| 브리핑 확인과 설정 저장(끄기·시각 바꿈)이 겹침 | 저장이 먼저면 조건(`enabled`, `minute`)이 틀려 0행, 건너뜀. 확인이 먼저면 그날은 보냄, 저장은 `last_*`를 덮지 않음 | 6.1, 6.4-2 | `tests/api/test_morning_brief_api.py::test_put_does_not_overwrite_claimed_day`(파일 SQLite + `pg`) |
| 처음 저장 둘이 동시에(줄 없음) | `ON CONFLICT DO UPDATE`라 한 줄, 나중 값 | 9.3 | 같은 파일 `test_first_put_twice_concurrently`(`pg`) |
| 브리핑 확인과 사용자의 메시지 전송 | 전송 표시가 있으면 미룸, 다음 확인에서 | 6.1-4 | SQLite로 충분(조건 읽기만). `pg` 없음 |
| 브리핑·리마인더 메시지 순번이 다른 파드의 메시지와 충돌 | 그 트랜잭션 롤백 뒤 한 번 다시 | 6.1 | 브리핑: `tests/acceptance/test_ac25_concurrency.py::test_ac25_1_brief_seq_conflict_retries_once_pg`(`pg`, `tests.pg.hold_message_insert`로 다른 세션이 다음 순번을 쥔 채 커밋·되돌림 두 꼴, PR 8b QA). 단위 `tests/unit/test_morning_brief_run.py::test_seq_conflict_is_retried_once`(`SeqConflictError` 주입). 리마인더: 단위 테스트로만(기존) |
| 같은 사용자가 6번째를 동시에 둘 등록(이미 4개 이상) | `lock_user`로 차례가 되어 5개 | 9.3 | `tests/api/test_push_api.py::test_concurrent_registration_keeps_five`(`pg`, 스레드 둘 + `Barrier`). 0개에서 동시에 6개 이상만 5를 넘을 수 있다(W-24) |
| 같은 주소를 동시에 둘 등록(두 탭) | 하나는 201, 하나는 유일 위반 뒤 다시 해서 200 같은 id | 9.3 | 같은 파일 `test_same_endpoint_twice_concurrently`(`pg`) |
| 푸시 보내기와 끄기가 겹침 | 읽은 뒤 지워진 등록으로 한 번 더 갈 수 있음(W-9 아님, 받아들임). 만료 지우기와 끄기는 둘 다 지우기라 0행이어도 괜찮음 | 5.2 | 해당 없음(외부 호출) |
| 리마인더 확인 둘 | 기존(KAN-47 6.6). 푸시는 잡은 쪽만 보냄 | 5.4 | 기존 `test_ac21_concurrency.py` + `FakePush`의 `sent` 수 1 확인을 더함 |

## 10. 시계·시간대

- 모든 "지금"은 주입 시계(`Clock.now()`, UTC). 한국 날짜·분은 `time_utils.KST`로 바꾼다. 새 도우미(예시) `kst_minute(now) -> int`, `kst_at(day, minute) -> datetime(UTC)`를 `time_utils.py`에 둔다.
- 테스트의 시각(`FixedClock` 기본 2026-12-12 12:00 KST):
  - 브리핑 전날 설정: `clock.set(datetime(2026, 12, 12, 20, 0, tzinfo=UTC))`(12-13 05:00 KST)에서 `PUT`.
  - 08:00 지남: `clock.set(datetime(2026, 12, 12, 23, 0, 5, tzinfo=UTC))`(12-13 08:00:05 KST).
  - 07:30: `datetime(2026, 12, 12, 22, 30, 5, tzinfo=UTC)`.
  - 10:30·11:30(08:00 기준 2시간 30분·3시간 30분): `datetime(2026, 12, 13, 1, 30, …)`, `datetime(2026, 12, 13, 2, 30, …)`. 정확히 3시간: `datetime(2026, 12, 13, 2, 0, 0, tzinfo=UTC)`.
  - 다음 날 08:00: `datetime(2026, 12, 13, 23, 0, 5, tzinfo=UTC)`.
- VAPID `exp`는 실제 벽시계(`time.time`, 주입 가능)를 쓴다. 푸시 서비스가 실제 시각으로 검사하기 때문이다.

## 11. 환경 변수

| 변수 | 기본값 | 필수 | 비고 |
| --- | --- | --- | --- |
| `WEB_PUSH_VAPID_PUBLIC_KEY` | 없음 | 푸시를 켤 때 | base64url 65바이트. 공개해도 되지만 비밀 키와 짝이라 함께 비밀값으로 둔다 |
| `WEB_PUSH_VAPID_PRIVATE_KEY` | 없음 | 푸시를 켤 때 | **비밀값.** `Field(repr=False)`, 설정 오류 문장에 값 없음(기존 `hide_input_in_errors`) |
| `WEB_PUSH_SUBJECT` | 없음 | 푸시를 켤 때 | `mailto:…` 또는 `https://…`. 연락처라 기본값을 두지 않는다 |
| `WEB_PUSH_TIMEOUT_SECONDS` | 5 | 아니오 | `gt=0`, `le=30` |

빈 글자는 `None`으로 본다(기존 `_blank_is_none`과 같은 방식). `.env.example`에는 이름과 주석만, 값은 비운다. 테스트는 실행 때 키를 만든다(7.2, 15장). 사용자당 5개, 브리핑 시각 범위·기본·3시간, 푸시 TTL, 시간 예산 30초, 후보 100명은 상수(POL 값이거나 18장에서 고를 값).

## 12. 로그 (POL-17)

브라우저 주소(`endpoint`), 키, 페이로드, 할 일 제목, 브리핑 문장은 어느 수준에서도 남기지 않는다.

| 로그 (로거) | 수준 | 언제 |
| --- | --- | --- |
| `push enabled` / `push disabled reason=not_configured` (`app.push`) | INFO | 시작 |
| `push disabled reason=missing_config missing=<이름,…>` / `reason=invalid_config field=<이름>` | WARNING | 시작 |
| `push run sent=<n> gone=<n> failed=<n> dropped=<n>` | INFO | 하나라도 0이 아닐 때 |
| `push send failed subscription=<id> reason=<http_<상태>\|timeout\|network\|error>` | WARNING | 등록마다 |
| `push subscription removed subscription=<id> reason=gone` | INFO | 만료 지움 |
| `push subscriptions read failed reason=<예외 이름>` | WARNING | 5.2-2a 등록 읽기 실패, 그 사용자 건너뜀(사용자·주소 없음, 7b 리뷰 R-1·PR 8b) |
| `morning brief sent user=<user_id>` (`app.morning_brief`) | INFO | |
| `morning brief skipped user=<user_id> reason=<empty\|late>` | INFO | |
| `morning brief deferred user=<user_id> reason=send_in_progress` | INFO | |
| `morning brief failed user=<user_id> reason=<예외 이름>` | WARNING | |
| `morning brief run sent=<n> empty=<n> late=<n> deferred=<n> skipped=<n> failed=<n>` | INFO | 하나라도 0이 아닐 때(`not_yet` 제외) |
| `background job error runner=<클래스 이름> reason=<예외 이름>` (`app.reminder`) | WARNING | 6.5 |

새 HTTP 경로는 기존 요청 로그 한 줄 그대로(`path`는 라우트 경로 `/v1/push/subscriptions/{subscription_id}` 등). 등록 몸통은 `content_length`로도 남기지 않는다.

## 13. 비기능

| 항목 | 기준 | 확인 |
| --- | --- | --- |
| 새 API 5개 | 기존 기준(서버 처리 p95 200ms) 안 | 성능 테스트를 더하지 않는다(`tests/perf`는 메시지 전송만, I-17) |
| 브리핑 지연 | 정한 시각 뒤 확인 간격(15초) 안에 메시지 | 인수 테스트는 `run_due()` 직접 호출 |
| 푸시 지연 | 메시지 커밋 뒤 같은 확인 안. 한 번에 30초 넘게 걸리면 남은 푸시는 버림 | `tests/unit/test_push_notifier.py`(느린 가짜 + `monotonic` 주입) |
| 확인 작업 부하 | 브리핑: 15초마다 인덱스 질의 1번 + 보낼 사용자마다 쓰기 트랜잭션 1개 | 리뷰 |

## 14. 운영 환경에서 달라지는 것 (I-45)

| 항목 | 가짜·로컬 | 운영 | 기대 동작 | 확인 방법 |
| --- | --- | --- | --- | --- |
| 로그 수준 | INFO | INFO(DEBUG로 올려도) | 주소·키·페이로드는 어떤 수준에도 찍히지 않음. `urllib`·`cryptography`는 스스로 로그를 남기지 않음 | `tests/unit/test_webpush.py::test_no_secret_in_logs`(DEBUG로 보내고 `caplog`에 주소·키 없음) |
| 비용 드는 호출 | 없음(`FakePush`, `transport` 주입) | 푸시 서비스는 무료. 외부 HTTPS 호출 | 기본 테스트는 네트워크를 쓰지 않음 | 테스트가 `transport`를 넘기지 않으면 `WebPushSender`를 만들지 않음(`conftest`가 `FakePush`) |
| 백그라운드 작업과 DB 연결 | 테스트에서 꺼짐 | 파드마다 작업 스레드 하나가 리마인더 → 브리핑 → 푸시 순서로 | 푸시 동안 DB 트랜잭션을 쥐지 않음(5.1) | `test_push_notifier.py::test_no_transaction_held_while_sending`(가짜 포트의 `send` 안에서 다른 쓰기 트랜잭션이 바로 열림) |
| 격리 수준과 경합 | SQLite 직렬 | PostgreSQL READ COMMITTED | 9.4 표 | `pg` 마커(KAN-55 PR 1 뒤) |
| 여러 파드 | 하나 | 둘 이상 가능 | 잡기가 조건부 갱신이라 메시지·푸시는 잡은 파드만 | 9.4 첫 줄 |
| 접근 로그 | 질의 문자열 뺌(기존) | 같음 | `?conversation=`은 화면 주소라 서버 `/`에 오고 접근 로그는 경로만 | 기존 `DropQueryString` |
| HTTPS | 로컬은 `127.0.0.1`(안전한 주소로 봄) | 배포 주소가 HTTP면 서비스 워커·푸시가 안 됨 → 화면 `unsupported` | 배포가 HTTPS여야 함 | **확인 못 함**: `docs/deploy.md`가 `http(s)://`라고만 씀(SQ-4, 사람이 맥북에서) |
| 나가는 길(egress) | 없음 | 파드에서 `*.googleapis.com` 등 443으로 나가야 함 | 막혀 있으면 `push send failed reason=network`만 쌓이고 대화 알림은 그대로 | **확인 못 함**: 클라우드에 AWS 접속 없음(SQ-5) |
| 비밀값 | 테스트가 만든 키 | 배포 비밀값(사람, Q-39) | 없으면 꺼짐, 화면 안내 | `AC24-5` |

## 15. AC → 테스트 매핑

실행 위치: `unit`·`api`·`acceptance`는 로컬·CI, `ui`는 CI만(브라우저). `pg`는 CI `pg` 작업만(KAN-55 PR 1 뒤). 시계는 별도 표시가 없으면 `FixedClock` 기본. 푸시는 `fake_push`(`FakePush`). 등록은 `POST /v1/push/subscriptions`에 `endpoint = "https://fcm.googleapis.com/fcm/send/t-1"` 꼴과 실행 때 만든 브라우저 쪽 키(`tests/push_keys.py`의 `ua_keys()` 예시: 65바이트 공개 키·16바이트 auth를 base64url로)를 쓴다.

| AC | 준비 | 실행 | 기대 | 위치 | 실행 위치 |
| --- | --- | --- | --- | --- | --- |
| `AC24-1` (API) | 등록 없음 | POST 올바른 몸통 / 허용 목록 밖 호스트 / `p256dh` 64바이트 / `auth` 15바이트 / `http://` | 201 `id`, `GET /v1/push`에 1개 / 넷 다 400 `INVALID_REQUEST`, 등록 0개 | `tests/acceptance/test_ac24_push.py` | 로컬 |
| `AC24-1` (화면) | `live_server`, 초기화 스크립트로 `Notification.requestPermission` 부른 수를 세고 `PushManager.prototype.subscribe`·`getSubscription`을 가짜 구독으로 바꿈(`tests/ui/push_helpers.py`), 권한 허용 | 화면 열기 → "알림과 기록" → 수 확인 → `#push-toggle` 누름 | 누르기 전 0번, 뒤 1번. POST 1번, `#push-state[data-state=on]`, 버튼 `끄기`. 거부 각본(`requestPermission`이 `"denied"`)에서는 POST 0번, `#push-notice`에 8.3-3 문구, `off` | `tests/ui/test_ac24_push_screen.py` | CI만 |
| `AC24-2` | alice 등록 둘(e1, e2), 알림 있는 할 일 "보고서 제출" | 시각 지나게 하고 `container.reminders.run_due()` | 대화에 `role=notice` "알림: 보고서 제출" 1개, `fake_push.sent` 2개(e1, e2 각 1), 각 페이로드 칸 집합 `{v, kind, title, body, conversation_id, tag}`, `body == "보고서 제출"`, `title == "AI 비서 알림"`, `conversation_id` = 메시지의 대화, `ttl_s == 3600`. 늦은 알림(+10분)은 `title == "AI 비서 늦은 알림"` | `tests/acceptance/test_ac24_push.py` | 로컬 |
| `AC24-3` | AC24-2 준비 + `fake_push.gone = {e1}` | `run_due()` | 메시지 1개 그대로, 알림 `SENT`, e2만 받음, `GET /v1/push` 등록 1개(e1 지워짐). `fake_push.failing = {e2}`면 e2는 남음 | 같은 파일 | 로컬 |
| `AC24-4` (API) | alice 등록 하나, bob 사용자 | bob DELETE alice id / bob GET / alice DELETE / 알림 보내기 | 404 `PUSH_SUBSCRIPTION_NOT_FOUND` / bob 목록 비어 있음 / 204 / `fake_push.sent` 0개, 메시지는 남음 | 같은 파일 | 로컬 |
| `AC24-4` (화면) | AC24-1 화면 뒤 `on` | `#push-toggle`(`끄기`) | DELETE 1번, 가짜 구독 `unsubscribe` 1번, `off`, `localStorage` `aibo.push` 없음. DELETE를 404로 가로채도 `off` | `tests/ui/test_ac24_push_screen.py` | CI만 |
| `AC24-5` | `create_app(..., push=FakePush(available=False))`(화면은 `live_server`에 같은 것) | GET / POST / 알림 보내기 / 화면 열기 | `available == false`, `public_key is None` / 409 `PUSH_UNAVAILABLE` / 메시지만, `sent` 0개 / `#push-state[data-state=unavailable]`에 8.2 문구, `#push-toggle` 숨김, `requestPermission` 0번 | `test_ac24_push.py`, `test_ac24_push_screen.py` | 로컬 / CI만 |
| `AC24-6` | 등록 5개(사이마다 `clock.advance(seconds=1)`) | 6번째 POST | 201, 목록 5개, 처음 것 없음, 6번째 있음. 6번째 뒤 알림을 보내면 지워진 주소로는 안 감 | `test_ac24_push.py` | 로컬 |
| `AC24-7` | `live_server`, alice 대화 둘(A 오래됨, B 최근) | ① `/?conversation=A`로 열기 ② 서비스 워커에서 `aiboOpenUrl(scope, "A")` ③ 화면이 열린 채 서비스 워커가 `aibo-open-conversation` 메시지를 보냄(`context.service_workers[0].evaluate`로 `clients.matchAll` 뒤 `postMessage`) | ① 대화 A가 열림(`#chat-title`, 메시지 목록), 주소에 질의 없음 ② `<서버>/?conversation=A` ③ 대화 보기로 바뀌고 A가 열림. (Chromium에서 합성 `notificationclick`이 되면 그것으로도, 안 되면 QA 보고서에 이유. 11a 실제: 스크립트 이벤트는 `isTrusted`가 거짓이라 진짜 `waitUntil`이 예외를 낸다. Dev는 리스너가 부르는 `aiboOpenConversation(id)`를 워커 안에서 직접 부르고, QA는 `notification`·`waitUntil`을 붙인 보통 `Event`를 `self.dispatchEvent`로 보내 `push`·`notificationclick` 리스너를 거치게 했다. 실제 OS 알림 누름은 사람 확인, Review 정리 R-2) | `tests/ui/test_ac24_push_screen.py` | CI만 |
| `AC25-1` | 12-13 05:00 KST에 alice `PUT {"enabled": true}`, 대화 둘, 할 일: 기한 12-12 "세금 신고", 12-13 "보고서"·"회의 준비", 없음 2개, `DONE` 1개 | 12-13 08:00:05로 `container.morning_briefs.run_due()` | 가장 최근 대화에 notice 1개, 내용이 6.3 예와 같음, 같은 시각 `GET /v1/todos/briefing`의 개수·제목과 같음, `fake_llm.calls` 수 그대로, 오늘 `role=user` 수 그대로, `last_result == "SENT"`. 대화가 없는 사용자는 "새 대화"가 생기고 거기 남음 | `tests/acceptance/test_ac25_morning_brief.py` | 로컬 |
| `AC25-2` | AC25-1 준비 | `run_due()` 2번 / 다음 날 08:00:05 다시 | 메시지 1개 / 2개 | 같은 파일 | 로컬 |
| `AC25-2` (동시) | 파일 SQLite, AC25-1 준비 | `MorningBriefService` 둘(같은 팩토리)을 스레드 둘이 `Barrier` 뒤 `run_due()` | 메시지 1개, 결과 합 `sent == 1` | `tests/acceptance/test_ac25_concurrency.py` | 로컬 (+ `pg`: CI만) |
| `AC25-3` | 켠 사용자, `OPEN` 0개(`DONE`만) | 08:00:05 `run_due()` → 09:00에 할 일 추가 → `run_due()` | 메시지 0개, `last_result == "EMPTY"`, 두 번째도 0개(W-11) | `test_ac25_morning_brief.py` | 로컬 |
| `AC25-4` | 줄 없는 사용자 / `PUT {"enabled": false}` 사용자, 둘 다 `OPEN` 할 일 | 08:00:05 `run_due()` | 메시지 0개. `GET`은 `{"enabled": false, "time": "08:00"}` | 같은 파일 | 로컬 |
| `AC25-5` | 12-13 06:00에 `PUT {"enabled": true, "time": "07:30"}`, bob 사용자 | 07:29:59 `run_due()` / 07:30:05 `run_due()` / bob GET·PUT | 0개 / 1개 / bob은 기본값, bob PUT 뒤 alice GET은 `07:30` 그대로. 잘못된 시각(`"11:30"`, `"08:15"`) PUT은 400 | 같은 파일, `tests/api/test_morning_brief_api.py` | 로컬 |
| `AC25-5` (화면) | `live_server` | "알림과 기록" → 체크, `07:30` 고름 → 저장 | PUT 몸통 `{"enabled": true, "time": "07:30"}`, `#brief-state`에 `매일 07:30에…`. 다시 열면 같은 값 | `tests/ui/test_ac25_brief_settings.py` | CI만 |
| `AC25-6` | 12-13 05:00에 켬(08:00) | 시계를 10:30으로 `run_due()` / 다른 테스트에서 11:30으로 `run_due()` 뒤 다음 날 08:00:05 `run_due()` / 정확히 11:00:00 | 1개 / 0개(`LATE`) 뒤 1개 / 1개(W-13) | `test_ac25_morning_brief.py` | 로컬 |
| `AC25-6` (시작) | 파일 SQLite, `Settings(..., reminder_check_interval_seconds=3600)`, 켠 사용자와 할 일, 시계 10:30 | `with TestClient(app):`(lifespan) | 2초 안에 브리핑 메시지 1개 | `tests/api/test_morning_brief_startup.py` | 로컬 |
| `AC25-7` | AC25-1 준비 + alice 등록 둘 | `run_due()` | `fake_push.sent` 2개, `kind == "brief"`, `body == "오늘 할 일 5개: 기한 지남 1, 오늘 마감 2, 남은 일 2"`, 어느 페이로드 글자에도 할 일 제목 없음, `ttl_s == 10800` | `test_ac25_morning_brief.py` | 로컬 |

Dev 필수 단위 테스트:

- `push_rules`: 3.2 표 전 행(허용 하위 이름 `wns2-par02p.notify.windows.com` 됨, `evil-fcm.googleapis.com.example` 안 됨, 포트 8443 안 됨, `=` 붙은 base64url 됨).
- `webpush`: RFC 8291 부록 A 시험 벡터와 같은 바이트, 왕복(테스트가 브라우저 쪽 키로 풀어 페이로드가 같음), VAPID JWT 서명을 공개 키로 검증·`aud`·`exp` 범위, 응답 상태 대응 표(201, 404, 410, 403, 429, 500, 시간 초과, `URLError`), 리다이렉트 응답(301·307)을 따르지 않음(`FAILED`), 키 검사 표(7.4 첫 표 네 줄), 로그에 주소·키 없음.
- `push_notifier`: 5.2(사용자 여럿, `GONE` 지움, 예산 넘음 `dropped`, `available` 거짓이면 DB도 안 읽음, 트랜잭션 쥐지 않음).
- `morning_brief_service`: 6.2 경계(3시간 정각, 3시간 1초), 6.4 표시 규칙(새로 켬·시각 바꿈·그대로 다시 저장·이미 보낸 날), `SeqConflictError` 한 번 다시.
- `notices.morning_brief`: 0개 묶음, 제목 11개(외 1개), 5.3 푸시 글.
- `reminder_job`: `*more`가 차례로 불림, 한쪽 예외가 다른 쪽을 막지 않음, 로그 두 꼴.
- 마이그레이션: 빈 DB → head, 직전 head DB → 새 head, 왕복, `_diff == []`.
- `scripts/make_vapid_keys.py`: 출력 두 줄, 짝이 맞는 키, 파일을 쓰지 않음(`tests/unit/test_make_vapid_keys.py`).

### 15.1 기존 테스트 영향 (I-28)

| 테스트 | 바뀜 | 내용 |
| --- | --- | --- |
| `tests/unit/test_migrations.py` `HEAD` | 기대 바뀜 (7a, 8a) | 새 마지막 revision |
| `tests/unit/test_migrations.py::test_db_made_by_create_all_is_stamped_then_upgraded` | 그대로 (7a, 8a) | 이 테스트의 `create_all`은 예전 세 테이블(`conversations`, `messages`, `todos`)만 만들어 새 테이블과 무관(7a·8a 코드 확인, Review 정리 R-3) |
| `tests/acceptance/test_qa_ac24_push_storage.py` `HEAD`·`LATER_TABLES`, `tests/acceptance/test_qa_ac26_6_reminder_overview_query.py` `HEAD` | 기대 바뀜 (8a) | 이 spec보다 늦게 생긴 QA 테스트. `HEAD`를 새 마지막으로, 0009로 내릴 때 함께 지워지는 `LATER_TABLES`에 `morning_brief_settings` (Review 정리 R-3) |
| `tests/conftest.py` `app` 픽스처, `tests/ui/conftest.py` `live_server` | 준비만 바뀜 (7a) | `push=FakePush()`를 넘김. 등록이 없으면 동작 같음 |
| `tests/unit/test_reminder_service.py`, `tests/acceptance/test_ac21_*.py` | 그대로 | `ReminderService(factory, clock)`는 `notifier` 없이 그대로, `RunResult` 그대로 |
| `tests/unit/test_reminder_job.py` | 그대로 | `ReminderJob(service, interval_s=…)` 그대로, 로그 `reminder job error reason=RuntimeError` 그대로 |
| `tests/unit/test_time_and_prompt.py::test_system_prompt_has_briefing_rules`, `tests/acceptance/test_ac10_briefing.py` AC10-5 | 그대로 (8b) | "물을 때만" 문장을 지우지 않음. 6.6 줄을 더하기만 |
| `tests/unit/test_time_and_prompt.py::test_system_prompt_has_reminder_rules_after_delete_rule` | 기대 바뀜 (8b) | 알림 줄들 바로 뒤에 `- 도구 결과에 error가…`를 기대했다. 6.6 줄이 그 사이에 들어가 알림 줄들 → 6.6 줄 → `- 도구 결과에 error가…`가 이어짐을 본다(검사 범위는 그대로, Review 정리 PR 8b) |
| `tests/unit/test_architecture.py` `FORBIDDEN` | 기대 바뀜 (7a) | `"cryptography"` 추가 |
| `tests/api/test_web_static.py::test_screen_texts_match_policy_table` | 그대로 | 새 코드 두 줄이 `(`로 시작(4.5) |
| `tests/api/test_web_static.py` `SPEC_STATIC_FILES` | 기대 바뀜 (11a) | `sw.js`, `view-notify.js` 추가 |
| `tests/acceptance/test_qa_kan48_6b2_static.py::test_ac20_4_static_files_equal_spec_2_1_table_after_6b`, `tests/acceptance/test_qa_ac20_5b_design_tokens.py::test_ac20_4_static_files_follow_spec_2_1_table` | 기대 바뀜 (11a) | KAN-48 spec 2.1 표 밖 파일을 막는 QA 테스트. 이 spec 2장의 `adapters/inbound/web/static/<이름>  새:` 줄도 읽어 허용한다(KAN-48 표 파일이 모두 있어야 하는 검사는 그대로). 읽은 결과는 `test_later_spec_new_files_are_read`가 `{sw.js, view-notify.js}`로 못 박는다. 뒤 spec이 `static/`에 새 파일을 더하면 같은 함수에 그 spec을 더한다 (Review 정리 R-2) |
| `tests/api/test_web_static.py::test_security_header_constant_matches_spec` | 그대로 | CSP 그대로(`worker-src`가 없으면 `script-src 'self'`를 따름) |
| `tests/api/test_web_static.py::test_index_has_reminder_section_before_activity` | 그대로 | 새 칸은 알림 칸 앞 |
| `tests/unit/test_web_module_wiring.py` | 그대로(검사가 새 모듈도 봄) | `view-notify.js`가 다른 보기 파일을 가져오지 않음, 새 `hooks` 이름은 `state.js`에 |
| `tests/unit/test_guide_numbers.py` | 기대 바뀜 (11b) | 5 대조 추가 |
| `tests/ui/test_ac21_reminder_screen.py`, `test_ac20_*` 등 "알림과 기록" 보기 테스트 | 그대로 | 선택자는 id로 찾음. 칸이 하나 위에 생겨 스크롤 위치만 달라짐(위치를 보는 테스트가 있으면 준비만 바뀜) |
| `tests/ui/test_ac20_design.py::test_ac20_5_keyboard_only` | 준비만 바뀜 (11b) | "알림과 기록" 탭에서 다가오는 알림 "끄기"까지 Tab 한도 3 → 6. 알림 칸 앞에 브리핑 묶음(받기·시각·저장, 8.1)이 생겨 Tab 정지점이 셋 늘었다. 목표에 키보드로 닿아 Enter로 끄는 검사는 그대로(Review 정리 PR 11b R-2) |
| `tests/allure_support.py` `JIRA_KEYS` | 기대 바뀜 (7a) | `"AC24": "KAN-54"`, `"AC25": "KAN-54"`(없으면 규칙 ②가 KAN-24·KAN-25로 잘못 잇는다). **기존 테스트와 이름이 겹친다**: `tests/acceptance/test_ac24_perf_measurement.py`의 `test_ac24_4_…`·`test_ac24_5_…`(KAN-24)와 `tests/ui/test_kan25_polish.py`의 `test_ac25_1_…`~`test_ac25_8_…`(KAN-25). story(`AC24-4`, `AC25-1` 등)가 새 테스트와 같아 `STORY_JIRA_KEYS`로는 가를 수 없으므로, 파일 경로 예외 표 `PATH_JIRA_KEYS = {"tests/acceptance/test_ac24_perf_measurement.py": "KAN-24", "tests/ui/test_kan25_polish.py": "KAN-25"}`를 두고 `labels_for`가 `jira_key`보다 먼저 본다(예시, G2 검토로 더함) |
| `tests/unit/test_allure_labels.py` | 기대 바뀜 (7a) | `test_ac33_2_…` 표의 `("test_ac25_3_x", … "KAN-25")`·`("test_ac24_5", … "KAN-24")`는 경로가 `tests/x.py`라 `KAN-54`로 바뀐다. 경로 예외 두 줄(`labels_for("tests/ui/test_kan25_polish.py", "test_ac25_3_x")` → `KAN-25`, 성능 파일 → `KAN-24`)을 더한다. `test_ac33_4_…`(성능 파일을 실제로 돌림)는 경로 예외로 `KAN-24` 그대로 |

### 15.2 `CLAUDE.md` 가짜 어댑터 표에 넣을 줄 (리드가 merge 때, 예시)

- 푸시 (KAN-54 7a·7b): `from app.adapters.outbound.push.fake import FakePush`. 픽스처 `fake_push`, 화면 `live_server.fake_push`. 등록은 `POST /v1/push/subscriptions`(주소는 허용 목록 호스트, 키는 `tests/push_keys.ua_keys()`). 보낸 것 `fake_push.sent`·`payloads()`, 만료 `fake_push.gone = {endpoint}`, 실패 `failing`, 키 없음 `create_app(..., push=FakePush(available=False))`.
- 아침 브리핑 (KAN-54 8a·8b): `PUT /v1/morning-brief {"enabled": true}`를 그날 시각 **전에**(지나서 켜면 다음 날부터, W-10) → `clock.set(...)` → `container.morning_briefs.run_due()`. 결과 `BriefRunResult`. 상태는 `uow.morning_briefs.get("alice").last_result`.

## 16. 실행 명령

```bash
uv sync                                        # cryptography 포함
uv run pytest                                  # 기본(ui·perf·live 제외)
uv run pytest -m ui tests/ui/test_ac24_push_screen.py tests/ui/test_ac25_brief_settings.py  # 브라우저(CI와 같음)
uv run python scripts/make_vapid_keys.py       # 사람: 키 한 쌍(표준 출력만)
```

로컬에서 실제 푸시를 보려면 `.env`에 `WEB_PUSH_*` 셋을 넣고 `uv run uvicorn app.main:app`, `http://127.0.0.1:8000/`에서 켠다(로컬 주소는 안전한 주소로 본다). 크롬은 FCM, 파이어폭스는 모질라 푸시 서비스로 나간다.

## 17. Dev 작업 순서와 PR 분할 계획

계획서의 PR 7(어림 300~350), PR 8(약 300), PR 11(300~350)은 층별로 세면 각각 약 720·450·450줄이라 D-9(400줄)에 따라 둘씩 나눈다. 모두 중간 PR(D-4)이다. 마지막 화면 PR은 KAN-56의 PR 12다(D-10).

| 층 | 7a 푸시 등록 | 7b 푸시 보내기 | 8a 브리핑 설정 | 8b 브리핑 보내기 | 11a 앱 밖 알림 화면 | 11b 브리핑 화면·후속 |
| --- | --- | --- | --- | --- | --- | --- |
| 도메인 (`models`, `errors`) | 10 + 14 = 24 | 0 | 25 | 0 | 0 | 0 |
| 포트 (`ports`) | 40 | 25 | 25 | 0 | 0 | 0 |
| 서비스 | `push_rules` 40 + `push_service` 70 = 110 | `push_notifier` 65 + `reminder_service` 25 + `notices` 12 = 102 | `morning_brief_service`(설정) 50 + `time_utils` 10 = 60 | `morning_brief_service`(run_due) 115 + `notices` 30 + `reminder_service` 4 + `system_prompt` 2 = 151 | 0 | 0 |
| 어댑터 (`push/`) | `disabled` 12 + `fake` 25 = 37 | `fake` 25 + `webpush` 140 = 165 | 0 | 0 | 0 | 0 |
| 저장소·마이그레이션 (`orm`, `repositories`, `00NN`) | 15 + 65 + 30 = 110 | 0 | 15 + 65 + 30 = 110 | 0 | 0 | 0 |
| 라우터·스키마 | 30 + 35 = 65 | 0 | 25 + 20 = 45 | 0 | 0 | 0 |
| 조립 (`config`, `container`, `main`, `jobs`) | 0 + 8 + 4 = 12 | 15 + 25 + 0 = 40 | 0 + 6 + 0 = 6 | 0 + 4 + 3 + 15 = 22 | 0 | 0 |
| 화면 | 0 | 0 | 0 | 0 | `sw.js` 55 + `view-notify`(푸시) 130 + `index` 12 + `messages` 20 + `api` 12 + `dom` 6 + `app` 30 + `styles` 20 = 285 | `view-notify`(브리핑) 75 + `index` 14 + `messages` 20 + `api` 8 + `dom` 6 + `app` 6 + `styles` 10 + `view-chat` 12 + `view-reminders` 18 + `format` 12 = 181 |
| **합계 (테스트 제외)** | **약 398** | **약 332** | **약 246** | **약 173** | **약 285** | **약 181** |

`scripts/make_vapid_keys.py`(약 25줄), `pyproject.toml`, `.env.example`, 정책서 8장 두 줄은 `app/` 밖이라 세지 않는다.

**한 번 더 나눌 자리 (I-41, 320줄 넘는 PR):**

- 7a(약 398): 커밋 경계 "저장소·서비스" | "API". 넘으면 **7a-1** `agent/dev-KAN-54-1a`(도메인·포트·`push_rules`·`push_service`·저장소·마이그레이션·어댑터, 약 320) → **7a-2** `agent/dev-KAN-54-1b`(라우터·스키마·에러·조립, 약 80).
- 7b(약 332): 커밋 경계 "보내기(가짜)" | "실제 어댑터". 넘으면 **7b-1**(`push_notifier`·리마인더 연결·`FakePush` 보내기·`notices`, 약 130) → **7b-2**(`webpush`·설정·`build_push`·키 스크립트, 약 200).

| 순서 | PR (브랜치) | 담는 것 | AC | 먼저 merge될 것 | Gate |
| --- | --- | --- | --- | --- | --- |
| 1 | 7a `agent/dev-KAN-54-1` | 3.1·3.2, 4.1~4.3·4.5, 7.1(있음 여부)·7.2(있음 여부)·7.3, 9.1·9.2·9.3 푸시, `cryptography` 추가, 정책서 8장 두 줄, `JIRA_KEYS`, 15.1 해당 줄 | `AC24-1`(API), `AC24-4`(API), `AC24-5`(API: GET·POST), `AC24-6` | KAN-55 PR 3(같은 `reminder_service.py`·마이그레이션 번호) | 중간, D-4 |
| 2 | 7b `agent/dev-KAN-54-2` | 5장, 7.1~7.2 보내기, 7.4~7.6, 11장, `.env.example` | `AC24-2`, `AC24-3`, `AC24-4`(보내지 않음), `AC24-5`(메시지만) | 7a | 중간, D-4 |
| 3 | 8a `agent/dev-KAN-54-3` | 3.3·3.4, 4.4, 6.4, 9 브리핑 테이블·메서드 | `AC25-4`(GET), `AC25-5`(API) | 7a(마이그레이션 차례). 7b와는 파일이 거의 안 겹치지만 차례대로 | 중간, D-4 |
| 4 | 8b `agent/dev-KAN-54-4` | 6.1~6.3·6.5·6.6, 브리핑 푸시 | `AC25-1`, `AC25-2`, `AC25-3`, `AC25-4`, `AC25-5`(보냄), `AC25-6`, `AC25-7` | 7b, 8a | 중간, D-4 |
| 5 | 11a `agent/dev-KAN-54-5` | 8.1(푸시 칸)·8.2~8.5·8.7·8.9·8.10·8.12 | `AC24-1`(화면), `AC24-4`(화면), `AC24-5`(화면), `AC24-7` | 7b | 중간 화면 PR, D-4 (D-10: 마지막 아님) |
| 6 | 11b `agent/dev-KAN-54-6` | 8.1(브리핑 칸)·8.6·8.8, 8.11(KAN-55 후속 2건) | `AC25-5`(화면), `AC26-7`·`AC26-8`(KAN-55 spec 매핑) | 8b, 11a | 중간 화면 PR, D-4 |
| 이후 | PR 12 (KAN-56) | 통화 화면, 마지막 | — | 11b (같은 `index.html`·`messages.js`·`api.js`·`app.js`·`dom.js`·`styles.css`를 고침) | 마지막, D-6·D-13 |

- 각 PR은 앞 PR이 merge된 main에서 시작한다(I-5). 커밋 단위: (7a) 모델·규칙 → 저장소·마이그레이션 → 서비스 → API / (7b) 포트·가짜 보내기 → notifier·리마인더 → 실제 어댑터·키 스크립트 / (8a) 모델·저장소·마이그레이션 → 서비스 → API / (8b) 문장 → run_due → 작업·조립·프롬프트 / (11a) `sw.js` → `view-notify` 푸시 → 대화 열기 / (11b) 브리핑 칸 → 이용 안내 → KAN-55 후속.
- 7b가 merge되고 11a 전까지는 푸시가 API로만 켜진다(화면 없음). 배포 키(사람 할 일 ④)는 **11a merge 전**에 등록되면 된다(계획서 G1 (d)).

## 18. AC보다 넓은 동작 (G2에서 고름)

모두 기획서·정책서의 동작을 바꾸지 않는 범위라고 본다(바꾸는 것은 19.2에만).

| ID | 동작 | 기획서에 없는 이유 | 기본 제안 |
| --- | --- | --- | --- |
| W-1 | 등록 주소는 알려진 푸시 서비스 호스트만(3.2 순서 3), 그 밖은 400 | POL-66은 등록만 | 넣음. 서버가 사용자가 준 주소로 요청을 보내므로 내부망 요청을 막는다 |
| W-2 | 같은 브라우저 주소는 한 사용자에게만. 다른 사용자가 같은 브라우저로 켜면 옮김 | 사용자 ID만 있고 로그인이 없음(POL-21) | 넣음. 한 브라우저가 두 사용자의 알림을 동시에 받지 않는다 |
| W-3 | 같은 사용자의 같은 주소 다시 등록은 200, 키만 새로, `created_at` 그대로 | 없음 | 넣음 |
| W-4 | 키 없음 상태에서도 DELETE는 됨, POST는 409 `PUSH_UNAVAILABLE` | POL-66 | 넣음 |
| W-5 | 키가 일부만 있거나 틀려도 앱은 뜨고 푸시만 꺼짐(경고 로그에 이름만) | POL-66 "없으면 꺼짐"만 | 넣음 |
| W-6 | 푸시 실패는 다시 보내지 않음. 404·410만 등록을 지우고 403 등은 남김 | POL-66 "만료된 등록은 지운다" | 넣음 |
| W-7 | TTL 리마인더 1시간·브리핑 3시간, 급함 high·normal | 없음 | 넣음 |
| W-8 | 확인 한 번의 푸시 시간 예산 30초, 넘으면 남은 푸시는 버림(대화 알림은 남음) | 없음 | 넣음 |
| W-9 | 푸시 제목 고정 문장 셋(5.3), 누르면 그 대화 | POL-66 "제목이나 개수만" | 넣음. 제목 칸은 서비스 이름 문장이라 할 일 내용이 아니다 |
| W-10 | 브리핑을 켜거나 시각을 바꾼 때 오늘 시각이 이미 지났으면 다음 날부터. 늦게 보내기(3시간)는 서버·작업이 밀린 경우만 | POL-67은 서버가 꺼진 경우만 | 넣음. 9시에 켜자마자 "아침 브리핑"이 가지 않는다 |
| W-11 | `OPEN` 0개로 건너뛴 날은 그날 다시 보내지 않음(나중에 할 일이 생겨도) | POL-67 "없으면 보내지 않는다" | 넣음 |
| W-12 | 답하는 중(전송 표시)이면 브리핑을 다음 확인으로 미룸 | 없음 | 넣음(리마인더 KAN-47 W-8과 같음) |
| W-13 | 정확히 3시간 늦으면 보냄 | "3시간 안" | 넣음(리마인더 W-7과 같은 방식) |
| W-14 | 브리핑 문장 형식(6.3), 늦게 보내도 표시 없음 | 없음 | 넣음 |
| W-15 | 브리핑 메시지는 LLM 맥락에 넣지 않고(notice), 화면 폴링이 브리핑을 따로 알리지 않음 | 없음 | 넣음(KAN-47 W-12와 같음). POL-54의 30초는 리마인더 |
| W-16 | 시스템 프롬프트에 "아침 브리핑·앱 밖 알림은 화면에서 켠다" 한 줄 | Q-40 "대화로 켜기는 다음" | 넣음. 비서가 켰다고 거짓으로 말하지 않게 |
| W-17 | "ID 바꾸기"는 브라우저 구독·서버 등록을 지우지 않음 | 없음 | 넣음. 개인 PC 전제(POL-21) |
| W-18 | PUT에서 `time` 생략·`null`은 지금 값 유지, `enabled`는 필수 | 없음 | 넣음 |
| W-19 | 이용 안내에 두 줄(8.8) | POL-40 "저장하는 데이터" | 넣음 |
| W-20 | 지원하지 않는 브라우저·안전하지 않은 주소는 `unsupported` 안내. 웹 앱 매니페스트는 이번에 없음 | Q-43 | 넣음 |
| W-21 | 알림을 누르면 열린 화면이 있으면 그 창에서, 없으면 새 창 | `AC24-7` | 넣음 |
| W-22 | `/?conversation=<id>`로 열면 그 대화. 없거나 다른 사용자 것이면 평소처럼 첫 대화 | 없음 | 넣음 |
| W-23 | `GET /v1/push`는 등록 id·시각만, 브라우저 주소·키는 응답·로그에 없음 | 없음 | 넣음 |
| W-24 | 등록 0개에서 동시에 6개 이상 등록하는 경우만 5개를 넘을 수 있음 | POL-66 5개 | 받아들임(현실적으로 없음). 다음 등록 때 5개로 줄어든다 |

## 19. 미결 사항과 결정 기록

### 19.1 미결 사항

| ID | 질문 | 기본값 | 누가 정하나 |
| --- | --- | --- | --- |
| SQ-1 | 마이그레이션 번호가 병렬 spec(KAN-55 PR 3 인덱스, KAN-56 통화 기록·열람 기록)과 겹침 | merge 때 main 마지막 + 1. 계획서 순서면 이 트랙은 0009·0010. `down_revision`도 그때 | 리드 ① 문서·코드 맞추기 (spec 넷의 번호를 한 표로) |
| SQ-2 | 이 트랙 PR이 계획서 3개에서 6개(7a·7b·8a·8b·11a·11b)로 늘어 스프린트 개발 PR이 계획 범위(12~14)를 넘을 수 있음 | D-9대로 나눔. 크기 예외를 쓰면 PR 8(약 420)과 PR 11(약 455)을 하나로 할 수 있다 | 리드 ③ 크기 (예외를 쓸지) |
| SQ-3 | 휴대폰 브라우저의 웹 푸시(Q-43): 안드로이드는 홈 화면 추가 없이 되는지, 아이폰·아이패드는 홈 화면 추가와 매니페스트가 필요한지. 허용 호스트 목록이 실제 브라우저 주소와 맞는지 | **확인 필요, 막지 않음.** 8.12 표대로 두고 데스크톱 크롬·사파리를 기준으로 한다. 사람이 배포 주소에서 휴대폰으로 확인 | 사람 확인(결정 아님) |
| SQ-4 | 배포 주소가 HTTPS인가(`docs/deploy.md`는 `http(s)://`) | HTTPS여야 서비스 워커·푸시가 된다. HTTP면 배포에서 화면이 `unsupported`이고 대화 알림만. 사람이 키 등록(④)과 함께 확인 | 사람 확인 |
| SQ-5 | EKS 파드에서 푸시 서비스로 나가는 길(443 egress) | 열려 있다고 보고, 막혀 있으면 로그 `reason=network`. 사람이 배포 확인 때 | 사람 확인 |
| SQ-6 | 서버 키를 바꾸면 예전 등록은 403. 자동으로 지울까 | 지우지 않고 로그만(W-6). 화면 켜기가 키 다름을 보고 다시 구독(8.3-5) | 리드 ② 기술 결정 |
| SQ-7 | 새 라이브러리 `cryptography` | 7.5대로 넣음 | 리드 ② 기술 결정 |
| SQ-8 | 새 에러 코드 `PUSH_UNAVAILABLE`(409), `PUSH_SUBSCRIPTION_NOT_FOUND`(404) | 4.5대로, 정책서 8장은 PR 7a에서(DS-7) | 리드 ① (DS-7이 정한 방식) |

### 19.2 기획 변경 제안 (G2에서 사람이 고름)

없음. 이 spec은 POL-66·67과 바뀐 POL-31 안에서만 정했다. 다음 스프린트 후보로만 적는다(결정 아님): 아이폰·아이패드 웹 푸시를 위한 웹 앱 매니페스트(SQ-3 확인 결과에 따라), 대화로 아침 브리핑 켜기(Q-40 "다음").

### 19.3 다른 spec과의 의존

| spec | 겹치는 것 | 정리 |
| --- | --- | --- |
| KAN-55 | PR 3(`reminder_service.py` 알림 조회 좁히기, 마이그레이션 0008 어림), PR 1(`pg` 마커·CI), PR 4(평가 세트의 아침 브리핑 시나리오는 8b 뒤), 화면 후속 2건(8.11) | PR 3 → 7a 순서. 9.4의 `pg` 확인은 PR 1 뒤. KAN-55 spec의 후속 2건 "PR 11"은 이 spec의 11b |
| KAN-56 | `reminder_job.py`(통화 작업이 `ReminderJob`을 따로 하나 더 만듦, 30일 지우기는 그 안), `container.py`·`main.py`·`config.py`, 마이그레이션 번호, 화면 공용 파일(PR 12a·12b, 12b가 마지막) | 6.5의 `*more`는 KAN-56이 쓰지 않는다. 8b는 기존 한 서비스 꼴을 깨지 않는다. PR 12a는 11b merge 뒤 main에서(G2 검토로 고침) |
| KAN-53 | 처리방침 초안(`AC23-4`)의 수집 항목 "푸시 등록", "아침 브리핑 설정" | 보관: 푸시 등록은 사용자가 끄거나, 푸시 서비스가 만료를 알리거나, 6번째 등록으로 밀릴 때까지. 아침 브리핑 설정은 사용자가 바꿀 때까지(지우는 기능 없음). 목적: POL-66·67 |
| KAN-47·KAN-48 | 리마인더 보내기, "알림과 기록" 보기 | 5.4, 8.1 |

## 변경 이력

| 날짜 | 내용 |
| --- | --- |
| 2026-12-15 | 처음 작성(Spec Agent). G2 위임 검토 전 |
| 2026-12-15 | G2 위임 검토: 6.5·19.3 통화 작업 공유를 KAN-56에 맞춤, 11b에 `format.js` 더함(약 181줄), 15.1 `JIRA_KEYS` 기존 KAN-24·KAN-25 테스트 경로 예외 (sprint6-g2-review.md G-1·G-3·G-5) |
| 2026-12-16 | Review 정리(R-1~R-3, PR 8a): 3.4 숫자는 ASCII·전체 일치, 분 칸을 따로 봄(QA D-1)·경계 예 더함, 6.4-3 비교 기준(`kst_minute`, 동작 같음), 9.2 실제 마이그레이션 번호, 15.1 `create_all` 테스트 행을 "그대로"로·QA 테스트 `HEAD` 행 더함. 동작 변경 없음 |
| 2026-12-16 | Review 정리(R-1~R-4, PR 8b): 6.1 ②-1·2 `scheduled`는 ①의 분, `not_yet`은 ①과 ② 사이 한국 날짜가 바뀐 경우만(설정 변경은 조건부 갱신이 거름, QA 참고 2), ③ `BriefRunResult`에 `not_yet`(로그 제외), ②-3·6 `LATE`·`EMPTY` 잡기가 0행이면 `skipped`. 리뷰 이월 반영: 5.2·12장 `push subscriptions read failed`(7b R-1), 6.4-1·9.3 `get(user, lock=True)` `FOR UPDATE`(8a R-4). 9.4 순번 충돌 행 확인 방법을 QA `pg` 테스트로(QA 참고 1), 15.1 프롬프트 테스트 기대 바뀜 행. 동작 변경 없음 |
| 2026-12-16 | Review 정리(R-1·R-2, PR 11a): 8.1 HTML의 글자는 예시이고 JS가 `NOTIFY_TEXTS`에서 넣음, 8.2 첫 `GET v1/push` 실패 때 `loading` 그대로·안내, 8.3-4 이미 `active` 워커면 그대로 씀, 8.4 "칸이 없으면"의 뜻, 8.5 `startMessages()`·글자 아닌 id 무시, 15장 `AC24-7` 합성 이벤트 실제 방법, 15.1 QA 정적 파일 테스트 두 행. 동작 변경 없음(코드가 이미 하는 일을 적음) |
| 2026-12-16 | Review 정리(R-1~R-3, PR 11b): **R-1 동작 바뀜**: 8.10 (다) 건드림 깃발을 입력마다 따로(건드리지 않은 입력은 GET 값으로 채움, 시각만 바꿔 저장해도 켜짐이 꺼짐으로 바뀌지 않음, QA 11b 남은 위험 1). R-2 Dev 해석 기록(동작 그대로): 8.1 브리핑 라벨 글자 자리 id, 8.6 앱 밖 알림 안내 조건·첫 GET 전 기본값과 GET 실패·저장 중 버튼도 막음과 늦은 GET 버림, 15.1 `test_ac20_5_keyboard_only` 행. R-3: 8.5 11a 리뷰 R-3 고친 방식, 11a 리뷰 R-4(워커 메시지로 연 대화가 404) 지금 동작 기록 |
