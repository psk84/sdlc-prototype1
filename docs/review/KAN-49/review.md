# KAN-49 리뷰 (스프린트 5, 기능 트랙: 리마인더)

작성: Review Agent · 2026-12-15 · 기준: spec `docs/specs/KAN-47/spec.md`(KAN-47·KAN-49 공통 spec, G2 승인, 변경 이력 2026-12-15 포함)의 3장, 4장, 5.1·5.2·5.5, 9장, 10·11·12장, 14장 `AC21` 행·14.1, 15장 PR 3a 열, 16장 W-1부터 W-11까지, 17.1 SQ-1, 기획서 S21 `AC21-1`부터 `AC21-9`까지, 정책서 POL-17·18·25·50·52·8장 `INVALID_REQUEST`, QA 보고서 `docs/qa/KAN-49/qa-report.md`. KAN-49의 Dev PR(3a, 3b)을 PR마다 절로 더한다.

## PR 3a KAN-49 알림 칸·정하기 (PR #43, `agent/dev-KAN-49-1`, 중간 PR)

대상: Dev 커밋 7개(`b800781`부터 `2b0005b`까지), 리드의 G2 위임 결정 커밋 `ac3acc2`(`_fields_to_write`, spec 4.5 규칙 2·3.3 1행, 계획서 06:10 행), 리드의 main merge `2772d4b`(main `e4178eb`), QA 커밋 2개(`de41f0d`, `3068a54`), 리뷰 커밋. base main, 쌓지 않음. 범위 밖(지적하지 않음): 알림 보내기(6장 확인 작업, 알림 메시지, `GET /v1/reminders`, `ReminderRepository`, `REMINDER_CHECK_INTERVAL_SECONDS`, lifespan, `pytest_configure`)는 PR 3b, 해볼 만한 일은 PR 4, 화면은 KAN-48.

### 1. 결론

**merge 가능.** spec 3장(칸·상태 바뀜·검사 순서·상한·이어받기·서비스), 4장(도구 인자·결과·오류 코드·4.5 두 규칙·4.6 프롬프트), 5.1·5.2(`TodoOut` 두 칸, PATCH `remind_at`), 9.1(0007), 11장(`REMINDER_PENDING_MAX`)대로다. 주요 1건(R-1: 루프가 본 알림이 예정이 아니던 할 일을 루프가 완료하는 동안 API가 새 시각을 정하면 적용 뒤 `DONE` + `SCHEDULED`가 남아 3.1과 어긋남. 리드가 고친 4.5 규칙 2와 같은 종류의 빈틈)은 이 PR에서 고치고 테스트 4개를 더했다. 경미 2건(R-2 spec 14.1 행, R-3 테스트 설명문 위치)도 고쳤다. 차단 0, 사람 결정 항목 없음. 크기 393줄(400 안). D-4 중간 PR 조건을 채운다(merge는 리드).

**Dev 해석으로 spec을 고친 수: 2.** 둘 다 Dev가 PR 본문에 올린 질문을 리드가 G2 위임으로 정해 spec을 고친 것이다(변경 이력 2026-12-15 첫 줄: 4.5 규칙 2 "지금 값이 `SCHEDULED`면 시각이 달라도 `CANCELLED`", 3.3 1행 "`remind_at: null`과 함께 줘도 `REMIND_BOTH_GIVEN`"). Dev 혼자 spec을 고친 것은 0. 리뷰의 spec 정리는 R-1·R-2 두 줄(아래, Dev 해석이 아님).

### 2. 지적 목록

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 주요 | `app/application/harness/staging.py` `_fields_to_write` | spec 3.1 "`SCHEDULED`인 할 일은 언제나 `OPEN`", 3.2 "`SCHEDULED` → 완료 → `CANCELLED`", POL-52, 4.5 규칙 2(리드 결정 2026-12-15), 5.3 `upcoming`(3b) | 리드가 고친 규칙 2는 변경에 `reminder_state == CANCELLED`가 담겼을 때만 돈다. 루프가 할 일을 읽을 때 알림이 없거나 `SENT`·`MISSED`였다면 `complete`가 취소를 담지 않으므로(`status`·`completed_at`만), 루프 중 `PATCH /v1/todos/{id}`가 새 시각을 정하면(PATCH는 전송 표시와 상관없이 된다) 적용 뒤 `DONE` + `SCHEDULED`가 남았다. 확인 작업의 `claim`은 `status = 'OPEN'`이라 보내지는 않지만, 3b의 `upcoming`(`SCHEDULED` 전부)에 완료한 할 일이 계속 보인다. 리드가 막은 경우(규칙 2 글자대로일 때)와 결과가 같은 길이다. 고치기 전 새 테스트 3경우(알림 없음·`SENT`·`MISSED`)가 `SCHEDULED`로 실패함을 확인 | 고침 `f9c1b17`(+3/−1): 알림 칸 없이 `status`를 `DONE`으로 바꾸는 변경도 규칙 2를 탄다(지금 값이 `SCHEDULED`면 `CANCELLED`, 시각·대화는 지금 값). 알림 칸을 함께 담은 변경(같은 루프의 끄기)은 그대로 쓴다. 테스트 `tests/unit/test_staging.py::test_complete_cancels_reminder_set_by_api_during_loop`(3경우), `::test_complete_after_turning_off_in_same_loop_writes_off_over_api_time`, 리드 테스트 `test_set_then_complete_in_one_loop_leaves_no_scheduled_on_done`에 `remind_at == AT`(지금 값) 단언 추가. spec 4.5 규칙 2 문구와 6.6 표에 행 하나(Review 정리 R-1) |
| R-2 | 경미 | `docs/specs/KAN-47/spec.md` 14.1 | I-28, PR 본문 "spec과 다르게 한 점" 2 | `test_migrations.py::test_db_made_by_create_all_is_stamped_then_upgraded`가 0007 칼럼 4개와 인덱스를 지운 뒤 올리도록 준비가 바뀌었는데(ORM이 칼럼을 가지게 되어 `create_all`이 미리 만든다) 14.1 표에 없었다. 0006 때와 같은 꼴의 정당한 준비 바뀜이고 단언은 약해지지 않았다 | 고침 `b364fb9`: 14.1에 "준비만 바뀜" 행(Review 정리 R-2) |
| R-3 | 경미 | `tests/unit/test_todo_repository.py` `test_changing_only_remind_at_writes_all_four_reminder_columns` | 없음(정리) | 설명 문자열이 첫 문장 뒤에 있어 docstring이 아니었다 | 고침 `5263707` |
| R-4 | 제안 | `staging.py` 규칙 2 | spec 4.5 규칙 2 "알림이 없으면 알림 칸 4개만 빼고" | 알림이 없던 할 일에 한 루프에서 시각을 정하고 곧 완료하면, 적용 때 지금 값이 알림 없음이라 결과가 `CANCELLED`가 아니라 알림 없음(null)이다. 루프 밖 같은 순서(API로 정하고 대화로 완료)는 `CANCELLED`라 보이는 값이 다르다. 둘 다 3.1을 지키고 알림은 가지 않는다. spec이 글자로 정한 동작이라 고치지 않음 | 기록만 |

### 3. 문서 대조표

| spec | 결과 | 확인 |
| --- | --- | --- |
| 1장 결정 요약 | 맞음 / 해당 없음 | `todos` 칼럼 4개, 상태 넷 + null, 새 도구 없이 `add_todo`·`update_todo` 인자, PATCH `remind_at`, 입력은 시간대 필수 분 단위, 저장 UTC, API `Z`, 도구 `+09:00`. 보내기·`GET /v1/reminders`·`GET /v1/ideas`는 3b·4 |
| 2장 바뀌는 파일·의존 방향 | 맞음 | 바뀐 앱 파일은 표의 3a 몫뿐(`models.py`, `reminder_rules.py`, `todo_service.py`, `staging.py`, `todo_tools.py`, `system_prompt.py`, `routers.py`, `schemas.py`, `orm.py`, `repositories.py`, `0007`, `config.py`, `container.py`). `reminder_rules`는 표준 라이브러리 + `time_utils`·`domain`만 import. `tests/unit/test_architecture.py` 통과 |
| 3.1 칸·지킬 조건 | 맞음 (R-1 뒤) | `ReminderState` StrEnum 넷, `Todo` 칸 4개(기본 None), `REMINDER_FIELDS`. `remind_at is None ⇔ reminder_state is None`: `_set_reminder`가 넷을 함께 바꾸고(끄기는 넷 모두 None), 완료는 상태만 `CANCELLED`, 저장소는 넷을 읽고 씀. `SCHEDULED ⇒ OPEN`: 정하기는 `DONE`이면 `REMINDER_ON_DONE`, 완료는 `CANCELLED`, 모아 둔 변경은 규칙 2(리드 결정 + R-1). `fired_at`은 정하기·끄기에서 None, 완료 취소는 지금 값(예정이면 None) 그대로라 `SENT`·`MISSED`에서만 값이 있음(3a에는 `SENT`·`MISSED`를 만드는 코드가 없음) |
| 3.2 상태 바뀜 | 맞음 | 정하기(어느 상태든 → `SCHEDULED`, `fired_at` None, 대화 = 도구면 그 대화·API면 None), 끄기(넷 None, W-10, 없어도 오류 없음), 완료(`SCHEDULED`만 `CANCELLED`, 시각 그대로), 지우기(할 일과 함께, W-11), 제목·기한·반복 수정은 알림 칸 그대로(Dev·QA 테스트) |
| 3.3 검사 순서·메시지 | 맞음 | 순서 1 둘 다 줌(`null` 끄기와 함께여도, `remind_in_minutes: null`만이면 주지 않음, 변경 이력) → 2 형식(문자열·40자·정규식 `[0-9]`만·`fromisoformat` 실패) → 3 초·소수 초 → 4 몇 분(bool 거절, 1~525600) → 5 `<= now`(메시지에 KST 지금 분까지) → 6 `> now + 365일`. 메시지 문장 표와 글자 같음. 어떤 오프셋이든 UTC로. 경계(`now` 정각 거절, `now + 365일` 받음, 초 30 버림)는 Dev 단위·QA 인수 |
| 3.4 상한 | 맞음 | `uow.todos.list(user, OPEN)`에서 `SCHEDULED`이고 이 할 일이 아닌 것을 셈(새 SQL 없음), `>= REMINDER_PENDING_MAX`면 `REMINDER_LIMIT`(숫자는 설정값). 이미 `SCHEDULED`인 할 일의 시각 바꾸기는 됨. 모아 둔 변경 위에서도 같은 코드: `StagedTodos.list`가 DB 행에 루프의 바뀐 값(`_current`)과 추가(`_adds`)를 겹쳐 돌려주므로 루프 안 추가·완료가 셈에 들어간다(`test_limit_counts_staged_reminders`). 51개 경합은 spec대로 막지 않음(SQ-1, 아래 위험) |
| 3.5 반복 이어받기 | 맞음 | `offset = remind_at(KST) − old.due KST 00:00`, `next.due KST 00:00 + offset`, UTC 저장. `new > now`이고 상한 안일 때만(W-5). 완료한 회차는 이미 `DONE`으로 저장돼 셈에서 빠짐. `SENT`·`MISSED`도 이어받음, 알림 없으면 안 이어받음. 대화는 `old`의 대화. 같은 할 일을 다시 완료하면 멱등 분기(`DONE`이면 바로 돌려줌)라 다음 회차·이어받기가 두 번 생기지 않음(AC3-3). 음수·양수·연 넘김 단위 테스트, `AC21-6` 예시 인수 테스트 |
| 3.6 `TodoService` | 맞음 | `add`: 제목 → 기한 → 반복 → 기한·규칙 맞춤 → 알림 시각 → 상한. `update`: `NO_CHANGES`(알림 포함 모두 없음) → 제목 → 기한 → 반복 → 알림 시각(둘 다 줌 포함) → **찾기** → `REPEAT_ON_DONE` → `REMINDER_ON_DONE`(끄기는 됨) → 상한 → 기존 기한·규칙 맞춤 → 값 적용(알림은 마지막). 형식 오류가 404보다 먼저(Dev·QA). `complete`·`delete`는 3.2대로 |
| 4.1 인자 | 맞음 | 스키마(`add_todo` `remind_at` string, `update_todo` string/null, `remind_in_minutes` integer 1~525600)와 설명 문장이 표와 글자 같음, 두 도구 설명 끝에 " 알림 시각을 정하거나 끌 수 있다.". 키가 있으면 null도 넘김(`update_todo`), `reminder_conversation_id=ctx.conversation_id`(승인 실행이면 승인 요청의 대화) |
| 4.2 결과 | 맞음 | `todo_to_dict`에 `remind_at`(KST `+09:00` ISO)·`reminder_state`, 대화 id·보낸 시각 없음. `complete_todo`의 `next`도 같은 함수라 이어받은 알림이 보임 |
| 4.3 도구 오류 코드 | 맞음 | 일곱 코드 모두 `TodoValidationError(tool_code, message)`(32자 안), 실행기 기존 처리, 할 일 바뀌지 않음, 활동 기록 결과 코드(QA `AC21-3`) |
| 4.4 판단·하네스 | 맞음 | `DECISIONS`·`TOOL_LABELS` 그대로(`test_tool_labels.py` 그대로 통과). 사용자 없는 턴은 묻기, 승인 실행 시각 기준 `REMIND_AT_IN_PAST`(QA `test_ac21_3_unattended_approval_checks_time_at_approval`) |
| 4.5 규칙 1 (한 덩어리) | 맞음 | `UPDATABLE_FIELDS`에 넷, `StagedTodos.save`가 하나라도 바뀌면 넷 모두 담음. 적용 때 `SqlTodoRepository.save`도 넷을 함께 씀(아래 SQ-1). Dev 단위·QA 인수(루프 중 `SENT` 위에 새 시각·끄기) |
| 4.5 규칙 2 (취소는 예정일 때만) | 맞음 (리드 결정 + R-1) | 리드 변경 확인: 취소를 담은 변경은 지금 값이 `SCHEDULED`면 `reminder_state`만 `CANCELLED`로 쓰고(시각·대화·`fired_at`은 지금 값), `SENT`·`MISSED`·없음이면 알림 칸을 빼고 `DONE`·완료 시각만 쓴다. 묶음은 건너뛰지 않는다. 저장소 `save`는 상태가 바뀌었으므로 넷을 지금 값으로 함께 써서 덩어리 규칙과도 맞다. 한 루프에서 정하고 완료(같은 `UpdateOp`에 합쳐져 `CANCELLED`)도 3.1을 지킨다. 빈틈 하나(취소를 담지 않은 완료)는 R-1. `StagedUnitOfWork.reminders`는 `RuntimeError` |
| 4.6 프롬프트 | 맞음 | 다섯 줄이 글자 그대로 삭제 승인 줄 바로 다음, 날짜 말고 바뀌는 값 없음(캐시 규칙 유지, `test_time_and_prompt.py` 조각 확인) |
| 5.1 `TodoOut` | 맞음 | `remind_at` UTC `Z`(`_iso_utc`)·`reminder_state`, 목록·PATCH·브리핑·다가오는 일 모두(Dev·QA) |
| 5.2 PATCH | 맞음 | `UpdateTodoIn.remind_at: str \| None`, `model_fields_set`으로 키 구분, 대화는 None. 200 정하기·끄기(없어도 200)·제목과 함께(한 트랜잭션), 400 `INVALID_REQUEST`(형식·초·지난 시각·365일·숫자 본문·`DONE`·상한), 404(다른 사용자·없음), 형식이 404보다 먼저. `remind_in_minutes`는 모르는 필드로 무시 |
| 5.5 에러·정책서 8장 | 맞음 | 새 에러 코드 없음. 정책서 8장 `INVALID_REQUEST` "언제" 칸에 "알림 시각 (POL-50, 2026-12-15 추가)"와 변경 이력(17.2 기획 변경 제안, G2 승인분). 화면 문구 그대로 |
| 6장 | 해당 없음 | PR 3b |
| 9.1 칼럼·0007 | 맞음 | `remind_at`·`reminder_fired_at` `DateTime`(ORM `UtcDateTime`, tz 없는 UTC 저장), `reminder_state` `String(10)`, `reminder_conversation_id` `String(36)`(FK 없음), 모두 NULL. 인덱스 `ix_todos_reminder_due (reminder_state, remind_at)`. revision `0007_todo_reminder`, down_revision `0006_message_usage`(0006 파일의 revision과 같음, head 하나). downgrade는 인덱스를 지운 뒤 `batch_alter_table`로 칼럼 4개(0004 방식). 테스트: 0006 DB → 0007(기존 행 null, 인덱스 칼럼 순서, ORM과 차이 없음), 왕복(행 유지, 다시 올려도 차이 없음), `create_all` DB 표시 |
| 9.2 저장소 | 맞음 | `_to_todo`·`add`·`save`가 넷을 읽고 씀. `ReminderRepository`·`active`는 3b |
| 10장 시계·시간대 | 맞음 | "지금"은 모두 주입 시계, KST 변환은 `time_utils.KST`(3.3 메시지, 3.5, 4.2) |
| 11장 환경 변수 | 맞음 | `reminder_pending_max: int = Field(default=50, ge=1)`, `.env.example`에 주석과 함께, `container.py` 한 줄. `REMINDER_CHECK_INTERVAL_SECONDS`는 3b |
| 12장 로그 | 맞음 | 새 로그 줄 없음(3b 몫). 제목·시각 값이 로그에 들어가는 길 없음. 요청 로그는 기존 그대로 |
| 14장 매핑 (3a 몫) | 맞음 | `AC21-1`(도구·목록), `AC21-3`, `AC21-4`(취소 상태), `AC21-6`, `AC21-7`, `AC21-9`(정하기·끄기·404): QA 인수 81개(`tests/acceptance/test_ac21_reminder_set.py` 76, `test_ac21_reminder_staging.py` 5). Then을 그대로 본다(도구 결과 칸, API 값, 상태, 할 일 그대로, 활동 기록). 건너뛰기·xfail 없음. 파일 이름은 14장의 `test_ac21_reminders.py`가 아니라 `test_ac21_reminder_set.py`(QA 보고서 4장, 리드 지시. 3b가 14장 이름을 씀). "Dev 필수 단위 테스트"의 3a 몫(`reminder_rules` 전 행, 3.5, `staging` 두 규칙, 마이그레이션)은 모두 있음 |
| 14.1 기존 테스트 영향 | 맞음 (R-2 뒤) | `test_todos.py`·`test_todo_update_delete.py` 칸 집합, `test_migrations.py` HEAD, `test_time_and_prompt.py` 조각 더하기, 도구 이름 집합·`test_tool_labels.py` 그대로. 표에 없던 `create_all` 준비 바뀜은 R-2. `Settings(...)` 26곳 줄은 3b(`pytest_configure`) 몫 |
| 15장 PR 분할 | 맞음 (커밋 순서 작은 차이) | 3a 열 그대로. 커밋 경계 6개(모델·rules / 저장소·0007 / 서비스 / staging / 도구·프롬프트 / API). `TodoOut` 두 칸을 "API·스키마"가 아니라 "도구·프롬프트" 커밋에 둔 것은 기존 인수 테스트(`test_ac10_1_briefing_api_has_same_counts_as_tool`, 도구 결과와 API 응답 비교)가 중간 커밋에서 깨지지 않게 한 것이라 받아들인다(spec 고칠 것 없음, 커밋 단위는 순서 안내). Allure `AC21 → KAN-49`는 2장 표가 정한 줄(`AC19 → KAN-47`은 PR 4) |
| **크기** | **맞음 (400 안)** | 테스트를 뺀 `app/` 변경 **393줄**(추가 375, 삭제 18, `git diff --numstat origin/main...HEAD -- app/`; Dev·리드 391 + 리뷰 R-1 2). spec 15장 3a 예상 약 306줄의 1.28배. D-9 400 안이라 예외가 필요 없다. 초과분은 `todo_service.py` 112(예상 70: 검사 순서 분기, 상한·이어받기 도우미, 설명문), `todo_tools.py` 43(예상 30: 스키마 설명 문장), PR 본문에 커밋 경계가 있다 |
| 16장 W-1부터 W-11까지 | 맞음 (3a 몫) | W-1(`remind_in_minutes`), W-2(365일), W-3(초 거절), W-4(`DONE`에 정하기 거절, 끄기 됨), W-5(이어받기 지났거나 상한이면 없음), W-10(끄기 = null), W-11(지우면 함께). W-6부터 W-9까지는 3b |
| 17.1 SQ-1 | 맞음 (3a 몫) | 아래 "운영 PostgreSQL에서의 저장(SQ-1)" |

#### 운영 PostgreSQL에서의 저장 (SQ-1, 지시 초점)

- `SqlTodoRepository.save`는 같은 세션에서 읽은 행(`session.get`, 식별 맵)과 도메인 값을 알림 칸 넷에 대해 비교해 **하나라도 다르면 넷 모두** 값을 넣고 `flag_modified`로 UPDATE에 넣는다. 비교 대상 `remind_at`은 양쪽 모두 tz 있는 UTC(`UtcDateTime.process_result_value`, 서비스가 만든 값)라 naive/aware 차이로 늘 "다름"이 되는 일은 없다(라운드트립 테스트 `found.remind_at.tzinfo is not None`).
- 그래서 `TodoService.update`의 정하기·끄기(새 시각, 상태가 바뀜), `complete`의 취소, 모아 둔 변경 적용(규칙 1·2)은 모두 넷을 함께 쓴다. 다른 프로세스가 그사이 `SENT`로 바꿔도 "`SENT` + 새 시각"이 남지 않는다(Dev `test_changing_only_remind_at_writes_all_four_reminder_columns`가 실제 UPDATE 문에 네 칼럼이 다 있음을 본다).
- 제목만 고치면 알림 칸은 비교에서 같으므로 UPDATE에 들어가지 않는다(`test_title_only_change_does_not_touch_reminder_columns`가 UPDATE 문에 `remind`가 없음을 본다). 그래서 다른 프로세스가 쓴 `SENT`를 이전 값으로 덮지 않는다. 같은 시각을 다시 정하는 요청은 비교가 같아 쓰지 않을 수 있지만, 정하기는 `remind_at > now`를 요구하고 확인 작업은 `remind_at <= now`만 잡으므로 그 시각이 그사이 `SENT`가 될 수 없다.
- 남는 것(3b·후속): PostgreSQL READ COMMITTED에서 API·대화의 **완료**가 읽은 뒤(지금 값 `SCHEDULED`) 확인 작업이 `SENT`를 커밋하면, 완료의 UPDATE가 `CANCELLED`로 덮는다(메시지는 갔는데 상태는 취소). 3a에는 `SENT`를 쓰는 코드가 없어 지금은 생기지 않는다. spec 17.1 SQ-1이 `SELECT … FOR UPDATE`를 후속 티켓으로 둔 범위다. 아래 위험 1.

#### 정책서 확인

POL-17(새 로그 없음, 제목·시각을 남기지 않음), POL-18(저장 UTC, API `Z`, 도구 KST), POL-25(PATCH로 알림 시각을 정하거나 끔, 바꿀 값이 없으면 400, `DONE`도 끄기는 됨), POL-50(시각 하나, 쓰기·허용, 지난 시각은 대화에서 다시 묻고 API는 400, 상한 50), POL-52(완료하면 취소·시각 그대로, 지우면 함께 없어짐, 반복은 간격을 이음, 사용자 없는 턴 아님은 3b), 8장 `INVALID_REQUEST`(위) 맞음. 남의 할 일은 PATCH 404·도구 `TODO_NOT_FOUND`(QA `AC21-9`). 비밀값·AI 모델 이름 없음(diff 검색 결과 없음).

체크리스트 6장: 화면 변경 없음(I-16·I-21 해당 없음, CI `ui` 207 통과로 기존 화면 기대 그대로 확인). 새 정렬 없음, uuid `id`로 순서를 정하는 새 정렬 없음(기존 `(created_at, id)` 그대로, I-31). 측정 테스트 변경 없음(I-22). 쌓인 PR 아님(base main, main `e4178eb`가 이미 들어 있음). main 워크플로 최근 결과(I-27): CI·deploy 모두 성공(`e4178eb`), 실패 없음.

### 4. QA spec 질문·하네스 요청 처리

- QA spec 질문: 0건. QA가 적은 메모 둘은 확인했다. (1) 14장의 인수 파일 이름(`test_ac21_reminders.py`)과 다른 `test_ac21_reminder_set.py`: 리드 지시이고 3b가 14장 이름을 쓰면 되므로 spec을 고치지 않는다. (2) CLAUDE.md 3장 "리마인더" 행의 예전 문장: QA 커밋에서 이미 새 결정에 맞춤, 리뷰가 R-1 한 문장을 더함.
- Dev 질문 2건(PR 본문 3·4): 리드가 G2 위임으로 결정(계획서 06:10 행, spec 변경 이력 2026-12-15). 리뷰는 리드의 코드·테스트를 확인했고(위 4.5 규칙 2 행), 같은 종류의 빈틈 하나를 R-1로 고쳤다. 사람 결정 아님.
- Dev 다른 점: `TodoOut` 커밋 순서(15장 행, 받아들임), `test_migrations` 준비 바뀜(R-2로 14.1에 행), Allure `AC21` 줄(2장 표대로), `StagedUnitOfWork.reminders`를 3a에 둠(4.5 문장대로).
- 하네스 요청: 0건. QA 메모("`SENT`·`MISSED`를 직접 만들 때 `reminder_fired_at`도 넣어야 3.1에 맞음")는 코드로 확인했다(`SENT`·`MISSED`를 만드는 코드는 3b, 3a의 어떤 검사도 `fired_at`을 요구하지 않지만 3b의 `fired` 목록은 `reminder_fired_at`으로 거른다). `CLAUDE.md` "알림 있는 할 일 직접 넣기" 줄은 이미 `todo.reminder_state = ReminderState.SENT; uow.todos.save(todo)`를 적고 있어, 3b 전 임시 방법이라 그대로 둔다. 3b 리뷰에서 `run_due()`로 바꿔 적는다.

### 5. 남은 위험, merge 전에 사람이 볼 것

1. **운영 PostgreSQL 경합(SQ-1 후속).** 확인 작업(3b)이 생기면 READ COMMITTED에서 (가) API·대화의 완료가 확인 작업이 막 쓴 `SENT`를 `CANCELLED`로 덮을 수 있고, (나) 같은 사용자의 API와 대화가 동시에 정하면 보내기 전 알림이 51개가 될 수 있다. spec 17.1 SQ-1이 후속 티켓으로 둔 범위인데 아직 Jira 키가 없다. 3b merge 전(또는 3b 안에서 완료 UPDATE를 `reminder_state = 'SCHEDULED'` 조건부로) 후속 티켓을 만들지 리드가 정할 것.
2. 모아 둔 변경의 경합은 SQLite 파일 DB에서 "LLM 마지막 단계에서 막아 두기"(QA)와 직접 DB 쓰기(Dev·리뷰 단위)로만 재현했다.
3. 3b 전에는 알림이 정해지기만 하고 가지 않는다. 사용자에게 열린 화면이 없어 문제없다(spec 15장).
4. Confluence·Notion의 spec 사본은 이번 변경 이력(리드 결정, R-1, R-2)을 아직 반영하지 않았다. merge 뒤 리드가 사본을 맞춘다.

### 6. G5 보고

- 결론: merge 가능. 고친 지적 3(R-1 주요, R-2·R-3 경미), 남은 지적 0(R-4 제안 기록만), 사람 결정 없음.
- merge: 중간 PR(D-4), 리드가 squash merge. 제목 `KAN-49: Reminder fields and setting reminders (PR 3a) (#43)`.
- merge 뒤: PR 3b(`agent/dev-KAN-49-2`)를 main에서 시작(6장, 5.3, 9.2 `ReminderRepository`·`active`, 확인 작업·lifespan, `pytest_configure`, `REMINDER_CHECK_INTERVAL_SECONDS`), PR 4(KAN-47)는 3b와 독립. Jira KAN-49는 3b까지 열어 둔다. 위험 1의 후속 티켓 여부.

### 7. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/43 |
| 리뷰 전 CI (QA 커밋 `3068a54`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49403163463 (`test`, `ui`, `allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49403163467 (`build` success) |
| 리뷰 수정 커밋 CI (`5263707`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49408731884 (`test` 1376 passed·3 skipped, 커버리지 99.44%, perf 1 passed, `ui` 207 passed, `allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49408731816 (`build` success). 이 보고서를 더한 커밋의 CI도 다시 확인 |
| 테스트 리포트 | 위 실행의 artifact `allure-report`(14일), PR 요약 댓글. `AC21` → KAN-49 |

로컬 실행(리뷰 커밋 `5263707`): `uv run pytest -q -m "not ui and not perf"` → **1376 passed, 3 skipped**, 208 deselected(QA 시점 1372 + 리뷰 4). `ruff check`·`ruff format --check` 통과.

## PR 3b KAN-49 알림 보내기·확인 작업 (PR #46, `agent/dev-KAN-49-2`, 중간 PR)

대상: Dev 커밋 5개(`5524159`부터 `659c4d0`까지, G2 위임 결정 구현 `838b14f` 포함), QA 커밋 2개(`6cd9e34`, `5fe63e8`), 리뷰 커밋. base main `0e05d73`, 쌓지 않음. 범위 밖(지적하지 않음): `GET /v1/reminders`(5.3)는 크기(D-9)로 PR 3c, 해볼 만한 일은 PR 4, 화면은 KAN-48.

### 1. 결론

**merge 가능.** spec 6장(확인 한 번, 늦은 알림·놓침, 대화 고르기, 문장, 확인 작업, 경합), 9.2(`ReminderRepository`·`DueReminder`·`SendLeaseRepository.active`), 11장(`REMINDER_CHECK_INTERVAL_SECONDS`), 12장 로그대로다. 리드의 G2 위임 결정(계획서 07:52 행, spec 6.6 마지막 행, 17.1 SQ-1)은 코드와 테스트에 맞게 들어갔고, 리뷰가 실제 PostgreSQL 16(READ COMMITTED)에서 두 세션으로 다시 확인했다(아래 "운영 PostgreSQL 경합"). 주요 1건(R-1: 로컬 확인 스크립트의 메모리 SQLite 앱에서 확인 작업 스레드가 요청과 연결 하나를 같이 써 요청이 500이 될 수 있음)과 경미 2건(R-2: spec 15장 분할 표에 3c가 없음, R-4: 리뷰 커밋 CI에서 흔들린 기존 화면 테스트)은 이 PR에서 고쳤다. 차단 0, 사람 결정 항목 없음. 크기 348줄(400 안, 5.3을 3c로 나눈 뒤). D-4 중간 PR 조건을 채운다(merge는 리드).

**Dev 해석으로 spec을 고친 수: 0.** 이 PR의 spec 변경은 리드의 G2 위임 결정 1건(6.6 행, 17.1 SQ-1, 변경 이력)과 리뷰 정리 1건(R-2, 15장 분할 표에 3c)이다. Dev가 혼자 spec을 고친 것은 없다. `RunResult.sent`가 늦은 알림을 포함하는 것은 6.1 결과 칸 이름과 14장 "합계 `sent == 1`"에 맞춘 읽기라 spec을 고치지 않았다.

### 2. 지적 목록

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 주요 | `scripts/check_llm.py` `build_app`, `app/main.py` `_lifespan` | spec 6.5(간격 > 0이면 lifespan이 시작), 11장 기본 15, `docs/HANDOFF.md` 4-1(사람이 로컬에서 돌리는 확인 스크립트) | 확인 스크립트는 `.env`를 읽어 메모리 SQLite(`StaticPool`, 연결 하나)로 앱을 만들고 `with TestClient(app)`로 연다. 이제 lifespan이 확인 작업 스레드를 시작하므로(`.env.example`을 복사한 `.env`는 15초) 작업 스레드의 `BEGIN`·롤백이 요청 스레드와 같은 연결에서 섞인다. 리뷰 재현(메모리 SQLite, 간격 0.001초, `POST /v1/conversations` 300번): 요청 4번이 500 `INTERNAL_ERROR`(`OperationalError`), 작업 오류 55번. 15초 간격이면 드물지만 시작 직후 첫 확인과 첫 요청이 겹치고, 사람이 실제 모델 비용을 들여 돌리는 확인이 까닭 없이 실패할 수 있다. Dev도 같은 오류를 테스트에서 만나 파일 SQLite로 옮겼다(PR 본문) | 고침 `12a24e1`: 스크립트의 기본 설정에 `reminder_check_interval_seconds=0`(스크립트는 알림을 쓰지 않음). 테스트 `tests/unit/test_check_llm.py::test_default_app_turns_reminder_job_off`(환경 변수가 15여도 0, `TestClient`를 열어도 `reminder-job` 스레드 없음). 고치기 전 실패 확인. spec 6.5는 그대로(서버는 간격 > 0이면 시작) |
| R-2 | 경미 | `docs/specs/KAN-47/spec.md` 15장 | D-9, I-29, 15장 커밋 단위 | 3b가 5.3을 크기로 나눴는데 15장 표는 3b에 5.3과 `AC21-1`(다가오는 알림)을 두고 있었고, 화면 6b의 선행 PR도 "3b"였다(KAN-48 spec 18.1 6b 행 "PR 3b(`/v1/reminders`)"). 다음 PR과 6b merge 순서를 잘못 읽을 수 있다 | 고침(리뷰 문서 커밋): 15장 표에 "2-1 PR 3c" 행(5.3, `AC21-1`·`AC21-4`·`AC21-5`의 `GET /v1/reminders` 확인), 3b 행에서 5.3을 빼고 "3c로 나눔", "이후" 행에 3c와 KAN-48 18.1 읽는 법, 커밋 단위 줄, 변경 이력 "Review 정리(R-2)". KAN-48 spec은 PR 6a가 같은 파일을 고치는 중이라 건드리지 않았다(G5 보고에 적음) |
| R-3 | 제안 | `app/application/reminder_service.py` `_conversation` | spec 6.3-3, SQ-3(파드마다 확인 작업) | 운영 PostgreSQL에서 파드 둘이 **같은 사용자의 다른 알림** 둘을 동시에 보내고 그 사용자에게 대화가 없으면, 두 트랜잭션이 각각 "새 대화"를 만들 수 있다(같은 알림은 `claim`이 막는다). 메시지 seq 충돌은 같은 대화일 때만 생기고 `SeqConflictError` 다시 하기가 받는다. 알림은 한 번씩만 가므로 POL-51은 지킨다. spec이 정하지 않은 드문 경우라 고치지 않음 | 기록만 |
| R-4 | 경미 | `tests/ui/test_ac20_design.py::test_ac20_5_narrow_everything_works` | 체크리스트 7번(push마다 CI 확인, 실패하면 고침) | 보고서 커밋 `5c99c25`(문서만)의 CI `ui`에서 이 기존 화면 테스트(KAN-48 5c)가 `once.bounding_box()`가 `None`이라 실패했다(206 passed, 1 failed). 바로 앞 커밋 `ac7dfbe`에서는 통과. 승인 버튼이 그려지기 전에 크기를 재는 시각 경합이고, 이 PR은 화면을 바꾸지 않으며 화면 테스트에서 확인 작업은 꺼져 있다 | 고침: 재기 전에 `expect(once).to_be_visible()`(기다림만 더함, 단언은 그대로). 같은 파일을 고치는 PR 6a의 변경 구간(뒤쪽 추가)과 겹치지 않는다 |

### 3. 문서 대조표

| spec | 결과 | 확인 |
| --- | --- | --- |
| 1장 결정 요약 | 맞음 / 해당 없음 | 간격 작업이 알림마다 쓰기 트랜잭션 하나에서 조건부로 잡고 같은 트랜잭션에 메시지 저장. `role = notice`, 늦은 알림 5분·24시간. `GET /v1/reminders`는 3c, `/v1/ideas`는 PR 4 |
| 2장 바뀌는 파일·의존 방향 | 맞음 | 바뀐 앱 파일은 표의 3b 몫(`ports.py`, `reminder_service.py`, `notices.py`, `repositories.py`, `jobs/reminder_job.py`, `config.py`, `container.py`, `main.py`) + `jobs/__init__.py`. `routers.py`·`schemas.py`의 5.3 몫은 3c. `reminder_service`는 `app.application`·`app.domain`만 import, 작업 스레드는 inbound 어댑터. `test_architecture.py` 통과 |
| 3.2 상태 바뀜 (3b 몫) | 맞음 | `SCHEDULED` → `SENT` + 메시지 1개(24시간 이하), → `MISSED`(24시간 초과, 메시지 없음), `fired_at` = 판단 시각 둘 다. 보낼 때의 제목(`claim` 뒤 같은 트랜잭션에서 `todos.get`). 할 일 상태·제목·기한은 바꾸지 않음 |
| 6.1 확인 한 번 | 맞음 | ① 읽기 UnitOfWork에서 `due(now, 100)`(`SCHEDULED`·`OPEN`·`remind_at <= now`, `remind_at`·`id` 오름차순). ② 알림마다 `uow_factory(write=True)`: `t = clock.now()` → 24시간 초과면 `claim(MISSED)`·커밋 → `send_leases.active`면 롤백·미룸 → `claim(SENT)` 0행이면 건너뜀 → 지금 제목 → 대화 → `role=NOTICE` 메시지(`seq = next_seq`, `created_at = t`) → `touch`·`set_conversation` → 커밋. 순서가 spec ②-1부터 ②-9까지와 같다(놓침이 미룸보다 먼저). `claim`은 조건 넷(`id`, `SCHEDULED`, 같은 `remind_at`, `OPEN`)의 UPDATE 하나, `rowcount == 1`. `SeqConflictError`(메시지 `add`의 `IntegrityError`)면 그 트랜잭션을 롤백하고 한 번만 다시, 또 실패하거나 다른 예외면 로그·`failed`·다음 알림. 결과 `RunResult(sent, late, missed, deferred, skipped, failed)` |
| 6.2 늦은 알림·놓침 | 맞음 | `late = t − remind_at`, `late > 24시간` → `MISSED`, `late >= 5분` → 늦은 문장, 경계 정확히 5분은 늦은 알림, 정확히 24시간은 보냄(W-7). Dev 6경우·QA 4m59s·5m·1h·23h59m·24h·24h1s·24h1m·3d |
| 6.3 대화 | 맞음 | 정해 둔 대화가 그 사용자의 것으로 있으면 그 대화(`conversations.get(id, user_id)`), 아니면 `conversations.list(user_id, 1, 0)`(마지막 메시지 시각 내림차순), 없으면 같은 트랜잭션에서 "새 대화"(`created_at = last_message_at = t`). 남의 대화에는 남기지 않음(QA). 보낼 때 정함(W-9) |
| 6.4 문장 | 맞음 | `알림: {제목}`, `늦은 알림: {제목} ({M}월 {D}일 {HH}:{MM} 알림)`(KST, 월·일 앞 0 없음, 시·분 두 자리). `role = notice`라 `MessageOut.ai_generated`는 `role is ASSISTANT`로 false, `CONTEXT_ROLES = (USER, ASSISTANT)`라 LLM 맥락 밖, `count_user_messages`는 `role = user`만(한도 밖). LLM·도구·하네스 루프·활동 기록을 지나지 않음(POL-52) |
| 6.5 확인 작업 | 맞음 (R-1 뒤) | `ReminderJob`: 데몬 스레드 `reminder-job`, 시작하면 바로 한 번, 그 뒤 `Event.wait(interval)`, `run_due` 예외는 `reminder job error reason=<클래스>`만 남기고 계속, `stop()`은 이벤트 + `join(5)`. `create_app`의 `lifespan`이 간격 > 0일 때만 시작하고 `finally`에서 정지. 테스트: `pytest_configure`가 `REMINDER_CHECK_INTERVAL_SECONDS=0`(setdefault, `Settings(...)` 직접 만들기도 환경 변수를 읽어 꺼짐, `.env`보다 환경 변수가 먼저), 작업 스레드는 가짜 서비스 단위 테스트와 lifespan 시작 테스트(파일 SQLite)에서만 돈다. 메모리 SQLite 확인 스크립트는 R-1 |
| 6.6 경합 | 맞음 | 표의 행마다: 확인 둘(조건부 `claim`, 파일 SQLite `Barrier` Dev 1·QA 4), 확인과 API 수정(①·② 사이 새 시각·끄기·완료·지우기 → `skipped`, Dev `_HookedFactory`·QA `BeforeFirstWrite`), 대화 턴과의 경합(전송 표시 → 미룸, QA는 실제 턴을 LLM에서 막아 둔 채 확인), 확인 중 지우기, 마지막 행(G2 결정)은 아래 "운영 PostgreSQL 경합" |
| 9.2 저장소 | 맞음 | `SqlReminderRepository.due`·`claim`·`set_conversation`(Core UPDATE, `synchronize_session=False`), `SqlSendLeaseRepository.active`(사용자의 표시가 있고 `expires_at > now`, `holds`와 같은 꼴, 만료 시각과 같으면 보냄). `DueReminder(todo_id, user_id, remind_at, conversation_id)`. `TodoRepository.save`는 "같은 세션에서 읽은 행"과 비교(아래) |
| 10장 시계 | 맞음 | 판단 시각은 주입 시계, 문장 KST는 `time_utils.KST` |
| 11장 환경 변수 | 맞음 | `reminder_check_interval_seconds: float = Field(default=15, ge=0)`(정수 기본, 소수도 받음: 단위 테스트가 0.01초), `.env.example`에 주석과 함께. 비밀값·모델 이름 없음 |
| 12장 로그 | 맞음 | `reminder sent todo=<id> late=<true\|false>`, `reminder missed todo=<id>`, `reminder deferred todo=<id> reason=send_in_progress`(INFO), `reminder send failed todo=<id> reason=<클래스>`(WARNING), `reminder run sent= missed= deferred= skipped= failed=`(하나라도 0이 아닐 때만, `sent`는 늦은 알림 포함), `reminder job error reason=<클래스>`(WARNING). 제목·문장·예외 메시지 없음(Dev `test_logs_ids_and_counts_only`, QA 로그 2개, 작업 테스트 `"boom" not in caplog.text`) |
| 13장 비기능 | 맞음 | 15초마다 인덱스(`ix_todos_reminder_due`) 질의 하나 + 보낼 알림마다 쓰기 트랜잭션 하나. 성능 테스트 변경 없음(I-17·I-22) |
| 14장 매핑 (3b 몫) | 맞음 | `AC21-2`(그 대화에 1개, `SENT`, `ai_generated == false`, LLM 호출 수·`count_user_messages` 그대로, 동시 `Barrier`), `AC21-4`(완료·지운 할 일 메시지 없음), `AC21-5`(23h59m·24h 늦은 알림, 24h1m `MISSED`, 시작 확인 2초 안), `AC21-9`(가장 최근 대화, 없으면 "새 대화", `reminder_conversation_id` 채움): QA 인수 65개(`tests/acceptance/test_ac21_reminders.py` 52, `test_ac21_concurrency.py` 13)가 Then을 그대로 본다. 14장 파일 이름 그대로. 건너뛰기·xfail 없음. `AC21-1` `upcoming`, `AC21-4`·`AC21-5`의 `GET /v1/reminders` 확인은 3c(R-2). "Dev 필수 단위 테스트"의 3b 몫(`notices` 6.4 문장, `run_due` 6.2 경계, `SeqConflictError` 다시 하기)은 모두 있음 |
| 14.1 기존 테스트 영향 | 맞음 | `Settings(...)` 직접 만드는 테스트는 코드 수정 없이 `pytest_configure`로 꺼짐. 기존 테스트 기대 바뀜 없음 |
| 15장 PR 분할 | 맞음 (R-2 뒤) | 15장 3b 커밋 순서의 앞 셋(포트·저장소 → ReminderService·문장 → 확인 작업·lifespan) + G2 결정 커밋 + 문서 커밋. 넷째 경계(5.3)에서 나눔. 3b가 5.3에 기대는 것은 없다: 5.3은 읽기 경로이고 3b 코드는 `overview`·`ReminderOut`·라우터를 쓰지 않는다. 3c가 3b에 기대는 것(`reminder_fired_at`·`reminder_conversation_id`를 채우는 `run_due`, `SENT`·`MISSED`)은 이 PR에 있다 |
| **크기** | **맞음 (400 안)** | 테스트를 뺀 `app/` 변경 **348줄**(추가 342, 삭제 6, `git diff --numstat origin/main...HEAD -- app/`, 리뷰 수정은 `scripts/`라 0줄). spec 15장 3b 예상 약 329줄은 5.3(라우터·스키마 45줄 + 서비스 `overview`)을 담은 값이고, 5.3을 빼면 예상보다 크다. 초과분은 G2 결정(`repositories.py` `_cancel_if_scheduled`·읽은 행 붙잡기 약 45줄, spec 예상 밖)과 `reminder_service.py` 137(예상 120: 다시 하기·로그). PR 본문에 5.3까지 담으면 약 458줄(G2 결정 없이도 약 413)이라 나눈 이유와 커밋 경계가 있다. D-9 기준 맞음 |
| 16장 W-6·W-7·W-8·W-9·W-12·W-16 | 맞음 | W-6(꺼졌던 경우 말고도 5분 이상이면 늦은 문장), W-7(24시간 정각 보냄), W-8(전송 표시가 살아 있으면 미룸, 만료 시각 = now면 보냄, 24시간 초과는 표시와 상관없이 `MISSED`), W-9(보낼 때의 가장 최근 대화, "새 대화"), W-12(LLM 맥락 밖, QA 다음 턴 LLM 메시지 확인), W-16(`touch`로 대화 목록 맨 위) |
| 17.1 SQ-1 (G2 결정), SQ-3 | 맞음 | 아래. SQ-3 파드마다 확인: 조건부 `claim`으로 한 번(R-3은 대화 만들기만) |

#### 운영 PostgreSQL 경합 (G2 위임 결정, 지시 초점)

코드 확인:

- **잡기**: `claim`은 `UPDATE todos SET reminder_state=:to, reminder_fired_at=:t WHERE id=:id AND reminder_state='SCHEDULED' AND remind_at=:read AND status='OPEN'` 하나이고 `rowcount == 1`일 때만 진행한다. `:read`는 ①에서 읽은 `remind_at`(`UtcDateTime`으로 양쪽 같은 UTC 저장 형식). READ COMMITTED에서 다른 트랜잭션이 행을 잠그고 있으면 기다린 뒤 커밋된 새 행으로 WHERE를 다시 평가하므로, 완료·끄기·새 시각이 먼저 커밋됐으면 0행이다.
- **취소**: `SqlTodoRepository.save`는 도메인 값이 `CANCELLED`이고 읽은 행이 `CANCELLED`가 아닐 때 다른 칼럼(상태·완료 시각·제목·기한·반복)을 먼저 flush하고, `UPDATE todos SET reminder_state='CANCELLED' WHERE id=:id AND reminder_state='SCHEDULED'` 하나만 낸다(시각·대화·`fired_at`은 쓰지 않음). 1행이면 `set_committed_value`로 세션 값을 맞추고, 0행이면 알림 칸 넷만 `refresh`해 돌려줄 할 일에 넣는다(응답 = DB). `CANCELLED`를 만드는 길은 `TodoService.complete`(API, 도구, 승인 실행)와 모아 둔 변경 적용(`_fields_to_write`, 시각·대화는 지금 값)뿐이고 둘 다 같은 행을 같은 UnitOfWork에서 `get`한 뒤 `save`한다(`grep` 확인). 그래서 취소와 함께 시각을 바꾸는 저장은 없다.
- **제목·기한만 바꾸는 저장**: 알림 칸 넷을 "같은 세션에서 읽은 행"과 비교해 같으면 UPDATE에 넣지 않는다. 고치기 전에는 세션 식별 맵이 행을 약하게 들고 있어 `get`이 돌려준 뒤 행이 사라지고, `save`의 `session.get`이 새로 읽어(READ COMMITTED에서 그사이 커밋된 `SENT`) 읽은 때의 `SCHEDULED`와 "다름"으로 보고 넷을 되돌려 썼다. 이제 `SqlTodoRepository._read`가 `get`·`list`로 읽은 행을 붙잡아 `session.get`이 식별 맵의 읽은 행을 돌려준다.
- **새는 곳 없음**: `_read`는 `SqlTodoRepository` 객체의 칸이고, 저장소는 `SqlUnitOfWork.__enter__`마다 새로 만든다. UnitOfWork는 팩토리 호출마다 새 객체이고 `with` 안에서만 쓰인다(앱 코드에서 UnitOfWork를 칸에 담아 두는 곳 없음). 그래서 붙잡은 행은 그 UnitOfWork(세션 하나, 트랜잭션 하나, 스레드 하나)가 끝나면 함께 버려지고, 다른 UnitOfWork·스레드(확인 작업, 스트림 작업자)와 나누지 않는다. 한 UnitOfWork 안에서 커밋하고 할 일을 다시 쓰는 곳도 없다(모두 마지막에 커밋 한 번). 같은 UnitOfWork 안의 두 번째 `get`·`list`는 이제 처음 읽은 값을 돌려주는데(전에는 새로 읽음), SQLite는 쓰기 트랜잭션이 직렬화돼 차이가 없고 PostgreSQL에서는 이것이 spec 9.2가 말하는 "읽은 행" 비교다. 상한 셈이 살짝 옛 값일 수 있는 것은 이미 받아들인 51개 경합(SQ-1 후속) 안이다.

실제 PostgreSQL 확인(리뷰, 저장소에 넣지 않음): 로컬 PostgreSQL 16(`transaction_isolation = read committed`)에 마이그레이션을 올리고 앱의 `SqlUnitOfWorkFactory`·`TodoService`·`ReminderService`로 두 세션을 돌렸다.

| 경우 | 결과 |
| --- | --- |
| 쓰는 쪽이 `get` → 확인 작업이 `SENT` 커밋 → 제목만 바꿔 `save` | 이 PR: `SENT`, 메시지 1개, 다음 확인에도 1개. 고치기 전 동작(읽은 행을 붙잡지 않는 `get`으로 바꿔 봄): `SCHEDULED`로 되돌아가 다음 확인에서 메시지 2개(같은 알림이 두 번). G2 결정의 "읽은 행 붙잡기"가 필요함을 확인 |
| 쓰는 쪽이 `get` → 확인 작업이 `SENT` 커밋 → `complete` | `DONE` + `SENT`, 돌려준 할 일도 `SENT`, 메시지 1개 |
| `complete`가 행을 잠근 채(커밋 전) 확인 작업 시작 | 확인 작업의 `claim`이 기다림 → 완료 커밋 뒤 0행 → `RunResult(skipped=1)`, `DONE` + `CANCELLED`, 메시지 0개 |
| 확인 작업의 `claim`이 행을 잠근 채(커밋 전) `complete` 시작 | 완료의 flush가 기다림 → `claim` 커밋 뒤 취소 UPDATE 0행 → `DONE` + `SENT`, 돌려준 할 일 `SENT` |

CI에는 PostgreSQL이 없어 이 확인은 테스트로 넣지 않았다. 저장소의 Dev 단위 테스트(`tests/unit/test_todo_repository.py` 새 절 7개, 그중 6개가 같은 세션의 Core UPDATE로 "그사이 커밋"을 만든다)가 같은 경우를 SQLite로 고정한다.

#### 정책서 확인

POL-16(알림 메시지는 `role = notice`라 하루 한도에 세지 않음, QA 99개 뒤 알림 → 100번째 201·101번째 429), POL-17(로그는 id와 수만), POL-18(저장 UTC, 늦은 알림 문장 KST), POL-44·46(서비스 알림과 같은 `notice`, `ai_generated` false), POL-45·52(사용자 없는 LLM 턴 아님: LLM·도구·루프·활동 기록 없음), POL-51(정한 대화, API로 정하면 가장 최근 대화, 없으면 새 대화, 할 일을 바꾸지 않음, 한 번만, 시작 때 24시간 안이면 늦은 알림·넘으면 보내지 않음), POL-52(상태 넷, 완료·지우면 메시지 없음, 확인 작업과 완료가 서로 덮지 않음) 맞음. 남의 데이터: `due`는 모든 사용자의 알림을 보지만 메시지는 그 할 일의 사용자 대화(정해 둔 대화도 `get(id, user_id)`로 그 사용자 것인지 확인)에만 남는다. 비밀값·AI 모델 이름 없음(diff 검색 결과 없음).

체크리스트 6장: 화면 변경 없음(I-16·I-21 해당 없음, CI `ui` 통과로 기존 화면 기대 그대로). uuid `id`로 순서를 정하는 정렬: `due`의 `remind_at`, `id` 오름차순은 spec 6.1이 정한 같은 시각 사이의 결정적 순서이고 순서에 뜻을 두는 동작이 없다(각 알림을 따로 처리, 100개 테스트는 알림 시각을 다르게 둠, I-31·I-15). 측정 테스트 변경 없음(I-22). 쌓인 PR 아님. main 워크플로 최근 결과(I-27): `0e05d73`의 CI·deploy 모두 성공, 실패 없음.

### 4. QA spec 질문·하네스 요청 처리

- QA spec 질문: 0건. Dev 질문: 0건(PR 본문). 크기 분할은 D-9 처리이고 R-2로 15장에 적었다.
- QA 하네스 메모(제안): ①·② 사이 변경을 만드는 "첫 쓰기 전" 팩토리 감싸개가 CLAUDE.md에 없었다. 코드로 확인했다(`run_due`는 `uow_factory()`로 한 번 읽고 알림마다 `uow_factory(write=True)`를 키워드로 부른다, Dev `_HookedFactory`·QA `BeforeFirstWrite` 둘 다 이 모양에 기대 통과). `CLAUDE.md` "가짜 어댑터 사용법"의 "알림 보내기 (KAN-49 3b)" 줄에 한 문장을 더했다(변경 함수 안에서는 감싸지 않은 `container.uow_factory`를 쓴다는 점 포함).
- QA 메모 `reminder_conversation_id`·`reminder_fired_at`이 API에 없음: 5.1대로이고 3c의 `ReminderOut.conversation_id`·`fired_at`이 보여 준다. 고칠 것 없음.
- 3a 리뷰가 남긴 할 일("알림 있는 할 일 직접 넣기" 줄을 `run_due()`로): Dev가 이미 고쳤다.

### 5. 남은 위험, merge 전에 사람이 볼 것

1. G2 결정은 리뷰가 로컬 PostgreSQL에서 확인했지만 CI에는 PostgreSQL 테스트가 없다. 운영 배포 뒤 첫 알림들의 로그(`reminder sent`·`skipped`, 같은 할 일 id가 두 번 `sent`로 나오지 않는지)를 한 번 볼 것.
2. 상한 51개 경합(같은 사용자의 API와 대화가 동시에 정함)은 spec 17.1 SQ-1대로 후속이고 아직 Jira 키가 없다.
3. R-3(파드 둘이 대화 없는 같은 사용자의 다른 알림을 동시에 보내면 "새 대화" 둘). 알림은 한 번씩 간다.
4. 메모리 SQLite(`DATABASE_URL=sqlite://`)로 서버를 띄우고 간격 > 0이면 R-1과 같은 연결 공유가 생긴다. 메모리 DB는 테스트·확인 스크립트용이고(둘 다 이제 0), 기존에도 요청 스레드끼리 연결을 같이 썼다.
5. `GET /v1/reminders`가 3c로 나뉘어 화면 6b(KAN-48 마지막 PR)는 3c 뒤에 merge해야 한다. KAN-48 spec 18.1 6b 행의 "PR 3b(`/v1/reminders`)"는 3c로 읽는다(PR 6a가 KAN-48 spec을 고치는 중이라 이 PR에서는 KAN-47 spec 15장에만 적음).
6. Confluence·Notion의 spec 사본은 이번 변경 이력(리드 결정, R-2)을 아직 반영하지 않았다. merge 뒤 리드가 사본을 맞춘다.

### 6. G5 보고

- 결론: merge 가능. 고친 지적 3(R-1 주요, R-2·R-4 경미), 남은 지적 0(R-3 제안 기록만), 사람 결정 없음.
- merge: 중간 PR(D-4), 리드가 squash merge. 제목 `KAN-49: Reminder sending and check job (PR 3b) (#46)`.
- merge 뒤: PR 3c(5.3 `GET /v1/reminders`, Dev가 로컬 패치로 둔 `overview`·`since` 해석·`ReminderOut`·라우터)를 main에서 시작. Jira KAN-49는 3c까지 열어 둔다. 상한 51개 경합 후속 티켓 여부(리드).

### 7. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/46 |
| 리뷰 전 CI (QA 커밋 `5fe63e8`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49419779575 (`test`, `ui`, `allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49419779501 (`build` success) |
| 리뷰 커밋 CI (`ac7dfbe`, R-1·R-2·보고서) | https://github.com/psk84/sdlc-prototype1/actions/runs/49422358723 (`test` 1495 passed·3 skipped, 커버리지 99%(`reminder_service.py` 98%, `reminder_job.py` 100%), perf 1 passed, `ui` 207 passed, `allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49422358713 (`build` success). |
| 보고서 커밋 CI (`5c99c25`, 문서만) | https://github.com/psk84/sdlc-prototype1/actions/runs/49423082930: `test` 1495 passed·3 skipped, `allure-report` success, `ui` **1 failed**·206 passed(R-4, 기존 테스트의 시각 경합). 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49423082941 (`build` success). 리뷰 권한으로 다시 돌릴 수 없어 R-4를 고쳐 push |
| 마지막 커밋 CI | G5 보고(리드에게 보내는 마지막 메시지)에 적는다 |
| 테스트 리포트 | 위 실행의 artifact `allure-report`(14일), PR 요약 댓글. `AC21` → KAN-49 |

로컬 실행(리뷰 수정 커밋 `12a24e1` 위): `uv run pytest -q -m "not ui and not perf"` → **1495 passed, 3 skipped**, 208 deselected(QA 시점 1494 + 리뷰 1). PR head `5fe63e8`에서 리뷰 전 같은 명령은 1494 passed, 3 skipped. `ruff check`·`ruff format --check` 통과.

## PR 3c KAN-49 `GET /v1/reminders` (PR #47, `agent/dev-KAN-49-3`, 중간 PR)

대상: Dev 커밋 3개(`cccab3c` 경로, `8d60509` KAN-48 spec 18.1 문장, `59d7ed6` 인계 문서), QA 커밋 2개(`2c557ab`, `2c13a82`), 리뷰 커밋. base main `04243ab`(PR 3b #46 merge 뒤), 쌓지 않음. 기준: spec 5장 공통·5.3·5.5, 3.3 순서 2, 9.2, 10·12·13장, 14장 `AC21-1`·`AC21-4`·`AC21-5`, 15장 "2-1 PR 3c" 행, 16장 W-11·W-13, KAN-48 spec 18.1 6b 행·7.4, 정책서 POL-1·16·17·18·54. 범위 밖: 화면 알림 목록(KAN-48 6b, PR #48이 이 브랜치의 `59d7ed6` 위에 있음).

### 1. 결론

**merge 가능.** 5.3 계약(`now`, `upcoming` 전부·정렬, `fired` 창·정렬·20개, `ReminderOut` 일곱 칸, `late`)과 5.5, 9.2("새 SQL 없이 `uow.todos.list`")대로다. 주요 2건을 이 PR에서 고쳤다: R-1(`since`·알림 시각이 UTC로 바꿀 때 날짜 범위를 넘으면 400이 아니라 500, 알림 시각 쪽은 3a부터 있던 결함이고 대화 턴 전체가 500이 됨), R-2(배포 이미지의 uvicorn 접근 로그가 `?since=…`를 그대로 남김, spec 12장). 경미 2건(R-3 spec 문장 정리, R-5 리뷰 커밋 CI에서 다시 흔들린 기존 화면 테스트), 제안 1건(R-4 기록만). 차단 0, 사람 결정 없음. 크기 136줄(400 안). D-4 중간 PR 조건을 채운다(merge는 리드).

**Dev 해석으로 spec을 고친 수: 3.** Dev의 해석 4개 중 1(날것 `+`는 400), 2(`since` 모양은 3.3과 같은 꼴, 초 허용), 4(지난 `SCHEDULED`는 확인 작업 전까지 `upcoming`)를 R-3으로 5.3에 적었다. 3(`>` 엄격, `max`)은 5.3 문장 그대로라 고치지 않았다. Dev가 이 PR에서 고친 spec은 KAN-48 18.1 6b 행 하나(리드 결정, 아래 대조표)다.

### 2. 지적 목록

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 주요 | `app/application/reminder_service.py` `_parse_since`, `app/application/reminder_rules.py` `_parse_at` | spec 5.3·5.5(`since` 형식 → 400 `INVALID_REQUEST`), 3.3 순서 2("날짜·시각이 없는 값" → `INVALID_REMIND_AT`), 5.2(400, 아무것도 바뀌지 않음) | 형식은 맞지만 UTC로 바꾸면 1년보다 앞이거나 9999년 뒤인 값(`0001-01-01T00:00+09:00`, `9999-12-31T23:59-09:00`)은 `astimezone(UTC)`가 `OverflowError`를 내는데 `ValueError`만 잡아 500 `INTERNAL_ERROR`가 됐다. 리뷰 재현(uvicorn): `GET /v1/reminders?since=0001-01-01T00:00%2B09:00` → 500. 같은 원인이 3a의 `_parse_at`에도 있어 `PATCH /v1/todos/{id}`가 500, 비서가 이런 `remind_at`으로 `update_todo`를 부르면 **메시지 전송 전체가 500**(도구 오류 결과가 아님). 활동 기록 커서의 같은 경우는 KAN-42 Review R-2에서 이미 고친 꼴(`activity_query.py`) | 고침 `fbcf634`: 두 곳 모두 `(ValueError, OverflowError)`를 잡아 기존 형식 오류로. `_parse_at`은 `astimezone`을 `try` 안으로. 테스트 `tests/api/test_reminder_time_range.py` 9개(서비스 둘, `GET` 400, `PATCH` 400·그대로, 대화 도구 결과 `INVALID_REMIND_AT`). 고치기 전 9개 모두 실패 확인 |
| R-2 | 주요 | `Dockerfile`(uvicorn 기본 접근 로그), `app/adapters/inbound/http/logging.py`, `app/main.py` | spec 12장 "`since` 값도 남기지 않는다", POL-17(로그는 ID·글자 수·소요 시간·결과 코드) | 앱 요청 로그(`app.request`)는 경로 틀만 남겨 Dev·QA 테스트는 통과하지만, 배포 이미지는 `uvicorn app.main:app`을 기본 설정으로 띄워 `uvicorn.access`가 요청마다 `"GET /v1/reminders?since=2026-12-15T00:00:00Z HTTP/1.1" 200`을 남긴다(리뷰 재현). 화면(KAN-48 6b)이 15초마다 부르므로 사용자마다 줄이 쌓인다 | 고침 `839b297`: `DropQueryString` 거르개가 uvicorn 접근 줄의 경로 인자에서 `?` 뒤를 뺀다(인자 5개 모양일 때만, 그 밖의 기록은 그대로). `create_app`이 `uvicorn.access` 로거에 한 번만 단다. 테스트 `tests/api/test_access_log_query.py` 4개(고치기 전 실패 확인). 실제 uvicorn으로 다시 띄워 `"GET /v1/reminders HTTP/1.1" 200`만 남는 것을 확인. 다른 경로의 질의(`cursor`, `status`)도 함께 빠진다. 접근 줄의 클라이언트 주소는 그대로(기존, 아래 남은 위험) |
| R-3 | 경미 | `docs/specs/KAN-47/spec.md` 3.3·5.3·12·15장 | 리뷰 skill 5장(애매한 문구는 기획서·정책서 기준으로 고침), I-34 | 5.3은 "시간대가 붙은 ISO-8601"만 적어 화면(6b)이 기댈 받는 모양·`+` 인코딩·지난 `SCHEDULED`의 자리가 PR 본문에만 있었다. 15장 3c 행에 브랜치가 없고, 14장 파일 이름과 QA가 쓴 파일이 다르며(QA 보고서 4절), "이후" 행은 KAN-48 18.1을 3c로 "읽으라"고 했는데 이 PR이 고쳤다 | 고침(리뷰 문서 커밋): 5.3 `since` 모양·`%2B`·UTC 범위, `upcoming` 행, 3.3 순서 2, 12장 접근 로그, 15장 3c 행(브랜치, `tests/acceptance/test_ac21_reminder_list.py`)·"이후" 행, 변경 이력 "Review 정리(R-1·R-2·R-3)". Dev 해석 3 |
| R-4 | 제안 | `app/application/reminder_service.py` `overview` | spec 9.2(사용자당 할 일 수가 작다), 13장(p95 200ms, 할 일 수십 개 기준) | `overview`는 그 사용자의 할 일 **전부**(완료한 것 포함, 끝이 없음)를 읽어 파이썬에서 거른다. 9.2가 고른 방식이고 `fired`는 보낸 뒤 완료한 할 일도 담아야 해 `status` 조건을 쓸 수 없다. 리뷰가 로컬 PostgreSQL 16에서 쟀다(아래). 할 일 수천 개부터는 화면 폴링(15초)마다 수십~백수십 ms가 든다 | 기록만. 필요해지면 `reminder_state IS NOT NULL`(또는 `IN ('SCHEDULED','SENT','MISSED')`) 조건과 (`user_id`, `reminder_state`) 인덱스로 좁히는 후속(spec 9.2 변경) |
| R-5 | 경미 | `tests/ui/test_ac20_design.py::test_ac20_5_narrow_everything_works` | 리뷰 skill 4장 7번(push마다 CI 확인, 실패하면 고침) | 리뷰 수정 커밋 `839b297`의 CI `ui`에서 이 기존 화면 테스트(KAN-48 5c)가 `once.bounding_box()`가 `None`이라 실패했다(264 passed, 1 failed). 3b 리뷰 R-4가 `expect(once).to_be_visible()`을 더했지만, 승인 목록은 다시 읽을 때 `replaceChildren`(`view-approvals.js`)으로 바뀌어 보인 뒤에 잡은 버튼이 떨어질 수 있다. 이 PR은 화면을 바꾸지 않는다(R-2는 서버 로그 거르개) | 고침 `ea804bf`: `bounding_box`가 `None`이면 0.1초 뒤 다시 잡아 잼(최대 2초). 단언(높이 44px 이상)은 그대로. 로컬에는 브라우저가 없어 CI로 확인. PR #48은 이 파일을 고치지 않는다 |

#### 운영 PostgreSQL 질의 비용 (지시 초점, 리뷰 확인, 저장소에 넣지 않음)

로컬 PostgreSQL 16에 마이그레이션을 올리고 앱의 `build_container`·`ReminderService.overview`로 쟀다. 데이터: 사용자마다 할 일 1,000개(그중 `SCHEDULED` 50, `SENT`·`MISSED` 각 50, 나머지 대부분 `DONE`), 그다음 10,000개.

| 항목 | 결과 |
| --- | --- |
| SQL | `overview` 한 번에 SQL 문 **1개**(`SELECT … FROM todos WHERE user_id = ? ORDER BY created_at, id`, SQLAlchemy `before_cursor_execute`로 셈). 제목은 같은 행에서 오므로 N+1 없음 |
| 계획 | `Bitmap Index Scan on ix_todos_user_status_created`(`user_id` 앞부분) → 정렬. 1,000개 0.37 ms, 10,000개 3.6 ms(`EXPLAIN ANALYZE`) |
| 서비스 전체(행 → `Todo` 변환, 거르기, 정렬) | 1,000개 18~26 ms, 10,000개 약 145 ms |
| `ix_todos_reminder_due`(`reminder_state`, `remind_at`) | 이 경로에서는 쓰지 않음(사용자 조건이 앞). 확인 작업의 `due`용(3b), 9.1대로 |

13장 기준(할 일 수십 개, p95 200ms) 안이다. 늘어나는 것은 완료한 할 일 수에 비례하는 파이썬 변환 비용이라 R-4로 남긴다.

### 3. 문서 대조표

| spec | 결과 | 확인 |
| --- | --- | --- |
| 1장 "화면 확인" 행 | 맞음 | `GET /v1/reminders`(다가오는 알림 + 최근 보낸·놓친 알림). 폴링 간격은 화면(6b) |
| 2장 바뀌는 파일·의존 방향 | 맞음 | `reminder_service.py`(`overview`), `routers.py`, `schemas.py`(`ReminderOut`), `reminder_rules.py`(정규식 이름 공개). 리뷰 R-2는 `http/logging.py`·`main.py`(inbound 어댑터·조립). `reminder_service`는 `app.application`·`app.domain`만 import, 스키마가 서비스의 `is_late`·`ReminderOverview`를 import(어댑터 → 애플리케이션, 기존 방향). `test_architecture.py` 통과 |
| 5장 공통 | 맞음 | `X-User-Id` 없으면 401 `UNAUTHORIZED`(Dev·QA), 하루 한도와 무관(한도 다 써도 200, QA), 새 에러 코드 없음, 모르는 질의 무시 |
| 5.3 `since` | 맞음 (R-1·R-3 뒤) | `ISO_WITH_TZ`(3.3과 같은 정규식, `[0-9]`, 대문자 `T`·`Z`) + 40자 + `fromisoformat` → UTC. 오프셋은 어떤 값이든 UTC로(Dev·QA `+09:00`·`Z`·`-05:00`·초 없음·밀리초·마이크로초). 날것 `+`·빈 값·날짜만·시간대 없음·13월·숫자 → 400. 범위 밖 → 400(R-1). 화면은 서버 `now`(UTC `Z`, 마이크로초)에서 60초를 빼므로 `+`가 생기지 않는다(KAN-48 7.4, QA 왕복 테스트) |
| 5.3 `now` | 맞음 | 주입 시계, `_iso_utc`로 UTC `Z` |
| 5.3 `upcoming` | 맞음 | `SCHEDULED` 전부, `(remind_at, created_at, id)` 오름차순. 지난 `SCHEDULED`도 남음(읽기만, 놓침 처리 없음, R-3에 적음) |
| 5.3 `fired` | 맞음 | `SENT`·`MISSED`이고 `fired_at > max(since, now − 24시간)`(엄격 `>`), `(fired_at, id)` 내림차순, 거른 뒤 앞 20개(`FIRED_MAX`). 창 밖은 20개에 세지 않음(QA `limit_applies_after_window`). 미래 `since`면 빔 |
| 5.3 `ReminderOut` | 맞음 | 일곱 칸 그대로. `title`은 지금 제목, `remind_at`·`fired_at` UTC `Z`(`SCHEDULED`면 `fired_at` null), `conversation_id`는 `reminder_conversation_id`(`SENT`면 실제로 남긴 대화: 3b의 `set_conversation`), `late`는 `SENT`이고 `fired_at − remind_at >= 5분`(경계 5분 true, 4m59s false, `MISSED`는 false) |
| 5.3 마지막 문단 | 맞음 | 지운 할 일은 행이 없어 사라지고 메시지는 남음(W-11, QA), 남의 할 일은 `list(user_id)`라 보이지 않음(Dev bob, QA bob·carol) |
| 5.5 에러 | 맞음 (R-1 뒤) | `since` 형식 400 `INVALID_REQUEST`, 메시지 "since는 2026-12-15T09:00:00+09:00처럼 시간대를 붙여 주세요."(값을 되풀이하지 않음). 화면 문구는 정책서 8장 그대로 |
| 3.3 순서 2 (3a 코드) | 맞음 (R-1 뒤) | UTC로 바꿀 수 없는 값도 `INVALID_REMIND_AT`. 순서 3(초)보다 앞에서 걸리지만 둘 다 400·같은 도구 코드 |
| 9.2 저장소 | 맞음 | 새 SQL 없이 읽기 UnitOfWork 하나에서 `uow.todos.list(user_id, None)`. 쓰기 없음(Dev·QA: GET 뒤 할 일·대화·메시지·활동 기록 그대로). 비용은 위 절, R-4 |
| 10장 시계 | 맞음 | `now`는 `Clock.now()`, `since`는 UTC로 바꿔 비교. 시간대 표시는 화면 몫 |
| 12장 로그 | 맞음 (R-2 뒤) | 서비스는 로그를 남기지 않음. 앱 요청 로그는 `path=/v1/reminders status=… user_id=…`(Dev·QA). 400 메시지에 값 없음. uvicorn 접근 로그 질의는 R-2 |
| 13장 비기능 | 맞음 | 성능 테스트 변경 없음(I-17·I-22). PostgreSQL 측정은 위 절 |
| 14장 매핑 (3c 몫) | 맞음 | `AC21-1`(대화로 정한 알림이 `upcoming`에), `AC21-4`(완료·지운 할 일 → `upcoming`·`fired` 비어 있음), `AC21-5`(23h59m·24h `fired[].late == true`, 24h1m `state == "MISSED"`): Dev API 테스트와 QA 인수 59개가 Then을 응답으로 본다(가짜 어댑터 없음, `run_due()` 직접 호출). 파일 이름은 `test_ac21_reminder_list.py`(R-3에 적음). 건너뛰기·xfail 없음 |
| 15장 PR 분할 | 맞음 (R-3 뒤) | 커밋 단위 "(3c) GET /v1/reminders" + 문서 커밋. 3b에 기대는 것(`fired_at`·대화 채우기)은 main에 있음 |
| 16장 W-11·W-13 | 맞음 | W-11 지우면 사라지고 메시지 남음, W-13 24시간·20개(`FIRED_MAX`, 11장 상수) |
| 17.3·KAN-48 18.1 6b 행 | 맞음 | Dev `8d60509`가 KAN-48 18.1 6b 행의 앞 PR을 "KAN-47 PR 3c(`/v1/reminders`, 알림 칸 3a·보내기 3b 뒤)"로 고치고 KAN-48 변경 이력에 "리드 결정(G2 위임)"을 남김. 문장만, 동작 변경 없음. KAN-48 spec에 3b를 `/v1/reminders`의 PR로 적은 다른 곳은 없음(`grep`). 15장 "이후" 행은 R-3으로 맞춤. KAN-48 7.4(`since` = `now` − 60초, 첫 읽기는 `since` 없이)와 이 PR의 받는 모양이 맞음 |
| **크기** | **맞음 (400 안)** | 테스트를 뺀 `app/` 변경 **136줄**(추가 130, 삭제 6, `git diff --numstat origin/main...HEAD -- app/`). Dev 112줄 + 리뷰 24줄(R-1 4, R-2 18, 서식 2). spec 15장에 3c 예상은 따로 없고 3b 리뷰가 "5.3까지 담으면 약 458줄"(3b 348줄)이라 적은 차이 약 110줄과 맞다. D-9 기준 맞음 |

#### 정책서 확인

POL-1(`X-User-Id`, 없으면 401), POL-16(한도 밖, 읽기만), POL-17(로그: 서비스 로그 없음, 요청 로그는 경로 틀, R-2 뒤 접근 로그도 질의 없음, 제목 없음), POL-18(응답 UTC `Z`), POL-50·51·52(상태 넷 중 `CANCELLED`는 어느 목록에도 없음, 놓침 처리는 확인 작업만), POL-54(화면 30초는 6b) 맞음. 남의 데이터: 질의가 `user_id` 하나로 거르고 응답의 `conversation_id`는 그 할 일의 칸뿐이다. 비밀값·AI 모델 이름 없음(diff 검색 결과 없음).

체크리스트 6장: 화면 변경 없음(I-16·I-21 해당 없음, 경합 꼴은 6b). uuid `id`로 순서를 정하는 정렬(I-31): `upcoming`의 셋째 키와 `fired`의 둘째 키는 spec 5.3이 정한 같은 시각 사이의 결정적 순서이고, 테스트는 기대값을 `sorted(..., reverse=True)`로 계산하거나 시각을 다르게 둔다(Dev·QA, I-15). 측정 테스트 변경 없음(I-22). 쌓인 PR 아님(단, PR #48이 이 브랜치의 옛 head `59d7ed6` 위에 있음, 아래 5절). main 워크플로 최근 결과(I-27): `04243ab`의 CI·deploy 모두 성공, 실패 없음.

### 4. QA spec 질문·하네스 요청·Dev 해석 처리

- QA spec 질문: 0건. QA 결함 0(QA 자기 테스트 준비 실수 1건은 QA가 `2c13a82`로 고침, 코드 결함 아님).
- Dev 해석 4개(PR 본문 "spec과 다르게 한 점"): 리뷰도 모두 문제없다고 본다. 1·2·4는 화면이 기댈 계약이라 R-3으로 5.3에 적었다(Dev 해석 3). 3은 spec 그대로. 해석 2의 받는 모양은 R-1로 "UTC로 바꿀 수 있는 값"까지 좁혀졌다.
- 하네스 요청: 0건. QA 메모(httpx 요청 줄은 질의를 남기므로 앱 로그만 보려면 로거 `app`으로 거름)는 테스트 클라이언트 이야기다. 서버의 uvicorn 접근 로그는 R-2로 고쳤다.
- `CLAUDE.md` "가짜 어댑터 사용법"의 "알림 목록 읽기 (KAN-49 3c)" 줄은 코드와 맞다(`overview(user, since_or_None)`, `%2B`, 경계 `fired_at == now − 24시간`이면 빠짐). 바꿀 것 없음.

### 5. 남은 위험, merge 전에 사람이 볼 것

1. **PR #48(KAN-48 6b-1)은 이 브랜치의 `59d7ed6` 위에 있다.** 리뷰 커밋은 `app/application/reminder_rules.py`·`reminder_service.py`(R-1, 각 1~3줄), `app/adapters/inbound/http/logging.py`·`app/main.py`(R-2), 새 테스트 파일 2개, `tests/ui/test_ac20_design.py`(R-5, 기다림만), `docs/specs/KAN-47/spec.md`, `docs/review/KAN-49/review.md`, `CLAUDE.md`·`README.md`(상태표)만 고쳤다. #48은 앞의 넷과 KAN-47 spec을 고치지 않으므로 이 PR을 squash merge한 뒤 #48에 main을 합치면 겹치는 것은 `CLAUDE.md`·`README.md` 상태표뿐일 것이다.
2. R-4(완료한 할 일이 많은 사용자의 폴링 비용). 지금 데이터로는 문제없다.
3. uvicorn 접근 로그 줄에 클라이언트 주소가 남는 것은 기존 동작이다(POL-17이 남길 것으로 적지 않은 값). 이번 PR은 spec 12장이 짚은 질의만 뺐다. 접근 로그를 아예 끌지(`--no-access-log`)는 운영 결정이라 리드에게 남긴다(사람 결정은 아님: 제품 동작 아님).
4. 화면 6b가 `since`를 서버 `now`가 아닌 브라우저 시각·`+09:00` 모양으로 만들면 400이 된다(QA 남은 위험 1과 같음). 5.3에 적었으니 6b 리뷰에서 실제 폴링 요청이 200인지 본다.
5. Confluence·Notion의 spec 사본은 이번 변경 이력(R-3)을 아직 반영하지 않았다. merge 뒤 리드가 사본을 맞춘다.

### 6. G5 보고

- 결론: merge 가능. 고친 지적 4(R-1·R-2 주요, R-3·R-5 경미), 남은 지적 0(R-4 제안 기록만), 사람 결정 없음.
- merge: 중간 PR(D-4), 리드가 squash merge. 제목 `KAN-49: Reminders overview endpoint GET /v1/reminders (PR 3c) (#47)`.
- merge 뒤: Jira KAN-49 완료 전환(3a·3b·3c 끝), PR #48에 main을 합치고 CI 확인, spec 사본 맞추기.

### 7. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/47 |
| 리뷰 전 CI (QA 커밋 `2c13a82`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49432837193 (`test`, `ui`, `allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49432837212 (`build` success) |
| 리뷰 수정 커밋 CI (`839b297`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49436398960: `test` success, `allure-report` success, `ui` **1 failed**·264 passed(R-5), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49436398893 (`build` success) |
| 마지막 커밋 CI | G5 보고(리드에게 보내는 마지막 메시지)에 적는다 |
| 테스트 리포트 | 위 실행의 artifact `allure-report`(14일), PR 요약 댓글. `AC21` → KAN-49 |

로컬 실행(리뷰 수정 커밋 `839b297` 위): `uv run pytest -q -m "not ui and not perf"` → **1754 passed, 3 skipped**, 266 deselected(QA 시점 1741 + 리뷰 13). PR head `2c13a82`에서 리뷰 전 같은 명령 → 1741 passed, 3 skipped. `uv run ruff check .`, `uv run ruff format --check .` 통과.
