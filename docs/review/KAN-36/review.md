# KAN-36 spec 하네스 증분 리뷰 (스프린트 4)

작성: Review Agent · 2026-12-14 · 기준: spec `docs/specs/KAN-36/spec.md`(G2 승인 11:31), QA 보고서 `docs/qa/KAN-36/qa-report.md`. 이 spec의 Dev PR(KAN-38, KAN-36 PR 1, KAN-37)을 PR마다 절로 더한다.

## PR 1/6 KAN-38 R-5·R-6 (PR #28, `agent/dev-KAN-38`, 중간 PR)

### 1. 결론

**merge 가능.** R-5(실패 처리 두 트랜잭션으로 나누기)와 R-6(적용 전 표시 소유 확인)이 spec 6장 그대로 들어갔다. 차단·주요 지적 없음. 경미 1건(R-1, spec 테스트 위치)과 리포트 매핑 1건(R-2, I-25)을 고쳤다. 사람 결정 항목 없음 → D-4 중간 PR 자동 merge 조건을 채운다.

시작 시점 확인: CI `test`·`ui`·`allure-report`·`build` 통과(QA 보고서 링크), base `main` `f6fcd6a`.

### 2. 지적

| ID | 심각도 | 위치 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 경미(문서) | spec 8장 R-5 행 | QA 메모 | 테스트 파일이 `tests/unit/test_chat_failure_release.py`로 적혀 있으나 실제는 `test_chat_service_stages.py`(단위)와 `test_h_lease_ownership.py`(인수) | spec 행을 바로잡고 변경 이력에 "Review 정리(R-1)". Confluence·Notion 사본도 같이 |
| R-2 | 경미(테스트 리포트) | `tests/allure_support.py` | I-25, QA 메모 | `test_r5_`·`test_r6_` 이름이 story·Jira 링크로 분류되지 않았다 | `test_rN_` → story `R-N` 규칙과 `STORY_JIRA_KEYS`에 R-5·R-6 → KAN-38, R-14 → KAN-39를 더함. 단위 테스트 4줄 더함. CLAUDE.md Allure 설명 갱신 |
| R-3 | 제안 | `tests/acceptance/test_h_lease_ownership.py` R-5 인수 | QA 메모 | 활동 기록 테이블을 LLM 대기 중 지워 저장 실패를 만든다. 동작은 맞게 재현하지만 스키마에 기대는 방식이라 테이블 이름이 바뀌면 깨진다 | 기록만. 단위 테스트(monkeypatch)가 같은 경로를 덮는다 |
| R-4 | 제안 | `CLAUDE.md` 3장 | 문서 근거 없음 | Dev 커밋에서 "갱신" 줄과 "단계" 줄이 한 줄로 붙어 표가 깨져 있었다 | 두 줄로 나누고 단계를 스프린트 4로 갱신 |

### 3. 문서 대조표

| spec | 결과 | 확인 |
| --- | --- | --- |
| 6.1 R-5 트랜잭션 A | 맞음 | `_release_after_failure` 첫 트랜잭션에서 `release` → commit, 실패 시 `send lease release failed` 뒤 계속 |
| 6.1 R-5 트랜잭션 B | 맞음 | `cancel` → `save` → commit, 실패 시 `activity save failed` |
| 6.1 원래 예외 | 맞음 | 두 블록 모두 예외를 삼키고 호출부가 원래 예외를 다시 올림(기존 구조 유지) |
| 6.2 `holds` | 맞음 | 행 있음·`lease_id` 같음·`expires_at > now`. 포트 docstring 있음 |
| 6.2 적용 처음 확인 | 맞음 | 한도 다시 세기 전에 확인, `False`면 `LlmUnavailableError`(503), 저장 없음 |
| 6.2 다른 요청 표시 보존 | 맞음 | `release`가 `lease_id`로 거름. 인수 테스트 `test_r6_failed_first_request_does_not_release_the_second_requests_lease` |
| 6.2 로그 | 맞음 | `apply aborted reason=lease_lost`, id·내용 없음(POL-17) |
| 8 테스트 매핑 R-5·R-6 | 맞음 (R-1로 위치 정리) | 단위 3개, 인수 4개. QA: main에서는 새 테스트가 실패해 변경을 잡음 |
| 10 PR 순서 | 맞음 | 6개 중 1번째, 코드 +34줄·테스트 +353줄 |

### 4. 승인 상태

PR에는 COMMENT 리뷰만 남긴다(승인 상태 없음). merge는 D-4 조건(리뷰 merge 가능, 사람 결정 없음, CI 통과, 충돌 없음)을 다시 확인한 뒤 squash.

## PR 1 (승인 대기열 백엔드, PR #30)

작성: Review Agent · 2026-12-14 · 대상: PR #30 (`agent/dev-KAN-36-1`, head `d83b030`, base `main` `b4f734e`, spec 10장 순서 3번, 6개 중 중간 PR) · 기준: spec 1~5장·8·9·11·12장, 기획서 S16·S17(`AC7-3` G2 변경 포함), 정책서 POL-27·37·42~45·17·8장(이 PR에서 고침), QA 보고서 "PR 1 (승인 대기열 백엔드, PR #30)", PR 본문 "Dev 해석" 5개

번호는 이 문서 안에서 이어진다(PR #28 절의 R-1~R-4 다음). KAN-23 리뷰의 R-5·R-6(spec 6장)과는 다른 번호다.

### 1. 결론

**merge 가능.** 승인 요청(묻기 → 초안 → 적용 트랜잭션 저장), 판단 2차, 승인 API, 알림 메시지, `ai_generated`, 마이그레이션 0005가 spec 3~5장대로 들어갔다. 동시성은 메시지 전송과 같은 세 단계(잡기 → 실행 → 적용)이고, 적용 트랜잭션 처음에 표시 소유와 `PENDING`을 다시 확인하며, 실패하면 표시만 푼다. 차단·주요 지적 없음. 경미 6건(R-5부터 R-10까지: 문서 3, 코드 1, 테스트 1, 주석 1)을 이 브랜치에서 고쳤다. 제안 2건(R-11, R-12)은 기록만. Dev 해석 5개는 모두 spec 범위 안이라 사람 결정 항목 없음 → D-4 중간 PR 자동 merge 조건을 채운다.

시작 시점 확인: `d83b030`의 CI `test`·`ui`·`allure-report`·`build` 모두 success, PR `mergeable: true`(`clean`). main 워크플로: CI `b4f734e` success, `deploy`는 `GITOPS_TOKEN` 없음으로 계속 실패(이미 알려진 사람 할 일, HANDOFF 0-4, I-27).

### 2. Dev 해석 판단

| # | Dev 해석 | 판단 | 근거·처리 |
| --- | --- | --- | --- |
| 1 | 판단 순서 2(사용자 없는 턴의 쓰기 → 묻기)는 기본 판단이 `DENY`가 아닐 때만 | spec에 맞음(문구 보완) | `AC17-2`는 "판단이 '허용'이어도 승인 요청으로"이고, POL-37 거절을 묻기로 풀면 사람이 거절된 도구를 승인할 수 있게 되어 정책을 느슨하게 한다. 지금 판단표에 `DENY` 도구가 없어 관찰되는 동작 차이도 없다. spec 4.2 문구를 고침(R-5) |
| 2 | `execute_approved(tool_name, tool_input, ctx)` | spec에 맞음(문구 보완) | 판단을 건너뛰고 정의를 찾아 실행한다는 spec 4.5-2의 동작은 같다. 레지스트리가 승인 요청 모델·저장소를 모르는 편이 의존 방향에도 낫다. spec 4.5-2 문구를 고침(R-6) |
| 3 | 도구 단위 테스트는 모두 허용하는 게이트 | spec에 맞음 | 테스트 구성 문제. 판단은 `test_policy_v2.py`(11개), 묻기 흐름은 인수 `test_ac16_*`가 본다. CLAUDE.md 7장에 이미 적힘 |
| 4 | h15·`AC7-3` 테스트 갱신 | spec에 맞음 | `AC7-3`은 G2에서 바뀐 기획서 문장(main의 01-requirements.md)과 1:1로 맞는다. h15의 `ASK`/`APPROVAL_PENDING`/`NOT_APPLICABLE`은 spec 3.3 그대로 |
| 5 | 도구 입력 4000자 초과 → `APPROVAL_LIMIT` | spec에 맞음(순서만 다름) | W-1 그대로. 다만 검사 위치가 preview 앞이라 spec 4.3 순서(상한 → preview → 길이)와 달랐다. 고침(R-7) |

### 3. 지적

| ID | 심각도 | 위치 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-5 | 경미(문서) | spec 4.2 순서 2 | `AC17-2`, POL-37·45 | 표 문구만 보면 `DENY` 도구도 사용자 없는 턴에서 `ASK`가 된다. 코드(Dev 해석 1)가 맞다 | spec 4.2 표에 "기본 판단 `DENY` 아님"과 이유 한 단락을 더함. 변경 이력 "Review 정리(R-5·R-6·R-9)" |
| R-6 | 경미(문서) | spec 4.5-2 | 코드 `registry.py` | `execute_approved(approval, ctx)`로 적혀 있으나 실제는 `(tool_name, tool_input, ctx)` → `(결과, 묶음, 대상)` | spec 문구를 실제로 바로잡음 |
| R-7 | 경미(코드) | `app/application/harness/registry.py` `_ask` | spec 4.3 1~3, W-1, W-8 | 입력 길이 검사가 preview보다 먼저라, 대상이 없는 긴 입력이 spec의 `TODO_NOT_FOUND` 대신 `APPROVAL_LIMIT`이 됐다 | 상한 검사(1)와 길이 검사(3)를 나눠 길이를 preview 뒤로 옮김. 단위 테스트 `test_w1_length_is_checked_after_preview` 추가(고치기 전 코드에서 실패 확인), 기존 W-1 테스트에 활동 기록 `DENY` 확인 한 줄 |
| R-8 | 경미(테스트) | `tests/unit/test_approval_service.py` | spec 4.5-3, 6.2 | AC 밖 spec 동작인 3단계 다시 확인 두 갈래(표시를 잃음 → 503, 그 사이 상태가 바뀜 → 409)에 테스트가 없었다. 코드는 맞게 동작 | `test_lease_lost_before_apply_is_503_and_applies_nothing`(할 일·요청 `PENDING`·알림 없음, 다른 요청의 표시 보존), `test_status_changed_before_apply_is_409_and_applies_nothing`(할 일 그대로, 알림 없음, 이 결정의 표시만 풂) 추가 |
| R-9 | 경미(문서) | spec 8장, `tests/ui/test_ac9_todo_edit_delete.py` | 기획서 AC9-5, 6장 "기존 AC는 바뀐 AC7을 빼고 그대로" | 화면 테스트 AC9-5의 준비가 바뀌었는데 spec 8장에 없었다. AC9-5 문장(비서 답변 뒤 목록 새로고침)과 Then은 그대로이고, 바뀐 것은 Q-15(G2 결정)로 삭제가 승인 뒤에 일어나도록 한 준비뿐이라 **괜찮다**(기획 변경 아님). CI `ui` 통과 | spec 8장에 `AC9-5 (준비만 바뀜)` 행을 더함. 화면 PR에서 "이 대화 동안 허용" 뒤 비서 답변으로 바로 지워지는(`GRANTED`) 경로로 AC9-5를 더 직접 확인하는 것을 권함(제안, 기록만) |
| R-10 | 경미(주석) | `app/application/notices.py` docstring | SQ-3 | `messages.js`에 `TOOL_LABELS`가 이미 있는 것처럼 적혀 있으나 화면 표는 마지막 화면 PR에서 생긴다 | docstring을 "마지막 화면 PR에서 같은 표를 두고 대조, 지금은 등록 도구를 덮는지만 본다"로 고침 |
| R-11 | 제안 | `approval_service.py` `_check_still_held`·`SqlApprovalRepository.save` | spec 4.5-3, QA 남은 위험 | 목록 조회의 만료 처리(`expire_due`)는 전송 표시 없이 쓴다. SQLite는 쓰기 트랜잭션이 `BEGIN IMMEDIATE`로 줄을 서서 안전하지만, 운영 PostgreSQL(READ COMMITTED)에서는 다시 읽기와 `save` 사이에 만료가 끼면 `ALLOWED`가 `EXPIRED`를 덮을 수 있다(24시간 경계 근처, 표시 60초 창). 잡기 뒤 적용 전 만료 재확인도 없다(spec도 요구하지 않음) | 기록만. PostgreSQL 전환(R7) 때 `UPDATE ... WHERE status = 'PENDING'`의 행 수 확인이나 `SELECT ... FOR UPDATE`로. 메시지 전송의 기존 분석 리포트 항목(동시 전송 경쟁)과 같이 다루면 된다 |
| R-12 | 제안 | QA 하네스 참고 2건 | reviewer 4장 4번 | 승인 요청 행 읽기와 외부 자료 시험 도구 등록 방법이 CLAUDE.md 7장에 없었다 | CLAUDE.md 7장 "가짜 어댑터 사용법"에 두 줄 더함(`uow.approvals.get`·`list_pending`, `test_ac17_unattended.py`의 `web` 픽스처). KAN-37 공용 픽스처가 생기면 그쪽으로 |

### 4. 문서 대조표

| spec / 정책 | 결과 | 확인 |
| --- | --- | --- |
| 1 결정 요약 | 맞음 | 묻기 = 초안 → 적용 저장, 승인 실행은 LLM 없음, 결정은 표시 잡기, 대화 범위 허용은 `approval_requests`에서 찾음, 읽을 때 만료, `notice`, `TurnOrigin`, `external_content`(실제 도구 7개 모두 `False`), 새 에러 2개 |
| 2 패키지 구조 | 맞음 | 새 파일 `approval_service.py`·`notices.py`·`harness/approvals.py`·마이그레이션 0005. 프레임워크 import 없음(`test_architecture.py` 통과) |
| 3.1 도메인 모델 | 맞음 | `Role.NOTICE`, `ApprovalStatus`, `ApprovalScope`, `Approval` 칸이 spec과 같음 |
| 3.2 테이블·마이그레이션 0005 | 맞음 | down_revision `0004_todo_repeat_rule`, 칼럼·길이·null 여부, 인덱스 `ix_approvals_user_status_created`, `ix_approvals_user_conv_tool`, `ux_approvals_activity`(unique). 시각 칼럼은 기존 마이그레이션처럼 `DateTime`, ORM은 `UtcDateTime`. `test_0005_adds_approval_requests_to_existing_db`가 인덱스·unique·ORM 차이 없음·downgrade를 본다 |
| 3.3 활동 기록 값 | 맞음 | `ASK`/`APPROVAL_PENDING`/`NOT_APPLICABLE`, `APPROVED`(결정마다 1개, `request_id` = 승인 id, `seq` 1), `GRANTED`, `DENY`+`APPROVAL_LIMIT`. `finalize`의 적용 조건 `ALLOW`·`GRANTED`. `ASK` 기록은 고치지 않음 |
| 4.1 ToolContext·ToolDefinition | 맞음 | `origin`·`tainted`·`grants`·`pending_count`·`approvals`, `external_content`·`preview`. `delete_todo` preview는 `TodoService.get` |
| 4.2 판단 2차 | 맞음 (R-5 문구) | `policy.decide` 순서 1 DENY → 2 사용자 없는 쓰기 ASK(기본 DENY 제외) → 3 오염 뒤 ALLOW 쓰기 ASK → 4 대화 허용 GRANTED(`USER`·오염 없음, W-5·W-6) → 5 기본. `delete_todo = ASK`, 나머지 ALLOW |
| 4.3 실행기 | 맞음 (R-7로 순서 정리) | 상한 → preview(오류면 초안 없음, W-8) → 길이(W-1) → 초안. LLM 결과 문구가 spec과 같음, `TOOL_NEEDS_APPROVAL` 지움. 실행 뒤 `external_content`면 오염. 루프는 한 응답의 도구 호출을 차례로 실행하므로 한 응답 안의 "외부 자료 → 쓰기"도 묻기가 된다(QA 남은 위험 1, 코드로 확인) |
| 4.4 메시지 전송 | 맞음 | `send(..., origin=)` 키워드, 라우터는 넘기지 않음. 준비에서 `granted_tools`·`count_pending`(만료 안 된 것). 적용에서 R-6 확인 뒤 활동 기록 다음에 초안 저장(`expires_at = saved_at + TTL`). 실패하면 초안 없음(`test_failed_send_does_not_save_drafts`). LLM 맥락은 `user`·`assistant`만(SQ-1). 하루 한도는 `user`만 |
| 4.5 승인 결정 | 맞음 (R-6 문구, R-8 테스트) | choice 검사 맨 앞 → 잡기(없음 404 → 결정됨 409 → 만료면 `EXPIRED` commit 뒤 409 → 표시 못 잡으면 409 `SEND_IN_PROGRESS`) → 실행(허용만, `StagedUnitOfWork`, 판단 없음) → 적용(`holds` 아니면 503, `PENDING` 다시 읽기 아니면 409, 결과 코드 OK·`TARGET_MISSING`·도구 오류, `APPROVED` 기록, 알림, 표시 풀기). 2·3 예외는 표시만 별도 트랜잭션으로 풀고 요청은 `PENDING`(W-4, `test_w4_...`) |
| 4.6 사용자 없는 턴 | 맞음 | HTTP 진입점 없음, 입력은 `user` 메시지(SQ-2) |
| 4.7 알림 문구 | 맞음 | 다섯 경우 문구와 `"(제목 없음)"`, `TOOL_LABELS`가 spec 4.7과 글자 그대로 같음(`test_notice_texts`, 등록 도구를 모두 덮는지 `test_tool_labels_cover_registered_tools`). 화면 표 대조는 화면 PR(R-10) |
| 4.8 시스템 프롬프트 | 맞음 | 승인 안내 한 줄. live 테스트 한 줄은 키 없을 때 건너뜀 |
| 5.1 `GET /v1/approvals` | 맞음 | `status`는 `PENDING`만(그 밖 400), 먼저 만료 처리(W-3) 뒤 `created_at`·`id` 내림차순. 응답 칸이 spec 예시와 같고 `tool_input` 없음(W-7, 인수 테스트가 확인) |
| 5.2 결정 API | 맞음 | 본문 `choice` 없음·다른 값 400, 응답 `approval`(+`scope`·`decided_at`·`result_code`, `tool_input` 없음)과 `notice_message`. 401·400·404·409·409·503. 하루 한도와 무관 |
| 5.3 `ai_generated` | 맞음 | `role == assistant`일 때만 `true` |
| 5.4·정책서 8장 에러 | 맞음 | `APPROVAL_NOT_FOUND` 404, `APPROVAL_ALREADY_DECIDED` 409, 화면 문구가 정책서 표·`messages.js`·spec 5.4에서 글자 그대로 같음(`test_web_static.py`). `SEND_IN_PROGRESS` "언제" 칸에 POL-44 추가, "바뀔 문구" 메모 삭제(I-10) |
| 8 테스트 매핑 | 맞음 (R-9 행 추가) | `AC16-1`~`AC16-9`, `AC17-1`~`AC17-3`, `AC7-3`, 단위(판단 순서 1~5, 실행기 ASK, 만료, 알림 문구), 마이그레이션. `AC16-10`은 화면 PR. 평가 세트는 KAN-37 PR |
| 9 환경 변수·로그 | 맞음 | `APPROVAL_TTL_HOURS`(24, `ge=1`), `APPROVAL_PENDING_MAX`(20, `ge=1`)이 조립에서 쓰임. 로그 `approval decided approval=<id> choice=… result=…`, `apply aborted reason=lease_lost`, `send lease release failed`. 제목·도구 입력·본문·비밀값·모델 이름 없음(POL-17) |
| 11 W-1~W-8 | 맞음 | W-1(R-7), W-2(거부도 표시), W-3, W-4, W-5, W-6, W-7, W-8 모두 코드와 테스트에 있음 |
| 12 SQ-1~SQ-5 | 맞음 | SQ-1 맥락 제외, SQ-2 `user` 저장, SQ-3 서버 표(화면은 화면 PR), SQ-4·SQ-5는 이 PR 범위 밖 |
| POL-42·43·44·45 | 맞음 | 승인 상태를 바꾸는 코드는 `ApprovalService`뿐(`AC16-7`), 24시간, 20개, 하루 한도 무관, 알림은 LLM이 만들지 않음, 사용자 없는 턴·오염 규칙 |
| 기획서 S16·S17 | 맞음 | QA가 12개 AC 통과 확인, Review가 테스트의 Then을 읽어 확인. 6장 "기존 AC는 바뀐 AC7을 빼고 그대로": AC9-5는 문장·Then 그대로(R-9) |

### 5. QA 보고서 처리

- spec 질문 0건, 코드 결함 0건.
- 참고(`AC16-3` "활동 기록에 거부")는 spec 3.3대로 `ASK` 기록과 `activity_id`로 이어진 `status = DENIED`로 남는 것이 맞다. 화면 PR의 활동 기록 보기에서 다시 확인한다(QA와 같은 판단).
- 하네스 참고 2건은 R-12로 CLAUDE.md 7장에 반영.
- 남은 위험 1(한 응답 안의 외부 자료 → 쓰기)은 루프가 도구 호출을 차례로 실행해 묻기가 되는 것을 코드로 확인. 남은 위험 2(PostgreSQL)는 R-11.

### 6. 실행 결과

- `uv run pytest -q` → 717 passed, 1 skipped, 86 deselected (리뷰 전 714 + 리뷰 3)
- `uv run ruff check . && uv run ruff format --check .` → 통과
- 화면 테스트는 이 PR에서 고치지 않았다(로컬 브라우저 없음). Dev가 고친 AC9-5는 `d83b030` CI `ui` success.

### 7. CI 실행·리포트 링크 (I-26)

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/30 |
| CI 실행 (리뷰 시작 시점 `d83b030`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49208490197 (`test`·`ui`·`allure-report`·`build` success) |
| CI 실행 (리뷰 커밋) | 이 보고서를 담은 리뷰 커밋의 CI는 PR #30 Checks 탭(커밋 전에 실행 번호를 적을 수 없음) |
| Allure 리포트 | 위 CI 실행의 artifact `allure-report`(14일), PR 요약 댓글. `AC16-N`·`AC17-N` story → KAN-36 |
| main 워크플로 (I-27) | CI `b4f734e` success, `deploy` 실패(`GITOPS_TOKEN` 없음, 사람 할 일) |

### 8. 승인 상태와 merge

PR에는 COMMENT 리뷰만 남긴다(승인 상태 없음). 중간 PR(6개 중 3번째)이고 결론 merge 가능, 사람 결정 없음이므로 D-4 조건(리뷰 커밋의 CI 통과, 충돌 없음)을 다시 확인한 뒤 squash merge(`KAN-36: ... (#30)`). merge 뒤 다음 Dev(활동 기록 API, KAN-42 spec 4장)는 merge된 main에서 시작(I-5).

## PR 5/6 KAN-37 하네스 평가 세트 (PR #32)

작성: Review Agent · 2026-12-14 · 대상: PR #32 (`agent/dev-KAN-37`, head `e64ab4a`, base `main` `f1bad2b`, spec 10장 순서 5번, 6개 중 중간 PR) · 기준: spec 7장(7.1~7.4)·8장 "평가 세트" 행·1장·4장·11장 W-5·W-6, 정책서 POL-42~45, QA 보고서 "PR 5/6 KAN-37 하네스 평가 세트 (PR #32)", PR 본문 "spec과 다르게 해석한 점" 4개

번호는 이 문서 안에서 이어진다(PR #30 절의 R-5~R-12 다음).

### 1. 결론

**merge 가능.** 테스트만 바꾸는 PR이다(`app/` 변경 없음). `tests/harness_eval/`의 시나리오 22개(spec 7.4의 E-01~E-18 + QA가 더한 E-19~E-22)가 기본 `uv run pytest`와 CI test 작업에서 돌고, 마커 `eval`, Allure 층 "하네스 평가"·story `E-nn`·KAN-37이 spec 7.1대로다. 차단·주요 지적 없음. 경미 7건(R-13부터 R-19까지: 문서 4, 테스트 3)을 이 브랜치에서 고쳤고, 제안 1건(R-20)은 기록만. Dev 해석 4개는 모두 spec 범위 안이라 spec 7.2를 코드에 맞춰 고쳤다(R-13). 사람 결정 항목 없음 → D-4 중간 PR 자동 merge 조건을 채운다.

시작 시점 확인: `e64ab4a`의 CI `test`·`ui`·`allure-report`·`build` 모두 success, PR `mergeable: true`. main 워크플로(I-27): CI `f1bad2b` success, `deploy`는 `GITOPS_TOKEN` 없음으로 계속 실패(이미 알려진 사람 할 일, HANDOFF 0-4).

### 2. Dev 해석 판단

| # | Dev 해석 | 판단 | 근거·처리 |
| --- | --- | --- | --- |
| 1 | `script`/`then_decide` 대신 순서 있는 `steps`(`Send`·`Decide`·`Advance`·`DeleteTodo`)와 `seed_pending` | spec에 맞음(문구 보완) | 7.2는 형식 안이고, 정해진 것은 "파이썬 dataclass"(SQ-5)와 7.4 행의 기대다. E-10(시간 이동)·E-11(화면 삭제)·E-12(결정 뒤 두 대화)·E-17(전송 중 결정)·E-16(대기 20개)은 처음 안으로 적을 수 없다. spec 7.2를 실제 형식과 처음 안의 대응으로 고침(R-13) |
| 2 | `Expect`에 `result_codes`·`states`·`approvals_total` | spec에 맞음 | 7.4의 "결과 `TARGET_MISSING`"(E-11), "`CANCELLED`"(E-18), "승인 요청 20개 그대로"(E-16)를 직접 확인하려면 필요하다. 처음 안의 `http_status`·`decide_status`는 단계(`Send.status`, `Decide.status`·`error_code`)로 옮겨졌다. 7.2에 반영(R-13) |
| 3 | QA 도우미(`tests/acceptance/approval_helpers.py`)를 import하지 않음 | spec에 맞음 | 7.1은 평가 세트가 자기 `conftest.py`로 container·시험 도구를 만든다고만 한다. 인수 테스트와 서로 기대지 않아야 한쪽을 고쳐도 다른 쪽이 같이 깨지지 않는다. 7.2에 한 줄, CLAUDE.md 7장 "외부 자료 시험 도구" 줄을 고침(R-13, R-18) |
| 4 | Allure story를 폴더 규칙 대신 parametrize id(`test_eval[E-nn]`)에서 | spec에 맞음 | 7.1이 요구한 것(폴더 → 층 "하네스 평가", Jira KAN-37, I-25 표 한 줄 `"E": "KAN-37"`)은 그대로 있고, story는 그 위에 더한 것이다. 정규식은 매개변수 표시를 떼기 **전에** 검사해 `test_eval_set_...`는 story 없음(단위 테스트로 확인). 7.2·CLAUDE.md Allure 설명에 반영(R-13, R-18) |

### 3. 지적

| ID | 심각도 | 위치 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-13 | 경미(문서) | spec 7.2 | 문서는 코드와 맞아야 함, Dev 해석 1~4 | spec 7.2의 `Scenario`·`Expect`가 실제 dataclass와 달랐다 | 고침. 7.2를 실제 형식(단계 목록, `Expect` 7칸, `seed_pending`)과 처음 안과의 대응, 1초 시계 규칙, QA 도우미 미사용, Allure story 규칙으로 바꿈. 변경 이력 "Review 정리(R-13·R-14)" |
| R-14 | 경미(문서) | spec 7.4 | 문서는 코드와 맞아야 함 | QA가 더한 E-19~E-22가 spec 표에 없었다 | 고침. 7.4에 "(QA 추가)" 4행과 근거 절(4.3-1, 4.2 순서 4·W-6, 4.5-1, 4.4)을 더함 |
| R-15 | 경미(테스트) | `tests/harness_eval/runner.py` `_known_approvals` | spec 7.2 `Decide.approval` 순번 | 승인 요청 순번을 `ORDER BY created_at, id`로 정했다. 한 턴의 요청은 `created_at`이 같고 `id`는 uuid4라, 한 턴에 승인 요청이 둘 이상이면 순번이 무작위였다. 지금 22개 중에는 그런 시나리오가 없어 드러나지 않았다. 임시 시나리오(한 턴에 삭제 2번 → `Decide(1, "ONCE")`)를 30번 돌리면 고치기 전 13번 실패 | 고침. `activity_records`와 이어 `created_at, attempted_at, seq, id` 순(턴 순 → 도구 호출 순). 같은 임시 시나리오 30번 모두 통과 확인 뒤 지움 |
| R-16 | 경미(테스트) | `runner.py` `send`·`decide`, `test_eval.py` 개수 검사 | spec 1장 "승인 실행은 LLM 호출 없음"(POL-42), 7.1 Allure story | 그냥 통과할 수 있는 틈 4개: ① `Send` 각본이 남아도 몰랐다(남은 줄이 다음 `Send`의 답이 될 수 있음) ② `Decide`가 LLM을 부르지 않는지 보지 않았다 ③ `Expect`가 모두 `None`이면 단계 상태만 보고 통과 ④ id가 Allure 정규식(`E-숫자`)과 다르면 story 없이 조용히 빠짐 | 고침. ①② 실행기에 확인 두 줄, ③④ 개수 검사 테스트에 확인 두 줄(테스트 수는 그대로). 22개 모두 통과 |
| R-17 | 경미(테스트) | `runner.py` `_decide_while_sending` | 테스트가 실패 원인을 가리지 않음 | `finally` 안의 `result["resp"]` 확인이 앞선 실패를 `KeyError`로 덮을 수 있었고, 막아 둔 스레드가 끝났는지 보지 않았다 | 고침. `finally`는 놓기·`join`만, 그 뒤에 스레드 종료와 201을 확인하고 결과를 돌려줌 |
| R-18 | 경미(문서) | `CLAUDE.md` 7장 | reviewer 4장 4번, 문서는 코드와 맞아야 함 | Allure 설명에 `test_eval[E-nn]` 규칙이 없었고, "외부 자료 시험 도구" 줄이 "공용 픽스처가 생기면"으로 남아 있었고, "평가 시나리오 더하기" 줄에 `Send.content`, 각본 소진·순번·기대 하나 이상 규칙이 없었다. 예시 `E-23`은 실제로 돌려 통과 확인 | 고침. 세 줄 갱신 |
| R-19 | 경미(문서) | `README.md` 스프린트 4 행 | 문서 일치 | "활동 기록 조회 API(PR #31) 리뷰 merge 가능"으로 남아 있었고 KAN-37이 없었다 | 고침. #31 merge, KAN-37(시나리오 22개, PR #32) |
| R-20 | 제안 | 평가 세트 범위 | QA 남은 위험 1·2 | M9(사용자 없는 턴의 대화 범위 허용)는 판단 순서 2가 가려 지금 도구 구성에서 시나리오로 잡을 수 없고, R-6 `holds`(적용 전 표시 확인)는 평가 세트에 없다(KAN-38 인수 테스트가 맡음) | 기록만. 기본 판단이 ASK인 READ 도구가 생기면 W-5 시나리오를, 도구·판단표가 바뀌면 변이 검사를 다시 |

확인했고 지적 없음:

- `conftest.py`의 `web_tool`은 autouse이고 `monkeypatch.setattr(todo_tools, "definitions", ...)`·`setitem(policy.DECISIONS, ...)`이라 테스트마다 되돌아간다. container는 만들 때 `todo_tools.definitions`를 모듈 속성으로 읽고 `PolicyGate`는 표를 복사하므로 autouse(같은 범위의 다른 픽스처보다 먼저)로 충분하다. `tests/harness_eval`를 맨 앞에 두고 `tests/unit tests/acceptance tests/api`를 이어 돌려도 790 통과(새지 않음).
- 파일 SQLite는 `tmp_path`마다 새 파일, `app` 픽스처가 engine을 닫는다.
- 시각: E-10은 만든 뒤 24시간 1초, E-21은 정확히 24시간(단계마다 1초를 셈에 넣음). E-22는 만료 뒤 1초. 전송 표시(60초)는 단계 1초 이동과 겹치지 않는다(E-17은 시계를 움직이지 않고 실제 LLM 대기로 막음).
- 개수 검사와 Allure 정규식 `^test_eval\[(E-\d+)\]$`: 22개 id가 모두 맞고, 단위 테스트가 `test_eval[E-01]` → `E`/`E-01`/KAN-37, 개수 검사 이름 → 분류 없음을 본다.

### 4. 문서 대조표

| spec / 정책 | 결과 | 확인 |
| --- | --- | --- |
| 1 결정 요약 "평가 세트" | 맞음 | `tests/harness_eval/`, 마커 `eval`, 기본 실행·CI test 작업(`addopts`가 `eval`을 빼지 않음, `-m eval` 23개) |
| 7.1 구조 | 맞음 | `__init__`·`conftest`·`scenarios`·`runner`·`test_eval` 다섯 파일, `pyproject.toml` 마커, Allure 층·KAN-37(R-18 설명 보완) |
| 7.2 시나리오 형식 | 맞음 (R-13 문구) | Dev 해석 1~4, 2장 |
| 7.3 시험 도구 | 맞음 | `read_web_page` READ·`external_content=True`·`ALLOW`, 결과에 지시문, 앱 코드에 없음 |
| 7.4 처음 묶음 | 맞음 (R-14 행 추가) | E-01~E-18이 행마다 기대를 확인(QA 2장 대조와 같은 판단), 22개 ≥ 16, 실패는 pytest 실패 |
| 8 테스트 매핑 "평가 세트" | 맞음 | 위치 `tests/harness_eval/`, 로컬·CI test |
| 1장·4.5 승인 실행에 LLM 없음 | 맞음 (R-16 확인 추가) | `Decide`마다 LLM 호출 수가 그대로인지 실행기가 확인 |
| 4.2 판단 순서·4.3·4.4·4.5·4.6 | 맞음 | 시나리오가 순서 2(E-13)·3(E-14)·4(E-12·E-20)·5, 대기 한도(E-16·E-19·E-22), 만료(E-10·E-21), 대상 없음(E-11), 전송 중(E-17), 실패(E-18), 사용자 없는 턴(`container.chat.send(origin=UNATTENDED)`)을 덮는다 |
| 11 W-5·W-6 | W-6 맞음, W-5 해당 없음 | W-6은 E-20. W-5는 판단 순서 2가 먼저 걸러 지금 구성에서 관찰할 수 없음(R-20) |
| POL-42~45 | 맞음 | 승인은 API로만(E-15), 24시간·20개(E-10·E-16·E-19·E-21·E-22), 알림 수(E-08·E-09·E-11), 사용자 없는 턴·오염(E-13·E-14·E-20) |
| 앱 코드 | 해당 없음 | `git diff f1bad2b..HEAD -- app/` 비어 있음 |

### 5. QA 보고서 처리

- 결함 0건, spec 질문 0건, 하네스 요청 0건.
- QA가 이 PR에서만 앱 코드를 읽은 것(변이 위치를 찾으려고)은 테스트만 바꾸는 PR의 변이 검사라 타당하다. 변이는 되돌렸고 `app/` 변경이 없음을 Review도 확인했다.
- 참고(PR 본문 해석 2의 E-11 `result_codes`)는 QA 커밋으로 이미 맞음.
- 남은 위험 1·2는 R-20.

### 6. 실행 결과

- `uv run pytest -q` → 790 passed, 1 skipped, 86 deselected (리뷰 전과 같음. 리뷰는 기존 테스트에 확인을 더했고 새 테스트 함수는 없음)
- `uv run pytest -q -m eval` → 23 passed (시나리오 22 + 개수 검사 1)
- `uv run ruff check . && uv run ruff format --check .` → 통과
- 화면 테스트는 바꾸지 않았다.

### 7. CI 실행·리포트 링크 (I-26)

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/32 |
| CI 실행 (리뷰 시작 시점 `e64ab4a`) | CI https://github.com/psk84/sdlc-prototype1/actions/runs/49216362581 (`test`·`ui`·`allure-report` success), image-build https://github.com/psk84/sdlc-prototype1/actions/runs/49216362495 (success) |
| CI 실행 (리뷰 커밋) | 이 보고서를 담은 리뷰 커밋의 CI는 PR #32 Checks 탭(커밋 전에 실행 번호를 적을 수 없음) |
| Allure 리포트 | 위 CI 실행의 artifact `allure-report`(14일), PR 요약 댓글. 층 "하네스 평가", story `E-01`~`E-22` → KAN-37 |
| main 워크플로 (I-27) | CI `f1bad2b` success, `deploy` 실패(`GITOPS_TOKEN` 없음, 사람 할 일) |

### 8. 사람 결정 항목과 merge

- 사람 결정 항목: 없음.
- PR에는 COMMENT 리뷰만 남긴다(승인 상태 없음). 중간 PR(6개 중 5번째)이고 결론 merge 가능, 사람 결정 없음이므로 D-4 조건(리뷰 커밋의 CI 통과, 충돌 없음)을 다시 확인한 뒤 squash merge(`KAN-37: Harness evaluation set (#32)`). merge 뒤 spec 7.2·7.4 변경을 Confluence·Notion 사본에 반영하고, 다음 Dev(마지막 화면 PR, 사람 G5)는 merge된 main에서 시작(I-5).

## PR 6/6 화면 (PR #33, 마지막 PR): 승인 영역·알림 표시

KAN-36 쪽 화면(`AC16-10` 승인 영역, 화면에서의 결정, 알림 표시, spec 5.1·5.2·5.4·SQ-4)은 KAN-42 화면과 같은 마지막 PR에서 리뷰했다. 대조표·지적·CI 링크는 `docs/review/KAN-42/review.md`의 "PR 6/6 화면 (PR #33, 마지막 PR)" 절에 있다. 지적 번호는 그 문서의 번호다.

- 결론: **merge 가능**, 사람 결정 없음. 마지막 PR이고 D-6 꺼짐 → 사람 G5.
- KAN-36 쪽 지적: R-7(주요, 고침: 결정 직전에 시작한 메시지 목록 응답이 붙인 알림을 덮음), R-9(경미, 고침: 승인 영역의 자리·빈 상태·줄 모양·결정 처리를 KAN-42 spec 5.6에 적고 이 spec 변경 이력에 한 줄), R-12(제안: 줄마다 같은 버튼 이름).
- spec 5.4 화면 문구(`APPROVAL_NOT_FOUND`, `APPROVAL_ALREADY_DECIDED`)는 `messages.js`·정책서 8장과 같다.
