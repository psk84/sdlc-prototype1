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
