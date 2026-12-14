# KAN-46 spec QA 보고서 (스프린트 5, 모델 트랙)

기준: spec `docs/specs/KAN-46/spec.md`(G2 승인, 사람 위임). 이 spec의 Dev PR(KAN-46 PR 1a, 1b, KAN-50 PR 2)을 PR마다 절로 더한다.

## PR 1a KAN-46 PR #37 (실제 모델 어댑터, 시작 검사, 사용량, 거절)

기준: 기획서 S18 `AC18-1`부터 `AC18-8`까지, 정책서 POL-8·17·19·20·46·47·48, spec 3장·4장(4.5 서버 쪽 대체 제외)·5.1·8장·9장·11.2. 대상 브랜치 `agent/dev-KAN-46-1`, Dev 마지막 커밋 `0c09daa`.

QA는 애플리케이션 코드(`app/**`)와 Dev의 단위·API 테스트를 읽지 않았다(변이 검사 대상 PR이 아님). 공개 HTTP API, `tests/conftest.py` 픽스처, `tests/llm_wire.py`(문서 문자열과 공개 함수), CLAUDE.md 7장 "가짜 어댑터 사용법"(거절·사용량·응답 블록, 지시문 두 블록, 실제 어댑터를 키 없이, 활동 기록 읽기, 할 일 직접 넣기), PR 본문 "QA에 넘길 것"(마감 시험 방법, 바뀐 기본값)만 썼다. `Settings`의 칸 이름은 `Settings.model_fields`로, `VirtualMonotonic.advance(seconds)`는 PR 본문 예시로 확인했다.

### 1. 결론

**이 PR 범위 AC 7/7 통과(`AC18-2`·`AC18-3` API·`AC18-4`·`AC18-5` 대체 꺼짐·`AC18-6`·`AC18-7`·`AC18-8` 요청 비교), 덧붙여 `AC18-1` 요청 모양 통과. 코드 결함 0, spec 질문 0, 하네스 요청 0.** 인수 테스트 35개(`tests/acceptance/test_ac18_real_model.py`), 모두 키 없이 돈다.

### 2. AC별 결과

| AC | 테스트 (`tests/acceptance/test_ac18_real_model.py`) | 결과 | 비고 |
| --- | --- | --- | --- |
| `AC18-1` (요청 모양) | `test_ac18_1_request_shape_tool_round_trip_runs_tool_and_saves_reply` | 통과 | 각본 add_todo → text. 할 일 "우유 사기" 생김, 답 저장. 두 요청 모두 `model` `test-model`, `max_tokens` 4096, `stream` true, `system` 블록 2개(첫째만 `cache_control`), 도구 7개(`name`·`description`·`input_schema`, `eager_input_streaming`·`strict` 없음), `thinking`·`temperature`·`top_p`·`top_k`·`tool_choice`·`stop_sequences`·`metadata`·최상위 `cache_control`·`output_config` 없음. 둘째 요청 끝에 `tool_result` |
| `AC18-1` (요청 모양) | `test_ac18_1_request_shape_effort_goes_to_output_config_only_when_set` | 통과 | `effort="low"`이면 `output_config={"effort":"low"}`, `thinking` 없음(spec 4.1) |
| `AC18-2` | `test_ac18_2_real_mode_without_key_or_model_does_not_start_and_names_only` ×5 | 통과 | 모델 없음·키 없음·둘 다 없음·공백 모델·공백 키(W-17). `create_app`이 `LlmConfigError`, 문장이 spec 4.8과 정확히 같음(빠진 이름만, `ASSISTANT_LLM_MODEL, ANTHROPIC_API_KEY` 순). 문장·로그에 `sk-test-secret`·모델 값 없음 |
| `AC18-2` (서버 시작) | `test_ac18_2_server_start_fails_without_model_and_hides_key`, `…_without_key_and_hides_model` | 통과 | 빈 임시 폴더를 cwd로 하위 프로세스 `from app.main import app`. 0이 아닌 종료, stderr에 빠진 변수 이름, 키·모델 값은 stdout·stderr 어디에도 없음 |
| `AC18-2` (설정 오류) | `test_ac18_2_settings_error_names_field_without_secret_value` ×3 | 통과 | 전송 표시 < 마감, `llm_effort="huge"`, `llm_refusal_fallback="other"` → `ValidationError`, 칸 이름 있음, 키 값 없음(spec 4.8 `hide_input_in_errors`, 8장) |
| `AC18-3` (API) | `test_ac18_3_practice_server_health_says_practice` | 통과 | 가짜 LLM 앱 `GET /health` = `{"status":"ok","llm_mode":"practice"}` |
| `AC18-3` (API) | `test_ac18_3_real_server_shows_no_model_name_anywhere` | 통과 | 실제 어댑터 앱 `llm_mode: real`. `/health`, 메시지 전송, 메시지 목록, 대화 목록, 할 일, 활동 기록, `GET /` 응답에 `test-model`·`test-key` 없음 |
| `AC18-4` | `test_ac18_4_overload_or_rate_limit_then_success_gives_normal_reply` ×2 | 통과 | 529 → 200: 201, HTTP 2번, 기다림 `[0.5]`. 429 → 500 → 200: 201, HTTP 3번, 기다림 `[0.5, 1.0]` |
| `AC18-4` | `test_ac18_4_retry_after_longer_than_base_wait_is_used` | 통과 | 429 `retry-after: 2` → 기다림 `[2.0]`(spec 4.6) |
| `AC18-4` | `test_ac18_4_connection_error_is_retried` | 통과 | 연결 오류(각본 함수가 `httpx2.ConnectError`) → 200: 201, HTTP 2번(POL-47) |
| `AC18-4` (스트림 중간 오류) | `test_ac18_4_mid_stream_overload_error_is_retried_and_reply_is_second_response` | 통과 | 첫 응답 `text_delta` 뒤 `event: error`(overloaded), 둘째 정상 → 201, 답은 둘째 글자, 첫 응답 글자는 저장되지 않음 |
| `AC18-4` | `test_ac18_4_three_overloads_is_503_and_nothing_saved_then_next_send_works` | 통과 | 529 세 번 → 503 `LLM_UNAVAILABLE`, HTTP 3번, 메시지·할 일 없음(API와 저장소), 다음 전송 201. `app.llm` 실패 로그 3줄(`status=529`, `attempt=1`…), 응답 본문 문장(`test body text`)은 어느 로그에도 없음(spec 4.9) |
| `AC18-4` | `test_ac18_4_tool_round_then_failures_rolls_back_prepared_changes` | 통과 | 첫 왕복 add_todo 성공, 둘째 왕복 529 세 번 → 503, 할 일·메시지 없음 |
| `AC18-4` | `test_ac18_4_non_retryable_error_fails_at_once` | 통과 | 400 → 바로 503, HTTP 1번, 기다림 없음 |
| `AC18-4` (마감) | `test_ac18_4_no_retry_when_wait_would_pass_deadline` | 통과 | 첫 시도가 가상 시계 59.8초를 쓰고 529 → 503, HTTP 1번, 기다림 없음(남은 0.2초 < 0.5초) |
| `AC18-4` (마감) | `test_ac18_4_no_retry_when_retry_after_would_pass_deadline` | 통과 | 40초 뒤 429 `retry-after: 30` → 503, HTTP 1번, 기다림 없음 |
| `AC18-5` (대체 꺼짐) | `test_ac18_5_refusal_saves_fixed_reply_counts_usage_and_drops_prepared_changes` | 통과 | 각본 add_todo → `stop_reason: refusal`(빈 내용). 201, 비서 답 = POL-47 문장(role assistant, `ai_generated` true), 할 일 없음, 활동 기록 `CANCELLED` 1개, 승인 요청 없음, 사용량 = 두 왕복 합. 요청에 `anthropic-beta` 헤더·`fallbacks` 본문·`beta=true` 없음 |
| `AC18-5` | `test_ac18_5_refusal_with_tool_use_content_runs_no_tool` | 통과 | 한 응답에 tool_use 블록과 `stop_reason: refusal` → 도구 실행 안 함, 거절 문장, HTTP 1번(spec 4.3 "내용보다 먼저") |
| `AC18-5` | `test_ac18_5_refusal_discards_approval_request_draft` | 통과 | delete_todo(묻기) 뒤 거절 → 승인 요청 없음, 할 일 그대로 |
| `AC18-5` | `test_ac18_5_refusal_counts_toward_daily_limit` | 통과 | `daily_message_limit=2`: 거절 1 + 보통 1 뒤 셋째 429 `DAILY_LIMIT_EXCEEDED`(Q-27) |
| `AC18-6` | `test_ac18_6_thinking_block_passes_unchanged_and_never_shows` | 통과 | 각본 thinking(`생각-표시`, `sig-1`) + tool_use → text. 둘째 요청 assistant 내용이 `[thinking, tool_use]` 순서 그대로, `thinking`·`signature`·`id`·`name`·`input` 같음. 지시문·도구·첫 메시지도 같음. POST 응답, 메시지 목록, 활동 기록, 할 일, `GET /`, 저장된 `Message`, `messages`·`activity_records` 테이블 전체 행, 로그(루트 INFO + `app` DEBUG)에 `생각-표시`·`sig-1` 없음 |
| `AC18-6` | `test_ac18_6_two_tool_rounds_keep_every_earlier_block_byte_for_byte` | 통과 | 도구 두 번 왕복: 셋째 요청 `messages` 앞부분이 둘째 요청 `messages`와 같고, 둘째는 첫째를 앞부분으로 담음. 지시문·도구 세 요청 같음. 블록 순서 thinking `sig-1`, tool_use `tu1`, thinking `sig-2`, tool_use `tu2` |
| `AC18-6` | `test_ac18_6_next_user_message_does_not_resend_stored_thinking` | 통과 | 다음 사용자 메시지 요청에 앞 턴의 생각 내용·서명 없음(spec 4.4) |
| `AC18-7` | `test_ac18_7_real_reply_stores_sum_of_usage_and_logs_numbers_only` | 통과 | 두 왕복 각 100·20·30·40 → 비서 답 `usage` = (200, 40, 60, 80), user `None`. POST 응답·메시지 목록에 사용량·토큰 칸 없음(Q-33). `app.llm` `llm call ok` 2줄에 네 숫자. `app.llm*` 로그에 사용자 글, 답 글자, 도구 입력 제목, 지시문, 모델 이름 없음 |
| `AC18-7` | `test_ac18_7_practice_mode_usage_is_zero` | 통과 | 연습 모드 비서 답 `usage` = (0, 0, 0, 0), user `None` |
| `AC18-8` (요청 비교) | `test_ac18_8_prompt_and_tools_identical_with_cache_marks_across_days` ×2 | 통과 | 같은 대화·다른 대화, 시계 하루 뒤. `tools`와 `system[0]` JSON 바이트 같음, `cache_control`은 `system[0]`과 `tools[-1]`에만(메시지 블록·최상위 없음), 날짜는 `system[1]`에만(12-12 → 12-13), `thinking`·`temperature`·`top_p`·`top_k`·`tool_choice` 없음 |

### 3. 이 PR 밖 (다음 PR)

| 항목 | 어디서 |
| --- | --- |
| `AC18-5` 대체 켬(`anthropic-beta` 헤더, `fallbacks: "default"`), 답 도중 대체 경계 | PR 1b (이 PR의 어댑터에 `refusal_fallback` 인자 없음, spec 13장 분할) |
| `AC18-1` 실제 모델 동작, `AC18-8` 캐시 적중 | 사람 로컬(`-m live`, `scripts/check_llm.py`는 PR 1b). CI 통과로는 확인되지 않음(spec 11.4) |
| 스트리밍 전송 `AC22-1`부터 `AC22-7`까지, 다시 시도 중 `restart` | PR 2 (KAN-50) |
| `AC18-3` 화면 "연습 모드" 표시 | KAN-48 화면 PR(5c) |

### 4. 결함·질문·하네스 요청

- 코드 결함: 없음.
- spec 질문: 없음. Dev가 PR 본문에 올린 크기 질문(D-9, `app/` 493줄)은 AC와 무관해 QA 판정 밖이다(리뷰·사람 결정).
- 하네스 요청: 없음. 막힌 곳 메모(막힘은 아님, 문서 보완 제안):
  1. `LlmConfigError`의 import 경로가 CLAUDE.md에 없어 예외 클래스 이름으로 확인했다.
  2. 마감 시험에서 각본 함수가 앱의 `VirtualMonotonic`을 써야 하는데, 각본은 `Wire`를 만들 때 넘기므로 시계를 먼저 만들어 두는 순서를 문서 한 줄로 적으면 좋다(QA는 테스트 안에서 시계를 먼저 만들어 해결).

### 5. 남은 위험

- **로그 수준 DEBUG에서 SDK 로그**: 루트 로그 수준을 DEBUG로 두면 SDK 로거 `anthropic._base_client`가 요청 옵션을 찍어 생각 내용·서명(그리고 지시문·메시지 본문)이 로그에 나온다(QA가 임시 스크립트로 확인, 커밋 안 함). 기본 `LOG_LEVEL=INFO`에서는 나오지 않고 인수 테스트도 INFO 기준으로 통과한다. spec 9장·POL-17은 앱 로거 기준이라 결함으로 두지 않았다. 운영·로컬에서 DEBUG를 켤 때 주의가 필요하다(리뷰 참고).
- 실제 모델의 생각 블록·거절 응답 모양은 `tests/llm_wire.py`가 만든 SSE로만 확인했다. 실제 API와 모양이 다르면 사람 로컬 확인(PR 1b)에서 드러난다.
- SDK `timeout`(남은 시간과 20초 중 작은 값)과 이벤트마다 마감 검사는 HTTP 요청 밖에서 보이지 않아 인수 테스트로 덮지 않았다(spec 11.2는 단위 테스트 몫).

### 6. 실행 명령과 숫자

```bash
uv run pytest -q tests/acceptance/test_ac18_real_model.py   # 35 passed
uv run pytest -q -m "not ui and not perf"                    # 903 passed, 1 skipped (Dev 868 + QA 35)
uv run pytest -q -m eval                                     # 23 passed
uv run ruff check . && uv run ruff format --check .          # 통과
```

화면 테스트(`-m ui`)는 이 PR이 화면을 바꾸지 않고 로컬에 브라우저가 없어 CI `ui` 결과로 본다.

### 7. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/37 |
| CI (QA 커밋 `a5d3ca5`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49326568837 (`test`, `ui`, `allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49326568710 (`build` success). 이 줄을 더한 보고서 커밋에서도 CI를 다시 확인 |
| Allure | 위 실행의 artifact `allure-report`, `AC18` → KAN-46 링크(`tests/allure_support.py`) |

## PR 1b KAN-46 PR #39 (서버 쪽 대체, live 테스트, 로컬 확인 스크립트)

기준: 기획서 S18 `AC18-5`(거절)·`AC18-7`(사용량), Q-26, 정책서 POL-47, spec 4.3·4.5(서버 쪽 대체와 경계 규칙)·4.7(`usage.iterations` 합)·9장(`fallback=` 로그)·11.2(`AC18-5` 대체 켬·답 도중 대체)·11.3(live 건너뛰기 조건)·11.4(확인 스크립트)·12장. PR 1a 절의 3장 "이 PR 밖" 첫 줄(`AC18-5` 대체 켬)을 이 절이 닫는다. 대상 브랜치 `agent/dev-KAN-46-1b`, Dev 마지막 커밋 `eba742a`.

QA는 애플리케이션 코드(`app/**`)와 Dev의 단위·API 테스트(`tests/unit/test_anthropic_*.py`, `tests/unit/test_check_llm.py` 포함)를 읽지 않았다(변이 검사 대상 PR이 아님). 쓴 것: `tests/llm_wire.py`(공개 함수 `fallback`, `redacted_thinking`, `usage(iterations=)`, `Wire.llm(refusal_fallback=)`), CLAUDE.md "가짜 어댑터 사용법"(실제 어댑터를 키 없이), PR 본문 "QA에 넘길 것"(`build_app(settings, llm=)` + `run_checks(app, out, quiet)`). `scripts/check_llm.py`는 Dev 코드라 본문을 읽지 않고 모듈 문서 문자열과 공개 함수 시그니처(`build_app`, `run_checks`, `main`)만 확인했다. `usage.iterations` 항목 `type` 값(`message`, `fallback_message`)은 설치된 SDK 2.20.0의 타입 정의에서 확인했다.

### 1. 결론

**이 PR 범위 AC 통과: `AC18-5` 대체 켬(요청 모양, 대체 모델로 다시 돈 답, 답 도중 대체 경계, 대체 모델 거절, 사용량 합), live 테스트 키 없이 건너뜀, 확인 스크립트(키 없음·가짜 응답). 코드 결함 0, spec 질문 1(Dev가 올린 것에 동의, 아래 4), 하네스 요청 0.** 인수 테스트 21개(`tests/acceptance/test_ac18_fallback_and_local_check.py`), 모두 키 없이 돈다. PR 1a 인수 테스트 35개도 그대로 통과.

### 2. AC별 결과

| AC | 테스트 (`tests/acceptance/test_ac18_fallback_and_local_check.py`) | 결과 | 비고 |
| --- | --- | --- | --- |
| `AC18-5` (대체 켬, 요청 모양) | `test_ac18_5_fallback_on_adds_only_beta_header_and_fallbacks_body` | 통과 | 같은 도구 왕복 각본을 꺼짐·켬 앱에 각각. 켬: 두 요청 모두 헤더 `anthropic-beta: server-side-fallback-2026-07-01`, 본문 `"fallbacks": "default"`. 꺼짐: 둘 다 없음. `fallbacks`를 뺀 본문(모델, 지시문 두 블록, 도구·캐시 표시, 메시지, 최대 토큰)은 꺼짐과 같음(도구 결과의 할 일 uuid만 지우고 비교). 메서드·경로·쿼리도 같음 |
| `AC18-5` (대체 켬, 요청 모양) | `test_ac18_5_fallback_on_keeps_effort_unchanged` | 통과 | `effort="low"`와 함께 켜도 `output_config={"effort":"low"}`, 보내지 않는 칸(`thinking` 등) 없음 |
| `AC18-5` (대체 모델로 다시 돈 답) | `test_ac18_5_fallback_rerun_answer_is_saved_as_normal_reply_with_iteration_usage` | 통과 | 경계 블록 없이 `usage.iterations`(`message` + `fallback_message`)가 있는 tool_use 응답 → 보통 답으로 해석, 도구 실행, 할 일 생김, 거절 문장 아님. 사용량은 대체 호출의 iterations 네 칸 합 + 다음 왕복(157, 23, 31, 50). 최상위 usage는 쓰지 않음(spec 4.7). `app.llm` 로그 첫 줄 `fallback=true`·`input_tokens=150`, 둘째 줄 `fallback=false`(spec 9장) |
| `AC18-5` (답 도중 대체) | `test_ac18_5_mid_answer_fallback_runs_only_tools_after_boundary_and_resends_kept_blocks` | 통과 | 각본 text, thinking, tool_use(앞), fallback, text, tool_use(뒤). 실행된 도구는 경계 뒤 것만(할 일 "우유 사기" 하나, 활동 기록 1개). 다음 왕복 요청의 assistant 내용 = `[text, fallback, text, tool_use]`, 앞쪽 text 그대로, `fallback` 블록은 받은 모양과 같음, `tool_result`는 경계 뒤 id만. 경계 앞 생각 내용·서명·tool_use id·입력은 다음 요청에 없음. 다음 왕복에도 beta 헤더·`fallbacks`. 응답·메시지 목록·할 일·`GET /`에 대체 모델 값·모델 값 없음, 로그에 대체 모델 값·생각 없음, `fallback=true` |
| `AC18-5` (답 도중 대체, 답 글자) | `test_ac18_5_mid_answer_fallback_reply_joins_text_before_and_after_boundary` | 통과 | text "우유 사기를 ", thinking, fallback, text "기억해 둘게요." → 저장된 답 "우유 사기를 기억해 둘게요."(W-9, 앞뒤 이어 붙임) |
| `AC18-5` (경계가 둘) | `test_ac18_5_only_last_boundary_counts_and_redacted_thinking_before_it_is_dropped` | 통과 | 마지막 `fallback` 앞의 `redacted_thinking`·`thinking`·`tool_use`는 모두 빠짐, 남는 순서 `[text, fallback, fallback, redacted_thinking(R-after), tool_use(tu-c)]`. spec 4.5 문장대로 경계 앞에서 빼는 것은 세 종류뿐이라 앞 `fallback` 블록도 남는 것으로 봄. 실행된 도구는 tu-c 하나 |
| `AC18-5` (경계 없는 답) | `test_ac18_5_fallback_answer_without_boundary_is_plain_answer` | 통과 | 켬이어도 thinking + text 답은 보통 답 |
| `AC18-5` (다음 턴) | `test_ac18_5_next_user_message_does_not_resend_fallback_blocks` | 통과 | 답 도중 대체가 있던 턴 뒤 다음 사용자 메시지 요청에 앞 턴의 `fallback` 블록·생각 없음(spec 4.4) |
| `AC18-5` (대체 모델도 거절) | `test_ac18_5_fallback_model_refusal_is_still_refusal` ×2 | 통과 | 첫 왕복 add_todo 준비 뒤, (가) 경계 없이 iterations가 있는 `refusal`, (나) text + fallback 뒤 `refusal`. 둘 다 201, 비서 답 = POL-47 문장(부분 답 글자 아님), 할 일 없음, 활동 기록 `CANCELLED`, 승인 요청 없음, 사용량 = 첫 왕복 + 거절 응답 iterations 합(29, 6, 7, 5) |
| 확인 스크립트 (키 없음) | `test_ac18_1_check_script_without_key_and_model_names_both_and_exits_1`, `…_names_only_missing_model_and_hides_key_value`, `…_names_only_missing_key_and_hides_model_value`, `…_treats_blank_values_as_missing` | 통과 | 빈 임시 폴더를 cwd로 하위 프로세스 실행(`.env` 없음). 종료 코드 1, 빠진 변수 이름만(있는 쪽 이름은 안 나옴), 키 값·모델 값은 출력에 없음, 공백뿐인 값도 빠진 것으로 봄(W-17), Traceback 없음 |
| 확인 스크립트 (가짜 응답) | `test_ac18_8_check_script_with_wire_mock_reports_steps_usage_and_cache_hit` | 통과 | `build_app(settings, llm=wire.llm())` + `run_checks`. 첫 요청 add_todo → 답, 둘째 요청 답(`cache_read` 789) → 0, HTTP 3번, 줄마다 `stop_reason`(`tool_use`·`end_turn`)과 사용량 숫자, "캐시 적중", 답 글자 출력, 모델·키 값 없음 |
| 확인 스크립트 (`--quiet`) | `test_ac18_1_check_script_quiet_hides_reply_text` | 통과 | `quiet=True`면 답 글자 없음 |
| 확인 스크립트 (캐시 안 맞음) | `test_ac18_8_check_script_cache_miss_is_not_failure` | 통과 | 둘째 `cache_read` 0 → "캐시 안 맞음", 종료 0(SQ-3) |
| 확인 스크립트 (실패) | `test_ac18_1_check_script_fails_when_first_request_adds_no_todo`, `…_fails_and_shows_code_when_model_unavailable`, `…_fails_in_practice_mode` | 통과 | 할 일이 안 생기면 1(AC18-1 흐름), 529 계속이면 1과 `LLM_UNAVAILABLE`, 가짜 LLM(연습 모드)이면 1 |
| live 테스트 건너뛰기 | `test_ac18_1_live_tests_skip_cleanly_without_key_and_model` | 통과 | 하위 프로세스 `pytest -m live`(빈 임시 cwd, 키·모델을 공백으로 덮어 `.env`에 키가 있어도 실제 호출 없음). 종료 0, 요약 `2 skipped, … deselected`, 실패·통과 없음, 건너뛴 이유마다 `ANTHROPIC_API_KEY`, `ASSISTANT_LLM_MODEL` 이름 |

### 3. 이 PR 밖

| 항목 | 어디서 |
| --- | --- |
| `AC18-1` 실제 모델 동작, `AC18-8` 캐시 적중 | 사람 로컬(`uv run pytest -m live`, `uv run python scripts/check_llm.py`, HANDOFF 4-1). CI 통과로는 확인되지 않음(spec 11.4) |
| 스트림으로 이미 흘려 보낸 경계 앞 글자(spec 4.5 셋째 항목), 확인 스크립트 스트림 단계, `test_live_stream_events` | PR 2 (KAN-50) |
| `.env`에만 키가 있을 때 live 테스트가 도는지 | 실제 호출이 필요해 인수 테스트로 덮지 않음(Dev 단위 테스트가 건너뛰기 조건의 `.env` 읽기를 시험한다고 PR 본문에 적음) |

### 4. 결함·질문·하네스 요청

- 코드 결함: 없음.
- **spec 질문 SQ-QA-1 (Dev 제기, QA 동의)**: spec 12장은 `uv run pytest  # 키 없이 전부 (live는 건너뜀)`라고 적었지만, `pyproject.toml`의 `addopts`가 `-m 'not ui and not perf'`라 `live`를 빼지 않는다. 건너뛰기 조건이 spec 11.3대로 키·모델 유무(`.env` 포함)뿐이므로, `.env`에 키·모델을 적은 사람의 맥북에서 그냥 `uv run pytest`를 돌리면 live 테스트 2개가 실제 API를 불러 비용이 든다(QA가 `addopts`를 확인함). 정할 것: (가) `addopts`에 `not live`를 더하고 `-m live`로만 돌린다, (나) 지금처럼 두고 spec 12장 문장을 "`.env`에 키가 있으면 live도 돈다(비용)"로 고친다. QA는 `addopts`를 바꾸지 않았다. Dev는 HANDOFF 4-1·CLAUDE.md에 `-m "not ui and not perf and not live"`를 적어 두었다.
- 문서 보완 제안(동작 영향 없음, 열린 질문 아님): spec 4.5 표의 "SDK 2.20.0은 같은 `/v1/messages`에 `?beta=true`를 붙인다"는 실제와 다르다(Dev 관찰 1). QA 테스트도 켬·꺼짐의 주소(경로·쿼리)가 같음을 확인했다. 다른 점은 헤더·본문 둘이며(메서드는 선 위에서 안 보임) 11.2 기대("나머지 칸은 꺼짐과 같음")와 맞는다. spec을 고칠 때 괄호 문장을 지우면 된다.
- 하네스 요청: 없음. 막힌 곳 메모: 확인 스크립트의 출력 형식(줄 모양)이 PR 본문·문서 문자열에 예시로 없어, 테스트는 형식 대신 숫자·`stop_reason` 값·"캐시 적중"/"캐시 안 맞음" 문구가 들어 있는지만 본다.

### 5. 남은 위험

- 서버 쪽 대체의 실제 응답 모양(`fallback` 블록 칸, `usage.iterations` 항목)은 `tests/llm_wire.py`가 만든 SSE와 SDK 타입 정의로만 확인했다. 실제 API에서 대체가 일어나는 경우는 키가 있어도 재현이 어렵다(거절을 일부러 일으켜야 함).
- spec 4.5 경계 규칙에서 마지막 경계 앞의 **이전 `fallback` 블록**을 남기는지는 문장에 명시돼 있지 않다. QA는 문장 그대로(빼는 것은 생각·암호화 생각·도구 호출 셋) 남는다고 보고 테스트했고 구현도 같다. API가 다음 호출에서 다른 모양을 요구하면 사람 로컬에서도 드러나기 어렵다(위 항목과 같은 이유).
- spec 질문 SQ-QA-1이 정해질 때까지, 로컬 `.env`에 키가 있는 사람이 기본 명령으로 테스트를 돌리면 비용이 든다.

### 6. 실행 명령과 숫자

```bash
uv run pytest -q tests/acceptance/test_ac18_fallback_and_local_check.py   # 21 passed
uv run pytest -q tests/acceptance/test_ac18_real_model.py                 # 35 passed
uv run pytest -q                                                          # 954 passed, 2 skipped (Dev 933 + QA 21), 149 deselected
uv run pytest -q -m live -rs                                              # 키 없음: 2 skipped (이유: ANTHROPIC_API_KEY, ASSISTANT_LLM_MODEL)
uv run ruff check . && uv run ruff format --check .                       # 통과
```

화면 테스트(`-m ui`)는 이 PR이 화면을 바꾸지 않고 로컬에 브라우저가 없어 CI `ui` 결과로 본다.

### 7. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/39 |
| CI (QA 커밋 `133c169`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49343081108 (`test`, `ui`, `allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49343081353 (`build` success). 이 줄을 더한 보고서 커밋에서도 CI를 다시 확인 |
| Allure | 위 실행의 artifact `allure-report`, `AC18` → KAN-46 링크(`tests/allure_support.py`) |
