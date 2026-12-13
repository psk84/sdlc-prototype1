작성: Spec Agent · 2026-12-13 · 에픽: KAN-28 (스토리 S10 KAN-29, S11 KAN-30, S12 KAN-31, S13 KAN-32) · 입력: docs/planning/01-policy.md, docs/planning/01-requirements.md (G1 확정 2026-12-13, Q-8~Q-14 기본값), docs/design/harness.md (G1 확정, DH-1~DH-8), docs/specs/KAN-4·KAN-10·KAN-13/spec.md, docs/specs/KAN-23/spec.md

이 문서는 오늘 브리핑(F8), 다가오는 일(F9), 반복 할 일(F10)의 기술 spec이다. 기존 spec(KAN-4 API, KAN-10 화면, KAN-13 수정·삭제)에 **더하는 부분만** 적는다. 적지 않은 것은 기존 spec을 따른다. 하네스 트랙(KAN-23)이 바꾸는 메시지 전송 구조(준비 → 루프 → 적용, 도구 레지스트리) 위에 올린다. 원본은 repo이고 Confluence·Notion에는 사본을 둔다. 규칙의 근거는 정책서 POL-n이다.

## 0. 이 spec을 만든 방법 (추적)

| 입력 | 이 spec에서 쓴 곳 |
| --- | --- |
| 기획서 S10~S13의 수용 기준 22개 | 10장 AC → 테스트 매핑에 한 줄씩. 빠진 AC 없음 |
| 정책서 POL-29~36 | 3장 도메인 규칙 표의 "근거" 칸. 규칙마다 POL 하나 이상 |
| G1 미결 답 Q-8~Q-14 | Q-8 → 11장 PR 분할(F10을 마지막 서버 PR로), Q-9 → 3.1 기간 7일, Q-10 → 3.2 규칙 두 가지, Q-11 → 3.2 "지금 회차에 적용", Q-12 → 6장 화면 표시만, Q-13 → 3.1 제목 10개, Q-14 → 6.1 요약 항상 |
| 하네스 설계 DH-3·DH-4·DH-7 | 4.4 도구는 모아 둔 변경(StagedTodos) 위에서 실행, 4.5 대상 없음 처리, 4.3 결과 상한 50개 |
| 하네스 설계 DH-6 | 7장 칼럼 추가는 마이그레이션으로 |
| 기존 코드 | `todo_service.py`(검증 순서·`UNSET`), `assistant_tools.py`(도구 결과 형식), `time_utils.kst_today`, `app.js`(탭·`#todo-notice`) |
| 기획서에 없는데 정해야 했던 것 | 12장 AC보다 넓은 동작 W-1~W-9, 13장 SQ-1~SQ-4 |

## 1. 결정 요약

| 항목 | 결정 | 이유 |
| --- | --- | --- |
| 스택 | 그대로 (Python 3.12, FastAPI, SQLAlchemy 2, SQLite·PostgreSQL, 바닐라 JS 화면) | 기존 구조에 기능만 더한다 |
| "오늘" | `kst_today(clock.now())`. 도구·API 모두 요청을 처리하는 순간의 시계로 계산 | POL-29, 기존 `time_utils` |
| 브리핑·다가오는 일 계산 | 애플리케이션 계층(`BriefingService`)에서 `OPEN` 할 일 목록을 읽어 계산. 새 SQL 쿼리 없음 | 사용자당 할 일 수가 작고(상한 없음, 측정은 KAN-24), 모아 둔 변경(StagedTodos) 위에서 같은 코드로 돌아야 한다 |
| 반복 저장 | `todos.repeat_rule` 칼럼 하나(문자열). 회차끼리 묶는 id 칼럼 없음 | POL-34: `OPEN` 회차는 언제나 하나이고 다음 회차는 완료할 때만 생긴다. 묶음 id가 필요한 기능(반복 전체 보기)은 범위 밖 |
| 다음 회차 생성 | 완료 처리(`TodoService.complete`)가 같은 트랜잭션에서 새 할 일을 추가 | POL-34. 예약 작업 불필요(하네스 설계 H-9) |
| 스키마 변경 | 마이그레이션 `0004_todo_repeat_rule` (KAN-23 PR 1이 들인 도구) | DH-6 |
| 새 HTTP 에러 코드 | 없음. 틀린 반복 규칙·기한은 `INVALID_REQUEST`(400) | 정책서 8장, 기획서 "새 에러 코드 없음" |

## 2. 바뀌는 파일

```
app/
  domain/models.py                      # Repeat, RepeatKind, Weekday; Todo.repeat
  domain/repeat.py (새)                  # 규칙 검사, 맞는 날 계산 (순수 함수)
  application/
    briefing_service.py (새)             # briefing(), upcoming()
    todo_service.py                     # add/update에 repeat, complete가 다음 회차 추가
    tools/todo_tools.py                 # (KAN-23 PR 2 뒤 위치) get_briefing, list_upcoming, repeat 인자
    system_prompt.py                    # 브리핑·반복 규칙 문장 (POL-31)
  adapters/
    outbound/persistence/orm.py         # TodoRow.repeat_rule
    outbound/persistence/repositories.py# repeat_rule 읽기·쓰기
    outbound/persistence/migrations/versions/0004_todo_repeat_rule.py (새)
    inbound/http/schemas.py             # RepeatOut, TodoOut.repeat, BriefingOut, UpcomingOut
    inbound/http/routers.py             # GET /v1/todos/briefing, GET /v1/todos/upcoming
    inbound/web/static/
      index.html                        # #todo-summary, "다가오는 일" 탭
      api.js                            # getBriefing, listUpcoming
      app.js                            # 요약·다가오는 일 보기·반복 표시
      styles.css
```

도구 파일 위치는 KAN-23 PR 2의 레지스트리 구조를 따른다. KAN-28 PR 1이 KAN-23 PR 2보다 먼저 merge되면 `assistant_tools.py`에 더하고, KAN-23 PR 2가 레지스트리로 옮긴다(11장 순서). 의존 방향 규칙(`tests/unit/test_architecture.py`)은 그대로 지킨다. `domain/repeat.py`는 표준 라이브러리만 쓴다.

## 3. 도메인 규칙

### 3.1 오늘 브리핑과 다가오는 일 (S10, S11)

| 규칙 | 값 | 근거 |
| --- | --- | --- |
| 대상 | 요청한 사용자의 `OPEN` 할 일만. `DONE`은 어디에도 넣지 않는다 | POL-30, POL-32, POL-13 |
| 오늘 | `today = kst_today(now)` | POL-29 |
| 기한 지남 (`overdue`) | `due_date < today` | POL-29, POL-30 |
| 오늘 마감 (`due_today`) | `due_date == today` | POL-29, POL-30 |
| 남은 일 (`rest`) | `due_date is None` 또는 `due_date > today` | POL-30 |
| 브리핑 제목 순서 | 기한 오름차순, 같으면 `created_at` 오름차순, 같으면 `id` 오름차순 | POL-30 |
| 브리핑 제목 개수 | `overdue`·`due_today` 묶음마다 앞에서 최대 10개. `more = count - len(items)` | POL-30, Q-13 |
| `rest` | 개수만. 제목 목록을 주지 않는다 | POL-30 ("기한 지남·오늘 마감은 제목을") |
| 다가오는 일 | `due_date is not None` 이고 `due_date <= today + 6일`. 기한 지남 포함 | POL-32, Q-9 |
| 다가오는 일 순서 | 기한 오름차순, 같으면 `created_at` 오름차순, 같으면 `id` 오름차순 | POL-32 |
| 할 일 변경 | 둘 다 읽기만 한다 | POL-30 |
| 사용량 | 대화 없는 API는 하루 메시지 한도를 세지도 검사하지도 않는다 | POL-16 |

### 3.2 반복 할 일 (S12)

**규칙 표현** (`domain/models.py`)

```python
class RepeatKind(StrEnum):
    DAILY = "DAILY"
    WEEKLY = "WEEKLY"

class Weekday(StrEnum):            # date.isoweekday() 1~7과 같은 순서
    MON = "MON"; TUE = "TUE"; WED = "WED"; THU = "THU"; FRI = "FRI"; SAT = "SAT"; SUN = "SUN"

@dataclass(frozen=True)
class Repeat:
    kind: RepeatKind
    weekdays: tuple[Weekday, ...] = ()   # WEEKLY일 때만. 월→일 순서로 정렬, 중복 없음

@dataclass
class Todo:
    ...                                  # 기존 필드
    repeat: Repeat | None = None
```

| 규칙 | 값 | 근거 |
| --- | --- | --- |
| 규칙 종류 | `DAILY` 또는 `WEEKLY` 두 가지 | POL-33, Q-10 |
| `DAILY`의 요일 | 주지 않거나 빈 배열. 요일을 하나라도 주면 틀린 규칙 | POL-33 ("규칙이 틀리면") |
| `WEEKLY`의 요일 | 1~7개, 중복이면 틀린 규칙. 저장할 때 월→일 순서로 정렬 | POL-33 |
| 맞는 날 | `DAILY`: 모든 날. `WEEKLY`: `date.isoweekday()`가 요일 목록에 있는 날 | POL-33 |
| 기한 필수 | 반복 할 일은 `due_date`가 반드시 있다 | POL-33 |
| 기한 없이 만들 때 | 첫 기한 = `today` 이후(포함) 첫 맞는 날 | POL-33 |
| 기한을 줄 때 | 그 날이 맞는 날이어야 한다. 과거 날짜도 맞는 날이면 받는다(보통 할 일과 같음, KAN-13 W-4) | POL-33 |
| 다음 회차 기한 | `next = 완료한 회차 기한보다 뒤인 첫 맞는 날`. `next < today`면 `today` 이후(포함) 첫 맞는 날 | POL-34 |
| 다음 회차 내용 | 새 id, 같은 `user_id`, 완료 당시 `title`·`repeat`, `status=OPEN`, `created_at=now`, `completed_at=None` | POL-34 |
| 다시 완료 | 이미 `DONE`인 회차를 완료하면 새 회차를 만들지 않는다(기존 멱등) | POL-34, POL-14 |
| 완료한 회차의 규칙 | 그대로 남긴다(지난 회차 표시용). 이 규칙으로는 아무것도 생기지 않는다 | POL-35 ("지난 회차는 따로 남고 바뀌지 않는다") |
| 고치기 | 지금 회차의 `title`·`due_date`·`repeat`를 바꾼다. 다음 회차는 완료할 때의 값을 쓰므로 고친 값을 이어받는다 | POL-35, Q-11 |
| 반복 끄기 | `repeat: null`로 고치면 규칙만 지운다. 기한·제목·상태 그대로 | POL-35 |
| 회차 지우기 | 기존 삭제와 같다. 다음 회차가 생기지 않아 반복이 끝난다 | POL-35, POL-26 |
| `DONE` 회차의 반복 바꾸기 | 거절(`REPEAT_ON_DONE`). 제목·기한 고치기는 기존대로 허용 | SQ-1 |
| 반복 할 일의 기한 지우기 | `due_date: null`이면 거절(`REPEAT_NEEDS_DUE_DATE`) | POL-33 |
| 규칙만 바꾸고 지금 기한이 새 규칙에 안 맞음 | 기한을 `today` 이후(포함) 첫 맞는 날로 옮긴다 | W-3 |
| 규칙과 기한을 함께 바꿈 | 새 기한이 새 규칙에 맞아야 한다 | POL-33 |
| 보통 할 일에 반복 켜기 | 허용(`OPEN`일 때). 기한이 없거나 안 맞으면 위 규칙대로 | W-2 |

**규칙 검사·계산 함수** (`domain/repeat.py`, 순수 함수)

```python
def parse_repeat(value: object) -> Repeat | None          # None → None, 틀리면 RepeatError
def matches(repeat: Repeat, day: date) -> bool
def first_on_or_after(repeat: Repeat, day: date) -> date   # day 포함, 최대 7일 안에 찾는다
def next_due(repeat: Repeat, completed_due: date, today: date) -> date
def label(repeat: Repeat) -> str                            # "매일", "매주 월·목" (화면과 같은 문자열, 테스트용)
```

`parse_repeat`이 받는 형식(도구 인자): `{"kind": "DAILY" | "WEEKLY", "weekdays": ["MON", ...]}`. 대소문자는 그대로 비교(소문자는 틀린 규칙). 모르는 키는 무시. `kind`가 없거나 문자열이 아니면 틀린 규칙.

### 3.3 TodoService 바뀌는 점

```python
def add(self, uow, user_id, title, due_date, repeat: object = None) -> Todo
def update(self, uow, user_id, todo_id, title=UNSET, due_date=UNSET, repeat=UNSET) -> Todo
def complete(self, uow, user_id, todo_id) -> CompleteResult   # CompleteResult(todo, next: Todo | None)
```

- `add` 검증 순서: 제목 → 기한 형식 → 반복 규칙 → 기한·규칙 맞춤. 실패 시 아무것도 추가하지 않는다.
- `update` 검증 순서: (1) 셋 다 `UNSET` → `NO_CHANGES` (2) 주어진 값 형식 검사(제목, 기한, 반복) (3) 찾기(`TODO_NOT_FOUND`) (4) `repeat`가 주어졌고 할 일이 `DONE` → `REPEAT_ON_DONE` (5) 결과 상태 계산: 최종 규칙이 있으면 최종 기한이 있어야 하고(`REPEAT_NEEDS_DUE_DATE`) 맞는 날이어야 한다(`DUE_DATE_NOT_IN_REPEAT`). 단, 기한을 주지 않고 규칙만 바꾼 경우는 W-3대로 기한을 옮긴다. 기존 KAN-13의 "검증이 찾기보다 먼저" 순서를 유지하고, 할 일 상태가 필요한 검사(4)(5)만 찾기 뒤에 둔다.
- 반복 할 일에서 기한만 바꾸는 경우(규칙 그대로)도 (5)를 적용한다. 기한이 규칙에 안 맞으면 `DUE_DATE_NOT_IN_REPEAT`.
- `complete`: 기존 동작 뒤, 이번 호출로 `OPEN → DONE`이 되었고 `repeat`가 있으면 `next_due`로 새 할 일을 `uow.todos.add`. 이미 `DONE`이면 `next=None`.
- 에러 코드(도구 결과용 `tool_code`)는 모두 `TodoValidationError`(HTTP로는 `INVALID_REQUEST` 400):

| tool_code | 언제 | message |
| --- | --- | --- |
| `INVALID_REPEAT` | 3.2 규칙 표현이 틀림 | 반복은 매일, 또는 매주 요일(1~7개)로만 정할 수 있어요. |
| `DUE_DATE_NOT_IN_REPEAT` | 기한이 규칙의 맞는 날이 아님 | 마감일이 반복 요일과 맞지 않아요. |
| `REPEAT_NEEDS_DUE_DATE` | 반복 할 일의 기한을 지우려 함 | 반복 할 일은 마감일이 있어야 해요. 반복을 먼저 꺼 주세요. |
| `REPEAT_ON_DONE` | `DONE` 회차의 반복을 바꾸려 함 | 완료한 할 일의 반복은 바꿀 수 없어요. |

## 4. 비서 도구 (S10, S11, S12)

### 4.1 공통

- 도구 결과의 할 일 형식(`todo_to_dict`)에 `"repeat": null | {"kind": "WEEKLY", "weekdays": ["MON", "THU"]}`를 더한다(모든 도구 공통).
- 하네스 레지스트리 등급(KAN-23 spec, POL-37): `get_briefing`·`list_upcoming`은 읽기, 허용.

### 4.2 새 도구

| 이름 | 설명 (LLM에 주는 문장) | 입력 스키마 | 결과 |
| --- | --- | --- | --- |
| `get_briefing` | 오늘(한국 시간) 할 일 브리핑을 돌려준다. 기한 지남, 오늘 마감, 남은 일로 나눈다. 사용자가 오늘 할 일이나 급한 일을 물을 때 쓴다. | 입력 없음 (`{"type": "object", "properties": {}}`) | 4.3 |
| `list_upcoming` | 기한이 지났거나 오늘부터 7일 안(오늘 포함)에 마감인 열린 할 일을 기한 순으로 돌려준다. 이번 주 마감, 다가오는 일을 물을 때 쓴다. | 입력 없음 | 4.3 |

### 4.3 결과 형식

```json
// get_briefing
{"today": "2026-12-13",
 "overdue":   {"count": 12, "items": [<todo> x10], "more": 2},
 "due_today": {"count": 2,  "items": [<todo>, <todo>], "more": 0},
 "rest":      {"count": 2}}

// list_upcoming
{"today": "2026-12-13", "until": "2026-12-19", "items": [<todo>...], "truncated": false, "total": 3}
```

- `list_upcoming`의 결과 상한은 하네스 규칙(DH-7) 50개다. 넘으면 앞 50개, `truncated: true`, `total`은 전체 개수. KAN-23 PR 2의 레지스트리가 상한을 붙이므로, KAN-28 PR 1이 먼저 merge되면 이 도구의 실행기에서 같은 형식으로 직접 자른다(PR 2가 레지스트리로 옮김).
- `get_briefing`은 10개 규칙(POL-30)이 이미 상한이라 레지스트리 상한을 두지 않는다.

### 4.4 기존 도구 바뀌는 점

| 도구 | 바뀌는 점 |
| --- | --- |
| `add_todo` | 입력에 `repeat`(object, 선택) 추가. 스키마: `{"type": "object", "properties": {"kind": {"type": "string", "enum": ["DAILY", "WEEKLY"]}, "weekdays": {"type": "array", "items": {"type": "string", "enum": ["MON","TUE","WED","THU","FRI","SAT","SUN"]}, "uniqueItems": true, "maxItems": 7}}, "required": ["kind"]}`. 설명 문장에 "되풀이되는 일이면 repeat를 넣는다. 반복 할 일은 마감일이 없으면 규칙에 맞는 가장 가까운 날로 정해진다." 추가 |
| `update_todo` | 입력에 `repeat`(object 또는 null) 추가. 키가 있으면 값이 null이어도 넘긴다(null = 반복 끄기, 기존 `due_date`와 같은 규칙). 설명에 "반복을 그만하려면 repeat에 null을 넣는다." 추가 |
| `complete_todo` | 결과에 `"next": <todo> \| null` 추가(새로 생긴 다음 회차). 설명에 "반복 할 일이면 다음 회차가 생긴다." 추가 |
| `list_todos` | 결과 할 일에 `repeat`만 더해짐 |

### 4.5 모아 둔 변경 위에서의 동작 (KAN-23 H-11)

- 모든 도구는 하네스의 `StagedTodos` 위에서 돈다(KAN-23 spec 4.3). `get_briefing`·`list_upcoming`도 `uow.todos.list(user_id, OPEN)`을 거치므로, 같은 메시지 안에서 먼저 추가·완료한 할 일이 반영된다(하네스 설계 9장 위험 항목 해소).
- `complete_todo`가 만든 다음 회차는 같은 도구 호출의 변경 묶음에 들어간다. 적용 시점에 대상 회차가 없어 건너뛰면(DH-4) 다음 회차 추가도 함께 건너뛴다(KAN-23 spec 4.5 "도구 호출 단위").

### 4.6 시스템 프롬프트 (POL-31, POL-33)

규칙 줄을 더한다. 테스트는 아래 조각이 들어 있는지 본다(`AC10-5`).

- "- 사용자가 오늘 할 일이나 급한 일을 물으면 get_briefing으로 확인하고, 기한 지남과 오늘 마감을 먼저 알려."
- "- 브리핑은 사용자가 물을 때만 해. 묻지 않았는데 먼저 브리핑하지 마."
- "- 이번 주 마감이나 다가오는 일을 물으면 list_upcoming을 써."
- "- '매일', '매주 월요일'처럼 되풀이되는 일은 add_todo의 repeat로 만들어. 반복은 매일 또는 매주 요일만 돼. 다른 반복(매월, 격주 등)은 아직 안 된다고 알려."
- "- 반복 할 일을 완료했으면 다음 회차의 마감일을 알려."

## 5. API 계약 (S11, S13)

모든 요청은 `X-User-Id` 필요(POL-1). 하루 메시지 한도와 무관(POL-16). 응답 할 일 형식은 KAN-4 spec 4장 + `repeat` 필드.

| 메서드·경로 | 요청 | 성공 | 에러 |
| --- | --- | --- | --- |
| `GET /v1/todos/briefing` | 없음 | 200 `BriefingOut` (4.3 `get_briefing`과 같은 형식) | 401 |
| `GET /v1/todos/upcoming` | 없음 | 200 `UpcomingOut` `{"today", "until", "items"}` | 401 |

- `TodoOut`에 `repeat: RepeatOut | None` 추가. `RepeatOut = {"kind": str, "weekdays": list[str]}` (`DAILY`면 `weekdays: []`). 기존 `GET /v1/todos`, `PATCH` 응답에도 나온다.
- `GET /v1/todos/upcoming`은 대화 없는 API라 결과 상한을 두지 않는다(기존 `GET /v1/todos`와 같음, 페이지 나누기는 범위 밖). `truncated`·`total` 필드 없음.
- 쿼리 문자열의 모르는 키는 무시(기존 규칙).
- `PATCH /v1/todos/{id}`는 `repeat`를 받지 않는다(모르는 필드 무시, KAN-13 W-2). 반복 설정은 대화로만(POL-36, Q-12). 단, 반복 할 일의 기한을 `PATCH`로 바꾸면 3.3 (5) 검사를 해서 맞지 않으면 400 `INVALID_REQUEST`(message는 3.3 표), `due_date: null`이면 400.
- 경로 등록: `/v1/todos/briefing`, `/v1/todos/upcoming`은 GET이고 `{todo_id}` 경로는 PATCH·DELETE뿐이라 겹치지 않는다. 그래도 라우터에서 단건 경로보다 먼저 선언한다.
- 로그: 기존 요청 로그 그대로(`path=/v1/todos/briefing`). 제목·기한을 남기지 않는다(POL-17).

## 6. 화면 (S13)

### 6.1 "오늘" 요약 (AC13-1, POL-36, Q-14)

- 할 일 영역 제목 아래, 탭 위에 `<div id="todo-summary" aria-label="오늘 요약">`를 둔다. 안에 세 칸: `기한 지남 n` / `오늘 마감 n` / `남은 일 n`. 각 칸은 `<span data-group="overdue|due_today|rest">`, 숫자는 `<strong>`.
- 값은 `GET /v1/todos/briefing`의 `count`. 사용자 ID가 정해진 뒤 항상 보인다(할 일이 없으면 0, AC13-5).
- `기한 지남`이 1 이상이면 그 칸에 `class="alert"`(색 강조). 숫자 외 문구는 바꾸지 않는다.

### 6.2 "다가오는 일" 보기 (AC13-2)

- 탭에 네 번째 버튼 `<button role="tab" data-status="UPCOMING">다가오는 일</button>`을 더한다. 순서: OPEN, 다가오는 일, DONE, 전체.
- 고르면 `GET /v1/todos/upcoming`의 `items`를 그 순서 그대로 보여준다. 줄 모양·고치기·지우기는 다른 탭과 같다.
- 빈 목록 문구: "7일 안에 마감인 할 일이 없어요." (다른 탭은 기존 "할 일이 없어요.")
- 줄의 기한 표시는 기존 `기한 YYYY-MM-DD`. 기한이 오늘보다 이르면 줄에 `class="overdue"`를 더한다(모든 탭 공통, 날짜 비교는 6.4).
- `overdue`는 **OPEN 할 일만** 붙인다(3.1·POL-30의 "기한 지남"과 같은 뜻). "모든 탭 공통"은 어느 탭에서든 OPEN 줄에 붙는다는 뜻이고, 끝낸(DONE) 줄은 기한이 지났어도 붙이지 않는다(Review R-13).

### 6.3 반복 표시 (AC13-3)

- `repeat`가 있는 줄에 `<span class="repeat">반복 · {label}</span>`. `label`: `DAILY` → "매일", `WEEKLY` → "매주 " + 요일 한 글자(월 화 수 목 금 토 일)를 `·`로 이음(예: "매주 월·목"). 3.2 `label()`과 같은 문자열.
- 고치기 폼에 반복 칸을 두지 않는다. 반복 할 일의 고치기 폼에서 기한 칸을 비우고 저장하면 요청 없이 `INVALID_REQUEST` 문구를 `#todo-notice`에 보여준다(서버도 400, W-6).

### 6.4 새로 고침 (AC13-4)

- 요약과 지금 보기의 목록을 함께 다시 읽는 함수 `refreshTodoArea()`를 둔다. 부르는 곳: 시작(ID 정한 뒤), 탭 바꾸기(목록만), 고치기·지우기 성공 뒤, `TODO_NOT_FOUND` 뒤, 비서 답변을 받은 뒤(기존 할 일 다시 조회 자리).
- 요약 조회가 실패하면 `#todo-notice`에 그 코드 문구(KAN-25가 목록 조회 실패를 `#todo-notice`로 옮기는 규칙과 같음). 401은 기존 규칙.
- 줄의 `overdue` 판단에 쓰는 오늘은 브리핑 응답의 `today`를 쓴다(브라우저 시간대에 기대지 않음).

### 6.5 QA용 선택자

| 대상 | 선택자 |
| --- | --- |
| 요약 칸 | `#todo-summary [data-group="overdue"] strong`, `[data-group="due_today"] strong`, `[data-group="rest"] strong` |
| 다가오는 일 탭 | `.tabs [role=tab][data-status="UPCOMING"]` |
| 반복 표시 | `#todo-list li.todo .repeat` |
| 기한 지남 줄 | `#todo-list li.todo.overdue` |
| 빈 목록 | `#todo-empty` |

## 7. 저장소

| 변경 | 값 |
| --- | --- |
| 칼럼 | `todos.repeat_rule VARCHAR(40) NULL` |
| 저장 형식 | `NULL`(반복 없음), `"DAILY"`, `"WEEKLY:MON,THU"`(요일은 월→일 정렬, 쉼표, 공백 없음) |
| 읽기 | 저장소 어댑터가 `Repeat`로 바꾼다. 알 수 없는 값은 `ValueError`(데이터 오류, 500) |
| 인덱스 | 추가 없음. 브리핑·다가오는 일은 기존 `ix_todos_user_status_created`로 `user_id, status='OPEN'`을 읽는다 |
| 마이그레이션 | `0004_todo_repeat_rule`: `add_column` / downgrade `drop_column`. 앞 버전은 KAN-23 PR 2의 `0003_activity_records`(merge 순서가 바뀌면 `down_revision`만 고친다) |
| 기존 행 | `NULL` → 보통 할 일. 데이터 옮기기 없음 |

## 8. 시계·시간대

- 모든 "오늘"은 `kst_today(clock.now())`(POL-29). 테스트는 `FixedClock`으로 KST 경계(`2026-12-13T15:30:00Z` = KST 12-14 00:30, `AC10-2`)를 재현한다.
- 기한(`due_date`)은 날짜라 시간대 변환이 없다.

## 9. 로그 (POL-17)

새 경로는 기존 요청 로그 그대로. 도구 실행 로그에는 도구 이름만 남고, 반복 규칙·제목·기한은 남기지 않는다. 활동 기록(KAN-23 H-4)은 하네스 규칙을 따른다.

## 10. AC → 테스트 매핑

실행 위치: `acceptance`, `unit`, `api`는 로컬·CI, `ui`(Playwright)는 로컬(브라우저 설치 시)·CI. 오늘은 별도 표시가 없으면 `FixedClock` 2026-12-13 10:00 KST.

| AC | 준비 → 실행 → 기대 | 위치 |
| --- | --- | --- |
| AC10-1 | `OPEN` 기한 12-12 1개, 12-13 2개, 12-20 1개, 없음 1개, `DONE`(12-13) 1개 + FakeLlm 각본 `get_briefing` → 텍스트 답변. 도구 결과 `overdue.count=1`, `due_today.count=2`, `rest.count=2`, 어떤 `items`에도 `DONE` 없음. 답변 텍스트는 각본이 정하므로, FakeLlm이 받은 마지막 도구 결과에 두 묶음 제목이 있는지 본다 | acceptance |
| AC10-2 | `FixedClock` `2026-12-13T15:30:00Z` + 기한 12-13, 12-14 → `GET /v1/todos/briefing`: 12-13은 `overdue`, 12-14는 `due_today`, `today="2026-12-14"` | acceptance |
| AC10-3 | 기한 지남 12개(기한 서로 다름) → 브리핑 `overdue.count=12`, `items` 10개가 기한 오름차순, `more=2` | acceptance |
| AC10-4 | 할 일 없음 → 세 `count` 모두 0, `items` 빈 배열 | acceptance |
| AC10-5 | 브리핑 전후 `GET /v1/todos?status=` 결과 같음 / `system_prompt.build()`에 4.6 "물을 때만" 조각 | acceptance, unit |
| AC11-1 | `OPEN` 12-10, 12-13, 12-19, 12-20, 없음 + `DONE`(12-14) → `GET /v1/todos/upcoming` items 기한 `[12-10, 12-13, 12-19]`, `until="2026-12-19"` | acceptance |
| AC11-2 | 같은 기한 두 개(만든 시각 다름) → 먼저 만든 것이 앞 | acceptance |
| AC11-3 | 사용자 B의 할 일 → A의 조회에 없음 | acceptance |
| AC11-4 | AC11-1 데이터 + FakeLlm `list_upcoming` → 도구 결과 `items`가 AC11-1과 같은 순서, `truncated=false`, `total=3` | acceptance |
| AC11-5 | 오늘 100개 보낸 사용자 → `GET /v1/todos/upcoming`, `/briefing` 200 | acceptance |
| AC12-1 | 오늘 12-13(일) + FakeLlm `add_todo{title:"주간 보고", repeat:{kind:"WEEKLY", weekdays:["MON","THU"]}}` → 할 일 기한 12-14, `repeat` `WEEKLY [MON, THU]`, `OPEN` | acceptance |
| AC12-2 | 위 할 일 + `complete_todo` → 그 회차 `DONE`, 결과 `next.due_date="2026-12-17"`, 같은 제목·규칙. 같은 id로 다시 `complete_todo` → `next=null`, `OPEN` 회차 수 1 | acceptance |
| AC12-3 | `DAILY` 기한 12-10 + 오늘 12-13에 완료 → `next.due_date="2026-12-13"` | acceptance |
| AC12-4 | `add_todo` repeat `{kind:"WEEKLY"}`, `{kind:"WEEKLY", weekdays:[]}`, `{kind:"MONTHLY"}`, `{kind:"DAILY", weekdays:["MON"]}`, `WEEKLY [MON]` + 기한 12-15(화) → 각각 `INVALID_REPEAT` / `DUE_DATE_NOT_IN_REPEAT`, 할 일 수 그대로. `update_todo`로 같은 값 → 바뀌지 않음 | acceptance |
| AC12-5 | 반복 할 일 + `update_todo{repeat:null}` → `repeat=null`, 기한·제목 그대로. 이어서 `complete_todo` → `next=null` | acceptance |
| AC12-6 | `update_todo{title:"주간 보고서"}` 뒤 `complete_todo` → `next.title="주간 보고서"` / 지금 회차 `delete_todo` → `OPEN` 회차 0, 새 할 일 없음 | acceptance |
| AC13-1 | AC10-1 데이터로 화면 열기 → 요약 1 / 2 / 2 | ui |
| AC13-2 | AC11-1 데이터 → "다가오는 일" 탭 → 줄 제목 순서가 AC11-1과 같음 | ui |
| AC13-3 | `WEEKLY [MON, THU]` 할 일 → 줄에 "반복 · 매주 월·목", 고치기 폼에 반복 입력 없음(`input`은 제목·기한 두 개) | ui |
| AC13-4 | 반복 할 일이 있는 화면 + FakeLlm 각본 `complete_todo` 메시지 → 답변 뒤 OPEN 탭에 새 회차 기한이 보이고 요약 숫자가 바뀜 / 화면에서 지우기 → 요약 숫자 줄어듦 | ui |
| AC13-5 | 할 일 없음 → 요약 0 / 0 / 0, 다가오는 일 탭 `#todo-empty` "7일 안에 마감인 할 일이 없어요." | ui |

Dev는 같은 동작의 단위·API 테스트를 따로 쓴다. 단위 테스트 필수 목록: `domain/repeat.py`의 `first_on_or_after`·`next_due`(요일 7개 × 규칙, 주 넘김, 연 넘김 12-31 → 01-01), `parse_repeat` 경계(빈 배열, 8개, 중복, 소문자), `TodoService.update` 검증 순서. 인수 테스트는 QA가 쓴다.

## 11. Dev 작업 순서와 PR 분할 계획

스프린트 3 전체 순서는 G2 묶음 페이지에 있다. 이 에픽의 PR:

| PR | 담는 것 | 스토리 | 먼저 merge되어야 할 것 | 예상 변경(테스트 제외) |
| --- | --- | --- | --- | --- |
| PR 1 `agent/dev-KAN-28-1` | `BriefingService`, 도구 `get_briefing`·`list_upcoming`, API 2개, `TodoOut.repeat`(항상 null인 채로 형식만), 시스템 프롬프트 브리핑 줄 | S10 KAN-29, S11 KAN-30 | KAN-23 PR 1 (도구가 StagedTodos 위에서 돌아야 함) | 약 250줄 |
| PR 2 `agent/dev-KAN-28-2` | `domain/repeat.py`, 모델·저장소·마이그레이션 `0004`, `TodoService` 반복 규칙, 도구 `repeat` 인자·`next`, 시스템 프롬프트 반복 줄, `PATCH` 기한 검사 | S12 KAN-31 | KAN-23 PR 2 (마이그레이션 체인, 레지스트리) | 약 300줄 |
| PR 3 `agent/dev-KAN-28-3` | 화면 요약·다가오는 일 탭·반복 표시·`refreshTodoArea` | S13 KAN-32 | KAN-28 PR 2, KAN-25 (같은 `app.js`) | 약 200줄 |

- PR 1·PR 2는 중간 PR(D-4: 조건을 채우면 agent가 merge), PR 3이 마지막 PR(G5)이다.
- Q-8: 시간이 모자라면 PR 2·PR 3에서 반복 부분을 빼고 다음 스프린트로 넘긴다. 그 경우 PR 3은 요약·다가오는 일만 담고 반복 표시는 다음 스프린트.
- 커밋 단위: (PR 1) BriefingService → 도구 → API → 프롬프트 / (PR 2) repeat 함수 → 모델·저장소·마이그레이션 → 서비스 → 도구 → API 검사 / (PR 3) api.js → index.html·styles.css → app.js.
- 모든 PR이 프로젝트 기준(스토리 5개 안, 약 1,000줄)보다 작다.

## 12. AC보다 넓은 동작 (G2에서 고름)

| # | 동작 | 기획서에 없는 이유 | 기본 제안 |
| --- | --- | --- | --- |
| W-1 | 대화 없는 브리핑 API `GET /v1/todos/briefing`을 둔다(화면 요약이 씀) | 기획서는 브리핑을 대화 기능으로, 화면 요약은 개수만 정함 | spec대로. 요약과 브리핑이 같은 계산을 쓰게 한다(AC13-1 "AC10-1과 같은 기준") |
| W-2 | 보통 할 일에 `update_todo`로 반복을 켤 수 있다 | POL-25 보완은 "반복 할 일은 규칙을 바꾸거나 끌 수 있다"만 | spec대로 |
| W-3 | 규칙만 바꾸고 기한이 새 규칙에 안 맞으면 기한을 오늘 이후 첫 맞는 날로 옮긴다 | POL-33은 "기한을 주면 맞아야 한다"만 | spec대로. 거절하면 비서가 두 번 물어야 한다 |
| W-4 | 완료한 지난 회차도 반복 표시를 보여준다(DONE 탭) | POL-35는 "지난 회차는 따로 남는다"만 | spec대로 |
| W-5 | `WEEKLY`에 7개 요일을 모두 주면 받는다(매일과 같지만 `WEEKLY`로 저장) | POL-33 "1~7개" | spec대로 |
| W-6 | 반복 할 일의 기한을 화면에서 비우거나 규칙에 안 맞는 날로 바꾸면 400. 화면 문구는 기존 `INVALID_REQUEST` 문구(새 문구 없음) | 기획서 S13은 표시만 다룸 | spec대로. 문구를 따로 두려면 정책서 8장 변경이 필요하다 |
| W-7 | 다가오는 일 API에는 결과 상한이 없다(도구만 50개) | 기획서에 개수 규칙 없음 | spec대로 |
| W-8 | 기한이 지난 줄에 `overdue` 강조(모든 탭) | POL-36은 요약 숫자만 | spec대로 |
| W-9 | 탭 순서 OPEN, 다가오는 일, DONE, 전체 | 기획서에 없음 | spec대로 |

## 13. 미결 사항과 결정 기록

| ID | 질문 | 기본값 (G2 결정 2026-12-13: 모두 기본값) |
| --- | --- | --- |
| SQ-1 | `DONE` 회차의 반복을 바꾸거나 켜는 요청은? | 거절(`REPEAT_ON_DONE`). 켜도 아무것도 생기지 않아 사용자에게 혼란만 준다 |
| SQ-2 | 반복 할 일을 다시 `OPEN`으로 되돌리는 기능이 생기면 회차가 두 개가 될 수 있다 | 완료 취소는 범위 밖(Q-6). 생길 때 다시 정한다 |
| SQ-3 | `GET /v1/todos?status=OPEN`에 반복 할 일의 지난 회차(DONE)는 안 나오고 DONE 탭에만 나온다. 그대로 두나? | 그대로 |
| SQ-4 | KAN-28 PR 1을 KAN-23 PR 1보다 먼저 시작해도 되나? | 아니오. PR 1 merge 뒤 시작(도구가 StagedTodos 위에서 돌아야 하고, 충돌을 줄인다) |

## 변경 이력

| 날짜 | 내용 |
| --- | --- |
| 2026-12-13 | 최초 작성 (Spec Agent) |
| 2026-12-13 | G2 승인(사람, "제안대로"): AC보다 넓은 동작·미결 사항의 W·SQ 모두 기본값 |
| 2026-12-13 | 6.2에 `overdue`는 OPEN 할 일만이라는 한 줄 추가 (QA spec 질문, Review R-13 정리). 동작 변경 없음 (오케스트레이터) |
