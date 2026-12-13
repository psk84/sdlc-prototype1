작성: Review Agent · 2026-12-13 · 대상: PR #20 (`agent/dev-KAN-28-1`, KAN-28 Dev PR 1/3, 중간 PR) · 기준: spec `docs/specs/KAN-28/spec.md`(G2 승인) 3.1·4·5·8·9·10·11장, 기획서 S10·S11, 정책서 POL-16·POL-29~32, QA 보고서 `docs/qa/KAN-28/qa-report.md`

## PR 1

### 1. 결론

**merge 가능.** 오늘 브리핑(S10)과 다가오는 일(S11)의 서비스, 도구 2개, API 2개, 시스템 프롬프트 줄이 spec대로 들어갔다. 차단·주요 지적 없음. 문서 1건(R-1)을 고쳤고 제안 2건을 기록했다. Dev 해석 5개는 모두 spec과 맞아 받아들였다. 사람 결정 항목 없음 → D-4 중간 PR 자동 merge 조건.

시작 시점 확인: CI `test`·`ui`·`build` 통과, `MERGEABLE`, base `main`.

### 2. 지적

| ID | 심각도 | 위치 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 경미(문서) | `CLAUDE.md` 구조표 | repo 인계 규칙 | "도구 5개"가 남아 있었다 | "도구 7개", 브리핑 서비스, `harness/`, 전송 표시 포트로 고침 |
| R-2 | 제안 | `briefing_service.py` `today()` | spec 8장 | 브리핑의 "오늘"을 도구 실행 시각으로 다시 계산한다. 시스템 프롬프트의 오늘은 준비 단계 시각이라, 자정을 걸친 메시지 하나 안에서 둘이 하루 다를 수 있다. 실제로는 몇 초 차이라 위험이 낮다 | 기록만. KAN-23 PR 2 레지스트리 실행기에서 `ToolContext.today`를 넘길지 검토 후보 |
| R-3 | 제안 | `assistant_tools.py` `todo_to_dict` | QA 보고서 메모 | 도구 결과의 시각은 `+00:00`, API는 `Z`. 둘 다 ISO-8601 UTC라 문제는 없지만, PR 3 화면이 둘을 섞으면 문자열 비교를 하지 말 것 | 기록만. PR 3 Dev에 전달 |

### 3. 문서 대조표

| spec | 결과 | 확인 |
| --- | --- | --- |
| 3.1 브리핑·다가오는 일 규칙 | 맞음 | `OPEN`만, 기한 지남/오늘/나머지, 정렬 기한→만든 시각→id, 제목 10개와 `more`, 오늘 포함 7일 |
| 4 도구 (S10, S11 몫) | 맞음 | `get_briefing`, `list_upcoming`(50개, `truncated`, `total`), 결과 형식이 API와 같음(해석 1), StagedTodos 위에서 같은 코드(4.5) |
| 4.6 시스템 프롬프트 | 맞음 | 브리핑 3줄. 반복 2줄은 PR 2(해석 4) |
| 5 API | 맞음 | `GET /v1/todos/briefing`, `/upcoming`. 읽기 UoW, 한도와 무관(POL-16, AC11-5), 결과 상한 없음(W-7), `TodoOut.repeat` 항상 null |
| 8 시계·시간대 | 맞음 (R-2 제안) | KST 날짜, 자정 경계(AC10-2) |
| 9 로그 | 해당 없음 | 새 로그 없음 |
| 10 AC 매핑 (PR 1 몫) | 맞음 | QA 10/10 |
| 11 PR 분할 | 맞음 | 코드 221줄(예상 약 250) |
| 2 의존 방향 | 맞음 | `schemas.py`(어댑터) → `briefing_service`(애플리케이션), 반대 없음. `test_architecture` 통과 |

### 4. Dev 해석 처리

모두 받아들임: 1 도구 결과에도 `repeat: null`(4.3 같은 형식), 2 `RepeatOut` 형식만, 3 50개 경계, 4 반복 프롬프트 줄은 PR 2, 5 `AssistantTools`가 BriefingService를 받거나 직접 만듦(container는 명시적으로 넘김).

### 5. 남은 위험과 merge

- R-2, R-3 기록만.
- merge: squash, 제목 `KAN-28: Today briefing and upcoming todos (PR 1/3) (#20)`. 중간 PR, D-4.

## PR 2

대상: PR #23 "KAN-28: Repeat todos (PR 2/3)" (`agent/dev-KAN-28-2`, KAN-28 Dev PR 2/3, 중간 PR) · 범위: `cb9ac73..HEAD`에서 main merge가 가져온 문서(`docs/HANDOFF.md`, `docs/briefs`, `docs/sprints`, `README.md`)를 뺀 변경. 커밋 42596f7, 7bb4a45, 374aff8(로컬 세션), 8f59fd0, f89f203(Dev), 707f854(QA) · 기준: spec 3.2·3.3·4.1·4.4·4.5·4.6(반복 줄)·5(`TodoOut.repeat`, `PATCH` 기한 검사)·7·9·11~13장, 정책서 POL-12·17·25·33~35, 기획서 S12, 하네스 설계 `docs/design/harness.md`, KAN-23 spec(모아 두기·활동 기록), QA 보고서 "# PR 2"

### 1. 결론

**merge 가능.** 반복 할 일(S12)의 도메인 함수, 저장소·마이그레이션 `0004`, `TodoService` 반복 규칙, 도구 `repeat` 인자·`next`, 시스템 프롬프트 반복 2줄, `TodoOut.repeat`와 `PATCH` 기한 검사가 spec대로 들어갔다. 차단·주요 지적 없음. 경미 3건(R-4 모아 두기 경계, R-5 인계 문서, R-6 빠진 테스트)을 Review가 Dev 역할로 고쳤고, 경미 1건·제안 1건은 기록만 했다. QA 참고 3건은 모두 spec에서 답을 찾아 결정했다. 사람 결정 항목 없음 → D-4 중간 PR 자동 merge 조건.

시작 시점 확인: 브랜치가 최신 main(8a09459)을 포함, 충돌 없음. CI 결과는 이 세션에서 보지 않았다(GitHub를 쓰지 않음). push 뒤 오케스트레이터가 CI `test`·`ui`·`build`를 확인한다.

### 2. 지적

| ID | 심각도 | 위치 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-4 | 경미 | `app/application/harness/staging.py` `StagedTodos.save` | spec 4.5, KAN-23 spec 4.5(DH-4) | 다음 회차의 `AddOp.requires`는 DB 할 일만 담았다. 한 메시지 안에서 회차 r을 완료(c1, 다음 회차 n1 추가)하고 이어서 n1을 완료(c2, n2 추가)했는데 루프 중 화면에서 r을 지우면, c1(n1 추가 포함)은 건너뛰지만 c2의 n2 추가는 적용되고 활동 기록도 `APPLIED`였다. "대상 회차가 없어 건너뛰면 다음 회차 추가도 함께 건너뛴다"와 다르다. 드문 경쟁이라 경미 | 앞 묶음이 추가한 할 일을 바꾸면 그 할 일도 `touched`에 넣어 `requires`에 묶는다(같은 묶음의 추가는 제외). 테스트 `test_next_of_next_is_skipped_when_first_next_was_skipped` 추가, `test_complete_repeat_added_in_same_request` 기대값 갱신. 3cb4f28 |
| R-5 | 경미(문서) | `CLAUDE.md` 2·3장, "가짜 어댑터 사용법" | repo 인계 규칙, QA 하네스 사용 | 상태가 "PR 2 개발 중 정지, PR 없음"에 멈춰 있었고, 반복 할 일 직접 넣기(5번째 인자 `repeat`)와 `complete()`의 `CompleteResult` 반환이 표에 없었다(PR 본문에만 있음) | 상태 3줄 갱신, "반복 할 일 직접 넣기 (KAN-28)" 행 추가. 이 보고서 커밋 |
| R-6 | 경미(테스트) | `tests/unit/test_todo_service_repeat.py` | spec 3.3 (5), 13장 SQ-1, POL-33 | QA 참고 3(`DONE` 반복 회차의 기한을 규칙에 안 맞는 날로 고치거나 지우기)을 덮는 테스트가 없었다. 구현은 3.3 (5)대로 거절한다 | 테스트 `test_done_occurrence_due_still_follows_its_rule`(2개) 추가: `DUE_DATE_NOT_IN_REPEAT` / `REPEAT_NEEDS_DUE_DATE`, 데이터 그대로, 새 회차 없음. 28314e1 |
| R-7 | 경미 | `app/domain/repeat.py` `to_dict`, `tools/todo_tools.py` `repeat_to_dict`, `schemas.py` `RepeatOut.of` | 중복 | 같은 `{"kind", "weekdays"}` 변환이 세 곳에 있고, `domain/repeat.to_dict`는 테스트만 쓴다 | 기록만. 동작 차이 없음. PR 3에서 정리하거나 그대로 둔다 |
| R-8 | 제안 | `app/application/harness/staging.py` `StagedUnitOfWork.groups`, `activity.py` `finalize` | KAN-23 spec 5.3 | (PR 2 이전부터, 코드 읽기 기준) c1이 고친 보통 할 일을 c2가 완료하면 상태 변경이 c1의 변경에 합쳐져 c2 묶음이 비고, 대상이 지워져 c1을 건너뛰어도 c2 활동 기록은 `APPLIED`가 된다. 반복 할 일은 다음 회차 추가가 c2에 남아 바르게 `TARGET_MISSING`이 된다(테스트 있음) | 기록만. KAN-23 후속 후보(R-5·R-6과 함께). PR 2가 들인 `OpGroup.touched`로 고칠 수 있다 |

PR 1의 R-3(도구 결과 시각 `+00:00`, API `Z`)은 이번에도 바꾸지 않는다.

### 3. 문서 대조표

| spec | 결과 | 확인 |
| --- | --- | --- |
| 2 바뀌는 파일·의존 방향 | 맞음 | `domain/repeat.py`는 표준 라이브러리와 `domain.models`만 import. 저장소 어댑터 → `domain.repeat`(저장 형식), 반대 없음. `test_architecture` 통과 |
| 3.2 규칙 표현·함수 | 맞음 | `RepeatKind`·`Weekday`·`Repeat(frozen)`, `Todo.repeat`. `parse_repeat`(대소문자 그대로, 모르는 키 무시, DAILY 요일 금지, WEEKLY 1~7개·중복 금지·월→일 정렬), `matches`, `first_on_or_after`(오늘 포함, 7일 안), `next_due`(뒤인 첫 날, 오늘보다 이르면 오늘 이후 첫 날), `label` |
| 3.2 규칙 표 | 맞음 | 기한 필수, 기한 없이 만들면 첫 맞는 날, 맞는 과거 기한 허용, 다음 회차 내용(새 id, 완료 당시 제목·규칙, `created_at=now`), 다시 완료 시 새 회차 없음, 완료 회차 규칙 유지, 반복 끄기, 회차 지우기, `REPEAT_ON_DONE`, W-2·W-3 |
| 3.3 TodoService | 맞음 | `add` 순서 제목 → 기한 형식 → 규칙 → 맞춤. `update` (1) `NO_CHANGES`에 `repeat` 포함 (2) 형식 (3) 찾기 (4) `REPEAT_ON_DONE` (5) 최종 규칙·기한(규칙만 바꾸면 W-3 옮기기). `complete`가 `CompleteResult(todo, next)`, `OPEN → DONE`일 때만 다음 회차. 오류 코드 4개와 문구가 표와 글자 그대로 |
| 4.1 결과 형식 | 맞음 | 모든 도구의 할 일에 `repeat`. DAILY는 `weekdays: []`(5장 `RepeatOut`과 같게, QA 참고 1) |
| 4.4 기존 도구 | 맞음 | `add_todo`·`update_todo` 스키마(`enum`, `uniqueItems`, `maxItems: 7`, `required: ["kind"]`, update는 `anyOf` null), 설명 문장 3개 글자 그대로, `update_todo`는 키가 있으면 null도 넘김, `complete_todo` 결과 `next` |
| 4.5 모아 둔 변경 | 맞음 (R-4 고침) | 다음 회차가 같은 도구 호출의 묶음에 들어가고(`AddOp.requires`), 같은 메시지의 뒤 도구가 다음 회차를 봄, 완료한 회차가 적용 전에 지워지면 다음 회차도 건너뛰고 활동 기록 `TARGET_MISSING`(`tests/api/test_repeat_flow.py`). 활동 기록 대상은 완료한 회차 |
| 4.6 시스템 프롬프트 | 맞음 | 반복 2줄 글자 그대로(단위·인수 테스트) |
| 5 API | 맞음 | `TodoOut.repeat`(목록·브리핑·다가오는 일·`PATCH` 응답). `PATCH`는 `repeat`를 받지 않음(`UpdateTodoIn`에 칼럼 없음, 무시). 반복 할 일의 기한을 안 맞는 날로·null로 → 400 `INVALID_REQUEST`, 문구는 3.3 표. 새 HTTP 에러 코드 없음 |
| 7 저장소 | 맞음 | `repeat_rule VARCHAR(40) NULL`(최장 34자), 형식 `DAILY` / `WEEKLY:MON,THU`, 읽을 때 모르는 값 `ValueError`(왕복 검사까지), 인덱스 추가 없음, `0004` `down_revision = 0003_activity_records`, downgrade `batch_alter_table`, 기존 행 NULL(마이그레이션 테스트 2개) |
| 8 시계 | 맞음 | 첫 기한·다음 회차 기한 모두 `kst_today(clock.now())` |
| 9 로그 | 맞음 | 새 로그 없음. 활동 기록은 도구·대상 id·제목·결과 코드뿐, 반복 규칙·기한 없음(POL-17, POL-38) |
| 10 AC12-1~6 | 맞음 | QA 37개(AC 12, spec 동작 25) 통과 |
| 11 PR 분할·커밋 단위 | 맞음 | 커밋 5개가 spec 순서, `app/` +386/-35(R-4 포함, 예상 약 300). 새 도구 없음 |
| 12 W-2·W-3·W-5·W-6 | 맞음 | 보통 할 일에 반복 켜기, 규칙만 바꾸면 기한 옮기기, 요일 7개 WEEKLY, `PATCH` 400(화면 부분은 PR 3) |
| 13 SQ-1~SQ-3 | 맞음 | SQ-1 `REPEAT_ON_DONE`(DONE 보통 할 일에 켜기 포함), SQ-2 범위 밖, SQ-3 DONE 회차는 DONE 목록에만 |
| 하네스 정책표 | 맞음 | 등록 도구 7개 모두 `DECISIONS`에 있음(`test_policy_table_allows_every_registered_todo_tool`). 이번 PR은 새 도구 없음 |

정책서: POL-12(반복 만들기·바꾸기·끄기를 대화로), POL-25(반복 규칙 수정, DONE 수정 시 상태·시각 유지), POL-33·34·35를 코드와 테스트에서 하나씩 확인했다. POL-17은 9장 행.

### 4. QA 참고 처리

| 참고 | 결정 | 근거·반영 |
| --- | --- | --- |
| 1 도구 결과의 DAILY `weekdays` 표기 | 빈 배열 `[]`로 API와 같다. 바꿀 것 없음 | spec 4.1 "모든 도구 공통" 형식이 5장 `RepeatOut`(`DAILY`면 `weekdays: []`)과 같다. `test_repeat_to_dict`가 고정 |
| 2 반복 끄기와 기한 지우기를 한 번에 | 허용이 맞다 | 3.3 (5)는 "최종 규칙이 있으면" 기한을 요구한다. 최종 규칙이 없으면 검사 대상이 아니다. 문구 "반복을 먼저 꺼 주세요"는 기한만 지울 때의 안내다. `test_update_repeat_off_and_clear_due_together`(Dev), QA 테스트가 고정 |
| 3 `DONE` 반복 회차의 기한을 안 맞는 날로 고치기 | 거절(`DUE_DATE_NOT_IN_REPEAT`, 지우기는 `REPEAT_NEEDS_DUE_DATE`)이 맞다 | SQ-1의 "제목·기한 고치기는 기존대로 허용"은 `REPEAT_ON_DONE`으로 막지 않는다는 뜻이고, 3.3 (5)와 POL-33("반복 할 일은 기한이 반드시 있다", 기한은 규칙에 맞아야)은 상태와 상관없이 규칙이 남은 할 일에 적용된다. 완료한 회차는 규칙을 그대로 가진다(3.2). 구현이 이미 이렇게 동작했고 R-6 테스트로 고정. spec 문구는 고치지 않았다(같은 뜻으로 읽힘) |

### 5. 실행 결과

| 명령 | 결과 |
| --- | --- |
| `uv run pytest -m "not ui and not perf" --cov --cov-fail-under=85` | 624 passed, 1 skipped(실제 API 테스트, 키 없음), 56 deselected. 커버리지 99.58% (QA 시점 621 + R-4 1 + R-6 2) |
| `uv run pytest -m perf` | 1 passed |
| `uv run ruff check . && uv run ruff format --check .` | 통과 |
| `uv run pytest -m ui` | 이 세션에는 브라우저가 없어 실행하지 않음(55개 수집). PR 2는 화면을 바꾸지 않았다. CI `ui`로 확인 |

로컬 인터프리터는 CPython 3.13이다(repo에 `.python-version` 없음). CI는 3.12.

### 6. 남은 위험과 merge

- 실제 LLM이 "매주 월·목"을 4.4 스키마대로 `repeat`로 바꾸는지, 다음 마감일을 답하는지는 각본 테스트 범위 밖이다(QA 보고서 4장). 키가 있는 실제 API 테스트나 운영 관찰로 본다.
- PostgreSQL에서 `0004`는 실행하지 않았다(SQLite만). `add_column`·`drop_column` 하나라 위험은 낮다. 첫 배포에서 마이그레이션 로그를 본다.
- R-7, R-8 기록만. R-3은 PR 3 Dev에 다시 전달.
- `docs/HANDOFF.md` 0장은 main에서 온 정지 시점 기록이다. merge 뒤 main 기준으로 갱신한다.
- merge: squash, 제목 `KAN-28: Repeat todos (PR 2/3) (#23)`. 중간 PR, D-4 조건(merge 가능, 사람 결정 없음) 충족. push 뒤 CI 통과·충돌 없음을 다시 확인하고 merge한다. merge 뒤 Jira KAN-31 완료, 다음은 KAN-28 PR 3(화면 S13, 마지막 PR, G5).

사람이 확인할 것:

(없음)
