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

## PR 6/6 화면 (PR #33, 마지막 PR)

작성: Review Agent · 2026-12-14 · 대상: PR #33 (`agent/dev-KAN-42-2`, 리뷰 시작 head `1a5ca82`, base `main` `9d311f8`, spec 10장 순서 6번, 6개 중 마지막 PR) · 기준: 기획서 S14 `AC14-1`~`AC14-4`, S15 `AC15-4`, S16 `AC16-10`, 정책서 POL-22·POL-40~44와 8장 화면 문구, spec KAN-42 5장(5.1~5.5)·8장·9장(W-3~W-6)·11장(SQ-1·SQ-3·SQ-4), spec KAN-36 4.7·5장(5.1·5.2·5.4)·12장 SQ-3·SQ-4, QA 보고서 "PR 6/6 화면 (PR #33)"(KAN-42, KAN-36), PR 본문 "spec과 다르게 해석한 점" 5개

번호는 이 문서 안에서 이어진다(PR #31 절의 R-2~R-5 다음). KAN-36 쪽 화면(승인 영역·알림 표시)도 이 절에서 다루고 `docs/review/KAN-36/review.md`에는 가리키는 짧은 절만 둔다.

### 1. 결론

**merge 가능.** 화면이 spec KAN-42 5장과 KAN-36 승인 API·SQ-4대로 동작하고, 문구는 `messages.js` 한 곳에서 정책서 8장과 같다. 주요 1건(R-7: 대화를 고른 직후 결정하면 결정 전 내용의 늦은 메시지 목록 응답이 붙인 알림을 덮음)은 이 PR에서 고치고 화면 테스트 1개를 더했다(고치기 전 코드에서 CI `ui` 실패 확인). 경미 5건(R-6, R-8부터 R-11까지)도 고쳤고 제안 1건(R-12)은 기록만. 차단 0, 남은 주요 0, **사람 결정 항목 없음**. Dev 해석 5개는 모두 spec이 정하지 않은 자리의 선택이라 받아들이고 spec 5.1·5.4·새 5.6에 적었다(R-9).

마지막 PR이고 D-6이 꺼져 있으므로 merge하지 않는다. 사람 G5에서 merge를 정한다.

시작 시점 확인: `1a5ca82`의 CI `test`·`ui`·`allure-report`·`build` 모두 success, PR `mergeable: true`. main 워크플로(I-27): CI `9d311f8` success, `deploy`는 `GITOPS_TOKEN` 없음으로 계속 실패(알려진 사람 할 일, HANDOFF 0-4).

### 2. 문서 대조표

| spec / 정책 | 결과 | 확인 |
| --- | --- | --- |
| KAN-42 5.1 AI 고지 | 맞음 | `#user-dialog` 안 `#ai-notice-intro`(문구 spec과 같음)와 `#open-guide-from-intro`, 상단 바 `#ai-notice`. 닫기·숨기기 없음. 대화 상자는 `show()`(W-4). ID 입력(모달) 위에서만 `showModal()`(해석, R-9로 spec에 적음) |
| KAN-42 5.2 이용 안내 | 맞음 | `GUIDE_SECTIONS` 5부분이 spec 1~5번과 같은 내용·순서. 숫자 100·90·24에 설정 기본값 주석, `test_guide_numbers.py`가 `Settings()` 기본값·다른 숫자 없음·제목 순서를 대조(SQ-1). 닫기 버튼과 Esc(비모달이라 화면이 keydown으로 닫음) |
| KAN-42 5.3 메시지 표시 | 맞음 (R-7 고침) | `ai_generated === true`에만 `.ai-badge`, `role == notice`는 `.message.notice`와 "알림", 본문 `.message-text`. 결정 알림은 열린 대화가 그 대화일 때만 끝에 붙임(같은 id 중복 없음), 대화 목록은 다시 읽지 않음(SQ-4). 대화를 고른 뒤 메시지 목록 응답이 오기 전에 결정하면 알림이 사라졌다 → R-7 |
| KAN-42 5.4 활동 기록 보기 | 맞음 (R-9 문구) | 열 때마다 `limit=20`으로 처음부터(W-3), `next_cursor`가 있을 때만 `#activity-more`. 줄 `{도구} · {결과}` / `{제목 또는 "대상 없음"} · {위험} · {KST YYYY-MM-DD HH:mm}`, `APPROVED`·`GRANTED` 접두, `TOOL_LABELS`·`RISK_LABELS`·`OUTCOME_LABELS`(spec 3.3의 9개 값), 표에 없는 도구 이름 그대로(W-6), 빈 목록 문구, 실패는 `#activity-notice`. 버튼 글자 "기록 더 보기"와 위험 등급 없는 기록은 해석 3·4(spec에 적음) |
| KAN-42 5.4 늦은 응답 | 맞음 | `activitySeq`를 닫기·`close` 이벤트·다시 열기·사용자 바꾸기에서 올리고, 응답 때 `generation`·순번·대화 상자 열림을 모두 확인. Dev 화면 테스트 2개(사용자 바꾸기, 다시 열기)와 QA 1개 |
| KAN-42 5.5 선택자 | 다름 → 고침(R-8) | 표에 승인 영역 행이 없었다("같은 PR에서 더한다"). 실제 선택자로 채움 |
| KAN-42 6장 R-14 | 해당 없음 | PR #29에서 merge. 이 PR은 `todoSeq`를 바꾸지 않음 |
| KAN-42 7장 | 맞음 | 서버 로그·API 변경 없음(`notices.py`는 docstring만) |
| KAN-42 8장 매핑 | 맞음 | `AC14-1`~`AC14-4`·`AC15-4`·`AC16-10`·도구 이름 표 대조·활동 기록 늦은 응답이 적힌 위치에 있음(Dev 36개, QA 26개, 단위 5개). 화면은 CI `ui`로 판정(I-20) |
| KAN-42 9장 W-3~W-6 | 맞음 | W-3 다시 읽기, W-4 `show()`, W-5 사용자 바꾸기에서 `closeActivity`·`closeGuide`, W-6 이름 그대로 |
| KAN-42 10장 PR 분할 | 맞음(크기는 큼) | 마지막 PR, 사람 G5(D-6 꺼짐). `app/` +558줄(테스트 제외, 예상 약 350, 400줄 기준을 넘음). 화면 파일 세 개를 함께 바꾸는 한 덩어리라 나누지 않은 것은 spec 10장 계획대로다. CSS 중복 20줄(R-6)을 빼면 +538 |
| KAN-42 11장 SQ-1·SQ-3·SQ-4 | 맞음 | SQ-1 정적 문구+대조 테스트, SQ-3 `TOOL_LABELS` 대조(`test_tool_labels.py`, 읽기 도우미가 7줄을 다 읽는지도 확인), SQ-4 대화 목록 안 읽음 |
| KAN-36 5.1 목록 | 맞음 | `GET /v1/approvals?status=PENDING`을 시작·전송 뒤·결정 뒤에 읽음. `approvalSeq`와 `generation`으로 늦은 응답을 버림(Dev 테스트 2개: 사용자 바꾸기, 결정 뒤 늦은 목록) |
| KAN-36 5.2 결정 | 맞음 | 본문 `{choice}`, 성공 시 줄 빼기·알림·승인 목록·할 일 영역 다시 읽기. 요청 중 모든 승인 버튼 잠금(클릭 처리기도 `approvalBusy` 확인). 404·409 이미 결정은 문구+목록 다시 읽기, 409 답하는 중·503은 문구만+줄 남김(W-4), 401은 ID 입력으로 |
| KAN-36 5.4 화면 문구 | 맞음 | `APPROVAL_NOT_FOUND`·`APPROVAL_ALREADY_DECIDED` 문구가 spec 5.4·정책서 8장 표와 글자까지 같음. `SEND_IN_PROGRESS`·`LLM_UNAVAILABLE`·`INTERNAL_ERROR`도 8장과 같음 |
| KAN-36 `AC16-10` 승인 영역 | 맞음 (R-9 문구) | 대화 밖(상단 바 아래 `section`), 무엇을(도구 이름)·어떤 할 일에(제목)·언제(요청·만료 시각), 버튼 3개. 자리·빈 상태·"언제" 형식은 해석 1·2(spec 5.6에 적음) |
| 정책서 POL-22 | 맞음 | 새 글자는 모두 `textContent`(`textElement`). `innerHTML` 사용 없음. HTML 제목 테스트가 활동 기록·승인 영역 둘 다 있음 |
| 정책서 POL-40~44 | 맞음 | 고지 끌 수 없음(POL-40), 활동 기록 보이는 칸만(POL-41, 입력·본문 없음), 승인은 화면 버튼으로만(POL-42), 선택지 세 개·24시간(POL-43), 알림 표시와 AI 표시 없음(POL-44) |
| 접근성 기본 | 맞음 (R-12 제안) | 대화 상자 `aria-labelledby`, 닫기 버튼 `aria-label`("이용 안내 닫기", "활동 기록 닫기"), 승인 영역 `aria-labelledby`, 오류 문구 `role=alert`, 모든 버튼에 글자 있음 |

AC 밖 spec 동작 테스트(reviewer 4장 4번, I-16): 결정 성공 뒤 할 일 영역 다시 읽기, 결정 실패 4종(404·409 두 종류·503), 요청 중 버튼 잠금, 목록 실패 문구, 활동 기록 더 보기 실패(줄·버튼 남음), 401, 이용 안내 열린 채 사용자 바꾸기가 Dev 화면 테스트에 있다. 응답 순서 경합(I-21): 같은 화면을 갱신하는 요청은 승인 목록(`approvalSeq`), 활동 기록(`activitySeq`), 메시지 목록(R-7)이다. 앞의 둘은 Dev 테스트가 있었고 메시지 목록과 결정 알림의 경합은 테스트가 없어 R-7로 더했다. I-22(측정 테스트)는 해당 없음.

### 3. Dev 해석 판단

| # | Dev 해석 | 판단 | 근거·처리 |
| --- | --- | --- | --- |
| 1 | 결정 전 요청이 없으면 승인 영역을 숨김(오류 문구가 있으면 보임), 자리는 상단 바 아래 세 칸 밖 | 받아들임 | KAN-36 spec·`AC16-10`은 "대화 밖"만 정한다. 빈 영역을 늘 보이면 세 칸 화면 높이를 줄인다. 오류 문구가 있을 때 보이게 한 것은 결정 실패를 놓치지 않게 한다. spec 5.6(R-9) |
| 2 | "언제" = `요청 YYYY-MM-DD HH:mm · YYYY-MM-DD HH:mm까지`(KST) | 받아들임 | `AC16-10` "언제"를 요청 시각으로 채우고 만료(POL-43 24시간)도 보인다. 시각 형식은 5.4와 같다. spec 5.6(R-9) |
| 3 | 위험 등급이 없는 기록은 그 칸을 뺌 | 받아들임 | `risk`는 표에 없는 도구에서 `null`(spec 3.2). 빈 칸이나 "null"보다 낫고 W-6과 같은 취지. spec 5.4(R-9) |
| 4 | "더 보기" 대신 "기록 더 보기" | 받아들임 | 선택자는 spec대로 `#activity-more`. 비모달이라 대화 목록의 "더 보기"와 같은 화면에 함께 있어 접근성 이름이 겹친다. spec 5.4(R-9) |
| 5 | 이용 안내·활동 기록은 한 번에 하나 | 받아들임 | 두 대화 상자가 같은 고정 자리(`.side-dialog`)에 떠서 겹치면 아래 것을 볼 수 없다. spec 5.1(R-9). 덧붙여 ID 입력(모달) 위에서만 `showModal()`도 같은 곳에 적음 |

### 4. 지적

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-6 | 경미 | `static/styles.css` `@media (max-width: 899px)` | 중복 정리 | 승인 영역 규칙 19줄이 좁은 화면 블록 안에 한 번 더 들어가 있었고(같은 값이라 동작은 같음) `.layout` 줄 들여쓰기가 깨져 있었다. 붙여 넣기 실수로 보인다 | 고침(`dc0a14e`). 블록을 원래 두 줄로 되돌림 |
| R-7 | 주요 | `static/app.js` `selectConversation` | spec 5.3 "지금 열린 대화가 그 대화면 목록 끝에 붙인다", KAN-36 SQ-4, I-21 | 대화를 고르면 메시지를 비우고 목록을 읽는데, 그 응답이 오기 전에 결정하면 알림을 붙인 뒤 결정 전 내용의 응답이 `state.messages`를 통째로 바꿔 알림이 사라졌다(대화를 다시 열면 보임, 데이터 손실은 없음). Dev가 PR에 남긴 열린 메모와 같은 경우. 같은 틈에서 화면이 붙인 보낸 메시지도 같은 이유로 사라질 수 있었다 | 고침(`688dcaa`). 응답이 오면 응답 목록 뒤에, 응답에 없는 id의 메시지(읽는 동안 화면이 붙인 것)를 남긴다. 화면 테스트 `test_ac16_10_notice_survives_message_load_that_started_before_decision`(`b9c78ed`): 메시지 GET을 `page.route`로 붙잡아 결정 전 내용을 받아 두고, 결정 → 늦게 놓기 → 알림이 남고 맨 끝인지 확인. 고치기 전 커밋에서 CI `ui` 실패("expected count 3, actual 2"), 고친 뒤 통과 |
| R-8 | 경미(문서) | spec KAN-42 5.5 | spec 5.5 "같은 PR에서 이 표에 더한다", 문서는 코드와 맞아야 함(QA 참고) | 승인 영역 선택자가 표에 없었다 | 고침. 승인 영역 행과 실제 하위 선택자(`.message-text`, `.activity-what`·`.activity-detail`, `.approval-what`·`.approval-time`, `#approval-notice`, 닫기 버튼 이름)를 채움 |
| R-9 | 경미(문서) | spec KAN-42 5.1·5.4·5.6(새), KAN-36 변경 이력 | Dev 해석 1~5 | 받아들인 해석이 spec에 없었다 | 고침. 3장 표대로 적고, 승인 영역 화면 규칙(자리·읽는 때·줄 모양·잠금·오류별 처리·R-7)을 5.6으로 묶음. 변경 이력 "Review 정리(R-8·R-9)" |
| R-10 | 경미(문서) | `CLAUDE.md` 2장 표, 3장 "단계" | 문서 일치 | 2장 파이프라인 표의 머리 줄(`| 단계 | skill | 산출물 |`)이 3장 "단계" 값으로 덮여 있었고, 3장 "단계"는 #32를 "리뷰 merge 가능"으로 남겨 두었다 | 고침. 머리 줄을 되돌리고 3장을 지금 상태로 |
| R-11 | 경미(문서) | `CLAUDE.md` 3장 "테스트", `README.md`, 계획서·wiki Dev 6 행 | 실행 결과 | 비화면 테스트를 796개로 적었다. 실행은 795 passed, 1 skipped이고, 이전 기록(790개 등)은 통과 수로 적었다 | 고침. 795개로 맞추고 화면 수를 148개(리뷰 1개 포함)로 |
| R-12 | 제안 | `static/app.js` `renderApprovals` | 문서 근거 없음 | 승인 요청이 여러 개면 줄마다 버튼 이름이 같아("한 번 허용") 화면 읽기 프로그램에서 어느 할 일의 버튼인지 버튼만으로는 알 수 없다. 버튼에 `aria-describedby`로 그 줄의 `.approval-what`를 잇는 방법이 있다 | 기록만. 다음 화면 작업 후보 |

QA spec 질문: 없음. QA 하네스 요청: 없음. QA 참고(spec 5.5 미갱신)는 R-8로 처리.

확인했고 지적 없음:

- 버튼 잠금: `decideApproval` 첫 줄의 `approvalBusy` 확인과 클릭 처리기의 확인이 겹쳐 두 번 누르기·다른 줄 누르기를 막는다. 결정 중 다른 목록 응답이 와서 줄을 다시 그려도 `renderApprovals`가 `applyApprovalBusy`로 다시 잠근다. 사용자를 바꾸면 `clearScreen`이 잠금을 푼다(이전 `generation`의 `finally`는 풀지 않음).
- 결정 성공 뒤 목록 다시 읽기가 순번을 올리므로, 결정 전에 시작한 목록 응답은 버려진다(Dev 테스트 `stale_list_response`).
- 알림 중복: 서버 응답과 붙인 알림이 같은 id면 한 번만(기존 `appendNoticeMessage` + R-7의 id 합치기).
- 숫자·표 대조 테스트 두 파일은 정규식이 줄을 빠뜨리면 실패하도록 개수도 본다.

### 5. 남은 위험, merge 전 확인

- 화면 테스트는 CI 리눅스 chromium 하나로만 돈다(QA 4장과 같음). 색·정렬 같은 그림 모양은 사람이 화면을 열어 보면 좋다: `uv run uvicorn app.main:app --reload` 뒤 `http://127.0.0.1:8000/`, 대화에서 "할 일 지워줘"(가짜 LLM은 도구를 부르지 않으므로 실제 LLM 또는 테스트 각본 필요).
- `APPROVAL_NOT_FOUND`(404)·`LLM_UNAVAILABLE`(503) 화면 문구는 요청 가로채기로만 확인했다(실제 서버로 만들기 어려움).
- main의 `deploy` 워크플로가 merge마다 실패 중(`GITOPS_TOKEN` 없음, 사람 할 일, HANDOFF 0-4). main `CI`는 `9d311f8`까지 성공.
- spec KAN-42 5장 변경(R-8·R-9)과 KAN-36 변경 이력 한 줄은 merge 뒤 Confluence·Notion 사본에 반영한다.

### 6. 실행 숫자

- `uv run pytest -q`: **795 passed, 1 skipped**(실제 API 키 필요), 149 deselected(`ui` 148, `perf` 1). 리뷰는 비화면 테스트를 더하지 않았다.
- `uv run pytest -m ui --collect-only -q`: **148개**(Dev 121 + QA 26 + 리뷰 1). 로컬은 import 확인만, 판정은 CI `ui`(I-20).
- `uv run ruff check . && uv run ruff format --check .`: 통과.

### 7. CI 실행·리포트 링크 (I-26)

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/33 |
| CI (리뷰 시작 head `1a5ca82`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49223121652 (`test`, `ui` 147 passed, `allure-report` success), image-build https://github.com/psk84/sdlc-prototype1/actions/runs/49223121606 (`build` success) |
| CI (R-7 테스트만, 고치기 전 `b9c78ed`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49224142071 (`ui` failure: 새 테스트 1개 실패, 147 passed. 의도한 실패) |
| CI (R-7·R-6 고친 뒤 `dc0a14e`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49224642515 (`test`, `ui` 148 passed, `allure-report` success), image-build https://github.com/psk84/sdlc-prototype1/actions/runs/49224642508 (`build` success) |
| CI (이 보고서 커밋) | 같은 PR의 Checks 탭(커밋 전에 실행 번호를 적을 수 없음). 문서만 바뀜 |
| Allure | 위 실행의 artifact `allure-report`(14일), PR 요약 댓글. `test_ac14_N_`는 story `AC14-N`·KAN-43, `test_ac15_4_`는 `AC15-4`·KAN-44, `test_ac16_N_`는 `AC16-N`·KAN-36(R-7 테스트는 `AC16-10`) |
| main 워크플로 (I-27) | CI `9d311f8` success, `deploy` 실패(`GITOPS_TOKEN` 없음, 사람 할 일) |

### 8. 사람 결정 항목과 G5

- 사람 결정 항목: **없음.**
- PR에는 COMMENT 리뷰만 남긴다(승인 상태 없음). 마지막 PR이고 D-6 꺼짐 → agent는 merge하지 않고 **사람 G5**를 기다린다.
- merge 방법: squash, 제목 `KAN-42: Screens for AI notice, activity view and approval area (#33)`. 사람이 "merge해줘"라고 하면 head의 CI·충돌을 다시 확인하고 squash merge(D-3).
- merge 뒤: Jira KAN-43·KAN-44·KAN-36 완료, 에픽 KAN-42 완료 여부 확인(KAN-21은 열림 유지), `CLAUDE.md`·`README.md`·HANDOFF를 main 기준으로, spec 사본 반영, 그다음 스프린트 4 회고와 Jira 스프린트 종료. 브랜치 삭제는 사람이 요청할 때만.
