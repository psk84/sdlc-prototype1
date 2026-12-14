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

## PR 2b KAN-50 스트리밍 경로 `POST /v1/conversations/{id}/messages/stream` (PR #42, `agent/dev-KAN-50-2b`, 중간 PR)

대상: Dev 커밋 3개(`1549e56` 코드, `982bb4f` 확인 스크립트·live, `24dde5b` 문서), 리드의 main merge `9eb6313`(main `563e054`), QA 커밋 3개(`c7282c4`, `e7bcbd5`, `eb0e213`), 리뷰 커밋. base main, 쌓지 않음(2a #40 merge 뒤 main `62f24f5`에서 시작). 범위 밖(지적하지 않음): 화면 스트림 표시·끊긴 뒤 목록 다시 읽기(KAN-48 PR 6a), 실제 모델로 하는 확인(사람 로컬, spec 11.4).

### 1. 결론

**merge 가능.** spec 6장 계약(요청, 열기 전 JSON 에러, 200 SSE 머리·형식, `status`·`text`·`done`·`error`와 `seq`, 6.5 순서, 6.6 끊김)과 7장 구현(준비 → 응답 전 작업자 시작, `SseSink`, 생성기 keepalive·상한·`finally` 끊김, `StreamRunner.join_all`), 9장 `app.stream` 끝 로그, 11.4 확인 스크립트 (3)·`test_live_stream_events`대로다. 주요 1건(R-1, 안전 상한에 걸리는 순간 큐에 이미 온 작업자 이벤트를 건너뛰어 화면의 `seq`에 빈틈이 생기고, 이미 온 `done`도 `error`로 바뀔 수 있었음)은 이 PR에서 고치고 테스트 3개를 더했다. 차단 0, 사람 결정 항목 없음. 크기 276줄(spec 예상의 1.7배, 400 안). D-4 중간 PR 조건을 채운다(merge는 리드).

**Dev 해석으로 spec을 고친 수: 0.** PR 본문의 다른 점 3건은 모두 spec이 허용하는 범위라 spec을 고치지 않았다(아래 "Dev가 적은 다른 점").

### 2. 지적 목록

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 주요 | `app/adapters/inbound/http/streaming.py` `event_stream`(상한 가지), `SseSink.close_with` | spec 6.4 "`seq` … 1부터 하나씩 늘어난다", 6.4 `error` "아무것도 저장되지 않음", 7장 5 "끝 이벤트가 **없으면**", POL-49·POL-8 | 상한 검사가 큐보다 먼저라, 상한 순간 큐에 남은 작업자 이벤트(예: seq 2·3)를 보내지 않고 `close_with`가 작업자 번호 다음(seq 4)으로 `error`를 만들었다. 화면이 받는 번호가 1, 4가 된다. 번호만 매기고 아직 큐에 닿지 않은(`call_soon_threadsafe` 전) 이벤트가 있어도 같다. 큐에 이미 `done`(저장 끝)이 와 있어도 `error`로 닫았다. 화면이 느리게 읽어 이벤트가 밀려 있을 때만 생기는 드문 길이지만 계약과 다른 동작이다. 고치기 전 세 테스트가 `[1, 4]`, `[1, 3]`, `[1, 3]`(마지막 `error`)로 실패함을 확인 | 고침 `2855fba`(+28/−18): 상한에 걸리면 그때 큐에 있는 이벤트 수만큼(`qsize()`, 끝없이 돌지 않음) 먼저 보내고 끝 이벤트면 거기서 끝낸다. 아니면 `close_with(…, sent + 1)`이 화면이 받은 마지막 번호 다음으로 `error`를 만들고 `detached`로 그 뒤를 모두 버린다(끝 로그 `events`도 화면이 받은 수). 테스트 `tests/api/test_stream_messages.py::test_safety_limit_sends_queued_events_first_so_seq_has_no_gap`, `…_keeps_seq_gapless_when_a_numbered_event_is_still_in_flight`, `…_sends_a_queued_done_instead_of_error`. Dev 단위 테스트 `test_close_with_…`는 새 인자에 맞춰 준비만 바꿈(단언 그대로, `sink.seq` 확인 하나 더함) |
| R-2 | 제안 | `open_stream`·`event_stream` | spec 7장 4(생성기가 끝 이벤트 전에 닫히면 `finally`) | 작업자 시작 뒤, 생성기가 한 번도 돌기 전에 끊기면(응답 머리 직전) 생성기 본문이 실행되지 않아 `finally`가 없고 끝 로그가 `detached=false`다. 작업자는 끝까지 돌아 저장하고, 큐에 쌓인 이벤트는 작업자가 끝나면 함께 사라진다. 예외·저장 차이 없음, 로그 한 칸만 다름 | 기록만 |

리뷰가 더한 테스트(결함 없음): `tests/api/test_stream_messages.py::test_request_log_for_stream_is_status_200_without_llm_rounds`(`f285176`). spec 9장의 `app.request` 스트림 줄(`status=200`, `content_length`, `llm_rounds` 없음, 열기 전 404는 `error_code`)을 보는 테스트가 Dev·QA 어디에도 없었다.

### 3. 문서 대조표

| spec | 결과 | 확인 |
| --- | --- | --- |
| 1장 결정 요약 (스트리밍 전송, 끊김) | 맞음 | 새 경로, SSE, 이벤트 넷, 동기 그대로. 끊겨도 저장, 이어 받기 없음 |
| 2장 구조·의존 방향 | 맞음 | 새 코드는 `adapters/inbound/http/streaming.py`, 조립은 `main.py`(`app.state.stream_runner`). `application/`은 어댑터를 import하지 않음(`tests/unit/test_architecture.py` 통과). `ChatService.abandon`은 application 안의 기존 코드를 공개 메서드로 꺼낸 것 |
| 5.2 준비와 실행 | 맞음 | 경로가 `prepare` → 작업자에서 `run(prep, sink)`. `send`는 그대로(동기 경로 테스트 전체 통과, `AC22-6` API) |
| 5.3 sink는 예외를 내지 않음 | 맞음 | `SseSink.emit`: 번호는 잠금 안, 넣기는 잠금 밖. 넣기가 실패하면(이벤트 루프 닫힘 등) `detach`하고 돌아감. 끊긴 뒤는 번호도 매기지 않고 버림. 단위 테스트 3개 |
| 6.1 요청 | 맞음 | 같은 `SendMessageIn`, 같은 검사(`prepare`), `Accept` 안 봄 |
| 6.2 열기 전 오류 | 맞음 | `prepare`의 도메인 오류가 `run_in_threadpool`을 지나 기존 처리기로 JSON(401·400·404·409·429). 응답 객체를 돌려주기 전이라 `text/event-stream`이 아님. 작업자 시작 실패는 500 `INTERNAL_ERROR` JSON. Dev·QA 테스트 |
| 6.3 성공 응답 | 맞음 | 200(W-18), `text/event-stream; charset=utf-8`, `Cache-Control: no-cache`, `X-Accel-Buffering: no`. `event:`/`data:` 한 줄 JSON, `ensure_ascii=False`, `id:`·`retry:` 없음. keepalive `: keepalive\n\n`은 15초 동안 이벤트가 없을 때만(이벤트마다 다시 15초), `seq` 없음 |
| 6.4 이벤트 | 맞음 (R-1 뒤) | `status`는 `seq`·`phase`뿐, `text`는 `seq`·`delta`, `done`은 `MessageOut` 둘과 `todos_changed`·`approvals_created`, `error`는 기존 코드와 같은 코드의 HTTP 문장. 도메인 오류는 그 코드, 그 밖은 `INTERNAL_ERROR`(로그는 예외 종류만). `seq`는 작업자 스레드 하나가 잠금 안에서 매김. 상한 때 빈틈은 R-1 |
| 6.5 순서 규칙 | 맞음 | 첫 `thinking`은 하네스가 LLM 호출 전에 보냄(`AC22-5`가 LLM을 막은 채 받음). 끝 이벤트 하나 뒤 생성기 종료. `sse.order_problems`(Dev·QA·live 공용)가 규칙 1·2·3을 검사 |
| 6.6 끊김 | 맞음 | 생성기 `finally`에서 `detach`, 작업자는 계속 돌아 ③에서 저장하고 표시를 풂. 그동안 동기·스트림·승인 결정 409(QA `AC22-5`). 아래 "uvicorn 끊김" 참고 |
| 7장 1·2 준비와 작업자 시작 | 맞음 (예시 구조와 다름, 허용) | 준비와 시작을 한 스레드 호출(`_prepare_and_start`)에서 하고 둘 사이에 `await`가 없다. 시작이 실패하면 그 자리에서 `chat.abandon(prep)`(lease_id가 같을 때만 지움) 뒤 다시 올림. `run_in_threadpool`은 취소돼도 스레드 함수가 끝날 때까지 기다리므로(anyio 기본) 취소가 준비와 시작 사이에 끼지 못한다. 취소면 `sink.detach()`만 하고 작업자는 그대로. 2a 리뷰 위험 처리 |
| 7장 3 `SseSink` | 맞음 | `loop.call_soon_threadsafe(queue.put_nowait, event)`, 끊김·루프 닫힘이면 조용히 버림 |
| 7장 4 생성기 | 맞음 | 큐 → 6.3 형식, keepalive, 끝 이벤트 뒤 종료, 끝 전 닫힘이면 `finally`에서 `detached`. 생성기는 `await`만 하고 스레드를 잡지 않음(10장) |
| 7장 5 안전 상한 (W-13) | 맞음 (R-1 뒤) | `limit_s = settings.send_lease_seconds`(기본 90). 생성기가 시작할 때부터 재므로 상한 시각은 언제나 전송 표시 만료(준비 때 잡음) 뒤다. ③은 표시가 만료되면 저장하지 않으므로(`holds`가 `expires_at > now`), 상한 `error` 뒤에 답이 저장되는 길은 시계 둘(벽시계·단조 시계)이 어긋나지 않는 한 없다. 표시 만료 직전에 저장해 이미 큐에 온 `done`은 R-1 수정으로 `error`가 아니라 `done`으로 나간다. QA 위험 메모("상한 뒤에도 저장할 수 있다")는 이 근거로 좁혀 둔다 |
| 7장 6 `join_all` | 맞음 | `StreamRunner.start`(데몬, W-12), 살아 있는 스레드만 남김, `join_all(timeout_s)` |
| 7장 경합 | 맞음 | 같은 사용자 스트림 둘은 ①의 표시로 막힘(QA 409 테스트) |
| 8장 환경 변수 | 맞음 | 새 변수 없음. keepalive는 상수 `KEEPALIVE_S`, 상한은 기존 `SEND_LEASE_SECONDS` |
| 9장 로그 | 맞음 | `app.stream` `stream end user_id outcome error_code llm_rounds events duration_ms detached` 한 줄, 수와 코드만(POL-17). 실패 줄은 예외 종류만. `app.request` 스트림 줄은 `status=200`, `llm_rounds` 없음(리뷰 테스트). 모델 이름 없음 |
| 10장 비기능 | 맞음 | 스트림 하나에 데몬 스레드 하나, 생성기는 이벤트 루프에서 기다림만. 키 없는 CI(live 3개 건너뜀). 모델 이름 `rg` 결과 없음 |
| 11.2 매핑 | 맞음 | `AC22-1`부터 `AC22-7`까지 QA 인수 41개(`tests/acceptance/test_ac22_streaming.py`), Dev 28개 + 리뷰 4개(`tests/api/test_stream_messages.py`: SSE 단위 형식·sink·keepalive·상한·끊김은 가상 시간, API). 단언이 Then을 그대로 본다(순서·`seq`·저장된 메시지와 같음·0개·409·로그 칸). 건너뛰기·xfail 없음 |
| 11.3 기존 테스트 영향 | 맞음 | `test_check_llm.py` 각본·기대에 (3) 줄, live 마커 2 → 3. QA 파일 `test_ac18_fallback_and_local_check.py`는 준비(스트림 응답 한 줄)와 HTTP 수 3 → 4만 바뀜(11.4가 정한 (3) 때문에 문서에서 나오는 값). QA가 받아들였고 리뷰도 약해진 단언이 없음을 확인 |
| 11.4 실제 확인 | 맞음 (사람 로컬) | 확인 스크립트 (3): 200, 마지막 `done`, 6.5 순서, 이벤트 이름 한 줄, 실패면 종료 1. 키·모델 이름을 찍지 않음. `test_live_stream_events`는 `.env`에 키·모델이 없으면 건너뜀(CI에서 이유와 함께 skip). 실제 실행은 HANDOFF 4-1 |
| 12장 실행 명령 | 맞음 | README·CLAUDE.md 6장에 `curl -N` 스트림 예 |
| 13장 PR 분할 | 맞음 | 2a(①–⑤)/2b(⑥) 경계, 쌓지 않음 |
| **크기** | **맞음 (400 안, 예상 초과는 정당)** | 테스트를 뺀 `app/` 변경 **276줄**(추가 272, 삭제 4, `git diff --numstat origin/main...HEAD -- app/`: `streaming.py` 238, `routers.py` 21, `chat_service.py` 15, `main.py` 2). Dev 266 + 리뷰 R-1 10. spec 13장 ⑥ 예상 약 160(2a 때 다시 잰 값 약 200)의 1.7배(다시 잰 값의 1.4배). D-9 400 안이라 예외가 필요 없다. 초과분은 문서 근거가 있다: 설명문·주석 약 40줄과 빈 줄 약 35줄, 가상 시간 주입(`clock`·`get`·`keepalive_s`, 실제 기다림 없이 keepalive·상한을 시험하는 11.2 "단위: SSE"), 상한 경합 처리(`close_with`, R-1), 2a 리뷰 위험 처리(`_prepare_and_start`, `abandon`). 군더더기 코드는 없다 |
| 14장 W-n | 맞음 | W-4(keepalive 15초), W-12(데몬), W-13(상한, R-1), W-18(200) |

#### Dev가 적은 다른 점

1. **준비와 시작을 한 스레드 호출로 묶고 `ChatService.abandon(prep)`을 공개.** spec 7장은 "예시 구조다. Dev가 바꿔도 6장의 계약만 지키면 된다"이고, 2a 리뷰가 남긴 위험(준비 뒤 작업자를 못 시작하면 표시가 90초 남음)을 막는다. `abandon`은 새 동작이 아니라 `_release_after_failure`의 표시 풀기 부분이고 lease_id가 다르면 지우지 않는다(테스트). 6장 계약 그대로. 받아들임, spec 고치지 않음.
2. **구분자 없는 JSON.** 6.3은 "한 줄, `ensure_ascii=False`"만 정하고 6.5 예가 이 꼴이다. 화면은 JSON으로 읽으므로 차이 없음. 받아들임.
3. **실패 때 `llm_rounds=-`.** 9장 표는 칸만 정한다. 실패하면 `run`이 왕복 수를 돌려주지 않고, 성공 때 `error_code=-`와 같은 표기다. 받아들임.

#### 스레드 안전 (지시 초점)

- `seq`: 이벤트를 만드는 것은 작업자 스레드 하나뿐이고 번호는 잠금 안에서 매긴다. 넣기(`call_soon_threadsafe`)는 같은 스레드에서 차례로 하므로 큐 순서 = 번호 순서. 이벤트 루프 쪽에서 번호를 건드리는 것은 상한의 `close_with` 하나이고, R-1 뒤에는 화면이 받은 번호 다음을 쓰므로 늦게 온 작업자 이벤트와 번호가 겹치거나 빈틈이 생기지 않는다(같은 잠금 안에서 `detached`를 켜서 그 뒤는 번호도 매기지 않음).
- 끊긴 뒤: `detach` 뒤의 `emit`은 잠금 안에서 바로 돌아가고, 넣기 예외는 잡아서 `detach`로 바꾼다. 작업자(`run_stream`)는 sink 때문에 멈추지 않고 `chat.run`의 결과대로 저장·표시 풀기를 한다.
- `asyncio.wait_for(queue.get(), …)`가 시간 초과로 취소돼도 `Queue.get`은 꺼내기 전에 취소되므로 이벤트를 잃지 않는다(Python 3.13).
- `StreamRunner`: 스레드 목록 갱신과 `join_all`의 복사는 잠금 안.

#### uvicorn 끊김 (QA 위험: `detached=true`가 TestClient 시점에 기댐)

- TestClient는 `with`를 나갈 때 앱 작업을 취소하고 끝날 때까지 기다린다. 그래서 생성기의 `finally`가 `with` 안에서 확실히 돈다.
- uvicorn 0.56(이 repo는 httptools가 없어 h11)은 ASGI `spec_version` 2.3을 알리므로 Starlette 1.10의 `StreamingResponse`가 `listen_for_disconnect`를 함께 돌린다. 요청 로그 미들웨어(`BaseHTTPMiddleware`)를 거쳐도 연결이 닫히면 `receive`가 `http.disconnect`를 돌려주고, 응답 작업이 취소되어 생성기 `finally`가 돈다. 시점은 다르지만 같은 길로 `detach`된다.
- 리뷰가 실제로 확인(커밋하지 않은 실험, 앱을 uvicorn 서버로 띄우고 httpx로 첫 이벤트만 읽고 닫음, 파일 SQLite, `FakeStep(wait=Event)`): 그동안 동기 전송 409, Event를 놓은 뒤 `join_all` True, 목록에 답 저장, 끝 로그 `outcome=done … events=1 … detached=true`.
- 남는 차이: 상대가 FIN 없이 사라지면(망 끊김) 서버는 쓰기가 실패할 때까지 모른다. 그 사이 생성기가 끝 이벤트까지 보내면 `detached=false`로 남는다(keepalive 15초가 감지를 돕는다). 저장·409에는 영향 없고 로그 한 칸만 다르다. R-2와 같은 종류.

#### 정책서 확인

POL-1(헤더 없음 401), POL-2(남의 대화 404), POL-4(1–4,000자), POL-8(실패면 메시지·할 일·한도 그대로, 다음 전송 가능), POL-9·49(지시문·생각·도구 원문 없음, 흘린 글자보다 저장된 답이 기준, 끊겨도 저장, 열기 전 오류는 에러 응답·답하는 중 실패는 스트림 안), POL-16(한도 429, 스트림·동기 같이 셈), POL-17(끝 로그는 수·코드, 실패는 예외 종류), POL-19·20(키·모델 이름이 코드·로그·스트림·문서에 없음, 확인 스크립트도 찍지 않음), POL-39·44(답하는 동안 같은 사용자 전송·승인 결정 409) 맞음.

체크리스트 6장: 화면 변경 없음(I-16·I-21 해당 없음). uuid `id`로 순서를 정하는 정렬 없음(I-31, `streaming.py`·`tests/sse.py`·두 테스트 파일·확인 스크립트). 측정 테스트 변경 없음(I-22). 쌓인 PR 아님. main 워크플로 최근 결과(I-27): CI·deploy 모두 성공(`563e054`, `62f24f5`), 실패 없음.

### 4. QA spec 질문·하네스 요청 처리

- spec 질문: 0건.
- 하네스 요청: 0건. QA 문서 보완 메모 1(동기 요청이 LLM 단계에 닿았는지 sleep·폴링 없이 알 방법)은 코드로 확인했다. `FakeLlm`은 호출을 기록하고 각본 한 줄을 꺼낸 뒤 `step.wait.wait(WAIT_LIMIT_S)`(10초)를 부른다(`app/adapters/outbound/llm/fake.py`). 그래서 `wait`를 덮어 신호를 켜는 `Gate(threading.Event)`가 정확하다. `CLAUDE.md` "가짜 어댑터 사용법"의 "LLM에서 막아 두기" 줄에 패턴과 예(`tests/acceptance/test_ac22_streaming.py`의 `Gate`)를 적었다. 메모 2(QA가 자기 테스트 둘을 고침)는 처리할 것 없음.
- Dev가 바꾼 QA 인수 파일: QA와 같이 받아들임(3장 11.3).

### 5. 남은 위험, merge 전에 사람이 볼 것

- 실제 모델 스트림(`test_live_stream_events`, 확인 스크립트 (3))은 사람 로컬에서만 확인된다(spec 11.4, HANDOFF 4-1). CI 통과는 이것을 확인하지 않는다.
- keepalive와 안전 상한은 가상 시간 단위 테스트로만 덮는다(HTTP로는 실제로 15초·90초를 기다려야 함). 계산은 R-1 테스트까지 포함해 생성기 하나에 모여 있다.
- 끝 로그 `detached`는 R-2(생성기 시작 전 끊김)와 FIN 없는 끊김에서 `false`로 남을 수 있다. 운영에서 `detached` 수를 셀 계획이면 이 두 길을 감안한다.
- 서버를 끄면 진행 중인 작업자는 버려지고 표시는 90초 만료로 풀린다(W-12, 문서대로).

### 6. G5 보고

- 결론: merge 가능. 고친 지적 1(R-1 주요), 남은 지적 0(R-2 제안은 기록만), 사람 결정 없음.
- merge: 중간 PR(D-4), 리드가 squash merge. 제목 `KAN-50: Streaming send route with SSE events (PR 2b) (#42)`.
- merge 뒤: KAN-50 스토리 완료 전환(리드), PR 3(KAN-47)을 main에서 시작. 화면 스트림 표시는 KAN-48 PR 6a.

### 7. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/42 |
| 리뷰 전 CI (QA 커밋 `eb0e213`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49383110844 (`test`, `ui`, `allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49383110868 (`build` success) |
| 리뷰 커밋 CI (`cf57a90`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49387268558 (`test` 1176 passed·3 skipped, 커버리지 99%, perf 1 passed, `ui` 207 passed, `allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49387268581 (`build` success). 이 줄을 더한 커밋의 CI도 다시 확인 |
| 테스트 리포트 | 위 실행의 artifact `allure-report`(14일), PR 요약 댓글. `AC22` → KAN-50 |

로컬 실행(리뷰 커밋 `f285176`): `uv run pytest -q -m "not ui and not perf"` → **1176 passed, 3 skipped**, 208 deselected(QA 시점 1172 + 리뷰 4). `ruff check`·`ruff format --check` 통과.
