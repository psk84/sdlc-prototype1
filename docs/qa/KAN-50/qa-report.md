# KAN-50 QA 보고서 (스프린트 5, 모델 트랙: 진행 상태 실시간 표시)

기준: spec `docs/specs/KAN-46/spec.md`(KAN-46·KAN-50 공통 spec, G2 승인)의 KAN-50 부분(3.3 `LlmDelta`·`LlmPort.stream`, 4.3 2·4.6 `restart`, 5.2·5.3·5.4, 6장 계약, 11.2 `AC22` 행), 기획서 S22 `AC22-1`부터 `AC22-7`까지, 정책서 POL-8·9·49. KAN-50의 Dev PR(PR 2a, PR 2b)을 PR마다 절로 더한다.

## PR 2a KAN-50 PR #40 (포트, 가짜 LLM stream, 어댑터 stream, 하네스 진행 상태, prepare/run)

대상 브랜치 `agent/dev-KAN-50-2`, Dev 마지막 커밋 `9ffdec3`(리드가 main `bfed56f`를 merge한 커밋). 이 PR은 spec 13장 경계대로 ①부터 ⑤까지만 담아 **HTTP 스트림 경로가 없다**(⑥은 PR 2b). 그래서 PR 본문 "QA에 넘길 것"과 CLAUDE.md "가짜 어댑터 사용법"(스트림 각본, 진행 상태 받기, 실제 어댑터를 키 없이)대로 `container.chat.run(container.chat.prepare(...), sink)`에 진행 상태 콜백을 넘겨 서비스 층에서 볼 수 있는 것만 확인했다.

QA는 애플리케이션 코드(`app/**`)와 Dev의 단위·API 테스트(`tests/unit/test_harness_progress.py`, `tests/api/test_chat_prepare_run.py` 등)를 읽지 않았다(변이 검사 대상 PR이 아님). 쓴 것: spec, 기획서·정책서, PR 본문, CLAUDE.md 표, `tests/conftest.py`, `tests/acceptance/helpers.py`, `tests/llm_wire.py`(문서 문자열과 공개 함수). 공개 이름은 spec(3.3, 5.3)과 CLAUDE.md에 적힌 것(`LlmDelta`, `ProgressPhase`, `FakeStep.deltas`, `ChatResult.todos_changed`·`approvals_created`)만 썼다.

### 1. 결론

**이 PR에서 확인할 수 있는 범위 모두 통과: `AC22-1`(서비스 층 순서), `AC22-2`(단계 순서·도구마다·내용 없음·`todos_changed`/`approvals_created`), `AC22-4`(실패 뒤 상태), `AC22-7`(지시문·생각 없음), 다시 시도 `restart`. 코드 결함 0, spec 질문 0, 하네스 요청 0.** 인수 테스트 20개(`tests/acceptance/test_qa_ac22_2a_progress.py`), 모두 키 없이, 스레드·실제 시간 없이 돈다. HTTP·SSE가 있어야 하는 부분은 3장 "다음 PR"(결함 아님).

Dev가 적은 다른 점(빈 `text` 조각은 아무것도 보내지 않고 `answering`도 보내지 않음)은 문서와 맞는다(4장). spec 질문으로 올리지 않았다.

### 2. AC별 결과

| AC | 테스트 (`tests/acceptance/test_qa_ac22_2a_progress.py`) | 결과 | 비고 |
| --- | --- | --- | --- |
| `AC22-1` (서비스 층) | `test_ac22_1_no_tool_answer_reports_thinking_then_answering_then_text_chunks` | 통과 | spec 11.2 각본 "안녕하세요 반가워요". 순서 `thinking` → `answering` → `text` 여러 개(2개 이상), 이으면 답, 저장된 비서 답과 같음, 첫 상태 `thinking`(6.5 규칙 1). 상태 값은 모두 `ProgressPhase`의 다섯 값 |
| `AC22-2` | `test_ac22_2_read_write_ask_tools_report_phases_in_order_each_after_thinking` | 통과 | spec 11.2 준비 그대로(할 일 "보고서", list_todos → add_todo → delete_todo → text). 상태가 정확히 `thinking, reading, thinking, writing, thinking, approval, thinking, answering`(5.3: 왕복마다 `thinking`, 도구마다 판단 직후 한 번). `todos_changed` true, `approvals_created` 1, 할 일 "보고서"(승인 대기)·"우유 사기" |
| `AC22-2` (내용 없음) | `test_ac22_2_progress_carries_no_tool_name_input_or_result` | 통과 | 받은 상태·글자 전체에 도구 이름 3개, 도구 입력(제목, 기한, 할 일 id), 결과 칸(`items`, `approval_required`, `todo_id`), 할 일 제목, `{`가 없음. 글자는 마지막 답뿐(5.3 마지막 줄, POL-49) |
| `AC22-2` (도구마다) | `test_ac22_2_same_phase_is_reported_once_per_tool` | 통과 | 한 왕복에 add_todo 둘 → `writing` 두 번(5.3 "같은 단계가 이어져도 도구마다 한 번씩") |
| `AC22-2` (도구 앞 짧은 말) | `test_ac22_2_text_before_tool_matches_spec_example_order` | 통과 | spec 6.5 예와 같은 순서 `thinking, answering, text…, writing, thinking, answering, text…`. `writing` 앞 글자 "확인해 볼게요", 뒤 글자 = 저장된 답(6.5 규칙 4) |
| `AC22-2` (읽기만) | `test_ac22_2_read_only_answer_says_todos_not_changed` | 통과 | `reading` 하나, `todos_changed` false, `approvals_created` 0 |
| `AC22-2` (묻기만) | `test_ac22_2_ask_only_answer_creates_approval_and_changes_no_todo` | 통과 | `approval` 하나, `todos_changed` false(할 일 그대로), `approvals_created` 1 |
| `AC22-2` (모르는 도구) | `test_ac22_2_unknown_tool_reports_no_tool_phase` | 통과 | W-2: 도구 단계 없음(`thinking, thinking, answering`) |
| `AC22-2` (DENY) | `test_ac22_2_denied_tool_reports_no_tool_phase` | 통과 | 앱을 만들기 전에 add_todo를 DENY로(CLAUDE.md "도구 거절 재현"). 도구 단계 없음, 할 일 없음 |
| `AC22-2` (거절) | `test_ac22_2_refusal_after_write_reports_no_change` | 통과 | add_todo + delete_todo 뒤 거절 응답: `todos_changed` false, `approvals_created` 0(spec 5.2), 상태 `thinking, writing, approval, thinking`, 글자 없음, 할 일 그대로 |
| 다시 시도 (가짜) | `test_ac22_restart_from_fake_resets_answer_and_saves_last_text` | 통과 | 각본 `deltas=[text "부분", restart, text "다시"]`(5.4 예). 받은 것이 정확히 `thinking, answering, "부분", thinking, answering, "다시"`(5.3: `restart`면 `thinking`, "첫 글자" 표시를 되돌림). 저장된 답 "다시" |
| 다시 시도 (두 번) | `test_ac22_restart_twice_in_one_call_reports_answering_after_each` | 통과 | `restart` 두 번이면 `answering`이 매번 다시 옴. 저장된 답은 마지막 글자 |
| 빈 조각 | `test_ac22_empty_text_delta_is_not_a_first_letter` | 통과 | 도구 왕복의 빈 `text` 조각에는 `answering` 없음, 다음 호출에서 `answering`은 글자 있는 첫 조각 바로 앞에 한 번(5.3 "첫 답변 글자 바로 앞"). 4장 참고 |
| 다시 시도 (실제 어댑터) | `test_ac22_restart_from_real_adapter_mid_stream_error_then_new_text` | 통과 | MockTransport: 첫 응답 `text_delta` "버릴 글자" 뒤 스트림 중간 오류, 둘째 정상 "새 글자". 순서 `thinking, answering, "버릴 글자", thinking, answering, "새 글자"`(4.6, W-8), 저장된 답 "새 글자", HTTP 2번 |
| 다시 시도 (글자 전) | `test_ac22_restart_not_sent_when_retry_happens_before_any_text` | 통과 | 529 → 200이면 `restart` 없음: `thinking` 한 번, `answering`, 글자(4.6 "글자를 이미 흘려 보냈다면") |
| `AC22-4` (서비스 층) | `test_ac22_4_llm_failure_during_run_saves_nothing_and_releases_send` | 통과 | spec 11.2 각본 1 `FakeStep(error=TimeoutError())`: `run`이 `LlmUnavailableError`(3.3), 받은 상태는 `thinking` 하나, 메시지 0, 할 일 0, 하루 한도 그대로(한도 2에서 두 번 더 201, 셋째 429 `DAILY_LIMIT_EXCEEDED`), 다음 전송 가능(전송 표시 풀림) |
| `AC22-4` (도구 왕복 뒤) | `test_ac22_4_failure_after_successful_tool_round_drops_prepared_change` | 통과 | 각본 2: 첫 왕복 add_todo 성공 뒤 실패. 상태 `thinking, writing, thinking`, 할 일·메시지 0, 한도 그대로, 다음 전송 가능 |
| `AC22-4` (글자 뒤) | `test_ac22_4_failure_after_streamed_text_saves_nothing` | 통과 | 실제 어댑터: 글자를 흘린 뒤 스트림 중간 오류 세 번 → `LlmUnavailableError`. 흘린 글자는 저장되지 않음, 메시지·할 일 0, 다음 전송 201이고 목록은 그 전송의 두 줄뿐 |
| `AC22-7` (가짜) | `test_ac22_7_progress_has_no_system_prompt_or_thinking_from_fake` | 통과 | 각본 도구 왕복 + `provider_content=("THINK",)`. 받은 것 전체에 `THINK`, 지시문 줄(`fake_llm.calls[0].system`의 6자 이상 줄) 없음 |
| `AC22-7` (실제 어댑터) | `test_ac22_7_progress_has_no_thinking_signature_or_tool_input_from_real_adapter` | 통과 | MockTransport 각본 thinking(`생각-표시`, `sig-1`) + tool_use → thinking + text. 받은 것에 생각 내용·서명·도구 id·이름·입력, 요청 `system` 블록의 지시문 줄 없음(4.3 2: `text_delta`만). 상태 `thinking, writing, thinking, answering`, 할 일 생김 |

### 3. 이 PR 밖 (다음 PR, 결함 아님)

| 항목 | 어디서 |
| --- | --- |
| `AC22-1` `seq`(1부터 빈틈없이), `done` 이벤트(저장된 최종 메시지), SSE 형식·머리(6.3) | PR 2b (HTTP 스트림 경로, `tests/acceptance/test_ac22_streaming.py`) |
| `AC22-2` `status` 칸이 `seq`·`phase`뿐, `done.todos_changed`·`approvals_created` 칸 | PR 2b (이 PR은 같은 값의 출처 `ChatResult`까지 확인) |
| `AC22-3` 스트림을 열지 않는 401·400·404·409·429 | PR 2b |
| `AC22-4` 마지막 이벤트 `error` `LLM_UNAVAILABLE` | PR 2b (이 PR은 `run`이 `LlmUnavailableError`를 내고 아무것도 저장하지 않음을 확인) |
| `AC22-5` 끊김 뒤 저장, 그동안 409, `app.stream` 로그 `detached=true` | PR 2b |
| `AC22-6` API: 기존 동기 전송 테스트 그대로 통과 | 이 PR에서도 전체 실행으로 통과(6장). 스트림 경로가 생기는 PR 2b에서 다시 확인 |
| `AC22-4`·`AC22-6` 화면(흘려 받은 글자 지움, 아바타 상태) | KAN-48 화면 PR |
| 확인 스크립트 스트림 단계, `test_live_stream_events` | PR 2b, 사람 로컬 |

### 4. 결함·질문·하네스 요청

- 코드 결함: 없음.
- spec 질문: 없음.
  - Dev가 적은 다른 점(빈 `LlmDelta("text", "")`은 하네스가 `text`도 `answering`도 보내지 않음) 검토: spec 5.3은 `answering`을 "한 LLM 호출의 첫 답변 글자 바로 앞"으로, 6.4는 `text` 이벤트를 "답변 글자 조각"으로 정한다. 빈 조각에는 글자가 없으므로 `answering`을 보내지 않는 것이 문장과 맞고, 빈 `text` 이벤트를 보내라는 문서도 없다. 화면 동작(6.5 규칙 4, 이어 붙인 글자)에도 차이가 없다. 그래서 질문으로 올리지 않았다. QA는 문서에서 나오는 부분(글자 없는 왕복에는 `answering` 없음, 첫 글자 바로 앞에 한 번)만 테스트했고, 빈 `text`를 보내지 않는다는 것 자체는 테스트하지 않았다(문서가 정하지 않음).
- 하네스 요청: 없음. 막힌 곳 메모(막힘은 아님, 문서 보완 제안):
  1. `LlmUnavailableError`의 import 경로가 CLAUDE.md에 없어, `run`의 실패는 예외 클래스 이름(spec 3.3)으로 확인했다.
  2. CLAUDE.md "도구 거절 재현"의 `Decision`은 import 경로가 적혀 있지 않다(`app.application.harness.policy`에서 `DECISIONS`와 함께 가져와 됐다).

### 5. 남은 위험

- 진행 상태는 이 PR에서 작업자 스레드 없이 같은 스레드의 sink로만 받았다. 스레드에서 sink를 부르고 `seq`를 매기는 부분, 끊긴 뒤 sink가 예외를 내지 않는 부분(5.3 첫 줄, 7장)은 PR 2b에서야 확인된다.
- 실제 어댑터의 `restart`는 `tests/llm_wire.py`가 만든 스트림 중간 오류로만 확인했다. 실제 API의 스트림 중간 오류 모양은 사람 로컬에서도 일부러 만들기 어렵다.
- `AC22-1`의 "여러 개"는 가짜 LLM의 4자 조각으로 본 것이다. 실제 모델의 조각 크기는 모델이 정한다.

### 6. 실행 명령과 숫자

```bash
uv run pytest -q tests/acceptance/test_qa_ac22_2a_progress.py   # 20 passed
uv run pytest -q -m "not ui and not perf"                        # 1092 passed, 2 skipped (Dev·main 1072 + QA 20), 153 deselected
uv run pytest -q -m eval                                         # 23 passed
uv run ruff check . && uv run ruff format --check .              # 통과
```

화면 테스트(`-m ui`)는 이 PR이 화면을 바꾸지 않고 로컬에 브라우저가 없어 CI `ui` 결과로 본다.

### 7. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/40 |
| CI (QA 커밋 `694601c`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49359181761 (`test`, `ui`, `allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49359181931 (`build` success). 이 줄을 더한 보고서 커밋에서도 CI를 다시 확인 |
| Allure | 위 실행의 artifact `allure-report`, `AC22` → KAN-50 링크(`tests/allure_support.py`) |

## PR 2b KAN-50 PR #42 (스트리밍 경로 `POST /v1/conversations/{id}/messages/stream`)

대상 브랜치 `agent/dev-KAN-50-2b`, Dev 마지막 커밋 `9eb6313`(리드가 main `563e054`를 merge한 커밋). spec 13장 ⑥: SSE 이벤트 `status`·`text`·`done`·`error`와 `seq`, keepalive, 안전 상한(W-13), 끊김 처리, `app.stream` 끝 로그, 확인 스크립트 (3) 스트림 단계, `test_live_stream_events`. PR 2a 절 3장에서 이 PR로 미룬 것(`seq`, SSE 형식, `done`·`error`, `AC22-3`, `AC22-5`, 스트림 경로의 `AC22-6` API, HTTP 층 `AC22-4`)을 모두 HTTP로 확인했다.

QA는 애플리케이션 코드(`app/**`, `scripts/**`)와 Dev 테스트(`tests/api/test_stream_messages.py`, `tests/unit/test_check_llm.py` 등)를 읽지 않았다(변이 검사 대상 PR이 아님). 쓴 것: spec(6장, 7장, 9장, 11.2 `AC22` 행, 11.4), 기획서 S22, 정책서 POL-8·16·17·39·44·47·49와 8장, KAN-4 spec 3·4·5장, PR 본문 "QA에 넘길 것", CLAUDE.md "가짜 어댑터 사용법" 표("스트림 전송 읽기" 등), `tests/conftest.py`, `tests/sse.py`(공개 함수와 문서 문자열), `tests/llm_wire.py`, 기존 QA 인수 도우미(`tests/acceptance/helpers.py`, `test_ac18_real_model.py`의 `real_app`, `test_ac18_fallback_and_local_check.py`의 `_run_checks`).

### 1. 결론

**이 PR 범위의 API 쪽 AC 모두 통과: `AC22-1`, `AC22-2`, `AC22-3`, `AC22-4`(API), `AC22-5`, `AC22-6`(API), `AC22-7`. 코드 결함 0, spec 질문 0, 하네스 요청 0.** 인수 테스트 `tests/acceptance/test_ac22_streaming.py` 33개 함수(매개변수 포함 41개), 키 없이 돌고 실제 sleep·폴링이 없다. LLM에서 막아 둘 때는 `FakeStep(wait=Gate())`(`threading.Event`를 이어받아 가짜 LLM이 기다리기 시작하면 `reached`를 켬)로 막힌 지점에 닿았는지를 기다림 없이 안다. 409·끊김·표시 잃음은 파일 SQLite. 같은 파일을 로컬에서 5번, 동시성 6개는 15번 더 연속 돌려 모두 통과.

Dev가 바꾼 기존 QA 인수 파일 `tests/acceptance/test_ac18_fallback_and_local_check.py`(확인 스크립트 각본에 스트림 응답 하나, HTTP 호출 기대 3 → 4)는 **받아들인다**(4장).

### 2. AC별 결과

| AC | 테스트 (`tests/acceptance/test_ac22_streaming.py`) | 결과 | 비고 |
| --- | --- | --- | --- |
| `AC22-1` | `test_ac22_1_no_tool_answer_streams_thinking_text_chunks_then_done` | 통과 | spec 11.2 각본 "안녕하세요 반가워요". `status thinking`, `status answering`, `text` 2개 이상, `done` 순서. `seq` 1부터 빈틈없이, `sse.order_problems` 빈 목록(6.4·6.5). 이은 글자 = `done.assistant_message.content`, `todos_changed` false, `approvals_created` 0 |
| `AC22-1` (저장된 최종 메시지) | `test_ac22_1_done_messages_are_the_saved_messages` | 통과 | `done` 칸이 6.4 그대로 다섯 개, `user_message`·`assistant_message`가 `GET …/messages` 항목과 같은 칸·같은 값(`MessageOut`). 본문 앞뒤 공백 정리, `ai_generated` user false·assistant true |
| `AC22-1` (형식) | `test_ac22_1_success_response_head_and_sse_line_format` | 통과 | 6.3: 200, `text/event-stream; charset=utf-8`, `Cache-Control: no-cache`, `X-Accel-Buffering: no`. 줄은 `event:`·`data:`·빈 줄뿐, `id:`·`retry:` 없음, `data`는 한 줄 JSON 객체, `\u` 탈출 없이 한글 그대로 |
| `AC22-1` (표시 풀림) | `test_ac22_1_send_is_released_after_done` | 통과 | `done` 뒤 곧바로 동기 201, 다시 스트림 `done`(POL-39) |
| `AC22-1` (다시 시도) | `test_ac22_1_restart_clears_collected_text_and_done_is_last_call_text` | 통과 | `deltas=[text "부분", restart, text "다시"]` → 상태 `thinking, answering, thinking, answering`, `sse.answer_text` = "다시" = 저장된 답(6.5 규칙 4, W-8) |
| `AC22-1` (`done`이 기준) | `test_ac22_1_done_content_wins_over_streamed_text_on_refusal` | 통과 | 글자 "부분"을 흘린 뒤 거절 → `done.assistant_message.content`는 POL-47 문장(6.5 규칙 5) |
| `AC22-2` | `test_ac22_2_read_write_ask_tools_stream_phases_and_done_flags` | 통과 | spec 11.2 준비 그대로(할 일 "보고서", list_todos → add_todo → delete_todo → text). 상태 정확히 `thinking, reading, thinking, writing, thinking, approval, thinking, answering`, `status` 칸은 `seq`·`phase`뿐, `done.todos_changed` true, `approvals_created` 1 |
| `AC22-2` (원문 없음) | `test_ac22_2_events_carry_no_tool_name_input_or_result` | 통과 | `done` 앞 모든 이벤트에 도구 이름 5개, 입력(제목·기한·할 일 id), 결과 칸(`"items"`, `approval_required`, `todo_id`), 할 일 제목, `tool` 없음. `done`에도 도구 결과 칸 없음 |
| `AC22-2` (읽기만) | `test_ac22_2_read_only_answer_says_todos_not_changed` | 통과 | `reading` 하나, `todos_changed` false |
| `AC22-2` (묻기만) | `test_ac22_2_ask_only_answer_creates_approval_without_changing_todos` | 통과 | `approval` 하나, `todos_changed` false, `approvals_created` 1, 할 일 그대로 |
| `AC22-2` (6.5 예) | `test_ac22_2_text_before_tool_matches_spec_example` | 통과 | 도구 앞 짧은 말 "확인해 볼게요" → `writing` → `thinking` → `answering` → 답 → `done`, 6.5 예와 같은 순서 |
| `AC22-3` 401 | `test_ac22_3_missing_or_bad_user_id_is_401_json` (4건) | 통과 | 헤더 없음·빈 값·틀린 글자·65자(KAN-4 3장 형식). JSON `UNAUTHORIZED`, `Content-Type` `application/json`(`text/event-stream` 아님), LLM 호출 0, 메시지 0 |
| `AC22-3` 400 | `test_ac22_3_invalid_body_is_400_json` (6건), `test_ac22_3_not_json_body_is_400_json` | 통과 | 빈 내용, 공백뿐, 4,001자, 칸 없음, 숫자, null, JSON 아닌 본문 → `INVALID_REQUEST`, 저장·LLM 호출 없음 |
| `AC22-3` (경계) | `test_ac22_3_4000_chars_is_accepted` | 통과 | 4,000자는 `done`(POL-4) |
| `AC22-3` 404 | `test_ac22_3_missing_or_other_users_conversation_is_404_json` | 통과 | 없는 대화, 다른 사용자(bob)의 대화 → `CONVERSATION_NOT_FOUND` |
| `AC22-3` 429 | `test_ac22_3_daily_limit_exceeded_is_429_json` | 통과 | 한도 2를 동기 하나·스트림 하나로 다 씀(둘이 같이 셈, 6.1) → `DAILY_LIMIT_EXCEEDED`, LLM 호출 늘지 않음, 메시지 4개 그대로 |
| `AC22-3` 409 (스트림이 막음) | `test_ac22_3_answer_in_progress_on_stream_is_409_json` | 통과 | 파일 SQLite, 첫 스트림을 LLM에서 막음(첫 이벤트 `{"seq":1,"phase":"thinking"}`은 막힌 채로 옴) → 같은 사용자의 다른 대화로 스트림 409 JSON, 저장 없음. 놓으면 첫 스트림 `done` |
| `AC22-3` 409 (동기가 막음) | `test_ac22_3_answer_in_progress_on_sync_is_409_json` | 통과 | 6.2 "동기·스트림 어느 쪽이든": 동기 요청을 막아 두고 스트림 409, 놓으면 동기 201 |
| `AC22-4` | `test_ac22_4_llm_failure_ends_with_llm_unavailable_and_saves_nothing` | 통과 | spec 11.2 각본 `FakeStep(error=TimeoutError())`: 이벤트 정확히 `status`(thinking), `error`(`seq` 2, 칸 `seq`·`error`, 코드 `LLM_UNAVAILABLE`). 메시지 0, 할 일 0, 하루 한도 그대로(한도 2에서 두 번 더 성공, 셋째 429), 다음 전송 가능 |
| `AC22-4` (문장) | `test_ac22_4_error_message_is_the_same_sentence_as_the_http_error` | 통과 | 6.4: `error.message` = 같은 코드의 동기 503 응답 `message` |
| `AC22-4` (도구 왕복 뒤) | `test_ac22_4_failure_after_successful_tool_round_drops_prepared_change` | 통과 | spec 11.2 둘째 준비: add_todo 성공 뒤 실패, 상태 `thinking, writing, thinking`, 마지막 `error`, 할 일·메시지 0, 한도 그대로 |
| `AC22-4` (글자 뒤) | `test_ac22_4_failure_after_streamed_text_saves_nothing` | 통과 | 실제 어댑터(MockTransport): 글자를 흘린 뒤 스트림 중간 오류가 세 번(첫 시도 + 다시 시도 2, POL-47) → `error`. 흘린 글자는 저장되지 않음, 다음 전송 `done`이고 목록은 그 두 줄뿐 |
| `AC22-4` (표시 잃음) | `test_ac22_4_lost_send_lease_before_apply_is_llm_unavailable` | 통과 | 6.4 "적용 직전 전송 표시를 잃음": 스트림을 막은 채 시계를 91초(표시 90초) 넘기고 동기 요청이 표시를 잡아 201 → 놓으면 스트림은 `error` `LLM_UNAVAILABLE`, 막힌 요청의 할 일·메시지 없음 |
| `AC22-5` | `test_ac22_5_disconnected_stream_still_saves_answer_and_blocks_new_sends` | 통과 | spec 11.2 그대로(파일 SQLite, `FakeStep(wait=…)`, 첫 이벤트만 읽고 닫음): 첫 이벤트 `thinking`, 그동안 동기 409·스트림 409·승인 결정 409(6.6, POL-44), 놓고 `join_all(10)` 뒤 목록에 답 저장, `app.stream` 끝 로그 한 줄 `outcome=done … detached=true`, 끝난 뒤 다시 보내기 201 |
| `AC22-5` (끝 로그) | `test_ac22_5_stream_end_log_has_counts_but_no_content`, `test_ac22_5_error_stream_end_log_has_error_code` | 통과 | spec 9장 칸(`user_id`, `outcome`, `error_code`, `llm_rounds`, `events`=받은 이벤트 수, `duration_ms`, `detached=false`), 본문·답 글자·도구 이름·입력 없음(POL-17). 실패면 `outcome=error error_code=LLM_UNAVAILABLE` |
| `AC22-6` (API) | `test_ac22_6_sync_send_still_returns_201_with_both_messages`, `test_ac22_6_stream_answer_is_in_llm_context_of_next_sync_send` + 기존 동기 전송 테스트 전체 | 통과 | 동기 201 `{"user_message", "assistant_message"}`(KAN-4 4장) 그대로, 동기·스트림·동기가 한 대화에 차례대로 쌓이고, 스트림으로 저장된 답이 다음 동기 전송의 LLM 맥락에 들어감. 기존 동기 테스트는 전체 실행(6장)에서 모두 통과 |
| `AC22-7` (가짜) | `test_ac22_7_events_have_no_system_prompt_or_thinking_from_fake` | 통과 | 도구 왕복 + `provider_content=("THINK",)`: 응답 본문 전체에 `THINK`, 지시문 줄(`fake_llm.calls[0].system`의 6자 이상 줄) 없음 |
| `AC22-7` (실제 어댑터) | `test_ac22_7_events_have_no_thinking_or_signature_from_real_adapter` | 통과 | MockTransport 각본 thinking(`생각-표시`, 서명) + tool_use → thinking + text: 본문에 생각 내용·서명·도구 id·이름, 요청 `system` 블록의 지시문 줄 없음. 저장된 답 "추가했어요." |
| 확인 스크립트 (3) (spec 11.4) | `test_ac22_1_check_script_stream_step_prints_event_names_in_order`, `test_ac22_4_check_script_fails_when_stream_step_ends_with_error` | 통과 | 가짜 응답(MockTransport)으로: 성공이면 종료 0, HTTP 4번, 이벤트 이름이 `status` … `text` … `done` 순서로 한 줄에 찍힘. 스트림 단계가 `error`(529 세 번)로 끝나면 종료 1과 `LLM_UNAVAILABLE`. 모델 값·키는 찍지 않음 |

### 3. 이 PR 밖 (다음 PR, 결함 아님)

| 항목 | 어디서 |
| --- | --- |
| `AC22-4` 화면: 흘려 받은 글자 지움, 입력한 문장 남김 | 다음 PR: KAN-48 PR 6a (화면 스트림 표시) |
| `AC22-6` 화면: 아바타 상태와 답 글자가 차례로, 끝나면 저장된 답(AI 답변 표시 포함)으로 바뀜 | 다음 PR: KAN-48 PR 6a |
| 화면이 끊긴 뒤 목록 다시 읽기(6.6, 때와 횟수는 KAN-48 spec) | 다음 PR: KAN-48 PR 6a |
| 실제 모델의 스트림 이벤트 순서(`test_live_stream_events`), 확인 스크립트 (3)의 실제 실행 | 사람 로컬(HANDOFF 4-1). CI에서는 `test_live_stream_events`가 키·모델 없음으로 건너뜀(6장) |

### 4. 결함·질문·하네스 요청

- 코드 결함: 없음.
- spec 질문: 없음.
- 하네스 요청: 없음. 막힌 곳 메모(막힘은 아님):
  1. CLAUDE.md "LLM에서 막아 두기"는 Event를 놓을 때까지 멈춘다고만 적혀 있어, 동기 요청이 LLM 단계(전송 표시를 쥔 상태)에 닿았는지 알 방법이 없었다(기존 QA는 표시 수를 폴링). 이번에는 `threading.Event`를 이어받아 `wait`가 불릴 때 신호를 켜는 `Gate`로 풀었다. 문서에 "가짜 LLM은 `wait.wait(timeout)`을 부른다"는 한 줄이 있으면 다음 QA가 같은 방법을 바로 쓸 수 있다.
  2. 테스트 결함 둘을 QA가 고쳤다: (가) 정책서 8장 "화면 문구"를 HTTP `message`와 같다고 잘못 봤다(그 칸은 화면 코드가 대조하고, 6.4는 "같은 코드의 HTTP 에러 응답과 같은 문장"만 정한다). (나) 표시 잃음 시나리오에서 각본 순서(FIFO)를 잘못 넣어 동기 요청이 스트림의 둘째 단계를 가져갔다.
- **Dev가 바꾼 QA 인수 파일 검토: 받아들임.** `test_ac18_fallback_and_local_check.py`의 `_check_script_responses`에 스트림 응답 하나를 더하고 `len(wire.bodies)` 기대를 3 → 4로 바꿨다. spec 11.4는 확인 스크립트가 (1) 할 일 추가 요청 (2) 같은 대화로 두 번째 요청 (3) 스트림 전송을 차례로 한다고 정한다. (1)은 tool_use → text로 HTTP 2번, (2)·(3)은 각 1번이라 4번이 문서에서 나오는 값이다. 바뀐 것은 준비(각본 한 줄)와 그에 따른 호출 수뿐이고, 다른 단언(종료 코드, `stop_reason`, 사용량 숫자, 캐시 적중·안 맞음, 키·모델 값 없음, `--quiet`)은 그대로다. 스트림 단계 자체(이벤트 이름 순서, 실패면 종료 1)는 이 PR의 새 인수 테스트 2개로 따로 덮었다.

### 5. 남은 위험

- keepalive(15초, 6.3)와 안전 상한(W-13, 90초)은 실제 시간을 기다려야 HTTP로 보이므로 인수 테스트에 없다. Dev 단위 테스트(가상 시간)만 덮는다. 상한에 걸린 뒤에도 작업자가 표시를 쥐고 있으면 답을 저장할 수 있다는 PR 본문의 설명은 spec 7장 5와 맞지만, 그 경우 화면은 `error`를 받고 목록에는 답이 생긴다(KAN-48 화면이 6.6처럼 목록을 다시 읽으면 보임).
- `error` `DAILY_LIMIT_EXCEEDED`(③에서 한도를 다시 셀 때 넘음)와 `INTERNAL_ERROR`는 공개 인터페이스로 만들 길이 없어 확인하지 않았다(전송 표시가 같은 사용자의 다른 전송을 막으므로). AC에는 없는 6.4 표의 칸이다.
- `AC22-5`의 `detached=true`는 TestClient가 `with`를 나갈 때 서버에 끊김을 알리는 시점에 기댄다. 20번 연속 통과했지만 실제 서버(uvicorn)의 끊김 감지는 다를 수 있다. 저장·409 부분은 시점과 상관없다.
- `AC22-1`의 "글자 조각 여러 개"는 가짜 LLM의 4자 조각으로 본 것이다.

### 6. 실행 명령과 숫자

```bash
uv run pytest -q tests/acceptance/test_ac22_streaming.py   # 41 passed (함수 33개)
uv run pytest -q -m "not ui and not perf"                  # 1172 passed, 3 skipped (live), 208 deselected
uv run pytest -q -m eval                                   # 23 passed
uv run ruff check . && uv run ruff format --check .        # 통과
```

1172 = 브랜치(main merge 포함) 1131 + QA 41. 3 skipped는 live(`test_live_stream_events` 포함, 키·모델 없음). 화면 테스트(`-m ui`)는 이 PR이 화면을 바꾸지 않고 로컬에 브라우저가 없어 CI `ui` 결과로 본다.

### 7. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/42 |
| CI (QA 커밋 `e7bcbd5`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49382124543 (`test`, `ui`, `allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49382124436 (`build` success). 이 줄을 더한 보고서 커밋에서도 CI를 다시 확인 |
| Allure | 위 실행의 artifact `allure-report`, `AC22` → KAN-50 링크(`tests/allure_support.py`) |
