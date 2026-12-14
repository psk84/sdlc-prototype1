# KAN-42 spec 리뷰 (스프린트 4)

작성: Review Agent · 2026-12-14 · 기준: spec `docs/specs/KAN-42/spec.md`(G2 승인 11:31), QA 보고서 `docs/qa/KAN-42/qa-report.md`. 이 spec의 Dev PR을 PR마다 절로 더한다.

## PR 2/6 KAN-39 R-14 (PR #29, `agent/dev-KAN-39`, 중간 PR)

### 1. 결론

**merge 가능.** spec 6장 그대로다. 차단·주요·경미 지적 없음. 사람 결정 항목 없음 → D-4 중간 PR 자동 merge 조건을 채운다.

### 2. 문서 대조표

| spec | 결과 | 확인 |
| --- | --- | --- |
| 6장 `state.todoSeq` | 맞음 | `loadTodos` 시작 때 `++state.todoSeq`, 응답 뒤 `seq !== state.todoSeq`면 버림. 기존 `todoStatus` 확인 유지 |
| 6장 사용자 바꾸기 | 맞음 | `clearScreen`(사용자 바꾸기 경로)에서 `summarySeq`와 같이 올림 |
| 6장 테스트 | 맞음 | `tests/ui/test_kan39_todo_race.py`, CI만. 고치기 전 커밋에서 실패, 고친 뒤 통과(QA) |
| 8장 매핑 | 맞음 | 이름 `test_r14_` → Allure story `R-14`·KAN-39 |
| 10장 크기 | 맞음 | 코드 +4줄(예상 약 20) |

### 3. 제안

| ID | 내용 | 처리 |
| --- | --- | --- |
| R-1 | 같은 순번 방식이 요약(`summarySeq`), 목록(`todoSeq`), 곧 활동 기록(`activitySeq`)에 세 번 쓰인다. 화면 PR에서 작은 도우미(`latest(name)`)로 묶을 수 있다 | 기록만. 화면 PR(6번째)에서 판단 |

PR에는 COMMENT 리뷰만 남긴다(승인 상태 없음).

## PR 4/6 KAN-44 활동 기록 조회 API (PR #31, `agent/dev-KAN-42-1`, 중간 PR)

기준: 기획서 S15 `AC15-1`~`AC15-5`, S14 `AC14-5`, 정책서 POL-38·POL-41, spec 1~4장·7~11장, QA 보고서 "PR 4/6 KAN-44 PR #31". 대상 head `97d87b2`(main `85661fc` 위 커밋 2개). 리뷰 커밋에서 R-2를 고쳤다.

### 1. 결론

**merge 가능.** spec 3.2·3.3·4장대로다. 주요 1건(R-2, 이상한 커서에서 500)은 이 PR에서 고치고 테스트를 더했다. 차단 0, 남은 주요 0, 사람 결정 항목 없음 → D-4 중간 PR 자동 merge 조건을 채운다(리뷰 커밋의 CI 통과 확인 뒤).

squash 제목은 `KAN-44: …`로 쓴다. 첫 커밋 메시지의 Jira 키가 KAN-43으로 잘못 적혔지만 코드 문제는 아니다(squash하면 사라진다).

### 2. 문서 대조표

| spec | 결과 | 확인 |
| --- | --- | --- |
| 1장 결정 요약 | 맞음 | 커서 방식 `GET /v1/activities`, 서버가 `outcome` 한 칸으로 계산 |
| 2장 패키지 구조 | 맞음 | `activity_query.py`(새), 포트 `ActivityReadRepository`, `SqlActivityReadRepository`, 라우터·스키마, `container.py` 조립. 테이블·마이그레이션 변경 없음. `StagedUnitOfWork.activity_reads`는 도구가 못 쓰게 막음 |
| 3.1 `MessageOut` | 맞음 | 칸은 PR #30에서 들어갔고 이 PR은 `AC14-5` 인수 테스트 2개만 더함 |
| 3.2 `ActivityOut` | 맞음 | 9칸 정확히. `state`, `request_id`, `seq`, `target_todo_id`는 스키마에 없음(명시 생성, API 테스트가 칸 집합을 대조). `attempted_at`은 `Z` UTC |
| 3.3 `outcome` | 맞음 | `outcome()`가 표 순서 그대로: ASK 안에서 PENDING(`expires_at > now`)→EXPIRED(PENDING이고 `<= now`, 또는 EXPIRED)→ALLOWED→DENIED→승인 요청 없음(CANCELLED/REFUSED), 그다음 DENY→REFUSED, `state` CANCELLED, TARGET_MISSING, `result_code` OK→DONE, 나머지 FAILED. 경계 `expires_at == now`는 만료(단위 테스트 있음). `expires_at`은 NOT NULL이라 None 분기는 방어용 |
| 4장 `limit` | 맞음 | 기본 20, 1~100 밖이면 400 `INVALID_REQUEST`. 숫자가 아니면 기존 검증 처리기로 400 |
| 4장 `cursor` | 다름 → 고침(R-2) | 형식 오류는 400이지만, UTC로 바꾸면 날짜 범위를 넘는 시각(예 `0001-01-01T00:00:00+05:00`)에서 `OverflowError`로 500이었다. 고친 뒤 400 |
| 4장 순서·커서 조건 | 맞음 | `ORDER BY attempted_at DESC, id DESC`, 다음 쪽 `attempted_at < t OR (attempted_at = t AND id < id)`. `limit+1`개를 읽어 더 있는지 판단, 마지막 항목으로 `next_cursor`. 같은 시각 묶음이 쪽 경계에 걸리는 경우를 API·인수 테스트가 봄 |
| 4장 범위 | 맞음 | `user_id` 조건이 항상 먼저. 남의 커서는 위치로만 쓰이고 그 사용자 기록만 나옴(AC15-3) |
| 4장 승인 상태 | 맞음 | `approval_requests`를 `activity_id`(+`user_id`, Dev 해석 1)로 왼쪽 조인. `ux_approvals_activity`가 unique라 기록 한 줄당 승인 요청은 최대 하나 → 줄이 늘지 않음 |
| 4장 한도 | 맞음 | 라우터·서비스가 사용량 저장소를 부르지 않음. `AC15-5` 인수 테스트 2개 |
| 4장 쓰기 | 맞음 | 읽기 UoW(`write=False`), `commit` 없음. 만료된 PENDING도 표시만 EXPIRED, DB는 PENDING 그대로(API 테스트) |
| 4장 보관(W-1) | 맞음 | `attempted_at >= now - activity_retention_days`. 지우기 기준(`< now - 90일`)과 맞물림. 경계(정확히 90일은 보임, 1초 넘으면 안 보임) 테스트 있음 |
| 7장 비기능·로그 | 맞음 | SQLite 실행 계획: `SEARCH activity_records USING INDEX ix_activity_user_attempted (user_id=? AND attempted_at>?)`, 승인 요청은 `ux_approvals_activity`로 조인. 같은 시각 안의 `id` 정렬만 임시 정렬. 로그는 기존 요청 로그 한 줄, 기록 내용 없음 |
| 8장 매핑 | 맞음 | `AC14-5`·`AC15-1/2/3/5` 인수(QA 10개), outcome 표·커서 단위, 커서·limit 400 API. `AC15-4`·도구 이름 표·늦은 응답은 화면 PR(6번째) |
| 9장 W-1·W-2 | 맞음 | W-1 위와 같음, W-2 `conversation_id` 응답에 있음. W-3~W-6은 화면 PR |
| 10장 PR 분할 | 맞음 | 4번째 중간 PR. 코드 +249줄(테스트 제외, 예상 약 120보다 큼: 포트·스키마·조립 포함), 400줄 기준 안 |
| 11장 SQ-2·SQ-4 | 맞음 | 대화별 거르기 없음, 메시지 본문·도구 입력 칸 없음 |
| 5·6장 | 해당 없음 | 화면 PR, KAN-39(PR #29) |

정책서: POL-38(본인만, 90일) 맞음, POL-41(최근 것부터 기본 20·최대 100·이어 보기·보이는 칸·남의 기록 안 보임·고치거나 지울 수 없음·한도 안 셈) 맞음. 의존 방향 `tests/unit/test_architecture.py` 통과(`activity_query.py`는 표준 라이브러리와 `app.application`·`app.domain`만 import). 비밀값·모델 이름 없음.

Dev 해석 2개는 spec 안에서의 구현 선택이라 받아들인다. 1) 조인에 `user_id`도 거는 이중 조건: 결과는 같고 안전하다. 2) 커서 안의 시각은 UTC ISO, 끝 `=` 제거, 시간대 없음·빈 id는 400: spec 4장 "base64url, 형식이 틀리면 400"과 맞다. spec 문구는 바꾸지 않았다.

### 3. 지적

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-2 | 주요 | `app/application/activity_query.py` `decode_cursor` | spec 4장 `cursor` "형식이 틀리면 400" | `fromisoformat`은 통과하지만 `astimezone(UTC)`에서 날짜 범위를 넘는 시각(`0001-01-01T00:00:00+05:00`, `9999-12-31T23:59:59-05:00`)이면 `OverflowError`가 잡히지 않아 500 `INTERNAL_ERROR`였다. 손으로 만든 커서에서만 생긴다 | 고침. 시간대·id 검사와 UTC 변환을 `try` 안으로 옮기고 `OverflowError`도 400으로. 단위 테스트 2개, API 테스트 1개 추가(고치기 전 코드에서 3개 실패 확인) |
| R-3 | 경미 | `CLAUDE.md` 7장 가짜 어댑터 표 | QA 보고서 3장 참고, reviewer 4장 하네스 요청 | "오래된 활동 기록 넣기" 줄에 칼럼 목록·예시 파일이 없어 QA가 찾아야 했다 | 고침. 필수 칼럼 예 `insert_record`, 칼럼을 골라 넣는 예 `seed`를 적음 |
| R-4 | 제안 | `app/adapters/outbound/persistence/repositories.py` `SqlActivityReadRepository.page` | 문서 근거 없음(spec 7장 기준은 채움) | 커서 조건이 `OR`이라 인덱스 범위의 위쪽 끝으로 쓰이지 않고, 뒤쪽 쪽일수록 커서보다 새 기록을 거르며 읽는다. `attempted_at <= t`를 한 줄 더 걸면 범위로 바로 시작한다. 사용자당 기록 수(90일 보관)에서는 지금도 spec 7장 기준 안 | 기록만 |
| R-5 | 제안 | `docs/specs/KAN-42/spec.md` 10장 | 10장 예상 줄 | 이 PR의 예상 줄(약 120)이 실제(249줄)의 절반이었다. 포트·스키마·조립·도구 차단 줄을 예상에 넣지 않은 것으로 보인다. 다음 spec의 PR 크기 예상에 참고 | 기록만 |

QA spec 질문: 없음. QA 하네스 요청: 없음(참고 1건은 R-3으로 처리).

AC 밖 spec 동작 테스트: W-1 경계, 커서 형식 오류, 승인 만료·허용 표시, 만료 표시 때 DB를 쓰지 않음, 같은 시각 `id` 정렬은 Dev 단위·API 테스트에 있다. 승인 거부(`APPROVAL_DENIED`) 표시는 단위 테스트만 있고 API 경로 테스트는 없지만, 조인 경로가 허용 표시와 같아 따로 더하지 않았다.

### 4. 남은 위험, merge 전 확인

- 같은 시각·`id` 정렬과 커서 조건은 로컬 SQLite로만 확인했다. PostgreSQL에서도 문자열 `id` 비교·`timestamp` 비교라 같은 결과로 보지만 운영 DB 테스트는 없다(QA 4장과 같음).
- main의 `deploy` 워크플로가 최근 merge마다 실패 중이다(`gitops-pr`의 `GITOPS_TOKEN` secret 없음, 사람 할 일, HANDOFF 0-4). main `CI`는 `85661fc`까지 모두 성공.
- merge 방법: squash, 제목 `KAN-44: Activity record query API (#31)`. merge 뒤 Jira KAN-44는 화면 PR(`AC15-4`)이 남아 완료로 옮기지 않는다.

### 5. 실행 숫자

- `uv run pytest -q`: **764 passed, 1 skipped**(실제 API 키 필요), 86 deselected(`ui` 85, `perf` 1). QA 때 761에서 리뷰 테스트 3개 추가.
- `uv run ruff check .`·`uv run ruff format --check .`: 통과.

### 6. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/31 |
| CI (QA head `97d87b2`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49213240626 (`test`, `ui`, `allure-report` success), image-build https://github.com/psk84/sdlc-prototype1/actions/runs/49213240887 (`build` success) |
| CI (리뷰 커밋) | push 뒤 같은 PR의 Checks 탭. D-4 merge 전에 오케스트레이터가 확인 |
| Allure | 위 실행의 artifact `allure-report`. `test_ac14_5_`는 story `AC14-5`·KAN-43, `test_ac15_N_`는 story `AC15-N`·KAN-44 |

PR에는 COMMENT 리뷰만 남긴다(승인 상태 없음).
