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
