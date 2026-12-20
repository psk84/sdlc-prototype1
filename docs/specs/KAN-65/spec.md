# KAN-65 사용량 원장과 오늘 남은 메시지 기술 spec

작성: Spec Agent · 2026-12-20 · 작업: KAN-65 스프린트 7 트랙 B (F25, S29 `AC29-1`~`AC29-5`) · 입력: docs/planning/01-policy.md (POL-8·16·17·39·47·48·60·65·66·70, 8장 에러 표), docs/planning/01-requirements.md (F25, S29, Q-52), docs/design/usage-ledger-r12.md, docs/sprints/sprint7-plan.md (G1 결과, 계획 PR 표), 기존 코드(`chat_service._check_daily_limit`, `repositories.SqlMessageRepository.count_user_messages`, `push_notifier.py`, `jobs/reminder_job.py`, `time_utils.py`, `config.py`, `container.py`, `main.py`, `orm.py`, 마이그레이션 `0001`~`0013`)

이 문서는 기존 spec(KAN-4, KAN-13, KAN-46, KAN-53, KAN-54, KAN-56)에 **더하는 부분만** 적는다. 클래스 이름, 메서드 시그니처, 코드 조각은 **예시**다(I-34). 지켜야 하는 것은 API 계약, 테이블, 숫자 규칙, 로그 문구, AC 매핑이다.

## 0. 이 spec을 만든 방법 (추적)

| 입력 | 이 spec에서 쓴 곳 |
| --- | --- |
| G1 (2026-12-20 19:48 KST, 사람 "추천대로") Q-52: 사용자에게는 오늘 남은 메시지 수만, 토큰·비용은 운영자용 | 5장 API, 9장 스크립트 |
| POL-70 원장(하루 단위 다시 계산, 메시지·입력·출력·통화·푸시 수, 단가는 환경 변수, 보관 기간 미정) | 3장, 4장, 6장, 9장 |
| POL-16 하루 100개, 한국 자정, 429 문구 | 5장, 10장(화면) |
| POL-48 답변별 사용량 저장, 연습 모드 0 | 4.1 |
| 설계 `usage-ledger-r12.md` 2장 방법 B, `kind` 셋, 7장 크기 | 4장, 3.2 (바뀐 점: 원가를 테이블에 두지 않음, `kind`를 넷으로) |
| 마지막 번호 확인 (I-37) | main 마이그레이션 마지막은 `0013_call_access_logs`(`tests/unit/test_migrations.py` `HEAD`). `0014_accounts_sessions`는 KAN-64 A1a, 이 spec은 **`0015_usage_daily`** (리드 배정, I-49) |
| 정해야 했는데 입력에 없던 것 | 16장 SQ-1~SQ-7, 15장 AC보다 넓은 동작 |

## 1. 결정 요약

| 항목 | 결정 | 이유 |
| --- | --- | --- |
| 원장 테이블 | `usage_daily` 한 장, 기본 키 (`user_id`, `day_kst`, `kind`). 숫자만 담고 내용·번호·비용은 없다 | POL-70, POL-17 취지, 설계 2장 |
| `kind` | `llm`, `call_practice`, `call_real`, `push` | 설계는 `call` 하나였으나 트랙 E(실제 통화)가 같은 스프린트에 들어와 원가 계산에 모드 구분이 필요(SQ-2) |
| 채우는 법 | `llm`·`call_*`은 간격 작업이 "어제와 오늘"(한국 날짜)을 **다시 계산해 덮어쓴다**(멱등). `push`는 보낸 직후 **원자적 더하기**(다시 계산하지 않음) | 설계 방법 B. 푸시 보낸 수는 다른 곳에 저장되지 않아 다시 계산할 원천이 없다 |
| 집계 질의 | 한국 날짜 하나씩 UTC 반열린 구간 `[시작, 끝)`으로 `COUNT`·`SUM`. 방언별 날짜 함수 없음 | `AC29-5` SQLite = PostgreSQL |
| 남은 메시지 | **원장이 아니라** 하루 한도 검사와 같은 질의(`count_user_messages`)로 그때 계산 | 원장은 작업 간격만큼 늦다. 429와 같은 숫자여야 한다 |
| 사용자 API | `GET /v1/usage/today` → `limit`, `remaining`, `resets_at`. 토큰·비용 칸 없음 | Q-52, `AC29-2`·`AC29-4` |
| 비용 어림 | `scripts/usage_cost.py`만. 단가·환율은 환경 변수, **기본값 없음** | `AC29-4`, 설계 열린 질문 4 |
| 새 HTTP 에러 | 없음 | 기존 `UNAUTHORIZED`·`INTERNAL_ERROR`만 |
| PR | B1 하나(약 310줄) + 화면은 공용 마지막 PR S | D-9, D-10 |

## 2. 바뀌는 파일 (B1)

| 파일 | 무엇 |
| --- | --- |
| `app/domain/models.py` | `UsageKind`, `UsageDayRow`, `TodayUsage` (예시 3.1) |
| `app/application/ports.py` | `UsageLedgerRepository`, `UnitOfWork.usage` |
| `app/application/usage_service.py` (새) | `UsageService`: `today(user_id)`, `recompute(days)`, `run_due()` |
| `app/application/push_notifier.py` | 사용자별 `SENT` 수를 모아 `usage.add_push` (6.3) |
| `app/adapters/outbound/persistence/orm.py`, `repositories.py` | `UsageDailyRow`, `SqlUsageLedgerRepository`, 메시지·통화 집계 메서드 |
| `app/adapters/outbound/persistence/migrations/versions/0015_usage_daily.py` (새) | 테이블·색인 |
| `app/adapters/inbound/http/routers.py`, `schemas.py` | `GET /v1/usage/today`, `UsageTodayOut` |
| `app/config.py`, `app/container.py`, `app/main.py` | `USAGE_LEDGER_INTERVAL_SECONDS`, 서비스 조립, 원장 작업 |
| `scripts/usage_cost.py` (새, `app/` 밖) | 운영자 원가 어림, 지난 날 채우기 |
| `docs/planning/01-policy.md` | 바꾸지 않음(POL-70 그대로) |

## 3. 도메인 모델

### 3.1 값 (예시)

```python
class UsageKind(StrEnum):
    LLM = "llm"
    CALL_PRACTICE = "call_practice"
    CALL_REAL = "call_real"
    PUSH = "push"

@dataclass(frozen=True)
class UsageDayRow:          # 원장 한 줄
    user_id: str
    day_kst: date
    kind: UsageKind
    units: int              # 아래 3.2
    seconds: int            # call_* 만, 나머지 0
    input_tokens: int       # llm 만, 나머지 0
    output_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int

@dataclass(frozen=True)
class TodayUsage:           # 사용자 응답
    limit: int
    remaining: int
    resets_at: datetime     # UTC, 다음 한국 자정
```

### 3.2 숫자의 정의

| `kind` | `units` | `seconds` | 토큰 칸 | 근거 |
| --- | --- | --- | --- | --- |
| `llm` | 그날 **사용자 메시지 수**(`role = 'user'`). 한도(POL-16)가 세는 것과 같은 행 | 0 | 그날 비서 답변(`role = 'assistant'`) 네 칸의 합, NULL은 0 | POL-48·70 |
| `call_practice` / `call_real` | 그날 끝난 통화 수: `status = 'ENDED'`, `placed_at IS NOT NULL`, `ended_at`이 그 한국 날짜 안. 모드 `PRACTICE` → `call_practice`, 그 밖의 모드 → `call_real` | `started_at`이 있으면 `ended_at - started_at`의 초(버림), 없으면 0. 합 | 0 | POL-60·65, 설계 4장 |
| `push` | 그날 보낸 푸시 중 `SENT` 결과 수(등록 하나당 1) | 0 | 0 | POL-66 |

- 하루는 한국 날짜다. 날짜 경계를 넘는 통화는 끝난 날에 센다.
- 알림 메시지(`role = 'notice'`), 승인 결정, 실패한 턴(POL-8), 동시 전송 거절(POL-39)은 어디에도 세지 않는다(지금 저장되지 않음).
- 모든 칸은 0 이상 정수. 그날 값이 모두 0인 `kind`는 행을 만들지 않는다.

## 4. 원장 다시 계산 (`UsageService.recompute`)

### 4.1 흐름

1. 창: 주입 시계 `now`의 한국 날짜 `today`와 `today - 1`. 날짜마다 `kst_day_bounds_utc`로 UTC `[start, end)`.
2. 날짜마다 **쓰기 트랜잭션 하나**:
   - `messages.usage_by_user(start, end)` (예시 질의)
     ```sql
     SELECT user_id,
            SUM(CASE WHEN role = 'user' THEN 1 ELSE 0 END)                         AS user_messages,
            SUM(CASE WHEN role = 'assistant' THEN COALESCE(usage_input_tokens,0) ELSE 0 END) AS input_tokens,
            -- output / cache_read / cache_write 도 같은 꼴
     FROM messages
     WHERE role IN ('user','assistant') AND created_at >= :start AND created_at < :end
     GROUP BY user_id
     ```
   - `calls.ended_between(start, end)` → (`user_id`, `mode`, `started_at`, `ended_at`) 목록. 초 계산과 묶기는 파이썬(방언 날짜 뺄셈을 쓰지 않음).
   - 결과를 `UsageDayRow`로 만들어 `usage.upsert_many(rows, now)`: `INSERT … ON CONFLICT (user_id, day_kst, kind) DO UPDATE SET` 모든 숫자 칸 = 새 값, `updated_at = now`. 방언별 `insert`는 기존 `save_settings`와 같은 고르기(`pg_insert`/`sqlite_insert`).
3. 커밋. 날짜 하나가 실패하면 그 날짜만 되돌리고 예외를 올린다(다음 회차에 다시).
4. 로그 한 줄(12장).

- `push` 행은 읽지도 쓰지도 않는다.
- 원천 행이 사라진 경우(지금은 메시지·통화를 지우는 길이 없음) 남은 원장 행은 지우지 않는다. 지우는 기능이 생기면 다시 정한다(15장 W-3).
- `recompute(days)`는 날짜 목록을 받는다. 작업은 위 이틀, 스크립트 `--recompute`는 정한 기간(9장).

### 4.2 작업 (`run_due`)

- 기존 `ReminderJob` 꼴로 **따로 하나** 돈다: `ReminderJob(usage_service, settings.usage_ledger_interval_seconds, name="usage-ledger-job", label="usage ledger job", logger_name="app.usage")`. 간격 0이면 켜지 않는다(테스트 기본).
- 시작하면 바로 한 번 돌고(어제 몫을 채움), 그 뒤 간격마다.
- 파드가 여럿이면 각자 돈다. 덮어쓰기라 결과가 같다(7장 경합 ①).

### 4.3 지난 날 채우기

배포 전 날짜, 작업이 멈췄던 날짜는 운영자가 `scripts/usage_cost.py --recompute --from … --to …`로 채운다(9장). 앱이 스스로 이틀보다 오래된 날을 고치지 않는다.

## 5. API 계약

### 5.1 `GET /v1/usage/today`

- 사용자: 기존 `UserId` 의존성(`X-User-Id`, POL-1). KAN-64 A1b의 세션 모드가 들어오면 같은 의존성이 쿠키로 정하므로 이 라우터는 바뀌지 않는다.
- 질의 문자열: 받지 않는다. 와도 무시한다(기존 GET과 같음).
- 200 응답(예: 시계 2026-12-20 10:00 KST, 오늘 30개, `DAILY_MESSAGE_LIMIT=100`):

```json
{"limit": 100, "remaining": 70, "resets_at": "2026-12-20T15:00:00Z"}
```

| 칸 | 규칙 |
| --- | --- |
| `limit` | `DAILY_MESSAGE_LIMIT` |
| `remaining` | `max(0, limit - count_user_messages(user, 오늘 [start, end)))`. 한도 검사(`_check_daily_limit`)와 같은 메서드·같은 경계 |
| `resets_at` | 오늘 한국 날짜의 `end`(= 다음 날 00:00 KST)를 기존 `_iso_utc` 꼴(`Z`)로 |

- 응답에 그 밖의 칸을 두지 않는다. 특히 토큰, 비용, 원장 행, 다른 사용자 값(`AC29-4`, `AC29-2`).
- 다른 사용자의 값을 고를 방법이 없다(경로·질의에 사용자 칸 없음).
- 읽기 트랜잭션 하나. 원장 테이블을 읽지 않는다.

| 상황 | 응답 |
| --- | --- |
| 헤더 없음·형식 틀림 | `UNAUTHORIZED` 401 (기존) |
| DB 오류 | `INTERNAL_ERROR` 500 (기존) |
| 다른 메서드 | `METHOD_NOT_ALLOWED` 405 (기존 POL-24) |

### 5.2 기존 API

바뀌지 않는다. 메시지 보내기 응답에 남은 수를 넣지 않는다(화면이 5.1을 다시 읽음, 10.2). 이유: 동기·스트리밍 두 응답 계약과 기존 테스트를 건드리지 않음(15장 W-1).

## 6. 핵심 흐름

### 6.1 남은 메시지 조회

`UsageService.today(user_id)`: 읽기 UoW → `kst_day_bounds_utc(now)` → `messages.count_user_messages` → `TodayUsage`. 실패는 그대로 올려 500.

### 6.2 다시 계산

4.1. 트랜잭션은 날짜당 하나, 롤백 범위는 그 날짜의 `llm`·`call_*` 행.

### 6.3 푸시 수 더하기 (`PushNotifier.send`)

- 생성자에 `clock: Clock | None = None`을 더한다. `None`이면 원장에 쓰지 않는다(기존 테스트가 그대로 돈다). `container.py`는 늘 시계를 넘긴다.
- 보내는 동안 사용자별 `SENT` 수를 센다. 모두 보낸 뒤, 0보다 큰 사용자마다 쓰기 UoW 하나에서 `usage.add_push(user_id, kst_today(now), n, now)`:
  `INSERT … VALUES (…, units = :n) ON CONFLICT (user_id, day_kst, kind) DO UPDATE SET units = usage_daily.units + excluded.units, updated_at = excluded.updated_at`.
- 더하기가 실패하면 경고 로그 한 줄(12장)을 남기고 넘어간다. `PushRunResult`와 푸시 발송 결과는 바뀌지 않는다.
- 보내기 전에 쓰지 않는다(보낸 것만 센다). 사용자 한 명의 더하기 실패가 다른 사용자를 막지 않는다.

## 7. 저장소

### 7.1 테이블 `usage_daily` (`0015_usage_daily`)

| 칼럼 | 형 | 제약 |
| --- | --- | --- |
| `user_id` | String(64) | PK |
| `day_kst` | Date | PK |
| `kind` | String(16) | PK, 3.1 넷 중 하나(DB 제약 없음, 앱에서 검사) |
| `units`, `seconds`, `input_tokens`, `output_tokens`, `cache_read_tokens`, `cache_write_tokens` | BigInteger | NOT NULL, server_default `0` |
| `updated_at` | `UtcDateTime` | NOT NULL |

- 색인: `ix_usage_daily_day (day_kst)` (스크립트의 기간 읽기).
- 외래 키 없음(원장은 메시지·대화보다 오래 둘 수 있게, 설계 2장).
- `down_revision`은 KAN-64 A1a의 `0014_accounts_sessions`. 다운그레이드는 테이블을 지운다.
- 기존 색인으로 충분: 메시지 집계는 `ix_messages_user_role_created`, 통화는 `ix_calls_status_ended (status, ended_at)`.

### 7.2 경합 (I-43)

| # | 경합 꼴 | 기대 동작 | PostgreSQL에서 확인 |
| --- | --- | --- | --- |
| ① | 두 파드가 같은 날짜를 동시에 다시 계산 | 둘 다 성공, 행 값은 원천 기준 같은 값. 오류·중복 없음 | 예: `tests/api/test_usage_ledger_pg.py::test_concurrent_recompute_same_day` (`pg`) |
| ② | 두 파드가 같은 사용자·날짜에 푸시 수를 동시에 더함 | 합이 정확(잃어버린 더하기 없음) | 예: `…::test_concurrent_add_push_sums` (스레드 2 × 50번 → 100) |
| ③ | 다시 계산과 푸시 더하기가 같은 사용자·날짜 | 다른 `kind` 행이라 겹치지 않음. 다시 계산은 `push` 행을 건드리지 않음 | SQLite 테스트로 충분(행이 다름): `test_ac29_usage_ledger.py::test_recompute_keeps_push` |
| ④ | 남은 수 조회와 전송이 동시 | 조회는 읽기만. 하나 늦은 값이 나올 수 있고 화면이 전송 뒤 다시 읽어 맞춘다(10.2) | 해당 없음(쓰기 없음) |

CI `pg` 작업은 이미 있다(`.github/workflows/ci.yml` `pg`, `TEST_PG_URL`).

## 8. 시계·시간대

- 모든 "지금"은 주입 시계(`Clock`)에서. 한국 날짜와 경계는 `time_utils.kst_today`, `kst_day_bounds_utc`.
- 테스트는 고정 시계로 경계를 재현: 2026-12-19 23:59:59 KST(= 14:59:59Z)의 메시지는 19일, 2026-12-20 00:00:00 KST(= 15:00:00Z)는 20일.
- `resets_at`: 2026-12-20 어느 시각이든 `2026-12-20T15:00:00Z`.

## 9. 운영자 원가 스크립트 `scripts/usage_cost.py`

```
uv run python scripts/usage_cost.py --month 2026-12 [--user ID] [--recompute --from 2026-12-01 --to 2026-12-19]
```

- `DATABASE_URL`로 앱과 같은 DB에 붙는다. 앱 서비스(`UsageService.recompute`)를 그대로 써서 `--recompute` 기간을 먼저 채운다(같은 계산 경로).
- 출력(사용자별 한 줄, 표준 출력): 월, `user_id`, 메시지 수, 네 토큰 칸, 연습 통화 수, 실제 통화 수·분, 푸시 수, 어림 원가(원, 정수 반올림). 마지막에 합계 줄.
- 원가 식(설계 5장, 인프라 몫·기본료는 빼고 표시만):
  `원가 = (입력×P_in + 출력×P_out + 캐시읽기×P_cr + 캐시쓰기×P_cw) / 1,000,000 × 환율 + 실제통화초/60 × 분당단가`. 연습 통화는 0원(POL-65), 푸시 0원.
- 단가 환경 변수(11장)는 **기본값이 없다.** 하나라도 없으면 종료 코드 2와 빠진 이름만 출력(값은 출력하지 않음). `--recompute`만 줄 때는 단가가 없어도 돈다.
- 사용자 API·화면·로그 어디에도 원가를 내지 않는다(`AC29-4`).
- 스크립트는 운영자 전용이라 `user_id`를 표준 출력에 쓴다. 로그 파일로 보내지 않는다.

## 10. 화면 — PR S에 들어감

> 이 장은 공용 마지막 화면 PR **S**(D-10, 계획서)에 들어간다. B1에는 화면 코드가 없다. 같은 PR S의 다른 화면(로그인, 통화 기록 칸)은 KAN-64·KAN-62/66 spec이 정하고, 공용 파일(`index.html`, `api.js`, `messages.js`, `state.js`)의 합치기는 PR S 작성자가 한다(I-34).

### 10.1 표시

| 무엇 | 규칙 |
| --- | --- |
| 자리 | 입력창 아래 막대(`.composer-bar`)의 글자 수(`#char-count`) 옆에 `<span id="remaining-count" data-testid="remaining-count">` |
| 문구 | `remaining > 0`: `오늘 남은 메시지 {remaining}개` (숫자는 `toLocaleString("ko-KR")`, 예 `1,000`) |
| 0일 때 | `messages.js`의 `DAILY_LIMIT_EXCEEDED` 문구를 **그대로** 보인다(새 문구 없음, POL-16 8장 표와 같은 문장). 보내기 단추는 지금처럼 동작(눌러서 429를 받으면 기존 안내) |
| 읽기 전·실패 | 비워 둔다(`hidden`). 실패 안내를 띄우지 않는다(메시지 보내기를 막지 않음) |
| 상태 조건 (I-23) | 채팅 보기에서만 보인다. 사용자 ID가 없으면(`state.userId === null`) 숨김. 세션 모드는 로그인 뒤 KAN-64 9.4대로 `state.userId`가 정해진다 |

### 10.2 상태를 바꾸는 동작 → 다시 읽는 목록 (I-30)

| 동작 | 다시 읽는 것 |
| --- | --- |
| 화면 시작·사용자 ID 정함/바꿈(`state.generation` 바뀜) | `GET /v1/usage/today` |
| 메시지 보내기 끝(`done`, 끊긴 뒤 저장 확인, 스트림 안 오류, 스트림 전 오류 모두) | 같음 |
| `DAILY_LIMIT_EXCEEDED`(429) 받음 | 다시 읽지 않고 바로 0 표시 |
| 승인 결정, 할 일 바꾸기, 대화 바꾸기 | 다시 읽지 않음(한도에 세지 않음, POL-16·43) |
| 한국 자정이 지남 | `resets_at`이 지난 뒤 처음 보낼 때 위 규칙으로 다시 읽힘. 따로 타이머를 두지 않음 |

### 10.3 경합 꼴 (I-30)

| 꼴 | 기대 동작 |
| --- | --- |
| (가) 남은 수 요청 둘의 응답 역순 | 요청마다 번호를 붙이고, 마지막으로 보낸 요청보다 앞선 응답은 버린다 |
| (나) 먼저 붙인 값을 늦게 온 응답이 덮음 | 429로 붙인 0 뒤에 그 전 요청의 응답이 오면 (가) 규칙으로 버린다 |
| (다) 편집 중 갱신 | 입력창 글자는 건드리지 않는다(표시 칸만 바꿈) |
| (라) 사용자 바꾼 직후 | 응답이 올 때 `state.generation`이 다르면 버린다(기존 `current()` 꼴) |

### 10.4 선택자·크기

- 테스트 선택자: `[data-testid=remaining-count]`.
- 어림: `api.js` +5, `state.js` +3, `view-chat.js` +30, `index.html` +1, `styles.css` +6 = 약 45줄(PR S 합계에 더함).

## 11. 환경 변수

| 이름 | 기본값 | 필수 | 쓰는 곳 |
| --- | --- | --- | --- |
| `USAGE_LEDGER_INTERVAL_SECONDS` | `3600` (≥ 0, 0이면 작업 끔) | 아니오 | 앱 |
| `DAILY_MESSAGE_LIMIT` | `100` (기존) | 아니오 | 앱 |
| `USAGE_PRICE_INPUT_PER_MTOK` | 없음 | 스크립트 원가 계산 때 예 | 스크립트 (달러/100만 토큰) |
| `USAGE_PRICE_OUTPUT_PER_MTOK` | 없음 | 같음 | 스크립트 |
| `USAGE_PRICE_CACHE_READ_PER_MTOK` | 없음 | 같음 | 스크립트 |
| `USAGE_PRICE_CACHE_WRITE_PER_MTOK` | 없음 | 같음 | 스크립트 |
| `USAGE_FX_KRW_PER_USD` | 없음 | 같음 | 스크립트 |
| `USAGE_CALL_KRW_PER_MIN` | 없음 | 같음 | 스크립트 (실제 통화 분당 원) |

- 단가는 앱 `Settings`에 두지 않는다(앱은 원가를 계산하지 않음). 스크립트가 직접 읽는다. 숫자가 아니거나 음수면 종료 코드 2와 이름만.
- 모델 이름은 어디에도 없다(칸별 단가만, POL-20). `.env.example`에 이름만 빈 값으로 더한다.

## 12. 로그

| 언제 | 수준 | 문구 (정확히) |
| --- | --- | --- |
| 다시 계산 한 회차 끝 | INFO | `usage ledger days=2 rows=<쓴 행 수> duration_ms=<정수>` (로거 `app.usage`) |
| 작업 예외 | WARNING | `usage ledger job error reason=<예외 이름>` (`ReminderJob` `label`로 나옴) |
| 푸시 수 더하기 실패 | WARNING | `usage push add failed reason=<예외 이름>` (로거 `app.push`) |
| `GET /v1/usage/today` | 기존 접근 로그 | 경로 `/v1/usage/today`, 상태, 시간. 응답 본문은 남기지 않음 |

남기지 않는 것: `user_id`(작업 로그), 토큰 수, 원가, 단가, `DATABASE_URL`.

## 13. AC → 테스트 매핑

`JIRA_KEYS`: `AC29 → KAN-65` (기존 `tests/allure_support.py` 표에 한 줄).

| AC | 준비 | 실행 | 기대 | 테스트 위치 | 실행 위치 |
| --- | --- | --- | --- | --- | --- |
| `AC29-1` | 고정 시계 2026-12-20 10:00 KST. alice: 19일 23:59:59 KST 메시지 쌍 1(사용량 10/20/30/40), 20일 00:00:00 KST 쌍 2. 끝난 연습 통화 1(90초). 가짜 푸시로 alice에게 2건 `SENT` | `recompute([19일, 20일])` 두 번 | 19일 `llm` units 1·토큰 10/20/30/40, 20일 `llm` units 2·토큰 합, `call_practice` units 1·seconds 90, `push` units 2. 두 번째 실행 뒤 모든 행 같음, `push` 그대로 | `tests/acceptance/test_ac29_usage_ledger.py` | 로컬 |
| `AC29-1` (작업) | 간격 0.05초로 `ReminderJob` 조립 | 시작 → 한 회차 | 행이 생기고 로그 `usage ledger days=2 rows=` | 같은 파일 `test_job_runs_and_logs` | 로컬 |
| `AC29-2` | alice 오늘 30개(+어제 5개), bob 오늘 50개 | alice로 `GET /v1/usage/today` | `{"limit":100,"remaining":70,"resets_at":"2026-12-20T15:00:00Z"}`. bob은 50 | `tests/acceptance/test_ac29_usage_today.py` | 로컬 |
| `AC29-2` 경계 | `DAILY_MESSAGE_LIMIT=3`, 3개 보냄 | 조회 → 한 개 더 보내기 | `remaining` 0, 보내기 429 `DAILY_LIMIT_EXCEEDED`(같은 숫자 기준) | 같은 파일 | 로컬 |
| `AC29-3` | 화면, 가짜 LLM, 한도 3 | 메시지 1개 보냄 → 2개 더 | 표시 `오늘 남은 메시지 2개` → … → 0이면 `DAILY_LIMIT_EXCEEDED` 문구와 같은 글자 | `tests/ui/test_ac29_remaining.py` (**PR S**) | CI `ui` / 맥북 로컬(T-1) |
| `AC29-4` | AC29-2 준비 | 조회 | 응답 키가 정확히 `{limit, remaining, resets_at}`, 본문에 `token`·`cost` 글자 없음 | `test_ac29_usage_today.py::test_no_tokens_or_cost` | 로컬 |
| `AC29-4` 스크립트 | 원장 행(입력 1,000,000, 출력 0…), 단가 env(입력 3, 환율 1400) | `usage_cost.py --month 2026-12` | alice 원가 `4200`. 단가 env 하나 빼면 종료 코드 2, 빠진 이름만 출력 | `tests/unit/test_usage_cost_script.py` | 로컬 |
| `AC29-5` | 같은 씨앗(경계 시각, NULL 사용량 행, 두 모드 통화)을 SQLite와 PG에 | 양쪽 `recompute` | 두 DB의 `usage_daily` 행 목록(정렬)이 같음 | `tests/api/test_usage_ledger_pg.py` (`pg`) | CI `pg` |
| 7.2 ①② | 위 표 | 스레드 동시 실행 | 위 표 | 같은 파일 | CI `pg` |

바뀌는 기존 테스트 (I-28):

| 테스트 | 바뀜 |
| --- | --- |
| `tests/unit/test_migrations.py` `HEAD` | 기대 바뀜: `0015_usage_daily` (0014는 A1a가 먼저 바꿈). `test_0015_adds_usage_daily_and_downgrade_drops_it` 추가 |
| `tests/unit/test_push_notifier.py` | 바뀌지 않음(`clock` 없이 만들면 원장에 쓰지 않음). 원장 더하기 테스트는 새로 추가 |
| `tests/unit/test_migrations_pg.py` | 준비만 바뀜(머리 번호) |
| 화면 테스트의 `.composer-bar` 스냅샷·배치(있으면) | 기대 바뀜: PR S에서 확인 |

## 14. 운영 환경에서 달라지는 것 (I-45)

| 항목 | 기대 동작 | 확인 방법 |
| --- | --- | --- |
| 여러 파드 | 원장 작업이 파드마다 돈다. 덮어쓰기라 결과 같음, 푸시 더하기는 원자적 | 7.2 ①② `pg` 테스트 |
| 운영 DB 격리 수준 | PostgreSQL 기본 READ COMMITTED에서 `ON CONFLICT DO UPDATE`가 행 잠금으로 차례를 지킴 | 7.2 `pg` 테스트. 운영 PG 주 버전은 사람 할 일(계획서 (d)) — 확인 못 함 |
| 백그라운드 스레드·DB 연결 | 작업은 회차마다 UoW를 열고 닫는다(기존 작업과 같음). 연결 풀 하나 더 쓰지 않음 | 코드 리뷰, `test_job_runs_and_logs` |
| 로그 수준 | DEBUG에서도 원장 작업은 숫자만 찍음. SQLAlchemy echo는 기존 설정 그대로(운영 INFO) | 12장, `test_ac29_usage_ledger.py::test_logs_have_no_user_id` |
| 비용이 드는 호출 | 없음(원장은 DB만). 실제 모델·통화 호출 없음 | 해당 없음 |
| 접근 로그의 질의 문자열 | 이 경로는 질의 문자열을 받지 않음 | 해당 없음 |
| 행 수 | 이틀치 메시지 집계는 `GROUP BY user_id` 질의 2번. 사용자 수천 명까지는 수백 ms 안 `[추정]` | 비기능 측정 없음, 회고에서 `duration_ms` 로그로 봄 |
| 배포 첫날 | 원장은 어제·오늘만 채워짐. 지난 달은 스크립트 `--recompute`로 사람이 채움 | 9장, 사람 할 일 |

## 15. AC보다 넓은 동작 (G2에서 고름)

| # | 동작 | 기본 |
| --- | --- | --- |
| W-1 | 남은 수를 메시지 응답에 넣지 않고 화면이 다시 읽음 | 다시 읽음 |
| W-2 | 응답에 `limit`도 둠(AC는 남은 수·다시 시작 시각만) | 둠 |
| W-3 | 원천 행이 없어져도 원장 행은 남김 | 남김 |
| W-4 | 남은 수 읽기 실패 때 화면은 칸을 숨기고 안내하지 않음 | 숨김 |
| W-5 | 연습/실제 통화를 원장에서 나눔 | 나눔 |

## 16. 미결 사항과 결정 기록

| # | 질문 | 기본값 | 누가 |
| --- | --- | --- | --- |
| SQ-1 | 원장 "메시지 수"를 사용자 메시지로 셀지 비서 답변으로 셀지 | 사용자 메시지(한도와 같은 기준). 실패 턴은 둘 다 저장되지 않아 지금은 같은 수 | 리드 ② |
| SQ-2 | 통화 `kind`를 모드별로 나눌지(설계는 `call` 하나) | `call_practice`·`call_real`로 나눔. 트랙 E의 모드 값이 `PRACTICE` 밖이면 모두 `call_real` | 리드 ② |
| SQ-3 | 다시 계산 간격 | 3600초, 창은 어제·오늘 | 리드 ② |
| SQ-4 | KAN-64 A3 연결 스크립트(옛 ID → 계정)가 `usage_daily.user_id`도 옮길지 | 옮길 것 없음. A3는 옛 user_id를 그대로 계정 키로 넣으므로(KAN-64 7장·8.1, 설계 6장 ㄴ) 원장 행이 그대로 이어진다. 그 메일이 이미 다른 user_id에 연결돼 있으면 A3가 거절(종료 코드 3) (G2 검토 수정) | 리드 ① |
| SQ-5 | 원장 보관 기간 | 정하지 않음, 지우지 않음(POL-70 그대로라 이번에 정할 것 없음) | 사람 (공개 전, 기획서 Q-54·P-1) |
| SQ-6 | 실패한 턴의 토큰을 원장에 넣을지 | 넣지 않음(지금 저장되지 않음, POL-48·70 그대로). 넣으려면 정책 바뀜이라 그때 사람 | 리드 ① (G2 검토 수정) |
| SQ-7 | 실제 통화 과금 시작이 연결(`started_at`)인지 신호(`placed_at`)인지 | `started_at`(KAN-66 5.1과 같음). 운영자 원가 어림에만 쓰임. 청구 기준 확인은 KAN-66 12장 점검 티켓 | 리드 ② (G2 검토 수정) |

결정 기록: (G2 뒤 이곳에 날짜와 함께)

## 17. Dev 작업 순서와 PR 분할 계획

| PR | 스토리 | 담는 것 | 층별 예상 `app/` 줄 (테스트 제외) | 합 | 마이그레이션 | 새 영역 (I-50) | QA·리뷰 (T-4) | 의존 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **B1** | KAN-65 (`AC29-1`,`2`,`4`,`5`) | 원장 테이블·다시 계산 작업·푸시 더하기·`GET /v1/usage/today`·`scripts/usage_cost.py` | 도메인 25 · 포트 20 · 서비스 70 · 저장소·마이그레이션 135(마이그레이션 35, ORM 20, 저장소 80) · 푸시 20 · 라우터·스키마 25 · 조립 15 | **약 310** (스크립트는 `app/` 밖, 약 90) | **`0015_usage_daily`**, `down_revision` = KAN-64 A1a의 `0014_accounts_sessions`. A1a가 먼저 merge되어야 한다. B1이 먼저 merge되면 리드가 B1을 `0014`로, A1a를 `0015`로 다시 번호 매김(I-49) | 아님(기존 집계·간격 작업 꼴) → 1.5배 없음 | **따로** (150줄 넘음) | 없음(코드상). 번호만 A1a |
| **S** (공용 마지막) | KAN-65 (`AC29-3`) + 다른 트랙 화면 | 10장 남은 메시지 표시 | 화면 약 45 (S 전체는 계획서 약 300) | — | 없음 | 아님 | 따로 (화면 PR) | B1 merge 뒤 |

- 커밋 순서(B1): ① 마이그레이션·ORM·저장소 → ② 서비스·작업 조립 → ③ 푸시 더하기 → ④ API → ⑤ 스크립트 → ⑥ `CLAUDE.md`·`README.md`·`docs/status/<브랜치>.md`(D-8·T-3 규칙대로 기록 표는 리드).
- 한 번 더 나눌 자리(I-41 참고, 310은 320 아래지만 예상 빗나감 1.4배를 생각해 미리): **B1a** = 커밋 ①②③(원장·작업·푸시, 약 245), **B1b** = ④⑤(API·스크립트, 약 65). 실제가 400을 넘으면 이 경계로 나누고 B1a가 중간 PR(D-4)이 된다.
- "실제 연결 전 점검" 티켓(I-60): 해당 없음(외부 연동·가짜 어댑터 없음).
- PR 본문에 `docs/token-efficiency.md` 2장을 따른다고 적는다.

## 18. 실행 명령

```
uv sync
uv run pytest tests/acceptance/test_ac29_usage_ledger.py tests/acceptance/test_ac29_usage_today.py tests/unit/test_usage_cost_script.py
TEST_PG_URL=postgresql+psycopg://… uv run pytest -m pg tests/api/test_usage_ledger_pg.py
uv run python scripts/usage_cost.py --month 2026-12
```

## 19. 기획 변경 제안 (G2 보고로, 기획서·정책서는 고치지 않음)

1. 기획서 S29 `AC29-1`의 "메시지 수"에 "(사용자 메시지, 한도와 같은 기준)"을 더한다(SQ-1).
2. 설계 `usage-ledger-r12.md` 2장 원장 표: `cost_estimate` 칼럼 삭제(원가는 스크립트만, `AC29-4`), `kind`를 넷으로(SQ-2), `seconds` 칼럼 추가. 변경 이력에 KAN-65 한 줄.
3. (G2 검토에서 뺌) KAN-64 spec은 바꿀 것 없음(SQ-4).
4. 계획서 계획 PR 표 B1 행에 마이그레이션 `0015`와 "A1a 뒤" 표시.
