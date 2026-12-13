작성: Spec Agent · 2026-12-13 · 상태: G2 승인 (2026-12-13) · 에픽: KAN-13 (스토리 S7 KAN-18, S8 KAN-19, S9 KAN-20) · 입력: docs/planning/01-policy.md, docs/planning/01-requirements.md (G1 확정 2026-12-13), docs/specs/KAN-4/spec.md, docs/specs/KAN-10/spec.md

이 문서는 할 일 수정·삭제(F7)의 기술 spec이다. 기존 spec(KAN-4 API, KAN-10 화면)에 **더하는 부분만** 적는다. 적지 않은 것은 기존 spec을 따른다. 원본은 repo이고 Confluence·Notion에는 사본을 둔다. 규칙의 근거는 정책서 POL-n이다.

## 1. 결정 요약

| 항목 | 결정 | 이유 |
| --- | --- | --- |
| 스택 | 그대로 (Python 3.12, FastAPI, SQLAlchemy 2 + SQLite, 바닐라 JS 화면) | 기존 구조에 기능만 더한다 |
| 삭제 방식 | 행을 지운다(hard delete). 삭제 표시 칼럼 없음 | POL-26 영구 삭제, 되돌리기 없음(Q-5) |
| 수정 방식 | `PATCH`로 보낸 필드만 바꾼다 | POL-25 "바꿀 값만" |
| 마이그레이션 | 없음 | 테이블·칼럼 변경 없음 |
| 화면 확인 | 할 일 줄 안의 확인 버튼(브라우저 `confirm()` 안 씀) | POL-28 |

## 2. 바뀌는 파일

```
app/
  domain/models.py                     # 변경 없음 (Todo 필드 그대로)
  application/
    ports.py                           # TodoRepository.delete 추가
    todo_service.py                    # update(), delete() 추가
    assistant_tools.py                 # update_todo, delete_todo 도구 추가 (5개)
    system_prompt.py                   # 수정·삭제 규칙 (POL-27)
  adapters/
    outbound/persistence/repositories.py  # SqlTodoRepository.delete
    inbound/http/schemas.py            # UpdateTodoIn
    inbound/http/routers.py            # PATCH, DELETE /v1/todos/{todo_id}
    inbound/web/static/
      api.js                           # updateTodo, deleteTodo
      app.js                           # 할 일 줄의 고치기·지우기
      index.html                       # #todo-notice
      messages.js                      # INVALID_REQUEST 문구 변경, TODO_NOT_FOUND 추가
      styles.css                       # 고치기 폼·확인 줄
docs/planning/01-policy.md             # 8장 화면 문구 표 반영 (PR 2, 코드와 함께)
```

의존 방향 규칙(`tests/unit/test_architecture.py`)은 그대로 지킨다.

## 3. 도메인 규칙

| 규칙 | 값 | 근거 |
| --- | --- | --- |
| 바꿀 수 있는 필드 | `title`, `due_date` 두 개뿐 | POL-25 |
| title | strip 뒤 1~200자. strip한 값을 저장. `null`, 공백만, 201자 이상 → 거절 | POL-11, POL-25 |
| due_date | `YYYY-MM-DD` 문자열(기존 `_DUE_DATE_PATTERN`) 또는 `null`(기한 지우기). 과거 날짜도 받는다(추가와 같음) | POL-25 |
| 바꿀 값 없음 | 요청에 `title`·`due_date` 둘 다 없음 → 거절 | POL-25 |
| 같은 값으로 수정 | 성공(200), 값은 그대로. 거절하지 않는다 | 사용자에게 오류일 이유 없음 |
| status, created_at, completed_at | 수정으로 바뀌지 않는다. `DONE` 할 일도 고칠 수 있다 | POL-25 |
| 삭제 | 행 삭제. 이후 get·list·complete·update·delete 모두 "없음" | POL-26 |
| 소유 | `todo_id`와 `user_id`가 함께 맞아야 찾는다. 남의 것·없는 것·지운 것은 모두 `TODO_NOT_FOUND`로 같게 | POL-13 |
| 하루 한도 | 수정·삭제 API는 사용량을 세지도 검사하지도 않는다. 대화로 고치면 그 메시지 1개만 센다(기존대로) | POL-16 |

## 4. 애플리케이션

### 4.1 TodoRepository (ports.py)

```python
def delete(self, todo_id: str, user_id: str) -> bool: ...   # 지웠으면 True, 없으면 False
```

`SqlTodoRepository.delete`: `DELETE FROM todos WHERE id = :id AND user_id = :user_id`, 영향받은 행 수 1이면 True.

### 4.2 TodoService

```python
_UNSET = object()

def update(self, uow, user_id: str, todo_id: object,
           title: object = _UNSET, due_date: object = _UNSET) -> Todo
def delete(self, uow, user_id: str, todo_id: object) -> Todo   # 지운 할 일(지우기 전 값)을 돌려준다
```

- `update` 순서: (1) `title`·`due_date`가 둘 다 `_UNSET`이면 `TodoValidationError("NO_CHANGES", "바꿀 내용이 없어요.")` (2) 주어진 값 검증(`_parse_title`, `_parse_due`. title이 `None`이면 `INVALID_TITLE`) (3) `todo_id`가 문자열이 아니거나 `get`이 None이면 `TodoNotFoundError` (4) 주어진 필드만 바꾸고 `save`.
- 검증(2)이 찾기(3)보다 먼저다. API의 401 → 400 → 404 순서(KAN-4 spec 5장)와 맞춘다.
- `delete`: `get`으로 찾고 없으면 `TodoNotFoundError`, 있으면 `uow.todos.delete` 뒤 그 Todo를 돌려준다.
- 둘 다 UnitOfWork 안에서 동작하고 커밋은 호출한 쪽(라우터 또는 메시지 전송 흐름)이 한다(기존 규칙).

### 4.3 도구 (assistant_tools.py, POL-12)

`TOOL_SPECS`에 두 개를 더한다(모두 5개).

| 이름 | 설명 (LLM에 주는 문장) | 입력 스키마 | 성공 결과 |
| --- | --- | --- | --- |
| `update_todo` | 할 일의 제목이나 마감일을 바꾼다. 바꿀 것만 넣는다. 마감일을 없애려면 due_date에 null을 넣는다. 완료 처리는 complete_todo로 한다. | `todo_id`(string, 필수), `title`(string, 1~200자), `due_date`(string `YYYY-MM-DD` 또는 null) | `{"todo": {...}}` |
| `delete_todo` | 할 일 하나를 영구히 지운다. 사용자가 그 할 일을 지우라고 분명히 말했을 때만 쓴다. | `todo_id`(string, 필수) | `{"deleted": {...}}` (지운 할 일, 제목을 답변에 쓰게) |

- 실패 결과는 기존 형식 `{"error": 코드, "message": 문장}`: `NO_CHANGES`, `INVALID_TITLE`, `TITLE_TOO_LONG`, `INVALID_DUE_DATE`, `TODO_NOT_FOUND`.
- `update_todo`의 인자 해석: `arguments`에 키가 **있으면** 그 값을 넘기고(값이 null이어도), 없으면 `_UNSET`. 그래서 `{"todo_id": "x", "due_date": null}`은 기한 지우기다.
- 입력 스키마에 `user_id`를 넣지 않는다(기존 규칙, user_id는 서버가 넣는다).

### 4.4 시스템 프롬프트 (system_prompt.py, POL-27)

규칙 줄을 다음처럼 바꾸고 더한다. 테스트는 아래 문구 조각이 들어 있는지 본다(AC7-5).

- 바꿈: "- 사용자가 할 일을 추가, 조회, 완료, 수정, 삭제해 달라고 하면 도구를 써서 처리해."
- 더함: "- 할 일을 지우는 것(delete_todo)은 사용자가 이번 메시지에서 특정 할 일을 지우라고 분명히 말했을 때만 해."
- 더함: "- 어느 할 일을 고치거나 지울지 모호하면 먼저 list_todos로 확인하고, 그래도 모호하면 지우지 말고 되물어."
- 더함: "- 할 일을 지웠으면 지운 할 일의 제목을 답변에 알려."
- 기존 "완료할지 모호하면" 줄은 위 "고치거나 지울지" 줄과 합쳐 "완료하거나 고치거나 지울지"로 한 줄로 만든다.

## 5. API 계약 (S8)

모든 요청은 `X-User-Id` 필요(POL-1). 응답 Todo 형식은 KAN-4 spec 4장과 같다.

| 메서드·경로 | 요청 | 성공 | 에러 |
| --- | --- | --- | --- |
| `PATCH /v1/todos/{todo_id}` | `{"title"?: string, "due_date"?: "YYYY-MM-DD" \| null}` | 200 Todo (바뀐 뒤) | 400, 401, 404 |
| `DELETE /v1/todos/{todo_id}` | 본문 없음 | 204, 본문 없음 | 401, 404 |

- `UpdateTodoIn`: `title: str | None = None`, `due_date: str | None = None`. 보낸 키는 `model_fields_set`으로 구분해 서비스에 넘긴다(보내지 않음 = `_UNSET`, `null` 보냄 = `None`).
- 모르는 필드(`status` 포함)는 무시한다(기존 요청 모델과 같음). 그래서 `{"status": "OPEN"}`만 보내면 바꿀 값이 없어 400이다.
- 본문이 JSON 객체가 아니거나 타입이 틀리면(`title: 123`) 기존 처리대로 400 `INVALID_REQUEST`.
- 400 message는 서비스의 문장(예: "바꿀 내용이 없어요.", "할 일 제목은 200자까지 쓸 수 있어요.")을 쓴다. 코드는 모두 `INVALID_REQUEST`(`TodoValidationError`가 `InvalidRequestError`의 하위라서 그대로 된다).
- 404는 `TODO_NOT_FOUND`, message "할 일을 찾을 수 없어요."(도메인 기본값).
- 처리 순서: 401 → 400(본문) → 404. 한 UnitOfWork, 성공하면 커밋, 예외면 롤백(아무것도 안 바뀜).
- KAN-4 spec 4.1 표의 `TODO_NOT_FOUND` 행 "(MVP API에는 할 일 단건 경로가 없어 도구 결과로만 쓴다)"는 이 spec으로 "할 일 단건 경로(`PATCH`·`DELETE /v1/todos/{id}`)와 도구 결과"가 된다. KAN-4 spec 변경 이력에 한 줄 남긴다(PR 1).
- 지금 `PUT /v1/todos`는 405다(KAN-11 AC1-5). 이 spec 뒤에도 `/v1/todos`(목록 경로)에는 GET만 있어 그대로 405다.

## 6. 화면 (S9)

### 6.1 할 일 줄

| 상태 | 보이는 것 | 동작 |
| --- | --- | --- |
| 보기 | 제목, 기한, **고치기**·**지우기** 버튼 | |
| 고치기 | 제목 입력칸(현재 값), 기한 입력칸(`type=date`, 비우면 기한 없음), **저장**·**취소** | 저장: 바뀐 필드만 `PATCH`. 아무것도 안 바뀌었으면 요청 없이 보기로 |
| 지우기 확인 | "이 할 일을 지울까요?" 문장, **지우기 확인**·**취소** | 확인: `DELETE`. 취소: 보기로, 요청 없음(AC9-2) |

- 한 번에 한 줄만 고치기·확인 상태가 된다. 다른 줄의 고치기를 누르면 앞 줄은 보기로 돌아간다(입력값 버림).
- 요청 중에는 그 줄의 버튼을 막는다.
- 제목 검사: 화면이 먼저 strip 뒤 0자 또는 200자 초과를 막고 `INVALID_REQUEST` 문구를 보여준다(요청 보내지 않음, 입력값 유지). 서버 400도 같은 문구, 입력값 유지(AC9-3).
- 성공(200, 204): 할 일 목록을 다시 조회한다(지금 탭 기준). 알림 줄을 지운다(AC9-1, AC9-2).
- `TODO_NOT_FOUND`(404): 문구를 보여주고 목록을 다시 조회한다(AC9-4).
- 401: 기존 규칙(저장값 지우고 ID 입력). 그 밖의 코드와 네트워크 오류: 그 코드 문구(모르는 코드는 `INTERNAL_ERROR` 문구), 고치기 상태와 입력값 유지.
- 비서 답변 뒤 할 일 목록 다시 조회는 이미 있다(KAN-10 spec 3.2). 고치기·확인 상태인 줄이 있으면 목록 다시 그리기로 보기 상태로 돌아간다(AC9-5).
- 표시: 제목은 `textContent`, 입력칸은 `value`로 넣는다(AC9-6, POL-22).

### 6.2 알림 줄

할 일 영역 목록 위에 `<p id="todo-notice" role="alert" hidden>`를 둔다. 할 일 오류는 여기에만, 메시지 오류는 기존 `#notice`에만 보여준다. 다음 할 일 동작을 시작하거나 탭을 바꾸면 지운다.

### 6.3 화면 문구 (POL-23, 정책서 8장)

`messages.js`를 바꾼다. PR 2에서 정책서 8장 표의 두 칸과 표 아래 "KAN-13에서 바뀌는 화면 문구" 메모를 함께 고친다(`tests/api/test_web_static.py`가 표와 `messages.js`를 대조한다).

| 코드 | 문구 |
| --- | --- |
| `INVALID_REQUEST` | 입력을 확인해 주세요. 메시지는 4,000자, 할 일 제목은 200자까지 쓸 수 있어요. |
| `TODO_NOT_FOUND` (새로) | 할 일을 찾을 수 없어요. 목록을 새로 고쳤어요. |

기존 테스트의 문구 상수(`tests/ui/test_spec_behaviour.py`의 `TEXT_INVALID_REQUEST`, `test_web_static.py`의 코드 집합)도 같은 PR에서 고친다.

### 6.4 QA용 선택자

| 대상 | 선택자 |
| --- | --- |
| 할 일 줄 | `#todo-list li.todo[data-id="<id>"]` |
| 고치기 / 지우기 버튼 | `button[data-action="edit"]`, `button[data-action="delete"]` |
| 제목 / 기한 입력칸 | `input[name="title"]`, `input[name="due_date"]` |
| 저장 / 취소 | `button[data-action="save"]`, `button[data-action="cancel"]` |
| 지우기 확인 / 취소 | `button[data-action="confirm-delete"]`, `button[data-action="cancel-delete"]` |
| 할 일 알림 줄 | `#todo-notice` |

## 7. 로그 (POL-17)

새 경로도 기존 요청 로그를 그대로 쓴다: `method`, `path`(라우트 틀 `/v1/todos/{todo_id}`, 할 일 id는 남기지 않음. 기존 경로와 같은 방식, G5 R-2), `status`, `duration_ms`, `error_code`. 할 일 제목과 기한은 남기지 않는다. 도구 실행은 기존처럼 로그에 도구 이름만 남는다.

## 8. AC → 테스트 매핑

실행 위치: `acceptance`, `unit`, `api`는 로컬·CI, `ui`(Playwright)는 로컬(브라우저 설치 시)·CI.

| AC | 준비 → 실행 → 기대 | 위치 |
| --- | --- | --- |
| AC7-1 | 할 일(기한 내일) + FakeLlm 각본: `update_todo{todo_id, due_date: 모레}` → 답변. 기한만 모레, 제목·상태 그대로, 도구 결과 `todo` | acceptance |
| AC7-2 | FakeLlm `update_todo{title: 201자}`, `update_todo{todo_id}`만 → 결과 `TITLE_TOO_LONG`, `NO_CHANGES`, 할 일 그대로 | acceptance |
| AC7-3 | FakeLlm `delete_todo{todo_id}` → `GET /v1/todos`에 없음, 도구 결과 `deleted.title`이 원래 제목 | acceptance |
| AC7-4 | 남의 할 일 id, 지운 id로 `update_todo`·`delete_todo` → `TODO_NOT_FOUND`, 데이터 그대로 | acceptance |
| AC7-5 | `system_prompt.build()`에 4.4의 "분명히 말했을 때만", "지우지 말고 되물어", "지운 할 일의 제목" 조각 | unit |
| AC8-1 | `PATCH {title}` → 200 제목만 바뀜. `PATCH {due_date: null}` → 기한 null | acceptance |
| AC8-2 | `PATCH {}`, `{"status":"OPEN"}`, `{title:"   "}`, `{title: 201자}`, `{title: null}`, `{due_date:"2026/12/31"}` → 400 `INVALID_REQUEST`, 값 그대로 | acceptance |
| AC8-3 | `DONE` 할 일 `PATCH {title}` → 200, status `DONE`, completed_at 그대로 | acceptance |
| AC8-4 | `DELETE` → 204, 목록에 없음. 다시 `DELETE`·`PATCH` → 404 `TODO_NOT_FOUND` | acceptance |
| AC8-5 | 사용자 B의 할 일을 A가 `PATCH`·`DELETE` → 404, B의 할 일 그대로 | acceptance |
| AC8-6 | 오늘 100개 보낸 사용자(FixedClock) → `PATCH`·`DELETE` 성공 | acceptance |
| AC9-1 | 화면: 고치기 → 제목·기한 바꿔 저장 → 줄에 새 값 | ui |
| AC9-2 | 지우기 → 확인 줄 보임 → 취소 → 그대로 / 다시 지우기 → 확인 → 줄 사라짐. `dialog` 이벤트가 생기지 않음 | ui |
| AC9-3 | 제목 비우고 저장, 201자 저장 → `#todo-notice`에 `INVALID_REQUEST` 문구, 입력칸 값 유지 | ui |
| AC9-4 | 화면에 할 일 표시 → API로 직접 지움 → 화면에서 고치기 저장 → `TODO_NOT_FOUND` 문구, 줄 사라짐 | ui |
| AC9-5 | FakeLlm 각본 `delete_todo` 메시지 보내기 → 답변 뒤 줄 사라짐 | ui |
| AC9-6 | 제목 `<b>x</b>` 할 일 → 줄과 고치기 입력칸에 글자 그대로, `b` 요소 없음 | ui |

Dev는 같은 동작의 단위·API 테스트(`tests/unit`, `tests/api`)를 따로 쓴다. 인수 테스트는 QA가 쓴다.

## 9. 비기능

- 기존 p95 200ms(가짜 LLM, LLM 시간 제외)를 새 경로에도 적용. 확인은 기존 성능 테스트 방식에 PATCH·DELETE를 더한다.
- 커버리지 85% 이상(CI 기준) 유지.

## 10. Dev 작업 순서와 PR 분할 계획

| PR | 담는 것 | 스토리 | 예상 변경(테스트 제외) |
| --- | --- | --- | --- |
| PR 1 `agent/dev-KAN-13-1` | 저장소 delete, 서비스 update/delete, 도구 2개, 시스템 프롬프트, API 2개, KAN-4 spec 4.1 `TODO_NOT_FOUND` 행 | S7 KAN-18, S8 KAN-19 (+ KAN-11 AC1-5 인수 테스트를 같은 PR에, 아래) | 약 200줄 |
| PR 2 `agent/dev-KAN-13-2` (PR 1 merge 뒤 main에서) | 화면 고치기·지우기, `#todo-notice`, `messages.js`, 정책서 8장 표, 기존 문구 테스트 갱신 | S9 KAN-20 | 약 250줄 |

- 커밋 단위: 저장소 → 서비스 → 도구·프롬프트 → API → (PR 2) api.js → app.js·index.html·styles.css → messages.js·정책서 표.
- **KAN-11은 코드 변경이 없고 AC1-5 인수 테스트만 생긴다.** G5 횟수를 줄이려고 PR 1에 함께 담는 것을 기본값으로 한다(SQ-1).
- 두 PR 모두 프로젝트 기준(스토리 5개 안, 약 1,000줄)보다 작다.

## 11. AC보다 넓은 동작 (G2에서 고름)

| # | 동작 | 기획서에 없는 이유 | 기본 제안 |
| --- | --- | --- | --- |
| W-1 | 같은 값으로 수정해도 200 성공 | AC는 바뀌는 경우만 | spec대로 (기획서 그대로) |
| W-2 | 모르는 필드는 무시. `status`만 보내면 "바꿀 값 없음"으로 400 | AC8-2는 "바꿀 값 없음"만 | spec대로 |
| W-3 | 삭제 응답은 204, 본문 없음 | 기획은 "성공"만 | spec대로 |
| W-4 | 과거 날짜도 기한으로 받는다 | 기획에 기한 범위 규칙 없음(추가와 같음) | spec대로 |
| W-5 | 화면에서 아무것도 안 바꾸고 저장하면 요청 없이 보기로 | AC9-1은 바꾼 경우만 | spec대로 |
| W-6 | 화면에서 다른 줄 고치기를 누르면 앞 줄 입력값을 버림 | 기획에 없음 | spec대로 |

## 12. 미결 사항과 결정 기록

| ID | 질문 | 기본값 (G2 결정 2026-12-13: 모두 기본값) |
| --- | --- | --- |
| SQ-1 | KAN-11 AC1-5 인수 테스트를 KAN-13 PR 1에 함께 담나, 따로 PR을 만드나? | 함께 담는다. 사람 개입(G5)이 1번 줄어든다 |
| SQ-2 | 대화로 기한을 지우는 것(`update_todo`의 `due_date: null`)을 허용하나? | 허용한다. API와 같은 규칙 |

## 변경 이력

| 날짜 | 내용 |
| --- | --- |
| 2026-12-13 | 최초 작성 (Spec Agent) |
| 2026-12-13 | G2 승인(사람): W-1~W-6 spec대로, SQ-1 함께 담음, SQ-2 허용 |
| 2026-12-13 | G5 결정(사람): 7장 로그 `path`를 코드에 맞춰 라우트 틀로 고침(R-2). p95 측정은 후속 KAN-24(R-3) |
