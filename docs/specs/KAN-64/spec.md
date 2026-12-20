# KAN-64 로그인 R2 1단계 (메일 일회용 코드 + 서버 세션 쿠키) 기술 spec

작성: Spec Agent · 2026-12-20 · KAN-64 스프린트 7 트랙 A (F24, S28 `AC28-1`~`AC28-7`) · 입력: 정책서(POL-1·17·19·21·24·40·68·69, 8장), 기획서(S28, Q-47~Q-54), `docs/design/login-r2.md`(①, 6장 ㄴ), `docs/sprints/sprint7-plan.md`, 파이프라인 `docs/gates.md`(PR 크기, 0.8.4), `app/`(마지막 마이그레이션 0013)

기존 spec에 **더하는 부분만** 적는다. 클래스·함수 이름, 코드 조각은 **예시**(I-34). 지킬 것: API 경로·칸, 에러 코드·상태, 쿠키 속성, 칼럼, 검사 순서, 환경 변수 이름, 선택자, 문구.

## 1. 결정 요약

| 항목 | 결정 | 이유 |
| --- | --- | --- |
| 스위치 | `AUTH_MODE=header\|session`, 기본 `header` | 기본값이 지금 동작이라 기존 테스트가 그대로(AC28-5) |
| 세션 | 서버 저장. 쿠키에 무작위 값(`secrets.token_urlsafe(32)`), DB에는 SHA-256만 | 끊기가 DB 한 줄(AC28-4) |
| 메일·코드 해시 | HMAC-SHA256(`AUTH_SECRET`, 값) 16진 64자 | POL-69. 비밀 키라 사전 대입 안 됨 |
| 사용자 ID | 기존 `user_id` 문자열이 계정 키. 새 계정은 `u_`+20자 | 기존 테이블 안 바꿈(설계 6장 메모) |
| 메일 | `MailPort` 뒤 `fake`(메모리)·`smtp`(표준 `smtplib`, STARTTLS) | 새 라이브러리 없음. 테스트는 키 없이(Q-50) |
| CSRF | `SameSite=Lax` + 세션 모드의 상태 바꾸는 요청에 `X-Aibo-Client: web` 요구 | 다른 사이트는 이 헤더를 못 붙임(CORS 없음) |
| 인증 API | `/v1/auth/*`, 세션 모드에서만 붙임 | 헤더 모드는 404(POL-24), 기존 그대로 |

## 2. 바뀌는 파일

`app/config.py`, `app/domain/errors.py`, `app/application/{auth_rules,auth_service,ports}.py`, `app/adapters/outbound/persistence/{orm,repositories}.py`, 마이그레이션 `0014_accounts_sessions.py`, 새 `app/adapters/outbound/mail/{fake,smtp}.py`, `app/adapters/inbound/http/{deps,routers}.py`, 새 `session_cookie.py`·`auth_routes.py`, `app/container.py`, `app/main.py`, 새 `scripts/link_account.py`, `tests/allure_support.py`, 화면 `static/*`(PR S). PR별 몫은 15장.

## 3. 도메인 규칙 (`auth_rules.py`, 예시 이름)

| 규칙 | 값 | 근거 |
| --- | --- | --- |
| 메일 정규화 | 앞뒤 공백 제거, 전체 소문자 | 한 주소 한 계정 |
| 메일 형식 | 정규화 뒤 3~254자, `@` 하나, 앞부분 1자 이상, 뒷부분에 `.`(처음·끝 아님), 공백·제어 문자 없음. 어기면 400 `INVALID_REQUEST` | 빈 값·공백만도 400 |
| 코드 | `secrets.randbelow(10**6)`를 6자리 0 채움 | POL-69 |
| 코드 입력 형식 | 공백 제거 뒤 `^[0-9]{6}$`. 어기면 400 `INVALID_REQUEST`, 시도 수에 **안 셈** | 오타로 코드가 안 죽게 |
| 코드 만료 | 만든 때 + 10분. `now >= expires_at`이면 만료 | POL-69 |
| 틀린 횟수 | 형식은 맞고 틀린 입력만 셈. `attempts >= 5`면 맞는 코드도 무효 | POL-69 |
| 메일당 보내기 | 같은 `email_hash`로 `now - 1시간 < created_at`인 코드 행이 5개면 6번째 거절 | POL-69, AC28-2 |
| IP당 보내기 | 같은 `ip_hash`로 지난 1시간 `AUTH_IP_HOURLY_LIMIT`(20)개면 거절. IP가 없으면 생략 | SQ-3 |
| 유효 코드 | 그 메일의 **가장 최근** 행 하나만(`created_at`, `id` 순) | 새 코드가 앞 코드를 무효로 |
| 세션 만료 | `expires_at = last_seen_at + 30일`. `now >= expires_at`이면 만료 | POL-68, AC28-3 |
| 세션 갱신 | `now - last_seen_at >= 1시간`인 인증 요청에서 `last_seen_at=now`, `expires_at=now+30일`, 쿠키 다시 보냄 | 쓰기 줄임, 오차 1시간 이내 |
| 새 user_id | `u_` + `[a-z0-9]` 20자(`secrets.choice`) | POL-1 형식 |
| 해시 | `hmac_hex(key, value)`, 세션 `sha256_hex(token)`, 비교 `hmac.compare_digest` | POL-69 |

30일·10분·5·6자리는 정책 값이라 상수(환경 변수 아님).

## 4. API 계약

에러 형식은 기존 그대로 `{"error": {"code", "message"}}`. 요청의 모르는 필드는 무시(기존 스키마와 같음). 아래 경로는 **세션 모드에서만** 있다. 헤더 모드에서는 `NOT_FOUND`(404, POL-24).

### 4.1 공통 검사 순서 (세션 모드)

1. 경로·메서드 오류(POL-24, 기존 순서 그대로)
2. 모든 `/v1` 경로(`/v1/auth/*` 포함)의 POST·PUT·PATCH·DELETE에 `X-Aibo-Client: web`. 없거나 다르면 `CLIENT_HEADER_REQUIRED`(403). GET·`/health`는 검사 안 함
3. 사용자 결정(`/v1/auth/code`, `/v1/auth/verify`, `/v1/auth/logout` 제외): 쿠키 `aibo_session` → 세션 조회. 없음·만료·끊김·계정 `disabled_at` 있음이면 `UNAUTHORIZED`(401). `X-User-Id` 헤더는 **무시**(SQ-2)
4. 본문 검사(`INVALID_REQUEST`)

헤더 모드는 2·3 없이 지금 `get_user_id` 그대로.

### 4.2 `POST /v1/auth/code` (A2a-2)

요청 `{"email": "..."}`. 응답 **202** `{"status": "sent"}` — 계정이 있든 없든 같은 본문·상태(AC28-1). 계정 조회를 하지 않는다.

| 순서 | 검사 | 실패 |
| --- | --- | --- |
| 1 | 메일 형식(3장) | 400 `INVALID_REQUEST` |
| 2 | IP당 한도 | 429 `LOGIN_RATE_LIMITED` |
| 3 | 메일당 한도 | 429 `LOGIN_RATE_LIMITED` |
| 4 | 코드 행 저장 후 메일 보내기 | 503 `MAIL_UNAVAILABLE` |

거절(2·3)은 행을 안 만들어 횟수에 안 들고, 보내기 실패(4)는 무효 행이 남아 횟수에 든다.

### 4.3 `POST /v1/auth/verify` (A2b)

요청 `{"email": "...", "code": "123456"}`. 성공 **200** `{"user_id": "<id>"}` + `Set-Cookie`(4.6). 형식 오류는 400 `INVALID_REQUEST`. 코드 행 없음·만료·사용됨·5번 틀림·틀림은 모두 400 `LOGIN_CODE_INVALID`(까닭을 나누지 않음).

### 4.4 `POST /v1/auth/logout`, `POST /v1/auth/logout-all` (A2b)

- `logout`: 쿠키의 세션을 끊고(`revoked_at=now`) 쿠키를 지운다(4.6). 세션이 없어도 **204**.
- `logout-all`: 유효 세션 필요(없으면 401). 그 사용자의 끊기지 않은 세션을 모두 끊고 쿠키를 지운다. **204**.

### 4.5 `GET /v1/auth/me` (A2b)

200 `{"user_id": "<id>"}`, 없으면 401. 화면의 로그인 여부 확인용.

### 4.6 쿠키

| 속성 | 값 |
| --- | --- |
| 이름 | `aibo_session` |
| 값 | 세션 무작위 값(4.3에서 한 번 만듦) |
| `HttpOnly`, `Secure`, `SameSite=Lax` | 늘 붙임(POL-68). `Secure`를 끄는 설정은 두지 않음 |
| `Path` | `ROOT_PATH`가 있으면 그 값(예: `/assistant`), 없으면 `/` | 공용 ALB의 다른 경로에 안 감(설계 2장) |
| `Max-Age` | 30일(2,592,000초). 3장 "세션 갱신" 때 다시 보냄 |
| 지우기 | 같은 이름·Path로 `Max-Age=0` |

갱신 쿠키는 의존성이 `request.state`에 표시하고 미들웨어가 응답 헤더에 붙인다(스트리밍·204 응답도, 예시).

### 4.7 `GET /health`

헤더 모드는 지금 그대로 `{"status","llm_mode"}`(기존 테스트 정확히 대조). 세션 모드만 `"auth_mode": "session"`을 더한다. 화면은 이 칸이 없으면 헤더 모드로 본다.

### 4.8 새 에러 코드 (정책서 8장 표는 Dev PR에서 갱신, DS-7 방식)

| 코드 | HTTP | 언제 | 화면 문구 제안 | PR |
| --- | --- | --- | --- | --- |
| `LOGIN_CODE_INVALID` | 400 | 코드가 틀림·만료·사용됨·5번 틀림·없음 (POL-69) | 코드가 맞지 않거나 시간이 지났어요. 다시 확인하거나 새 코드를 받아 주세요. | A2b |
| `LOGIN_RATE_LIMITED` | 429 | 메일당 시간당 5번 또는 IP 한도를 넘음 (POL-69) | 코드를 너무 많이 요청했어요. 잠시 뒤 다시 시도해 주세요. | A2a-2 |
| `MAIL_UNAVAILABLE` | 503 | 메일 보내기 실패 (POL-68) | 로그인 코드를 보내지 못했어요. 잠시 뒤 다시 시도해 주세요. | A2a-2 |
| `CLIENT_HEADER_REQUIRED` | 403 | 세션 모드에서 상태를 바꾸는 요청에 고정 헤더 없음 | (화면에 직접 나오지 않음. 화면은 늘 붙임. 받으면 `INTERNAL_ERROR` 문구) | A1b |

`UNAUTHORIZED` 행: "언제"에 "세션 모드: 세션 없음·만료·끊김 (POL-68)", 화면 문구에 세션 모드 문구 "로그인이 끝났어요. 다시 로그인해 주세요."(SQ-6)를 더한다. 문구 칸은 `messages.js`와 대조하므로 화면 문구 네 개의 표 반영은 PR S에서, 코드·HTTP·언제 칸은 그 에러를 넣는 PR에서.

## 5. 핵심 흐름 (트랜잭션 경계)

### 5.1 코드 요청 `AuthService.request_code(email, client_ip)` (A2a-2)

1. 정규화·형식 검사(트랜잭션 밖).
2. 트랜잭션 ①: IP·메일 횟수 세기 → 넘으면 429. 24시간 지난 `login_codes` 행 지우기(SQ-5). 새 행 저장(`attempts=0`, `expires_at=now+10분`). 커밋.
3. 트랜잭션 밖: `mail.send_login_code(to, code)`.
4. 실패(`MailError`, 시간 초과 포함) → 트랜잭션 ②: 그 행 `used_at=now`(무효). 커밋 → 503. 메일이 갔는지 모르는 실패여도 그 코드는 못 쓴다.

### 5.2 확인 `AuthService.verify(email, code)` (A2b)

트랜잭션 하나. 실패하면 "틀림" 증가만 남고 롤백.

1. 그 메일의 가장 최근 코드 행 읽기. 없음·`used_at` 있음·만료·`attempts>=5` → `LOGIN_CODE_INVALID`(시도 수 안 늘림).
2. `compare_digest(hmac(code), code_hash)` 틀림 → `UPDATE attempts=attempts+1 WHERE id=? AND used_at IS NULL AND attempts<5`, 커밋, `LOGIN_CODE_INVALID`.
3. 맞음 → `UPDATE used_at=now WHERE id=? AND used_at IS NULL AND attempts<5`. 바뀐 행 0이면(동시 사용) `LOGIN_CODE_INVALID`.
4. `accounts`를 `email_hash`로 찾기. 없으면 새 user_id로 넣기. 유일 제약 충돌(동시 첫 로그인)이면 롤백 뒤 처음부터 한 번 다시(이미 생긴 계정 사용).
5. 세션 행 넣기(`created_at=last_seen_at=now`, `expires_at=now+30일`). 그 사용자의 끝난(만료·끊김 뒤 24시간 지난) 세션 지우기. 커밋.
6. 쿠키 붙이기.

### 5.3 사용자 결정 `AuthService.resolve(token)` (A1b)

세션 조회 → 유효하면 user_id. 갱신 조건이면 `UPDATE ... WHERE token_hash=? AND revoked_at IS NULL`(끊긴 세션은 갱신 안 됨). 읽기와 갱신은 한 트랜잭션.

### 5.4 끊기 (A1a 저장소, A1b 서비스, A2b API)

`revoke(token_hash)`: `revoked_at=now WHERE revoked_at IS NULL`. `revoke_all(user_id)`: 같은 조건으로 그 사용자 전부, 끊은 수를 돌려줌(로그용).

## 6. 메일 포트와 어댑터 (A2a-1)

```python
class MailError(Exception): ...

class MailPort(Protocol):           # 예시
    def send_login_code(self, to: str, code: str) -> None: ...  # 실패 시 MailError
```

| 어댑터 | 동작 |
| --- | --- |
| `fake` (기본) | 메모리 목록에 `(to, code, sent_at)`를 쌓음. 테스트용 `last_code(to)`, `sent_to(to)`; `fail_next()`로 다음 한 번 `MailError`. 로그에 코드·주소를 남기지 않음 |
| `smtp` | `smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=MAIL_TIMEOUT_SECONDS)` → `starttls()` → `login(SMTP_USERNAME, SMTP_PASSWORD)` → `send_message`. `set_debuglevel(0)` 고정. 모든 예외를 `MailError`로(원래 예외 문장은 로그에 안 넣음) |

메일 본문(고정, 링크 없음): 제목 `[AI 비서] 로그인 코드`, 본문 `로그인 코드: {code}` / `10분 안에 화면에 넣어 주세요.` / `직접 요청하지 않았다면 이 메일을 무시해 주세요.` 보내는 주소는 `MAIL_FROM`.

시작 검사: `smtp`인데 `SMTP_HOST`·`SMTP_USERNAME`·`SMTP_PASSWORD`·`MAIL_FROM` 중 빈 것이 있으면 시작 안 함, 빠진 이름만(`build_llm` 방식). 세션 모드 + `fake`면 시작하되 WARNING 한 줄 `auth_mode=session mail=fake`.

**실제 연결 전 점검 티켓 (I-60)**: 리드가 KAN 티켓을 하나 만든다 — 도메인 인증·발송 한도, 실제 SMTP 한 통(맥북, 사람), 스팸함, HTTPS·`Secure` 쿠키, ALB 뒤 IP(11장), 설계 7장 점검표. 리뷰·QA의 남은 위험을 여기에 모은다.

## 7. 운영자 연결 스크립트 `scripts/link_account.py` (A3, 앱 코드 0줄)

`python scripts/link_account.py --user-id <옛 ID> [--apply]`. 메일은 프롬프트로 받는다(셸 기록에 안 남게, `getpass`류). `DATABASE_URL`·`AUTH_SECRET`을 환경에서 읽고 `auth_rules`·저장소를 가져다 쓴다(앱 코드 안 바꿈).

| 경우 | 결과 | 종료 코드 |
| --- | --- | --- |
| 옛 ID가 POL-1 형식이 아님, 메일 형식 틀림, `AUTH_SECRET` 없음 | 이유 한 줄 | 2 |
| 그 메일이 이미 같은 user_id에 연결 | "이미 연결됨" | 0 |
| 그 메일이 다른 user_id에 연결 / 그 user_id에 다른 메일 계정이 있음 | 거절, 덮어쓰지 않음 | 3 |
| 정상, `--apply` 없음 | 할 일과 옛 ID의 데이터 수(대화·할 일·통화 기록)만 보여줌 | 0 |
| 정상, `--apply` | `accounts`에 `(user_id, email_hash)` 넣기 | 0 |

출력에 메일·해시를 쓰지 않는다(user_id와 개수만). 사람 확인은 운영자가 스크립트 전에 한다(Q-51). 사용법은 `docs/deploy.md`에 더한다.

## 8. 저장소

### 8.1 테이블 (마이그레이션 `0014_accounts_sessions`, A1a, `down_revision="0013_call_access_logs"`)

시각 칼럼은 기존 `UtcDateTime`(UTC).

| 테이블 | 칼럼 | 인덱스·제약 |
| --- | --- | --- |
| `accounts` | `user_id` String(64) PK, `email_hash` String(64) not null, `created_at`, `disabled_at` null | `uq_accounts_email_hash` 유일 |
| `login_codes` | `id` String(36) PK, `email_hash` String(64) not null, `code_hash` String(64) not null, `ip_hash` String(64) null, `created_at`, `expires_at`, `attempts` Integer not null 기본 0, `used_at` null | `ix_login_codes_email_created(email_hash, created_at)`, `ix_login_codes_ip_created(ip_hash, created_at)` |
| `sessions` | `token_hash` String(64) PK, `user_id` String(64) not null, `created_at`, `last_seen_at`, `expires_at`, `revoked_at` null | `ix_sessions_user(user_id)` |

외래 키 없음(기존 테이블과 같은 방식). 기존 테이블은 바꾸지 않는다. `login_codes`의 ORM·저장소는 A2a-2에서 더하지만 테이블은 A1a 마이그레이션에 함께 넣는다(번호 하나, I-49). 되돌리기(`downgrade`)는 세 테이블을 지운다.

### 8.2 경합 표 (I-43)

| 경합 꼴 | 기대 동작 | PostgreSQL에서 확인 |
| --- | --- | --- |
| 같은 코드로 확인 두 번 동시 | 하나만 세션, 다른 하나 `LOGIN_CODE_INVALID`(5.2-3) | 예: `tests/api/test_auth_races_pg.py`(A2b) |
| 틀린 코드 동시 여러 번 | `attempts`가 5를 넘지 않고 5에서 무효 | 예: 같은 파일 |
| 새 메일 첫 로그인 동시 둘(코드 둘) | 계정 하나, 두 세션 모두 같은 user_id | 예: 같은 파일 |
| 코드 요청 동시 여러 번 | 세기와 넣기 사이 틈으로 시간당 5번을 조금 넘을 수 있음. 받아들임(SQ-7) | 아니오. 이유: 허용한 오차 |
| 모든 기기 로그아웃 중 다른 요청이 세션 갱신 | 갱신이 `revoked_at IS NULL` 조건이라 끊긴 세션이 되살아나지 않음 | 예: 같은 파일 |

CI `pg` 작업은 있다(KAN-55, `tests/pg.py`).

## 9. 화면 — **PR S에 들어감** (D-10, 스프린트 공용 마지막 화면 PR)

백엔드 PR(A1a~A3)에는 들어가지 않는다. 헤더 모드 화면은 바뀌지 않는다.

### 9.1 표시 규칙 (I-23: 상태 = 인증 방식 × 로그인 여부)

| 상태 | 보이는 것 |
| --- | --- |
| 헤더 모드(`/health`에 `auth_mode` 없음) | 지금 그대로: 사용자 ID 입력, "사용자 바꾸기" |
| 세션 모드, 로그인 안 됨(`/v1/auth/me` 401) | 로그인 창(9.2). 다른 보기는 가림 |
| 세션 모드, 로그인 됨 | 지금 화면, "사용자 바꾸기" 자리에 "로그아웃", 이용 안내 아래 "모든 기기에서 로그아웃" |
| 세션 모드, 아무 요청 401 | 화면 상태 비우고 로그인 창, 세션 문구 |

### 9.2 로그인 창

1단계 메일 입력(`type=email`) + "코드 받기" → 202면 2단계: "메일로 보낸 6자리 코드를 넣어 주세요" + 코드 입력(`inputmode=numeric`, `autocomplete=one-time-code`, `maxlength=6`) + "로그인", "새 코드 받기", "메일 다시 넣기". 에러는 4.8 문구, 입력값 유지(`LOGIN_CODE_INVALID`면 코드 칸만 비움). AI 고지와 이용 안내 열기가 창 안에 늘 보인다(POL-40). 성공하면 `localStorage`의 `aibo.userId`를 지우고 9.4를 다시 읽는다(AC28-7).

### 9.3 요청

`api.js`는 모든 요청에 `X-Aibo-Client: web`을 붙이고(두 모드), 세션 모드에서는 `X-User-Id`를 빼며, 쿠키는 같은 출처라 자동으로 간다. "모든 기기에서 로그아웃"은 화면 안 확인(POL-28 방식) 뒤 부른다. 로그아웃은 푸시 등록을 건드리지 않는다(SQ-4).

### 9.4 상태를 바꾸는 동작 → 다시 읽는 목록 (I-30)

| 동작 | 다시 읽는 것 |
| --- | --- |
| 로그인 성공·`me` 200 | 응답 `user_id`를 `state.userId`에 두고 `state.generation`을 올린 뒤(로그아웃·401은 `null`), 헤더 모드에서 ID를 정했을 때 읽는 목록 전부(KAN-65 남은 메시지 포함)(대화, 할 일·오늘·다가오는 일, 알림, 승인, 푸시 상태, 아침 브리핑) |
| 로그아웃·모든 기기 로그아웃·401 | 읽지 않음. 화면 상태(목록, 열린 대화, 폴링 타이머)를 비우고 로그인 창 |

### 9.5 경합 꼴 (I-30)

| 꼴 | 기대 동작 |
| --- | --- |
| (가)·(나) 로그아웃 전 요청의 응답이 뒤에 도착 | 버림(로그인마다 올리는 세대 번호가 다르면 적용 안 함) |
| (다) 코드 입력 중 새 코드 받기 | 코드 칸 비움, 앞 코드는 서버에서 무효(3장) |
| (라) 로그인 직후 대화 선택 | 헤더 모드의 ID 정한 직후와 같게 |

### 9.6 선택자 (테스트가 씀)

`#login-dialog`, `#login-email`, `#login-request-code`, `#login-code`, `#login-verify`, `#login-resend`, `#login-change-email`, `#login-error`, `#logout`, `#logout-all`, `#logout-all-confirm`.

### 9.7 문구 (`messages.js`)

4.8 화면 문구 셋 + `UNAUTHORIZED` 세션 문구. 버튼: "코드 받기", "로그인", "새 코드 받기", "메일 다시 넣기", "로그아웃", "모든 기기에서 로그아웃". 확인: "모든 기기에서 로그아웃할까요? 다른 기기도 다시 로그인해야 해요."

화면 어림 약 120줄(PR S 합계에 더함).

## 10. 환경 변수

| 이름 | 기본 | 필수 | 비고 | PR |
| --- | --- | --- | --- | --- |
| `AUTH_MODE` | `header` | — | `header`·`session` 밖이면 시작 안 함(이름만 알림, AC28-5) | A1b |
| `AUTH_SECRET` | 없음 | 세션 모드 | 32자 이상. 없거나 짧으면 시작 안 함(이름만). 비밀값. **바꾸면 모든 계정 메일 해시가 안 맞아 계정을 못 찾음** — 바꾸지 않는다(배포 문서에 적음) | A1b |
| `AUTH_IP_HOURLY_LIMIT` | 20 | — | 1 이상 | A2a-2 |
| `MAIL_PROVIDER` | `fake` | — | `fake`·`smtp` | A2a-1 |
| `SMTP_HOST`, `SMTP_USERNAME`, `MAIL_FROM` | 없음 | `smtp`일 때 | | A2a-1 |
| `SMTP_PASSWORD` | 없음 | `smtp`일 때 | 비밀값, `repr=False` | A2a-1 |
| `SMTP_PORT` | 587 | — | | A2a-1 |
| `MAIL_TIMEOUT_SECONDS` | 10 | — | 0 초과 30 이하 | A2a-1 |

`.env.example`에는 이름만(값 없음) 더한다. 설정 오류 문장에 값을 넣지 않는다(기존 `hide_input_in_errors`).

## 11. 운영 환경에서 달라지는 것 (I-45)

| 항목 | 기대 동작 | 확인 |
| --- | --- | --- |
| HTTPS와 `Secure` 쿠키 | 배포가 HTTPS여야 쿠키가 저장됨. HTTP면 로그인 뒤에도 401 | **사람 확인**(KAN-54 SQ-4, I-60 티켓). 테스트는 `Secure` 붙음만 |
| ALB 뒤 클라이언트 IP | Dockerfile `--forwarded-allow-ips "*"`라 `request.client.host`는 전달 헤더 값. 꾸민 헤더로 IP 한도를 피할 수 있는지 모름. 메일당 한도는 IP와 무관 | **사람 확인**, 확인 못 함(로컬에 ALB 없음). 필요하면 신뢰 범위를 ALB 대역으로 좁히는 후속 티켓 |
| 쿠키 Path | `ROOT_PATH=/assistant`면 `Path=/assistant` | `test_cookie_path_follows_root_path`(A2b) |
| 디버그 로그 | `smtplib` 디버그 출력 0 고정, 앱 로그에 메일·코드·세션·IP 없음 | `test_smtp_mail.py`(DEBUG caplog), 12장 로그 테스트 |
| 비용 드는 호출 | 메일. 테스트는 `fake`, `smtp`는 `smtplib.SMTP`를 바꿔 끼움. 실제 발송 없음 | 기본 테스트 |
| 여러 파드, 운영 DB 경합 | 횟수·세션·코드가 DB에 있어 공유, 메모리 상태 없음. 경합은 8.2 | `pg` 테스트 |
| 접근 로그 | 메일·코드는 POST 본문이라 경로·질의에 없음. uvicorn은 쿠키를 안 남김 | `test_auth_logs_have_no_secret_values` |
| 되돌리기 | `AUTH_MODE=header`면 쿠키·세션 무시, 테이블은 남김. IP 제한이 있을 때만 안전(설계 5장 바) | 기존 테스트 전체 |
| 공개 인터넷 | 여전히 금지(POL-21). 설계 7장 1~5번의 앱 쪽만 채움 | 해당 없음 |

## 12. 로그 (POL-17)

로거 `app.auth`, 한 줄: `auth event=<code_request|verify|logout|logout_all|link> result=<sent|rate_limited_email|rate_limited_ip|mail_failed|ok|invalid> user_id=<id 또는 -> count=<끊은 수, logout_all만>`. `code_request`는 user_id `-`(계정 조회 안 함).

남기지 않는 것: 메일, 코드, 세션 값, 쿠키, 클라이언트 IP, 해시 값. 요청 로그의 `user_id`는 세션으로 정한 값(POL-17 범위 안). 테스트: 아는 메일·코드·쿠키·IP 문자열이 caplog 전체(DEBUG)에 없음.

## 13. AC → 테스트 매핑

`tests/allure_support.py` `JIRA_KEYS`에 `"AC28": "KAN-64"`(A1b). 실행 위치: 표시 없으면 로컬·CI, `pg`는 CI(`TEST_PG_URL` 있을 때 로컬도), `ui`는 맥북 로컬(T-1)·CI. 세션 모드 픽스처(예시): `Settings(auth_mode="session", auth_secret="x"*32, mail_provider="fake")`, `TestClient(app, base_url="https://testserver")`, 주입 시계 `FixedClock`.

| AC | 준비 | 실행 | 기대 | 위치 | PR |
| --- | --- | --- | --- | --- | --- |
| AC28-1 | 계정 있는 메일·없는 메일 | 각각 코드 요청 | 둘 다 202 같은 본문, 가짜 메일에 6자리 코드, DB에 메일·코드 원문 없음(64자 16진) | `tests/acceptance/test_ac28_login.py` | A2a-2 |
| AC28-2 | 코드 받음 | 맞는 코드로 `verify` | 200, `Set-Cookie`에 `HttpOnly`·`Secure`·`SameSite=Lax`, 이후 `GET /v1/conversations`가 그 user_id로 200 | 같은 파일 | A2b |
| AC28-2 | 시계 10분 넘김 / 틀린 코드 5번 / 새 코드 받은 뒤 앞 코드 | `verify` | 400 `LOGIN_CODE_INVALID`(5번 뒤에는 맞는 코드도) | 같은 파일 | A2b |
| AC28-2 | 같은 메일로 1시간 안에 5번 | 6번째 요청 / 시계 1시간 넘긴 뒤 | 429 `LOGIN_RATE_LIMITED` / 다시 202 | 같은 파일 | A2a-2 |
| AC28-3 | 세션 모드 | 쿠키 없이 `X-User-Id`만 / 만료(마지막 사용 뒤 30일) 쿠키 | 401 `UNAUTHORIZED` | `tests/api/test_auth_session.py` | A1b |
| AC28-3 | 로그인 → 시계 29일 → 요청 → 시계 다시 29일 | 요청 | 둘 다 200(첫 요청이 갱신). 로그인 뒤 요청 없이 30일이면 401 | 같은 파일 `test_sliding_expiry` | A1b |
| AC28-4 | 두 기기(쿠키 둘) 로그인 | 한쪽 `logout` / `logout-all` | 그 세션만 401 / 둘 다 401, 응답 204, 쿠키 `Max-Age=0` | `test_ac28_login.py` | A2b |
| AC28-5 | 기본 설정 | 기존 전체 테스트 | 그대로 통과(바뀐 테스트 없음), `/health` 본문 그대로, `/v1/auth/code` 404 | 기존 묶음 + `test_auth_session.py` | A1b |
| AC28-5 | `AUTH_MODE=bogus` / 세션 모드인데 `AUTH_SECRET` 없음 | 앱 만들기 | 시작 실패, 오류 문장에 설정 이름만(값 없음) | `tests/unit/test_auth_config.py` | A1b |
| AC28-6 | 헤더 모드로 `alice` 데이터(대화·할 일·알림·통화 기록) | 스크립트 `--apply` → 세션 모드 앱에서 그 메일로 로그인 | 같은 대화·할 일·알림·통화 기록이 보임, 스크립트 출력에 메일 없음 | `tests/acceptance/test_ac28_6_link_account.py` | A3 |
| AC28-6 | 로그인 전 과정 | 코드 요청·확인·로그아웃 | 로그에 메일·코드·세션 값 없음(12장) | `tests/api/test_auth_logs.py::test_auth_logs_have_no_secret_values` | A2b |
| AC28-7 | 세션 모드 화면, 로그인 안 됨, `localStorage`에 `aibo.userId` | 페이지 열기 → 로그인 | 로그인 창에 AI 고지·이용 안내 열기 보임, 로그인 뒤 `aibo.userId` 없음 | `tests/ui/test_ac28_login_screen.py` (`ui`) | S |

그 밖의 테스트: `tests/unit/test_auth_rules.py`(메일 형식 경계: 빈 값, 공백만, 255자, `@` 둘, 코드 `12345`·`1234567`·`12a456`), `tests/api/test_auth_code.py`(IP 한도, `MAIL_UNAVAILABLE` 뒤 그 코드 무효, `CLIENT_HEADER_REQUIRED` 403, 모르는 필드 무시), `tests/api/test_auth_races_pg.py`(8.2), `tests/unit/test_smtp_mail.py`.

**기존 테스트 영향 (I-28)**: `tests/api/test_auth.py`, `tests/api/test_health.py`, `tests/ui/test_ac14_ai_notice.py`(ID 입력 창)는 헤더 모드 기본이라 **바뀜 없음**. PR S의 `X-Aibo-Client` 추가로 요청 헤더를 정확히 대조하는 화면 테스트가 있으면 **준비만 바뀜**(Dev가 찾아 PR 본문에 적음).

## 14. 비기능

세션 확인은 요청마다 PK 조회 둘(세션, 계정), 갱신 쓰기는 세션당 1시간에 1번 이하(`test_sliding_expiry`에서 셈). 모든 AC는 외부 키·메일 서비스 없이 돈다. 실행 명령은 기존과 같다.

## 15. Dev 작업 순서와 PR 분할 계획

크기는 테스트를 뺀 `app/` 줄(추가+삭제), 인증·세션은 새 영역이라 ×1.5(I-50). 계획서의 A1(약 180)·A2(약 220)를 층별로 다시 재니 A1 약 318(×1.5 477), A2 약 489(×1.5 734)라 400을 넘어 **아래 여섯으로 나눴다**(계획서 "계획 PR" 표 변경 제안). 크기 예외 없음. 모두 중간 PR(D-4), 화면은 공용 마지막 PR S. T-4: 새 영역이라 A1a~A2b는 QA·리뷰를 따로 한다.

| PR | 담는 것 | 층별 예상 | 합계 | ×1.5 | 마이그레이션 | T-4 |
| --- | --- | --- | --- | --- | --- | --- |
| A1a | accounts·sessions ORM, 마이그레이션(세 테이블), 포트, 저장소, 저장소 테스트 | ORM 30, 마이그레이션 45, 포트 25, 저장소 45 | 약 145 | 218 | **0014_accounts_sessions** | 아니오(새 영역) |
| A1b | 스위치·시작 검사, 해시 규칙, 세션 결정·갱신·끊기 서비스, deps·쿠키·미들웨어, `/health` 칸, `CLIENT_HEADER_REQUIRED`, `JIRA_KEYS`, AC28-3·AC28-5 테스트 | 설정 25, 에러 8, 규칙 25, 서비스 50, deps·쿠키 50, 조립·health 15 | 약 173 | 260 | 없음 | 아니오 |
| A2a-1 | 메일 포트, `fake`·`smtp`, 메일 설정·시작 검사, `test_smtp_mail.py` | 설정 25, 포트 15, 어댑터 70, 조립 15 | 약 125 | 188 | 없음 | 아니오 |
| A2a-2 | 메일·코드 규칙, login_codes ORM·저장소, `request_code`, `POST /v1/auth/code`, 에러 둘, AC28-1·AC28-2(6번째) | 에러 14, 규칙 30, ORM 18, 저장소 45, 서비스 45, 라우터 25 | 약 177 | 266 | 없음 | 아니오 |
| A2b | `verify`(계정·경합), 세션 발급, logout·logout-all·me, `LOGIN_CODE_INVALID`, `app.auth` 로그, `pg` 경합 테스트 | 에러 7, 규칙 10, 서비스 85, 저장소 20, 라우터 55, 로그 10 | 약 187 | 281 | 없음 | 아니오 |
| A3 | `scripts/link_account.py`(약 110), `docs/deploy.md` 사용법, AC28-6 테스트 | 앱 0 | 0 | — | 없음 | 예(앱 0줄, 화면 아님. 리뷰는 7장 표 대조) |
| S 몫 | 9장 | 화면 약 120 | 120 | — | 없음 | 아니오(화면) |

- 순서: A1a → A1b → A2a-1 → A2a-2 → A2b → A3 → (다른 트랙과 함께) S. A2a-1은 A1b와 따로 갈 수 있다.
- A2b는 ×1.5가 280을 넘어 나눌 곳을 적는다(I-50): A2b-1 `verify`·계정·세션 발급·`LOGIN_CODE_INVALID`·`pg` 테스트 / A2b-2 logout·logout-all·me·로그. 커밋도 이 경계로.
- 정책서 8장 표 갱신(4.8)은 그 에러를 넣는 PR에서 한다. 마이그레이션은 A1a 하나뿐이고, 다른 트랙이 먼저 0014를 쓰면 A1a가 번호를 다시 받는다(I-49, 리드 확인).
- Dev는 PR마다 repo `CLAUDE.md`·`README.md`·skill 갱신 규칙과 `docs/token-efficiency.md` 2장을 따른다.

## 16. AC보다 넓은 동작 (G2에서 고름)

모두 세션 모드에만 해당, 헤더 모드·AC는 그대로: ① 고정 헤더 요구와 403 `CLIENT_HEADER_REQUIRED`(4.1) ② IP당 한도(3장) ③ 새 코드가 앞 코드를 무효로(3장) ④ 코드 형식 오류는 400이고 횟수에 안 셈 ⑤ 보내기 실패도 횟수에 셈(4.2) ⑥ 처음 보는 메일이면 새 계정(SQ-1) ⑦ 메일 소문자 정규화 ⑧ 1시간 단위 세션 갱신과 쿠키 다시 보냄 ⑨ 세션 없는 `logout`도 204 ⑩ `/v1/auth/me`, `/health`의 `auth_mode` ⑪ 헤더 모드에서 인증 API 404 ⑫ 24시간 뒤 행 지우기(SQ-5) ⑬ "모든 기기에서 로그아웃" 전 화면 안 확인.

## 17. 미결 사항과 결정 기록

| SQ | 질문 | 기본값 | 누가 |
| --- | --- | --- | --- |
| SQ-1 | 처음 보는 메일도 계정을 만들까 | 만든다(IP 제한 아래). 허용 목록은 공개 전 다시 | 리드 ①(설계 6장 메모와 맞춤) |
| SQ-2 | 세션 모드에서 `X-User-Id` 헤더 | 무시(400 아님, 쿠키로만) | 리드 ②(설계 열린 질문 2) |
| SQ-3 | IP당 한도 값, ALB 뒤 IP 신뢰 | 시간당 20, `request.client.host` | 리드 ②(값) / 사람 확인(IP, 11장) |
| SQ-4 | 로그아웃 때 그 브라우저 푸시 등록 | 지우지 않음(POL-66 그대로) | 리드 ②(설계 열린 질문 7) |
| SQ-5 | 코드·끝난 세션 행 보관 | 24시간 뒤 지움 | **사람 결정 2026-12-20 G2 "기본값대로"** (POL-69) |
| SQ-6 | 세션 모드 401 문구 | "로그인이 끝났어요. 다시 로그인해 주세요." | 리드 ①(설계 5장 다 문구) |
| SQ-7 | 동시 코드 요청으로 시간당 5번을 조금 넘는 것 | 받아들임 | 리드 ② |
| SQ-8 | 실제 발송 수단 | `smtp`. 서비스 고르기·도메인 인증은 사람 준비(Q-50, 사람 할 일 표에 있음) | 리드 ②(방식) |

사람만 정할 제품 결정은 없다. 사람 확인 둘(HTTPS, ALB 뒤 IP)은 운영 전환 전이라 개발을 막지 않는다.

| 날짜 | 결정 | 누가 |
| --- | --- | --- |
| 2026-12-20 | spec 초안 | Spec Agent |
