# KAN-47 리뷰 (스프린트 5, 기능 트랙: 해볼 만한 일 제안)

작성: Review Agent · 2026-12-15 · 기준: spec `docs/specs/KAN-47/spec.md`(KAN-47·KAN-49 공통 spec, G2 승인)의 1장·2장, 5장 머리말·5.4·5.5, 7장(7.1부터 7.4까지), 10장(날짜 넘김), 12장(로그), 13장, 14장 `AC19` 행·14.1, 15장 PR 4 열, 16장 W-14·W-15, 17.1 SQ-5, 기획서 S19 `AC19-1`부터 `AC19-4`까지, 정책서 POL-1·16·17·53, QA 보고서 `docs/qa/KAN-47/qa-report.md` "PR 4". KAN-47의 Dev PR을 PR마다 절로 더한다.

## PR 4 KAN-47 해볼 만한 일 API (PR #45, `agent/dev-KAN-47-1`, 중간 PR)

대상: Dev 커밋 3개(`5d2890b` 규칙, `af457a3` API, `7c0b4bc` 문서), QA 커밋 2개(`038b826`, `6db54b7`), 리뷰 커밋. base main(`0e05d73`, KAN-49 PR 3a 포함), 쌓지 않음. 범위 밖(지적하지 않음): 화면 카드 `AC19-3`은 KAN-48 PR 6b, 알림 보내기는 KAN-49 PR 3b.

### 1. 결론

**merge 가능.** `GET /v1/ideas`와 `app/application/ideas.py`가 spec 5.4(경로, 응답 `{"items": [{id, title, prompt}]}` 정확히 3개, 질의 무시, 401)와 7장(입력은 `OPEN` 할 일과 KST 오늘만, 시작 묶음, 순위 1부터 6까지, 채움, 문장 표)대로다. 7.4 문장 표 9행은 spec과 글자 하나까지 같다(리뷰가 spec 표를 읽어 `IDEAS`와 기계 비교). 읽기 전용(쓰기 트랜잭션·commit 없음, LLM·한도·활동 기록과 무관), 새 로그 줄 없음. 차단 0, 주요 0. 경미 1건(R-1: 7.1 `scheduled`가 `SCHEDULED`만 센다는 규칙의 테스트가 `SENT`만 보고 `MISSED`·`CANCELLED`를 보지 않음)은 테스트를 더해 닫았다(코드 결함 아님). 사람 결정 항목 없음. 크기 106줄(400 안). D-4 중간 PR 조건을 채운다(merge는 리드).

**Dev 해석으로 spec을 고친 수: 0.** Dev가 PR 본문에 남긴 해석 메모(`remind`의 `scheduled == 0`을 `OPEN` 할 일의 `SCHEDULED` 수로 셈)는 7.1 정의 글자 그대로라 spec을 고칠 일이 없다. 리뷰도 spec을 고치지 않았다.

### 2. 지적 목록

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 경미 | `tests/unit/test_ideas.py` `test_sent_or_missed_reminder_does_not_count_as_scheduled` | spec 7.1 `scheduled` 정의, 7.2 순위 4 | 이름은 "sent or missed"인데 `SENT` 한 경우만 봤다. `MISSED`(PR 3b가 만듦)와 `CANCELLED`(완료로 생김)가 예정으로 세지지 않는 것, 그리고 다른 상태와 `SCHEDULED`가 섞이면 `remind`가 빠지는 것을 단위 테스트가 보지 않았다. 코드(`all(... is not ReminderState.SCHEDULED ...)`)는 맞다. QA 인수는 `SENT`와 `PATCH remind_at: null`만 본다 | 고침 `1966830`: 세 상태로 매개변수화하고 `SCHEDULED` 하나가 섞인 경우를 더함(46 → 48개). 단언을 약하게 한 것 없음 |
| R-2 | 제안 | spec 15장 PR 표 | 없음(기록) | 표의 브랜치 이름 `agent/dev-KAN-47`과 실제 `agent/dev-KAN-47-1`이 다르다. 리드 지시이고 PR 본문에 적혀 있으며 동작과 무관해 spec을 고치지 않는다 | 기록만 |

### 3. 문서 대조표

| spec | 결과 | 확인 |
| --- | --- | --- |
| 1장 결정 요약 "해볼 만한 일" 행 | 맞음 | `GET /v1/ideas`, 할 일 상태로 규칙 표에서 정확히 3개, 고정 문장, LLM 없음 |
| 2장 바뀌는 파일·의존 방향 | 맞음 | 바뀐 앱 파일은 표의 PR 4 몫뿐: `application/ideas.py`(새), `routers.py`, `schemas.py`(`IdeaOut`·`IdeaListOut`), `container.py`(`IdeaService` 조립). `tests/allure_support.py` `AC19 → KAN-47`(2장 표의 줄)과 `test_allure_labels.py` 확인 1줄. `ideas.py`는 `ports`·`time_utils`·`domain`과 표준 라이브러리만 import(프레임워크 없음), `tests/unit/test_architecture.py` 통과. `config.py`·`main.py`·도구·프롬프트·`static/` 그대로 |
| 5장 머리말 (모든 경로 공통) | 맞음 | `X-User-Id` 의존(`UserId`)으로 401 `UNAUTHORIZED`(POL-1, Dev `test_needs_user_id`, QA `test_ac19_1_requires_user_id`). 한도 무관(POL-16, 아래 7.3). 새 에러 코드 없음 |
| 5.4 `GET /v1/ideas` | 맞음 | 경로 `/v1/ideas`, `response_model=IdeaListOut`, 응답은 `items` 하나, 항목 칸은 `id`·`title`·`prompt` 셋뿐(QA `..._response_is_items_of_exactly_three_with_table_sentences`가 칸 집합까지 봄). 질의 매개변수를 선언하지 않아 모르는 질의는 무시(Dev·QA). 언제나 3개, 7장 순서 |
| 5.5 에러 | 맞음 | 이 경로에서 날 수 있는 오류는 401뿐. 다른 코드 없음 |
| 7.1 입력 | 맞음 | `uow.todos.list(user_id, TodoStatus.OPEN)`(기존 메서드, 새 SQL 없음, 9.2)과 `kst_today(clock.now())`만 쓴다. `DONE`·대화·메시지·활동 기록을 읽지 않음. `overdue` `d < today`, `due_today` `d == today`, `soon` `today < d <= today + 6`(`SOON_DAYS = 6`), `no_due` `d is None`, `scheduled` `reminder_state is SCHEDULED`. 경계: 어제·오늘·내일·6일·7일 뒤(Dev `test_soon_is_tomorrow_through_six_days`, QA `test_ac19_1_date_boundaries_of_7_1`), `SCHEDULED` 아닌 상태(Dev, R-1 뒤 셋) |
| 7.2 고르는 순서 | 맞음 | `open == 0`이면 `STARTER`(`add_todo, add_repeat, first_reminder`, W-14). 아니면 순위표를 위에서부터 참인 것만 담아 앞 셋, 모자라면 `FILLERS`(`add_todo, add_repeat`)에서 없는 것만 차례로. `review`가 늘 참이라 언제나 3개이고 중복 없음. 무작위·시각 없음(같은 상태·같은 날짜면 같은 결과). Dev가 조건 다섯의 32조합 전부를 독립 계산한 기대값과 비교, spec 7.2 예 둘(`[overdue, remind, set_due]`, `[today, review, add_todo]`)과 `DONE`만 → 시작 묶음을 Dev·QA 둘 다 확인 |
| 7.3 한도와 기록 | 맞음 | 라우터는 `c.uow_factory()`(읽기, `write=False`)에서 읽기만 하고 commit하지 않는다(나가면 rollback). `IdeaService`는 시계만 받고 LLM·활동 기록·한도 서비스를 모른다. 한도를 다 쓴 사용자도 200이고 다음 전송은 여전히 429, LLM 호출 수 그대로(Dev `test_ac19_4_...`, QA `AC19-4` 둘). 조회 전후 할 일·대화·메시지·활동 기록 같음(QA `..._change_no_todos_messages_or_activities`, Dev 활동 기록 0) |
| 7.4 문장 표 | 맞음 (글자 같음) | `IDEAS` 9행의 `title`·`prompt`를 spec 7.4 표에서 읽은 값과 비교해 모두 같음. Dev 단위 테스트와 QA 인수 테스트가 각자 spec 글자를 옮겨 비교(QA는 `IDEAS`를 import하지 않음). 문장에 할 일 제목·개수·날짜를 넣는 코드가 없다(문장은 상수, 고르기는 id만 돌려줌). `prompt`의 "견적서 보내기"·"주간 보고"·"운동하기"는 W-15 고정 예시. 다른 서비스·회사 이름 없음(diff 검색) |
| 10장 시계·시간대 | 맞음 | `today`는 주입 시계의 KST 날짜(`time_utils.kst_today`). `2026-12-12T15:30Z`(KST 12-13)에서 오늘 마감이 지남으로, 내일이 오늘로(Dev 서비스 테스트, QA `..._rolls_over`·`..._after_kst_midnight`가 14:59Z → 15:00Z 경계를 봄) |
| 12장 로그 | 맞음 | `ideas.py`·라우터에 새 로그 줄 없음. 요청 로그는 기존 미들웨어(허용 칸만: 경로 `/v1/ideas`, 상태, 소요 시간, 사용자 id). 제목이 로그에 없음(Dev·QA caplog) |
| 13장 비기능 | 맞음 | `OPEN` 할 일 한 번 읽기 + 메모리 계산. 별도 성능 테스트 없음(spec대로), `tests/perf` 그대로 |
| 14장 매핑 (PR 4 몫) | 맞음 | `AC19-1`·`AC19-2`·`AC19-4` → `tests/acceptance/test_ac19_ideas.py` 42개(QA), Then을 그대로 본다(3개, 순서, `items[0].id`, 문장, 200·429, 제목 없음). 건너뛰기·xfail 없음. `AC19-4` 준비는 14장 "메시지 100개" 대신 `daily_message_limit=2`로 같은 상태(한도 다 씀)를 만든 것(QA 보고서 2장): 셈 규칙은 같고 100 경계는 기존 `AC5` 인수 테스트가 본다. 받아들임. "Dev 필수 단위 테스트"의 `ideas` 7.2 조합 표 전부 있음. `AC19-3`은 KAN-48 |
| 14.1 기존 테스트 영향 | 맞음 | 기존 테스트 기대를 바꾼 것 없음(Allure 표 확인에 한 줄 더함). `AC19` 줄이 없을 때의 규칙 ②(KAN-19로 잇기)를 막는 줄이라 2장 표대로 |
| 15장 PR 분할 | 맞음 | PR 4 열 그대로. 커밋 경계 `ideas` → API(→ 문서). 3a 뒤, 3b와 독립(SQ-5) |
| **크기** | **맞음 (400 안)** | 테스트를 뺀 `app/` 변경 **106줄**(추가 106, 삭제 0, `git diff --numstat origin/main...HEAD -- app/`: `ideas.py` 77, `schemas.py` 17, `routers.py` 9, `container.py` 3). spec 15장 PR 4 예상 약 105줄(서비스 75, 라우터·스키마 25, 조립 5)과 거의 같다. D-9 400 안이라 예외가 필요 없다. 리뷰는 `app/`을 바꾸지 않았다 |
| 16장 W-14·W-15 | 맞음 | W-14 `OPEN` 0개면 시작 묶음(완료만 있어도, 모두 지워도. QA). W-15 고정 예시 제목 |
| 17.1 SQ-5 | 맞음 | 3b보다 먼저 merge해도 된다. `reminder_state`는 3a(main)에 있음 |

#### 정책서 확인

POL-1(사용자 ID 없으면 401), POL-16(조회는 한도에 세지 않음), POL-17(로그에 제목 없음, 새 로그 줄 없음), POL-53(규칙으로 3개, API로 줌, LLM 없음, 한도 무관, 문장에 할 일 제목 없음) 맞음. 남의 데이터: `uow.todos.list(user_id, ...)`가 사용자로 거르고, 다른 사용자의 할 일이 결과를 바꾸지 않음(Dev·QA). 비밀값·AI 모델 이름 없음(diff 검색 결과 없음). 화면에 "누르면 입력창, 보내지 않음"은 KAN-48.

체크리스트 6장: 화면 변경 없음(I-16·I-21 해당 없음, CI `ui` 통과로 기존 화면 기대 그대로). 새 정렬 없음, uuid `id`로 순서를 정하는 새 정렬 없음(I-31: 결과는 `any`·`all`이라 `todos.list`의 순서와 무관). 측정 테스트 변경 없음(I-22). 쌓인 PR 아님. main 워크플로 최근 결과(I-27): CI·deploy 모두 성공(`0e05d73`), 실패 없음.

### 4. QA spec 질문·하네스 요청 처리

- QA spec 질문: 0건. 코드 결함 0건.
- QA 메모: `AC19-4`를 한도 2로 확인한 것(위 14장 행, 받아들임), `SENT` 알림을 저장소로 직접 만든 것(PR 3b 전 임시 방법, `CLAUDE.md` "알림 있는 할 일 직접 넣기"대로. 3b 뒤에는 `run_due()`로 만들 수 있다).
- Dev 해석 메모 1건(`scheduled` 셈): 7.1 글자대로, spec 고칠 것 없음. R-1 테스트로 세 상태 모두 확인.
- 하네스 요청: 0건. `CLAUDE.md` "해볼 만한 일 준비 (KAN-47)" 행을 코드로 확인했다(`container.ideas.suggest(uow, user)`, `IDEAS` import, `FixedClock` 기본 날짜, 날짜 넘김 `clock.set(...15:30Z)`). 그대로 맞다.

### 5. 남은 위험, merge 전에 사람이 볼 것

1. 화면 카드(`AC19-3`, 누르면 입력창에 `prompt`만 채우고 보내지 않음)는 KAN-48 PR 6b에서 확인한다. 화면은 이 API의 `title`·`prompt`를 그대로 써야 한다(문장을 화면에 따로 두지 않기).
2. 고정 예시 제목(W-15)과 사용자의 실제 할 일 제목이 우연히 같을 수 있다(예: 할 일 "주간 보고"). spec이 받아들인 동작이고 사용자의 데이터를 넣는 것은 아니다.
3. Confluence·Notion의 spec 사본은 이 PR로 바뀌는 것이 없다(spec을 고치지 않음).

### 6. G5 보고

- 결론: merge 가능. 고친 지적 1(R-1 경미, 테스트만), 남은 지적 0(R-2 제안 기록만), 사람 결정 없음.
- merge: 중간 PR(D-4), 리드가 squash merge. 제목 `KAN-47: Suggestions of things worth trying API (PR 4) (#45)`.
- merge 뒤: Jira KAN-47은 화면 카드(KAN-48 PR 6b)까지 열어 둔다. KAN-48 PR 6b가 `GET /v1/ideas`를 쓴다.

### 7. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/45 |
| 리뷰 전 CI (QA 커밋 `6db54b7`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49418327469 (`test`, `ui`, `allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49418327544 (`build` success) |
| 리뷰 수정 커밋 CI (`1966830`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49421320825 (`test` 1475 passed·3 skipped, 커버리지 99.45%, perf 1 passed, `ui` 207 passed, `allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49421320782 (`build` success). 이 보고서를 더한 커밋의 CI도 다시 확인 |
| 테스트 리포트 | 위 실행의 artifact `allure-report`(14일), PR 요약 댓글. `AC19` → KAN-47 |

로컬 실행(리뷰 커밋 `1966830`): `uv run pytest -q -m "not ui and not perf"` → **1475 passed, 3 skipped**, 208 deselected(QA 시점 1473 + 리뷰 2). `ruff check`·`ruff format --check` 통과.
