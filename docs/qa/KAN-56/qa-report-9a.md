# KAN-56 QA 보고서 — PR 9a (규칙·모델·포트)

기준: spec `docs/specs/KAN-56/spec.md`(G2 승인, `docs/specs/sprint6-g2-review.md` 반영) 3.1~3.6, 7.1, 11장, 12장, 15장, 16장 9a 행, 18장. 기획서 S27 `AC27-3`·`AC27-4`, 정책서 POL-57·59·60·63·64. KAN-56의 Dev PR(9a·9b·9c·10a·10b·12a·12b)마다 이 폴더에 보고서를 하나씩 둔다(리드 지시: 9a는 `qa-report-9a.md`).

## PR 9a KAN-56 PR #55 (`agent/dev-KAN-56-1`)

대상 Dev 마지막 커밋 `a949927`. 이 PR은 spec 18장대로 규칙(`call_rules.py`), 모델(`Call`·`CallLine`·상태·끝난 까닭·용건), `CallRejectedError`, `TelephonyPort`·`CallBrief`·`CallEvent`, 설정 `CALLING_ENABLED`·`CALL_TICK_SECONDS`만 담는다. 도구·API·저장소·화면이 없어서, PR 본문 "QA에 넘길 것"의 공개 함수(`check_static`, `check_state`, `check_saved`, `normalize_number`, `classify_number`, `format_number`, `forbidden_category`, `within_call_hours`, `call_day_bounds`, `opening`)를 직접 불러 확인했다.

QA는 애플리케이션 코드(`app/**`)와 Dev의 단위 테스트(`tests/unit/test_call_rules.py`, `test_call_models.py`, `test_telephony_port.py`)를 읽지 않았다(변이 검사 대상 PR 아님). 공개 이름과 시그니처는 PR 본문과 `inspect.signature`·문서 문자열 첫 줄로만 봤다. 기대값은 모두 spec 문장(3.3 정규식 표, 3.4 고정 문장, 3.6 낱말 표, 11장 경계)에서 정했다.

### 1. 결론

**이 PR에서 확인할 수 있는 범위 모두 통과. 인수 테스트 269개(`tests/acceptance/test_qa_ac27_9a_rules.py`), 코드 결함 0, spec 질문 0, 하네스 요청 0.** `AC27-3`·`AC27-4`는 spec 16장이 9a에 둔 "규칙 단위"만 끝났다. 비서 답·승인 요청 0개·승인 때 막힘·화면 알림은 9b·9c·12a 몫(3장, 결함 아님). 남은 위험 4장(보조 검사의 보이지 않는 글자·구두점 우회 등)은 spec대로라 결함이 아니고 리드·사람 판단으로 올린다.

QA 테스트 하나(`"+8210"`을 "허용 꼴 아님"으로 기대)는 QA 실수였다: spec 3.3의 1~3을 그대로 따르면 `+8210` → `010`(숫자 3자리) → `CALL_EMERGENCY_NUMBER`다. 긴급·특수번호 목록으로 옮겼다(테스트 결함, QA가 고침).

### 2. AC별 결과

| AC | 테스트 (`tests/acceptance/test_qa_ac27_9a_rules.py`) | 결과 | 비고 |
| --- | --- | --- | --- |
| `AC27-3` 긴급·특수번호 | `test_ac27_3_three_digit_and_1xxx_numbers_are_emergency` (13) | 통과 | 112·119·114·131·000(숫자 3자리), 1382·1330·1588(1로 시작 4자리, W-3), `1-1-2`·`(119)`·` 112 `·`1.1.9`(정리 뒤), `+8210`(→ `010`). 코드 `CALL_EMERGENCY_NUMBER`, 문장 3.4 그대로 |
| `AC27-3` 특수번호 아님 | `test_ac27_3_short_numbers_that_are_not_3_digit_or_1xxx_are_invalid_not_emergency` (5) | 통과 | `11`, `2345`, `0112`, `11234`, `+82112`(→ `0112`) → `CALL_INVALID_NUMBER` |
| `AC27-3` 검사 순서 | `..._switch_off_is_checked_first`, `..._input_shape_is_checked_before_number`, `..._emergency_is_checked_before_forbidden_purpose`, `..._invalid_number_is_checked_before_forbidden_purpose` | 통과 | 3.4 순서 1 → 2 → 3 → 4 → 5. 꺼짐이면 빈 입력·긴급번호도 `CALLING_DISABLED` |
| `AC27-3` 번호 정리 | `test_ac27_3_allowed_numbers_are_normalized_to_digits` (17), `..._normalize_number_rejects_emergency_directly` | 통과 | 하이픈·공백·괄호·점, `+82 10-…`·`+82-10-…`·`+8210…`·`+82 (10) …`·`+ 82 …`(공백 먼저 뺌), `+82 2-…`·`+82 31 …`, 15xx·16xx·18xx. 결과는 ASCII 숫자만 |
| `AC27-3` 허용 꼴 경계 | `test_ac27_3_allowed_pattern_boundaries` (17), `..._every_regional_prefix_is_allowed_with_7_or_8_digits` (16) | 통과 | 010+7/9, 02+6/9, 070+7, 17xx·14xx·19xx, 1588 7·9자리는 거절. 지역번호 16개 모두 7·8자리 통과, 6·9자리 거절 |
| `AC27-3` 받지 않는 번호 | `test_ac27_3_disallowed_numbers_are_invalid` (28) | 통과 | 030·034·045·056·065, 011·016~019(W-1), 060·080(W-2), 050, `+1`·`+81`, `001-82-…`, `0082 …`, `82 …`, `+82 010-…`(→ `0010…`, 3.3의 1 문장 그대로), `++82`, 중간 `+`, 글자 O, `/`, 정리하면 빈 `-`·`()`·`...` |
| `AC27-3` 유니코드 숫자·공백 | `..._non_ascii_digits_never_produce_a_non_ascii_number` (5), `..._other_whitespace_is_removed_or_rejected_never_kept` (3) | 통과 | 전각·아랍-인도·위첨자 숫자는 거절(ASCII 아닌 번호가 저장되지 않음). 탭·NBSP·전각 공백은 지우거나 거절 중 하나(실제: 셋 다 지움) |
| `AC27-3` 표시 형식 | `test_ac27_3_format_number_matches_spec_display` (9), `classify_number` 3개(10) | 통과 | 010-1234-5678, 02-123-4567 / 02-1234-5678, 031·064-123-4567 / 031-1234-5678, 070-…, 1588-1234·1800-1234. 다섯 꼴이 서로 다른 이름 |
| `AC27-3` 금지 낱말 분류마다 | `test_ac27_3_forbidden_word_in_task_is_rejected_with_its_category` (19) | 통과 | 3.6 여섯 분류 모두. 문장은 3.4 고정 문장에 `{분류}`를 채운 것과 같음 |
| `AC27-3` 검사 칸 | `..._forbidden_word_is_found_in_every_checked_field` (4), `..._split_across_fields_is_not_joined` | 통과 | `callee_name`·`task`·`share` label·value 모두 검사. 칸을 이어 붙이지 않음("광" + "고양이…" 통과) |
| `AC27-3` 띄어 쓰기·대소문자·폭 | `test_ac27_3_forbidden_word_ignores_spacing_case_and_width` (19) | 통과 | "본 인 확 인"(spec 16장 예), 탭·줄바꿈·전각 공백·NBSP, `OTP`·`Otp`·`ＯＴＰ`·`Ｏ Ｔ Ｐ`·`o t p`, "인증 번호", "비 밀 번 호", "카드 번호", 풀어 쓴 한글(NFD → NFKC로 모임), "빚 독 촉", "가입 권유", "인 척" |
| `AC27-3` 허용 용도·W-7 | `..._allowed_purpose_passes` (4), `..._w7_false_positive_is_blocked_per_spec` (2) | 통과 | 문의·예약 변경·확인 통과. "결제 확인", "영업시간 문의"는 spec 기본값대로 막힘(W-7, 20.2 제안 4) |
| `AC27-3` 승인 때 다시 검사 | `..._approval_time_recheck_blocks_emergency_forbidden_and_switch_off`, `..._recheck_switch_off_comes_before_number` | 통과 | `check_saved`: 꺼짐, 112, 060, 이름·용건·share의 금지 낱말(전각 `ＯＴＰ` 포함) 모두 막힘(POL-59 "승인해도 풀리지 않음"). 꺼짐이 번호보다 먼저 |
| `AC27-3` 입력 모양 | `..._bad_input_shape_is_invalid_input` (32), `..._input_shape_boundaries_pass` (12), `..._valid_request_is_parsed_with_defaults_and_unknown_keys_dropped`, `..._strings_are_trimmed_and_blank_caller_name_is_none` | 통과 | 4.1 표 경계: 번호 20/21자(정리 전), 이름 50/51, 용건 200/201, share 5/6개·label 겹침·20/21·100/101·빈 값, `caller_name` 20/21·숫자, `expected_minutes` 0/1/5/6·불·소수·문자열, `purpose` 소문자·enum 밖. 모르는 키(`caller_id`, `from_number`) 버림, 기본값 3, 앞뒤 공백 뺌, 공백만인 `caller_name`은 없음 |
| `AC27-3` 결과 코드 | `test_ac27_3_all_result_codes_fit_activity_record` | 통과 | 여덟 코드 모두 32자 이하 |
| `AC27-4` 진행 중·하루 5통 | `test_ac27_4_in_progress_call_blocks_new_request`, `..._daily_limit_is_five` (4), `..._state_checks_run_in_spec_order` | 통과 | 0·4통 통과, 5·6통 `CALL_DAILY_LIMIT`. 순서 6 → 7 → 8. 문장 3.4 그대로 |
| `AC27-4` 09:00·20:00 경계 | `test_ac27_4_call_hours_boundaries_in_kst` (9) | 통과 | 08:59:59.999999 막힘, **09:00:00 정각 됨**, 19:59:59.999999 됨, **20:00:00 정각 막힘**, 20:00:00.000001·자정·03:00·23:59:59 막힘 |
| `AC27-4` UTC 시계로 판단 | `..._call_hours_are_judged_in_kst_not_utc` (9), `..._same_instant_in_other_zone_gives_same_answer` | 통과 | UTC 23:59:59(08:59:59 KST) 막힘, 00:00Z(09:00 KST) 됨, 11:00Z(20:00 KST) 막힘, 09:30Z(18:30 KST) 됨, 01:00Z(10:00 KST) 됨, 12:00Z·19:00Z 막힘. 같은 순간을 뉴욕·서울 시각으로 줘도 같은 답 |
| `AC27-4` 하루 범위 | `test_ac27_4_daily_window_is_the_kst_calendar_day` (9), `..._placed_at_on_both_sides_of_kst_midnight` | 통과 | 범위 = 한국 시간 그날 00:00 ≤ t < 다음 날 00:00, UTC 값, 24시간. 14:59:59.999999Z는 전날, 15:00Z(한국 자정)는 다음 날, UTC로 같은 날짜라도 KST 날짜로 나뉨, 해 바뀜(12-31 15:00Z → 2027-01-01), KST 시각 입력도 같음. KST 23:59:59.999999는 셈, 다음 날 00:00은 안 셈 |
| `AC27-4` 모델·상수 | `test_ac27_4_active_statuses_and_enums_match_spec_3_2`, `..._policy_numbers_match_pol_60` | 통과 | 진행 중 = `DIALING`·`IN_PROGRESS`·`TAKEN_OVER`(3.2 표). 상태·끝난 까닭·용건·모드 값이 spec과 같음. 5통, 300초, 30분, 30일 |
| `AC27-2` (첫 문장 규칙) | `test_ac27_2_opening_sentence_with_and_without_name`, `..._opening_for_parsed_blank_name_uses_customer` | 통과 | 3.5 두 문장 그대로. 공백만인 이름 → "고객님". 통화 흐름은 10a |
| `AC27-8` (설정) | `test_ac27_8_calling_switch_is_off_by_default`, `..._call_tick_seconds_default_and_zero` | 통과 | `CALLING_ENABLED` 기본 false, `true`면 켬. `CALL_TICK_SECONDS` 기본 1, 0 허용 |
| `AC27-9` (포트) | `test_ac27_9_telephony_port_has_no_caller_number_anywhere`, `..._call_event_shape_matches_spec` | 통과 | `place(self, brief, now)`뿐, `CallBrief` 칸 8개(7.1)에 발신번호 없음(POL-63). `CallEvent` 칸 9개, 고정(frozen) |

### 3. 이 PR 밖 (다음 PR, 결함 아님)

| 항목 | 어디서 |
| --- | --- |
| `AC27-3` 비서가 이유를 답함, 승인 요청 0개, 승인 만들기 경로 없음(405/404) | 9b (`test_ac27_call_request.py`) |
| `AC27-4` 요청 때 `CALL_DAILY_LIMIT`·`CALL_OUTSIDE_HOURS`·`CALL_IN_PROGRESS`(저장소로 심음) | 9b |
| `AC27-4` 19:50 요청 → 20:00 허용 → `BLOCKED`, 5통 뒤 허용 | 9c |
| `AC27-4` 화면 `#approval-notice` | 12a (CI `ui`) |
| `AC27-1`·`2`·`5`~`9` 나머지 | 9b~12b (spec 16장) |

### 4. 결함·질문·하네스 요청·남은 위험

- 코드 결함: 없음.
- spec 질문: 없음.
- 하네스 요청: 없음. 막힌 곳 메모(막힘은 아님): `CallRejectedError` import 경로(`app.domain.errors`)와 `check_saved`가 받는 `Call` 생성 칸은 PR 본문에 없어 시그니처로 찾았다. 9b부터는 `container`·`approval_helpers.ask_call`(spec 16.2)을 쓰므로 필요 없어진다.
- 남은 위험 (spec대로라 결함 아님. 리드·사람 판단으로 상태 파일 "기록할 것"에 올림):
  1. **금지 낱말 보조 검사의 보이지 않는 글자·구두점 우회.** spec 3.6은 NFKC·소문자·공백 빼기만 정한다. 그래서 폭 없는 공백(U+200B)·ZWNJ(U+200C)을 낀 "본​인확인", `o​t​p`, 구두점으로 나눈 "광-고"·"광.고"·"광_고"는 통과한다(QA가 손으로 확인, 커밋한 테스트에는 없음). 첫째 막이는 시스템 프롬프트·비서 판단(3.6)이라 막지 않지만, 서식 문자(유니코드 Cf)와 구두점도 빼자는 spec 보완을 제안한다.
  2. **`caller_name`은 금지 낱말 검사 칸이 아니다**(3.4 순서 5: `callee_name`·`task`·`share`만). 첫 문장 "{caller_name} 님을 대신해"에 그대로 들어가므로, 다른 사람 이름을 넣는 사칭 꼴은 서버 규칙으로 막지 않는다(숫자만 막음, W-6). POL-57·59와 맞는지 사람 확인 제안.
  3. **쓰기 편의.** "+82 010-1234-5678"(나라 번호 뒤 0을 남긴 꼴), 유니코드 하이픈(‐ – −), 전각 숫자는 `CALL_INVALID_NUMBER`다. 안전 쪽이고 spec 문장 그대로지만 사용자가 붙여 넣은 번호가 거절될 수 있다. 비서가 다시 물으면 되므로 막지 않는다.
  4. 선택 칸(`share`, `caller_name`, `expected_minutes`)에 `null`을 주면 없는 것으로 받는다. 4.1이 정하지 않은 동작이고 거절할 이유도 없어 테스트하지 않았다.

### 5. 운영 환경 점검 (spec 15장)

| 항목 | 9a에서 |
| --- | --- |
| 스위치 | `test_ac27_8_calling_switch_is_off_by_default`(기본 꺼짐). 요청·승인 때 동작은 9b·9c |
| 통화 작업 | 확인 못 함: 작업이 10a부터. `CALL_TICK_SECONDS` 기본 1·0 허용만 `test_ac27_8_call_tick_seconds_default_and_zero` |
| 한 통 규칙 | 확인 못 함: 저장소·부분 색인이 9b. 규칙 쪽(`has_active` → `CALL_IN_PROGRESS`)은 `test_ac27_4_in_progress_call_blocks_new_request` |
| 30일 지우기 | 확인 못 함: 10b. 상수 30일만 `test_ac27_4_policy_numbers_match_pol_60` |
| `place` 실패 | 확인 못 함: 어댑터가 9c. 포트 모양만 `test_ac27_9_telephony_port_has_no_caller_number_anywhere` |
| 시간대 (서버 UTC, 판단 KST) | `test_ac27_4_call_hours_are_judged_in_kst_not_utc`, `test_ac27_4_daily_window_is_the_kst_calendar_day`, `test_ac27_4_placed_at_on_both_sides_of_kst_midnight` |
| 진행 폴링 | 확인 못 함: 10b·12a |

### 6. 실행 명령과 숫자

```bash
uv run pytest -q tests/acceptance/test_qa_ac27_9a_rules.py   # 269 passed
uv run pytest -q                                              # 2186 passed, 411 deselected (Dev 1917 + QA 269)
uv run pytest -q -m eval                                      # 23 passed
uv run ruff check . && uv run ruff format --check .           # 통과
```

화면 테스트(`-m ui`)는 이 PR이 화면을 바꾸지 않고 로컬에 브라우저가 없어 CI `ui` 결과로 본다.

### 7. CI 실행·리포트 링크

| 무엇 | 링크 |
| --- | --- |
| CI (Dev 커밋 `a949927`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49544044418 (`test`, `ui`, `allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49544044373 (`build` success) |
| CI (QA 커밋 `8c76855`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49549064221 (`test`, `ui`, `allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49549064493 (`build` success). 이 줄을 더한 보고서 커밋에서도 CI를 다시 확인 |
| 테스트 리포트 | CI `allure-report` 잡 산출물 |
