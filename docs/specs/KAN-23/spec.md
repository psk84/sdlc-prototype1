작성: Spec Agent · 2026-12-13 · 작업: KAN-23 (에픽 KAN-21 하네스 엔지니어링 레이어) · 입력: docs/design/harness.md (G1 확정 2026-12-13, DH-1~DH-8 기본값), docs/planning/01-policy.md (POL-8 보완, POL-37~39), docs/specs/KAN-4·KAN-13/spec.md, docs/analysis/2026-12-13-report.md

이 문서는 하네스 첫 증분(H-11 루프 구조, H-1 도구 레지스트리·정책 판단, H-4 활동 기록, 마이그레이션 도구)의 기술 spec이다. 설계서가 정한 구조와 순서를 함수·테이블·API 수준으로 내린다. 기존 spec에 **더하거나 바꾸는 부분만** 적는다. 원본은 repo이고 Confluence·Notion에는 사본을 둔다. 규칙의 근거는 정책서 POL-n과 설계서 DH-n이다.

## 0. 이 spec을 만든 방법 (추적)

| 입력 | 이 spec에서 쓴 곳 |
| --- | --- |
| 설계서 2장 문제 P-1~P-7 | 각 문제를 고치는 절: P-1 → 4.2·4.3, P-2 → 4.5, P-3 → 4.5, P-4 → 5.1, P-5 → 5.3, P-6 → 5.1 결과 상한, P-7 → 3장 |
| 설계서 결정 DH-1~DH-8 (G1 기본값) | DH-1 → 10장 PR 2개, DH-2 → 5.2 등급표, DH-3 → 4.3 모아 두기, DH-4 → 4.5 대상 없음, DH-5 → 5.3 제목·90일, DH-6 → 3장, DH-7 → 5.1 50개, DH-8 → 4.2 409 |
| 정책서 POL-37~39, POL-8 보완 (이 spec 브랜치에서 정책서에 반영) | 5.2, 5.3, 4.2, 4.3 |
| 설계서 7장 테스트 항목 | 8장 테스트 매핑 `H-n` 줄 |
| 기획서 AC | 이 작업은 기획서 스토리가 아니라 구조 작업이다. 사용자에게 보이는 동작은 POL-39(409)뿐이고, 나머지는 기존 AC가 그대로 통과해야 한다(회귀). 그래서 수용 기준은 이 spec의 `H-n`이 정한다 |
| 기존 코드 | `chat_service.py`(한 UnitOfWork), `assistant_tools.py`(if/elif), `repositories.py`(`create_all`, `next_seq`), `container.py`, `FakeLlm`(각본·가상 시계) |
| 정해야 했는데 입력에 없던 것 | 11장 W-1~W-7, 12장 SQ-1~SQ-5 |

## 1. 결정 요약

| 항목 | 결정 | 이유 |
| --- | --- | --- |
| 마이그레이션 도구 | Alembic. 마이그레이션 파일은 `app/adapters/outbound/persistence/migrations/` | SQLAlchemy 2와 같은 계열. 앱 패키지 안에 두어 이미지에 함께 들어간다 |
| 적용 시점 | 앱 시작 시 `upgrade head` 자동(지금 `create_all` 자리) | 설계서 9장 1차 제안. 배포 단계 분리는 SQ-1 |
| 기존 DB | 테이블은 있고 `alembic_version`이 없으면 `0001`로 stamp 뒤 upgrade | 운영 PostgreSQL·로컬 `data/app.db`는 `create_all`로 만들어졌다 |
| 루프 구조 | 준비(짧은 트랜잭션) → 루프(트랜잭션 없음) → 적용(짧은 쓰기 트랜잭션) | DH-3, P-1 |
| 도구 효과 | `StagedTodos`가 `TodoRepository`를 구현해 변경을 모아 둔다. `TodoService`는 그대로 쓴다 | 서비스 코드를 두 벌 만들지 않는다 |
| 동시 전송 | DB의 사용자별 전송 표시(`send_leases`), 만료 60초 | DH-8, POL-39. 여러 파드에서도 동작 |
| 도구 정의 | `ToolDefinition`(이름·설명·스키마·등급·결과 상한·실행기) + `ToolRegistry` | DH-2, POL-37, P-4 |
| 활동 기록 | `activity_records` 테이블. 실행 전 메모리에 "시도", 적용 트랜잭션에서 저장 | DH-5, POL-38 |
| 새 HTTP 에러 | `SEND_IN_PROGRESS` 409 | POL-39 |

## 2. 패키지 구조

```
app/
  domain/errors.py                          # SendInProgressError 추가
  application/
    chat_service.py                         # 오케스트레이터: prepare → loop → apply
    harness/ (새 패키지)
      __init__.py
      loop.py                               # HarnessLoop: LLM ↔ 도구, 마감·왕복 제한 (PR 1)
      staging.py                            # StagedTodos, StagedUnitOfWork, 변경 묶음 (PR 1)
      registry.py                           # Risk, Decision, ToolDefinition, ToolRegistry (PR 2)
      policy.py                             # PolicyGate (PR 2)
      activity.py                           # ActivityRecorder, ActivityRecord (PR 2)
    tools/ (새 패키지, PR 2)
      todo_tools.py                         # 할 일 도구 정의 5개 (지금 assistant_tools.py 내용)
    assistant_tools.py                      # PR 2에서 지움 (todo_to_dict는 tools/todo_tools.py로)
    ports.py                                # SendLeaseRepository, ActivityRepository, UnitOfWork 필드
    system_prompt.py                        # truncated 안내 한 줄 (PR 2)
  adapters/outbound/persistence/
    orm.py                                  # SendLeaseRow (PR 1), ActivityRecordRow (PR 2)
    repositories.py                         # SqlSendLeaseRepository, SqlActivityRepository, SQLite 설정
    migrate.py (새)                          # run_migrations(engine)
    migrations/ (새)                         # env.py, script.py.mako, versions/
      versions/0001_initial.py              # 지금 테이블 3개
      versions/0002_send_leases.py          # PR 1
      versions/0003_activity_records.py     # PR 2
  adapters/inbound/web/static/messages.js   # SEND_IN_PROGRESS 문구 (PR 1)
  container.py                              # create_schema → run_migrations, 레지스트리 조립
  config.py                                 # send_lease_seconds, activity_retention_days
docs/planning/01-policy.md                  # 8장 SEND_IN_PROGRESS 행 (PR 1, 코드와 함께)
```

- 의존 방향: `application/harness`와 `application/tools`는 `domain`과 `application/ports`만 import한다(`tests/unit/test_architecture.py` 대상에 그대로 들어감). Alembic은 어댑터 안에서만 쓴다.
- `pyproject.toml` 의존성에 `alembic>=1.13` 추가, `uv.lock` 갱신.

## 3. 마이그레이션 (PR 1, DH-6, P-7)

- `migrate.run_migrations(engine)`: Alembic `Config`를 코드로 만들고(`script_location` = 패키지 경로), `engine.begin()`으로 연결을 열어 `config.attributes["connection"]`에 넣은 뒤 `command.upgrade(config, "head")`. `alembic.ini` 파일은 두지 않는다. 메모리 SQLite(`StaticPool`)에서도 같은 연결을 써서 동작한다.
- stamp 규칙: 연결에서 `inspect`로 `todos` 테이블이 있고 `alembic_version` 테이블이 없으면 `command.stamp(config, "0001_initial")` 뒤 upgrade.
- `0001_initial`: 지금 `orm.py`의 테이블 3개와 인덱스 3개(`ix_conversations_user_last`, `ux_messages_conversation_seq`(unique), `ix_messages_user_role_created`, `ix_todos_user_status_created`)를 그대로 만든다. 칼럼 타입은 `orm.py`와 같다.
- `create_schema()`는 지운다. 테스트 픽스처·`container.py`는 `run_migrations()`를 쓴다.
- 검사 테스트: (1) 빈 DB에 upgrade 뒤 `Base.metadata`와 실제 스키마 비교(`alembic.autogenerate.compare_metadata` 결과가 빈 목록) (2) `create_all`로 만든 DB에 run → stamp 뒤 최신 (3) downgrade base → upgrade head 왕복(SQLite).
- 실행 명령(개발자용): `uv run python -m app.adapters.outbound.persistence.migrate` = 현재 설정의 DB에 upgrade head. 새 마이그레이션 파일은 손으로 쓴다(autogenerate는 참고만).
- revision id는 파일 이름과 같은 문자열(`0001_initial` 등)로 한다. KAN-28 PR 2의 `0004_todo_repeat_rule`이 이 체인 뒤에 붙는다.

## 4. H-11 루프 구조 (PR 1)

### 4.1 포트와 에러

```python
# domain/errors.py
class SendInProgressError(DomainError):
    code = "SEND_IN_PROGRESS"; http_status = 409
    default_message = "앞 메시지에 답하는 중이에요. 답이 온 뒤 다시 보내 주세요."

# application/ports.py
class SendLeaseRepository(Protocol):
    def acquire(self, user_id: str, lease_id: str, now: datetime, expires_at: datetime) -> bool: ...
    def release(self, user_id: str, lease_id: str) -> None: ...

class UnitOfWork(Protocol):          # 필드 추가
    send_leases: SendLeaseRepository

class UnitOfWorkFactory(Protocol):
    def __call__(self, write: bool = False) -> UnitOfWork: ...   # write=True: SQLite에서 BEGIN IMMEDIATE
```

### 4.2 ① 준비 (`ChatService._prepare`)

한 UnitOfWork(`write=True`), 순서대로:

1. 대화 소유 확인 → 없으면 `CONVERSATION_NOT_FOUND`(404).
2. 하루 한도: `count_user_messages >= daily_limit` → `DAILY_LIMIT_EXCEEDED`(429).
3. 전송 표시: `lease_id = new_id()`, `send_leases.acquire(user_id, lease_id, now, now + send_lease_seconds)`. False → `SEND_IN_PROGRESS`(409).
4. 최근 메시지 19개 읽기, `today = kst_today(now)`.
5. commit. 이 트랜잭션은 LLM을 부르기 전에 닫힌다.

- HTTP 순서: 401 → 400(본문) → 404 → 429 → 409. 409·429·404는 LLM을 부르지 않고, 사용자 메시지를 저장하지 않으며, 사용량을 세지 않는다(POL-39, POL-8).
- `acquire` 구현(`SqlSendLeaseRepository`): 행 `SELECT ... WHERE user_id`. 없으면 `INSERT`(PK 충돌 `IntegrityError`면 False). 있고 `expires_at <= now`면 `UPDATE send_leases SET lease_id=:new, expires_at=:exp WHERE user_id=:u AND lease_id=:old`의 영향 행 수가 1일 때만 True. 있고 만료 전이면 False. `IntegrityError`는 세이브포인트(`session.begin_nested()`) 안에서 잡아 바깥 트랜잭션을 살린다.
- `send_lease_seconds` 기본 60(설정). 시작할 때 `send_lease_seconds <= llm_timeout_seconds`면 설정 오류로 앱이 뜨지 않는다(만료가 마감보다 짧으면 표시가 의미 없다).

### 4.3 ② 루프 (`HarnessLoop.run`)

```python
class HarnessLoop:
    def __init__(self, llm: LlmPort, executor: ToolExecutor, timeout_s: float,
                 max_rounds: int = 5, monotonic=time.monotonic): ...
    def run(self, system: str, messages: list[LlmMessage], ctx: ToolContext) -> LoopResult
        # LoopResult(reply: str, rounds: int)
```

- 마감(30초)·왕복 제한(5번)·빈 답변 처리는 지금 `_run_llm`과 같다(옮기기만).
- 트랜잭션을 열지 않는다. 도구는 `ctx.uow`(= `StagedUnitOfWork`)로 실행한다.
- PR 1의 `ToolExecutor`는 지금 `AssistantTools.execute(uow, user_id, call)`를 감싼 것이다. PR 2에서 레지스트리 실행기로 바뀐다(5.4).

**StagedTodos** (`harness/staging.py`, `TodoRepository` 구현)

| 메서드 | 동작 |
| --- | --- |
| `get(todo_id, user_id)` | 이번 요청에서 추가·바꾼 것이면 그 값, 지운 것이면 None. 아니면 짧은 읽기 세션(`uow_factory()`)으로 DB에서 읽고, 읽은 값을 "기준값"으로 기억해 돌려준다(복사본) |
| `list(user_id, status)` | 짧은 읽기 세션으로 DB 목록 → 바꾼 것은 바꾼 값으로, 지운 것은 빼고, 추가한 것을 더한 뒤, `status`로 거르고 `created_at, id` 순으로 정렬 |
| `add(todo)` | 변경 묶음에 `AddOp(todo)` |
| `save(todo)` | 추가한 할 일이면 그 `AddOp`의 값을 바꾼다. 아니면 기준값과 비교해 바뀐 필드만 `UpdateOp(todo_id, fields)`. 같은 할 일의 `UpdateOp`가 이미 있으면 필드를 합친다 |
| `delete(todo_id, user_id)` | 추가한 할 일이면 그 `AddOp`를 지우고 True. 이미 지웠으면 False. DB에 있으면 `DeleteOp(todo_id)`, True. 없으면 False |

- 필드 단위 변경: `UpdateOp.fields`는 `title`, `due_date`, `status`, `completed_at`(KAN-28 뒤 `repeat`) 중 바뀐 것만. 적용할 때 그 필드만 쓰므로, 루프 중에 화면에서 다른 필드를 고쳐도 덮어쓰지 않는다.
- 변경은 **도구 호출 단위 묶음**(`OpGroup(call_id, ops)`)으로 쌓는다. `StagedUnitOfWork.begin_group(call_id)` / `end_group()`을 실행기가 도구 하나 앞뒤로 부른다.
- `StagedUnitOfWork`는 `todos = StagedTodos`만 가진다. `conversations`, `messages`, `send_leases`에 접근하면 `RuntimeError`(도구가 쓰면 안 됨). `commit()`·`rollback()`은 아무것도 하지 않는다.

### 4.4 ③ 적용 (`ChatService._apply`)

한 UnitOfWork(`write=True`), 순서대로:

1. 하루 한도 다시 세기 → 넘었으면 `DAILY_LIMIT_EXCEEDED`(429), 아무것도 저장하지 않음(P-2).
2. 변경 묶음을 쌓인 순서대로 적용(4.5).
3. `seq = next_seq(conversation_id)`, 사용자·비서 메시지 저장(`created_at`: 사용자 = 준비 시각, 비서 = 적용 시각), 대화 시각 갱신.
4. (PR 2) 활동 기록 확정·저장(5.3).
5. `send_leases.release(user_id, lease_id)` (`DELETE WHERE user_id AND lease_id`).
6. commit.

- 3에서 유일 인덱스 위반(`IntegrityError`)이면 전체를 rollback하고 ③을 **한 번** 처음부터 다시 한다. 두 번째도 실패하면 500(로그 `error_code=INTERNAL_ERROR`). 같은 사용자 전송은 전송 표시로 직렬화되므로 정상 흐름에서는 생기지 않는다(P-3 안전장치).
- 실패 처리: ②·③에서 예외가 나면(503, 429, 500) 변경 묶음은 버리고, 별도 짧은 트랜잭션으로 `release` 한다. (PR 2) 이때 활동 기록은 "취소됨"으로 같은 짧은 트랜잭션에 저장한다.
- `release` 자체가 실패해도 원래 예외를 그대로 올린다(표시는 60초 뒤 만료).

### 4.5 변경 적용과 대상 없음 (DH-4)

| 변경 | 적용 | 대상 없음 |
| --- | --- | --- |
| `AddOp` | `todos.add(todo)` | 해당 없음 |
| `UpdateOp` | `todos.get` → 있으면 `fields`만 바꾸고 `save` | `get`이 None |
| `DeleteOp` | `todos.delete` | 결과 False |

- 묶음(도구 호출 하나) 안의 변경 중 하나라도 대상 없음이면 **그 묶음 전체를 건너뛴다**(예: KAN-28의 반복 회차 완료가 건너뛰어지면 다음 회차 추가도 건너뜀). 다른 묶음은 적용한다.
- 건너뛴 묶음은 (PR 2) 활동 기록 상태 `TARGET_MISSING`. 비서 답변은 이미 만들어졌으므로 바꾸지 않는다(DH-4).
- 대상 없음 판단은 적용 트랜잭션 안의 읽기 기준이다.

### 4.6 SQLite 설정 (보조)

- 파일 DB(`sqlite:///...`)는 연결마다 `PRAGMA journal_mode=WAL`, `PRAGMA busy_timeout=5000`(SQLAlchemy `connect` 이벤트). 메모리 DB는 WAL을 켜지 않는다.
- `write=True` UnitOfWork는 SQLite에서 `BEGIN IMMEDIATE`로 시작한다(드라이버 `isolation_level=None` + `begin` 이벤트에서 직접 BEGIN). PostgreSQL은 기본(READ COMMITTED) 그대로, `write` 값은 무시.
- 기존 라우터의 `PATCH`·`DELETE`·대화 생성은 `write=True`로 바꾼다. 조회는 기본값.

### 4.7 화면 (PR 1)

- `messages.js`에 `SEND_IN_PROGRESS: "앞 메시지에 답하는 중이에요. 답이 온 뒤 다시 보내 주세요."`.
- 정책서 8장 표에 행 추가: `SEND_IN_PROGRESS` | 409 | 같은 사용자가 답을 기다리는 중에 또 보냄 (POL-39) | 위 문구. `tests/api/test_web_static.py`의 코드 집합에 추가(같은 PR, planner I-10).
- 화면 동작은 기존 오류 처리 그대로(입력값 유지, `#notice`에 문구). 화면은 이미 답을 기다리는 동안 보내기를 막으므로(KAN-10 AC6-4) 탭 두 개에서만 보인다.

## 5. H-1 레지스트리와 H-4 활동 기록 (PR 2)

### 5.1 도구 정의와 레지스트리

```python
class Risk(StrEnum):      READ = "READ"; WRITE = "WRITE"; IRREVERSIBLE = "IRREVERSIBLE"
class Decision(StrEnum):  ALLOW = "ALLOW"; DENY = "DENY"; ASK = "ASK"

@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str
    input_schema: dict[str, Any]
    risk: Risk
    run: Callable[[ToolContext, dict[str, Any]], dict[str, Any]]   # 입력 오류는 {"error": 코드, "message": 문장}
    result_cap: int | None = None          # 목록 결과의 "items" 최대 개수
    target_of: Callable[[dict, dict], str | None] | None = None    # (args, result) → 대상 할 일 id

@dataclass
class ToolContext:
    user_id: str
    conversation_id: str
    uow: UnitOfWork                         # StagedUnitOfWork
    today: date

class ToolRegistry:
    def __init__(self, definitions: Iterable[ToolDefinition]) -> None   # 이름 중복이면 ValueError
    def get(self, name: str) -> ToolDefinition | None
    def specs(self) -> list[ToolSpec]       # LLM에 넘길 목록, 등록 순서
```

- 결과 상한(DH-7): `result_cap`이 있고 결과에 `items` 목록이 있으면 `len(items) > cap`일 때 앞 `cap`개만 남기고 `truncated: true`, `total: 전체 개수`. 넘지 않으면 `truncated: false`, `total: 개수`. 상한은 레지스트리 실행기가 붙인다(도구 코드는 전체를 돌려준다).
- `list_todos`의 `result_cap = 50`(설정 `tool_result_cap`, 기본 50). KAN-28의 `list_upcoming`도 50.

### 5.2 정책 판단 (POL-37, DH-2)

```python
class PolicyGate:
    def decide(self, definition: ToolDefinition | None, ctx: ToolContext) -> Decision
```

| 도구 | 등급 | 판단 |
| --- | --- | --- |
| `list_todos` | READ | ALLOW |
| `add_todo` | WRITE | ALLOW |
| `complete_todo` | WRITE | ALLOW |
| `update_todo` | WRITE | ALLOW |
| `delete_todo` | IRREVERSIBLE | ALLOW |
| 등록 안 된 이름 | - | DENY |

- 판단표는 `policy.py`의 상수 `DECISIONS: dict[str, Decision]`. 등록됐지만 표에 없는 도구는 DENY(새 도구는 표에 넣어야 쓸 수 있다). KAN-28 도구(`get_briefing`, `list_upcoming`: READ·ALLOW)는 KAN-28 PR이 표에 더한다.
- DENY 결과: 등록 안 된 이름이면 지금처럼 `{"error": "UNKNOWN_TOOL", "message": "알 수 없는 도구예요."}`(기존 테스트·LLM 동작 유지, SQ-3). 등록됐지만 DENY면 `{"error": "TOOL_DENIED", "message": "이 도구는 쓸 수 없어요."}`.
- ASK는 1차에 쓰지 않는다. `decide`가 ASK를 돌려주면(미래) 실행하지 않고 `{"error": "TOOL_NEEDS_APPROVAL", ...}`로 처리하는 자리만 두고, 테스트는 판단표를 바꾼 가짜 게이트로 한 번 확인한다.

### 5.3 활동 기록 (POL-38, DH-5)

**테이블 `activity_records`** (`0003_activity_records`)

| 칼럼 | 타입 | 뜻 |
| --- | --- | --- |
| `id` | VARCHAR(36) PK | |
| `user_id` | VARCHAR(64) NOT NULL | |
| `conversation_id` | VARCHAR(36) NOT NULL | (FK 없음: 대화가 지워지는 기능이 생겨도 기록은 남는다) |
| `request_id` | VARCHAR(36) NOT NULL | 메시지 전송 한 번(= 전송 표시 `lease_id`) |
| `seq` | INTEGER NOT NULL | 요청 안의 도구 호출 순서(1부터) |
| `tool_name` | VARCHAR(64) NOT NULL | |
| `risk` | VARCHAR(16) NULL | 등록 안 된 도구면 NULL |
| `decision` | VARCHAR(8) NOT NULL | ALLOW / DENY / ASK |
| `target_todo_id` | VARCHAR(36) NULL | |
| `target_title` | VARCHAR(200) NULL | 실행 결과의 할 일 제목(지운 할 일은 지우기 전 제목) |
| `result_code` | VARCHAR(32) NOT NULL | `OK` 또는 도구 결과의 `error` 코드 |
| `state` | VARCHAR(16) NOT NULL | `APPLIED` / `CANCELLED` / `TARGET_MISSING` / `NOT_APPLICABLE` |
| `attempted_at` | UtcDateTime NOT NULL | 실행 전 시각 |
| `finalized_at` | UtcDateTime NOT NULL | 확정 시각 |

인덱스: `ix_activity_user_attempted (user_id, attempted_at)`.

**흐름**

1. 정책 판단 직후, 실행 전에 메모리 기록 `ActivityRecord(state=ATTEMPTED, attempted_at=now)`를 만든다(실행기가 예외로 끝나도 기록이 남는다).
2. 실행 뒤 `result_code`, `target_todo_id`, `target_title`을 채운다. 입력 오류·DENY는 그 코드.
3. ③ 적용 성공: 쓰기 도구이고 `OK`인 기록은 `APPLIED`(묶음을 건너뛰었으면 `TARGET_MISSING`), 읽기 도구·오류·DENY는 `NOT_APPLICABLE`. 적용 트랜잭션에서 저장.
4. 실패(503 등): 모든 기록을 `CANCELLED`(읽기·오류도 같음)로 별도 짧은 트랜잭션에 저장.
5. 보관(DH-5): 저장할 때 같은 트랜잭션에서 `DELETE FROM activity_records WHERE user_id=:u AND attempted_at < now - activity_retention_days`(기본 90).

- 서버 로그에는 쓰지 않는다(POL-17 그대로). 조회 API·화면은 다음 증분(설계서 6장 "다음 1").
- 포트: `ActivityRepository.add_many(records)`, `delete_older_than(user_id, cutoff)`. `UnitOfWork.activities` 필드.

### 5.4 실행기와 ChatService 조립

```python
class RegistryExecutor:                       # harness/registry.py
    def __init__(self, registry, gate, recorder, clock, cap_default): ...
    def execute(self, call: ToolCall, ctx: ToolContext) -> str   # JSON 문자열 (LLM에 넘김)
```

순서: 레지스트리 조회 → 판단 → 기록(시도) → `ctx.uow.begin_group(call.id)` → `run` → `end_group` → 상한 → 기록(결과) → JSON. `run`이 `TodoValidationError`·`TodoNotFoundError` 밖의 예외를 내면 그대로 올린다(요청 실패, 기존과 같음).

- `container.py`가 `ToolRegistry(todo_tools.definitions(todo_service))`, `PolicyGate()`, `ActivityRecorder`를 만들어 `ChatService`에 넣는다. `TOOL_SPECS` 상수는 `registry.specs()`로 바뀐다.
- 시스템 프롬프트에 한 줄: "- 도구 결과에 truncated가 true면 일부만 보인다고 알리고, 범위를 좁혀 달라고 해."

## 6. 환경 변수

| 이름 | 기본값 | 뜻 |
| --- | --- | --- |
| `SEND_LEASE_SECONDS` | 60 | 전송 표시 만료. `LLM_TIMEOUT_SECONDS`보다 커야 함(아니면 시작 실패) |
| `TOOL_RESULT_CAP` | 50 | 목록 도구 결과 상한(DH-7) |
| `ACTIVITY_RETENTION_DAYS` | 90 | 활동 기록 보관(DH-5) |

비밀값과 모델 이름은 그대로 기본값이 없다.

## 7. 로그 (POL-17)

- 요청 로그 필드는 그대로. 409는 `error_code=SEND_IN_PROGRESS`.
- 새 로그 한 줄(경고): ③ 재시도가 일어나면 `logger.warning("apply retry reason=seq_conflict")`, 대상 없음으로 묶음을 건너뛰면 `logger.info("tool group skipped reason=target_missing tool=%s")`. 할 일 id·제목은 남기지 않는다.

## 8. 테스트 매핑 (`H-n`)

실행 위치: 모두 로컬·CI(`unit`, `api`, `acceptance`). 동시성 테스트는 스레드 2개와 `FakeLlm`의 막는 각본(새 `FakeStep.wait: threading.Event`)으로 한다. 가상 시계로 끝나지 않는 실제 대기는 쓰지 않는다.

| ID | 준비 → 실행 → 기대 | 위치 |
| --- | --- | --- |
| H-1 (P-1) | 파일 SQLite(임시 경로). 사용자 A 메시지: FakeLlm 각본 `add_todo` → (Event 대기) → 텍스트. A가 대기 중일 때 사용자 B가 `PATCH /v1/todos/{B의 할 일}` → 1초 안에 200. Event 놓기 → A 201, A의 할 일 1개 | acceptance |
| H-2 (POL-39) | 같은 사용자 두 요청(첫 요청은 Event로 LLM에서 대기) → 두 번째 409 `SEND_IN_PROGRESS`, FakeLlm 호출 수 1, 두 번째 메시지는 저장 안 됨, 사용량 1 | acceptance |
| H-3 | 다른 사용자 두 요청 동시 → 둘 다 201 | acceptance |
| H-4 | 전송 표시 만료: 표시 행을 만료 시각 지난 값으로 넣어 둠 → 새 요청 201 | api |
| H-5 (POL-8, AC5-3) | 도구 `add_todo` 뒤 LLM 오류 → 503, 할 일 0개, 메시지 0개, 전송 표시 없음 / (PR 2) 활동 기록 1건 `CANCELLED` | acceptance |
| H-6 (DH-4) | 각본: `update_todo{X}` → (Event 대기, 그 사이 `DELETE /v1/todos/X`) → `add_todo{Y}` → 텍스트 → 201, Y는 생김, X 없음 / (PR 2) X 기록 `TARGET_MISSING` | acceptance |
| H-7 (필드 단위) | 각본: `update_todo{X, due_date}` 대기 중 화면이 `PATCH {title}` → 적용 뒤 제목은 화면 값, 기한은 비서 값 | acceptance |
| H-8 (P-2) | 한도 99개인 사용자, 준비 통과 뒤 LLM 대기 중 같은 사용자 메시지 1개를 직접 DB에 넣음 → 적용에서 429, 아무것도 저장 안 됨 | unit |
| H-9 (P-3) | `next_seq`가 첫 호출에 이미 쓰인 값을 주는 가짜 저장소 → 재시도 1번 뒤 201 | unit |
| H-10 | 같은 메시지 안 "추가하고 목록": 각본 `add_todo` → `list_todos` → 도구 결과 목록에 새 할 일 있음(DB엔 아직 없음) | unit |
| H-11 | StagedTodos 단위: add→save→delete 상쇄, update 필드 합치기, list 정렬·거르기 | unit |
| H-12 (마이그레이션) | 3장 검사 테스트 3개 | unit |
| H-13 (POL-37) | 등록 안 된 도구 → `UNKNOWN_TOOL`, 기록 `DENY`. 판단표에서 뺀 등록 도구 → `TOOL_DENIED`, 실행기 호출 없음 | unit |
| H-14 (DH-7) | 할 일 51개 → `list_todos` 결과 50개, `truncated: true`, `total: 51` / 50개 → `truncated: false` | unit |
| H-15 (POL-38) | 성공 요청의 기록: 도구별 `risk`, `decision`, `target_title`, `state` 값 / 지운 할 일의 기록에 지우기 전 제목 | acceptance |
| H-16 (DH-5) | 91일 전 기록이 있는 사용자가 메시지 → 그 기록 지워짐, 다른 사용자 기록은 남음 | api |
| H-17 (화면 문구) | `test_screen_texts_match_policy_table`에 `SEND_IN_PROGRESS` 포함 | api |
| 회귀 | 기존 테스트 전부(240개 + 화면 45개) 통과. 기존 `AC5-3` 롤백 테스트는 그대로 둔다 | 전체 |

## 9. 비기능

- p95 200ms(가짜 LLM, LLM 시간 제외, 기획서 5장): KAN-24가 PR 1 전에 기준값을 재고, PR 1 뒤 같은 방법으로 다시 재서 `docs/perf/`에 남긴다(설계서 7장). 준비·적용 두 트랜잭션으로 늘어난 시간이 기준 안이어야 한다.
- 커버리지 85% 이상(CI) 유지.

## 10. Dev 작업 순서와 PR 분할 계획

| PR | 담는 것 | 먼저 merge되어야 할 것 | 예상 변경(테스트 제외) |
| --- | --- | --- | --- |
| PR 1 `agent/dev-KAN-23-1` | 3장 마이그레이션(0001, 0002), 4장 전부(준비·루프·적용, StagedTodos, 전송 표시, 재시도, SQLite 설정), 4.7 화면 문구·정책서 8장 | KAN-24 (전후 비교 기준값) | 약 450줄 |
| PR 2 `agent/dev-KAN-23-2` | 5장 전부(레지스트리, 정책 판단, 결과 상한, 활동 기록, 0003), `assistant_tools.py` → `tools/todo_tools.py` | PR 1, (있으면) KAN-28 PR 1 | 약 350줄 |

- PR 1은 중간 PR(D-4), PR 2가 마지막 PR(G5).
- 커밋 단위: (PR 1) Alembic·0001·run_migrations → 전송 표시 포트·0002 → StagedTodos → HarnessLoop 옮기기 → ChatService 세 단계 → SQLite 설정 → 화면 문구·정책서 / (PR 2) 레지스트리·도구 이전(동작 같음) → 정책 판단 → 결과 상한 → 활동 기록·0003 → 보관.
- 두 PR 모두 프로젝트 기준(약 1,000줄)보다 작다.

## 11. AC보다 넓은 동작 (G2에서 고름)

| # | 동작 | 입력에 없던 이유 | 기본 제안 |
| --- | --- | --- | --- |
| W-1 | HTTP 판단 순서 404 → 429 → 409 (한도가 먼저) | 설계서는 "준비에서 확인"만 | spec대로 |
| W-2 | 전송 표시 만료 60초, 설정으로 바꿀 수 있고 LLM 마감보다 작으면 시작 실패 | 설계서 "기본 60초" | spec대로 |
| W-3 | 적용에서 seq 충돌이면 한 번만 다시 하고, 또 실패하면 500 | 설계서 "한 번 다시 계산" | spec대로 |
| W-4 | 도구 호출 하나의 변경 중 하나라도 대상 없음이면 그 호출 전체를 건너뜀 | DH-4는 "그 변경만" | spec대로. 반복 회차 완료처럼 변경이 둘인 도구에서 반쪽만 적용되는 것을 막는다 |
| W-5 | 활동 기록에 읽기 도구·입력 오류도 남긴다(`NOT_APPLICABLE`) | POL-38 "도구를 실행하기 전에" | spec대로 |
| W-6 | 등록 안 된 도구는 기존 코드 `UNKNOWN_TOOL` 유지, `TOOL_DENIED`는 등록됐지만 막힌 도구 | 설계서는 둘을 같은 자리로 봄 | spec대로(SQ-3) |
| W-7 | 활동 기록 대화 FK 없음 | 설계서에 없음 | spec대로 |

## 12. 미결 사항과 결정 기록

| ID | 질문 | 기본값 (G2 결정 2026-12-13: 모두 기본값) |
| --- | --- | --- |
| SQ-1 | 운영 마이그레이션을 앱 시작 시 자동으로 하나, 배포 단계(Job)로 따로 하나? | 1차는 앱 시작 시 자동. 파드 여러 개가 동시에 시작하면 PostgreSQL에서 `pg_advisory_lock`으로 한 번만 실행되게 `run_migrations`가 잠금을 잡는다. 배포 Job 분리는 infra 쪽과 함께 다음 증분 |
| SQ-2 | `create_schema()`를 남겨 테스트 속도용으로 쓰나? | 지운다. 모든 경로가 마이그레이션을 거쳐야 스키마 차이를 잡는다(메모리 SQLite에서 수십 ms) |
| SQ-3 | 등록 안 된 도구 코드를 `TOOL_DENIED`로 바꾸나? | 바꾸지 않는다(`UNKNOWN_TOOL` 유지) |
| SQ-4 | 활동 기록 조회 API를 이번에 함께 만드나? | 아니오. 설계서 6장 "다음 1" |
| SQ-5 | 전송 표시를 대화 단위가 아니라 사용자 단위로 하나? | 사용자 단위(POL-39 문장, 하루 한도도 사용자 단위) |

## 변경 이력

| 날짜 | 내용 |
| --- | --- |
| 2026-12-13 | 최초 작성 (Spec Agent). 정책서 4-1장 POL-37~39·POL-8 보완을 같은 브랜치에서 반영 |
| 2026-12-13 | G2 승인(사람, "제안대로"): AC보다 넓은 동작·미결 사항의 W·SQ 모두 기본값 |
