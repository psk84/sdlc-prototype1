작성: Spec Agent · 2026-12-20 · 트랙 D 실제 통화 전 점검 (F27, S31 `AC31-1`~`AC31-6`) · 티켓: KAN-62(코드 부분), KAN-58, KAN-60 · 입력: 기획서 S31·Q-53, 정책서 POL-55~65·POL-66·8장, 계획서 PR D1·D2·S, `docs/specs/KAN-56/spec.md`(3.3~3.6, 5.4, 6.2, 6.5, 9.1·9.3, 10.4), review-10b R-1, review-9a H-1·S-2, `docs/specs/KAN-54/spec.md` 13장·review-7b R-2·R-3, 코드 `call_service.py`·`call_rules.py`·`schemas.py`·`push_notifier.py`·`push_rules.py`·`webpush.py`·`dom.js`

실제 전화를 걸지 않는다. `CALLING_ENABLED` 기본값은 `false` 그대로다. 기존 spec(KAN-56 통화, KAN-54 웹 푸시)에 **더하거나 바꾸는 부분만** 적는다. 새 정책·에러 코드·마이그레이션은 없다.

## 0. 추적

| 입력 | 이 spec |
| --- | --- |
| KAN-58 (review-10b R-1) | 3장 (D1) |
| KAN-62 (1) H-1 `caller_name` 금지어, S-2 결합 문자 | 4.1·4.2 (D2) |
| KAN-62 15xx·16xx·18xx (G2 P-3, Q-53) | 4.3 (D2, 코드 바뀜 없음) |
| KAN-62 (3) 5.4 `opening`·`estimated_cost_won` | 4.4 (D2), 화면은 8장 (PR S) |
| KAN-60 (review-7b R-2·R-3) | 5장 (D2) |
| KAN-62의 나머지(`live` 통화 판단 평가 R-17, `CALLING_ENABLED` 운영 절차) | 이 spec 밖. 트랙 E(KAN-66)와 사람 할 일 |
| 마지막 번호 확인 (I-37) | 마이그레이션 마지막 `0013_call_access_logs`. 계획이 D1에 남겨 둔 `0016`은 **쓰지 않는다**(3.3) |

## 1. 결정 요약

| 항목 | 결정 | 이유 |
| --- | --- | --- |
| `DIALING` 경합 | 포트에 알릴 책임을 **상태를 바꾸는 쓰기와 같은 트랜잭션에서 읽은 값**으로 정한다. 끊기·받기는 쓰기 뒤 같은 트랜잭션에서 `provider_ref`를 다시 읽고, 첫 읽기에 표식이 없었는데 지금 있으면 커밋 뒤 한 번 알린다. `place`는 지금처럼 `set_placed`와 같은 트랜잭션에서 읽은 상태로 알린다 | 두 순서 모두 정확히 한 쪽이 한 번 알린다(3.2). 새 칼럼이 없어 마이그레이션 없음 |
| `caller_name` 금지어 | 용건과 같은 `forbidden_category` 검사에 넣는다(요청 때, 승인 때) | Q-53, `AC31-2` |
| 결합 문자 | 정규화를 NFKD → 결합 문자(M*)·한글 채움 문자 빼기 → NFC로 바꾼다 | S-2, `AC31-2` |
| 대표번호 | 이미 허용(`^1[568]\d{6}$`). 테스트로 고정만 | `AC31-3` |
| 통화 한 건 응답 | `opening`, `estimated_cost_won` 두 칸 추가 | `AC31-4` |
| 웹 푸시 | 보내기 직전 저장된 주소를 `push_rules`로 다시 검사, 보내기 한 번 전체 시간 상한 | `AC31-5` |

## 2. 바뀌는 파일

| 파일 | PR | 바뀜 |
| --- | --- | --- |
| `app/application/call_service.py` | D1 | `hang_up`, `take_over`, `_end`(같은 트랜잭션에서 본 `provider_ref`를 돌려줌), 늦은 알림 도우미 |
| `app/application/call_service.py` | D2 | `CallDetail`에 `opening`, `estimated_cost_won` |
| `app/application/call_rules.py` | D2 | `_squash`, `_check_purpose`에 `caller_name` |
| `app/adapters/inbound/http/schemas.py` | D2 | `CallDetailOut` 두 칸 |
| `app/application/push_rules.py` | D2 | `check_endpoint` 공개(지금 `_check_endpoint`) |
| `app/application/push_notifier.py` | D2 | 보내기 전 다시 검사, `skipped` 수 |
| `app/adapters/outbound/push/webpush.py` | D2 | `https` 외 scheme 거절, 전체 시간 상한 |
| `tests/allure_support.py` | D1 | `JIRA_KEYS`에 `"AC31": "KAN-62"` (없으면 규칙 ②가 KAN-31로 잇는다) |

화면 파일(`app/adapters/inbound/web/static/`)은 D1·D2에서 바꾸지 않는다(D-10).

## 3. `DIALING` 중 끊기·내가 받기 (KAN-58, PR D1)

### 3.1 지금 빈틈 (review-10b R-1)

끊기·받기는 처음 한 번 읽은 `provider_ref`로만 포트에 알린다. 순서가 ① 끊기·받기가 `DIALING`(표식 없음)을 읽음 → ② `place`의 `set_placed` 커밋, `place`는 같은 트랜잭션에서 `IN_PROGRESS`를 보고 알리지 않음 → ③ 끊기·받기의 상태 쓰기 커밋이면, 어느 쪽도 포트 `hang_up`·`take_over`를 부르지 않는다. 반대 순서(KAN-56 10.4 #6)는 지금도 맞다.

### 3.2 고침

| 어디 | 규칙 |
| --- | --- |
| `hang_up` | 첫 읽기에 표식이 있으면 지금처럼 **먼저** 포트 `hang_up`(실패면 503, 상태 그대로) → `_end`. 표식이 없으면 `_end`가 조건부 UPDATE에 이긴 뒤 **같은 트랜잭션에서** 통화를 다시 읽어 `provider_ref`를 돌려준다. 커밋 뒤 그 값이 있으면 포트 `hang_up`을 한 번 부른다(늦은 알림) |
| `take_over` | 같은 꼴: 표식이 없었으면 `uow.calls.take_over`가 `True`인 같은 트랜잭션에서 다시 읽은 `provider_ref`로 커밋 뒤 포트 `take_over` 한 번 |
| `place` | 바꾸지 않는다(`set_placed`와 같은 트랜잭션에서 읽은 상태가 `ENDED`·`TAKEN_OVER`면 알림) |
| 두 번 알림 막기 | 늦은 알림은 첫 읽기에 표식이 **없었을 때만**. 첫 읽기에 있었으면 이미 먼저 알렸으므로 다시 부르지 않는다 |
| 늦은 알림 실패 | 상태는 이미 커밋됐으므로 되돌리지 않는다. 로그 `call port notify failed action=hang_up|take_over type=<예외 이름>`(WARNING), 응답은 200과 바뀐 상태(SQ-D1) |

왜 정확히 한 번인가: 같은 행의 두 쓰기(`set_placed`, `end`/`take_over`)는 직렬로 커밋된다(SQLite 쓰기 잠금, PostgreSQL 행 잠금 + READ COMMITTED에서 문장마다 새 스냅숏). `set_placed`가 먼저 커밋되면 끊기·받기의 다시 읽기가 표식을 보고 알리고, `place`는 자기 트랜잭션에서 `IN_PROGRESS`를 봐 알리지 않는다. 끊기·받기가 먼저 쓰면 `set_placed`는 행 잠금을 기다렸다가 `ENDED`·`TAKEN_OVER`를 보고(상태는 `case`로 그대로) `place`가 알린다. 그때 끊기·받기의 다시 읽기는 표식 없음이라 알리지 않는다.

`_end`의 돌려주는 값(예시): 지금 `bool` → `_Ended(won: bool, provider_ref: str | None)` 같은 작은 값. 작업(`_stop`, `_apply`)은 `won`만 쓴다.

### 3.3 저장소

- 새 칼럼 없음. **마이그레이션 없음**(계획의 `0016`은 쓰지 않음 → 리드가 다음 PR에 넘길 수 있다).
- 다시 읽기는 기존 `uow.calls.get(user_id, call_id)`.

### 3.4 경합 표 (I-43, KAN-56 10.4에 더함)

| # | 경합 | 막는 방법 | 기대 결과 | PostgreSQL에서 확인 |
| --- | --- | --- | --- | --- |
| 9 | 끊기가 `DIALING`을 읽은 뒤, 끊기 쓰기 전에 `set_placed` 커밋 | 3.2 늦은 알림 | `ENDED`·`HUNG_UP`, 포트 `hang_up` 정확히 1번, 요약 알림 메시지 1개 | 예 (`pg`, 순서 고정) |
| 10 | 받기가 `DIALING`을 읽은 뒤 `set_placed` 커밋 | 같음 | `TAKEN_OVER`, 포트 `take_over` 정확히 1번, SYSTEM 줄 1개 | 예 (`pg`, 순서 고정) |
| 11 | 끊기의 `end` UPDATE가 행을 잡은 채(커밋 전) `set_placed`가 기다림 | 행 잠금 + `case` | `ENDED` 유지, 포트 `hang_up` 1번(`place` 쪽에서) | 예 (`pg`만. SQLite는 쓰기 잠금이라 이 겹침이 생기지 않음) |
| 12 | `DIALING` 중 끊기와 받기가 동시 | `end`·`take_over` 조건부 UPDATE(기존) | 조건부 UPDATE는 각각 한 번만 적용되고, 결과는 두 누름을 커밋 순서대로 차례로 한 것과 같다. 끊기가 먼저면 `ENDED`·`HUNG_UP`, 받기는 409 `CALL_ALREADY_ENDED`. 받기가 먼저면 받은 통화도 끊는 KAN-56 5.5대로 `TAKEN_OVER` → `ENDED`·`HUNG_UP`(받기는 200 또는 409). 요약 알림 1개, SYSTEM 줄 많아야 1개. 포트 알림은 **동작마다** 많아야 1번(같은 동작 두 번 없음): 받기가 먼저이고 걸기 커밋이 끊기 쓰기보다 앞서면 `take_over` 1번 + `hang_up` 1번, 그 밖은 마무리 상태의 동작 1번. 두 알림의 도착 순서는 정하지 않는다(13장) (Review 정리 R-1) | 예 (`pg`, 두 스레드) |
| 6 (기존) | `place` 중 끊기(끊기가 먼저 커밋) | 기존 | 그대로 통과 | 아니오 |

순서 고정 방법(예시): 첫 읽기(`_placed`) 뒤 `threading.Event`로 멈추는 감싸기를 테스트에서 `monkeypatch`로 넣고, 그동안 `place`를 끝까지 돌린 뒤 풀어 준다. #11은 `_end` 트랜잭션 안 UPDATE 뒤에 멈춘다. 운영 코드에 시험용 갈고리를 두지 않는다. 포트는 호출을 세는 시험 포트(연습 어댑터 감싸기).

## 4. 통화 규칙과 응답 (KAN-62, PR D2)

### 4.1 `caller_name` 금지어 (H-1, `AC31-2`)

- `_check_purpose(callee_name, task, share, caller_name)`: 검사 글 목록에 `caller_name`(있을 때)을 더한다. `check_static`(요청·미리 보기)과 `check_saved`(승인 때 다시 검사) 둘 다.
- 막히면 기존과 같은 `CALL_FORBIDDEN_PURPOSE`(분류 이름 포함)다. 도구 결과 코드·화면 문구는 바뀌지 않는다.
- 숫자 막기(W-6, `CALL_INVALID_INPUT`)는 그대로이고 금지어 검사보다 먼저다(입력 모양 → 용도, KAN-56 3.4 순서).
- 이미 저장된 `REQUESTED` 통화의 `caller_name`에 금지어가 있으면 승인 때 `BLOCKED`(`check_saved`, 기존 흐름).

### 4.2 결합 문자 정규화 (S-2, `AC31-2`)

`_squash(text)`(예시 순서):

1. `unicodedata.normalize("NFKD", text)`
2. 빼는 글자: 공백, 서식 문자(Cf), 구두점(P*), 기호(S*) — 지금과 같음 — 에 더해 **결합 문자(M*: Mn·Mc·Me)**와 **한글 채움 문자** U+115F, U+1160, U+3164, U+FFA0
3. `unicodedata.normalize("NFC", …)` 뒤 `lower()`

| 입력 | 정규화 뒤 | 결과 |
| --- | --- | --- |
| `광\u0301고`, `광\u034f고`, `광\u3164고`, `광\u115f고`, `송\uffa0금` | `광고`, `광고`, `광고`, `광고`, `송금` | 막음 |
| `o\u0301tp`, `ＯＴＰ`, `인증\u200d번호` | `otp`, `otp`, `인증번호` | 막음 |
| `정비소`, `홍길동`, `Café 예약` | 그대로(`cafe예약`) | 통과 |

한글 음절은 NFKD에서 자모로 나뉘었다가 NFC에서 다시 붙는다. 자모(Lo)는 빼지 않는다.

### 4.3 대표번호 (Q-53, `AC31-3`)

- 코드 바뀜 없음: `normalize_number`는 3자리와 `1`로 시작하는 4자리를 `CALL_EMERGENCY_NUMBER`로 먼저 막고, `classify_number`의 `representative` `^1[568]\d{6}$`가 15xx·16xx·18xx 8자리를 허용한다.
- `AC31-3` 이름의 인수 테스트로 고정한다: 허용 `1588-1234`, `1644 1234`, `1899-1234`(요청·승인 둘 다). 막음 `112`, `119`, `1588`(4자리), `+82 112` → `CALL_EMERGENCY_NUMBER` 또는 `CALL_INVALID_NUMBER`(어느 쪽이든 걸지 않음, 지금 동작 그대로 기대값을 적음).

### 4.4 `GET /v1/calls/{id}` 두 칸 (KAN-56 5.4 바뀜, `AC31-4`)

```json
{"…": "기존 칸 그대로",
 "opening": "안녕하세요, 고객님을 대신해 전화드린 AI 비서예요.",
 "estimated_cost_won": 0}
```

- `opening` = `call_rules.opening(caller_name)`(승인 카드 `CallCardOut.opening`과 같은 값).
- `estimated_cost_won` = 포트 `estimate_cost_won(expected_minutes)`(연습 0원). 볼 때 계산한다(SQ-D2).
- 모든 상태(진행 중, `TAKEN_OVER`, `ENDED`)와 30일 지우기 뒤에도 준다. `caller_name`은 지우기 대상이 아니므로 `opening`도 남는다.
- 목록 `GET /v1/calls`(5.3)는 바꾸지 않는다.
- 열람 기록 규칙(5.4, POL-62)은 그대로.

## 5. 웹 푸시 보낼 때 점검 (KAN-60, PR D2)

### 5.1 저장된 주소 다시 검사 (R-2)

- `PushNotifier.send`: 등록마다 보내기 직전 `push_rules.check_endpoint(sub.endpoint)`. `InvalidRequestError`면 포트를 부르지 않고 `result.skipped += 1`, 로그 `push send skipped subscription=<id> reason=invalid_endpoint`(WARNING). 등록은 **지우지 않는다**(POL-66: 지우는 것은 만료뿐, SQ-D4).
- `webpush.urllib_transport`: 열기 전에 `urlsplit(url).scheme == "https"`가 아니면 `ValueError` → 기존 `reason=error`. `file:`·`ftp:` 처리기에 닿지 않는다.
- 요약 로그: `push run sent=%d gone=%d failed=%d dropped=%d skipped=%d`. `PushRunResult`에 `skipped: int = 0`.

### 5.2 보내기 한 번 전체 시간 상한 (R-3)

- `WebPushSender.send`: 전송(`transport`)을 모듈 하나가 함께 쓰는 작은 스레드 풀(예시 `ThreadPoolExecutor(max_workers=4, thread_name_prefix="push-send")`)에서 돌리고 `future.result(timeout=timeout_s)`로 기다린다. 넘으면 `PushOutcome.FAILED`, 로그 `reason=timeout`. DNS 지연과 천천히 흘리는 응답도 이 상한에 걸린다.
- 남은 작업 스레드는 대개 소켓 연산 제한(`timeout_s`)으로 끝난다. DNS 조회(`getaddrinfo`)는 이 제한이 걸리지 않아 시스템 리졸버 제한까지, 머리를 천천히 흘리는 서버는 그보다 오래 스레드를 잡을 수 있다(허용 호스트가 큰 회사 푸시 서비스라 위험 낮음) (Review 정리 D2 R-1). 풀이 꽉 차면 다음 보내기는 줄을 서다 같은 상한으로 `timeout`이 된다(무한히 쌓이지 않음).
- `WEB_PUSH_TIMEOUT_SECONDS`(기본 5, 30 이하)의 뜻을 "소켓 연산마다"에서 "보내기 한 번 전체(소켓 연산마다도 같은 값)"로 좁힌다. 새 환경 변수 없음(SQ-D5).
- 30초 예산(`PUSH_RUN_BUDGET_S`)은 그대로 보내기 전에 본다. 한 확인의 최악 시간은 30초 + 상한 하나.

### 5.3 로그 (POL-17, KAN-54 12장)

주소·키·페이로드·할 일 제목은 남기지 않는다. 새 줄 둘(`push send skipped …`, `call port notify failed …`)도 id와 이유·예외 이름만.

## 6. AC → 테스트 매핑

| AC | 준비 → 실행 → 기대 | 테스트 위치 | 실행 위치 | PR |
| --- | --- | --- | --- | --- |
| `AC31-1` | 3.4 #9·#10: 순서 고정 → 상태 한 번, 포트 호출 1번, 알림·줄 1개 | `tests/acceptance/test_ac31_call_dialing_race.py`::`test_ac31_1_hangup_after_placed_commit_notifies_port_once`, `…_takeover_…` (`db` 인자 `sqlite`·`pg`) | 로컬·CI(`pg`는 CI `pg`) | D1 |
| `AC31-1` | #11 (`pg`만), #12 두 스레드 | 같은 파일 `test_ac31_1_hangup_holding_row_lets_place_notify` (`pg`), `test_ac31_1_hangup_and_takeover_together_change_state_once` | CI `pg` / 로컬·CI | D1 |
| `AC31-1` | 늦은 알림 실패 → 200, 상태 유지, WARNING 한 줄, 번호 없음 | `tests/unit/test_call_control.py`::`test_late_port_notify_failure_keeps_state_and_logs_type` | 로컬·CI | D1 |
| `AC31-2` | `caller_name="광고대행 김"` 요청 → 미리 보기·도구 결과 `CALL_FORBIDDEN_PURPOSE`, 승인 요청 안 생김 | `tests/acceptance/test_ac31_call_rules.py`::`test_ac31_2_caller_name_with_forbidden_word_is_blocked` | 로컬·CI | D2 |
| `AC31-2` | 금지어 든 `caller_name`으로 저장된 `REQUESTED` 통화(저장소에 직접) → 승인 → `BLOCKED` | 같은 파일 `test_ac31_2_saved_caller_name_is_rechecked_at_approval` | 로컬·CI | D2 |
| `AC31-2` | 4.2 표의 모든 줄(막음·통과) | 같은 파일 `test_ac31_2_combining_marks_and_fillers[...]`, `tests/unit/test_call_rules.py` 단위 | 로컬·CI | D2 |
| `AC31-3` | 4.3 허용 셋, 막음 넷 | 같은 파일 `test_ac31_3_representative_numbers_are_allowed`, `test_ac31_3_emergency_numbers_stay_blocked` | 로컬·CI | D2 |
| `AC31-4` | 끝난 연습 통화(`caller_name` 없음·있음), 30일 지우기 뒤 → `opening` 값, `estimated_cost_won == 0` | `tests/acceptance/test_ac31_call_record_fields.py`::`test_ac31_4_*` | 로컬·CI | D2 |
| `AC31-4` (화면) | 8장 | `tests/ui/test_ac31_call_record_fields_ui.py` | CI만(맥북은 로컬) | S |
| `AC31-5` | 저장소에 직접 넣은 규칙 밖 주소(`http://`, 허용 밖 호스트, LDH 밖 글자) + 리마인더 발화 → 대화 알림 메시지는 저장, 포트 호출 0, `skipped` 1, 등록 남음, 로그에 주소 없음 | `tests/acceptance/test_ac31_push_guards.py`::`test_ac31_5_invalid_stored_endpoint_is_skipped` | 로컬·CI | D2 |
| `AC31-5` | 막히는 전송(Event로 상한보다 오래 잡음, 상한 0.2초 주입) → `FAILED`, `reason=timeout`, 상한 + 0.5초 안에 돌아옴 | `tests/unit/test_webpush.py`::`test_send_times_out_as_a_whole` | 로컬·CI | D2 |
| `AC31-5` | `urllib_transport("file:///etc/hosts", …)` → 열지 않음 | `tests/unit/test_webpush.py`::`test_transport_refuses_non_https` | 로컬·CI | D2 |
| `AC31-6` | `CALLING_ENABLED` 없이 `Settings()` → `calling_enabled is False`, `.env.example`의 값 `false` | `tests/acceptance/test_ac31_call_rules.py`::`test_ac31_6_calling_is_off_by_default` (기존 `test_telephony_port.py` 확인과 같은 꼴) | 로컬·CI | D2 |
| `AC31-6` | 배포 설정(gitops repo)의 값 | 확인 못 함(repo 밖) → 사람 할 일 | — | — |

바뀌는 기존 테스트 (I-28):

| 테스트 | 바뀜 |
| --- | --- |
| `tests/api/test_call_records_api.py` `DETAIL_KEYS`, `tests/acceptance/test_ac27_call_records.py` `DETAIL_KEYS` | 기대 바뀜: 두 칸 더함 (D2) |
| `tests/unit/test_push_notifier.py` (`PushRunResult(...)` 비교, `"push run sent=1 gone=1 failed=1 dropped=0"`) | 기대 바뀜: `skipped` 칸·로그 끝 `skipped=0` (D2) |
| `tests/ui/test_ac27_call_records_ui.py` 165행 `dt` 목록, `tests/ui/test_qa_ac27_12b_call_records.py` 355행 `DIALOG_NAMES` | **기대 바뀜 (D2)**: 공용 `callCard`(`dom.js`)는 응답에 있는 칸을 모두 그리므로 4.4가 들어가면 기록 창에 "첫 문장"·"예상 시간·비용"이 바로 생긴다(화면 파일 바뀜 없음). 일곱 칸 순서로 바꾼다(SQ-D3) |
| `tests/acceptance/test_ac27_call_control.py::test_race6_*`, `tests/unit/test_call_control.py::test_control_while_placing_is_passed_to_the_port_after_placing` | 안 바뀜(그대로 통과해야 함) |
| `tests/unit/test_call_rules.py`, `tests/acceptance/test_qa_ac27_9a_rules.py` 금지어·번호 표 | 안 바뀜. 결합 문자로 통과를 기대하는 테스트는 없다(확인함) |

## 7. 운영 환경에서 달라지는 것 (I-45)

| 항목 | 기대 / 확인 |
| --- | --- |
| 통화 | 운영은 `CALLING_ENABLED=false`라 3장·4장 동작은 보이지 않는다. 연습 어댑터의 `take_over`는 아무것도 안 하고 `hang_up`도 보이는 차이가 없다. 실제 어댑터(E1)에서 효과가 생긴다. 확인: 시험 포트로 호출 수를 세는 테스트 |
| 운영 DB 경합 | PostgreSQL READ COMMITTED에서 #9~#12. 확인: CI `pg` 테스트(6장). 여러 파드: 끊기·받기는 요청 하나 안에서 끝나 파드 수와 상관없음 |
| 로그 수준 | 새 로그 둘은 WARNING, 번호·주소·이름 없음. 디버그 로그에 본문이 찍히는 새 길 없음. 확인: `caplog`로 번호·주소 없음 검사(6장 테스트 안) |
| 백그라운드 스레드 | 웹 푸시 풀 스레드(최대 4)는 리마인더 작업 스레드에서 쓰고 DB 연결을 쥐지 않는다(5.1-1 그대로). 종료 때 남은 스레드는 데몬이 아니고, 표준 `ThreadPoolExecutor`는 `shutdown(wait=False)`를 불러도 인터프리터 종료 때 작업 스레드를 기다리며 데몬으로 둘 수도 없다. 그래서 따로 끄지 않고, 종료는 남은 전송이 끝날 때까지(대개 `timeout_s` 안, 5.2의 DNS 예외) 늦어질 수 있음을 받아들인다. Dev가 고른 방법은 PR 본문에 (Review 정리 D2 R-1). 확인: 기존 `live_server` 종료가 10초 안(UI 테스트 픽스처) |
| 비용이 드는 호출 | 없음. 실제 푸시 서비스·실제 통화는 기본 테스트에서 부르지 않는다(가짜 전송·연습 어댑터) |
| 이미 저장된 데이터 | 금지어 든 `caller_name`의 `REQUESTED` 통화는 승인 때 막힌다. 규칙 밖 옛 푸시 등록은 보내지 않고 남는다(로그로 보임). 둘 다 마이그레이션 없음 |
| 접근 로그 | 새 질의 문자열 없음 |

## 8. 화면: 통화 기록 창의 두 칸 — **PR S에 들어감**

D2가 4.4를 넣으면 기록 창(`#call-dialog dl.call-card`)은 공용 `callCard`로 칸 일곱 개를 그린다(KAN-56 9.1 순서·이름: 상대 번호, 상대 이름, 용건, 말해도 되는 정보, 상대에게 말할 내 이름, 첫 문장 `opening`, 예상 시간·비용 `estimate` "약 3분 · 0원"). D2는 화면 파일을 바꾸지 않고 기존 테스트 기대만 맞춘다(6장). PR S가 하는 것:

| 할 일 | 내용 |
| --- | --- |
| 화면 인수 테스트 | `tests/ui/test_ac31_call_record_fields_ui.py`: 끝난 연습 통화를 열면 `dd[data-field="opening"]` = `opening`, `dd[data-field="estimate"]` = "약 {expected_minutes}분 · 0원". `caller_name` 있음·없음 두 꼴, 30일 지우기 뒤에도 두 칸 보임 |
| 상태별 표시 (I-23) | 기록 창을 여는 모든 상태(`IN_PROGRESS`, `TAKEN_OVER`, `ENDED`, 지운 뒤)에서 두 칸을 보인다. 통화 창(9.2)과 목록 줄(5.3)은 바꾸지 않는다 |
| 문서 맞추기 | KAN-56 9.3의 "5.4 응답에는 `opening`·`estimated_cost_won`이 없어 … 칸은 없다" 문장을 이 spec 8장을 가리키게 고친다(리드 ①) |
| 다시 읽는 목록 (I-30) | 새 동작 없음(창을 열 때 한 번 읽는 기존 규칙). 경합 꼴 (가)~(라) 새로 해당 없음 |

PR S는 화면 파일을 바꿀 일이 없을 수도 있다(문구 표 `CALL_CARD_TEXTS`에 두 이름이 이미 있음). 바꾸면 그 줄을 S의 크기에 센다.

## 9. 환경 변수

| 이름 | 바뀜 |
| --- | --- |
| `WEB_PUSH_TIMEOUT_SECONDS` | 기본 5, 0 초과 30 이하 그대로. 뜻만 "보내기 한 번 전체"로 (5.2) |
| `CALLING_ENABLED` | 기본 `false` 그대로 |

## 10. PR 분할 계획 (D-9, I-29, I-49, I-50, T-4)

| PR | 담는 것 | 층별 예상 `app/` 줄 | 1.5배 (I-50) | 마이그레이션 | T-4 (≤150줄·화면 아님·새 영역 아님 → QA·리뷰 겸임) |
| --- | --- | --- | --- | --- | --- |
| D1 | 3장, `JIRA_KEYS` AC31 | 서비스 70 (`hang_up` 15, `take_over` 15, `_end` 돌려주는 값 20, 늦은 알림 도우미 15, 독스트링 5) | 105 (통화 상태 머신이라 적용) | 없음 (`0016` 반납) | **아니오** — 상태 머신(새 영역 I-50) |
| D2 | 4장, 5장, 9장 | 규칙 20 (`_squash` 12, `_check_purpose` 8) + 서비스 8 (`CallDetail`) + 스키마 6 + 푸시 규칙 3 + 알리미 22 + 웹 푸시 40 (scheme 6, 풀·상한 30, 설정 설명 4) = 99 | 적용 안 함 | 없음 | **아니오** — 150줄 안이지만 기록 창 표시가 바뀌는 PR(SQ-D3)이고 푸시 보안 경로라 따로 |

- 계획서 어림(D1 100→150, D2 180)보다 작다. 스프린트 6 배수(중앙값 1.4)를 곱해도 D1 147, D2 139로 400 안이고 320(I-41)도 안 넘어 나눌 자리를 따로 두지 않는다.
- 순서: D1 → D2 → (트랙 E: E1·E2) → S. D1·D2는 중간 PR(D-4).
- D2에서 하나로 묶은 이유: 통화 규칙(4장)과 푸시(5장)는 파일이 겹치지 않아 커밋 둘로 나눈다(`D2-1 call rules + 5.4`, `D2-2 push guards`). 실제가 예상의 1.5배를 넘으면 그 경계에서 PR을 나눈다(D2a·D2b).

## 11. AC보다 넓은 동작

- W-1 늦은 알림이 실패해도 200과 바뀐 상태(3.2, SQ-D1). AC는 "포트가 반드시 받는다"인데 연습 어댑터는 실패하지 않는다.
- W-2 규칙 밖 푸시 등록을 지우지 않고 건너뛴다(SQ-D4).
- W-3 `https` 외 scheme 거절을 전송 함수에도 둔다(두 겹).
- W-4 결합 문자 정규화가 용건·상대 이름·정보에도 적용된다(같은 `_squash`). 오탐이 늘 수 있는 꼴: 결합 문자로 꾸민 정상 낱말. 막는 쪽(G2 P-4 기본값과 같음).

## 12. 미결 사항

| SQ | 질문 | 기본값 | 누가 |
| --- | --- | --- | --- |
| SQ-D1 | 커밋 뒤 늦은 알림이 실패하면 | 상태 유지, 200, WARNING 한 줄. 다시 시도는 실제 어댑터(E1)에서 정한다 | 리드 ② |
| SQ-D2 | 예상 비용을 승인 때 저장할지, 볼 때 계산할지 | 볼 때 포트로 계산(연습 0원, 마이그레이션 없음). E1에서 단가가 생기면 다시 본다 | 리드 ② |
| SQ-D3 | 4.4가 들어가면 기록 창에 두 칸이 바로 생김(공용 `callCard`) | D2에서 받아들이고 기존 화면 테스트 두 곳 기대만 바꿈. 화면 인수 테스트·문서 맞추기는 PR S | 리드 ① |
| SQ-D4 | 규칙 밖 저장된 푸시 등록을 지울지 | 지우지 않음(정책 그대로). 지우기로 바꾸면 POL-66 변경이라 사람 | 리드 ② (바꾸면 사람) |
| SQ-D5 | 전체 시간 상한에 새 환경 변수를 둘지 | 두지 않음. `WEB_PUSH_TIMEOUT_SECONDS` 뜻을 좁힘 | 리드 ② |
| SQ-D6 | `caller_name`의 기관·다른 사람 이름 사칭(예: 은행 이름)을 낱말 표로 더 막을지 | 더하지 않음(Q-53은 같은 규칙 적용까지). 첫째 막이는 비서 판단 | 리드 ① (기본값 = Q-53 그대로. 낱말 표를 늘리면 POL-59 바뀜이라 그때 사람, G2 검토 수정) |

## 13. 실제 연결 전 점검 (I-60)

이 spec 자체가 KAN-56의 실제 연결 전 점검이다. 남는 것은 트랙 E(KAN-66)로 넘긴다: SQ-D1 다시 시도, `live` 통화 판단 평가(R-17), 운영 `CALLING_ENABLED` 절차, 실제 어댑터 `hang_up`·`take_over`의 멱등성(같은 `provider_ref`에 두 번 와도 안전한지), 같은 통화에 늦은 `take_over`·`hang_up`이 순서 없이 올 때(3.4 #12, 끝난 통화에 온 `take_over`는 실패로 남고 응답은 200) 안전한지(Review 정리 R-1).
