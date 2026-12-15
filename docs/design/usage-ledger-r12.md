작성: Dev Agent · 2026-12-15 · 작업: KAN-53 (S23 `AC23-5`, 로드맵 R12, Q-33) · 입력: docs/specs/KAN-53/spec.md 11.2, docs/planning/01-policy.md (POL-8·16·17·18·43·47·48·51·62·65·66·67), docs/planning/01-requirements.md (F19, Q-33, R12, R14), docs/planning/04-ai-calling.md 5장, app/adapters/outbound/persistence/orm.py, app/adapters/outbound/persistence/migrations/versions/0006_message_usage.py, app/application/harness/loop.py, app/application/chat_service.py, app/adapters/outbound/persistence/repositories.py, app/application/time_utils.py, docs/specs/KAN-54/spec.md, docs/specs/KAN-56/spec.md

# 사용량 원장 R12 설계

이 문서는 설계와 제안이다. 원장 구현과 사용량 보기 화면은 다음 스프린트 이후다(F19, Q-33). 이번 스프린트에서 앱 코드(`app/`)는 바뀌지 않는다.

표시: `[확인]` 출처를 보고 확인한 사실, `[추정]` 어림, `[가정]` 계산을 위해 둔 값, `[확인 필요]` 확인하지 못한 것. 단가는 모델 이름 없이 칸별 단가로만 적는다(POL-20).

## 1. 지금 저장되는 것

POL-48대로 비서 답변마다 사용량을 `messages` 테이블에 함께 저장한다(마이그레이션 `0006_message_usage`) [확인].

| 칼럼 | 뜻 |
| --- | --- |
| `usage_input_tokens` | 캐시 밖 입력 토큰 |
| `usage_output_tokens` | 출력 토큰(생각 포함) |
| `usage_cache_read_tokens` | 캐시에서 읽은 입력 토큰 |
| `usage_cache_write_tokens` | 캐시에 쓴 입력 토큰 |

- 값이 있는 행은 비서 답변(`role = 'assistant'`)뿐이다. 사용자 메시지와 알림(`role = 'notice'`: 승인 결과, 리마인더, 아침 브리핑, 통화 요약)은 NULL이다 [확인: `orm.py` 주석, `chat_service.py`].
- 연습 모드(가짜 LLM)는 네 칸 모두 0이다(POL-48) [확인].
- 한 답변의 값은 그 턴에서 **성공한** LLM 호출의 합이다. 도구를 부르며 여러 번 돌면 모두 더한다(`harness/loop.py`의 `usage = usage + response.usage`) [확인].
- 모델이 안전상 이유로 거절한 답(POL-47)도 정해진 문장과 함께 사용량을 저장한다 [확인].

빠지는 것(정직하게):

| 빠지는 것 | 왜 | 영향 |
| --- | --- | --- |
| 실패한 턴 | POL-8: 시간 초과·오류면 사용자 메시지도 답변도 저장하지 않는다. 그 턴에서 이미 성공한 호출(도구 단계)의 토큰도 같이 사라진다 | 실제 청구보다 적게 보임 [추정] |
| 어댑터 안의 다시 시도(POL-47) 중 실패한 시도 | 실패한 시도는 사용량을 돌려주지 않는다. 스트림이 중간에 끊긴 시도는 일부 토큰이 청구됐을 수 있다 [확인 필요] | 적게 보임 |
| 서버 쪽 대체(`LLM_REFUSAL_FALLBACK`)로 다른 모델이 답한 호출의 단가 차이 | 토큰 수만 저장하고 어느 모델 단가인지 저장하지 않는다 | 원가 계산이 틀어질 수 있음 |
| 모델을 환경 변수로 바꾼 전후의 단가 차이 | 같은 이유 | 같음 |

또 사용자가 대화를 지우는 길이 지금 없어(POL-2~6) 메시지 행, 곧 사용량은 계속 남는다. 원장은 이것에 기대지 않게 만든다(2장 끝).

## 2. 하루·월 합계 만드는 법

하루 경계는 한국 시간이다(POL-16·18). 저장 시각 `created_at`은 시간대 없는 UTC 값이다(`UtcDateTime`) [확인]. 한국은 일광 절약 시간이 없어 `created_at + 9시간`의 날짜가 한국 날짜다.

PostgreSQL:

```sql
-- 하루 합계 (사용자, 한국 날짜)
SELECT user_id,
       CAST(created_at + INTERVAL '9 hours' AS DATE) AS day_kst,
       COUNT(*)                                     AS replies,
       COALESCE(SUM(usage_input_tokens), 0)         AS input_tokens,
       COALESCE(SUM(usage_output_tokens), 0)        AS output_tokens,
       COALESCE(SUM(usage_cache_read_tokens), 0)    AS cache_read_tokens,
       COALESCE(SUM(usage_cache_write_tokens), 0)   AS cache_write_tokens
FROM messages
WHERE role = 'assistant'
  AND created_at >= :start_utc AND created_at < :end_utc
GROUP BY user_id, CAST(created_at + INTERVAL '9 hours' AS DATE);

-- 월 합계: 날짜 대신 연-월
--   TO_CHAR(created_at + INTERVAL '9 hours', 'YYYY-MM') AS month_kst
```

SQLite(로컬·테스트):

```sql
SELECT user_id,
       date(created_at, '+9 hours') AS day_kst,
       COUNT(*) AS replies,
       COALESCE(SUM(usage_input_tokens), 0) AS input_tokens,
       COALESCE(SUM(usage_output_tokens), 0) AS output_tokens,
       COALESCE(SUM(usage_cache_read_tokens), 0) AS cache_read_tokens,
       COALESCE(SUM(usage_cache_write_tokens), 0) AS cache_write_tokens
FROM messages
WHERE role = 'assistant'
  AND created_at >= :start_utc AND created_at < :end_utc
GROUP BY user_id, date(created_at, '+9 hours');
-- 월: strftime('%Y-%m', created_at, '+9 hours')
```

- `:start_utc`, `:end_utc`는 한국 날짜 경계를 UTC로 바꾼 값이다(`time_utils.kst_day_bounds_utc`와 같은 계산) [확인].
- 한 사용자만 볼 때는 `user_id = :u`를 더하면 기존 색인 `ix_messages_user_role_created (user_id, role, created_at)`를 탄다 [확인]. 모든 사용자를 한 번에 묶는 질의는 날짜 범위를 하루·한 달로 좁혀 돌린다.
- 앱 코드로 옮길 때는 두 방언을 하나의 식으로 쓰기보다 SQLAlchemy에서 방언별 식을 고르거나, 범위로 읽어 파이썬에서 한국 날짜로 묶는다(행 수가 적은 지금은 충분) [추정].

원장 테이블 제안(이름 예 `usage_daily`):

| 칼럼 | 형 | 뜻 |
| --- | --- | --- |
| `user_id` | String(64) | 사용자 |
| `day_kst` | Date | 한국 날짜 |
| `kind` | String(8) | `llm`·`call`·`push` (4장) |
| `input_tokens`, `output_tokens`, `cache_read_tokens`, `cache_write_tokens` | BigInteger | `llm`만 값, 나머지는 0 |
| `units` | BigInteger | `llm`은 답변 수, `call`은 통화 초, `push`는 보낸 건수 |
| `cost_estimate` | Numeric | 계산 때의 단가로 만든 어림 원가(원). 단가표 판도 같이 남김(열린 질문 4) |
| `updated_at` | DateTime | UTC |

기본 키 (`user_id`, `day_kst`, `kind`). 월 합계는 이 표를 연-월로 더한다.

채우는 방법 비교:

| 방법 | 어떻게 | 좋은 점 | 나쁜 점 |
| --- | --- | --- | --- |
| A. 답변 저장 트랜잭션에서 같이 더하기 | 비서 답변을 저장하는 같은 트랜잭션에서 `INSERT … ON CONFLICT DO UPDATE SET 칸 = 칸 + :값` | 늘 최신, 답변과 원장이 함께 커밋 | 같은 행을 여러 요청이 고치는 경합(I-43). 한 사용자의 전송은 전송 표시(POL-39)로 차례가 되지만, 통화 작업·푸시 같은 다른 `kind`와 여러 파드가 겹친다. PostgreSQL 경합 테스트(`pg`)가 필요하고 답변 저장 경로가 무거워진다 |
| B. 간격 작업이 지난 날을 다시 계산해 덮어쓰기 | 작업이 하루 한 번(또는 시간마다) 어제와 오늘 이틀치를 1장 질의로 다시 계산해 그 행을 통째로 덮어씀 | 멱등. 같은 값을 두 파드가 써도 결과가 같다. 답변 저장 경로를 건드리지 않음 | 늦다(오늘 값은 작업 간격만큼). 작업이 멈추면 비는 날이 생김(다시 돌리면 채움) |
| C. 원장 없이 그때그때 계산 | 보기·한도 때마다 1장 질의 | 가장 단순 | 대화가 지워지는 기능이 생기면 과거 합계가 바뀜. 통화·푸시를 합치기 어려움 |

**추천 (제안): B.** 다시 계산하는 창을 "어제와 오늘"로 좁혀, 그보다 오래된 행은 고정한다. 오늘의 실시간 값이 필요하면(사용량 보기) 오늘만 1장 질의로 더한다. 경합이 없어 `pg` 경합 테스트가 필요 없고, 답변 저장의 트랜잭션을 늘리지 않는다.

원장을 메시지와 따로 두는 이유: 나중에 대화·메시지를 지우는 기능(KAN-53 spec 19.2 P-1)이 생겨도 지난 합계와 원가가 남아야 한다. 원장은 내용 없이 숫자만 담으므로 대화보다 오래 두기 쉽다(보관 기간은 6장, 정책서에 정하지 않음).

## 3. 하루 한도(POL-16)와의 관계

- POL-16의 하루 한도는 사용자 **메시지 개수**다(하루 100개, 한국 시간 자정). 코드는 `count_user_messages`로 그날 `role = 'user'` 행을 센다 [확인: `chat_service._check_daily_limit`, `repositories.py`]. 토큰·비용은 보지 않는다.
- 원장이 생겨도 이 한도는 바뀌지 않는다. 원장은 토큰·통화 초·푸시 건수와 어림 원가를 모으는 곳이다.
- 비용 기준 한도(예: 하루 원가 상한)와 사용자에게 사용량 보여주기(Q-33)는 제품 결정이라 **제안**으로만 둔다. 고르면 정책서 6장에 새 POL로 더한다.
- 승인 결정(POL-43), 알림 메시지(POL-44·51), 아침 브리핑(POL-67)은 하루 한도에 세지 않고 LLM도 부르지 않는다. 그래서 원장의 `llm` 토큰도 0이다. 통화 수는 메시지 한도와 따로 센다(POL-60).

## 4. 통화·푸시 비용 칸

`kind` 값 제안: `llm`, `call`, `push`.

| `kind` | `units` | 원가 | 근거 |
| --- | --- | --- | --- |
| `llm` | 비서 답변 수 | 네 토큰 칸 × 칸별 단가(5장) | POL-48 |
| `call` | 통화 초. 통화 기록(`calls`)의 연결 시각 `started_at`부터 끝 `ended_at`까지. 실제 통화의 과금이 신호 시작부터면 `placed_at`부터로 바꾼다 [확인 필요] | 연습 통화는 0원(POL-65). 실제 통화(R14)는 `04-ai-calling.md` 5장 단가 합: 발신 31원/분 + AI 약 39원/분 + 받아쓰기 10원/분 + 요약 10원/분 = 약 90원/분 `[추정]`, 3분 약 270원 `[추정]`. 월 기본료 5,000원은 따로(5장 "기본료 몫") | KAN-56 spec 10.1, `04-ai-calling.md` 5-1·5-2 |
| `push` | 보낸 건수(성공 `SENT`) | 표준 웹 푸시는 브라우저 푸시 서비스 요금이 없다 `[확인 필요]`. 원가는 0원으로 두고 건수만 센다 | POL-66, KAN-54 spec 5.2 |

- 통화 초는 KAN-56의 통화 기록에서 B 방식으로 다시 계산할 수 있다(`ENDED` 통화, `ended_at`의 한국 날짜). 30일 지우기는 받아쓰기·요약만 지우고 시각은 남기므로 원장 계산에 지장이 없다(KAN-56 spec 6.6) [확인].
- 푸시 보낸 수는 지금(KAN-54 spec) **저장하지 않는다.** 확인 한 번의 합계를 로그 한 줄(`push run sent=… gone=… failed=… dropped=…`)과 `PushRunResult`로만 남긴다 [확인: KAN-54 spec 5.2·12장]. R12 구현 때 `PushNotifier.send`가 사용자별 `SENT` 수를 돌려주게 하고, 그 자리에서 원장 `push` 행에 더한다(이 칸만 A 방식. 사용자별 푸시는 한 작업 스레드가 차례로 보내므로 경합이 작다 [추정]).

## 5. 1인 월 원가 계산 예

식:

```
월 원가 = Σ(토큰 칸 × 칸별 단가) + 통화 초 × 초당 단가 + 기본료 몫 + 인프라 몫
        = (입력 × P_in + 출력 × P_out + 캐시 읽기 × P_cr + 캐시 쓰기 × P_cw) / 1,000,000 × 환율
          + 통화 분 × 분당 단가 + 통화 월 기본료 ÷ 사용자 수 + 인프라 월 비용 ÷ 사용자 수
```

단가(100만 토큰당, 모델 이름 없이) `[가정]`: 입력 P_in = 3달러, 출력 P_out = 15달러, 캐시 읽기 P_cr = 0.3달러, 캐시 쓰기 P_cw = 3.75달러. 환율 1달러 = 1,400원 `[가정]`. 실제 단가는 쓰는 모델과 공급자 가격표로 바꿔 넣는다.

답변 하나의 평균 토큰 `[가정]`: 캐시 밖 입력 1,500, 캐시 읽기 4,000(지시문·도구 정의), 캐시 쓰기 500, 출력 400(도구를 한 번쯤 부르는 턴을 섞은 평균).

| 줄 | 계산 | 값 |
| --- | --- | --- |
| 답변 하나 | (1,500 × 3 + 400 × 15 + 4,000 × 0.3 + 500 × 3.75) / 1,000,000 = 0.013575달러 | 약 19원 `[추정]` |
| 한 달 LLM (하루 메시지 20개 `[가정]` × 30일 = 답변 600개) | 0.013575 × 600 = 8.145달러 | 약 11,400원 `[추정]` |
| 통화 없음 (LLM만) | 11,400원 + 인프라 몫 | **약 11,400원 + 인프라 몫** `[추정]` |
| 하루 1통 3분 통화 포함 (실제 통화 R14) | 11,400원 + 통화 8,100원(270원 × 30) + 기본료 5,000원(사용자 1명이 다 짐) | **약 24,500원 + 인프라 몫** `[추정]` |
| 연습 통화(이번 스프린트) | 통화 0원(POL-65) | 통화 없음 줄과 같음 |

- 인프라 몫(EKS·ALB·DB·이미지 저장소의 월 비용 ÷ 사용자 수)은 공용 인프라라 이 서비스 몫을 나누기 어려워 이 예에서 뺐다 `[확인 필요]`.
- 하루 한도 100개를 매일 다 쓰면 LLM만 약 57,000원 `[추정]`(위 평균 기준 5배)이다. 비용 기준 한도가 필요한지 판단할 때 쓰는 숫자다(3장).
- 실제 숫자는 사람이 맥북에서 `uv run python scripts/check_llm.py`의 사용량 줄(네 칸)로 평균 토큰을 다시 맞추고, 공급자 청구서와 원장 합계를 한 달 비교해 정한다.

## 6. 보관·개인정보·화면

- 원장 보관 기간은 정책서에 정하지 않음(열린 질문 1). 메시지보다 오래 둘 수 있게 숫자만 담는다(2장).
- 원장에는 대화 내용, 할 일 제목, 통화 번호·받아쓰기를 넣지 않는다. `user_id`, 날짜, 종류, 숫자만이다(POL-17 취지).
- 원장 작업의 로그도 개수만 남긴다(예: `usage ledger days=2 rows=… duration_ms=…`) [추정].
- 사용자 화면에 사용량을 보여주는 것은 Q-33대로 이번이 아니다. 처리방침 초안의 "사용량" 행(정책서에 정하지 않음)은 원장 보관 기간을 정할 때 같이 고친다.

## 7. 구현 크기 어림

다음 스프린트 구현 PR 하나 기준(테스트 뺀 `app/` 줄) `[추정]`:

| 층 | 줄 | 무엇 |
| --- | --- | --- |
| 도메인 | 30 | `UsageKind`, 원장 행, 단가표 값 객체 |
| 포트 | 20 | `UsageLedgerRepository` |
| 서비스 | 80 | 이틀치 다시 계산(`llm`·`call`), 푸시 건수 더하기, 원가 어림 |
| 저장소·마이그레이션 | 90 | `usage_daily` 테이블, 방언별 집계 질의, upsert |
| 라우터·스키마 | 0 | 보기 API는 Q-33을 고른 뒤(그때 약 +60) |
| 조립 | 25 | 간격 작업 연결, 설정(단가 환경 변수) |
| 화면 | 0 | Q-33 뒤 |
| 합 | **약 245** | 400줄(D-9) 아래, 한 PR |

## 열린 질문

| # | 질문 | 누가 |
| --- | --- | --- |
| 1 | 원장과 메시지의 사용량 칸 보관 기간 | 사람 (정책서에 정하지 않음, KAN-53 spec 19.2 P-1) |
| 2 | 비용 기준 한도를 둘지, 사용자에게 사용량을 보여줄지 | 사람 (Q-33) |
| 3 | 실패한 턴의 토큰을 원장에 넣을지(지금은 어디에도 저장 안 됨) | 사람 (POL-8은 "세지 않는다"가 한도 기준) |
| 4 | 단가를 어디에 둘지(환경 변수, 단가표 판 번호), 모델을 바꾼 날의 단가 나누기 | 리드 ② (R12 spec) |
| 5 | 실제 통화 과금 시작이 연결 시각인지 신호 시각인지 | 사람 확인 (R14) |
| 6 | 표준 웹 푸시의 푸시 서비스 요금이 정말 없는지 | 사람 확인 |
| 7 | 인프라 몫을 서비스별로 나누는 기준 | 사람 |

## 변경 이력

| 날짜 | 내용 |
| --- | --- |
| 2026-12-15 | 최초 작성 (KAN-53 PR 6). 하루·월 집계 SQL, `usage_daily` 제안과 방법 B 추천, `kind` 셋, 1인 월 원가 예 |
| 2026-12-15 | Review 정리(R-3): 5장 통화 포함 줄의 식을 `11,400원 + 통화 8,100원(270원 × 30) + 기본료 5,000원`으로 고쳐 씀(값은 같음) |
