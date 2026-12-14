# KAN-46 spec 리뷰 (스프린트 5, 모델 트랙)

작성: Review Agent · 2026-12-15 · 기준: spec `docs/specs/KAN-46/spec.md`(G2 승인, 사람 위임), 기획서 S18 `AC18-1`부터 `AC18-8`까지, 정책서 POL-8·16·17·19·20·46·47·48, QA 보고서 `docs/qa/KAN-46/qa-report.md`. 이 spec의 Dev PR(1a, 1b, KAN-50 PR 2)을 PR마다 절로 더한다.

## PR 1a KAN-46 실제 모델 어댑터 (PR #37, `agent/dev-KAN-46-1`, 중간 PR)

대상: Dev 커밋 6개(`5eefaa8`부터 `0c09daa`까지), QA 커밋 2개(`a5d3ca5`, `8499113`), 리뷰 커밋. main `2a6cce7` 위. 범위 밖(지적하지 않음): 서버 쪽 대체 켬(4.5 뒷부분, PR 1b), live 테스트·`scripts/check_llm.py`(PR 1b), 스트리밍 경로(PR 2, KAN-50), 화면 "연습 모드"(PR 5c).

### 1. 결론

**merge 가능.** spec 3장·4장(대체 제외)·5.1·5.4·8장·9장대로다. 주요 1건(R-1, 로그 수준을 DEBUG로 두면 SDK 로거가 메시지 본문·생각·지시문을 찍음)은 이 PR에서 고치고 테스트를 더했다. 차단 0, 남은 주요 0, 사람 결정 항목 없음. 크기 498줄은 리드가 G2 위임으로 예외를 승인했다(아래 "크기" 행). D-4 중간 PR 조건을 채운다(merge는 리드).

**Dev 해석으로 spec을 고친 수: 0.** (Dev의 해석 7건은 PR 본문 "spec과 다르게 한 점"에 있고 모두 spec 문구 안이거나 PR 1b·2 몫이라 spec을 고치지 않았다.)

### 2. 지적 목록

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 주요 | `app/main.py:33` (`create_app` 로그 설정) | POL-17(로그에 대화 내용·메시지 본문 없음), POL-47(생각 내용 저장 안 함), spec 9장 "남기지 않는 것", 10장 비밀값(모델 이름이 로그에 없음) | SDK 로거 `anthropic._base_client`는 DEBUG에서 `Request options: {...}`로 요청 전체(지시문, 메시지 본문, 앞 왕복의 생각 블록과 서명, 모델 이름)를 찍는다. 앱은 루트를 WARNING, `app`만 `LOG_LEVEL`로 두지만, 운영에서 루트를 DEBUG로 두거나 SDK 환경 변수 `ANTHROPIC_LOG=debug`를 켜면(SDK가 import 때 `anthropic` 로거를 DEBUG로 바꿈) 그대로 나온다. QA가 남은 위험으로 올린 것을 재현했다(고치기 전 테스트가 메시지 본문으로 실패). POL-17은 로거를 가리지 않는 정책이라 운영 위험(로그)으로 주요 | 고침 `4003faf`: `create_app`이 `anthropic` 로거를 늘 WARNING으로 고정(SDK의 WARNING 이상 줄에는 요청 본문이 없음을 SDK 원본에서 확인). 테스트 `tests/api/test_llm_log_guard.py` 2개: 루트 DEBUG, `ANTHROPIC_LOG=debug` 각각에서 실제 어댑터(MockTransport) 두 왕복 뒤 모든 로그 줄에 본문·생각·서명·지시문·모델 이름 없음, 앱의 `llm call ok`는 남음 |
| R-2 | 경미 | `.env.example:15` | spec 8장(`.env.example`의 `LLM_REFUSAL_FALLBACK`는 `default`) | 이 PR은 값을 비워 뒀다. 어댑터 연결이 PR 1b라 채워도 효과가 없다는 Dev 해석(PR 본문 3)이 맞다 | 후속: PR 1b에서 `default`로 바꾼다(PR 1b 리뷰에서 확인) |

### 3. 문서 대조표

| spec | 결과 | 확인 |
| --- | --- | --- |
| 1장 결정 요약 | 맞음 | 스트림 도우미 + `get_final_message`, `thinking` 안 보냄, 캐시 표시 두 곳, 거절 먼저, SDK `max_retries=0`, 사용량 4칸, 시작 검사, `/health` `llm_mode`. 대체·스트리밍 경로는 1b·2 |
| 2장 패키지 구조 | 맞음 | 표의 PR 1 파일만 바뀜. `application/`은 SDK를 import하지 않음(`provider_content`는 `tuple[Any, ...]`), `tests/unit/test_architecture.py` 통과 |
| 3.1 `TokenUsage`, `Message.usage` | 맞음 | frozen, 칸별 `__add__`, 비서 답만 값. 503이면 저장 없음 |
| 3.2 마이그레이션 0006 | 맞음 | down_revision 0005, `add_column` 넷, downgrade `batch_alter_table`. 네 칸 모두 NULL이면 `usage=None`. `MessageOut`에 칸 없음(Q-33). 빈 DB·0005 DB·downgrade 테스트 |
| 3.3 포트 타입 | 맞음 | `SystemPrompt(stable, context).text()`, `LlmMessage·LlmResponse.provider_content`, `refused`, `usage`. `LlmDelta`·`stream`은 PR 2 |
| 4.1 만들기와 요청 모양 | 맞음 | 표의 인자만 보냄, `output_config`는 effort가 있을 때만. `refusal_fallback` 인자는 PR 1b. 도구가 비면 `tools`를 빼는 것은 spec에 없지만 운영에서는 늘 7개(Dev 해석 6, 영향 없음) |
| 4.2 캐시 | 맞음 | `system[0]`·`tools[-1]`에만 `cache_control`, 날짜 줄은 `system[1]`, 문구 그대로(W-19). 날을 바꿔도 `tools`·`system[0]` 바이트 같음(단위·인수 테스트) |
| 4.3 스트림 읽기·해석 | 맞음 | 이벤트마다 마감 검사, `stop_reason` 표 그대로(refusal 먼저, `max_tokens`+도구는 503, `pause_turn` 등 503), 문자열 `input`은 `json.loads`. `fallback` 경계 규칙은 PR 1b |
| 4.4 메시지 변환·생각 블록 | 맞음 | `provider_content`를 고치지 않고 넘김. 실제 SDK 객체가 직렬화될 때 덧붙는 칸이 없는지 MockTransport로 둘째 요청 본문을 따로 확인함(thinking·text·tool_use 블록 칸이 API 형식 그대로). 다음 사용자 메시지에는 생각 없음 |
| 4.5 거절 | 맞음 | `refused=True`, 내용 읽지 않음. 서버 쪽 대체 켬은 PR 1b(범위 밖) |
| 4.6 다시 시도와 마감 | 맞음 | 최대 3번, 429·5xx·529·연결 오류·스트림 중간 `overloaded_error`·`rate_limit_error`·`api_error`. 0.5초·1.0초, `retry-after`가 크면 그 값, 기다린 뒤 마감이면 기다리지 않음(`>=`, Dev 해석 5). SDK `timeout = min(남은 시간, 20)`. `sleep`·`monotonic` 주입 |
| 4.7 사용량 | 맞음 | 네 칸, 캐시 칸 없으면 0, `iterations`가 있으면 그 합, 거절도 셈 |
| 4.8 시작 검사·연습 모드 | 맞음 | 빠진 이름만 정해진 순서로, 공백도 없음(W-17), 값 없음. `hide_input_in_errors=True`. `llm_mode`는 `AnthropicLlm`이면 real |
| 4.9 실패 로그 | 맞음 | `error_type status api_error_type api_request_id attempt retry`, 없는 칸은 `-`. 예외 메시지·본문 없음 |
| 5.1 거절 처리 | 맞음 | 도구 실행 안 함, `REFUSAL_REPLY` POL-47 문장, 모아 둔 변경·승인 초안 버림, 활동 기록 `cancel`, 사용자 메시지 저장(한도 셈), `reply refused` INFO |
| 5.2·5.3 준비/실행·진행 상태 | 해당 없음 | PR 2 |
| 5.4 가짜 LLM | 맞음 | `FakeCall.system`은 문자열, `system_prompt` 원본, 각본에 `refused·usage·provider_content`. `stream`은 PR 2 |
| 6장·7장 스트리밍 | 해당 없음 | PR 2 |
| 8장 환경 변수 | 맞음 | 기본값 60·90·4096(`ge=1`), `LLM_EFFORT` 다섯 값, `LLM_REFUSAL_FALLBACK`은 `default`만, 빈 값은 없음. `.env.example`의 대체 값만 R-2 |
| 9장 로그 | 다름 → 고침(R-1) | `app.llm` 성공·실패, `app.chat` `reply refused`는 맞음. SDK 로거가 DEBUG에서 본문을 찍는 길을 막음. `app.stream`은 PR 2 |
| 10장 비기능 | 맞음 | 키 없는 CI 통과(live 1개 건너뜀). `rg`로 모델 이름·키 패턴 없음. perf는 CI. 날짜는 주입 시계 |
| 11.1 키 없는 시험 | 맞음 | `tests/llm_wire.py`(httpx2 MockTransport), `JIRA_KEYS`에 `AC18 → KAN-46`. `AC22`는 PR 2 |
| 11.2 매핑 | 맞음 | 이 PR 행 모두 테스트 있음(QA 인수 35개 + Dev 단위·API). spec이 정했지만 AC 밖인 동작(stop_reason 표, 다시 하는 오류 표, 기다림 계산, 이벤트마다 마감, `iterations` 합, 깨진 도구 JSON, 빈 글자, 실패 로그 모양)도 `tests/unit/test_anthropic_stream.py`·`test_anthropic_llm.py`에 있음. live·확인 스크립트는 PR 1b |
| 11.3 기존 테스트 영향 | 맞음 | 표의 줄 그대로. 표 밖 6건도 spec 근거가 있고 테스트 의도는 그대로다(아래 4장) |
| 11.4 실제 확인 | 해당 없음 | PR 1b (사람 로컬) |
| 12장 실행 명령 | 맞음 | `CLAUDE.md` 6장·`README.md` 갱신. `docs/HANDOFF.md` 로컬 확인 순서는 PR 1b |
| 13장 PR 분할 | 맞음 | 13장이 미리 정한 1a/1b 경계(대체와 ⑦을 1b로). 중간 PR(D-4) |
| **크기** | **G2 위임 크기 예외** | 테스트를 뺀 `app/` 변경 **498줄**(추가 428, 삭제 70, `git diff --numstat origin/main...HEAD -- app/`; Dev 493 + 리뷰 R-1 5). spec 예상 PR 1 전체 약 362(1a 몫 약 322). D-9 400 초과. PR 본문에 이유와 더 나눌 커밋 경계가 있음. 리드가 사람이 2026-12-14 23:00 위임한 G2 권한("G2도 확인하고 승인해줘")으로 예외 승인: 어댑터 하나를 다시 쓴 한 덩어리이고 약 70줄은 삭제이며, 더 나누면 QA·리뷰 왕복만 늘고 위험은 줄지 않는다. 기록: `docs/sprints/sprint5-plan.md` 기록 표 |
| 14장 W-n | 맞음 | W-5, W-6, W-7, W-10, W-11, W-14, W-15(최상위 `cache_control` 없음), W-16, W-17, W-19 이 PR에서 맞음. W-9는 1b, W-1~4·8·12·13·18은 PR 2·화면 |
| 15장 SQ-n | 맞음 | SQ-1(키 필수), SQ-6, SQ-8(연습 모드 0), SQ-9(`anthropic>=2.20`, `uv.lock` 2.20.0). SQ-2는 설정 검사만, 연결은 1b |

정책서 확인: POL-8(마감 60초, 503이면 아무것도 저장 안 함), POL-16·Q-27(거절도 하루 한도), POL-17(R-1 수정 뒤 맞음), POL-19(키는 환경 변수만, `repr=False`, 오류 문장에 값 없음), POL-20(코드·문서·예시 설정에 모델 이름 없음), POL-38(거절이면 활동 기록 취소됨), POL-39(전송 표시 90초 > 마감 60초 검사 유지), POL-46(API 쪽, 화면은 5c), POL-47, POL-48 맞음.

체크리스트 6장: 화면 변경 없음(I-16·I-21 해당 없음). uuid `id` 정렬을 새로 쓰는 곳 없음(I-31). 측정 테스트 변경 없음(I-22). 쌓인 PR 아님(base main).

### 4. spec 11.3 밖 기존 테스트 변경 (지시 4)

| 테스트 | 바뀐 것 | spec 근거 | 판단 |
| --- | --- | --- | --- |
| `tests/acceptance/test_ac1_conversations.py::test_ac1_4_health_needs_no_header` | 기대 `{"status":"ok","llm_mode":"practice"}` | 4.8 (`/health`에 `llm_mode`), 11.3의 `test_health.py` 줄과 같은 이유 | 맞음 |
| `tests/acceptance/test_h_lease_ownership.py` `LEASE_EXPIRED_S` 61 → 91 | 준비값 | 8장 `SEND_LEASE_SECONDS` 기본 90(Q-24). 61초면 만료가 아니라 테스트 전제가 깨짐 | 맞음 |
| `tests/unit/test_approval_service.py::test_lease_lost_before_apply_…` 61 → 91초 | 준비값 | 같음 | 맞음 |
| `tests/acceptance/test_ac5_limits.py::test_ac5_3_…` `timeout_s <= 30` → `<= 60` | 기대(상한) | 8장 `LLM_TIMEOUT_SECONDS` 기본 60. 11.3이 같은 테스트의 `delay_s`·id·주석을 이미 바꿈. 상한이 마감과 같은 값으로 따라감(약해지지 않음) | 맞음 |
| `tests/unit/test_migrations.py::test_db_made_by_create_all_is_stamped_then_upgraded` | create_all DB에서 0006 칼럼 4개도 지움 | 3.2. 지우지 않으면 0006 이전 DB를 흉내 내지 못해 업그레이드 검사가 무의미해짐(0004 칼럼을 지우던 방식과 같음) | 맞음 |
| `tests/unit/test_time_and_prompt.py`, `tests/unit/test_tools_repeat.py` `.build(...).text()` | 호출 모양 | 3.3·4.2(`build`가 `SystemPrompt`를 돌려줌), 5.4(`text()`가 같은 줄을 담음). 검사하는 문장은 그대로 | 맞음 |

### 5. QA spec 질문·하네스 요청 처리

- spec 질문: 0건.
- 하네스 요청: 0건. QA 문서 보완 메모 2개는 코드로 확인하고 `CLAUDE.md` "가짜 어댑터 사용법"의 "실제 어댑터를 키 없이" 줄에 적었다: (1) `LlmConfigError`는 `app.adapters.outbound.llm.anthropic_llm`, (2) 마감 시험은 `VirtualMonotonic`을 먼저 만들어 각본 함수·`wire.llm(monotonic=…)`·`create_app(monotonic=…)`에 같이 넘긴다.
- QA 남은 위험 "로그 수준 DEBUG에서 SDK 로그": R-1로 고침.

### 6. 남은 위험, merge 전에 사람이 볼 것

- 실제 모델 동작(`AC18-1`)과 캐시 적중(`AC18-8`)은 CI로 확인되지 않는다. 생각 블록·거절 응답의 실제 모양도 `tests/llm_wire.py`가 만든 SSE로만 봤다. PR 1b의 `-m live`·`scripts/check_llm.py`를 사람이 로컬 `.env`로 돌려야 확인된다(spec 11.4).
- R-1 뒤로는 `ANTHROPIC_LOG=debug`로 SDK 디버그 로그를 볼 수 없다(POL-17 때문에 의도한 동작). SDK 요청을 들여다봐야 하면 `tests/llm_wire.py`의 `wire.bodies`를 쓴다.
- `LLM_REFUSAL_FALLBACK=default`를 지금 넣어도 설정 검사만 통과하고 효과는 없다(PR 1b까지). README·CLAUDE.md·`.env.example` 주석에 적혀 있다.
- main 워크플로 최근 결과: CI·deploy(`image`, `gitops-pr`) 모두 성공(`2a6cce7`). 실패 없음.

### 7. G5 보고

- 결론: merge 가능. 고친 지적 1(R-1 주요), 남은 지적 1(R-2 경미, PR 1b 후속), 사람 결정 없음.
- merge: 중간 PR(D-4), 리드가 squash merge. 제목 `KAN-46: Real model adapter, startup check, usage and refusal handling (PR 1a) (#37)`.
- merge 뒤: PR 1b를 main에서 시작(서버 쪽 대체, `.env.example` `LLM_REFUSAL_FALLBACK=default`, live 테스트, 확인 스크립트, HANDOFF). Jira KAN-46은 PR 1b까지 열어 둔다.

### 8. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/37 |
| 리뷰 전 CI (QA 커밋 `8499113`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49327312906 (`test`, `ui`, `allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49327312925 (`build` success) |
| 리뷰 커밋 CI (`91ccb5f`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49330956288 (`test` 905 passed·1 skipped, perf 1 passed, `ui` 148 passed, `allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49330956216 (`build` success). 이 줄을 더한 커밋의 CI도 다시 확인 |
| 테스트 리포트 | 위 실행의 artifact `allure-report`(14일), PR 요약 댓글 |

로컬 실행(리뷰 커밋 `4003faf`): `uv run pytest -q -m "not ui and not perf"` → **905 passed, 1 skipped**(리뷰 R-1 2개 더함), 커버리지 99%(`--cov=app`), `ruff check`·`ruff format --check` 통과.
