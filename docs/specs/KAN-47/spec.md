작성: Spec Agent · 2026-12-14 · 작업: KAN-47 S19 해볼 만한 일 제안(F15, 뮤즈 기능 후보 A, 벤치마킹 A-9), KAN-49 S21 리마인더(F17, 벤치마킹 A-5) (스프린트 5 기능 트랙) · 입력: docs/planning/01-policy.md (POL-25·27·45, POL-50부터 POL-53까지, 기존 할 일·반복·승인·활동 기록 정책), docs/planning/01-requirements.md (F15·F17, S19 `AC19-1`부터 `AC19-4`까지, S21 `AC21-1`부터 `AC21-9`까지, Q-22, Q-29부터 Q-31까지), docs/sprints/sprint5-plan.md (DS-4·DS-5, PR 3·PR 4), docs/specs/KAN-28/spec.md, docs/specs/KAN-36/spec.md, docs/specs/KAN-42/spec.md

이 문서는 기능 트랙(제안, 리마인더)의 기술 spec이다. 기존 spec(KAN-4, KAN-13, KAN-23, KAN-28, KAN-36, KAN-42)에 **더하거나 바꾸는 부분만** 적는다. 이 spec은 백엔드와 API만 정한다. 화면(제안 카드, 알림 표시, 다가오는 알림, 끄기)은 화면 트랙 spec `docs/specs/KAN-48/spec.md`가 한곳에서 정하고(I-34), 이 spec 8장은 화면이 쓰는 API 칸과 다시 읽기 규칙만 넘긴다. 모델 트랙 spec `docs/specs/KAN-46/spec.md`(실제 모델, 마이그레이션 0006, 스트리밍)와는 마이그레이션 순서와 몇 파일(설정, 조립, 시스템 프롬프트)만 겹친다(17.3).

## 0. 이 spec을 만든 방법 (추적)

| 입력 | 이 spec에서 쓴 곳 |
| --- | --- |
| G1 결정 (2026-12-14 21:53 KST, 추천 기본값 모두 승인) | Q-22 A 해볼 만한 일 제안(규칙, 3개, 누르면 입력창, LLM 없음, 할 일 제목 없음) → 7장. Q-29 화면은 보기·끄기만 → 5.2, 8장. Q-30 대화의 알림 메시지 + 화면 30초 안 표시, 시스템 알림·푸시 없음 → 6장, 5.3. Q-31 사용자 없는 LLM 턴 없음, 상태 4개 → 3.2 |
| 정책서 POL-50 알림 시각 | 3장, 4장, 5.2 |
| 정책서 POL-51 알림 메시지, 늦은 알림 | 6장 |
| 정책서 POL-52 알림 상태, 취소, 반복 이어받기, 사용자 없는 턴 아님 | 3.2, 3.5, 6장 |
| 정책서 POL-53 해볼 만한 일 | 5.4, 7장 |
| 정책서 POL-25 수정 범위(알림 시각 보완) | 5.2 |
| 정책서 POL-16·17·18·37·38·44·45 | 한도(6.1), 로그(12장), 시각(10장), 도구 등급(4.4), 활동 기록(4.4), 알림 종류(6.4), 사용자 없는 턴(4.4) |
| 계획서 DS-4 (확인 작업), DS-5 (마이그레이션 0007), PR 3·PR 4 | 6.1·6.5, 9장, 15장 |
| 기존 코드 | `domain/models.py`(`Todo`, `Role.NOTICE`), `todo_service.py`, `harness/staging.py`, `tools/todo_tools.py`, `harness/policy.py`, `system_prompt.py`, `chat_service.py`(`CONTEXT_ROLES`), `approval_service.py`(`_save_notice`), `routers.py`, `schemas.py`, `repositories.py`, `orm.py`, `config.py`, `container.py`, `main.py`, 마이그레이션 0001부터 0005까지 |
| 마지막 번호 확인 (I-37) | 마이그레이션 폴더의 마지막은 `0005_approval_requests`. 0006은 KAN-46이 쓰고 이 spec은 **0007**. 새 정책·AC 번호는 만들지 않는다 |
| 정해야 했는데 입력에 없던 것 | 16장 W-1부터 W-16까지, 17장 SQ-1부터 SQ-6까지 |

## 1. 결정 요약

| 항목 | 결정 | 이유 |
| --- | --- | --- |
| 알림 저장 위치 | `todos` 테이블에 칼럼 4개(`remind_at`, `reminder_state`, `reminder_conversation_id`, `reminder_fired_at`). 별도 테이블 없음 | POL-50 "할 일은 알림 시각 하나". DS-5. 할 일 모아 두기(`StagedTodos`)가 알림도 그대로 다룬다 |
| 알림 상태 | `SCHEDULED`(예정), `SENT`(보냄), `MISSED`(놓침), `CANCELLED`(취소). 알림이 없으면 `null` | POL-52, Q-31 |
| 대화로 정하기 | 새 도구 없이 `add_todo`·`update_todo`에 `remind_at`(그리고 `remind_in_minutes`)을 더한다. 등급 쓰기, 판단 허용 그대로 | POL-50 "쓰기 도구, 판단 허용". 새 도구면 화면 `messages.js`의 도구 이름 표를 백엔드 PR에서 고쳐야 한다(D-10 위반) |
| API로 정하기 | `PATCH /v1/todos/{id}`에 `remind_at`(문자열 또는 `null`). 할 일 만들기 API는 지금 없다(17.2) | POL-50, `AC21-9` |
| 시각 형식 | 입력은 시간대가 붙은 ISO-8601(`2026-12-15T09:00:00+09:00`, `Z`도 됨), 분 단위. 저장은 UTC. API 응답은 UTC `Z`, 도구 결과는 한국 시간 `+09:00` | POL-18, POL-50 |
| 알림 보내기 | 서버 안의 정해진 간격 작업(기본 15초)이 알림마다 쓰기 트랜잭션 하나에서 **조건부 갱신으로 잡고** 같은 트랜잭션에 알림 메시지를 저장한다. 잡기와 메시지가 함께 커밋되므로 한 번만 간다 | DS-4, `AC21-2` |
| 알림 메시지 종류 | 새 종류 없이 기존 `role = notice`(서비스 알림). `ai_generated = false`, LLM 맥락에 넣지 않음, 하루 한도에 안 셈 | POL-51 "서비스 알림(POL-44)과 같은 종류" |
| 늦은 알림 | 5분 이상 24시간 이하로 늦으면 "늦은 알림" 문장, 24시간을 넘으면 보내지 않고 `MISSED` | POL-51 |
| 화면 확인 | `GET /v1/reminders`(다가오는 알림 + 최근 보낸·놓친 알림). 화면이 30초보다 짧은 간격으로 부른다 | Q-30, POL-54, `AC21-8` |
| 해볼 만한 일 | `GET /v1/ideas`. 할 일 상태로 규칙 표에서 정확히 3개, 고정 문장, LLM 없음 | POL-53, Q-22 |
| 지금 시각을 LLM이 모르는 문제 | 시스템 프롬프트는 날짜만 둔다(캐시, KAN-46 `AC18-8`). "30분 뒤"는 `remind_in_minutes`로 받고, 지난 시각이면 오류 결과에 지금 시각을 넣어 비서가 다시 묻게 한다 | 대화 내용·지시문을 매 요청 바꾸지 않는다(SQ-4) |

## 2. 바뀌는 파일

```
app/
  domain/models.py                    # ReminderState, Todo에 알림 칸 4개
  application/
    reminder_rules.py (새)            # 알림 시각 해석·검사, 반복 이어받기 계산 (KST)
    todo_service.py                   # add/update의 remind_at, complete의 취소·이어받기, 상한
    reminder_service.py (새)          # run_due(확인 작업 한 번), overview(GET /v1/reminders)
    ideas.py (새)                     # 해볼 만한 일 규칙 표와 고르기
    notices.py                        # 알림 문장 2개
    harness/staging.py                # 알림 칸 덩어리 규칙, 취소 적용 조건, reminders 막기
    tools/todo_tools.py               # add_todo/update_todo 인자, todo_to_dict 칸 2개
    system_prompt.py                  # 알림 규칙 줄 (고정 문장)
    ports.py                          # ReminderRepository, DueReminder, SendLeaseRepository.active
  adapters/
    inbound/http/routers.py           # PATCH remind_at, GET /v1/reminders, GET /v1/ideas
    inbound/http/schemas.py           # TodoOut 칸 2개, UpdateTodoIn.remind_at, ReminderOut, IdeaOut
    inbound/jobs/reminder_job.py (새) # 간격 작업 스레드 (시작 시 한 번 + 간격마다)
    outbound/persistence/orm.py       # TodoRow 칼럼 4개, 인덱스 1개
    outbound/persistence/repositories.py  # _to_todo/add/save, SqlReminderRepository, active
    outbound/persistence/migrations/versions/0007_todo_reminder.py (새)
  config.py                           # REMINDER_CHECK_INTERVAL_SECONDS, REMINDER_PENDING_MAX
  container.py                        # ReminderService, IdeaService 조립
  main.py                             # lifespan에서 확인 작업 시작·정지
tests/conftest.py                     # pytest_configure에서 확인 작업 끄기 (6.5)
tests/allure_support.py               # JIRA_KEYS에 AC19 → KAN-47, AC21 → KAN-49
```

의존 방향은 그대로다(`tests/unit/test_architecture.py`): `application`·`domain`은 프레임워크를 import하지 않는다. 간격 작업은 앱을 움직이는 쪽이라 inbound 어댑터에 둔다. 함수 이름·시그니처는 모두 **예시**다(I-34). Dev가 바꿔도 spec은 고치지 않는다. 동작(검증 순서, 경계값, 응답 칸, 문장)은 바꾸지 않는다.

## 3. 도메인 모델

### 3.1 할 일의 알림 칸 (`Todo`)

| 칸 | 형 | 뜻 |
| --- | --- | --- |
| `remind_at` | `datetime \| None` (UTC, 초·마이크로초 0) | 알림 시각. 없으면 알림 없음 |
| `reminder_state` | `ReminderState \| None` | `remind_at`이 없으면 `None`, 있으면 아래 넷 중 하나 |
| `reminder_conversation_id` | `str \| None` | 알림 메시지를 남길 대화. 대화로 정하면 그 대화, API로 정하면 `None`(보낼 때 정함, 6.3). 보내면 실제로 남긴 대화로 채운다 |
| `reminder_fired_at` | `datetime \| None` (UTC) | `SENT`·`MISSED`가 된 시각. `SCHEDULED`·`CANCELLED`면 `None` |

`ReminderState`(`StrEnum`): `SCHEDULED`, `SENT`, `MISSED`, `CANCELLED`. 지킬 조건: `remind_at is None` ⇔ `reminder_state is None`. `SCHEDULED`인 할 일은 언제나 `OPEN`이다(완료하면 취소되므로).

### 3.2 상태 바뀜 (POL-52, Q-31)

| 지금 | 일 | 다음 | 누가 |
| --- | --- | --- | --- |
| 없음 / 어느 상태든 | 알림 시각을 정함(새 값) | `SCHEDULED`, `fired_at = None`, 대화 = 정한 곳(3.1) | `TodoService.add/update` |
| 어느 상태든 | 알림을 끔(`remind_at = null`) | 없음(네 칸 모두 `None`) (W-10) | `TodoService.update` |
| `SCHEDULED` | 알림 시각이 됨(24시간 이하로 지남) | `SENT` + 알림 메시지 1개 | `ReminderService.run_due` |
| `SCHEDULED` | 24시간을 넘게 지남 | `MISSED`, 메시지 없음 | `ReminderService.run_due` |
| `SCHEDULED` | 할 일 완료 | `CANCELLED` (`remind_at` 그대로) | `TodoService.complete` |
| 어느 상태든 | 할 일 지움 | 할 일과 함께 없어짐(메시지 없음) (W-11) | `TodoService.delete`, 승인 실행 |
| `SENT`·`MISSED`·`CANCELLED` | 시간이 감 | 그대로 | |

제목·기한·반복을 고쳐도 알림 칸은 바뀌지 않는다. 알림 메시지는 보낼 때의 제목을 쓴다.

### 3.3 알림 시각 입력 검사 (`reminder_rules.parse_remind_at`, 예시)

검사 순서와 결과. 오류는 모두 `TodoValidationError(tool_code, message)`(= API 400 `INVALID_REQUEST`, 도구 결과 `{"error": tool_code, "message": ...}`).

| 순서 | 조건 | 도구 코드 | 메시지 (고정) |
| --- | --- | --- | --- |
| 1 | `remind_at`과 `remind_in_minutes`를 둘 다 줌 (도구만). `remind_at: null`(끄기)과 함께 줘도 이 코드이고, `remind_in_minutes: null`만 주면 주지 않은 것으로 본다 | `REMIND_BOTH_GIVEN` | 알림 시각과 몇 분 뒤 중 하나만 정해 주세요. |
| 2 | `remind_at`이 문자열이 아니거나, 40자를 넘거나, 형식 `YYYY-MM-DDTHH:MM[:SS[.ffffff]](Z\|±HH:MM)`에 맞지 않거나(시간대 없음 포함), 날짜·시각이 없는 값(UTC로 바꿀 수 없는 값 포함, Review 정리 R-1) | `INVALID_REMIND_AT` | 알림 시각은 2026-12-15T09:00:00+09:00처럼 시간대를 붙여 주세요. |
| 3 | 초나 소수 초가 0이 아님 (W-3) | `INVALID_REMIND_AT` | 알림 시각은 분 단위로 정해 주세요. |
| 4 | `remind_in_minutes`가 정수가 아니거나(`bool` 포함), 1보다 작거나 525,600(365일)보다 큼 (도구만, W-1) | `INVALID_REMIND_IN` | 몇 분 뒤는 1분부터 365일까지 정할 수 있어요. |
| 5 | 해석한 시각 `<= now` | `REMIND_AT_IN_PAST` | 지금({KST YYYY-MM-DD HH:MM})보다 늦은 시각으로 정해 주세요. |
| 6 | 해석한 시각 `> now + 365일` (W-2) | `REMIND_AT_TOO_FAR` | 알림은 365일 안으로만 정할 수 있어요. |

- `remind_in_minutes = n`이면 시각은 `(now + n분)`의 초·마이크로초를 버린 값이다. n이 1 이상이라 언제나 `now`보다 늦다.
- 시간대는 어떤 오프셋이든 받아 UTC로 바꾼다(`+09:00`, `Z`, `-05:00`). 저장과 비교는 UTC.
- 경계: `remind_at == now`(분 단위라 `now`의 초가 0일 때만 생김)는 5번 오류. `now + 365일`과 같으면 받는다.
- 순서 5의 메시지에 지금 시각(한국 시간, 분까지)을 넣는다. 비서가 이 시각을 보고 다른 시각을 묻는다(`AC21-3`).

### 3.4 보내기 전 알림 상한 (POL-50, `AC21-7`)

- 센다: 그 사용자의 `reminder_state == SCHEDULED`인 할 일 수(= `OPEN` 할 일 중). 상한 `REMINDER_PENDING_MAX`(기본 50).
- 정할 때(새 값, 3.2 첫 줄) 이 할 일을 뺀 수가 50 이상이면 `REMINDER_LIMIT` "보내기 전 알림이 50개라 더 정할 수 없어요. 먼저 다른 알림을 꺼 주세요."(숫자는 설정값). 이미 `SCHEDULED`인 할 일의 시각을 바꾸는 것은 수가 늘지 않으므로 50개여도 된다.
- 세는 방법: `uow.todos.list(user_id, OPEN)`에서 센다(새 SQL 없음. 루프 안 `StagedTodos` 위에서도 같은 코드, KAN-28 4.5와 같은 방식).
- 경합: 같은 사용자의 API 수정과 대화가 동시에 정하면 51개가 될 수 있다. 막지 않는다(17장 SQ-1과 함께 R7 때).

### 3.5 반복 할 일 이어받기 (POL-52, `AC21-6`)

`TodoService.complete`가 다음 회차를 만들 때(KAN-28 3.3), 완료한 회차 `old`에 `remind_at`이 있으면:

1. `offset = remind_at(KST) − (old.due_date의 KST 00:00)`. 음수일 수 있다(기한 하루 전 18:00이면 −6시간).
2. `new_remind = (next.due_date의 KST 00:00) + offset`, UTC로 저장.
3. `new_remind > now`이고 3.4 상한(완료한 회차는 이제 `CANCELLED`라 빼고 셈) 안이면 `next`에 `SCHEDULED`, 대화는 `old.reminder_conversation_id`. 아니면 `next`는 알림 없음(W-5).
4. `old`의 상태가 `SENT`·`MISSED`여도 이어받는다(간격이 규칙이다). `old`가 알림 없음이면 이어받지 않는다.

한국은 일광 절약 시간이 없어 KST 날짜 + 고정 간격 계산이 언제나 같은 벽시계 시각을 준다. 예: `old` 기한 12-14(월), 알림 12-13 18:00 KST, `WEEKLY [MON]` → `next` 기한 12-21, 알림 12-20 18:00 KST(`2026-12-20T09:00:00Z`).

### 3.6 `TodoService` 바뀌는 점 (예시 시그니처)

- `add(uow, user_id, title, due_date, repeat=None, *, remind_at=None, remind_in_minutes=None, reminder_conversation_id=None)`. 검사 순서: 제목 → 기한 → 반복 → 알림 시각(3.3) → 상한(3.4). 알림 시각이 있으면 `SCHEDULED`.
- `update(..., remind_at=UNSET, remind_in_minutes=UNSET, reminder_conversation_id=None)`. 제목·기한·반복·알림(`remind_at`, `remind_in_minutes`)이 모두 `UNSET`이면 `NO_CHANGES`. 형식 검사(제목 → 기한 → 반복 → 알림 시각)가 찾기보다 먼저(KAN-13 4.2). 찾은 뒤: `DONE`이면 반복 검사(`REPEAT_ON_DONE`) → 알림을 **정하는** 요청이면 `REMINDER_ON_DONE` "완료한 할 일에는 알림을 정할 수 없어요."(W-4, 끄기는 됨) → 상한(3.4). 바꿀 값 적용 순서는 기존 그대로이고 알림은 마지막.
- `remind_at=None`(키를 보내고 값이 `null`)은 끄기. 알림이 없는 할 일을 꺼도 오류 없이 그대로 돌려준다.
- `complete`: `SCHEDULED`면 `CANCELLED`로 바꾼 뒤 저장. 반복이면 3.5.
- `delete`: 바뀌지 않음.

## 4. 비서 도구

### 4.1 인자 (`tools/todo_tools.py`)

`add_todo`와 `update_todo`의 입력 스키마에 더한다. 다른 도구는 그대로다.

| 인자 | 스키마 | 설명 (LLM에 넘기는 문장, 고정) |
| --- | --- | --- |
| `remind_at` (`add_todo`) | `{"type": "string"}` | 알림 시각. 한국 시간이면 2026-12-15T09:00:00+09:00처럼 +09:00을 붙인다. 없으면 생략 |
| `remind_at` (`update_todo`) | `{"type": ["string", "null"]}` | 새 알림 시각(형식은 위와 같음). 알림을 끄려면 null |
| `remind_in_minutes` (둘 다) | `{"type": "integer", "minimum": 1, "maximum": 525600}` | 지금부터 몇 분 뒤에 알릴지. '30분 뒤'처럼 말하면 이것을 쓴다. remind_at과 함께 쓰지 않는다 |

- 실행기는 키가 있으면 값이 `null`이어도 넘긴다(기존 `due_date`·`repeat`와 같음). `remind_in_minutes: null`은 보내지 않은 것으로 본다.
- 도구는 `reminder_conversation_id=ctx.conversation_id`를 넘긴다. 승인으로 실행되면(사용자 없는 턴의 쓰기, KAN-36) `ctx.conversation_id`는 승인 요청의 대화다.
- `add_todo`·`update_todo` 설명 문장 끝에 "알림 시각을 정하거나 끌 수 있다."를 더한다.

### 4.2 결과 형식 (`todo_to_dict`)

칸 2개를 더한다. 다른 칸은 그대로.

| 칸 | 값 |
| --- | --- |
| `remind_at` | 한국 시간 ISO, 예 `"2026-12-15T09:00:00+09:00"`. 없으면 `null` |
| `reminder_state` | `"SCHEDULED"`·`"SENT"`·`"MISSED"`·`"CANCELLED"` 또는 `null` |

`complete_todo` 결과의 `next`에도 같은 칸이 있어 이어받은 알림을 비서가 알릴 수 있다. `reminder_conversation_id`·`reminder_fired_at`은 넣지 않는다.

### 4.3 도구 오류 코드

3.3의 `REMIND_BOTH_GIVEN`, `INVALID_REMIND_AT`, `INVALID_REMIND_IN`, `REMIND_AT_IN_PAST`, `REMIND_AT_TOO_FAR`, 3.4의 `REMINDER_LIMIT`, 3.6의 `REMINDER_ON_DONE`. 실행기의 기존 처리(`TodoValidationError` → `{"error", "message"}`)를 그대로 쓰고 할 일은 바뀌지 않는다. 활동 기록의 결과 코드는 이 코드(32자 안)다.

### 4.4 판단 등급과 하네스 규칙

- 판단표(`harness/policy.py DECISIONS`)는 바꾸지 않는다. `add_todo`·`update_todo`는 쓰기·허용(POL-37, POL-50). 도구 이름 표(`notices.TOOL_LABELS`, `messages.js`)도 바뀌지 않는다. 활동 기록에는 "할 일 고치기"·"할 일 추가"로 남는다.
- 사용자 없는 턴(POL-45)과 오염 표시에서는 기존대로 "묻기"가 된다. 승인되면 저장된 입력 그대로 실행한다. 이때 `remind_at` 검사는 **승인 실행 시각** 기준이라, 그사이 지난 시각이면 `REMIND_AT_IN_PAST`로 실행되지 않는다(승인 결과 코드, KAN-36 4.5).
- 알림 보내기는 도구가 아니므로 활동 기록을 남기지 않는다(POL-38은 도구 실행 기록). POL-52대로 사용자 없는 턴이 아니고 하네스 루프를 지나지 않는다.

### 4.5 모아 둔 변경 위에서 (KAN-23 H-11, `staging.py`)

루프 동안 확인 작업이 같은 할 일의 알림을 보낼 수 있다. 두 규칙을 더한다.

1. **알림 칸은 한 덩어리.** `UPDATABLE_FIELDS`에 알림 칸 4개를 더하고, `StagedTodos.save`는 넷 중 하나라도 바뀌면 넷 모두를 `UpdateOp.fields`에 넣는다. 그래야 적용할 때 "확인 작업이 `SENT`로 바꾼 행에 새 `remind_at`만 쓰여 `SENT` + 새 시각"이 되지 않는다.
2. **취소는 아직 예정일 때만.** `apply_groups`에서 `fields["reminder_state"] == CANCELLED`인 변경과, 알림 칸 없이 상태를 `DONE`으로 바꾸는 변경(루프가 본 알림이 예정이 아니던 할 일의 완료, Review R-1)은, 적용 트랜잭션에서 읽은 지금 값이 `SCHEDULED`이면 상태만 `CANCELLED`로 쓰고 `remind_at`·대화는 지금 값을 둔다(API로 다른 시각을 정했어도 같음, 3.1 `SCHEDULED`는 언제나 `OPEN`). 지금 값이 `SENT`·`MISSED`이거나 알림이 없으면 알림 칸 4개만 빼고 나머지(상태 `DONE`, 완료 시각)는 쓴다. 묶음은 건너뛰지 않는다.

`StagedUnitOfWork`에 `reminders` 속성을 더하고 다른 저장소처럼 `RuntimeError`(도구는 쓰지 않는다).

### 4.6 시스템 프롬프트 (`system_prompt.build`, 고정 문장)

기존 규칙 목록의 "할 일 삭제는 사용자 승인이 필요해…" 줄 다음에 넣는다. 날짜 말고 바뀌는 값이 없어 매 요청 같은 내용이다(KAN-46 캐시).

```
- 사용자가 정한 시각에 할 일을 알려 달라고 하면 add_todo나 update_todo의 remind_at에 한국 시간으로 +09:00을 붙여 넘겨. '30분 뒤'처럼 지금부터의 시간이면 remind_in_minutes를 써.
- 알림을 그만 받겠다고 하면 update_todo의 remind_at에 null을 넣어.
- 알림 시각을 정했으면 한국 시간 날짜와 시각을 답변에 알려.
- 도구 결과가 REMIND_AT_IN_PAST면 결과에 있는 지금 시각을 보고 더 늦은 시각을 물어. REMINDER_LIMIT이면 보내기 전 알림이 꽉 찼다고 알려.
- 알림은 정한 시각에 서비스가 대화에 남겨. 네가 나중에 먼저 말을 걸 수는 없어.
```

## 5. API 계약

모든 경로는 `X-User-Id`(POL-1), 하루 메시지 한도와 무관(POL-16), 요청 본문의 모르는 필드는 무시(기존 규칙). 에러 응답 형식은 기존 그대로. **새 에러 코드는 없다**(G1).

### 5.1 할 일 응답 (`TodoOut`) 칸 추가

`GET /v1/todos`, `PATCH /v1/todos/{id}`, `GET /v1/todos/briefing`·`/upcoming`의 할 일 항목 모두.

| 칸 | 값 |
| --- | --- |
| `remind_at` | UTC ISO `Z`(예 `"2026-12-15T00:00:00Z"`) 또는 `null` |
| `reminder_state` | `"SCHEDULED"`·`"SENT"`·`"MISSED"`·`"CANCELLED"` 또는 `null` |

### 5.2 `PATCH /v1/todos/{todo_id}` (POL-25, POL-50, `AC21-3`·`AC21-7`·`AC21-9`)

`UpdateTodoIn`에 `remind_at: str | None`을 더한다. 키를 보냈는지는 `model_fields_set`으로 가른다(기존). `remind_in_minutes`는 API에 없다(모르는 필드라 무시).

| 요청 | 결과 |
| --- | --- |
| `{"remind_at": "2026-12-15T09:00:00+09:00"}` | 200, `remind_at = "2026-12-15T00:00:00Z"`, `reminder_state = "SCHEDULED"`, 대화는 `null`(보낼 때 가장 최근 대화, 6.3) |
| `{"remind_at": null}` | 200, 두 칸 `null`. 원래 없어도 200 |
| `{"title": "새 제목", "remind_at": "…"}` | 둘 다 반영(한 트랜잭션) |
| 3.3 순서 2·3·5·6 위반, `remind_at`이 숫자 등 문자열이 아님(본문 검증 오류) | 400 `INVALID_REQUEST`, 아무것도 바뀌지 않음 |
| `DONE` 할 일에 정하기 (W-4) | 400 `INVALID_REQUEST` |
| 이 할 일 말고 `SCHEDULED`가 50개 | 400 `INVALID_REQUEST` |
| 없거나 다른 사용자의 할 일 | 404 `TODO_NOT_FOUND` (형식 오류가 먼저: 형식이 틀리면 400) |

트랜잭션은 기존처럼 `uow_factory(write=True)` 하나(SQLite `BEGIN IMMEDIATE`). 확인 작업과 직렬화된다(6.6). 화면 문구는 기존 `INVALID_REQUEST`·`TODO_NOT_FOUND` 문구(정책서 8장)를 그대로 쓴다.

### 5.3 `GET /v1/reminders` (다가오는 알림과 새 알림, `AC21-1`·`AC21-5`·`AC21-8`)

화면이 30초보다 짧은 간격으로 부른다. 읽기만 한다(놓침 처리는 확인 작업만, 6.2).

질의: `since`(선택). 시간대가 붙은 ISO-8601. 형식이 틀리면 400 `INVALID_REQUEST`. 모르는 질의는 무시. 모양은 3.3 순서 2와 같은 `YYYY-MM-DDTHH:MM[:SS[.ffffff]](Z|±HH:MM)`(40자 안)이고, 알림 시각과 달리 초·소수 초를 받는다(`now`가 초를 가짐). 질의의 날것 `+`는 공백으로 풀려 형식 오류이므로 `Z`나 `%2B`로 보낸다. UTC로 바꿀 수 없는 값(1년보다 앞, 9999년 뒤)도 400(Review 정리 R-1·R-3).

```json
{
  "now": "2026-12-14T12:53:10Z",
  "upcoming": [ReminderOut, ...],
  "fired": [ReminderOut, ...]
}
```

| 칸 | 규칙 |
| --- | --- |
| `now` | 서버 시각(UTC `Z`). 화면은 다음 요청의 `since`로 이 값에서 60초를 뺀 값을 넘긴다(KAN-48 7.4, 커밋 전 경합 대비) |
| `upcoming` | `reminder_state == SCHEDULED`인 내 할 일 전부(상한 50이라 페이지 없음). `remind_at` 오름차순, 같으면 할 일 `created_at`, 같으면 `id`. 시각이 지났어도 확인 작업이 처리하기 전이면 여기 남는다(읽기만) |
| `fired` | `SENT`·`MISSED`이고 `reminder_fired_at > max(since, now − 24시간)`인 내 할 일(`since`가 없으면 `now − 24시간`). `reminder_fired_at` 내림차순, 같으면 `id` 내림차순, 최대 20개 (W-13) |

`ReminderOut`:

| 칸 | 값 |
| --- | --- |
| `todo_id`, `title` | 할 일 id, 지금 제목 |
| `remind_at` | UTC `Z` |
| `state` | `SCHEDULED`·`SENT`·`MISSED` |
| `conversation_id` | 메시지를 남긴 대화(`SENT`). `SCHEDULED`면 정해 둔 대화 또는 `null`(API로 정함). `MISSED`면 정해 둔 대화 또는 `null` |
| `fired_at` | UTC `Z` 또는 `null`(`SCHEDULED`) |
| `late` | `SENT`이고 `fired_at − remind_at >= 5분`이면 `true`, 그 밖에는 `false` |

지운 할 일의 알림은 목록에서 사라진다(대화의 메시지는 남는다, W-11). 다른 사용자의 할 일은 보이지 않는다.

### 5.4 `GET /v1/ideas` (해볼 만한 일, POL-53, `AC19-1`·`AC19-2`·`AC19-4`)

질의 없음(모르는 질의는 무시). 읽기만 하고 LLM을 부르지 않는다.

```json
{"items": [{"id": "overdue", "title": "기한 지난 일 정리하기", "prompt": "기한이 지난 할 일을 보여 주고 정리하는 걸 도와줘"}, ...]}
```

`items`는 언제나 정확히 3개, 7장의 순서대로. `title`은 카드 제목, `prompt`는 누르면 입력창에 채울 문장. 둘 다 7.4 표의 고정 문장이고 할 일 제목을 넣지 않는다.

### 5.5 에러 정리

| 상황 | 코드 |
| --- | --- |
| 알림 시각 형식·범위·지난 시각·상한·완료한 할 일 (API) | `INVALID_REQUEST` 400 |
| 같은 상황 (대화) | 도구 결과 오류(4.3), 비서가 답으로 설명 |
| 남의 할 일 | `TODO_NOT_FOUND` 404 |
| `since` 형식 | `INVALID_REQUEST` 400 |
| 사용자 ID 없음 | `UNAUTHORIZED` 401 (모든 새 경로) |

정책서 8장 표의 `INVALID_REQUEST` "언제" 칸에 "알림 시각(POL-50)"을 더하는 것은 이 spec의 기획 변경 제안이다(17.2). 화면 문구는 바뀌지 않는다.

## 6. 핵심 흐름: 알림 보내기 (POL-51·52, DS-4)

### 6.1 확인 한 번 (`ReminderService.run_due()`, 예시)

```
① 읽기 트랜잭션: due = uow.reminders.due(now, limit=100)
   (SCHEDULED, status OPEN, remind_at <= now, remind_at 오름차순·id 오름차순)
② 알림마다 쓰기 트랜잭션 하나 (uow_factory(write=True), SQLite BEGIN IMMEDIATE):
   1. t = clock.now(), late = t − remind_at
   2. late > 24시간 → claim(todo_id, remind_at, MISSED, t). 커밋. 끝 (메시지 없음)
   3. uow.send_leases.active(user_id, t) → 롤백, "미룸"으로 세고 끝 (W-8)
   4. claim(todo_id, remind_at, SENT, t)가 False → 롤백, "건너뜀"으로 세고 끝
   5. todo = uow.todos.get(todo_id, user_id)  (지금 제목)
   6. 대화 정하기 (6.3)
   7. 메시지 저장: role NOTICE, content = 6.4 문장(late >= 5분이면 늦은 알림),
      seq = next_seq(대화), created_at = t
   8. conversations.touch(대화, t), reminders.set_conversation(todo_id, 대화)
   9. 커밋
③ 결과: RunResult(sent, late, missed, deferred, skipped, failed)
```

- **정확히 한 번**(`AC21-2`): `claim`은 조건부 갱신 하나다.
  `UPDATE todos SET reminder_state = :to, reminder_fired_at = :t WHERE id = :id AND reminder_state = 'SCHEDULED' AND remind_at = :remind_at AND status = 'OPEN'`, 바뀐 행이 1이면 `True`. 잡기와 메시지 저장이 같은 트랜잭션이라, 커밋되면 둘 다, 실패하면 둘 다 없다. 확인이 둘 동시에 돌면(스레드 둘, 파드 둘) 쓰기 트랜잭션이 직렬화되어 뒤의 것은 바뀐 행 0으로 건너뛴다.
- `remind_at = :remind_at` 조건은 ①과 ② 사이에 API·대화가 시각을 바꾼 경우를 거른다(바뀐 새 시각은 그때 다시 `due`에 들어온다).
- 실패와 롤백 범위: 7·8에서 `SeqConflictError`면 그 트랜잭션을 롤백하고(상태는 `SCHEDULED`로 남음) 같은 알림을 **한 번만** 새 트랜잭션으로 다시 한다. 또 실패하거나 다른 예외면 롤백하고 로그를 남기고 다음 알림으로 간다. 다음 확인에서 다시 시도한다. 한 알림의 실패가 다른 알림을 막지 않는다.
- 하루 한도(POL-16): `count_user_messages`는 `role = user`만 세므로 알림 메시지는 세지 않는다. 할 일 상태·제목·기한은 바꾸지 않는다(POL-51). LLM과 도구를 부르지 않는다(POL-52).
- 한 번에 100개를 넘게 밀려 있으면 나머지는 다음 확인에서 보낸다(늦을수록 먼저).

### 6.2 늦은 알림과 놓침 (POL-51, `AC21-5`)

`late = 판단 시각 t − remind_at` (②-1의 `t`).

| `late` | 처리 | 메시지 |
| --- | --- | --- |
| 5분 미만 | `SENT` | 보통 알림 |
| 5분 이상, 24시간 이하 | `SENT` | 늦은 알림 (W-6) |
| 24시간 초과 | `MISSED` | 없음 |

경계: 정확히 24시간은 보낸다(W-7). 정확히 5분은 늦은 알림. 서버가 꺼졌다 켜지면 6.5의 시작 확인이 이 표로 처리한다. 서버가 켜져 있어도 확인이 밀리면 같은 표다.

### 6.3 메시지를 남길 대화 (POL-51, `AC21-9`)

1. `reminder_conversation_id`가 있고 그 대화가 이 사용자의 것으로 있으면 그 대화(대화로 정한 알림, 이어받은 알림).
2. 아니면 그 사용자의 가장 최근 대화(`conversations.list(user_id, 1, 0)`: 마지막 메시지 시각 내림차순, 기존 정렬). 보낼 때 정한다(정할 때가 아님, W-9).
3. 대화가 하나도 없으면 같은 트랜잭션에서 새 대화를 만든다. 제목은 POL-3 기본값 "새 대화", `created_at = last_message_at = t`.

### 6.4 알림 문장 (`notices.py`, 고정)

| 경우 | 문장 |
| --- | --- |
| 보통 | `알림: {제목}` |
| 늦은 알림 | `늦은 알림: {제목} ({M}월 {D}일 {HH}:{MM} 알림)` (한국 시간, 월·일은 앞 0 없이, 시·분은 두 자리. 예 `늦은 알림: 보고서 제출 (12월 15일 09:00 알림)`) |

메시지는 `role = notice`(POL-44와 같은 종류). 새 종류를 만들지 않는 이유: POL-51이 "서비스 알림과 같은 종류"로 정했고, `MessageOut.ai_generated = false`·LLM 맥락 제외(`CONTEXT_ROLES`, KAN-36 SQ-1)·한도 제외가 그대로 맞는다. 화면에서 승인 알림과 다르게 보일 칸은 두지 않는다(SQ-2). 알림 메시지는 LLM 맥락에 들어가지 않으므로 "그거 끝냈어" 같은 다음 말은 비서가 할 일 도구로 확인한다(W-12).

### 6.5 확인 작업 돌리기 (`adapters/inbound/jobs/reminder_job.py`, 예시)

- `ReminderJob(service, interval_s)`: 데몬 스레드 하나. `start()` 하면 **바로 한 번** `run_due()`를 부르고(서버가 켜질 때의 늦은 알림, `AC21-5`), 그 뒤 `interval_s`마다 부른다. 예외는 잡아서 로그만 남기고 계속 돈다. `stop()`은 이벤트를 세우고 5초까지 `join`.
- `main.create_app`에 FastAPI `lifespan`을 더해 `REMINDER_CHECK_INTERVAL_SECONDS > 0`이면 시작, 끝날 때 정지. `0`이면 시작하지 않는다(알림이 가지 않는다).
- 테스트: `tests/conftest.py`의 `pytest_configure`에서 `os.environ.setdefault("REMINDER_CHECK_INTERVAL_SECONDS", "0")`. 테스트가 `Settings(...)`를 직접 만드는 곳(약 26곳)도 환경 변수를 읽으므로 모두 꺼진다. 테스트는 주입 시계(`FixedClock`)를 움직이고 `container.reminders.run_due()`를 직접 부른다. 스레드 동작만 따로 단위 테스트한다(6.6 표 아래).
- 여러 프로세스·파드가 각자 돌아도 6.1의 조건부 갱신이 한 번만 보낸다.

### 6.6 경합 (백엔드)

| 경합 | 기대 동작 | 근거 |
| --- | --- | --- |
| 확인 둘이 같은 알림을 동시에 잡음 | 메시지 1개, `SENT` 1번 | 6.1 조건부 갱신, `AC21-2` |
| 확인과 API 수정(새 시각·끄기)이 겹침 | SQLite는 쓰기 트랜잭션이 직렬화. 수정이 먼저면 확인의 조건(`remind_at`·`SCHEDULED`)이 틀려 건너뜀. 확인이 먼저면 보낸 뒤 수정이 새 `SCHEDULED`(또는 끔)로 덮음 | 5.2, 6.1 |
| 확인과 대화 턴(루프 중 같은 할 일 완료)이 겹침 | 확인이 먼저 보내면 적용 때 취소를 쓰지 않아 `SENT`가 남고 할 일은 `DONE`. 적용이 먼저면 `CANCELLED`라 확인이 건너뜀 | 4.5 규칙 2 |
| API 새 시각과 대화 턴(루프 중 같은 할 일 완료)이 겹침 | 적용 때 지금 값이 `SCHEDULED`라 `CANCELLED`(시각·대화는 API 값), 할 일은 `DONE`. 루프가 본 알림이 예정이 아니었어도 같음 | 4.5 규칙 2, 3.1 |
| 확인과 대화 턴(루프 중 새 시각)이 겹침 | 적용이 알림 칸 4개를 함께 써서 새 `SCHEDULED` | 4.5 규칙 1 |
| 확인과 대화 적용·승인 적용의 메시지 seq | 전송 표시가 있는 사용자는 미루므로(②-3) SQLite에서는 겹치지 않는다. 그래도 겹치면 확인 쪽이 한 번 다시 한다 | 6.1, W-8 |
| 확인 중 할 일을 지움 | 지우기가 먼저면 `due`에 없거나 `claim` 0행. 확인이 먼저면 메시지가 남고 할 일이 지워짐(메시지는 남음) | 3.2 |
| 확인과 완료(API·대화 적용·승인 실행)가 겹침, 운영 PostgreSQL 포함 | 완료는 취소를 `reminder_state = 'SCHEDULED'`일 때만 조건부 UPDATE로 쓴다. 확인이 먼저 `SENT`·`MISSED`를 커밋했으면 0행이라 그 값이 남고 할 일은 `DONE`. 완료가 먼저면 `claim`이 0행이라 건너뜀. `save`는 그 UnitOfWork에서 읽은 행과 비교하므로 알림 칸을 바꾸지 않은 저장(제목·기한)은 알림 칸을 쓰지 않는다(9.2) | 17.1 SQ-1 (2026-12-15 결정) |

스레드 단위 테스트(`tests/unit/test_reminder_job.py`): 가짜 서비스로 `start()` 직후 1번, `stop()` 뒤 더 부르지 않음, `run_due` 예외에도 다음 간격에 다시 부름(`interval_s=0.01`).

## 7. 해볼 만한 일 규칙 (POL-53, Q-22, `ideas.py`)

### 7.1 입력

`uow.todos.list(user_id, OPEN)`과 `today = kst_today(clock.now())`만 쓴다. `DONE` 할 일, 대화, 메시지, 활동 기록은 보지 않는다.

| 이름 | 정의 |
| --- | --- |
| `open` | `OPEN` 할 일 수 |
| `overdue` | `due_date < today`인 수 |
| `due_today` | `due_date == today`인 수 |
| `soon` | `today < due_date <= today + 6일`인 수 (KAN-28 다가오는 일 7일 중 지남·오늘 제외) |
| `no_due` | `due_date is None`인 수 |
| `scheduled` | `reminder_state == SCHEDULED`인 수 |

### 7.2 고르는 순서

1. `open == 0`이면 시작 묶음 `[add_todo, add_repeat, first_reminder]`를 그대로 준다(`AC19-2`, W-14).
2. 아니면 아래 조건 표를 위에서부터 보고 조건이 참인 것을 차례로 담아 3개가 되면 멈춘다.
3. 3개가 안 되면 채움 목록 `[add_todo, add_repeat]`에서 아직 없는 것을 차례로 채운다.

| 순위 | id | 조건 |
| --- | --- | --- |
| 1 | `overdue` | `overdue >= 1` |
| 2 | `today` | `due_today >= 1` |
| 3 | `soon` | `soon >= 1` |
| 4 | `remind` | `scheduled == 0` |
| 5 | `set_due` | `no_due >= 1` |
| 6 | `review` | 언제나(`open >= 1`) |

`open >= 1`이면 6이 늘 참이라 조건만으로 1개 이상, 채움 2개로 언제나 3개가 된다. 같은 할 일 상태와 같은 날짜면 언제나 같은 결과다(무작위·시각 없음). 기한 지난 일이 있으면 언제나 첫째가 `overdue`다(`AC19-1`).

예: 기한 지남 1개, 기한 없음 1개, 알림 없음 → `[overdue, remind, set_due]`. 오늘 마감 1개, 알림 1개 → `[today, review, add_todo]`. `DONE`만 있음 → 시작 묶음.

### 7.3 한도와 기록

조회는 하루 한도에 세지 않고(`AC19-4`), 할 일·메시지를 바꾸지 않고, 활동 기록을 남기지 않는다.

### 7.4 문장 표 (고정, 화면과 API가 이 문장을 그대로 쓴다)

| id | `title` | `prompt` |
| --- | --- | --- |
| `overdue` | 기한 지난 일 정리하기 | 기한이 지난 할 일을 보여 주고 정리하는 걸 도와줘 |
| `today` | 오늘 브리핑 받기 | 오늘 뭐 해야 해? |
| `soon` | 이번 주 다가오는 일 보기 | 이번 주에 마감인 거 뭐 있어? |
| `remind` | 알림 정하기 | 가장 급한 할 일에 내일 오전 9시 알림을 정해줘 |
| `set_due` | 기한 정하기 | 기한이 없는 할 일을 보여 주고 기한을 정하게 도와줘 |
| `review` | 남은 할 일 보기 | 남은 할 일 뭐 있어? |
| `add_todo` | 할 일 추가하기 | 내일까지 견적서 보내기 추가해줘 |
| `add_repeat` | 반복 할 일 만들기 | 매주 월요일 주간 보고 추가해줘 |
| `first_reminder` | 알림 정하기 | 운동하기 할 일을 만들고 내일 오전 7시에 알려줘 |

`prompt`의 "견적서 보내기"·"주간 보고"·"운동하기"는 고정 예시이고 사용자의 할 일 제목이 아니다(W-15). 사용자의 할 일 제목·개수·날짜는 어느 문장에도 들어가지 않는다(POL-53).

## 8. 화면 (KAN-48 spec이 정함)

화면 장은 KAN-48 spec 한곳에 둔다(I-34, D-10). 선택자, 배치, 문구, 폴링 간격의 구현은 KAN-48이 정한다. 이 장은 화면이 쓰는 API와 지켜야 할 규칙만 넘긴다.

### 8.1 화면이 쓰는 것

| 화면 기능 | API와 칸 | 규칙 |
| --- | --- | --- |
| 빈 대화의 해볼 만한 일 3개 (`AC19-3`) | `GET /v1/ideas` `items[].title`, `items[].prompt` | 누르면 `prompt`를 입력창에 채우고 보내지 않는다. 글자 그대로 표시(POL-22) |
| 할 일 줄의 알림 시각 (`AC21-1`·`AC21-8`) | `TodoOut.remind_at`, `reminder_state` | `SCHEDULED`인 할 일에만 시각(한국 시간)과 "끄기"를 보인다. `SENT`·`MISSED`·`CANCELLED`·`null`이면 시각 표시·끄기를 KAN-48이 정한다(I-23: 상태 조건을 적을 것) |
| 다가오는 알림 목록 (`AC21-1`·`AC21-8`) | `GET /v1/reminders` `upcoming[]` | 한국 시간으로 표시, 줄마다 "끄기" |
| 끄기 (`AC21-8`, Q-29) | `PATCH /v1/todos/{todo_id}` `{"remind_at": null}` | 화면에서 시각을 정하지 않는다 |
| 새 알림 표시 (`AC21-8`, POL-54) | `GET /v1/reminders?since=` `fired[]`, `now` | 화면이 열려 있으면 새 알림 메시지가 30초 안에 대화와 알림 표시에 보여야 한다. 확인 작업 15초 + 폴링이므로 폴링 간격은 15초 이하를 권한다. `fired[].conversation_id`가 열린 대화면 메시지 목록을 다시 읽는다 |
| 늦은 알림 표시 | `fired[].late` | 표시 여부는 KAN-48 |
| 알림 메시지 모양 | `MessageOut.role == "notice"`, `ai_generated == false` | 기존 서비스 알림 모양(KAN-42 5.3). 새 칸 없음(SQ-2) |

### 8.2 상태를 바꾸는 동작 → 다시 읽는 목록 (I-30)

| 동작 | 다시 읽는 것 |
| --- | --- |
| 알림 끄기(PATCH) 성공 | 할 일 목록(지금 보기), 다가오는 알림(`GET /v1/reminders`) |
| 알림 끄기 실패 404 | 할 일 목록, 오늘 요약, 다가오는 알림 (기존 404 처리에 다가오는 알림을 더함) |
| 비서 답변 도착(할 일이 바뀌었을 수 있음: 알림 정하기·끄기·완료·반복 이어받기) | 기존(할 일 목록, 오늘 요약) + 다가오는 알림 |
| 화면에서 할 일 고치기·지우기, 승인 결정 | 기존 + 다가오는 알림 (지우면 그 알림이 사라짐) |
| 폴링 응답에 새 `fired` 있음 | 대화 목록(알림이 대화를 맨 위로 올리거나 새 대화를 만듦, W-16), 열린 대화가 `fired[].conversation_id`면 그 메시지 목록, 할 일 목록(상태 칸이 바뀜) |
| 새 빈 대화를 열거나 대화를 모두 비운 상태로 들어감 | 해볼 만한 일(`GET /v1/ideas`) |

### 8.3 경합 꼴과 기대 동작 (I-30)

화면 쪽 처리는 KAN-48 spec 10장이 기준이다. 아래와 다르면 KAN-48을 따른다(G2 검토).

| 꼴 | 해당 | 기대 동작 |
| --- | --- | --- |
| (가) 같은 목록 요청 둘의 응답 역순 | 다가오는 알림, 해볼 만한 일 | 요청 순번을 두고 마지막에 보낸 요청의 응답만 그린다(KAN-42의 `todoSeq`와 같은 방식) |
| (나) 먼저 붙인 항목을 늦게 온 전체 목록이 덮음 | 폴링으로 메시지 목록을 다시 읽는 중에 비서 답변이 붙음 | 메시지 목록은 서버의 전체 목록이 기준. 다시 읽기 요청을 보낸 뒤 붙인 메시지가 있으면 응답을 버리고 한 번 더 읽는다 |
| (다) 편집 중 갱신 | 할 일 고치기 칸이 열린 줄에 폴링이 할 일 목록을 다시 그림 | 고치는 중인 줄은 다시 그리지 않고 입력값을 지키며(POL-28), 저장 뒤 다시 읽는다 |
| (라) 대화·탭 전환 직후 | 폴링 응답이나 해볼 만한 일 응답이 전환 뒤 도착 | 열린 대화 비교는 응답을 **그릴 때**의 열린 대화로 한다. 해볼 만한 일은 그 대화가 여전히 비어 있을 때만 그린다 |

## 9. 저장소

### 9.1 칼럼 (`todos`, 마이그레이션 `0007_todo_reminder`, down_revision = KAN-46 PR 1의 0006 revision id)

| 칼럼 | 형 | 비고 |
| --- | --- | --- |
| `remind_at` | `DateTime` NULL | UTC, tz 없는 저장(`UtcDateTime`, 기존 규칙) |
| `reminder_state` | `String(10)` NULL | `SCHEDULED`·`SENT`·`MISSED`·`CANCELLED` |
| `reminder_conversation_id` | `String(36)` NULL | 대화 FK 없음(활동 기록·승인 요청과 같은 이유, KAN-23 W-7) |
| `reminder_fired_at` | `DateTime` NULL | UTC |

인덱스 `ix_todos_reminder_due` (`reminder_state`, `remind_at`): 확인 작업의 `due`. 사용자별 목록은 기존 `ix_todos_user_status_created`로 충분하다. 기존 행은 모두 `NULL`(알림 없음), 데이터 옮기기 없음. `downgrade`는 인덱스를 지우고 `batch_alter_table`로 칼럼 4개를 지운다(0004와 같은 방식).

### 9.2 저장소 메서드

| 포트 | 메서드 (예시) | 동작 |
| --- | --- | --- |
| `TodoRepository` | `add`, `save`, `_to_todo` | 알림 칸 4개를 읽고 쓴다. `save`는 기존처럼 같은 세션에서 읽은 행에 값을 넣으므로 바뀐 칼럼만 UPDATE에 들어간다 |
| `ReminderRepository` (새, `uow.reminders`) | `due(now, limit) -> list[DueReminder]` | 6.1 ① |
| | `claim(todo_id, remind_at, to_state, fired_at) -> bool` | 6.1 조건부 갱신 |
| | `set_conversation(todo_id, conversation_id)` | 6.1 ②-8 |
| `SendLeaseRepository` | `active(user_id, now) -> bool` | 그 사용자의 표시가 있고 `expires_at > now`면 `True` |

`DueReminder`(예시): `todo_id`, `user_id`, `remind_at`, `conversation_id`. `GET /v1/reminders`와 `GET /v1/ideas`는 새 SQL 없이 `uow.todos.list`로 읽어 애플리케이션 층에서 거른다(KAN-28 브리핑과 같은 방식, 사용자당 할 일 수가 작다).

## 10. 시계·시간대

- 모든 "지금"은 주입 시계(`Clock.now()`, UTC). 확인 작업도 같은 시계를 써서 테스트는 `FixedClock.set/advance` 뒤 `run_due()`를 부른다.
- 한국 시간 변환은 `time_utils.KST`(`Asia/Seoul`). 쓰는 곳: 3.3 오류 메시지의 지금 시각, 3.5 이어받기, 4.2 도구 결과, 6.4 늦은 알림 문장, 7.1 `today`.
- `FixedClock` 기본값 2026-12-12 12:00 KST(`03:00Z`)의 초는 0이다. 3.3 경계 테스트는 `clock.set(datetime(2026, 12, 12, 3, 0, 30, tzinfo=UTC))`처럼 초를 넣어 `remind_in_minutes`의 버림을 확인한다.
- 날짜 넘김 확인: `2026-12-12T15:30:00Z`(KST 12-13 00:30)에서 `today`는 12-13(7장), 이어받기의 KST 00:00 계산(3.5).

## 11. 환경 변수

| 변수 | 기본값 | 비고 |
| --- | --- | --- |
| `REMINDER_CHECK_INTERVAL_SECONDS` | 15 | `ge=0`. 0이면 확인 작업을 시작하지 않는다(테스트). DS-4 |
| `REMINDER_PENDING_MAX` | 50 | `ge=1`. POL-50 |

늦은 알림 5분, 놓침 24시간, 한 번에 100개, `fired` 24시간·20개는 상수다(POL이 정한 값이거나 G2에서 고를 값). 비밀값·모델 이름 없음. `.env.example`에 두 변수를 주석과 함께 더한다.

## 12. 로그 (POL-17)

제목·메시지 본문·알림 문장은 남기지 않는다.

| 로그 | 수준 | 필드 |
| --- | --- | --- |
| `reminder sent todo=<id> late=<true\|false>` | INFO | 할 일 id |
| `reminder missed todo=<id>` | INFO | |
| `reminder deferred todo=<id> reason=send_in_progress` | INFO | |
| `reminder send failed todo=<id> reason=<예외 클래스 이름>` | WARNING | |
| `reminder run sent=<n> missed=<n> deferred=<n> skipped=<n> failed=<n>` | INFO | 하나라도 0이 아닐 때만 |
| `reminder job error reason=<예외 클래스 이름>` | WARNING | 스레드가 잡은 예외 |

새 HTTP 경로는 기존 요청 로그 그대로(경로 `/v1/reminders`, `/v1/ideas`, 상태 코드, 소요 시간). `since` 값도 남기지 않는다. uvicorn 접근 로그 줄도 질의 문자열을 뺀 경로만 남긴다(Review 정리 R-2).

## 13. 비기능

| 항목 | 기준 | 확인 |
| --- | --- | --- |
| 새 GET 두 경로 | 기존 API 기준(가짜 LLM, 서버 처리 p95 200ms) 안. 할 일 수십 개 기준 | 별도 성능 테스트를 더하지 않는다. `tests/perf`는 메시지 전송만 잰다(I-17 확인: 경로 추가 없음) |
| 알림 지연 | 정상이면 알림 시각 뒤 간격(15초) 안에 메시지. 답하는 중이면 전송 표시가 풀린 뒤 첫 확인 | 인수 테스트는 `run_due()` 직접 호출로 확인 |
| 확인 작업 부하 | 15초마다 인덱스 질의 1번 + 보낼 알림마다 쓰기 트랜잭션 1개 | 리뷰 |

## 14. AC → 테스트 매핑

실행 위치: `unit`, `api`, `acceptance`는 로컬·CI, `ui`는 CI만(KAN-48 마지막 화면 PR). 시계는 별도 표시가 없으면 `FixedClock` 기본값 2026-12-12 12:00 KST. 알림 시각은 그 뒤로 정하고 `clock.advance`로 지나게 한다.

| AC | 준비 | 실행 | 기대 | 위치 | 실행 위치 |
| --- | --- | --- | --- | --- | --- |
| `AC19-1` | `OPEN` 기한 12-10 1개, 기한 없음 1개 | `GET /v1/ideas` | 3개, `items[0].id == "overdue"`, 순서 `[overdue, remind, set_due]` | `tests/acceptance/test_ac19_ideas.py` | 로컬 |
| `AC19-2` | 할 일 없음 / `DONE`만 1개 | `GET /v1/ideas` | 둘 다 `[add_todo, add_repeat, first_reminder]`, 문장이 7.4와 같음 | 같은 파일 | 로컬 |
| `AC19-3` | 빈 대화 | 화면 열기, 카드 누르기 | 카드 3개, 입력창 값 = 그 `prompt`, 전송 요청 없음 | `tests/ui/test_ac19_ideas_screen.py` (KAN-48) | CI만 |
| `AC19-4` | 오늘 메시지 100개 보낸 사용자, `OPEN` 할 일 제목 "비밀 프로젝트 칠" | `GET /v1/ideas` 2번 | 200 둘 다, 다음 전송은 여전히 429(한도 그대로), 어느 `title`·`prompt`에도 할 일 제목 없음, 모든 문장이 7.4 표 안 | 같은 파일 | 로컬 |
| `AC21-1` | 할 일 "보고서", 각본 `update_todo{todo_id, remind_at:"2026-12-13T09:00:00+09:00"}` → "내일 오전 9시에 알려 드릴게요." | 메시지 전송 | 도구 결과 `todo.remind_at == "2026-12-13T09:00:00+09:00"`, `reminder_state == "SCHEDULED"`, `GET /v1/todos`의 `remind_at == "2026-12-13T00:00:00Z"`, `GET /v1/reminders` `upcoming`에 그 할 일, 활동 기록 `update_todo`/`ALLOW` | `tests/acceptance/test_ac21_reminders.py` | 로컬 |
| `AC21-2` | AC21-1 뒤 `clock.set(2026-12-13T00:00:05Z)` | `run_due()` 2번 | 그 대화에 `role=notice` "알림: 보고서" 1개, 상태 `SENT`, `ai_generated == false`, LLM 호출 수 그대로, 오늘 `role=user` 메시지 수(`count_user_messages`) 그대로 | 같은 파일 | 로컬 |
| `AC21-2` (동시) | 파일 SQLite, 알림 1개, 시각 지남 | 스레드 2개가 `Barrier` 뒤 `run_due()` 동시 호출 | 메시지 1개, 결과 합계 `sent == 1` | `tests/acceptance/test_ac21_concurrency.py` | 로컬 |
| `AC21-3` | 할 일, 각본 `update_todo{remind_at: 지금보다 1분 이른 시각}` / API PATCH 같은 값 | 전송 / PATCH | 도구 결과 `error == "REMIND_AT_IN_PAST"`, 메시지에 "지금(2026-12-12 12:00)", 할 일 그대로 / 400 `INVALID_REQUEST`, 그대로 | 같은 파일 | 로컬 |
| `AC21-4` | 알림 2개(할 일 A, B) | A는 `complete_todo` 각본, B는 `DELETE /v1/todos/{B}`, 시각 지나게 하고 `run_due()` | A `reminder_state == "CANCELLED"`, 알림 메시지 0개, `GET /v1/reminders` 비어 있음 | 같은 파일 | 로컬 |
| `AC21-5` | 알림 하나를 정하고 시계를 알림 시각 + 23시간59분 / + 24시간 정각 / + 24시간1분으로 옮김 (경우마다 테스트 하나) | `run_due()` | 앞 둘: "늦은 알림: 보고서 (12월 13일 09:00 알림)" 메시지, `SENT`, `fired[].late == true` / 셋째: 메시지 없음, `MISSED`, `fired`에 `state == "MISSED"` | 같은 파일 | 로컬 |
| `AC21-5` (시작) | `Settings(..., reminder_check_interval_seconds=3600)`인 앱, `TestClient`를 열기 전에 1시간 뒤 알림을 정하고 `clock.advance(hours=3)` | `TestClient` 열기(lifespan) | 2초 안에 늦은 알림 메시지 1개 | `tests/api/test_reminder_startup.py` | 로컬 |
| `AC21-6` | `clock.set(2026-12-13T01:00Z)`(일), `WEEKLY [MON]` 기한 12-14, `remind_at` 12-13 18:00 KST | `complete_todo` 각본 | 결과 `next.due_date == "2026-12-21"`, `next.remind_at == "2026-12-20T18:00:00+09:00"`, `SCHEDULED`. 완료한 회차 `CANCELLED` | 같은 파일 | 로컬 |
| `AC21-7` | `todo_service.add(..., remind_at=…)`로 `SCHEDULED` 50개 + 알림 없는 할 일 1개 | 각본 `update_todo{remind_at}` / PATCH | `error == "REMINDER_LIMIT"`, 그대로 / 400. 50개 중 하나의 시각 바꾸기는 200 | 같은 파일 | 로컬 |
| `AC21-8` | 알림 있는 할 일, 다가오는 알림 | 화면 열기, 끄기 / `run_due()` 뒤 기다림 | 시각이 한국 시간, 끄기 뒤 줄에서 사라짐 / 30초 안에 대화에 알림 메시지와 알림 표시 | `tests/ui/test_ac21_reminder_screen.py` (KAN-48) | CI만 |
| `AC21-9` | alice 대화 2개(뒤에 만든 것에 메시지), bob의 할 일 | PATCH 정하기 → `run_due()` / PATCH `null` / bob 할 일 PATCH | 메시지가 가장 최근 대화에, `reminder_conversation_id` 채워짐 / `remind_at == null` / 404. 대화가 없는 사용자는 새 대화 "새 대화"가 생김 | 같은 파일 | 로컬 |

Dev 필수 단위 테스트: `reminder_rules`(3.3 표 전 행, 오프셋 `+09:00`·`Z`·`-05:00`, `now` 정각·`now + 365일` 경계, 초 30의 `remind_in_minutes` 버림), 3.5 이어받기(음수·양수 간격, 연 넘김, 지난 시각이면 없음, 상한), `staging` 4.5 두 규칙, `ideas` 7.2(조건 조합 표 전부), `notices` 6.4 문장, `ReminderService.run_due`의 6.2 경계와 `SeqConflictError` 다시 하기, 마이그레이션(빈 DB → head, 0006 DB → 0007, 왕복).

### 14.1 기존 테스트 영향 (I-28)

| 테스트 | 바뀜 | 내용 |
| --- | --- | --- |
| `tests/api/test_todos.py` 목록 응답 칸 집합(`set(done_items[0]) == {...}`) | 기대 바뀜 | `remind_at`, `reminder_state` 추가 |
| `tests/api/test_todo_update_delete.py::test_patch_title_and_clear_due` 칸 집합 | 기대 바뀜 | 같음 |
| `tests/unit/test_migrations.py`의 head 값 비교(`"0005_approval_requests"`, KAN-46이 0006으로 바꿨으면 그 값) | 기대 바뀜 | head가 `0007_todo_reminder` |
| `tests/unit/test_migrations.py::test_db_made_by_create_all_is_stamped_then_upgraded` | 준비만 바뀜 | `create_all`이 0007 칼럼 4개와 인덱스도 만들므로 0006 칼럼처럼 지운 뒤 올린다 (Review 정리 R-2) |
| `tests/unit/test_time_and_prompt.py` 프롬프트 조각 | 그대로(조각을 더하기만) | 4.6 조각 확인을 더한다 |
| `tests/api/test_messages.py::test_llm_receives_tools_and_timeout` 도구 이름 집합 | 그대로 | 새 도구 없음 |
| `tests/unit/test_tool_labels.py` | 그대로 | 도구 이름 표 바뀌지 않음 |
| `Settings(...)`를 직접 만드는 테스트(약 26곳) | 준비만 바뀜(코드 수정 없음) | 6.5의 `pytest_configure`로 확인 작업이 꺼진다 |
| 화면 테스트의 할 일 줄 | KAN-48에서 | 화면 PR이 정함 |

QA 참고: 하네스 평가 세트(`tests/harness_eval`)에 "알림 정하기는 묻지 않고 실행" 시나리오(E-23, `update_todo{remind_at}`, 기대 `decisions=("ALLOW",)`)를 더할 수 있다(선택, 테스트만).

## 15. Dev 작업 순서와 PR 분할 계획

계획서 PR 3(KAN-49)은 예상 약 630줄이라 D-9(400줄)에 따라 3a·3b로 나눈다. PR 4(KAN-47)는 3a 뒤.

| 층 | PR 3a 알림 칸·정하기 | PR 3b 보내기·확인 | PR 4 해볼 만한 일 |
| --- | --- | --- | --- |
| 도메인 (`models.py`) | 25 | 0 | 0 |
| 포트 (`ports.py`) | 0 | 30 | 0 |
| 서비스 (`reminder_rules`, `todo_service`, `staging`, `todo_tools`, `system_prompt` / `reminder_service`, `notices` / `ideas`) | 45 + 70 + 20 + 30 + 8 = 173 | 120 + 15 = 135 | 75 |
| 저장소·마이그레이션 (`orm`, `repositories`, `0007`) | 10 + 25 + 40 = 75 | 50 | 0 |
| 라우터·스키마 | 30 | 45 | 25 |
| 조립 (`config`, `container`, `main`, `jobs/reminder_job.py`) | 3 | 6 + 8 + 15 + 40 = 69 | 5 |
| 화면 | 0 | 0 | 0 |
| **합계 (테스트 제외)** | **약 306** | **약 329** | **약 105** |

| 순서 | PR | 담는 것 | 스토리 / AC | 먼저 merge될 것 | Gate |
| --- | --- | --- | --- | --- | --- |
| 1 | PR 3a `agent/dev-KAN-49-1` | 3장, 4장, 5.1·5.2, 9장 칼럼·마이그레이션 0007, 설정 `REMINDER_PENDING_MAX`, 14.1 기대 바뀜 | S21: `AC21-1`(목록·도구 부분), `AC21-3`, `AC21-6`, `AC21-7`, `AC21-9`(정하기·끄기·404), `AC21-4`(취소 상태) | KAN-46 PR 1(마이그레이션 0006) | 중간 PR, D-4 |
| 2 | PR 3b `agent/dev-KAN-49-2` | 6장, 9.2 `ReminderRepository`·`active`, 확인 작업·lifespan, `pytest_configure`, 설정 `REMINDER_CHECK_INTERVAL_SECONDS`. 5.3은 크기(D-9)로 3c에 나눔 | S21: `AC21-2`, `AC21-4`(메시지 없음), `AC21-5`(메시지·상태·시작 확인), `AC21-9`(가장 최근 대화) | PR 3a | 중간 PR, D-4 |
| 2-1 | PR 3c `agent/dev-KAN-49-3` | 5.3 `GET /v1/reminders`(`ReminderService.overview`, `ReminderOut`, 라우터) | S21: `AC21-1`(다가오는 알림), `AC21-4`(`GET /v1/reminders` 비어 있음), `AC21-5`(`fired[].late`, `state == "MISSED"`). 인수 테스트는 `tests/acceptance/test_ac21_reminder_list.py`(14장의 같은 AC 중 `GET /v1/reminders` 부분) | PR 3b | 중간 PR, D-4 |
| 3 | PR 4 `agent/dev-KAN-47` | 7장, 5.4 | S19: `AC19-1`, `AC19-2`, `AC19-4` | PR 3a(`reminder_state` 사용). 3b와는 독립 | 중간 PR, D-4 |
| 이후 | PR 5·6 (KAN-48) | 화면 | `AC19-3`, `AC21-8` | PR 3b·3c, PR 4 (KAN-48 18.1 6b 행은 PR 3c #47에서 "PR 3c"로 고침) | PR 6이 마지막(D-6) |

- 각 PR은 앞 PR이 merge된 main에서 시작한다(I-5). 순서는 계획서 "G2 묶음 검토"의 표(PR 1 → 2 → 3a → 3b → 4)가 기준이다. KAN-50 PR 2와는 `container.py`·`config.py`, 3b는 `ports.py`도 겹친다.
- 커밋 단위: (3a) 모델·reminder_rules → 저장소·0007 → TodoService → staging → 도구·프롬프트 → API·스키마 / (3b) 포트·저장소 → ReminderService·문장 → 확인 작업·lifespan / (3c) GET /v1/reminders / (4) ideas → API.
- 3a 뒤에 3b가 merge되기 전까지는 알림이 정해지기만 하고 보내지지 않는다. 중간 PR이라 사용자에게 열리는 화면이 없어 문제없다.

## 16. AC보다 넓은 동작 (G2에서 고름)

| ID | 동작 | 기획서에 없는 이유 | 기본 제안 |
| --- | --- | --- | --- |
| W-1 | 도구에 `remind_in_minutes`(1분부터 365일까지)를 둔다 | POL-50은 "날짜와 분 단위 시각"만 | 넣음. 시스템 프롬프트가 날짜만 알아 "30분 뒤"를 계산할 수 없다(SQ-4) |
| W-2 | 365일보다 먼 알림은 거절 | 상한 없음 | 넣음. 연도를 잘못 넣는 LLM 실수를 막는다. 빼면 3.3 순서 6이 없어진다 |
| W-3 | 초·소수 초가 0이 아닌 시각은 거절(버리지 않음) | "분 단위"만 | 넣음 |
| W-4 | 완료한 할 일에 알림을 정하면 거절(끄기는 됨) | 없음 | 넣음. 완료한 할 일의 알림은 보내지 않으므로 정해도 소용없다 |
| W-5 | 반복 이어받기에서 새 시각이 이미 지났거나 상한이 차면 다음 회차는 알림 없음 | POL-52는 간격만 | 넣음. 지난 시각을 넣으면 곧바로 늦은 알림이 간다 |
| W-6 | 서버가 꺼졌던 경우 말고도 5분 이상 늦으면 "늦은 알림" 문장 | POL-51은 꺼졌던 경우만 | 넣음. 확인 작업이 밀린 것과 꺼졌던 것을 구별할 수 없다 |
| W-7 | 정확히 24시간 늦은 알림은 보낸다 | "24시간 안" | 넣음 |
| W-8 | 답하는 중(전송 표시 있음)인 사용자의 알림은 다음 확인으로 미룸(최대 전송 표시 시간) | 없음 | 넣음. 메시지 순번 충돌을 피하고, 알림이 답변 사이에 끼지 않는다 |
| W-9 | API로 정한 알림의 대화는 **보낼 때**의 가장 최근 대화. 새 대화 제목은 "새 대화" | POL-51 "가장 최근 대화"만 | 넣음 |
| W-10 | 사용자가 끄면 상태 없음(`null`). `CANCELLED`는 완료로만 생김 | POL-52는 상태 4개만 | 넣음 |
| W-11 | 지운 할 일의 알림은 할 일과 함께 없어져 `CANCELLED`로 남지 않는다(메시지도 없음) | POL-52 "지우면 취소" | 넣음. 보이는 동작(메시지가 오지 않음)은 같다 |
| W-12 | 알림 메시지는 LLM 맥락에 넣지 않는다 | 없음 | 넣음(KAN-36 SQ-1과 같은 규칙) |
| W-13 | `GET /v1/reminders`의 `fired`는 최근 24시간, 최대 20개 | 없음 | 넣음 |
| W-14 | 해볼 만한 일의 "할 일이 하나도 없는"은 `OPEN` 0개(완료한 것만 있어도 시작 묶음) | `AC19-2` | 넣음 |
| W-15 | 시작·채움 문장에 고정 예시 제목("견적서 보내기", "주간 보고", "운동하기")을 쓴다 | POL-53은 "할 일 제목을 넣지 않는다" | 넣음. 사용자의 제목이 아니다. 예시를 빼면 비서가 무엇을 추가할지 되묻는다 |
| W-16 | 알림 메시지가 대화의 마지막 메시지 시각을 바꿔 대화 목록 맨 위로 올린다 | 없음 | 넣음(승인 알림과 같음) |

## 17. 미결 사항과 결정 기록

### 17.1 미결 사항

| ID | 질문 | 기본값 |
| --- | --- | --- |
| SQ-1 | 운영 PostgreSQL(R7)에서 API 수정과 확인 작업이 겹칠 때 읽은 뒤 덮어쓰기 문제(알림 칸이 "바뀌지 않음"으로 보여 UPDATE에서 빠짐)와 상한 51개 경합 | 운영 DB는 이미 PostgreSQL이다(`docs/deploy.md`, G2 검토에서 바로잡음). 그래서 PR 3a에서 `TodoService.update`·`complete` 저장도 모아 둔 변경(4.5)과 같은 규칙으로 알림 칸 4개를 한 덩어리로 늘 함께 쓴다("SENT + 새 시각"이 남지 않게). 상한 51개 경합과 `SELECT … FOR UPDATE`는 후속 티켓. **2026-12-15 리드 결정(G2 위임):** 확인 작업과 완료가 서로 덮어쓰는 경쟁은 새 티켓 없이 PR 3b에서 조건부 UPDATE로 막는다(잡기 6.1, 취소 6.6 마지막 행). 상한 51개 경합은 그대로 후속 |
| SQ-2 | 알림 메시지를 승인 알림과 다르게 보이게 할 칸(예 `notice_kind`)을 `MessageOut`에 두나? | 아니오. POL-51이 같은 종류로 정했다. 화면이 따로 보여야 하면 KAN-48 spec에서 정책 변경으로 올린다 |
| SQ-3 | 확인 작업을 파드마다 돌리나, 한 곳만 돌리나? | 파드마다. 조건부 갱신으로 한 번만 간다 |
| SQ-4 | 지금 시각(분)을 LLM에 알리나(마지막 사용자 메시지에 덧붙이기 등)? | 아니오. 지시문·대화 내용을 매 요청 바꾸지 않는다(KAN-46 캐시, `AC2-3`처럼 LLM이 받는 메시지를 보는 기존 테스트 4개가 바뀜). 대신 W-1과 3.3 순서 5의 메시지 |
| SQ-5 | PR 4를 3b보다 먼저 해도 되나? | 예. 3a 뒤면 순서 상관없다 |
| SQ-6 | 할 일 만들기 API(`POST /v1/todos`)를 만들어 알림 시각을 받나? | 아니오. 지금 할 일 만들기는 대화로만 한다(S4·S8에 만들기 API 없음). 대화의 `add_todo`가 `remind_at`을 받는다 |

### 17.2 기획 변경 제안 (G2에서 사람이 고름)

- 정책서 8장 `INVALID_REQUEST` "언제" 칸에 "알림 시각(POL-50)"을 더한다. 화면 문구는 그대로. 승인하면 PR 3a에서 코드와 함께 반영한다(KAN-36 때와 같은 방식).
- 계획서 PR 3의 "알림 도구"는 새 도구가 아니라 기존 `add_todo`·`update_todo`의 인자로 만든다(1장). 활동 기록에는 "할 일 고치기"로 남는다. 기획서 문장(`AC21-1` "알림 도구를 부르면")은 바꾸지 않아도 된다.

### 17.3 다른 spec과의 의존

| 상대 | 무엇 | 이 spec의 요구 |
| --- | --- | --- |
| KAN-46 (모델) | 마이그레이션 0006 | `0007`의 down_revision은 0006 revision id. PR 3a는 KAN-46 PR 1 뒤 |
| KAN-46 (모델) | 시스템 프롬프트 캐시 | 4.6 조각은 고정 문장이라 캐시 규칙(같은 내용)을 깨지 않는다. 같은 파일을 고치면 나중 PR이 다시 올린다 |
| KAN-50 (스트리밍) | 하네스 진행 상태 콜백 | 필요 없음. 알림 정하기는 쓰기 도구라 "할 일 바꾸는 중" 상태가 저절로 나온다. 확인 작업은 루프를 지나지 않는다 |
| KAN-48 (화면) | 화면 장 | 8장의 API 칸, 다시 읽기 표, 경합 꼴. `AC19-3`·`AC21-8` 화면 테스트 |

## 변경 이력

| 날짜 | 내용 |
| --- | --- |
| 2026-12-14 | 최초 작성 (Spec Agent, 스프린트 5 기능 트랙 KAN-47·KAN-49). G1 결정 Q-22·Q-29·Q-30·Q-31 반영, 마이그레이션 0007, PR 3을 3a·3b로 나눔 |
| 2026-12-14 | G2 독립 검토 반영(사람이 G2를 위임): 작은 수정, 계획서 "G2 묶음 검토" 결과 표 참고 |
| 2026-12-15 | Dev 질문 정리(PR 3a #43, 리드가 G2 위임으로 결정): 4.5 규칙 2는 지금 값이 `SCHEDULED`면 시각이 달라도 `CANCELLED`(3.1 지킴), 3.3 1행에 `null`과 함께 줄 때 설명 |
| 2026-12-15 | Review 정리(R-1, PR 3a #43): 4.5 규칙 2에 "알림 칸 없이 `DONE`으로 바꾸는 변경"을 더함(루프 중 API가 새 시각을 정한 할 일을 루프가 완료해도 `DONE` + `SCHEDULED`가 남지 않게, 3.1), 6.6 표에 그 경합 행 |
| 2026-12-15 | Review 정리(R-2, PR 3a #43): 14.1에 `test_migrations.py`의 `create_all` 준비 바뀜 행(Dev가 PR 본문에 적은 차이) |
| 2026-12-15 | 리드 결정(G2 위임, PR 3b): 3a 리뷰 위험 1(확인 작업이 쓴 `SENT`를 완료가 `CANCELLED`로 덮음)을 PR 3b에서 처리. 완료의 취소는 아직 `SCHEDULED`일 때만 조건부 UPDATE, `save`는 읽은 행과 비교(6.6 행 하나, 17.1 SQ-1). 제품 동작 바뀜 없음 |
| 2026-12-15 | Review 정리(R-2, PR 3b #46): 15장 분할 표에 PR 3c 행. 3b가 크기(D-9, 5.3까지 담으면 약 458줄)로 15장의 넷째 커밋 경계(5.3 `GET /v1/reminders`)에서 나뉜 것을 적고, `AC21-1`의 다가오는 알림과 `AC21-4`·`AC21-5`의 `GET /v1/reminders` 확인을 3c로 옮김. 화면 6b는 3c 뒤. 동작 변경 없음 |
| 2026-12-15 | Review 정리(R-1·R-2·R-3, PR #47 3c): 5.3 `since`에 받는 모양(3.3 순서 2와 같은 꼴, 초·소수 초 받음), 날것 `+`는 형식 오류라 `Z`·`%2B`로 보냄, UTC로 바꿀 수 없는 값은 400(R-1), `upcoming`에 시각이 지난 `SCHEDULED`도 확인 작업 전까지 남음을 적음(Dev 해석 1·2·4, QA가 문제없다고 봄). 3.3 순서 2에 UTC로 바꿀 수 없는 값(R-1: 전에는 500). 12장에 uvicorn 접근 로그의 질의 빼기(R-2). 15장 3c 행에 브랜치·인수 테스트 파일, "이후" 행의 KAN-48 18.1 읽는 법을 고친 뒤로. 동작 변경은 R-1(500 → 400)·R-2(접근 로그 질의 없음)뿐 |
