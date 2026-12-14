# KAN-50 리뷰 (스프린트 5, 모델 트랙: 진행 상태 실시간 표시)

작성: Review Agent · 2026-12-15 · 기준: spec `docs/specs/KAN-46/spec.md`(KAN-46·KAN-50 공통 spec, G2 승인)의 KAN-50 부분(3.3 `LlmDelta`·`LlmPort.stream`, 4.3 2·4.6 `restart`, 5.2·5.3·5.4, 6장 계약, 11.1·11.2 `AC22` 행, 13장 PR 2 분할), 기획서 S22 `AC22-1`부터 `AC22-7`까지, 정책서 POL-8·9·16·17·39·47·49, QA 보고서 `docs/qa/KAN-50/qa-report.md`. KAN-50의 Dev PR(2a, 2b)을 PR마다 절로 더한다.

## PR 2a KAN-50 포트, 가짜·실제 어댑터 stream, 하네스 진행 상태, prepare/run (PR #40, `agent/dev-KAN-50-2`, 중간 PR)

대상: Dev 커밋 6개(`d1932a9`부터 `df414fb`까지), 리드의 main merge `9ffdec3`(main `bfed56f`), QA 커밋 2개(`694601c`, `fc5208b`), 리뷰 커밋. base main. 범위 밖(지적하지 않음): spec 13장 ⑥ 스트리밍 경로(`streaming.py`, `POST …/messages/stream`, 조립, SSE 형식·`seq`·keepalive·안전 상한·끊김), 확인 스크립트 스트림 단계, `test_live_stream_events`(모두 PR 2b), 화면(KAN-48). Dev가 repo 밖에 남긴 ⑥ 작업 중 패치는 이 리뷰에서 보지 않았다.

### 1. 결론

**merge 가능.** spec 3.3·4.3 2·4.6(`restart`)·5.2·5.3·5.4(PR 2)·11.1(Allure `AC22`)대로다. 경미 1건(R-1, 실제 어댑터가 빈 `text_delta`도 "흘려 보낸 글자"로 세어 다시 시도 때 쓸데없는 `restart`→`thinking`을 만듦)은 이 PR에서 고치고 테스트를 더했다. 차단 0, 주요 0, 사람 결정 항목 없음. 크기 249줄(400 안). D-4 중간 PR 조건을 채운다(merge는 리드).

**Dev 해석으로 spec을 고친 수: 0.** (Dev가 적은 다른 점 2건 중 PR 분할은 13장이 정한 경계 그대로, 빈 `text` 조각 해석은 5.3 "첫 답변 글자 바로 앞"·6.4 "답변 글자 조각" 문구 안이라 spec을 고치지 않았다. QA도 같은 판단.)

### 2. 지적 목록

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 경미 | `app/adapters/outbound/llm/anthropic_llm.py:300` (`_attempt`) | spec 4.6 "시도 중 **글자를** 이미 흘려 보냈다면 다시 하기 전에 `restart`", 5.3, Dev 해석 2(빈 조각은 글자가 아님) | 빈 `text_delta`도 `streamed`에 넣고 `on_delta`로 넘겨, 글자를 하나도 보내지 않은 시도가 다시 시도될 때 `restart`가 나갔다. 하네스는 이를 `thinking`으로 바꾸므로 스트림에 `thinking`이 두 번 이어진다(화면 동작은 같지만 4.6 문장과 다르고, 하네스의 빈 조각 해석과도 어긋남). 고치기 전 테스트가 `restart`로 실패함을 확인 | 고침 `eaa3c4d`: 빈 `text_delta`는 알리지 않고 `streamed`에도 넣지 않음(+6/−1줄). 테스트 `tests/unit/test_anthropic_stream.py::test_stream_empty_text_delta_is_not_sent_and_causes_no_restart` |

리뷰가 더한 테스트(결함 없음): `tests/api/test_chat_prepare_run.py::test_prepare_refuses_over_daily_limit_before_holding_the_lease`(`564ead7`). `CLAUDE.md` 표는 `prepare`가 429도 낸다고 적지만 Dev 테스트는 400·404·409만 봤다. spec 6.2의 429가 `prepare`에서 LLM 호출 없이 도메인 오류로 끝남을 확인한다(PR 2b 경로가 이 동작에 기댐).

### 3. 문서 대조표

| spec | 결과 | 확인 |
| --- | --- | --- |
| 1장 결정 요약 (진행 상태, 스트리밍 전송) | 맞음 / 해당 없음 | 포트 `stream` + `ProgressSink`. 스트리밍 경로는 PR 2b |
| 2장 패키지 구조·의존 방향 | 맞음 | 바뀐 파일은 표의 PR 2 줄(`ports.py`, `loop.py`, `registry.py`, `chat_service.py`, `anthropic_llm.py`, `fake.py`)뿐. 새 타입은 모두 `application/ports.py`(표준 라이브러리 + `domain`만 import), 어댑터가 포트를 import, `application/`은 어댑터·SDK를 import하지 않음. `tests/unit/test_architecture.py` 통과. `routers.py`·`streaming.py`·`container.py`는 PR 2b |
| 3.3 포트 타입 | 맞음 | `LlmDelta(kind: Literal["text","restart"], text="")` frozen, `LlmPort.stream(system, messages, tools, timeout_s, on_delta) -> LlmResponse`. 결과는 `complete`와 같음(단위 테스트가 두 결과 비교). 실패는 `LlmUnavailableError` |
| 4.3 2 (`text_delta`만 알림) | 맞음 (R-1 뒤) | `content_block_delta` + `text_delta`만, 생각·서명·`input_json_delta`는 알리지 않음(단위·QA 인수 `AC22-7` 실제 어댑터). 빈 조각은 R-1 |
| 4.5 셋째 항목 (흘려 보낸 경계 앞 글자) | 맞음 | 대체 켬(beta)에서도 같은 길로 글자를 알림(단위). 최종 답은 저장된 메시지(6.5 규칙 5, `done`은 PR 2b) |
| 4.6 `restart` | 맞음 | 시도마다 `streamed`를 비우고, 글자를 보낸 시도가 다시 시도될 때만 기다리기 전에 `restart`. 글자 전 다시 시도(529→200)는 `restart` 없음, 다시 하지 않는 오류는 `restart` 없이 503. 다시 시도는 하네스 `llm_rounds`에 세지 않음(그대로) |
| 5.2 준비와 실행 나누기 | 맞음 | `prepare`(입력 검사 + ①: 대화 소유 → 하루 한도 → 전송 표시, 커밋 뒤 LLM 전), `run(prep, progress=None, origin=USER)`(② + ③, 실패하면 `_release_after_failure` 후 다시 올림), `send = run(prepare(...), None, origin)`. `_Prepared` → `PreparedSend`. `ChatResult.todos_changed`(건너뛰지 않은, `ops`가 있는 묶음이 있음, 거절이면 false), `approvals_created`(③에서 저장한 수, 거절이면 0). 아래 "동기 경로 동작 유지" 참고 |
| 5.3 진행 상태 콜백 | 맞음 | `ProgressPhase` 다섯 값(StrEnum), `ProgressSink.status/text`. `progress`가 없으면 `complete`만(기존 `complete`만 있는 시험용 LLM 그대로 통과), 있으면 왕복마다 `thinking` → `stream`, 호출마다 첫 글자 앞 `answering` 한 번, `restart`면 `thinking` + 표시 되돌림. 실행기는 판단 직후·실행 전 도구마다 `reading`(READ)·`writing`(WRITE·IRREVERSIBLE, ALLOW·GRANTED)·`approval`(ASK), 모르는 도구·DENY는 없음(W-2). 하네스는 sink를 감싸지 않음 |
| 5.3 마지막 줄·POL-49 (내용 없음) | 맞음 | `status`는 `ProgressPhase` 값 하나만 받는 시그니처라 도구 이름·입력·결과·할 일 제목이 들어갈 자리가 없음. `text`는 모델의 `text_delta`만. QA 인수가 이름·입력·결과 칸·`{`·생각·서명·지시문 줄이 없음을 확인 |
| 5.4 가짜 LLM (PR 2) | 맞음 | `stream`은 `complete`와 같은 각본 한 줄(`_take`), `FakeStep.deltas`가 있으면 그것, 없으면 `FAKE_CHUNK_CHARS = 4`자씩, 도구만이면 조각 없음, `wait`·`delay_s`·`error`가 조각보다 먼저 |
| 6장 계약 | 해당 없음 (값의 출처만 맞음) | `done.todos_changed`·`approvals_created`의 출처 `ChatResult` 칸과 `status.phase` 값은 맞음. 이벤트·`seq`·형식은 PR 2b |
| 7장 서버 쪽 스트리밍 | 해당 없음 | PR 2b |
| 8장 환경 변수 | 해당 없음 | 새 변수 없음 |
| 9장 로그 | 맞음 | 새 로그 줄 없음. `app.llm` 성공·실패 줄은 그대로(글자·조각을 남기지 않음). `app.stream`은 PR 2b |
| 10장 비기능 | 맞음 | 동기 전송은 `complete` 길 그대로라 p95 영향 없음(CI `perf`). 이 PR은 스레드를 만들지 않음. 키 없는 CI |
| 11.1 Allure | 맞음 | `JIRA_KEYS`에 `"AC22": "KAN-50"`, `tests/unit/test_allure_labels.py`에 한 줄 |
| 11.2 매핑 | 맞음 (이 PR 몫) | 단위: 하네스·실행기 `tests/unit/test_harness_progress.py` 8개(순서, `restart` → `thinking`, DENY·모르는 도구, 거절이면 도구 실행 안 함, sink 없으면 `complete`만). 어댑터 stream 5개 + R-1 1개, 가짜 4개, prepare/run 7개 + 리뷰 1개. QA 인수 20개(`AC22-1`·`2`·`4`·`7` 서비스 층, `restart`). `AC22-1`의 `seq`·`AC22-3`·`AC22-5`·SSE 단위는 PR 2b |
| 11.3 기존 테스트 영향 | 맞음 | 기존 테스트를 고치지 않음. `fake_llm.calls[i].system` 검사, `complete`만 있는 시험용 LLM 그대로 통과 |
| 13장 PR 분할 | 맞음 | 13장이 미리 정한 2a(①–⑤)/2b(⑥) 경계. PR 본문에 이유(⑥ 약 200줄을 더하면 약 442)와 경계가 있음. 쌓지 않음(I-5) |
| **크기** | **맞음 (400 안)** | 테스트를 뺀 `app/` 변경 **249줄**(추가 218, 삭제 31, `git diff --numstat origin/main...HEAD -- app/`; Dev 244 + 리뷰 R-1 5). spec 13장 PR 2a 예상 약 225줄의 1.1배. D-9 400 안 |
| 14장 W-n | 맞음 | W-2(DENY·모르는 도구 상태 없음), W-3(`approvals_created`), W-8(스트림 도중 오류도 다시 시도 + `thinking`). W-1·4·12·13은 PR 2b·화면 |

#### 동기 경로 동작 유지 (지시 초점)

- 라우터는 그대로 `c.chat.send`만 부른다(`routers.py:89`). `send`의 순서는 전과 같다: 입력 검사 → `_prepare`(한 트랜잭션에서 대화 소유, 하루 한도 셈, 전송 표시 잡기, 이력 읽기, 커밋) → 루프 → `_apply_with_retry`(한 트랜잭션에서 표시 확인, 한도 다시 셈(P-2), 변경 적용, 메시지 두 개 저장, 승인 요청 저장, 표시 풀기, 커밋).
- 실패 처리도 같다. `run`의 `try`가 루프와 적용을 감싸고, 예외면 `_release_after_failure`(표시 풀기 → 활동 기록 "취소됨")를 부른 뒤 다시 올린다. 지시문 만들기도 전처럼 `try` 안이다. 바뀐 점은 `ChatResult`를 `_apply` 안(커밋 뒤)에서 만든다는 것뿐이다. 그 계산(목록 비교와 생성자)은 예외를 낼 길이 없어 동작 차이는 없다.
- 503이면 아무것도 저장하지 않음(POL-8), 한도 그대로: QA `AC22-4` 세 개(서비스 층, 도구 왕복 뒤, 실제 어댑터 글자 뒤)와 Dev `test_run_failure_releases_the_lease_and_raises`. 거절은 `todos_changed` false·`approvals_created` 0(Dev·QA). 기존 동기 전송 테스트 전체 통과(`AC22-6` API).
- `progress`가 없으면 `ToolContext.progress`도 `None`이라 실행기가 상태를 부르지 않고 하네스는 `complete`를 부른다(Dev 단위 테스트).

#### 정책서 확인

POL-8(실패면 메시지·변경·사용량 없음, 표시 풀림), POL-9·49(지시문·생각·도구 원문 없음), POL-16·Q-27(거절도 셈, 한도 다시 셈 유지), POL-17(새 로그 없음, 조각을 남기지 않음), POL-39(`prepare`에서 409, 표시를 잡은 채 `run` 전이면 다른 `prepare`도 409), POL-47(생각 조각은 `on_delta`로 가지 않음, 다시 시도 2번 그대로) 맞음. POL-49의 HTTP 쪽(스트림 안의 오류, 끊긴 뒤 저장)은 PR 2b.

체크리스트 6장: 화면 변경 없음(I-16·I-21 해당 없음). 새 정렬은 QA 인수 테스트의 제목 정렬 하나뿐이고 uuid `id` 정렬은 없음(I-31). 측정 테스트 변경 없음(I-22). 쌓인 PR 아님(base main). main 워크플로 최근 결과(I-27): CI·deploy 모두 성공(`bfed56f`), 실패 없음.

### 4. QA spec 질문·하네스 요청 처리

- spec 질문: 0건. QA가 검토한 Dev 해석(빈 `text` 조각은 `text`도 `answering`도 보내지 않음)은 리뷰도 문서와 맞다고 본다(5.3 "첫 답변 글자 바로 앞", 6.4 "답변 글자 조각"). 실제 어댑터 쪽에서 이 해석과 어긋나던 `restart`는 R-1로 맞췄다.
- 하네스 요청: 0건. QA 문서 보완 메모 2개는 코드로 확인하고 `CLAUDE.md` "가짜 어댑터 사용법"에 적었다: (1) import 줄에 `from app.domain.errors import LlmUnavailableError`(서비스 `run`·`send`가 그대로 올림)와 `from app.application.ports import LlmDelta, ProgressPhase`, (2) "도구 거절 재현" 줄에 `from app.application.harness.policy import DECISIONS`, `from app.application.harness.registry import Decision`(정의는 `registry.py`, `policy`에서 가져와도 같은 객체). "스트림 각본" 줄에 빈 조각 규칙(R-1)도 더했다.

### 5. 남은 위험, merge 전에 사람이 볼 것

- `prepare`는 전송 표시를 잡은 채 돌아온다. PR 2b 경로가 `prepare` 뒤 작업자 스레드를 시작하지 못하거나 `run`을 부르지 않고 끝나면 표시가 만료(90초)될 때까지 같은 사용자의 전송이 409다. 2b에서 `prepare` 성공 뒤 작업자 시작 실패 길도 표시를 풀거나 `run`을 부르게 하는지 본다(spec 7장 2, 2b 리뷰 확인 항목).
- 진행 상태는 이 PR에서 같은 스레드의 sink로만 확인했다. 작업자 스레드에서 sink를 부르는 것, `seq`, 끊긴 뒤 sink가 예외를 내지 않는 것(5.3 첫 항목)은 PR 2b에서 확인된다. 하네스는 sink 예외를 감싸지 않으므로 2b의 `SseSink`가 예외를 내지 않는 것이 전제다.
- 판단 ASK이지만 결정 전 승인 요청이 상한에 차서 초안을 만들지 못하는 경우에도 `approval` 상태는 나간다(5.3 표가 "판단 ASK"로 정의). `approvals_created`는 실제 저장 수라 화면 다시 읽기에는 영향이 없다.
- 실제 어댑터의 `restart`는 `tests/llm_wire.py`가 만든 스트림 중간 오류로만 확인했다. 실제 모델 동작(`AC18-1`)·스트림 이벤트 순서(`test_live_stream_events`)는 사람 로컬 확인 몫이다(spec 11.4, PR 2b).

### 6. G5 보고

- 결론: merge 가능. 고친 지적 1(R-1 경미), 남은 지적 0, 사람 결정 없음.
- merge: 중간 PR(D-4), 리드가 squash merge. 제목 `KAN-50: LLM stream port, progress phases and send prepare/run split (PR 2a) (#40)`.
- merge 뒤: PR 2b를 main에서 시작(⑥ `streaming.py`·경로·조립, 확인 스크립트 스트림 단계, `test_live_stream_events`, `tests/acceptance/test_ac22_streaming.py`, `tests/api/test_stream_messages.py`). Jira KAN-50은 PR 2b까지 열어 둔다.

### 7. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/40 |
| 리뷰 전 CI (QA 커밋 `fc5208b`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49360076067 (`test`, `ui`, `allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49360075965 (`build` success) |
| 리뷰 커밋 CI (`fdfc1e0`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49367571867 (`test` 1094 passed·2 skipped, 커버리지 99%, perf 1 passed, `ui` 152 passed, `allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49367571872 (`build` success). 이 줄을 더한 커밋의 CI도 다시 확인 |
| 테스트 리포트 | 위 실행의 artifact `allure-report`(14일), PR 요약 댓글. `AC22` → KAN-50 |

로컬 실행(리뷰 커밋 `564ead7`): `uv run pytest -q -m "not ui and not perf"` → **1094 passed, 2 skipped**, 153 deselected(QA 시점 1092 + 리뷰 2). `ruff check`·`ruff format --check` 통과.
