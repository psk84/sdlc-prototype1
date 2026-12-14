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
