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
