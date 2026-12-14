작성: Spec Agent · 2026-12-14 · 작업: KAN-46 실제 모델 연동 다듬기(S18, F14), KAN-50 A-6 진행 상태 실시간 표시(S22, F18) (스프린트 5, 모델 트랙) · 입력: docs/planning/01-policy.md (POL-7·8·9·16·17·19·20·39·46·47·48·49), docs/planning/01-requirements.md (F14·F18, S18 `AC18-1`부터 `AC18-8`까지, S22 `AC22-1`부터 `AC22-7`까지, Q-23부터 Q-28까지, Q-33), docs/sprints/sprint5-plan.md (DS-1·DS-2·DS-3·DS-5, PR 1·2), docs/specs/KAN-36/spec.md, docs/specs/KAN-42/spec.md, 기존 코드(main `0216905`), 설치 기준 SDK `anthropic` 2.20.0(`uv.lock`)

이 문서는 모델 트랙의 기술 spec이다. 기존 spec(KAN-4, KAN-23, KAN-36, KAN-42)에 **더하거나 바꾸는 부분만** 적는다. 화면은 이 spec에 없다. 화면(스트리밍 표시, 아바타 상태, 연습 모드 표시)은 KAN-48 spec의 화면 장이 맡고, 그 spec은 이 문서 **6장 "스트리밍 전송 계약"**을 가리킨다(I-34). 같은 스프린트의 KAN-47·KAN-49 spec(`docs/specs/KAN-47/spec.md`)과는 파일이 겹치지 않게 PR 순서를 맞춘다(13장).

모델 이름은 이 문서 어디에도 쓰지 않는다(POL-20, Q-23). 예시의 모델 값은 모두 `"test-model"` 같은 가짜 문자열이다.

## 0. 이 spec을 만든 방법 (추적)

| 입력 | 이 spec에서 쓴 곳 |
| --- | --- |
| POL-46 실제 모델·연습 모드, 시작 검사 | 4.8, 8장 |
| POL-47 다시 시도, 거절, 생각 내용 숨김 | 4.4, 4.5, 4.6, 5.1 |
| POL-48 답변별 사용량 | 3.1, 3.2, 4.7 |
| POL-49 스트리밍 전송 | 5.3, 6장, 7장 |
| POL-7·8 보완(스트리밍, 마감 60초) | 4.6, 8장 |
| POL-20 보완, Q-23 모델 이름은 `.env`에만 | 8장, 12장 |
| Q-24 마감 60초·전송 표시 90초·4,096 토큰 | 8장, 11.3 |
| Q-25 생각 깊이, Q-26 서버 쪽 대체, Q-27 거절도 한도에 셈, Q-28 이어 받기 없음, Q-33 저장만 | 4.1, 4.5, 5.1, 6.6, 14장 |
| DS-1·DS-2·DS-3·DS-5 | 6장·7장, 5.3, 4장, 3.2 |
| 기존 코드 | `anthropic_llm.py`, `fake.py`, `harness/loop.py`, `registry.py`, `chat_service.py`, `config.py`, `routers.py`, `orm.py`, 마이그레이션 0001부터 0005까지, `tests/allure_support.py` |
| SDK 2.20.0 원본(`uv.lock`의 휠을 내려받아 읽음) | 4장의 메서드·인자 이름. 11.1의 시험 방법 |
| 정해야 했는데 입력에 없던 것 | 14장 W-1부터 W-19까지, 15장 SQ-1부터 SQ-9까지 |

## 1. 결정 요약

| 항목 | 결정 | 이유 |
| --- | --- | --- |
| 모델 호출 방식 | 공식 SDK의 스트리밍 도우미 `client.messages.stream(...)`(서버 쪽 대체를 켜면 `client.beta.messages.stream(...)`)를 동기 전송에서도 쓴다. 최종 응답은 `stream.get_final_message()` | 최대 4,096 토큰과 생각 시간을 HTTP 시간 초과 걱정 없이 받는다. 스트리밍 전송(KAN-50)과 같은 코드 길 |
| 생각(thinking) | `thinking` 인자를 보내지 않는다. 깊이는 `output_config={"effort": LLM_EFFORT}`, 비우면 `output_config` 자체를 뺀다 | 현재 모델은 생각을 기본으로 켜고 일부는 끄기를 거절한다. 깊이는 환경 변수(Q-25) |
| 보내지 않는 인자 | `temperature`, `top_p`, `top_k`, `tool_choice`(기본 auto), 도구의 `eager_input_streaming`, `strict` | 현재 모델이 샘플링 인자와 강제 도구 선택(`any`/`tool`)을 거절한다. 나머지 둘은 4.3 |
| 캐시 | 마지막 도구 정의와 지시문의 고정 블록에 `cache_control: {"type": "ephemeral"}`. 오늘 날짜는 고정 블록 뒤의 두 번째 지시문 블록으로 옮긴다 | `AC18-8`. 지금 지시문 둘째 줄의 날짜가 하루마다 캐시를 깬다(4.2) |
| 도구 왕복 | 한 요청 안에서는 모델의 응답 블록(생각 블록 포함)을 SDK 객체 그대로 다음 호출에 넘긴다. DB에는 글자만 | `AC18-6`, POL-47 |
| 거절 | `stop_reason == "refusal"`을 내용보다 먼저 본다. 정해진 문장 저장, 사용량 셈, 모아 둔 변경 버림 | POL-47, `AC18-5`, Q-27 |
| 서버 쪽 대체 | `LLM_REFUSAL_FALLBACK=default`이면 beta 메서드 + 헤더 `server-side-fallback-2026-07-01` + 본문 `fallbacks: "default"` | Q-26. 요청 차이는 4.5 |
| 다시 시도 | SDK `max_retries=0`. 어댑터가 과부하·한도·5xx·연결 오류만 LLM 호출 하나당 최대 2번 다시 한다(요청 마감 안) | POL-47, `AC18-4` |
| 사용량 | 답변 메시지에 입력·출력·캐시 읽기·캐시 쓰기 토큰 4칸. 마이그레이션 `0006_message_usage` | POL-48, DS-5, Q-33(API에는 내지 않음) |
| 시작 검사 | `LLM_PROVIDER=anthropic`인데 키나 모델이 없으면 앱 생성이 빠진 변수 이름만 담은 오류로 멈춘다. 설정 오류 메시지에 입력값을 넣지 않는다(`hide_input_in_errors`) | POL-46, `AC18-2`. 지금 설정 검사 오류는 키 값을 메시지에 그대로 찍는다(4.8) |
| 연습 모드 표시 | `GET /health`에 `llm_mode: "practice" \| "real"` | POL-46, `AC18-3`(API 쪽) |
| 스트리밍 전송 | 새 경로 `POST /v1/conversations/{conversation_id}/messages/stream`, Server-Sent Events. 이벤트 `status`·`text`·`done`·`error`. 동기 전송은 그대로 | POL-49, DS-1 |
| 진행 상태 | LLM 포트에 `stream(...)`을 더하고, 하네스 루프와 도구 실행기가 `ProgressSink` 콜백으로 알린다 | DS-2 |
| 끊김 | 서버는 답을 끝까지 만들어 저장한다. 이어 받기 없음 | POL-49, Q-28 |
| 키 없는 테스트 | 가짜 LLM, 그리고 실제 어댑터에 `httpx2.MockTransport`를 꽂은 SDK 요청 모양 시험. 실제 확인은 `live` 표시 테스트와 `scripts/check_llm.py`를 사람이 로컬에서 | CI에는 키가 없다(11장) |

## 2. 패키지 구조

```
app/
  domain/models.py                   # TokenUsage (새), Message.usage
  application/
    ports.py                         # SystemPrompt, LlmResponse·LlmMessage 칸, LlmDelta, ProgressPhase, ProgressSink, LlmPort.stream
    system_prompt.py                 # build()가 SystemPrompt(stable, context)를 돌려줌
    notices.py                       # REFUSAL_REPLY 문장
    harness/loop.py                  # 거절, 사용량 합, 응답 블록 넘기기, 진행 상태(PR 2)
    harness/registry.py              # 도구 시작 진행 상태 (PR 2)
    chat_service.py                  # 거절 적용, 사용량 저장, prepare/run 나누기(PR 2)
  adapters/
    outbound/llm/anthropic_llm.py    # 다시 씀 (4장)
    outbound/llm/fake.py             # 사용량·거절·응답 블록(PR 1), stream·글자 조각(PR 2)
    outbound/persistence/orm.py, repositories.py   # 메시지 사용량 칸
    outbound/persistence/migrations/versions/0006_message_usage.py (새)
    inbound/http/routers.py          # /health llm_mode(PR 1), 스트리밍 경로(PR 2)
    inbound/http/streaming.py (새)   # SSE 이벤트 만들기, 작업자, keepalive, 끝 로그 (PR 2)
  config.py                          # 8장
  container.py                       # build_llm 시작 검사, llm_mode, 스트림 작업자 조립
scripts/check_llm.py (새)            # 사람이 로컬에서 돌리는 실제 모델 확인 (app/ 밖)
tests/llm_wire.py (새)               # SDK 스트림 응답(SSE 본문)을 만드는 시험 도우미 (예시)
```

의존 방향은 그대로다(`tests/unit/test_architecture.py`). `application/`은 SDK를 import하지 않는다. 생각 블록 같은 SDK 객체는 application에서 내용을 모르는 값(`tuple[Any, ...]`)으로만 지나간다.

## 3. 데이터

### 3.1 도메인 모델 (`app/domain/models.py`)

```python
@dataclass(frozen=True)
class TokenUsage:                       # POL-48. 연습 모드는 모두 0
    input_tokens: int = 0               # 캐시 밖 입력 (API usage.input_tokens)
    output_tokens: int = 0              # 생각 포함 출력 (usage.output_tokens)
    cache_read_tokens: int = 0          # usage.cache_read_input_tokens (없으면 0)
    cache_write_tokens: int = 0         # usage.cache_creation_input_tokens (없으면 0)
    def __add__(self, other: TokenUsage) -> TokenUsage: ...   # 칸별 합

@dataclass
class Message:
    ...                                 # 기존 칸 그대로
    usage: TokenUsage | None = None     # 비서 답변만 값, user·notice는 None
```

규칙: 값은 0 이상 정수. 한 답변의 사용량은 그 요청의 **성공한 모든 LLM 호출**(모든 왕복)의 합이다. 실패해서 응답이 없는 시도는 세지 않는다. 서버 쪽 대체로 `usage.iterations`가 오면 그 항목들의 합을 쓴다(4.7). 503으로 끝난 요청은 메시지를 저장하지 않으므로 사용량도 남지 않는다(POL-8).

### 3.2 테이블 `messages` 칸 추가 (마이그레이션 `0006_message_usage`, down_revision `0005_approval_requests`)

마지막 마이그레이션 번호는 `versions/` 폴더에서 0005임을 확인했다(I-37). 리마인더의 0007은 KAN-47 spec 몫이다.

| 칼럼 | 타입 | NULL | 값 |
| --- | --- | --- | --- |
| `usage_input_tokens` | Integer | 예 | 비서 답변만. 기존 행·user·notice는 NULL |
| `usage_output_tokens` | Integer | 예 | 같음 |
| `usage_cache_read_tokens` | Integer | 예 | 같음 |
| `usage_cache_write_tokens` | Integer | 예 | 같음 |

`upgrade`: `op.add_column` 네 번(0004와 같은 방식, 데이터 옮기기 없음, 인덱스 없음). `downgrade`: `batch_alter_table("messages")`로 네 칼럼 지움. 저장소는 네 칸이 모두 NULL이면 `Message.usage = None`, 아니면 `TokenUsage`로 읽는다. 사용량은 API 응답(`MessageOut`)에 넣지 않는다(Q-33, W-11).

### 3.3 LLM 포트 타입 (`app/application/ports.py`)

```python
@dataclass(frozen=True)
class SystemPrompt:
    stable: str      # 날마다 같은 지시문. 캐시 표시를 붙인다
    context: str     # 오늘 날짜처럼 바뀌는 줄. 캐시 표시 뒤
    def text(self) -> str: return f"{self.stable}\n{self.context}"   # 가짜 LLM 기록·검사용

@dataclass
class LlmMessage:
    role: str
    content: str | None = None
    tool_calls: list[ToolCall] = field(default_factory=list)
    tool_call_id: str | None = None
    provider_content: tuple[Any, ...] | None = None   # 어댑터가 준 응답 블록. 그대로 되돌려 준다

@dataclass
class LlmResponse:
    text: str | None
    tool_calls: list[ToolCall] = field(default_factory=list)
    refused: bool = False                               # stop_reason == "refusal"
    usage: TokenUsage = TokenUsage()
    provider_content: tuple[Any, ...] | None = None

@dataclass(frozen=True)
class LlmDelta:                                         # PR 2
    kind: Literal["text", "restart"]                    # restart: 다시 시도로 이 호출의 글자가 무효
    text: str = ""

class LlmPort(Protocol):
    def complete(self, system: SystemPrompt, messages: list[LlmMessage],
                 tools: list[ToolSpec], timeout_s: float) -> LlmResponse: ...
    def stream(self, system: SystemPrompt, messages: list[LlmMessage],          # PR 2
               tools: list[ToolSpec], timeout_s: float,
               on_delta: Callable[[LlmDelta], None]) -> LlmResponse: ...
```

`stream`은 `complete`와 같은 결과를 돌려주고, 그동안 답변 글자 조각을 `on_delta`로 알린다. 생각·도구 입력 조각은 알리지 않는다(POL-49). 실패는 둘 다 `LlmUnavailableError`.

## 4. 실제 모델 어댑터 (`AnthropicLlm`, KAN-46, PR 1)

### 4.1 만들기와 요청 모양

```python
AnthropicLlm(model: str, api_key: str, max_tokens: int,
             effort: str | None, refusal_fallback: Literal["default"] | None,
             client: Any | None = None,
             sleep: Callable[[float], None] = time.sleep,
             monotonic: Callable[[], float] = time.monotonic)   # 시그니처는 예시
```

`client`가 없으면 `anthropic.Anthropic(api_key=api_key, max_retries=0)`. 호출 한 번의 인자(서버 쪽 대체 꺼짐):

| 인자 | 값 |
| --- | --- |
| `model` | 설정의 `ASSISTANT_LLM_MODEL` 그대로. 코드에 기본값 없음 |
| `max_tokens` | `LLM_MAX_TOKENS`(기본 4,096. 생각도 이 안에 든다) |
| `system` | `[{"type": "text", "text": prompt.stable, "cache_control": {"type": "ephemeral"}}, {"type": "text", "text": prompt.context}]` |
| `tools` | 레지스트리 순서의 `{"name", "description", "input_schema"}`. **마지막 항목에만** `"cache_control": {"type": "ephemeral"}` |
| `messages` | 4.4의 변환 |
| `output_config` | `LLM_EFFORT`가 있으면 `{"effort": 값}`, 없으면 인자를 넘기지 않음 |
| `timeout` | 요청 마감까지 남은 초(4.6) |
| 보내지 않음 | `thinking`, `temperature`, `top_p`, `top_k`, `tool_choice`, `stop_sequences`, `metadata`, 최상위 `cache_control`(W-15), 도구의 `eager_input_streaming`·`strict` |

SDK 2.20.0에서 확인한 이름: `Messages.stream(...)`(인자 `output_config`, `system`, `tools`, `timeout`), `MessageStreamManager`를 `with`로 열면 이벤트를 돌고 `get_final_message()`로 최종 메시지, `OutputConfigParam.effort`는 `low`·`medium`·`high`·`xhigh`·`max`, `StopReason`에 `refusal`, `Message.stop_details`, `Usage.cache_read_input_tokens`·`cache_creation_input_tokens`. 버전을 올릴 필요는 없다(SQ-9).

### 4.2 캐시 (`AC18-8`)

- 렌더 순서는 도구 → 지시문 → 메시지다. 고정 지시문 블록과 도구 목록이 매 요청 바이트까지 같아야 캐시가 맞는다.
- 지금 `system_prompt.build(today)`는 둘째 줄에 오늘 날짜가 있어 날이 바뀌면 지시문 전체가 달라진다. 그래서 `build`가 `SystemPrompt`를 돌려주고, `stable`은 첫 줄 "너는 사용자의 할 일을…"과 "규칙:" 이하 전체, `context`는 `"오늘은 {YYYY-MM-DD} ({요일}요일), 한국 시간 기준이야."` 한 줄로 나눈다. 문구는 바꾸지 않고 날짜 줄의 자리만 지시문 끝으로 옮긴다(W-19).
- `stable`과 도구 정의에는 시각, 요청 id, 사용자 정보, 정렬하지 않은 집합을 넣지 않는다. 도구 정의는 `todo_tools.definitions`의 dict 리터럴 그대로라 순서가 고정이다.
- 캐시가 실제로 맞는지는 키가 있어야 안다. 고정 앞부분(도구 7개 + 지시문)이 모델의 최소 캐시 길이보다 짧으면 표시가 있어도 캐시되지 않는다(SQ-3). 사람이 `scripts/check_llm.py`의 두 번째 호출 `cache_read` 값으로 확인한다(11.4).

### 4.3 스트림 읽기와 응답 해석

어댑터 안의 공통 함수 `_call(system, messages, tools, timeout_s, on_delta | None) -> LlmResponse`(이름은 예시)가 `complete`(PR 1)와 `stream`(PR 2) 둘 다를 처리한다.

1. `with client.messages.stream(**kwargs) as s:` 로 연다(대체 켜짐이면 4.5).
2. 이벤트를 돈다. `content_block_delta`이면서 `delta.type == "text_delta"`인 것만 `on_delta(LlmDelta("text", delta.text))`. `thinking_delta`, `signature_delta`, `input_json_delta`, 그 밖의 이벤트는 알리지 않는다. 이벤트마다 요청 마감을 넘었는지 보고, 넘었으면 스트림을 닫고 `LlmUnavailableError`(4.6).
3. 끝나면 `message = s.get_final_message()`.
4. `message.stop_reason`을 **내용보다 먼저** 본다.

| `stop_reason` | 처리 |
| --- | --- |
| `refusal` | `LlmResponse(text=None, tool_calls=[], refused=True, usage=…)`. 내용은 읽지 않는다(4.5) |
| `end_turn`, `stop_sequence`, `tool_use` | 아래 5로 해석 |
| `max_tokens` | `tool_use` 블록이 하나라도 있으면 `LlmUnavailableError`(잘린 도구 입력을 실행하지 않음). 글자만 있으면 그대로 해석(W-5) |
| `pause_turn`, `model_context_window_exceeded`, 그 밖의 값 | `LlmUnavailableError` |

5. 해석: `fallback` 블록이 있으면 4.5의 경계 규칙을 먼저 적용한다. `text` 블록의 글자를 이어 붙여 앞뒤 공백을 뺀 것이 `text`(빈 문자열이면 `None`), `tool_use` 블록이 `ToolCall(id, name, input)`. `input`이 문자열이면 `json.loads`, 실패하면 `LlmUnavailableError`(지금과 같음). `provider_content = tuple(message.content)`(경계 규칙 적용 뒤).

`eager_input_streaming`을 쓰지 않는 이유: 도구 입력이 제목·날짜 몇 글자라 미리 흘려 받을 이득이 없고, 쓰면 SDK가 검증하지 않은 입력을 어댑터가 스키마로 다시 검증해야 한다. 진행 상태의 도구 단계는 하네스가 도구를 실행할 때 알리므로(5.3) 도구 입력 조각이 필요 없다. `strict`도 쓰지 않는다. 지금 스키마에 선택 칸이 있고, 도구 입력은 이미 도구 실행기가 검증한다.

### 4.4 메시지 변환과 생각 블록 (`AC18-6`)

`to_anthropic_messages`는 지금 규칙(맨 앞 비서 답변 빼기, `tool` 결과 묶기)을 그대로 두고 하나만 더한다.

- `role == "assistant"`이고 `provider_content`가 있으면 `{"role": "assistant", "content": list(provider_content)}`. SDK 블록 객체를 고치거나 복사하지 않고 넘긴다. 생각 블록의 `thinking`·`signature`, `tool_use`의 `id`·`input`이 바이트까지 같게 나간다.
- `provider_content`가 없으면 지금처럼 `text` + `tool_use` 블록을 만든다(가짜 LLM, 이전 대화의 답변).
- 하네스 루프는 한 요청 안에서 `messages` 목록에 덧붙이기만 한다. 왕복 사이에 앞 메시지·지시문·도구 목록을 바꾸지 않는다(생각 블록은 앞부분이 그대로일 때만 유효하다). 날짜 줄도 한 요청 안에서는 같은 값이다(준비 때 정한 `today`).
- 다음 요청부터는 DB의 글자 답변만 맥락에 들어간다. 생각 블록은 저장하지 않으므로 이전 턴에서 되돌려 보낼 블록이 없다.
- 생각 내용은 로그·DB·API 응답·스트림 이벤트 어디에도 가지 않는다(POL-47·49).

### 4.5 거절과 서버 쪽 대체 (`AC18-5`, Q-26)

거절: 4.3 표대로 `refused=True`. 하네스·서비스 처리는 5.1.

`LLM_REFUSAL_FALLBACK=default`일 때 요청이 꺼짐과 다른 점은 셋뿐이다.

| 다른 점 | 꺼짐 | 켜짐 |
| --- | --- | --- |
| SDK 메서드 | `client.messages.stream` | `client.beta.messages.stream` (SDK 2.20.0 실측: 같은 `/v1/messages`로 보내고 쿼리를 붙이지 않는다. 요청에서 다른 것은 아래 헤더와 본문뿐) |
| 헤더 | 없음 | `anthropic-beta: server-side-fallback-2026-07-01` (`betas=["server-side-fallback-2026-07-01"]`로 넘김) |
| 본문 | 없음 | `"fallbacks": "default"` |

나머지 인자(모델, 지시문, 도구, 캐시 표시, `output_config`, 마감)는 같다. 응답 타입은 `Beta*`지만 쓰는 칸(`type`, `text`, `id`, `name`, `input`, `stop_reason`, `usage`)은 같다.

대체가 일어난 응답의 해석:

- 서버가 대체 모델로 다시 돌린 응답의 `stop_reason`이 `refusal`이 아니면 보통 답으로 해석한다. 대체 모델도 거절하면 `refusal`이 오고 5.1의 거절 처리.
- 내용에 `fallback` 블록이 있으면(답 도중 대체) **마지막 `fallback` 블록 앞**의 `thinking`·`redacted_thinking`·`tool_use` 블록은 도구 호출로 쓰지 않고 `provider_content`에서도 뺀다. `fallback` 블록 자체(경계가 둘 이상이면 마지막 경계 앞의 `fallback` 블록도)와 그 뒤 블록, 앞쪽 `text` 블록은 남긴다(API가 다음 호출에서 요구하는 모양). 빼는 것은 앞의 세 종류뿐이다. 답 글자는 앞쪽 `text`와 뒤쪽 `text`를 이어 붙인다(대체 모델이 앞 글자에 이어 쓰기 때문, W-9).
- 스트림으로 이미 흘려 보낸 앞 글자는 그대로 둔다. 최종 답은 `done` 이벤트의 저장된 메시지가 기준이다(POL-49).
- `"default"`는 대체를 지원하지 않는 모델에서도 400을 내지 않고 요청한 모델로만 돈다(SDK 형식 설명). 그래서 Q-26의 "지원하지 않는 모델이면 비운다"는 비용 차이 없이 그대로 둬도 된다(15장 기획 메모).

### 4.6 다시 시도와 마감 (`AC18-4`, POL-8·47)

- 마감은 요청 하나(사용자 메시지 하나)의 전체 시간 `LLM_TIMEOUT_SECONDS`(기본 60초)다. 하네스가 남은 시간을 `timeout_s`로 넘긴다(지금과 같음).
- 어댑터는 LLM 호출 하나(왕복 하나) 안에서 **최대 3번 시도**(처음 1번 + 다시 2번)한다. 다시 한 번은 하네스의 왕복 수(`llm_rounds`)에 세지 않는다.
- 다시 하는 오류: `RateLimitError`(429), `OverloadedError`(529), `InternalServerError`와 하위(5xx), `APIConnectionError`(하위 `APITimeoutError` 포함). 스트림 중간의 `error` 이벤트는 SDK가 HTTP 200 상태로 일반 `APIStatusError`를 내므로, `exc.body["error"]["type"]`이 `overloaded_error`·`rate_limit_error`·`api_error`이면 다시 하는 오류로 본다.
- 다시 하지 않는 오류(400, 401, 403, 404, 413 등, 응답 해석 실패): 바로 `LlmUnavailableError`.
- 기다림: 첫 다시 시도 전 0.5초, 둘째 전 1.0초. 응답에 `retry-after` 헤더(초)가 있으면 그 값과 위 값 중 큰 것. 기다린 뒤 남은 시간이 0 이하가 될 것이면 기다리지 않고 `LlmUnavailableError`(SQ-6).
- 매 시도의 SDK `timeout`은 그 시점의 남은 시간과 20초 중 작은 값이다(G2 검토). 스트리밍에서 SDK `timeout`은 조각 사이 읽기 시간이라, 이벤트 없이 멈춘 스트림이 전체 마감을 크게 넘지 않게 한다. 전체 마감은 4.3의 이벤트마다 검사로 지킨다.
- 시도 중 글자를 이미 흘려 보냈다면 다시 하기 전에 `on_delta(LlmDelta("restart"))`를 부른다. 하네스는 이것을 `status: thinking`으로 바꿔 보내고 화면은 흘려 받은 글자를 지운다(6.4, W-8).
- `sleep`과 `monotonic`은 주입한다. 테스트는 실제로 기다리지 않는다.

### 4.7 사용량 (`AC18-7`)

- 각 성공 호출의 `message.usage`에서 `TokenUsage(input_tokens, output_tokens, cache_read_input_tokens or 0, cache_creation_input_tokens or 0)`.
- `usage.iterations`가 있고 비어 있지 않으면(서버 쪽 대체) 그 항목들의 같은 네 칸을 합한다(최상위 `usage`는 마지막 시도만 담기 때문). 항목 `type`은 보지 않고 네 칸이 있는 항목을 모두 더한다.
- 거절 응답도 사용량을 돌려준다.
- 하네스가 왕복마다 더하고, 서비스가 비서 답변 `Message.usage`로 저장한다(5.1).

### 4.8 시작 검사, 연습 모드, 설정 오류 (`AC18-2`, `AC18-3`)

- `build_llm(settings)`(container): `llm_provider == "anthropic"`이면 `ASSISTANT_LLM_MODEL`, `ANTHROPIC_API_KEY` 중 비었거나 공백뿐인 것(W-17)의 **변수 이름**을 모아, 하나라도 있으면 `LlmConfigError("LLM_PROVIDER=anthropic에 필요한 설정이 없어요: ASSISTANT_LLM_MODEL, ANTHROPIC_API_KEY")`(빠진 것만, 이 순서). 메시지에 값은 넣지 않는다. `create_app`이 이 예외를 그대로 올리므로 uvicorn은 시작하지 않는다.
- `Settings.model_config`에 `hide_input_in_errors=True`를 더한다. 지금 `_lease_longer_than_llm_timeout` 같은 검사가 실패하면 pydantic 오류 문장에 입력 dict 전체(키 값 포함)가 찍힌다(이 spec을 쓰며 pydantic 2.14로 재현함). 켜면 칸 이름과 규칙만 남는다.
- `Container.llm_mode`: 조립에 쓴 LLM이 `AnthropicLlm`이면 `"real"`, 아니면 `"practice"`. 테스트가 `FakeLlm`을 넣으면 `practice`.
- `GET /health` → `{"status": "ok", "llm_mode": "practice"}` 또는 `"real"`. 사용자 ID 없이 부른다(지금과 같음). 모델 이름, 생각 깊이, 대체 설정은 넣지 않는다(W-14). 화면의 "연습 모드" 표시는 KAN-48 spec이 이 값을 읽는다.

### 4.9 실패 로그

지금의 `llm call failed error_type=…`를 넓힌다. 남기는 것: `error_type`(예외 클래스 이름), `status`(HTTP 상태, 있으면), `api_error_type`(본문 `error.type`, 있으면), `api_request_id`(`exc.request_id`, 있으면), `attempt`(1부터 3까지), `retry`(true/false). 예외 메시지와 본문은 남기지 않는다(R-6, POL-17. SDK 2.x의 오류 메시지는 응답 본문 일부를 담는다). 성공 로그는 9장.

## 5. 하네스와 메시지 전송 변경

### 5.1 거절 처리 (PR 1)

- `HarnessLoop.run`: 응답이 `refused`면 그 응답의 도구 호출이 있어도 실행하지 않고 바로 `LoopResult(reply=REFUSAL_REPLY, rounds, refused=True, usage=합)`. `REFUSAL_REPLY = "이 요청에는 답하기 어려워요. 다른 방식으로 말씀해 주세요."`(POL-47 문장 그대로, `notices.py`).
- `LoopResult`에 `refused: bool`, `usage: TokenUsage`(왕복 합)를 더한다. 왕복마다 `messages.append(LlmMessage(role="assistant", content=response.text, tool_calls=response.tool_calls, provider_content=response.provider_content))`.
- `ChatService._apply`(거절일 때): 전송 표시 확인과 하루 한도 다시 세기는 그대로. **모아 둔 할 일 변경(`groups`)을 적용하지 않고**, 승인 요청 초안(`drafts`)도 저장하지 않는다. 활동 기록은 `recorder.cancel`로 "취소됨"(W-6). 사용자 메시지와 비서 답변(`REFUSAL_REPLY`, role `assistant`, `ai_generated` true, W-7)을 저장한다. 사용자 메시지가 저장되므로 하루 한도에 센다(Q-27).
- 거절이 아닐 때도 비서 답변에 `usage`를 넣어 저장한다. 연습 모드는 `TokenUsage()`(모두 0).
- `ChatResult`에 `refused: bool`, `usage: TokenUsage`를 더한다(PR 2에서 5.2의 칸도). 동기 전송 응답 본문은 바뀌지 않는다.

### 5.2 준비와 실행 나누기 (PR 2)

`ChatService.send`를 둘로 나눈다. `send`는 지금과 같은 동작이다.

```python
def prepare(self, user_id, conversation_id, content) -> PreparedSend: ...   # 입력 검사 + ① 준비. 실패는 도메인 오류
def run(self, prep: PreparedSend, progress: ProgressSink | None = None,
        origin: TurnOrigin = TurnOrigin.USER) -> ChatResult: ...            # ② 루프 + ③ 적용. 실패하면 표시를 풀고 다시 올림
def send(self, user_id, conversation_id, content, *, origin=TurnOrigin.USER) -> ChatResult:
    return self.run(self.prepare(user_id, conversation_id, content), None, origin)
```

`PreparedSend`는 지금 `_Prepared`를 공개 이름으로 바꾼 것(예시). `ChatResult`에 `todos_changed: bool`(③에서 `ops`가 있는 묶음이 하나라도 건너뛰지 않고 적용됨), `approvals_created: int`(③에서 저장한 승인 요청 수)를 더한다. 거절이면 둘 다 `False`/`0`.

### 5.3 진행 상태 콜백 (PR 2, DS-2)

```python
class ProgressPhase(StrEnum):
    THINKING = "thinking"     # 생각하는 중: LLM 호출 하나를 시작할 때, 그리고 다시 시도할 때
    READING = "reading"       # 할 일 보는 중: 위험 등급 READ 도구를 실행할 때
    WRITING = "writing"       # 할 일 바꾸는 중: WRITE·IRREVERSIBLE 도구를 판단 ALLOW·GRANTED로 실행할 때
    APPROVAL = "approval"     # 승인 요청 만드는 중: 판단 ASK
    ANSWERING = "answering"   # 답 쓰는 중: 한 LLM 호출의 첫 답변 글자 바로 앞

class ProgressSink(Protocol):
    def status(self, phase: ProgressPhase) -> None: ...
    def text(self, delta: str) -> None: ...
```

- 구현체는 예외를 내지 않는다(끊긴 뒤에도 조용히 버림). 하네스는 sink 호출을 감싸지 않는다.
- `HarnessLoop.run(system, messages, ctx, progress=None)`. `progress`가 없으면 지금처럼 `llm.complete`를 부른다(동기 전송, 기존 테스트의 `complete`만 있는 가짜도 그대로 돈다). 있으면 왕복마다 `progress.status(THINKING)` 다음 `llm.stream(..., on_delta)`. `on_delta`: `text`면 그 호출의 첫 글자 앞에 한 번 `status(ANSWERING)`, 그리고 `progress.text(delta)`. `restart`면 `status(THINKING)`을 보내고 "첫 글자" 표시를 되돌린다.
- `ToolContext.progress: ProgressSink | None = None`. `RegistryExecutor.execute`가 판단 직후, 실행이나 승인 초안 만들기 전에 위 표대로 알린다. 등록 안 된 도구와 판단 `DENY`는 알리지 않는다(W-2). 같은 단계가 이어져도 도구마다 한 번씩 보낸다(`AC22-2` "도구가 시작될 때마다").
- 진행 상태에는 도구 이름, 입력, 결과, 할 일 제목을 넣지 않는다(POL-49).

### 5.4 가짜 LLM (`FakeLlm`)

- PR 1: `FakeCall.system`은 지금처럼 문자열(`SystemPrompt.text()`)이고 `FakeCall.system_prompt`로 원본도 남긴다. 기존 테스트의 `fake_llm.calls[0].system` 검사는 그대로 통과한다. 각본의 `LlmResponse`에 `refused`, `usage`, `provider_content`를 그대로 실을 수 있다. `provider_content`는 내용을 모르는 값이라 `copy.deepcopy`로 기록해도 된다.
- PR 2: `stream(...)`은 `complete`와 같은 각본 한 줄을 쓰고, 응답을 돌려주기 전에 글자 조각을 `on_delta`로 보낸다. 조각은 `FakeStep.deltas`가 있으면 그것(예: `[LlmDelta("text", "부분"), LlmDelta("restart"), LlmDelta("text", "다시")]`), 없으면 `response.text`를 앞에서부터 `FAKE_CHUNK_CHARS = 4`자씩 자른 것. 도구 호출만 있고 글자가 없으면 조각 없음. `wait`·`delay_s`·`error`는 조각보다 먼저 처리한다(지금 순서). 시그니처·상수 이름은 예시.

## 6. 스트리밍 전송 계약 (KAN-48 화면이 읽는 곳)

이 장은 화면 spec(KAN-48)이 그대로 가리키는 계약이다. 바꾸면 KAN-48 spec도 같이 고친다.

### 6.1 요청

`POST /v1/conversations/{conversation_id}/messages/stream`

| 항목 | 값 |
| --- | --- |
| 헤더 | `X-User-Id`(POL-1), `Content-Type: application/json`. `Accept`는 보지 않는다 |
| 본문 | 동기 전송과 같은 `{"content": "..."}`. 모르는 칸은 무시한다(동기와 같음) |
| 검사 | 동기 전송과 같다: 앞뒤 공백을 뺀 1자부터 4,000자까지(POL-4), 대화 소유(POL-2), 하루 한도(POL-16), 전송 표시(POL-39) |
| 화면 쪽 읽기 | `EventSource`는 POST를 못 하므로 `fetch` + `response.body` 읽기로 SSE를 직접 나눈다 |

### 6.2 스트림을 열기 전의 오류 (`AC22-3`)

스트림을 열기 전에 끝나는 오류는 보통 JSON 에러 응답이다(`{"error": {"code", "message"}}`, 기존 8장 형식). 새 에러 코드는 없다.

| 상황 | 상태 | 코드 |
| --- | --- | --- |
| 사용자 ID 없음·형식 틀림 | 401 | `UNAUTHORIZED` |
| 본문 형식 틀림, 빈 내용, 4,000자 넘음 | 400 | `INVALID_REQUEST` |
| 대화 없음·다른 사용자 것 | 404 | `CONVERSATION_NOT_FOUND` |
| 같은 사용자가 답을 기다리는 중(동기·스트림 어느 쪽이든) | 409 | `SEND_IN_PROGRESS` |
| 하루 한도 넘음 | 429 | `DAILY_LIMIT_EXCEEDED` |

### 6.3 성공 응답

- 상태 200(동기 전송은 201, W-18), `Content-Type: text/event-stream; charset=utf-8`, `Cache-Control: no-cache`, `X-Accel-Buffering: no`.
- 이벤트 형식(SSE): `event: <이름>\ndata: <JSON 한 줄>\n\n`. JSON은 UTF-8 그대로(`ensure_ascii=False`), 줄바꿈 없음. `id:` 줄과 `retry:` 줄은 보내지 않는다(이어 받기 없음, Q-28).
- keepalive: 15초 동안 보낼 이벤트가 없으면 주석 줄 `: keepalive\n\n`. 이벤트가 아니므로 `seq`가 없고 화면은 무시한다(W-4).

### 6.4 이벤트

모든 이벤트 `data`에 `seq`(정수)가 있다. 한 스트림 안에서 1부터 하나씩 늘어난다.

| 이벤트 | `data` | 뜻 |
| --- | --- | --- |
| `status` | `{"seq": 1, "phase": "thinking"}` | `phase`는 `thinking`·`reading`·`writing`·`approval`·`answering`(5.3). 칸은 이 둘뿐 |
| `text` | `{"seq": 3, "delta": "안녕하"}` | 답변 글자 조각. 이어 붙이면 이번 LLM 호출의 답 글자 |
| `done` | `{"seq": 9, "user_message": MessageOut, "assistant_message": MessageOut, "todos_changed": true, "approvals_created": 0}` | 저장 끝. `MessageOut`은 `GET …/messages` 항목과 같은 모양(`id`, `role`, `content`, `created_at`, `ai_generated`) |
| `error` | `{"seq": 4, "error": {"code": "LLM_UNAVAILABLE", "message": "…"}}` | 답하는 중 실패. 아무것도 저장되지 않음 |

`error`에 올 수 있는 코드(모두 기존 코드): `LLM_UNAVAILABLE`(LLM 실패·마감·적용 직전 전송 표시를 잃음), `DAILY_LIMIT_EXCEEDED`(③에서 한도를 다시 셀 때 넘음, KAN-23 P-2), `INTERNAL_ERROR`(그 밖). `message`는 같은 코드의 HTTP 에러 응답과 같은 문장이다. 화면 문구는 코드로 정한다(POL-23).

### 6.5 순서 규칙

1. 첫 이벤트는 언제나 `status` `thinking`(`seq` 1). LLM을 부르기 전에 보낸다.
2. 마지막 이벤트는 `done` 또는 `error` 중 정확히 하나이고, 그 뒤 서버가 스트림을 닫는다.
3. 그 사이에 `status`와 `text`가 섞여 온다. 한 LLM 호출 안에서는 `status` `answering` 하나 뒤에 그 호출의 `text`가 온다.
4. **`status`를 받으면 화면은 그때까지 모은 답 글자를 지운다**(W-1). 도구 앞의 짧은 말("확인해 볼게요")이나 다시 시도로 버려진 글자가 이렇게 지워진다. 저장되는 답은 마지막 LLM 호출의 글자다.
5. `done`의 `assistant_message.content`가 기준이다. 흘려 받은 글자와 다르면(거절, 답 도중 대체, 공백 정리) 저장된 것으로 바꾼다(POL-49).
6. `todos_changed`가 `true`면 할 일 쪽을, `approvals_created > 0`이면 승인 영역을 다시 읽는다. 지금 화면처럼 둘 다 늘 다시 읽어도 된다(KAN-48이 정함).
7. 지시문, 생각 내용, 도구 이름·입력·결과 원문은 어느 이벤트에도 없다(`AC22-7`, POL-49). 답 글자 안에 모델이 할 일 제목을 쓰는 것은 보통 답과 같다.

도구 하나를 쓰는 답의 예(각 줄이 이벤트 하나):

```
status   {"seq":1,"phase":"thinking"}
status   {"seq":2,"phase":"answering"}
text     {"seq":3,"delta":"확인해 볼게요"}
status   {"seq":4,"phase":"writing"}          ← 화면은 "확인해 볼게요"를 지운다
status   {"seq":5,"phase":"thinking"}
status   {"seq":6,"phase":"answering"}
text     {"seq":7,"delta":"우유 사기를 "}
text     {"seq":8,"delta":"추가했어요."}
done     {"seq":9,"user_message":{…},"assistant_message":{…},"todos_changed":true,"approvals_created":0}
```

### 6.6 끊김 (`AC22-5`, Q-28)

- 화면이 연결을 끊어도 서버는 답을 끝까지 만들어 저장한다. 그동안 같은 사용자의 새 전송(동기·스트림)과 승인 결정은 409 `SEND_IN_PROGRESS`다(POL-39·44).
- 이어 받기는 없다. 끊겼으면 화면은 `GET /v1/conversations/{id}/messages`를 다시 읽는다. 답이 아직 저장 전이면 목록에 없고, 늦어도 `LLM_TIMEOUT_SECONDS`(기본 60초) 뒤에는 저장되었거나 실패로 끝나 있다. 다시 읽는 때와 횟수는 KAN-48 spec이 정한다.
- 저장된 답에는 진행 상태가 남지 않는다.

## 7. 서버 쪽 스트리밍 구현 (PR 2, `app/adapters/inbound/http/streaming.py`)

예시 구조다. Dev가 바꿔도 6장의 계약만 지키면 된다.

1. 경로 함수(`async def`)가 `await run_in_threadpool(c.chat.prepare, user_id, conversation_id, body.content)`. 여기서 나는 도메인 오류는 기존 에러 처리기가 6.2의 응답으로 바꾼다. 요청 로그 칸 `content_length`는 지금처럼 남긴다.
2. 준비가 끝나면 이벤트 큐(`asyncio.Queue`)와 `SseSink`(ProgressSink 구현)를 만들고, **응답을 돌려주기 전에** 작업자 스레드(`threading.Thread(daemon=True)`, W-12)를 시작한다. 작업자는 `chat.run(prep, sink)`을 부르고, 끝나면 `done`, 도메인 오류면 그 코드의 `error`, 그 밖의 예외면 `INTERNAL_ERROR`를 넣는다(예외 종류만 로그). `chat.run`이 실패 때 전송 표시를 푸는 것은 지금과 같다.
3. `SseSink`는 작업자 스레드에서 `seq`를 매기고 `loop.call_soon_threadsafe(queue.put_nowait, event)`로 넣는다. 화면이 끊겨 `detached`이거나 이벤트 루프가 닫혔으면 조용히 버린다. 예외를 내지 않는다.
4. `StreamingResponse`의 비동기 생성기가 큐에서 꺼내 6.3 형식으로 보낸다. 15초 동안 없으면 keepalive. 끝 이벤트를 보내면 끝낸다. 생성기가 끝 이벤트 전에 닫히면(끊김) `finally`에서 `detached = True`. 작업자는 상관없이 계속 돈다.
5. 안전 상한: 시작부터 `SEND_LEASE_SECONDS`(기본 90초) 안에 끝 이벤트가 없으면 생성기가 `error` `LLM_UNAVAILABLE`을 보내고 닫는다(W-13). 작업자는 마감(60초)과 전송 표시 확인 때문에 그 전에 끝나는 것이 정상이다.
6. 테스트용으로 진행 중인 작업자를 기다리는 `StreamRunner.join_all(timeout_s)`을 둔다(`app.state.stream_runner`, 이름은 예시).

경합: 작업자가 전송 표시를 잡고 있는 동안의 다른 전송은 ①에서 409. 화면이 끊긴 뒤 같은 사용자가 곧바로 다시 보내도 409이고, 작업자가 ③에서 표시를 풀면 다시 보낼 수 있다. 스트림 둘이 같은 사용자로 동시에 열리는 일은 ①의 표시 때문에 없다.

## 8. 환경 변수

| 변수 | 코드 기본값 | `.env.example` | 비고 |
| --- | --- | --- | --- |
| `LLM_PROVIDER` | `fake` | `fake` | 그대로 |
| `ASSISTANT_LLM_MODEL` | 없음 | `ASSISTANT_LLM_MODEL=` (값 비움, 주석 "모델 id는 자기 .env에만") | POL-20, Q-23. 모델 이름을 어디에도 쓰지 않는다 |
| `ANTHROPIC_API_KEY` | 없음 | `ANTHROPIC_API_KEY=` (값 비움) | POL-19. `repr=False` 그대로 |
| `LLM_TIMEOUT_SECONDS` | **60** (지금 30) | 60 | Q-24, POL-8 |
| `SEND_LEASE_SECONDS` | **90** (지금 60) | 90 | Q-24. 마감보다 커야 한다는 검사 그대로 |
| `LLM_MAX_TOKENS` | **4096** (지금 1024) | 4096 | Q-24. `ge=1` |
| `LLM_EFFORT` (새) | 없음(빈 문자열도 없음으로) | `low` | `low`·`medium`·`high`·`xhigh`·`max` 중 하나. 다른 값이면 시작하지 않음. 없으면 `output_config`를 보내지 않아 모델 기본값(Q-25) |
| `LLM_REFUSAL_FALLBACK` (새) | 없음(꺼짐) | `default` | `default`만 받는다(SQ-2). 다른 값이면 시작하지 않음 |

새 두 변수는 `LLM_PROVIDER=fake`일 때 읽지만 쓰지 않는다. `Settings.model_config`에 `hide_input_in_errors=True`(4.8). 스트림 keepalive 15초와 안전 상한은 상수로 둔다(환경 변수 아님).

## 9. 로그 (POL-17)

| 로거 | 줄 | 남기지 않는 것 |
| --- | --- | --- |
| `app.llm` | `llm call ok attempt=1 stop_reason=end_turn input_tokens=… output_tokens=… cache_read=… cache_write=… fallback=false` (호출마다, INFO) | 지시문, 메시지 본문, 답 글자, 생각, 도구 입력·결과, 모델 이름 |
| `app.llm` | `llm call failed error_type=… status=… api_error_type=… api_request_id=… attempt=… retry=…` (WARNING, 4.9) | 예외 메시지, 응답 본문 |
| `app.chat` | `reply refused` (INFO, 거절일 때. 범주는 남기지 않음) | `stop_details` 설명 |
| `app.stream` | `stream end user_id=… outcome=done\|error error_code=… llm_rounds=… events=… duration_ms=… detached=true\|false` (INFO, 스트림마다 한 줄) | 본문, 글자 수 말고는 내용 |
| `app.request` | 기존 요청 로그. 스트림 경로는 응답 머리를 보낼 때 남으므로 `status=200`이고 `duration_ms`는 첫 바이트까지 시간이다 | 그대로 |

`fallback=true`는 응답에 `fallback` 블록이나 `usage.iterations`의 대체 항목이 있을 때다. 사용량 숫자는 "본문 없이 수만"(`AC18-7`)이다.

## 10. 비기능

| 항목 | 기준 | 확인 |
| --- | --- | --- |
| 서버 처리 시간 | 기존 p95 200ms(가짜 LLM, 동기 전송) 그대로 | 기존 `tests/perf/test_p95.py`(`-m perf`, CI) |
| 스트림 첫 이벤트 | LLM 호출 전에 `status thinking`을 보낸다 | `AC22-5` 준비(LLM을 막아 둔 채 첫 이벤트를 받음) |
| 스레드 | 열린 스트림 하나에 작업자 스레드 하나. 비동기 생성기는 스레드를 잡지 않는다 | 리뷰 |
| 키 없는 CI | 모든 기본 테스트가 키 없이 통과, `live`는 건너뜀 | CI test 작업 |
| 비밀값 | 키·모델 이름이 코드 기본값·로그·응답·스트림·문서에 없다 | `AC18-2`, `AC18-3` 테스트, 리뷰에서 `rg` |

시계·시간대: 바뀌는 것은 날짜 줄의 자리뿐이다. 오늘(KST)은 준비 때 주입 시계로 정하고(지금과 같음) 마감은 주입 단조 시계(`VirtualMonotonic`)로 잰다. 어댑터의 기다림도 주입한 `sleep`·`monotonic`을 쓴다.

## 11. 테스트

### 11.1 키 없이 실제 어댑터를 시험하는 방법

- SDK 2.20.0은 HTTP에 `httpx`가 아니라 `httpx2`를 쓴다. 그래서 `respx`(httpx를 가로챔)로는 잡히지 않는다. 대신 `anthropic.Anthropic(api_key="test-key", max_retries=0, http_client=httpx2.Client(transport=httpx2.MockTransport(handler)))`로 만든 클라이언트를 `AnthropicLlm(client=…)`에 넣는다. `httpx2`는 SDK가 이미 설치하므로 새 의존성이 아니다.
- `handler(request)`는 받은 요청(헤더, `json.loads(request.content)`)을 기록하고, 각본에 따라 `text/event-stream` 본문이나 오류 응답을 돌려준다. 시험 도우미 `tests/llm_wire.py`(예시)가 SSE 본문을 만든다: `message_start` → 블록마다 `content_block_start`/`content_block_delta`(`thinking_delta`+`signature_delta`, `text_delta`, `input_json_delta`)/`content_block_stop` → `message_delta`(`stop_reason`, `usage`) → `message_stop`. 오류는 상태 429·529·500·400의 JSON 본문, 스트림 중간 오류는 `event: error` + `{"type":"error","error":{"type":"overloaded_error",…}}`.
- 도우미는 `tests/` 바로 아래 두어 Dev 단위 테스트와 QA 인수 테스트가 같이 쓴다(`allure_support.py`와 같은 자리). 인수 테스트는 이 클라이언트로 만든 `AnthropicLlm`을 `create_app(llm=…)`에 넣고 HTTP로 메시지를 보낸다.
- 각본 안의 모델 값, 키는 가짜 문자열(`"test-model"`, `"test-key"`)이다.
- Allure: `tests/allure_support.py`의 `JIRA_KEYS`에 `"AC18": "KAN-46"`, `"AC22": "KAN-50"`을 더한다. 더하지 않으면 규칙 ②(`SPEC_AC_FROM = 14`)가 `KAN-18`, `KAN-22`로 잘못 잇는다.

### 11.2 AC → 테스트 매핑

| AC / 항목 | 준비 | 실행 | 기대 | 위치 | 실행 위치 |
| --- | --- | --- | --- | --- | --- |
| `AC18-1` | 로컬 `.env`에 키·모델, `LLM_PROVIDER=anthropic` | `live` 테스트: 앱을 실제 어댑터로 만들고 "우유 사기 할 일 추가해줘" 전송. 확인 스크립트도 같은 흐름 | 201, 비서 답 있음, 할 일 "우유 사기"가 생김(모델 답이라 제목 포함 여부로만 봄) | `tests/unit/test_anthropic_live.py`, `scripts/check_llm.py` | **사람 로컬만** (CI는 건너뜀) |
| `AC18-1` (요청 모양) | MockTransport, 각본 tool_use → text | 메시지 전송 | 도구가 실행되고 답 저장. 요청이 4.1 표의 모양 | `tests/acceptance/test_ac18_real_model.py` | 로컬, CI |
| `AC18-2` | `Settings(_env_file=None, llm_provider="anthropic", anthropic_api_key="sk-test-secret")` (모델 없음), 반대로 키 없음, 둘 다 없음 | `create_app(settings)` | `LlmConfigError`, 문장에 빠진 이름만, `sk-test-secret` 없음 | 같은 파일 | 로컬, CI |
| `AC18-2` (서버 시작) | 빈 임시 폴더를 cwd로, 환경 변수 `LLM_PROVIDER=anthropic`, `ANTHROPIC_API_KEY=sk-test-secret` | 하위 프로세스로 `python -c "from app.main import app"`(환경 변수 `PYTHONPATH`=repo 경로. 패키지로 설치되지 않으므로) | 0이 아닌 종료 코드, stderr에 `ASSISTANT_LLM_MODEL`, `sk-test-secret`은 없음 | `tests/unit/test_startup_config.py` | 로컬, CI |
| `AC18-2` (설정 오류) | `Settings(…, llm_timeout_seconds=30, send_lease_seconds=10, anthropic_api_key="sk-test-secret")`, `LLM_EFFORT="huge"` | 만들기 | `ValidationError`, 문장에 키 값 없음, 칸 이름 있음 | `tests/unit/test_settings_llm.py` | 로컬, CI |
| `AC18-3` (API) | 가짜 LLM 앱 / 모델 `"test-model"`인 MockTransport 실제 어댑터 앱 | `GET /health`, 메시지 전송, 메시지 목록, `GET /` | 앞은 `llm_mode: practice`, 뒤는 `real`. 어느 응답 본문에도 `"test-model"` 없음 | `tests/acceptance/test_ac18_real_model.py` | 로컬, CI |
| `AC18-3` (화면) | | | "연습 모드" 표시 | KAN-48 spec 화면 장 | CI만 (마지막 화면 PR) |
| `AC18-4` | MockTransport 각본 529 → 200, 429 → 500 → 200, 529 세 번, 가상 시계로 첫 시도에 59.8초 쓰고 529(남은 0.2초가 0.5초 간격보다 짧음) | 전송 | 201 / 201 / 503 `LLM_UNAVAILABLE` / 503(기다림 없이). 503이면 메시지·할 일 없음, 다음 전송 201. HTTP 호출 수 2, 3, 3, 1 (SDK가 스스로 다시 하지 않음) | 같은 파일 | 로컬, CI |
| `AC18-4` (스트림 중간 오류) | 첫 응답이 `text_delta` 뒤 `event: error`(overloaded), 둘째 정상 | 전송 | 201, 답은 둘째 응답 글자 | `tests/unit/test_anthropic_stream.py` | 로컬, CI |
| `AC18-5` | 각본 1: add_todo tool_use, 각본 2: `stop_reason: refusal`(빈 내용). 대체 꺼짐 | 전송 | 201, 비서 답 = POL-47 문장, 할 일 없음, 활동 기록 `CANCELLED`, 승인 요청 없음, 하루 한도 1 줄어듦(사용자 메시지 저장), 사용량 저장 | 같은 파일 | 로컬, CI |
| `AC18-5` (대체 켬) | `LLM_REFUSAL_FALLBACK=default` | 전송 | 요청에 `anthropic-beta: server-side-fallback-2026-07-01`, 본문 `"fallbacks": "default"`, 나머지 칸은 꺼짐과 같음. 꺼짐이면 둘 다 없음 | `tests/unit/test_anthropic_stream.py` | 로컬, CI |
| `AC18-5` (답 도중 대체) | 각본 내용 text, `fallback`, text, tool_use 순 | 해석 | 도구 호출은 `fallback` 뒤 것만, 다음 왕복 요청에서 경계 앞 thinking·tool_use 없음, `fallback` 블록 그대로 | 같은 파일 | 로컬, CI |
| `AC18-6` | MockTransport 각본 1: thinking(서명 `sig-1`, 내용 `생각-표시`) + tool_use, 각본 2: text | 전송 | 둘째 요청의 assistant 내용에 같은 `thinking`·`signature`·`tool_use id/input`. 응답·메시지 목록·DB 메시지·로그에 `생각-표시` 없음 | `tests/acceptance/test_ac18_real_model.py` | 로컬, CI |
| `AC18-6` (하네스) | `FakeLlm` 각본에 `provider_content=("THINK",)` | 전송 | 둘째 호출 `messages`의 assistant에 같은 `provider_content` | `tests/unit/test_harness_loop.py`에 더함 | 로컬, CI |
| `AC18-7` | MockTransport `usage` 입력 100·출력 20·캐시 읽기 30·쓰기 40, 두 왕복 / 가짜 LLM | 전송 | DB 비서 답 `usage_*` = 두 왕복 합 / 모두 0, user 메시지는 NULL. `app.llm` 로그에 숫자, 본문·답 글자 없음. `MessageOut`에 사용량 칸 없음 | 같은 파일 | 로컬, CI |
| `AC18-8` | MockTransport, 다른 날(시계 하루 뒤)·다른 대화로 두 번 전송 | 요청 두 개 비교 | `tools`와 `system[0]`가 바이트 같음, `system[0]`과 `tools[-1]`에만 `cache_control`, 날짜는 `system[1]`에만, `thinking`·`temperature`·`top_p`·`top_k`·`tool_choice` 없음 | 같은 파일 | 로컬, CI |
| `AC18-8` (캐시 적중) | 로컬 `.env` | `scripts/check_llm.py` | 둘째 호출 `cache_read > 0`이면 적중. 0이면 SQ-3 | 스크립트 | **사람 로컬만** |
| `AC22-1` | 각본 "안녕하세요 반가워요" | 스트림 전송, 이벤트 모두 읽기 | `status thinking`, `status answering`, `text` 여러 개(이으면 답), `done` 순서. `seq` 1부터 빈틈없이 | `tests/acceptance/test_ac22_streaming.py` | 로컬, CI |
| `AC22-2` | 할 일 "보고서", 각본 list_todos → add_todo → delete_todo → text | 스트림 전송 | `reading`, `writing`, `approval`이 그 순서로, 각각 `thinking` 뒤. `status` 칸은 `seq`·`phase`뿐, 어느 이벤트에도 도구 결과 JSON(`"items"` 등)·도구 이름 없음. `done.todos_changed` true, `approvals_created` 1 | 같은 파일 | 로컬, CI |
| `AC22-3` | 헤더 없음, 빈 내용, 없는 대화, 첫 요청을 `FakeStep(wait=Event)`로 막아 둠, 한도 다 씀 | 스트림 전송 | 401·400·404·409·429 JSON 에러, `Content-Type`이 `text/event-stream` 아님 | 같은 파일 (409는 파일 SQLite) | 로컬, CI |
| `AC22-4` | 각본 `FakeStep(error=TimeoutError())`, 그리고 첫 왕복 성공(add_todo) 뒤 실패 | 스트림 전송 | 마지막 이벤트 `error` `LLM_UNAVAILABLE`, 메시지 0, 할 일 0, 하루 한도 그대로, 다음 전송 가능 | 같은 파일 | 로컬, CI |
| `AC22-4` (화면) | | | 흘려 받은 글자 지움, 입력 유지 | KAN-48 spec 화면 장 | CI만 |
| `AC22-5` | 파일 SQLite, `FakeStep(wait=Event)` | 스트림 열고 첫 이벤트만 읽고 닫음 → 동기 전송 → Event 놓기 → `join_all` → 목록 | 첫 이벤트 `thinking`, 동기 전송 409, 끝난 뒤 목록에 답 저장, `app.stream` 로그 `detached=true` | 같은 파일 | 로컬, CI |
| `AC22-6` (API) | 기존 동기 전송 테스트 전부 | | 그대로 통과 | `tests/api/test_messages.py` 등 | 로컬, CI |
| `AC22-6` (화면) | | | 아바타 상태와 글자, 저장된 답으로 바뀜 | KAN-48 spec 화면 장 | CI만 |
| `AC22-7` | 각본에 도구 왕복, `provider_content=("THINK",)`, MockTransport 판도 같이 | 스트림 전송 | 모든 이벤트 `data`에 지시문(`fake_llm.calls[0].system`의 줄들)·`THINK`·`생각-표시` 없음 | 같은 파일 | 로컬, CI |
| 단위: 어댑터 | 4.1부터 4.7까지 표마다 한 줄씩(stop_reason 표, 다시 하는 오류 표, 기다림 계산, 마감 검사, 사용량 합, `iterations`) | | | `tests/unit/test_anthropic_stream.py`, `tests/unit/test_anthropic_llm.py` 갱신 | 로컬, CI |
| 단위: 하네스·실행기 | 진행 상태 순서, `restart` → `thinking`, DENY·모르는 도구는 상태 없음, 거절이면 도구 실행 안 함 | | | `tests/unit/test_harness_progress.py` | 로컬, CI |
| 단위: SSE | 이벤트 형식, keepalive(가상 시간), 안전 상한, 끊긴 뒤 sink가 예외를 내지 않음 | | | `tests/api/test_stream_messages.py` | 로컬, CI |
| 마이그레이션 | 빈 DB → head, 0005 DB → 0006 | | 칼럼 4개, 기존 행 NULL. 기존 head 기대값 0005 → 0006(기대 바뀜, I-28) | `tests/unit/test_migrations.py`에 더함 | 로컬, CI |

### 11.3 기존 테스트 영향 (I-28)

| 테스트 | 바뀌는 것 | 이유 |
| --- | --- | --- |
| `tests/api/test_health.py::test_health_needs_no_header` | 기대 바뀜: `{"status": "ok", "llm_mode": "practice"}` | 4.8 |
| `tests/api/test_deadline_and_rounds.py::test_total_deadline_spans_several_llm_calls` | 준비만 바뀜: 지연 12초 세 번 → 24초 세 번, 남은 시간 기대 `[30, 18, 6]` → `[60, 36, 12]` | 마감 기본 60초 |
| `tests/api/test_deadline_and_rounds.py::test_several_calls_within_deadline_succeed` | 바뀌지 않음(29초 < 60초) | |
| `tests/acceptance/test_ac5_limits.py::test_ac5_3_…` `FakeStep(delay_s=31.0)` | 준비만 바뀜: `delay_s=61.0`, id `no-answer-within-60s`, 주석 "30초" → "60초" | 마감 기본 60초(POL-8 보완) |
| `tests/unit/test_send_lease_repository.py::test_settings_default_lease_is_60_seconds` | 기대 바뀜: 90, 이름 `…_90_seconds` | Q-24 |
| `tests/unit/test_anthropic_llm.py` 중 `FakeMessages.create`를 쓰는 테스트(`test_complete_parses_text_and_tool_use`, `test_errors_become_llm_unavailable`, `test_failure_logs_error_type_only`, `test_requires_model_and_key`) | 기대 바뀜: MockTransport 방식으로 다시 쓴다. `system`은 블록 목록, 호출은 스트림, 로그 줄은 4.9 모양, 시작 검사 오류는 `build_llm`의 이름 목록 | 4장 |
| `tests/unit/test_anthropic_llm.py::test_live_round_trip` | `tests/unit/test_anthropic_live.py`로 옮기고 건너뛰기 조건을 `Settings()`(`.env`를 읽음)의 키·모델 유무로 바꾼다 | 지금 조건은 `os.getenv`만 봐서 `.env`에만 적은 사람의 맥북에서도 건너뛴다 |
| `fake_llm.calls[i].system` 문자열 검사(`test_messages.py`, `test_ac2_messages.py`, `test_ac3_…`, `test_ac10_briefing.py`, `test_ac12_repeat.py`) | 바뀌지 않음(`SystemPrompt.text()`가 같은 줄들을 담음) | 5.4 |
| `complete`만 있는 시험용 LLM(`test_chat_service.py`, `test_chat_service_stages.py`) | 바뀌지 않음(동기 전송은 `complete`만 부름, 새 응답 칸은 기본값) | 5.3 |
| 화면 테스트 | 이 spec의 PR은 화면을 바꾸지 않는다. 화면 전송을 스트림으로 바꾸는 테스트 영향은 KAN-48 spec | |

### 11.4 실제 확인 (사람 로컬)

클라우드에는 키가 없다. **실제 모델 동작(`AC18-1`)과 캐시 적중(`AC18-8`)은 사람이 맥북에서 직접 돌려야 확인된다.** CI가 통과해도 이 둘은 확인된 것이 아니다.

- 준비: `.env`에 `LLM_PROVIDER=anthropic`, `ASSISTANT_LLM_MODEL=<자기 모델 id>`, `ANTHROPIC_API_KEY=<새로 발급한 키>`, 필요하면 `LLM_EFFORT`, `LLM_REFUSAL_FALLBACK`. 키는 대화창에 붙이지 않는다(HANDOFF 0-4).
- `uv run pytest -m live`: `tests/unit/test_anthropic_live.py`. 키·모델이 없으면 건너뛴다. 실제 호출이라 비용이 든다.
  - `test_live_round_trip`: 짧은 답.
  - `test_live_tool_round_trip`(`AC18-1`): 메모리 SQLite 앱으로 할 일 추가 요청, 할 일이 생기는지.
  - `test_live_stream_events`: 스트림 전송의 이벤트 순서가 6.5를 지키는지.
- `uv run python scripts/check_llm.py`: 메모리 SQLite로 앱을 만들고 (1) 할 일 추가 요청 (2) 같은 대화로 두 번째 요청 (3) 스트림 전송을 차례로 한다. 줄마다 단계, 결과(성공/코드), `stop_reason`, 사용량 네 칸, 스트림 이벤트 이름 순서를 찍는다. 키·모델 이름은 찍지 않는다. 둘째 요청의 `cache_read`가 0보다 크면 "캐시 적중", 0이면 "캐시 안 맞음(SQ-3 참고)". 하나라도 실패하면 종료 코드 1. 답 글자는 사람 자신의 터미널이라 찍어도 된다(`--quiet`이면 안 찍음, 예시).

## 12. 실행 명령

```bash
uv sync
uv run uvicorn app.main:app --reload            # 기본 연습 모드 (/health → llm_mode: practice)
uv run pytest                                    # 키 없이 전부 (live는 건너뜀)
uv run pytest -m live                            # 로컬 .env에 키·모델이 있을 때만
uv run python scripts/check_llm.py               # 로컬 실제 모델 확인 (11.4)
curl -N -X POST -H 'X-User-Id: alice' -H 'Content-Type: application/json' \
  -d '{"content":"안녕"}' http://127.0.0.1:8000/v1/conversations/<id>/messages/stream
```

`CLAUDE.md` 6장, `README.md`, `docs/HANDOFF.md`(로컬 확인 순서)는 PR 1·2에서 이 명령과 새 환경 변수로 갱신한다.

## 13. Dev 작업 순서와 PR 분할 계획

스프린트 계획서의 PR 1(KAN-46), PR 2(KAN-50) 그대로다. PR 2는 PR 1이 merge된 main에서 시작한다(I-5). 두 PR 다 중간 PR(D-4)이고, 화면은 KAN-48의 마지막 PR 6이 모은다(D-10). KAN-47·49 PR(3·4)과는 `chat_service.py`, `registry.py`, `ports.py`, `fake.py`가 겹칠 수 있어 PR 1 → PR 2 → PR 3 → PR 4 순서로 앞 PR merge 뒤 시작한다.

| 순서 | PR | 커밋 단위 | 층별 예상 줄 (테스트 제외, `app/`만) | 합 |
| --- | --- | --- | --- | --- |
| 1 | **PR 1 KAN-46** | ① 설정·시작 검사·`hide_input_in_errors`·`/health` ② 마이그레이션 0006·사용량 저장 ③ 지시문 나누기·포트 칸 ④ 어댑터 다시 쓰기(스트림, 캐시, 거절, 대체, 다시 시도, 사용량) ⑤ 하네스·서비스 거절 처리 ⑥ 가짜 LLM ⑦ live 테스트·확인 스크립트·문서 | 도메인 15, 포트 25, 서비스(loop 20, chat_service 35, system_prompt 10, notices 3) 68, 저장소·마이그레이션(orm 4, repositories 15, 0006 30) 49, 어댑터 150 + 가짜 15, 라우터 5, 조립(config 15, container 20) 35 | **약 362** |
| 2 | **PR 2 KAN-50** | ① 포트 `stream`·`ProgressSink` ② 가짜 LLM `stream` ③ 어댑터 `stream` 노출 ④ 하네스·실행기 진행 상태 ⑤ `prepare`/`run` 나누기·`ChatResult` 칸 ⑥ `streaming.py`·경로 ⑦ 테스트 | 포트 30, 서비스(loop 30, registry 15, chat_service 35) 80, 어댑터 25 + 가짜 40, 라우터·스키마(경로 30, 스키마 10) 40, `streaming.py` 150, 조립 10 | **약 375** |

두 PR 모두 400줄 안이다(D-9). PR 1이 400을 넘을 것 같으면 ⑥까지를 PR 1a, ⑦과 함께 어댑터의 서버 쪽 대체(4.5, 약 40줄)를 PR 1b로 나눈다. PR 2가 넘을 것 같으면 ①부터 ⑤까지(약 225)를 PR 2a, ⑥(약 160)을 PR 2b로 나눈다. 이 경우 G2 보고와 PR 설명에 적는다.

app/ 밖 변경: `.env.example`(8장), `pyproject.toml`의 `anthropic` 하한(SQ-9), `scripts/check_llm.py`, `tests/llm_wire.py`, `tests/allure_support.py`, `CLAUDE.md`·`README.md`·`docs/HANDOFF.md`. 정책서 8장 에러 코드 표는 바뀌지 않는다(새 코드 없음).

## 14. AC보다 넓은 동작 (G2에서 고름)

| ID | 동작 | 다른 안 | 추천 기본 |
| --- | --- | --- | --- |
| W-1 | `status` 이벤트를 받으면 화면이 모은 답 글자를 지운다(도구 앞 짧은 말, 다시 시도로 버린 글자) | 도구 앞 말도 계속 보이다가 `done`에서 저장된 답으로 바꿈 | 지운다 |
| W-2 | 등록 안 된 도구와 판단 `DENY`는 진행 상태를 보내지 않는다 | `reading`으로 보냄 | 보내지 않음 |
| W-3 | `done`에 `approvals_created`(이번에 만든 승인 요청 수)를 넣는다 | `todos_changed`만 | 넣음 |
| W-4 | 15초 동안 이벤트가 없으면 keepalive 주석 | 보내지 않음(프록시가 60초 무응답이면 끊을 수 있음) | 보냄 |
| W-5 | `stop_reason: max_tokens`에서 글자만 있으면 잘린 글자를 그대로 저장, `tool_use`가 있으면 503 | 둘 다 503 | 글자만이면 저장 |
| W-6 | 거절이면 그 요청의 활동 기록을 "취소됨"으로, 승인 요청 초안은 버린다 | 활동 기록을 남기지 않음 | 취소됨으로 남김 |
| W-7 | 거절 문장은 role `assistant`, `ai_generated` true로 저장 | `notice`로 저장 | assistant (POL-47 "비서 답변으로 저장") |
| W-8 | 스트림 도중 오류도 다시 시도하고 `thinking` 상태로 화면 글자를 지운다 | 글자를 이미 보냈으면 다시 하지 않고 503 | 다시 시도 |
| W-9 | 답 도중 대체면 답 글자는 경계 앞뒤 `text`를 이어 붙이고, 도구 호출은 경계 뒤 것만 | 경계 뒤 글자만 | 이어 붙임 |
| W-10 | 사용량은 요청의 모든 성공 호출 합. 대체면 `usage.iterations` 합 | 마지막 호출만 | 모두 합 |
| W-11 | 사용량은 API 응답에 넣지 않는다 | `MessageOut`에 칸 추가 | 넣지 않음 (Q-33) |
| W-12 | 스트림 작업자는 데몬 스레드. 서버를 끄면 진행 중인 답은 버려지고 전송 표시는 만료(90초)로 풀린다 | 종료 때 작업자를 기다림(개발 서버 재시작이 최대 60초 늦어짐) | 데몬 |
| W-13 | 시작부터 `SEND_LEASE_SECONDS` 안에 끝 이벤트가 없으면 `error` `LLM_UNAVAILABLE`로 스트림을 닫음 | 상한 없음 | 상한 둠 |
| W-14 | `/health`는 `llm_mode`만 더한다. 생각 깊이·대체 설정·모델은 넣지 않음 | 설정 요약을 더 넣음 | `llm_mode`만 |
| W-15 | 메시지 쪽 자동 캐시(최상위 `cache_control`)는 쓰지 않는다. 지시문·도구만 표시 | 켜서 같은 요청의 도구 왕복과 짧은 대화에서도 캐시 | 끔 (AC 범위, 로컬 확인 뒤 다음에) |
| W-16 | 실패 로그에 HTTP 상태, API 오류 종류, API 요청 id를 남긴다 | 예외 종류만(지금) | 남김 |
| W-17 | 공백뿐인 키·모델 값도 없음으로 본다 | 빈 문자열만 | 공백도 없음 |
| W-18 | 스트림 성공 응답은 200(동기는 201) | 201 | 200 |
| W-19 | 오늘 날짜 줄을 지시문 끝(캐시 표시 뒤 두 번째 블록)으로 옮긴다. 문구는 그대로 | 날짜를 지시문에 그대로 두고 하루 단위 캐시만 기대 | 옮김 |

## 15. 미결 사항과 결정 기록

| ID | 질문 | 기본값 |
| --- | --- | --- |
| SQ-1 | POL-46은 키가 있어야 실제 모델을 켠다. SDK는 키 환경 변수 없이 `ant auth login` 프로필 같은 기본 자격 증명으로도 돈다. 키 없이 프로필로 돌게 하나? | 아니오. POL-46대로 `ANTHROPIC_API_KEY`를 요구한다. 프로필 로그인이 필요해지면 기획 변경으로 POL-46을 고친다 |
| SQ-2 | 대체 설정에 모델 목록(배열 형식)도 받나? | 아니오. `default`만. 배열은 모델 이름을 설정에 적어야 하고 지원 모델이 아니면 400이다 |
| SQ-3 | 고정 앞부분(도구 7개 + 지시문)이 모델의 최소 캐시 길이보다 짧으면 표시가 있어도 캐시되지 않는다. 지시문을 늘리나? | 아니오. 지금 길이 그대로, 사람이 확인 스크립트로 본다. 안 맞으면 다음 스프린트에서 W-15(메시지 캐시)와 함께 다시 본다 |
| SQ-4 | 스트리밍 경로 이름 | `POST /v1/conversations/{id}/messages/stream` |
| SQ-5 | 하네스 평가 세트(`tests/harness_eval`)를 스트림 경로로도 돌리나? | 아니오. 같은 루프의 다른 전달 방식이라 11.2의 단위·인수 테스트로 덮는다 |
| SQ-6 | 다시 시도 간격 | 0.5초, 1.0초. `retry-after`가 더 길면 그 값. 마감을 넘으면 기다리지 않고 503 |
| SQ-7 | 도구 `eager_input_streaming`을 쓰나? | 아니오(4.3의 이유). 쓰게 되면 어댑터가 받은 입력을 스키마로 검증하고, 틀린 JSON은 오류 `tool_result`로 돌려준다 |
| SQ-8 | 연습 모드의 사용량을 0으로 저장하나 NULL로 두나? | 0 (POL-48 "연습 모드의 사용량은 0") |
| SQ-9 | SDK 버전 | `uv.lock`의 2.20.0에 4장의 기능(스트림 도우미, `output_config.effort`의 다섯 값, beta `fallbacks: "default"`와 `server-side-fallback-2026-07-01`, `refusal`, `stop_details`, `usage.iterations`)이 모두 있어 올리지 않는다. `pyproject.toml`의 하한 `anthropic>=0.40`은 이 기능이 없는 버전도 허용하므로 PR 1에서 `>=2.20`으로 올린다 |

**기획 메모 (G2에서 고름. Q-26 문장은 spec PR #35에서 기획서에 반영했다)**

- Q-26 "그 기능을 지원하지 않는 모델을 쓰면 비운다": SDK 설명상 `"default"`는 지원하지 않는 모델에서 400 없이 요청한 모델로만 돈다. 비우지 않아도 되므로 문장을 "지원하지 않는 모델에서는 효과가 없다"로 바꾸는 것을 제안한다. 동작에는 영향이 없다.
- POL-46과 SDK 기본 자격 증명의 차이는 SQ-1.

## 변경 이력

| 날짜 | 내용 |
| --- | --- |
| 2026-12-14 | 최초 작성 (KAN-46·KAN-50, 스프린트 5 모델 트랙). G2 묶음 검토 대기 |
| 2026-12-14 | G2 독립 검토 반영(사람이 G2를 위임): 작은 수정, 계획서 "G2 묶음 검토" 결과 표 참고 |
| 2026-12-15 | Review 정리(R-4·R-5, PR #39): 4.5 표의 "SDK 2.20.0은 `?beta=true`를 붙인다"를 실측(쿼리 없음, Dev·QA 확인)으로 바로잡고 1장의 "beta 경로"를 "beta 메서드"로, 4.5 경계 규칙에 "마지막 경계 앞의 `fallback` 블록도 남김, 빼는 것은 세 종류뿐"을 명시(QA 남은 위험, 문장 그대로의 해석). 동작 변경 없음 |
